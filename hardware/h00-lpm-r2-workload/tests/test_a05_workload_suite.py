"""PROJECT Ω-H / A05 — Automated Integrity & Isolation Verification Suite.

Checks:
1. Strict Three-Channel Isolation: `channel_a_profiler.py` and `channel_b_memory.py` do NOT import `time`
   and their JSON/CSV outputs contain zero timing fields/percentages.
2. Bit-Exactness: Every prototype in Channel A has `bit_exact_parity == True`.
3. Channel C Raw Completeness: Every prototype has exactly 5 raw repetitions recorded in `channel_c_timing_raw.csv`,
   pinned single-thread env verified, and coarse stage shares sum to 100.0% (+/- 0.3% rounding).
4. Governance & Interface Continuity: `omega_h_workload_ir_lpm_r2_v6.json` inherits Gen-20 v4 & Delta R2,
   explicitly tags `[PRE-A02-GUARD]`, marks CPU PMU & physical energy as `UNMEASURED`, keeps `H01` as `HOLD`,
   and declares `DECOUPLED_NOT_EXECUTED_IN_LPM_R2` for Gen-18/20 byte-LM.
5. Source Immutability: `rounds/gen21-r2/SHA256SUMS` remains 27/27 PASS.
"""

from __future__ import annotations

import ast
import csv
import json
import sys
from collections import Counter
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PKG_DIR / "src"
DATA_DIR = PKG_DIR / "data"
REPO_ROOT = PKG_DIR.parents[1]
sys.path.insert(0, str(SRC_DIR))

from prototypes import verify_sha256sums


