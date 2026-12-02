"""Exact Low-Rank Boundary Decomposition (OBD) for Non-Independent Quantum Boundaries.

Core Ω-Q P00-05 construction generalizing P00-04 from independent components (chi=1, |0..0>)
to:
  1. Arbitrary entangled initial states |psi_0> via exact bipartite Schmidt decomposition.
  2. Cross-boundary entangling gates (CX, CZ, RZZ, SWAP) via exact Operator Schmidt decomposition.
  3. Dynamic QR+SVD boundary compression to the true State Schmidt Rank chi_eff.
  4. Local and global multi-term Pauli observables O = sum_t w_t O_t^(A) x O_t^(B).
  5. Pre-registered analytical cost gate + hard branch/memory budget & refusal rule.
"""

from __future__ import annotations
import math
import time
from typing import Dict, List, Sequence, Tuple
import numpy as np

from exact_oracle import Gate, PauliTerm, state_schmidt_decomposition
from baselines import apply_gate_sv, dense_sv, qpd_gate_gamma


def _gate_op_schmidt_rank(kind: str) -> int:
    if kind in ("CX", "CZ", "RZZ"):
        return 2
    if kind == "SWAP":
        return 4
    return 1


def _apply_local_op_sv(s: np.ndarray, idx: np.ndarray, q: int, op: str) -> np.ndarray:
    """Apply diagonal/Pauli projector or Pauli operator on local qubit q."""
    if op == "I":
        return s.copy()
    if op == "P0":
        return np.where(((idx >> q) & 1) == 0, s, 0.0)
    if op == "P1":
        return np.where(((idx >> q) & 1) == 1, s, 0.0)
    if op == "X":
        return s[idx ^ (1 << q)]
    if op == "Z":
        return s * (1.0 - 2.0 * ((idx >> q) & 1))
    if op == "Y":
        b = (idx >> q) & 1
        return (-1j * (1.0 - 2.0 * b)) * s[idx ^ (1 << q)]
    raise ValueError(f"Unknown local op: {op}")


def _cross_gate_terms(kind: str, angle: float, ctrl_in_a: bool) -> List[Tuple[complex, str, str]]:
    """Exact Operator Schmidt terms (coeff, op_A, op_B) for a cross-partition gate."""
    if kind == "CX":
        if ctrl_in_a:
            return [(1.0 + 0j, "P0", "I"), (1.0 + 0j, "P1", "X")]
        return [(1.0 + 0j, "I", "P0"), (1.0 + 0j, "X", "P1")]
    if kind == "CZ":
        return [(1.0 + 0j, "P0", "I"), (1.0 + 0j, "P1", "Z")]
    if kind == "RZZ":
        c = math.cos(angle / 2.0)
        s = -1j * math.sin(angle / 2.0)
        return [(complex(c), "I", "I"), (complex(s), "Z", "Z")]
    if kind == "SWAP":
        return [
            (0.5 + 0j, "I", "I"),
            (0.5 + 0j, "X", "X"),
            (0.5 + 0j, "Y", "Y"),
            (0.5 + 0j, "Z", "Z"),
        ]
    raise ValueError(f"Unsupported cross-boundary gate: {kind}")


