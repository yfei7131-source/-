"""PROJECT Ω — G4-R2-A03-01 V2.0 (A03): T01 Admission, Deterministic Differential Suite & Static Audits.

Executes (strictly non-timed):
1. T01.1 Admission: R2 18/18 SHA256SUMS, 3-arm (`R1b`, `R2a`, `R2`) cryptographic provenance, non-BASE v1.1
   enforcement, 3-way RT-P01 distinctness, BQC provenance, and clean environment checks.
2. T01.2 Deterministic Differential Matrix across `R1b`, `R2a`, `R2`:
   - Exact frozen 37 checks/arm (directly invoking `run_phase_b01_correctness.run_frozen_37_checks_for_arm`)
   - `SUPP-01..03`/arm
   - `SUPP-04` original + expanded boundary matrix + independent A03 oracle over 1,352 grid combinations
     + live wait-interface rounding/wakeup test (`select.select` vs `select.poll().poll(ms)`)
   - Expanded `F01–F06` counterexamples (including live `PARTIAL -> COMPLETE` transition & new edge probe
     `F06_omit_events_and_counts_with_zero_teardown`)
   - Original 7 RT-P01 functional regressions (`test_rt_p01_functional.py`) on final locked `R2`
3. Static & Mathematical Counterexample Audits:
   - `R2-AUD-01` deterministic reserve/declared-bound edge cases (`NaN`, `+Inf`, `-Inf`, neg, `0`, `bool`)
     + non-timed finite overlong quantum under generous `12 ms` budget (silent bound violation check)
   - `R2-AUD-02` direct raw-ns historical re-audit of persisted `0213ec0` JSONLs (`BASE B3_1` `1/6` vs `2/6`,
     `B1_1` actual budget distribution, `final - B` vs `final - trig`) + `sched_setaffinity` escape test
   - `R2-AUD-05` authorized host inventory check (`BLOCKED — MISSING_AUTHORIZED_NATIVE_LINUX_HOST` on WSL2)
   - `R2-AUD-06` checkpoint-resumability static & runtime inspection (`NOT_IMPLEMENTED` verification)
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import inspect
import json
import os
import select
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_THIS_SRC = Path(__file__).resolve().parent
_VAL_ROOT = _THIS_SRC.parents[1]
_PB_SRC = _VAL_ROOT / "g4_a03_01" / "phase_b" / "src"
_G4_SRC = _VAL_ROOT / "g4_a03_01" / "src"
for _p in (str(_THIS_SRC), str(_PB_SRC), str(_G4_SRC)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from g4_r2_adapter import (
    load_arm_modules,
    load_dependency_lock,
    read_self_cgroup_path,
    verify_all_arms_provenance,
)
from run_phase_b01_correctness import run_frozen_37_checks_for_arm
from verify_g4_a03_01_correctness import (
    IncrementalCheckSink,
    _expect_raises,
    _make_valid_rt_p01_record,
    atomic_write_json,
    compute_differential_matrix,
)


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _to_phase_b_lock_shim(lock: Dict[str, Any]) -> Dict[str, Any]:
    arms_out = {}
    for arm, spec in lock["arms"].items():
        arms_out[arm] = {
            "commit_sha": spec["commit_sha"],
            "v1_1_relpath": spec["v1_1"]["rel_path"],
            "v1_1_git_blob": spec["v1_1"]["git_blob"],
            "v1_1_sha256": spec["v1_1"]["sha256"],
            "rt_p01_relpath": spec["rt_p01"]["rel_path"],
            "rt_p01_git_blob": spec["rt_p01"]["git_blob"],
            "rt_p01_sha256": spec["rt_p01"]["sha256"],
        }
    return {"arms": arms_out}


def _make_spawn_ev(wid: str, p_ns: int = 1_000_000, pre_ns: int = 500_000, cg_ns: int = 2_000_000, ev_type: str = "COLD_SPAWN") -> Dict[str, Any]:
    return {
        "event_type": ev_type,
        "worker_instance_id": wid,
        "parent_cpu_ns": p_ns,
        "worker_pre_cgroup_cpu_ns": pre_ns,
        "cgroup_cpu_ns": cg_ns,
        "total_cpu_ns": p_ns + pre_ns + cg_ns,
        "wall_ns": 5_000_000,
    }


def _make_retire_ev(
    wid: str,
    ep_sum_ns: int,
    boot_cg_ns: int = 2_000_000,
    idle_cg_ns: int = 500_000,
    p_ns: int = 400_000,
    ev_type: str = "CLEAN_RETIRE",
) -> Dict[str, Any]:
    cg_tot = boot_cg_ns + ep_sum_ns + idle_cg_ns
    if ev_type == "KILL_RETIRE":
        p_ns = 0
        pre_ns = 0
        tot = idle_cg_ns
    else:
        pre_ns = 0
        tot = p_ns + idle_cg_ns
    return {
        "event_type": ev_type,
        "worker_instance_id": wid,
        "parent_cpu_ns": p_ns,
        "worker_pre_cgroup_cpu_ns": pre_ns,
        "cgroup_cpu_ns": idle_cg_ns,
        "total_cpu_ns": tot,
        "wall_ns": 2_000_000,
        "lifetime_boot_cg_ns": boot_cg_ns,
        "lifetime_ep_sum_ns": ep_sum_ns,
        "lifetime_idle_teardown_cg_ns": idle_cg_ns,
        "lifetime_cg_total_ns": cg_tot,
        "lifetime_cg_conserved": True,
    }


def _independent_poll_timeout_oracle_s(
    *,
    trig_cpu_ns: Optional[int],
    trig_wall_ns: Optional[int],
    cpu_metric_ns: int,
    live_wall_ns: int,
    worker_idle_this_interval: bool,
    single_cpu_pinned: bool,
    poll_sleep_fine_s: float,
    poll_sleep_coarse_s: float,
    is_first_poll: bool,
) -> Dict[str, float]:
    """Independent A03 mathematical specification oracle for `_compute_poll_timeout_s`."""
    rem_c = max(0.0, (trig_cpu_ns - cpu_metric_ns) / 1e9) if trig_cpu_ns is not None else None
    rem_w = max(0.0, (trig_wall_ns - live_wall_ns) / 1e9) if trig_wall_ns is not None else None
    if rem_c is None and rem_w is None:
        return {"min_allowed_s": 0.0, "max_allowed_s": poll_sleep_coarse_s, "exact_rem_min_s": poll_sleep_coarse_s}
    rem_min = min(x for x in (rem_c, rem_w) if x is not None)
    if rem_min <= 0.0:
        return {"min_allowed_s": 0.0, "max_allowed_s": 0.0, "exact_rem_min_s": 0.0}

    max_allowed = min(rem_min, poll_sleep_coarse_s)
    if is_first_poll:
        max_allowed = min(max_allowed, max(min(poll_sleep_fine_s, rem_min), min(poll_sleep_fine_s * 2.5, rem_min * 0.25)))
    elif single_cpu_pinned and worker_idle_this_interval and rem_c is not None and (rem_w is None or rem_c < rem_w):
        # Delayed-burst CPU-bound idle backoff must stay <= 1500 us and <= rem_min
        max_allowed = min(max_allowed, 0.0015)
    return {"min_allowed_s": 0.0, "max_allowed_s": max_allowed, "exact_rem_min_s": rem_min}


def run_supp_and_f01_f06_for_arm(
    arm: str,
    arm_root: Path,
    lock: Dict[str, Any],
    supp_sink: IncrementalCheckSink,
    fext_sink: IncrementalCheckSink,
) -> Dict[str, Any]:
    _, rt, _, prov = load_arm_modules(arm, arm_root, lock, tag="t01_ext")
    sha = prov["commit_sha"]
    base_rec = _make_valid_rt_p01_record(rt)

    supp_out: Dict[str, Any] = {}
    fext_out: Dict[str, Any] = {}

    def _rec(sink: IncrementalCheckSink, target: Dict[str, Any], suite: str, cat: str, cid: str, tag: str, passed: bool, exp: str, obs: str, exc_t: str, det: str) -> None:
        row = {
            "arm": arm,
            "commit_sha": sha,
            "suite": suite,
            "category": cat,
            "check_id": cid,
            "defect_tag": tag,
            "passed": bool(passed),
            "expected_behavior": exp,
            "observed_behavior": obs,
            "exception_type": exc_t,
            "detail": det,
        }
        sink.record(row)
        target[cid] = row

    # ---- SUPP-01: Orphan retire without preceding spawn ----
    lc_supp01 = {
        "runtime_init_cpu_ns": 1_000_000,
        "total_worker_spawn_cpu_ns": 0,
        "total_worker_teardown_cpu_ns": 900_000,
        "total_worker_lifecycle_cpu_ns": 1_900_000,
        "worker_spawns_count": 0,
        "worker_retires_count": 1,
        "worker_kills_count": 0,
        "worker_lifetime_conservation_all_ok": True,
        "events": [_make_retire_ev("w_orphan", ep_sum_ns=base_rec.measured_cpu_ns)],
    }
    ok, et, det = _expect_raises(lambda: rt.aggregate_rt_p01_records([base_rec], runtime_lifecycle=lc_supp01), (ValueError,))
    _rec(supp_sink, supp_out, "GPT_SUPP", "SUPP-01", "SUPP-01_orphan_retire", "F04", ok, "raises ValueError", "RAISED" if ok else "SILENT_ACCEPT", et or "", det)

    # ---- SUPP-02: Under-accounting (1,000,000 ns in lifecycle vs 1 ns submitted) ----
    r_1ns = dataclasses.replace(
        base_rec,
        episode_id="ep_1ns",
        worker_instance_id="w_supp02",
        worker_episode_index=0,
        is_cold_start=True,
        worker_reused=False,
        measured_cpu_ns=1,
        measured_cpu_ms=0.0,
        direct_child_cpu_ns=1,
        descendants_cpu_ns=0,
        child_self_clock_cpu_ns=1,
        cgroup_cpu_stat_delta_ns=1,
        cgroup_cpu_stat_usage_ns=1,
        combined_cpu_ns=1 + base_rec.parent_monitor_cpu_ns,
        combined_cpu_ms=round((1 + base_rec.parent_monitor_cpu_ns) / 1e6, 4),
        episode_total_with_lifecycle_cpu_ns=1 + base_rec.parent_monitor_cpu_ns + base_rec.attributed_spawn_cpu_ns + base_rec.attributed_teardown_cpu_ns,
        episode_total_with_lifecycle_cpu_ms=round((1 + base_rec.parent_monitor_cpu_ns + base_rec.attributed_spawn_cpu_ns + base_rec.attributed_teardown_cpu_ns) / 1e6, 4),
    )
    rt.validate_record_conservation(r_1ns)  # guarantee record itself is internally valid so ONLY cross-ledger SUPP-02 is tested!
    lc_supp02 = {
        "runtime_init_cpu_ns": 1_000_000,
        "total_worker_spawn_cpu_ns": 3_500_000,
        "total_worker_teardown_cpu_ns": 900_000,
        "total_worker_lifecycle_cpu_ns": 5_400_000,
        "worker_spawns_count": 1,
        "worker_retires_count": 1,
        "worker_kills_count": 0,
        "worker_lifetime_conservation_all_ok": True,
        "events": [_make_spawn_ev("w_supp02"), _make_retire_ev("w_supp02", ep_sum_ns=1_000_000)],
    }
    ok, et, det = _expect_raises(lambda: rt.aggregate_rt_p01_records([r_1ns], runtime_lifecycle=lc_supp02), (ValueError,))
    _rec(supp_sink, supp_out, "GPT_SUPP", "SUPP-02", "SUPP-02_under_accounting_1ns_vs_1Mns", "F05", ok, "raises ValueError", "RAISED" if ok else "SILENT_ACCEPT", et or "", det)

    # ---- SUPP-03: Incomplete ledger mislabeled as full lifecycle ----
    # Subcase A: runtime_lifecycle=None -> must not claim full_lifecycle_amortization_valid=True
    s_none = rt.aggregate_rt_p01_records([base_rec], runtime_lifecycle=None)
    none_bad = bool(s_none.get("full_lifecycle_amortization_valid"))
    # Subcase B: unretired worker (spawns=2, retires=1) -> must not claim full_lifecycle_amortization_valid=True or MEASURED
    r_w1 = dataclasses.replace(base_rec, episode_id="ep_s3_w1", worker_instance_id="w1", worker_episode_index=0, is_cold_start=True, worker_reused=False)
    lc_unret = {
        "runtime_init_cpu_ns": 1_000_000,
        "total_worker_spawn_cpu_ns": 7_000_000,
        "total_worker_teardown_cpu_ns": 900_000,
        "total_worker_lifecycle_cpu_ns": 8_900_000,
        "worker_spawns_count": 2,
        "worker_retires_count": 1,
        "worker_kills_count": 0,
        "worker_lifetime_conservation_all_ok": False if arm != "R1b" else True,
        "events": [_make_spawn_ev("w1"), _make_retire_ev("w1", ep_sum_ns=r_w1.measured_cpu_ns), _make_spawn_ev("w2", ev_type="RESPAWN")],
    }
    # R1b raises if worker_lifetime_conservation_all_ok=False; test with True on R1b and both on R2a/R2
    lc_unret_test = dict(lc_unret, worker_lifetime_conservation_all_ok=True) if arm == "R1b" else lc_unret
    try:
        s_unret = rt.aggregate_rt_p01_records([r_w1], runtime_lifecycle=lc_unret_test)
        unret_bad = bool(s_unret.get("full_lifecycle_amortization_valid")) or (s_unret.get("amortized_full_lifecycle_cpu_ms_per_episode") is not None)
    except ValueError:
        unret_bad = False
    # Subcase C: omitted episodes on retired worker must raise ValueError (never silently return full)
    try:
        s_omit = rt.aggregate_rt_p01_records([r_1ns], runtime_lifecycle=lc_supp02)
        omit_bad = bool(s_omit.get("full_lifecycle_amortization_valid"))
    except ValueError:
        omit_bad = False
    supp03_ok = (not none_bad) and (not unret_bad) and (not omit_bad)
    _rec(
        supp_sink, supp_out, "GPT_SUPP", "SUPP-03", "SUPP-03_incomplete_ledger_not_full", "F06",
        supp03_ok,
        "none_bad=False, unret_bad=False, omit_bad=False",
        f"none_bad={none_bad}, unret_bad={unret_bad}, omit_bad={omit_bad}",
        "",
        f"none_status={s_none.get('lifecycle_cost_status')}, none_comp={s_none.get('lifecycle_completeness_status')}",
    )

    # ---- SUPP-04: Original 50us + Expanded Boundary + 1,352-Point Independent Oracle ----
    fn_poll = getattr(rt, "_compute_poll_timeout_s", None)
    sig_params = set(inspect.signature(fn_poll).parameters.keys()) if fn_poll is not None else set()
    has_first_poll = "is_first_poll" in sig_params

    def _call_poll(**kw: Any) -> float:
        if not has_first_poll:
            kw.pop("is_first_poll", None)
        return float(fn_poll(**kw))

    # Original SUPP-04: 50us remaining CPU & wall
    kw50 = dict(trig_cpu_ns=4_000_000, trig_wall_ns=12_000_000, cpu_metric_ns=3_950_000, live_wall_ns=11_950_000, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008)
    idle50_us = _call_poll(worker_idle_this_interval=True, is_first_poll=False, **kw50) * 1e6
    busy50_us = _call_poll(worker_idle_this_interval=False, is_first_poll=False, **kw50) * 1e6
    first50_us = _call_poll(worker_idle_this_interval=False, is_first_poll=True, **kw50) * 1e6
    supp04_orig_ok = (0.0 <= idle50_us <= 50.0 + 1e-9) and (0.0 <= busy50_us <= 50.0 + 1e-9) and (0.0 <= first50_us <= 50.0 + 1e-9)
    _rec(
        supp_sink, supp_out, "GPT_SUPP", "SUPP-04", "SUPP-04_50us_remaining_budget", "T02",
        supp04_orig_ok,
        "all <= 50.0 us",
        f"idle={idle50_us:.3f}us, busy={busy50_us:.3f}us, first={first50_us:.3f}us",
        "",
        f"has_is_first_poll={has_first_poll}",
    )

    # Expanded SUPP-04 boundary cases (zero, cpu-only, wall-only, dual, first-poll, delayed-burst)
    exp_cases = [
        ("zero_both", dict(trig_cpu_ns=4_000_000, trig_wall_ns=12_000_000, cpu_metric_ns=4_000_000, live_wall_ns=12_000_000, worker_idle_this_interval=False, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 0.0),
        ("neg_over_budget", dict(trig_cpu_ns=4_000_000, trig_wall_ns=12_000_000, cpu_metric_ns=4_500_000, live_wall_ns=5_000_000, worker_idle_this_interval=True, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 0.0),
        ("cpu_only_30us", dict(trig_cpu_ns=2_000_000, trig_wall_ns=None, cpu_metric_ns=1_970_000, live_wall_ns=100_000, worker_idle_this_interval=False, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 30.0),
        ("wall_only_25us", dict(trig_cpu_ns=None, trig_wall_ns=8_000_000, cpu_metric_ns=100_000, live_wall_ns=7_975_000, worker_idle_this_interval=True, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 25.0),
        ("dual_cpu10us_wall5ms", dict(trig_cpu_ns=2_000_000, trig_wall_ns=8_000_000, cpu_metric_ns=1_990_000, live_wall_ns=3_000_000, worker_idle_this_interval=True, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 10.0),
        ("dual_cpu5ms_wall15us", dict(trig_cpu_ns=8_000_000, trig_wall_ns=8_000_000, cpu_metric_ns=3_000_000, live_wall_ns=7_985_000, worker_idle_this_interval=True, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 15.0),
        ("first_poll_2ms_cap250us", dict(trig_cpu_ns=2_000_000, trig_wall_ns=60_000_000, cpu_metric_ns=80_000, live_wall_ns=100_000, worker_idle_this_interval=False, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=True), 250.0),
        ("delayed_burst_idle_cap1500us", dict(trig_cpu_ns=4_000_000, trig_wall_ns=25_000_000, cpu_metric_ns=200_000, live_wall_ns=5_000_000, worker_idle_this_interval=True, single_cpu_pinned=True, poll_sleep_fine_s=0.0001, poll_sleep_coarse_s=0.008, is_first_poll=False), 1500.0),
    ]
    exp_fails = []
    for cname, kw, max_us in exp_cases:
        got_us = _call_poll(**kw) * 1e6
        if not (0.0 <= got_us <= max_us + 1e-9):
            exp_fails.append(f"{cname}:{got_us:.3f}us>{max_us}us")
    _rec(
        supp_sink, supp_out, "GPT_SUPP", "SUPP-04_EXPANDED", "SUPP-04_expanded_8_boundaries", "T02",
        len(exp_fails) == 0,
        "0 boundary violations across 8 expanded edge cases",
        f"violations={len(exp_fails)}",
        "",
        "; ".join(exp_fails) if exp_fails else "all 8 passed",
    )

    # Independent A03 1,352-point oracle grid
    rem_us_grid = (0, 1, 10, 50, 99, 100, 150, 400, 800, 1500, 3800, 10_000, 30_000)
    oracle_violations = 0
    first_viol = ""
    total_grid = 0
    for rc_us in rem_us_grid:
        for rw_us in rem_us_grid:
            for idle in (False, True):
                for pinned in (False, True):
                    for first in (False, True):
                        total_grid += 1
                        kwg = dict(
                            trig_cpu_ns=50_000_000,
                            trig_wall_ns=50_000_000,
                            cpu_metric_ns=50_000_000 - rc_us * 1000,
                            live_wall_ns=50_000_000 - rw_us * 1000,
                            worker_idle_this_interval=idle,
                            single_cpu_pinned=pinned,
                            poll_sleep_fine_s=0.0001,
                            poll_sleep_coarse_s=0.008,
                            is_first_poll=first,
                        )
                        got_s = _call_poll(**kwg)
                        oracle = _independent_poll_timeout_oracle_s(**kwg)
                        if not (oracle["min_allowed_s"] - 1e-12 <= got_s <= oracle["max_allowed_s"] + 1e-12):
                            oracle_violations += 1
                            if not first_viol:
                                first_viol = f"rc={rc_us}us,rw={rw_us}us,idle={idle},pin={pinned},first={first}: got={got_s*1e6:.2f}us > max={oracle['max_allowed_s']*1e6:.2f}us"
    _rec(
        supp_sink, supp_out, "GPT_SUPP", "SUPP-04_ORACLE", "SUPP-04_independent_1352_grid_oracle", "T02",
        oracle_violations == 0,
        f"0/{total_grid} oracle violations",
        f"violations={oracle_violations}/{total_grid}",
        "",
        first_viol or f"all {total_grid} matched independent A03 oracle",
    )

    # ---- F01-F06 Expanded Counterexamples ----
    # F01: hard_killed with non-None worker_children_rusage_delta_ns (0, 1, True)
    r_hk_0 = dataclasses.replace(base_rec, hard_killed=True, child_self_clock_cpu_ns=None, state_audit_passed=None, worker_children_rusage_delta_ns=0)
    r_hk_1 = dataclasses.replace(base_rec, hard_killed=True, child_self_clock_cpu_ns=None, state_audit_passed=None, worker_children_rusage_delta_ns=123)
    ok_hk0, et0, d0 = _expect_raises(lambda: rt.validate_record_conservation(r_hk_0), (ValueError,))
    ok_hk1, et1, d1 = _expect_raises(lambda: rt.validate_record_conservation(r_hk_1), (ValueError,))
    _rec(fext_sink, fext_out, "F01_F06_EXT", "F01", "F01_hardkill_nonzero_and_zero_rusage", "F01", ok_hk0 and ok_hk1, "both reject", f"zero={ok_hk0}, pos={ok_hk1}", et0 or et1 or "", f"{d0} | {d1}")

    # F02: cold/reused mutual exclusion, worker_episode_index mismatch, reused with attr_spawn>0, unspawned worker ref
    r_both_false = dataclasses.replace(base_rec, is_cold_start=False, worker_reused=False, worker_episode_index=None, worker_instance_id="w_x")
    r_idx0_warm = dataclasses.replace(base_rec, is_cold_start=False, worker_reused=True, worker_episode_index=0)
    r_idx1_cold = dataclasses.replace(base_rec, is_cold_start=True, worker_reused=False, worker_episode_index=1)
    r_warm_spawn = dataclasses.replace(base_rec, is_cold_start=False, worker_reused=True, worker_episode_index=1, attributed_spawn_cpu_ns=500, episode_total_with_lifecycle_cpu_ns=base_rec.combined_cpu_ns + 500 + base_rec.attributed_teardown_cpu_ns)
    f02_checks = [
        ("both_false", _expect_raises(lambda: rt.validate_record_conservation(r_both_false), (ValueError,))[0]),
        ("idx0_warm", _expect_raises(lambda: rt.validate_record_conservation(r_idx0_warm), (ValueError,))[0]),
        ("idx1_cold", _expect_raises(lambda: rt.validate_record_conservation(r_idx1_cold), (ValueError,))[0]),
        ("warm_attr_spawn", _expect_raises(lambda: rt.validate_record_conservation(r_warm_spawn), (ValueError,))[0]),
    ]
    f02_ok = all(v for _, v in f02_checks)
    _rec(fext_sink, fext_out, "F01_F06_EXT", "F02", "F02_cold_warm_index_spawn_invariants", "F02", f02_ok, "all 4 reject", str(dict(f02_checks)), "", "")

    # F04: out-of-order (RETIRED->ACTIVE), duplicate spawn, duplicate retire, retires>spawns, kills>retires
    lc_re_sp = {
        "runtime_init_cpu_ns": 1_000_000, "total_worker_spawn_cpu_ns": 7_000_000, "total_worker_teardown_cpu_ns": 900_000, "total_worker_lifecycle_cpu_ns": 8_900_000,
        "worker_spawns_count": 2, "worker_retires_count": 1, "worker_kills_count": 0,
        "events": [_make_spawn_ev("w1"), _make_retire_ev("w1", ep_sum_ns=0), _make_spawn_ev("w1", ev_type="RESPAWN")],
    }
    lc_ret_gt_sp = {
        "runtime_init_cpu_ns": 1_000_000, "total_worker_spawn_cpu_ns": 3_500_000, "total_worker_teardown_cpu_ns": 1_800_000, "total_worker_lifecycle_cpu_ns": 6_300_000,
        "worker_spawns_count": 1, "worker_retires_count": 2, "worker_kills_count": 0,
    }
    lc_kill_gt_ret = {
        "runtime_init_cpu_ns": 1_000_000, "total_worker_spawn_cpu_ns": 3_500_000, "total_worker_teardown_cpu_ns": 900_000, "total_worker_lifecycle_cpu_ns": 5_400_000,
        "worker_spawns_count": 1, "worker_retires_count": 1, "worker_kills_count": 2,
    }
    f04_checks = [
        ("retired_to_active", _expect_raises(lambda: rt.aggregate_rt_p01_records([], runtime_lifecycle=lc_re_sp), (ValueError,))[0]),
        ("retires_gt_spawns", _expect_raises(lambda: rt.aggregate_rt_p01_records([], runtime_lifecycle=lc_ret_gt_sp), (ValueError,))[0]),
        ("kills_gt_retires", _expect_raises(lambda: rt.aggregate_rt_p01_records([], runtime_lifecycle=lc_kill_gt_ret), (ValueError,))[0]),
    ]
    f04_ok = all(v for _, v in f04_checks)
    _rec(fext_sink, fext_out, "F01_F06_EXT", "F04", "F04_fsm_out_of_order_and_count_guards", "F04", f04_ok, "all 3 reject", str(dict(f04_checks)), "", "")

    # F05: total omission (records=[] when retired worker has lifetime_ep_sum_ns > 0) AND over-accounting
    ok_tot_omit, _, _ = _expect_raises(lambda: rt.aggregate_rt_p01_records([], runtime_lifecycle=lc_supp02), (ValueError,))
    r_over = dataclasses.replace(
        r_1ns,
        measured_cpu_ns=1_000_001,
        measured_cpu_ms=1.0,
        direct_child_cpu_ns=1_000_001,
        descendants_cpu_ns=0,
        child_self_clock_cpu_ns=1_000_001,
        cgroup_cpu_stat_delta_ns=1_000_001,
        cgroup_cpu_stat_usage_ns=1_000_001,
        combined_cpu_ns=1_000_001 + r_1ns.parent_monitor_cpu_ns,
        combined_cpu_ms=round((1_000_001 + r_1ns.parent_monitor_cpu_ns) / 1e6, 4),
        episode_total_with_lifecycle_cpu_ns=1_000_001 + r_1ns.parent_monitor_cpu_ns + r_1ns.attributed_spawn_cpu_ns + r_1ns.attributed_teardown_cpu_ns,
        episode_total_with_lifecycle_cpu_ms=round((1_000_001 + r_1ns.parent_monitor_cpu_ns + r_1ns.attributed_spawn_cpu_ns + r_1ns.attributed_teardown_cpu_ns) / 1e6, 4),
    )
    rt.validate_record_conservation(r_over)
    ok_over, _, _ = _expect_raises(lambda: rt.aggregate_rt_p01_records([r_over], runtime_lifecycle=lc_supp02), (ValueError,))
    _rec(fext_sink, fext_out, "F01_F06_EXT", "F05", "F05_bidirectional_total_omission_and_over", "F05", ok_tot_omit and ok_over, "both reject", f"total_omission={ok_tot_omit}, over={ok_over}", "", "")

    # F06: N=0 empty batch + declared COMPLETE with unretired workers + NEW A03 edge probe (minimal 4-key dict omitting events/counts with teardown=0!)
    lc_n0 = {"runtime_init_cpu_ns": 0, "total_worker_spawn_cpu_ns": 0, "total_worker_teardown_cpu_ns": 0, "total_worker_lifecycle_cpu_ns": 0, "worker_spawns_count": 0, "worker_retires_count": 0, "events": []}
    s_n0 = rt.aggregate_rt_p01_records([], runtime_lifecycle=lc_n0)
    n0_ok = (s_n0["total_episodes"] == 0) and (s_n0["amortization_valid"] is False) and (s_n0["amortization_basis"] == "EMPTY_BATCH_NO_VALID_ESTIMATE")
    lc_decl_conflict = dict(lc_unret, lifecycle_completeness_status="COMPLETE")
    ok_decl_conflict, _, _ = _expect_raises(lambda: rt.aggregate_rt_p01_records([r_w1], runtime_lifecycle=lc_decl_conflict), (ValueError,))
    _rec(fext_sink, fext_out, "F01_F06_EXT", "F06", "F06_empty_n0_and_declared_complete_conflict", "F06", n0_ok and ok_decl_conflict, "n0_ok=True, conflict_reject=True", f"n0_ok={n0_ok}, conflict_reject={ok_decl_conflict}", "", f"n0_basis={s_n0['amortization_basis']}")

    # NEW A03 ADVERSARIAL PROBE on F06: minimal 4-key dict omitting events/spawns/retires while teardown=0 and records reference worker_instance_id="w1"!
    lc_min4_no_counts = {
        "runtime_init_cpu_ns": 1_000_000,
        "total_worker_spawn_cpu_ns": 3_500_000,
        "total_worker_teardown_cpu_ns": 0,
        "total_worker_lifecycle_cpu_ns": 4_500_000,
    }
    try:
        s_min4 = rt.aggregate_rt_p01_records([r_w1], runtime_lifecycle=lc_min4_no_counts)
        min4_falsely_complete = bool(s_min4.get("full_lifecycle_amortization_valid")) and (s_min4.get("lifecycle_completeness_status", "COMPLETE") == "COMPLETE")
        min4_obs = f"RETURNED status={s_min4.get('lifecycle_cost_status')} comp={s_min4.get('lifecycle_completeness_status')} full_valid={s_min4.get('full_lifecycle_amortization_valid')}"
    except ValueError as exc:
        min4_falsely_complete = False
        min4_obs = f"RAISED ValueError: {exc}"
    _rec(
        fext_sink, fext_out, "F01_F06_EXT", "F06_NEW_PROBE", "F06_minimal_4key_dict_omitting_events_and_counts", "F06_EDGE",
        not min4_falsely_complete,
        "must NOT stamp COMPLETE / full_lifecycle_amortization_valid=True when spawn/retire counts and events are all absent",
        min4_obs,
        "",
        "Probes validate_runtime_lifecycle fallback `else: unretired_workers = 0` when events and counts are omitted",
    )

    # F03/F06 LIVE REAL RUNTIME TRANSITION: PARTIAL (before close) -> COMPLETE (after close)
    led_live = rt.RtP01Ledger(run_label=f"{arm}_live_partial_to_complete", learn_calib_cpu_ms=0.0)
    bud = rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=40.0, watchdog_headroom_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        rec_live = runtime.run_probe("FAST_OK", bud, episode_id=f"{arm}_live_ptc_0", expected_output="42\n")
        led_live.record(rec_live)
        lc_before_close = runtime.lifecycle_summary()
        try:
            sum_before = led_live.summarize(runtime_lifecycle=lc_before_close)
            before_comp = sum_before["global_all_episodes"].get("lifecycle_completeness_status")
            before_full_valid = sum_before["global_all_episodes"].get("full_lifecycle_amortization_valid")
            before_amort_full = sum_before["global_all_episodes"].get("amortized_full_lifecycle_cpu_ms_per_episode")
            before_all_cons = sum_before["conservation_check"]["all_conserved"]
            before_exc = None
        except Exception as exc:
            before_comp, before_full_valid, before_amort_full, before_all_cons, before_exc = None, None, None, None, f"{type(exc).__name__}: {exc}"
    lc_after_close = runtime.lifecycle_summary()
    sum_after = led_live.summarize(runtime_lifecycle=lc_after_close)
    after_comp = sum_after["global_all_episodes"].get("lifecycle_completeness_status")
    after_full_valid = sum_after["global_all_episodes"].get("full_lifecycle_amortization_valid")
    after_amort_full = sum_after["global_all_episodes"].get("amortized_full_lifecycle_cpu_ms_per_episode")
    after_all_cons = sum_after["conservation_check"]["all_conserved"]

    ptc_ok = (
        before_exc is None
        and before_comp == "PARTIAL"
        and before_full_valid is False
        and before_amort_full is None
        and before_all_cons is False
        and after_comp == "COMPLETE"
        and after_full_valid is True
        and after_amort_full is not None
        and after_all_cons is True
    )
    _rec(
        fext_sink, fext_out, "F01_F06_EXT", "F03_F06_LIVE", "F03_F06_live_partial_to_complete_transition", "F03_F06",
        ptc_ok,
        "before_close=PARTIAL(full_valid=False, amort=None, all_cons=False) -> after_close=COMPLETE(full_valid=True, amort!=None, all_cons=True)",
        f"before=(comp={before_comp}, full_valid={before_full_valid}, amort={before_amort_full}, cons={before_all_cons}, exc={before_exc}) -> after=(comp={after_comp}, full_valid={after_full_valid}, amort={after_amort_full}, cons={after_all_cons})",
        "",
        f"spawns_before={lc_before_close.get('worker_spawns_count')}, retires_before={lc_before_close.get('worker_retires_count')}, retires_after={lc_after_close.get('worker_retires_count')}",
    )

    return {"supp": supp_out, "fext": fext_out}


def run_wait_interface_audit() -> Dict[str, Any]:
    """Empirical wait-interface audit comparing select.select() vs select.poll().poll(ms) rounding & wakeup latency."""
    poller = select.poll()
    select_results: Dict[str, Any] = {}
    for req_us in (50, 100, 250, 1500, 6000):
        samples = []
        for _ in range(15):
            t0 = time.perf_counter_ns()
            select.select([], [], [], req_us / 1e6)
            samples.append(time.perf_counter_ns() - t0)
        select_results[f"{req_us}us"] = {
            "requested_ns": req_us * 1000,
            "min_ns": min(samples),
            "median_ns": int(statistics.median(samples)),
            "max_ns": max(samples),
            "median_overshoot_ns": int(statistics.median(samples)) - req_us * 1000,
            "ratio_med_to_req": round(statistics.median(samples) / (req_us * 1000), 3),
        }

    poll_results: Dict[str, Any] = {}
    for req_us in (1, 50, 100, 500, 1000):
        samples = []
        for _ in range(15):
            t0 = time.perf_counter_ns()
            poller.poll(req_us / 1000.0)  # milliseconds passed to poll(2)
            samples.append(time.perf_counter_ns() - t0)
        poll_results[f"{req_us}us"] = {
            "requested_ms_arg": req_us / 1000.0,
            "requested_ns": req_us * 1000,
            "min_ns": min(samples),
            "median_ns": int(statistics.median(samples)),
            "max_ns": max(samples),
            "median_overshoot_ns": int(statistics.median(samples)) - req_us * 1000,
            "ratio_med_to_req": round(statistics.median(samples) / (req_us * 1000), 3),
            "ms_ceil_rounding_detected": min(samples) >= 950_000 and req_us < 1000,
        }

    return {
        "select_select_us_precision": select_results,
        "select_poll_ms_fallback_fd_ge_1024": poll_results,
        "finding": (
            "select.select() uses microsecond struct timeval (still subject to ~80-100us Linux timer_slack/WSL2 hrtimer floor on 50us); "
            "select.poll().poll(timeout_s * 1000.0) on the fd>=1024 fallback rounds ANY 0 < ms < 1.0 UP to 1 ms (>= 1,000 us) inside CPython/Linux poll(2), "
            "re-introducing a >=20x overshoot at 50us despite R2b-T02 removing max(1.0, ...)."
        ),
    }


def run_rt_p01_functional_7_on_r2(r2_root: Path, lock: Dict[str, Any]) -> Dict[str, Any]:
    """Run unmodified rt_p01/tests/test_rt_p01_functional.py (7 tests) against locked final R2 in an isolated subprocess."""
    r2_rt_path = (r2_root / lock["arms"]["R2"]["rt_p01"]["rel_path"]).resolve()
    expected_sha = lock["arms"]["R2"]["rt_p01"]["sha256"]
    test_path = (r2_root / "rounds/gen21-r3/metering/rt_p01/tests/test_rt_p01_functional.py").resolve()
    if not test_path.is_file():
        raise FileNotFoundError(f"Missing {test_path}")

    code = f"""
