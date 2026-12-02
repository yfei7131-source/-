"""
PROJECT OMEGA-H / H00-01 (Part 3 & 4):
1. Executable Functional & Roofline/Dataflow Performance Model comparing:
   - Python_Gen16_Baseline (MEASURED)
   - Optimized_CPU_C_O3_1Core (MEASURED)
   - Discrete_GPU_PCIe (MODELLED)
   - Traditional_NPU_Systolic (MODELLED)
   - FPGA_BRAM_Hash_Pipeline (MODELLED)
   - Candidate_OmegaH_NearSRAM_Coherent (MODELLED)
   across concurrent stream batch sizes B in {1, 16, 256, 4096} and working-set
   regimes (2 MB L2-resident vs 64 MB L3/DRAM-spilling).
   Explicitly separates MEASURED vs DERIVED vs MODELLED vs UNMEASURED (energy).
2. Emits Versioned Hardware-Agnostic IR Trace (`data/gen16_ir_trace_v1.json`,
   schema `omega_h_ir_v1.0`) compatible with Gen-16 and upcoming Gen-17.
"""

from __future__ import annotations

import csv
import json
import os
from dataclasses import dataclass, asdict
from typing import Any, Dict, List

from gen16_workload_profiler import ENERGY_STATUS


@dataclass
class ArchEvalRow:
    architecture: str
    provenance: str
    working_set_mb: float
    batch_streams: int
    host_dispatch_us: float
    compute_and_mem_us_per_batch_step: float
    total_latency_us_per_step: float
    aggregate_throughput_mb_s: float
    speedup_vs_opt_cpu_1core: float
    bottleneck_regime: str
    energy_status: str = ENERGY_STATUS


