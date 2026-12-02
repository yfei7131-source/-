"""Pre-registered CPU benchmark suite for Ω-Q P00-05.

Compares:
  - dense_sv: vectorized statevector baseline
  - p00_04_hybrid: P00-04 independent-component + Clifford/dense hybrid
  - tn_mps_exact: Matrix Product State (chi_max=64, tol=1e-13)
  - tn_mps_chi8: Truncated MPS (chi_max=8, approximate)
  - obd_auto: Exact Low-Rank Boundary Decomposition (OBD) with frozen train-calibrated
              cost gate and hard branch/memory budget refusal rule.

Measures wall-clock time (plan/convert/exec/total), tracemalloc peak memory (KB),
exact oracle error (TOL=1e-10), effective Schmidt rank, and QPU QPD shot factor.
"""

from __future__ import annotations
import csv
import json
import math
import platform
import random
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Dict, List, Sequence, Tuple
import numpy as np

from exact_oracle import Gate, PauliTerm, oracle_expectation
from baselines import dense_sv, p00_04_hybrid, tn_mps
from boundary_decomp import obd_evaluate

TOL = 1e-10
OUT_DIR = Path(__file__).resolve().parent.parent


def make_entangled_init(n: int, kind: str) -> np.ndarray:
    """Create entangled initial states across partition (0..n//2-1 | n//2..n-1)."""
    st = np.zeros(1 << n, dtype=np.complex128)
    half = n // 2
    if kind == "bell_pair_cross":
        # Bell pair between qubit 0 and qubit half: (|0...0> + |1_0, 1_half>) / sqrt(2)
        st[0] = 1.0 / math.sqrt(2.0)
        st[(1 << 0) | (1 << half)] = 1.0 / math.sqrt(2.0)
    elif kind == "ghz_global":
        # Global n-qubit GHZ: (|0...0> + |1...1>) / sqrt(2), Schmidt rank 2 across any cut
        st[0] = 1.0 / math.sqrt(2.0)
        st[(1 << n) - 1] = 1.0 / math.sqrt(2.0)
    else:
        raise ValueError(kind)
    return st


