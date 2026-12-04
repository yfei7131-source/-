"""PROJECT Ω / Gen-21-R3: Reproducible Defect Reproduction, WSL2 Kernel Calibration & Locked Regression Runner.

Executes inside `/tmp/omega_v3_scratch/A02/` (ext4, avoiding `/mnt/d` 9P jitter) under
`/tmp/omega_v3_shared/heavy_bench.lock` with single-thread BLAS/OMP variables, then writes
only structured outputs into `rounds/gen21-r3/metering/data/`.
"""

from __future__ import annotations

import csv
import json
import mmap
import os
import platform
import resource
import shutil
import signal
import statistics
import struct
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

METERING_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = METERING_DIR.parent.parent.parent
R2_REPO_DIR = REPO_ROOT / "rounds" / "gen21-r2"
SCRATCH_DIR = Path("/tmp/omega_v3_scratch/A02")
DATA_DIR = METERING_DIR / "data"

sys.path.insert(0, str(METERING_DIR / "src"))

from resource_meter_r3 import (
    INTERFACE_VERSION,
    EpisodeBudgetSpec,
    FullPopulationLedger,
    SubprocessIsolatedRunner,
    evaluate_suite_full_population,
    get_pid_cpu_time_ns,
    meter_in_process,
    probe_platform_timing_capabilities,
)


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _prepare_scratch_r2_copy() -> Path:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    r2_copy = SCRATCH_DIR / "r2_readonly_copy"
    if r2_copy.exists():
        shutil.rmtree(r2_copy)
    shutil.copytree(R2_REPO_DIR, r2_copy)
    return r2_copy


# ============================================================================
# Part 1: Deterministic Minimal Reproduction of R2 G4 FAIL Defects 1, 2, 3
# ============================================================================

