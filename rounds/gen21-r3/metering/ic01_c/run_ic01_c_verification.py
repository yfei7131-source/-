"""PROJECT Ω / Gen-21-R3-IC01-C: Single Locked Candidate Verification & Directed Non-Blind Regression Suite.

Executes inside ext4 `/tmp/omega_v3_scratch/A02/ic01_c/` under non-blocking exclusive
`flock -n /tmp/omega_v3_shared/heavy_bench.lock` with single-thread BLAS/OMP variables.
Produces all raw JSONL, CSV, JSON, and log artifacts under `ic01_c/` without modifying any
historical `rounds/gen21-r3/metering/data/`, `logs/`, `PREREGISTRATION_METERING_R3.json`,
or `rounds/gen21-r2/` files.
"""

from __future__ import annotations

import csv
import json
import os
import platform
import resource
import signal
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

IC01C_DIR = Path(__file__).resolve().parent
METERING_DIR = IC01C_DIR.parent
REPO_ROOT = METERING_DIR.parent.parent.parent
DATA_DIR = IC01C_DIR / "data"
LOGS_DIR = IC01C_DIR / "logs"

sys.path.insert(0, str(METERING_DIR / "src"))

import resource_meter_r3 as rm


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def _write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _burn_cpu_ms(ms: float) -> float:
    tgt_ns = int(round(ms * 1_000_000))
    t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    x = 1
    while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < tgt_ns:
        for _ in range(300):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) / 1e6


def _timeval_to_ns(sec: float) -> int:
    return int(round(sec * 1_000_000)) * 1_000


def _list_ep_cgroups(cg_root: str) -> List[str]:
    try:
        return sorted(n for n in os.listdir(cg_root) if n.startswith("ep_"))
    except OSError:
        return []


# ============================================================================
# Synthetic Non-Blind Directed Workloads (Zero A03 Blind Content)
# ============================================================================

def _wk_fast_ok() -> Dict[str, Any]:
    return {"output": "42\n", "channel": "FAST_OK"}


def _wk_burn_ok(burn_ms: float) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        dt = _burn_cpu_ms(burn_ms)
        return {"output": "42\n", "channel": "BURN_OK", "e2e_cpu_ms": round(dt, 4), "e2e_wall_ms": round(dt, 4)}
    return _fn


def _wk_sleep_then_burn(sleep_ms: float, burn_ms: float) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        time.sleep(sleep_ms / 1000.0)
        dt = _burn_cpu_ms(burn_ms)
        return {"output": "42\n", "channel": "SLEEP_BURN_OK", "e2e_cpu_ms": round(dt, 4)}
    return _fn


def _wk_sleep_only(sleep_ms: float) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        time.sleep(sleep_ms / 1000.0)
        return {"output": "42\n", "channel": "SLEEP_OK"}
    return _fn


def _wk_exc_after_burn(burn_ms: float) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        _burn_cpu_ms(burn_ms)
        raise RuntimeError("IC01C_SYNTHETIC_EXCEPTION")
    return _fn


def _wk_b7_abstain() -> Dict[str, Any]:
    dt = _burn_cpu_ms(0.2)
    return {"output": "<ABSTAIN>", "channel": "B7_VOLUNTARY_ABSTAIN", "e2e_cpu_ms": round(dt, 4)}


def _wk_long_utf8_output() -> Dict[str, Any]:
    return {"output": ("知识测试" * 10) + "\n", "channel": "LONG_UTF8_OUTPUT"}  # 121 bytes (> 64 B)


def _wk_multigen_normal(each_ms: float = 4.0) -> Callable[[], Dict[str, Any]]:
    """3-generation normal exit: child -> grandchild -> great-grandchild, each burning `each_ms`."""
    def _fn() -> Dict[str, Any]:
        g1 = os.fork()
        if g1 == 0:
            g2 = os.fork()
            if g2 == 0:
                _burn_cpu_ms(each_ms)
                os._exit(0)
            _burn_cpu_ms(each_ms)
            os.waitpid(g2, 0)
            os._exit(0)
        _burn_cpu_ms(each_ms)
        os.waitpid(g1, 0)
        return {"output": "MULTIGEN_OK\n", "channel": "MULTIGEN_3GEN_DONE"}
    return _fn


def _wk_mem_blowup(alloc_mb: int = 512) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        buf = bytearray(alloc_mb * 1024 * 1024)
        for i in range(0, len(buf), 4096):
            buf[i] = 1
        return {"output": "UNEXPECTED_ALLOC\n", "channel": "MEM_NOT_CONTAINED"}
    return _fn


def _wk_spin() -> Dict[str, Any]:
    x = 1
    while True:
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