def make_case(n: int, family: str, seed: int) -> Tuple[List[Gate], str | List[PauliTerm], np.ndarray | None]:
    rng = np.random.default_rng(seed)
    half = n // 2
    gates: List[Gate] = []
    init_state: np.ndarray | None = None

    def add_local_block(qubits: Sequence[int], layers: int = 3) -> None:
        for l in range(layers):
            for q in qubits:
                k = str(rng.choice(["RX", "RY", "RZ"]))
                gates.append((k, (int(q),), float(rng.uniform(-2.0, 2.0))))
            start = l % 2
            for i in range(start, len(qubits) - 1, 2):
                gates.append(("CX", (int(qubits[i]), int(qubits[i + 1])), 0.0))

    if family == "product":
        for _ in range(3):
            for q in range(n):
                gates.append((str(rng.choice(["RX", "RY", "RZ"])), (q,), float(rng.uniform(-2.0, 2.0))))
    elif family == "blocks_2":
        add_local_block(list(range(half)), 3)
        add_local_block(list(range(half, n)), 3)
    elif family == "latebridge_1cut":
        add_local_block(list(range(half)), 3)
        add_local_block(list(range(half, n)), 3)
        gates.append(("CX", (0, n - 1), 0.0))
    elif family == "sparse_bridge_2cut":
        add_local_block(list(range(half)), 2)
        add_local_block(list(range(half, n)), 2)
        gates.append(("CX", (half - 1, half), 0.0))
        add_local_block(list(range(half)), 1)
        add_local_block(list(range(half, n)), 1)
        gates.append(("RZZ", (0, n - 1), float(rng.uniform(0.3, 1.2))))
    elif family == "sparse_bridge_3cut":
        add_local_block(list(range(half)), 2)
        add_local_block(list(range(half, n)), 2)
        gates.append(("CX", (0, half), 0.0))
        gates.append(("CZ", (1, half + 1), 0.0))
        add_local_block(list(range(half)), 1)
        add_local_block(list(range(half, n)), 1)
        gates.append(("CX", (half - 1, n - 1), 0.0))
    elif family == "swap_cut":
        add_local_block(list(range(half)), 2)
        add_local_block(list(range(half, n)), 2)
        gates.append(("SWAP", (half - 1, half), 0.0))
        add_local_block(list(range(half)), 1)
        add_local_block(list(range(half, n)), 1)
    elif family == "entangled_init_bell":
        init_state = make_entangled_init(n, "bell_pair_cross")
        add_local_block(list(range(half)), 3)
        add_local_block(list(range(half, n)), 3)
        gates.append(("CZ", (half - 1, half), 0.0))
    elif family == "entangled_init_ghz":
        init_state = make_entangled_init(n, "ghz_global")
        add_local_block(list(range(half)), 3)
        add_local_block(list(range(half, n)), 3)
    elif family == "global_hamiltonian":
        add_local_block(list(range(half)), 3)
        add_local_block(list(range(half, n)), 3)
        gates.append(("CX", (0, n - 1), 0.0))
        # 4-term global Hamiltonian (non-factorizable sum)
        terms: List[PauliTerm] = []
        for _ in range(4):
            w = float(rng.uniform(-1.0, 1.0))
            pstr = "".join(rng.choice(list("IXYZ"), size=n, p=[0.4, 0.2, 0.2, 0.2]))
            if pstr == "I" * n:
                pstr = "Z" + "I" * (n - 1)
            terms.append((w, pstr))
        return gates, terms, init_state
    elif family == "dense_random_entangled":
        for _ in range(4):
            for q in range(n):
                gates.append((str(rng.choice(["RX", "RY", "RZ"])), (q,), float(rng.uniform(-2.0, 2.0))))
            perm = rng.permutation(n)
            for a, b in zip(perm[::2], perm[1::2]):
                gates.append(("CX", (int(a), int(b)), 0.0))
    else:
        raise ValueError(f"Unknown family: {family}")

    obs = "".join(rng.choice(list("IXYZ"), size=n, p=[0.4, 0.2, 0.2, 0.2]))
    if obs == "I" * n:
        obs = "Z" + "I" * (n - 1)
    return gates, obs, init_state


def measure_with_mem(fn):
    tracemalloc.start()
    t0 = time.perf_counter_ns()
    out = fn()
    dt_ms = (time.perf_counter_ns() - t0) / 1e6
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return out, dt_ms, peak / 1024.0