def run_part1_defect_reproduction(r2_copy: Path) -> Dict[str, Any]:
    r2_src = str(r2_copy / "src")
    r2_tests = str(r2_copy / "tests")
    sys.path.insert(0, r2_src)
    sys.path.insert(0, r2_tests)
    try:
        from omega_lpm_r2 import OmegaLPMR2
        from resource_guard_r2 import EpisodeBudgetSpec as R2BudgetSpec
        from resource_guard_r2 import IsolatedSubprocessExecutor as R2IsoExec
        from run_gen21_r2_experiments import eval_unified_external as r2_eval

        # Defect 1: B7 delayed rejection omitted from overall summary
        class DelayedB7Model:
            def solve_episode(self, prompt: str, max_output_bytes: int = 64) -> Dict[str, Any]:
                if prompt.startswith("R("):
                    t0 = time.process_time_ns()
                    x = 1
                    while (time.process_time_ns() - t0) < 3_000_000:
                        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
                    dt = (time.process_time_ns() - t0) / 1e6
                    return {"output": "<ABSTAIN>", "channel": "DELAYED_B7_ABSTAIN", "e2e_cpu_ms": dt, "e2e_wall_ms": dt}
                return {"output": "42\n", "channel": "FAST_SOLVE", "e2e_cpu_ms": 0.02, "e2e_wall_ms": 0.02}

        suites = {
            42: {
                "B1_Unseen_Arity_1_And_3": [("F(1)=2\nF(2)=", "42\n", "solv_1")],
                "B7_Unidentifiable_And_Adversarial": [("R(0,2)=17\nR(5,7)=", "<ABSTAIN>", "unid_delayed_1")],
            }
        }
        r2_ov, r2_cats = r2_eval(
            lambda: DelayedB7Model(),
            suites,
            [42],
            ["B1_Unseen_Arity_1_And_3", "B7_Unidentifiable_And_Adversarial"],
            R2BudgetSpec(max_cpu_ms=1.0, max_wall_ms=10.0, max_output_bytes=64),
            0.0,
        )
        b7_row = next(r for r in r2_cats if r["category"] == "B7_Unidentifiable_And_Adversarial")

        # Contrast with R3 conserved evaluator on the EXACT same model & suites
        r3_sum, _r3_cats, _ = evaluate_suite_full_population(
            lambda: DelayedB7Model(),
            suites,
            [42],
            ["B1_Unseen_Arity_1_And_3", "B7_Unidentifiable_And_Adversarial"],
            EpisodeBudgetSpec(max_cpu_ms=1.0, max_wall_ms=10.0, max_output_bytes=64),
            run_label="defect1_r3_fixed",
        )

        # Defect 2 & 3: R2 killed child CPU estimation + hardcoded strict_cpu_overrun=False
        iso = R2IsoExec(
            lambda: OmegaLPMR2(500_000, max_e2e_cpu_ms=4.0, max_e2e_wall_ms=8.0, mode="A_MITM_NoLib"),
            rlimit_as_mb=384,
            kill_headroom_ms=2.0,
        )
        try:
            r2_inf = iso.execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=6.0)
            r2_slp = iso.execute_noncooperative_probe("SLEEP_STALL", wall_budget_ms=6.0)
            r2_mem = iso.execute_noncooperative_probe("MEM_BLOWUP", wall_budget_ms=20.0)
        finally:
            iso.close()

        runner_src = (r2_copy / "src" / "run_gen21_r2_experiments.py").read_text(encoding="utf-8")
        has_hardcoded_false = '"strict_cpu_overrun": False,' in runner_src

        return {
            "defect_1_b7_aggregation_leak": {
                "reproduced_in_r2": (b7_row["strict_cpu_overruns"] == 1 and r2_ov["strict_cpu_overruns"] == 0),
                "r2_b7_category_row": b7_row,
                "r2_overall_leaked": r2_ov,
                "r3_global_all_episodes_fixed": r3_sum["global_all_episodes"],
                "r3_conserved": r3_sum["conservation_check"]["all_conserved"],
            },
            "defect_2_killed_child_cpu_estimation": {
                "reproduced_in_r2": (
                    r2_inf.get("worker_cpu_ms") == 4.0
                    and r2_slp.get("worker_cpu_ms") == 0.05
                    and r2_mem.get("worker_cpu_ms") == 0.1
                ),
                "r2_infinite_cpu_6ms_fabricated": r2_inf,
                "r2_sleep_stall_6ms_fabricated": r2_slp,
                "r2_mem_blowup_20ms_fabricated": r2_mem,
            },
            "defect_3_noncoop_false_negative": {
                "reproduced_in_r2": has_hardcoded_false,
                "r2_runner_hardcodes_strict_cpu_overrun_false": has_hardcoded_false,
            },
        }
    finally:
        for p in (r2_src, r2_tests):
            if p in sys.path:
                sys.path.remove(p)


# ============================================================================
# Part 2: WSL2 Kernel Timing Resolution & Precision Lower-Bound Calibration
# ============================================================================

def _burn_cpu_ns(target_ns: int) -> tuple[int, int]:
    c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    x = 1
    while True:
        for _ in range(400):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        now = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        if now - c0 >= target_ns:
            return c0, now


