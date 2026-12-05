"""PROJECT Ω — G4-R2 / A02 (R2a): Differential Verification Reusing A03 Phase B Frozen 37 Checks + SUPP-01..03.

Directly loads A03's locked Phase B verification scripts from commit
`0213ec07bd6630798fe1cce12bcf9d762b8fd75c` (exported read-only to a scratch dir, never copied or altered)
and runs them differentially against:
  - Locked R1b baseline (`rounds/gen21-r3/metering/g4_r1/rt_p01_candidate/persistent_worker_runtime.py`)
  - G4-R2 R2a candidate (`rounds/gen21-r3/metering/g4_r2/rt_p01_candidate/persistent_worker_runtime.py`)

Also verifies:
  - F01–F06 additional state-machine, bidirectional-conservation, and PARTIAL/COMPLETE/UNAVAILABLE edge cases.
  - Live PersistentCgroupWorkerRuntime partial-before-close -> complete-after-close transition.
  - Zero regression on v1.1 CWD-025 (4/4) via A03's frozen checks.
"""

from __future__ import annotations

import copy
import dataclasses
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Tuple

TESTS_DIR = Path(__file__).resolve().parent
G4_R2_DIR = TESTS_DIR.parent
METERING_DIR = G4_R2_DIR.parent
REPO_ROOT = METERING_DIR.parent.parent.parent

A03_COMMIT = "0213ec07bd6630798fe1cce12bcf9d762b8fd75c"
A03_EXPORT_BLOBS = (
    ("verify_g4_a03_01_correctness.py", "rounds/gen21-r3/validation/g4_a03_01/src/verify_g4_a03_01_correctness.py"),
    ("g4_phase_b_adapter.py", "rounds/gen21-r3/validation/g4_a03_01/phase_b/src/g4_phase_b_adapter.py"),
    ("run_phase_b01_correctness.py", "rounds/gen21-r3/validation/g4_a03_01/phase_b/src/run_phase_b01_correctness.py"),
)


def _export_a03_scripts(dst: Path) -> Tuple[Path, Path]:
    dst.mkdir(parents=True, exist_ok=True)
    exported: Dict[str, Path] = {}
    for fname, relpath in A03_EXPORT_BLOBS:
        blob = f"{A03_COMMIT}:{relpath}"
        data = subprocess.check_output(["git", "show", blob], cwd=str(REPO_ROOT))
        p = dst / fname
        p.write_bytes(data)
        exported[fname] = p
    return exported["verify_g4_a03_01_correctness.py"], exported["run_phase_b01_correctness.py"]


def _load_mod(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _expect_raises(fn: Callable[[], Any], exc_types: Tuple[type, ...], label: str) -> str:
    try:
        res = fn()
    except exc_types as exc:
        return f"{type(exc).__name__}: {exc}"
    raise AssertionError(f"Expected {exc_types} for {label}, but call returned {res!r}")


class _ListSink:
    def __init__(self) -> None:
        self.rows = []

    def record(self, row: Dict[str, Any]) -> None:
        self.rows.append(row)


def _run_a03_supp_01_02_03(rt_mod: Any, a03_helpers: Any) -> Dict[str, Dict[str, Any]]:
    """Run exact SUPP-01, SUPP-02, SUPP-03 counterexamples from A03 Phase B run_phase_b01_correctness.py."""
    r_valid = a03_helpers._make_valid_rt_p01_record(rt_mod, episode_id="supp_ep_0", measured_cpu_ns=1)

    # SUPP-01: Orphan CLEAN_RETIRE without preceding spawn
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
    ok1, et1, det1 = a03_helpers._expect_raises(
        lambda: rt_mod.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_orphan_retire),
        (ValueError,),
    )

    # SUPP-02: Omitted episodes (1 ns submitted vs 1,000,000 ns in lifecycle)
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
    ok2, et2, det2 = a03_helpers._expect_raises(
        lambda: rt_mod.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_omitted_eps),
        (ValueError,),
    )

    # SUPP-03: Incomplete ledger must NOT be labeled full-lifecycle valid
    res_none = rt_mod.aggregate_rt_p01_records([r_valid], runtime_lifecycle=None)
    none_labeled_full = (
        res_none.get("amortization_basis") == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
        or res_none.get("full_lifecycle_amortization_valid") is True
    )
    try:
        res_omitted = rt_mod.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_omitted_eps)
        omitted_labeled_full = (
            res_omitted.get("amortization_basis") == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
            or res_omitted.get("full_lifecycle_amortization_valid") is True
        )
    except ValueError:
        omitted_labeled_full = False

    lc_unret = {
        k: v
        for k, v in a03_helpers._make_valid_lifecycle_dict(spawns=2, retires=1, all_ok=True).items()
        if k != "events"
    }
    try:
        res_unret = rt_mod.aggregate_rt_p01_records([r_valid], runtime_lifecycle=lc_unret)
        unret_labeled_full = (
            res_unret.get("amortization_basis") == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
            or res_unret.get("full_lifecycle_amortization_valid") is True
        )
    except ValueError:
        unret_labeled_full = False

    ok3 = (not none_labeled_full) and (not omitted_labeled_full) and (not unret_labeled_full)
    return {
        "SUPP-01": {"passed": ok1, "exc": et1, "detail": det1},
        "SUPP-02": {"passed": ok2, "exc": et2, "detail": det2},
        "SUPP-03": {
            "passed": ok3,
            "none_labeled_full": none_labeled_full,
            "omitted_eps_labeled_full": omitted_labeled_full,
            "unretired_worker_labeled_full": unret_labeled_full,
        },
    }


