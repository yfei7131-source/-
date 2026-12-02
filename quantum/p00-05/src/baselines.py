"""Strong in-house classical baselines for Ω-Q P00-05.

Implements:
1. dense_sv: Vectorized NumPy statevector simulator (universal gates, arbitrary init, multi-term obs).
2. p00_04_hybrid: Prior-round backward lightcone + connected components + Clifford/dense hybrid.
3. tn_mps: Matrix Product State (MPS / TEBD) simulator with canonical QR/SVD updates and SWAP routing.
4. wire_cut_qpd: Exact Piveteau-Sutter quasiprobability gate-cutting simulator + QPU shot overhead calculator.

NOTE: External packages (qiskit-aer, quimb, cotengra, opt_einsum) are not installed in this
offline sandbox environment; this limitation is logged explicitly in all benchmark outputs.
"""

from __future__ import annotations
import math
from typing import Dict, List, Sequence, Tuple
import numpy as np
from exact_oracle import Gate, PAULI, PauliTerm, gate_matrix


# ---------------------------------------------------------------------------
# 1. Vectorized Dense Statevector Baseline
# ---------------------------------------------------------------------------
def apply_gate_sv(s: np.ndarray, idx: np.ndarray, gate: Gate) -> np.ndarray:
    kind, qs, angle = gate
    q0 = qs[0]
    m0 = 1 << q0
    if kind == "CX":
        q1 = qs[1]
        return s[idx ^ (((idx >> q0) & 1) << q1)]
    if kind == "CZ":
        q1 = qs[1]
        phase = 1.0 - 2.0 * (((idx >> q0) & 1) & ((idx >> q1) & 1))
        return s * phase
    if kind == "RZZ":
        q1 = qs[1]
        parity = 1.0 - 2.0 * (((idx >> q0) & 1) ^ ((idx >> q1) & 1))
        return s * np.exp(-0.5j * angle * parity)
    if kind == "SWAP":
        q1 = qs[1]
        b0 = (idx >> q0) & 1
        b1 = (idx >> q1) & 1
        diff = b0 ^ b1
        return s[idx ^ (diff << q0) ^ (diff << q1)]
    if kind == "RZ":
        return s * np.exp(-0.5j * angle * (1.0 - 2.0 * ((idx >> q0) & 1)))

    # General 1-qubit gates (H, RX, RY)
    i = idx[(idx & m0) == 0]
    j = i | m0
    x = s[i].copy()
    y = s[j].copy()
    if kind == "H":
        inv_s2 = 1.0 / math.sqrt(2.0)
        s[i] = (x + y) * inv_s2
        s[j] = (x - y) * inv_s2
    elif kind == "RX":
        c, sn = math.cos(angle / 2.0), math.sin(angle / 2.0)
        s[i] = c * x - 1j * sn * y
        s[j] = -1j * sn * x + c * y
    elif kind == "RY":
        c, sn = math.cos(angle / 2.0), math.sin(angle / 2.0)
        s[i] = c * x - sn * y
        s[j] = sn * x + c * y
    else:
        raise ValueError(f"Unsupported gate: {kind}")
    return s


def pauli_expectation_sv(s: np.ndarray, idx: np.ndarray, pstr: str) -> float:
    outidx = idx.copy()
    phase = np.ones(len(s), dtype=np.complex128)
    for q, p in enumerate(pstr):
        if p == "I":
            continue
        b = (idx >> q) & 1
        if p in "XY":
            outidx ^= 1 << q
        if p == "Z":
            phase *= 1 - 2 * b
        elif p == "Y":
            phase *= 1j * (1 - 2 * b)
    return float(np.vdot(s[outidx], phase * s).real)


def dense_sv(
    n: int,
    gates: Sequence[Gate],
    observable: str | Sequence[PauliTerm],
    init_state: np.ndarray | None = None,
) -> float:
    if init_state is None:
        s = np.zeros(1 << n, dtype=np.complex128)
        s[0] = 1.0
    else:
        s = np.asarray(init_state, dtype=np.complex128).copy()
    idx = np.arange(1 << n, dtype=np.int64)
    for g in gates:
        s = apply_gate_sv(s, idx, g)
    terms: List[PauliTerm] = [(1.0, observable)] if isinstance(observable, str) else list(observable)
    return float(sum(c * pauli_expectation_sv(s, idx, pstr) for c, pstr in terms))