def run_part2_kernel_calibration() -> Dict[str, Any]:
    caps = asdict(probe_platform_timing_capabilities())
    targets_ms = [0.1, 0.5, 1.0, 2.0, 4.0, 10.0]
    trials = 20
    shm = mmap.mmap(-1, 64, flags=mmap.MAP_SHARED, prot=mmap.PROT_READ | mmap.PROT_WRITE)

    by_target: Dict[str, Any] = {}
    raw_rows: List[Dict[str, Any]] = []
    try:
        for tgt_ms in targets_ms:
            tgt_ns = int(round(tgt_ms * 1_000_000))
            t_rows: List[Dict[str, Any]] = []
            for tr in range(trials):
                shm.seek(0)
                shm.write(b"\x00" * 32)
                w0 = time.perf_counter_ns()
                pid = os.fork()
                if pid == 0:
                    os.setsid()
                    cs, _ce = _burn_cpu_ns(tgt_ns)
                    ru_self = resource.getrusage(resource.RUSAGE_SELF)
                    ce2 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    struct.pack_into(
                        "4q", shm, 0,
                        cs, ce2,
                        int(round(ru_self.ru_utime * 1e6)),
                        int(round(ru_self.ru_stime * 1e6)),
                    )
                    os._exit(0)
                _, _st, ru = os.wait4(pid, 0)
                w1 = time.perf_counter_ns()
                cs, ce2, ru_su, ru_ss = struct.unpack_from("4q", shm, 0)
                w4_u_us = int(round(ru.ru_utime * 1e6))
                w4_s_us = int(round(ru.ru_stime * 1e6))
                w4_tot_us = w4_u_us + w4_s_us
                clk_tot_us = ce2 / 1000.0
                ru_self_tot_us = ru_su + ru_ss
                row = {
                    "target_ms": tgt_ms,
                    "trial": tr,
                    "wall_ms": round((w1 - w0) / 1e6, 4),
                    "child_pre_burn_clk_ms": round(cs / 1e6, 4),
                    "child_burn_clk_ms": round((ce2 - cs) / 1e6, 4),
                    "child_total_clk_ms": round(clk_tot_us / 1000.0, 4),
                    "child_rusage_self_ms": round(ru_self_tot_us / 1000.0, 4),
                    "wait4_utime_ms": round(w4_u_us / 1000.0, 4),
                    "wait4_stime_ms": round(w4_s_us / 1000.0, 4),
                    "wait4_total_ms": round(w4_tot_us / 1000.0, 4),
                    "rusage_self_minus_clk_us": round(ru_self_tot_us - clk_tot_us, 3),
                    "wait4_minus_clk_teardown_us": round(w4_tot_us - clk_tot_us, 3),
                    "wait4_maxrss_kb": int(ru.ru_maxrss),
                }
                t_rows.append(row)
                raw_rows.append(row)

            rs_diff = [r["rusage_self_minus_clk_us"] for r in t_rows]
            w4_diff = [r["wait4_minus_clk_teardown_us"] for r in t_rows]
            by_target[f"{tgt_ms}ms"] = {
                "trials": trials,
                "child_burn_clk_ms_median": round(statistics.median(r["child_burn_clk_ms"] for r in t_rows), 4),
                "child_total_clk_ms_median": round(statistics.median(r["child_total_clk_ms"] for r in t_rows), 4),
                "child_rusage_self_ms_median": round(statistics.median(r["child_rusage_self_ms"] for r in t_rows), 4),
                "wait4_total_ms_median": round(statistics.median(r["wait4_total_ms"] for r in t_rows), 4),
                "wait4_total_ms_min": round(min(r["wait4_total_ms"] for r in t_rows), 4),
                "wait4_total_ms_max": round(max(r["wait4_total_ms"] for r in t_rows), 4),
                "rusage_self_minus_clk_us_median": round(statistics.median(rs_diff), 3),
                "rusage_self_minus_clk_us_min": round(min(rs_diff), 3),
                "rusage_self_minus_clk_us_max": round(max(rs_diff), 3),
                "wait4_minus_clk_teardown_us_median": round(statistics.median(w4_diff), 3),
                "wait4_minus_clk_teardown_us_p95": round(sorted(w4_diff)[int(0.95 * (trials - 1))], 3),
                "wait4_minus_clk_teardown_us_max": round(max(w4_diff), 3),
            }
    finally:
        shm.close()

    # Quantization step probe on wait4 values
    all_w4_us = sorted({int(round(r["wait4_total_ms"] * 1000)) for r in raw_rows if r["wait4_total_ms"] > 0})
    all_u_us = sorted({int(round(r["wait4_utime_ms"] * 1000)) for r in raw_rows if r["wait4_utime_ms"] > 0})
    step_w4 = min([b - a for a, b in zip(all_w4_us, all_w4_us[1:]) if b > a], default=None)
    step_u = min([b - a for a, b in zip(all_u_us, all_u_us[1:]) if b > a], default=None)

    # Probe Linux 6.18 RLIMIT_CPU -> cputimer.running clock-freeze interaction (3ms pure CPU loop)
    rlimit_cpu_clock_probe: Dict[str, Any] = {}
    for enable_rlim, key in [(False, "without_rlimit_cpu"), (True, "with_rlimit_cpu_1s")]:
        r_p, w_p = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r_p)
            os.setsid()
            if enable_rlim:
                resource.setrlimit(resource.RLIMIT_CPU, (1, 2))
            c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            t0 = time.perf_counter_ns()
            x = 1
            distinct_vals = {c0}
            while (time.perf_counter_ns() - t0) < 3_000_000:
                for _ in range(400):
                    x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
                distinct_vals.add(time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID))
            c_end = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            os.write(w_p, json.dumps({
                "distinct_clock_reads_in_3ms": len(distinct_vals),
                "observed_clock_advance_ms": round((c_end - c0) / 1e6, 4),
            }).encode("utf-8"))
            os.close(w_p)
            os._exit(0)
        os.close(w_p)
        raw_p = os.read(r_p, 4096).decode("utf-8")
        os.close(r_p)
        _, _, ru_p = os.wait4(pid, 0)
        d_p = json.loads(raw_p)
        d_p["wait4_total_ms"] = round((ru_p.ru_utime + ru_p.ru_stime) * 1000.0, 4)
        rlimit_cpu_clock_probe[key] = d_p

    # Cross-CPU vs Same-CPU watchdog update cadence comparison (4ms INFINITE_CPU, 5 trials each)
    pin_vs_smp: Dict[str, Any] = {}
    for pin_flag, label in [(False, "cross_cpu_smp"), (True, "same_cpu_affinity")]:
        runner = SubprocessIsolatedRunner(pin_same_cpu=pin_flag)
        b4 = EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0, max_output_bytes=64)
        recs = [
            runner.run_noncooperative_probe("INFINITE_CPU", b4, episode_id=f"cal_{label}_{i}")
            for i in range(5)
        ]
        pin_vs_smp[label] = {
            "trials": 5,
            "budget_cpu_ms": 4.0,
            "wait4_cpu_ms_median": round(statistics.median(r.measured_cpu_ms for r in recs), 4),
            "wait4_cpu_ms_min": round(min(r.measured_cpu_ms for r in recs), 4),
            "wait4_cpu_ms_max": round(max(r.measured_cpu_ms for r in recs), 4),
            "overrun_ms_median": round(statistics.median(r.cpu_overrun_ms for r in recs), 4),
            "overrun_ms_max": round(max(r.cpu_overrun_ms for r in recs), 4),
            "termination_latency_ms_median": round(statistics.median(r.termination_latency_ms for r in recs), 4),
            "parent_monitor_cpu_ms_median": round(statistics.median(r.parent_monitor_cpu_ms for r in recs), 4),
        }

    return {
        "platform_capabilities": caps,
        "quantization_analysis": {
            "rusage_struct_timeval_theoretical_step_us": 1,
            "observed_min_step_wait4_total_us": step_w4,
            "observed_min_step_wait4_utime_us": step_u,
            "note": (
                "Inside child prior to exit, getrusage(RUSAGE_SELF) matches CLOCK_PROCESS_CPUTIME_ID "
                "within ~10-20 us (syscall overhead); after os._exit(0), wait4 rusage honestly includes "
                "real kernel do_exit()/mmput() page-table teardown (~300-650 us for Python+NumPy)."
            ),
        },
        "by_target_load": by_target,
        "rlimit_cpu_cputimer_clock_probe": rlimit_cpu_clock_probe,
        "cross_cpu_vs_same_cpu_watchdog_4ms": pin_vs_smp,
        "raw_trials_count": len(raw_rows),
        "raw_trials": raw_rows,
    }


