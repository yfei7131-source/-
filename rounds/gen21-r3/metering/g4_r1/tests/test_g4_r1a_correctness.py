"""PROJECT Ω / G4-A02-01 (R1a) — Non-Timed Deterministic Correctness & Counterexample Verification Suite.

Verifies:
1. CWD-013: Original v1.1 METERING_INTERFACE.md fails (doc drift IN_PROCESS_SELF_CPU_NS vs code
   IN_PROCESS_EXTERNAL_CLOCK); R1a candidate doc matches live code verbatim with zero semantic drift.
2. CWD-025: Original v1.1 aggregate_records() fails on 4/4 IC01-D-R1 malformed record counterexamples
   (broken_conservation, bool_as_int, negative_int, cpu_is_estimated=True); R1a candidate rejects 4/4
   plus invalid learn_calib_cpu_ms on both aggregate_records() and FullPopulationLedger().
3. RT-P01 R1a: Original aggregate_rt_p01_records() fails on invalid learn_calib_cpu_ms, bool/float/str/
   negative/unconserved/mismatched/duplicated/double-counted runtime_lifecycle, and zero-fills
   runtime_lifecycle=None; R1a candidate rejects all invalid inputs, cleanly distinguishes explicit
   zero cost vs unknown cost (None) vs missing required fields, and preserves N=0 & valid compatibility.
"""

from __future__ import annotations

import copy
import dataclasses
import importlib.util
import sys
from pathlib import Path
from typing import Any, Callable, Tuple

TESTS_DIR = Path(__file__).resolve().parent
G4_R1_DIR = TESTS_DIR.parent
METERING_DIR = G4_R1_DIR.parent


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _expect_raises(fn: Callable[[], Any], exc_types: Tuple[type, ...], label: str) -> None:
    try:
        res = fn()
    except exc_types:
        return
    raise AssertionError(f"Expected {exc_types} on {label}, but call returned {res!r}")


def _expect_no_raise(fn: Callable[[], Any], label: str) -> Any:
    try:
        return fn()
    except Exception as e:
        raise AssertionError(f"Expected original anchor to silently accept counterexample {label}, got {type(e).__name__}: {e}") from e


def test_01_cwd013_doc_code_alignment(orig_v11: Any, cand_v11: Any) -> None:
    orig_doc = (METERING_DIR / "METERING_INTERFACE.md").read_text(encoding="utf-8")
    cand_doc = (G4_R1_DIR / "v1_1_candidate" / "METERING_INTERFACE.md").read_text(encoding="utf-8")

    # Live code value check on both original and R1a candidate (zero semantic drift)
    bud = cand_v11.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=12.0, max_output_bytes=64)
    rec_orig = orig_v11.meter_in_process(
        lambda: {"output": "42\n", "channel": "NORMAL"},
        orig_v11.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=12.0, max_output_bytes=64),
        episode_id="cwd013_orig",
        category="cwd013",
        expected_output="42\n",
    )
    rec_cand = cand_v11.meter_in_process(
        lambda: {"output": "42\n", "channel": "NORMAL"},
        bud,
        episode_id="cwd013_cand",
        category="cwd013",
        expected_output="42\n",
    )
    assert rec_orig.live_control_basis == "IN_PROCESS_EXTERNAL_CLOCK"
    assert rec_cand.live_control_basis == "IN_PROCESS_EXTERNAL_CLOCK"

    # Historical counterexample: original doc has drifted string & lacks actual code string
    assert "`\"IN_PROCESS_SELF_CPU_NS\"`" in orig_doc, "Expected CWD-013 drift in original METERING_INTERFACE.md"
    assert "`\"IN_PROCESS_EXTERNAL_CLOCK\"`" not in orig_doc

    # R1a candidate doc: exact match to live code string
    assert "`\"IN_PROCESS_SELF_CPU_NS\"`" not in cand_doc
    assert "`\"IN_PROCESS_EXTERNAL_CLOCK\"`" in cand_doc
    print("[PASS] test_01_cwd013_doc_code_alignment (orig doc FAIL verified, R1a doc PASS, runtime semantics unchanged)")