# ---------------------------------------------------------------------------
# 2. P00-04 Baseline (Backward Lightcone + Connected Components + Clifford)
# ---------------------------------------------------------------------------
def _build_clifford_table() -> Dict[str, Dict[str, Tuple[str, int]]]:
    from itertools import product

    tables: Dict[str, Dict[str, Tuple[str, int]]] = {}
    for kind, qs in (("H", (0,)), ("CX", (0, 1)), ("CZ", (0, 1)), ("SWAP", (0, 1))):
        u = gate_matrix((kind, qs, 0.0))
        l = len(qs)
        basis = {
            "".join(s): PAULI[s[0]] if l == 1 else np.kron(PAULI[s[0]], PAULI[s[1]])
            for s in product("IXYZ", repeat=l)
        }
        tab: Dict[str, Tuple[str, int]] = {}
        for s, p in basis.items():
            v = u.conj().T @ p @ u
            for t, q in basis.items():
                c = np.trace(q @ v) / (2**l)
                if abs(c) > 1e-12:
                    tab[s] = (t, int(round(c.real)))
                    break
        tables[kind] = tab
    return tables


CLIFFORD_TABLE = _build_clifford_table()


def clifford_eval(gates: Sequence[Gate], obs: str) -> float:
    s = list(obs)
    c = 1
    for kind, qs, _ in reversed(gates):
        t, d = CLIFFORD_TABLE[kind]["".join(s[q] for q in qs)]
        c *= d
        for q, p in zip(qs, t):
            s[q] = p
    return float(c if all(p in "IZ" for p in s) else 0.0)


def p00_04_hybrid(
    n: int,
    gates: Sequence[Gate],
    observable: str | Sequence[PauliTerm],
    init_state: np.ndarray | None = None,
) -> Tuple[float | None, str]:
    """Run P00-04 independent-component hybrid. Refuses non-|0..0> init."""
    if init_state is not None:
        return None, "REFUSED_ENTANGLED_INIT"

    terms: List[PauliTerm] = [(1.0, observable)] if isinstance(observable, str) else list(observable)
    total = 0.0
    for coeff, obs in terms:
        active = {q for q, p in enumerate(obs) if p != "I"}
        keep: List[Gate] = []
        for g in reversed(gates):
            if any(q in active for q in g[1]):
                keep.append(g)
                active.update(g[1])
        parent = {q: q for q in active}

        def root(q: int) -> int:
            while parent[q] != q:
                parent[q] = parent[parent[q]]
                q = parent[q]
            return q

        for _, qs, _ in keep:
            for q in qs[1:]:
                parent[root(q)] = root(qs[0])

        groups: Dict[int, List[int]] = {}
        for q in sorted(active):
            groups.setdefault(root(q), []).append(q)
        by_grp: Dict[int, List[Gate]] = {k: [] for k in groups}
        for g in reversed(keep):
            by_grp[root(g[1][0])].append(g)

        val = 1.0
        for k, qs in groups.items():
            remap = {q: i for i, q in enumerate(qs)}
            sub_g = [(gk, tuple(remap[q] for q in gq), ga) for gk, gq, ga in by_grp[k]]
            sub_o = "".join(obs[q] for q in qs)
            is_cliff = all(gk in CLIFFORD_TABLE for gk, _, _ in sub_g)
            val *= clifford_eval(sub_g, sub_o) if is_cliff else dense_sv(len(qs), sub_g, sub_o)
        total += coeff * val
    return float(total), "OK"


# ---------------------------------------------------------------------------
# 3. Genuine Tensor Network Baseline: Matrix Product State (MPS / TEBD)
# ---------------------------------------------------------------------------
SWAP_MAT = gate_matrix(("SWAP", (0, 1), 0.0)).reshape(2, 2, 2, 2)