def find_min_cut_bipartition(n: int, gates: Sequence[Gate]) -> Tuple[List[int], List[int], List[Gate]]:
    """Find balanced bipartition (A, B) minimizing log2(operator Schmidt rank) across cut.

    Uses multi-start Kernighan-Lin local search (O(n^2) per pass, very fast for n <= 64).
    """
    adj = np.zeros((n, n), dtype=np.float64)
    for kind, qs, _ in gates:
        if len(qs) == 2:
            w = math.log2(_gate_op_schmidt_rank(kind))
            adj[qs[0], qs[1]] += w
            adj[qs[1], qs[0]] += w

    target_a = n // 2
    best_cost = float("inf")
    best_a: List[int] = list(range(target_a))

    # Deterministic candidate starts: contiguous half, even/odd, spectral Fiedler vector
    starts: List[List[int]] = [
        list(range(target_a)),
        list(range(0, n, 2))[:target_a],
    ]
    # Add Fiedler-vector partition if graph has edges
    deg = np.sum(adj, axis=1)
    if np.any(deg > 0):
        lap = np.diag(deg) - adj
        _, vecs = np.linalg.eigh(lap)
        order = list(np.argsort(vecs[:, 1]))
        starts.append(sorted(order[:target_a]))

    for init_a in starts:
        in_a = np.zeros(n, dtype=bool)
        in_a[init_a] = True
        # Ensure exact size target_a
        while np.sum(in_a) < target_a:
            in_a[int(np.where(~in_a)[0][0])] = True
        while np.sum(in_a) > target_a:
            in_a[int(np.where(in_a)[0][0])] = False

        # Greedy pairwise swap refinement (Kernighan-Lin 1-swap)
        improved = True
        passes = 0
        while improved and passes < 15:
            improved = False
            passes += 1
            a_nodes = np.where(in_a)[0]
            b_nodes = np.where(~in_a)[0]
            # External - internal cost for each node
            ext_a = adj[np.ix_(a_nodes, b_nodes)].sum(axis=1)
            int_a = adj[np.ix_(a_nodes, a_nodes)].sum(axis=1)
            d_a = ext_a - int_a

            ext_b = adj[np.ix_(b_nodes, a_nodes)].sum(axis=1)
            int_b = adj[np.ix_(b_nodes, b_nodes)].sum(axis=1)
            d_b = ext_b - int_b

            # Gain of swapping a_nodes[i] and b_nodes[j] is d_a[i] + d_b[j] - 2*adj[a,b]
            gains = d_a[:, None] + d_b[None, :] - 2.0 * adj[np.ix_(a_nodes, b_nodes)]
            flat_idx = int(np.argmax(gains))
            max_gain = float(gains.ravel()[flat_idx])
            if max_gain > 1e-12:
                i, j = divmod(flat_idx, len(b_nodes))
                in_a[a_nodes[i]] = False
                in_a[b_nodes[j]] = True
                improved = True

        a_list = sorted(int(x) for x in np.where(in_a)[0])
        b_list = sorted(int(x) for x in np.where(~in_a)[0])
        cost = float(adj[np.ix_(a_list, b_list)].sum())
        if cost < best_cost:
            best_cost = cost
            best_a = a_list

    set_a = set(best_a)
    best_b = [q for q in range(n) if q not in set_a]
    cut_gates = [g for g in gates if len(g[1]) == 2 and ((g[1][0] in set_a) != (g[1][1] in set_a))]
    return best_a, best_b, cut_gates