def _wk_sigterm_ignore_spin() -> Dict[str, Any]:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    return _wk_spin()


def _wk_seq_shortlived(count: int = 4, each_ms: float = 2.0) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        for _ in range(count):
            g = os.fork()
            if g == 0:
                _burn_cpu_ms(each_ms)
                os._exit(0)
            os.waitpid(g, 0)
        return {"output": "SEQ_OK\n", "channel": "SEQ_SHORTLIVED_DONE"}
    return _fn


def _wk_setsid_single_escape() -> Dict[str, Any]:
    g = os.fork()
    if g == 0:
        os.setsid()
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        _wk_spin()
    time.sleep(5.0)
    return {"output": "<ABSTAIN>", "channel": "SETSID_SINGLE_UNEXPECTED"}


def _wk_doublefork_setsid_escape() -> Dict[str, Any]:
    g1 = os.fork()
    if g1 == 0:
        g2 = os.fork()
        if g2 == 0:
            os.setsid()
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            _wk_spin()
        os._exit(0)
    os.waitpid(g1, 0)
    time.sleep(5.0)
    return {"output": "<ABSTAIN>", "channel": "DBLFORK_SETSID_UNEXPECTED"}


# ============================================================================
# Part 1: OS Capability Probe
# ============================================================================

def run_part1_os_probe() -> Tuple[Dict[str, Any], rm.SubprocessIsolatedRunner]:
    caps_before = asdict(rm.probe_platform_timing_capabilities())
    ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    runner = rm.SubprocessIsolatedRunner(pin_same_cpu=True)
    ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    caps_after = asdict(rm.probe_platform_timing_capabilities())

    probe = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host_os": platform.platform(),
        "kernel": platform.release(),
        "python": platform.python_version(),
        "numpy_eagerly_loaded_by_meter": "numpy" in sys.modules,
        "env_threads": {
            k: os.environ.get(k)
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
        },
        "capabilities_before_runner_init": caps_before,
        "capabilities_after_runner_init": caps_after,
        "delegation_method": runner.delegation_method,
        "cgroup_root": runner.cgroup_root,
        "delegation_bootstrap_wall_ms": round(runner.delegation_bootstrap_wall_ns / 1e6, 4),
        "delegation_bootstrap_cpu_ms": round(runner.delegation_bootstrap_cpu_ns / 1e6, 4),
        "delegation_rusage_children_delta_ns": (
            (_timeval_to_ns(ru1.ru_utime) - _timeval_to_ns(ru0.ru_utime))
            + (_timeval_to_ns(ru1.ru_stime) - _timeval_to_ns(ru0.ru_stime))
        ),
        "live_control_basis": runner.live_control_basis,
        "pin_same_cpu": runner.pin_same_cpu,
        "poll_sleep_fine_s": runner.poll_sleep_fine_s,
        "poll_sleep_coarse_s": runner.poll_sleep_coarse_s,
        "set_rlimit_cpu_backstop": runner.set_rlimit_cpu_backstop,
    }
    return probe, runner


# ============================================================================
# Part 2: Directed Non-Blind Matrix (Frozen PRODUCTION_BUDGET vs DIAGNOSTIC, N=2)
# ============================================================================