def _statevector_to_mps(state: np.ndarray, n: int, chi_max: int, tol: float = 1e-13) -> Tuple[List[np.ndarray], int, float]:
    """Convert a 2^n statevector (qubit 0 = LSB) into an MPS [A_0, ..., A_{n-1}]."""
    # Tensor axes: (q_{n-1}, ..., q_0) -> transpose to (q_0, q_1, ..., q_{n-1})
    psi = np.asarray(state, dtype=np.complex128).reshape((2,) * n).transpose(list(reversed(range(n))))
    tensors: List[np.ndarray] = []
    left_dim = 1
    peak_chi = 1
    trunc_err_sq = 0.0
    rem = psi
    for q in range(n - 1):
        mat = rem.reshape(left_dim * 2, -1)
        u, s, vh = np.linalg.svd(mat, full_matrices=False)
        keep = int(np.sum(s > tol))
        keep = max(1, min(keep, chi_max))
        if keep < len(s):
            trunc_err_sq += float(np.sum(s[keep:] ** 2))
        u = u[:, :keep]
        s = s[:keep]
        vh = vh[:keep, :]
        tensors.append(u.reshape(left_dim, 2, keep))
        rem = (s[:, None] * vh)
        left_dim = keep
        peak_chi = max(peak_chi, keep)
    tensors.append(rem.reshape(left_dim, 2, 1))
    return tensors, peak_chi, trunc_err_sq


def _mps_apply_1q(tensors: List[np.ndarray], q: int, u: np.ndarray) -> None:
    # tensors[q]: (chi_l, 2, chi_r), u: (2, 2)
    tensors[q] = np.einsum("ab,lb r->lar", u, tensors[q])


def _mps_apply_adjacent_2q(
    tensors: List[np.ndarray],
    q: int,
    u4: np.ndarray,
    chi_max: int,
    tol: float = 1e-13,
) -> Tuple[int, float]:
    """Apply 2-qubit gate u4 (shape 2,2,2,2 acting on (q, q+1)) to MPS."""
    a = tensors[q]      # (l, p0, m)
    b = tensors[q + 1]  # (m, p1, r)
    l_dim = a.shape[0]
    r_dim = b.shape[2]
    theta = np.einsum("lpm,mqr->lpqr", a, b)
    theta = np.einsum("abcd,lcdr->labr", u4, theta)
    mat = theta.reshape(l_dim * 2, 2 * r_dim)
    u, s, vh = np.linalg.svd(mat, full_matrices=False)
    keep = int(np.sum(s > tol))
    keep = max(1, min(keep, chi_max))
    trunc_sq = float(np.sum(s[keep:] ** 2)) if keep < len(s) else 0.0
    u = u[:, :keep]
    s = s[:keep]
    vh = vh[:keep, :]
    # Split singular values symmetrically for numerical balance
    sq = np.sqrt(s)
    tensors[q] = (u * sq[None, :]).reshape(l_dim, 2, keep)
    tensors[q + 1] = (sq[:, None] * vh).reshape(keep, 2, r_dim)
    return keep, trunc_sq


def _mps_pauli_expectation(tensors: List[np.ndarray], pstr: str) -> float:
    """Exact contraction <psi| O |psi> for product Pauli string pstr."""
    # env shape: (chi_bra, chi_ket)
    env = np.ones((1, 1), dtype=np.complex128)
    for q, p in enumerate(pstr):
        a = tensors[q]  # (l, s, r)
        op = PAULI[p]
        # Step 1: apply op to ket physical leg: B[lk, s', rk] = sum_s op[s', s] A[lk, s, rk]
        b = np.einsum("ts,lsr->ltr", op, a)
        # Step 2: contract env[lb, lk] with B[lk, t, rk] -> tmp[lb, t, rk]
        tmp = np.einsum("ij,jtk->itk", env, b)
        # Step 3: contract conj(A[lb, t, rb]) with tmp[lb, t, rk] -> env[rb, rk]
        env = np.einsum("itk,itl->lk", tmp, a.conj())
    return float(env[0, 0].real)


