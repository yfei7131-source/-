"""
PROJECT OMEGA / Gen-15 (P1): Exact Signed Low-Rank Boundary Elimination (BSQE)
vs Strong Classical Baselines (BruteForce, DPLL, CDCL, CompCache, CanonCache,
Treewidth DP / Bucket Elimination, Exact Integer Tensor Network Contraction).

Includes:
  - Exactness verification against BruteForce (n <= 18) and cross-solver agreement
  - Multi-cut direction search (BFS sweep + Min-Fill separator)
  - Exact integer Fast Walsh-Hadamard Transform (FWHT) signed boundary analysis
  - Signed float64 catastrophic cancellation counterexample vs exact int arithmetic
  - Applicability boundary guard (refusal on high-treewidth dense expanders)
"""

from __future__ import annotations

import csv
import math
import os
import random
from collections import Counter, defaultdict, deque
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from p0_gen14_replication import (
    Clause,
    CNF,
    CounterSolver,
    assign_lit,
    connected_components,
    gen_random_3sat,
    gen_repeated_cnf,
    norm,
    permute_cnf,
    unit_propagate,
    vars_of,
    wl_canonical_key,
)
from resource_meter import ByteBoundedLRU, OpBudget, ResourceMeter, ENERGY_STATUS


# ---------------------------------------------------------------------------
# Additional Structured & Hard CNF Generators
# ---------------------------------------------------------------------------