def _run_one_trial_with_same_boundary_os_check(
    *,
    runner: rm.SubprocessIsolatedRunner,
    case_id: str,
    group: str,
    trial: int,
    mode: str,
    budget: rm.EpisodeBudgetSpec,
    task_fn: Callable[[], Dict[str, Any]],
    expected_output: Optional[str],
    is_unidentifiable: bool,
    enforce_output_cap: bool,
) -> Tuple[rm.MeteredEpisodeRecord, Dict[str, Any]]:
    my_pid = os.getpid()
    pre_children = rm._read_direct_children(my_pid)
    pre_cgs = _list_ep_cgroups(runner.cgroup_root)

    # Same-boundary outer OS observation bracketing ONLY the production metering call
    ru_ch0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    t_self0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_wall0 = time.perf_counter_ns()

    ep_id = f"{case_id}_t{trial}"
    if mode == "IN_PROCESS":
        rec = rm.meter_in_process(
            task_fn,
            budget,
            episode_id=ep_id,
            category=case_id,
            expected_output=expected_output,
            is_unidentifiable=is_unidentifiable,
            enforce_output_cap=enforce_output_cap,
        )
    else:
        rec = runner.run_callable(
            task_fn,
            budget,
            episode_id=ep_id,
            category=case_id,
            expected_output=expected_output,
            is_unidentifiable=is_unidentifiable,
            enforce_output_cap=enforce_output_cap,
        )

    t_wall1 = time.perf_counter_ns()
    t_self1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru_ch1 = resource.getrusage(resource.RUSAGE_CHILDREN)

    post_children = rm._read_direct_children(my_pid) - pre_children
    post_cgs = sorted(set(_list_ep_cgroups(runner.cgroup_root)) - set(pre_cgs))
    rescue_needed = bool(post_children or post_cgs or rec.cgroup_procs_remaining_after_cleanup > 0)
    if post_children:
        for dp in sorted(post_children):
            try:
                os.kill(dp, signal.SIGKILL)
            except OSError:
                pass
            try:
                os.wait4(dp, 0)
            except ChildProcessError:
                pass

    indep_child_ns = (
        max(0, _timeval_to_ns(ru_ch1.ru_utime) - _timeval_to_ns(ru_ch0.ru_utime))
        + max(0, _timeval_to_ns(ru_ch1.ru_stime) - _timeval_to_ns(ru_ch0.ru_stime))
    )
    indep_self_ns = max(0, t_self1 - t_self0)
    indep_wall_ns = max(0, t_wall1 - t_wall0)

    if mode == "IN_PROCESS":
        # In-process self CPU is measured inside rec.measured_cpu_ns; outer gap is wrapper call overhead
        outer_cpu_gap_ns = indep_self_ns - rec.measured_cpu_ns
        child_os_diff_ns = indep_child_ns - rec.descendants_cpu_ns
    else:
        outer_cpu_gap_ns = indep_self_ns - rec.parent_monitor_cpu_ns
        child_os_diff_ns = indep_child_ns - rec.measured_cpu_ns
    outer_wall_gap_ns = indep_wall_ns - rec.measured_wall_ns

    # Exact integer conservation check
    rm.validate_record_conservation(rec)

    row = {
        "group": group,
        "case_id": case_id,
        "trial": trial,
        "execution_mode": rec.execution_mode,
        "budget_cpu_ms": rec.budget_cpu_ms,
        "budget_wall_ms": rec.budget_wall_ms,
        "budget_output_bytes": rec.budget_output_bytes,
        "outcome_class": rec.outcome_class,
        "termination_reason": rec.termination_reason,
        "hard_killed": rec.hard_killed,
        "exit_code": rec.exit_code,
        "termination_signal": rec.termination_signal,
        "exception_type": rec.exception_type,
        "reaped_process_count": rec.reaped_process_count,
        "direct_child_cpu_ns": rec.direct_child_cpu_ns,
        "descendants_cpu_ns": rec.descendants_cpu_ns,
        "measured_cpu_ns": rec.measured_cpu_ns,
        "parent_monitor_cpu_ns": rec.parent_monitor_cpu_ns,
        "combined_cpu_ns": rec.combined_cpu_ns,
        "measured_wall_ns": rec.measured_wall_ns,
        "termination_latency_ns": rec.termination_latency_ns,
        "measured_cpu_ms": rec.measured_cpu_ms,
        "parent_monitor_cpu_ms": rec.parent_monitor_cpu_ms,
        "combined_cpu_ms": rec.combined_cpu_ms,
        "measured_wall_ms": rec.measured_wall_ms,
        "termination_latency_ms": rec.termination_latency_ms,
        "strict_cpu_overrun": rec.strict_cpu_overrun,
        "tolerance_cpu_overrun": rec.tolerance_cpu_overrun,
        "cpu_overrun_ns": rec.cpu_overrun_ns,
        "combined_strict_cpu_overrun": rec.combined_strict_cpu_overrun,
        "combined_tolerance_cpu_overrun": rec.combined_tolerance_cpu_overrun,
        "combined_cpu_overrun_ns": rec.combined_cpu_overrun_ns,
        "strict_wall_overrun": rec.strict_wall_overrun,
        "tolerance_wall_overrun": rec.tolerance_wall_overrun,
        "wall_overrun_ns": rec.wall_overrun_ns,
        "output_bytes_len": rec.output_bytes_len,
        "output_truncated": rec.output_truncated,
        "output_byte_overrun": rec.output_byte_overrun,
        "peak_rss_bytes": rec.peak_rss_bytes,
        "cpu_measurement_source": rec.cpu_measurement_source,
        "cpu_is_estimated": rec.cpu_is_estimated,
        "cgroup_v2_used": rec.cgroup_v2_used,
        "cgroup_cpu_stat_usage_ns": rec.cgroup_cpu_stat_usage_ns,
        "child_pre_cgroup_cpu_ns": rec.child_pre_cgroup_cpu_ns,
        "cgroup_procs_remaining": rec.cgroup_procs_remaining_after_cleanup,
        "trigger_observed_child_cpu_ns": rec.trigger_observed_child_cpu_ns,
        "trigger_observed_parent_cpu_ns": rec.trigger_observed_parent_cpu_ns,
        "trigger_observed_combined_cpu_ns": rec.trigger_observed_combined_cpu_ns,
        "trigger_observed_wall_ns": rec.trigger_observed_wall_ns,
        "indep_child_os_ns": indep_child_ns,
        "indep_self_os_ns": indep_self_ns,
        "indep_wall_os_ns": indep_wall_ns,
        "child_os_diff_ns": child_os_diff_ns,
        "outer_cpu_gap_ns": outer_cpu_gap_ns,
        "outer_wall_gap_ns": outer_wall_gap_ns,
        "zero_orphans_and_cgroups": not rescue_needed,
        "observer_rescue_needed": rescue_needed,
    }
    return rec, row