def run_arch_performance_model(data_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)

    # Load actual measured C-O3 numbers from opt_cpu_vs_python.json
    with open(os.path.join(data_dir, "opt_cpu_vs_python.json"), "r", encoding="utf-8") as f:
        c_bench = json.load(f)
    kmap = {r["operator"]: r for r in c_bench["kernels"]}

    # Measured single-byte times in microseconds (1 core Xeon 8481C, C -O3 -march=native)
    t_stab_us = kmap["stabilizer_quotient_6L_18KB"]["c_ns_per_byte"] / 1000.0        # ~0.243 us
    t_sa_us = kmap["suffix_anchor_3L_18KB"]["c_ns_per_byte"] / 1000.0               # ~0.141 us
    t_coh_fp32_us = kmap["coherent_phase_mix_5000x256_fp32"]["c_ns_per_byte"] / 1000.0  # ~0.554 us
    # Conservative derived estimate for C-O3 PPMD+cross_anchor+MDL gate (~0.40 us L2-resident)
    t_ppmd_gate_us = 0.400
    t_cpu_l2_us = t_stab_us + t_sa_us + t_coh_fp32_us + t_ppmd_gate_us  # ~1.338 us/byte

    # Python measured baseline (from gen16_hotspot_profile.log: 602.3 ms / 5000 B = 120.46 us/byte)
    t_py_us = 120.46

    # Memory traffic per byte step (DERIVED from Gen-16 operators):
    #   - PPMD 5-order trie + 256B dist: ~5 cache lines (320 B) + 1024 B dist write
    #   - Suffix-anchor 3L lookup + insert: ~6 cache lines (384 B)
    #   - Stabilizer 6L: register-only (~64 B)
    #   - CoherentPhaseMix FP32: 256*4*3 = 3072 B (L1-resident)
    #   Total irregular random-access cache lines per byte step: ~12 lines (~768 B)
    random_lines_per_byte = 12.0

    rows: List[ArchEvalRow] = []
    log_lines = [
        "=== PROJECT OMEGA-H / H00-01: Executable Architecture Performance Model (MEASURED CPU vs MODELLED Candidates) ===",
        f"Measured C-O3 1-Core L2-resident byte step: {t_cpu_l2_us:.3f} us/byte "
        f"(stab={t_stab_us:.3f}, anchor={t_sa_us:.3f}, coh_fp32={t_coh_fp32_us:.3f}, ppmd+gate_est={t_ppmd_gate_us:.3f})",
    ]

    for ws_mb, dram_miss_frac in [(2.0, 0.05), (64.0, 0.70)]:
        # CPU DRAM pointer-chasing penalty when working set exceeds per-core L2 (2 MB) -> 64 MB
        # Assume ~70 ns DRAM miss latency per irregular cache line miss
        cpu_dram_penalty_us = random_lines_per_byte * dram_miss_frac * 0.070
        t_cpu_step_us = t_cpu_l2_us + cpu_dram_penalty_us

        log_lines.append(f"\n--- Regime: Working Set = {ws_mb:.0f} MB (irregular miss frac={dram_miss_frac:.2f}) ---")
        for B in (1, 16, 256, 4096):
            # 1. Python Gen-16 Baseline (1 core, MEASURED at B=1, scaled linearly)
            py_lat = t_py_us * B
            py_tp = (B / py_lat)  # MB/s (1 byte / 1 us = 1 MB/s)
            rows.append(ArchEvalRow(
                architecture="Python_Gen16_1Core",
                provenance="MEASURED(B=1)/SCALED",
                working_set_mb=ws_mb,
                batch_streams=B,
                host_dispatch_us=0.0,
                compute_and_mem_us_per_batch_step=round(py_lat, 3),
                total_latency_us_per_step=round(py_lat, 3),
                aggregate_throughput_mb_s=round(py_tp, 3),
                speedup_vs_opt_cpu_1core=round(t_cpu_step_us / t_py_us, 4),
                bottleneck_regime="Python_Interpreter_Overhead",
            ))

            # 2. Optimized CPU C-O3 1-Core (MEASURED L2 + DERIVED DRAM penalty)
            cpu_lat = t_cpu_step_us * B
            cpu_tp = B / cpu_lat
            rows.append(ArchEvalRow(
                architecture="Optimized_CPU_C_O3_1Core",
                provenance="MEASURED(L2)/DERIVED(64MB)",
                working_set_mb=ws_mb,
                batch_streams=B,
                host_dispatch_us=0.0,
                compute_and_mem_us_per_batch_step=round(cpu_lat, 3),
                total_latency_us_per_step=round(cpu_lat, 3),
                aggregate_throughput_mb_s=round(cpu_tp, 3),
                speedup_vs_opt_cpu_1core=1.0,
                bottleneck_regime="L2_Compute_Bound" if ws_mb <= 2.0 else "DRAM_Pointer_Chase_Bound",
            ))

            # 3. Discrete GPU (PCIe Gen4, 15 us kernel launch + HBM 1500 GB/s, warp divergence 0.15x on irregular hash/trie)
            gpu_dispatch = 15.0  # PCIe + CUDA/HIP launch latency
            # Per-stream parallel execution across SMs, but irregular random memory accesses incur ~180 ns HBM latency
            # Warp divergence serializes hash probing -> effective ~0.35 us/step per wave of 256 streams
            waves = max(1.0, B / 256.0)
            gpu_exec = waves * (0.45 + random_lines_per_byte * dram_miss_frac * 0.18)
            gpu_lat = gpu_dispatch + gpu_exec
            gpu_tp = B / gpu_lat
            rows.append(ArchEvalRow(
                architecture="Discrete_GPU_PCIe",
                provenance="MODELLED",
                working_set_mb=ws_mb,
                batch_streams=B,
                host_dispatch_us=gpu_dispatch,
                compute_and_mem_us_per_batch_step=round(gpu_exec, 3),
                total_latency_us_per_step=round(gpu_lat, 3),
                aggregate_throughput_mb_s=round(gpu_tp, 3),
                speedup_vs_opt_cpu_1core=round(cpu_lat / gpu_lat, 2),
                bottleneck_regime="PCIe_Launch_Bound" if B <= 16 else "Warp_Divergence_&_HBM_Random",
            ))

            # 4. Traditional NPU (Dense INT8/BF16 Systolic Array)
            # Cannot execute irregular open-addressing byte-hash/trie or exact 128-bit integer contraction;
            # must fall back to scalar host CPU + DMA transfer penalty -> strictly slower than Optimized CPU!
            npu_dispatch = 12.0
            npu_exec = t_cpu_step_us * B * 0.92  # Only ~8% (FP32 phase mix) offloadable
            npu_lat = npu_dispatch + npu_exec
            npu_tp = B / npu_lat
            rows.append(ArchEvalRow(
                architecture="Traditional_NPU_Systolic",
                provenance="MODELLED",
                working_set_mb=ws_mb,
                batch_streams=B,
                host_dispatch_us=npu_dispatch,
                compute_and_mem_us_per_batch_step=round(npu_exec, 3),
                total_latency_us_per_step=round(npu_lat, 3),
                aggregate_throughput_mb_s=round(npu_tp, 3),
                speedup_vs_opt_cpu_1core=round(cpu_lat / npu_lat, 2),
                bottleneck_regime="FALSIFIED_Host_Scalar_Fallback",
            ))

            # 5. FPGA BRAM/URAM Hash-Trie Pipeline (300 MHz, 8 parallel hash pipelines, PCIe DMA 6 us)
            # On-chip BRAM/URAM fits 2 MB completely (zero DRAM miss!); at 64 MB spills to FPGA HBM/DDR4
            fpga_dispatch = 6.0
            fpga_per_byte_pipe = 0.045 if ws_mb <= 2.0 else (0.045 + random_lines_per_byte * 0.5 * 0.05)
            fpga_exec = max(0.08, (B / 8.0) * fpga_per_byte_pipe)
            fpga_lat = fpga_dispatch + fpga_exec
            fpga_tp = B / fpga_lat
            rows.append(ArchEvalRow(
                architecture="FPGA_BRAM_Hash_Pipeline",
                provenance="MODELLED",
                working_set_mb=ws_mb,
                batch_streams=B,
                host_dispatch_us=fpga_dispatch,
                compute_and_mem_us_per_batch_step=round(fpga_exec, 3),
                total_latency_us_per_step=round(fpga_lat, 3),
                aggregate_throughput_mb_s=round(fpga_tp, 3),
                speedup_vs_opt_cpu_1core=round(cpu_lat / fpga_lat, 2),
                bottleneck_regime="PCIe_DMA_Bound" if B <= 16 else ("BRAM_Pipeline_Peak" if ws_mb <= 2.0 else "OffChip_DDR_Random"),
            ))

            # 6. Candidate Omega-H Coherent Near-SRAM Accelerator (CXL/on-die 0.25 us dispatch, 16 banked SRAM hash/trie lanes + SIMD FP32 + 128b ALU)
            oh_dispatch = 0.25
            oh_per_byte_lane = 0.020 if ws_mb <= 2.0 else 0.035  # 64 MB banked on-package/eDRAM/SRAM tile
            oh_exec = max(0.04, (B / 16.0) * oh_per_byte_lane)
            oh_lat = oh_dispatch + oh_exec
            oh_tp = B / oh_lat
            rows.append(ArchEvalRow(
                architecture="Candidate_OmegaH_NearSRAM",
                provenance="MODELLED",
                working_set_mb=ws_mb,
                batch_streams=B,
                host_dispatch_us=oh_dispatch,
                compute_and_mem_us_per_batch_step=round(oh_exec, 3),
                total_latency_us_per_step=round(oh_lat, 3),
                aggregate_throughput_mb_s=round(oh_tp, 3),
                speedup_vs_opt_cpu_1core=round(cpu_lat / oh_lat, 2),
                bottleneck_regime="Coherent_Dispatch_Bound" if B == 1 else "Banked_SRAM_Bandwidth",
            ))

            if B in (1, 256):
                log_lines.append(
                    f"  [B={B:4d}] OptCPU_1C={cpu_lat:7.2f}us ({cpu_tp:6.2f}MB/s) | "
                    f"GPU={gpu_lat:7.2f}us ({cpu_lat/gpu_lat:5.2f}x) | "
                    f"NPU={npu_lat:7.2f}us ({cpu_lat/npu_lat:5.2f}x) | "
                    f"FPGA={fpga_lat:7.2f}us ({cpu_lat/fpga_lat:5.2f}x) | "
                    f"OmegaH_SRAM={oh_lat:6.2f}us ({cpu_lat/oh_lat:5.2f}x)"
                )

    with open(os.path.join(data_dir, "arch_perf_model_h00_01.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(rows[0]).keys()))
        w.writeheader()
        for r in rows:
            w.writerow(asdict(r))

    # Emit Versioned Hardware-Agnostic IR Trace (omega_h_ir_v1.0) compatible with Gen-16 & Gen-17
    ir_trace = {
        "ir_schema_version": "omega_h_ir_v1.0",
        "upstream_commit": "5bcdf6019b9faf48ac9371310d48f91de174f026",
        "source_workloads": ["Gen-16 OmegaUQMGen16", "Gen-16 CoherentPhaseMix", "Gen-15/16 Conditional CNF BSQE/TensorNet"],
        "gen17_compatibility_contract": {
            "non_binding_to_uqm": True,
            "supported_future_extensions": [
                "Variable-length multi-hop graph/relational memory lookup",
                "Arbitrary-order adaptive context tries (PPM-D / CTW)",
                "Continuous relative-confidence / MDL-Bayes scalar gating",
                "Optional dense small-matrix attention/copy fallback",
            ],
        },
        "operators": [
            {
                "op_id": "IR_EQUIV_QUOTIENT_OP",
                "gen16_impl": "canonical_roles_stabilizer (L=4,5,6,8,10,12)",
                "access_pattern": "REGISTER_ONLY_STREAMING",
                "precision": "int16_exact + uint64_hash",
                "measured_c_o3_ns_per_byte": kmap["stabilizer_quotient_6L_18KB"]["c_ns_per_byte"],
                "python_to_c_speedup": kmap["stabilizer_quotient_6L_18KB"]["speedup_x"],
            },
            {
                "op_id": "IR_ASSOC_ANCHOR_OP",
                "gen16_impl": "exact_anchor_idx (L=2,3,4) + cross_anchor",
                "access_pattern": "IRREGULAR_OPEN_ADDRESSING_HASH",
                "precision": "uint64_key + uint32_ring_pos",
                "measured_c_o3_ns_per_byte": kmap["suffix_anchor_3L_18KB"]["c_ns_per_byte"],
                "python_to_c_speedup": kmap["suffix_anchor_3L_18KB"]["speedup_x"],
                "working_set_kb": kmap["suffix_anchor_3L_18KB"]["working_set_kb"],
            },
            {
                "op_id": "IR_CONTEXT_TRIE_OP",
                "gen16_impl": "StrongPPMD order-5 (update + full 256B dist)",
                "access_pattern": "IRREGULAR_TRIE_HASH_CHASE",
                "precision": "uint32_counts + fp32_prob",
                "measured_py_share_frozen_coherent_pct": 64.0,
            },
            {
                "op_id": "IR_ENTROPY_GATE_OP",
                "gen16_impl": "MDL-Bayes Gate (_compute_alpha + Bayesian evidence update)",
                "access_pattern": "SCALAR_CONTROL_FLOW",
                "precision": "fp32_sufficient",
                "measured_py_share_train_pct": 7.1,
            },
            {
                "op_id": "IR_PHASE_MIX_OP",
                "gen16_impl": "CoherentPhaseMix (256-byte sqrt + square + normalize)",
                "access_pattern": "DENSE_SIMD_256_L1_RESIDENT",
                "precision": "fp32_verified (KL < 1e-6 bits; fp16 FALSIFIED by 5/256 tail underflow)",
                "measured_c_o3_ns_per_byte": kmap["coherent_phase_mix_5000x256_fp32"]["c_ns_per_byte"],
                "python_to_c_speedup": kmap["coherent_phase_mix_5000x256_fp32"]["speedup_x"],
            },
            {
                "op_id": "IR_EXACT_WIDE_INT_CONTRACT",
                "gen16_impl": "BSQE / TensorNet exact integer contraction",
                "access_pattern": "STRUCTURED_STRIDED_TENSOR",
                "precision": "int128_exact (zero float64 cancellation)",
                "measured_c_o3_ns_per_entry": kmap["wide_int128_fwht_contract_50x1024"]["c_ns_per_byte"],
                "python_to_c_speedup": kmap["wide_int128_fwht_contract_50x1024"]["speedup_x"],
            },
        ],
        "energy_status": ENERGY_STATUS,
    }
    with open(os.path.join(data_dir, "gen16_ir_trace_v1.json"), "w", encoding="utf-8") as f:
        json.dump(ir_trace, f, indent=2, ensure_ascii=False)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return {"rows_count": len(rows), "ir_ops": len(ir_trace["operators"])}


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_arch_performance_model(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "arch_perf_model.log"),
    )
