"""PROJECT Ω / Gen-21-R3-IC01-D (A03): Unified Locked-Batch Independent Verification Suite (D02–D05).

Executes ONCE inside the exclusive `heavy_bench.lock` batch AFTER `D_PREREG_COMMIT` and single Smoke `PASS`.
Master process NEVER initializes `SubprocessIsolatedRunner` directly, keeping itself outside any delegated
cgroup v2 scope so every `DedicatedHostSession` outer observer and `D04.2` cold worker starts genuinely
outside any delegated scope.

Sections executed in strict pre-registered order:
- D03 (10 trials): Multi-gen normal (`S3a`), short-lived exited grandchildren (`S3b` c4/c5),
  single-fork `setsid()` (`S3c_1`), double-fork `setsid()` (`S3c_2`), reusing A03 R1 workloads with
  `(pid, starttime_ticks)` tracking and external cgroup disappearance audit.
- D04 (77 trials):
  - D04.1 (50 warm `PRODUCTION_BUDGET` trials): `"57\\n"`, CPU `2/4/8/12/20 ms`, wall `2B+4`,
    `IN_PROCESS` (25) + `SUBPROCESS_ISOLATED` (25) in NumPy-loaded dedicated hosts.
  - D04.2 (6 cold `DIAGNOSTIC_COLD` trials): fresh Python process per trial at `2/8` & `4/12 ms` (`N=3` each).
  - D04.3 (15 `DIAGNOSTIC_TAIL` trials): pure spin at `2/4/8/12/20 ms` / `60 ms` wall (`N=3` each, headroom `0.0`).
  - D04.4 (6 `DIAGNOSTIC_SLEEP` trials): timeout sleep at `20 ms` CPU / `10/25/40 ms` wall (`N=2` each).
- D05 (Full Cost, Offline Recomputation & Unit-Test Audit):
  - D05.1: Independent offline recomputation of A02 delivered 50 directed + old/new 87 regression files.
  - D05.2: Single item-by-item execution of A02's unmodified 7 unit tests (`tests/test_metering_r3_unit.py`).
  - D05.3: Independent 2x6 non-blind ledger audit (`learn=64.8 ms`), `N=0` empty batch, and negative controls.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import importlib.util
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from ic01_d_a02_compat_adapter import validate_v11_record_dict
from ic01_d_os_observer import (
    DedicatedHostSession,
    _busy_burn_cpu_ms,
    _bounded_spin_forever,
    _load_a02_module,
    run_cold_isolated_trial,
)


def _stats_summary(vals: Sequence[float]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0, "min": None, "median": None, "max": None, "mean": None}
    s = sorted(float(x) for x in vals)
    return {
        "n": len(s),
        "min": round(s[0], 6),
        "median": round(statistics.median(s), 6),
        "max": round(s[-1], 6),
        "mean": round(sum(s) / len(s), 6),
    }


def _make_trial_csv_row(
    section: str,
    subsection: str,
    case_id: str,
    trial_idx: int,
    role: str,
    rec_d: Dict[str, Any],
    obs_d: Dict[str, Any],
    os_chk: Dict[str, Any],
) -> Dict[str, Any]:
    b_cpu = rec_d.get("budget_cpu_ms")
    b_ns = int(round(float(b_cpu) * 1_000_000.0)) if b_cpu is not None else None
    trig_comb = rec_d.get("trigger_observed_combined_cpu_ns")
    comb_ns = int(rec_d["combined_cpu_ns"])
    trig_overshoot_ms = (
        round((int(trig_comb) - b_ns) / 1_000_000.0, 6)
        if (trig_comb is not None and b_ns is not None)
        else None
    )
    post_trig_tail_ms = (
        round((comb_ns - int(trig_comb)) / 1_000_000.0, 6)
        if trig_comb is not None
        else None
    )
    final_excess_ms = (
        round((comb_ns - b_ns) / 1_000_000.0, 6)
        if b_ns is not None
        else None
    )
    return {
        "section": section,
        "subsection": subsection,
        "case_id": case_id,
        "trial": trial_idx,
        "role": role,
        "episode_id": rec_d["episode_id"],
        "execution_mode": rec_d["execution_mode"],
        "live_control_basis": rec_d["live_control_basis"],
        "cgroup_v2_used": rec_d["cgroup_v2_used"],
        "budget_cpu_ms": rec_d["budget_cpu_ms"],
        "budget_wall_ms": rec_d["budget_wall_ms"],
        "outcome_class": rec_d["outcome_class"],
        "termination_reason": rec_d["termination_reason"],
        "hard_killed": rec_d["hard_killed"],
        "exit_code": rec_d["exit_code"],
        "termination_signal": rec_d["termination_signal"],
        "reaped_process_count": rec_d["reaped_process_count"],
        "direct_child_cpu_ns": rec_d["direct_child_cpu_ns"],
        "descendants_cpu_ns": rec_d["descendants_cpu_ns"],
        "measured_cpu_ns": rec_d["measured_cpu_ns"],
        "parent_monitor_cpu_ns": rec_d["parent_monitor_cpu_ns"],
        "combined_cpu_ns": rec_d["combined_cpu_ns"],
        "measured_wall_ns": rec_d["measured_wall_ns"],
        "termination_latency_ns": rec_d["termination_latency_ns"],
        "cgroup_cpu_stat_usage_ns": rec_d["cgroup_cpu_stat_usage_ns"],
        "child_pre_cgroup_cpu_ns": rec_d["child_pre_cgroup_cpu_ns"],
        "cgroup_procs_remaining_after_cleanup": rec_d["cgroup_procs_remaining_after_cleanup"],
        "last_observed_watchdog_cpu_ns": rec_d["last_observed_watchdog_cpu_ns"],
        "trigger_observed_child_cpu_ns": rec_d["trigger_observed_child_cpu_ns"],
        "trigger_observed_parent_cpu_ns": rec_d["trigger_observed_parent_cpu_ns"],
        "trigger_observed_combined_cpu_ns": rec_d["trigger_observed_combined_cpu_ns"],
        "trigger_observed_wall_ns": rec_d["trigger_observed_wall_ns"],
        "measured_cpu_ms": round(rec_d["measured_cpu_ns"] / 1_000_000.0, 6),
        "parent_monitor_cpu_ms": round(rec_d["parent_monitor_cpu_ns"] / 1_000_000.0, 6),
        "combined_cpu_ms": round(rec_d["combined_cpu_ns"] / 1_000_000.0, 6),
        "measured_wall_ms": round(rec_d["measured_wall_ns"] / 1_000_000.0, 6),
        "termination_latency_ms": round(rec_d["termination_latency_ns"] / 1_000_000.0, 6),
        "trigger_observation_overshoot_ms": trig_overshoot_ms,
        "post_trigger_tail_ms": post_trig_tail_ms,
        "final_excess_ms": final_excess_ms,
        "strict_cpu_overrun": rec_d["strict_cpu_overrun"],
        "tolerance_cpu_overrun": rec_d["tolerance_cpu_overrun"],
        "combined_strict_cpu_overrun": rec_d["combined_strict_cpu_overrun"],
        "combined_tolerance_cpu_overrun": rec_d["combined_tolerance_cpu_overrun"],
        "combined_cpu_overrun_ns": rec_d["combined_cpu_overrun_ns"],
        "strict_wall_overrun": rec_d["strict_wall_overrun"],
        "tolerance_wall_overrun": rec_d["tolerance_wall_overrun"],
        "wall_overrun_ns": rec_d["wall_overrun_ns"],
        "output_bytes_len": rec_d["output_bytes_len"],
        "output_byte_overrun": rec_d["output_byte_overrun"],
        "peak_rss_bytes": rec_d["peak_rss_bytes"],
        "cpu_measurement_source": rec_d["cpu_measurement_source"],
        "cpu_is_estimated": rec_d["cpu_is_estimated"],
        "exact_ns_conserved": os_chk["exact_ns_conserved"],
        "indep_child_ms": os_chk["indep_child_ms"],
        "indep_self_ms": os_chk["indep_self_ms"],
        "indep_combined_ms": os_chk["indep_combined_ms"],
        "indep_wall_ms": os_chk["indep_wall_ms"],
        "child_diff_ms": os_chk["child_diff_ms"],
        "pmon_gap_ms": os_chk["pmon_gap_ms"],
        "wall_diff_ms": os_chk["wall_diff_ms"],
        "child_matches_os": os_chk["child_matches_os"],
        "pmon_matches_os": os_chk["pmon_matches_os"],
        "wall_matches_os": os_chk["wall_matches_os"],
        "zero_orphans": os_chk["zero_orphans"],
        "all_os_truth_ok": os_chk["all_os_truth_ok"],
        "observer_rescue_used": obs_d.get("observer_rescue_used"),
        "outer_residual_ep_cgroups_count": len(obs_d.get("outer_residual_ep_cgroups", [])),
    }


# ============================================================================
# D05.1: Independent Offline Recomputation of A02 Delivered Artifacts
# ============================================================================

def _recompute_csv_87(csv_path: Path, summary_path: Path) -> Dict[str, Any]:
    rows: List[Dict[str, str]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    summ = json.loads(summary_path.read_text(encoding="utf-8"))
    g = summ["global_all_episodes"]

    n = len(rows)
    sum_meas_ns = sum(int(r["measured_cpu_ns"]) for r in rows)
    sum_pmon_ns = sum(int(r["parent_monitor_cpu_ns"]) for r in rows)
    sum_comb_ns = sum(int(r["combined_cpu_ns"]) for r in rows)
    sum_wall_ns = sum(int(r["measured_wall_ns"]) for r in rows)
    sc_over = sum(1 for r in rows if r["strict_cpu_overrun"] == "True")
    tc_over = sum(1 for r in rows if r["tolerance_cpu_overrun"] == "True")
    csc_over = sum(1 for r in rows if r["combined_strict_cpu_overrun"] == "True")
    ctc_over = sum(1 for r in rows if r["combined_tolerance_cpu_overrun"] == "True")
    sw_over = sum(1 for r in rows if r["strict_wall_overrun"] == "True")
    tw_over = sum(1 for r in rows if r["tolerance_wall_overrun"] == "True")
    ob_over = sum(1 for r in rows if r["output_byte_overrun"] == "True")
    hard_kills = sum(1 for r in rows if r["hard_killed"] == "True")
    row_cons_errs = sum(
        1 for r in rows if int(r["combined_cpu_ns"]) != int(r["measured_cpu_ns"]) + int(r["parent_monitor_cpu_ns"])
    )

    mismatches: List[str] = []
    checks = {
        "total_episodes": (n, g["total_episodes"]),
        "total_measured_cpu_ns": (sum_meas_ns, g["total_measured_cpu_ns"]),
        "total_parent_monitor_cpu_ns": (sum_pmon_ns, g["total_parent_monitor_cpu_ns"]),
        "total_combined_cpu_ns": (sum_comb_ns, g["total_combined_cpu_ns"]),
        "total_wall_ns": (sum_wall_ns, g["total_wall_ns"]),
        "strict_cpu_overruns": (sc_over, g["strict_cpu_overruns"]),
        "tolerance_cpu_overruns": (tc_over, g["tolerance_cpu_overruns"]),
        "combined_strict_cpu_overruns": (csc_over, g["combined_strict_cpu_overruns"]),
        "combined_tolerance_cpu_overruns": (ctc_over, g["combined_tolerance_cpu_overruns"]),
        "strict_wall_overruns": (sw_over, g["strict_wall_overruns"]),
        "tolerance_wall_overruns": (tw_over, g["tolerance_wall_overruns"]),
        "output_byte_overruns": (ob_over, g["output_byte_overruns"]),
        "hard_kills": (hard_kills, g["hard_kills"]),
    }
    for k, (recomp, rep) in checks.items():
        if recomp != rep:
            mismatches.append(f"{k}: recomputed={recomp} != summary={rep}")
    if row_cons_errs > 0:
        mismatches.append(f"row_conservation_errors={row_cons_errs}")

    learn_ns = int(g.get("learn_calib_cpu_ns", int(round(float(g.get("learn_calib_cpu_ms", 0.0)) * 1_000_000.0))))
    exp_amort_comb = round(((sum_comb_ns + learn_ns) / n) / 1e6, 4) if n > 0 else None
    exp_amort_child = round(((sum_meas_ns + learn_ns) / n) / 1e6, 4) if n > 0 else None

    return {
        "csv_file": str(csv_path.name),
        "n_rows": n,
        "recomputed": {k: v[0] for k, v in checks.items()},
        "summary_reported": {k: v[1] for k, v in checks.items()},
        "row_conservation_errors": row_cons_errs,
        "reported_amortized_cpu_ms_per_episode": g.get("amortized_cpu_ms_per_episode"),
        "expected_amortized_combined_ms": exp_amort_comb,
        "expected_amortized_child_only_ms": exp_amort_child,
        "exact_match_with_summary": len(mismatches) == 0,
        "mismatches": mismatches,
    }


def run_d05_1_offline_recomputation(a02_dir: Path) -> Dict[str, Any]:
    mdir = a02_dir / "rounds" / "gen21-r3" / "metering"
    ic_dir = mdir / "ic01_c"

    # 1. A02 50 directed JSONL (flat MeteredEpisodeRecord per line) vs CSV vs summary
    raw_recs = [
        json.loads(ln)
        for ln in (ic_dir / "data" / "ic01_c_directed_episodes_raw.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    with (ic_dir / "data" / "ic01_c_directed_trials.csv").open("r", encoding="utf-8", newline="") as f:
        csv_rows = list(csv.DictReader(f))
    ic_sum = json.loads((ic_dir / "data" / "ic01_c_directed_summary.json").read_text(encoding="utf-8"))
    dm = ic_sum["directed_matrix"]

    schema_errs_50: List[str] = []
    prod_pairs: List[Tuple[Dict[str, Any], Dict[str, str]]] = []
    diag_pairs: List[Tuple[Dict[str, Any], Dict[str, str]]] = []
    csv_jsonl_mismatches: List[str] = []
    for idx, rec in enumerate(raw_recs):
        errs = validate_v11_record_dict(rec)
        if errs:
            schema_errs_50.extend(errs)
        crow = csv_rows[idx] if idx < len(csv_rows) else {}
        if crow:
            if int(crow["combined_cpu_ns"]) != rec["combined_cpu_ns"] or int(crow["measured_cpu_ns"]) != rec["measured_cpu_ns"]:
                csv_jsonl_mismatches.append(f"row {idx} ({rec['episode_id']}): CSV ns != JSONL ns")
        is_prod = (crow.get("group") == "PRODUCTION_BUDGET") if crow else str(rec.get("category", "")).startswith("prod_")
        if is_prod:
            prod_pairs.append((rec, crow))
        else:
            diag_pairs.append((rec, crow))

    prod_comb_tol_ids = [
        f"{crow.get('case_id', rec['category'])}#{crow.get('trial', rec['episode_id'])}"
        for rec, crow in prod_pairs
        if rec["combined_tolerance_cpu_overrun"]
    ]
    prod_wall_tol_ids = [
        f"{crow.get('case_id', rec['category'])}#{crow.get('trial', rec['episode_id'])}"
        for rec, crow in prod_pairs
        if rec["tolerance_wall_overrun"]
    ]
    prod_out_ids = [
        f"{crow.get('case_id', rec['category'])}#{crow.get('trial', rec['episode_id'])}"
        for rec, crow in prod_pairs
        if rec["output_byte_overrun"]
    ]
    diag_cpu_kills = [rec for rec, _c in diag_pairs if rec["termination_reason"] == "WATCHDOG_CPU_LIMIT"]
    diag_cpu_kills_comb_tol = [rec for rec in diag_cpu_kills if rec["combined_tolerance_cpu_overrun"]]
    diag_wall_kills = [rec for rec, _c in diag_pairs if rec["termination_reason"] == "WATCHDOG_WALL_LIMIT"]
    diag_wall_kills_tol = [rec for rec in diag_wall_kills if rec["tolerance_wall_overrun"]]

    c2_prod_rows = [
        {
            "case_id": f"{crow.get('case_id', rec['category'])}#{crow.get('trial', rec['episode_id'])}",
            "episode_id": rec["episode_id"],
            "child_ms": round(rec["measured_cpu_ns"] / 1e6, 6),
            "pmon_ms": round(rec["parent_monitor_cpu_ns"] / 1e6, 6),
            "combined_ms": round(rec["combined_cpu_ns"] / 1e6, 6),
            "combined_tol_overrun": rec["combined_tolerance_cpu_overrun"],
        }
        for rec, crow in prod_pairs
        if rec["category"] == "prod_fast_subproc_c2_w8"
    ]

    all_50_comb_ns = sum(rec["combined_cpu_ns"] for rec in raw_recs)
    sum_50_reported = dm["ledger_all_summary"]["global_all_episodes"]["total_combined_cpu_ns"]
    prod_24_comb_ns = sum(rec["combined_cpu_ns"] for rec, _c in prod_pairs)
    prod_24_reported = dm["ledger_production_summary"]["global_all_episodes"]["total_combined_cpu_ns"]
    diag_26_comb_ns = sum(rec["combined_cpu_ns"] for rec, _c in diag_pairs)
    diag_26_reported = dm["ledger_diagnostic_summary"]["global_all_episodes"]["total_combined_cpu_ns"]

    directed_mismatches: List[str] = list(csv_jsonl_mismatches)
    if len(raw_recs) != 50 or len(csv_rows) != 50:
        directed_mismatches.append(f"Expected 50 rows, got jsonl={len(raw_recs)} csv={len(csv_rows)}")
    if len(prod_pairs) != 24 or len(diag_pairs) != 26:
        directed_mismatches.append(f"Expected 24 prod / 26 diag, got {len(prod_pairs)}/{len(diag_pairs)}")
    if all_50_comb_ns != sum_50_reported:
        directed_mismatches.append(f"all_50 combined_ns mismatch: {all_50_comb_ns} != {sum_50_reported}")
    if prod_24_comb_ns != prod_24_reported:
        directed_mismatches.append(f"prod_24 combined_ns mismatch: {prod_24_comb_ns} != {prod_24_reported}")
    if diag_26_comb_ns != diag_26_reported:
        directed_mismatches.append(f"diag_26 combined_ns mismatch: {diag_26_comb_ns} != {diag_26_reported}")
    if len(prod_comb_tol_ids) != dm["production_budget_gate_check"]["combined_tolerance_cpu_overruns"]:
        directed_mismatches.append("prod_24 combined_tolerance_cpu_overruns mismatch")
    if schema_errs_50:
        directed_mismatches.append(f"v1.1 schema/conservation errors on 50 records: {len(schema_errs_50)}")

    # 2. Old 87-ep (eb5bf8b preserved in data/) & New 87-ep (ic01_c/original_r3_regression/)
    old_87 = _recompute_csv_87(mdir / "data" / "regression_r3_episodes.csv", mdir / "data" / "regression_r3_summary.json")
    new_87 = _recompute_csv_87(
        ic_dir / "original_r3_regression" / "regression_r3_episodes.csv",
        ic_dir / "original_r3_regression" / "regression_r3_summary.json",
    )

    return {
        "directed_50_audit": {
            "total_jsonl_rows": len(raw_recs),
            "total_csv_rows": len(csv_rows),
            "production_count": len(prod_pairs),
            "diagnostic_count": len(diag_pairs),
            "v11_schema_conservation_errors_count": len(schema_errs_50),
            "production_zero_tol_overrun_count": len(prod_pairs) - len(set(prod_comb_tol_ids + prod_wall_tol_ids + prod_out_ids)),
            "production_combined_tol_overrun_ids": prod_comb_tol_ids,
            "production_wall_tol_overrun_ids": prod_wall_tol_ids,
            "production_output_overrun_ids": prod_out_ids,
            "prod_fast_subproc_c2_w8_samples": c2_prod_rows,
            "diagnostic_cpu_kills_total": len(diag_cpu_kills),
            "diagnostic_cpu_kills_combined_tol_overrun": len(diag_cpu_kills_comb_tol),
            "diagnostic_wall_kills_total": len(diag_wall_kills),
            "diagnostic_wall_kills_wall_tol_overrun": len(diag_wall_kills_tol),
            "all_50_total_combined_cpu_ns": all_50_comb_ns,
            "prod_24_total_combined_cpu_ns": prod_24_comb_ns,
            "diag_26_total_combined_cpu_ns": diag_26_comb_ns,
            "exact_match_with_a02_summary_and_report": len(directed_mismatches) == 0,
            "mismatches": directed_mismatches,
        },
        "old_87_regression_audit": old_87,
        "new_87_regression_audit": new_87,
        "all_offline_audits_consistent": (
            len(directed_mismatches) == 0
            and old_87["exact_match_with_summary"]
            and new_87["exact_match_with_summary"]
        ),
    }


# ============================================================================
# D05.2: Single Item-by-Item Execution of Unmodified A02 7 Unit Tests
# ============================================================================

def run_d05_2_unit_tests_item_by_item(a02_dir: Path, log_path: Path) -> Dict[str, Any]:
    test_file = a02_dir / "rounds" / "gen21-r3" / "metering" / "tests" / "test_metering_r3_unit.py"
    test_names = [
        "test_01_platform_capabilities_and_frozen_protocol",
        "test_02_full_population_b7_inclusion_and_exact_conservation",
        "test_03_two_tier_overrun_and_orthogonal_output_bytes",
        "test_04_noncoop_infinite_cpu_vs_sleep_stall_vs_sigterm_ignore",
        "test_05_grandchild_and_setsid_escape_subreaper_accounting",
        "test_06_memory_limit_exception_and_anti_double_counting",
        "test_07_unmodified_r2_solver_output_invariance",
    ]
    results: List[Dict[str, Any]] = []
    log_lines: List[str] = [
        f"=== IC01-D D05.2: Independent Item-by-Item Execution of Unmodified {test_file.name} ===",
        f"test_file_sha256={hashlib.sha256(test_file.read_bytes()).hexdigest()}",
    ]

    for tname in test_names:
        runner_code = (
            "import importlib.util, sys, traceback\n"
            f"spec = importlib.util.spec_from_file_location('a02_u', {str(test_file)!r})\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            f"getattr(mod, {tname!r})()\n"
        )
        t0 = time.perf_counter()
        proc = subprocess.run(
            [sys.executable, "-B", "-c", runner_code],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30.0,
        )
        dt_s = round(time.perf_counter() - t0, 4)
        status = "PASS" if proc.returncode == 0 else "FAIL"

        # Classify legacy child-only vs combined semantic conflict WITHOUT changing PASS/FAIL
        combined_err = (proc.stderr or "") + "\n" + (proc.stdout or "")
        is_legacy_child_only_conflict = (
            status == "FAIL"
            and "strict_cpu_overrun is True" in combined_err
            and ("combined_strict_cpu_overrun=True" in combined_err or tname in ("test_02_full_population_b7_inclusion_and_exact_conservation", "test_04_noncoop_infinite_cpu_vs_sleep_stall_vs_sigterm_ignore", "test_05_grandchild_and_setsid_escape_subreaper_accounting"))
        )
        attribution = (
            ["VALIDATOR_SEMANTIC_CONFLICT"]
            if is_legacy_child_only_conflict
            else (["UNRESOLVED"] if status == "FAIL" else [])
        )

        entry = {
            "test": tname,
            "status": status,
            "exit_code": proc.returncode,
            "wall_seconds": dt_s,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "attribution_if_failed": attribution,
        }
        results.append(entry)
        log_lines.append(f"\n--- {tname} | status={status} rc={proc.returncode} ({dt_s}s) ---")
        if proc.stdout.strip():
            log_lines.append("[STDOUT]\n" + proc.stdout.strip())
        if proc.stderr.strip():
            log_lines.append("[STDERR]\n" + proc.stderr.strip())
        print(f"[D05.2] {tname}: {status} (rc={proc.returncode}, {dt_s}s)")

    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    passed = sum(1 for r in results if r["status"] == "PASS")
    return {
        "test_file_sha256": hashlib.sha256(test_file.read_bytes()).hexdigest(),
        "passed": passed,
        "total": len(results),
        "failed_tests": [r["test"] for r in results if r["status"] != "PASS"],
        "tests": results,
    }


# ============================================================================
# D05.3: Independent 2x6 Non-Blind Ledger Audit + N=0 + Negative Controls
# ============================================================================

def _d05_3_worker_main(a02_dir: Path, out_json: Path) -> int:
    rm, _rm_file, _rm_sha = _load_a02_module(a02_dir)

    class _D05SuiteSolver:
        def solve_episode(self, prompt: str, max_output_bytes: int = 64) -> Dict[str, Any]:
            if prompt == "D05:OK":
                return {"output": "42\n", "channel": "D05_OK"}
            if prompt == "D05:WRONG":
                return {"output": "99\n", "channel": "D05_WRONG"}
            if prompt == "D05:ABSTAIN":
                return {"output": "<ABSTAIN>", "channel": "D05_ABSTAIN"}
            if prompt == "D05:B7_DELAYED":
                _busy_burn_cpu_ms(1.0)
                return {"output": "<ABSTAIN>", "channel": "D05_B7_DELAYED"}
            if prompt == "D05:CRASH":
                _busy_burn_cpu_ms(0.8)
                raise RuntimeError("D05_SYNTHETIC_EXCEPTION")
            if prompt == "D05:INPROC_OVERRUN":
                _busy_burn_cpu_ms(5.0)
                return {"output": "<ABSTAIN>", "channel": "D05_INPROC_COOP_OVERRUN", "budget_exceeded": True}
            if prompt == "D05:SUBPROC_HARDKILL":
                _bounded_spin_forever(450_000_000)
                return {"output": "<ABSTAIN>", "channel": "D05_SPIN_CEILING"}
            return {"output": "<ABSTAIN>", "channel": "D05_UNKNOWN"}

    def _audit_ledger_external(summary: Dict[str, Any], rows: List[Dict[str, Any]], learn_ms: float) -> Dict[str, Any]:
        g = summary["global_all_episodes"]
        n = len(rows)
        learn_ns = int(round(learn_ms * 1_000_000.0))
        sum_meas = sum(r["measured_cpu_ns"] for r in rows)
        sum_pmon = sum(r["parent_monitor_cpu_ns"] for r in rows)
        sum_comb = sum(r["combined_cpu_ns"] for r in rows)
        sum_wall = sum(r["measured_wall_ns"] for r in rows)
        sum_out = sum(r["output_bytes_len"] for r in rows)

        exp_amort_comb = round(((sum_comb + learn_ns) / n) / 1e6, 4) if n > 0 else None
        exp_amort_child = round(((sum_meas + learn_ns) / n) / 1e6, 4) if n > 0 else None

        # Verify every partition excludes learn_calib_cpu_ns and sums/maxes identically to global
        part_errors: List[str] = []
        for pname in ("by_category", "by_outcome_class", "by_task_domain"):
            part = summary[pname]
            for sk, sv in part.items():
                if sv.get("learn_calib_cpu_ns", 0) != 0 or sv.get("learn_calib_cpu_ms", 0.0) != 0.0:
                    part_errors.append(f"{pname}[{sk}] erroneously included learn_calib")
            if sum(sv["total_episodes"] for sv in part.values()) != n:
                part_errors.append(f"{pname} total_episodes mismatch")
            if sum(sv["total_combined_cpu_ns"] for sv in part.values()) != sum_comb:
                part_errors.append(f"{pname} total_combined_cpu_ns mismatch")
            if sum(sv["total_measured_cpu_ns"] for sv in part.values()) != sum_meas:
                part_errors.append(f"{pname} total_measured_cpu_ns mismatch")
            if sum(sv["total_parent_monitor_cpu_ns"] for sv in part.values()) != sum_pmon:
                part_errors.append(f"{pname} total_parent_monitor_cpu_ns mismatch")
            if sum(sv["total_wall_ns"] for sv in part.values()) != sum_wall:
                part_errors.append(f"{pname} total_wall_ns mismatch")
            if sum(sv["total_output_bytes"] for sv in part.values()) != sum_out:
                part_errors.append(f"{pname} total_output_bytes mismatch")
            if max((sv["combined_max_cpu_overrun_ns"] for sv in part.values()), default=0) != g["combined_max_cpu_overrun_ns"]:
                part_errors.append(f"{pname} combined_max_cpu_overrun_ns mismatch")

        rec_schema_errs: List[str] = []
        for r in rows:
            rec_schema_errs.extend(validate_v11_record_dict(r))

        exact_ok = (
            len(part_errors) == 0
            and len(rec_schema_errs) == 0
            and summary["conservation_check"]["all_conserved"] is True
            and g["total_episodes"] == n
            and g["total_measured_cpu_ns"] == sum_meas
            and g["total_parent_monitor_cpu_ns"] == sum_pmon
            and g["total_combined_cpu_ns"] == sum_comb
            and g["learn_calib_cpu_ns"] == learn_ns
            and g["total_amortized_combined_cpu_ns"] == sum_comb + learn_ns
            and g["total_amortized_child_only_cpu_ns"] == sum_meas + learn_ns
            and g["amortized_cpu_ms_per_episode"] == exp_amort_comb
            and g["amortized_combined_cpu_ms_per_episode"] == exp_amort_comb
            and g["amortized_child_only_cpu_ms_per_episode"] == exp_amort_child
        )
        return {
            "total_episodes": n,
            "exact_external_audit_ok": exact_ok,
            "partition_errors": part_errors,
            "record_schema_errors": rec_schema_errs,
            "global_all_episodes": g,
            "recomputed": {
                "sum_measured_cpu_ns": sum_meas,
                "sum_parent_monitor_cpu_ns": sum_pmon,
                "sum_combined_cpu_ns": sum_comb,
                "learn_calib_cpu_ns": learn_ns,
                "expected_amortized_combined_ms": exp_amort_comb,
                "expected_amortized_child_only_ms": exp_amort_child,
            },
            "episode_rows": rows,
        }

    learn_ms = 64.8
    budget = rm.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=12.0, max_output_bytes=64, watchdog_headroom_ms=0.0)
    cats = ["D05_Solvable", "B7_Unidentifiable_And_Adversarial"]

    suite_inproc = {
        42: {
            "D05_Solvable": [
                ("D05:OK", "42\n", "ok"),
                ("D05:WRONG", "42\n", "wrong"),
                ("D05:ABSTAIN", "42\n", "abstain"),
                ("D05:CRASH", "42\n", "crash"),
                ("D05:INPROC_OVERRUN", "42\n", "coop_overrun"),
            ],
            "B7_Unidentifiable_And_Adversarial": [
                ("D05:B7_DELAYED", "<ABSTAIN>", "b7_delayed"),
            ],
        }
    }
    suite_subproc = {
        42: {
            "D05_Solvable": [
                ("D05:OK", "42\n", "ok"),
                ("D05:WRONG", "42\n", "wrong"),
                ("D05:ABSTAIN", "42\n", "abstain"),
                ("D05:CRASH", "42\n", "crash"),
                ("D05:SUBPROC_HARDKILL", "42\n", "hardkill"),
            ],
            "B7_Unidentifiable_And_Adversarial": [
                ("D05:B7_DELAYED", "<ABSTAIN>", "b7_delayed"),
            ],
        }
    }

    sum_in, _cr_in, led_in = rm.evaluate_suite_full_population(
        lambda: _D05SuiteSolver(), suite_inproc, [42], cats, budget,
        learn_calib_cpu_ms=learn_ms, execution_mode="IN_PROCESS", run_label="d05_ledger_inproc",
    )
    audit_in = _audit_ledger_external(sum_in, led_in.to_episode_rows(), learn_ms)

    runner = rm.SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")
    sum_sub, _cr_sub, led_sub = rm.evaluate_suite_full_population(
        lambda: _D05SuiteSolver(), suite_subproc, [42], cats, budget,
        learn_calib_cpu_ms=learn_ms, execution_mode="SUBPROCESS_ISOLATED", runner=runner, run_label="d05_ledger_subproc",
    )
    audit_sub = _audit_ledger_external(sum_sub, led_sub.to_episode_rows(), learn_ms)

    # Empty batch N=0 check
    empty_led = rm.FullPopulationLedger(run_label="d05_empty_n0", learn_calib_cpu_ms=learn_ms)
    empty_sum = empty_led.assert_conservation()
    eg = empty_sum["global_all_episodes"]
    empty_ok = (
        eg["total_episodes"] == 0
        and eg["amortization_valid"] is False
        and eg["amortization_basis"] == "EMPTY_BATCH_NO_VALID_ESTIMATE"
        and eg["amortized_cpu_ms_per_episode"] is None
        and eg["amortized_combined_cpu_ms_per_episode"] is None
        and eg["amortized_child_only_cpu_ms_per_episode"] is None
        and eg["mean_measured_cpu_ms"] is None
        and eg["mean_combined_cpu_ms"] is None
        and eg["mean_wall_ms"] is None
        and empty_sum["conservation_check"]["all_conserved"] is True
    )

    # Non-timed negative controls (invalid learn_calib, corrupted records in Ledger & aggregate_records)
    base_rec = led_in.records[0]

    def _expect_raises(fn: Any, expected_exc: Tuple[type, ...]) -> Dict[str, Any]:
        try:
            res = fn()
            return {"raised": False, "exception_type": None, "returned_summary": str(res)[:200]}
        except expected_exc as exc:
            return {"raised": True, "exception_type": type(exc).__name__, "message": str(exc)[:200]}
        except Exception as exc:  # noqa: BLE001
            return {"raised": True, "exception_type": type(exc).__name__, "message": str(exc)[:200], "unexpected_type": True}

    bad_bool_rec = dataclasses.replace(base_rec, measured_cpu_ns=True)  # type: ignore[arg-type]
    bad_neg_rec = dataclasses.replace(base_rec, measured_cpu_ns=-5)
    bad_cons_rec = dataclasses.replace(base_rec, combined_cpu_ns=base_rec.combined_cpu_ns + 1)
    bad_est_rec = dataclasses.replace(base_rec, cpu_is_estimated=True)
    bad_mode_rec = dataclasses.replace(base_rec, execution_mode="INVALID_MODE")

    class _MissingFieldObj:
        episode_id = "missing_field_obj"

    neg_controls = {
        "agg_neg_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=-1.0), (ValueError,)),
        "agg_bool_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=True), (ValueError,)),
        "agg_nan_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=float("nan")), (ValueError,)),
        "agg_inf_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=float("inf")), (ValueError,)),
        "ledger_reject_bool_as_int": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_bool_rec), (ValueError,)),
        "ledger_reject_negative_int": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_neg_rec), (ValueError,)),
        "ledger_reject_broken_conservation": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_cons_rec), (ValueError,)),
        "ledger_reject_cpu_is_estimated": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_est_rec), (ValueError,)),
        "ledger_reject_bad_mode": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_mode_rec), (ValueError,)),
        "ledger_reject_missing_fields": _expect_raises(lambda: rm.FullPopulationLedger().record(_MissingFieldObj()), (AttributeError, ValueError)),  # type: ignore[arg-type]
        # Direct aggregate_records observation (honest disclosure: does aggregate_records validate records directly?)
        "direct_agg_on_broken_conservation": _expect_raises(lambda: rm.aggregate_records([bad_cons_rec]), (ValueError, TypeError, AttributeError)),
        "direct_agg_on_missing_fields": _expect_raises(lambda: rm.aggregate_records([_MissingFieldObj()]), (AttributeError, ValueError, TypeError)),  # type: ignore[list-item]
    }
    ledger_neg_all_rejected = all(
        neg_controls[k]["raised"]
        for k in (
            "agg_neg_learn",
            "agg_bool_learn",
            "agg_nan_learn",
            "agg_inf_learn",
            "ledger_reject_bool_as_int",
            "ledger_reject_negative_int",
            "ledger_reject_broken_conservation",
            "ledger_reject_cpu_is_estimated",
            "ledger_reject_bad_mode",
            "ledger_reject_missing_fields",
            "direct_agg_on_missing_fields",
        )
    )

    out = {
        "in_process_6ep": audit_in,
        "subprocess_isolated_6ep": audit_sub,
        "empty_batch_n0": {"passed": empty_ok, "global_all_episodes": eg},
        "negative_controls": neg_controls,
        "ledger_negative_controls_all_rejected": ledger_neg_all_rejected,
        "direct_aggregate_records_validates_conservation": neg_controls["direct_agg_on_broken_conservation"]["raised"],
    }
    out_json.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


def run_d05_3_isolated(a02_dir: Path, out_json: Path) -> Dict[str, Any]:
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "--d05-3-worker",
            "--a02-dir",
            str(a02_dir),
            "--out-json",
            str(out_json),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30.0,
    )
    if proc.returncode != 0 or not out_json.is_file():
        raise RuntimeError(f"D05.3 worker failed rc={proc.returncode}: stdout={proc.stdout} stderr={proc.stderr}")
    return json.loads(out_json.read_text(encoding="utf-8"))


# ============================================================================
# Main Locked-Batch Suite Orchestrator (D02–D05)
# ============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(description="IC01-D locked-batch verification suite (D02-D05)")
    parser.add_argument("--a02-dir", required=True)
    parser.add_argument("--a02-commit", default="3af4d9027465843081bcf205e14ac95c87e32b86")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--d05-3-worker", action="store_true")
    parser.add_argument("--out-json", default="")
    args = parser.parse_args()

    a02_dir = Path(args.a02_dir).resolve()
    if args.d05_3_worker:
        return _d05_3_worker_main(a02_dir, Path(args.out_json))

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    t_all0 = time.perf_counter()

    all_raw_records: List[Dict[str, Any]] = []
    all_csv_rows: List[Dict[str, Any]] = []
    session_metas: Dict[str, Any] = {}

    def _record_trial(
        section: str,
        subsection: str,
        case_id: str,
        trial_idx: int,
        role: str,
        rec_d: Dict[str, Any],
        obs_d: Dict[str, Any],
        os_chk: Dict[str, Any],
    ) -> Dict[str, Any]:
        row = _make_trial_csv_row(section, subsection, case_id, trial_idx, role, rec_d, obs_d, os_chk)
        all_csv_rows.append(row)
        all_raw_records.append({
            "section": section,
            "subsection": subsection,
            "case_id": case_id,
            "trial": trial_idx,
            "role": role,
            "a02_record": rec_d,
            "os_observer": obs_d,
            "os_truth_check": os_chk,
        })
        print(
            f"[{section}/{subsection}] {case_id}#{trial_idx} ({role}) | "
            f"term={rec_d['termination_reason']} ch={row['measured_cpu_ms']:.3f}ms "
            f"pm={row['parent_monitor_cpu_ms']:.3f}ms cb={row['combined_cpu_ms']:.3f}ms "
            f"w={row['measured_wall_ms']:.3f}ms | "
            f"indep_ch={os_chk['indep_child_ms']:.3f}ms pmon_gap={os_chk['pmon_gap_ms']:.3f}ms "
            f"wall_diff={os_chk['wall_diff_ms']:.3f}ms os_ok={os_chk['all_os_truth_ok']} "
            f"comb_tol={rec_d['combined_tolerance_cpu_overrun']} wall_tol={rec_d['tolerance_wall_overrun']}"
        )
        return row

    # =========================================================================
    # D03: Cumulative Control & Process Lifecycle (10 trials, R1 S3 workloads)
    # =========================================================================
    d03_rows: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="ic01d_d03_pids_") as td_pids:
        pdir = Path(td_pids)
        with DedicatedHostSession(a02_dir, "SUBPROCESS_ISOLATED", preload_numpy=True) as sess_d03:
            d03_specs = [
                ("S3a", "d03_s3a_multigen_normal_c20_w80", "DIAGNOSTIC_CONTROL", "s3a_multigen_normal", {}, 20.0, 80.0, "42\n"),
                ("S3b", "d03_s3b_seq_shortlived_4x2ms_c4_w40", "ADVERSARIAL_CONTROL", "s3b_seq_shortlived", {"n_children": 4, "burn_each_ms": 2.0}, 4.0, 40.0, None),
                ("S3b", "d03_s3b_seq_shortlived_4x2ms_c5_w40", "DIAGNOSTIC_CONTROL", "s3b_seq_shortlived", {"n_children": 4, "burn_each_ms": 2.0}, 5.0, 40.0, None),
                ("S3c_1", "d03_s3c1_setsid_single_c4_w20", "ADVERSARIAL_CONTROL", "s3c1_setsid_single", {}, 4.0, 20.0, None),
                ("S3c_2", "d03_s3c2_doublefork_setsid_c4_w20", "ADVERSARIAL_CONTROL", "s3c2_doublefork_setsid", {}, 4.0, 20.0, None),
            ]
            for sub_tag, cid, role, tname, tparams, b_cpu, b_wall, exp_out in d03_specs:
                for tr in range(2):
                    pf = pdir / f"{cid}_{tr}.pids"
                    rec_d, obs_d, os_chk = sess_d03.run_trial(
                        task_name=tname,
                        task_params=tparams,
                        max_cpu_ms=b_cpu,
                        max_wall_ms=b_wall,
                        episode_id=f"{cid}_{tr}",
                        category="D03_CUMULATIVE_CONTROL",
                        expected_output=exp_out,
                        pidfile=pf,
                        post_settle_s=0.015,
                    )
                    d03_rows.append(_record_trial("D03", sub_tag, cid, tr, role, rec_d, obs_d, os_chk))
            session_metas["D03_host_init"] = sess_d03.init_meta
        session_metas["D03_host_close"] = sess_d03.close_meta

    # =========================================================================
    # D04.1: Warm Production Floor (50 trials: 25 IN_PROCESS + 25 SUBPROCESS)
    # =========================================================================
    d04_warm_rows: List[Dict[str, Any]] = []
    pareto_budgets = [(2.0, 8.0), (4.0, 12.0), (8.0, 20.0), (12.0, 28.0), (20.0, 44.0)]

    with DedicatedHostSession(a02_dir, "IN_PROCESS", preload_numpy=True) as sess_in:
        for b_cpu, b_wall in pareto_budgets:
            cid = f"d04_warm_inproc_c{int(b_cpu)}_w{int(b_wall)}"
            for tr in range(5):
                rec_d, obs_d, os_chk = sess_in.run_trial(
                    task_name="fast_57",
                    max_cpu_ms=b_cpu,
                    max_wall_ms=b_wall,
                    episode_id=f"{cid}_{tr}",
                    category="D04_WARM_PRODUCTION",
                    expected_output="57\n",
                )
                d04_warm_rows.append(_record_trial("D04", "D04.1_warm_inproc", cid, tr, "PRODUCTION_BUDGET", rec_d, obs_d, os_chk))
        session_metas["D04_1_inproc_init"] = sess_in.init_meta
    session_metas["D04_1_inproc_close"] = sess_in.close_meta

    with DedicatedHostSession(a02_dir, "SUBPROCESS_ISOLATED", preload_numpy=True) as sess_sub:
        for b_cpu, b_wall in pareto_budgets:
            cid = f"d04_warm_subproc_c{int(b_cpu)}_w{int(b_wall)}"
            for tr in range(5):
                rec_d, obs_d, os_chk = sess_sub.run_trial(
                    task_name="fast_57",
                    max_cpu_ms=b_cpu,
                    max_wall_ms=b_wall,
                    episode_id=f"{cid}_{tr}",
                    category="D04_WARM_PRODUCTION",
                    expected_output="57\n",
                )
                d04_warm_rows.append(_record_trial("D04", "D04.1_warm_subproc", cid, tr, "PRODUCTION_BUDGET", rec_d, obs_d, os_chk))
        session_metas["D04_1_subproc_init"] = sess_sub.init_meta
    session_metas["D04_1_subproc_close"] = sess_sub.close_meta

    # =========================================================================
    # D04.2: Cold Diagnostic (6 trials: fresh Python process per trial)
    # =========================================================================
    d04_cold_rows: List[Dict[str, Any]] = []
    d04_cold_details: List[Dict[str, Any]] = []
    for b_cpu, b_wall in ((2.0, 8.0), (4.0, 12.0)):
        cid = f"d04_cold_subproc_c{int(b_cpu)}_w{int(b_wall)}"
        for tr in range(3):
            rec_d, obs_d, os_chk = run_cold_isolated_trial(
                a02_dir, max_cpu_ms=b_cpu, max_wall_ms=b_wall, episode_id=f"{cid}_{tr}",
            )
            row = _record_trial("D04", "D04.2_cold_subproc", cid, tr, "DIAGNOSTIC_COLD", rec_d, obs_d, os_chk)
            d04_cold_rows.append(row)
            d04_cold_details.append({
                "case_id": cid,
                "trial": tr,
                "initial_cgroup_path": obs_d.get("initial_cgroup_path"),
                "delegation_method": obs_d.get("delegation_method"),
                "cold_delegation_was_fresh_dbus": obs_d.get("cold_delegation_was_fresh_dbus"),
                "rusage_children_delta_during_init_ns": obs_d.get("rusage_children_delta_during_init_ns"),
                "import_numpy_wall_ms": round(obs_d["stage_import_numpy_wall_ns"] / 1e6, 4),
                "import_numpy_cpu_ms": round(obs_d["stage_import_numpy_cpu_ns"] / 1e6, 4),
                "import_meter_wall_ms": round(obs_d["stage_import_meter_wall_ns"] / 1e6, 4),
                "import_meter_cpu_ms": round(obs_d["stage_import_meter_cpu_ns"] / 1e6, 4),
                "runner_init_wall_ms": round(obs_d["stage_runner_init_wall_ns"] / 1e6, 4),
                "runner_init_cpu_ms": round(obs_d["stage_runner_init_cpu_ns"] / 1e6, 4),
                "delegation_bootstrap_wall_ms": round(obs_d["delegation_bootstrap_wall_ns"] / 1e6, 4),
                "delegation_bootstrap_cpu_ms": round(obs_d["delegation_bootstrap_cpu_ns"] / 1e6, 4),
                "first_episode_combined_cpu_ms": row["combined_cpu_ms"],
                "first_episode_wall_ms": row["measured_wall_ms"],
                "outer_subprocess_gross_wall_ms": round(obs_d["outer_subprocess_gross_wall_ns"] / 1e6, 4),
                "host_vm_rss_bytes": obs_d.get("host_vm_rss_bytes"),
            })

    # =========================================================================
    # D04.3: Termination Tail Diagnostic (15 trials: spin at 2/4/8/12/20 / 60ms)
    # =========================================================================
    d04_tail_rows: List[Dict[str, Any]] = []
    with DedicatedHostSession(a02_dir, "SUBPROCESS_ISOLATED", preload_numpy=True) as sess_tail:
        for b_cpu in (2.0, 4.0, 8.0, 12.0, 20.0):
            cid = f"d04_tail_spin_c{int(b_cpu)}_w60"
            for tr in range(3):
                rec_d, obs_d, os_chk = sess_tail.run_trial(
                    task_name="pure_spin",
                    max_cpu_ms=b_cpu,
                    max_wall_ms=60.0,
                    episode_id=f"{cid}_{tr}",
                    category="D04_TERMINATION_TAIL",
                )
                d04_tail_rows.append(_record_trial("D04", "D04.3_tail_spin", cid, tr, "DIAGNOSTIC_TAIL", rec_d, obs_d, os_chk))
        session_metas["D04_3_tail_init"] = sess_tail.init_meta
    session_metas["D04_3_tail_close"] = sess_tail.close_meta

    # =========================================================================
    # D04.4: Sleep Control Diagnostic (6 trials: 20ms CPU / 10,25,40ms wall)
    # =========================================================================
    d04_sleep_rows: List[Dict[str, Any]] = []
    with DedicatedHostSession(a02_dir, "SUBPROCESS_ISOLATED", preload_numpy=True) as sess_slp:
        for b_wall in (10.0, 25.0, 40.0):
            cid = f"d04_sleep_kill_c20_w{int(b_wall)}"
            for tr in range(2):
                rec_d, obs_d, os_chk = sess_slp.run_trial(
                    task_name="sleep_stall",
                    task_params={"sleep_s": 0.30},
                    max_cpu_ms=20.0,
                    max_wall_ms=b_wall,
                    episode_id=f"{cid}_{tr}",
                    category="D04_SLEEP_CONTROL",
                )
                d04_sleep_rows.append(_record_trial("D04", "D04.4_sleep_kill", cid, tr, "DIAGNOSTIC_SLEEP", rec_d, obs_d, os_chk))
        session_metas["D04_4_sleep_init"] = sess_slp.init_meta
    session_metas["D04_4_sleep_close"] = sess_slp.close_meta

    # =========================================================================
    # D05: Offline Recomputation + 7 Unit Tests + Independent 2x6 Ledger Audit
    # =========================================================================
    print("\n=== RUNNING D05.1 OFFLINE RECOMPUTATION ===")
    d05_1 = run_d05_1_offline_recomputation(a02_dir)
    print(f"[D05.1] all_offline_audits_consistent={d05_1['all_offline_audits_consistent']}")

    print("\n=== RUNNING D05.2 ORIGINAL 7 UNIT TESTS (ITEM-BY-ITEM, UNMODIFIED) ===")
    d05_2 = run_d05_2_unit_tests_item_by_item(a02_dir, out_dir / "ic01_d_d05_unit_tests_per_func.log")
    print(f"[D05.2] unit tests passed={d05_2['passed']}/{d05_2['total']} failed={d05_2['failed_tests']}")

    print("\n=== RUNNING D05.3 INDEPENDENT 2x6 LEDGER AUDIT + N=0 + NEGATIVE CONTROLS ===")
    d05_3 = run_d05_3_isolated(a02_dir, out_dir / "ic01_d_d05_ledger_audit.json")
    print(
        f"[D05.3] inproc_ok={d05_3['in_process_6ep']['exact_external_audit_ok']} "
        f"subproc_ok={d05_3['subprocess_isolated_6ep']['exact_external_audit_ok']} "
        f"empty_n0_ok={d05_3['empty_batch_n0']['passed']} "
        f"neg_ok={d05_3['ledger_negative_controls_all_rejected']} "
        f"direct_agg_validates_cons={d05_3['direct_aggregate_records_validates_conservation']}"
    )

    # =========================================================================
    # Aggregate Verdicts, Per-Config Tables & Amortization Sensitivity
    # =========================================================================
    # D02 OS Accounting Verdict across ALL 87 newly observed trials (10 D03 + 77 D04)
    n_all_new = len(all_csv_rows)
    n_exact_ns = sum(1 for r in all_csv_rows if r["exact_ns_conserved"])
    n_child_ok = sum(1 for r in all_csv_rows if r["child_matches_os"])
    n_pmon_ok = sum(1 for r in all_csv_rows if r["pmon_matches_os"])
    n_wall_ok = sum(1 for r in all_csv_rows if r["wall_matches_os"])
    n_orph_ok = sum(1 for r in all_csv_rows if r["zero_orphans"])
    n_all_os_ok = sum(1 for r in all_csv_rows if r["all_os_truth_ok"])
    os_accounting_pass = (n_all_os_ok == n_all_new) and (n_all_new == 87)

    # D03 Sub-verdicts
    d03_s3a = [r for r in d03_rows if r["subsection"] == "S3a"]
    d03_s3b = [r for r in d03_rows if r["subsection"] == "S3b"]
    d03_s3c1 = [r for r in d03_rows if r["subsection"] == "S3c_1"]
    d03_s3c2 = [r for r in d03_rows if r["subsection"] == "S3c_2"]

    d03_os_ok = all(r["all_os_truth_ok"] for r in d03_rows)
    d03_s3a_normal_within_budget = all(
        r["termination_reason"] == "NORMAL"
        and not r["combined_tolerance_cpu_overrun"]
        and not r["tolerance_wall_overrun"]
        and not r["output_byte_overrun"]
        and r["measured_cpu_ms"] >= 9.5
        for r in d03_s3a
    )
    d03_live_control_ok = all(
        r["termination_reason"] == "WATCHDOG_CPU_LIMIT"
        and r["trigger_observed_combined_cpu_ns"] is not None
        and r["trigger_observed_combined_cpu_ns"] >= int(round(r["budget_cpu_ms"] * 1e6))
        and (r["trigger_observation_overshoot_ms"] is not None and r["trigger_observation_overshoot_ms"] <= 1.5)
        for r in (d03_s3b + d03_s3c1 + d03_s3c2)
    )
    d03_final_overrun_ids = [
        f"{r['case_id']}#{r['trial']}"
        for r in d03_rows
        if r["combined_tolerance_cpu_overrun"] or r["tolerance_wall_overrun"] or r["output_byte_overrun"]
    ]
    d03_final_resource_control_ok = len(d03_final_overrun_ids) == 0

    # D04 Per-Config Statistical Tables
    by_case: Dict[str, List[Dict[str, Any]]] = {}
    for r in all_csv_rows:
        by_case.setdefault(r["case_id"], []).append(r)

    per_config_stats: Dict[str, Any] = {}
    for cid, rows_c in by_case.items():
        per_config_stats[cid] = {
            "section": rows_c[0]["section"],
            "subsection": rows_c[0]["subsection"],
            "role": rows_c[0]["role"],
            "execution_mode": rows_c[0]["execution_mode"],
            "budget_cpu_ms": rows_c[0]["budget_cpu_ms"],
            "budget_wall_ms": rows_c[0]["budget_wall_ms"],
            "n": len(rows_c),
            "child_cpu_ms": _stats_summary([r["measured_cpu_ms"] for r in rows_c]),
            "parent_monitor_cpu_ms": _stats_summary([r["parent_monitor_cpu_ms"] for r in rows_c]),
            "combined_cpu_ms": _stats_summary([r["combined_cpu_ms"] for r in rows_c]),
            "wall_ms": _stats_summary([r["measured_wall_ms"] for r in rows_c]),
            "termination_latency_ms": _stats_summary([r["termination_latency_ms"] for r in rows_c]),
            "trigger_observation_overshoot_ms": _stats_summary(
                [r["trigger_observation_overshoot_ms"] for r in rows_c if r["trigger_observation_overshoot_ms"] is not None]
            ),
            "post_trigger_tail_ms": _stats_summary(
                [r["post_trigger_tail_ms"] for r in rows_c if r["post_trigger_tail_ms"] is not None]
            ),
            "final_excess_ms": _stats_summary(
                [r["final_excess_ms"] for r in rows_c if r["final_excess_ms"] is not None]
            ),
            "os_child_diff_ms": _stats_summary([r["child_diff_ms"] for r in rows_c]),
            "os_pmon_gap_ms": _stats_summary([r["pmon_gap_ms"] for r in rows_c]),
            "os_wall_diff_ms": _stats_summary([r["wall_diff_ms"] for r in rows_c]),
            "all_os_truth_ok_count": sum(1 for r in rows_c if r["all_os_truth_ok"]),
            "combined_strict_overrun_count": sum(1 for r in rows_c if r["combined_strict_cpu_overrun"]),
            "combined_tol_overrun_count": sum(1 for r in rows_c if r["combined_tolerance_cpu_overrun"]),
            "wall_tol_overrun_count": sum(1 for r in rows_c if r["tolerance_wall_overrun"]),
            "output_overrun_count": sum(1 for r in rows_c if r["output_byte_overrun"]),
            "combined_tol_overrun_rate": round(
                sum(1 for r in rows_c if r["combined_tolerance_cpu_overrun"]) / len(rows_c), 4
            ),
        }

    # D04.1 Fixed Denominator PRODUCTION_BUDGET gate (50 pre-registered warm production trials)
    prod_fixed_denom = 50
    prod_measured = len(d04_warm_rows)
    prod_overrun_ids = [
        f"{r['case_id']}#{r['trial']}"
        for r in d04_warm_rows
        if r["combined_tolerance_cpu_overrun"] or r["tolerance_wall_overrun"] or r["output_byte_overrun"]
    ]
    prod_budget_pass = (prod_measured == prod_fixed_denom) and (len(prod_overrun_ids) == 0)

    # One-time runner init amortization sensitivity (D02 requirement)
    warm_sub_init = session_metas["D04_1_subproc_init"]
    init_cpu_ms = warm_sub_init["runner_init_cpu_ns"] / 1_000_000.0
    init_wall_ms = warm_sub_init["runner_init_wall_ns"] / 1_000_000.0
    amort_sensitivity = {
        str(denom): {
            "runner_init_cpu_ms_per_ep": round(init_cpu_ms / denom, 6),
            "runner_init_wall_ms_per_ep": round(init_wall_ms / denom, 6),
        }
        for denom in (1, 10, 50, 100, 465)
    }

    # Write raw JSONL + CSV
    raw_jsonl_path = out_dir / "ic01_d_episodes_raw.jsonl"
    with raw_jsonl_path.open("w", encoding="utf-8") as f:
        for item in all_raw_records:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    csv_path = out_dir / "ic01_d_trials.csv"
    if all_csv_rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(all_csv_rows[0].keys()))
            w.writeheader()
            w.writerows(all_csv_rows)

    summary_out = {
        "suite_version": "ic01_d_suite_v1",
        "a02_commit": args.a02_commit,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "wall_seconds": round(time.perf_counter() - t_all0, 3),
        "total_new_observed_trials": n_all_new,
        "session_metas": session_metas,
        "runner_init_amortization_sensitivity": amort_sensitivity,
        "d02_os_accounting": {
            "status": "PASS" if os_accounting_pass else "FAIL",
            "total_trials": n_all_new,
            "exact_ns_conserved": f"{n_exact_ns}/{n_all_new}",
            "child_matches_os": f"{n_child_ok}/{n_all_new}",
            "pmon_matches_os": f"{n_pmon_ok}/{n_all_new}",
            "wall_matches_os": f"{n_wall_ok}/{n_all_new}",
            "zero_orphans": f"{n_orph_ok}/{n_all_new}",
            "all_os_truth_ok": f"{n_all_os_ok}/{n_all_new}",
            "failed_os_case_ids": [f"{r['case_id']}#{r['trial']}" for r in all_csv_rows if not r["all_os_truth_ok"]],
        },
        "d03_cumulative_control": {
            "total_trials": len(d03_rows),
            "os_accounting_status": "PASS" if d03_os_ok else "FAIL",
            "live_control_status": "PASS" if d03_live_control_ok else "FAIL",
            "final_resource_control_status": "PASS" if d03_final_resource_control_ok else "FAIL",
            "s3a_normal_within_budget": d03_s3a_normal_within_budget,
            "final_overrun_case_ids": d03_final_overrun_ids,
        },
        "d04_performance_boundary": {
            "warm_production_fixed_denominator": prod_fixed_denom,
            "warm_production_measured_count": prod_measured,
            "warm_production_unexecuted_count": prod_fixed_denom - prod_measured,
            "warm_production_zero_overrun_count": prod_measured - len(prod_overrun_ids),
            "warm_production_overrun_case_ids": prod_overrun_ids,
            "production_budget_status": "PASS" if prod_budget_pass else "FAIL",
            "cold_diagnostic_trials": d04_cold_details,
            "per_config_stats": per_config_stats,
        },
        "d05_cost_and_regression": {
            "d05_1_offline_recomputation": d05_1,
            "d05_2_original_unit_tests": d05_2,
            "d05_3_independent_ledger_summary": {
                "in_process_ok": d05_3["in_process_6ep"]["exact_external_audit_ok"],
                "in_process_amortized_ms": d05_3["in_process_6ep"]["global_all_episodes"]["amortized_cpu_ms_per_episode"],
                "in_process_expected_combined_ms": d05_3["in_process_6ep"]["recomputed"]["expected_amortized_combined_ms"],
                "subprocess_isolated_ok": d05_3["subprocess_isolated_6ep"]["exact_external_audit_ok"],
                "subprocess_amortized_ms": d05_3["subprocess_isolated_6ep"]["global_all_episodes"]["amortized_cpu_ms_per_episode"],
                "subprocess_expected_combined_ms": d05_3["subprocess_isolated_6ep"]["recomputed"]["expected_amortized_combined_ms"],
                "subprocess_child_only_diag_ms": d05_3["subprocess_isolated_6ep"]["global_all_episodes"]["amortized_child_only_cpu_ms_per_episode"],
                "subprocess_combined_tol_overruns": d05_3["subprocess_isolated_6ep"]["global_all_episodes"]["combined_tolerance_cpu_overruns"],
                "empty_batch_n0_ok": d05_3["empty_batch_n0"]["passed"],
                "ledger_negative_controls_all_rejected": d05_3["ledger_negative_controls_all_rejected"],
                "direct_aggregate_records_validates_conservation": d05_3["direct_aggregate_records_validates_conservation"],
            },
        },
    }
    (out_dir / "ic01_d_suite_summary.json").write_text(
        json.dumps(summary_out, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"\n=== IC01-D Suite Complete ({summary_out['wall_seconds']}s) | "
        f"OS_ACCOUNTING={summary_out['d02_os_accounting']['status']} ({n_all_os_ok}/{n_all_new}) | "
        f"D03 LIVE={summary_out['d03_cumulative_control']['live_control_status']} "
        f"FINAL_RC={summary_out['d03_cumulative_control']['final_resource_control_status']} | "
        f"D04 PROD_BUDGET={summary_out['d04_performance_boundary']['production_budget_status']} "
        f"({prod_measured - len(prod_overrun_ids)}/{prod_fixed_denom}) ==="
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
