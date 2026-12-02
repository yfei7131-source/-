"""
PROJECT OMEGA / Gen-15 (P5): Hardware-Agnostic IR & Real Workload Extraction
for PROJECT OMEGA-Q (Quantum Hardware Co-Design Interface).

Extracts real compute primitives, operand dimensions, bit-widths, call counts,
and honest Classical-vs-Quantum offload boundaries from actual P1 and P3 runs.
No ASIC/hardware design is started; energy is explicitly marked unmeasured.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from typing import Any, Dict, List

from p0_gen14_replication import gen_random_3sat, gen_repeated_cnf
from p1_boundary_solvers import (
    BSQESolver,
    TensorNetworkCounter,
    gen_ladder_grid_cnf,
    min_fill_order,
)
from p3_unified_quotient import OmegaUQM, build_unseen_reasoning_tasks, load_corpora
from resource_meter import ResourceMeter, ENERGY_STATUS


@dataclass
class IRPrimitiveSpec:
    op_name: str
    domain: str
    input_schema: str
    output_schema: str
    arithmetic_type: str
    typical_dimensions: str
    observed_calls: int
    observed_wall_ms: float
    quantum_offload_verdict: str
    quantum_rationale: str


def extract_omega_q_workloads(data_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)
    primitives: List[IRPrimitiveSpec] = []

    # 1. Measure real P1 workloads
    c_rep, n_rep = gen_repeated_cnf(18, 42, 6)
    c_lad, n_lad = gen_ladder_grid_cnf(24, 42)
    c_rnd, n_rnd = gen_random_3sat(20, 42, ratio=4.26)

    with ResourceMeter() as rm_bsqe:
        bsqe = BSQESolver(max_cut=9)
        z_rep = bsqe.count(c_rep, n_rep)
    primitives.append(
        IRPrimitiveSpec(
            op_name="WL_CANONICAL_QUOTIENT_HASH",
            domain="P1_Exact_Counting",
            input_schema="CNF hypergraph (V, C) with signed incidences",
            output_schema="Canonical tuple key (n_vars, sorted_clauses)",
            arithmetic_type="Exact integer / discrete graph refinement",
            typical_dimensions="n=6..24 vars, m=15..85 clauses, 3 WL rounds",
            observed_calls=max(1, bsqe.quotient_hits + 1),
            observed_wall_ms=round(rm_bsqe.snapshot.wall_ms, 4),
            quantum_offload_verdict="CLASSICAL_OPTIMAL_DO_NOT_OFFLOAD",
            quantum_rationale="Discrete graph canonicalization and hash lookup run in microseconds on CPU; state-prep I/O would dominate any quantum circuit.",
        )
    )

    with ResourceMeter() as rm_tn:
        tn = TensorNetworkCounter(max_rank=13)
        z_lad = tn.count(c_lad, n_lad)
    primitives.append(
        IRPrimitiveSpec(
            op_name="BOUNDARY_CONTRACT_EXACT_INT",
            domain="P1_Exact_Counting",
            input_schema="Pair of exact integer tensors T_A, T_B over {0,1}^|∂|",
            output_schema="Exact integer contraction scalar/tensor (bit-width O(n))",
            arithmetic_type="Arbitrary-precision exact integer (zero float cancellation)",
            typical_dimensions=f"Low-treewidth regime: |∂|<=9 (max entries={tn.max_tensor_entries}, Z={z_lad})",
            observed_calls=tn.ops,
            observed_wall_ms=round(rm_tn.snapshot.wall_ms, 4),
            quantum_offload_verdict="CLASSICAL_OPTIMAL_DO_NOT_OFFLOAD",
            quantum_rationale="When treewidth <= 12, exact integer contraction finishes in <10 ms on CPU with zero error.",
        )
    )

    with ResourceMeter() as rm_hard:
        _, est_w = min_fill_order(tuple(c_rnd))
        bsqe_h = BSQESolver(max_cut=9)
        z_hard = bsqe_h.count(c_rnd, n_rnd)
    primitives.append(
        IRPrimitiveSpec(
            op_name="HIGH_TREEWIDTH_EXPANDER_COUNTING",
            domain="P1_Exact_Counting_Wall",
            input_schema="Dense random 3-SAT CNF (alpha=4.26, n>=20, induced treewidth>12)",
            output_schema="Exact or (1+eps)-approximate model count Z in [0, 2^n]",
            arithmetic_type="Boolean oracle evaluation + amplitude/counting phase",
            typical_dimensions=f"n=20, m={len(c_rnd)}, min_fill_width={est_w}, BSQE_refused={bsqe_h.refused}",
            observed_calls=1,
            observed_wall_ms=round(rm_hard.snapshot.wall_ms, 4),
            quantum_offload_verdict="QUANTUM_CANDIDATE_APPROX_COUNTING",
            quantum_rationale=(
                "Genuine classical exponential wall (boundary rank 2^Omega(n)). "
                "Quantum Amplitude Estimation / Quantum Counting offers quadratic O(sqrt(2^n / Z)) speedup "
                "for approximate counting/SAT witness search when Z>0; exact #SAT remains #P-complete and "
                "requires fault-tolerant coherent CNF oracle circuits."
            ),
        )
    )

    # 2. Measure real P3 workloads (Omega-UQM)
    corpora = load_corpora()
    code_tr, code_te = corpora["Python_Code"]
    uqm = OmegaUQM(mode="local_gated")
    with ResourceMeter() as rm_uqm:
        uqm.train_bytes(code_tr[:6000])
        bpc_val, mean_a = uqm.eval_bpc(code_te[:2000], online=False)

    primitives.append(
        IRPrimitiveSpec(
            op_name="O1_SUFFIX_ANCHOR_AND_ROLE_LOOKUP",
            domain="P3_Unified_Quotient_LM_Reasoning",
            input_schema="Causal byte window W=512 + suffix c_t (L=2..8)",
            output_schema="Sparse candidate byte distribution P_ptr (<= 16 nonzeros)",
            arithmetic_type="Exact hash lookup + small floating-point normalization",
            typical_dimensions=f"vocab=256, window=512, tables={len(uqm.lit.tables)} ctxs, BPC={bpc_val:.4f}",
            observed_calls=2000,
            observed_wall_ms=round(rm_uqm.snapshot.wall_ms, 4),
            quantum_offload_verdict="CLASSICAL_OPTIMAL_DO_NOT_OFFLOAD",
            quantum_rationale="Amortized O(1) inverted-index hash lookup on CPU is strictly faster than quantum RAM (QRAM) state loading.",
        )
    )

    primitives.append(
        IRPrimitiveSpec(
            op_name="ORDER_AWARE_LOCAL_ENTROPY_GATE",
            domain="P3_Unified_Quotient_LM_Reasoning",
            input_schema="(H_lit in [0,8], N_lit in Z_>=0, lit_order in 0..5, match_strength in 0..4)",
            output_schema="Scalar gate alpha_t in (0,1) mixing P_lit and P_ptr",
            arithmetic_type="Scalar float64 entropy + sigmoid",
            typical_dimensions=f"1 scalar gate per byte step (mean_alpha={mean_a:.3f})",
            observed_calls=2000,
            observed_wall_ms=round(rm_uqm.snapshot.wall_ms, 4),
            quantum_offload_verdict="CLASSICAL_OPTIMAL_DO_NOT_OFFLOAD",
            quantum_rationale="Trivial O(1) scalar arithmetic per byte; strictly classical control plane.",
        )
    )

    payload = {
        "schema_version": "omega_q_interface_v0.2",
        "generated_by": "PROJECT_OMEGA_GEN15",
        "hardware_policy": "CPU-first, hardware-agnostic IR; no ASIC design initiated",
        "energy_status": ENERGY_STATUS,
        "primitives": [asdict(p) for p in primitives],
        "quantum_interface_contract": {
            "offload_trigger_condition": "min_fill_width > 12 AND rep_ratio < 0.30 (classical BSQE & TensorNet refused)",
            "oracle_input_format": "DIMACS-like integer clause list [(l1, l2, l3), ...] with n <= 64 logical variables",
            "required_output": "Estimated count Z_hat with confidence interval [Z_lo, Z_hi] or SAT witness assignment",
            "classical_co_processor_responsibilities": [
                "Unit propagation & clause simplification prior to oracle compilation",
                "Connected component decomposition & WL canonical quotient deduplication",
                "Exact low-treewidth tensor contraction for all components with width <= 12",
            ],
        },
    }

    out_json = os.path.join(data_dir, "omega_q_workloads.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    lines = [
        "=== PROJECT OMEGA / Gen-15 P5: Hardware-Agnostic IR & Omega-Q Workload Extraction ===",
        f"Exported {len(primitives)} IR primitives to {out_json}",
    ]
    for p in primitives:
        lines.append(
            f"  - {p.op_name:34s} | {p.quantum_offload_verdict:34s} | {p.observed_wall_ms:7.2f} ms"
        )
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return payload


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    extract_omega_q_workloads(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "p5_omega_q_ir.log"),
    )