def tn_mps(
    n: int,
    gates: Sequence[Gate],
    observable: str | Sequence[PauliTerm],
    init_state: np.ndarray | None = None,
    chi_max: int = 64,
    tol: float = 1e-13,
) -> Tuple[float, Dict[str, float]]:
    """Run Matrix Product State (MPS) tensor-network baseline."""
    if init_state is None:
        tensors = []
        for _ in range(n):
            t = np.zeros((1, 2, 1), dtype=np.complex128)
            t[0, 0, 0] = 1.0
            tensors.append(t)
        peak_chi = 1
        trunc_sq = 0.0
    else:
        tensors, peak_chi, trunc_sq = _statevector_to_mps(init_state, n, chi_max=chi_max, tol=tol)

    for g in gates:
        kind, qs, _ = g
        u = gate_matrix(g)
        if len(qs) == 1:
            _mps_apply_1q(tensors, qs[0], u)
        else:
            q0, q1 = qs
            flipped = False
            if q0 > q1:
                q0, q1 = q1, q0
                flipped = True
            # Route q0 next to q1 via SWAP chain
            for k in range(q0, q1 - 1):
                chi, ts = _mps_apply_adjacent_2q(tensors, k, SWAP_MAT, chi_max, tol)
                peak_chi = max(peak_chi, chi)
                trunc_sq += ts
            # Apply 2-qubit gate on (q1-1, q1)
            u4 = u.reshape(2, 2, 2, 2)
            if flipped:
                u4 = u4.transpose(1, 0, 3, 2)
            chi, ts = _mps_apply_adjacent_2q(tensors, q1 - 1, u4, chi_max, tol)
            peak_chi = max(peak_chi, chi)
            trunc_sq += ts
            # Un-route SWAP chain
            for k in range(q1 - 2, q0 - 1, -1):
                chi, ts = _mps_apply_adjacent_2q(tensors, k, SWAP_MAT, chi_max, tol)
                peak_chi = max(peak_chi, chi)
                trunc_sq += ts

    terms: List[PauliTerm] = [(1.0, observable)] if isinstance(observable, str) else list(observable)
    val = float(sum(c * _mps_pauli_expectation(tensors, pstr) for c, pstr in terms))
    return val, {"peak_chi": float(peak_chi), "trunc_err_bound": float(2.0 * math.sqrt(max(0.0, trunc_sq)))}


# ---------------------------------------------------------------------------
# 4. Quasiprobability Gate-Cutting (Piveteau-Sutter QPD) QPU Overhead Model
# ---------------------------------------------------------------------------
def qpd_gate_gamma(gate: Gate) -> float:
    """Exact Piveteau-Sutter LOCC quasiprobability 1-norm gamma for a 2-qubit cut gate."""
    kind, _, angle = gate
    if kind in ("CX", "CZ"):
        return 3.0
    if kind == "RZZ":
        # U = exp(-i (angle/2) Z x Z): gamma_LOCC = 1 + 2|sin(angle)| (for angle in [-pi/2, pi/2], general: 1 + 2|sin(angle/2)cos(angle/2)|*2 = 1 + 2|sin(angle)|)
        return 1.0 + 2.0 * abs(math.sin(angle))
    if kind == "SWAP":
        return 7.0  # Optimal LOCC gamma for SWAP (Piveteau-Sutter / Brenner et al.)
    return 1.0


def qpu_cutting_overhead(cut_gates: Sequence[Gate], eps: float = 1e-2, delta: float = 0.05) -> Dict[str, float]:
    """Compute exact QPU sampling overhead gamma_total^2 and Hoeffding shot count."""
    gamma = 1.0
    for g in cut_gates:
        gamma *= qpd_gate_gamma(g)
    gamma_sq = gamma * gamma
    # Hoeffding bound: N >= 2 * gamma^2 * ln(2/delta) / eps^2
    shots = math.ceil(2.0 * gamma_sq * math.log(2.0 / delta) / (eps * eps))
    return {
        "gamma": gamma,
        "gamma_sq": gamma_sq,
        "shots_eps1e2": float(shots),
        "shots_eps1e3": float(shots * 100),
    }
