"""PROJECT Ω-Q / P00-05-R1: Exact Low-Rank Boundary Decomposition (OBD-R1).

Closes:
- Blocker 2: Exact cumulative linear SVD truncation bound (sum_t delta_t, NOT sqrt(sum delta_t^2)).
- Blocker 3: Complete complexity accounting (plan, convert, local, branch, QR/SVD compress, recover).
- Blocker 6: True runtime hard budget enforcement (wall-clock, dynamic branch rank, pre-allocation
  working set, live /proc/self/status VmRSS) + dual memory reporting separating tracemalloc Python
  heap from OS process VmRSS / VmHWM / ru_maxrss.
"""

from __future__ import annotations

import math
import resource
import time
import tracemalloc
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

Gate = Tuple[str, Tuple[int, ...], Tuple[float, ...]]
PauliTerm = Tuple[float, Dict[int, str]]


class BudgetExceededError(RuntimeError):
    """Raised immediately when a hard runtime budget limit is exceeded."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def read_proc_memory_bytes() -> Dict[str, int]:
    """Read real OS-level Linux process memory metrics (VmRSS, VmHWM) + ru_maxrss."""
    rss = 0
    hwm = 0
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    rss = int(line.split()[1]) * 1024
                elif line.startswith("VmHWM:"):
                    hwm = int(line.split()[1]) * 1024
    except OSError:
        pass
    ru_maxrss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    return {
        "vm_rss_bytes": rss,
        "vm_hwm_bytes": hwm,
        "ru_maxrss_bytes": ru_maxrss,
    }


@dataclass
class RuntimeBudget:
    """Hard runtime resource limits enforced dynamically during execution."""

    max_wall_time_ms: float = 5000.0
    max_branch_rank: int = 32
    max_working_set_bytes: int = 64 * 1024 * 1024
    max_rss_delta_bytes: int = 128 * 1024 * 1024


class RuntimeBudgetGuard:
    """Active runtime guard checked before allocations, cuts, and inside gate loops."""

    def __init__(self, budget: RuntimeBudget):
        self.budget = budget
        self.t0 = time.perf_counter()
        self.rss_start = read_proc_memory_bytes()["vm_rss_bytes"]
        self.peak_working_set_bytes = 0
        self.peak_rss_delta_bytes = 0
        self.checks_performed = 0

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000.0

    def check_time(self, stage: str) -> None:
        self.checks_performed += 1
        dt = self.elapsed_ms()
        if dt > self.budget.max_wall_time_ms:
            raise BudgetExceededError(
                "RUNTIME_TIME_LIMIT",
                f"stage={stage}, elapsed={dt:.2f}ms > limit={self.budget.max_wall_time_ms:.2f}ms",
            )

    def check_branch_rank(self, rank: int, stage: str) -> None:
        self.checks_performed += 1
        if rank > self.budget.max_branch_rank:
            raise BudgetExceededError(
                "RUNTIME_BRANCH_LIMIT",
                f"stage={stage}, rank={rank} > limit={self.budget.max_branch_rank}",
            )

    def check_working_set(self, req_bytes: int, stage: str) -> None:
        self.checks_performed += 1
        self.peak_working_set_bytes = max(self.peak_working_set_bytes, int(req_bytes))
        if req_bytes > self.budget.max_working_set_bytes:
            raise BudgetExceededError(
                "RUNTIME_WORKING_SET_LIMIT",
                f"stage={stage}, req_bytes={req_bytes} > limit={self.budget.max_working_set_bytes}",
            )

    def check_live_rss(self, stage: str) -> None:
        self.checks_performed += 1
        rss_now = read_proc_memory_bytes()["vm_rss_bytes"]
        delta = max(0, rss_now - self.rss_start)
        self.peak_rss_delta_bytes = max(self.peak_rss_delta_bytes, delta)
        if delta > self.budget.max_rss_delta_bytes:
            raise BudgetExceededError(
                "RUNTIME_RSS_DELTA_LIMIT",
                f"stage={stage}, rss_delta={delta} > limit={self.budget.max_rss_delta_bytes}",
            )

    def check_all(self, stage: str, rank: Optional[int] = None, req_bytes: Optional[int] = None) -> None:
        self.check_time(stage)
        if rank is not None:
            self.check_branch_rank(rank, stage)
        if req_bytes is not None:
            self.check_working_set(req_bytes, stage)
        self.check_live_rss(stage)


def _single_qubit_matrix(name: str, params: Tuple[float, ...]) -> np.ndarray:
    u = name.upper()
    if u == "H":
        s = 1.0 / math.sqrt(2.0)
        return np.array([[s, s], [s, -s]], dtype=np.complex128)
    if u == "X":
        return np.array([[0.0, 1.0], [1.0, 0.0]], dtype=np.complex128)
    if u == "Y":
        return np.array([[0.0, -1j], [1j, 0.0]], dtype=np.complex128)
    if u == "Z":
        return np.array([[1.0, 0.0], [0.0, -1.0]], dtype=np.complex128)
    if u == "S":
        return np.array([[1.0, 0.0], [0.0, 1j]], dtype=np.complex128)
    if u == "T":
        return np.array([[1.0, 0.0], [0.0, complex(math.cos(math.pi / 4), math.sin(math.pi / 4))]], dtype=np.complex128)
    if u == "RX":
        th = params[0]
        c, s = math.cos(th / 2.0), math.sin(th / 2.0)
        return np.array([[c, -1j * s], [-1j * s, c]], dtype=np.complex128)
    if u == "RY":
        th = params[0]
        c, s = math.cos(th / 2.0), math.sin(th / 2.0)
        return np.array([[c, -s], [s, c]], dtype=np.complex128)
    if u == "RZ":
        th = params[0]
        return np.array([
            [complex(math.cos(th / 2.0), -math.sin(th / 2.0)), 0.0],
            [0.0, complex(math.cos(th / 2.0), math.sin(th / 2.0))],
        ], dtype=np.complex128)
    raise ValueError(f"Unsupported 1q gate: {name}")


def _gate_op_schmidt_rank(name: str) -> int:
    u = name.upper()
    if u in ("CX", "CNOT", "CZ", "RZZ"):
        return 2
    if u == "SWAP":
        return 4
    return 1


def _apply_1q_batch(states: np.ndarray, mat: np.ndarray, q: int, n_sub: int) -> np.ndarray:
    """Apply 2x2 matrix to qubit q across batch of r statevectors of shape (r, 2^n_sub)."""
    r = states.shape[0]
    shape = (r, 1 << q, 2, 1 << (n_sub - q - 1))
    s = states.reshape(shape)
    out = np.einsum("ac,rbcd->rbad", mat, s, optimize=True)
    return out.reshape(r, 1 << n_sub)


def _apply_2q_local_batch(states: np.ndarray, name: str, q0: int, q1: int, params: Tuple[float, ...], n_sub: int) -> np.ndarray:
    """Apply 2-qubit gate on qubits (q0, q1) within a subsystem across batch of r states."""
    u = name.upper()
    r = states.shape[0]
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
        raise ValueError(f"Unsupported 2q gate: {name}")

    # Reshape to (r, 2, 2, ..., 2)
    tens = states.reshape((r,) + (2,) * n_sub)
    # Move axes (q0+1, q1+1) to front after batch
    perm = [0, q0 + 1, q1 + 1] + [i + 1 for i in range(n_sub) if i != q0 and i != q1]
    inv_perm = np.argsort(perm)
    t_perm = np.transpose(tens, perm).reshape(r, 4, -1)
    t_out = np.einsum("ab,rbc->rac", u4, t_perm, optimize=True)
    t_out = t_out.reshape((r, 2, 2) + (2,) * (n_sub - 2))
    return np.transpose(t_out, inv_perm).reshape(r, 1 << n_sub)


def _apply_named_op_batch(states: np.ndarray, op_name: str, q: int, n_sub: int) -> np.ndarray:
    if op_name == "I":
        return states.copy()
    if op_name == "P0":
        mat = np.array([[1.0, 0.0], [0.0, 0.0]], dtype=np.complex128)
    elif op_name == "P1":
        mat = np.array([[0.0, 0.0], [0.0, 1.0]], dtype=np.complex128)
    else:
        mat = _single_qubit_matrix(op_name, ())
    return _apply_1q_batch(states, mat, q, n_sub)


def _cross_gate_terms(name: str, params: Tuple[float, ...]) -> List[Tuple[complex, str, str]]:
    u = name.upper()
    if u in ("CX", "CNOT"):
        return [(1.0 + 0j, "P0", "I"), (1.0 + 0j, "P1", "X")]
    if u == "CZ":
        return [(1.0 + 0j, "P0", "I"), (1.0 + 0j, "P1", "Z")]
    if u == "RZZ":
        th = params[0]
        return [
            (complex(math.cos(th / 2.0), 0.0), "I", "I"),
            (complex(0.0, -math.sin(th / 2.0)), "Z", "Z"),
        ]
    if u == "SWAP":
        return [
            (0.5 + 0j, "I", "I"),
            (0.5 + 0j, "X", "X"),
            (0.5 + 0j, "Y", "Y"),
            (0.5 + 0j, "Z", "Z"),
        ]
    raise ValueError(f"Unsupported cross gate: {name}")


def find_min_cut_bipartition(n_qubits: int, gates: List[Gate]) -> Tuple[List[int], List[int], int, List[int]]:
    """Multi-start spectral + Kernighan-Lin balanced min-cut bipartition."""
    n_a = n_qubits // 2
    adj = np.zeros((n_qubits, n_qubits), dtype=np.float64)
    two_q_edges: List[Tuple[int, int, float, int]] = []
    for idx, (gname, targets, _) in enumerate(gates):
        if len(targets) == 2:
            u, v = targets
            w = float(math.log2(max(2, _gate_op_schmidt_rank(gname))))
            adj[u, v] += w
            adj[v, u] += w
            two_q_edges.append((u, v, w, idx))

    def cut_weight(part_a_set: set[int]) -> float:
        return sum(w for u, v, w, _ in two_q_edges if (u in part_a_set) != (v in part_a_set))

    starts = [
        set(range(n_a)),
        set(range(0, n_qubits, 2)[:n_a]),
    ]
    # Spectral Fiedler vector start
    deg = np.sum(adj, axis=1)
    lap = np.diag(deg) - adj
    if np.any(deg > 0):
        evals, evecs = np.linalg.eigh(lap)
        fiedler = evecs[:, 1] if n_qubits > 1 else np.zeros(n_qubits)
        order = np.argsort(fiedler)
        starts.append(set(int(x) for x in order[:n_a]))

    best_a = starts[0]
    best_w = cut_weight(best_a)
    for init_a in starts:
        cur_a = set(init_a)
        cur_w = cut_weight(cur_a)
        for _ in range(15):
            improved = False
            cur_b = [q for q in range(n_qubits) if q not in cur_a]
            best_swap = None
            best_gain = 1e-12
            for qa in list(cur_a):
                for qb in cur_b:
                    cur_a.remove(qa)
                    cur_a.add(qb)
                    nw = cut_weight(cur_a)
                    gain = cur_w - nw
                    if gain > best_gain:
                        best_gain = gain
                        best_swap = (qa, qb, nw)
                    cur_a.remove(qb)
                    cur_a.add(qa)
            if best_swap is not None:
                qa, qb, nw = best_swap
                cur_a.remove(qa)
                cur_a.add(qb)
                cur_w = nw
                improved = True
            if not improved:
                break
        if cur_w < best_w:
            best_w = cur_w
            best_a = cur_a

    part_a = sorted(best_a)
    part_b = [q for q in range(n_qubits) if q not in best_a]
    cross_indices = [idx for u, v, _, idx in two_q_edges if (u in best_a) != (v in best_a)]
    return part_a, part_b, len(cross_indices), cross_indices


def _compress_boundary(
    states_a: np.ndarray,
    states_b: np.ndarray,
    weights: np.ndarray,
    guard: RuntimeBudgetGuard,
    tol: float = 1e-13,
    rank_cap: Optional[int] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float, float]:
    """Exact (or capped) QR+SVD rank compression with pre-allocation budget guard.

    Returns (new_states_a, new_states_b, new_weights, delta_l2_step, qr_svd_flops).
    Note: delta_l2_step = sqrt(sum_{i > k} s_i^2) is the EXACT L2 norm of the discarded tail!
    """
    r = states_a.shape[0]
    dim_a = states_a.shape[1]
    dim_b = states_b.shape[1]
    if r <= 1:
        return states_a, states_b, weights, 0.0, 0.0

    # Pre-allocation working set check for Q_A, Q_B, R_A, R_B, core, U, Vh
    qr_ws_bytes = (2 * (dim_a + dim_b) * r + 5 * r * r) * 16
    guard.check_all("compress_qr_svd", rank=r, req_bytes=qr_ws_bytes)

    q_a, r_a = np.linalg.qr(states_a.T, mode="reduced")
    q_b, r_b = np.linalg.qr(states_b.T, mode="reduced")
    core = (r_a * weights[None, :]) @ r_b.T
    u, s, vh = np.linalg.svd(core, full_matrices=False)
    keep = int(np.sum(s > tol))
    if rank_cap is not None:
        keep = min(keep, rank_cap)
    keep = max(1, keep)
    delta_l2_step = float(np.linalg.norm(s[keep:])) if keep < len(s) else 0.0
    new_a = (q_a @ u[:, :keep]).T
    new_b = (q_b @ vh[:keep, :].T).T
    new_w = s[:keep].astype(np.complex128)

    # Analytical flop count for reduced QR (2*dim*r^2) + core matmul (2*r^3) + SVD (~14*r^3) + rotate (2*dim*r*k)
    flops = float(2.0 * (dim_a + dim_b) * (r**2) + 16.0 * (r**3) + 2.0 * (dim_a + dim_b) * r * keep)
    return new_a, new_b, new_w, delta_l2_step, flops


def _pauli_gram_matrix(states: np.ndarray, n_sub: int, ops: Dict[int, str]) -> np.ndarray:
    """Compute Gram matrix G_ij = <states[i] | prod_{q in ops} P_q | states[j]>."""
    mod = states.copy()
    for q, p in ops.items():
        if p != "I":
            mod = _apply_named_op_batch(mod, p, q, n_sub)
    return states.conj() @ mod.T


def estimate_full_obd_flops(
    n_qubits: int,
    n_a: int,
    n_b: int,
    n_gates: int,
    m_cut: int,
    est_rank: int,
    n_obs_terms: int,
    dense_init: bool,
) -> Dict[str, float]:
    """Complete Blocker-3 complexity model including plan, convert, local, QR/SVD, and recover."""
    dim_a = 1 << n_a
    dim_b = 1 << n_b
    flops_plan = float(n_qubits**3 + 15 * (n_qubits**2) + n_gates)
    flops_convert = float((1 << max(n_a, n_b)) * ((1 << min(n_a, n_b)) ** 2)) if dense_init else 0.0
    flops_local = float(max(0, n_gates - m_cut) * est_rank * (dim_a + dim_b) * 4)
    r_pre = min(2 * est_rank, dim_a, dim_b)
    flops_compress = float(m_cut * (2.0 * (dim_a + dim_b) * (r_pre**2) + 16.0 * (r_pre**3)))
    flops_recover = float(n_obs_terms * (est_rank**2) * (dim_a + dim_b) * 2)
    total = flops_plan + flops_convert + flops_local + flops_compress + flops_recover
    return {
        "plan": flops_plan,
        "convert": flops_convert,
        "local_and_branch": flops_local,
        "compress_qr_svd": flops_compress,
        "recover": flops_recover,
        "total_obd": total,
        "total_dense_est": float((n_gates + n_obs_terms) * (1 << n_qubits) * 4),
    }


def obd_evaluate_r1(
    n: int,
    gates: List[Gate],
    observable: List[PauliTerm],
    init_state: Optional[np.ndarray] = None,
    budget: Optional[RuntimeBudget] = None,
    cost_ratio_threshold: float = 0.70,
    force_obd: bool = False,
    compress_every_cut: bool = True,
    rank_cap: Optional[int] = None,
    renormalize_output: bool = False,
) -> Dict[str, object]:
    """Execute OBD-R1 with full complexity breakdown, exact cumulative error bound, and hard runtime guards."""
    budget = budget or RuntimeBudget()
    guard = RuntimeBudgetGuard(budget)
    mem_before = read_proc_memory_bytes()
    tracemalloc.start()

    plan_ms = 0.0
    convert_ms = 0.0
    local_ms = 0.0
    branch_ms = 0.0
    compress_ms = 0.0
    recover_ms = 0.0
    actual_qr_svd_flops = 0.0

    try:
        # Step 1 & 2: Min-cut planning
        t_plan0 = time.perf_counter()
        guard.check_all("plan_start")
        part_a, part_b, m_cut, cross_indices = find_min_cut_bipartition(n, gates)
        n_a, n_b = len(part_a), len(part_b)
        map_a = {q: i for i, q in enumerate(part_a)}
        map_b = {q: i for i, q in enumerate(part_b)}
        cross_set = set(cross_indices)

        op_rank_prod = 1
        qpu_gamma = 1.0
        for idx in cross_indices:
            gn = gates[idx][0].upper()
            op_rank_prod *= _gate_op_schmidt_rank(gn)
            qpu_gamma *= 3.0 if gn in ("CX", "CNOT", "CZ", "RZZ") else 9.0

        est_chi0 = 1 if init_state is None else min(1 << min(n_a, n_b), 8)
        est_rank = min(est_chi0 * op_rank_prod, 1 << min(n_a, n_b))
        est_flops = estimate_full_obd_flops(
            n, n_a, n_b, len(gates), m_cut, est_rank, len(observable), dense_init=(init_state is not None)
        )
        plan_ms = (time.perf_counter() - t_plan0) * 1000.0
        guard.check_all("plan_end")

        # Static pre-gate (unless force_obd=True; note runtime guards STILL stay active even when force_obd=True!)
        if not force_obd:
            if op_rank_prod > budget.max_branch_rank and rank_cap is None:
                return _finalize_result(
                    status="REFUSED_STATIC_BRANCH_BUDGET",
                    reason=f"op_rank_prod={op_rank_prod} > max_branch_rank={budget.max_branch_rank}",
                    guard=guard, mem_before=mem_before,
                    plan_ms=plan_ms, m_cut=m_cut, op_rank_prod=op_rank_prod,
                    qpu_gamma_sq=qpu_gamma**2, est_flops=est_flops,
                )
            if est_flops["total_obd"] > cost_ratio_threshold * est_flops["total_dense_est"] and n <= 16:
                return _finalize_result(
                    status="REFUSED_FULL_COST_GATE",
                    reason=f"full_obd_flops={est_flops['total_obd']:.1f} > {cost_ratio_threshold}*dense={est_flops['total_dense_est']:.1f}",
                    guard=guard, mem_before=mem_before,
                    plan_ms=plan_ms, m_cut=m_cut, op_rank_prod=op_rank_prod,
                    qpu_gamma_sq=qpu_gamma**2, est_flops=est_flops,
                )

        # Step 3: Initial state conversion
        t_conv0 = time.perf_counter()
        dim_a, dim_b = 1 << n_a, 1 << n_b
        if init_state is None:
            guard.check_all("init_zero", rank=1, req_bytes=(dim_a + dim_b) * 16)
            states_a = np.zeros((1, dim_a), dtype=np.complex128)
            states_b = np.zeros((1, dim_b), dtype=np.complex128)
            states_a[0, 0] = 1.0
            states_b[0, 0] = 1.0
            weights = np.array([1.0 + 0j], dtype=np.complex128)
            chi_init = 1
        else:
            guard.check_all("init_svd", req_bytes=(1 << n) * 16 * 3)
            perm = part_a + part_b
            mat = np.transpose(init_state.reshape((2,) * n), perm).reshape(dim_a, dim_b)
            u, s, vh = np.linalg.svd(mat, full_matrices=False)
            keep = max(1, int(np.sum(s > 1e-13)))
            if rank_cap is not None:
                keep = min(keep, rank_cap)
            guard.check_all("init_svd_post", rank=keep, req_bytes=keep * (dim_a + dim_b) * 16)
            states_a = u[:, :keep].T.copy()
            states_b = vh[:keep, :].copy()
            weights = s[:keep].astype(np.complex128)
            chi_init = keep
        convert_ms = (time.perf_counter() - t_conv0) * 1000.0

        # Step 4: Execution with dynamic runtime hard guards & exact linear cumulative truncation tracking
        chi_peak = chi_init
        trunc_l2_cum = 0.0
        trunc_sq_sum = 0.0

        for gi, (gname, targets, params) in enumerate(gates):
            guard.check_time(f"gate_{gi}")
            if gi not in cross_set:
                t_loc0 = time.perf_counter()
                if len(targets) == 1:
                    q = targets[0]
                    mat = _single_qubit_matrix(gname, params)
                    if q in map_a:
                        states_a = _apply_1q_batch(states_a, mat, map_a[q], n_a)
                    else:
                        states_b = _apply_1q_batch(states_b, mat, map_b[q], n_b)
                else:
                    q0, q1 = targets
                    if q0 in map_a:
                        states_a = _apply_2q_local_batch(states_a, gname, map_a[q0], map_a[q1], params, n_a)
                    else:
                        states_b = _apply_2q_local_batch(states_b, gname, map_b[q0], map_b[q1], params, n_b)
                local_ms += (time.perf_counter() - t_loc0) * 1000.0
            else:
                t_br0 = time.perf_counter()
                terms = _cross_gate_terms(gname, params)
                q0, q1 = targets
                if q0 in map_a:
                    qa, qb = map_a[q0], map_b[q1]
                    swap_roles = False
                else:
                    qa, qb = map_a[q1], map_b[q0]
                    swap_roles = True

                r_cur = len(weights)
                r_next = r_cur * len(terms)
                # HARD RUNTIME CHECK BEFORE BRANCH ALLOCATION!
                guard.check_all(
                    f"cross_cut_{gi}",
                    rank=r_next if not compress_every_cut else min(r_next, budget.max_branch_rank * 4),
                    req_bytes=(r_cur + r_next) * (dim_a + dim_b) * 16,
                )
                if not compress_every_cut:
                    guard.check_branch_rank(r_next, f"cross_cut_{gi}_uncompressed")

                new_a_list, new_b_list, new_w_list = [], [], []
                for coeff, op0, op1 in terms:
                    op_a, op_b = (op1, op0) if swap_roles else (op0, op1)
                    sa = _apply_named_op_batch(states_a, op_a, qa, n_a)
                    sb = _apply_named_op_batch(states_b, op_b, qb, n_b)
                    na_norms = np.linalg.norm(sa, axis=1)
                    nb_norms = np.linalg.norm(sb, axis=1)
                    eff_w = weights * coeff * na_norms * nb_norms
                    mask = np.abs(eff_w) > 1e-15
                    if np.any(mask):
                        new_a_list.append(sa[mask] / na_norms[mask, None])
                        new_b_list.append(sb[mask] / nb_norms[mask, None])
                        new_w_list.append(eff_w[mask])

                if not new_w_list:
                    states_a = np.zeros((1, dim_a), dtype=np.complex128)
                    states_b = np.zeros((1, dim_b), dtype=np.complex128)
                    weights = np.zeros(1, dtype=np.complex128)
                else:
                    states_a = np.vstack(new_a_list)
                    states_b = np.vstack(new_b_list)
                    weights = np.concatenate(new_w_list)
                branch_ms += (time.perf_counter() - t_br0) * 1000.0

                if compress_every_cut and len(weights) > 1:
                    t_cmp0 = time.perf_counter()
                    states_a, states_b, weights, delta_step, c_flops = _compress_boundary(
                        states_a, states_b, weights, guard=guard, tol=1e-13, rank_cap=rank_cap
                    )
                    trunc_l2_cum += delta_step
                    trunc_sq_sum += delta_step * delta_step
                    actual_qr_svd_flops += c_flops
                    compress_ms += (time.perf_counter() - t_cmp0) * 1000.0

                # Hard check post-compression rank
                guard.check_branch_rank(len(weights), f"post_compress_{gi}")
                chi_peak = max(chi_peak, len(weights))

        # Step 5: Exact Cross-Boundary Observable Recovery
        t_rec0 = time.perf_counter()
        guard.check_all("recover_start", rank=len(weights), req_bytes=len(weights) * (dim_a + dim_b) * 16)
        state_norm_sq = float(np.sum(np.abs(weights) ** 2))
        eff_weights = weights
        if renormalize_output and state_norm_sq > 1e-15:
            eff_weights = weights / math.sqrt(state_norm_sq)

        w_outer = np.outer(eff_weights.conj(), eff_weights)
        val = 0.0
        obs_l1_norm = 0.0
        for coeff, paulis in observable:
            obs_l1_norm += abs(coeff)
            ops_a = {map_a[q]: p for q, p in paulis.items() if q in map_a}
            ops_b = {map_b[q]: p for q, p in paulis.items() if q in map_b}
            g_a = _pauli_gram_matrix(states_a, n_a, ops_a)
            g_b = _pauli_gram_matrix(states_b, n_b, ops_b)
            val += coeff * float(np.sum(w_outer * g_a * g_b).real)
        recover_ms = (time.perf_counter() - t_rec0) * 1000.0

        # Proven Blocker-2 cumulative error bounds:
        # Unnormalized: ||O||_inf * (1 + sqrt(1 - sum delta^2)) * sum delta_t
        # Renormalized: 4 * ||O||_inf * sum delta_t (valid for sum delta_t < 1)
        norm_after = math.sqrt(max(0.0, state_norm_sq))
        obs_bound_unnorm = obs_l1_norm * (1.0 + norm_after) * trunc_l2_cum
        obs_bound_renorm = 4.0 * obs_l1_norm * trunc_l2_cum

        return _finalize_result(
            status="OK_OBD_R1",
            reason="exact_or_bounded_obd_completed",
            guard=guard,
            mem_before=mem_before,
            value=val,
            plan_ms=plan_ms,
            convert_ms=convert_ms,
            local_ms=local_ms,
            branch_ms=branch_ms,
            compress_ms=compress_ms,
            recover_ms=recover_ms,
            m_cut=m_cut,
            op_rank_prod=op_rank_prod,
            qpu_gamma_sq=qpu_gamma**2,
            chi_init=chi_init,
            chi_peak=chi_peak,
            chi_final=len(weights),
            trunc_l2_cum=trunc_l2_cum,
            trunc_quad_reference=math.sqrt(trunc_sq_sum),
            obs_err_bound=obs_bound_renorm if renormalize_output else obs_bound_unnorm,
            actual_qr_svd_flops=actual_qr_svd_flops,
            est_flops=est_flops,
        )
    except BudgetExceededError as exc:
        return _finalize_result(
            status=exc.code,
            reason=exc.detail,
            guard=guard,
            mem_before=mem_before,
            plan_ms=plan_ms,
            convert_ms=convert_ms,
            local_ms=local_ms,
            branch_ms=branch_ms,
            compress_ms=compress_ms,
            recover_ms=recover_ms,
        )


def _finalize_result(
    status: str,
    reason: str,
    guard: RuntimeBudgetGuard,
    mem_before: Dict[str, int],
    **extra: object,
) -> Dict[str, object]:
    _, py_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    mem_after = read_proc_memory_bytes()
    out: Dict[str, object] = {
        "status": status,
        "reason": reason,
        "total_wall_ms": guard.elapsed_ms(),
        "budget_checks_performed": guard.checks_performed,
        "memory_metrics": {
            "python_heap_peak_bytes_tracemalloc": int(py_peak),
            "array_working_set_peak_bytes": int(guard.peak_working_set_bytes),
            "process_rss_before_bytes": int(mem_before["vm_rss_bytes"]),
            "process_rss_after_bytes": int(mem_after["vm_rss_bytes"]),
            "process_rss_delta_bytes": int(max(0, mem_after["vm_rss_bytes"] - mem_before["vm_rss_bytes"])),
            "process_vm_hwm_bytes": int(mem_after["vm_hwm_bytes"]),
            "process_ru_maxrss_bytes": int(mem_after["ru_maxrss_bytes"]),
        },
    }
    out.update(extra)
    return out
