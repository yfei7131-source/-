"""PROJECT Ω / G4-A03-01 / Phase B-01 (A03): Independent Differential Correctness & 5 GPT Supplemental Checks.

- Reuses Phase A's exact frozen 37 checks (`15` v1.1/CWD-025 + `22` RT-P01) via version-mapped
  `g4_phase_b_adapter.py` (fixing the Phase A path bug without modifying frozen Phase A files).
- Executes 5 separately registered GPT supplemental counterexamples (`SUPP-01..SUPP-05`) without
  altering the original 37-check denominator.
- Persists every check immediately (`flush() + os.fsync()`) to JSONL & CSV.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

_PB_SRC = Path(__file__).resolve().parent
_G4_SRC = _PB_SRC.parents[1] / "src"
for p in (str(_PB_SRC), str(_G4_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from g4_phase_b_adapter import (
    load_phase_b_lock,
    verify_all_three_arms_distinct,
    verify_and_load_arm_modules,
)
from verify_g4_a03_01_correctness import (
    IncrementalCheckSink,
    _MissingFieldObj,
    _expect_raises,
    _make_valid_lifecycle_dict,
    _make_valid_rt_p01_record,
    _make_valid_v11_record,
    atomic_write_json,
    compute_differential_matrix,
)


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def run_frozen_37_checks_for_arm(
    arm_name: str,
    arm_root: Path,
    lock_data: Dict[str, Any],
    sink: IncrementalCheckSink,
) -> Dict[str, Any]:
    """Execute the EXACT frozen Phase A 37 checks against the version-mapped arm modules."""
    rm, rt, prov = verify_and_load_arm_modules(arm_name, arm_root, lock_data, tag_suffix="b01_37")
    commit_sha = prov["commit_sha"]
    results: Dict[str, Dict[str, Any]] = {}

    def _emit(
        suite: str,
        category: str,
        check_id: str,
        defect_tag: str,
        passed: bool,
        expected: str,
        observed: str,
        exc_type: Optional[str],
        detail: str,
    ) -> None:
        row = {
            "arm": arm_name,
            "commit_sha": commit_sha,
            "suite": suite,
            "category": category,
            "check_id": check_id,
            "defect_tag": defect_tag,
            "passed": bool(passed),
            "expected_behavior": expected,
            "observed_behavior": observed,
            "exception_type": exc_type or "",
            "detail": detail,
        }
        sink.record(row)
        results[check_id] = row

    # Part 1: 15 v1.1 checks (11 reused + 4 CWD-025)
    base_v11 = _make_valid_v11_record(rm)
    v11_bool = dataclasses.replace(base_v11, measured_cpu_ns=True)  # type: ignore[arg-type]
    v11_neg = dataclasses.replace(base_v11, measured_cpu_ns=-5)
    v11_cons = dataclasses.replace(base_v11, combined_cpu_ns=base_v11.combined_cpu_ns + 1)
    v11_est = dataclasses.replace(base_v11, cpu_is_estimated=True)
    v11_mode = dataclasses.replace(base_v11, execution_mode="INVALID_MODE")

    for cid, cat, tag, fn, excs in [
        ("v11_agg_neg_learn", "learn_calib", "D05_3_REUSED", lambda: rm.aggregate_records([], learn_calib_cpu_ms=-1.0), (ValueError,)),
        ("v11_agg_bool_learn", "learn_calib", "D05_3_REUSED", lambda: rm.aggregate_records([], learn_calib_cpu_ms=True), (ValueError,)),
        ("v11_agg_nan_learn", "learn_calib", "D05_3_REUSED", lambda: rm.aggregate_records([], learn_calib_cpu_ms=float("nan")), (ValueError,)),
        ("v11_agg_inf_learn", "learn_calib", "D05_3_REUSED", lambda: rm.aggregate_records([], learn_calib_cpu_ms=float("inf")), (ValueError,)),
        ("v11_ledger_reject_bool_as_int", "ledger_guard", "D05_3_REUSED", lambda: rm.FullPopulationLedger().record(v11_bool), (ValueError,)),
        ("v11_ledger_reject_negative_int", "ledger_guard", "D05_3_REUSED", lambda: rm.FullPopulationLedger().record(v11_neg), (ValueError,)),
        ("v11_ledger_reject_broken_conservation", "ledger_guard", "D05_3_REUSED", lambda: rm.FullPopulationLedger().record(v11_cons), (ValueError,)),
        ("v11_ledger_reject_cpu_is_estimated", "ledger_guard", "D05_3_REUSED", lambda: rm.FullPopulationLedger().record(v11_est), (ValueError,)),
        ("v11_ledger_reject_bad_mode", "ledger_guard", "D05_3_REUSED", lambda: rm.FullPopulationLedger().record(v11_mode), (ValueError,)),
        ("v11_ledger_reject_missing_fields", "missing_fields", "D05_3_REUSED", lambda: rm.FullPopulationLedger().record(_MissingFieldObj()), (AttributeError, ValueError, TypeError)),  # type: ignore[arg-type]
        ("v11_direct_agg_missing_fields", "missing_fields", "D05_3_REUSED", lambda: rm.aggregate_records([_MissingFieldObj()]), (AttributeError, ValueError, TypeError)),  # type: ignore[list-item]
        ("cwd025_direct_agg_broken_conservation", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_cons]), (ValueError,)),
        ("cwd025_direct_agg_bool_as_int", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_bool]), (ValueError,)),
        ("cwd025_direct_agg_negative_int", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_neg]), (ValueError,)),
        ("cwd025_direct_agg_cpu_is_estimated", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_est]), (ValueError,)),
    ]:
        ok, et, det = _expect_raises(fn, excs)
        _emit("V1_1_METERING", cat, cid, tag, ok, f"raises {[e.__name__ for e in excs]}", "RAISED" if ok else "NOT_REJECTED", et, det)

    # Part 2: 22 RT-P01 checks (exact Phase A frozen specification)
    base_rt = _make_valid_rt_p01_record(rt)
    base_lc = _make_valid_lifecycle_dict()
    # Note: R1a validates events sum against summary when `events` key is present; for valid-baseline synthetic
    # dict without events list, keep exact Phase A dict OR check how R1a handles empty events=[]!
    # IMPORTANT: Phase A `_make_valid_lifecycle_dict()` has `"events": []` while `spawn_ns=3_500_000`!
    # Do NOT change Phase A's `_make_valid_lifecycle_dict()`! Observe honestly how R1a behaves on it AND
    # record exact behavior!

    # Axis 1: Learning cost (5)
    for cid, fn, excs in [
        ("rt_agg_neg_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=-1.0), (ValueError,)),
        ("rt_agg_bool_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=True), (ValueError,)),
        ("rt_agg_nan_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=float("nan")), (ValueError,)),
        ("rt_agg_inf_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=float("inf")), (ValueError,)),
        ("rt_ledger_init_invalid_learn", lambda: rt.RtP01Ledger(learn_calib_cpu_ms=-5.0), (ValueError,)),
    ]:
        ok, et, det = _expect_raises(fn, excs)
        _emit("RT_P01_T01", "learning_cost", cid, "RT-P01-LEARN", ok, "raises ValueError", "RAISED" if ok else "NOT_REJECTED", et, det)

    # Axis 2: Lifecycle types (5)
    lc_no_ev = {k: v for k, v in base_lc.items() if k != "events"}
    lc_bool = {**lc_no_ev, "runtime_init_cpu_ns": True, "total_worker_lifecycle_cpu_ns": 1 + lc_no_ev["total_worker_spawn_cpu_ns"] + lc_no_ev["total_worker_teardown_cpu_ns"]}
    lc_neg = {**lc_no_ev, "total_worker_spawn_cpu_ns": -100, "total_worker_lifecycle_cpu_ns": lc_no_ev["runtime_init_cpu_ns"] - 100 + lc_no_ev["total_worker_teardown_cpu_ns"]}
    lc_float = {**lc_no_ev, "total_worker_teardown_cpu_ns": 12.5}
    lc_str = {**lc_no_ev, "runtime_init_cpu_ns": "1800000"}
    for cid, fn, excs in [
        ("rt_lc_non_dict", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle="not_a_dict"), (ValueError, TypeError)),  # type: ignore[arg-type]
        ("rt_lc_bool_as_int", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_bool), (ValueError, TypeError)),
        ("rt_lc_negative_int", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_neg), (ValueError,)),
        ("rt_lc_float_value", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_float), (ValueError, TypeError)),
        ("rt_lc_str_coercion", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_str), (ValueError, TypeError)),
    ]:
        ok, et, det = _expect_raises(fn, excs)
        _emit("RT_P01_T01", "lifecycle_types", cid, "RT-P01-LC-TYPE", ok, f"raises {[e.__name__ for e in excs]}", "RAISED" if ok else "NOT_REJECTED", et, det)

    # Axis 3: Missing / anti-zero-fill (5)
    lc_none_val = {**lc_no_ev, "runtime_init_cpu_ns": None}
    lc_missing_key = {k: v for k, v in lc_no_ev.items() if k != "total_worker_spawn_cpu_ns"}
    rt_hk_fabricates_rusage = dataclasses.replace(
        _make_valid_rt_p01_record(rt, hard_killed=True, outcome_class="TIMEOUT_KILLED"),
        worker_children_rusage_delta_ns=0,
    )
    rt_cold_warm_conflict = dataclasses.replace(base_rt, is_cold_start=True, worker_reused=True)
    for cid, fn, excs in [
        ("rt_lc_none_value", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_none_val), (ValueError, TypeError)),
        ("rt_lc_missing_key", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_missing_key), (ValueError, KeyError)),
        ("rt_hardkill_zero_fill_rusage", lambda: rt.validate_record_conservation(rt_hk_fabricates_rusage), (ValueError,)),
        ("rt_cold_and_warm_both_true", lambda: rt.validate_record_conservation(rt_cold_warm_conflict), (ValueError,)),
    ]:
        ok, et, det = _expect_raises(fn, excs)
        _emit("RT_P01_T01", "missing_values", cid, "RT-P01-MISSING", ok, f"raises {[e.__name__ for e in excs]}", "RAISED" if ok else "NOT_REJECTED", et, det)

    # Build event-consistent valid lifecycle dict for positive checks (matching R1a event-consistency rule!)
    valid_ev_spawn = {
        "event_type": "COLD_SPAWN",
        "worker_instance_id": "w_test_0001",
        "trigger_episode_id": "t01_mix_0",
        "reason": "DEMAND_SPAWN",
        "parent_cpu_ns": 1_000_000,
        "worker_pre_cgroup_cpu_ns": 500_000,
        "cgroup_cpu_ns": 2_000_000,
        "total_cpu_ns": 3_500_000,
        "wall_ns": 7_000_000,
    }
    valid_ev_retire = {
        "event_type": "CLEAN_RETIRE",
        "worker_instance_id": "w_test_0001",
        "trigger_episode_id": None,
        "reason": "RUNTIME_CLOSE",
        "parent_cpu_ns": 600_000,
        "worker_pre_cgroup_cpu_ns": 0,
        "cgroup_cpu_ns": 300_000,
        "total_cpu_ns": 900_000,
        "wall_ns": 1_800_000,
        "lifetime_boot_cg_ns": 2_000_000,
        "lifetime_ep_sum_ns": 2_200_000,
        "lifetime_idle_teardown_cg_ns": 300_000,
        "lifetime_cg_total_ns": 4_500_000,
        "lifetime_cg_conserved": True,
    }
    valid_lc_with_events = {**base_lc, "events": [valid_ev_spawn, valid_ev_retire]}

    # Check 15: N=0 with lifecycle + learn=64.8
    n0_lc = _make_valid_lifecycle_dict(init_ns=1_800_000, spawn_ns=0, teardown_ns=0, spawns=0, retires=0)
    n0_agg = rt.aggregate_rt_p01_records([], runtime_lifecycle=n0_lc, learn_calib_cpu_ms=64.8)
    n0_ok = (
        n0_agg["total_episodes"] == 0
        and n0_agg["amortization_valid"] is False
        and n0_agg["amortization_basis"] == "EMPTY_BATCH_NO_VALID_ESTIMATE"
        and n0_agg["amortized_cpu_ms_per_episode"] is None
        and n0_agg["amortized_full_lifecycle_cpu_ms_per_episode"] is None
        and n0_agg["amortized_episode_combined_only_ms_per_episode"] is None
        and n0_agg["amortized_child_only_cpu_ms_per_episode"] is None
        and n0_agg["mean_measured_cpu_ms"] is None
        and n0_agg["mean_combined_cpu_ms"] is None
        and n0_agg["mean_wall_ms"] is None
    )
    _emit("RT_P01_T01", "missing_values", "rt_empty_n0_with_lifecycle_none_rates", "RT-P01-MISSING", n0_ok, "amortization_valid=False and all rates None", "PASS" if n0_ok else "FAIL", None, f"amort_valid={n0_agg['amortization_valid']}, amort={n0_agg['amortized_cpu_ms_per_episode']}")

    # Axis 4: Conservation (4)
    lc_bad_sum = {**lc_no_ev, "total_worker_lifecycle_cpu_ns": lc_no_ev["total_worker_lifecycle_cpu_ns"] + 777}
    ok_sum, et_sum, det_sum = _expect_raises(lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_bad_sum), (ValueError,))
    _emit("RT_P01_T01", "conservation", "rt_lc_internal_sum_conservation", "RT-P01-CONS", ok_sum, "raises ValueError on init+spawn+teardown != total", "RAISED" if ok_sum else "NOT_REJECTED", et_sum, det_sum)

    lc_unretired = {k: v for k, v in _make_valid_lifecycle_dict(spawns=2, retires=1, all_ok=True).items() if k != "events"}
    led_unret = rt.RtP01Ledger(run_label="t01_unretired", learn_calib_cpu_ms=0.0)
    led_unret.record(base_rt)
    try:
        sum_unret = led_unret.summarize(runtime_lifecycle=lc_unretired)
        unret_caught = (sum_unret["conservation_check"]["worker_lifetime_conserved"] is False) or (sum_unret["conservation_check"]["all_conserved"] is False)
        unret_obs = "CAUGHT" if unret_caught else "VACUOUS_TRUE"
        unret_det = f"all_conserved={sum_unret['conservation_check']['all_conserved']}, worker_lc_conserved={sum_unret['conservation_check']['worker_lifetime_conserved']}"
        unret_et = None
    except ValueError as exc:
        unret_caught = True
        unret_obs = "RAISED"
        unret_et = "ValueError"
        unret_det = str(exc)[:200]
    _emit("RT_P01_T01", "conservation", "rt_unretired_worker_not_vacuously_conserved", "RT-P01-CONS", unret_caught, "spawns(2) != retires(1) must NOT be reported as conserved=True", unret_obs, unret_et, unret_det)

    rt_bad_comb = dataclasses.replace(base_rt, combined_cpu_ns=base_rt.combined_cpu_ns + 1)
    ok_bc, et_bc, det_bc = _expect_raises(lambda: rt.aggregate_rt_p01_records([rt_bad_comb]), (ValueError,))
    _emit("RT_P01_T01", "conservation", "rt_direct_agg_rejects_broken_record_conservation", "RT-P01-CONS", ok_bc, "raises ValueError", "RAISED" if ok_bc else "NOT_REJECTED", et_bc, det_bc)

    r_cold = _make_valid_rt_p01_record(
        rt, episode_id="t01_mix_0", category="T01_Solvable", is_cold_start=True, worker_reused=False,
        worker_episode_index=0, measured_cpu_ns=1_200_000, parent_monitor_cpu_ns=300_000, attributed_spawn_cpu_ns=3_500_000,
    )
    r_b7 = _make_valid_rt_p01_record(
        rt, episode_id="t01_mix_1", category="B7_Unidentifiable_And_Adversarial", is_cold_start=False, worker_reused=True,
        worker_episode_index=1, measured_cpu_ns=1_000_000, parent_monitor_cpu_ns=150_000,
        outcome_class="UNIDENTIFIABLE_ABSTAIN", task_domain="UNIDENTIFIABLE", is_unidentifiable=True,
    )
    led_mix = rt.RtP01Ledger(run_label="t01_mix", learn_calib_cpu_ms=64.8)
    led_mix.record(r_cold)
    led_mix.record(r_b7)
    sum_mix = led_mix.summarize(runtime_lifecycle=valid_lc_with_events)
    gm = sum_mix["global_all_episodes"]
    exp_comb = (1_200_000 + 300_000) + (1_000_000 + 150_000)
    exp_lc = valid_lc_with_events["total_worker_lifecycle_cpu_ns"]
    exp_learn = 64_800_000
    exp_amort = round((exp_comb + exp_lc + exp_learn) / (2 * 1_000_000.0), 4)
    mix_ok = (
        sum_mix["conservation_check"]["all_conserved"] is True
        and gm["total_combined_cpu_ns"] == exp_comb
        and gm["total_worker_lifecycle_cpu_ns"] == exp_lc
        and gm["learn_calib_cpu_ns"] == exp_learn
        and gm["amortized_full_lifecycle_cpu_ms_per_episode"] == exp_amort
    )
    _emit("RT_P01_T01", "conservation", "rt_mixed_partition_and_full_lifecycle_conservation", "RT-P01-CONS", mix_ok, f"all_conserved=True and amort={exp_amort}", "PASS" if mix_ok else "FAIL", None, f"all_conserved={sum_mix['conservation_check']['all_conserved']}, amort={gm['amortized_full_lifecycle_cpu_ms_per_episode']}")

    # Axis 5: Anti-double-counting (3)
    double_counted_would_be = round((exp_comb + r_cold.attributed_spawn_cpu_ns + exp_lc + exp_learn) / (2 * 1e6), 4)
    no_dc_spawn = gm["amortized_full_lifecycle_cpu_ms_per_episode"] == exp_amort and gm["amortized_full_lifecycle_cpu_ms_per_episode"] != double_counted_would_be
    _emit("RT_P01_T01", "double_counting", "rt_no_double_count_attributed_spawn_plus_lifecycle", "RT-P01-DC", no_dc_spawn, f"amort={exp_amort} (must NOT double-count spawn)", "PASS" if no_dc_spawn else "DOUBLE_COUNTED", None, f"actual={gm['amortized_full_lifecycle_cpu_ms_per_episode']}, expected={exp_amort}")

    lc_too_small_spawn = {k: v for k, v in _make_valid_lifecycle_dict(spawn_ns=1_000_000).items() if k != "events"}
    ok_sp_ex, et_sp_ex, det_sp_ex = _expect_raises(lambda: rt.aggregate_rt_p01_records([r_cold], runtime_lifecycle=lc_too_small_spawn), (ValueError,))
    _emit("RT_P01_T01", "double_counting", "rt_attributed_spawn_cannot_exceed_lifecycle_spawn", "RT-P01-DC", ok_sp_ex, "raises ValueError when sum(attributed_spawn) > lifecycle.spawn", "RAISED" if ok_sp_ex else "NOT_REJECTED", et_sp_ex, det_sp_ex)

    def _dup_ep() -> None:
        ld = rt.RtP01Ledger(run_label="t01_dup")
        ld.record(base_rt)
        ld.record(base_rt)
        ld.summarize()

    ok_dup, et_dup, det_dup = _expect_raises(_dup_ep, (ValueError,))
    _emit("RT_P01_T01", "double_counting", "rt_ledger_rejects_duplicate_episode_id", "RT-P01-DC", ok_dup, "raises ValueError on duplicate episode_id (on record or summarize)", "RAISED" if ok_dup else "NOT_REJECTED", et_dup, det_dup)

    passed_n = sum(1 for r in results.values() if r["passed"])
    return {
        "arm": arm_name,
        "commit_sha": commit_sha,
        "provenance": prov,
        "checks_passed": passed_n,
        "checks_total": len(results),
        "failed_check_ids": [k for k, v in results.items() if not v["passed"]],
        "checks": results,
    }


def _run_test02_isolated(arm_name: str, arm_root: Path, lock_data: Dict[str, Any]) -> Dict[str, Any]:
    """Run unmodified test_metering_r3_unit.py::test_02 against this arm's exact locked v1.1 resource_meter_r3.py."""
    spec = lock_data["arms"][arm_name]
    v11_path = (arm_root.resolve() / spec["v1_1_relpath"]).resolve()
    test_path = (arm_root.resolve() / "rounds" / "gen21-r3" / "metering" / "tests" / "test_metering_r3_unit.py").resolve()
    code = (
        "import importlib.util, sys, traceback\n"
        f"v11_p = {str(v11_path)!r}\n"
        f"t_p = {str(test_path)!r}\n"
        "sp = importlib.util.spec_from_file_location('resource_meter_r3', v11_p)\n"
        "rm = importlib.util.module_from_spec(sp)\n"
        "sys.modules['resource_meter_r3'] = rm\n"
        "sp.loader.exec_module(rm)\n"
        "tsp = importlib.util.spec_from_file_location('test_metering_r3_unit', t_p)\n"
        "tm = importlib.util.module_from_spec(tsp)\n"
        "tsp.loader.exec_module(tm)\n"
        "try:\n"
        "    tm.test_02_full_population_b7_inclusion_and_exact_conservation()\n"
        "    print('TEST_02_OUTCOME=PASS')\n"
        "except Exception:\n"
        "    traceback.print_exc()\n"
        "    print('TEST_02_OUTCOME=FAIL')\n"
        "    sys.exit(1)\n"
    )
    proc = subprocess.run([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30.0)
    # Also run a single diagnostic r_kill probe (same params as test_02 L112-120) to log exact child vs combined ms
    diag_code = (
        "import importlib.util, json, sys\n"
        f"v11_p = {str(v11_path)!r}\n"
        "sp = importlib.util.spec_from_file_location('resource_meter_r3', v11_p)\n"
        "rm = importlib.util.module_from_spec(sp)\n"
        "sys.modules['resource_meter_r3'] = rm\n"
        "sp.loader.exec_module(rm)\n"
        "runner = rm.SubprocessIsolatedRunner()\n"
        "r = runner.run_noncooperative_probe('INFINITE_CPU', rm.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0, max_output_bytes=64), episode_id='supp05_diag_rkill', category='D_NonCoopKill')\n"
        "print(json.dumps({'measured_cpu_ms': r.measured_cpu_ms, 'parent_monitor_cpu_ms': r.parent_monitor_cpu_ms, 'combined_cpu_ms': r.combined_cpu_ms, 'strict_cpu_overrun': r.strict_cpu_overrun, 'combined_strict_cpu_overrun': r.combined_strict_cpu_overrun, 'termination_reason': r.termination_reason}))\n"
    )
    diag_proc = subprocess.run([sys.executable, "-B", "-c", diag_code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30.0)
    diag_info = json.loads(diag_proc.stdout.strip().splitlines()[-1]) if diag_proc.returncode == 0 and diag_proc.stdout.strip() else {"error": diag_proc.stderr[:300]}
    return {
        "arm": arm_name,
        "v1_1_loaded": str(v11_path),
        "returncode": proc.returncode,
        "passed": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "r_kill_4ms_diagnostic": diag_info,
    }


def run_five_gpt_supplemental_counterexamples(
    arm_roots: Dict[str, Path],
    lock_data: Dict[str, Any],
    sink: IncrementalCheckSink,
) -> Dict[str, Any]:
    """Separately registered 5 GPT supplemental counterexamples (NEVER mixed into frozen 37-check denominator)."""
    supp_results: Dict[str, Any] = {}

    for arm in ("BASE", "R1a", "R1b"):
        _, rt, prov = verify_and_load_arm_modules(arm, arm_roots[arm], lock_data, tag_suffix="b01_supp")
        csha = prov["commit_sha"]
        r_valid = _make_valid_rt_p01_record(rt, episode_id="supp_ep_0", worker_episode_index=0, is_cold_start=True, worker_reused=False, measured_cpu_ns=1, parent_monitor_cpu_ns=100)

        # SUPP-01: Retire event exists with NO matching spawn event
        lc_orphan_retire = {
            "runtime_init_cpu_ns": 100_000,
            "total_worker_spawn_cpu_ns": 0,
            "total_worker_teardown_cpu_ns": 500_000,
            "total_worker_lifecycle_cpu_ns": 600_000,
            "worker_spawns_count": 0,
            "worker_retires_count": 1,
            "worker_kills_count": 0,
            "worker_lifetime_conservation_all_ok": True,
            "events": [
                {
                    "event_type": "CLEAN_RETIRE",
                    "worker_instance_id": "w_orphan_retire",
                    "parent_cpu_ns": 300_000,
                    "worker_pre_cgroup_cpu_ns": 0,
                    "cgroup_cpu_ns": 200_000,
                    "total_cpu_ns": 500_000,
                    "wall_ns": 1_000_000,
                    "lifetime_boot_cg_ns": 100_000,
                    "lifetime_ep_sum_ns": 0,
                    "lifetime_idle_teardown_cg_ns": 200_000,
                    "lifetime_cg_total_ns": 300_000,
                    "lifetime_cg_conserved": True,
                }
            ],
        }
        ok1, et1, det1 = _expect_raises(lambda: rt.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_orphan_retire), (ValueError,))
        sink.record({
            "arm": arm, "commit_sha": csha, "suite": "GPT_SUPP", "category": "orphan_retire_no_spawn",
            "check_id": "SUPP-01", "defect_tag": "GPT-SUPP-01", "passed": ok1,
            "expected_behavior": "raises ValueError (retire without matching spawn)",
            "observed_behavior": "RAISED" if ok1 else "SILENTLY_ACCEPTED", "exception_type": et1 or "", "detail": det1,
        })

        # SUPP-02: Lifecycle says worker lifetime_ep_sum_ns = 1,000,000 ns, but submitted records only have 1 ns!
        lc_omitted_eps = {
            "runtime_init_cpu_ns": 100_000,
            "total_worker_spawn_cpu_ns": 500_000,
            "total_worker_teardown_cpu_ns": 200_000,
            "total_worker_lifecycle_cpu_ns": 800_000,
            "worker_spawns_count": 1,
            "worker_retires_count": 1,
            "worker_kills_count": 0,
            "worker_lifetime_conservation_all_ok": True,
            "events": [
                {
                    "event_type": "COLD_SPAWN",
                    "worker_instance_id": "w_test_0001",
                    "parent_cpu_ns": 200_000,
                    "worker_pre_cgroup_cpu_ns": 100_000,
                    "cgroup_cpu_ns": 200_000,
                    "total_cpu_ns": 500_000,
                    "wall_ns": 1_000_000,
                },
                {
                    "event_type": "CLEAN_RETIRE",
                    "worker_instance_id": "w_test_0001",
                    "parent_cpu_ns": 150_000,
                    "worker_pre_cgroup_cpu_ns": 0,
                    "cgroup_cpu_ns": 50_000,
                    "total_cpu_ns": 200_000,
                    "wall_ns": 500_000,
                    "lifetime_boot_cg_ns": 200_000,
                    "lifetime_ep_sum_ns": 1_000_000,
                    "lifetime_idle_teardown_cg_ns": 50_000,
                    "lifetime_cg_total_ns": 1_250_000,
                    "lifetime_cg_conserved": True,
                },
            ],
        }
        ok2, et2, det2 = _expect_raises(lambda: rt.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_omitted_eps), (ValueError,))
        sink.record({
            "arm": arm, "commit_sha": csha, "suite": "GPT_SUPP", "category": "omitted_episodes_under_accounting",
            "check_id": "SUPP-02", "defect_tag": "GPT-SUPP-02", "passed": ok2,
            "expected_behavior": "raises ValueError (1 ns submitted vs 1,000,000 ns in lifecycle)",
            "observed_behavior": "RAISED" if ok2 else "SILENTLY_ACCEPTED", "exception_type": et2 or "", "detail": det2,
        })

        # SUPP-03: Does an incomplete ledger (omitted episodes OR unretired worker spawns=2,retires=1) get falsely
        # labeled as full-lifecycle statistics (amortization_basis=FULL_COMBINED_PLUS_LIFECYCLE...)?
        # Also test runtime_lifecycle=None (verifying R1a's fix on None vs remaining gap on partial dict!)
        res_none = rt.aggregate_rt_p01_records([r_valid], runtime_lifecycle=None)
        none_labeled_full = res_none.get("amortization_basis") == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
        try:
            res_omitted = rt.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_omitted_eps)
            omitted_labeled_full = (
                res_omitted.get("amortization_basis") == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
                or res_omitted.get("full_lifecycle_amortization_valid") is True
            )
        except ValueError:
            omitted_labeled_full = False
        lc_unret = {k: v for k, v in _make_valid_lifecycle_dict(spawns=2, retires=1, all_ok=True).items() if k != "events"}
        try:
            res_unret = rt.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_unret)
            unret_labeled_full = (
                res_unret.get("amortization_basis") == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
                or res_unret.get("full_lifecycle_amortization_valid") is True
            )
        except ValueError:
            unret_labeled_full = False

        ok3 = (not none_labeled_full) and (not omitted_labeled_full) and (not unret_labeled_full)
        det3 = f"none_labeled_full={none_labeled_full}, omitted_eps_labeled_full={omitted_labeled_full}, unretired_worker_labeled_full={unret_labeled_full}"
        sink.record({
            "arm": arm, "commit_sha": csha, "suite": "GPT_SUPP", "category": "incomplete_ledger_mislabeled_full",
            "check_id": "SUPP-03", "defect_tag": "GPT-SUPP-03", "passed": ok3,
            "expected_behavior": "incomplete ledgers must NOT be labeled full-lifecycle valid",
            "observed_behavior": "PASS" if ok3 else "FALSELY_LABELED_FULL", "exception_type": "", "detail": det3,
        })

        supp_results.setdefault(arm, {})["SUPP-01"] = {"passed": ok1, "exc": et1, "detail": det1}
        supp_results[arm]["SUPP-02"] = {"passed": ok2, "exc": et2, "detail": det2}
        supp_results[arm]["SUPP-03"] = {
            "passed": ok3,
            "none_labeled_full": none_labeled_full,
            "omitted_eps_labeled_full": omitted_labeled_full,
            "unretired_worker_labeled_full": unret_labeled_full,
            "detail": det3,
        }

        # SUPP-04: R1b 50 us remaining CPU & wall -> does _compute_poll_timeout_s still return 100 us?
        if arm == "R1b":
            t_idle = rt._compute_poll_timeout_s(
                trig_cpu_ns=4_000_000, trig_wall_ns=12_000_000,
                cpu_metric_ns=3_950_000, live_wall_ns=11_950_000,
                worker_idle_this_interval=True, single_cpu_pinned=True,
                poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008,
            )
            t_busy = rt._compute_poll_timeout_s(
                trig_cpu_ns=4_000_000, trig_wall_ns=12_000_000,
                cpu_metric_ns=3_950_000, live_wall_ns=11_950_000,
                worker_idle_this_interval=False, single_cpu_pinned=True,
                poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008,
            )
            idle_us = round(t_idle * 1e6, 3)
            busy_us = round(t_busy * 1e6, 3)
            ok4 = (idle_us <= 50.0) and (busy_us <= 50.0)
            det4 = f"rem_cpu=50us, rem_wall=50us -> idle_timeout={idle_us}us, busy_timeout={busy_us}us (fine_floor=100us)"
            sink.record({
                "arm": arm, "commit_sha": csha, "suite": "GPT_SUPP", "category": "r1b_50us_poll_floor_overshoot",
                "check_id": "SUPP-04", "defect_tag": "GPT-SUPP-04", "passed": ok4,
                "expected_behavior": "poll timeout <= 50 us when only 50 us remains",
                "observed_behavior": "PASS" if ok4 else "OVERSLEEPS_100US", "exception_type": "", "detail": det4,
            })
            supp_results[arm]["SUPP-04"] = {"passed": ok4, "idle_timeout_us": idle_us, "busy_timeout_us": busy_us, "detail": det4}

        # SUPP-05: Same-environment test_02 comparison across BASE / R1a / R1b
        t02 = _run_test02_isolated(arm, arm_roots[arm], lock_data)
        supp_results[arm]["SUPP-05_test_02"] = t02
        sink.record({
            "arm": arm, "commit_sha": csha, "suite": "GPT_SUPP", "category": "test_02_regression_isolation",
            "check_id": "SUPP-05", "defect_tag": "CWD-018/GPT-SUPP-05", "passed": t02["passed"],
            "expected_behavior": "isolate test_02 L120 child-only conflict vs new CWD-025 regression",
            "observed_behavior": "PASS" if t02["passed"] else "FAIL_AT_L120_OR_OTHER",
            "exception_type": "" if t02["passed"] else "AssertionError",
            "detail": json.dumps(t02["r_kill_4ms_diagnostic"]),
        })

    return supp_results


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="G4-A03-01 / Phase B-01: Differential Correctness & 5 GPT Supplemental Checks")
    p.add_argument("--lock-json", required=True)
    p.add_argument("--base-dir", required=True)
    p.add_argument("--r1a-dir", required=True)
    p.add_argument("--r1b-dir", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--preflight-only", action="store_true", help="Phase B-00 non-timed provenance & adapter check only")
    return p


def main() -> int:
    args = build_parser().parse_args()
    lock_data = load_phase_b_lock(Path(args.lock_json).resolve())
    arm_roots = {
        "BASE": Path(args.base_dir).resolve(),
        "R1a": Path(args.r1a_dir).resolve(),
        "R1b": Path(args.r1b_dir).resolve(),
    }
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # Strict provenance & 3-way distinctness gate
    preflight = verify_all_three_arms_distinct(arm_roots, lock_data)
    atomic_write_json(out_dir / "phase_b00_provenance_check.json", preflight)
    if args.preflight_only:
        print(
            f"[PHASE B-00 PROVENANCE] all_verified={preflight['all_three_arms_verified']} "
            f"rt_3way_distinct={preflight['rt_p01_three_way_distinct']} "
            f"base_vs_r1a_v11_distinct={preflight['base_vs_r1a_v1_1_distinct']}",
            flush=True,
        )
        return 0

    sink_37 = IncrementalCheckSink(
        jsonl_path=out_dir / "phase_b01_37checks_raw.jsonl",
        csv_path=out_dir / "phase_b01_37checks.csv",
    )
    sink_supp = IncrementalCheckSink(
        jsonl_path=out_dir / "phase_b01_gpt_supp5_raw.jsonl",
        csv_path=out_dir / "phase_b01_gpt_supp5.csv",
    )

    arm_37: Dict[str, Any] = {}
    for arm in ("BASE", "R1a", "R1b"):
        arm_37[arm] = run_frozen_37_checks_for_arm(arm, arm_roots[arm], lock_data, sink_37)
        print(
            f"[B01/37 {arm}] passed={arm_37[arm]['checks_passed']}/{arm_37[arm]['checks_total']} "
            f"failed={arm_37[arm]['failed_check_ids']}",
            flush=True,
        )

    diffs = {
        "R1a_vs_BASE": compute_differential_matrix(arm_37["BASE"], arm_37["R1a"], "R1a_vs_BASE"),
        "R1b_vs_BASE": compute_differential_matrix(arm_37["BASE"], arm_37["R1b"], "R1b_vs_BASE"),
        "R1b_vs_R1a": compute_differential_matrix(arm_37["R1a"], arm_37["R1b"], "R1b_vs_R1a"),
    }
    for k, d in diffs.items():
        print(f"[B01/DIFF {k}] counts={d['counts']} zero_regressions={d['zero_regressions']}", flush=True)

    supp_5 = run_five_gpt_supplemental_counterexamples(arm_roots, lock_data, sink_supp)
    for arm in ("BASE", "R1a", "R1b"):
        s = supp_5[arm]
        print(
            f"[B01/SUPP5 {arm}] SUPP-01={s['SUPP-01']['passed']} SUPP-02={s['SUPP-02']['passed']} "
            f"SUPP-03={s['SUPP-03']['passed']} SUPP-04={s.get('SUPP-04', {}).get('passed', 'N/A')} "
            f"SUPP-05_test02={s['SUPP-05_test_02']['passed']}",
            flush=True,
        )

    summary = {
        "task_id": "G4-A03-01-PhaseB-01",
        "timestamp_utc": _utc_now(),
        "provenance": preflight,
        "frozen_37_denominator": 37,
        "arms_37": arm_37,
        "differentials_37": diffs,
        "gpt_supplemental_5": supp_5,
    }
    atomic_write_json(out_dir / "phase_b01_correctness_summary.json", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