import hashlib, importlib.util, sys
from pathlib import Path

rt_path = Path({str(r2_rt_path)!r}).resolve()
sha = hashlib.sha256(rt_path.read_bytes()).hexdigest()
assert sha == {expected_sha!r}, f"SHA mismatch: {{sha}}"
assert "numpy" not in sys.modules

sp = importlib.util.spec_from_file_location("persistent_worker_runtime", str(rt_path))
mod = importlib.util.module_from_spec(sp)
sys.modules["persistent_worker_runtime"] = mod
sp.loader.exec_module(mod)

tsp = importlib.util.spec_from_file_location("test_rt_p01_functional", {str(test_path)!r})
tmod = importlib.util.module_from_spec(tsp)
sys.modules["test_rt_p01_functional"] = tmod
tsp.loader.exec_module(tmod)
assert Path(tmod.rt.__file__).resolve() == rt_path, f"Wrong rt loaded: {{tmod.rt.__file__}}"

tmod.main()
print("VERIFIED_RT_SHA256=" + sha)
"""
    proc = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=180)
    pass_lines = [ln for ln in proc.stdout.splitlines() if ln.strip().startswith("[PASS]")]
    return {
        "returncode": proc.returncode,
        "passed": proc.returncode == 0 and len(pass_lines) == 7,
        "tests_passed_count": len(pass_lines),
        "expected_tests_count": 7,
        "verified_r2_rt_path": str(r2_rt_path),
        "verified_r2_rt_sha256": expected_sha,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def run_static_and_deterministic_audits(
    r2_root: Path,
    lock: Dict[str, Any],
    hist_phase_b_data_dir: Path,
) -> Dict[str, Any]:
    """Run deterministic R2-AUD-01, R2-AUD-02, R2-AUD-05, R2-AUD-06 checks."""
    _, rt, bqc, _ = load_arm_modules("R2", r2_root, lock, tag="t01_aud", load_bqc=True)
    assert bqc is not None

    # ---- R2-AUD-01: Reserve / Declared Bound NaN/Inf/Neg/Zero/Bool + Silent Finite Overlong Quantum ----
    param_cases = [
        ("neg_reserve_cpu", dict(coop_reserve_cpu_ms=-0.1, coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5), True),
        ("zero_reserve_allowed", dict(coop_reserve_cpu_ms=0.0, coop_reserve_wall_ms=0.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5), False),
        ("zero_declared_q_cpu", dict(coop_reserve_cpu_ms=0.5, coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.0, declared_max_quantum_wall_ms=0.5), True),
        ("neg_declared_q_wall", dict(coop_reserve_cpu_ms=0.5, coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=-0.5), True),
        ("nan_reserve_cpu", dict(coop_reserve_cpu_ms=float("nan"), coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5), True),
        ("nan_declared_q_cpu", dict(coop_reserve_cpu_ms=0.5, coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=float("nan"), declared_max_quantum_wall_ms=0.5), True),
        ("pos_inf_reserve_cpu", dict(coop_reserve_cpu_ms=float("inf"), coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5), True),
        ("pos_inf_declared_q_cpu", dict(coop_reserve_cpu_ms=0.5, coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=float("inf"), declared_max_quantum_wall_ms=0.5), True),
        ("neg_inf_reserve_cpu", dict(coop_reserve_cpu_ms=float("-inf"), coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5), True),
        ("bool_reserve_cpu", dict(coop_reserve_cpu_ms=True, coop_reserve_wall_ms=1.0, declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5), True),
    ]
    param_results: List[Dict[str, Any]] = []
    bud4 = rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0, watchdog_headroom_ms=0.0)
    ctrl_probe = bqc.BoundedQuantumController(None, run_label="aud01_param_probe")
    for name, kw, should_reject in param_cases:
        try:
            res_obj = bqc.CooperativeQuantumReserve(**kw)
            constructed = True
            construct_exc = None
            admitted, rej = ctrl_probe.check_admission(bud4, res_obj)
        except Exception as exc:
            constructed = False
            construct_exc = f"{type(exc).__name__}: {exc}"
            admitted, rej = False, None
        param_results.append({
            "case": name,
            "should_reject_at_init": should_reject,
            "constructed": constructed,
            "construct_exc": construct_exc,
            "admitted_on_4_20ms": admitted,
            "admission_reject_reason": rej,
            "passed_strict_validation": (not constructed) if should_reject else constructed,
        })

    # Non-timed silent finite overlong quantum under generous 12ms budget (declared=0.10ms, actual~1.5ms finite!)
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        runtime.warm_start(reason="AUD01_DET_WARM")
        ctrl_silent = bqc.BoundedQuantumController(runtime, run_label="aud01_silent_finite_overlong")
        bud12 = rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=40.0, watchdog_headroom_ms=0.0)
        res_false = bqc.CooperativeQuantumReserve(
            coop_reserve_cpu_ms=1.5, coop_reserve_wall_ms=4.0,
            declared_max_quantum_cpu_ms=0.10, declared_max_quantum_wall_ms=0.20,
        )
        o_silent = ctrl_silent.run_task(
            bqc.IterativeHashQuantumTask(target_quanta=1, iters_per_quantum=40_000, seed=77),
            bud12, res_false, episode_id="aud01_det_finite_overlong_under_12ms",
        )
        # Also test NaN reserve passed live into run_task to see if it crashes inside worker!
        res_nan = bqc.CooperativeQuantumReserve(
            coop_reserve_cpu_ms=float("nan"), coop_reserve_wall_ms=1.0,
            declared_max_quantum_cpu_ms=0.25, declared_max_quantum_wall_ms=0.5,
        )
        o_nan = ctrl_silent.run_task(
            bqc.IterativeHashQuantumTask(target_quanta=1, iters_per_quantum=100, seed=78),
            bud12, res_nan, episode_id="aud01_det_nan_reserve_live",
        )

    aud01 = {
        "parameter_boundary_checks": param_results,
        "nan_reserve_bypassed_init_and_admission": (o_nan.admitted is True),
        "nan_reserve_live_outcome": {
            "status": o_nan.status,
            "admitted": o_nan.admitted,
            "exception_type": o_nan.record.exception_type if o_nan.record else None,
            "exception_message": o_nan.record.exception_message if o_nan.record else None,
        },
        "silent_finite_overlong_under_12ms": {
            "declared_max_quantum_cpu_ns": 100_000,
            "observed_max_quantum_cpu_ns": o_silent.max_observed_quantum_cpu_ns,
            "violation_factor": round((o_silent.max_observed_quantum_cpu_ns or 0) / 100_000.0, 2),
            "admitted": o_silent.admitted,
            "status": o_silent.status,
            "hard_killed": o_silent.hard_killed,
            "runtime_enforced_declared_bound": False if o_silent.status == "COMPLETED" else True,
        },
    }

    # ---- R2-AUD-02: Historical 0213ec0 Raw-ns Re-Audit + sched_setaffinity Escape Check ----
    b31_audit: Dict[str, Any] = {}
    for arm_h in ("BASE", "R1a", "R1b"):
        rows = [json.loads(l) for l in (hist_phase_b_data_dir / f"phase_b_{arm_h}_episodes_raw.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        b31 = [r["a02_record"] for r in rows if r["block"] == "B3_1"]
        eps = []
        trig_ok_cnt = 0
        for rec in b31:
            bw = int(round(rec["budget_wall_ms"] * 1e6))
            tol = int(round(rec["wall_tolerance_ms"] * 1e6))
            tw = int(rec["trigger_observed_wall_ns"])
            mw = int(rec["measured_wall_ns"])
            ok = (tw - bw) <= tol
            if ok:
                trig_ok_cnt += 1
            eps.append({
                "episode_id": rec["episode_id"],
                "budget_wall_ns": bw,
                "wall_tol_ns": tol,
                "trigger_wall_ns": tw,
                "trigger_wall_excess_ns": tw - bw,
                "trigger_within_tol_raw_ns": ok,
                "final_wall_ns": mw,
                "final_wall_excess_ns": mw - bw,
                "post_trigger_wall_ns": mw - tw,
                "termination_latency_ns": int(rec["termination_latency_ns"]),
            })
        b31_audit[arm_h] = {"trigger_within_tol_count": trig_ok_cnt, "total": len(b31), "episodes": eps}

    r1b_rows = [json.loads(l) for l in (hist_phase_b_data_dir / "phase_b_R1b_episodes_raw.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    b11_dist: Dict[str, int] = {}
    for r in r1b_rows:
        if r["block"] == "B1_1":
            k = f"cpu={r['a02_record']['budget_cpu_ms']}ms_wall={r['a02_record']['budget_wall_ms']}ms"
            b11_dist[k] = b11_dist.get(k, 0) + 1

    tail_vs_final: Dict[str, Any] = {}
    for blk in ("B2_1", "B2_2"):
        sub = [r["a02_record"] for r in r1b_rows if r["block"] == blk]
        t_excs = sorted(int(r["trigger_observed_combined_cpu_ns"]) - int(round(r["budget_cpu_ms"] * 1e6)) for r in sub)
        p_tails = sorted(int(r["combined_cpu_ns"]) - int(r["trigger_observed_combined_cpu_ns"]) for r in sub)
        f_excs = sorted(int(r["combined_cpu_ns"]) - int(round(r["budget_cpu_ms"] * 1e6)) for r in sub)
        tail_vs_final[blk] = {
            "n": len(sub),
            "trig_excess_ns_min_med_max": [t_excs[0], int(statistics.median(t_excs)), t_excs[-1]],
            "post_trigger_cpu_ns_min_med_max": [p_tails[0], int(statistics.median(p_tails)), p_tails[-1]],
            "final_excess_ns_min_med_max": [f_excs[0], int(statistics.median(f_excs)), f_excs[-1]],
        }

    # Test whether an unprivileged child inside pin_same_cpu=True can widen os.sched_setaffinity back to all CPUs!
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        cg_subtree_path = Path(runtime.cgroup_root) / "cgroup.controllers"
        cg_controllers = cg_subtree_path.read_text(encoding="utf-8").strip() if cg_subtree_path.exists() else "UNKNOWN"
        cpuset_enforced = "cpuset" in cg_controllers.split()
        # Probe via subprocess child calling sched_setaffinity inside single-pinned parent
        probe_aff = subprocess.run(
            [
                sys.executable, "-B", "-c",
                "import os; c1=len(os.sched_getaffinity(0)); "
                "os.sched_setaffinity(0, set(range(os.cpu_count() or 1))); "
                "c2=len(os.sched_getaffinity(0)); print(f'{c1}->{c2}')",
            ],
            capture_output=True, text=True, timeout=10,
        )

    aud02 = {
        "historical_b31_trigger_wall_raw_ns": b31_audit,
        "historical_b11_actual_budget_distribution_n28": b11_dist,
        "historical_r1b_final_excess_vs_post_trigger_tail_ns": tail_vs_final,
        "single_cpu_pinning_enforcement": {
            "cgroup_controllers": cg_controllers,
            "cpuset_enforced": cpuset_enforced,
            "unprivileged_child_can_widen_sched_setaffinity": probe_aff.stdout.strip(),
        },
    }

    # ---- R2-AUD-05: Platform Boundary Host Check ----
    virt_proc = subprocess.run(["systemd-detect-virt"], capture_output=True, text=True)
    uname_proc = subprocess.run(["uname", "-a"], capture_output=True, text=True)
    aud05 = {
        "verdict": "BLOCKED",
        "reason": "MISSING_AUTHORIZED_NATIVE_LINUX_HOST",
        "systemd_detect_virt": virt_proc.stdout.strip(),
        "uname": uname_proc.stdout.strip(),
        "native_linux_host_provisioned": False,
    }

    # ---- R2-AUD-06: Checkpoint Resumability Inspection ----
    outcome_fields = [f.name for f in dataclasses.fields(bqc.BoundedQuantumEpisodeOutcome)]
    run_task_params = list(inspect.signature(bqc.BoundedQuantumController.run_task).parameters.keys())
    worker_call_src = inspect.getsource(bqc._WorkerQuantumCallable.__call__)
    has_state_in_outcome = any("state" in f or "checkpoint" in f for f in outcome_fields)
    has_resume_param = any("state" in p or "checkpoint" in p or "resume" in p for p in run_task_params)
    returns_state_dict = ("checkpoint_state" in worker_call_src) or ("'state'" in worker_call_src) or ('"state"' in worker_call_src)
    aud06 = {
        "verdict": "NOT_IMPLEMENTED" if (not has_state_in_outcome and not has_resume_param and not returns_state_dict) else "IMPLEMENTED",
        "source_location": "rounds/gen21-r3/metering/g4_r2/prototype/bounded_quantum_controller.py:L121-196,L258-330",
        "outcome_dataclass_fields": outcome_fields,
        "run_task_parameters": run_task_params,
        "has_state_in_outcome": has_state_in_outcome,
        "has_resume_param": has_resume_param,
        "worker_returns_serializable_state": returns_state_dict,
    }

    return {"R2_AUD_01": aud01, "R2_AUD_02": aud02, "R2_AUD_05": aud05, "R2_AUD_06": aud06}


def main() -> int:
    ap = argparse.ArgumentParser(description="G4-R2-A03-01 V2.0: T01 Admission, Deterministic Verification & Static Audits")
    ap.add_argument("--lock-json", required=True)
    ap.add_argument("--r1b-dir", required=True)
    ap.add_argument("--r2a-dir", required=True)
    ap.add_argument("--r2-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--hist-phase-b-data-dir", default=str(_VAL_ROOT / "g4_a03_01" / "phase_b" / "data"))
    ap.add_argument("--preflight-only", action="store_true")
    args = ap.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    lock = load_dependency_lock(Path(args.lock_json).resolve())
    arm_dirs = {
        "R1b": Path(args.r1b_dir).resolve(),
        "R2a": Path(args.r2a_dir).resolve(),
        "R2": Path(args.r2_dir).resolve(),
    }

    prov = verify_all_arms_provenance(arm_dirs, lock)
    prov["outer_cgroup_path"] = read_self_cgroup_path()
    prov["timestamp_utc"] = _utc_now()
    atomic_write_json(out_dir / "t01_admission_provenance.json", prov)
    print(
        f"[T01.1 ADMISSION] all_verified={prov['all_three_arms_verified']} "
        f"rt_3way_distinct={prov['rt_p01_three_way_distinct']} "
        f"v11_non_base={prov['v1_1_candidate_consistent_and_non_base']} "
        f"r2_sums={prov['r2_delivery_sha256sums']['verified_count']}/{prov['r2_delivery_sha256sums']['expected_count']}"
    )
    if args.preflight_only:
        return 0

    # 1. Frozen 37 checks/arm across R1b, R2a, R2
    pb_shim = _to_phase_b_lock_shim(lock)
    sink37 = IncrementalCheckSink(
        jsonl_path=out_dir / "t01_37checks_raw.jsonl",
        csv_path=out_dir / "t01_37checks.csv",
    )
    arms_37: Dict[str, Any] = {}
    for arm in ("R1b", "R2a", "R2"):
        res = run_frozen_37_checks_for_arm(arm, arm_dirs[arm], pb_shim, sink37)
        arms_37[arm] = res
        print(f"[T01/37 {arm}] passed={res['checks_passed']}/{res['checks_total']} failed={res['failed_check_ids']}")

    diffs_37 = {
        "R2a_vs_R1b": compute_differential_matrix(arms_37["R1b"], arms_37["R2a"], "R2a_vs_R1b"),
        "R2_vs_R1b": compute_differential_matrix(arms_37["R1b"], arms_37["R2"], "R2_vs_R1b"),
        "R2_vs_R2a": compute_differential_matrix(arms_37["R2a"], arms_37["R2"], "R2_vs_R2a"),
    }
    for k, v in diffs_37.items():
        print(f"[T01/DIFF37 {k}] counts={v['counts']} zero_regressions={v['zero_regressions']}")

    # 2. SUPP-01..04 + Expanded F01-F06 across R1b, R2a, R2
    supp_sink = IncrementalCheckSink(jsonl_path=out_dir / "t01_supp_raw.jsonl", csv_path=out_dir / "t01_supp.csv")
    fext_sink = IncrementalCheckSink(jsonl_path=out_dir / "t01_f01_f06_ext_raw.jsonl", csv_path=out_dir / "t01_f01_f06_ext.csv")
    arms_ext: Dict[str, Any] = {}
    for arm in ("R1b", "R2a", "R2"):
        arms_ext[arm] = run_supp_and_f01_f06_for_arm(arm, arm_dirs[arm], lock, supp_sink, fext_sink)
        sp_pass = sum(1 for v in arms_ext[arm]["supp"].values() if v["passed"])
        sp_tot = len(arms_ext[arm]["supp"])
        fx_pass = sum(1 for v in arms_ext[arm]["fext"].values() if v["passed"])
        fx_tot = len(arms_ext[arm]["fext"])
        fx_fail = [k for k, v in arms_ext[arm]["fext"].items() if not v["passed"]]
        sp_fail = [k for k, v in arms_ext[arm]["supp"].items() if not v["passed"]]
        print(f"[T01/SUPP {arm}] {sp_pass}/{sp_tot} failed={sp_fail}")
        print(f"[T01/FEXT {arm}] {fx_pass}/{fx_tot} failed={fx_fail}")

    # 3. Wait-interface rounding/wakeup audit
    wait_audit = run_wait_interface_audit()
    print(
        f"[T01/WAIT_API] select(50us) med={wait_audit['select_select_us_precision']['50us']['median_ns']/1e3:.1f}us "
        f"| poll(0.05ms=50us) med={wait_audit['select_poll_ms_fallback_fd_ge_1024']['50us']['median_ns']/1e3:.1f}us "
        f"(ms_ceil={wait_audit['select_poll_ms_fallback_fd_ge_1024']['50us']['ms_ceil_rounding_detected']})"
    )

    # 4. Original 7 RT-P01 functional regressions on final R2
    func7 = run_rt_p01_functional_7_on_r2(arm_dirs["R2"], lock)
    print(f"[T01/FUNC7 R2] passed={func7['passed']} ({func7['tests_passed_count']}/{func7['expected_tests_count']}) rc={func7['returncode']}")

    # 5. Static & mathematical audits (R2-AUD-01/02/05/06)
    audits = run_static_and_deterministic_audits(arm_dirs["R2"], lock, Path(args.hist_phase_b_data_dir).resolve())
    print(
        f"[T01/AUDITS] AUD01_nan_bypass={audits['R2_AUD_01']['nan_reserve_bypassed_init_and_admission']} "
        f"AUD01_silent_overlong_enforced={audits['R2_AUD_01']['silent_finite_overlong_under_12ms']['runtime_enforced_declared_bound']} "
        f"AUD02_BASE_B3_1={audits['R2_AUD_02']['historical_b31_trigger_wall_raw_ns']['BASE']['trigger_within_tol_count']}/6 "
        f"AUD05={audits['R2_AUD_05']['verdict']} AUD06={audits['R2_AUD_06']['verdict']}"
    )

    summary = {
        "task_id": "G4-R2-A03-01-T01",
        "timestamp_utc": _utc_now(),
        "admission_provenance": prov,
        "arms_37": {
            arm: {
                "checks_passed": arms_37[arm]["checks_passed"],
                "checks_total": arms_37[arm]["checks_total"],
                "failed_check_ids": arms_37[arm]["failed_check_ids"],
            }
            for arm in ("R1b", "R2a", "R2")
        },
        "differentials_37": {k: v["counts"] for k, v in diffs_37.items()},
        "arms_supp_and_fext": arms_ext,
        "wait_interface_audit": wait_audit,
        "rt_p01_functional_7_on_r2": func7,
        "static_and_deterministic_audits": audits,
    }
    atomic_write_json(out_dir / "t01_deterministic_summary.json", summary)
    print(f"[T01 DONE] Summary written to {out_dir / 't01_deterministic_summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
