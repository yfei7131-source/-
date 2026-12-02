"""PROJECT Ω-Q / P00-05-R1: Strengthened Internal Classical Baselines.

Because offline sandbox lacks external third-party packages (`qiskit-aer`, `quimb`, `cotengra`,
`opt_einsum`), we explicitly record that environment blocker (Blocker 7) AND implement four
distinct, algorithmically diverse classical baselines within NumPy/SciPy:
1. `dense_sv`: Vectorized NumPy statevector simulator, O(|G| 2^n).
2. `scipy_sparse_sv`: SciPy CSR sparse Kronecker gate evolution (for sparse/shallow structure).
3. `tn_mps_r1`: Canonical 1D Matrix Product State simulator with exact cumulative SVD error sum_t delta_t.
4. `clifford_tableau`: Exact Aaronson-Gottesman O(n^2) Stabilizer Tableau simulator in pure NumPy
   for Clifford circuits (H, S, X, Y, Z, CX, CZ, SWAP) — a genuine polynomial-time strong baseline!
"""

from __future__ import annotations

import math
import time
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import sparse

from obd_r1 import Gate, PauliTerm, _single_qubit_matrix, read_proc_memory_bytes


def dense_sv_evaluate(
    n: int,
    gates: List[Gate],
    observable: List[PauliTerm],
    init_state: Optional[np.ndarray] = None,
) -> Dict[str, object]:
    """Vectorized NumPy statevector baseline."""
    t0 = time.perf_counter()
    mem0 = read_proc_memory_bytes()
    if init_state is None:
        sv = np.zeros(1 << n, dtype=np.complex128)
        sv[0] = 1.0
    else:
        sv = init_state.astype(np.complex128, copy=True)

    for gname, targets, params in gates:
        u = gname.upper()
        if len(targets) == 1:
            q = targets[0]
            mat = _single_qubit_matrix(gname, params)
            s = sv.reshape(1 << q, 2, 1 << (n - q - 1))
            sv = np.einsum("ab,cbd->cad", mat, s, optimize=True).reshape(-1)
        else:
            q0, q1 = targets
            if u in ("CX", "CNOT"):
                u4 = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]], dtype=np.complex128)
            elif u == "CZ":
                u4 = np.diag([1.0, 1.0, 1.0, -1.0]).astype(np.complex128)
            elif u == "SWAP":
                u4 = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=np.complex128)
            elif u == "RZZ":
                th = params[0]
                ep = complex(math.cos(th / 2.0), -math.sin(th / 2.0))
                em = complex(math.cos(th / 2.0), math.sin(th / 2.0))
                u4 = np.diag([ep, em, em, ep])
            else:
                raise ValueError(f"Unsupported 2q gate: {gname}")
            tens = sv.reshape((2,) * n)
            perm = [q0, q1] + [i for i in range(n) if i != q0 and i != q1]
            inv_perm = np.argsort(perm)
            tp = np.transpose(tens, perm).reshape(4, -1)
            to = (u4 @ tp).reshape((2, 2) + (2,) * (n - 2))
            sv = np.transpose(to, inv_perm).reshape(-1)

    val = 0.0
    for coeff, paulis in observable:
        mod = sv.copy()
        for q, p in paulis.items():
            if p != "I":
                mat = _single_qubit_matrix(p, ())
                s = mod.reshape(1 << q, 2, 1 << (n - q - 1))
                mod = np.einsum("ab,cbd->cad", mat, s, optimize=True).reshape(-1)
        val += coeff * float(np.vdot(sv, mod).real)

    dt_ms = (time.perf_counter() - t0) * 1000.0
    mem1 = read_proc_memory_bytes()
    return {
        "status": "OK_DENSE_SV",
        "value": val,
        "total_wall_ms": dt_ms,
        "process_rss_delta_bytes": max(0, mem1["vm_rss_bytes"] - mem0["vm_rss_bytes"]),
        "process_vm_hwm_bytes": mem1["vm_hwm_bytes"],
    }