# ============================================================================
# Part 3: Parent-Child Real Accounting Comparison Log (8 Probes x 5 Trials)
# ============================================================================

def run_part3_parent_child_comparison() -> List[Dict[str, Any]]:
    runner = SubprocessIsolatedRunner(pin_same_cpu=True)
    probe_specs = [
        ("INFINITE_CPU_4ms_cpu_20ms_wall", "INFINITE_CPU", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {}),
        ("INFINITE_CPU_2ms_cpu_20ms_wall", "INFINITE_CPU", EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=20.0), {}),
        ("SLEEP_STALL_20ms_cpu_6ms_wall", "SLEEP_STALL", EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=6.0), {"sleep_s": 5.0}),
        ("MEM_BLOWUP_20ms_cpu_20ms_wall", "MEM_BLOWUP", EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=20.0, rlimit_as_mb=384), {"alloc_mb": 512}),
        ("SIGTERM_IGNORE_BUSY_4ms_cpu_20ms_wall", "SIGTERM_IGNORE_BUSY", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {}),
        ("GRANDCHILD_CPU_BUSY_4ms_cpu_20ms_wall", "GRANDCHILD_CPU_BUSY", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {"parent_sleeps": True}),
        ("GRANDCHILD_SETSID_ESCAPE_4ms_cpu_20ms_wall", "GRANDCHILD_SETSID_ESCAPE", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {}),
        ("UNHANDLED_EXCEPTION_4ms_cpu_10ms_wall", "UNHANDLED_EXCEPTION", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=10.0), {"burn_cpu_ms": 1.0}),
    ]
    rows: List[Dict[str, Any]] = []
    for label, probe_name, budget, params in probe_specs:
        for tr in range(5):
            rec = runner.run_noncooperative_probe(
                probe_name, budget, episode_id=f"{label}_t{tr}", category=label, probe_params=params
            )
            rows.append({
                "probe_label": label,
                "probe_name": probe_name,
                "trial": tr,
                "budget_cpu_ms": rec.budget_cpu_ms,
                "budget_wall_ms": rec.budget_wall_ms,
                "trigger_threshold_cpu_ms": rec.trigger_threshold_cpu_ms,
                "trigger_threshold_wall_ms": rec.trigger_threshold_wall_ms,
                "outcome_class": rec.outcome_class,
                "termination_reason": rec.termination_reason,
                "termination_signal": rec.termination_signal,
                "exit_code": rec.exit_code,
                "exception_type": rec.exception_type,
                "reaped_process_count": rec.reaped_process_count,
                "child_pre_task_cpu_ms": round(rec.child_pre_task_cpu_ns / 1e6, 4) if rec.child_pre_task_cpu_ns is not None else None,
                "direct_child_cpu_ms": round(rec.direct_child_cpu_ns / 1e6, 4),
                "descendants_cpu_ms": round(rec.descendants_cpu_ns / 1e6, 4),
                "measured_wait4_cpu_ms": rec.measured_cpu_ms,
                "parent_monitor_cpu_ms": rec.parent_monitor_cpu_ms,
                "combined_cpu_ms": rec.combined_cpu_ms,
                "measured_wall_ms": rec.measured_wall_ms,
                "termination_latency_ms": rec.termination_latency_ms,
                "peak_rss_mb": round(rec.peak_rss_bytes / (1024 * 1024), 3),
                "strict_cpu_overrun": rec.strict_cpu_overrun,
                "tolerance_cpu_overrun": rec.tolerance_cpu_overrun,
                "cpu_overrun_ms": rec.cpu_overrun_ms,
                "strict_wall_overrun": rec.strict_wall_overrun,
                "tolerance_wall_overrun": rec.tolerance_wall_overrun,
                "wall_overrun_ms": rec.wall_overrun_ms,
                "cpu_is_estimated": rec.cpu_is_estimated,
            })
    return rows