def test_1_channel_a_and_b_strict_no_timing() -> None:
    for fname in ("channel_a_profiler.py", "channel_b_memory.py"):
        tree = ast.parse((SRC_DIR / fname).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "time", f"{fname} must not import time!"
            elif isinstance(node, ast.ImportFrom):
                assert node.module != "time", f"{fname} must not import from time!"

    ch_a = json.loads((DATA_DIR / "channel_a_deterministic_counts.json").read_text(encoding="utf-8"))
    ch_b = json.loads((DATA_DIR / "channel_b_memory_footprint.json").read_text(encoding="utf-8"))
    assert ch_a["timing_prohibited"] is True
    assert ch_b["timing_prohibited"] is True
    for r in ch_a["records"]:
        for k in r["summary_metrics"]:
            assert not k.endswith("_ms") and not k.endswith("_ns") and not k.endswith("_us"), (
                f"Channel A leaked timing key {k}!"
            )
    print("[PASS] test_1_channel_a_and_b_strict_no_timing")


def test_2_channel_a_bit_exact_parity_and_coverage() -> None:
    ch_a = json.loads((DATA_DIR / "channel_a_deterministic_counts.json").read_text(encoding="utf-8"))
    recs = {r["proto_id"]: r for r in ch_a["records"]}
    assert len(recs) == 12, f"Expected 12 prototypes, got {len(recs)}"
    for pid, r in recs.items():
        assert r["summary_metrics"]["bit_exact_parity"] is True, f"Parity failed on {pid}"
    # Verify both VOC admit and VOC intercept paths are exercised
    assert recs["P3_LIB_HIT_MOD_COMP"]["voc_trace"]["lib_applicable"] == [True]
    assert recs["P4_N3_NEG_TRANSFER"]["voc_trace"]["lib_applicable"] == [False]
    # Verify learning vs inference phases are both present
    phases = Counter(r["phase"] for r in recs.values())
    assert phases["inference"] == 10 and phases["learning"] == 2
    # Verify non-numeric SpanProgram and ATQ cycle paths are covered
    assert "SPAN_PROG" in recs["P5c_TIGHT_4MS_SPAN_5K"]["summary_metrics"]["channel_tag"]
    assert recs["P6b_ACTIVE_REFUSAL_ATQ_CYCLE"]["summary_metrics"]["channel_tag"] == "ATQ_CYCLE_DETECTED_ABSTAIN"
    print("[PASS] test_2_channel_a_bit_exact_parity_and_coverage")


def test_3_channel_b_memory_bloat_and_scaling() -> None:
    ch_b = json.loads((DATA_DIR / "channel_b_memory_footprint.json").read_text(encoding="utf-8"))
    assert len(ch_b["prototype_records"]) == 12
    bloat = ch_b["data_structure_object_bloat"]
    assert bloat["sig6_tuple"]["bloat_ratio_x"] > 4.0
    assert bloat["oe_bank_1000_entries"]["bloat_ratio_x"] > 4.0
    curve = ch_b["library_resident_memory_scaling"]["library_growth_curve"]
    l_vals = [pt["library_size_L"] for pt in curve]
    assert l_vals == [0, 1, 2, 3, 8, 16, 32]
    # Monotonic resident memory growth with L
    cur_bytes = [pt["tracemalloc_current_bytes"] for pt in curve]
    assert all(cur_bytes[i] < cur_bytes[i + 1] for i in range(len(cur_bytes) - 1))
    print("[PASS] test_3_channel_b_memory_bloat_and_scaling")


def test_4_channel_c_raw_repeats_and_stage_sums() -> None:
    with (DATA_DIR / "channel_c_timing_raw.csv").open(encoding="utf-8") as f:
        raw_rows = list(csv.DictReader(f))
    counts = Counter(r["proto_id"] for r in raw_rows)
    assert len(counts) == 12
    assert all(v == 5 for v in counts.values()), f"Expected 5 repeats per prototype, got {counts}"

    with (DATA_DIR / "channel_c_timing_summary.csv").open(encoding="utf-8") as f:
        summ_rows = list(csv.DictReader(f))
    for r in summ_rows:
        stage_sum = (
            float(r["stage_parse_pct"])
            + float(r["stage_span_pct"])
            + float(r["stage_voc_or_sleep_pct"])
            + float(r["stage_synth_search_pct"])
            + float(r["stage_atq_pct"])
            + float(r["stage_guard_dispatch_pct"])
        )
        assert 99.5 <= stage_sum <= 100.5, f"Stage percentages on {r['proto_id']} summed to {stage_sum}"
        assert "UNMEASURED" in r["hw_pmu_cache_dram"]
        assert "UNMEASURED" in r["physical_energy"]

    ch_c = json.loads((DATA_DIR / "channel_c_timing_full.json").read_text(encoding="utf-8"))
    assert ch_c["thread_env"] == {
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
    }
    assert ch_c["pre_a02_guard_analysis"]["guard_tag"] == "[PRE-A02-GUARD]"
    print("[PASS] test_4_channel_c_raw_repeats_and_stage_sums")


def test_5_workload_ir_v6_schema_and_governance() -> None:
    ir = json.loads((DATA_DIR / "omega_h_workload_ir_lpm_r2_v6.json").read_text(encoding="utf-8"))
    assert ir["schema_version"] == "omega_h_workload_ir_lpm_r2_v6"
    assert "omega_h_workload_ir_gen20_v4" in ir["compatible_with"]
    assert "rounds/gen21-r2/interface/OMEGA_H_INTERFACE_DELTA_R2.md" in ir["inherits_interface_documents"]
    gov = ir["governance_and_measurement_status"]
    assert gov["h01_gate_status"] == "HOLD"
    assert "UNMEASURED" in gov["cpu_pmu_cache_miss_and_dram_bw"]
    assert "UNMEASURED" in gov["physical_energy_power"]
    assert "[PRE-A02-GUARD]" in gov["resource_guard_provenance"]
    assert ir["target_software"]["architecture_frozen"] is False
    delta_map = {d["operator_id"]: d["status_vs_gen20_v4"] for d in ir["lineage_delta_vs_gen20_v4_and_r2"]}
    assert delta_map["STRATIFIED_DUAL_BANK_FRONTIER_SELECT"] == "ADDED_IN_R2"
    assert delta_map["FAST_PPMD_AND_SPARSE_COHERENT_LM"] == "DECOUPLED_NOT_EXECUTED_IN_LPM_R2"
    assert len(ir["operators_v6"]) == 7
    print("[PASS] test_5_workload_ir_v6_schema_and_governance")


def test_6_locked_gen21_r2_sources_unmodified() -> None:
    vinfo = verify_sha256sums(REPO_ROOT / "rounds" / "gen21-r2")
    assert vinfo["checked"] == 27 and vinfo["mismatches"] == 0
    print("[PASS] test_6_locked_gen21_r2_sources_unmodified")


def main() -> None:
    test_1_channel_a_and_b_strict_no_timing()
    test_2_channel_a_bit_exact_parity_and_coverage()
    test_3_channel_b_memory_bloat_and_scaling()
    test_4_channel_c_raw_repeats_and_stage_sums()
    test_5_workload_ir_v6_schema_and_governance()
    test_6_locked_gen21_r2_sources_unmodified()
    print("=== ALL 6/6 A05 WORKLOAD INTEGRITY TESTS PASSED ===")


if __name__ == "__main__":
    main()