def test_02_cwd025_v11_aggregate_records_validation(orig_v11: Any, cand_v11: Any) -> None:
    # Build one valid IN_PROCESS record for each module
    def _make_valid(mod: Any) -> Any:
        return mod.meter_in_process(
            lambda: {"output": "42\n", "channel": "NORMAL"},
            mod.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=12.0, max_output_bytes=64),
            episode_id="cwd025_valid",
            category="cwd025",
            expected_output="42\n",
        )

    valid_orig = _make_valid(orig_v11)
    valid_cand = _make_valid(cand_v11)

    def _corruptors(base: Any):
        c1 = dataclasses.replace(base, combined_cpu_ns=base.measured_cpu_ns + 1)
        c2 = dataclasses.replace(base, measured_cpu_ns=True)  # bool masquerading as int
        c3 = dataclasses.replace(base, measured_cpu_ns=-5)
        c4 = dataclasses.replace(base, cpu_is_estimated=True)
        return [
            ("broken_conservation", c1),
            ("bool_as_int", c2),
            ("negative_int", c3),
            ("cpu_is_estimated_true", c4),
        ]

    # 1. Prove original v1.1 FAILS (silently accepts 4/4 IC01-D-R1 counterexamples)
    for label, bad in _corruptors(valid_orig):
        _expect_no_raise(lambda b=bad: orig_v11.aggregate_records([b]), f"orig_v11:{label}")

    # 2. Prove R1a v1.1 candidate REJECTS 4/4 counterexamples
    for label, bad in _corruptors(valid_cand):
        _expect_raises(lambda b=bad: cand_v11.aggregate_records([b]), (ValueError,), f"cand_v11:{label}")

    # 3. Missing-field object rejected on candidate
    class _MissingFieldObj:
        pass
    _expect_raises(lambda: cand_v11.aggregate_records([_MissingFieldObj()]), (AttributeError, ValueError), "cand_v11:missing_field")

    # 4. Invalid learn_calib_cpu_ms rejected on BOTH aggregate_records and FullPopulationLedger
    for bad_l in (True, False, -1.0, float("nan"), float("inf"), float("-inf"), "1.0", None):
        _expect_raises(
            lambda v=bad_l: cand_v11.aggregate_records([], learn_calib_cpu_ms=v),
            (ValueError,),
            f"cand_v11:agg_learn={bad_l!r}",
        )
        _expect_raises(
            lambda v=bad_l: cand_v11.FullPopulationLedger(learn_calib_cpu_ms=v),
            (ValueError,),
            f"cand_v11:ledger_learn={bad_l!r}",
        )
    # Historical counterexample: original FullPopulationLedger silently coerced bool True -> 1.0
    orig_led_bool = _expect_no_raise(lambda: orig_v11.FullPopulationLedger(learn_calib_cpu_ms=True), "orig_v11:ledger_bool")
    assert orig_led_bool.learn_calib_cpu_ms == 1.0

    # 5. Valid inputs & N=0 empty batch remain 100% contract-compatible
    agg_empty = cand_v11.aggregate_records([], learn_calib_cpu_ms=64.8)
    assert agg_empty["total_episodes"] == 0
    assert agg_empty["amortization_valid"] is False
    assert agg_empty["amortized_cpu_ms_per_episode"] is None
    assert agg_empty["mean_measured_cpu_ms"] is None
    assert agg_empty["learn_calib_cpu_ns"] == 64_800_000

    agg_ok = cand_v11.aggregate_records([valid_cand], learn_calib_cpu_ms=0.0)
    assert agg_ok["total_episodes"] == 1
    assert agg_ok["amortization_valid"] is True
    assert agg_ok["total_combined_cpu_ns"] == valid_cand.combined_cpu_ns
    print("[PASS] test_02_cwd025_v11_aggregate_records_validation (4/4 orig FAIL -> 4/4 R1a PASS + learn/ledger hardened)")


