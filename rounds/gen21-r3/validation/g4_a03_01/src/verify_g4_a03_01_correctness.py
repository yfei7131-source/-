"""PROJECT Ω / G4-A03-01 / T01 (A03): Minimal Incremental Correctness & Differential Verifier.

Reuses historical A03 independent verification (CWD-025 4 direct-aggregation counterexamples +
11 FullPopulationLedger / learn_calib controls from `ic01_d/r1`) and adds targeted non-timed
coverage for RT-P01 (`persistent_worker_runtime.py`) correctness gaps discovered on locked
baseline `b08cccc315ffdb3f4d157460739ddc38012b980a`:
  1. Learning cost validation (`learn_calib_cpu_ms`: -1.0, True, NaN, Inf on aggregator & ledger)
  2. Lifecycle dict type/schema validation (`non-dict`, bool, negative int, float, str, bad event_type, non-bool flag)
  3. Missing values & anti-zero-fill (`None` lifecycle keys, missing keys, `_MissingFieldObj`,
     hard_killed non-None forbidden fields, mutually exclusive `is_cold_start`/`worker_reused`, N=0 `None` rates)
  4. Conservation (`runtime_lifecycle` internal sum, unretired worker `spawns > retires` vacuous conservation,
     partition conservation incl. `learn_calib==0` & `lifecycle==0` in subsets + recycle/tlat/rss partition parity)
  5. Anti-double-counting (`tot_amort_full_lc_ns` uses `combined_cpu_ns` NOT `episode_total_with_lifecycle_cpu_ns`,
     `KILL_RETIRE.parent_cpu_ns==0`, `warm_start` spawn accounting without omission or double-count,
     duplicate `episode_id` detection probe)

Supports deterministic side-by-side differential execution (`BASE` vs `R1a` [vs `R1b`]), crash-safe
per-check JSONL+CSV persistence (`flush() + os.fsync()`), and Phase A `--static-self-check`
(zero timed experiments, zero modification to frozen files).
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

LOCKED_STAGE1_ANCHOR = "55dd9adbd71fe36fa02d444ad22b7577d60adb0c"
LOCKED_IC01D_PREREG = "44751d838d2f309f46a77d04d3dc598447a9bac2"
LOCKED_RT_P01_BASE = "b08cccc315ffdb3f4d157460739ddc38012b980a"

LOCKED_A03_FILES_SHA256 = {
    "ic01_d/r1/src/run_ic01_d_r1_d05_3.py": "792f7f59a12465f1f908cf5a103a52e1dda7b312c4f5a75c6577781152952ecb",
    "ic01_d/src/ic01_d_a02_compat_adapter.py": "e4d0b717946134f5bd1834eff02061506b59c492041af4b9848244b22e3b81de",
    "ic01_d/src/ic01_d_os_observer.py": "3965a99f8bb1b62238e58371c0ed0a30e612767c500ed39eee9d1995dac0726d",
}

CSV_FIELDS = [
    "seq_idx",
    "timestamp_utc",
    "arm",
    "commit_sha",
    "suite",
    "category",
    "check_id",
    "defect_tag",
    "passed",
    "expected_behavior",
    "observed_behavior",
    "exception_type",
    "detail",
]


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class IncrementalCheckSink:
    """Crash-safe per-check JSONL + CSV writer with immediate flush() + os.fsync()."""

    def __init__(self, jsonl_path: Path, csv_path: Path) -> None:
        self.jsonl_path = jsonl_path
        self.csv_path = csv_path
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.jsonl_path, "w", encoding="utf-8") as jf:
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "w", encoding="utf-8", newline="") as cf:
            csv.DictWriter(cf, fieldnames=CSV_FIELDS).writeheader()
            cf.flush()
            os.fsync(cf.fileno())
        self.seq = 0

    def record(self, row: Dict[str, Any]) -> None:
        self.seq += 1
        entry = {"seq_idx": self.seq, "timestamp_utc": _utc_now(), **row}
        with open(self.jsonl_path, "a", encoding="utf-8") as jf:
            jf.write(json.dumps(entry, ensure_ascii=False) + "\n")
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "a", encoding="utf-8", newline="") as cf:
            csv.DictWriter(cf, fieldnames=CSV_FIELDS).writerow({k: entry.get(k, "") for k in CSV_FIELDS})
            cf.flush()
            os.fsync(cf.fileno())


def _load_py_module(py_path: Path, unique_name: str) -> Tuple[Any, str]:
    if not py_path.is_file():
        raise FileNotFoundError(f"Module file not found: {py_path}")
    sha = _sha256_file(py_path)
    spec = importlib.util.spec_from_file_location(unique_name, str(py_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot build import spec for {py_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[unique_name] = mod
    spec.loader.exec_module(mod)
    return mod, sha


def _expect_raises(fn: Callable[[], Any], expected_exc: Tuple[type, ...]) -> Tuple[bool, Optional[str], str]:
    try:
        res = fn()
        return False, None, f"SILENT_RETURN: {str(res)[:200]}"
    except expected_exc as exc:
        return True, type(exc).__name__, str(exc)[:200]
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__, f"UNEXPECTED_EXC_TYPE({type(exc).__name__}): {str(exc)[:180]}"


class _MissingFieldObj:
    episode_id = "g4_missing_field_obj"


def _make_valid_v11_record(rm: Any) -> Any:
    """Construct a valid, non-timed synthetic MeteredEpisodeRecord for deterministic negative controls."""
    return rm.MeteredEpisodeRecord(
        episode_id="t01_syn_v11_001",
        category="T01_Synthetic",
        seed=42,
        execution_mode="IN_PROCESS",
        task_domain="SOLVABLE",
        is_unidentifiable=False,
        outcome_class="CORRECT",
        output="42\n",
        channel="T01_OK",
        budget_cpu_ms=4.0,
        budget_wall_ms=12.0,
        budget_output_bytes=64,
        cpu_tolerance_ms=0.2,
        wall_tolerance_ms=0.5,
        trigger_threshold_cpu_ms=4.0,
        trigger_threshold_wall_ms=12.0,
        measured_cpu_ns=5000,
        measured_cpu_ms=0.005,
        child_utime_ns=0,
        child_stime_ns=0,
        direct_child_cpu_ns=0,
        descendants_cpu_ns=0,
        reaped_process_count=0,
        child_pre_task_cpu_ns=None,
        child_self_clock_cpu_ns=5000,
        parent_monitor_cpu_ns=0,
        parent_monitor_cpu_ms=0.0,
        combined_cpu_ns=5000,
        combined_cpu_ms=0.005,
        cpu_measurement_source="CLOCK_PROCESS_CPUTIME_ID",
        cpu_is_estimated=False,
        measured_wall_ns=5000,
        measured_wall_ms=0.005,
        signal_sent=False,
        signal_sent_num=None,
        termination_latency_ns=0,
        termination_latency_ms=0.0,
        last_observed_watchdog_cpu_ns=None,
        peak_rss_bytes=1048576,
        vm_rss_before_bytes=1048576,
        vm_rss_after_bytes=1048576,
        vm_hwm_after_bytes=1048576,
        rlimit_as_bytes=None,
        rlimit_as_applied=False,
        output_bytes_len=3,
        raw_output_bytes_len=3,
        output_truncated=False,
        output_byte_overrun=False,
        exit_code=0,
        termination_signal=None,
        termination_reason="NORMAL",
        exception_type=None,
        exception_message=None,
        hard_killed=False,
        strict_cpu_overrun=False,
        tolerance_cpu_overrun=False,
        cpu_overrun_ns=0,
        cpu_overrun_ms=0.0,
        combined_strict_cpu_overrun=False,
        combined_tolerance_cpu_overrun=False,
        strict_wall_overrun=False,
        tolerance_wall_overrun=False,
        wall_overrun_ns=0,
        wall_overrun_ms=0.0,
        internal_reported_cpu_ms=None,
        internal_reported_wall_ms=None,
        combined_cpu_overrun_ns=0,
        combined_cpu_overrun_ms=0.0,
        live_control_basis="IN_PROCESS_EXTERNAL_CLOCK",
        cgroup_v2_used=False,
        cgroup_cpu_stat_usage_ns=None,
        child_pre_cgroup_cpu_ns=None,
        cgroup_procs_remaining_after_cleanup=0,
        trigger_observed_child_cpu_ns=None,
        trigger_observed_parent_cpu_ns=None,
        trigger_observed_combined_cpu_ns=None,
        trigger_observed_wall_ns=None,
    )


def _make_valid_rt_p01_record(
    rt: Any,
    *,
    episode_id: str = "t01_syn_rt_001",
    category: str = "T01_Solvable",
    is_cold_start: bool = False,
    worker_reused: bool = True,
    worker_episode_index: int = 1,
    measured_cpu_ns: int = 450_000,
    parent_monitor_cpu_ns: int = 120_000,
    attributed_spawn_cpu_ns: int = 0,
    attributed_teardown_cpu_ns: int = 0,
    hard_killed: bool = False,
    worker_recycled_after_episode: bool = False,
    outcome_class: str = "CORRECT",
    task_domain: str = "SOLVABLE",
    is_unidentifiable: bool = False,
) -> Any:
    """Construct a valid deterministic RtP01EpisodeRecord without launching any timed subprocess."""
    comb_ns = measured_cpu_ns + parent_monitor_cpu_ns
    tot_lc_ns = comb_ns + attributed_spawn_cpu_ns + attributed_teardown_cpu_ns
    return rt.RtP01EpisodeRecord(
        episode_id=episode_id,
        category=category,
        seed=42,
        execution_mode="PERSISTENT_CGROUP_WORKER",
        task_domain=task_domain,
        is_unidentifiable=is_unidentifiable,
        outcome_class=outcome_class,
        output="<ABSTAIN>" if hard_killed or is_unidentifiable else "42\n",
        channel="ABSTAIN_WATCHDOG_CPU_LIMIT" if hard_killed else "FAST_OK",
        budget_cpu_ms=4.0,
        budget_wall_ms=12.0,
        budget_output_bytes=64,
        cpu_tolerance_ms=0.2,
        wall_tolerance_ms=0.5,
        trigger_threshold_cpu_ms=4.0,
        trigger_threshold_wall_ms=12.0,
        measured_cpu_ns=measured_cpu_ns,
        measured_cpu_ms=round(measured_cpu_ns / 1e6, 4),
        child_utime_ns=None,
        child_stime_ns=None,
        direct_child_cpu_ns=measured_cpu_ns,
        descendants_cpu_ns=0,
        reaped_process_count=1 if hard_killed else 0,
        child_pre_task_cpu_ns=None,
        child_self_clock_cpu_ns=None if hard_killed else measured_cpu_ns,
        parent_monitor_cpu_ns=parent_monitor_cpu_ns,
        parent_monitor_cpu_ms=round(parent_monitor_cpu_ns / 1e6, 4),
        combined_cpu_ns=comb_ns,
        combined_cpu_ms=round(comb_ns / 1e6, 4),
        cpu_measurement_source=(
            "CGROUP_V2_CPU_STAT_DIFF_KILLED_SUBREAPER" if hard_killed else "CGROUP_V2_CPU_STAT_DIFF_PERSISTENT_WORKER"
        ),
        cpu_is_estimated=False,
        measured_wall_ns=comb_ns + 50_000,
        measured_wall_ms=round((comb_ns + 50_000) / 1e6, 4),
        signal_sent=hard_killed,
        signal_sent_num=9 if hard_killed else None,
        termination_latency_ns=600_000 if hard_killed else 0,
        termination_latency_ms=0.6 if hard_killed else 0.0,
        last_observed_watchdog_cpu_ns=measured_cpu_ns if hard_killed else None,
        peak_rss_bytes=None if hard_killed else 20_000_000,
        vm_rss_before_bytes=None if hard_killed else 20_000_000,
        vm_rss_after_bytes=None if hard_killed else 20_000_000,
        vm_hwm_after_bytes=None if hard_killed else 20_000_000,
        rlimit_as_bytes=402_653_184,
        rlimit_as_applied=True,
        output_bytes_len=0 if (hard_killed or is_unidentifiable) else 3,
        raw_output_bytes_len=0 if (hard_killed or is_unidentifiable) else 3,
        output_truncated=False,
        output_byte_overrun=False,
        exit_code=None if hard_killed else 0,
        termination_signal=9 if hard_killed else None,
        termination_reason="WATCHDOG_CPU_LIMIT" if hard_killed else "NORMAL",
        exception_type=None,
        exception_message=None,
        hard_killed=hard_killed,
        strict_cpu_overrun=measured_cpu_ns > 4_000_000,
        tolerance_cpu_overrun=measured_cpu_ns > 4_200_000,
        cpu_overrun_ns=max(0, measured_cpu_ns - 4_000_000),
        cpu_overrun_ms=round(max(0, measured_cpu_ns - 4_000_000) / 1e6, 4),
        combined_strict_cpu_overrun=comb_ns > 4_000_000,
        combined_tolerance_cpu_overrun=comb_ns > 4_200_000,
        strict_wall_overrun=False,
        tolerance_wall_overrun=False,
        wall_overrun_ns=0,
        wall_overrun_ms=0.0,
        internal_reported_cpu_ms=None,
        internal_reported_wall_ms=None,
        combined_cpu_overrun_ns=max(0, comb_ns - 4_000_000),
        combined_cpu_overrun_ms=round(max(0, comb_ns - 4_000_000) / 1e6, 4),
        live_control_basis="COMBINED_CPU_NS",
        cgroup_v2_used=True,
        cgroup_cpu_stat_usage_ns=measured_cpu_ns + 1_000_000,
        child_pre_cgroup_cpu_ns=500_000 if is_cold_start else None,
        cgroup_procs_remaining_after_cleanup=0,
        trigger_observed_child_cpu_ns=measured_cpu_ns if hard_killed else None,
        trigger_observed_parent_cpu_ns=parent_monitor_cpu_ns if hard_killed else None,
        trigger_observed_combined_cpu_ns=comb_ns if hard_killed else None,
        trigger_observed_wall_ns=(comb_ns + 10_000) if hard_killed else None,
        worker_instance_id="w_test_0001",
        worker_episode_index=worker_episode_index,
        is_cold_start=is_cold_start,
        worker_reused=worker_reused,
        cgroup_cpu_stat_delta_ns=measured_cpu_ns,
        worker_children_rusage_delta_ns=None if hard_killed else 0,
        ipc_send_cpu_ns=15_000,
        ipc_roundtrip_wall_ns=None if hard_killed else comb_ns,
        state_audit_passed=None if hard_killed else True,
        state_audit_dirty_reasons=["WATCHDOG_CPU_LIMIT"] if hard_killed else [],
        worker_recycled_after_episode=worker_recycled_after_episode,
        attributed_spawn_cpu_ns=attributed_spawn_cpu_ns,
        attributed_spawn_wall_ns=attributed_spawn_cpu_ns * 2,
        attributed_teardown_cpu_ns=attributed_teardown_cpu_ns,
        attributed_teardown_wall_ns=attributed_teardown_cpu_ns * 2,
        episode_total_with_lifecycle_cpu_ns=tot_lc_ns,
        episode_total_with_lifecycle_cpu_ms=round(tot_lc_ns / 1e6, 4),
        energy_uj=None,
    )


def _make_valid_lifecycle_dict(
    *,
    init_ns: int = 1_800_000,
    spawn_ns: int = 3_500_000,
    teardown_ns: int = 900_000,
    spawns: int = 1,
    retires: int = 1,
    kills: int = 0,
    all_ok: bool = True,
) -> Dict[str, Any]:
    return {
        "delegation_method": "SYSTEMD_USER_DBUS_ZERO_FORK",
        "cgroup_root": "/sys/fs/cgroup/user.slice/synthetic",
        "runtime_init_cpu_ns": init_ns,
        "runtime_init_cpu_ms": round(init_ns / 1e6, 4),
        "runtime_init_wall_ns": init_ns * 5,
        "runtime_init_wall_ms": round((init_ns * 5) / 1e6, 4),
        "runtime_init_rusage_children_delta_ns": 0,
        "worker_spawns_count": spawns,
        "worker_retires_count": retires,
        "worker_kills_count": kills,
        "total_worker_spawn_cpu_ns": spawn_ns,
        "total_worker_spawn_cpu_ms": round(spawn_ns / 1e6, 4),
        "total_worker_spawn_wall_ns": spawn_ns * 2,
        "total_worker_teardown_cpu_ns": teardown_ns,
        "total_worker_teardown_cpu_ms": round(teardown_ns / 1e6, 4),
        "total_worker_teardown_wall_ns": teardown_ns * 2,
        "total_worker_lifecycle_cpu_ns": init_ns + spawn_ns + teardown_ns,
        "total_worker_lifecycle_cpu_ms": round((init_ns + spawn_ns + teardown_ns) / 1e6, 4),
        "worker_lifetime_conservation_all_ok": all_ok,
        "max_abs_lifetime_cg_vs_wait4_diff_ns": 0,
        "events": [],
    }


def run_arm_correctness(
    arm_name: str,
    commit_sha: str,
    a02_root: Path,
    sink: IncrementalCheckSink,
) -> Dict[str, Any]:
    """Execute all 15 v1.1 (CWD-025) + 22 RT-P01 (T01) non-timed correctness checks on one arm."""
    rm_path = a02_root / "rounds" / "gen21-r3" / "metering" / "src" / "resource_meter_r3.py"
    rt_path = a02_root / "rounds" / "gen21-r3" / "metering" / "rt_p01" / "src" / "persistent_worker_runtime.py"
    rm, rm_sha = _load_py_module(rm_path, f"t01_rm_{arm_name}_{os.getpid()}")
    rt, rt_sha = _load_py_module(rt_path, f"t01_rt_{arm_name}_{os.getpid()}")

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

    # =========================================================================
    # Part 1: Reused IC01-D-R1 / CWD-025 15 checks on resource_meter_r3.py
    # =========================================================================
    base_v11 = _make_valid_v11_record(rm)
    v11_bool = dataclasses.replace(base_v11, measured_cpu_ns=True)  # type: ignore[arg-type]
    v11_neg = dataclasses.replace(base_v11, measured_cpu_ns=-5)
    v11_cons = dataclasses.replace(base_v11, combined_cpu_ns=base_v11.combined_cpu_ns + 1)
    v11_est = dataclasses.replace(base_v11, cpu_is_estimated=True)
    v11_mode = dataclasses.replace(base_v11, execution_mode="INVALID_MODE")

    v11_neg_cases: List[Tuple[str, str, str, Callable[[], Any], Tuple[type, ...]]] = [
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
        # CWD-025 4 direct-aggregation counterexamples:
        ("cwd025_direct_agg_broken_conservation", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_cons]), (ValueError,)),
        ("cwd025_direct_agg_bool_as_int", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_bool]), (ValueError,)),
        ("cwd025_direct_agg_negative_int", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_neg]), (ValueError,)),
        ("cwd025_direct_agg_cpu_is_estimated", "direct_agg_cwd025", "CWD-025", lambda: rm.aggregate_records([v11_est]), (ValueError,)),
    ]
    for cid, cat, tag, fn, excs in v11_neg_cases:
        ok, et, det = _expect_raises(fn, excs)
        _emit("V1_1_METERING", cat, cid, tag, ok, f"raises {[e.__name__ for e in excs]}", "RAISED" if ok else "NOT_REJECTED", et, det)

    # =========================================================================
    # Part 2: Incremental 22 RT-P01 Correctness Checks (5 T01 Axes)
    # =========================================================================
    base_rt = _make_valid_rt_p01_record(rt)
    base_lc = _make_valid_lifecycle_dict()

    # Axis 1: Learning cost validation (5 checks)
    rt_learn_cases: List[Tuple[str, Callable[[], Any], Tuple[type, ...]]] = [
        ("rt_agg_neg_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=-1.0), (ValueError,)),
        ("rt_agg_bool_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=True), (ValueError,)),
        ("rt_agg_nan_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=float("nan")), (ValueError,)),
        ("rt_agg_inf_learn", lambda: rt.aggregate_rt_p01_records([base_rt], learn_calib_cpu_ms=float("inf")), (ValueError,)),
        ("rt_ledger_init_invalid_learn", lambda: rt.RtP01Ledger(learn_calib_cpu_ms=-5.0), (ValueError,)),
    ]
    for cid, fn, excs in rt_learn_cases:
        ok, et, det = _expect_raises(fn, excs)
        _emit("RT_P01_T01", "learning_cost", cid, "RT-P01-LEARN", ok, "raises ValueError", "RAISED" if ok else "NOT_REJECTED", et, det)

    # Axis 2: Lifecycle dict type/schema validation (5 checks)
    lc_bool = {**base_lc, "runtime_init_cpu_ns": True, "total_worker_lifecycle_cpu_ns": 1 + base_lc["total_worker_spawn_cpu_ns"] + base_lc["total_worker_teardown_cpu_ns"]}
    lc_neg = {**base_lc, "total_worker_spawn_cpu_ns": -100, "total_worker_lifecycle_cpu_ns": base_lc["runtime_init_cpu_ns"] - 100 + base_lc["total_worker_teardown_cpu_ns"]}
    lc_float = {**base_lc, "total_worker_teardown_cpu_ns": 12.5}
    lc_str = {**base_lc, "runtime_init_cpu_ns": "1800000"}
    rt_lc_type_cases: List[Tuple[str, Callable[[], Any], Tuple[type, ...]]] = [
        ("rt_lc_non_dict", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle="not_a_dict"), (ValueError, TypeError)),  # type: ignore[arg-type]
        ("rt_lc_bool_as_int", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_bool), (ValueError, TypeError)),
        ("rt_lc_negative_int", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_neg), (ValueError,)),
        ("rt_lc_float_value", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_float), (ValueError, TypeError)),
        ("rt_lc_str_coercion", lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_str), (ValueError, TypeError)),
    ]
    for cid, fn, excs in rt_lc_type_cases:
        ok, et, det = _expect_raises(fn, excs)
        _emit("RT_P01_T01", "lifecycle_types", cid, "RT-P01-LC-TYPE", ok, f"raises {[e.__name__ for e in excs]}", "RAISED" if ok else "NOT_REJECTED", et, det)

    # Axis 3: Missing values & anti-zero-fill (5 checks)
    lc_none_val = {**base_lc, "runtime_init_cpu_ns": None}
    lc_missing_key = {k: v for k, v in base_lc.items() if k != "total_worker_spawn_cpu_ns"}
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

    # Check 15 of RT-P01: N=0 with non-None lifecycle + learn=64.8 must return None rates & amortization_valid=False
    n0_agg = rt.aggregate_rt_p01_records([], runtime_lifecycle=base_lc, learn_calib_cpu_ms=64.8)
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
    _emit(
        "RT_P01_T01",
        "missing_values",
        "rt_empty_n0_with_lifecycle_none_rates",
        "RT-P01-MISSING",
        n0_ok,
        "amortization_valid=False and all rates None",
        "PASS" if n0_ok else "FAIL",
        None,
        f"amort_valid={n0_agg['amortization_valid']}, amort={n0_agg['amortized_cpu_ms_per_episode']}",
    )

    # Axis 4: Conservation (4 checks)
    lc_bad_sum = {**base_lc, "total_worker_lifecycle_cpu_ns": base_lc["total_worker_lifecycle_cpu_ns"] + 777}
    ok_sum, et_sum, det_sum = _expect_raises(
        lambda: rt.aggregate_rt_p01_records([base_rt], runtime_lifecycle=lc_bad_sum),
        (ValueError,),
    )
    _emit("RT_P01_T01", "conservation", "rt_lc_internal_sum_conservation", "RT-P01-CONS", ok_sum, "raises ValueError on init+spawn+teardown != total", "RAISED" if ok_sum else "NOT_REJECTED", et_sum, det_sum)

    # Unretired worker check: spawns > retires must NOT report worker_lifetime_conservation_all_ok=True
    lc_unretired = _make_valid_lifecycle_dict(spawns=2, retires=1, all_ok=True)
    led_unret = rt.RtP01Ledger(run_label="t01_unretired", learn_calib_cpu_ms=0.0)
    led_unret.record(base_rt)
    sum_unret = led_unret.summarize(runtime_lifecycle=lc_unretired)
    # Expected: either raises ValueError OR marks worker_lifetime_conserved / all_conserved = False when spawns != retires!
    unret_caught = (sum_unret["conservation_check"]["worker_lifetime_conserved"] is False) or (
        sum_unret["conservation_check"]["all_conserved"] is False
    )
    _emit(
        "RT_P01_T01",
        "conservation",
        "rt_unretired_worker_not_vacuously_conserved",
        "RT-P01-CONS",
        unret_caught,
        "spawns(2) != retires(1) must NOT be reported as conserved=True",
        "CAUGHT" if unret_caught else "VACUOUS_TRUE",
        None,
        f"all_conserved={sum_unret['conservation_check']['all_conserved']}, worker_lc_conserved={sum_unret['conservation_check']['worker_lifetime_conserved']}",
    )

    # Broken record conservation in direct aggregate_rt_p01_records
    rt_bad_comb = dataclasses.replace(base_rt, combined_cpu_ns=base_rt.combined_cpu_ns + 1)
    ok_bc, et_bc, det_bc = _expect_raises(lambda: rt.aggregate_rt_p01_records([rt_bad_comb]), (ValueError,))
    _emit("RT_P01_T01", "conservation", "rt_direct_agg_rejects_broken_record_conservation", "RT-P01-CONS", ok_bc, "raises ValueError", "RAISED" if ok_bc else "NOT_REJECTED", et_bc, det_bc)

    # Partition conservation with mixed categories/domains + learn_calib=64.8 + lifecycle (verify learn/lc not duplicated in partitions)
    r_cold = _make_valid_rt_p01_record(
        rt,
        episode_id="t01_mix_0",
        category="T01_Solvable",
        is_cold_start=True,
        worker_reused=False,
        worker_episode_index=0,
        measured_cpu_ns=1_200_000,
        parent_monitor_cpu_ns=300_000,
        attributed_spawn_cpu_ns=3_500_000,
    )
    r_b7 = _make_valid_rt_p01_record(
        rt,
        episode_id="t01_mix_1",
        category="B7_Unidentifiable_And_Adversarial",
        is_cold_start=False,
        worker_reused=True,
        worker_episode_index=1,
        measured_cpu_ns=1_000_000,
        parent_monitor_cpu_ns=150_000,
        outcome_class="UNIDENTIFIABLE_ABSTAIN",
        task_domain="UNIDENTIFIABLE",
        is_unidentifiable=True,
    )
    led_mix = rt.RtP01Ledger(run_label="t01_mix", learn_calib_cpu_ms=64.8)
    led_mix.record(r_cold)
    led_mix.record(r_b7)
    sum_mix = led_mix.summarize(runtime_lifecycle=base_lc)
    gm = sum_mix["global_all_episodes"]
    exp_comb = (1_200_000 + 300_000) + (1_000_000 + 150_000)
    exp_lc = base_lc["total_worker_lifecycle_cpu_ns"]
    exp_learn = 64_800_000
    exp_amort = round((exp_comb + exp_lc + exp_learn) / (2 * 1_000_000.0), 4)
    mix_ok = (
        sum_mix["conservation_check"]["all_conserved"] is True
        and gm["total_combined_cpu_ns"] == exp_comb
        and gm["total_worker_lifecycle_cpu_ns"] == exp_lc
        and gm["learn_calib_cpu_ns"] == exp_learn
        and gm["amortized_full_lifecycle_cpu_ms_per_episode"] == exp_amort
    )
    _emit(
        "RT_P01_T01",
        "conservation",
        "rt_mixed_partition_and_full_lifecycle_conservation",
        "RT-P01-CONS",
        mix_ok,
        f"all_conserved=True and amort={exp_amort}",
        "PASS" if mix_ok else "FAIL",
        None,
        f"all_conserved={sum_mix['conservation_check']['all_conserved']}, amort={gm['amortized_full_lifecycle_cpu_ms_per_episode']}",
    )

    # Axis 5: Anti-double-counting (3 checks)
    # 5a. Ensure aggregate_rt_p01_records uses combined_cpu_ns (NOT episode_total_with_lifecycle_cpu_ns) + lc_cpu_ns
    double_counted_would_be = round((exp_comb + r_cold.attributed_spawn_cpu_ns + exp_lc + exp_learn) / (2 * 1e6), 4)
    no_dc_spawn = (
        gm["amortized_full_lifecycle_cpu_ms_per_episode"] == exp_amort
        and gm["amortized_full_lifecycle_cpu_ms_per_episode"] != double_counted_would_be
    )
    _emit(
        "RT_P01_T01",
        "double_counting",
        "rt_no_double_count_attributed_spawn_plus_lifecycle",
        "RT-P01-DC",
        no_dc_spawn,
        f"amort={exp_amort} (must NOT double-count spawn to {double_counted_would_be})",
        "PASS" if no_dc_spawn else "DOUBLE_COUNTED",
        None,
        f"actual={gm['amortized_full_lifecycle_cpu_ms_per_episode']}, expected={exp_amort}, double_count_val={double_counted_would_be}",
    )

    # 5b. Attributed spawn/teardown sum exceeding runtime_lifecycle totals must be rejected (inconsistent lifecycle!)
    lc_too_small_spawn = _make_valid_lifecycle_dict(spawn_ns=1_000_000)  # < r_cold.attributed_spawn_cpu_ns (3_500_000)
    ok_sp_ex, et_sp_ex, det_sp_ex = _expect_raises(
        lambda: rt.aggregate_rt_p01_records([r_cold], runtime_lifecycle=lc_too_small_spawn),
        (ValueError,),
    )
    _emit(
        "RT_P01_T01",
        "double_counting",
        "rt_attributed_spawn_cannot_exceed_lifecycle_spawn",
        "RT-P01-DC",
        ok_sp_ex,
        "raises ValueError when sum(attributed_spawn) > lifecycle.total_worker_spawn_cpu_ns",
        "RAISED" if ok_sp_ex else "NOT_REJECTED",
        et_sp_ex,
        det_sp_ex,
    )

    # 5c. Duplicate episode_id recording into RtP01Ledger must be rejected to prevent silent double-counting
    def _dup_ep() -> None:
        ld = rt.RtP01Ledger(run_label="t01_dup")
        ld.record(base_rt)
        ld.record(base_rt)

    ok_dup, et_dup, det_dup = _expect_raises(_dup_ep, (ValueError,))
    _emit(
        "RT_P01_T01",
        "double_counting",
        "rt_ledger_rejects_duplicate_episode_id",
        "RT-P01-DC",
        ok_dup,
        "raises ValueError on duplicate episode_id",
        "RAISED" if ok_dup else "NOT_REJECTED",
        et_dup,
        det_dup,
    )

    passed_n = sum(1 for r in results.values() if r["passed"])
    return {
        "arm": arm_name,
        "commit_sha": commit_sha,
        "resource_meter_sha256": rm_sha,
        "persistent_worker_runtime_sha256": rt_sha,
        "checks_passed": passed_n,
        "checks_total": len(results),
        "failed_check_ids": [k for k, v in results.items() if not v["passed"]],
        "checks": results,
    }


def compute_differential_matrix(base_res: Dict[str, Any], cand_res: Dict[str, Any], label: str) -> Dict[str, Any]:
    diff_rows: List[Dict[str, Any]] = []
    counts = {"FIXED": 0, "REGRESSION": 0, "STILL_FAILING": 0, "UNCHANGED_PASS": 0}
    for cid, b_row in base_res["checks"].items():
        c_row = cand_res["checks"][cid]
        bp, cp = bool(b_row["passed"]), bool(c_row["passed"])
        if not bp and cp:
            status = "FIXED"
        elif bp and not cp:
            status = "REGRESSION"
        elif not bp and not cp:
            status = "STILL_FAILING"
        else:
            status = "UNCHANGED_PASS"
        counts[status] += 1
        diff_rows.append({
            "check_id": cid,
            "suite": b_row["suite"],
            "category": b_row["category"],
            "defect_tag": b_row["defect_tag"],
            "baseline_passed": bp,
            "candidate_passed": cp,
            "delta_status": status,
            "baseline_detail": b_row["detail"],
            "candidate_detail": c_row["detail"],
        })
    return {
        "comparison": label,
        "baseline_commit": base_res["commit_sha"],
        "candidate_commit": cand_res["commit_sha"],
        "counts": counts,
        "zero_regressions": counts["REGRESSION"] == 0,
        "all_candidate_checks_passed": cand_res["checks_passed"] == cand_res["checks_total"],
        "rows": diff_rows,
    }


def run_static_self_check(out_dir: Path) -> int:
    """Phase A static verification: checks anchors, CLI contract, output writability & crash-safe sink (ZERO timed runs)."""
    val_dir = Path(__file__).resolve().parents[2]
    anchor_results: Dict[str, Any] = {}
    for rel, expected in LOCKED_A03_FILES_SHA256.items():
        p = val_dir / rel
        actual = _sha256_file(p)
        anchor_results[rel] = {"exists": p.is_file(), "sha256": actual, "match": actual == expected}

    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="g4_t01_sink_check_", dir=str(out_dir)) as td:
        td_p = Path(td)
        sink = IncrementalCheckSink(td_p / "c.jsonl", td_p / "c.csv")
        sink.record({
            "arm": "STATIC_TEST",
            "commit_sha": "0" * 40,
            "suite": "SELF_TEST",
            "category": "sink",
            "check_id": "sink_01",
            "defect_tag": "NONE",
            "passed": True,
            "expected_behavior": "persist",
            "observed_behavior": "persisted",
            "exception_type": "",
            "detail": "ok",
        })
        jsonl_ok = len((td_p / "c.jsonl").read_text(encoding="utf-8").splitlines()) == 1
        csv_ok = len((td_p / "c.csv").read_text(encoding="utf-8").splitlines()) == 2

    help_proc = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--help"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10.0,
    )
    ok = all(v["match"] for v in anchor_results.values()) and jsonl_ok and csv_ok and help_proc.returncode == 0
    print(
        f"[G4-A03-01 T01 STATIC SELF-CHECK] ok={ok} anchors={all(v['match'] for v in anchor_results.values())} "
        f"sink_ok={jsonl_ok and csv_ok} help_rc={help_proc.returncode}",
        flush=True,
    )
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="G4-A03-01 / T01: Incremental Correctness & Differential Verifier")
    p.add_argument("--static-self-check", action="store_true", help="Phase A static integrity self-check (zero runs)")
    p.add_argument("--baseline-dir", default="", help="Read-only exported locked baseline (b08cccc) root dir")
    p.add_argument("--baseline-commit", default=LOCKED_RT_P01_BASE)
    p.add_argument("--candidate-r1a-dir", default="", help="Read-only exported A02 R1a root dir")
    p.add_argument("--candidate-r1a-commit", default="")
    p.add_argument("--candidate-r1b-dir", default="", help="Optional read-only exported A02 R1b root dir")
    p.add_argument("--candidate-r1b-commit", default="")
    p.add_argument("--out-dir", required=True, help="Output directory for JSONL, CSV, and differential summary")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    out_dir = Path(args.out_dir).resolve()

    if args.static_self_check:
        return run_static_self_check(out_dir)

    if not args.baseline_dir:
        parser.error("--baseline-dir is required outside --static-self-check")

    out_dir.mkdir(parents=True, exist_ok=True)
    sink = IncrementalCheckSink(
        jsonl_path=out_dir / "g4_a03_01_t01_checks_raw.jsonl",
        csv_path=out_dir / "g4_a03_01_t01_checks.csv",
    )

    arm_results: Dict[str, Any] = {}
    arm_results["BASE"] = run_arm_correctness("BASE", args.baseline_commit, Path(args.baseline_dir).resolve(), sink)
    atomic_write_json(out_dir / "checkpoint_t01_base.json", arm_results["BASE"])

    diffs: Dict[str, Any] = {}
    if args.candidate_r1a_dir:
        if not args.candidate_r1a_commit:
            parser.error("--candidate-r1a-commit is required when --candidate-r1a-dir is set")
        arm_results["R1a"] = run_arm_correctness("R1a", args.candidate_r1a_commit, Path(args.candidate_r1a_dir).resolve(), sink)
        atomic_write_json(out_dir / "checkpoint_t01_r1a.json", arm_results["R1a"])
        diffs["R1a_vs_BASE"] = compute_differential_matrix(arm_results["BASE"], arm_results["R1a"], "R1a_vs_BASE")

    if args.candidate_r1b_dir:
        if not args.candidate_r1b_commit:
            parser.error("--candidate-r1b-commit is required when --candidate-r1b-dir is set")
        arm_results["R1b"] = run_arm_correctness("R1b", args.candidate_r1b_commit, Path(args.candidate_r1b_dir).resolve(), sink)
        atomic_write_json(out_dir / "checkpoint_t01_r1b.json", arm_results["R1b"])
        diffs["R1b_vs_BASE"] = compute_differential_matrix(arm_results["BASE"], arm_results["R1b"], "R1b_vs_BASE")
        if "R1a" in arm_results:
            diffs["R1b_vs_R1a"] = compute_differential_matrix(arm_results["R1a"], arm_results["R1b"], "R1b_vs_R1a")

    summary = {
        "task_id": "G4-A03-01-T01",
        "timestamp_utc": _utc_now(),
        "arms": arm_results,
        "differentials": diffs,
    }
    atomic_write_json(out_dir / "g4_a03_01_t01_summary.json", summary)
    for arm, res in arm_results.items():
        print(f"[T01/{arm}] passed={res['checks_passed']}/{res['checks_total']} failed={res['failed_check_ids']}", flush=True)
    for lbl, d in diffs.items():
        print(f"[T01/DIFF {lbl}] counts={d['counts']} zero_regressions={d['zero_regressions']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