def _compress_boundary(
    states_a: np.ndarray,
    states_b: np.ndarray,
    weights: np.ndarray,
    tol: float = 1e-13,
    rank_cap: int | None = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Exact (or capped) QR+SVD boundary compression of sum_k w_k |a_k> |b_k>.

    states_a: (R, 2^nA), states_b: (R, 2^nB), weights: (R,)
    Returns (new_a, new_b, new_w, trunc_err_sq).
    """
    r = len(weights)
    if r <= 1:
        return states_a, states_b, weights, 0.0

    # QR on transposed state matrices: A^T = Q_A R_A, B^T = Q_B R_B
    q_a, r_a = np.linalg.qr(states_a.T, mode="reduced")  # (2^nA, kA), (kA, R)
    q_b, r_b = np.linalg.qr(states_b.T, mode="reduced")  # (2^nB, kB), (kB, R)

    # Core matrix M = R_A diag(w) R_B^T  (shape kA x kB)
    core = (r_a * weights[None, :]) @ r_b.T
    u, s, vh = np.linalg.svd(core, full_matrices=False)
    keep = int(np.sum(s > tol))
    if rank_cap is not None:
        keep = min(keep, rank_cap)
    keep = max(1, keep)
    trunc_sq = float(np.sum(s[keep:] ** 2)) if keep < len(s) else 0.0

    new_a = (q_a @ u[:, :keep]).T  # (keep, 2^nA)
    new_b = (q_b @ vh[:keep, :].T).T  # (keep, 2^nB)
    new_w = s[:keep].astype(np.complex128)
    return new_a, new_b, new_w, trunc_sq


def _pauli_gram_matrix(states: np.ndarray, idx: np.ndarray, pstr: str) -> np.ndarray:
    """Compute Gram matrix G[i, j] = <states[i] | P | states[j]> for a batch of R states."""
    # Apply Pauli string to all R states vectorized: states shape (R, 2^m)
    outidx = idx.copy()
    phase = np.ones(len(idx), dtype=np.complex128)
    for q, p in enumerate(pstr):
        if p == "I":
            continue
        b = (idx >> q) & 1
        if p in "XY":
            outidx ^= 1 << q
        if p == "Z":
            phase *= 1 - 2 * b
        elif p == "Y":
            phase *= -1j * (1 - 2 * b)
    p_states = states[:, outidx] * phase[None, :]
    # G[i, j] = sum_x conj(states[i, x]) * p_states[j, x]
    return states.conj() @ p_states.T


def obd_evaluate(
    n: int,
    gates: Sequence[Gate],
    observable: str | Sequence[PauliTerm],
    init_state: np.ndarray | None = None,
    max_branch_budget: int = 32,
    max_mem_bytes: int = 64 * 1024 * 1024,
    cost_ratio_threshold: float = 0.65,
    force_obd: bool = False,
    compress_every_cut: bool = True,
    rank_cap: int | None = None,
) -> Tuple[float, Dict[str, object]]:
    """Run Exact Low-Rank Boundary Decomposition (OBD) with budget gate & refusal.

    Returns (expectation_value, diagnostics_dict).
    """
    t0 = time.perf_counter_ns()
    terms: List[PauliTerm] = [(1.0, observable)] if isinstance(observable, str) else list(observable)

    # 1. Backward lightcone pruning (valid whenever init_state is |0...0>)
    if init_state is None:
        active = set()
        for _, pstr in terms:
            active.update(q for q, p in enumerate(pstr) if p != "I")
        pruned_rev: List[Gate] = []
        for g in reversed(gates):
            if any(q in active for q in g[1]):
                pruned_rev.append(g)
                active.update(g[1])
        active_list = sorted(active)
        if not active_list:
            t_plan = (time.perf_counter_ns() - t0) / 1e6
            return float(sum(c for c, _ in terms)), {
                "status": "OK_TRIVIAL",
                "plan_ms": t_plan,
                "convert_ms": 0.0,
                "exec_ms": 0.0,
                "chi_init": 1,
                "chi_peak": 1,
                "chi_final": 1,
                "m_cut": 0,
                "qpu_gamma_sq": 1.0,
                "trunc_err_bound": 0.0,
            }
        remap_lc = {q: i for i, q in enumerate(active_list)}
        work_n = len(active_list)
        work_gates = [(k, tuple(remap_lc[q] for q in qs), a) for k, qs, a in reversed(pruned_rev)]
        work_terms = [(c, "".join(pstr[q] for q in active_list)) for c, pstr in terms]
    else:
        work_n = n
        work_gates = list(gates)
        work_terms = terms

    # 2. Min-cut bipartition
    if work_n < 2:
        t_plan = (time.perf_counter_ns() - t0) / 1e6
        t_e0 = time.perf_counter_ns()
        val = dense_sv(work_n, work_gates, work_terms, init_state=init_state)
        t_exec = (time.perf_counter_ns() - t_e0) / 1e6
        return val, {
            "status": "REFUSED_TOO_SMALL",
            "plan_ms": t_plan,
            "convert_ms": 0.0,
            "exec_ms": t_exec,
            "chi_init": 1,
            "chi_peak": 1,
            "chi_final": 1,
            "m_cut": 0,
            "qpu_gamma_sq": 1.0,
            "trunc_err_bound": 0.0,
        }

    qubits_a, qubits_b, cut_gates = find_min_cut_bipartition(work_n, work_gates)
    n_a, n_b = len(qubits_a), len(qubits_b)
    op_rank_prod = 1
    qpu_gamma = 1.0
    for cg in cut_gates:
        op_rank_prod *= _gate_op_schmidt_rank(cg[0])
        qpu_gamma *= qpd_gate_gamma(cg)

    # Estimate initial Schmidt rank (1 for |0..0>, else exact check during convert)
    est_chi0 = 1 if init_state is None else 2
    est_branches = min(est_chi0 * op_rank_prod, 1 << min(n_a, n_b))
    est_mem = est_branches * ((1 << n_a) + (1 << n_b)) * 16
    est_obd_cost = est_branches * (len(work_gates) + 1) * ((1 << n_a) + (1 << n_b)) + (est_branches**2) * len(work_terms) * ((1 << n_a) + (1 << n_b))
    est_dense_cost = (len(work_gates) + len(work_terms)) * (1 << work_n)

    t_plan = (time.perf_counter_ns() - t0) / 1e6

    # 3. Pre-registered Budget Gate & Refusal Rule
    if not force_obd:
        refuse_reason = None
        if op_rank_prod > max_branch_budget:
            refuse_reason = f"REFUSED_BRANCH_BUDGET(op_rank={op_rank_prod}>{max_branch_budget})"
        elif est_mem > max_mem_bytes:
            refuse_reason = f"REFUSED_MEM_BUDGET(est_bytes={est_mem}>{max_mem_bytes})"
        elif work_n <= 14 and est_obd_cost > cost_ratio_threshold * est_dense_cost:
            refuse_reason = "REFUSED_COST_GATE"

        if refuse_reason is not None:
            t_e0 = time.perf_counter_ns()
            val = dense_sv(work_n, work_gates, work_terms, init_state=init_state)
            t_exec = (time.perf_counter_ns() - t_e0) / 1e6
            return val, {
                "status": refuse_reason,
                "plan_ms": t_plan,
                "convert_ms": 0.0,
                "exec_ms": t_exec,
                "chi_init": est_chi0,
                "chi_peak": 0,
                "chi_final": 0,
                "m_cut": len(cut_gates),
                "qpu_gamma_sq": qpu_gamma * qpu_gamma,
                "trunc_err_bound": 0.0,
            }

    # 4. Representation Conversion (Initial State Schmidt Decomposition)
    t_c0 = time.perf_counter_ns()
    if init_state is None:
        states_a = np.zeros((1, 1 << n_a), dtype=np.complex128)
        states_a[0, 0] = 1.0
        states_b = np.zeros((1, 1 << n_b), dtype=np.complex128)
        states_b[0, 0] = 1.0
        weights = np.array([1.0 + 0j], dtype=np.complex128)
        chi_init = 1
    else:
        s_vals, u_a, v_b = state_schmidt_decomposition(init_state, work_n, qubits_a)
        chi_init = len(s_vals)
        if not force_obd and chi_init * op_rank_prod > max_branch_budget:
            t_conv = (time.perf_counter_ns() - t_c0) / 1e6
            t_e0 = time.perf_counter_ns()
            val = dense_sv(work_n, work_gates, work_terms, init_state=init_state)
            t_exec = (time.perf_counter_ns() - t_e0) / 1e6
            return val, {
                "status": f"REFUSED_INIT_RANK(chi0={chi_init})",
                "plan_ms": t_plan,
                "convert_ms": t_conv,
                "exec_ms": t_exec,
                "chi_init": chi_init,
                "chi_peak": chi_init,
                "chi_final": chi_init,
                "m_cut": len(cut_gates),
                "qpu_gamma_sq": qpu_gamma * qpu_gamma,
                "trunc_err_bound": 0.0,
            }
        states_a = np.ascontiguousarray(u_a.T)  # (chi_init, 2^nA)
        states_b = np.ascontiguousarray(v_b.T)  # (chi_init, 2^nB)
        weights = s_vals.astype(np.complex128)
    t_conv = (time.perf_counter_ns() - t_c0) / 1e6

    # 5. Subcircuit Evolution + Cross-Boundary Operator Schmidt Expansion & Compression
    t_e0 = time.perf_counter_ns()
    map_a = {q: i for i, q in enumerate(qubits_a)}
    map_b = {q: i for i, q in enumerate(qubits_b)}
    idx_a = np.arange(1 << n_a, dtype=np.int64)
    idx_b = np.arange(1 << n_b, dtype=np.int64)

    chi_peak = chi_init
    trunc_sq = 0.0

    for kind, qs, angle in work_gates:
        if all(q in map_a for q in qs):
            lqs = tuple(map_a[q] for q in qs)
            for b_i in range(len(weights)):
                states_a[b_i] = apply_gate_sv(states_a[b_i], idx_a, (kind, lqs, angle))
        elif all(q in map_b for q in qs):
            lqs = tuple(map_b[q] for q in qs)
            for b_i in range(len(weights)):
                states_b[b_i] = apply_gate_sv(states_b[b_i], idx_b, (kind, lqs, angle))
        else:
            # Cross-boundary gate: expand via Operator Schmidt decomposition
            ctrl_in_a = qs[0] in map_a
            qa = map_a[qs[0]] if ctrl_in_a else map_a[qs[1]]
            qb = map_b[qs[1]] if ctrl_in_a else map_b[qs[0]]
            op_terms = _cross_gate_terms(kind, angle, ctrl_in_a)
            new_a_list = []
            new_b_list = []
            new_w_list = []
            for coeff, op_a, op_b in op_terms:
                for b_i in range(len(weights)):
                    sa_new = _apply_local_op_sv(states_a[b_i], idx_a, qa, op_a)
                    sb_new = _apply_local_op_sv(states_b[b_i], idx_b, qb, op_b)
                    # Skip exact-zero projected branches immediately
                    if np.any(sa_new) and np.any(sb_new):
                        new_a_list.append(sa_new)
                        new_b_list.append(sb_new)
                        new_w_list.append(weights[b_i] * coeff)
            states_a = np.asarray(new_a_list, dtype=np.complex128)
            states_b = np.asarray(new_b_list, dtype=np.complex128)
            weights = np.asarray(new_w_list, dtype=np.complex128)
            chi_peak = max(chi_peak, len(weights))
            if compress_every_cut and len(weights) > 1:
                states_a, states_b, weights, tsq = _compress_boundary(
                    states_a, states_b, weights, rank_cap=rank_cap
                )
                trunc_sq += tsq

    # 6. Exact Cross-Boundary Observable Recovery
    # <Psi| O_A x O_B |Psi> = sum_{i, j} w_i^* w_j G_A[i, j] G_B[i, j]
    w_outer = np.outer(weights.conj(), weights)
    total = 0.0
    for coeff, pstr in work_terms:
        pstr_a = "".join(pstr[q] for q in qubits_a)
        pstr_b = "".join(pstr[q] for q in qubits_b)
        g_a = _pauli_gram_matrix(states_a, idx_a, pstr_a)
        g_b = _pauli_gram_matrix(states_b, idx_b, pstr_b)
        total += coeff * float(np.sum(w_outer * g_a * g_b).real)

    t_exec = (time.perf_counter_ns() - t_e0) / 1e6
    obs_norm = sum(abs(c) for c, _ in work_terms)
    return float(total), {
        "status": "OK_OBD",
        "plan_ms": t_plan,
        "convert_ms": t_conv,
        "exec_ms": t_exec,
        "chi_init": chi_init,
        "chi_peak": chi_peak,
        "chi_final": len(weights),
        "m_cut": len(cut_gates),
        "qpu_gamma_sq": qpu_gamma * qpu_gamma,
        "trunc_err_bound": float(2.0 * obs_norm * math.sqrt(max(0.0, trunc_sq))),
    }