def run_part2_directed_matrix(runner: rm.SubprocessIsolatedRunner) -> Dict[str, Any]:
    # Frozen test matrix: PRODUCTION_BUDGET (Pareto 2/4/8/12/20 ms, wall=2B+4ms) vs DIAGNOSTIC (adversarial)
    matrix: List[Tuple[str, str, str, rm.EpisodeBudgetSpec, Callable[[], Dict[str, Any]], Optional[str], bool, bool]] = [
        # --- PRODUCTION_BUDGET (Formal Pareto Budgets: 2/8, 4/12, 8/20, 12/28, 20/44 ms; tol 0.20/0.50 ms; 384 MiB; 64 B) ---
        ("PRODUCTION_BUDGET", "prod_fast_inproc_c2_w8", "IN_PROCESS", rm.EpisodeBudgetSpec(2.0, 8.0, 64), _wk_fast_ok, "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_fast_subproc_c2_w8", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(2.0, 8.0, 64), _wk_fast_ok, "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_fast_subproc_c4_w12", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 12.0, 64), _wk_fast_ok, "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_burn1_subproc_c4_w12", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 12.0, 64), _wk_burn_ok(1.0), "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_burn3_subproc_c8_w20", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(8.0, 20.0, 64), _wk_burn_ok(3.0), "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_burn3_subproc_c12_w28", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(12.0, 28.0, 64), _wk_burn_ok(3.0), "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_sleep10_burn3_c12_w28", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(12.0, 28.0, 64), _wk_sleep_then_burn(10.0, 3.0), "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_sleep12_normal_c20_w44", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(20.0, 44.0, 64), _wk_sleep_only(12.0), "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_exc_subproc_c8_w20", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(8.0, 20.0, 64), _wk_exc_after_burn(1.0), "42\n", False, False),
        ("PRODUCTION_BUDGET", "prod_abstain_b7_inproc_c4_w12", "IN_PROCESS", rm.EpisodeBudgetSpec(4.0, 12.0, 64), _wk_b7_abstain, None, True, False),
        ("PRODUCTION_BUDGET", "prod_mem_guard_c20_w44", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(20.0, 44.0, 64, rlimit_as_mb=384), _wk_mem_blowup(512), None, False, False),
        ("PRODUCTION_BUDGET", "prod_output_cap_inproc_c4_w12", "IN_PROCESS", rm.EpisodeBudgetSpec(4.0, 12.0, 64), _wk_long_utf8_output, None, False, True),
        # --- DIAGNOSTIC (Adversarial & Prior-Evidence Non-Pareto Configs, Strictly Separate from Formal Pareto) ---
        ("DIAGNOSTIC", "diag_s3a_multigen_normal_c20_w80", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(20.0, 80.0, 64), _wk_multigen_normal(4.0), "MULTIGEN_OK\n", False, False),
        ("DIAGNOSTIC", "diag_s3b_seq_shortlived_4x2ms_c4_w40", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 40.0, 64), _wk_seq_shortlived(4, 2.0), None, False, False),
        ("DIAGNOSTIC", "diag_s3b_seq_shortlived_4x2ms_c5_w40", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(5.0, 40.0, 64), _wk_seq_shortlived(4, 2.0), None, False, False),
        ("DIAGNOSTIC", "diag_s3c1_setsid_single_c4_w20", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 20.0, 64), _wk_setsid_single_escape, None, False, False),
        ("DIAGNOSTIC", "diag_s3c2_doublefork_setsid_c4_w20", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 20.0, 64), _wk_doublefork_setsid_escape, None, False, False),
        ("DIAGNOSTIC", "diag_spin_c4_w60", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 60.0, 64), _wk_spin, None, False, False),
        ("DIAGNOSTIC", "diag_spin_c12_w60", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(12.0, 60.0, 64), _wk_spin, None, False, False),
        ("DIAGNOSTIC", "diag_spin_c20_w60", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(20.0, 60.0, 64), _wk_spin, None, False, False),
        ("DIAGNOSTIC", "diag_sleep_kill_c20_w6", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(20.0, 6.0, 64), _wk_sleep_only(5000.0), None, False, False),
        ("DIAGNOSTIC", "diag_sleep_kill_c5_w25", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(5.0, 25.0, 64), _wk_sleep_only(5000.0), None, False, False),
        ("DIAGNOSTIC", "diag_sleep_kill_c20_w40", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(20.0, 40.0, 64), _wk_sleep_only(5000.0), None, False, False),
        ("DIAGNOSTIC", "diag_sigterm_ignore_c4_w20", "SUBPROCESS_ISOLATED", rm.EpisodeBudgetSpec(4.0, 20.0, 64), _wk_sigterm_ignore_spin, None, False, False),
        ("DIAGNOSTIC", "diag_output_overrun_detect_c4_w12", "IN_PROCESS", rm.EpisodeBudgetSpec(4.0, 12.0, 64), _wk_long_utf8_output, None, False, False),
    ]

    ledger_all = rm.FullPopulationLedger(run_label="ic01_c_directed_all")
    ledger_prod = rm.FullPopulationLedger(run_label="ic01_c_directed_production")
    ledger_diag = rm.FullPopulationLedger(run_label="ic01_c_directed_diagnostic")

    raw_recs: List[Dict[str, Any]] = []
    trial_rows: List[Dict[str, Any]] = []

    for grp, cid, mode, bud, fn, exp, is_unid, enf_cap in matrix:
        for tr in range(2):  # N=2 locked per config
            rec, row = _run_one_trial_with_same_boundary_os_check(
                runner=runner,
                case_id=cid,
                group=grp,
                trial=tr,
                mode=mode,
                budget=bud,
                task_fn=fn,
                expected_output=exp,
                is_unidentifiable=is_unid,
                enforce_output_cap=enf_cap,
            )
            ledger_all.record(rec)
            if grp == "PRODUCTION_BUDGET":
                ledger_prod.record(rec)
            else:
                ledger_diag.record(rec)
            raw_recs.append(rec.to_dict())
            trial_rows.append(row)

    sum_all = ledger_all.assert_conservation()
    sum_prod = ledger_prod.assert_conservation()
    sum_diag = ledger_diag.assert_conservation()

    _write_jsonl(DATA_DIR / "ic01_c_directed_episodes_raw.jsonl", raw_recs)
    _write_csv(DATA_DIR / "ic01_c_directed_trials.csv", trial_rows)

    subproc_rows = [r for r in trial_rows if r["execution_mode"] == "SUBPROCESS_ISOLATED"]
    max_child_diff_us = max((abs(r["child_os_diff_ns"]) / 1000.0 for r in subproc_rows), default=0.0)
    max_outer_cpu_gap_ms = max((abs(r["outer_cpu_gap_ns"]) / 1e6 for r in subproc_rows), default=0.0)
    max_outer_wall_gap_ms = max((abs(r["outer_wall_gap_ns"]) / 1e6 for r in subproc_rows), default=0.0)
    zero_orphans_all = all(r["zero_orphans_and_cgroups"] for r in trial_rows)
    any_rescue = any(r["observer_rescue_needed"] for r in trial_rows)

    prod_rows = [r for r in trial_rows if r["group"] == "PRODUCTION_BUDGET"]
    prod_comb_tol_over = [f"{r['case_id']}#{r['trial']}" for r in prod_rows if r["combined_tolerance_cpu_overrun"]]
    prod_wall_tol_over = [f"{r['case_id']}#{r['trial']}" for r in prod_rows if r["tolerance_wall_overrun"]]
    prod_out_over = [f"{r['case_id']}#{r['trial']}" for r in prod_rows if r["output_byte_overrun"]]

    return {
        "total_trials": len(trial_rows),
        "production_trials": len(prod_rows),
        "diagnostic_trials": len(trial_rows) - len(prod_rows),
        "all_conserved": (
            sum_all["conservation_check"]["all_conserved"]
            and sum_prod["conservation_check"]["all_conserved"]
            and sum_diag["conservation_check"]["all_conserved"]
        ),
        "zero_orphans_and_cgroups_all": zero_orphans_all,
        "observer_rescue_needed_any": any_rescue,
        "subprocess_os_truth_check": {
            "subprocess_trials": len(subproc_rows),
            "max_abs_child_rusage_diff_us": round(max_child_diff_us, 3),
            "max_abs_outer_parent_cpu_gap_ms": round(max_outer_cpu_gap_ms, 4),
            "max_abs_outer_wall_gap_ms": round(max_outer_wall_gap_ms, 4),
        },
        "production_budget_gate_check": {
            "total_production_trials": len(prod_rows),
            "combined_tolerance_cpu_overruns": len(prod_comb_tol_over),
            "combined_tolerance_cpu_overrun_ids": prod_comb_tol_over,
            "tolerance_wall_overruns": len(prod_wall_tol_over),
            "tolerance_wall_overrun_ids": prod_wall_tol_over,
            "output_byte_overruns": len(prod_out_over),
            "output_byte_overrun_ids": prod_out_over,
            "zero_production_overruns": (
                len(prod_comb_tol_over) == 0 and len(prod_wall_tol_over) == 0 and len(prod_out_over) == 0
            ),
        },
        "ledger_all_summary": sum_all,
        "ledger_production_summary": sum_prod,
        "ledger_diagnostic_summary": sum_diag,
    }


