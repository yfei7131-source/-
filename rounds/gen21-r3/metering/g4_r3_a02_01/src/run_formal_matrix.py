"""PROJECT Ω — G4-R3-A02-01 (Section 6): Locked Formal Experiment Matrix Executor (E01–E08).

Locked BEFORE formal execution (Commit 2). Zero parameter tuning, zero resampling, and zero
selective deletion permitted once execution starts.

Fixed submissions:
- E01: 10 (2/12 ms short 3,200 iters, N0/N1 interleaved, seeds 101-105, warm)
- E02: 10 (4/20 ms short 3,200 iters, N0/N1 interleaved, seeds 101-105, warm)
- E03:  6 (2/12 ms stress 6,400,000 iters, N0/N1 interleaved, seeds 101-103, warm)
- E04:  6 (4/20 ms stress 6,400,000 iters, N0/N1 interleaved, seeds 101-103, warm)
- E05:  9 (3x3 counterexamples: op-limit/false-bound, non-coop/unsupported, corrupt ckpt)
- E06:  6 (2/12 ms cold-start short 3,200 iters, N0/N1 interleaved, seeds 101-103)
- E07:  3 (20/100 ms diagnostic reference N0 stress 6,400,000 iters, seeds 101-103, warm)
- E08: <=30 (checkpoint recovery continuation slices for all 6 E03/E04 N1 chains, <=6 slices/chain,
            including explicit cross-OS-process recovery on seed 102 chains)
Total submissions: <= 80. Runs exclusively under `/tmp/omega_v3_shared/heavy_bench.lock`.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
R3_DIR = SRC_DIR.parent
sys.path.insert(0, str(SRC_DIR))

import native_harness as nh

LOCK_PATH = Path("/tmp/omega_v3_shared/heavy_bench.lock")
HOLDER_PATH = Path("/tmp/omega_v3_shared/heavy_bench.holder")

# ============================================================================
# FROZEN PREREGISTERED PARAMETERS (LOCKED BEFORE FORMAL RUN)
# ============================================================================
SHORT_ITERS = 3_200
STRESS_ITERS = 6_400_000  # Calibrated by N0-only precheck (seed 901: 5.793 ms)

# Formal policy constants (UNCHANGED)
CPU_TOLERANCE_NS = 200_000
WALL_TOLERANCE_NS = 500_000
WATCHDOG_HEADROOM_MS = 0.0

# N1 principled internal parameters (fixed before formal run, never tuned on precheck)
N1_CHECK_STRIDE = 32_768
N1_HARD_MAX_OPS_PER_SLICE = 20_000_000
N1_COOP_RESERVE_CPU_NS = 500_000    # 0.50 ms internal reserve (formal watchdog_headroom_ms = 0.0!)
N1_COOP_RESERVE_WALL_NS = 1_500_000  # 1.50 ms internal wall reserve
E08_MAX_SLICES_PER_CHAIN = 6


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class CrashSafeJsonlSink:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            f.flush()
            os.fsync(f.fileno())
        self.count = 0

    def append(self, row: Dict[str, Any]) -> None:
        self.count += 1
        row = {"seq_idx": self.count, "timestamp_utc": _utc_now(), **row}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
            f.flush()
            os.fsync(f.fileno())


def _precompute_references() -> Dict[Tuple[int, int], str]:
    """Precompute ground-truth LCG outputs strictly BEFORE timed session starts."""
    refs: Dict[Tuple[int, int], str] = {}
    for seed in (101, 102, 103, 104, 105):
        refs[(seed, SHORT_ITERS)] = nh.expected_lcg_output(seed, SHORT_ITERS)
    for seed in (101, 102, 103):
        refs[(seed, STRESS_ITERS)] = nh.expected_lcg_output(seed, STRESS_ITERS)
    return refs


def _ensure_warm(sess: nh.NativeRunnerSession) -> None:
    if not sess.get_info().get("worker_alive"):
        sess.warm_start()


def _make_n1_kwargs() -> Dict[str, Any]:
    return dict(
        max_ops_per_slice=N1_HARD_MAX_OPS_PER_SLICE,
        declared_ops_per_slice=N1_HARD_MAX_OPS_PER_SLICE,
        check_stride=N1_CHECK_STRIDE,
        coop_reserve_cpu_ns=N1_COOP_RESERVE_CPU_NS,
        coop_reserve_wall_ns=N1_COOP_RESERVE_WALL_NS,
    )


def _make_n0_kwargs() -> Dict[str, Any]:
    return dict(
        max_ops_per_slice=0,
        declared_ops_per_slice=0,
        check_stride=0,
        coop_reserve_cpu_ns=0,
        coop_reserve_wall_ns=0,
    )


def main() -> None:
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    bin_path, bin_sha = nh.compile_native_runner()
    lock_json_p = R3_DIR / "DEPENDENCY_LOCK.json"
    if lock_json_p.is_file():
        dep_lock = json.loads(lock_json_p.read_text(encoding="utf-8"))
        exp_bin = dep_lock.get("native_build", {}).get("binary_sha256")
        if exp_bin and exp_bin != bin_sha:
            raise RuntimeError(f"Compiled binary SHA256 mismatch vs DEPENDENCY_LOCK: {bin_sha} != {exp_bin}")

    # Precompute references OUTSIDE timed session so parent CPU doesn't pollute timing
    refs = _precompute_references()

    raw_jsonl = R3_DIR / "data" / "formal_e01_e08_raw.jsonl"
    sink = CrashSafeJsonlSink(raw_jsonl)

    with open(LOCK_PATH, "w", encoding="utf-8") as lock_f:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
        HOLDER_PATH.write_text(
            f"BUSY agent=A02 pid={os.getpid()} utc_start={_utc_now()} task=g4_r3_a02_01_formal_matrix\n",
            encoding="utf-8",
        )
        exit_code = 0
        try:
            with nh.NativeRunnerSession(bin_path=bin_path, pin_cpu=True) as sess:
                sess.warm_start()
                e03_e04_chains: List[Dict[str, Any]] = []

                def _exec_and_log(
                    *,
                    block: str,
                    sub_id: str,
                    mode_name: str,
                    mode: int,
                    task_kind: int,
                    seed: int,
                    total_iters: int,
                    max_cpu_ns: int,
                    max_wall_ns: int,
                    extra_kw: Dict[str, Any],
                    expected_out: Optional[str] = None,
                    chain_id: Optional[str] = None,
                    slice_num: Optional[int] = None,
                    cross_process_resumed: bool = False,
                    e05_group: Optional[str] = None,
                ) -> Dict[str, Any]:
                    rec, obs = sess.run_episode(
                        episode_id=sub_id,
                        mode=mode,
                        task_kind=task_kind,
                        seed=seed,
                        total_iters=total_iters,
                        max_cpu_ns=max_cpu_ns,
                        max_wall_ns=max_wall_ns,
                        **extra_kw,
                    )
                    output_correct = (expected_out is not None and rec.get("output") == expected_out)
                    row = {
                        "block": block,
                        "episode_id": sub_id,
                        "arm": mode_name,
                        "seed": seed,
                        "total_iters": total_iters,
                        "budget_cpu_ns": max_cpu_ns,
                        "budget_wall_ns": max_wall_ns,
                        "expected_output": expected_out,
                        "output_correct": output_correct,
                        "chain_id": chain_id,
                        "slice_num": slice_num,
                        "cross_process_resumed": cross_process_resumed,
                        "e05_group": e05_group,
                        "runner_record": rec,
                        "indep_os_obs": obs,
                    }
                    sink.append(row)
                    return row

                # ---- E01: 2/12 ms short (3,200 iters), seeds 101-105, interleaved N0/N1 (10 submissions) ----
                for idx, seed in enumerate((101, 102, 103, 104, 105)):
                    order = ("N0", "N1") if (idx % 2 == 0) else ("N1", "N0")
                    for arm in order:
                        _ensure_warm(sess)
                        _exec_and_log(
                            block="E01",
                            sub_id=f"E01_{arm}_s{seed}",
                            mode_name=arm,
                            mode=nh.OMEGA_MODE_N0_PLAIN if arm == "N0" else nh.OMEGA_MODE_N1_BOUNDED,
                            task_kind=nh.OMEGA_TASK_LCG_V1,
                            seed=seed,
                            total_iters=SHORT_ITERS,
                            max_cpu_ns=2_000_000,
                            max_wall_ns=12_000_000,
                            extra_kw=_make_n0_kwargs() if arm == "N0" else _make_n1_kwargs(),
                            expected_out=refs[(seed, SHORT_ITERS)],
                        )

                # ---- E02: 4/20 ms short (3,200 iters), seeds 101-105, interleaved N1/N0 (10 submissions) ----
                for idx, seed in enumerate((101, 102, 103, 104, 105)):
                    order = ("N1", "N0") if (idx % 2 == 0) else ("N0", "N1")
                    for arm in order:
                        _ensure_warm(sess)
                        _exec_and_log(
                            block="E02",
                            sub_id=f"E02_{arm}_s{seed}",
                            mode_name=arm,
                            mode=nh.OMEGA_MODE_N0_PLAIN if arm == "N0" else nh.OMEGA_MODE_N1_BOUNDED,
                            task_kind=nh.OMEGA_TASK_LCG_V1,
                            seed=seed,
                            total_iters=SHORT_ITERS,
                            max_cpu_ns=4_000_000,
                            max_wall_ns=20_000_000,
                            extra_kw=_make_n0_kwargs() if arm == "N0" else _make_n1_kwargs(),
                            expected_out=refs[(seed, SHORT_ITERS)],
                        )

                # ---- E03: 2/12 ms stress (6,400,000 iters), seeds 101-103, interleaved N0/N1 (6 submissions) ----
                for idx, seed in enumerate((101, 102, 103)):
                    order = ("N0", "N1") if (idx % 2 == 0) else ("N1", "N0")
                    for arm in order:
                        _ensure_warm(sess)
                        cid = f"CHAIN_E03_s{seed}" if arm == "N1" else None
                        row = _exec_and_log(
                            block="E03",
                            sub_id=f"E03_{arm}_s{seed}",
                            mode_name=arm,
                            mode=nh.OMEGA_MODE_N0_PLAIN if arm == "N0" else nh.OMEGA_MODE_N1_BOUNDED,
                            task_kind=nh.OMEGA_TASK_LCG_V1,
                            seed=seed,
                            total_iters=STRESS_ITERS,
                            max_cpu_ns=2_000_000,
                            max_wall_ns=12_000_000,
                            extra_kw=_make_n0_kwargs() if arm == "N0" else _make_n1_kwargs(),
                            expected_out=refs[(seed, STRESS_ITERS)],
                            chain_id=cid,
                            slice_num=1 if arm == "N1" else None,
                        )
                        if arm == "N1":
                            e03_e04_chains.append({
                                "chain_id": cid,
                                "origin_block": "E03",
                                "seed": seed,
                                "max_cpu_ns": 2_000_000,
                                "max_wall_ns": 12_000_000,
                                "initial_row": row,
                                "force_cross_process_at_slice2": (seed == 102),
                            })

                # ---- E04: 4/20 ms stress (6,400,000 iters), seeds 101-103, interleaved N1/N0 (6 submissions) ----
                for idx, seed in enumerate((101, 102, 103)):
                    order = ("N1", "N0") if (idx % 2 == 0) else ("N0", "N1")
                    for arm in order:
                        _ensure_warm(sess)
                        cid = f"CHAIN_E04_s{seed}" if arm == "N1" else None
                        row = _exec_and_log(
                            block="E04",
                            sub_id=f"E04_{arm}_s{seed}",
                            mode_name=arm,
                            mode=nh.OMEGA_MODE_N0_PLAIN if arm == "N0" else nh.OMEGA_MODE_N1_BOUNDED,
                            task_kind=nh.OMEGA_TASK_LCG_V1,
                            seed=seed,
                            total_iters=STRESS_ITERS,
                            max_cpu_ns=4_000_000,
                            max_wall_ns=20_000_000,
                            extra_kw=_make_n0_kwargs() if arm == "N0" else _make_n1_kwargs(),
                            expected_out=refs[(seed, STRESS_ITERS)],
                            chain_id=cid,
                            slice_num=1 if arm == "N1" else None,
                        )
                        if arm == "N1":
                            e03_e04_chains.append({
                                "chain_id": cid,
                                "origin_block": "E04",
                                "seed": seed,
                                "max_cpu_ns": 4_000_000,
                                "max_wall_ns": 20_000_000,
                                "initial_row": row,
                                "force_cross_process_at_slice2": (seed == 102),
                            })

                # ---- E05: 9 Counterexamples (3 groups x 3) ----
                # Ensure no worker active before upfront-rejection checks to verify zero worker spawned!
                sess.retire_worker()
                # Group 1: Exceeds op limit or false upper-bound declaration (3)
                _exec_and_log(
                    block="E05", sub_id="E05_G1_1_over_hard_op_cap", mode_name="N1",
                    mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_LCG_V1,
                    seed=101, total_iters=100_000, max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
                    extra_kw=dict(max_ops_per_slice=50_000_000, declared_ops_per_slice=50_000_000,
                                  check_stride=N1_CHECK_STRIDE, coop_reserve_cpu_ns=N1_COOP_RESERVE_CPU_NS,
                                  coop_reserve_wall_ns=N1_COOP_RESERVE_WALL_NS, observe_live_os=False),
                    e05_group="G1_OP_LIMIT_OR_FALSE_BOUND",
                )
                _exec_and_log(
                    block="E05", sub_id="E05_G1_2_false_declared_bound", mode_name="N1",
                    mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_LCG_V1,
                    seed=102, total_iters=500_000, max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
                    extra_kw=dict(max_ops_per_slice=500_000, declared_ops_per_slice=100,
                                  check_stride=N1_CHECK_STRIDE, coop_reserve_cpu_ns=N1_COOP_RESERVE_CPU_NS,
                                  coop_reserve_wall_ns=N1_COOP_RESERVE_WALL_NS, observe_live_os=False),
                    e05_group="G1_OP_LIMIT_OR_FALSE_BOUND",
                )
                _ensure_warm(sess)
                _exec_and_log(
                    block="E05", sub_id="E05_G1_3_enforced_op_cap_10k", mode_name="N1",
                    mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_LCG_V1,
                    seed=103, total_iters=500_000, max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
                    extra_kw=dict(max_ops_per_slice=10_000, declared_ops_per_slice=10_000,
                                  check_stride=1000, coop_reserve_cpu_ns=N1_COOP_RESERVE_CPU_NS,
                                  coop_reserve_wall_ns=N1_COOP_RESERVE_WALL_NS),
                    e05_group="G1_OP_LIMIT_OR_FALSE_BOUND",
                )

                # Group 2: Unsupported or non-cooperative B-class requests (3)
                sess.retire_worker()
                _exec_and_log(
                    block="E05", sub_id="E05_G2_1_unsupported_task_999", mode_name="N1",
                    mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_UNSUPPORTED,
                    seed=101, total_iters=1000, max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
                    extra_kw=dict(**_make_n1_kwargs(), observe_live_os=False),
                    e05_group="G2_NONCOOP_OR_UNSUPPORTED",
                )
                _ensure_warm(sess)
                _exec_and_log(
                    block="E05", sub_id="E05_G2_2_noncoop_spin_bclass", mode_name="N1",
                    mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_NONCOOP_SPIN,
                    seed=102, total_iters=1000, max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
                    extra_kw=_make_n1_kwargs(),
                    e05_group="G2_NONCOOP_OR_UNSUPPORTED",
                )
                _ensure_warm(sess)
                _exec_and_log(
                    block="E05", sub_id="E05_G2_3_fork_escape_setsid_bclass", mode_name="N1",
                    mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_FORK_ESCAPE,
                    seed=103, total_iters=1000, max_cpu_ns=4_000_000, max_wall_ns=20_000_000,
                    extra_kw=_make_n1_kwargs(),
                    e05_group="G2_NONCOOP_OR_UNSUPPORTED",
                )

                # Group 3: Illegal or corrupt resume state (3) — no worker spawned!
                sess.retire_worker()
                valid_sample = nh.encode_checkpoint_hex(
                    seed=101, total_iters=STRESS_ITERS, completed_iters=100_000, state_x=123456, slice_index=1
                )
                bitflip_b = bytearray.fromhex(valid_sample)
                bitflip_b[32] ^= 0xAA
                bad_ckpt_cases = [
                    ("E05_G3_1_bitflip_checksum", bitflip_b.hex(), 101),
                    (
                        "E05_G3_2_wrong_schema_ver",
                        nh.encode_checkpoint_hex(
                            schema_version=99, seed=102, total_iters=STRESS_ITERS,
                            completed_iters=100_000, state_x=123456, slice_index=1
                        ),
                        102,
                    ),
                    (
                        "E05_G3_3_completed_ge_total",
                        nh.encode_checkpoint_hex(
                            seed=103, total_iters=STRESS_ITERS,
                            completed_iters=STRESS_ITERS, state_x=123456, slice_index=1
                        ),
                        103,
                    ),
                ]
                for sid, ck_hex, sd in bad_ckpt_cases:
                    _exec_and_log(
                        block="E05", sub_id=sid, mode_name="N1",
                        mode=nh.OMEGA_MODE_N1_BOUNDED, task_kind=nh.OMEGA_TASK_LCG_V1,
                        seed=sd, total_iters=STRESS_ITERS, max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
                        extra_kw=dict(**_make_n1_kwargs(), checkpoint_hex=ck_hex, observe_live_os=False),
                        e05_group="G3_CORRUPT_CHECKPOINT",
                    )

                # ---- E06: 2/12 ms cold-start short (3,200 iters), seeds 101-103, interleaved N0/N1 (6 submissions) ----
                sess.retire_worker()
                for idx, seed in enumerate((101, 102, 103)):
                    order = ("N0", "N1") if (idx % 2 == 0) else ("N1", "N0")
                    for arm in order:
                        kw = _make_n0_kwargs() if arm == "N0" else _make_n1_kwargs()
                        kw["force_fresh"] = True
                        kw["force_retire_after"] = True
                        _exec_and_log(
                            block="E06",
                            sub_id=f"E06_{arm}_cold_s{seed}",
                            mode_name=arm,
                            mode=nh.OMEGA_MODE_N0_PLAIN if arm == "N0" else nh.OMEGA_MODE_N1_BOUNDED,
                            task_kind=nh.OMEGA_TASK_LCG_V1,
                            seed=seed,
                            total_iters=SHORT_ITERS,
                            max_cpu_ns=2_000_000,
                            max_wall_ns=12_000_000,
                            extra_kw=kw,
                            expected_out=refs[(seed, SHORT_ITERS)],
                        )

                # ---- E07: N0 full stress reference (6,400,000 iters), 20/100 ms diagnostic cap (3 submissions) ----
                for seed in (101, 102, 103):
                    _ensure_warm(sess)
                    _exec_and_log(
                        block="E07",
                        sub_id=f"E07_N0_ref_s{seed}",
                        mode_name="N0",
                        mode=nh.OMEGA_MODE_N0_PLAIN,
                        task_kind=nh.OMEGA_TASK_LCG_V1,
                        seed=seed,
                        total_iters=STRESS_ITERS,
                        max_cpu_ns=20_000_000,
                        max_wall_ns=100_000_000,
                        extra_kw=_make_n0_kwargs(),
                        expected_out=refs[(seed, STRESS_ITERS)],
                    )

                assert sink.count == 50, f"Expected exactly 50 fixed submissions E01-E07, got {sink.count}"

                # ---- E08: Mandatory Checkpoint Recovery Chains for all 6 E03/E04 N1 stress tasks (<=30 new submissions) ----
                for ch in e03_e04_chains:
                    cur_rec = ch["initial_row"]["runner_record"]
                    slice_num = 1
                    while (
                        cur_rec.get("status") == "COOP_BUDGET_PAUSED"
                        and cur_rec.get("has_checkpoint") is True
                        and slice_num < E08_MAX_SLICES_PER_CHAIN
                    ):
                        slice_num += 1
                        cross_proc = False
                        if slice_num == 2 and ch["force_cross_process_at_slice2"]:
                            # Explicitly retire worker & spawn brand-new OS PID to verify cross-process recovery!
                            sess.retire_worker()
                            sess.warm_start()
                            cross_proc = True
                        else:
                            _ensure_warm(sess)

                        kw = _make_n1_kwargs()
                        kw["checkpoint_hex"] = cur_rec["checkpoint_hex"]
                        next_row = _exec_and_log(
                            block="E08",
                            sub_id=f"E08_{ch['origin_block']}_s{ch['seed']}_slice{slice_num}",
                            mode_name="N1",
                            mode=nh.OMEGA_MODE_N1_BOUNDED,
                            task_kind=nh.OMEGA_TASK_LCG_V1,
                            seed=ch["seed"],
                            total_iters=STRESS_ITERS,
                            max_cpu_ns=ch["max_cpu_ns"],
                            max_wall_ns=ch["max_wall_ns"],
                            extra_kw=kw,
                            expected_out=refs[(ch["seed"], STRESS_ITERS)],
                            chain_id=ch["chain_id"],
                            slice_num=slice_num,
                            cross_process_resumed=cross_proc,
                        )
                        cur_rec = next_row["runner_record"]

            # Save final session lifecycle & independent OS observer reconciliation
            residual_cgs = sess.observer.count_cgroup_subprocs(sess.cg_root, prefix=f"nw_{sess.controller_pid}_")
            session_meta = {
                "timestamp_utc": _utc_now(),
                "bin_sha256": bin_sha,
                "delegation_method": sess.delegation_method,
                "dbus_init_cpu_ns": sess.dbus_init_cpu_ns,
                "dbus_init_wall_ns": sess.dbus_init_wall_ns,
                "controller_pid": sess.controller_pid,
                "delegated_controllers": sess.info.get("delegated_controllers"),
                "cpuset_enforced": sess.info.get("cpuset_enforced"),
                "total_formal_submissions": sink.count,
                "wait4_controller_tree_cpu_ns": sess.wait4_controller_tree_cpu_ns,
                "independent_observer_overhead_cpu_ns": sess.observer.observer_self_cpu_ns,
                "residual_cgroups_after_close": residual_cgs,
                "lifecycle_summary": sess.final_lifecycle,
            }
            meta_p = R3_DIR / "data" / "formal_session_lifecycle.json"
            meta_p.write_text(json.dumps(session_meta, indent=2) + "\n", encoding="utf-8")
            print(
                f"[DONE] Formal matrix completed: total_submissions={sink.count} (<=80), "
                f"lifecycle={sess.final_lifecycle.get('lifecycle_completeness_status')}, "
                f"residual_cgroups={residual_cgs}, wait4_tree_ns={sess.wait4_controller_tree_cpu_ns}"
            )
        except Exception:
            exit_code = 1
            raise
        finally:
            HOLDER_PATH.write_text(
                f"IDLE last_agent=A02 pid={os.getpid()} utc_end={_utc_now()} exit_code={exit_code} task=g4_r3_a02_01_formal_matrix\n",
                encoding="utf-8",
            )
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)


if __name__ == "__main__":
    main()
