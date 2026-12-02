"""Independent exact quantum oracle and Schmidt rank utilities for Ω-Q P00-05.

Supports arbitrary initial states (product or entangled), universal gate set
{H, CX, CZ, SWAP, RX, RY, RZ, RZZ}, and both single Pauli strings and general
multi-term Pauli Hamiltonians.
"""

from __future__ import annotations
import math
from typing import Dict, List, Sequence, Tuple
import numpy as np

Gate = Tuple[str, Tuple[int, ...], float]
PauliTerm = Tuple[float, str]

PAULI: Dict[str, np.ndarray] = {
    "I": np.array([[1, 0], [0, 1]], dtype=np.complex128),
    "X": np.array([[0, 1], [1, 0]], dtype=np.complex128),
    "Y": np.array([[0, -1j], [1j, 0]], dtype=np.complex128),
    "Z": np.array([[1, 0], [0, -1]], dtype=np.complex128),
}


def gate_matrix(gate: Gate) -> np.ndarray:
    """Return the exact unitary matrix (MSB-first within gate's qubit tuple)."""
    kind, qs, angle = gate
    if kind == "H":
        return np.array([[1, 1], [1, -1]], dtype=np.complex128) / math.sqrt(2.0)
    if kind == "CX":
        return np.array(
            [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1], [0, 0, 1, 0]],
            dtype=np.complex128,
        )
    if kind == "CZ":
        return np.diag([1.0, 1.0, 1.0, -1.0]).astype(np.complex128)
    if kind == "SWAP":
        return np.array(
            [[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]],
            dtype=np.complex128,
        )
    if kind in ("RX", "RY", "RZ"):
        c = math.cos(angle / 2.0)
        s = math.sin(angle / 2.0)
        return c * PAULI["I"] - 1j * s * PAULI[kind[1]]
    if kind == "RZZ":
        c = math.cos(angle / 2.0)
        s = math.sin(angle / 2.0)
        return c * np.eye(4, dtype=np.complex128) - 1j * s * np.kron(PAULI["Z"], PAULI["Z"])
    raise ValueError(f"Unsupported gate: {kind}")


def apply_gate_tensor(state_tensor: np.ndarray, n: int, qs: Sequence[int], u: np.ndarray) -> np.ndarray:
    """Apply gate u on qubits qs (qubit 0 = LSB, tensor axis n-1-q)."""
    axes = [n - 1 - q for q in qs]
    perm = axes + [i for i in range(n) if i not in axes]
    inv_perm = np.argsort(perm)
    reshaped = state_tensor.transpose(perm).reshape(1 << len(axes), -1)
    out = (u @ reshaped).reshape((2,) * n).transpose(inv_perm)
    return out


def oracle_expectation(
    n: int,
    gates: Sequence[Gate],
    observable: str | Sequence[PauliTerm],
    init_state: np.ndarray | None = None,
) -> float:
    """Independent tensor-axis oracle for <psi_0| U^dag O U |psi_0>."""
    if init_state is None:
        st = np.zeros((2,) * n, dtype=np.complex128)
        st[(0,) * n] = 1.0
    else:
        st = np.asarray(init_state, dtype=np.complex128).reshape((2,) * n).copy()

    for g in gates:
        u = gate_matrix(g)
        st = apply_gate_tensor(st, n, g[1], u)

    terms: List[PauliTerm] = [(1.0, observable)] if isinstance(observable, str) else list(observable)
    total = 0.0
    st_flat = st.ravel()
    for coeff, pstr in terms:
        v = st
        for q, p in enumerate(pstr):
            if p != "I":
                v = apply_gate_tensor(v, n, (q,), PAULI[p])
        total += coeff * float(np.vdot(st_flat, v.ravel()).real)
    return float(total)


def state_schmidt_decomposition(
    state: np.ndarray,
    n: int,
    qubits_a: Sequence[int],
    tol: float = 1e-12,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute exact Schmidt decomposition across bipartition (A, B).

    Qubit 0 is LSB in flattened 2^n statevector.
    Returns (singular_values, U_A [2^|A| x chi], V_B [2^|B| x chi]) such that
    |psi> = sum_k s[k] |U_A[:, k]>_A |V_B[:, k]>_B, where within A and B qubits
    are ordered in ascending qubit index (local index 0 = smallest qubit in set, LSB).
    """
    qubits_a = sorted(qubits_a)
    qubits_b = [q for q in range(n) if q not in set(qubits_a)]
    st = np.asarray(state, dtype=np.complex128).reshape((2,) * n)
    # In tensor with axis (n-1-q) for qubit q, ascending local LSB means highest qubit is axis 0.
    axes_a = [n - 1 - q for q in reversed(qubits_a)]
    axes_b = [n - 1 - q for q in reversed(qubits_b)]
    mat = st.transpose(axes_a + axes_b).reshape(1 << len(qubits_a), 1 << len(qubits_b))
    u, s, vh = np.linalg.svd(mat, full_matrices=False)
    keep = s > tol
    return s[keep], u[:, keep], vh[keep, :].T


def operator_schmidt_decomposition(u: np.ndarray, tol: float = 1e-12) -> Tuple[np.ndarray, List[np.ndarray], List[np.ndarray]]:
    """Compute Operator Schmidt decomposition of a 4x4 two-qubit operator U.

    Returns (s, A_list, B_list) with U = sum_k s[k] kron(A_k, B_k).
    """
    # U has shape (4, 4) -> (2, 2, 2, 2) indexed (iA, iB, jA, jB)
    t = u.reshape(2, 2, 2, 2).transpose(0, 2, 1, 3).reshape(4, 4)
    left, s, vh = np.linalg.svd(t, full_matrices=False)
    keep = s > tol
    s_k = s[keep]
    a_ops = [left[:, i].reshape(2, 2) for i in range(len(s_k))]
    b_ops = [vh[i, :].reshape(2, 2) for i in range(len(s_k))]
    return s_k, a_ops, b_ops