def test_03_rt_p01_r1a_learn_and_lifecycle_validation(orig_rt: Any, cand_rt: Any) -> None:
    # Run 2 clean real episodes (generous non-timed budget) + 1 killed episode
    b_clean = cand_rt.EpisodeBudgetSpec(max_cpu_ms=50.0, max_wall_ms=100.0, max_output_bytes=64)
    b_kill = cand_rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0, max_output_bytes=64)

    with cand_rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        r0 = runtime.run_probe("FAST_OK", b_clean, episode_id="rt_r0", expected_output="42\n")
        r1 = runtime.run_probe("FAST_OK", b_clean, episode_id="rt_r1", expected_output="42\n")
        r2 = runtime.run_probe("INFINITE_CPU", b_kill, episode_id="rt_r2")
    lc_valid = runtime.lifecycle_summary()
    recs_valid = [r0, r1, r2]
    assert r0.outcome_class == "CORRECT" and r1.outcome_class == "CORRECT" and r2.hard_killed is True, (
        f"Unexpected baseline episodes: r0={r0.outcome_class}/{r0.termination_reason}, "
        f"r1={r1.outcome_class}/{r1.termination_reason}, r2={r2.outcome_class}/{r2.termination_reason}"
    )

    # Build matching original records for counterexample reproduction against locked original RT-P01
    with orig_rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as o_rt:
        or0 = o_rt.run_probe("FAST_OK", orig_rt.EpisodeBudgetSpec(max_cpu_ms=50.0, max_wall_ms=100.0), episode_id="orig_r0", expected_output="42\n")
    olc_valid = o_rt.lifecycle_summary()

    # A. Prove ORIGINAL RT-P01 silently failed on key counterexamples
    _expect_no_raise(lambda: orig_rt.aggregate_rt_p01_records([or0], runtime_lifecycle=olc_valid, learn_calib_cpu_ms=-5.0), "orig_rt:neg_learn")
    _expect_no_raise(lambda: orig_rt.aggregate_rt_p01_records([or0], runtime_lifecycle=olc_valid, learn_calib_cpu_ms=float("nan")), "orig_rt:nan_learn")
    _expect_no_raise(lambda: orig_rt.aggregate_rt_p01_records([or0], runtime_lifecycle=olc_valid, learn_calib_cpu_ms=True), "orig_rt:bool_learn")
    orig_bad_lc = copy.deepcopy(olc_valid)
    orig_bad_lc["runtime_init_cpu_ns"] = True  # bool coerced by int()
    orig_bad_lc["total_worker_lifecycle_cpu_ns"] = 999_999_999  # broken conservation
    _expect_no_raise(lambda: orig_rt.aggregate_rt_p01_records([or0], runtime_lifecycle=orig_bad_lc), "orig_rt:bool_and_unconserved_lc")
    orig_none_lc = orig_rt.aggregate_rt_p01_records([or0], runtime_lifecycle=None)
    assert orig_none_lc["total_worker_lifecycle_cpu_ns"] == 0, "Expected original RT-P01 to silently zero-fill runtime_lifecycle=None"

    # B. R1a RT-P01 candidate rejects ALL invalid learn_calib_cpu_ms
    for bad_l in (True, False, -0.001, -5, float("nan"), float("inf"), float("-inf"), "64.8", None):
        _expect_raises(
            lambda v=bad_l: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=lc_valid, learn_calib_cpu_ms=v),
            (ValueError,),
            f"cand_rt:agg_learn={bad_l!r}",
        )
        _expect_raises(
            lambda v=bad_l: cand_rt.RtP01Ledger(learn_calib_cpu_ms=v),
            (ValueError,),
            f"cand_rt:ledger_learn={bad_l!r}",
        )

    # C. R1a RT-P01 candidate rejects ALL invalid runtime_lifecycle shapes/types/conservation/events/duplicates
    for bad_type in ([], 0, "dict", True, 1.5):
        _expect_raises(
            lambda v=bad_type: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=v),
            (ValueError,),
            f"cand_rt:lc_type={bad_type!r}",
        )

    # Missing each of the 4 required keys inside provided dict
    for req_k in ("runtime_init_cpu_ns", "total_worker_spawn_cpu_ns", "total_worker_teardown_cpu_ns", "total_worker_lifecycle_cpu_ns"):
        m = copy.deepcopy(lc_valid)
        del m[req_k]
        _expect_raises(lambda d=m: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=d), (ValueError,), f"missing_{req_k}")

    # Illegal field values: bool, float, str, negative, None, NaN, Inf
    for bad_val in (True, False, 1.0, 1.5, "100", -1, None, float("nan"), float("inf")):
        m = copy.deepcopy(lc_valid)
        m["runtime_init_cpu_ns"] = bad_val
        _expect_raises(lambda d=m: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=d), (ValueError,), f"bad_val_{bad_val!r}")

    # Broken lifecycle total conservation (total != init + spawn + teardown)
    m_uncons = copy.deepcopy(lc_valid)
    m_uncons["total_worker_lifecycle_cpu_ns"] += 1
    _expect_raises(lambda: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=m_uncons), (ValueError,), "lc_sum_mismatch")

    # worker_lifetime_conservation_all_ok = False or non-bool
    for bad_flag in (False, 1, "True", None):
        m_flag = copy.deepcopy(lc_valid)
        m_flag["worker_lifetime_conservation_all_ok"] = bad_flag
        _expect_raises(lambda d=m_flag: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=d), (ValueError,), f"flag_{bad_flag!r}")

    # Event-vs-summary mismatch (tamper spawn event total_cpu_ns)
    m_ev_mis = copy.deepcopy(lc_valid)
    m_ev_mis["events"][0]["parent_cpu_ns"] += 10
    m_ev_mis["events"][0]["total_cpu_ns"] += 10
    _expect_raises(lambda: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=m_ev_mis), (ValueError,), "ev_vs_summary_mismatch")

    # Broken per-event conservation (total != parent + pre_cg + cgroup)
    m_ev_cons = copy.deepcopy(lc_valid)
    m_ev_cons["events"][0]["parent_cpu_ns"] += 1
    _expect_raises(lambda: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=m_ev_cons), (ValueError,), "ev_internal_conservation")

    # Duplicate spawn event for same worker_instance_id
    m_dup_ev = copy.deepcopy(lc_valid)
    m_dup_ev["events"].append(copy.deepcopy(m_dup_ev["events"][0]))
    m_dup_ev["total_worker_spawn_cpu_ns"] += m_dup_ev["events"][0]["total_cpu_ns"]
    m_dup_ev["total_worker_lifecycle_cpu_ns"] += m_dup_ev["events"][0]["total_cpu_ns"]
    m_dup_ev["worker_spawns_count"] += 1
    _expect_raises(lambda: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=m_dup_ev), (ValueError,), "duplicate_spawn_event")

    # KILL_RETIRE double-counting risk (non-zero parent_cpu_ns on KILL_RETIRE)
    m_kill_dc = copy.deepcopy(lc_valid)
    kill_evs = [e for e in m_kill_dc["events"] if e["event_type"] == "KILL_RETIRE"]
    assert len(kill_evs) == 1
    kill_evs[0]["parent_cpu_ns"] = 500
    kill_evs[0]["total_cpu_ns"] += 500
    m_kill_dc["total_worker_teardown_cpu_ns"] += 500
    m_kill_dc["total_worker_lifecycle_cpu_ns"] += 500
    _expect_raises(lambda: cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=m_kill_dc), (ValueError,), "kill_retire_double_count")

    # Duplicate episode record in records (double-counting guard)
    _expect_raises(
        lambda: cand_rt.aggregate_rt_p01_records([r0, r0], runtime_lifecycle=lc_valid),
        (ValueError,),
        "duplicate_episode_record",
    )

    # Cross-ledger omission: records attribute more spawn CPU than lifecycle dict reports
    m_omit_spawn = {
        "runtime_init_cpu_ns": 0,
        "total_worker_spawn_cpu_ns": 0,
        "total_worker_teardown_cpu_ns": 0,
        "total_worker_lifecycle_cpu_ns": 0,
    }
    assert r0.attributed_spawn_cpu_ns > 0
    _expect_raises(
        lambda: cand_rt.aggregate_rt_p01_records([r0], runtime_lifecycle=m_omit_spawn),
        (ValueError,),
        "cross_ledger_spawn_omission",
    )

    # D. Clean 3-way distinction: Explicit Zero Cost vs Unknown Cost (None) vs Valid Full Cost & N=0
    # 1) Explicit zero lifecycle cost on warm-only record (attributed_spawn=0, attributed_teardown=0)
    agg_zero = cand_rt.aggregate_rt_p01_records([r1], runtime_lifecycle=m_omit_spawn, learn_calib_cpu_ms=0.0)
    assert agg_zero["lifecycle_cost_status"] == "MEASURED"
    assert agg_zero["runtime_init_cpu_ns"] == 0
    assert agg_zero["total_worker_lifecycle_cpu_ns"] == 0
    assert agg_zero["amortization_valid"] is True
    assert agg_zero["full_lifecycle_amortization_valid"] is True
    assert agg_zero["amortized_full_lifecycle_cpu_ms_per_episode"] == agg_zero["amortized_episode_combined_only_ms_per_episode"]

    # 2) Unknown/omitted lifecycle cost (runtime_lifecycle=None, N > 0) -> NEVER zero-filled!
    agg_unk = cand_rt.aggregate_rt_p01_records(recs_valid, runtime_lifecycle=None, learn_calib_cpu_ms=10.0)
    assert agg_unk["lifecycle_cost_status"] == "UNKNOWN_OMITTED"
    assert agg_unk["runtime_init_cpu_ns"] is None
    assert agg_unk["total_worker_spawn_cpu_ns"] is None
    assert agg_unk["total_worker_teardown_cpu_ns"] is None
    assert agg_unk["total_worker_lifecycle_cpu_ns"] is None
    assert agg_unk["total_worker_lifecycle_cpu_ms"] is None
    assert agg_unk["amortized_full_lifecycle_cpu_ms_per_episode"] is None
    assert agg_unk["amortized_cpu_ms_per_episode"] is None
    assert agg_unk["full_lifecycle_amortization_valid"] is False
    assert agg_unk["amortization_basis"] == "LIFECYCLE_UNKNOWN_EPISODE_ONLY_AVAILABLE"
    assert agg_unk["amortized_episode_combined_only_ms_per_episode"] is not None
    assert agg_unk["amortized_child_only_cpu_ms_per_episode"] is not None

    # 3) Empty batch N=0 (both with lifecycle=None and with valid lifecycle) -> no valid amortization estimate
    for lc_arg in (None, m_omit_spawn, lc_valid):
        agg_n0 = cand_rt.aggregate_rt_p01_records([], runtime_lifecycle=lc_arg, learn_calib_cpu_ms=64.8)
        assert agg_n0["total_episodes"] == 0
        assert agg_n0["amortization_valid"] is False
        assert agg_n0["full_lifecycle_amortization_valid"] is False
        assert agg_n0["amortization_basis"] == "EMPTY_BATCH_NO_VALID_ESTIMATE"
        assert agg_n0["amortized_cpu_ms_per_episode"] is None
        assert agg_n0["amortized_full_lifecycle_cpu_ms_per_episode"] is None
        assert agg_n0["amortized_episode_combined_only_ms_per_episode"] is None
        assert agg_n0["mean_measured_cpu_ms"] is None

    # 4) Valid full batch + RtP01Ledger.summarize() conservation intact
    led = cand_rt.RtP01Ledger(run_label="r1a_valid", learn_calib_cpu_ms=64.8)
    for r in recs_valid:
        led.record(r)
    s = led.summarize(runtime_lifecycle=lc_valid)
    assert s["conservation_check"]["all_conserved"] is True
    assert s["global_all_episodes"]["lifecycle_cost_status"] == "MEASURED"
    assert s["global_all_episodes"]["amortization_valid"] is True
    assert s["global_all_episodes"]["full_lifecycle_amortization_valid"] is True
    print("[PASS] test_03_rt_p01_r1a_learn_and_lifecycle_validation (all counterexamples, zero/unknown/missing & N=0 verified)")


def main() -> None:
    orig_v11 = _load_module("orig_resource_meter_r3", METERING_DIR / "src" / "resource_meter_r3.py")
    cand_v11 = _load_module("cand_resource_meter_r3", G4_R1_DIR / "v1_1_candidate" / "resource_meter_r3.py")
    orig_rt = _load_module("orig_persistent_worker_runtime", METERING_DIR / "rt_p01" / "src" / "persistent_worker_runtime.py")
    cand_rt = _load_module("cand_persistent_worker_runtime", G4_R1_DIR / "rt_p01_candidate" / "persistent_worker_runtime.py")

    test_01_cwd013_doc_code_alignment(orig_v11, cand_v11)
    test_02_cwd025_v11_aggregate_records_validation(orig_v11, cand_v11)
    test_03_rt_p01_r1a_learn_and_lifecycle_validation(orig_rt, cand_rt)
    print("=== ALL G4-A02-01 R1a CORRECTNESS & COUNTEREXAMPLE TESTS PASSED ===")


if __name__ == "__main__":
    main()