def calibrate_threshold_on_train() -> Tuple[float, List[Dict[str, object]]]:
    """Calibrate single analytical cost_ratio_threshold strictly on train split."""
    train_families = ["blocks_2", "latebridge_1cut", "sparse_bridge_2cut", "dense_random_entangled"]
    rows: List[Dict[str, object]] = []
    ratios_win: List[float] = []
    ratios_lose: List[float] = []

    for n in (8, 10, 12):
        for fam in train_families:
            for seed in range(3):
                gates, obs, init_st = make_case(n, fam, seed)
                ref = oracle_expectation(n, gates, obs, init_state=init_st)
                v_d, t_d, mem_d = measure_with_mem(lambda: dense_sv(n, gates, obs, init_state=init_st))
                (v_o, diag_o), t_o, mem_o = measure_with_mem(
                    lambda: obd_evaluate(n, gates, obs, init_state=init_st, force_obd=True, max_branch_budget=64)
                )
                assert abs(v_d - ref) < TOL
                assert abs(v_o - ref) < TOL

                # Analytical ratio used by cost gate
                op_rank = 2 ** int(diag_o["m_cut"])
                est_b = min(op_rank, 1 << (n // 2))
                est_obd = est_b * (len(gates) + 1) * (2 * (1 << (n // 2))) + (est_b**2) * (2 * (1 << (n // 2)))
                est_dense = (len(gates) + 1) * (1 << n)
                ratio = est_obd / max(est_dense, 1.0)
                if t_o < t_d:
                    ratios_win.append(ratio)
                else:
                    ratios_lose.append(ratio)

                rows.append(
                    {
                        "n": n,
                        "family": fam,
                        "seed": seed,
                        "dense_ms": t_d,
                        "obd_forced_ms": t_o,
                        "dense_mem_kb": mem_d,
                        "obd_mem_kb": mem_o,
                        "m_cut": diag_o["m_cut"],
                        "chi_final": diag_o["chi_final"],
                        "analytic_ratio": ratio,
                        "obd_faster": int(t_o < t_d),
                        "obd_err": abs(v_o - ref),
                    }
                )

    # Pick threshold maximizing train total time savings over grid
    best_tau = 0.5
    best_time = float("inf")
    for tau in [0.1, 0.2, 0.3, 0.4, 0.5, 0.65, 0.8, 1.0, 1.5]:
        tot = sum(r["obd_forced_ms"] if r["analytic_ratio"] <= tau else r["dense_ms"] for r in rows)
        if tot < best_time:
            best_time = tot
            best_tau = tau
    return best_tau, rows


def run_blind_test(frozen_tau: float) -> List[Dict[str, object]]:
    """Run blind test across unseen seeds (100..103) and OOD families."""
    blind_families = [
        "latebridge_1cut",
        "sparse_bridge_2cut",
        "sparse_bridge_3cut",
        "swap_cut",
        "entangled_init_bell",
        "entangled_init_ghz",
        "global_hamiltonian",
        "dense_random_entangled",
    ]
    rows: List[Dict[str, object]] = []
    for n in (8, 10, 12, 14):
        for fam in blind_families:
            for seed in range(100, 103):
                gates, obs, init_st = make_case(n, fam, seed)
                ref = oracle_expectation(n, gates, obs, init_state=init_st)

                # 1. dense_sv
                v_d, t_d, mem_d = measure_with_mem(lambda: dense_sv(n, gates, obs, init_state=init_st))
                err_d = abs(v_d - ref)
                assert err_d < TOL, (n, fam, seed, err_d)

                # 2. p00_04_hybrid
                (v_p4, st_p4), t_p4, mem_p4 = measure_with_mem(
                    lambda: p00_04_hybrid(n, gates, obs, init_state=init_st)
                )
                err_p4 = abs(v_p4 - ref) if v_p4 is not None else float("nan")
                if v_p4 is not None:
                    assert err_p4 < TOL

                # 3. obd_auto (frozen threshold + hard budget gate)
                (v_o, diag_o), t_o, mem_o = measure_with_mem(
                    lambda: obd_evaluate(
                        n,
                        gates,
                        obs,
                        init_state=init_st,
                        max_branch_budget=32,
                        cost_ratio_threshold=frozen_tau,
                        force_obd=False,
                    )
                )
                err_o = abs(v_o - ref)
                assert err_o < TOL, (n, fam, seed, err_o)

                # 4. tn_mps_exact (run on n <= 12 to keep total runtime fast; on n=14 run for non-dense)
                if n <= 12 or fam != "dense_random_entangled":
                    (v_m, diag_m), t_m, mem_m = measure_with_mem(
                        lambda: tn_mps(n, gates, obs, init_state=init_st, chi_max=64)
                    )
                    err_m = abs(v_m - ref)
                    mps_chi = diag_m["peak_chi"]
                else:
                    t_m, mem_m, err_m, mps_chi = float("nan"), float("nan"), float("nan"), float("nan")

                # 5. tn_mps_chi8 (approximate baseline on n == 10 to test exactness gate failure)
                if n == 10:
                    (v_m8, diag_m8), t_m8, _ = measure_with_mem(
                        lambda: tn_mps(n, gates, obs, init_state=init_st, chi_max=8)
                    )
                    err_m8 = abs(v_m8 - ref)
                else:
                    t_m8, err_m8 = float("nan"), float("nan")

                rows.append(
                    {
                        "n": n,
                        "family": fam,
                        "seed": seed,
                        "reference": ref,
                        "dense_ms": t_d,
                        "dense_mem_kb": mem_d,
                        "dense_err": err_d,
                        "p00_04_status": st_p4,
                        "p00_04_ms": t_p4,
                        "p00_04_err": err_p4,
                        "obd_status": diag_o["status"],
                        "obd_ms": t_o,
                        "obd_plan_ms": diag_o["plan_ms"],
                        "obd_convert_ms": diag_o["convert_ms"],
                        "obd_exec_ms": diag_o["exec_ms"],
                        "obd_mem_kb": mem_o,
                        "obd_err": err_o,
                        "obd_m_cut": diag_o["m_cut"],
                        "obd_chi_init": diag_o["chi_init"],
                        "obd_chi_final": diag_o["chi_final"],
                        "qpu_gamma_sq": diag_o["qpu_gamma_sq"],
                        "mps_ms": t_m,
                        "mps_mem_kb": mem_m,
                        "mps_err": err_m,
                        "mps_peak_chi": mps_chi,
                        "mps_chi8_ms": t_m8,
                        "mps_chi8_err": err_m8,
                    }
                )
    return rows


def run_large_n_scaling(frozen_tau: float) -> List[Dict[str, object]]:
    """Large-n scaling benchmark (n=16, 18, 20) where OBD beats dense_sv in both time and peak RAM."""
    rows: List[Dict[str, object]] = []
    for n in (16, 18, 20):
        for fam in ("latebridge_1cut", "sparse_bridge_2cut"):
            gates, obs, init_st = make_case(n, fam, seed=200 + n)
            v_d, t_d, mem_d = measure_with_mem(lambda: dense_sv(n, gates, obs, init_state=init_st))
            (v_o, diag_o), t_o, mem_o = measure_with_mem(
                lambda: obd_evaluate(
                    n,
                    gates,
                    obs,
                    init_state=init_st,
                    max_branch_budget=32,
                    cost_ratio_threshold=frozen_tau,
                    force_obd=False,
                )
            )
            err = abs(v_o - v_d)
            assert err < TOL, (n, fam, err)
            rows.append(
                {
                    "n": n,
                    "family": fam,
                    "dense_ms": t_d,
                    "obd_ms": t_o,
                    "speedup_vs_dense": t_d / t_o,
                    "dense_mem_kb": mem_d,
                    "obd_mem_kb": mem_o,
                    "mem_reduction_x": mem_d / max(mem_o, 1e-6),
                    "obd_status": diag_o["status"],
                    "obd_m_cut": diag_o["m_cut"],
                    "obd_chi_final": diag_o["chi_final"],
                    "qpu_gamma_sq": diag_o["qpu_gamma_sq"],
                    "error_vs_dense": err,
                }
            )
    return rows


def save_csv(path: Path, rows: List[Dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    t_start = time.perf_counter()
    print("=== Phase 1: Train Calibration (n=8,10,12; seeds 0..2) ===")
    frozen_tau, train_rows = calibrate_threshold_on_train()
    save_csv(OUT_DIR / "data" / "train_results.csv", train_rows)
    print(f"Calibrated frozen cost_ratio_threshold tau = {frozen_tau} ({len(train_rows)} train cases)")

    print("\n=== Phase 2: Blind Test (n=8,10,12,14; seeds 100..102; 8 families incl. OOD) ===")
    blind_rows = run_blind_test(frozen_tau)
    save_csv(OUT_DIR / "data" / "blind_test_results.csv", blind_rows)
    print(f"Completed {len(blind_rows)} blind test cases (all exact <= {TOL})")

    print("\n=== Phase 3: Large-n Boundary Scaling (n=16,18,20) ===")
    scale_rows = run_large_n_scaling(frozen_tau)
    save_csv(OUT_DIR / "data" / "boundary_scaling.csv", scale_rows)
    for r in scale_rows:
        print(
            f"  n={r['n']} {r['family']:18s} | dense={r['dense_ms']:8.2f} ms ({r['dense_mem_kb']:8.1f} KB) | "
            f"OBD={r['obd_ms']:6.2f} ms ({r['obd_mem_kb']:6.1f} KB) | "
            f"speedup={r['speedup_vs_dense']:6.2f}x | mem_red={r['mem_reduction_x']:6.1f}x | err={r['error_vs_dense']:.2e}"
        )

    # Aggregate summary by family & overall
    summary: Dict[str, object] = {
        "environment": {
            "python": sys.version,
            "numpy": np.__version__,
            "platform": platform.platform(),
            "external_baselines_status": "BLOCKED_OFFLINE_VM (qiskit-aer, quimb, cotengra, opt_einsum unavailable)",
        },
        "frozen_tau": frozen_tau,
        "train_count": len(train_rows),
        "blind_test_count": len(blind_rows),
        "total_runtime_s": time.perf_counter() - t_start,
        "blind_by_family": {},
        "blind_overall": {},
        "large_n_scaling": scale_rows,
    }

    families = sorted(set(r["family"] for r in blind_rows))
    for fam in families:
        sub = [r for r in blind_rows if r["family"] == fam]
        tot_d = sum(r["dense_ms"] for r in sub)
        tot_o = sum(r["obd_ms"] for r in sub)
        tot_p4 = sum(r["p00_04_ms"] for r in sub if r["p00_04_status"] == "OK")
        p4_ok = sum(1 for r in sub if r["p00_04_status"] == "OK")
        mps_sub = [r for r in sub if not math.isnan(r["mps_ms"])]
        tot_m = sum(r["mps_ms"] for r in mps_sub)
        max_err_m = max((r["mps_err"] for r in mps_sub), default=float("nan"))
        m8_sub = [r for r in sub if not math.isnan(r["mps_chi8_err"])]
        m8_fail = sum(1 for r in m8_sub if r["mps_chi8_err"] > TOL)
        refused = sum(1 for r in sub if str(r["obd_status"]).startswith("REFUSED_"))
        summary["blind_by_family"][fam] = {
            "count": len(sub),
            "dense_ms": tot_d,
            "obd_ms": tot_o,
            "speedup_obd_vs_dense": tot_d / tot_o,
            "p00_04_supported": f"{p4_ok}/{len(sub)}",
            "p00_04_ms_supported": tot_p4,
            "obd_refusals": refused,
            "obd_max_err": max(r["obd_err"] for r in sub),
            "mps_count": len(mps_sub),
            "mps_ms": tot_m,
            "mps_max_err": max_err_m,
            "mps_chi8_exact_gate_fails_at_n10": f"{m8_fail}/{len(m8_sub)}",
            "max_dense_mem_kb": max(r["dense_mem_kb"] for r in sub),
            "max_obd_mem_kb": max(r["obd_mem_kb"] for r in sub),
        }

    tot_d_all = sum(r["dense_ms"] for r in blind_rows)
    tot_o_all = sum(r["obd_ms"] for r in blind_rows)
    tot_d_14 = sum(r["dense_ms"] for r in blind_rows if r["n"] == 14)
    tot_o_14 = sum(r["obd_ms"] for r in blind_rows if r["n"] == 14)
    summary["blind_overall"] = {
        "count": len(blind_rows),
        "dense_ms": tot_d_all,
        "obd_ms": tot_o_all,
        "speedup_obd_vs_dense_all": tot_d_all / tot_o_all,
        "n14_dense_ms": tot_d_14,
        "n14_obd_ms": tot_o_14,
        "speedup_obd_vs_dense_n14": tot_d_14 / tot_o_14,
        "obd_max_err": max(r["obd_err"] for r in blind_rows),
        "obd_ok_count": sum(1 for r in blind_rows if r["obd_status"] == "OK_OBD"),
        "obd_refused_count": sum(1 for r in blind_rows if str(r["obd_status"]).startswith("REFUSED_")),
    }

    (OUT_DIR / "data" / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("\n=== BLIND TEST SUMMARY ===")
    print(json.dumps(summary["blind_overall"], indent=2))
    print("\n=== BY FAMILY ===")
    for fam, d in summary["blind_by_family"].items():
        print(
            f"  {fam:24s} | dense={d['dense_ms']:7.1f}ms | obd={d['obd_ms']:7.1f}ms "
            f"({d['speedup_obd_vs_dense']:5.2f}x) | p04={d['p00_04_supported']:5s} | "
            f"refused={d['obd_refusals']:2d}/{d['count']} | mps_chi8_fail={d['mps_chi8_exact_gate_fails_at_n10']}"
        )


if __name__ == "__main__":
    main()
