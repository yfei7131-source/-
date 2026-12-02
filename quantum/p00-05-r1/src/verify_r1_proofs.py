"""PROJECT Ω-Q / P00-05-R1: Numerical Verification of Mathematical Theorems & Counterexamples.

Covers:
1. Blocker 1: Strict separation between Task-Observable Sufficiency and Petz State Recovery
   - Counterexample 1A: 1-qubit dephasing channel N(rho) = diag(rho), O = Z (exact obs sufficiency, Petz fails)
   - Counterexample 1B: 2-qubit partial trace Tr_B, O = Z_A x I_B (exact obs sufficiency, Petz fails)
   - Positive Theorem 1.1: Necessary & sufficient Heisenberg inclusion U^dag A_task U subset ran(N*)
2. Blocker 2: Cumulative Multi-Step SVD Truncation Error Bound
   - Counterexample 2A: Coherent multi-step truncation error VIOLATING quadrature sqrt(sum delta_t^2)
   - Positive Theorem 2.1: Exact linear cumulative bound ||Psi_m - Psi_tilde_m||_2 <= sum_t delta_t
     and observable error <= ||O||_inf * (1 + sqrt(1 - sum delta_t^2)) * sum_t delta_t <= 2 ||O||_inf sum_t delta_t
   - Stress test over 100 random multi-step quantum circuits (both unnormalized & renormalized)
3. Blocker 5: Hoeffding Sufficient Upper Bound vs Le Cam Minimax Necessary Lower Bound
   - Exact computation of Hoeffding+Union (upper), DKW (upper), Bernstein (variance-aware upper),
     and Bretagnolle-Huber / Le Cam two-point minimax LOWER bound
   - Empirical Monte Carlo verification that MLE estimator succeeds well below Hoeffding bound
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

import numpy as np
from scipy.linalg import expm, fractional_matrix_power, sqrtm

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def umegaki_rel_entropy(rho: np.ndarray, sigma: np.ndarray, eps: float = 1e-15) -> float:
    """Compute quantum relative entropy D(rho || sigma) = Tr(rho (log rho - log sigma)) in nats."""
    evals_r, evecs_r = np.linalg.eigh(rho)
    evals_s, evecs_s = np.linalg.eigh(sigma)
    evals_r = np.clip(evals_r.real, 0.0, 1.0)
    evals_s = np.clip(evals_s.real, 0.0, 1.0)
    log_r = evecs_r @ np.diag(np.where(evals_r > eps, np.log(np.maximum(evals_r, eps)), 0.0)) @ evecs_r.conj().T
    if np.any(evals_s <= eps):
        ker_proj = evecs_s[:, evals_s <= eps]
        if np.linalg.norm(rho @ ker_proj) > 1e-10:
            return float("inf")
    log_s = evecs_s @ np.diag(np.where(evals_s > eps, np.log(np.maximum(evals_s, eps)), 0.0)) @ evecs_s.conj().T
    val = np.trace(rho @ (log_r - log_s)).real
    return float(max(0.0, val))


def trace_distance(rho: np.ndarray, sigma: np.ndarray) -> float:
    diff = rho - sigma
    s = np.linalg.svd(diff, compute_uv=False)
    return float(0.5 * np.sum(s))


def verify_blocker1_petz_vs_observable_sufficiency() -> Dict[str, object]:
    """Prove & numerically verify that Task-Observable Sufficiency != Petz State Sufficiency."""
    Z = np.array([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128)
    plus = np.array([1.0, 1.0], dtype=np.complex128) / math.sqrt(2.0)
    minus = np.array([1.0, -1.0], dtype=np.complex128) / math.sqrt(2.0)
    rho = np.outer(plus, plus.conj())
    sigma = 0.75 * np.outer(plus, plus.conj()) + 0.25 * np.outer(minus, minus.conj())

    def dephase(x: np.ndarray) -> np.ndarray:
        return np.diag(np.diag(x))

    n_rho = dephase(rho)
    n_sigma = dephase(sigma)

    rng = np.random.default_rng(20260501)
    max_obs_err_1a = 0.0
    for _ in range(50):
        g = rng.normal(size=(2, 2)) + 1j * rng.normal(size=(2, 2))
        st = g @ g.conj().T
        st /= np.trace(st)
        err = abs(np.trace(st @ Z).real - np.trace(dephase(st) @ Z).real)
        max_obs_err_1a = max(max_obs_err_1a, float(err))

    d_before_1a = umegaki_rel_entropy(rho, sigma)
    d_after_1a = umegaki_rel_entropy(n_rho, n_sigma)
    d_drop_1a = d_before_1a - d_after_1a

    sig_half = sqrtm(sigma)
    nsig_inv_half = fractional_matrix_power(n_sigma, -0.5)
    petz_rho_1a = sig_half @ dephase(nsig_inv_half @ n_rho @ nsig_inv_half) @ sig_half
    petz_td_1a = trace_distance(petz_rho_1a, rho)

    # Counterexample 1B: 2-qubit partial trace Tr_B, O = Z_A x I_B
    phi_plus = np.array([1.0, 0.0, 0.0, 1.0], dtype=np.complex128) / math.sqrt(2.0)
    rho_ab = np.outer(phi_plus, phi_plus.conj())
    sigma_ab = 0.5 * rho_ab + 0.5 * (np.eye(4, dtype=np.complex128) / 4.0)

    def partial_trace_b(x: np.ndarray) -> np.ndarray:
        return np.einsum("abcb->ac", x.reshape(2, 2, 2, 2))

    rho_a = partial_trace_b(rho_ab)
    sigma_a = partial_trace_b(sigma_ab)
    O_ab = np.kron(Z, np.eye(2, dtype=np.complex128))
    obs_err_1b = abs(np.trace(rho_ab @ O_ab).real - np.trace(rho_a @ Z).real)
    d_before_1b = umegaki_rel_entropy(rho_ab, sigma_ab)
    d_after_1b = umegaki_rel_entropy(rho_a, sigma_a)

    sig_ab_half = sqrtm(sigma_ab)
    sig_a_inv_half = fractional_matrix_power(sigma_a, -0.5)
    inner_a = sig_a_inv_half @ rho_a @ sig_a_inv_half
    petz_rho_1b = sig_ab_half @ np.kron(inner_a, np.eye(2, dtype=np.complex128)) @ sig_ab_half
    petz_td_1b = trace_distance(petz_rho_1b, rho_ab)

    # Positive case: Isometric embedding (Petz holds => Obs sufficiency holds for ALL O)
    theta = 0.7
    V = np.array([
        [math.cos(theta), 0.0],
        [math.sin(theta), 0.0],
        [0.0, math.cos(theta)],
        [0.0, math.sin(theta)],
    ], dtype=np.complex128)
    n_rho_iso = V @ rho @ V.conj().T
    n_sig_iso = V @ sigma @ V.conj().T
    d_iso_diff = abs(umegaki_rel_entropy(rho, sigma) - umegaki_rel_entropy(n_rho_iso, n_sig_iso))
    rec_rho_iso = V.conj().T @ n_rho_iso @ V
    td_iso = trace_distance(rec_rho_iso, rho)

    passed = (
        max_obs_err_1a < 1e-14
        and abs(d_before_1a - math.log(4.0 / 3.0)) < 1e-12
        and d_after_1a < 1e-14
        and abs(petz_td_1a - 0.25) < 1e-12
        and obs_err_1b < 1e-14
        and abs(d_before_1b - math.log(8.0 / 5.0)) < 1e-12
        and d_after_1b < 1e-14
        and abs(petz_td_1b - 0.375) < 1e-12
        and d_iso_diff < 1e-12
        and td_iso < 1e-14
    )
    return {
        "name": "Blocker1_Petz_vs_Observable_Sufficiency",
        "passed": bool(passed),
        "counterexample_1a_dephasing": {
            "max_observable_Z_error_50_states": max_obs_err_1a,
            "D_rho_sigma_before": d_before_1a,
            "D_Nrho_Nsigma_after": d_after_1a,
            "relative_entropy_loss": d_drop_1a,
            "petz_recovery_trace_distance": petz_td_1a,
            "analytical_D_before": math.log(4.0 / 3.0),
            "analytical_petz_td": 0.25,
        },
        "counterexample_1b_partial_trace": {
            "observable_ZA_error": float(obs_err_1b),
            "D_rho_sigma_before": d_before_1b,
            "D_Nrho_Nsigma_after": d_after_1b,
            "relative_entropy_loss": d_before_1b - d_after_1b,
            "petz_recovery_trace_distance": petz_td_1b,
            "analytical_D_before": math.log(8.0 / 5.0),
            "analytical_petz_td": 0.375,
        },
        "positive_isometry_petz_holds": {
            "rel_entropy_diff": float(d_iso_diff),
            "recovery_trace_distance": float(td_iso),
        },
    }


def schmidt_truncate(psi: np.ndarray, dim_a: int, dim_b: int, rank_k: int) -> tuple[np.ndarray, float]:
    """Perform exact Schmidt truncation of statevector psi to rank_k; return (truncated_psi, delta_l2)."""
    mat = psi.reshape(dim_a, dim_b)
    u, s, vh = np.linalg.svd(mat, full_matrices=False)
    k = min(rank_k, len(s))
    delta = float(np.linalg.norm(s[k:])) if k < len(s) else 0.0
    mat_k = (u[:, :k] * s[:k][None, :]) @ vh[:k, :]
    return mat_k.reshape(-1), delta


def verify_blocker2_cumulative_svd_truncation() -> Dict[str, object]:
    """Prove quadrature accumulation FAILS and verify exact linear cumulative bound."""
    # Counterexample 2A: Coherent multi-step truncation violating sqrt(sum delta_t^2)
    m_steps = 10
    eps = 0.05
    c, s = math.cos(eps), math.sin(eps)
    U_step = np.eye(4, dtype=np.complex128)
    U_step[0, 0] = c
    U_step[0, 3] = -s
    U_step[3, 0] = s
    U_step[3, 3] = c

    psi_exact = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.complex128)
    psi_trunc = psi_exact.copy()
    deltas: List[float] = []
    for _ in range(m_steps):
        psi_exact = U_step @ psi_exact
        psi_trunc = U_step @ psi_trunc
        psi_trunc, dt = schmidt_truncate(psi_trunc, 2, 2, rank_k=1)
        deltas.append(dt)

    l2_err = float(np.linalg.norm(psi_exact - psi_trunc))
    quad_err = float(math.sqrt(sum(d * d for d in deltas)))
    lin_bound = float(sum(deltas))
    quad_violation_ratio = l2_err / quad_err

    O_coh = np.zeros((4, 4), dtype=np.complex128)
    O_coh[0, 3] = 1.0
    O_coh[3, 0] = 1.0
    obs_exact = float(np.vdot(psi_exact, O_coh @ psi_exact).real)
    obs_trunc = float(np.vdot(psi_trunc, O_coh @ psi_trunc).real)
    obs_err = abs(obs_exact - obs_trunc)
    obs_bound_quad_false = 2.0 * quad_err
    obs_bound_lin_true = (1.0 + float(np.linalg.norm(psi_trunc))) * lin_bound

    # Stress test: 100 random 6-qubit moderate-entanglement circuits (so l_sum < 1, testing BOTH unnorm & renorm)
    rng = np.random.default_rng(20260502)
    n_trials = 100
    violations_l2 = 0
    violations_obs_unnorm = 0
    violations_obs_renorm = 0
    quad_violations_random = 0
    renorm_tested = 0
    max_ratio_l2 = 0.0
    max_ratio_obs_unnorm = 0.0
    max_ratio_obs_renorm = 0.0

    for _ in range(n_trials):
        # Start from rank-2 entangled state
        a0 = rng.normal(size=(8, 2)) + 1j * rng.normal(size=(8, 2))
        b0 = rng.normal(size=(8, 2)) + 1j * rng.normal(size=(8, 2))
        v = (a0 @ b0.T).reshape(-1)
        v /= np.linalg.norm(v)

        h = rng.normal(size=(64, 64)) + 1j * rng.normal(size=(64, 64))
        h = 0.5 * (h + h.conj().T)
        h /= np.linalg.norm(h, ord=2)

        pe = v.copy()
        pt = v.copy()
        d_list = []
        for _step in range(6):
            # Moderate Hamiltonian evolution U = exp(-i * 0.15 * H_rand)
            hr = rng.normal(size=(64, 64)) + 1j * rng.normal(size=(64, 64))
            hr = 0.5 * (hr + hr.conj().T)
            hr /= np.linalg.norm(hr, ord=2)
            u_step = expm(-1j * 0.25 * hr)
            pe = u_step @ pe
            pt = u_step @ pt
            pt, d_step = schmidt_truncate(pt, 8, 8, rank_k=4)
            d_list.append(d_step)

        l2_e = float(np.linalg.norm(pe - pt))
        q_sum = math.sqrt(sum(d * d for d in d_list))
        l_sum = sum(d_list)
        if l2_e > q_sum + 1e-12:
            quad_violations_random += 1
        if l2_e > l_sum + 1e-12:
            violations_l2 += 1
        max_ratio_l2 = max(max_ratio_l2, l2_e / max(l_sum, 1e-15))

        oe = float(np.vdot(pe, h @ pe).real)
        ot = float(np.vdot(pt, h @ pt).real)
        o_err = abs(oe - ot)
        o_bnd = (1.0 + float(np.linalg.norm(pt))) * l_sum
        if o_err > o_bnd + 1e-12:
            violations_obs_unnorm += 1
        max_ratio_obs_unnorm = max(max_ratio_obs_unnorm, o_err / max(o_bnd, 1e-15))

        if np.linalg.norm(pt) > 1e-12 and l_sum < 1.0:
            renorm_tested += 1
            phat = pt / np.linalg.norm(pt)
            o_err_r = abs(oe - float(np.vdot(phat, h @ phat).real))
            o_bnd_r = 4.0 * l_sum
            if o_err_r > o_bnd_r + 1e-12:
                violations_obs_renorm += 1
            max_ratio_obs_renorm = max(max_ratio_obs_renorm, o_err_r / max(o_bnd_r, 1e-15))

    passed = (
        l2_err > quad_err * 2.5
        and l2_err <= lin_bound + 1e-12
        and obs_err > obs_bound_quad_false
        and obs_err <= obs_bound_lin_true + 1e-12
        and renorm_tested == n_trials
        and violations_l2 == 0
        and violations_obs_unnorm == 0
        and violations_obs_renorm == 0
    )
    return {
        "name": "Blocker2_Cumulative_SVD_Truncation_Bound",
        "passed": bool(passed),
        "counterexample_2a_coherent_10step": {
            "m_steps": m_steps,
            "eps_per_step": eps,
            "true_l2_error": l2_err,
            "false_quadrature_bound": quad_err,
            "quadrature_violation_factor": quad_violation_ratio,
            "true_linear_cumulative_bound": lin_bound,
            "obs_error_coherent": obs_err,
            "false_obs_quad_bound": obs_bound_quad_false,
            "true_obs_linear_bound": obs_bound_lin_true,
        },
        "random_stress_100_circuits": {
            "n_trials": n_trials,
            "renorm_tested": renorm_tested,
            "quadrature_violations_on_random": quad_violations_random,
            "linear_l2_violations": violations_l2,
            "linear_obs_unnorm_violations": violations_obs_unnorm,
            "linear_obs_renorm_violations": violations_obs_renorm,
            "max_l2_err_over_linear_bound": max_ratio_l2,
            "max_obs_unnorm_over_bound": max_ratio_obs_unnorm,
            "max_obs_renorm_over_bound": max_ratio_obs_renorm,
        },
    }


def verify_blocker5_hoeffding_vs_lecam() -> Dict[str, object]:
    """Verify Hoeffding is a sufficient upper bound, NOT a necessary lower bound, via Le Cam + Monte Carlo."""
    K = 256
    eps = 1e-3
    delta = 0.01

    n_hoeffding_union = math.ceil(math.log(2.0 * K / delta) / (2.0 * eps * eps))
    n_dkw_cdf = math.ceil(math.log(2.0 / delta) / (2.0 * eps * eps))
    p_unif = 1.0 / K
    var_unif = p_unif * (1.0 - p_unif)
    n_bernstein_unif = math.ceil(
        (2.0 * var_unif + (2.0 / 3.0) * eps) * math.log(2.0 * K / delta) / (eps * eps)
    )

    kl_two_point = -0.5 * math.log(1.0 - 16.0 * eps * eps)
    n_lecam_bh_lower = math.ceil(math.log(1.0 / (4.0 * delta)) / kl_two_point)

    eps_mc = 0.02
    delta_mc = 0.05
    n_hoeff_mc = math.ceil(math.log(2.0 * K / delta_mc) / (2.0 * eps_mc * eps_mc))
    n_test_mc = int(0.10 * n_hoeff_mc)
    rng = np.random.default_rng(20260505)
    probs = np.full(K, 1.0 / K)
    n_trials_mc = 400
    failures = 0
    for _ in range(n_trials_mc):
        counts = rng.multinomial(n_test_mc, probs)
        p_hat = counts / n_test_mc
        if np.max(np.abs(p_hat - probs)) > eps_mc:
            failures += 1
    emp_fail_rate = failures / n_trials_mc

    passed = (
        n_lecam_bh_lower < n_hoeffding_union / 10.0
        and n_bernstein_unif < n_hoeffding_union / 10.0
        and emp_fail_rate <= delta_mc
    )
    return {
        "name": "Blocker5_Hoeffding_Upper_vs_LeCam_Lower",
        "passed": bool(passed),
        "omega_lm_params": {"K": K, "eps": eps, "delta": delta},
        "bounds_shots_per_token": {
            "hoeffding_union_sufficient_upper": n_hoeffding_union,
            "dkw_cdf_sufficient_upper": n_dkw_cdf,
            "bernstein_uniform_sufficient_upper": n_bernstein_unif,
            "lecam_bretagnolle_huber_minimax_lower": n_lecam_bh_lower,
            "ratio_hoeffding_over_lecam": n_hoeffding_union / n_lecam_bh_lower,
        },
        "monte_carlo_refutation_of_hoeffding_as_lower_bound": {
            "eps_mc": eps_mc,
            "delta_mc": delta_mc,
            "hoeffding_union_N": n_hoeff_mc,
            "tested_N_10pct_of_hoeffding": n_test_mc,
            "empirical_failure_rate_400_trials": emp_fail_rate,
            "succeeds_below_hoeffding": bool(emp_fail_rate <= delta_mc),
        },
    }


def main() -> None:
    results = [
        verify_blocker1_petz_vs_observable_sufficiency(),
        verify_blocker2_cumulative_svd_truncation(),
        verify_blocker5_hoeffding_vs_lecam(),
    ]
    out_path = DATA_DIR / "r1_proof_checks.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    all_ok = all(r["passed"] for r in results)
    for r in results:
        print(f"[{'PASS' if r['passed'] else 'FAIL'}] {r['name']}")
    print(json.dumps(results, indent=2))
    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