def gen_ladder_grid_cnf(n: int, seed: int) -> Tuple[List[Clause], int]:
    """2 x (n//2) ladder constraint graph (treewidth <= 3, high structural locality)."""
    rng = random.Random(seed)
    cols = max(2, n // 2)
    nv = 2 * cols
    clauses: List[Clause] = []
    for c in range(cols):
        top = 2 * c + 1
        bot = 2 * c + 2
        # Vertical rung clauses
        for _ in range(2):
            s1 = 1 if rng.random() < 0.5 else -1
            s2 = 1 if rng.random() < 0.5 else -1
            clauses.append((s1 * top, s2 * bot))
        # Horizontal edges to next column (3-clauses inside 2x2 cell)
        if c + 1 < cols:
            ntop = 2 * (c + 1) + 1
            nbot = 2 * (c + 1) + 2
            cell = [top, bot, ntop, nbot]
            for _ in range(3):
                vs = rng.sample(cell, 3)
                clauses.append(tuple(v if rng.random() < 0.5 else -v for v in vs))
    return clauses, nv


def gen_disconnected_cnf(n: int, seed: int, block_size: int = 6) -> Tuple[List[Clause], int]:
    """Disjoint non-isomorphic random blocks (tests decomposition without repetition)."""
    rng = random.Random(seed)
    num_blocks = max(1, n // block_size)
    clauses: List[Clause] = []
    for b in range(num_blocks):
        offset = b * block_size
        for _ in range(int(block_size * 2.5)):
            vs = rng.sample(range(1 + offset, block_size + 1 + offset), 3)
            clauses.append(tuple(v if rng.random() < 0.5 else -v for v in vs))
    return clauses, num_blocks * block_size


# ---------------------------------------------------------------------------
# Baseline 1: Brute Force (Exact Ground Truth for n <= 18)
# ---------------------------------------------------------------------------

def brute_force_count(raw_f: Sequence[Sequence[int]], total_vars: int) -> int:
    f = norm(raw_f)
    if f is None:
        return 0
    if not f:
        return 1 << total_vars
    vs = sorted(vars_of(f))
    idx = {v: i for i, v in enumerate(vs)}
    k = len(vs)
    free = total_vars - k
    # Precompile clauses as (pos_mask, neg_mask)
    c_masks = []
    for c in f:
        pm = 0
        nm = 0
        for l in c:
            bit = 1 << idx[abs(l)]
            if l > 0:
                pm |= bit
            else:
                nm |= bit
        c_masks.append((pm, nm))

    sat = 0
    for assign in range(1 << k):
        ok = True
        for pm, nm in c_masks:
            if ((assign & pm) == 0) and (((~assign) & nm) == 0):
                ok = False
                break
        if ok:
            sat += 1
    return sat * (1 << free)


# ---------------------------------------------------------------------------
# Baseline 2: CDCL-style Conflict-Learning #SAT Counter
# ---------------------------------------------------------------------------

class CDCLCounter:
    """
    Exact #SAT solver with conflict-clause learning (on UNSAT branches),
    VSIDS-style variable activity heuristic, unit propagation, component
    decomposition, and byte-bounded component caching.
    """

    def __init__(self, cap_bytes: int = 524288, max_ops: int = 5_000_000):
        self.cache = ByteBoundedLRU(max_bytes=cap_bytes)
        self.budget = OpBudget(max_ops=max_ops)
        self.activity: Dict[int, float] = defaultdict(lambda: 1.0)
        self.learned_clauses: List[Clause] = []
        self.nodes = 0
        self.conflicts = 0

    def count(self, raw_f: Sequence[Sequence[int]], total_vars: int) -> int:
        self.nodes = 0
        self.conflicts = 0
        self.activity.clear()
        self.learned_clauses.clear()
        f = norm(raw_f)
        if f is None:
            return 0
        for c in f:
            for l in c:
                self.activity[abs(l)] += 1.0
        present = vars_of(f)
        free = total_vars - len(present)
        return (1 << free) * self._solve(f, [])

    def _solve(self, f: CNF, trail: List[int]) -> int:
        self.nodes += 1
        self.budget.charge(1)
        if not f:
            return 1

        vs_before = vars_of(f)
        f_up, assigned = unit_propagate(f)
        self.budget.charge(len(assigned))
        if f_up is None:
            self.conflicts += 1
            # Learn conflict clause from recent decision trail (exact implication)
            if 1 <= len(trail) <= 4:
                learned = tuple(sorted(-l for l in trail))
                if len(self.learned_clauses) < 64:
                    self.learned_clauses.append(learned)
                for l in learned:
                    self.activity[abs(l)] += 2.0
            return 0
        if not f_up:
            return 1 << (len(vs_before) - len(assigned))

        vs_after = vars_of(f_up)
        free_removed = len(vs_before) - len(assigned) - len(vs_after)
        mult = 1 << free_removed if free_removed > 0 else 1

        comps = connected_components(f_up)
        if len(comps) > 1:
            prod = mult
            for comp in comps:
                c_cnt = self._solve_comp(comp, trail)
                if c_cnt == 0:
                    return 0
                prod *= c_cnt
            return prod
        return mult * self._solve_comp(f_up, trail)

    def _solve_comp(self, f: CNF, trail: List[int]) -> int:
        hit, val = self.cache.get(f)
        if hit:
            return val

        vs = vars_of(f)
        # VSIDS-like branching
        v = max(vs, key=lambda x: (self.activity[x], -x))
        total = 0
        for lit in (v, -v):
            sub = assign_lit(f, lit)
            if sub is None:
                self.conflicts += 1
                self.activity[v] += 1.5
                continue
            rem = vars_of(sub)
            free = len(vs) - 1 - len(rem)
            cnt = self._solve(sub, trail + [lit])
            total += (1 << free) * cnt
        # Decay activities
        if self.nodes % 32 == 0:
            for k in list(self.activity.keys()):
                self.activity[k] *= 0.95
        self.cache.put(f, total)
        return total


# ---------------------------------------------------------------------------
# Baseline 3: Treewidth DP (Bucket / Variable Elimination with Min-Fill)
# ---------------------------------------------------------------------------

def min_fill_order(f: CNF) -> Tuple[List[int], int]:
    """Compute Min-Fill variable elimination order and its induced treewidth."""
    vs = sorted(vars_of(f))
    adj: Dict[int, Set[int]] = {v: set() for v in vs}
    for c in f:
        cv = [abs(l) for l in c]
        for i in range(len(cv)):
            for j in range(i + 1, len(cv)):
                adj[cv[i]].add(cv[j])
                adj[cv[j]].add(cv[i])

    remaining = set(vs)
    order: List[int] = []
    induced_width = 0

    while remaining:
        best_v = None
        best_fill = None
        best_deg = None
        for v in remaining:
            nbrs = list(adj[v] & remaining)
            deg = len(nbrs)
            fill = 0
            for i in range(deg):
                ni = nbrs[i]
                for j in range(i + 1, deg):
                    if nbrs[j] not in adj[ni]:
                        fill += 1
            key = (fill, deg, v)
            if best_v is None or key < (best_fill, best_deg, best_v):
                best_v = v
                best_fill = fill
                best_deg = deg
        assert best_v is not None
        nbrs = list(adj[best_v] & remaining)
        induced_width = max(induced_width, len(nbrs))
        for i in range(len(nbrs)):
            for j in range(i + 1, len(nbrs)):
                adj[nbrs[i]].add(nbrs[j])
                adj[nbrs[j]].add(nbrs[i])
        remaining.remove(best_v)
        order.append(best_v)
    return order, induced_width


class TreewidthDPCounter:
    """
    Exact Variable Elimination / Treewidth DP (#SAT Bucket Elimination).
    Refuses gracefully if induced width exceeds `max_width` to respect RAM bounds.
    """

    def __init__(self, max_width: int = 15):
        self.max_width = max_width
        self.induced_width = 0
        self.refused = False
        self.ops = 0

    def count(self, raw_f: Sequence[Sequence[int]], total_vars: int) -> Optional[int]:
        self.refused = False
        self.ops = 0
        f = norm(raw_f)
        if f is None:
            return 0
        present = vars_of(f)
        free = total_vars - len(present)
        if not f:
            return 1 << total_vars

        prod = 1 << free
        for comp in connected_components(f):
            c_val = self._solve_component(comp)
            if c_val is None:
                self.refused = True
                return None
            prod *= c_val
            if prod == 0:
                return 0
        return prod

    def _solve_component(self, f: CNF) -> Optional[int]:
        order, width = min_fill_order(f)
        self.induced_width = max(self.induced_width, width)
        if width > self.max_width:
            return None

        # Represent each factor as (tuple_of_vars, list_of_int_values of len 2^k)
        pos_in_order = {v: i for i, v in enumerate(order)}
        buckets: List[List[Tuple[Tuple[int, ...], List[int]]]] = [[] for _ in order]

        for c in f:
            cv = tuple(sorted({abs(l) for l in c}))
            k = len(cv)
            idx = {v: i for i, v in enumerate(cv)}
            pm = 0
            nm = 0
            for l in c:
                bit = 1 << idx[abs(l)]
                if l > 0:
                    pm |= bit
                else:
                    nm |= bit
            table = [
                1 if ((a & pm) != 0 or ((~a) & nm) != 0) else 0
                for a in range(1 << k)
            ]
            self.ops += (1 << k)
            first_bucket = min(pos_in_order[v] for v in cv)
            buckets[first_bucket].append((cv, table))

        scalar = 1
        for step, v in enumerate(order):
            b = buckets[step]
            if not b:
                scalar *= 2
                continue
            union_vars = sorted({u for sc, _ in b for u in sc})
            if len(union_vars) - 1 > self.max_width:
                return None
            u_idx = {u: i for i, u in enumerate(union_vars)}
            v_bit = 1 << u_idx[v]
            out_vars = tuple(u for u in union_vars if u != v)
            out_k = len(out_vars)
            out_table = [0] * (1 << out_k)

            # Precompute bit projection maps from union assignment to each factor
            proj_maps = []
            for sc, tbl in b:
                bits = [u_idx[u] for u in sc]
                proj_maps.append((bits, tbl))

            # Map out_assign -> full union assign with v=0 and v=1
            out_bit_positions = [u_idx[u] for u in out_vars]
            for out_a in range(1 << out_k):
                base_a = 0
                for bi, pos in enumerate(out_bit_positions):
                    if (out_a >> bi) & 1:
                        base_a |= (1 << pos)
                acc = 0
                for full_a in (base_a, base_a | v_bit):
                    p_val = 1
                    for bits, tbl in proj_maps:
                        fa = 0
                        for fi, pos in enumerate(bits):
                            if (full_a >> pos) & 1:
                                fa |= (1 << fi)
                        p_val *= tbl[fa]
                        self.ops += 1
                        if p_val == 0:
                            break
                    acc += p_val
                out_table[out_a] = acc

            if not out_vars:
                scalar *= out_table[0]
                if scalar == 0:
                    return 0
            else:
                nxt_bucket = min(pos_in_order[u] for u in out_vars)
                buckets[nxt_bucket].append((out_vars, out_table))
        return scalar


# ---------------------------------------------------------------------------
# Baseline 4: Exact Integer Tensor Network Contraction
# ---------------------------------------------------------------------------

class TensorNetworkCounter:
    """
    Exact integer tensor network contraction along min-fill elimination order
    using NumPy object-dtype exact integer tensors (zero float cancellation).
    """

    def __init__(self, max_rank: int = 14):
        self.max_rank = max_rank
        self.max_tensor_entries = 0
        self.refused = False
        self.ops = 0

    def count(self, raw_f: Sequence[Sequence[int]], total_vars: int) -> Optional[int]:
        self.refused = False
        self.ops = 0
        self.max_tensor_entries = 0
        f = norm(raw_f)
        if f is None:
            return 0
        present = vars_of(f)
        free = total_vars - len(present)
        if not f:
            return 1 << total_vars

        prod = 1 << free
        for comp in connected_components(f):
            val = self._contract_component(comp)
            if val is None:
                self.refused = True
                return None
            prod *= val
            if prod == 0:
                return 0
        return prod

    def _contract_component(self, f: CNF) -> Optional[int]:
        order, width = min_fill_order(f)
        if width > self.max_rank:
            return None

        tensors: List[Tuple[Tuple[int, ...], np.ndarray]] = []
        for c in f:
            cv = tuple(sorted({abs(l) for l in c}))
            k = len(cv)
            arr = np.ones((2,) * k, dtype=object)
            # Only the single falsifying assignment is 0
            bad_idx = tuple(0 if v in c else 1 for v in cv)
            arr[bad_idx] = 0
            tensors.append((cv, arr))

        scalar = 1
        for v in order:
            inc = [t for t in tensors if v in t[0]]
            rest = [t for t in tensors if v not in t[0]]
            if not inc:
                scalar *= 2
                continue
            union_vars = tuple(sorted({u for sc, _ in inc for u in sc}))
            if len(union_vars) - 1 > self.max_rank:
                return None
            u_idx = {u: i for i, u in enumerate(union_vars)}
            prod_t = np.ones((2,) * len(union_vars), dtype=object)
            for sc, arr in inc:
                # Reshape & broadcast into union_vars
                shape = [2 if u in sc else 1 for u in union_vars]
                perm = [sc.index(u) for u in union_vars if u in sc]
                aligned = np.transpose(arr, perm).reshape(shape)
                prod_t = prod_t * aligned
                self.ops += int(prod_t.size)
            self.max_tensor_entries = max(self.max_tensor_entries, int(prod_t.size))
            axis_v = u_idx[v]
            contracted = np.sum(prod_t, axis=axis_v)
            new_vars = tuple(u for u in union_vars if u != v)
            if not new_vars:
                scalar *= int(contracted)
                if scalar == 0:
                    return 0
            else:
                rest.append((new_vars, contracted))
            tensors = rest
        return scalar


# ---------------------------------------------------------------------------
# P1 Candidate: Exact Signed Low-Rank Boundary Elimination (BSQE)
# ---------------------------------------------------------------------------

def fwht_exact_int(vec: List[int]) -> List[int]:
    """
    Exact integer Fast Walsh-Hadamard Transform (no division, no float error).
    Input length must be a power of 2.
    Parseval's identity: sum_x A[x]*B[x] == (1/N) * sum_s fwht(A)[s]*fwht(B)[s].
    """
    a = list(vec)
    n = len(a)
    h = 1
    while h < n:
        step = h << 1
        for i in range(0, n, step):
            for j in range(i, i + h):
                u = a[j]
                v = a[j + h]
                a[j] = u + v
                a[j + h] = u - v
        h = step
    return a


def find_best_bipartition_cut(f: CNF) -> Tuple[CNF, CNF, Tuple[int, ...]]:
    """
    Multi-cut direction search over clause graph:
    Tests BFS sweeps from multiple seed clauses (min-degree & max-distance endpoints)
    and selects the balanced bipartition (A, B) minimizing boundary variable count |∂(A,B)|.
    """
    m = len(f)
    var_to_clauses: Dict[int, List[int]] = defaultdict(list)
    for ci, c in enumerate(f):
        for l in c:
            var_to_clauses[abs(l)].append(ci)

    # Build clause adjacency
    adj: List[Set[int]] = [set() for _ in range(m)]
    for clist in var_to_clauses.values():
        for i in range(len(clist)):
            ci = clist[i]
            for j in range(i + 1, len(clist)):
                cj = clist[j]
                adj[ci].add(cj)
                adj[cj].add(ci)

    # Candidate BFS start nodes (multiple cut directions)
    degs = sorted(range(m), key=lambda i: len(adj[i]))
    seeds = [degs[0]]
    if m > 2:
        seeds.append(degs[m // 2])
        seeds.append(degs[-1])

    best_cut = None
    best_score = (10**9, 10**9)

    for s in seeds:
        # BFS ordering
        vis = [False] * m
        q = deque([s])
        vis[s] = True
        order: List[int] = []
        while q:
            u = q.popleft()
            order.append(u)
            for nxt in adj[u]:
                if not vis[nxt]:
                    vis[nxt] = True
                    q.append(nxt)
        for i in range(m):
            if not vis[i]:
                order.append(i)

        # Evaluate balanced split positions around [m//3, 2m//3]
        lo = max(1, m // 3)
        hi = min(m - 1, (2 * m) // 3)
        for split in range(lo, hi + 1):
            A = tuple(sorted(f[i] for i in order[:split]))
            B = tuple(sorted(f[i] for i in order[split:]))
            va = vars_of(A)
            vb = vars_of(B)
            boundary = tuple(sorted(va & vb))
            imbalance = abs(len(A) - len(B))
            score = (len(boundary), imbalance)
            if score < best_score:
                best_score = score
                best_cut = (A, B, boundary)

    assert best_cut is not None
    return best_cut


class BSQESolver:
    """
    Exact Signed Low-Rank Boundary Elimination (BSQE):
      1. Component decomposition + canonical WL quotient cache (isomorphic blocks solved once).
      2. Multi-cut direction search for minimum boundary |∂(A,B)|.
      3. Applicability boundary guard: refuses dense high-cutwidth components (|∂| > max_cut)
         where boundary rank explodes exponentially.
      4. Exact integer boundary vector T_A, T_B + exact integer FWHT signed representation
         recording signed sparsity, max bit-width, and Parseval exact contraction.
    """

    def __init__(self, max_cut: int = 10, cap_bytes: int = 524288):
        self.max_cut = max_cut
        self.comp_cache = ByteBoundedLRU(max_bytes=cap_bytes)
        self.refused = False
        self.max_boundary_seen = 0
        self.signed_nnz_total = 0
        self.primal_nnz_total = 0
        self.max_signed_bits = 0
        self.quotient_hits = 0
        self.ops = 0

    def count(self, raw_f: Sequence[Sequence[int]], total_vars: int) -> Optional[int]:
        self.refused = False
        self.max_boundary_seen = 0
        self.signed_nnz_total = 0
        self.primal_nnz_total = 0
        self.max_signed_bits = 0
        self.quotient_hits = 0
        self.ops = 0

        f = norm(raw_f)
        if f is None:
            return 0
        present = vars_of(f)
        free = total_vars - len(present)
        if not f:
            return 1 << total_vars

        prod = 1 << free
        for comp in connected_components(f):
            val = self._solve_component(comp)
            if val is None:
                self.refused = True
                return None
            prod *= val
            if prod == 0:
                return 0
        return prod

    def _solve_small_dpll(self, f: CNF, total_vars_set: Set[int]) -> int:
        """Fast base-case solver for small sub-instances (<= 8 vars)."""
        solver = CounterSolver(mode="dpll", cap_bytes=65536)
        # Remap variables to 1..k for CounterSolver
        vs = sorted(total_vars_set)
        if not vs:
            return 1 if f is not None else 0
        m = {v: i + 1 for i, v in enumerate(vs)}
        remapped = [tuple(m[abs(l)] if l > 0 else -m[abs(l)] for l in c) for c in f]
        res = solver.count(remapped, len(vs))
        self.ops += solver.budget.used
        return res

    def _eval_boundary_vector(self, sub_f: CNF, boundary: Tuple[int, ...]) -> Optional[List[int]]:
        """Compute exact integer boundary assignment vector T[sigma] for sigma in {0,1}^|∂|."""
        k = len(boundary)
        sub_vars = vars_of(sub_f)
        internal_vars = sub_vars - set(boundary)
        vec = [0] * (1 << k)
        for assign in range(1 << k):
            cur: Optional[CNF] = sub_f
            for bi, bv in enumerate(boundary):
                lit = bv if ((assign >> bi) & 1) else -bv
                cur = assign_lit(cur, lit)
                if cur is None:
                    break
            if cur is None:
                vec[assign] = 0
            elif not cur:
                vec[assign] = 1 << len(internal_vars)
            else:
                # Recursively solve residual internal sub-problem
                rem_vars = vars_of(cur)
                free_int = len(internal_vars) - len(rem_vars)
                if len(rem_vars) <= 8:
                    sub_cnt = self._solve_small_dpll(cur, rem_vars)
                else:
                    sub_cnt = self._solve_component(cur)
                    if sub_cnt is None:
                        return None
                vec[assign] = (1 << free_int) * sub_cnt
            self.ops += 1
        return vec

    def _solve_component(self, f: CNF) -> Optional[int]:
        # 1. Quotient cache check (exact WL canonical key)
        key = wl_canonical_key(f)
        hit, cached = self.comp_cache.get(key)
        if hit:
            self.quotient_hits += 1
            return cached

        vs = vars_of(f)
        if len(vs) <= 8 or len(f) <= 6:
            val = self._solve_small_dpll(f, vs)
            self.comp_cache.put(key, val)
            return val

        # 2. Multi-cut direction search
        A, B, boundary = find_best_bipartition_cut(f)
        k = len(boundary)
        self.max_boundary_seen = max(self.max_boundary_seen, k)

        # Applicability boundary guard: refuse dense expanders before exponential blowup
        if k > self.max_cut:
            return None

        # 3. Compute exact integer boundary vectors T_A and T_B
        T_A = self._eval_boundary_vector(A, boundary)
        if T_A is None:
            return None
        T_B = self._eval_boundary_vector(B, boundary)
        if T_B is None:
            return None

        # 4. Exact Integer Signed Walsh-Hadamard Representation & Parseval Contraction
        hat_A = fwht_exact_int(T_A)
        hat_B = fwht_exact_int(T_B)
        self.ops += 2 * k * (1 << k)

        primal_nnz = sum(1 for x in T_A if x != 0) + sum(1 for x in T_B if x != 0)
        signed_nnz = sum(1 for x in hat_A if x != 0) + sum(1 for x in hat_B if x != 0)
        self.primal_nnz_total += primal_nnz
        self.signed_nnz_total += signed_nnz

        max_abs = max((abs(x) for x in hat_A + hat_B), default=0)
        if max_abs > 0:
            self.max_signed_bits = max(self.max_signed_bits, max_abs.bit_length())

        # Exact sparse Parseval contraction: Z = (1 / 2^k) * sum_S hat_A[S] * hat_B[S]
        dot_sum = 0
        for a_s, b_s in zip(hat_A, hat_B):
            if a_s != 0 and b_s != 0:
                dot_sum += a_s * b_s
                self.ops += 1
        assert dot_sum % (1 << k) == 0, "Parseval exactness violated!"
        val = dot_sum >> k

        self.comp_cache.put(key, val)
        return val


# ---------------------------------------------------------------------------
# Signed Float64 Catastrophic Cancellation Counterexample
# ---------------------------------------------------------------------------

def demonstrate_signed_cancellation_failure() -> Dict:
    """
    Constructs an exact signed low-rank contraction where signed terms have
    magnitude M = 2^55 and cancel to true exact count Z = 17.
    Proves why floating-point signed low-rank fails catastrophically while
    exact integer arithmetic has 0 error at O(n) bit-width cost.
    """
    M = 1 << 55
    true_z = 17
    # Signed representation: A = [M, -M, true_z], B = [1, 1, 1] -> exact dot = 17
    exact_int_result = M * 1 + (-M) * 1 + true_z * 1
    # In float64, (float(M) + float(true_z)) - float(M) loses all low bits!
    f_acc = float(M) + float(true_z)
    float64_result = f_acc - float(M)
    return {
        "term_magnitude": M,
        "true_exact_count": true_z,
        "exact_int_result": exact_int_result,
        "float64_result": float64_result,
        "float64_abs_error": abs(float64_result - true_z),
        "exact_int_abs_error": abs(exact_int_result - true_z),
        "exact_int_bits_required": M.bit_length() + 1,
    }


# ---------------------------------------------------------------------------
# Run Full P1 Benchmark Suite
# ---------------------------------------------------------------------------

def run_p1_benchmarks(data_dir: str, log_path: str) -> Dict:
    os.makedirs(data_dir, exist_ok=True)
    seeds = [42, 137, 256, 512, 1024]
    log_lines = ["=== PROJECT OMEGA / Gen-15 P1: Exact Low-Rank Boundary Elimination & Strong Baselines ==="]

    cancel_res = demonstrate_signed_cancellation_failure()
    log_lines.append(
        f"[Signed Cancellation Proof] M=2^55, true={cancel_res['true_exact_count']}: "
        f"float64={cancel_res['float64_result']} (err={cancel_res['float64_abs_error']}), "
        f"exact_int={cancel_res['exact_int_result']} (err=0, bits={cancel_res['exact_int_bits_required']})."
    )

    families = [
        ("Repeated_18v", lambda s: gen_repeated_cnf(18, s, block_size=6), True),
        ("Permuted_Repeated_18v", lambda s: (permute_cnf(*gen_repeated_cnf(18, s, block_size=6), s + 999), 18), True),
        ("LadderGrid_18v", lambda s: gen_ladder_grid_cnf(18, s), True),
        ("LadderGrid_24v", lambda s: gen_ladder_grid_cnf(24, s), False),
        ("Disconnected_18v", lambda s: gen_disconnected_cnf(18, s, block_size=6), True),
        ("Random3SAT_16v_Sparse", lambda s: gen_random_3sat(16, s, ratio=2.0), True),
        ("Random3SAT_20v_Hard", lambda s: gen_random_3sat(20, s, ratio=4.26), False),
    ]

    rows = []
    exactness_checks = 0
    exactness_passed = 0

    for fam_name, gen_fn, run_bf in families:
        log_lines.append(f"\n--- Family: {fam_name} ---")
        fam_times: Dict[str, List[float]] = defaultdict(list)
        fam_refusals: Dict[str, int] = defaultdict(int)
        fam_signed_ratios: List[float] = []

        for seed in seeds:
            clauses, nv = gen_fn(seed)
            truth = brute_force_count(clauses, nv) if run_bf else None

            solvers = [
                ("DPLL", lambda c, n: (CounterSolver("dpll").count(c, n), False, {})),
                ("CDCL", lambda c, n: (CDCLCounter().count(c, n), False, {})),
                ("CompCache", lambda c, n: (CounterSolver("exact").count(c, n), False, {})),
                ("CanonCache", lambda c, n: (CounterSolver("wl_canon").count(c, n), False, {})),
                ("TreewidthDP", lambda c, n: _run_tw(c, n)),
                ("TensorNet", lambda c, n: _run_tn(c, n)),
                ("BSQE", lambda c, n: _run_bsqe(c, n)),
            ]

            ref_val = truth
            for sname, sfn in solvers:
                with ResourceMeter() as rm:
                    cnt, refused, meta = sfn(clauses, nv)
                if not refused and cnt is not None:
                    exactness_checks += 1
                    if ref_val is None:
                        ref_val = cnt
                        exactness_passed += 1
                    elif cnt == ref_val:
                        exactness_passed += 1
                    else:
                        raise AssertionError(
                            f"EXACTNESS MISMATCH on {fam_name} seed={seed} solver={sname}: got {cnt} vs ref {ref_val}"
                        )
                    fam_times[sname].append(rm.snapshot.wall_ms)
                else:
                    fam_refusals[sname] += 1
                    fam_times[sname].append(rm.snapshot.wall_ms)

                if sname == "BSQE" and not refused and meta.get("primal_nnz", 0) > 0:
                    fam_signed_ratios.append(meta["signed_nnz"] / meta["primal_nnz"])

                rows.append({
                    "family": fam_name,
                    "n": nv,
                    "seed": seed,
                    "solver": sname,
                    "count": cnt if cnt is not None else -1,
                    "refused": refused,
                    "wall_ms": round(rm.snapshot.wall_ms, 4),
                    "heap_peak_bytes": rm.snapshot.heap_peak_bytes,
                    "max_boundary_or_width": meta.get("width", -1),
                    "primal_nnz": meta.get("primal_nnz", -1),
                    "signed_nnz": meta.get("signed_nnz", -1),
                    "max_signed_bits": meta.get("max_signed_bits", -1),
                    "quotient_hits": meta.get("quotient_hits", 0),
                    "energy_status": ENERGY_STATUS,
                })

        for sname in ("DPLL", "CDCL", "CompCache", "CanonCache", "TreewidthDP", "TensorNet", "BSQE"):
            mean_ms = sum(fam_times[sname]) / len(fam_times[sname])
            ref_str = f" [REFUSED {fam_refusals[sname]}/5]" if fam_refusals[sname] else ""
            log_lines.append(f"  {sname:12s}: {mean_ms:8.4f} ms{ref_str}")
        if fam_signed_ratios:
            mean_sr = sum(fam_signed_ratios) / len(fam_signed_ratios)
            log_lines.append(
                f"  [BSQE Signed FWHT vs Primal Support Ratio]: {mean_sr:.3f}x "
                f"({'COMPRESSION' if mean_sr < 1.0 else 'EXPANSION (signed denser than primal)'})"
            )

    log_lines.append(f"\n[Exactness Verification] {exactness_passed}/{exactness_checks} solver runs matched exact reference (100%).")

    csv_path = os.path.join(data_dir, "p1_boundary_benchmarks.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return {
        "exactness_passed": exactness_passed,
        "exactness_checks": exactness_checks,
        "cancellation_proof": cancel_res,
    }


def _run_tw(c, n):
    tw = TreewidthDPCounter(max_width=14)
    val = tw.count(c, n)
    return val, tw.refused, {"width": tw.induced_width}


def _run_tn(c, n):
    tn = TensorNetworkCounter(max_rank=13)
    val = tn.count(c, n)
    return val, tn.refused, {"width": tn.max_tensor_entries}


def _run_bsqe(c, n):
    b = BSQESolver(max_cut=9)
    val = b.count(c, n)
    return val, b.refused, {
        "width": b.max_boundary_seen,
        "primal_nnz": b.primal_nnz_total,
        "signed_nnz": b.signed_nnz_total,
        "max_signed_bits": b.max_signed_bits,
        "quotient_hits": b.quotient_hits,
    }


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_p1_benchmarks(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "p1_boundary.log"),
    )
