"""PROJECT Ω-H / H00-LPM-R2-PRE02 (A05) — Pure Analytical Builder for COMPUTE_REQUIREMENTS.json.

STRICT COMPLIANCE:
- Pure offline analytical derivation from locked A05 (e986c67) Channel A/B/C raw datasets.
- Does NOT re-run Channel A/B/C profiling or launch any performance/timing benchmarks
  (respects A03 exclusive ownership of performance experiment resources).
- Tags every single numeric metric with one of four provenance tiers:
  `MEASURED`, `SOURCE_DERIVED`, `MODEL_ESTIMATED`, or `UNKNOWN_UNMEASURED`.
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

PRE02_DIR = Path(__file__).resolve().parents[1]
A05_DIR = PRE02_DIR.parent
DATA_DIR = A05_DIR / "data"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_csv_by_id(path: Path, key: str = "proto_id") -> Dict[str, Dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return {row[key]: row for row in csv.DictReader(f)}


def _val(value: Any, tier: str, source: str, unit: str = "", note: str = "") -> Dict[str, Any]:
    out: Dict[str, Any] = {"value": value, "provenance": tier, "source": source}
    if unit:
        out["unit"] = unit
    if note:
        out["note"] = note
    return out


def build_compute_requirements() -> Path:
    ir_v6_p = DATA_DIR / "omega_h_workload_ir_lpm_r2_v6.json"
    ch_a_csv_p = DATA_DIR / "channel_a_deterministic_counts.csv"
    ch_a_json_p = DATA_DIR / "channel_a_deterministic_counts.json"
    ch_b_csv_p = DATA_DIR / "channel_b_memory_footprint.csv"
    ch_b_json_p = DATA_DIR / "channel_b_memory_footprint.json"
    ch_c_summ_p = DATA_DIR / "channel_c_timing_summary.csv"
    ch_c_pvi_p = DATA_DIR / "channel_c_python_vs_intrinsic.csv"
    ch_c_full_p = DATA_DIR / "channel_c_timing_full.json"

    ir_v6 = json.loads(ir_v6_p.read_text(encoding="utf-8"))
    ch_a_rows = _load_csv_by_id(ch_a_csv_p)
    ch_a_json = json.loads(ch_a_json_p.read_text(encoding="utf-8"))
    ch_b_rows = _load_csv_by_id(ch_b_csv_p)
    ch_b_json = json.loads(ch_b_json_p.read_text(encoding="utf-8"))
    ch_c_summ = _load_csv_by_id(ch_c_summ_p)
    ch_c_pvi = _load_csv_by_id(ch_c_pvi_p)
    ch_c_full = json.loads(ch_c_full_p.read_text(encoding="utf-8"))

    proto_ids = list(ch_a_rows.keys())
    inf_ids = [pid for pid in proto_ids if ch_a_rows[pid]["phase"] == "inference"]
    num_inf_ids = [pid for pid in inf_ids if int(ch_a_rows[pid]["n_samples_m"]) > 0]

    # -----------------------------------------------------------------------
    # T01: 6-Category Cost Factor Decomposition per Prototype (Purely from Locked Records)
    # -----------------------------------------------------------------------
    t01_per_prototype: List[Dict[str, Any]] = []
    for pid in proto_ids:
        a = ch_a_rows[pid]
        b = ch_b_rows[pid]
        cs = ch_c_summ[pid]
        cp = ch_c_pvi[pid]

        scale = float(cp["evals_scale_vs_ch_a"])
        py_cpu_us = float(cp["measured_python_cpu_us"])
        parse_pct = float(cs["stage_parse_pct"])
        span_pct = float(cs["stage_span_pct"])
        voc_or_sleep_pct = float(cs["stage_voc_or_sleep_pct"])
        synth_pct = float(cs["stage_synth_search_pct"])
        atq_pct = float(cs["stage_atq_pct"])
        guard_pct = float(cs["stage_guard_dispatch_pct"])

        py_parse_us = round(py_cpu_us * parse_pct / 100.0, 2)
        py_span_us = round(py_cpu_us * span_pct / 100.0, 2)
        py_voc_or_sleep_us = round(py_cpu_us * voc_or_sleep_pct / 100.0, 2)
        py_guard_disp_us = round(py_cpu_us * guard_pct / 100.0, 2)

        py_canon_us = float(cp["py_reconstructed_canon_pretty_us"])
        py_sig_eval_us = float(cp["py_reconstructed_sig_eval_us"])
        py_macro_vm_us = float(cp["py_reconstructed_macro_vm_us"])
        py_mitm_us = float(cp["py_reconstructed_mitm_us"])
        py_voc_r2_us = float(cp["py_reconstructed_voc_r2_us"])
        py_frontier_us = float(cp["py_reconstructed_frontier_sort_us"])
        py_ok_us = float(cp["py_reconstructed_budget_ok_us"])

        c_arith_us = float(cp["c_o3_floor_sig_and_macro_us"])
        c_hash_mitm_us = float(cp["c_o3_floor_hash_and_mitm_us"])
        c_voc_sort_us = float(cp["c_o3_floor_voc_and_sort_us"])
        c_parse_atq_us = float(cp["c_o3_floor_parse_atq_us"])
        c_tot_us = float(cp["c_o3_intrinsic_floor_total_us"])

        # Residual Python interpreter loop/frame/allocation overhead not isolated into canon/MITM/parse
        reconstructed_named_us = (
            py_parse_us + py_span_us + py_canon_us + py_sig_eval_us + py_macro_vm_us
            + py_mitm_us + py_voc_r2_us + py_frontier_us + py_ok_us
        )
        py_residual_dispatch_us = round(max(0.0, py_cpu_us - reconstructed_named_us), 2)

        t01_per_prototype.append({
            "proto_id": pid,
            "phase": a["phase"],
            "evals_channel_a": int(a["evals"]),
            "evals_channel_c_median": int(cs["median_evals_timed"]),
            "evals_scale_c_over_a": scale,
            "measured_python_e2e_cpu_us": _val(py_cpu_us, "MEASURED", "channel_c_timing_summary.csv", "us"),
            "six_cost_factors": {
                "1_math_algorithm_intrinsic": {
                    "scalar_prim_ops_ch_a": _val(int(a["prim_ops"]), "MEASURED", "channel_a_deterministic_counts.csv", "ops"),
                    "binary_sig_evals_ch_a": _val(int(a["binary_sig_evals"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "voc_r2_det_calls_ch_a": _val(int(a["voc_r2_det_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "c_o3_kernel_floor_arith_macro_us": _val(
                        c_arith_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us",
                        "Derived from isolated C-O3 int64[6] kernel floor; NOT full E2E compiled engine timing."
                    ),
                    "c_o3_kernel_floor_total_us": _val(
                        c_tot_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us",
                        "Lower-bound micro-kernel sum only; explicitly NOT E2E compiled speedup."
                    ),
                },
                "2_python_interpreter_and_object_mgmt": {
                    "py_total_frame_calls_ch_a": _val(int(a["py_total_frame_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "frames"),
                    "py_genexpr_calls_scaled_c": _val(int(cp["py_genexpr_calls_scaled"]), "SOURCE_DERIVED", "channel_c_python_vs_intrinsic.csv", "frames"),
                    "tracemalloc_peak_kb": _val(float(b["tracemalloc_peak_kb"]), "MEASURED", "channel_b_memory_footprint.csv", "KB"),
                    "inflight_small_blocks": _val(int(b["inflight_synth_exit_blocks"]), "MEASURED", "channel_b_memory_footprint.csv", "blocks"),
                    "inflight_avg_block_bytes": _val(float(b["inflight_avg_block_bytes"]), "MEASURED", "channel_b_memory_footprint.csv", "B"),
                    "heap_to_logical_bank_bloat_x": _val(float(b["peak_heap_to_logical_bank_ratio"]), "SOURCE_DERIVED", "channel_b_memory_footprint.csv", "ratio"),
                    "py_reconstructed_sig_eval_us": _val(py_sig_eval_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                    "py_reconstructed_residual_dispatch_alloc_us": _val(py_residual_dispatch_us, "MODEL_ESTIMATED", "derived: E2E - named components", "us"),
                    "py_budget_ok_and_guard_disp_us": _val(round(max(py_ok_us, py_guard_disp_us), 2), "MODEL_ESTIMATED", "channel_c_timing_summary+pvi", "us"),
                },
                "3_string_construction_and_ast": {
                    "canonicalize_comm_calls_ch_a": _val(int(a["canonicalize_comm_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "knode_pretty_calls_ch_a": _val(int(a["knode_pretty_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "pretty_chars_generated_ch_a": _val(int(a["pretty_chars_generated"]), "MEASURED", "channel_a_deterministic_counts.csv", "chars"),
                    "knode_size_calls_ch_a": _val(int(a["knode_size_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "tokenize_chunks_ch_a": _val(int(a["tokenize_chunks"]), "MEASURED", "channel_a_deterministic_counts.csv", "chunks"),
                    "py_coarse_parse_us": _val(py_parse_us, "MEASURED", "channel_c_timing_summary.csv (Pass C2)", "us"),
                    "py_coarse_span_us": _val(py_span_us, "MEASURED", "channel_c_timing_summary.csv (Pass C2)", "us"),
                    "py_reconstructed_canon_pretty_us": _val(py_canon_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                },
                "4_hash_access_and_random_memory": {
                    "mitm_lookups_ch_a": _val(int(a["mitm_lookups"]), "MEASURED", "channel_a_deterministic_counts.csv", "lookups"),
                    "bank_size_max": _val(int(a["bank_size_max"]), "MEASURED", "channel_a_deterministic_counts.csv", "entries"),
                    "elem_bank_size_max": _val(int(a["elem_bank_size_max"]), "MEASURED", "channel_a_deterministic_counts.csv", "entries"),
                    "mod_banks_entries": _val(int(a["mod_banks_entries"]), "MEASURED", "channel_a_deterministic_counts.csv", "entries"),
                    "logical_mitm_key_bytes_ch_a": _val(int(a["logical_mitm_key_bytes"]), "SOURCE_DERIVED", "channel_a_deterministic_counts.csv", "B"),
                    "logical_bank_payload_bytes_ch_a": _val(int(a["logical_bank_payload_bytes"]), "SOURCE_DERIVED", "channel_a_deterministic_counts.csv", "B"),
                    "py_reconstructed_mitm_us": _val(py_mitm_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                    "c_o3_kernel_floor_hash_mitm_us": _val(c_hash_mitm_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                    "hw_llc_miss_and_dram_bw": _val(None, "UNKNOWN_UNMEASURED", "no perf / perf_event_paranoid=2", "N/A", "Logical data movement MUST NOT be treated as measured DRAM bandwidth."),
                },
                "5_candidate_search_and_dedup": {
                    "register_sig_calls_ch_a": _val(int(a["register_sig_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "bank_dedup_pruned_ch_a": _val(int(a["bank_dedup_pruned"]), "MEASURED", "channel_a_deterministic_counts.csv", "prunes"),
                    "sig_dedup_collision_rate": _val(float(a["sig_dedup_collision_rate"]), "SOURCE_DERIVED", "channel_a_deterministic_counts.csv", "ratio"),
                    "algebraic_pruned_ch_a": _val(int(a["algebraic_pruned"]), "MEASURED", "channel_a_deterministic_counts.csv", "prunes"),
                    "frontier_items_sorted_ch_a": _val(int(a["frontier_items_sorted"]), "MEASURED", "channel_a_deterministic_counts.csv", "items"),
                    "dual_bank_switches_ch_a": _val(int(a["dual_bank_switches"]), "MEASURED", "channel_a_deterministic_counts.csv", "switches"),
                    "max_wave_cand_parallelism": _val(int(a["max_wave_cand_parallelism"]), "SOURCE_DERIVED", "channel_a_deterministic_counts.csv", "candidates"),
                    "py_reconstructed_frontier_sort_us": _val(py_frontier_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                },
                "6_learning_library_maint_and_invocation": {
                    "macro_vm_calls_ch_a": _val(int(a["macro_vm_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "voc_calls_ch_a": _val(int(a["voc_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "plotkin_anti_unify_calls_ch_a": _val(int(a["plotkin_anti_unify_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "match_template_calls_ch_a": _val(int(a["match_template_calls"]), "MEASURED", "channel_a_deterministic_counts.csv", "calls"),
                    "py_coarse_voc_or_sleep_us": _val(py_voc_or_sleep_us, "MEASURED", "channel_c_timing_summary.csv (Pass C2)", "us"),
                    "py_reconstructed_macro_vm_us": _val(py_macro_vm_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                    "py_reconstructed_voc_r2_us": _val(py_voc_r2_us, "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv", "us"),
                },
            },
            "c_floor_diagnostic_ratio_not_e2e_speedup": _val(
                float(cp["implied_python_to_intrinsic_amp_x"]),
                "MODEL_ESTIMATED",
                "channel_c_python_vs_intrinsic.csv",
                "ratio",
                "STRICTLY a Python-vs-isolated-C-microkernel diagnostic floor; CANNOT be claimed as real end-to-end compiled engine speedup.",
            ),
        })

    # -----------------------------------------------------------------------
    # T01 Micro-Kernel Assumption Audit (Why 97.6x-830.4x != Real E2E Speedup)
    # -----------------------------------------------------------------------
    microkernel_audit = {
        "audited_source": "hardware/h00-lpm-r2-workload/src/channel_c_timing.py (C_INTRINSIC_KERNEL_SRC + build_python_vs_intrinsic_table)",
        "observed_diagnostic_range_x": {
            "numeric_inference_and_learning": "97.6x..830.4x",
            "span_15kb_regex": "10.4x",
            "provenance": "MODEL_ESTIMATED",
        },
        "hard_prohibition": (
            "The 97.6x-830.4x Python-to-C-O3 micro-kernel gap MUST NOT be cited as real end-to-end "
            "compiled engine speedup. It proves only that CPython interpreter/object/string overhead "
            "dominates current latency; actual end-to-end compiled speedup remains UNMEASURED until "
            "a bit-exact compiled CPU engine passes A04 semantics and A03 exclusive timing."
        ),
        "seven_idealized_assumptions_causing_optimistic_lower_bound": [
            {
                "id": "MK_A1",
                "assumption_in_channel_c": "Compile-time fixed 6-lane Sig6 struct (`int64_t v[6]`) with unrolled loops.",
                "real_e2e_delta": "Real engine handles dynamic m (e.g., 4..64+) and arbitrary input arity k (1..12+), adding loop bounds, dynamic buffer sizing, or template dispatch overhead.",
            },
            {
                "id": "MK_A2",
                "assumption_in_channel_c": "parse_fewshot_mdl_r2, SpanProgramR2, and CycleSafeBoundedATQR2 were approximated by a synthetic 3 ns/byte scalar scan formula, not real UTF-8 Unicode tokenization and 2-part MDL delimiter mining.",
                "real_e2e_delta": "Full Unicode-aware tokenization, delimiter candidate scoring (up to 24 candidates), ambiguity margin checks, and SpanProgram induction add real branching & string-slice costs—especially dominant on short episodes (P1 72.3% parse, P5a 40.1% parse) and 15KB prompts (P5c 84.0%).",
            },
            {
                "id": "MK_A3",
                "assumption_in_channel_c": "Omitted real AST arena construction, Plotkin anti-unification (`plotkin_anti_unify` + backtracking `match_template` in L1 Sleep), macro expansion/inlining, and top-16 `eval_knode_single` uniqueness verification.",
                "real_e2e_delta": "L1 Wake-Sleep spends 77.2% of Python CPU in Sleep tree matching/rewriting (2,292 `match_template` calls), which is NOT represented in `ns_binary_op`/`ns_mitm_bundle` (explaining L1's artificially extreme 830.4x floor ratio).",
            },
            {
                "id": "MK_A4",
                "assumption_in_channel_c": "Pre-populated warm 800/2048 open-addressing hash table in L1/L2 with uniform synthetic keys, zero table growth/rehash, zero `mod_banks[p]` multi-prime updates, and zero early-stop branch misprediction.",
                "real_e2e_delta": "Real search dynamically inserts into `bank`, `elem_bank`, and up to 3 `mod_banks[p]` tables with skewed numeric distributions and unpredictable `solved_ok()` / overflow / GCD exits.",
            },
            {
                "id": "MK_A5",
                "assumption_in_channel_c": "Zero FFI/IPC boundary and zero real OS resource-metering overhead.",
                "real_e2e_delta": "A02 (`3af4d90`, IC01-C) empirically measured a 1.80-2.88 ms zero-work combined CPU floor for per-episode `SUBPROCESS_ISOLATED` fork+cgroup+wait4 on WSL2 6.18—exceeding the entire 50 us C micro-kernel floor by 35x-55x if per-episode fork is used; even in-process C-to-Python boundary or cooperative clock polling adds fixed per-episode latency.",
            },
            {
                "id": "MK_A6",
                "assumption_in_channel_c": "Linear scaling `scale = median_evals_C / evals_A` used for time-clipped prototypes (`P5a`, `P5b`, `P7`) and single-core dedicated loop without OS preemption or multi-tenant L2/L3 cache contention.",
                "real_e2e_delta": "Depth-1 vs Depth-2/3 ops have non-uniform per-eval cost (e.g., frontier sorts & VOC happen at stage boundaries), and concurrent server execution introduces L2/L3 interference and memory-allocator contention.",
            },
            {
                "id": "MK_A7",
                "assumption_in_channel_c": "Single-kernel arithmetic/hash throughput without full program control flow.",
                "real_e2e_delta": "Empirical reality check from A04 (`e38dfcb`, Gen-18 C++17 V2.2 — strictly Gen-18 only, NOT transferred to LPM-R2): even a mature full C++ engine achieved 18.08x on small structured corpus but dropped to 6.04x on real bilingual corpus and 3.99x on 32B generation. Full-system E2E speedups are systematically much lower than isolated kernel ratios.",
            },
        ],
    }

    # -----------------------------------------------------------------------
    # T02: Scale Parameters, Complexity Formulas & 8-Dimension Compute Requirements Model
    # -----------------------------------------------------------------------
    scale_parameters = {
        "m": {"meaning": "Demonstration sample count / signature vector lane width", "locked_r2_observed": "5..6", "provenance": "MEASURED"},
        "k": {"meaning": "Input variable arity per episode", "locked_r2_observed": "1..5 (H2=5)", "provenance": "MEASURED"},
        "L": {"meaning": "Subroutine library cardinality (`L = L_u + L_b`)", "locked_r2_observed": "3 clean; 8 corrupted stress; 0..32 memory curve", "provenance": "MEASURED"},
        "W_elem": {"meaning": "Stratified pure-elementary frontier width", "locked_r2_observed": "18 (D1), 32 (D2), 16 (D3)", "provenance": "SOURCE_DERIVED"},
        "W_lib": {"meaning": "Stratified library supplement frontier width", "locked_r2_observed": "2 or 6 (D2), 16 (D3)", "provenance": "SOURCE_DERIVED"},
        "W_bin": {"meaning": "Budget-adaptive binary macro operand cap", "locked_r2_observed": "{0, 8, 12, 16}", "provenance": "SOURCE_DERIVED"},
        "N_bank": {"meaning": "Unique OE signature entries in `bank` per episode", "locked_r2_observed": "7..1,178 (capped by B_eval/B_cpu)", "provenance": "MEASURED"},
        "N_elem": {"meaning": "Pure-elementary entries in `elem_bank` (`O(k^2)` at D1)", "locked_r2_observed": "7..155 (2-arg ~49, 5-arg ~143-155)", "provenance": "MEASURED"},
        "P_mod": {"meaning": "Active prime moduli count in `mod_banks`", "locked_r2_observed": "0..3 (primes in [3..31])", "provenance": "MEASURED"},
        "S_prompt": {"meaning": "Input prompt UTF-8 byte length", "locked_r2_observed": "14 B..15,069 B (100 KB stress)", "provenance": "MEASURED"},
        "U_sleep": {"meaning": "Unique AST subtrees in Wake-Sleep corpus (capped at 64 in R2)", "locked_r2_observed": "<= 64 (10 wake tasks -> 374 Plotkin pairs)", "provenance": "MEASURED"},
        "C_conc": {"meaning": "Concurrent episodes executing on a multi-tenant compute server", "locked_r2_observed": "1 (single-thread A05 baseline); multi-tenant UNMEASURED", "provenance": "UNKNOWN_UNMEASURED"},
    }

    # Parametric scaling scenarios (clearly separating MEASURED R2 vs MODEL_ESTIMATED future horizons)
    scaling_scenarios = [
        {
            "scenario_id": "S0_LOCKED_R2_MEASURED_ENVELOPE",
            "provenance": "MEASURED_AND_SOURCE_DERIVED",
            "params": {"m": 6, "k": 5, "L": 3, "W_strat_d2": 38, "N_bank": 1178, "N_elem": 154, "P_mod": 3, "S_prompt_bytes": 15069, "C_conc": 1},
            "compute_ops_per_ep_int64": "175..45,654 scalar int64 ops (MEASURED)",
            "mitm_hash_lookups_per_ep": "29..4,400 lookups (MEASURED)",
            "logical_resident_working_set_kb": "0.1..99.6 KB compact payload (SOURCE_DERIVED); 12.0..793.0 KB Python tracemalloc (MEASURED)",
            "logical_data_moved_per_ep_kb": "0.1..416.8 KB (SOURCE_DERIVED; NOT DRAM bandwidth)",
            "dram_bandwidth_measured": "UNKNOWN_UNMEASURED",
            "energy_mj_per_ep": "UNKNOWN_UNMEASURED",
        },
        {
            "scenario_id": "S1_NEAR_TERM_SCALED_HYPOTHESIS",
            "provenance": "MODEL_ESTIMATED",
            "params": {"m": 16, "k": 8, "L": 32, "W_strat_d2": 64, "N_bank": 10000, "N_elem": 500, "P_mod": 4, "S_prompt_bytes": 32768, "C_conc": 16},
            "compute_ops_per_ep_int64": "~2.0e6 scalar int64 ops (MODEL_ESTIMATED: ~10k evals x (1 + 5 + 4) x 16 lanes + macro/VOC)",
            "mitm_hash_lookups_per_ep": "~6.0e4..9.0e4 lookups/ep (MODEL_ESTIMATED: N_bank x (5 + P_mod))",
            "logical_resident_working_set_kb": "~2.6 MB compact per episode (MODEL_ESTIMATED: 10k x (128B sig + 8B cost + 48B AST + 40% open-addr slack) + mod_banks); ~42 MB across 16 concurrent episodes",
            "logical_data_moved_per_ep_kb": "~14..22 MB logical/ep (MODEL_ESTIMATED; spills single-core L1d/L2 into shared L3)",
            "dram_bandwidth_measured": "UNKNOWN_UNMEASURED (requires bare-metal PMU once compiled engine exists)",
            "energy_mj_per_ep": "UNKNOWN_UNMEASURED",
        },
        {
            "scenario_id": "S2_SERVER_SCALE_STRESS_HYPOTHESIS",
            "provenance": "MODEL_ESTIMATED",
            "params": {"m": 64, "k": 12, "L": 256, "W_strat_d2": 128, "N_bank": 100000, "N_elem": 1500, "P_mod": 6, "S_prompt_bytes": 131072, "C_conc": 64},
            "compute_ops_per_ep_int64": "~8.0e7 scalar int64 ops/ep (MODEL_ESTIMATED: deep multi-arg search + 256-macro VOC)",
            "mitm_hash_lookups_per_ep": "~1.1e6 random hash lookups/ep (MODEL_ESTIMATED)",
            "logical_resident_working_set_kb": "~80..120 MB compact per episode (MODEL_ESTIMATED: 100k x 512B sig + AST/mod_banks); ~5.1..7.7 GB aggregate across 64 concurrent episodes (exceeds CPU L3 -> DRAM latency bound!)",
            "logical_data_moved_per_ep_kb": "~600..900 MB logical/ep (MODEL_ESTIMATED; real DRAM traffic depends on LLC hit rate, UNKNOWN_UNMEASURED)",
            "dram_bandwidth_measured": "UNKNOWN_UNMEASURED",
            "energy_mj_per_ep": "UNKNOWN_UNMEASURED",
        },
    ]

    eight_dimensions = [
        {
            "dim_id": "D1_SCALAR_INT_AND_LOGIC",
            "name": "Scalar Integer & Bitwise/Logic Operations",
            "operations": ["int64 add/sub/mul/max/xor", "exact overflow check |v| <= 1e8", "non-negative guard for xor", "Euclidean math.gcd", "integer div/mod for MITM & prime residue", "fp64 R^2 & MDL log2"],
            "complexity": {
                "compute": "O(N_eval * m * (1 + c_macro)) + O(N_ins * m * (5 + P_mod)) + O((N_elem + L*(k+6)) * m) fp64",
                "memory": "O(m) registers (48 B at m=6; 512 B at m=64)",
                "logical_data_movement": "O(N_eval * m * 8 B) signature writes + O(N_ins * (5 + P_mod) * m * 8 B) inverse key generation",
            },
            "current_r2_evidence": {
                "measured_ops_per_ep": _val("175..45,654 int64 ops (inference); 94,686 (L2 30-ep)", "MEASURED", "channel_a_deterministic_counts.csv"),
                "c_floor_arith_share_of_p7": _val("7.6% (3.60 us / 47.37 us)", "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv"),
                "simd_width_fit": _val("m=5..6 fits 2x AVX2 256-bit int64 lanes; low arithmetic intensity", "SOURCE_DERIVED", "omega_lpm_r2.py:L759-L783"),
            },
            "server_implication": "Not an ALU/FLOP bottleneck at locked R2 scale; exact 64-bit integer + bit-exact overflow semantics preclude lossy FP16/INT8 matrix-engine acceleration.",
        },
        {
            "dim_id": "D2_AST_AND_CANDIDATE_REPRESENTATION",
            "name": "AST & Candidate Program Representation",
            "operations": ["KNode immutable tree construction", "commutative canonicalization", "subtree size calculation", "collect_ops/vars/params", "top-16 query AST evaluation"],
            "complexity": {
                "compute": "O(N_eval) with O(1) cached size & uint64 structural hash (currently O(N_eval * |AST|) in Python due to recursive canonicalize_comm/.pretty() & .size())",
                "memory": "O(N_bank * |AST|_avg) -> ~16 B/node arena pool (vs 910 B Python 7-node KNode = 8.12x bloat)",
                "logical_data_movement": "O(N_ins * 24 B) compact AST descriptor writes if deferred until post-dedup bank insertion",
            },
            "current_r2_evidence": {
                "python_canon_pretty_calls_p7": _val("9,582 canonicalize_comm + 9,410 .pretty() (33,583 chars)", "MEASURED", "channel_a_deterministic_counts.csv"),
                "python_inflight_heap_share_canon_p7": _val("34.6% (293.1 KB of 846.3 KB)", "MEASURED", "channel_b_memory_footprint.json"),
                "knode_7node_bloat": _val("8.12x (910 B Python vs 112 B C struct)", "MEASURED", "channel_b_memory_footprint.json"),
            },
            "server_implication": "Pure software representation bottleneck: compact node arenas + deferred post-dedup materialization + integer canonical tags eliminate >30% of current memory and CPU cost with zero hardware change.",
        },
        {
            "dim_id": "D3_HASH_LOOKUP_AND_DEDUP",
            "name": "Hash Table Lookup, OE Deduplication & MITM Retrieval",
            "operations": ["bank.get(sig) OE dedup", "elem_bank.get(sig)", "5-way group-inverse MITM probes (add/sub1/sub2/mul/xor)", "P_mod prime-residue mod_banks[p] probes & inserts"],
            "complexity": {
                "compute": "O(N_eval * m) hash compute + O(N_ins * (5 + P_mod)) random hash table probes",
                "memory": "O((N_bank + N_elem + P_mod * N_bank) * (8*m + 32 B) / alpha_load)",
                "logical_data_movement": "O((N_eval + N_mitm) * 8 * m B) logical key reads/compares (NOT DRAM BW unless table spills LLC)",
            },
            "current_r2_evidence": {
                "mitm_lookups_r2": _val("29..4,400 lookups/ep (inference); 10,078 (L2)", "MEASURED", "channel_a_deterministic_counts.csv"),
                "dedup_collision_rate": _val("16.5%..36.9% of register_sig calls", "SOURCE_DERIVED", "channel_a_deterministic_counts.csv"),
                "c_floor_hash_mitm_share_p7": _val("66.4% (31.46 us / 47.37 us) — #1 intrinsic hotspot once Python overhead removed", "MODEL_ESTIMATED", "channel_c_python_vs_intrinsic.csv"),
                "hw_cache_miss_rate": _val(None, "UNKNOWN_UNMEASURED", "perf unavailable in WSL2"),
            },
            "server_implication": "Primary true post-Python algorithmic hotspot. Stays L1/L2-resident at R2 scale (<100 KB), but becomes LLC/DRAM pointer-chasing & random-access latency bound if future scaled horizons reach N_bank >= 10^5 across C_conc >= 32 concurrent server tenants.",
        },
        {
            "dim_id": "D4_BRANCHING_AND_IRREGULAR_DATAFLOW",
            "name": "Control-Flow Branching & Irregular Dataflow",
            "operations": ["VOC incremental R^2 gate & mod_regime switch", "budget-adaptive W_bin in {0,8,12,16}", "MDL-admissible early stop solved_ok()", "overflow/divisibility/xor-nonneg guards", "ATQ cycle/contradiction checks", "delimiter candidate scoring"],
            "complexity": {
                "compute": "4..11 sequential global barrier stages per inference episode; high branch divergence across candidates",
                "memory": "Irregular indirect indexing across frontiers, banks, and variable-length ASTs/strings",
                "logical_data_movement": "Non-contiguous frontier gather (`_stratified_frontier`) + variable-length string slices",
            },
            "current_r2_evidence": {
                "serial_dag_depth": _val("4..11 stages (inference); 32 (L1); 201 (L2)", "MEASURED", "channel_a_deterministic_counts.csv"),
                "wave_candidate_parallelism": _val("95 (D1) up to 5,111 (D2 stratified 38-frontier)", "SOURCE_DERIVED", "channel_a_deterministic_counts.csv"),
                "voc_branch_behavior": _val("P3 ADMIT (+0.05 mod), P4 INTERCEPT (-0.546, b_cap=0), P7 unary-quirk ADMIT despite dr2_bin=-0.170", "MEASURED", "channel_a_deterministic_counts.json"),
                "branch_misprediction_rate": _val(None, "UNKNOWN_UNMEASURED", "perf unavailable in WSL2"),
            },
            "server_implication": "High branch density, early-stop semantics, and short serial-barrier waves strongly favor out-of-order CPU cores with deep branch predictors over rigid SIMT lockstep GPU warps unless batched across thousands of concurrent episodes or candidates.",
        },
        {
            "dim_id": "D5_CACHE_AND_WORKING_SET_CAPACITY",
            "name": "Cache Hierarchy & Working-Set Capacity",
            "operations": ["Per-episode OE bank + elem_bank + mod_banks", "frontier sort buffers", "compiled macro bytecode", "tokenizer & SpanProgram buffers", "process runtime baseline"],
            "complexity": {
                "compute": "N/A (capacity constraint driving hit latency)",
                "memory": "Per-episode compact working set: O((N_bank*(1+P_mod) + N_elem)*(8m+32B) + S_prompt); Multi-tenant server aggregate: O(C_conc * WS_ep + L * WS_macro)",
                "logical_data_movement": "Spills L1d (48 KiB/core) -> L2 (1.25 MiB/core) -> L3 (12 MiB shared) -> DRAM as (N_bank * m * C_conc) scales",
            },
            "current_r2_evidence": {
                "logical_bank_payload_r2": _val("0.1..99.6 KB/ep", "SOURCE_DERIVED", "channel_a_deterministic_counts.csv"),
                "python_tracemalloc_peak_r2": _val("12.0..793.0 KB/ep (inf); 679.3 KB (L2)", "MEASURED", "channel_b_memory_footprint.csv"),
                "process_vm_hwm_r2": _val("38.48..44.73 MB (~38 MB CPython+NumPy runtime)", "MEASURED", "channel_b_memory_footprint.csv"),
                "library_resident_slope": _val("~1.11 KB/macro in Python (L=3: 6.23 KB; L=32: 38.36 KB)", "MEASURED", "channel_b_memory_footprint.json"),
                "l1_l2_l3_residency_status": _val("Single-episode logical payload (<100 KB) fits L2; actual hardware hit/miss rates UNKNOWN_UNMEASURED", "MODEL_ESTIMATED", "lscpu + Channel A/B"),
            },
            "server_implication": "At locked R2 scale, per-episode working set is trivially L2-resident; on future multi-tenant servers (e.g. C_conc=64 with scaled banks), aggregate LLC capacity per core and low-latency random-access DRAM become key sizing parameters to measure.",
        },
        {
            "dim_id": "D6_MEMORY_ACCESS_AND_LOGICAL_DATA_MOVEMENT",
            "name": "Memory Access Pattern & Logical Data Movement (Distinct from DRAM Bandwidth)",
            "operations": ["Sequential prompt/token scan", "frontier materialization & sort", "random hash table read/write", "small-object allocation churn"],
            "complexity": {
                "compute": "Coupled with hash & sort phases",
                "memory": "High allocation churn in Python (12,952 blocks, avg 65.3 B in P7); zero-malloc arena reuse possible in C++",
                "logical_data_movement": "O(S_prompt * N_delim_cands + (N_eval + N_mitm + N_sort) * 8 * m B)",
            },
            "current_r2_evidence": {
                "logical_algo_bytes_moved_r2": _val("0.1..416.8 KB/ep (inf); 1,149.3 KB (L2 30-ep)", "SOURCE_DERIVED", "channel_a_deterministic_counts.csv", "KB", "Strictly logical algorithmic bytes; MUST NOT be equated to measured DRAM bandwidth."),
                "measured_dram_bandwidth_gb_s": _val(None, "UNKNOWN_UNMEASURED", "no hardware PMU/IMC counters in WSL2", "GB/s", "Explicitly unknown; likely near-zero DRAM traffic at R2 scale due to L2/L3 residency, but unverified."),
                "allocator_churn_p7": _val("12,952 live blocks at synth exit, avg 65.3 B/block", "MEASURED", "channel_b_memory_footprint.csv"),
            },
            "server_implication": "Eliminating heap churn via pre-allocated per-worker arenas is mandatory before attributing any memory bottleneck to hardware. Real DRAM bandwidth & LLC miss rate MUST be measured via bare-metal PMU after compiled CPU engine completion.",
        },
        {
            "dim_id": "D7_LEARNING_AND_LIBRARY_UPDATE",
            "name": "Learning Phase (Wake-Sleep Compression & Counterfactual Calibration)",
            "operations": ["Wake pure-elementary synthesis (10 tasks)", "Sleep Plotkin anti-unification O(U^2)", "greedy MDL macro selection & AST rewriting", "macro flat-bytecode compilation", "Counterfactual validation calibration (2 x M_val episodes + Beta-Bernoulli update)", "online per-episode Beta-Bernoulli posterior update"],
            "complexity": {
                "compute": "Wake: O(T_wake * C_synth); Sleep: O(M_max * (U_sleep^2 * |AST| + |C_tmpl| * T_wake * |AST| * 2^{comm})); Calib: O(2 * M_val * C_synth)",
                "memory": "O(L * |body| + T_wake * |AST|) — tiny (<260 KB Python in L1, <680 KB in L2)",
                "logical_data_movement": "79.5 KB (L1), 1,149.3 KB (L2); checkpoint JSON 2,287 B for L=3",
            },
            "current_r2_evidence": {
                "l1_wake_sleep_cpu_ms": _val(8.0644, "MEASURED", "channel_c_timing_summary.csv", "ms", "77.18% Sleep Plotkin/rewrite vs 22.82% Wake synth"),
                "l1_plotkin_and_match_calls": _val("374 plotkin_anti_unify, 2,292 match_template", "MEASURED", "channel_a_deterministic_counts.csv"),
                "l2_val_calib_cpu_ms": _val(40.7349, "MEASURED", "channel_c_timing_summary.csv", "ms", "30 full episodes (15 Model-A + 15 Model-D)"),
                "50ep_online_feedback_leak_check": _val("VmRSS +76 KB over 50 eps (44.59->44.66 MB), zero leak", "MEASURED", "channel_b_memory_footprint.json"),
            },
            "server_implication": "Learning is structurally different from inference (tree anti-unification & commutative backtracking match dominate L1 Sleep). As Wake corpus grows (U_sleep >> 64), O(U^2) Plotkin pairing and library-update synchronization across concurrent inference workers require versioned immutable library snapshots (RCU/copy-on-write) on a server.",
        },
        {
            "dim_id": "D8_CONCURRENCY_ISOLATION_AND_METERING",
            "name": "Concurrent Multi-Tenant Tasks, State Isolation & Strict Resource Metering",
            "operations": ["Per-episode cooperative CPU/wall clock checks", "UTF-8 output-byte truncation guard", "Non-cooperative hard kill & memory limit (RLIMIT_AS/cgroup)", "Full-population zero-masking ledger conservation (A02 omega_metering_r3_v1.0)", "Per-episode state reset / arena isolation"],
            "complexity": {
                "compute": "In-process cooperative guard: O(N_ok / 16) clock reads (~72.6 ns/call Python); Subprocess per-episode fork+cgroup: O(1) OS syscall overhead per episode (~1.80-2.88 ms on WSL2 6.18!)",
                "memory": "Per-worker isolated arena O(WS_ep) + immutable shared library snapshot O(L)",
                "logical_data_movement": "IPC request/response serialization O(S_prompt + max_output_bytes) per episode",
            },
            "current_r2_evidence": {
                "pre_a02_coop_ok_ns": _val(72.63, "MEASURED", "channel_c_timing_full.json ([PRE-A02-GUARD])", "ns/call"),
                "pre_a02_persistent_pipe_ipc_ms": _val(0.694, "MEASURED", "channel_c_timing_full.json (P1 IPC wall vs 0.540 ms in-proc)", "ms"),
                "a02_ic01c_subproc_fork_floor_ms": _val("1.8021..2.8776 ms zero-work combined CPU floor", "MEASURED", "A02 commit 3af4d90 IC01_C_REPORT.md (pending A03 acceptance)", "ms"),
                "a02_conservation_invariant": _val("global_all_episodes == sum(by_category) == sum(by_outcome_class) == sum(by_task_domain), zero B7/H6 omission", "SOURCE_DERIVED", "A02 commit 3af4d90 METERING_INTERFACE.md"),
                "multi_tenant_server_interference": _val(None, "UNKNOWN_UNMEASURED", "Not run; A03 holds exclusive perf lock; multi-thread stress prohibited in PRE02"),
            },
            "server_implication": "CRITICAL SERVER ARCHITECTURE INSIGHT: Once compiled C++ brings episode execution down toward sub-millisecond regimes, per-episode POSIX `fork()` + cgroup creation (`1.80-2.88 ms` measured by A02) would dominate total cost by >10x. A future autonomous compute server requires persistent pre-spawned isolated worker pools with deterministic arena reset, lightweight per-thread/eBPF/hardware CPU accounting, and strict A02/A03-verified full-population metering.",
        },
    ]

    # -----------------------------------------------------------------------
    # Assemble Master COMPUTE_REQUIREMENTS.json
    # -----------------------------------------------------------------------
    payload: Dict[str, Any] = {
        "schema_version": "omega_h_pre02_compute_requirements_v1",
        "stage": "H00-LPM-R2-PRE02",
        "owner_window": "A05",
        "branch": "agy/v3-a05-workload",
        "fixed_input_baselines": {
            "main": "ce279d2560811275d3dceede29020d95a53fccff",
            "A05_workload_baseline": "e986c67268ee62e1ea1143fc205fdc3fee3c7051",
            "A04_gen18_oracle_baseline": "e38dfcbe48e7edb36e8de497900fd8751f248ca9",
            "A02_metering_baseline": "3af4d9027465843081bcf205e14ac95c87e32b86",
        },
        "inherited_a05_artifacts_sha256": {
            "data/omega_h_workload_ir_lpm_r2_v6.json": _sha256(ir_v6_p),
            "data/channel_a_deterministic_counts.csv": _sha256(ch_a_csv_p),
            "data/channel_b_memory_footprint.csv": _sha256(ch_b_csv_p),
            "data/channel_c_timing_summary.csv": _sha256(ch_c_summ_p),
            "data/channel_c_python_vs_intrinsic.csv": _sha256(ch_c_pvi_p),
        },
        "governance_and_scope_locks": {
            "target_product_vision": "Autonomous AI Compute Server (NOT generic server assembly and NOT a single preset ASIC)",
            "g5_gate": "HOLD",
            "h01_gate": "HOLD",
            "a03_perf_exclusivity_respected": True,
            "new_perf_benchmarks_executed": False,
            "gen18_results_applied_to_lpm_r2": False,
            "logical_bytes_equated_to_dram_bandwidth": False,
            "microkernel_gap_claimed_as_e2e_speedup": False,
            "provenance_tiers_definition": {
                "MEASURED": "Directly measured in locked A05 (e986c67) or A02 (3af4d90) / A04 (e38dfcb) empirical runs.",
                "SOURCE_DERIVED": "Exact mathematical/algebraic count or logical byte payload derived deterministically from source code and measured Channel A/B counters.",
                "MODEL_ESTIMATED": "Estimated from isolated micro-kernel floors, analytical scaling formulas, or working-set cache capacity comparisons (NOT direct E2E measurement).",
                "UNKNOWN_UNMEASURED": "Physically unmeasured in current WSL2/PRE02 scope (DRAM bandwidth, hardware LLC/branch PMU counters, physical energy/power, multi-tenant server contention, real E2E compiled C++ speedup).",
            },
        },
        "t01_ir_v6_cost_factor_audit": {
            "inherited_ir_schema": ir_v6["schema_version"],
            "re_profiling_performed": False,
            "six_cost_factor_definitions": [
                "1_math_algorithm_intrinsic",
                "2_python_interpreter_and_object_mgmt",
                "3_string_construction_and_ast",
                "4_hash_access_and_random_memory",
                "5_candidate_search_and_dedup",
                "6_learning_library_maint_and_invocation",
            ],
            "microkernel_floor_assumption_audit": microkernel_audit,
            "per_prototype_cost_decomposition": t01_per_prototype,
        },
        "t02_compute_requirements_model": {
            "workload_scale_parameters": scale_parameters,
            "parametric_scaling_scenarios": scaling_scenarios,
            "eight_requirement_dimensions": eight_dimensions,
            "explicit_unknowns_requiring_future_measurement": [
                "Hardware L1d/L2/L3 cache miss rates and branch misprediction rates (requires bare-metal Linux perf PMU).",
                "Actual DRAM read/write bandwidth and memory latency under compiled single- and multi-tenant execution (requires IMC PMU counters).",
                "Physical energy (mJ/episode) and socket/system power (W) under real load (requires RAPL or external power meter).",
                "Real end-to-end compiled C++/SIMD speedup vs Python OmegaLPMR2 after A04 semantic equivalence verification.",
                "Unified Byte-LM + LPM workload interaction (FastStrongPPMD/CoherentMix currently decoupled from omega_lpm_r2.py).",
                "Gen-21-R3+ algorithmic workload deltas once A01/A03 lock and audit complete.",
            ],
        },
    }

    out_path = PRE02_DIR / "COMPUTE_REQUIREMENTS.json"
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    p = build_compute_requirements()
    print(f"Generated {p} ({p.stat().st_size} bytes)")