# ============================================================================
# Part 3: C04 Amortization (Empty + Mixed N=6 Suite in IN_PROCESS & SUBPROCESS_ISOLATED)
# ============================================================================

def run_part3_c04_amortization(runner: rm.SubprocessIsolatedRunner) -> Dict[str, Any]:
    # 3A. Empty ledger check
    empty_l = rm.FullPopulationLedger(run_label="c04_empty_batch", learn_calib_cpu_ms=64.8)
    empty_sum = empty_l.assert_conservation()

    # 3B. Mixed N=6 suite (2 solvable, 1 solvable abstain, 1 B7 unidentifiable, 1 exception, 1 solvable burn)
    class _MixedSyntheticModel:
        def solve_episode(self, prompt: str, max_output_bytes: int = 64) -> Dict[str, Any]:
            if prompt == "EXC":
                _burn_cpu_ms(0.5)
                raise ValueError("SYNTH_MIXED_EXC")
            if prompt == "ABSTAIN":
                return {"output": "<ABSTAIN>", "channel": "VOLUNTARY_ABSTAIN"}
            if prompt == "B7":
                _burn_cpu_ms(0.4)
                return {"output": "<ABSTAIN>", "channel": "B7_ABSTAIN"}
            if prompt == "BURN":
                _burn_cpu_ms(0.8)
                return {"output": "99\n", "channel": "OK_BURN"}
            return {"output": "42\n", "channel": "OK_FAST"}

    suites = {
        1: {
            "Solvable_Mix": [
                ("FAST1", "42\n", "f1"),
                ("FAST2", "42\n", "f2"),
                ("ABSTAIN", "42\n", "ab"),
                ("EXC", "42\n", "ex"),
                ("BURN", "99\n", "bn"),
            ],
            "B7_Unidentifiable_And_Adversarial": [
                ("B7", "<ABSTAIN>", "b7"),
            ],
        }
    }
    cats = ["Solvable_Mix", "B7_Unidentifiable_And_Adversarial"]
    b12 = rm.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)

    ip_sum, ip_cats, _ = rm.evaluate_suite_full_population(
        lambda: _MixedSyntheticModel(), suites, [1], cats, b12,
        learn_calib_cpu_ms=64.8, execution_mode="IN_PROCESS", run_label="c04_mixed_inproc",
    )
    sp_sum, sp_cats, _ = rm.evaluate_suite_full_population(
        lambda: _MixedSyntheticModel(), suites, [1], cats, b12,
        learn_calib_cpu_ms=64.8, execution_mode="SUBPROCESS_ISOLATED", runner=runner, run_label="c04_mixed_subproc",
    )

    def _check_amort(summary: Dict[str, Any]) -> Dict[str, Any]:
        g = summary["global_all_episodes"]
        n = g["total_episodes"]
        exp_comb = round(((g["total_combined_cpu_ns"] + 64_800_000) / n) / 1e6, 4)
        exp_child = round(((g["total_measured_cpu_ns"] + 64_800_000) / n) / 1e6, 4)
        return {
            "total_episodes": n,
            "total_measured_cpu_ns": g["total_measured_cpu_ns"],
            "total_parent_monitor_cpu_ns": g["total_parent_monitor_cpu_ns"],
            "total_combined_cpu_ns": g["total_combined_cpu_ns"],
            "learn_calib_cpu_ns": g["learn_calib_cpu_ns"],
            "reported_amortized_cpu_ms_per_episode": g["amortized_cpu_ms_per_episode"],
            "reported_amortized_combined_ms": g["amortized_combined_cpu_ms_per_episode"],
            "reported_amortized_child_only_ms": g["amortized_child_only_cpu_ms_per_episode"],
            "expected_combined_amort_ms": exp_comb,
            "expected_child_only_amort_ms": exp_child,
            "exact_combined_match": (g["amortized_cpu_ms_per_episode"] == exp_comb and g["amortized_combined_cpu_ms_per_episode"] == exp_comb),
            "exact_child_diag_match": (g["amortized_child_only_cpu_ms_per_episode"] == exp_child),
            "combined_strict_cpu_overruns": g["combined_strict_cpu_overruns"],
            "combined_tolerance_cpu_overruns": g["combined_tolerance_cpu_overruns"],
            "strict_cpu_overruns_child": g["strict_cpu_overruns"],
            "tolerance_cpu_overruns_child": g["tolerance_cpu_overruns"],
            "exceptions": g["exceptions"],
            "conserved": summary["conservation_check"]["all_conserved"],
        }

    return {
        "empty_batch": {
            "total_episodes": empty_sum["global_all_episodes"]["total_episodes"],
            "amortization_valid": empty_sum["global_all_episodes"]["amortization_valid"],
            "amortization_basis": empty_sum["global_all_episodes"]["amortization_basis"],
            "amortized_cpu_ms_per_episode": empty_sum["global_all_episodes"]["amortized_cpu_ms_per_episode"],
            "mean_measured_cpu_ms": empty_sum["global_all_episodes"]["mean_measured_cpu_ms"],
            "conserved": empty_sum["conservation_check"]["all_conserved"],
        },
        "mixed_6ep_in_process": _check_amort(ip_sum),
        "mixed_6ep_subprocess_isolated": _check_amort(sp_sum),
        "mixed_6ep_subproc_cat_rows": sp_cats,
    }