def _run_additional_f01_f06_edge_cases(rt_mod: Any, a03_helpers: Any) -> None:
    """Verify additional F01–F06 invariants beyond A03's frozen suite."""
    base_rt = a03_helpers._make_valid_rt_p01_record(rt_mod, episode_id="edge_0")

    # F01: hard_killed with non-None worker_children_rusage_delta_ns (both 0 and positive) rejected
    hk_base = a03_helpers._make_valid_rt_p01_record(rt_mod, hard_killed=True, outcome_class="TIMEOUT_KILLED")
    rt_mod.validate_record_conservation(hk_base)  # valid: None
    for bad_ru in (0, 5000):
        _expect_raises(
            lambda v=bad_ru: rt_mod.validate_record_conservation(
                dataclasses.replace(hk_base, worker_children_rusage_delta_ns=v)
            ),
            (ValueError,),
            f"F01:hard_killed_rusage={bad_ru}",
        )

    # F02: cold/warm mutual exclusivity, bool strictness, index consistency, reused spawn attr
    _expect_raises(
        lambda: rt_mod.validate_record_conservation(dataclasses.replace(base_rt, is_cold_start=True, worker_reused=True)),
        (ValueError,),
        "F02:both_true",
    )
    _expect_raises(
        lambda: rt_mod.validate_record_conservation(
            dataclasses.replace(base_rt, is_cold_start=False, worker_reused=False, worker_episode_index=0)
        ),
        (ValueError,),
        "F02:idx0_both_false",
    )
    _expect_raises(
        lambda: rt_mod.validate_record_conservation(
            dataclasses.replace(base_rt, is_cold_start=True, worker_reused=False, worker_episode_index=2)
        ),
        (ValueError,),
        "F02:idx2_cold",
    )
    _expect_raises(
        lambda: rt_mod.validate_record_conservation(
            dataclasses.replace(base_rt, is_cold_start=False, worker_reused=True, worker_episode_index=0)
        ),
        (ValueError,),
        "F02:idx0_warm",
    )
    _expect_raises(
        lambda: rt_mod.validate_record_conservation(
            dataclasses.replace(
                base_rt,
                is_cold_start=False,
                worker_reused=True,
                worker_episode_index=1,
                attributed_spawn_cpu_ns=100,
                episode_total_with_lifecycle_cpu_ns=base_rt.combined_cpu_ns + 100,
            )
        ),
        (ValueError,),
        "F02:warm_with_spawn_attr",
    )

    # F04: Out-of-order spawn-after-retire (RETIRED -> ACTIVE), duplicate retire, retires > spawns without events
    lc_spawn_after_retire = {
        "runtime_init_cpu_ns": 100_000,
        "total_worker_spawn_cpu_ns": 1_000_000,
        "total_worker_teardown_cpu_ns": 200_000,
        "total_worker_lifecycle_cpu_ns": 1_300_000,
        "worker_spawns_count": 2,
        "worker_retires_count": 1,
        "worker_kills_count": 0,
        "events": [
            {
                "event_type": "COLD_SPAWN",
                "worker_instance_id": "w_fsm",
                "parent_cpu_ns": 200_000,
                "worker_pre_cgroup_cpu_ns": 100_000,
                "cgroup_cpu_ns": 200_000,
                "total_cpu_ns": 500_000,
                "wall_ns": 1_000_000,
            },
            {
                "event_type": "CLEAN_RETIRE",
                "worker_instance_id": "w_fsm",
                "parent_cpu_ns": 150_000,
                "worker_pre_cgroup_cpu_ns": 0,
                "cgroup_cpu_ns": 50_000,
                "total_cpu_ns": 200_000,
                "wall_ns": 500_000,
            },
            {
                "event_type": "RESPAWN",
                "worker_instance_id": "w_fsm",
                "parent_cpu_ns": 200_000,
                "worker_pre_cgroup_cpu_ns": 100_000,
                "cgroup_cpu_ns": 200_000,
                "total_cpu_ns": 500_000,
                "wall_ns": 1_000_000,
            },
        ],
    }
    _expect_raises(
        lambda: rt_mod.aggregate_rt_p01_records([], runtime_lifecycle=lc_spawn_after_retire),
        (ValueError,),
        "F04:spawn_after_retire",
    )

    # F04: Orphan retire with balanced counts (spawns=1 for w_A, retires=1 for w_B -> per-worker FSM catches UNBORN->RETIRED)
    lc_orphan_mismatch_wid = {
        "runtime_init_cpu_ns": 100_000,
        "total_worker_spawn_cpu_ns": 500_000,
        "total_worker_teardown_cpu_ns": 200_000,
        "total_worker_lifecycle_cpu_ns": 800_000,
        "worker_spawns_count": 1,
        "worker_retires_count": 1,
        "worker_kills_count": 0,
        "events": [
            {
                "event_type": "COLD_SPAWN",
                "worker_instance_id": "w_A",
                "parent_cpu_ns": 200_000,
                "worker_pre_cgroup_cpu_ns": 100_000,
                "cgroup_cpu_ns": 200_000,
                "total_cpu_ns": 500_000,
                "wall_ns": 1_000_000,
            },
            {
                "event_type": "CLEAN_RETIRE",
                "worker_instance_id": "w_B",
                "parent_cpu_ns": 150_000,
                "worker_pre_cgroup_cpu_ns": 0,
                "cgroup_cpu_ns": 50_000,
                "total_cpu_ns": 200_000,
                "wall_ns": 500_000,
            },
        ],
    }
    err_fsm = _expect_raises(
        lambda: rt_mod.aggregate_rt_p01_records([], runtime_lifecycle=lc_orphan_mismatch_wid),
        (ValueError,),
        "F04:orphan_retire_balanced_counts_fsm",
    )
    assert "orphan retire event" in err_fsm and "w_B" in err_fsm, f"Unexpected FSM error: {err_fsm}"

    lc_retires_gt_spawns = {
        "runtime_init_cpu_ns": 100_000,
        "total_worker_spawn_cpu_ns": 500_000,
        "total_worker_teardown_cpu_ns": 400_000,
        "total_worker_lifecycle_cpu_ns": 1_000_000,
        "worker_spawns_count": 1,
        "worker_retires_count": 2,
        "worker_kills_count": 0,
    }
    _expect_raises(
        lambda: rt_mod.aggregate_rt_p01_records([], runtime_lifecycle=lc_retires_gt_spawns),
        (ValueError,),
        "F04:retires_gt_spawns_no_events",
    )

    # F05: Bidirectional conservation (over-accounting, under-accounting, AND total omission records=[])
    lc_complete_1m = {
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
                "worker_instance_id": "w_bidir",
                "parent_cpu_ns": 200_000,
                "worker_pre_cgroup_cpu_ns": 100_000,
                "cgroup_cpu_ns": 200_000,
                "total_cpu_ns": 500_000,
                "wall_ns": 1_000_000,
            },
            {
                "event_type": "CLEAN_RETIRE",
                "worker_instance_id": "w_bidir",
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
    r_exact = dataclasses.replace(
        a03_helpers._make_valid_rt_p01_record(
            rt_mod,
            episode_id="bidir_exact",
            worker_episode_index=0,
            is_cold_start=True,
            worker_reused=False,
            measured_cpu_ns=1_000_000,
        ),
        worker_instance_id="w_bidir",
    )
    r_under = dataclasses.replace(
        a03_helpers._make_valid_rt_p01_record(
            rt_mod,
            episode_id="bidir_under",
            worker_episode_index=0,
            is_cold_start=True,
            worker_reused=False,
            measured_cpu_ns=999_999,
        ),
        worker_instance_id="w_bidir",
    )
    r_over = dataclasses.replace(
        a03_helpers._make_valid_rt_p01_record(
            rt_mod,
            episode_id="bidir_over",
            worker_episode_index=0,
            is_cold_start=True,
            worker_reused=False,
            measured_cpu_ns=1_000_001,
        ),
        worker_instance_id="w_bidir",
    )
    r_unknown_wid = dataclasses.replace(
        a03_helpers._make_valid_rt_p01_record(
            rt_mod,
            episode_id="bidir_unknown",
            worker_episode_index=0,
            is_cold_start=True,
            worker_reused=False,
            measured_cpu_ns=1_000_000,
        ),
        worker_instance_id="w_ghost",
    )
    agg_exact = rt_mod.aggregate_rt_p01_records([r_exact], runtime_lifecycle=lc_complete_1m)
    assert agg_exact["lifecycle_completeness_status"] == "COMPLETE"
    assert agg_exact["full_lifecycle_amortization_valid"] is True
    assert agg_exact["amortization_basis"] == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"

    _expect_raises(lambda: rt_mod.aggregate_rt_p01_records([r_under], runtime_lifecycle=lc_complete_1m), (ValueError,), "F05:under")
    _expect_raises(lambda: rt_mod.aggregate_rt_p01_records([r_over], runtime_lifecycle=lc_complete_1m), (ValueError,), "F05:over")
    _expect_raises(lambda: rt_mod.aggregate_rt_p01_records([], runtime_lifecycle=lc_complete_1m), (ValueError,), "F05:total_omission")
    _expect_raises(
        lambda: rt_mod.aggregate_rt_p01_records([r_exact, r_unknown_wid], runtime_lifecycle=lc_complete_1m),
        (ValueError,),
        "F05:unknown_worker_id",
    )

    # F03 & F06: Live unclosed runtime emits legitimate PARTIAL stats -> after close() transitions to COMPLETE
    b8 = rt_mod.EpisodeBudgetSpec(max_cpu_ms=50.0, max_wall_ms=100.0, max_output_bytes=64)
    led = rt_mod.RtP01Ledger(run_label="live_partial_to_complete", learn_calib_cpu_ms=0.0)
    runtime = rt_mod.PersistentCgroupWorkerRuntime(pin_same_cpu=True)
    try:
        r0 = runtime.run_probe("FAST_OK", b8, episode_id="live_p0", expected_output="42\n")
        led.record(r0)

        # Before close(): worker is still active -> PARTIAL, NOT vacuously conserved, NO full-lifecycle amortization
        lc_partial = runtime.lifecycle_summary()
        assert lc_partial["lifecycle_completeness_status"] == "PARTIAL"
        assert lc_partial["unretired_workers_count"] == 1
        assert lc_partial["worker_lifetime_conservation_all_ok"] is False

        sum_partial = led.summarize(runtime_lifecycle=lc_partial)
        gp = sum_partial["global_all_episodes"]
        assert gp["lifecycle_completeness_status"] == "PARTIAL"
        assert gp["lifecycle_cost_status"] == "PARTIAL_UNRETIRED_WORKERS"
        assert gp["full_lifecycle_amortization_valid"] is False
        assert gp["amortization_valid"] is False
        assert gp["amortized_full_lifecycle_cpu_ms_per_episode"] is None
        assert gp["amortized_cpu_ms_per_episode"] is None
        assert gp["amortization_basis"] == "PARTIAL_LIFECYCLE_EPISODE_ONLY_AVAILABLE"
        assert gp["amortized_episode_combined_only_ms_per_episode"] is not None
        assert sum_partial["conservation_check"]["worker_lifetime_conserved"] is False
        assert sum_partial["conservation_check"]["all_conserved"] is False
        assert sum_partial["conservation_check"]["full_lifecycle_conserved"] is False
    finally:
        runtime.close()

    # After close(): worker retired -> COMPLETE, fully conserved, full-lifecycle amortization valid
    lc_complete = runtime.lifecycle_summary()
    assert lc_complete["lifecycle_completeness_status"] == "COMPLETE"
    assert lc_complete["unretired_workers_count"] == 0
    assert lc_complete["worker_lifetime_conservation_all_ok"] is True

    sum_complete = led.summarize(runtime_lifecycle=lc_complete)
    gc = sum_complete["global_all_episodes"]
    assert gc["lifecycle_completeness_status"] == "COMPLETE"
    assert gc["lifecycle_cost_status"] == "MEASURED"
    assert gc["full_lifecycle_amortization_valid"] is True
    assert gc["amortization_valid"] is True
    assert gc["amortized_full_lifecycle_cpu_ms_per_episode"] is not None
    assert gc["amortization_basis"] == "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
    assert sum_complete["conservation_check"]["worker_lifetime_conserved"] is True
    assert sum_complete["conservation_check"]["all_conserved"] is True
    assert sum_complete["conservation_check"]["full_lifecycle_conserved"] is True

    # UNAVAILABLE status when runtime_lifecycle=None
    sum_unavail = led.summarize(runtime_lifecycle=None)
    gu = sum_unavail["global_all_episodes"]
    assert gu["lifecycle_completeness_status"] == "UNAVAILABLE"
    assert gu["full_lifecycle_amortization_valid"] is False
    assert gu["amortized_full_lifecycle_cpu_ms_per_episode"] is None
    assert sum_unavail["conservation_check"]["full_lifecycle_conserved"] is False
    assert sum_unavail["conservation_check"]["lifecycle_completeness_status"] == "UNAVAILABLE"

    # N=0 with PARTIAL lifecycle -> EMPTY_BATCH_NO_VALID_ESTIMATE and all rates None
    lc_n0_partial = {
        "runtime_init_cpu_ns": 100_000,
        "total_worker_spawn_cpu_ns": 500_000,
        "total_worker_teardown_cpu_ns": 0,
        "total_worker_lifecycle_cpu_ns": 600_000,
        "worker_spawns_count": 1,
        "worker_retires_count": 0,
    }
    agg_n0_p = rt_mod.aggregate_rt_p01_records([], runtime_lifecycle=lc_n0_partial, learn_calib_cpu_ms=10.0)
    assert agg_n0_p["lifecycle_completeness_status"] == "PARTIAL"
    assert agg_n0_p["amortization_valid"] is False
    assert agg_n0_p["full_lifecycle_amortization_valid"] is False
    assert agg_n0_p["amortization_basis"] == "EMPTY_BATCH_NO_VALID_ESTIMATE"
    assert agg_n0_p["amortized_cpu_ms_per_episode"] is None


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="g4_r2a_a03_ro_") as td:
        a03_dir = Path(td)
        helper_p, b01_p = _export_a03_scripts(a03_dir)
        sys.path.insert(0, str(a03_dir))
        a03_adapter = _load_mod("g4_phase_b_adapter", a03_dir / "g4_phase_b_adapter.py")
        a03_helpers = _load_mod("verify_g4_a03_01_correctness", helper_p)
        a03_b01 = _load_mod("run_phase_b01_correctness", b01_p)

        v11_cand_rel = "rounds/gen21-r3/metering/g4_r1/v1_1_candidate/resource_meter_r3.py"
        doc_cand_rel = "rounds/gen21-r3/metering/g4_r1/v1_1_candidate/METERING_INTERFACE.md"
        r1b_rt_rel = "rounds/gen21-r3/metering/g4_r1/rt_p01_candidate/persistent_worker_runtime.py"
        r2a_rt_rel = "rounds/gen21-r3/metering/g4_r2/rt_p01_candidate/persistent_worker_runtime.py"

        def _arm_lock(csha: str, rt_rel: str) -> Dict[str, Any]:
            v11_p = REPO_ROOT / v11_cand_rel
            rt_p = REPO_ROOT / rt_rel
            return {
                "commit_sha": csha,
                "v1_1_relpath": v11_cand_rel,
                "v1_1_git_blob": a03_adapter.compute_git_blob_sha1(v11_p),
                "v1_1_sha256": a03_adapter.compute_sha256(v11_p),
                "doc_relpath": doc_cand_rel,
                "rt_p01_relpath": rt_rel,
                "rt_p01_git_blob": a03_adapter.compute_git_blob_sha1(rt_p),
                "rt_p01_sha256": a03_adapter.compute_sha256(rt_p),
            }

        lock_data = {
            "arms": {
                "R1b_LOCKED": _arm_lock("bec65b8b79b445bbbd04109f073ab7a986960478", r1b_rt_rel),
                "R2a_CANDIDATE": _arm_lock("WORKING_TREE_R2a", r2a_rt_rel),
            }
        }

        sink_r1b = _ListSink()
        res_r1b = a03_b01.run_frozen_37_checks_for_arm("R1b_LOCKED", REPO_ROOT, lock_data, sink_r1b)
        sink_r2a = _ListSink()
        res_r2a = a03_b01.run_frozen_37_checks_for_arm("R2a_CANDIDATE", REPO_ROOT, lock_data, sink_r2a)

        rt_r1b = _load_mod("r1b_rt_for_supp", REPO_ROOT / r1b_rt_rel)
        rt_r2a = _load_mod("r2a_rt_for_supp", REPO_ROOT / r2a_rt_rel)
        supp_r1b = _run_a03_supp_01_02_03(rt_r1b, a03_helpers)
        supp_r2a = _run_a03_supp_01_02_03(rt_r2a, a03_helpers)

        _run_additional_f01_f06_edge_cases(rt_r2a, a03_helpers)

        summary = {
            "a03_script_commit": A03_COMMIT,
            "R1b_LOCKED": {
                "frozen_37_passed": res_r1b["checks_passed"],
                "frozen_37_total": res_r1b["checks_total"],
                "frozen_37_failed": res_r1b["failed_check_ids"],
                "supp_01_02_03": supp_r1b,
            },
            "R2a_CANDIDATE": {
                "frozen_37_passed": res_r2a["checks_passed"],
                "frozen_37_total": res_r2a["checks_total"],
                "frozen_37_failed": res_r2a["failed_check_ids"],
                "supp_01_02_03": supp_r2a,
            },
        }
        print(json.dumps(summary, indent=2))

        # Differential assertions: R1b fails exactly F01/F02/F03 + SUPP-01/02/03; R2a passes ALL!
        assert res_r1b["checks_passed"] == 34 and res_r1b["checks_total"] == 37, (
            f"Expected locked R1b to score 34/37, got {res_r1b['checks_passed']}/{res_r1b['checks_total']}"
        )
        assert set(res_r1b["failed_check_ids"]) == {
            "rt_hardkill_zero_fill_rusage",
            "rt_cold_and_warm_both_true",
            "rt_unretired_worker_not_vacuously_conserved",
        }, f"Unexpected R1b failures: {res_r1b['failed_check_ids']}"
        assert all(supp_r1b[k]["passed"] is False for k in ("SUPP-01", "SUPP-02", "SUPP-03")), (
            f"Expected locked R1b to fail SUPP-01..03, got {supp_r1b}"
        )

        assert res_r2a["checks_passed"] == 37 and res_r2a["checks_total"] == 37, (
            f"R2a failed frozen checks: {res_r2a['failed_check_ids']}"
        )
        assert all(supp_r2a[k]["passed"] is True for k in ("SUPP-01", "SUPP-02", "SUPP-03")), (
            f"R2a failed SUPP-01..03: {supp_r2a}"
        )
        print("[PASS] R2a differential verification: R1b 34/37 + SUPP 0/3 -> R2a 37/37 + SUPP-01/02/03 3/3 + edge cases PASS")


if __name__ == "__main__":
    main()
