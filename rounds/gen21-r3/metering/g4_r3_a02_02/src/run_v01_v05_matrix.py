"""PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: Locked Formal Incremental Verification Runner (V01–V05).

Executes ONCE under `/tmp/omega_v3_shared/heavy_bench.lock` with `--formal-mode 1` after
`PREREGISTRATION.md` and `DEPENDENCY_LOCK.json` are committed (Commit 2).

Inherits all R3 parameters verbatim (zero parameter search, zero recalibration):
- Short workload: 3,200 LCG iters; Stress workload: 6,400,000 LCG iters
- Budgets: 2 ms CPU / 12 ms wall and 4 ms CPU / 20 ms wall; V04 N0 ref: 20 ms / 100 ms
- Tolerances: +200,000 ns CPU / +500,000 ns wall (judged on FULL production boundary)
- Coop reserves: 500,000 ns CPU / 1,500,000 ns wall; check_stride: 32,768; headroom: 0.0
- Seeds: (101, 102); hard submission cap: <= 42; hard chain slice cap: <= 6 (incl. V02 slice 1)
"""

from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

SRC_DIR = Path(__file__).resolve().parent
R302_DIR = SRC_DIR.parent
DATA_DIR = R302_DIR / "data"
LOGS_DIR = R302_DIR / "logs"
sys.path.insert(0, str(SRC_DIR))

from native_harness_v2 import (  # noqa: E402
    DEFAULT_BIN_V2_PATH,
    OMEGA_MODE_N0_PLAIN,
    OMEGA_MODE_N1_BOUNDED,
    OMEGA_TASK_LCG_V1,
    NativeRunnerV2Session,
    compile_v2_runner,
    expected_lcg_output,
)

LOCK_PATH = Path("/tmp/omega_v3_shared/heavy_bench.lock")