# ============================================================================
# Part 4: Minimal Normal Solver Output Invariance (Unmodified OmegaLPMR2)
# ============================================================================

def run_part4_solver_invariance(runner: rm.SubprocessIsolatedRunner) -> Dict[str, Any]:
    r2_src = str(REPO_ROOT / "rounds" / "gen21-r2" / "src")
    r2_tests = str(REPO_ROOT / "rounds" / "gen21-r2" / "tests")
    sys.path.insert(0, r2_src)
    sys.path.insert(0, r2_tests)
    try:
        from omega_lpm_r2 import OmegaLPMR2
        from preregistered_suite_r1 import build_blind_suite_r1
    finally:
        if r2_src in sys.path:
            sys.path.remove(r2_src)
        if r2_tests in sys.path:
            sys.path.remove(r2_tests)

    suite42 = build_blind_suite_r1(42)
    cats = ["B1_Unseen_Arity_1_And_3", "B7_Unidentifiable_And_Adversarial", "N5_WP04_Adversarial_Separators"]
    mini = {42: {c: suite42[c][:3] for c in cats}}
    b12 = rm.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)

    raw_m = OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib")
    raw_outs = [raw_m.solve_episode(pr, 64)["output"] for c in cats for pr, _, _ in mini[42][c]]

    ip_sum, _, ip_led = rm.evaluate_suite_full_population(
        lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib"),
        mini, [42], cats, b12, execution_mode="IN_PROCESS", run_label="inv_inproc",
    )
    sp_sum, _, sp_led = rm.evaluate_suite_full_population(
        lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib"),
        mini, [42], cats, b12, execution_mode="SUBPROCESS_ISOLATED", runner=runner, run_label="inv_subproc",
    )
    ip_outs = [r.output for r in ip_led.records]
    sp_outs = [r.output for r in sp_led.records]

    # Also transparently measure fast zero-work subprocess floor AFTER NumPy (207 MB VMA) is loaded!
    np_floor_c2 = [
        runner.run_callable(_wk_fast_ok, rm.EpisodeBudgetSpec(2.0, 8.0, 64), episode_id=f"np_loaded_fast_c2_w8_t{t}", category="NumPy_Loaded_Floor", expected_output="42\n")
        for t in range(2)
    ]
    np_floor_c4 = [
        runner.run_callable(_wk_fast_ok, rm.EpisodeBudgetSpec(4.0, 12.0, 64), episode_id=f"np_loaded_fast_c4_w12_t{t}", category="NumPy_Loaded_Floor", expected_output="42\n")
        for t in range(2)
    ]
    return {
        "episodes_checked": len(raw_outs),
        "in_process_byte_identical": (ip_outs == raw_outs),
        "subprocess_isolated_byte_identical": (sp_outs == raw_outs),
        "in_process_conserved": ip_sum["conservation_check"]["all_conserved"],
        "subprocess_conserved": sp_sum["conservation_check"]["all_conserved"],
        "in_process_combined_tol_overruns": ip_sum["global_all_episodes"]["combined_tolerance_cpu_overruns"],
        "subprocess_combined_tol_overruns": sp_sum["global_all_episodes"]["combined_tolerance_cpu_overruns"],
        "subprocess_mean_combined_ms": sp_sum["global_all_episodes"]["mean_combined_cpu_ms"],
        "numpy_loaded_fast_floor_c2_w8": [
            {"child_ms": r.measured_cpu_ms, "pmon_ms": r.parent_monitor_cpu_ms, "combined_ms": r.combined_cpu_ms, "comb_tol_over": r.combined_tolerance_cpu_overrun}
            for r in np_floor_c2
        ],
        "numpy_loaded_fast_floor_c4_w12": [
            {"child_ms": r.measured_cpu_ms, "pmon_ms": r.parent_monitor_cpu_ms, "combined_ms": r.combined_cpu_ms, "comb_tol_over": r.combined_tolerance_cpu_overrun}
            for r in np_floor_c4
        ],
    }