def scipy_sparse_evaluate(
    n: int,
    gates: List[Gate],
    observable: List[PauliTerm],
    init_state: Optional[np.ndarray] = None,
) -> Dict[str, object]:
    """SciPy CSR sparse-matrix operator evolution baseline (for n <= 16)."""
    if n > 16:
        return {"status": "SKIPPED_TOO_LARGE", "reason": "n > 16 sparse dim limit"}
    t0 = time.perf_counter()
    dim = 1 << n
    sv = np.zeros(dim, dtype=np.complex128) if init_state is None else init_state.astype(np.complex128, copy=True)
    if init_state is None:
        sv[0] = 1.0

    id2 = sparse.eye(2, format="csr", dtype=np.complex128)
    p0 = sparse.csr_matrix([[1.0, 0.0], [0.0, 0.0]], dtype=np.complex128)
    p1 = sparse.csr_matrix([[0.0, 0.0], [0.0, 1.0]], dtype=np.complex128)

    def kron_1q(mat: np.ndarray, q: int) -> sparse.csr_matrix:
        op = sparse.csr_matrix(mat, dtype=np.complex128)
        left = sparse.eye(1 << q, format="csr", dtype=np.complex128) if q > 0 else None
        right = sparse.eye(1 << (n - q - 1), format="csr", dtype=np.complex128) if q < n - 1 else None
        res = op
        if left is not None:
            res = sparse.kron(left, res, format="csr")
        if right is not None:
            res = sparse.kron(res, right, format="csr")
        return res

    def kron_pair(op_a: sparse.csr_matrix, qa: int, op_b: sparse.csr_matrix, qb: int) -> sparse.csr_matrix:
        mats = [id2] * n
        mats[qa] = op_a
        mats[qb] = op_b
        res = mats[0]
        for m in mats[1:]:
            res = sparse.kron(res, m, format="csr")
        return res

    for gname, targets, params in gates:
        u = gname.upper()
        if len(targets) == 1:
            sv = kron_1q(_single_qubit_matrix(gname, params), targets[0]) @ sv
        else:
            q0, q1 = targets
            if u in ("CX", "CNOT"):
                x_sp = sparse.csr_matrix([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128)
                op = kron_pair(p0, q0, id2, q1) + kron_pair(p1, q0, x_sp, q1)
            elif u == "CZ":
                z_sp = sparse.csr_matrix([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128)
                op = kron_pair(p0, q0, id2, q1) + kron_pair(p1, q0, z_sp, q1)
            elif u == "RZZ":
                th = params[0]
                z_sp = sparse.csr_matrix([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128)
                op = math.cos(th / 2.0) * sparse.eye(dim, format="csr", dtype=np.complex128) - 1j * math.sin(th / 2.0) * kron_pair(z_sp, q0, z_sp, q1)
            elif u == "SWAP":
                x_sp = sparse.csr_matrix([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128)
                y_sp = sparse.csr_matrix([[0.0, -1j], [1j, 0.0]], dtype=np.complex128)
                z_sp = sparse.csr_matrix([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128)
                op = 0.5 * (
                    sparse.eye(dim, format="csr", dtype=np.complex128)
                    + kron_pair(x_sp, q0, x_sp, q1)
                    + kron_pair(y_sp, q0, y_sp, q1)
                    + kron_pair(z_sp, q0, z_sp, q1)
                )
            else:
                raise ValueError(f"Unsupported 2q gate: {gname}")
            sv = op @ sv

    val = 0.0
    for coeff, paulis in observable:
        mod = sv.copy()
        for q, p in paulis.items():
            if p != "I":
                mod = kron_1q(_single_qubit_matrix(p, ()), q) @ mod
        val += coeff * float(np.vdot(sv, mod).real)

    return {
        "status": "OK_SCIPY_SPARSE",
        "value": val,
        "total_wall_ms": (time.perf_counter() - t0) * 1000.0,
    }


def tn_mps_evaluate_r1(
    n: int,
    gates: List[Gate],
    observable: List[PauliTerm],
    chi_max: int = 32,
) -> Dict[str, object]:
    """1D Matrix Product State simulator (from |0...0>) with exact cumulative SVD error sum_t delta_t."""
    t0 = time.perf_counter()
    # tensors[i] has shape (chi_l, 2, chi_r)
    tensors = [np.zeros((1, 2, 1), dtype=np.complex128) for _ in range(n)]
    for i in range(n):
        tensors[i][0, 0, 0] = 1.0

    trunc_l2_cum = 0.0
    max_chi_seen = 1

    def apply_adjacent_2q(i: int, u4: np.ndarray) -> None:
        nonlocal trunc_l2_cum, max_chi_seen
        a, b = tensors[i], tensors[i + 1]
        chi_l, _, chi_m = a.shape
        _, _, chi_r = b.shape
        theta = np.einsum("ijk,klm->ijlm", a, b).reshape(chi_l, 4, chi_r)
        theta = np.einsum("ab,lbr->lar", u4, theta).reshape(chi_l * 2, 2 * chi_r)
        u, s, vh = np.linalg.svd(theta, full_matrices=False)
        keep = max(1, min(chi_max, int(np.sum(s > 1e-13))))
        if keep < len(s):
            trunc_l2_cum += float(np.linalg.norm(s[keep:]))
        max_chi_seen = max(max_chi_seen, keep)
        tensors[i] = u[:, :keep].reshape(chi_l, 2, keep)
        tensors[i + 1] = (s[:keep, None] * vh[:keep, :]).reshape(keep, 2, chi_r)

    swap_mat = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=np.complex128)

    for gname, targets, params in gates:
        u = gname.upper()
        if len(targets) == 1:
            q = targets[0]
            mat = _single_qubit_matrix(gname, params)
            tensors[q] = np.einsum("ab,lbr->lar", mat, tensors[q])
        else:
            q0, q1 = targets
            if u in ("CX", "CNOT"):
                u4 = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]], dtype=np.complex128)
            elif u == "CZ":
                u4 = np.diag([1.0, 1.0, 1.0, -1.0]).astype(np.complex128)
            elif u == "SWAP":
                u4 = swap_mat
            elif u == "RZZ":
                th = params[0]
                ep = complex(math.cos(th / 2.0), -math.sin(th / 2.0))
                em = complex(math.cos(th / 2.0), math.sin(th / 2.0))
                u4 = np.diag([ep, em, em, ep])
            else:
                raise ValueError(f"Unsupported 2q gate: {gname}")

            # Swap network for non-adjacent qubits
            swapped = False
            if q0 > q1:
                # Reverse target roles in 2q matrix
                u4 = swap_mat @ u4 @ swap_mat
                q0, q1 = q1, q0
                swapped = True
            for pos in range(q0, q1 - 1):
                apply_adjacent_2q(pos, swap_mat)
            apply_adjacent_2q(q1 - 1, u4)
            for pos in range(q1 - 2, q0 - 1, -1):
                apply_adjacent_2q(pos, swap_mat)

    # Exact MPS expectation value via transfer matrices
    val = 0.0
    for coeff, paulis in observable:
        env = np.ones((1, 1), dtype=np.complex128)
        for i in range(n):
            a = tensors[i]
            p = paulis.get(i, "I")
            if p == "I":
                a_op = a
            else:
                mat = _single_qubit_matrix(p, ())
                a_op = np.einsum("pq,lqr->lpr", mat, a)
            env = np.einsum("ab,apq,bpr->qr", env, a.conj(), a_op)
        val += coeff * float(env[0, 0].real)

    return {
        "status": "OK_TN_MPS_R1",
        "value": val,
        "chi_max": chi_max,
        "max_chi_seen": max_chi_seen,
        "trunc_l2_cum": trunc_l2_cum,
        "total_wall_ms": (time.perf_counter() - t0) * 1000.0,
    }


def is_clifford_circuit(gates: List[Gate]) -> bool:
    cliff = {"H", "S", "X", "Y", "Z", "CX", "CNOT", "CZ", "SWAP"}
    return all(g[0].upper() in cliff for g in gates)


def clifford_tableau_evaluate(
    n: int,
    gates: List[Gate],
    observable: List[PauliTerm],
) -> Dict[str, object]:
    """Exact O(n^2) Aaronson-Gottesman Stabilizer Tableau simulator for Clifford circuits + Pauli obs.

    Represents stabilizer generators (rows 0..n-1) as binary (X | Z | phase_bit) table of shape (n, 2n+1),
    initialized to Z_0, Z_1, ..., Z_{n-1} with phase 0 (+1).
    """
    if not is_clifford_circuit(gates):
        return {"status": "NOT_CLIFFORD", "reason": "Circuit contains non-Clifford gates (e.g., T/RX/RY/RZ/RZZ)"}
    t0 = time.perf_counter()
    # Stabilizer table: x_tab (n, n), z_tab (n, n), r_vec (n,) in {0, 1} representing (-1)^r
    x = np.zeros((n, n), dtype=np.uint8)
    z = np.eye(n, dtype=np.uint8)
    r = np.zeros(n, dtype=np.uint8)

    for gname, targets, _ in gates:
        u = gname.upper()
        if u == "H":
            q = targets[0]
            r ^= (x[:, q] & z[:, q])
            tmp = x[:, q].copy()
            x[:, q] = z[:, q]
            z[:, q] = tmp
        elif u == "S":
            q = targets[0]
            r ^= (x[:, q] & z[:, q])
            z[:, q] ^= x[:, q]
        elif u == "X":
            q = targets[0]
            r ^= z[:, q]
        elif u == "Z":
            q = targets[0]
            r ^= x[:, q]
        elif u == "Y":
            q = targets[0]
            r ^= (x[:, q] ^ z[:, q])
        elif u in ("CX", "CNOT"):
            c, t = targets
            r ^= (x[:, c] & z[:, t] & (x[:, t] ^ z[:, c] ^ 1))
            x[:, t] ^= x[:, c]
            z[:, c] ^= z[:, t]
        elif u == "CZ":
            a, b = targets
            # CZ = H_b CX_{a->b} H_b
            r ^= (x[:, b] & z[:, b])
            x[:, b], z[:, b] = z[:, b].copy(), x[:, b].copy()
            r ^= (x[:, a] & z[:, b] & (x[:, b] ^ z[:, a] ^ 1))
            x[:, b] ^= x[:, a]
            z[:, a] ^= z[:, b]
            r ^= (x[:, b] & z[:, b])
            x[:, b], z[:, b] = z[:, b].copy(), x[:, b].copy()
        elif u == "SWAP":
            a, b = targets
            x[:, [a, b]] = x[:, [b, a]]
            z[:, [a, b]] = z[:, [b, a]]

    def pauli_phase_mult(x1: np.ndarray, z1: np.ndarray, x2: np.ndarray, z2: np.ndarray) -> int:
        """Compute exponent g in i^g for multiplying Pauli (x1,z1) * (x2,z2), mod 4."""
        # Standard Aaronson-Gottesman g(x1,z1,x2,z2)
        g = np.zeros(n, dtype=np.int32)
        for i in range(n):
            a, b, c, d = int(x1[i]), int(z1[i]), int(x2[i]), int(z2[i])
            if a == 0 and b == 0:
                g[i] = 0
            elif a == 1 and b == 1:
                g[i] = d - c
            elif a == 1 and b == 0:
                g[i] = d * (2 * c - 1)
            else:  # a == 0, b == 1
                g[i] = c * (1 - 2 * d)
        return int(np.sum(g)) % 4

    def expect_pauli(paulis: Dict[int, str]) -> float:
        px = np.zeros(n, dtype=np.uint8)
        pz = np.zeros(n, dtype=np.uint8)
        for q, p in paulis.items():
            if p == "X":
                px[q] = 1
            elif p == "Z":
                pz[q] = 1
            elif p == "Y":
                px[q] = 1
                pz[q] = 1
        # 1. Check commutation with all n stabilizer generators: symplectic inner product = 0 mod 2
        comm = (np.sum((x & pz[None, :]) ^ (z & px[None, :]), axis=1)) & 1
        if np.any(comm != 0):
            return 0.0
        # 2. P commutes with all n independent generators => P = +/- prod_{i in S} g_i.
        # Solve binary linear system [x | z]^T * c = [px | pz]^T over GF(2)
        A = np.concatenate([x, z], axis=1).T.astype(np.uint8)  # (2n, n)
        b = np.concatenate([px, pz]).astype(np.uint8)          # (2n,)
        # Gaussian elimination over GF(2)
        aug = np.concatenate([A, b[:, None]], axis=1)
        rows, cols = A.shape
        piv_row = 0
        piv_cols = []
        for col in range(cols):
            # find row >= piv_row with aug[row, col] == 1
            ones = np.where(aug[piv_row:, col] == 1)[0]
            if len(ones) == 0:
                continue
            r_idx = piv_row + int(ones[0])
            if r_idx != piv_row:
                aug[[piv_row, r_idx]] = aug[[r_idx, piv_row]]
            for rr in range(rows):
                if rr != piv_row and aug[rr, col] == 1:
                    aug[rr] ^= aug[piv_row]
            piv_cols.append((piv_row, col))
            piv_row += 1
        c_vec = np.zeros(cols, dtype=np.uint8)
        for rr, cc in piv_cols:
            c_vec[cc] = aug[rr, cols]
        # Multiply selected generators to determine exact sign (+/-1)
        cur_x = np.zeros(n, dtype=np.uint8)
        cur_z = np.zeros(n, dtype=np.uint8)
        phase_mod4 = 0
        for i in range(n):
            if c_vec[i]:
                phase_mod4 = (phase_mod4 + 2 * int(r[i]) + pauli_phase_mult(cur_x, cur_z, x[i], z[i])) % 4
                cur_x ^= x[i]
                cur_z ^= z[i]
        return 1.0 if phase_mod4 == 0 else -1.0

    val = 0.0
    for coeff, paulis in observable:
        val += coeff * expect_pauli(paulis)

    return {
        "status": "OK_CLIFFORD_TABLEAU",
        "value": val,
        "total_wall_ms": (time.perf_counter() - t0) * 1000.0,
    }