# ============================================================================
# Part 4: Step 3 Targeted Locked Regression Suite
# ============================================================================

def run_part4_targeted_regressions(r2_copy: Path) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    r2_src = str(r2_copy / "src")
    r2_tests = str(r2_copy / "tests")
    sys.path.insert(0, r2_src)
    sys.path.insert(0, r2_tests)
    try:
        from omega_lpm_r2 import OmegaLPMR2
        from preregistered_suite_r1 import build_blind_suite_r1, build_validation_tasks_r1, build_wake_tasks_r1
        from preregistered_suite_r2 import build_wp01_input_stress_cases

        # Load calibrated R2 library directly from read-only checkpoint (zero algorithm changes)
        ckpt_path = r2_copy / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
        m_d_4ms = OmegaLPMR2.load_library_checkpoint(
            ckpt_path, max_synth_evals=500_000, max_e2e_cpu_ms=4.0, max_e2e_wall_ms=8.0,
            mode="D_BayesMDL_Stratified_VOI", online_feedback=True,
        )
        m_d_12ms = OmegaLPMR2.load_library_checkpoint(
            ckpt_path, max_synth_evals=500_000, max_e2e_cpu_ms=12.0, max_e2e_wall_ms=28.0,
            mode="D_BayesMDL_Stratified_VOI", online_feedback=True,
        )

        ledger = FullPopulationLedger(run_label="gen21_r3_step3_locked_regression")
        runner = SubprocessIsolatedRunner(pin_same_cpu=True)

        # 4A. Historical Model D 4ms long-input stress cases (6 cases, in-process + isolated subprocess)
        stress_cases = build_wp01_input_stress_cases()
        for cname, prompt, c_cpu, c_wall, _exp in stress_cases:
            spec = EpisodeBudgetSpec(max_cpu_ms=c_cpu, max_wall_ms=c_wall, max_output_bytes=64)
            # In-process cooperative run (matching R2 evaluation path)
            rec_ip = meter_in_process(
                lambda p=prompt, c=c_cpu, w=c_wall: m_d_4ms.solve_episode(p, 64, max_cpu_ms_override=c, max_wall_ms_override=w),
                spec, episode_id=f"d4ms_inproc_{cname}", category="D_4ms_Stress_InProcess",
                expected_output="ghi\n" if cname == "historical_5000char_pad_4ms" else ("57\n" if cname == "normal_math_4ms" else None),
            )
            ledger.record(rec_ip)

            # Isolated subprocess run (discloses real wait4 fork+solve+teardown CPU honestly!)
            rec_sp = runner.run_callable(
                lambda p=prompt, c=c_cpu, w=c_wall: m_d_4ms.solve_episode(p, 64, max_cpu_ms_override=c, max_wall_ms_override=w),
                spec, episode_id=f"d4ms_subproc_{cname}", category="D_4ms_Stress_Subprocess",
                expected_output="ghi\n" if cname == "historical_5000char_pad_4ms" else ("57\n" if cname == "normal_math_4ms" else None),
            )
            ledger.record(rec_sp)

        # 4B. Synthetic B7 delayed rejection counterexample (1.0ms budget) + all 15 real B7 seed 42 cases (4.0ms budget)
        def _b7_delayed_reject() -> Dict[str, Any]:
            t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            x = 1
            while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < 2_500_000:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
            return {"output": "<ABSTAIN>", "channel": "SYNTHETIC_B7_DELAYED_REJECT", "e2e_cpu_ms": 2.5}

        ledger.record(meter_in_process(
            _b7_delayed_reject,
            EpisodeBudgetSpec(max_cpu_ms=1.0, max_wall_ms=10.0, max_output_bytes=64),
            episode_id="b7_delayed_rejection_1ms",
            category="B7_Delayed_Rejection_Counterexample",
            is_unidentifiable=True,
            seed=42,
        ))

        suite42 = build_blind_suite_r1(42)
        b4 = EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=8.0, max_output_bytes=64)
        for idx, (pr, _tg, tag) in enumerate(suite42["B7_Unidentifiable_And_Adversarial"]):
            ledger.record(meter_in_process(
                lambda p=pr: m_d_4ms.solve_episode(p, 64, max_cpu_ms_override=4.0, max_wall_ms_override=8.0),
                b4, episode_id=f"b7_real42_{idx:02d}_{tag}", category="B7_Unidentifiable_And_Adversarial",
                is_unidentifiable=True, seed=42,
            ))

        # 4C. Synthetic adversarial probes (busy-loop, sleep stall, memory blowup, unhandled exc, grandchild, setsid escape, sigterm ignore)
        adv_probes = [
            ("adv_busy_loop_4ms", "INFINITE_CPU", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {}),
            ("adv_busy_loop_2ms", "INFINITE_CPU", EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=20.0), {}),
            ("adv_sleep_stall_6ms", "SLEEP_STALL", EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=6.0), {"sleep_s": 5.0}),
            ("adv_mem_blowup_384mb", "MEM_BLOWUP", EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=20.0, rlimit_as_mb=384), {"alloc_mb": 512}),
            ("adv_unhandled_exc", "UNHANDLED_EXCEPTION", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=10.0), {"burn_cpu_ms": 1.0}),
            ("adv_grandchild_busy", "GRANDCHILD_CPU_BUSY", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {"parent_sleeps": True}),
            ("adv_grandchild_setsid", "GRANDCHILD_SETSID_ESCAPE", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {}),
            ("adv_sigterm_ignore", "SIGTERM_IGNORE_BUSY", EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), {}),
        ]
        for ep_id, pname, pbud, pparams in adv_probes:
            ledger.record(runner.run_noncooperative_probe(
                pname, pbud, episode_id=ep_id, category="Synthetic_Adversarial_Probes", probe_params=pparams
            ))

        # 4D. Minimal normal solver regression (seed=42, B1 + N3 + N5 at 12.0ms) + direct output invariance check
        b12 = EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
        normal_cats = [
            "B1_Unseen_Arity_1_And_3",
            "N3_New_NoSharedStructure_NegControl",
            "N5_WP04_Adversarial_Separators",
        ]
        raw_check_model = OmegaLPMR2.load_library_checkpoint(
            ckpt_path, max_synth_evals=500_000, max_e2e_cpu_ms=12.0, max_e2e_wall_ms=28.0,
            mode="D_BayesMDL_Stratified_VOI", online_feedback=True,
        )
        invariance_total = 0
        invariance_exact_matches = 0
        for cat in normal_cats:
            for idx, (pr, tg, tag) in enumerate(suite42[cat]):
                raw_out = raw_check_model.solve_episode(pr, 64)["output"]
                rec = meter_in_process(
                    lambda p=pr: m_d_12ms.solve_episode(p, 64),
                    b12, episode_id=f"norm42_{cat}_{idx:02d}_{tag}", category=cat,
                    expected_output=tg, is_unidentifiable=False, seed=42,
                )
                ledger.record(rec)
                invariance_total += 1
                if rec.output == raw_out:
                    invariance_exact_matches += 1

        summary = ledger.assert_conservation()
        summary["normal_solver_output_invariance"] = {
            "total_checked": invariance_total,
            "byte_identical_matches": invariance_exact_matches,
            "all_identical": (invariance_total == invariance_exact_matches),
        }
        return summary, ledger.to_episode_rows()
    finally:
        for p in (r2_src, r2_tests):
            if p in sys.path:
                sys.path.remove(p)


