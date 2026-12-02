"""End-to-End Fault-Tolerant Quantum vs Classical CPU Cost Model for PROJECT Ω Workloads.

Models:
  A. Exact / Approximate #SAT (PROJECT Ω Gen-14/15 BSQE benchmark: LadderGrid_18v/24v, Random3SAT_24v..60v)
  B. Ω-LM-0.2 Byte-Level Language Model & Pointer Copy (Gen-15)
  C. Circuit Knitting / Wire Cutting (Piveteau-Sutter QPD) vs CPU OBD

Uses standard surface-code fault-tolerant resource estimates (Fowler et al. 2012,
Gidney & Ekera 2021, Babbush et al. 2021):
  - Physical gate error p_phys = 1e-3, threshold p_th = 1e-2
  - Surface code cycle time t_cycle = 1e-6 s (1 microsecond, superconducting optimistic)
  - Logical Toffoli / T-factory latency ~ 10 * d * t_cycle per T-layer (optimistic)
  - 2 * d^2 physical qubits per logical qubit (rotated surface code)
"""

from __future__ import annotations
import csv
import json
import math
from pathlib import Path
from typing import Dict, List

OUT_DIR = Path(__file__).resolve().parent.parent


def surface_code_distance(num_logical_ops: float, target_total_err: float = 0.01) -> int:
    """Minimum odd surface code distance d such that N_ops * 0.1 * (0.1)^((d+1)/2) <= target_err."""
    if num_logical_ops <= 1:
        return 3
    for d in range(3, 65, 2):
        p_l = 0.1 * (0.1 ** ((d + 1) / 2.0))
        if num_logical_ops * p_l <= target_total_err:
            return d
    return 65


def model_sharp_sat_workloads() -> List[Dict[str, object]]:
    """Compare Gen-15 CPU BSQE against Fault-Tolerant Quantum Counting (BHMT) on #SAT."""
    rows: List[Dict[str, object]] = []
    # Real Gen-15 measured CPU runtimes (from Gen-15 audit):
    # LadderGrid_18v: 0.4194 ms, LadderGrid_24v: 0.5654 ms, Random3SAT_24v_Hard: ~15 ms (DPLL dense)
    instances = [
        ("LadderGrid_18v", 18, 54, 0.4194, "Gen-15 BSQE measured CPU"),
        ("LadderGrid_24v", 24, 72, 0.5654, "Gen-15 BSQE measured CPU"),
        ("Random3SAT_24v_Hard", 24, 102, 15.0, "Est. CPU DPLL/CDCL (Gen-15 BSQE refused at 0.29ms)"),
        ("Random3SAT_36v_Hard", 36, 153, 960.0, "Est. CPU CDCL scaling"),
        ("Random3SAT_50v_Hard", 50, 213, 1.5e7, "Est. CPU CDCL (~4.2 hrs)"),
        ("Random3SAT_60v_Hard", 60, 255, 1.5e10, "Est. CPU CDCL (~173 days)"),
    ]
    t_cycle_s = 1e-6  # 1 us surface code cycle

    for name, n_vars, n_clauses, cpu_ms, cpu_src in instances:
        # Reversible 3-SAT clause oracle: n_vars data + n_clauses ancillas + 1 flag + phase-estimation register
        # Exact counting needs precision < 1 / 2^n -> QPE register ~ n/2 + 2 qubits, ~ 2^(n/2) Grover iterations.
        # Approximate counting (eps = 1%) needs ~ pi / eps * sqrt(2^n / M); assume typical M ~ 2^(n/4) or worst-case M >= 1 -> ~ 100 * 2^(n/2) or 100 * 2^(n/4).
        # Here we compute BOTH exact counting (2^(n/2) Grover calls) and optimistic 1%-approx (assuming M=2^(n/2), so ~100 * 2^(n/4) calls).
        for mode, grover_iters in [
            ("Exact_Counting_BHMT", int(round(math.pi / 4.0 * (2 ** (n_vars / 2.0))))),
            ("Approx_1pct_Optimistic", int(round(100.0 * (2 ** (n_vars / 4.0))))),
        ]:
            # Each 3-SAT clause needs ~ 1 Toffoli (4 T-gates in Gidney's compute/uncompute) + final multi-controlled Toffoli (~ n_clauses Toffolis)
            # Total T-depth per Grover oracle call (compute + uncompute): ~ 8 * n_clauses (assuming parallelizable to O(log C) or serial O(C); use optimistic 4 * n_clauses T-layers)
            t_layers_per_iter = 4 * n_clauses
            total_t_layers = grover_iters * t_layers_per_iter
            logical_qubits = n_vars + n_clauses + math.ceil(n_vars / 2.0) + 4
            d = surface_code_distance(total_t_layers * logical_qubits)
            # Optimistic T-gate time = 10 * d * t_cycle
            qpu_time_s = total_t_layers * (10.0 * d * t_cycle_s)
            qpu_time_ms = qpu_time_s * 1e3
            phys_qubits = logical_qubits * 2 * (d**2) + 20000  # +1 magic state factory (~20k phys qubits)
            verdict = "CPU_WINS" if cpu_ms < qpu_time_ms else "QPU_POTENTIAL_ASYMPTOTIC"
            rows.append(
                {
                    "workload": f"SharpSAT_{name}",
                    "mode": mode,
                    "n_vars_or_W": n_vars,
                    "logical_qubits": logical_qubits,
                    "code_distance_d": d,
                    "est_physical_qubits": phys_qubits,
                    "grover_or_shots": grover_iters,
                    "total_t_layers": total_t_layers,
                    "cpu_time_ms": cpu_ms,
                    "qpu_time_ms": qpu_time_ms,
                    "qpu_over_cpu_ratio": qpu_time_ms / max(cpu_ms, 1e-9),
                    "verdict": verdict,
                    "notes": cpu_src,
                }
            )
    return rows


