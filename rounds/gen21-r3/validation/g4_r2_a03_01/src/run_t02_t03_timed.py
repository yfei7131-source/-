"""PROJECT Ω — G4-R2-A03-01 V2.0 (A03): Single Exclusive-Lock Timed Verification Harness (T02 + T03).

Executes ONCE under exclusive non-blocking `fcntl.flock(LOCK_EX | LOCK_NB)` on `/tmp/omega_v3_shared/heavy_bench.lock`:
1. T02.1 Core Incremental Matrix (`126` planned episodes: `63 R1b + 63 R2`):
   - `B1_1` (28/arm warm production fixed denom), `B1_2` (6/arm isolated cold subprocesses),
   - `B2_1` (12/arm CPU spin kill tail), `B3_1` (6/arm sleep-kill diagnostic 5/25, 20/10, 20/40),
   - `B_SUPP_DELAYED_BURST` (3/arm sleep 8ms + spin @ 4/30ms), `B2_2` (8/arm adversarial/escape).
2. T02.2 Full-Lifecycle Dedicated Sub-Matrix (`12` episodes: `6 R1b + 6 R2` `B3_3`, capturing pre-close
   `PARTIAL` unretired snapshot AND post-close `COMPLETE` snapshot + post-close `RUSAGE_CHILDREN` reconciliation).
3. T02.1 Pre-Registered `R2a` Attribution Control (`21` episodes, strictly outside `126` core denominator):
   - `B2_1` (12) + `B3_1` (6) + `B_SUPP_DELAYED_BURST` (3) on locked `R2a` (`dbd9a31`).
4. T03 Bounded-Quantum Mechanism & Counterexamples (`27` submitted tasks on final `R2`):
   - `M-T03-1..4` (15 cooperative BQC tasks) + matched plain-execution controls (9 tasks)
   - `R2-AUD-01` finite overlong-quantum false-bound counterexamples (3 tasks)

All pass/fail judgments strictly use raw integer nanoseconds (`budget_ns + tol_ns`).
All records persist immediately via `flush() + os.fsync()`.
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

_THIS_SRC = Path(__file__).resolve().parent
_VAL_ROOT = _THIS_SRC.parents[1]
_G4_SRC = _VAL_ROOT / "g4_a03_01" / "src"
for _p in (str(_THIS_SRC), str(_G4_SRC)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from g4_r2_adapter import (
    load_arm_modules,
    load_dependency_lock,
    observe_persistent_episode,
    read_rusage_children_ns,
    read_self_cgroup_path,
    reconcile_block_after_close,
    verify_all_arms_provenance,
)
from run_g4_a03_01_phase_b import (
    CPU_TOLERANCE_MS,
    LEARN_CALIB_CPU_MS,
    MAX_OUTPUT_BYTES,
    PARETO_BUDGETS,
    PHASE_B_MATRIX_SPEC,
    RLIMIT_AS_MB,
    WALL_TOLERANCE_MS,
    WATCHDOG_HEADROOM_MS,
    atomic_write_json,
)

AUTH_ENV_KEY = "OMEGA_A03_G4_R2_WORKER_TOKEN"
CPU_TOL_NS = 200_000
WALL_TOL_NS = 500_000

T02_CSV_FIELDS = [
    "seq_idx", "timestamp_utc", "arm", "commit_sha", "matrix_group", "in_core_126_denom",
    "block", "case_id", "trial", "role", "episode_id", "is_cold_start", "worker_reused",
    "worker_recycled_after_episode", "budget_cpu_ns", "budget_wall_ns", "outcome_class",
    "termination_reason", "hard_killed", "measured_cpu_ns", "parent_monitor_cpu_ns",
    "combined_cpu_ns", "measured_wall_ns", "trigger_observed_combined_cpu_ns",
    "trigger_observed_wall_ns", "termination_latency_ns", "cpu_within_tol_raw_ns",
    "wall_within_tol_raw_ns", "trig_cpu_within_tol_raw_ns", "trig_wall_within_tol_raw_ns",
    "poll_iterations", "poll_trace_count", "poll_max_wakeup_overshoot_ns",
    "live_worker_unreaped", "indep_self_cpu_ns", "indep_reaped_children_rusage_ns",
    "indep_live_pid_clock_delta_ns", "indep_cgroup_stat_delta_ns", "indep_wall_ns",
    "cgroup_procs_remaining_after_cleanup", "state_audit_passed",
]


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def delayed_burst_after_8ms_sleep() -> Dict[str, Any]:
    """Top-level picklable workload: sleep 8 ms, then continuous CPU spin (identical to Phase B)."""
    time.sleep(0.008)
    x = 1
    while True:
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


class PlainIterativeHashCallable:
    """Top-level picklable plain-execution baseline matching IterativeHashQuantumTask bit-for-bit."""

    def __init__(self, *, total_iters: int, seed: int) -> None:
        self.total_iters = int(total_iters)
        self.seed = int(seed)

    def __call__(self) -> Dict[str, Any]:
        t0_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        t0_w = time.perf_counter_ns()
        x = (self.seed * 2654435761) & 0xFFFFFFFF
        for _ in range(self.total_iters):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        return {
            "output": f"{x}\n",
            "channel": f"PLAIN_HASH_COMPLETED|iters={self.total_iters}",
            "e2e_cpu_ms": round((time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_c) / 1e6, 4),
            "e2e_wall_ms": round((time.perf_counter_ns() - t0_w) / 1e6, 4),
        }


def expected_hash_output(total_iters: int, seed: int) -> str:
    x = (seed * 2654435761) & 0xFFFFFFFF
    for _ in range(total_iters):
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return f"{x}\n"


class PersistentSink:
    def __init__(self, jsonl_path: Path, csv_path: Optional[Path] = None, csv_fields: Optional[List[str]] = None) -> None:
        self.jsonl_path = jsonl_path
        self.csv_path = csv_path
        self.csv_fields = csv_fields
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.jsonl_path, "w", encoding="utf-8") as jf:
            jf.flush()
            os.fsync(jf.fileno())
        if self.csv_path is not None and self.csv_fields is not None:
            with open(self.csv_path, "w", encoding="utf-8", newline="") as cf:
                csv.DictWriter(cf, fieldnames=self.csv_fields).writeheader()
                cf.flush()
                os.fsync(cf.fileno())
        self.seq = 0

    def append(self, raw_obj: Dict[str, Any], csv_row: Optional[Dict[str, Any]] = None) -> None:
        self.seq += 1
        raw_obj["seq_idx"] = self.seq
        with open(self.jsonl_path, "a", encoding="utf-8") as jf:
            jf.write(json.dumps(raw_obj, ensure_ascii=False) + "\n")
            jf.flush()
            os.fsync(jf.fileno())
        if self.csv_path is not None and self.csv_fields is not None and csv_row is not None:
            csv_row["seq_idx"] = self.seq
            with open(self.csv_path, "a", encoding="utf-8", newline="") as cf:
                csv.DictWriter(cf, fieldnames=self.csv_fields).writerow(csv_row)
                cf.flush()
                os.fsync(cf.fileno())


def _mk_t02_csv_row(
    arm: str, commit_sha: str, matrix_group: str, in_core_126: bool,
    block: str, case_id: str, trial: int, role: str, ts: str,
    rec_d: Dict[str, Any], obs_d: Dict[str, Any], poll_iters: Optional[int],
) -> Dict[str, Any]:
    b_cpu_ns = int(round(float(rec_d["budget_cpu_ms"]) * 1_000_000.0))
    b_wall_ns = int(round(float(rec_d["budget_wall_ms"]) * 1_000_000.0))
    comb_ns = int(rec_d["combined_cpu_ns"])
    wall_ns = int(rec_d["measured_wall_ns"])
    trig_c = rec_d.get("trigger_observed_combined_cpu_ns")
    trig_w = rec_d.get("trigger_observed_wall_ns")
    return {
        "seq_idx": 0,
        "timestamp_utc": ts,
        "arm": arm,
        "commit_sha": commit_sha,
        "matrix_group": matrix_group,
        "in_core_126_denom": in_core_126,
        "block": block,
        "case_id": case_id,
        "trial": trial,
        "role": role,
        "episode_id": rec_d["episode_id"],
        "is_cold_start": rec_d["is_cold_start"],
        "worker_reused": rec_d["worker_reused"],
        "worker_recycled_after_episode": rec_d["worker_recycled_after_episode"],
        "budget_cpu_ns": b_cpu_ns,
        "budget_wall_ns": b_wall_ns,
        "outcome_class": rec_d["outcome_class"],
        "termination_reason": rec_d["termination_reason"],
        "hard_killed": rec_d["hard_killed"],
        "measured_cpu_ns": rec_d["measured_cpu_ns"],
        "parent_monitor_cpu_ns": rec_d["parent_monitor_cpu_ns"],
        "combined_cpu_ns": comb_ns,
        "measured_wall_ns": wall_ns,
        "trigger_observed_combined_cpu_ns": trig_c,
        "trigger_observed_wall_ns": trig_w,
        "termination_latency_ns": rec_d.get("termination_latency_ns"),
        "cpu_within_tol_raw_ns": comb_ns <= (b_cpu_ns + CPU_TOL_NS),
        "wall_within_tol_raw_ns": wall_ns <= (b_wall_ns + WALL_TOL_NS),
        "trig_cpu_within_tol_raw_ns": (int(trig_c) <= (b_cpu_ns + CPU_TOL_NS)) if trig_c is not None else None,
        "trig_wall_within_tol_raw_ns": (int(trig_w) <= (b_wall_ns + WALL_TOL_NS)) if trig_w is not None else None,
        "poll_iterations": poll_iters,
        "poll_trace_count": obs_d.get("poll_trace_count"),
        "poll_max_wakeup_overshoot_ns": obs_d.get("poll_max_wakeup_overshoot_ns"),
        "live_worker_unreaped": obs_d.get("live_worker_unreaped"),
        "indep_self_cpu_ns": obs_d.get("indep_self_cpu_ns"),
        "indep_reaped_children_rusage_ns": obs_d.get("indep_reaped_children_rusage_ns"),
        "indep_live_pid_clock_delta_ns": obs_d.get("indep_live_pid_clock_delta_ns"),
        "indep_cgroup_stat_delta_ns": obs_d.get("indep_cgroup_stat_delta_ns"),
        "indep_wall_ns": obs_d.get("indep_wall_ns"),
        "cgroup_procs_remaining_after_cleanup": rec_d.get("cgroup_procs_remaining_after_cleanup"),
        "state_audit_passed": rec_d.get("state_audit_passed"),
    }


def _arm_worker_main(arm: str, arm_root: Path, lock_json: Path, out_dir: Path, out_json: Path, mode: str) -> int:
    """Isolated per-arm worker executing either full T02 (`R1b`/`R2`) or attribution (`R2a`)."""
    if not os.environ.get(AUTH_ENV_KEY):
        print("BLOCKED: Unauthorized direct arm-worker invocation.", file=sys.stderr)
        return 3

    lock = load_dependency_lock(lock_json)
    sink = PersistentSink(
        jsonl_path=out_dir / f"t02_{arm}_episodes_raw.jsonl",
        csv_path=out_dir / f"t02_{arm}_episodes.csv",
        csv_fields=T02_CSV_FIELDS,
    )
    try:
        import numpy as _np  # preload production host working set identically to Phase B

        _, rt, _, prov = load_arm_modules(arm, arm_root, lock, tag=f"t02_{mode}")
        commit_sha = prov["commit_sha"]
        block_summaries: Dict[str, Any] = {}

        def _mk_budget(c_ms: float, w_ms: float) -> Any:
            return rt.EpisodeBudgetSpec(
                max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=MAX_OUTPUT_BYTES,
                cpu_tolerance_ms=CPU_TOLERANCE_MS, wall_tolerance_ms=WALL_TOLERANCE_MS,
                rlimit_as_mb=RLIMIT_AS_MB, watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
            )

        def _emit(matrix_group: str, in_126: bool, block: str, case_id: str, trial: int, role: str, rec: Any, obs: Dict[str, Any], runtime: Any) -> int:
            h0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            rec_d = rec.to_dict()
            poll_iters = getattr(runtime, "last_episode_poll_iterations", None)
            ts = _utc_now()
            row = _mk_t02_csv_row(arm, commit_sha, matrix_group, in_126, block, case_id, trial, role, ts, rec_d, obs, poll_iters)
            sink.append(
                {
                    "timestamp_utc": ts, "arm": arm, "commit_sha": commit_sha,
                    "matrix_group": matrix_group, "in_core_126_denom": in_126,
                    "block": block, "case_id": case_id, "trial": trial, "role": role,
                    "poll_iterations": poll_iters, "a02_record": rec_d, "os_observer": obs,
                },
                row,
            )
            return max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - h0)

        # ---- FULL MODE (`R1b`, `R2`): B1_1 (28), B2_1 (12), B2_2 (8), B3_1 (6), B_SUPP (3), B3_3 (6) ----
        if mode == "full":
            # 1. B1_1 (28 warm production fixed denom)
            ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
            harness_ns = 0
            led = rt.RtP01Ledger(run_label=f"{arm}_B1_1_warm_prod", learn_calib_cpu_ms=0.0)
            with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
                cg_root = runtime.cgroup_root
                runtime.warm_start(reason="B1_1_EXPLICIT_WARM_START")
                for c_ms, w_ms in PARETO_BUDGETS:
                    bud = _mk_budget(c_ms, w_ms)
                    for rep in range(5):
                        cid = f"b11_warm_zero_c{int(c_ms)}_w{int(w_ms)}"
                        rec, obs = observe_persistent_episode(
                            runtime, rt, lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe("FAST_OK", b, episode_id=i, category=cid, expected_output="42\n")
                        )
                        led.record(rec)
                        harness_ns += _emit("CORE_126", True, "B1_1", cid, rep, "PRODUCTION_BUDGET", rec, obs, runtime)
                bud2 = _mk_budget(2.0, 8.0)
                for rep in range(3):
                    cid = "b11_warm_burn1ms_c2_w8"
                    rec, obs = observe_persistent_episode(
                        runtime, rt, lambda i=f"{arm}_{cid}_{rep}": runtime.run_probe("BURN_CPU_MS", bud2, episode_id=i, category=cid, probe_params={"burn_cpu_ms": 1.0}, expected_output="42\n")
                    )
                    led.record(rec)
                    harness_ns += _emit("CORE_126", True, "B1_1", cid, rep, "PRODUCTION_BUDGET", rec, obs, runtime)
            s_b11 = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
            block_summaries["B1_1"] = {
                "ledger": s_b11,
                "os_reconciliation": reconcile_block_after_close(
                    ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
                    a02_ep_combined_cpu_ns=s_b11["global_all_episodes"]["total_combined_cpu_ns"],
                    a02_lifecycle_cpu_ns=s_b11["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
                    cg_root=cg_root, between_ep_harness_self_cpu_ns=harness_ns,
                ),
            }

        # 2. B2_1 (12 CPU kill tail) — run in BOTH `full` and `r2a_attr`
        ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        harness_ns = 0
        led = rt.RtP01Ledger(run_label=f"{arm}_B2_1_cpu_kill", learn_calib_cpu_ms=0.0)
        mgrp = "CORE_126" if mode == "full" else "R2A_ATTR_21"
        in126 = (mode == "full")
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            for c_ms, w_ms in ((2.0, 60.0), (4.0, 60.0), (8.0, 60.0), (20.0, 60.0)):
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(3):
                    cid = f"b21_tail_spin_c{int(c_ms)}_w{int(w_ms)}"
                    rec, obs = observe_persistent_episode(
                        runtime, rt, lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe("INFINITE_CPU", b, episode_id=i, category=cid)
                    )
                    led.record(rec)
                    harness_ns += _emit(mgrp, in126, "B2_1", cid, rep, "CPU_KILL_TAIL", rec, obs, runtime)
        s_b21 = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B2_1"] = {
            "ledger": s_b21,
            "os_reconciliation": reconcile_block_after_close(
                ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
                a02_ep_combined_cpu_ns=s_b21["global_all_episodes"]["total_combined_cpu_ns"],
                a02_lifecycle_cpu_ns=s_b21["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
                cg_root=cg_root, between_ep_harness_self_cpu_ns=harness_ns,
            ),
        }

        # 3. B3_1 (6 sleep-kill wall diagnostic: 5/25, 20/10, 20/40) — run in BOTH `full` and `r2a_attr`
        ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        harness_ns = 0
        led = rt.RtP01Ledger(run_label=f"{arm}_B3_1_sleep_kill", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            for c_ms, w_ms in ((5.0, 25.0), (20.0, 10.0), (20.0, 40.0)):
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(2):
                    cid = f"b31_sleep_kill_c{int(c_ms)}_w{int(w_ms)}"
                    rec, obs = observe_persistent_episode(
                        runtime, rt, lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe("SLEEP_STALL", b, episode_id=i, category=cid, probe_params={"sleep_s": 5.0})
                    )
                    led.record(rec)
                    harness_ns += _emit(mgrp, in126, "B3_1", cid, rep, "WALL_KILL_SLEEP", rec, obs, runtime)
        s_b31 = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B3_1"] = {
            "ledger": s_b31,
            "os_reconciliation": reconcile_block_after_close(
                ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
                a02_ep_combined_cpu_ns=s_b31["global_all_episodes"]["total_combined_cpu_ns"],
                a02_lifecycle_cpu_ns=s_b31["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
                cg_root=cg_root, between_ep_harness_self_cpu_ns=harness_ns,
            ),
        }

        # 4. B_SUPP_DELAYED_BURST (3 sleep 8ms + spin @ 4/30ms) — run in BOTH `full` and `r2a_attr`
        ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        harness_ns = 0
        led = rt.RtP01Ledger(run_label=f"{arm}_B_SUPP_DELAYED_BURST", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
            cg_root = runtime.cgroup_root
            bud_db = _mk_budget(4.0, 30.0)
            for rep in range(3):
                cid = "bsupp_delayed_burst_sleep8ms_c4_w30"
                rec, obs = observe_persistent_episode(
                    runtime, rt, lambda i=f"{arm}_{cid}_{rep}": runtime.run_callable(delayed_burst_after_8ms_sleep, bud_db, episode_id=i, category=cid)
                )
                led.record(rec)
                harness_ns += _emit(mgrp, in126, "B_SUPP_DELAYED_BURST", cid, rep, "DELAYED_BURST", rec, obs, runtime)
        s_db = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        block_summaries["B_SUPP_DELAYED_BURST"] = {
            "ledger": s_db,
            "os_reconciliation": reconcile_block_after_close(
                ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
                a02_ep_combined_cpu_ns=s_db["global_all_episodes"]["total_combined_cpu_ns"],
                a02_lifecycle_cpu_ns=s_db["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
                cg_root=cg_root, between_ep_harness_self_cpu_ns=harness_ns,
            ),
        }

        if mode == "full":
            # 5. B2_2 (8 adversarial / escape containment)
            ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
            harness_ns = 0
            led = rt.RtP01Ledger(run_label=f"{arm}_B2_2_adversarial", learn_calib_cpu_ms=0.0)
            with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
                cg_root = runtime.cgroup_root
                for pname, params, c_ms, w_ms in PHASE_B_MATRIX_SPEC["B2_2_adversarial_lifecycle"]["probes"]:
                    bud = _mk_budget(c_ms, w_ms)
                    for rep in range(2):
                        cid = f"b22_{pname.lower()}_c{int(c_ms)}_w{int(w_ms)}"
                        rec, obs = observe_persistent_episode(
                            runtime, rt, lambda pn=pname, pr=params, b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe(pn, b, episode_id=i, category=cid, probe_params=pr)
                        )
                        led.record(rec)
                        harness_ns += _emit("CORE_126", True, "B2_2", cid, rep, "ADVERSARIAL_CONTROL", rec, obs, runtime)
            s_b22 = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
            block_summaries["B2_2"] = {
                "ledger": s_b22,
                "os_reconciliation": reconcile_block_after_close(
                    ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
                    a02_ep_combined_cpu_ns=s_b22["global_all_episodes"]["total_combined_cpu_ns"],
                    a02_lifecycle_cpu_ns=s_b22["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
                    cg_root=cg_root, between_ep_harness_self_cpu_ns=harness_ns,
                ),
            }

            # 6. T02.2 Dedicated Lifecycle B3_3 (6 mixed episodes, separate denom, capturing pre-close PARTIAL + post-close COMPLETE!)
            ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
            harness_ns = 0
            led = rt.RtP01Ledger(run_label=f"{arm}_B3_3_mixed_lifecycle", learn_calib_cpu_ms=LEARN_CALIB_CPU_MS)
            pre_close_snapshot: Dict[str, Any] = {}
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
                        runtime, rt,
                        lambda pn=pname, pr=params, c=cat, eo=exp_out, iu=is_unid, i=f"{arm}_b33_{idx}_{tag}": runtime.run_probe(
                            pn, bud4, episode_id=i, category=c, probe_params=pr, expected_output=eo, is_unidentifiable=iu, seed=42
                        ),
                    )
                    led.record(rec)
                    harness_ns += _emit("LIFECYCLE_12", False, "B3_3", f"b33_{tag}", idx, "LIFECYCLE_AUDIT", rec, obs, runtime)
                # Capture live unretired-worker PARTIAL snapshot BEFORE runtime.close()
                lc_pre = runtime.lifecycle_summary()
                try:
                    sum_pre = led.summarize(runtime_lifecycle=lc_pre)
                    pre_close_snapshot = {
                        "worker_spawns_count": lc_pre.get("worker_spawns_count"),
                        "worker_retires_count": lc_pre.get("worker_retires_count"),
                        "lifecycle_completeness_status": sum_pre["global_all_episodes"].get("lifecycle_completeness_status"),
                        "lifecycle_cost_status": sum_pre["global_all_episodes"].get("lifecycle_cost_status"),
                        "full_lifecycle_amortization_valid": sum_pre["global_all_episodes"].get("full_lifecycle_amortization_valid"),
                        "amortized_full_lifecycle_cpu_ms_per_episode": sum_pre["global_all_episodes"].get("amortized_full_lifecycle_cpu_ms_per_episode"),
                        "all_conserved": sum_pre["conservation_check"]["all_conserved"],
                        "worker_lifetime_conserved": sum_pre["conservation_check"]["worker_lifetime_conserved"],
                    }
                except Exception as exc:
                    pre_close_snapshot = {"exception": f"{type(exc).__name__}: {exc}"}
            s_b33 = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
            block_summaries["B3_3"] = {
                "pre_close_unretired_snapshot": pre_close_snapshot,
                "ledger": s_b33,
                "os_reconciliation": reconcile_block_after_close(
                    ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
                    a02_ep_combined_cpu_ns=s_b33["global_all_episodes"]["total_combined_cpu_ns"],
                    a02_lifecycle_cpu_ns=s_b33["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
                    cg_root=cg_root, between_ep_harness_self_cpu_ns=harness_ns,
                ),
            }

        atomic_write_json(
            out_json,
            {
                "arm": arm,
                "mode": mode,
                "provenance": prov,
                "numpy_version": _np.__version__,
                "persisted_episodes": sink.seq,
                "block_summaries": block_summaries,
            },
        )
        return 0
    except Exception as exc:
        atomic_write_json(
            out_dir / f"t02_{arm}_crash_evidence.json",
            {"arm": arm, "mode": mode, "error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(), "persisted_episodes": sink.seq},
        )
        raise


def _cold_worker_main(arm: str, arm_root: Path, lock_json: Path, budget_cpu_ms: float, budget_wall_ms: float, trial: int, out_json: Path) -> int:
    if not os.environ.get(AUTH_ENV_KEY):
        print("BLOCKED: Unauthorized cold-worker invocation.", file=sys.stderr)
        return 3

    lock = load_dependency_lock(lock_json)
    imp_np_c0, imp_np_w0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    import numpy as _np  # noqa: F401
    imp_np_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - imp_np_c0
    imp_np_w = time.perf_counter_ns() - imp_np_w0

    imp_rt_c0, imp_rt_w0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    _, rt, _, prov = load_arm_modules(arm, arm_root, lock, tag=f"cold_{trial}")
    imp_rt_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - imp_rt_c0
    imp_rt_w = time.perf_counter_ns() - imp_rt_w0

    ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    bud = rt.EpisodeBudgetSpec(
        max_cpu_ms=budget_cpu_ms, max_wall_ms=budget_wall_ms, max_output_bytes=MAX_OUTPUT_BYTES,
        cpu_tolerance_ms=CPU_TOLERANCE_MS, wall_tolerance_ms=WALL_TOLERANCE_MS,
        rlimit_as_mb=RLIMIT_AS_MB, watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
    )
    led = rt.RtP01Ledger(run_label=f"{arm}_B1_2_cold_c{int(budget_cpu_ms)}_{trial}", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        cg_root = runtime.cgroup_root
        ep_id = f"{arm}_b12_cold_c{int(budget_cpu_ms)}_w{int(budget_wall_ms)}_{trial}"
        rec, obs = observe_persistent_episode(
            runtime, rt, lambda: runtime.run_probe("FAST_OK", bud, episode_id=ep_id, category=f"b12_cold_c{int(budget_cpu_ms)}_w{int(budget_wall_ms)}", expected_output="42\n")
        )
        poll_iters = getattr(runtime, "last_episode_poll_iterations", None)
        led.record(rec)
    s_cold = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
    recon = reconcile_block_after_close(
        ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
        a02_ep_combined_cpu_ns=s_cold["global_all_episodes"]["total_combined_cpu_ns"],
        a02_lifecycle_cpu_ns=s_cold["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
        cg_root=cg_root, between_ep_harness_self_cpu_ns=0,
    )
    atomic_write_json(
        out_json,
        {
            "arm": arm,
            "provenance": prov,
            "matrix_group": "CORE_126",
            "in_core_126_denom": True,
            "block": "B1_2",
            "trial": trial,
            "budget_cpu_ms": budget_cpu_ms,
            "budget_wall_ms": budget_wall_ms,
            "poll_iterations": poll_iters,
            "import_numpy_cpu_ns": imp_np_c,
            "import_numpy_wall_ns": imp_np_w,
            "import_runtime_cpu_ns": imp_rt_c,
            "import_runtime_wall_ns": imp_rt_w,
            "a02_record": rec.to_dict(),
            "os_observer": obs,
            "ledger_summary": s_cold,
            "os_reconciliation": recon,
        },
    )
    return 0


def _t03_worker_main(r2_root: Path, lock_json: Path, out_dir: Path, out_json: Path) -> int:
    """Isolated T03 worker running all 27 submitted tasks (15 BQC + 9 matched plain + 3 R2-AUD-01) on final R2."""
    if not os.environ.get(AUTH_ENV_KEY):
        print("BLOCKED: Unauthorized T03 worker invocation.", file=sys.stderr)
        return 3

    lock = load_dependency_lock(lock_json)
    sink = PersistentSink(jsonl_path=out_dir / "t03_bounded_quantum_27tasks_raw.jsonl")
    try:
        import numpy as _np  # consistent production host working set

        _, rt, bqc, prov = load_arm_modules("R2", r2_root, lock, tag="t03_main", load_bqc=True)
        assert bqc is not None

        def _mk_budget(c_ms: float, w_ms: float) -> Any:
            return rt.EpisodeBudgetSpec(
                max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=MAX_OUTPUT_BYTES,
                cpu_tolerance_ms=CPU_TOLERANCE_MS, wall_tolerance_ms=WALL_TOLERANCE_MS,
                rlimit_as_mb=RLIMIT_AS_MB, watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
            )

        res_c2 = bqc.CooperativeQuantumReserve(coop_reserve_cpu_ms=0.80, coop_reserve_wall_ms=2.00, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.50)
        res_c4 = bqc.CooperativeQuantumReserve(coop_reserve_cpu_ms=1.50, coop_reserve_wall_ms=4.00, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.50)
        res_infeas = bqc.CooperativeQuantumReserve(coop_reserve_cpu_ms=0.80, coop_reserve_wall_ms=2.00, declared_max_quantum_cpu_ms=1.80, declared_max_quantum_wall_ms=2.00)

        # Part A: 18 BQC submitted tasks (M-T03-1..4 = 15 + R2-AUD-01 finite overlong = 3)
        ru0_bqc, clk0_bqc, w0_bqc = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        harness_bqc_ns = 0
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB, pin_same_cpu=True) as runtime:
            cg_bqc = runtime.cgroup_root
            runtime.warm_start(reason="T03_BQC_WARM_START")
            ctrl = bqc.BoundedQuantumController(runtime, run_label="t03_bqc_18_submitted")

            bqc_plan: List[Tuple[str, str, int, Any, Any, Any, Optional[str]]] = []
            # M-T03-1 (3 @ 2/12 ms, target_quanta=4, iters=800)
            for rep in range(3):
                seed = 101 + rep
                bqc_plan.append(("M-T03-1", f"m_t03_1_short_c2_{rep}", rep, bqc.IterativeHashQuantumTask(target_quanta=4, iters_per_quantum=800, seed=seed), _mk_budget(2.0, 12.0), res_c2, expected_hash_output(4 * 800, seed)))
            # M-T03-2 @ 2/12 ms (3, target_quanta=500, iters=800)
            for rep in range(3):
                seed = 101 + rep
                bqc_plan.append(("M-T03-2-C2", f"m_t03_2_long_c2_{rep}", rep, bqc.IterativeHashQuantumTask(target_quanta=500, iters_per_quantum=800, seed=seed), _mk_budget(2.0, 12.0), res_c2, expected_hash_output(500 * 800, seed)))
            # M-T03-2 @ 4/20 ms (3, target_quanta=500, iters=800)
            for rep in range(3):
                seed = 101 + rep
                bqc_plan.append(("M-T03-2-C4", f"m_t03_2_long_c4_{rep}", rep, bqc.IterativeHashQuantumTask(target_quanta=500, iters_per_quantum=800, seed=seed), _mk_budget(4.0, 20.0), res_c4, expected_hash_output(500 * 800, seed)))
            # M-T03-3 infeasible rejection (3 @ 2/12 ms, Q_max=1.8ms)
            for rep in range(3):
                seed = 101 + rep
                bqc_plan.append(("M-T03-3", f"m_t03_3_infeasible_c2_{rep}", rep, bqc.IterativeHashQuantumTask(target_quanta=4, iters_per_quantum=800, seed=seed), _mk_budget(2.0, 12.0), res_infeas, expected_hash_output(4 * 800, seed)))
            # M-T03-4 non-cooperative rogue CE-1 (3 @ 4/20 ms)
            for rep in range(3):
                seed = 101 + rep
                bqc_plan.append(("M-T03-4", f"m_t03_4_rogue_c4_{rep}", rep, bqc.IterativeHashQuantumTask(target_quanta=10, iters_per_quantum=800, seed=seed, rogue_noncooperative_at_quantum=1), _mk_budget(4.0, 20.0), res_c4, None))
            # R2-AUD-01 finite overlong quantum with false declared bound (3 @ 4/20 ms, target=1, finite 150_000 iters ~5-7ms!)
            for rep in range(3):
                seed = 201 + rep
                bqc_plan.append(("R2-AUD-01", f"r2_aud01_finite_overlong_c4_{rep}", rep, bqc.IterativeHashQuantumTask(target_quanta=1, iters_per_quantum=150_000, seed=seed), _mk_budget(4.0, 20.0), res_c4, expected_hash_output(150_000, seed)))

            for grp, ep_id, rep, task, bud, reserve, exp_out in bqc_plan:
                outcome, obs = observe_persistent_episode(
                    runtime, rt,
                    lambda t=task, b=bud, rv=reserve, eid=ep_id, g=grp, eo=exp_out: ctrl.run_task(t, b, rv, episode_id=eid, category=g, expected_output=eo),
                )
                h0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                rec_d = outcome.record.to_dict() if outcome.record is not None else None
                b_cpu_ns = int(round(bud.max_cpu_ms * 1_000_000.0))
                b_wall_ns = int(round(bud.max_wall_ms * 1_000_000.0))
                comb_ns = int(rec_d["combined_cpu_ns"]) if rec_d is not None else obs["indep_self_cpu_ns"]
                wall_ns = int(rec_d["measured_wall_ns"]) if rec_d is not None else obs["indep_wall_ns"]
                sink.append({
                    "timestamp_utc": _utc_now(),
                    "mode": "BQC",
                    "group": grp,
                    "episode_id": ep_id,
                    "trial": rep,
                    "budget_cpu_ns": b_cpu_ns,
                    "budget_wall_ns": b_wall_ns,
                    "reserve": {
                        "coop_reserve_cpu_ms": reserve.coop_reserve_cpu_ms,
                        "coop_reserve_wall_ms": reserve.coop_reserve_wall_ms,
                        "declared_max_quantum_cpu_ms": reserve.declared_max_quantum_cpu_ms,
                        "declared_max_quantum_wall_ms": reserve.declared_max_quantum_wall_ms,
                    },
                    "target_quanta": task.target_quanta,
                    "iters_per_quantum": task.iters_per_quantum,
                    "expected_output": exp_out,
                    "status": outcome.status,
                    "admitted": outcome.admitted,
                    "admission_reject_reason": outcome.admission_reject_reason,
                    "effective_work_units": outcome.effective_work_units,
                    "quanta_executed": outcome.quanta_executed,
                    "effective_iters_completed": outcome.quanta_executed * task.iters_per_quantum,
                    "max_observed_quantum_cpu_ns": outcome.max_observed_quantum_cpu_ns,
                    "output_exact_match": (exp_out is not None and outcome.output == exp_out),
                    "hard_killed": outcome.hard_killed,
                    "worker_recycled": outcome.worker_recycled,
                    "end_to_end_cpu_ns": comb_ns,
                    "end_to_end_wall_ns": wall_ns,
                    "cpu_within_tol_raw_ns": comb_ns <= (b_cpu_ns + CPU_TOL_NS),
                    "wall_within_tol_raw_ns": wall_ns <= (b_wall_ns + WALL_TOL_NS),
                    "poll_iterations": getattr(runtime, "last_episode_poll_iterations", None) if outcome.admitted else 0,
                    "a02_record": rec_d,
                    "os_observer": obs,
                })
                harness_bqc_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - h0)
        bqc_summary = ctrl.summarize(runtime_lifecycle=runtime.lifecycle_summary())
        bqc_recon = reconcile_block_after_close(
            ru0_ns=ru0_bqc, clk0_ns=clk0_bqc, wall0_ns=w0_bqc,
            a02_ep_combined_cpu_ns=bqc_summary["ledger_global"]["total_combined_cpu_ns"],
            a02_lifecycle_cpu_ns=bqc_summary["ledger_global"]["total_worker_lifecycle_cpu_ns"],
            cg_root=cg_bqc, between_ep_harness_self_cpu_ns=harness_bqc_ns,
        )

        # Part B: 9 Matched Plain-Execution Baselines (exact same algorithm, seeds, inputs, outputs, budgets!)
        ru0_pl, clk0_pl, w0_pl = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
        harness_pl_ns = 0
        led_pl = rt.RtP01Ledger(run_label="t03_plain_9_baselines", learn_calib_cpu_ms=0.0)
        with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB, pin_same_cpu=True) as rt_pl:
            cg_pl = rt_pl.cgroup_root
            rt_pl.warm_start(reason="T03_PLAIN_WARM_START")
            plain_plan = [
                ("M-T03-1-PLAIN", 4 * 800, 2.0, 12.0),
                ("M-T03-2-C2-PLAIN", 500 * 800, 2.0, 12.0),
                ("M-T03-2-C4-PLAIN", 500 * 800, 4.0, 20.0),
            ]
            for grp, tot_iters, c_ms, w_ms in plain_plan:
                bud = _mk_budget(c_ms, w_ms)
                for rep in range(3):
                    seed = 101 + rep
                    exp_out = expected_hash_output(tot_iters, seed)
                    ep_id = f"{grp.lower().replace('-', '_')}_{rep}"
                    fn = PlainIterativeHashCallable(total_iters=tot_iters, seed=seed)
                    rec, obs = observe_persistent_episode(
                        rt_pl, rt,
                        lambda f=fn, b=bud, eid=ep_id, g=grp, eo=exp_out: rt_pl.run_callable(f, b, episode_id=eid, category=g, expected_output=eo),
                    )
                    led_pl.record(rec)
                    h0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    rec_d = rec.to_dict()
                    b_cpu_ns = int(round(c_ms * 1_000_000.0))
                    b_wall_ns = int(round(w_ms * 1_000_000.0))
                    comb_ns = int(rec_d["combined_cpu_ns"])
                    wall_ns = int(rec_d["measured_wall_ns"])
                    matched = (rec_d["output"] == exp_out) and (not rec_d["hard_killed"]) and (rec_d["exception_type"] is None)
                    sink.append({
                        "timestamp_utc": _utc_now(),
                        "mode": "PLAIN",
                        "group": grp,
                        "episode_id": ep_id,
                        "trial": rep,
                        "budget_cpu_ns": b_cpu_ns,
                        "budget_wall_ns": b_wall_ns,
                        "reserve": None,
                        "target_quanta": tot_iters // 800,
                        "iters_per_quantum": 800,
                        "expected_output": exp_out,
                        "status": "COMPLETED" if matched else ("OS_HARD_KILLED" if rec_d["hard_killed"] else "FAILED"),
                        "admitted": True,
                        "admission_reject_reason": None,
                        "effective_work_units": (tot_iters // 800) if matched else 0,
                        "quanta_executed": (tot_iters // 800) if matched else 0,
                        "effective_iters_completed": tot_iters if matched else 0,
                        "max_observed_quantum_cpu_ns": None,
                        "output_exact_match": matched,
                        "hard_killed": bool(rec_d["hard_killed"]),
                        "worker_recycled": bool(rec_d["worker_recycled_after_episode"]),
                        "end_to_end_cpu_ns": comb_ns,
                        "end_to_end_wall_ns": wall_ns,
                        "cpu_within_tol_raw_ns": comb_ns <= (b_cpu_ns + CPU_TOL_NS),
                        "wall_within_tol_raw_ns": wall_ns <= (b_wall_ns + WALL_TOL_NS),
                        "poll_iterations": getattr(rt_pl, "last_episode_poll_iterations", None),
                        "a02_record": rec_d,
                        "os_observer": obs,
                    })
                    harness_pl_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - h0)
        pl_summary = led_pl.summarize(runtime_lifecycle=rt_pl.lifecycle_summary())
        pl_recon = reconcile_block_after_close(
            ru0_ns=ru0_pl, clk0_ns=clk0_pl, wall0_ns=w0_pl,
            a02_ep_combined_cpu_ns=pl_summary["global_all_episodes"]["total_combined_cpu_ns"],
            a02_lifecycle_cpu_ns=pl_summary["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
            cg_root=cg_pl, between_ep_harness_self_cpu_ns=harness_pl_ns,
        )

        atomic_write_json(
            out_json,
            {
                "provenance": prov,
                "numpy_version": _np.__version__,
                "total_submitted_tasks": sink.seq,
                "bqc_controller_summary": bqc_summary,
                "bqc_os_reconciliation": bqc_recon,
                "plain_ledger_summary": pl_summary,
                "plain_os_reconciliation": pl_recon,
            },
        )
        return 0
    except Exception as exc:
        atomic_write_json(
            out_dir / "t03_crash_evidence.json",
            {"error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc(), "persisted_tasks": sink.seq},
        )
        raise


def _obs_sanity_worker(r2_root: Path, lock_json: Path, out_json: Path) -> int:
    if not os.environ.get(AUTH_ENV_KEY):
        return 3
    lock = load_dependency_lock(lock_json)
    _, rt, _, prov = load_arm_modules("R2", r2_root, lock, tag="sanity")
    ru0, clk0, w0 = read_rusage_children_ns(), time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID), time.perf_counter_ns()
    bud = rt.EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=100.0, watchdog_headroom_ms=0.0)
    led = rt.RtP01Ledger(run_label="g4_r2_live_obs_sanity", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS") as runtime:
        cg_root = runtime.cgroup_root
        runtime.warm_start(reason="SANITY_WARM")
        rec, obs = observe_persistent_episode(
            runtime, rt, lambda: runtime.run_probe("BURN_CPU_MS", bud, episode_id="sanity_burn3ms", probe_params={"burn_cpu_ms": 3.0}, expected_output="42\n")
        )
        led.record(rec)
    s = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
    recon = reconcile_block_after_close(
        ru0_ns=ru0, clk0_ns=clk0, wall0_ns=w0,
        a02_ep_combined_cpu_ns=s["global_all_episodes"]["total_combined_cpu_ns"],
        a02_lifecycle_cpu_ns=s["global_all_episodes"]["total_worker_lifecycle_cpu_ns"],
        cg_root=cg_root,
    )
    ok = (
        obs["same_live_worker"] is True
        and obs["indep_reaped_children_rusage_ns"] == 0
        and (obs["indep_live_pid_clock_delta_ns"] or 0) > 1_000_000
        and (obs["indep_cgroup_stat_delta_ns"] or 0) > 1_000_000
        and obs["poll_trace_count"] >= 1
        and recon["indep_block_children_rusage_ns"] > 1_000_000
        and len(recon["residual_worker_cgroups"]) == 0
    )
    atomic_write_json(out_json, {"passed": ok, "rt_sha256": prov["rt_p01"]["sha256"], "a02_measured_cpu_ns": rec.measured_cpu_ns, "obs": obs, "reconciliation": recon})
    return 0 if ok else 1


def _write_holder(holder_path: Path, text: str) -> None:
    try:
        holder_path.parent.mkdir(parents=True, exist_ok=True)
        holder_path.write_text(text + "\n", encoding="utf-8")
    except OSError:
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description="G4-R2-A03-01 V2.0: Exclusive-Lock Timed Harness (T02 + T03)")
    ap.add_argument("--lock-json", required=True)
    ap.add_argument("--r1b-dir")
    ap.add_argument("--r2a-dir")
    ap.add_argument("--r2-dir")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--lock-file", default="/tmp/omega_v3_shared/heavy_bench.lock")
    ap.add_argument("--holder-file", default="/tmp/omega_v3_shared/heavy_bench.holder")
    ap.add_argument("--g4-r2-authorized", action="store_true")
    ap.add_argument("--preflight-nontimed", action="store_true")
    ap.add_argument("--arm-worker", action="store_true")
    ap.add_argument("--cold-worker", action="store_true")
    ap.add_argument("--t03-worker", action="store_true")
    ap.add_argument("--obs-sanity-worker", action="store_true")
    ap.add_argument("--arm-name")
    ap.add_argument("--arm-dir")
    ap.add_argument("--worker-mode", default="full")
    ap.add_argument("--budget-cpu-ms", type=float)
    ap.add_argument("--budget-wall-ms", type=float)
    ap.add_argument("--trial-idx", type=int)
    ap.add_argument("--out-json")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    lock_json = Path(args.lock_json).resolve()

    if args.arm_worker:
        return _arm_worker_main(args.arm_name, Path(args.arm_dir).resolve(), lock_json, out_dir, Path(args.out_json).resolve(), args.worker_mode)
    if args.cold_worker:
        return _cold_worker_main(args.arm_name, Path(args.arm_dir).resolve(), lock_json, args.budget_cpu_ms, args.budget_wall_ms, args.trial_idx, Path(args.out_json).resolve())
    if args.t03_worker:
        return _t03_worker_main(Path(args.r2_dir).resolve(), lock_json, out_dir, Path(args.out_json).resolve())
    if args.obs_sanity_worker:
        return _obs_sanity_worker(Path(args.r2_dir).resolve(), lock_json, Path(args.out_json).resolve())

    lock = load_dependency_lock(lock_json)
    arm_dirs = {
        "R1b": Path(args.r1b_dir).resolve(),
        "R2a": Path(args.r2a_dir).resolve(),
        "R2": Path(args.r2_dir).resolve(),
    }
    prov = verify_all_arms_provenance(arm_dirs, lock)
    outer_cg = read_self_cgroup_path()

    if args.preflight_nontimed:
        unauth = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--arm-worker", "--arm-name", "R2", "--arm-dir", str(arm_dirs["R2"]), "--lock-json", str(lock_json), "--out-dir", str(out_dir), "--out-json", str(out_dir / "unauth.json")],
            capture_output=True, text=True,
        )
        env_tok = dict(os.environ)
        env_tok[AUTH_ENV_KEY] = secrets.token_hex(16)
        sanity_json = out_dir / "t02_preflight_live_observer_sanity.json"
        san = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--obs-sanity-worker", "--r2-dir", str(arm_dirs["R2"]), "--lock-json", str(lock_json), "--out-dir", str(out_dir), "--out-json", str(sanity_json)],
            env=env_tok, capture_output=True, text=True,
        )
        san_data = json.loads(sanity_json.read_text(encoding="utf-8")) if sanity_json.is_file() else {"passed": False, "stderr": san.stderr}
        passed = (
            prov["all_three_arms_verified"]
            and unauth.returncode == 3
            and san.returncode == 0
            and bool(san_data.get("passed"))
            and ("non-systemd" in outer_cg)
        )
        atomic_write_json(
            out_dir / "t02_preflight_summary.json",
            {"passed": passed, "outer_cgroup_path": outer_cg, "unauth_refused_rc3": (unauth.returncode == 3), "provenance": prov, "live_observer_sanity": san_data},
        )
        print(f"[T02/T03 PREFLIGHT] passed={passed} outer_cg={outer_cg} unauth_rc={unauth.returncode} live_obs_ok={san_data.get('passed')} poll_traces={san_data.get('obs', {}).get('poll_trace_count')}")
        return 0 if passed else 1

    if not args.g4_r2_authorized:
        print("BLOCKED: Formal timed execution requires --g4-r2-authorized.", file=sys.stderr)
        return 2
    if "non-systemd" not in outer_cg:
        print(f"BLOCKED: Outer harness must run in /non-systemd, got {outer_cg}", file=sys.stderr)
        return 2

    lock_path = Path(args.lock_file)
    holder_path = Path(args.holder_file)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o666)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        print(f"BLOCKED: {lock_path} is currently held by another process.", file=sys.stderr)
        return 4

    t_start_ns = time.perf_counter_ns()
    ts_start = _utc_now()
    _write_holder(holder_path, f"BUSY agent=A03 pid={os.getpid()} utc_start={ts_start} task=g4_r2_a03_01_t02_t03")
    exit_code = 1
    try:
        worker_env = dict(os.environ)
        worker_env[AUTH_ENV_KEY] = secrets.token_hex(24)
        for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
            worker_env[k] = "1"
        worker_env["PYTHONDONTWRITEBYTECODE"] = "1"

        master: Dict[str, Any] = {
            "task_id": "G4-R2-A03-01-T02-T03-TIMED",
            "timestamp_start_utc": ts_start,
            "outer_cgroup_path": outer_cg,
            "provenance": prov,
            "t02_arms": {},
            "t03": None,
        }

        # 1. T02 Core + Lifecycle on R1b and R2 (`63 core + 6 lifecycle = 69` per arm)
        for arm in ("R1b", "R2"):
            print(f"=== [T02] Launching isolated arm worker: {arm} (full: 57 core + 6 lifecycle) ===", flush=True)
            arm_json = out_dir / f"t02_{arm}_summary.json"
            p = subprocess.run(
                [sys.executable, "-B", str(Path(__file__).resolve()), "--arm-worker", "--arm-name", arm, "--arm-dir", str(arm_dirs[arm]), "--worker-mode", "full", "--lock-json", str(lock_json), "--out-dir", str(out_dir), "--out-json", str(arm_json)],
                env=worker_env,
            )
            if p.returncode != 0:
                raise RuntimeError(f"Arm worker {arm} failed with rc={p.returncode}")

            # B1_2 isolated cold-start subprocesses (6/arm)
            cold_files = []
            for c_ms, w_ms, tag in ((2.0, 8.0, "c2"), (4.0, 12.0, "c4")):
                for rep in range(3):
                    cj = out_dir / f"t02_{arm}_cold_{tag}_{rep}.json"
                    pc = subprocess.run(
                        [sys.executable, "-B", str(Path(__file__).resolve()), "--cold-worker", "--arm-name", arm, "--arm-dir", str(arm_dirs[arm]), "--lock-json", str(lock_json), "--out-dir", str(out_dir), "--budget-cpu-ms", str(c_ms), "--budget-wall-ms", str(w_ms), "--trial-idx", str(rep), "--out-json", str(cj)],
                        env=worker_env,
                    )
                    if pc.returncode != 0:
                        raise RuntimeError(f"Cold worker {arm} {tag}_{rep} failed rc={pc.returncode}")
                    cold_files.append(str(cj.name))
            master["t02_arms"][arm] = {"summary_file": arm_json.name, "cold_files": cold_files}
            print(f"=== [T02] Completed {arm}: 57 core-in-worker + 6 cold + 6 B3_3 = 69 episodes ===", flush=True)

        # 2. T02 Pre-Registered R2a Attribution Control (21 episodes: B2_1=12, B3_1=6, B_SUPP=3)
        print("=== [T02/ATTR] Launching isolated R2a attribution worker (21 episodes) ===", flush=True)
        r2a_json = out_dir / "t02_R2a_summary.json"
        p_r2a = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--arm-worker", "--arm-name", "R2a", "--arm-dir", str(arm_dirs["R2a"]), "--worker-mode", "r2a_attr", "--lock-json", str(lock_json), "--out-dir", str(out_dir), "--out-json", str(r2a_json)],
            env=worker_env,
        )
        if p_r2a.returncode != 0:
            raise RuntimeError(f"R2a attribution worker failed with rc={p_r2a.returncode}")
        master["t02_arms"]["R2a"] = {"summary_file": r2a_json.name, "cold_files": [], "role": "R2A_ATTRIBUTION_21"}
        print("=== [T02/ATTR] Completed R2a attribution: 21 episodes ===", flush=True)

        # 3. T03 Bounded-Quantum & Counterexamples (27 submitted tasks on final R2)
        print("=== [T03] Launching isolated T03 worker on final R2 (27 submitted tasks) ===", flush=True)
        t03_json = out_dir / "t03_summary.json"
        p_t03 = subprocess.run(
            [sys.executable, "-B", str(Path(__file__).resolve()), "--t03-worker", "--r2-dir", str(arm_dirs["R2"]), "--lock-json", str(lock_json), "--out-dir", str(out_dir), "--out-json", str(t03_json)],
            env=worker_env,
        )
        if p_t03.returncode != 0:
            raise RuntimeError(f"T03 worker failed with rc={p_t03.returncode}")
        master["t03"] = {"summary_file": t03_json.name}
        print("=== [T03] Completed 27 submitted tasks ===", flush=True)

        elapsed_s = round((time.perf_counter_ns() - t_start_ns) / 1e9, 4)
        master["timestamp_end_utc"] = _utc_now()
        master["total_elapsed_wall_s"] = elapsed_s
        atomic_write_json(out_dir / "t02_t03_master_receipt.json", master)
        print(f"[T02+T03 DONE] 126 core + 12 lifecycle + 21 R2a attr + 27 T03 submitted completed in {elapsed_s}s", flush=True)
        exit_code = 0
        return 0
    finally:
        _write_holder(holder_path, f"IDLE last_agent=A03 pid={os.getpid()} utc_end={_utc_now()} exit_code={exit_code} task=g4_r2_a03_01_t02_t03")
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
