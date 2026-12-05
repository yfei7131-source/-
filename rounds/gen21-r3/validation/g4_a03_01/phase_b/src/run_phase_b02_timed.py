"""PROJECT Ω / G4-A03-01 / Phase B-02 (A03): Version-Mapped, Exclusive-Lock Timed Resource Control Harness.

Fixes all GPT Phase B-00 static audit findings while preserving 100% of frozen Phase A thresholds & denominators:
1. Per-arm version mapping via `g4_phase_b_adapter.py`: BASE loads original `rt_p01/src/persistent_worker_runtime.py`;
   R1a & R1b load their distinct locked `g4_r1/rt_p01_candidate/persistent_worker_runtime.py` blobs.
2. Live persistent-worker independent OS observer (`observe_persistent_episode()`): captures independent
   kernel live-PID CPU clock (`clock_getcpuclockid`), independent read-only `cpu.stat` open, `CLOCK_PROCESS_CPUTIME_ID`,
   `CLOCK_MONOTONIC`, and `RUSAGE_CHILDREN` (NEVER misinterpreting unreaped live worker `RUSAGE_CHILDREN == 0` as 0 CPU!),
   PLUS block-level post-`close()` `RUSAGE_CHILDREN + CLOCK_PROCESS_CPUTIME_ID` reconciliation against
   `sum(combined_cpu_ns) + runtime_lifecycle.total_worker_lifecycle_cpu_ns`.
3. Enforces exclusive non-blocking `fcntl.flock(LOCK_EX | LOCK_NB)` on `/tmp/omega_v3_shared/heavy_bench.lock`,
   explicit `--phase-b-authorized` + locked `PHASE_B_DEPENDENCY_LOCK.json` verification, subprocess authorization token,
   immediate per-episode `flush() + os.fsync()` JSONL/CSV persistence, and crash exception evidence preservation.
4. Runs exact frozen `3 x 84 = 252` episodes (`28` fixed warm production denom per arm) PLUS separately tagged
   `B_SUPP_DELAYED_BURST` (`3/arm = 9` episodes, strictly excluded from the `252` & `28` denominators).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import fcntl
import json
import os
import secrets
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_PB_SRC = Path(__file__).resolve().parent
_G4_SRC = _PB_SRC.parents[1] / "src"
for p in (str(_PB_SRC), str(_G4_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from g4_phase_b_adapter import (
    list_residual_worker_cgroups,
    load_phase_b_lock,
    observe_persistent_episode,
    read_rusage_children_ns,
    read_self_cgroup_path,
    verify_all_three_arms_distinct,
    verify_and_load_arm_modules,
)
from run_g4_a03_01_phase_b import (
    CPU_TOLERANCE_MS,
    FIXED_PRODUCTION_DENOMINATOR_PER_ARM,
    LEARN_CALIB_CPU_MS,
    MAX_OUTPUT_BYTES,
    PARETO_BUDGETS,
    PHASE_B_MATRIX_SPEC,
    RLIMIT_AS_MB,
    TOTAL_FIXED_EPISODES_PER_ARM,
    WALL_TOLERANCE_MS,
    WATCHDOG_HEADROOM_MS,
    atomic_write_json,
    canary_check_clean_env,
)

AUTH_ENV_KEY = "OMEGA_A03_PHASE_B_WORKER_TOKEN"

CSV_FIELDNAMES = [
    "seq_idx",
    "timestamp_utc",
    "arm",
    "commit_sha",
    "in_frozen_252_denom",
    "block",
    "case_id",
    "trial",
    "role",
    "episode_id",
    "execution_mode",
    "is_cold_start",
    "worker_reused",
    "worker_recycled_after_episode",
    "budget_cpu_ms",
    "budget_wall_ms",
    "outcome_class",
    "termination_reason",
    "hard_killed",
    "measured_cpu_ns",
    "parent_monitor_cpu_ns",
    "combined_cpu_ns",
    "measured_wall_ns",
    "ipc_send_cpu_ns",
    "attributed_spawn_cpu_ns",
    "attributed_teardown_cpu_ns",
    "episode_total_with_lifecycle_cpu_ns",
    "trigger_observed_combined_cpu_ns",
    "trigger_overshoot_ms",
    "post_trigger_tail_ms",
    "final_excess_ms",
    "termination_latency_ns",
    "poll_iterations",
    "combined_strict_cpu_overrun",
    "combined_tolerance_cpu_overrun",
    "tolerance_wall_overrun",
    "output_byte_overrun",
    "live_worker_unreaped",
    "indep_self_cpu_ns",
    "indep_reaped_children_rusage_ns",
    "indep_live_pid_clock_delta_ns",
    "indep_cgroup_stat_delta_ns",
    "per_ep_indep_worker_cpu_ns",
    "per_ep_indep_worker_source",
    "indep_wall_ns",
    "observer_wrapper_gap_wall_ns",
    "cgroup_procs_remaining_after_cleanup",
    "state_audit_passed",
]


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def delayed_burst_after_8ms_sleep() -> Dict[str, Any]:
    """Top-level picklable supplemental diagnostic: sleep 8 ms, then spin continuously."""
    time.sleep(0.008)
    x = 1
    while True:
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


class PersistentCsvJsonlSink:
    def __init__(self, jsonl_path: Path, csv_path: Path) -> None:
        self.jsonl_path = jsonl_path
        self.csv_path = csv_path
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.jsonl_path, "w", encoding="utf-8") as jf:
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "w", encoding="utf-8", newline="") as cf:
            csv.DictWriter(cf, fieldnames=CSV_FIELDNAMES).writeheader()
            cf.flush()
            os.fsync(cf.fileno())
        self.seq = 0

    def append(self, raw_entry: Dict[str, Any], csv_row: Dict[str, Any]) -> None:
        self.seq += 1
        raw_entry["seq_idx"] = self.seq
        csv_row["seq_idx"] = self.seq
        with open(self.jsonl_path, "a", encoding="utf-8") as jf:
            jf.write(json.dumps(raw_entry, ensure_ascii=False) + "\n")
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "a", encoding="utf-8", newline="") as cf:
            csv.DictWriter(cf, fieldnames=CSV_FIELDNAMES).writerow(csv_row)
            cf.flush()
            os.fsync(cf.fileno())


def _make_row(
    arm: str,
    commit_sha: str,
    in_frozen_252: bool,
    block: str,
    case_id: str,
    trial: int,
    role: str,
    ts_utc: str,
    rec_d: Dict[str, Any],
    obs_d: Dict[str, Any],
    poll_iters: Optional[int],
) -> Dict[str, Any]:
    b_cpu = rec_d.get("budget_cpu_ms")
    b_ns = int(round(float(b_cpu) * 1_000_000.0)) if b_cpu is not None else None
    comb_ns = int(rec_d["combined_cpu_ns"])
    trig_comb = rec_d.get("trigger_observed_combined_cpu_ns")
    return {
        "seq_idx": 0,
        "timestamp_utc": ts_utc,
        "arm": arm,
        "commit_sha": commit_sha,
        "in_frozen_252_denom": in_frozen_252,
        "block": block,
        "case_id": case_id,
        "trial": trial,
        "role": role,
        "episode_id": rec_d["episode_id"],
        "execution_mode": rec_d["execution_mode"],
        "is_cold_start": rec_d["is_cold_start"],
        "worker_reused": rec_d["worker_reused"],
        "worker_recycled_after_episode": rec_d["worker_recycled_after_episode"],
        "budget_cpu_ms": rec_d["budget_cpu_ms"],
        "budget_wall_ms": rec_d["budget_wall_ms"],
        "outcome_class": rec_d["outcome_class"],
        "termination_reason": rec_d["termination_reason"],
        "hard_killed": rec_d["hard_killed"],
        "measured_cpu_ns": rec_d["measured_cpu_ns"],
        "parent_monitor_cpu_ns": rec_d["parent_monitor_cpu_ns"],
        "combined_cpu_ns": comb_ns,
        "measured_wall_ns": rec_d["measured_wall_ns"],
        "ipc_send_cpu_ns": rec_d["ipc_send_cpu_ns"],
        "attributed_spawn_cpu_ns": rec_d["attributed_spawn_cpu_ns"],
        "attributed_teardown_cpu_ns": rec_d["attributed_teardown_cpu_ns"],
        "episode_total_with_lifecycle_cpu_ns": rec_d["episode_total_with_lifecycle_cpu_ns"],
        "trigger_observed_combined_cpu_ns": trig_comb,
        "trigger_overshoot_ms": round((int(trig_comb) - b_ns) / 1e6, 6) if (trig_comb is not None and b_ns is not None) else None,
        "post_trigger_tail_ms": round((comb_ns - int(trig_comb)) / 1e6, 6) if trig_comb is not None else None,
        "final_excess_ms": round((comb_ns - b_ns) / 1e6, 6) if b_ns is not None else None,
        "termination_latency_ns": rec_d["termination_latency_ns"],
        "poll_iterations": poll_iters,
        "combined_strict_cpu_overrun": rec_d["combined_strict_cpu_overrun"],
        "combined_tolerance_cpu_overrun": rec_d["combined_tolerance_cpu_overrun"],
        "tolerance_wall_overrun": rec_d["tolerance_wall_overrun"],
        "output_byte_overrun": rec_d["output_byte_overrun"],
        "live_worker_unreaped": obs_d["live_worker_unreaped"],
        "indep_self_cpu_ns": obs_d["indep_self_cpu_ns"],
        "indep_reaped_children_rusage_ns": obs_d["indep_reaped_children_rusage_ns"],
        "indep_live_pid_clock_delta_ns": obs_d["indep_live_pid_clock_delta_ns"],
        "indep_cgroup_stat_delta_ns": obs_d["indep_cgroup_stat_delta_ns"],
        "per_ep_indep_worker_cpu_ns": obs_d["per_ep_indep_worker_cpu_ns"],
        "per_ep_indep_worker_source": obs_d["per_ep_indep_worker_source"],
        "indep_wall_ns": obs_d["indep_wall_ns"],
        "observer_wrapper_gap_wall_ns": obs_d["indep_wall_ns"] - int(rec_d["measured_wall_ns"]),
        "cgroup_procs_remaining_after_cleanup": rec_d["cgroup_procs_remaining_after_cleanup"],
        "state_audit_passed": rec_d["state_audit_passed"],
    }


def _reconcile_block_os(
    block_ru0: int,
    block_clk0: int,
    block_wall0: int,
    ledger_sum: Dict[str, Any],
    cg_root: Optional[str],
) -> Dict[str, Any]:
    """Post-close block-level kernel RUSAGE_CHILDREN + CLOCK_PROCESS_CPUTIME_ID reconciliation."""
    block_wall1 = time.perf_counter_ns()
    block_clk1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    block_ru1 = read_rusage_children_ns()

    indep_block_children_ns = max(0, block_ru1 - block_ru0)
    indep_block_self_ns = max(0, block_clk1 - block_clk0)
    indep_block_total_cpu_ns = indep_block_children_ns + indep_block_self_ns
    indep_block_wall_ns = max(0, block_wall1 - block_wall0)

    g = ledger_sum["global_all_episodes"]
    lc = ledger_sum["runtime_lifecycle"]
    a02_ep_comb_ns = int(g["total_combined_cpu_ns"])
    a02_lc_ns = int(lc["total_worker_lifecycle_cpu_ns"])
    a02_total_accounted_ns = a02_ep_comb_ns + a02_lc_ns
    residual_cgs = list_residual_worker_cgroups(cg_root)

    return {
        "indep_block_children_rusage_ns": indep_block_children_ns,
        "indep_block_self_cpu_ns": indep_block_self_ns,
        "indep_block_total_cpu_ns": indep_block_total_cpu_ns,
        "indep_block_wall_ns": indep_block_wall_ns,
        "a02_ep_combined_cpu_ns": a02_ep_comb_ns,
        "a02_lifecycle_cpu_ns": a02_lc_ns,
        "a02_total_accounted_cpu_ns": a02_total_accounted_ns,
        "observer_plus_unaccounted_gap_ns": indep_block_total_cpu_ns - a02_total_accounted_ns,
        "observer_plus_unaccounted_gap_ms": round((indep_block_total_cpu_ns - a02_total_accounted_ns) / 1e6, 4),
        "a02_to_indep_ratio": round(a02_total_accounted_ns / max(1, indep_block_total_cpu_ns), 4),
        "residual_worker_cgroups": residual_cgs,
    }


def _arm_worker_main(arm: str, arm_root: Path, lock_json: Path, out_dir: Path, out_json: Path) -> int:
    if not os.environ.get(AUTH_ENV_KEY):
        print("BLOCKED: Unauthorized direct arm-worker invocation.", file=sys.stderr)
        return 3

    lock_data = load_phase_b_lock(lock_json)
    sink = PersistentCsvJsonlSink(
        jsonl_path=out_dir / f"phase_b_{arm}_episodes_raw.jsonl",
        csv_path=out_dir / f"phase_b_{arm}_episodes.csv",
    )
    ckpt_dir = out_dir / "checkpoints" / arm
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    try:
        import numpy as _np  # preload production host working set

        _, rt, prov = verify_and_load_arm_modules(arm, arm_root, lock_data, tag_suffix="b02_arm")
        commit_sha = prov["commit_sha"]
        block_summaries: Dict[str, Any] = {}

        def _mk_budget(c_ms: float, w_ms: float) -> Any:
            return rt.EpisodeBudgetSpec(
                max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=MAX_OUTPUT_BYTES,
                cpu_tolerance_ms=CPU_TOLERANCE_MS, wall_tolerance_ms=WALL_TOLERANCE_MS,
                rlimit_as_mb=RLIMIT_AS_MB, watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
            )

        def _emit(in_252: bool, block: str, case_id: str, trial: int, role: str, rec: Any, obs: Dict[str, Any], runtime: Any) -> Dict[str, Any]:
            rec_d = rec.to_dict()
            poll_iters = getattr(runtime, "last_episode_poll_iterations", None)
            ts = _utc_now()
            row = _make_row(arm, commit_sha, in_252, block, case_id, trial, role, ts, rec_d, obs, poll_iters)
            sink.append(
                {
                    "timestamp_utc": ts, "arm": arm, "commit_sha": commit_sha, "in_frozen_252_denom": in_252,
                    "block": block, "case_id": case_id, "trial": trial, "role": role,
                    "poll_iterations": poll_iters, "a02_record": rec_d, "os_observer": obs,
                },
                row,
            )
            return rec_d

        # --- Block B1.1: Warm Pareto Production (28 fixed denominator) ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b11 = rt.RtP01Ledger(run_label=f"{arm}_B1_1_warm_pareto", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            runtime.warm_start(reason="B1_1_EXPLICIT_WARM_START")
            for c_ms, w_ms in PARETO_BUDGETS:
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(5):
                    cid = f"b11_warm_zero_c{int(c_ms)}_w{int(w_ms)}"
                    rec, obs = observe_persistent_episode(
                        runtime, lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe("FAST_OK", b, episode_id=i, category=cid, expected_output="42\n")
                    )
                    led_b11.record(rec)
                    _emit(True, "B1_1", cid, rep, "PRODUCTION_BUDGET", rec, obs, runtime)
            bud2 = _mk_budget(2.0, 8.0)
            for rep in range(3):
                cid = "b11_warm_burn1ms_c2_w8"
                rec, obs = observe_persistent_episode(
                    runtime, lambda i=f"{arm}_{cid}_{rep}": runtime.run_probe("BURN_CPU_MS", bud2, episode_id=i, category=cid, probe_params={"burn_cpu_ms": 1.0}, expected_output="42\n")
                )
                led_b11.record(rec)
                _emit(True, "B1_1", cid, rep, "PRODUCTION_BUDGET", rec, obs, runtime)
        sum_b11 = led_b11.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B1_1"] = {"ledger": sum_b11, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b11, cg_root)}
        atomic_write_json(ckpt_dir / "block_B1_1.json", block_summaries["B1_1"])

        # --- Block B1.3: Amortization Ladder N=10 at 2/8 ms ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b13 = rt.RtP01Ledger(run_label=f"{arm}_B1_3_ladder_n10", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            bud2 = _mk_budget(2.0, 8.0)
            for rep in range(10):
                cid = "b13_ladder_c2_w8"
                rec, obs = observe_persistent_episode(
                    runtime, lambda i=f"{arm}_{cid}_{rep}": runtime.run_probe("FAST_OK", bud2, episode_id=i, category=cid, expected_output="42\n")
                )
                led_b13.record(rec)
                _emit(True, "B1_3", cid, rep, "DIAGNOSTIC_LIFECYCLE", rec, obs, runtime)
        sum_b13 = led_b13.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B1_3"] = {"ledger": sum_b13, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b13, cg_root)}
        atomic_write_json(ckpt_dir / "block_B1_3.json", block_summaries["B1_3"])

        # --- Block B2.1: Pure-Spin Tail & Slice Starvation (CWD-015 + CWD-016) ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b21 = rt.RtP01Ledger(run_label=f"{arm}_B2_1_tail_spin", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            for c_ms, w_ms in ((2.0, 60.0), (4.0, 60.0), (8.0, 60.0), (20.0, 60.0)):
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(3):
                    cid = f"b21_tail_spin_c{int(c_ms)}_w{int(w_ms)}"
                    rec, obs = observe_persistent_episode(
                        runtime, lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe("INFINITE_CPU", b, episode_id=i, category=cid)
                    )
                    led_b21.record(rec)
                    _emit(True, "B2_1", cid, rep, "DIAGNOSTIC_TAIL", rec, obs, runtime)
        sum_b21 = led_b21.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B2_1"] = {"ledger": sum_b21, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b21, cg_root)}
        atomic_write_json(ckpt_dir / "block_B2_1.json", block_summaries["B2_1"])

        # --- Block B2.2: Adversarial Descendants & Escaped Daemon Containment ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b22 = rt.RtP01Ledger(run_label=f"{arm}_B2_2_adversarial", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            for pname, params, c_ms, w_ms in PHASE_B_MATRIX_SPEC["B2_2_adversarial_lifecycle"]["probes"]:
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(2):
                    cid = f"b22_{pname.lower()}_c{int(c_ms)}_w{int(w_ms)}"
                    rec, obs = observe_persistent_episode(
                        runtime, lambda pn=pname, pr=params, b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe(pn, b, episode_id=i, category=cid, probe_params=pr)
                    )
                    led_b22.record(rec)
                    _emit(True, "B2_2", cid, rep, "ADVERSARIAL_CONTROL", rec, obs, runtime)
        sum_b22 = led_b22.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B2_2"] = {"ledger": sum_b22, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b22, cg_root)}
        atomic_write_json(ckpt_dir / "block_B2_2.json", block_summaries["B2_2"])

        # --- Block B3.1: Sleep-Kill Polling (CWD-028 / R1b Delta Target) ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b31 = rt.RtP01Ledger(run_label=f"{arm}_B3_1_sleep_kill", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            for c_ms, w_ms in ((5.0, 25.0), (20.0, 10.0), (20.0, 40.0)):
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(2):
                    cid = f"b31_sleep_kill_c{int(c_ms)}_w{int(w_ms)}"
                    rec, obs = observe_persistent_episode(
                        runtime, lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe("SLEEP_STALL", b, episode_id=i, category=cid, probe_params={"sleep_s": 5.0})
                    )
                    led_b31.record(rec)
                    _emit(True, "B3_1", cid, rep, "DIAGNOSTIC_SLEEP", rec, obs, runtime)
        sum_b31 = led_b31.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B3_1"] = {"ledger": sum_b31, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b31, cg_root)}
        atomic_write_json(ckpt_dir / "block_B3_1.json", block_summaries["B3_1"])

        # --- Block B3.2: Dirty Recycle + Clean Canary Leak Check ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b32 = rt.RtP01Ledger(run_label=f"{arm}_B3_2_dirty_recycle", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            bud4 = _mk_budget(4.0, 12.0)
            for rep in range(2):
                for cid, call_fn in [
                    ("b32_pollute_env", lambda i=f"{arm}_b32_pollute_env_{rep}": runtime.run_probe("POLLUTE_ENV", bud4, episode_id=i, category="b32_pollute_env", expected_output="42\n")),
                    ("b32_canary_env", lambda i=f"{arm}_b32_canary_env_{rep}": runtime.run_callable(canary_check_clean_env, bud4, episode_id=i, category="b32_canary_env", expected_output="CLEAN\n")),
                    ("b32_leak_fd", lambda i=f"{arm}_b32_leak_fd_{rep}": runtime.run_probe("LEAK_FD", bud4, episode_id=i, category="b32_leak_fd", expected_output="42\n")),
                    ("b32_exception", lambda i=f"{arm}_b32_exception_{rep}": runtime.run_probe("UNHANDLED_EXCEPTION", bud4, episode_id=i, category="b32_exception", probe_params={"burn_cpu_ms": 0.8}, expected_output="42\n")),
                ]:
                    rec, obs = observe_persistent_episode(runtime, call_fn)
                    led_b32.record(rec)
                    _emit(True, "B3_2", cid, rep, "DIAGNOSTIC_RECYCLE", rec, obs, runtime)
        sum_b32 = led_b32.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B3_2"] = {"ledger": sum_b32, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b32, cg_root)}
        atomic_write_json(ckpt_dir / "block_B3_2.json", block_summaries["B3_2"])

        # --- Block B3.3: Mixed Full-Lifecycle Ledger (N=6, learn=64.8 ms) ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_b33 = rt.RtP01Ledger(run_label=f"{arm}_B3_3_mixed_ledger", learn_calib_cpu_ms=LEARN_CALIB_CPU_MS)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            bud4 = _mk_budget(4.0, 12.0)
            mixed_specs = [
                ("ok", "FAST_OK", {}, "D05_Solvable", "42\n", False),
                ("wrong", "FAST_OK", {}, "D05_Solvable", "99\n", False),
                ("abstain", "UNIDENTIFIABLE_ABSTAIN", {"burn_cpu_ms": 0.05}, "D05_Solvable", "42\n", False),
                ("crash", "UNHANDLED_EXCEPTION", {"burn_cpu_ms": 0.8}, "D05_Solvable", "42\n", False),
                ("hardkill", "INFINITE_CPU", {}, "D05_Solvable", "42\n", False),
                ("b7_delayed", "UNIDENTIFIABLE_ABSTAIN", {"burn_cpu_ms": 1.0}, "B7_Unidentifiable_And_Adversarial", None, True),
            ]
            for idx, (tag, pname, params, cat, exp_out, is_unid) in enumerate(mixed_specs):
                rec, obs = observe_persistent_episode(
                    runtime,
                    lambda pn=pname, pr=params, c=cat, eo=exp_out, iu=is_unid, i=f"{arm}_b33_{idx}_{tag}": runtime.run_probe(
                        pn, bud4, episode_id=i, category=c, probe_params=pr, expected_output=eo, is_unidentifiable=iu, seed=42
                    ),
                )
                led_b33.record(rec)
                _emit(True, "B3_3", f"b33_{tag}", idx, "AUDIT_LEDGER", rec, obs, runtime)
        sum_b33 = led_b33.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B3_3"] = {"ledger": sum_b33, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_b33, cg_root)}
        atomic_write_json(ckpt_dir / "block_B3_3.json", block_summaries["B3_3"])

        # --- Supplemental Block B_SUPP_DELAYED_BURST (3/arm, STRICTLY EXCLUDED from frozen 252 denominator!) ---
        b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        led_supp = rt.RtP01Ledger(run_label=f"{arm}_B_SUPP_delayed_burst", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            bud_db = _mk_budget(4.0, 30.0)
            for rep in range(3):
                cid = "bsupp_delayed_burst_sleep8ms_c4_w30"
                rec, obs = observe_persistent_episode(
                    runtime,
                    lambda i=f"{arm}_{cid}_{rep}": runtime.run_callable(delayed_burst_after_8ms_sleep, bud_db, episode_id=i, category=cid),
                )
                led_supp.record(rec)
                _emit(False, "B_SUPP_DELAYED_BURST", cid, rep, "SUPPLEMENTAL_DIAGNOSTIC_DELAYED_BURST", rec, obs, runtime)
        sum_supp = led_supp.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B_SUPP_DELAYED_BURST"] = {"ledger": sum_supp, "os_block_reconciliation": _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_supp, cg_root)}
        atomic_write_json(ckpt_dir / "block_B_SUPP_DELAYED_BURST.json", block_summaries["B_SUPP_DELAYED_BURST"])

        atomic_write_json(
            out_json,
            {
                "arm": arm,
                "provenance": prov,
                "numpy_version": str(_np.__version__),
                "worker_pid": os.getpid(),
                "persisted_in_worker_episodes": sink.seq,
                "frozen_in_worker_episodes": 78,
                "supplemental_in_worker_episodes": 3,
                "block_summaries": block_summaries,
            },
        )
        return 0
    except Exception as exc:  # noqa: BLE001
        atomic_write_json(
            out_dir / f"exception_evidence_{arm}.json",
            {
                "arm": arm,
                "timestamp_utc": _utc_now(),
                "persisted_episodes_before_crash": sink.seq,
                "exception_type": type(exc).__name__,
                "exception_message": str(exc),
                "traceback": traceback.format_exc(),
            },
        )
        raise


def _cold_worker_main(arm: str, arm_root: Path, lock_json: Path, c_ms: float, w_ms: float, trial: int, out_json: Path) -> int:
    if not os.environ.get(AUTH_ENV_KEY):
        print("BLOCKED: Unauthorized direct cold-worker invocation.", file=sys.stderr)
        return 3
    lock_data = load_phase_b_lock(lock_json)
    t_np0_c, t_np0_w = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    import numpy as _np  # noqa: F401
    t_np1_w, t_np1_c = time.perf_counter_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    t_rt0_c, t_rt0_w = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    _, rt, prov = verify_and_load_arm_modules(arm, arm_root, lock_data, tag_suffix=f"cold_{trial}")
    t_rt1_w, t_rt1_c = time.perf_counter_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    bud = rt.EpisodeBudgetSpec(
        max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=MAX_OUTPUT_BYTES,
        cpu_tolerance_ms=CPU_TOLERANCE_MS, wall_tolerance_ms=WALL_TOLERANCE_MS,
        rlimit_as_mb=RLIMIT_AS_MB, watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
    )
    led = rt.RtP01Ledger(run_label=f"{arm}_B1_2_cold_c{int(c_ms)}_{trial}", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        cg_root = runtime.cgroup_root
        rec, obs = observe_persistent_episode(
            runtime,
            lambda: runtime.run_probe("FAST_OK", bud, episode_id=f"{arm}_b12_cold_c{int(c_ms)}_w{int(w_ms)}_{trial}", category=f"b12_cold_c{int(c_ms)}", expected_output="42\n"),
        )
        led.record(rec)
    sum_cold = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
    os_recon = _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_cold, cg_root)
    atomic_write_json(
        out_json,
        {
            "arm": arm,
            "provenance": prov,
            "trial": trial,
            "budget_cpu_ms": c_ms,
            "budget_wall_ms": w_ms,
            "import_numpy_cpu_ns": max(0, t_np1_c - t_np0_c),
            "import_numpy_wall_ns": max(0, t_np1_w - t_np0_w),
            "import_runtime_cpu_ns": max(0, t_rt1_c - t_rt0_c),
            "import_runtime_wall_ns": max(0, t_rt1_w - t_rt0_w),
            "a02_record": rec.to_dict(),
            "os_observer": obs,
            "ledger_summary": sum_cold,
            "os_block_reconciliation": os_recon,
        },
    )
    return 0


def _live_observer_nontimed_sanity(arm_root: Path, lock_json: Path, out_json: Path) -> int:
    """Phase B-00 non-timed verification: proves independent live-PID & cpu.stat observer sees non-zero live CPU."""
    lock_data = load_phase_b_lock(lock_json)
    _, rt, prov = verify_and_load_arm_modules("R1a", arm_root, lock_data, tag_suffix="b00_obs_sanity")
    bud = rt.EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=44.0, max_output_bytes=64, watchdog_headroom_ms=0.0)
    b_ru0, b_clk0, b_w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    led = rt.RtP01Ledger(run_label="b00_obs_sanity")
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        cg_root = runtime.cgroup_root
        runtime.warm_start(reason="B00_SANITY_WARM")
        rec, obs = observe_persistent_episode(
            runtime,
            lambda: runtime.run_probe("BURN_CPU_MS", bud, episode_id="b00_live_sanity", probe_params={"burn_cpu_ms": 2.0}, expected_output="42\n"),
        )
        led.record(rec)
    sum_l = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
    recon = _reconcile_block_os(b_ru0, b_clk0, b_w0, sum_l, cg_root)
    live_ok = (
        obs["same_live_worker"] is True
        and obs["live_worker_unreaped"] is True
        and obs["indep_reaped_children_rusage_ns"] == 0  # confirms RUSAGE_CHILDREN alone would have been 0!
        and (obs["indep_live_pid_clock_delta_ns"] or 0) > 1_000_000  # independent kernel PID clock sees >1 ms live CPU!
        and (obs["indep_cgroup_stat_delta_ns"] or 0) > 1_000_000  # independent cgroup cpu.stat sees >1 ms live CPU!
        and recon["indep_block_children_rusage_ns"] > 1_000_000  # post-close RUSAGE_CHILDREN sees full worker lifetime!
        and len(recon["residual_worker_cgroups"]) == 0
    )
    atomic_write_json(
        out_json,
        {
            "live_observer_sanity_passed": live_ok,
            "provenance_rt_sha256": prov["rt_p01"]["sha256"],
            "a02_measured_cpu_ns": rec.measured_cpu_ns,
            "obs": obs,
            "block_reconciliation": recon,
        },
    )
    return 0 if live_ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="G4-A03-01 / Phase B-02: Locked 3-Arm Timed Verification Harness")
    p.add_argument("--lock-json", required=True)
    p.add_argument("--base-dir", default="")
    p.add_argument("--r1a-dir", default="")
    p.add_argument("--r1b-dir", default="")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--lock-file", default="/tmp/omega_v3_shared/heavy_bench.lock")
    p.add_argument("--phase-b-authorized", action="store_true")
    p.add_argument("--preflight-nontimed", action="store_true")
    # Internal isolated worker flags
    p.add_argument("--arm-worker", action="store_true")
    p.add_argument("--cold-worker", action="store_true")
    p.add_argument("--obs-sanity-worker", action="store_true")
    p.add_argument("--arm-name", default="")
    p.add_argument("--arm-dir", default="")
    p.add_argument("--budget-cpu-ms", type=float, default=2.0)
    p.add_argument("--budget-wall-ms", type=float, default=8.0)
    p.add_argument("--trial-idx", type=int, default=0)
    p.add_argument("--out-json", default="")
    return p


def main() -> int:
    args = build_parser().parse_args()
    out_dir = Path(args.out_dir).resolve()
    lock_json = Path(args.lock_json).resolve()

    if args.arm_worker:
        return _arm_worker_main(args.arm_name, Path(args.arm_dir).resolve(), lock_json, out_dir, Path(args.out_json).resolve())
    if args.cold_worker:
        return _cold_worker_main(args.arm_name, Path(args.arm_dir).resolve(), lock_json, args.budget_cpu_ms, args.budget_wall_ms, args.trial_idx, Path(args.out_json).resolve())
    if args.obs_sanity_worker:
        return _live_observer_nontimed_sanity(Path(args.arm_dir).resolve(), lock_json, Path(args.out_json).resolve())

    lock_data = load_phase_b_lock(lock_json)
    arm_roots = {
        "BASE": Path(args.base_dir).resolve(),
        "R1a": Path(args.r1a_dir).resolve(),
        "R1b": Path(args.r1b_dir).resolve(),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    outer_cg = read_self_cgroup_path()

    if args.preflight_nontimed:
        prov = verify_all_three_arms_distinct(arm_roots, lock_data)
        # Verify unauthorized worker call is rejected
        unauth = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--arm-worker", "--lock-json", str(lock_json), "--arm-name", "BASE", "--arm-dir", str(arm_roots["BASE"]), "--out-dir", str(out_dir), "--out-json", str(out_dir / "unauth.json")],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10.0,
        )
        # Verify live persistent-worker independent OS observer in isolated subprocess (keeps outer in /non-systemd!)
        obs_json = out_dir / "phase_b00_live_observer_sanity.json"
        obs_proc = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--obs-sanity-worker", "--lock-json", str(lock_json), "--arm-dir", str(arm_roots["R1a"]), "--out-dir", str(out_dir), "--out-json", str(obs_json)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30.0,
        )
        obs_data = json.loads(obs_json.read_text(encoding="utf-8")) if obs_json.is_file() else None
        ok = (
            prov["all_three_arms_verified"]
            and unauth.returncode == 3
            and obs_proc.returncode == 0
            and bool(obs_data and obs_data.get("live_observer_sanity_passed"))
            and outer_cg == "/sys/fs/cgroup/non-systemd"
        )
        atomic_write_json(
            out_dir / "phase_b00_preflight_summary.json",
            {
                "passed": ok,
                "outer_cgroup_path": outer_cg,
                "unauth_worker_refused_rc3": unauth.returncode == 3,
                "provenance": prov,
                "live_observer_sanity": obs_data,
            },
        )
        print(
            f"[PHASE B-00 PREFLIGHT] passed={ok} outer_cg={outer_cg} unauth_rc={unauth.returncode} "
            f"live_obs_ok={bool(obs_data and obs_data.get('live_observer_sanity_passed'))}",
            flush=True,
        )
        return 0 if ok else 1

    # Formal Phase B-02 execution gate
    if not args.phase_b_authorized:
        print("BLOCKED: Phase B-02 formal execution requires --phase-b-authorized.", file=sys.stderr)
        return 2
    if outer_cg != "/sys/fs/cgroup/non-systemd":
        print(f"BLOCKED: Outer orchestrator must run outside delegated scope, got {outer_cg}", file=sys.stderr)
        return 2

    prov = verify_all_three_arms_distinct(arm_roots, lock_data)
    lock_path = Path(args.lock_file)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_fh = open(lock_path, "a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print(f"BLOCKED: Exclusive lock {lock_path} is busy.", file=sys.stderr)
            return 4

        acq_utc = _utc_now()
        lock_fh.seek(0)
        lock_fh.truncate()
        lock_fh.write(f"HOLDER=A03_G4_PHASE_B02\nPID={os.getpid()}\nACQUIRED_UTC={acq_utc}\n")
        lock_fh.flush()
        os.fsync(lock_fh.fileno())

        auth_token = secrets.token_hex(16)
        worker_env = dict(os.environ)
        worker_env[AUTH_ENV_KEY] = auth_token
        for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "PYTHONDONTWRITEBYTECODE"):
            worker_env[k] = "1"

        arm_outputs: Dict[str, Any] = {}
        t_batch0 = time.perf_counter_ns()
        for arm in ("BASE", "R1a", "R1b"):
            print(f"=== [PHASE B-02] Launching isolated arm worker: {arm} ===", flush=True)
            arm_json = out_dir / f"phase_b_{arm}_summary.json"
            cmd = [
                sys.executable, "-B", str(Path(__file__).resolve()),
                "--arm-worker", "--lock-json", str(lock_json), "--arm-name", arm,
                "--arm-dir", str(arm_roots[arm]), "--out-dir", str(out_dir), "--out-json", str(arm_json),
            ]
            proc = subprocess.run(cmd, env=worker_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=240.0)
            if proc.returncode != 0 or not arm_json.is_file():
                raise RuntimeError(f"Arm worker {arm} failed rc={proc.returncode}: stdout={proc.stdout[-400:]} stderr={proc.stderr[-800:]}")

            cold_records: List[Dict[str, Any]] = []
            for c_ms, w_ms in ((2.0, 8.0), (4.0, 12.0)):
                for rep in range(3):
                    c_json = out_dir / f"phase_b_{arm}_cold_c{int(c_ms)}_{rep}.json"
                    c_cmd = [
                        sys.executable, "-B", str(Path(__file__).resolve()),
                        "--cold-worker", "--lock-json", str(lock_json), "--arm-name", arm,
                        "--arm-dir", str(arm_roots[arm]), "--out-dir", str(out_dir),
                        "--budget-cpu-ms", str(c_ms), "--budget-wall-ms", str(w_ms),
                        "--trial-idx", str(rep), "--out-json", str(c_json),
                    ]
                    c_proc = subprocess.run(c_cmd, env=worker_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60.0)
                    if c_proc.returncode != 0 or not c_json.is_file():
                        raise RuntimeError(f"Cold worker {arm} c{c_ms}#{rep} failed rc={c_proc.returncode}: {c_proc.stderr[-500:]}")
                    cold_records.append(json.loads(c_json.read_text(encoding="utf-8")))

            arm_outputs[arm] = {
                "worker_summary": json.loads(arm_json.read_text(encoding="utf-8")),
                "cold_n1_records": cold_records,
            }
            print(f"=== [PHASE B-02] Completed arm {arm} (78 in-worker + 6 cold + 3 supp = 87 records) ===", flush=True)

        rel_utc = _utc_now()
        batch_wall_s = round((time.perf_counter_ns() - t_batch0) / 1e9, 4)
        atomic_write_json(
            out_dir / "phase_b02_master.json",
            {
                "task_id": "G4-A03-01-PhaseB-02",
                "outer_cgroup_path": outer_cg,
                "lock_file": str(lock_path),
                "lock_acquired_utc": acq_utc,
                "lock_released_utc": rel_utc,
                "batch_wall_seconds": batch_wall_s,
                "provenance": prov,
                "frozen_episodes_per_arm": TOTAL_FIXED_EPISODES_PER_ARM,
                "frozen_total_episodes_3arms": TOTAL_FIXED_EPISODES_PER_ARM * 3,
                "fixed_production_denominator_per_arm": FIXED_PRODUCTION_DENOMINATOR_PER_ARM,
                "supplemental_delayed_burst_episodes_per_arm": 3,
                "arms": arm_outputs,
            },
        )
        print(f"[PHASE B-02 DONE] 3 arms completed in {batch_wall_s}s", flush=True)
        return 0
    finally:
        try:
            rel_ts = _utc_now()
            lock_fh.seek(0)
            lock_fh.truncate()
            lock_fh.write(f"HOLDER=IDLE\nLAST_HOLDER=A03_G4_PHASE_B02\nRELEASED_UTC={rel_ts}\n")
            lock_fh.flush()
            os.fsync(lock_fh.fileno())
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
        finally:
            lock_fh.close()


if __name__ == "__main__":
    raise SystemExit(main())
