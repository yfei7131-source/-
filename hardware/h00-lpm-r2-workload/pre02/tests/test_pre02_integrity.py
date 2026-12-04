"""PROJECT Ω-H / H00-LPM-R2-PRE02 (A05) — Non-Benchmark Static Integrity & Governance Verification Suite.

Verifies:
1. Parent `hardware/h00-lpm-r2-workload/SHA256SUMS` (27/27) and `rounds/gen21-r2/SHA256SUMS` (27/27) remain untouched.
2. `COMPUTE_REQUIREMENTS.json` matches exact locked Channel A/B/C counts, uses only the 4 defined provenance tiers,
   audits the 7 micro-kernel assumptions, keeps G5/H01 HOLD, and never equates logical bytes with DRAM bandwidth.
3. `OPT_CPU_IMPLEMENTATION_MATRIX.csv` covers all 6 required WPs with all mandatory columns and A04/A05 split.
4. `SERVER_REQUIREMENTS_TRACEABILITY.csv` covers compute primitives + all 5 server subsystems (memory, storage,
   interconnect, power, thermal) with full 5-hop traceability and zero premature hardware/component selection.
5. `include/omega_lpm_r2_cpu_abi_v0.h` passes pure static syntax check (`gcc -x c -fsyntax-only` and `g++ -x c++ -fsyntax-only`
   with `-Wall -Wextra -Werror`) — zero compiled execution or performance benchmarking.
"""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Set

PRE02_DIR = Path(__file__).resolve().parents[1]
A05_DIR = PRE02_DIR.parent
REPO_ROOT = A05_DIR.parents[1]
VALID_TIERS: Set[str] = {"MEASURED", "SOURCE_DERIVED", "MODEL_ESTIMATED", "UNKNOWN_UNMEASURED"}


def _verify_manifest(pkg_dir: Path, expected_count: int) -> None:
    manifest = pkg_dir / "SHA256SUMS"
    checked = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        exp_hash, rel = line.split(None, 1)
        rel = rel.lstrip("*")
        fp = pkg_dir / rel
        assert fp.is_file(), f"Missing {fp}"
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        assert actual == exp_hash, f"Hash mismatch on {fp}"
        checked += 1
    assert checked == expected_count, f"Expected {expected_count} entries in {manifest}, got {checked}"


def test_1_parent_and_r2_immutability() -> None:
    _verify_manifest(REPO_ROOT / "rounds" / "gen21-r2", 27)
    _verify_manifest(A05_DIR, 27)
    print("[PASS] test_1_parent_and_r2_immutability")


def test_2_compute_requirements_schema_and_provenance() -> None:
    cr = json.loads((PRE02_DIR / "COMPUTE_REQUIREMENTS.json").read_text(encoding="utf-8"))
    assert cr["schema_version"] == "omega_h_pre02_compute_requirements_v1"
    gov = cr["governance_and_scope_locks"]
    assert gov["g5_gate"] == "HOLD"
    assert gov["h01_gate"] == "HOLD"
    assert gov["a03_perf_exclusivity_respected"] is True
    assert gov["new_perf_benchmarks_executed"] is False
    assert gov["gen18_results_applied_to_lpm_r2"] is False
    assert gov["logical_bytes_equated_to_dram_bandwidth"] is False
    assert gov["microkernel_gap_claimed_as_e2e_speedup"] is False

    # Verify all 12 prototypes present and numerically consistent with Channel A CSV
    t01 = cr["t01_ir_v6_cost_factor_audit"]
    assert t01["re_profiling_performed"] is False
    assert len(t01["six_cost_factor_definitions"]) == 6
    assert len(t01["microkernel_floor_assumption_audit"]["seven_idealized_assumptions_causing_optimistic_lower_bound"]) == 7
    assert len(t01["per_prototype_cost_decomposition"]) == 12

    with (A05_DIR / "data" / "channel_a_deterministic_counts.csv").open(encoding="utf-8") as f:
        ch_a = {r["proto_id"]: r for r in csv.DictReader(f)}
    for entry in t01["per_prototype_cost_decomposition"]:
        pid = entry["proto_id"]
        assert entry["evals_channel_a"] == int(ch_a[pid]["evals"])
        assert entry["six_cost_factors"]["1_math_algorithm_intrinsic"]["scalar_prim_ops_ch_a"]["value"] == int(ch_a[pid]["prim_ops"])
        assert entry["six_cost_factors"]["4_hash_access_and_random_memory"]["hw_llc_miss_and_dram_bw"]["provenance"] == "UNKNOWN_UNMEASURED"

    # Verify T02 8 dimensions & 3 scaling scenarios
    t02 = cr["t02_compute_requirements_model"]
    assert len(t02["eight_requirement_dimensions"]) == 8
    assert len(t02["parametric_scaling_scenarios"]) == 3
    assert len(t02["workload_scale_parameters"]) >= 10

    # Walk every {"value": ..., "provenance": ...} object and assert valid provenance tier
    checked_tagged = 0

    def _walk(obj: Any) -> None:
        nonlocal checked_tagged
        if isinstance(obj, dict):
            if "provenance" in obj and "value" in obj:
                assert obj["provenance"] in VALID_TIERS, f"Invalid provenance tier: {obj['provenance']}"
                checked_tagged += 1
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for it in obj:
                _walk(it)

    _walk(cr)
    assert checked_tagged >= 150, f"Expected >=150 provenance-tagged metrics, got {checked_tagged}"
    print(f"[PASS] test_2_compute_requirements_schema_and_provenance ({checked_tagged} tagged metrics)")