def model_omega_lm_workloads() -> List[Dict[str, object]]:
    """End-to-end QPU vs CPU cost for PROJECT Ω Gen-15 Ω-LM-0.2 byte-level inference."""
    rows: List[Dict[str, object]] = []
    t_cycle_s = 1e-6
    alphabet = 256
    eps = 1e-3  # Required probability accuracy for cross-entropy / BPC parity
    delta = 0.01
    # Reading out a 256-outcome distribution to L_inf error <= eps requires N_shots >= ln(2*256/delta)/(2*eps^2)
    shots_per_token = math.ceil(math.log(2 * alphabet / delta) / (2 * eps * eps))

    for w_ctx, cpu_ms in [(256, 0.05), (4096, 0.15), (65536, 0.80)]:
        # Without physical QRAM, loading W bytes per shot takes O(W) gates; even with hypothetical O(log W) QRAM,
        # each shot still requires state prep + Grover/context match + measurement (~ 100 us optimistic per shot).
        # Conservative realistic: no QRAM -> W/4 T-layers per shot.
        t_layers_per_shot_no_qram = w_ctx
        d = surface_code_distance(shots_per_token * t_layers_per_shot_no_qram * 32)
        qpu_ms_no_qram = shots_per_token * t_layers_per_shot_no_qram * (10.0 * d * t_cycle_s) * 1e3
        # Even with magical 1 us/shot (ignoring QRAM completely), shot noise alone takes shots_per_token * 1e-3 ms!
        qpu_ms_shot_floor = shots_per_token * 0.001  # 1 us measurement cycle floor
        rows.append(
            {
                "workload": f"Omega_LM02_W{w_ctx}",
                "mode": "No_QRAM_DataLoading_Plus_Readout",
                "n_vars_or_W": w_ctx,
                "logical_qubits": math.ceil(math.log2(w_ctx)) + 16,
                "code_distance_d": d,
                "est_physical_qubits": (math.ceil(math.log2(w_ctx)) + 16) * 2 * (d**2) + 20000,
                "grover_or_shots": shots_per_token,
                "total_t_layers": shots_per_token * t_layers_per_shot_no_qram,
                "cpu_time_ms": cpu_ms,
                "qpu_time_ms": qpu_ms_no_qram,
                "qpu_over_cpu_ratio": qpu_ms_no_qram / cpu_ms,
                "verdict": "CPU_WINS_DECISIVELY",
                "notes": f"Even 1us/shot readout floor alone is {qpu_ms_shot_floor:.1f} ms/token vs {cpu_ms} ms CPU",
            }
        )
    return rows


def model_circuit_knitting_trap() -> List[Dict[str, object]]:
    """Quantify why CPU OBD speedup != QPU circuit-knitting speedup as CX cuts m grows."""
    rows: List[Dict[str, object]] = []
    eps = 1e-2
    delta = 0.05
    base_shots = math.ceil(2.0 * math.log(2.0 / delta) / (eps * eps))
    for m in (1, 2, 3, 4, 6, 8, 10):
        cpu_branch_factor = 2**m
        qpu_gamma_sq = 9**m  # gamma(CX) = 3 -> gamma^2 = 9 per cut
        qpu_total_shots = base_shots * qpu_gamma_sq
        # Optimistic 100 us per QPU shot
        qpu_time_ms = qpu_total_shots * 0.1
        rows.append(
            {
                "workload": f"CircuitKnitting_m{m}_CX",
                "mode": "QPU_QPD_eps1e-2",
                "n_vars_or_W": m,
                "logical_qubits": 16,
                "code_distance_d": 1,  # NISQ optimistic (zero QEC)
                "est_physical_qubits": 16,
                "grover_or_shots": qpu_total_shots,
                "total_t_layers": 0,
                "cpu_time_ms": float(cpu_branch_factor) * 0.1,  # Relative unit: 2^m scaling
                "qpu_time_ms": qpu_time_ms,
                "qpu_over_cpu_ratio": qpu_gamma_sq / cpu_branch_factor,
                "verdict": "QPU_EXPONENTIAL_SHOT_BLOWUP",
                "notes": f"CPU scales 2^{m}={cpu_branch_factor}, QPU shots scale 9^{m}={qpu_gamma_sq}",
            }
        )
    return rows


def main() -> None:
    all_rows = model_sharp_sat_workloads() + model_omega_lm_workloads() + model_circuit_knitting_trap()
    out_csv = OUT_DIR / "data" / "qpu_cost_audit.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)
    print(f"Wrote {len(all_rows)} rows to {out_csv}")
    for r in all_rows:
        print(
            f"  {r['workload']:28s} | {r['mode']:32s} | CPU={r['cpu_time_ms']:.3g} ms | "
            f"QPU={r['qpu_time_ms']:.3g} ms | {r['verdict']}"
        )


if __name__ == "__main__":
    main()
