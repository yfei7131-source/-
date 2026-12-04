"""PROJECT Ω-H / A05 — Programmatic Builder for Versioned Workload IR v6 (`omega_h_workload_ir_lpm_r2_v6.json`).

Synthesizes the structured Workload IR directly from verified Channel A, Channel B, and Channel C
datasets, explicitly inheriting and diffing against `omega_h_workload_ir_gen20_v4`,
`omega_h_workload_ir_gen21_v5`, `OMEGA_H_INTERFACE_DELTA_R1.md`, and `OMEGA_H_INTERFACE_DELTA_R2.md`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from prototypes import OUT_ROOT


def build_ir_v6() -> Path:
    data_dir = OUT_ROOT / "data"
    proto_mat = json.loads((data_dir / "prototype_matrix.json").read_text(encoding="utf-8"))
    static_ast = json.loads((data_dir / "channel_a_static_ast_inventory.json").read_text(encoding="utf-8"))
    ch_a = json.loads((data_dir / "channel_a_deterministic_counts.json").read_text(encoding="utf-8"))
    ch_b = json.loads((data_dir / "channel_b_memory_footprint.json").read_text(encoding="utf-8"))
    ch_c = json.loads((data_dir / "channel_c_timing_full.json").read_text(encoding="utf-8"))

    ch_a_by_id = {r["proto_id"]: r for r in ch_a["records"]}
    ch_b_by_id = {r["proto_id"]: r for r in ch_b["prototype_records"]}
    ch_c_pvi = {r["proto_id"]: r for r in ch_c["python_vs_intrinsic_decomposition"]}

    # Summarize cross-prototype evidence ranges cleanly
    inf_ids = [p["proto_id"] for p in proto_mat["prototypes"] if p["phase"] == "inference"]
    num_inf_ids = [pid for pid in inf_ids if ch_a_by_id[pid]["summary_metrics"]["n_samples_m"] > 0]

    max_bank = max(ch_a_by_id[pid]["summary_metrics"]["bank_size_max"] for pid in num_inf_ids)
    max_elem_bank = max(ch_a_by_id[pid]["summary_metrics"]["elem_bank_size_max"] for pid in num_inf_ids)
    max_peak_heap_kb = round(max(ch_b_by_id[pid]["tracemalloc_peak_bytes"] for pid in inf_ids) / 1024.0, 2)
    max_logical_bank_kb = round(max(ch_a_by_id[pid]["summary_metrics"]["logical_bank_payload_bytes"] for pid in num_inf_ids) / 1024.0, 2)
    max_algo_bytes_kb = round(max(ch_a_by_id[pid]["summary_metrics"]["logical_total_algo_bytes"] for pid in inf_ids) / 1024.0, 2)

    py_cal = ch_c["python_overhead_micro_calibration"]
    c_cal = ch_c["native_c_o3_intrinsic_floor_calibration"]["median_ns_per_op"]
    bloat = ch_b["data_structure_object_bloat"]

    ir: Dict[str, Any] = {
        "schema_version": "omega_h_workload_ir_lpm_r2_v6",
        "compatible_with": [
            "omega_h_ir_v1.0",
            "omega_h_workload_ir_gen19_v3",
            "omega_h_workload_ir_gen20_v4",
            "omega_h_workload_ir_gen21_v5",
        ],
        "inherits_interface_documents": [
            "rounds/gen20/OMEGA_H_INTERFACE_GEN20.md",
            "rounds/gen20/data/omega_h_workload_ir_gen20_v4.json",
            "rounds/gen21/OMEGA_H_INTERFACE_GEN21.md",
            "rounds/gen21/data/omega_h_workload_ir_gen21_v5.json",
            "rounds/gen21-r1/interface/OMEGA_H_INTERFACE_DELTA_R1.md",
            "rounds/gen21-r2/interface/OMEGA_H_INTERFACE_DELTA_R2.md",
        ],
        "locked_execution_baseline_commit": "ce279d2560811275d3dceede29020d95a53fccff",
        "historical_archive_baseline_commit": "d487f1d1a5e7c9c50b16d22563711aa1fb4defff",
        "target_software": {
            "name": "OmegaLPMR2",
            "source_files": static_ast["files"],
            "sha256_manifest_verified": f"{ch_a['gen21_r2_sha256_verified_files']}/27 PASS",
            "architecture_frozen": False,
            "r3_delta_status": "DEFERRED_PENDING_GEN21_R3_LOCK_AND_AUDIT",
            "gen18_cpp_engine_equivalence_disclaimer": static_ast["gen18_cpp_engine_overlap_note"],
        },
        "governance_and_measurement_status": {
            "h01_gate_status": "HOLD",
            "hardware_architecture_preset": "NONE (hardware-neutral)",
            "cpu_pmu_cache_miss_and_dram_bw": "UNMEASURED (perf not installed; kernel.perf_event_paranoid=2)",
            "cache_residency_assessment": "ESTIMATED_FROM_LOGICAL_WORKING_SET (<100 KB logical payload vs 7.5 MiB L2 / 12 MiB L3)",
            "physical_energy_power": "UNMEASURED (no RAPL /sys/class/powercap sensors in WSL2)",
            "resource_guard_provenance": "[PRE-A02-GUARD] (inherits audited Gen-21-R2 G4 defects until A02/A03 lock)",
            "three_channel_isolation_verified": {
                "channel_a": "STATIC_AND_DETERMINISTIC_COUNTS_ONLY (zero timing)",
                "channel_b": "ISOLATED_SUBPROCESS_MEMORY_ONLY (tracemalloc + /proc/self/status + ru_maxrss, zero timing)",
                "channel_c": "LOCKED_ZERO_INSTRUMENTATION_NS_TIMING (/tmp/omega_v3_shared/heavy_bench.lock, 1 thread, 5 repeats)",
            },
        },
        "platform_measured_on": {
            "platform": ch_c["platform"],
            "python_version": ch_c["python_version"],
            "thread_env": ch_c["thread_env"],
            "cpu_model": "Intel(R) Core(TM) 5 210H (6C/12T; L1d 288 KiB total / 48 KiB per core; L2 7.5 MiB total / 1.25 MiB per core; L3 12 MiB; AVX2/FMA/AVX-VNNI/BMI2)",
            "compiler_used_for_c_floor": ch_c["native_c_o3_intrinsic_floor_calibration"]["compiler"],
        },
        "lineage_delta_vs_gen20_v4_and_r2": [
            {
                "operator_id": "STRATIFIED_DUAL_BANK_FRONTIER_SELECT",
                "status_vs_gen20_v4": "ADDED_IN_R2",
                "origin_ref": "OMEGA_H_INTERFACE_DELTA_R2.md#1",
                "link": "LINK_1_STRATIFIED_DUAL_BANK_FRONTIER",
                "change_summary": "Splits OE bank into elem_bank (pure-elementary Depth 0/1) and bank (all DAGs) with disjoint union Top_W_elem(elem_bank) U Top_W_lib(bank \\ F_elem).",
            },
            {
                "operator_id": "INCREMENTAL_R2_VOC_GATE",
                "status_vs_gen20_v4": "ADDED_IN_R2 (replaces R1 raw Pearson VOI_ANYTIME_METAREASONER_GATE)",
                "origin_ref": "OMEGA_H_INTERFACE_DELTA_R2.md#2",
                "link": "LINK_2_INCREMENTAL_R2_VOC_GATE",
                "change_summary": "Computes delta_R2 = R2_macro - R2_elem1 over Stage-1 signatures, modular regime check, posterior filter theta>=0.30, and budget-adaptive binary width W_bin in {0,8,12,16}.",
            },
            {
                "operator_id": "OBS_SIGNATURE_EVAL_AND_DEDUP",
                "status_vs_gen20_v4": "MODIFIED_FROM_GEN20_V4_AND_R1 (extends OE_BOTTOM_UP_SYNTHESIZER + COMPILED_FLAT_MACRO_EVAL)",
                "origin_ref": "OMEGA_H_INTERFACE_GEN20.md + DELTA_R1#1",
                "link": "LINK_3_OBS_SIGNATURE_EVAL_AND_DEDUP",
                "change_summary": "Vector-lane int64[m] elementary ops + post-order flat bytecode macro VM + OE bank dedup + slotted KNode (currently burdened by recursive canonicalize_comm/.pretty() in Python).",
            },
            {
                "operator_id": "LIBRARY_LOOKUP_AND_MITM_RETRIEVAL",
                "status_vs_gen20_v4": "MODIFIED_FROM_GEN20_V4 (extends OE_BOTTOM_UP_SYNTHESIZER + WAKE_SLEEP_LIBRARY_COMPRESSOR)",
                "origin_ref": "OMEGA_H_INTERFACE_GEN20.md + Gen21_v5",
                "link": "LINK_4_LIBRARY_LOOKUP_AND_MITM_RETRIEVAL",
                "change_summary": "Adds 5-op group-inverse MITM probes (add/sub1/sub2/mul/xor), Euclidean GCD congruence, prime mod_banks[p] residue MITM, and Sleep-phase Plotkin anti-unification.",
            },
            {
                "operator_id": "COMPOSITIONAL_PROGRAM_SEARCH_AND_VERIFY",
                "status_vs_gen20_v4": "MODIFIED_FROM_GEN20_V4",
                "origin_ref": "OMEGA_H_INTERFACE_GEN20.md + Gen21_v5",
                "link": "LINK_5_COMPOSITIONAL_PROGRAM_SEARCH",
                "change_summary": "Anytime 2-stage / 3-depth synthesis orchestration with MDL-admissible early stop (best_sol_cost <= null_bits - 4.5), top-16 uniqueness verification, and counterfactual validation calibration.",
            },
            {
                "operator_id": "ZERO_WHITELIST_CHUNKED_MDL_SEPARATOR_AND_SPAN",
                "status_vs_gen20_v4": "MODIFIED_FROM_R1 (extends ZERO_WHITELIST_NGRAM_MDL_SEPARATOR)",
                "origin_ref": "OMEGA_H_INTERFACE_DELTA_R1.md#4 + omega_lpm_r2.py:L56-L285",
                "link": "LINK_6_PARSE_STATE_BUILD_AND_DATA_MOVEMENT",
                "change_summary": "Chunked 1024-char C-regex Unicode tokenization, 1-to-3-token recurring delimiter mining, 2-part MDL scoring, and interruptible SpanProgram induction/execution.",
            },
            {
                "operator_id": "CYCLE_SAFE_BOUNDED_ATQ",
                "status_vs_gen20_v4": "INHERITED_FROM_GEN20_V4 (with 512B budget checkpoints)",
                "origin_ref": "OMEGA_H_INTERFACE_GEN20.md",
                "link": "LINK_5_COMPOSITIONAL_PROGRAM_SEARCH",
                "change_summary": "Same OrderedDict bounded edge table (window=512, max_edges=256) and cycle/contradiction abstention, adding 512-byte cooperative clock checkpoints.",
            },
            {
                "operator_id": "UNIFIED_OUTPUT_BYTE_GUARD",
                "status_vs_gen20_v4": "INHERITED_FROM_GEN20_V4",
                "origin_ref": "OMEGA_H_INTERFACE_GEN20.md",
                "link": "LINK_7_RESOURCE_GUARD_AND_ABORT_PRE_A02",
                "change_summary": "Unchanged UTF-8-safe byte truncation + EOS check on all non-abstain exits.",
            },
            {
                "operator_id": "DUAL_CLOCK_AND_SUBPROCESS_WATCHDOG",
                "status_vs_gen20_v4": "ADDED_IN_R2 [PRE-A02-GUARD]",
                "origin_ref": "OMEGA_H_INTERFACE_DELTA_R2.md#3",
                "link": "LINK_7_RESOURCE_GUARD_AND_ABORT_PRE_A02",
                "change_summary": "Simultaneous CPU + monotonic wall cooperative controller (16-tick stride) + GC suspend + optional persistent forked worker (RLIMIT_AS + SIGKILL). Tagged [PRE-A02-GUARD] due to REVIEW.md G4 metering defects.",
            },
            {
                "operator_id": "FAST_PPMD_AND_SPARSE_COHERENT_LM",
                "status_vs_gen20_v4": "DECOUPLED_NOT_EXECUTED_IN_LPM_R2",
                "origin_ref": "OMEGA_H_INTERFACE_GEN20.md + Gen21_v5",
                "link": "NONE_SEPARATE_MODULE",
                "change_summary": "Present in Gen-20 v4 and Gen-21 v5 as a separate byte-level LM module; NOT imported or invoked by rounds/gen21-r2/src/omega_lpm_r2.py.",
            },
        ],
        "operators_v6": [
            {
                "op_id": "OP_L1_STRATIFIED_DUAL_BANK_FRONTIER_SELECT",
                "link": "LINK_1_STRATIFIED_DUAL_BANK_FRONTIER",
                "source_symbols": ["_sorted_frontier", "_stratified_frontier", "KNode.size"],
                "input_shapes_and_dtypes": {
                    "bank": f"Dict[int64[m], (fp64, AST)], observed 7..{max_bank} entries",
                    "elem_bank": f"Dict[int64[m], (fp64, AST)], observed 7..{max_elem_bank} entries",
                    "caps": "W_elem in {16, 32}, W_lib in {2, 6, 16}, f0=18",
                },
                "output_shape_and_dtype": "List[(fp64 cost, AST node, int64[m] sig)] of length <= 38",
                "memory_access_pattern": "HASH_TABLE_SCAN_AND_SMALL_SORT (L1d/L2 resident; <100 KB logical)",
                "parallelism": {
                    "serial_barrier": True,
                    "internal_parallelism": "Low-to-medium (sort/top-k over 50..1,200 compact records; partial_sort/radix-bucket O(N))",
                },
                "measured_evidence": {
                    "channel_a_frontier_items_sorted_range": "5..978 items/ep (inference); 2,420 items (L2 calib)",
                    "channel_a_knode_size_calls_range": "8..3,548 calls/ep (recursive AST walk inside sort key)",
                    "channel_c_py_sort_ns_per_item": py_cal["py_frontier_sort_per_item"]["median_ns_per_call"],
                    "channel_c_c_o3_floor_ns_per_item": c_cal["ns_frontier_sort_per_item"],
                    "python_vs_c_floor_amp_x": round(py_cal["py_frontier_sort_per_item"]["median_ns_per_call"] / c_cal["ns_frontier_sort_per_item"], 1),
                },
            },
            {
                "op_id": "OP_L2_INCREMENTAL_R2_VOC_GATE",
                "link": "LINK_2_INCREMENTAL_R2_VOC_GATE",
                "source_symbols": ["_compute_r2_incremental_voc", "_r2_determination", "posterior_utility"],
                "input_shapes_and_dtypes": {
                    "var_sigs": "int64[k, m] (k in 1..5, m in 5..6)",
                    "elem_d1_sigs": f"int64[N_e, m] (N_e in 35..{max_elem_bank})",
                    "target_sig": "int64[m]",
                    "macro_posteriors": "fp64[L] (L=3 clean, L=8 corrupted stress)",
                },
                "output_shape_and_dtype": "voc_scores: fp64[L], delta_r2: fp64[L], mod_regime: bool, lib_applicable: bool, W_bin: int",
                "precision_contract": "FP64 variance/correlation accumulation (exact R^2 in [0, 1])",
                "memory_access_pattern": "STREAMING_SMALL_VECTOR_DOT (L1d resident, <8 KB)",
                "parallelism": {
                    "serial_barrier": True,
                    "data_lane_parallelism": "m = 5..6 fp64 lanes",
                    "candidate_parallelism": "Embarrassingly parallel across N_e elem signatures and L*(k + 6) macro probes",
                },
                "measured_evidence": {
                    "channel_a_r2_calls_per_stage2_ep": "53..195 calls/ep (scales O(k^2) via elem_bank size)",
                    "channel_a_branch_examples": {
                        "P3_LIB_HIT_MOD_COMP": "mod_regime=True, delta_r2_bin=+0.05 -> ADMIT",
                        "P4_N3_NEG_TRANSFER": "mod_regime=False, delta_r2_bin=-0.546 -> INTERCEPT (b_cap=0)",
                        "P7_B7_UNIDENTIFIABLE_NOISE": "delta_r2_bin=-0.170, but unary LIB_0/2 >= -0.12 -> ADMIT (code quirk identified)",
                    },
                    "channel_c_stage_share_pct_range": "1.5%..11.7% of Stage-2 inference CPU",
                    "channel_c_py_r2_ns_per_call": py_cal["py_r2_determination"]["median_ns_per_call"],
                    "channel_c_c_o3_floor_ns_per_call": c_cal["ns_r2_det"],
                    "python_vs_c_floor_amp_x": round(py_cal["py_r2_determination"]["median_ns_per_call"] / c_cal["ns_r2_det"], 1),
                },
            },
            {
                "op_id": "OP_L3_OBS_SIGNATURE_EVAL_AND_DEDUP",
                "link": "LINK_3_OBS_SIGNATURE_EVAL_AND_DEDUP",
                "source_symbols": ["_eval_binary_on_sigs", "compile_macro_sig_fn._run", "register_sig", "canonicalize_comm", "KNode.pretty"],
                "input_shapes_and_dtypes": {
                    "operands": "Two (or one) int64[m] vectors, m in 5..6, bounded |v| <= 1e8",
                    "opcodes": "5 elementary {add, sub, mul, max, xor} + compiled flat macro register bytecode",
                },
                "output_shape_and_dtype": "Optional[int64[m]] + boolean bank insertion / dedup prune decision",
                "precision_contract": "Exact signed int64 arithmetic with exact |v| <= 100,000,000 overflow guard; xor requires >= 0",
                "memory_access_pattern": "REGISTER_SIMD_ARITH + IRREGULAR_L1_L2_HASH_INSERT (<100 KB logical, 5.3x-8.3x Python heap bloat)",
                "parallelism": {
                    "data_lane_parallelism": "m = 5..6 int64 lanes (fits 2x AVX2 256-bit int64 vectors)",
                    "candidate_parallelism": "95..5,111 independent candidate evaluations per depth wave before hash-table dedup reduction",
                },
                "measured_evidence": {
                    "channel_a_dedup_collision_rate_range": "16.5%..36.9% of register_sig calls discarded as duplicates AFTER AST canonicalization",
                    "channel_a_canonicalize_comm_calls_max": ch_a_by_id["P7_B7_UNIDENTIFIABLE_NOISE"]["summary_metrics"]["canonicalize_comm_calls"],
                    "channel_a_pretty_calls_max": ch_a_by_id["P7_B7_UNIDENTIFIABLE_NOISE"]["summary_metrics"]["knode_pretty_calls"],
                    "channel_b_sig6_bloat_ratio_x": bloat["sig6_tuple"]["bloat_ratio_x"],
                    "channel_b_knode_bloat_ratio_x": bloat["knode_7node_ast"]["bloat_ratio_x"],
                    "channel_b_bank_1k_bloat_ratio_x": bloat["oe_bank_1000_entries"]["bloat_ratio_x"],
                    "channel_c_py_binary_op_ns": py_cal["py_eval_binary_on_sigs"]["median_ns_per_call"],
                    "channel_c_c_o3_binary_op_ns": c_cal["ns_binary_op"],
                    "channel_c_py_macro_bin_ns": py_cal["py_macro_vm_binary"]["median_ns_per_call"],
                    "channel_c_c_o3_macro_3op_ns": c_cal["ns_macro_3op"],
                    "channel_c_py_canon_depth2_ns": py_cal["py_canonicalize_comm_depth2"]["median_ns_per_call"],
                    "channel_c_c_o3_canon_tag_ns": c_cal["ns_canon_id_tag"],
                },
            },
            {
                "op_id": "OP_L4_LIBRARY_LOOKUP_AND_MITM_RETRIEVAL",
                "link": "LINK_4_LIBRARY_LOOKUP_AND_MITM_RETRIEVAL",
                "source_symbols": ["check_solution_and_mitm", "_is_prime", "plotkin_anti_unify", "match_template", "rewrite_ast_with_macro"],
                "input_shapes_and_dtypes": {
                    "candidate_sig": "int64[m]",
                    "target_sig": "int64[m]",
                    "banks": "bank (<=1,178 entries) + mod_banks[p] (up to 3 primes p in [3..31], <=902 entries)",
                    "sleep_corpus": "List[KNode] (<=10 solved ASTs in Wake-Sleep L1)",
                },
                "output_shape_and_dtype": "Candidate solutions (fp64 cost, KNode AST) or admitted LearnedSubroutine templates",
                "precision_contract": "Exact int64 group inverses (t-s, s-t, s+t, t//s, t^s, (t-s)%p) + exact Euclidean GCD + FP64 MDL bits",
                "memory_access_pattern": "RANDOM_HASH_PROBE_L1_L2 (5-8 probes per inserted sig; read-heavy bank + write-on-miss mod_banks)",
                "parallelism": {
                    "data_lane_parallelism": "m = 5..6 lanes per inverse key",
                    "probe_parallelism": "5 independent inverse probes (add/sub1/sub2/mul/xor) + |mitm_moduli| modular probes per candidate",
                },
                "measured_evidence": {
                    "channel_a_mitm_lookups_range": "29..4,400 lookups/ep (inference); 10,078 (L2 calib)",
                    "channel_a_mitm_hit_rate_range": "0.00% (unidentifiable) to 3.45% (P1 simple)",
                    "channel_a_sleep_plotkin_calls_L1": ch_a_by_id["L1_LEARN_WAKE_SLEEP"]["summary_metrics"]["plotkin_anti_unify_calls"],
                    "channel_a_sleep_match_template_calls_L1": ch_a_by_id["L1_LEARN_WAKE_SLEEP"]["summary_metrics"]["match_template_calls"],
                    "channel_b_library_resident_bytes_per_macro": "~1,110 B/macro incremental in Python (L=3: 6.23 KB; L=32: 38.36 KB)",
                    "channel_c_py_mitm_5probes_ns": py_cal["py_mitm_5probes_py"]["median_ns_per_call"],
                    "channel_c_c_o3_mitm_bundle_ns": c_cal["ns_mitm_bundle"],
                    "channel_c_sleep_share_of_L1_pct": ch_c["coarse_phase_breakdowns"]["L1_LEARN_WAKE_SLEEP"]["stage_shares_pct"]["voc_gate_pct"],
                },
            },
            {
                "op_id": "OP_L5_COMPOSITIONAL_PROGRAM_SEARCH_AND_ATQ",
                "link": "LINK_5_COMPOSITIONAL_PROGRAM_SEARCH",
                "source_symbols": ["synthesize", "_expand_elementary_binary", "_expand_macros", "eval_knode_single", "CycleSafeBoundedATQR2.rollout_with_cycle_guard"],
                "input_shapes_and_dtypes": {
                    "samples": "List[(int64[k], int64)] (m=5..6 demos, k=1..5)",
                    "query": "int64[k] or UTF-8 bytes (ATQ graph <= 512 window, <= 256 edges)",
                },
                "output_shape_and_dtype": "Verified unique scalar int64 prediction or ATQ byte sequence or <ABSTAIN>",
                "precision_contract": "Exact int64 eval + FP64 MDL threshold (gain >= 4.5 bits) + exact uniqueness check over top-16 ASTs",
                "memory_access_pattern": "CONTROL_FLOW_ORCHESTRATION + SMALL_DAG_TRAVERSAL",
                "parallelism": {
                    "serial_critical_path_depth": "4..11 coarse sequential barrier stages per inference episode",
                    "candidate_wave_parallelism": "95 (D1 2-arg) to 5,111 (D2 stratified 38-frontier) independent pairs per wave; early-stop introduces speculative work trade-off",
                },
                "measured_evidence": {
                    "channel_c_synth_share_complex_eps_pct": "51.9%..93.1% of E2E inference CPU",
                    "channel_c_atq_cycle_total_cpu_ms": ch_c["e2e_summaries"]["P6b_ACTIVE_REFUSAL_ATQ_CYCLE"]["median_cpu_ms"],
                },
            },
            {
                "op_id": "OP_L6_PARSE_STATE_BUILD_AND_SPAN",
                "link": "LINK_6_PARSE_STATE_BUILD_AND_DATA_MOVEMENT",
                "source_symbols": ["parse_fewshot_mdl_r2", "tokenize_spans_unicode_interruptible", "_extract_structural_delimiter_candidates_r2", "SpanProgramInducerR2.induce", "SpanProgramR2.execute"],
                "input_shapes_and_dtypes": {
                    "prompt": "UTF-8 str (14 B to 15,069 B across prototypes; up to 100 KB in stress)",
                    "tokens": "List[(str, bool)] chunked in 1,024-char Unicode slices",
                },
                "output_shape_and_dtype": "List[(lhs, rhs)] demos, query str, rec_sep str, optional SpanProgramR2, or parsed int64 tuples",
                "precision_contract": "Exact UTF-8 string spans + FP64 2-part MDL scoring + ambiguity margin >= 2.0 bits",
                "memory_access_pattern": "LINEAR_STRING_SCAN_AND_RETOKENIZATION (dominant on short episodes and 15KB prompts)",
                "parallelism": {
                    "candidate_parallelism": "Up to 24 delimiter candidates evaluated independently in parse_fewshot_mdl_r2",
                },
                "measured_evidence": {
                    "channel_a_tokenize_chunks_range": "15..168 chunks/ep (short 56B prompt still re-tokenized 60x across delimiter candidates!)",
                    "channel_b_p5c_15kb_peak_heap_kb": round(ch_b_by_id["P5c_TIGHT_4MS_SPAN_5K"]["tracemalloc_peak_bytes"] / 1024.0, 2),
                    "channel_c_parse_share_p1_pct": ch_c["coarse_phase_breakdowns"]["P1_SIMPLE_KNOWN"]["stage_shares_pct"]["parse_pct"],
                    "channel_c_parse_share_p5a_2ms_pct": ch_c["coarse_phase_breakdowns"]["P5a_TIGHT_2MS_MATH"]["stage_shares_pct"]["parse_pct"],
                    "channel_c_parse_span_share_p5c_pct": round(
                        ch_c["coarse_phase_breakdowns"]["P5c_TIGHT_4MS_SPAN_5K"]["stage_shares_pct"]["parse_pct"]
                        + ch_c["coarse_phase_breakdowns"]["P5c_TIGHT_4MS_SPAN_5K"]["stage_shares_pct"]["span_pct"],
                        2,
                    ),
                },
            },
            {
                "op_id": "OP_L7_RESOURCE_GUARD_AND_ABORT_PRE_A02",
                "link": "LINK_7_RESOURCE_GUARD_AND_ABORT_PRE_A02",
                "provenance_tag": "[PRE-A02-GUARD]",
                "source_symbols": ["EndToEndBudgetController.ok", "enforce_output_byte_budget", "ExternalEpisodeMeter", "IsolatedSubprocessExecutor"],
                "input_shapes_and_dtypes": {
                    "clocks": "int64 ns (CLOCK_PROCESS_CPUTIME_ID + CLOCK_MONOTONIC)",
                    "output_bytes": "bytes <= max_output_bytes (default 64 B)",
                },
                "output_shape_and_dtype": "bool continue/abort + UTF-8-safe bounded bytes + external meter record",
                "precision_contract": "1 ns clock resolution; 16-tick check stride; exact UTF-8 boundary check",
                "memory_access_pattern": "SCALAR_REGISTER_VDSO + OPTIONAL_FORK_PIPE_IPC",
                "measured_evidence": {
                    "channel_a_ok_calls_range": "34..3,682 calls/ep (inference); 11,325 calls (L2 calib)",
                    "channel_c_py_ok_strided_ns": py_cal["py_budget_ok_strided_pre_a02"]["median_ns_per_call"],
                    "channel_c_subprocess_fork_spawn_ms": ch_c["pre_a02_guard_analysis"]["subprocess_watchdog"]["initial_fork_spawn_wall_ms"],
                    "channel_c_subprocess_p1_ipc_wall_ms": ch_c["pre_a02_guard_analysis"]["subprocess_watchdog"]["p1_ipc_median_wall_ms"],
                    "channel_c_sigkill_wall_ms_6ms_cap": {
                        "infinite_cpu": ch_c["pre_a02_guard_analysis"]["subprocess_watchdog"]["noncoop_infinite_cpu_6ms"]["termination_wall_ms"],
                        "sleep_stall": ch_c["pre_a02_guard_analysis"]["subprocess_watchdog"]["noncoop_sleep_stall_6ms"]["termination_wall_ms"],
                    },
                    "known_pre_a02_limitations": ch_c["pre_a02_guard_analysis"]["known_audit_limitations"],
                },
            },
        ],
        "aggregate_workload_envelope": {
            "inference_working_set_logical_bank_kb_max": max_logical_bank_kb,
            "inference_working_set_python_tracemalloc_peak_kb_max": max_peak_heap_kb,
            "inference_algo_data_moved_kb_max": max_algo_bytes_kb,
            "inference_process_vm_hwm_mb_range": "38.5..44.7 MB (dominated by ~38 MB CPython+NumPy runtime, not LPM state)",
            "python_to_c_o3_intrinsic_amplification_range_numeric": "97.6x..830.4x (98.98%..99.88% Python overhead share)",
            "python_to_c_o3_intrinsic_amplification_15kb_regex_span": "10.4x (90.41% Python overhead share)",
            "hardware_necessity_verdict": "NO_DEDICATED_HARDWARE_JUSTIFIED_PRE_OPTIMIZED_CPP_BASELINE (H01 remains HOLD)",
        },
        "prototype_evidence_index": [
            {
                "proto_id": p["proto_id"],
                "phase": p["phase"],
                "channel_a_evals": ch_a_by_id[p["proto_id"]]["summary_metrics"]["evals"],
                "channel_a_prim_ops": ch_a_by_id[p["proto_id"]]["summary_metrics"]["prim_ops"],
                "channel_a_logical_algo_kb": round(ch_a_by_id[p["proto_id"]]["summary_metrics"]["logical_total_algo_bytes"] / 1024.0, 2),
                "channel_b_tracemalloc_peak_kb": round(ch_b_by_id[p["proto_id"]]["tracemalloc_peak_bytes"] / 1024.0, 2),
                "channel_b_vm_hwm_mb": round(ch_b_by_id[p["proto_id"]]["vm_hwm_bytes"] / (1024 * 1024), 2),
                "channel_c_median_cpu_ms": ch_c["e2e_summaries"][p["proto_id"]]["median_cpu_ms"],
                "channel_c_c_o3_floor_us": ch_c_pvi[p["proto_id"]]["c_o3_intrinsic_floor_total_us"],
                "channel_c_amp_x": ch_c_pvi[p["proto_id"]]["implied_python_to_intrinsic_amp_x"],
            }
            for p in proto_mat["prototypes"]
        ],
    }

    out_path = data_dir / "omega_h_workload_ir_lpm_r2_v6.json"
    out_path.write_text(json.dumps(ir, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path


if __name__ == "__main__":
    p = build_ir_v6()
    print(f"Built versioned Workload IR v6 at {p}")