def test_3_opt_cpu_matrix_completeness() -> None:
    p = PRE02_DIR / "OPT_CPU_IMPLEMENTATION_MATRIX.csv"
    with p.open(encoding="utf-8") as f:
        raw_rows = list(csv.reader(f))
    hdr_len = len(raw_rows[0])
    for idx, rr in enumerate(raw_rows[1:], start=2):
        assert len(rr) == hdr_len, f"OPT_CPU row {idx} col mismatch: {len(rr)} != {hdr_len}"
    with p.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 6, f"Expected 6 WPs, got {len(rows)}"
    expected_wps = [
        "WP01_DATA_STRUCT_AND_INT_COMPUTE",
        "WP02_AST_CANONICALIZATION",
        "WP03_SIGNATURE_AND_HASH_LOOKUP",
        "WP04_SEARCH_AND_CANDIDATE_DEDUP",
        "WP05_LIBRARY_AND_LEARNING",
        "WP06_E2E_EXECUTION_AND_FULL_METERING",
    ]
    assert [r["wp_id"] for r in rows] == expected_wps
    for r in rows:
        for col in (
            "source_files_and_symbols",
            "proposed_cpp_modules",
            "reference_baseline",
            "contract_owner_split",
            "correctness_verification_method",
            "perf_and_resource_acceptance_method",
            "dependencies",
            "stop_condition",
        ):
            assert r[col].strip(), f"Empty {col} in {r['wp_id']}"
        assert "A04" in r["contract_owner_split"] and "A05" in r["contract_owner_split"]
        assert "NO_PERF_RUN" in r["pre02_status"]
    print("[PASS] test_3_opt_cpu_matrix_completeness")


def test_4_server_traceability_completeness() -> None:
    p = PRE02_DIR / "SERVER_REQUIREMENTS_TRACEABILITY.csv"
    with p.open(encoding="utf-8") as f:
        raw_rows = list(csv.reader(f))
    hdr_len = len(raw_rows[0])
    for idx, rr in enumerate(raw_rows[1:], start=2):
        assert len(rr) == hdr_len, f"TRACEABILITY row {idx} col mismatch: {len(rr)} != {hdr_len}"
    with p.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 13, f"Expected 13 traceability rows (8 compute + 5 subsystems), got {len(rows)}"
    ids = {r["req_id"] for r in rows}
    for sub in ("SR_SUBSYS_MEM", "SR_SUBSYS_STOR", "SR_SUBSYS_INTERCONN", "SR_SUBSYS_POWER", "SR_SUBSYS_THERMAL"):
        assert sub in ids, f"Missing server subsystem row {sub}"
    for r in rows:
        for col in (
            "actual_workload_prototypes",
            "compute_primitive_ir_v6",
            "resource_bottleneck_observed_or_projected",
            "software_opt_verification_required",
            "potential_hw_requirement",
            "arch_applicability_cpu",
            "arch_applicability_gpu_npu",
            "arch_applicability_fpga",
            "arch_applicability_custom_accel",
            "must_wait_for_gates",
        ):
            assert r[col].strip(), f"Empty {col} in {r['req_id']}"
        if r["req_id"].startswith("SR_SUBSYS_"):
            assert "NO SPEC SET NOW" in r["potential_hw_requirement"]
            assert "REQUIRED FUTURE INPUTS" in r["server_subsystem_inputs_needed_later"]
    print("[PASS] test_4_server_traceability_completeness")


def test_5_c_cpp_abi_header_syntax_only() -> None:
    hdr = PRE02_DIR / "include" / "omega_lpm_r2_cpu_abi_v0.h"
    assert hdr.is_file()
    subprocess.run(
        ["gcc", "-x", "c", "-std=c11", "-fsyntax-only", "-Wall", "-Wextra", "-Werror", str(hdr)],
        check=True,
    )
    subprocess.run(
        ["g++", "-x", "c++", "-std=c++20", "-fsyntax-only", "-Wall", "-Wextra", "-Werror", str(hdr)],
        check=True,
    )
    print("[PASS] test_5_c_cpp_abi_header_syntax_only (C11 & C++20 -Wall -Wextra -Werror)")


def main() -> None:
    test_1_parent_and_r2_immutability()
    test_2_compute_requirements_schema_and_provenance()
    test_3_opt_cpu_matrix_completeness()
    test_4_server_traceability_completeness()
    test_5_c_cpp_abi_header_syntax_only()
    print("=== ALL 5/5 PRE02 INTEGRITY TESTS PASSED ===")


if __name__ == "__main__":
    main()