# Locked R3-inherited parameters (immutable after Commit 2)
SHORT_ITERS = 3_200
STRESS_ITERS = 6_400_000
SEEDS = (101, 102)
BUDGET_2MS = (2_000_000, 12_000_000)
BUDGET_4MS = (4_000_000, 20_000_000)
BUDGET_N0_REF = (20_000_000, 100_000_000)
COOP_RESERVE_CPU_NS = 500_000
COOP_RESERVE_WALL_NS = 1_500_000
CHECK_STRIDE = 32_768
MAX_OPS_PER_SLICE = 20_000_000
MAX_FORMAL_SUBMISSIONS = 42
MAX_SLICES_PER_CHAIN = 6


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    # Acquire exclusive heavy_bench.lock (fail-closed if held)
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    lock_fd = os.open(str(LOCK_PATH), os.O_CREAT | os.O_RDWR, 0o666)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        print(f"BLOCKED: {LOCK_PATH} is currently held by another process.", file=sys.stderr)
        return 2

    log_lines: List[str] = []

    def log(msg: str) -> None:
        line = f"[{utc_now()}] {msg}"
        log_lines.append(line)
        print(line, flush=True)

    try:
        lock_banner = f"owner=A02_G4_R3_A02_02 pid={os.getpid()} started={utc_now()}\n"
        os.ftruncate(lock_fd, 0)
        os.lseek(lock_fd, 0, os.SEEK_SET)
        os.write(lock_fd, lock_banner.encode("utf-8"))

        bin_path, bin_sha = compile_v2_runner(DEFAULT_BIN_V2_PATH)
        log(f"Compiled V2 binary: {bin_path} sha256={bin_sha}")

        expected_cache = {
            (s, SHORT_ITERS): expected_lcg_output(s, SHORT_ITERS) for s in SEEDS
        }
        for s in SEEDS:
            expected_cache[(s, STRESS_ITERS)] = expected_lcg_output(s, STRESS_ITERS)

        raw_records: List[Dict[str, Any]] = []
        v02_n1_seeds_to_chains: Dict[str, Dict[str, Any]] = {}
        chain_swap_records: Dict[str, Dict[str, Any]] = {}
        seq_idx = 0

        def submit(
            sess: NativeRunnerV2Session,
            *,
            block: str,
            episode_id: str,
            arm: str,
            seed: int,
            total_iters: int,
            budget_cpu_ns: int,
            budget_wall_ns: int,
            chain_id: Optional[str] = None,
            slice_num: Optional[int] = None,
            cross_process_resumed: bool = False,
            force_fresh: bool = False,
            force_retire_after: bool = False,
            checkpoint_hex: Optional[str] = None,
        ) -> Dict[str, Any]:
            nonlocal seq_idx
            if seq_idx >= MAX_FORMAL_SUBMISSIONS:
                raise RuntimeError(f"Submission cap exceeded: {seq_idx} >= {MAX_FORMAL_SUBMISSIONS}")
            seq_idx += 1
            mode = OMEGA_MODE_N1_BOUNDED if arm == "N1" else OMEGA_MODE_N0_PLAIN
            rec, obs = sess.run_episode(
                episode_id=episode_id,
                mode=mode,
                task_kind=OMEGA_TASK_LCG_V1,
                seed=seed,
                total_iters=total_iters,
                max_cpu_ns=budget_cpu_ns,
                max_wall_ns=budget_wall_ns,
                max_ops_per_slice=(MAX_OPS_PER_SLICE if mode == OMEGA_MODE_N1_BOUNDED else 0),
                declared_ops_per_slice=(MAX_OPS_PER_SLICE if mode == OMEGA_MODE_N1_BOUNDED else 0),
                check_stride=(CHECK_STRIDE if mode == OMEGA_MODE_N1_BOUNDED else 0),
                coop_reserve_cpu_ns=(COOP_RESERVE_CPU_NS if mode == OMEGA_MODE_N1_BOUNDED else 0),
                coop_reserve_wall_ns=(COOP_RESERVE_WALL_NS if mode == OMEGA_MODE_N1_BOUNDED else 0),
                force_pause_after_ops=0,
                force_fresh=force_fresh,
                force_retire_after=force_retire_after,
                checkpoint_hex=checkpoint_hex,
                observe_live_os=True,
            )
            exp_out = expected_cache[(seed, total_iters)]
            out_correct = (rec.get("status") == "COMPLETED") and (rec.get("output") == exp_out)
            row = {
                "seq_idx": seq_idx,
                "timestamp_utc": utc_now(),
                "block": block,
                "episode_id": episode_id,
                "arm": arm,
                "seed": seed,
                "total_iters": total_iters,
                "budget_cpu_ns": budget_cpu_ns,
                "budget_wall_ns": budget_wall_ns,
                "expected_output": exp_out,
                "output_correct": out_correct,
                "chain_id": chain_id,
                "slice_num": slice_num,
                "cross_process_resumed": cross_process_resumed,
                "runner_record": rec,
                "indep_os_obs": obs,
            }
            raw_records.append(row)
            log(
                f"[{seq_idx:02d}] {block} {episode_id} arm={arm} status={rec.get('status')} "
                f"comb_cpu={rec.get('combined_cpu_ns')} wall={rec.get('measured_wall_ns')} "
                f"ops={rec.get('ops_executed_this_slice')} pid={rec.get('worker_pid')}"
            )
            return row

        with NativeRunnerV2Session(bin_path=bin_path, pin_cpu=True, formal_mode=True) as sess:
            log(
                f"Session started: controller_pid={sess.controller_pid} formal_mode={sess.info['formal_mode']} "
                f"delegation={sess.delegation_method} controllers={sess.info['delegated_controllers']!r} "
                f"cpuset_enforced={sess.info['cpuset_enforced']}"
            )
            ws0 = sess.warm_start("SHARED_POOL")
            log(f"Initial SHARED_POOL warm_start: pid={ws0.get('worker_pid')} total_cpu={ws0.get('total_cpu_ns')}")

            # --- V01: Warm Short Tasks (8 submissions: 2ms & 4ms, N0/N1 interleaved, seeds 101/102) ---
            for btag, (bcpu, bwall) in (("2ms", BUDGET_2MS), ("4ms", BUDGET_4MS)):
                for s_idx, seed in enumerate(SEEDS):
                    arms = ("N0", "N1") if (s_idx % 2 == 0) else ("N1", "N0")
                    for arm in arms:
                        submit(
                            sess,
                            block="V01",
                            episode_id=f"V01_{btag}_{arm}_s{seed}",
                            arm=arm,
                            seed=seed,
                            total_iters=SHORT_ITERS,
                            budget_cpu_ns=bcpu,
                            budget_wall_ns=bwall,
                        )

            # --- V02: Warm Stress Tasks (8 submissions: 2ms & 4ms, N0/N1 interleaved, seeds 101/102) ---
            for btag, (bcpu, bwall) in (("2ms", BUDGET_2MS), ("4ms", BUDGET_4MS)):
                for s_idx, seed in enumerate(SEEDS):
                    arms = ("N0", "N1") if (s_idx % 2 == 0) else ("N1", "N0")
                    for arm in arms:
                        if not sess._active_worker_alive:
                            ws = sess.warm_start("SHARED_POOL")
                            log(f"Re-warm SHARED_POOL before V02_{btag}_{arm}_s{seed}: pid={ws.get('worker_pid')}")
                        cid = f"CHAIN_{btag}_s{seed}" if arm == "N1" else None
                        row = submit(
                            sess,
                            block="V02",
                            episode_id=f"V02_{btag}_{arm}_s{seed}",
                            arm=arm,
                            seed=seed,
                            total_iters=STRESS_ITERS,
                            budget_cpu_ns=bcpu,
                            budget_wall_ns=bwall,
                            chain_id=cid,
                            slice_num=(1 if arm == "N1" else None),
                        )
                        if arm == "N1":
                            v02_n1_seeds_to_chains[cid] = {
                                "chain_id": cid,
                                "budget_tag": btag,
                                "budget_cpu_ns": bcpu,
                                "budget_wall_ns": bwall,
                                "seed": seed,
                                "slice1_row": row,
                                "do_cross_process_swap": (seed == 102),  # Both 2ms_s102 and 4ms_s102!
                            }

            # Ensure warm worker before V03 if last V02 episode was N0 hard-kill
            if not sess._active_worker_alive:
                ws = sess.warm_start("SHARED_POOL")
                log(f"Re-warm SHARED_POOL before V03: pid={ws.get('worker_pid')}")

            # --- V03: Checkpoint Recovery Chains (<=20 submissions; 4 chains, <=6 slices/chain) ---
            for cid in ("CHAIN_2ms_s101", "CHAIN_2ms_s102", "CHAIN_4ms_s101", "CHAIN_4ms_s102"):
                meta = v02_n1_seeds_to_chains[cid]
                cur_rr = meta["slice1_row"]["runner_record"]
                bcpu = meta["budget_cpu_ns"]
                bwall = meta["budget_wall_ns"]
                seed = meta["seed"]
                do_swap = meta["do_cross_process_swap"]

                if not cur_rr.get("has_checkpoint"):
                    log(f"WARNING: {cid} slice 1 did not yield a checkpoint (status={cur_rr.get('status')})")
                    continue

                pid_before = cur_rr.get("worker_pid")
                did_swap = False
                if do_swap:
                    ret = sess.retire_worker(cid)
                    ws_new = sess.warm_start(cid)
                    pid_after = ws_new.get("worker_pid")
                    did_swap = (pid_before is not None and pid_after is not None and pid_before != pid_after)
                    chain_swap_records[cid] = {
                        "owner_tag": cid,
                        "worker_pid_before_swap": pid_before,
                        "worker_pid_after_swap": pid_after,
                        "distinct_os_process": did_swap,
                        "retire_event_id": ret.get("event_id"),
                        "retire_total_cpu_ns": ret.get("total_cpu_ns"),
                        "retire_wall_ns": ret.get("wall_ns"),
                        "respawn_event_id": ws_new.get("event_id"),
                        "respawn_total_cpu_ns": ws_new.get("total_cpu_ns"),
                        "respawn_wall_ns": ws_new.get("wall_ns"),
                    }
                    log(
                        f"Cross-process swap for {cid}: pid {pid_before} -> {pid_after} "
                        f"(retire={ret.get('total_cpu_ns')} ns, respawn={ws_new.get('total_cpu_ns')} ns)"
                    )

                ckpt_hex = cur_rr["checkpoint_hex"]
                for s_num in range(2, MAX_SLICES_PER_CHAIN + 1):
                    row = submit(
                        sess,
                        block="V03",
                        episode_id=f"V03_{cid}_slice{s_num}",
                        arm="N1",
                        seed=seed,
                        total_iters=STRESS_ITERS,
                        budget_cpu_ns=bcpu,
                        budget_wall_ns=bwall,
                        chain_id=cid,
                        slice_num=s_num,
                        cross_process_resumed=(did_swap and s_num == 2),
                        checkpoint_hex=ckpt_hex,
                    )
                    rr = row["runner_record"]
                    if rr.get("status") == "COMPLETED":
                        break
                    if rr.get("has_checkpoint"):
                        ckpt_hex = rr["checkpoint_hex"]
                    else:
                        log(f"STOP {cid} at slice {s_num}: status={rr.get('status')} (no checkpoint)")
                        break

            # --- V04: N0 Full Stress Reference (2 submissions, 20ms/100ms diagnostic cap) ---
            if not sess._active_worker_alive:
                sess.warm_start("SHARED_POOL")
            for seed in SEEDS:
                submit(
                    sess,
                    block="V04",
                    episode_id=f"V04_N0_ref_s{seed}",
                    arm="N0",
                    seed=seed,
                    total_iters=STRESS_ITERS,
                    budget_cpu_ns=BUDGET_N0_REF[0],
                    budget_wall_ns=BUDGET_N0_REF[1],
                )

            # Cleanly retire the SHARED_POOL worker BEFORE V05 so each V05 episode has a pure 1-spawn+1-retire boundary
            if sess._active_worker_alive:
                r_pre_v5 = sess.retire_worker("SHARED_POOL")
                log(
                    f"Pre-V05 SHARED_POOL clean retire: event_id={r_pre_v5.get('event_id')} "
                    f"cpu={r_pre_v5.get('total_cpu_ns')} ns"
                )

            # --- V05: Worker Cold-Start Short Tasks (4 submissions: 2ms/12ms, N0/N1 interleaved, force_fresh+retire) ---
            for s_idx, seed in enumerate(SEEDS):
                arms = ("N0", "N1") if (s_idx % 2 == 0) else ("N1", "N0")
                for arm in arms:
                    submit(
                        sess,
                        block="V05",
                        episode_id=f"V05_cold_{arm}_s{seed}",
                        arm=arm,
                        seed=seed,
                        total_iters=SHORT_ITERS,
                        budget_cpu_ns=BUDGET_2MS[0],
                        budget_wall_ns=BUDGET_2MS[1],
                        force_fresh=True,
                        force_retire_after=True,
                    )

            residual_cgroups = sess.observer.count_cgroup_subdirs(sess.cg_root, prefix="nw2_")

        # Session closed cleanly; attach exact delivery vouchers into session lifecycle artifact
        lc = sess.final_lifecycle or {}
        vouchers_by_ep = {v["episode_id"]: v for v in lc.get("delivery_vouchers", [])}
        for row in raw_records:
            row["delivery_voucher"] = vouchers_by_ep.get(row["episode_id"])

        raw_path = DATA_DIR / "formal_v01_v05_raw.jsonl"
        with raw_path.open("w", encoding="utf-8") as f:
            for row in raw_records:
                f.write(json.dumps(row) + "\n")

        session_meta = {
            "schema": "g4_r3_a02_02_formal_session_v1",
            "timestamp_utc": utc_now(),
            "platform": platform.platform(),
            "uname": " ".join(platform.uname()),
            "python_version": sys.version,
            "bin_path": str(bin_path),
            "bin_sha256": bin_sha,
            "formal_mode": True,
            "pin_cpu": True,
            "delegation_method": sess.delegation_method,
            "delegated_controllers": sess.info.get("delegated_controllers"),
            "advisory_affinity_single_cpu": sess.info.get("advisory_affinity_single_cpu"),
            "cpuset_delegated": sess.info.get("cpuset_delegated"),
            "cpuset_enforced": sess.info.get("cpuset_enforced"),
            "clock_resolutions": sess.clock_resolutions,
            "controller_pid": sess.controller_pid,
            "total_formal_submissions": len(raw_records),
            "max_formal_submissions_cap": MAX_FORMAL_SUBMISSIONS,
            "dbus_init_cpu_ns": sess.dbus_init_cpu_ns,
            "dbus_init_wall_ns": sess.dbus_init_wall_ns,
            "wait4_controller_tree_cpu_ns": sess.wait4_controller_tree_cpu_ns,
            "session_controller_lifetime_wall_ns": sess.session_controller_lifetime_wall_ns,
            "session_full_external_wall_ns": sess.session_full_external_wall_ns,
            "independent_observer": {
                "observer_self_cpu_ns": sess.observer.observer_self_cpu_ns,
                "observer_self_wall_ns": sess.observer.observer_self_wall_ns,
                "observer_read_calls": sess.observer.read_calls_count,
                "observer_ipc_calls_during_episodes": 0,
            },
            "residual_cgroups_after_close": residual_cgroups,
            "chain_cross_process_swaps": chain_swap_records,
            "lifecycle_summary": lc,
        }
        lc_path = DATA_DIR / "formal_v01_v05_session_lifecycle.json"
        lc_path.write_text(json.dumps(session_meta, indent=2) + "\n", encoding="utf-8")

        log(
            f"V01-V05 COMPLETE: submissions={len(raw_records)}/{MAX_FORMAL_SUBMISSIONS}, "
            f"wait4_tree={sess.wait4_controller_tree_cpu_ns} ns, "
            f"dbus_init={sess.dbus_init_cpu_ns} ns, residual_cgroups={residual_cgroups}"
        )
        (LOGS_DIR / "formal_v01_v05_run.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        return 0
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