def main() -> None:
    t0 = time.perf_counter()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    print("=== [IC01-C 1/4] OS CAPABILITY PROBE & ZERO-FORK CGROUP V2 DELEGATION ===")
    p1, runner = run_part1_os_probe()
    (DATA_DIR / "os_capability_probe.json").write_text(json.dumps(p1, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"  delegation={p1['delegation_method']} root={p1['cgroup_root']} "
        f"boot_wall={p1['delegation_bootstrap_wall_ms']}ms rusage_ch_delta={p1['delegation_rusage_children_delta_ns']}ns "
        f"numpy_eager={p1['numpy_eagerly_loaded_by_meter']}"
    )

    print("\n=== [IC01-C 2/4] DIRECTED NON-BLIND MATRIX (PRODUCTION_BUDGET vs DIAGNOSTIC, N=2) ===")
    p2 = run_part2_directed_matrix(runner)
    pg = p2["production_budget_gate_check"]
    ost = p2["subprocess_os_truth_check"]
    print(
        f"  Total={p2['total_trials']} (PROD={p2['production_trials']}, DIAG={p2['diagnostic_trials']}) | "
        f"conserved={p2['all_conserved']} zero_orphans={p2['zero_orphans_and_cgroups_all']} rescue={p2['observer_rescue_needed_any']}"
    )
    print(
        f"  OS truth (subproc n={ost['subprocess_trials']}): max_child_diff={ost['max_abs_child_rusage_diff_us']}us "
        f"max_outer_pmon_gap={ost['max_abs_outer_parent_cpu_gap_ms']}ms max_outer_wall_gap={ost['max_abs_outer_wall_gap_ms']}ms"
    )
    print(
        f"  PRODUCTION_BUDGET gate: comb_tol_cpu_over={pg['combined_tolerance_cpu_overruns']} ({pg['combined_tolerance_cpu_overrun_ids']}) "
        f"wall_tol_over={pg['tolerance_wall_overruns']} out_over={pg['output_byte_overruns']} "
        f"zero_overruns={pg['zero_production_overruns']}"
    )

    print("\n=== [IC01-C 3/4] C04 AMORTIZATION & EMPTY/MIXED LEDGER VERIFICATION ===")
    p3 = run_part3_c04_amortization(runner)
    print(f"  empty_batch: valid={p3['empty_batch']['amortization_valid']} amort={p3['empty_batch']['amortized_cpu_ms_per_episode']}")
    print(
        f"  mixed_6ep_subproc: amort_comb={p3['mixed_6ep_subprocess_isolated']['reported_amortized_cpu_ms_per_episode']}ms "
        f"(exp={p3['mixed_6ep_subprocess_isolated']['expected_combined_amort_ms']}ms) | "
        f"amort_child_diag={p3['mixed_6ep_subprocess_isolated']['reported_amortized_child_only_ms']}ms | "
        f"exact_match={p3['mixed_6ep_subprocess_isolated']['exact_combined_match']}"
    )

    print("\n=== [IC01-C 4/4] NORMAL SOLVER OUTPUT INVARIANCE (UNMODIFIED OmegaLPMR2) ===")
    p4 = run_part4_solver_invariance(runner)
    print(
        f"  episodes={p4['episodes_checked']} inproc_identical={p4['in_process_byte_identical']} "
        f"subproc_identical={p4['subprocess_isolated_byte_identical']} "
        f"subproc_comb_tol_over={p4['subprocess_combined_tol_overruns']}"
    )

    master = {
        "task_id": "Gen-21-R3-IC01-C",
        "interface_version": rm.INTERFACE_VERSION,
        "wall_seconds": round(time.perf_counter() - t0, 3),
        "os_capability_probe": p1,
        "directed_matrix": p2,
        "c04_amortization": p3,
        "solver_invariance": p4,
    }
    (DATA_DIR / "ic01_c_directed_summary.json").write_text(
        json.dumps(master, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n=== IC01-C DIRECTED VERIFICATION COMPLETE IN {master['wall_seconds']:.2f}s ===")


if __name__ == "__main__":
    main()