def main() -> None:
    t0 = time.perf_counter()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    r2_copy = _prepare_scratch_r2_copy()

    print("=== [1/4] REPRODUCING R2 G4 METERING DEFECTS (SCRATCH COPY) ===")
    p1 = run_part1_defect_reproduction(r2_copy)
    (DATA_DIR / "defect_reproduction_r2.json").write_text(
        json.dumps(p1, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"  D1_repro={p1['defect_1_b7_aggregation_leak']['reproduced_in_r2']} "
        f"(R3_conserved={p1['defect_1_b7_aggregation_leak']['r3_conserved']}) | "
        f"D2_repro={p1['defect_2_killed_child_cpu_estimation']['reproduced_in_r2']} | "
        f"D3_repro={p1['defect_3_noncoop_false_negative']['reproduced_in_r2']}"
    )

    print("\n=== [2/4] WSL2 KERNEL TIMING PRECISION & QUANTIZATION CALIBRATION ===")
    p2 = run_part2_kernel_calibration()
    (DATA_DIR / "kernel_timing_calibration_wsl2.json").write_text(
        json.dumps(p2, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    for k, v in p2["by_target_load"].items():
        print(
            f"  load={k:6s} | clk_tot={v['child_total_clk_ms_median']:7.4f}ms | "
            f"ru_self={v['child_rusage_self_ms_median']:7.4f}ms (diff={v['rusage_self_minus_clk_us_median']:+6.1f}us) | "
            f"wait4={v['wait4_total_ms_median']:7.4f}ms (exit_teardown={v['wait4_minus_clk_teardown_us_median']:+6.1f}us)"
        )
    print("  Cross-CPU vs Same-CPU 4ms INFINITE_CPU watchdog:")
    for lbl, d in p2["cross_cpu_vs_same_cpu_watchdog_4ms"].items():
        print(
            f"    {lbl:18s} | wait4_med={d['wait4_cpu_ms_median']:.3f}ms max={d['wait4_cpu_ms_max']:.3f}ms "
            f"over_med={d['overrun_ms_median']:.3f}ms term_lat_med={d['termination_latency_ms_median']:.3f}ms "
            f"parent_mon={d['parent_monitor_cpu_ms_median']:.3f}ms"
        )

    print("\n=== [3/4] PARENT-CHILD REAL ACCOUNTING COMPARISON (8 PROBES x 5 TRIALS) ===")
    p3_rows = run_part3_parent_child_comparison()
    _write_csv(DATA_DIR / "parent_child_accounting_comparison.csv", p3_rows)
    by_lbl: Dict[str, List[Dict[str, Any]]] = {}
    for r in p3_rows:
        by_lbl.setdefault(r["probe_label"], []).append(r)
    for lbl, rlist in by_lbl.items():
        w4_med = statistics.median(x["measured_wait4_cpu_ms"] for x in rlist)
        ov_med = statistics.median(x["cpu_overrun_ms"] for x in rlist)
        lat_med = statistics.median(x["termination_latency_ms"] for x in rlist)
        pm_med = statistics.median(x["parent_monitor_cpu_ms"] for x in rlist)
        sc_cnt = sum(1 for x in rlist if x["strict_cpu_overrun"])
        sw_cnt = sum(1 for x in rlist if x["strict_wall_overrun"])
        print(
            f"  {lbl:44s} | wait4_med={w4_med:6.3f}ms over_med={ov_med:5.3f}ms "
            f"lat={lat_med:5.3f}ms pmon={pm_med:5.3f}ms | sc_over={sc_cnt}/5 sw_over={sw_cnt}/5"
        )

    print("\n=== [4/4] STEP 3 TARGETED LOCKED REGRESSION SUITE ===")
    p4_summary, p4_rows = run_part4_targeted_regressions(r2_copy)
    p4_summary["execution_fingerprint"] = {
        "os": platform.platform(),
        "kernel": platform.release(),
        "python": platform.python_version(),
        "numpy": str(np.__version__),
        "env_threads": {
            k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
        },
        "total_wall_seconds": round(time.perf_counter() - t0, 3),
    }
    _write_csv(DATA_DIR / "regression_r3_episodes.csv", p4_rows)
    (DATA_DIR / "regression_r3_summary.json").write_text(
        json.dumps(p4_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    g = p4_summary["global_all_episodes"]
    inv = p4_summary["normal_solver_output_invariance"]
    print(
        f"  Global all episodes: n={g['total_episodes']} | tot_cpu={g['total_measured_cpu_ms']:.2f}ms | "
        f"strict_cpu_over={g['strict_cpu_overruns']} tol_cpu_over={g['tolerance_cpu_overruns']} "
        f"max_cpu_over={g['max_cpu_overrun_ms']:.4f}ms | strict_wall_over={g['strict_wall_overruns']} | "
        f"kills={g['hard_kills']} excs={g['exceptions']} | conserved={p4_summary['conservation_check']['all_conserved']}"
    )
    print(
        f"  Normal solver invariance: {inv['byte_identical_matches']}/{inv['total_checked']} "
        f"(all_identical={inv['all_identical']})"
    )
    print(f"  By-category summary:")
    for cat, ca in p4_summary["by_category"].items():
        print(
            f"    {cat:38s} | n={ca['total_episodes']:2d} cpu={ca['total_measured_cpu_ms']:7.3f}ms "
            f"sc_over={ca['strict_cpu_overruns']:2d} tc_over={ca['tolerance_cpu_overruns']:2d} "
            f"max_ov={ca['max_cpu_overrun_ms']:6.3f}ms sw_over={ca['strict_wall_overruns']:2d} "
            f"kills={ca['hard_kills']:2d} excs={ca['exceptions']:2d}"
        )
    print(f"\n=== ALL METERING R3 VERIFICATION PARTS COMPLETE IN {time.perf_counter() - t0:.2f}s ===")


if __name__ == "__main__":
    main()
