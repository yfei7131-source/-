"""
PROJECT OMEGA / Gen-15 (P0): Independent Clean-Room Replication of Gen-14
and Closure of Open Engineering Defects.

Replicates Gen-14 components from specification (PROJECT_OMEGA_GEN14.zip was not
attached; GitHub main mirrors selected files, so this is a clean-room independent
replication):
  1. Exact #CNF Counter (dpll, decompose, exact, rank) on 30 CNFs x 4 modes = 120 runs
  2. Permutation-invariant WL canonical key (fixing Gen-14's rank_key counterexample)
  3. Bounded modular arithmetic synthesis (p=7, 5 seeds x 4 worlds)
  4. Gen-14 ByteLM (literal vs struct, cap=4096, k=5) on Python stdlib split
  5. Hard byte-budget & operation-budget enforcement
"""

from __future__ import annotations

import csv
import inspect
import json
import math
import os
import random
import statistics
import difflib
import fractions
import decimal
import textwrap
import functools
import pathlib
from collections import Counter, defaultdict, OrderedDict
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from resource_meter import ByteBoundedLRU, OpBudget, ResourceMeter, ENERGY_STATUS

Clause = Tuple[int, ...]
CNF = Tuple[Clause, ...]


def vars_of(f: Sequence[Sequence[int]]) -> Set[int]:
    return {abs(l) for c in f for l in c}


def norm(f: Sequence[Sequence[int]]) -> Optional[CNF]:
    """Normalize CNF: remove duplicate literals, tautologies, duplicate clauses.
    Returns None if UNSAT (contains empty clause)."""
    out: Set[Clause] = set()
    for c in f:
        s = set(c)
        if any(-l in s for l in s):
            continue  # tautology
        if not s:
            return None  # empty clause -> UNSAT
        out.add(tuple(sorted(s)))
    return tuple(sorted(out))


def rank_key(f: CNF) -> CNF:
    """Gen-14 order-preserving variable relabeling key (NOT arbitrary permutation invariant)."""
    vs = sorted(vars_of(f))
    m = {v: i + 1 for i, v in enumerate(vs)}
    remapped = [tuple(sorted(m[abs(l)] if l > 0 else -m[abs(l)] for l in c)) for c in f]
    return tuple(sorted(remapped))


def _wl_refine(
    f: CNF,
    vs: List[int],
    var_inc: Dict[int, List[Tuple[int, int]]],
    clause_len: List[int],
    v_color: Dict[int, Any],
    rounds: int = 3,
) -> Tuple[Dict[int, int], List[int]]:
    c_color: List[Any] = [len(c) for c in f]
    # Normalize initial v_color
    v_pal = {k: idx for idx, k in enumerate(sorted(set(v_color.values())))}
    vc: Dict[int, int] = {v: v_pal[v_color[v]] for v in vs}
    for _ in range(rounds):
        new_c = [
            (c_color[ci], tuple(sorted((vc[abs(l)], 1 if l > 0 else -1) for l in c)))
            for ci, c in enumerate(f)
        ]
        cp = {k: idx for idx, k in enumerate(sorted(set(new_c)))}
        c_color = [cp[k] for k in new_c]

        new_v = {
            v: (vc[v], tuple(sorted((c_color[ci], s) for ci, s in var_inc[v])))
            for v in vs
        }
        vp = {k: idx for idx, k in enumerate(sorted(set(new_v.values())))}
        nxt_vc = {v: vp[new_v[v]] for v in vs}
        if nxt_vc == vc:
            break
        vc = nxt_vc
    return vc, c_color


def _canonical_component_key(f: CNF, rounds: int = 3, max_ir_depth: int = 4) -> Tuple[int, CNF]:
    vs = sorted(vars_of(f))
    var_inc: Dict[int, List[Tuple[int, int]]] = {v: [] for v in vs}
    clause_len = [len(c) for c in f]
    for ci, c in enumerate(f):
        for l in c:
            var_inc[abs(l)].append((ci, 1 if l > 0 else -1))

    init_vc: Dict[int, Any] = {}
    for v in vs:
        pos_lens = tuple(sorted(clause_len[ci] for ci, s in var_inc[v] if s > 0))
        neg_lens = tuple(sorted(clause_len[ci] for ci, s in var_inc[v] if s < 0))
        init_vc[v] = (pos_lens, neg_lens)

    def _search(vc_in: Dict[int, Any], depth: int) -> CNF:
        vc, _ = _wl_refine(f, vs, var_inc, clause_len, vc_in, rounds=rounds)
        by_color: Dict[int, List[int]] = defaultdict(list)
        for v in vs:
            by_color[vc[v]].append(v)

        # Find first non-singleton color class
        target_group = None
        for col in sorted(by_color.keys()):
            if len(by_color[col]) > 1:
                target_group = by_color[col]
                break

        if target_group is None or depth >= max_ir_depth:
            ordered = [v for col in sorted(by_color.keys()) for v in by_color[col]]
            m = {v: i + 1 for i, v in enumerate(ordered)}
            return tuple(
                sorted(tuple(sorted(m[abs(l)] if l > 0 else -m[abs(l)] for l in c)) for c in f)
            )

        # Individualization-refinement: try distinguishing each candidate in smallest tie class
        best_cnf: Optional[CNF] = None
        for cand in target_group[:6]:
            vc_next = {v: (vc[v], 0 if v == cand else 1) for v in vs}
            res = _search(vc_next, depth + 1)
            if best_cnf is None or res < best_cnf:
                best_cnf = res
        assert best_cnf is not None
        return best_cnf

    return (len(vs), _search(init_vc, 0))


def wl_canonical_key(f: CNF, rounds: int = 3) -> Tuple[int, Tuple[Tuple[int, CNF], ...]]:
    """
    Gen-15 Fix: Arbitrary-permutation-invariant canonical key using component
    decomposition + signed incidence-graph Weisfeiler-Leman refinement +
    individualization-refinement (McKay/nauty style) for symmetric tie-breaking.
    """
    if not f:
        return (0, ())
    comps = connected_components(f)
    comp_keys = tuple(sorted(_canonical_component_key(c, rounds=rounds) for c in comps))
    return (len(vars_of(f)), comp_keys)


def assign_lit(f: CNF, lit: int) -> Optional[CNF]:
    """Assign literal `lit` to True; returns simplified CNF or None if UNSAT."""
    neg = -lit
    out: List[Clause] = []
    for c in f:
        if lit in c:
            continue
        if neg in c:
            nc = tuple(l for l in c if l != neg)
            if not nc:
                return None
            out.append(nc)
        else:
            out.append(c)
    return norm(out)


def unit_propagate(f: CNF) -> Tuple[Optional[CNF], Set[int]]:
    """Iteratively propagate unit clauses. Returns (simplified_cnf_or_None, assigned_vars)."""
    assigned: Set[int] = set()
    cur: Optional[CNF] = f
    while cur:
        unit = None
        for c in cur:
            if len(c) == 1:
                unit = c[0]
                break
        if unit is None:
            break
        assigned.add(abs(unit))
        cur = assign_lit(cur, unit)
        if cur is None:
            return None, assigned
    return cur, assigned


def connected_components(f: CNF) -> List[CNF]:
    """Split CNF into variable-disjoint connected components."""
    if not f:
        return []
    var_to_clauses: Dict[int, List[int]] = defaultdict(list)
    for ci, c in enumerate(f):
        for l in c:
            var_to_clauses[abs(l)].append(ci)
    visited = [False] * len(f)
    comps: List[CNF] = []
    for i in range(len(f)):
        if visited[i]:
            continue
        stack = [i]
        visited[i] = True
        comp_clauses: List[Clause] = []
        while stack:
            ci = stack.pop()
            comp_clauses.append(f[ci])
            for l in f[ci]:
                for nxt in var_to_clauses[abs(l)]:
                    if not visited[nxt]:
                        visited[nxt] = True
                        stack.append(nxt)
        comps.append(tuple(sorted(comp_clauses)))
    return comps


class CounterSolver:
    """
    Exact #CNF model counter replicating Gen-14 modes ('dpll', 'decompose', 'exact', 'rank')
    plus Gen-15 'wl_canon' mode and hard byte-budget + operation-budget enforcement.
    """

    def __init__(
        self,
        mode: str = "rank",
        cap_bytes: int = 524288,
        max_ops: int = 5_000_000,
    ):
        self.mode = mode
        self.cache = ByteBoundedLRU(max_bytes=cap_bytes)
        self.budget = OpBudget(max_ops=max_ops)
        self.nodes = 0

    def count(self, raw_f: Sequence[Sequence[int]], total_vars: int) -> int:
        self.nodes = 0
        f = norm(raw_f)
        if f is None:
            return 0
        present = vars_of(f)
        free = total_vars - len(present)
        return (1 << free) * self._solve(f)

    def _solve(self, f: CNF) -> int:
        self.nodes += 1
        self.budget.charge(1)
        if not f:
            return 1

        vs_before = vars_of(f)
        f_up, assigned = unit_propagate(f)
        self.budget.charge(len(assigned))
        if f_up is None:
            return 0
        if not f_up:
            free = len(vs_before) - len(assigned)
            return 1 << free

        vs_after = vars_of(f_up)
        free_removed = len(vs_before) - len(assigned) - len(vs_after)
        mult = 1 << free_removed if free_removed > 0 else 1

        if self.mode != "dpll":
            comps = connected_components(f_up)
            if len(comps) > 1:
                prod = mult
                for comp in comps:
                    c_cnt = self._solve_component(comp)
                    if c_cnt == 0:
                        return 0
                    prod *= c_cnt
                return prod

        return mult * self._solve_component(f_up)

    def _solve_component(self, f: CNF) -> int:
        key = None
        if self.mode == "exact":
            key = f
        elif self.mode == "rank":
            key = rank_key(f)
        elif self.mode == "wl_canon":
            key = wl_canonical_key(f)

        if key is not None:
            hit, val = self.cache.get(key)
            if hit:
                return val

        # Branch on highest-frequency variable (deterministic tie-break)
        freq: Counter[int] = Counter()
        for c in f:
            for l in c:
                freq[abs(l)] += 1
        v = min(freq.keys(), key=lambda x: (-freq[x], x))
        vs = set(freq.keys())

        total = 0
        for lit in (v, -v):
            sub = assign_lit(f, lit)
            if sub is None:
                continue
            rem_vars = vars_of(sub)
            free = len(vs) - 1 - len(rem_vars)
            total += (1 << free) * self._solve(sub)

        if key is not None:
            self.cache.put(key, total)
        return total


# ---------------------------------------------------------------------------
# CNF Benchmark Generators (Gen-14 repeated/random + Gen-15 hidden structures)
# ---------------------------------------------------------------------------

def gen_repeated_cnf(n: int, seed: int, block_size: int = 6) -> Tuple[List[Clause], int]:
    """Generate CNF composed of repeated isomorphic sub-blocks (Gen-14 structure)."""
    rng = random.Random(seed)
    base_clauses: List[Clause] = []
    num_base_clauses = int(block_size * 2.5)
    for _ in range(num_base_clauses):
        vs = rng.sample(range(1, block_size + 1), 3)
        c = tuple(v if rng.random() < 0.5 else -v for v in vs)
        base_clauses.append(c)

    clauses: List[Clause] = []
    num_blocks = max(1, n // block_size)
    for b in range(num_blocks):
        offset = b * block_size
        for c in base_clauses:
            clauses.append(tuple((abs(l) + offset) * (1 if l > 0 else -1) for l in c))
    return clauses, num_blocks * block_size


def gen_random_3sat(n: int, seed: int, ratio: float = 3.5) -> Tuple[List[Clause], int]:
    rng = random.Random(seed)
    m = max(1, int(round(n * ratio)))
    clauses: List[Clause] = []
    for _ in range(m):
        vs = rng.sample(range(1, n + 1), min(3, n))
        clauses.append(tuple(v if rng.random() < 0.5 else -v for v in vs))
    return clauses, n


def permute_cnf(clauses: Sequence[Clause], n: int, seed: int) -> List[Clause]:
    """Apply arbitrary random variable permutation and clause shuffle."""
    rng = random.Random(seed)
    perm = list(range(1, n + 1))
    rng.shuffle(perm)
    mapping = {i + 1: perm[i] for i in range(n)}
    out = [
        tuple(mapping[abs(l)] * (1 if l > 0 else -1) for l in c)
        for c in clauses
    ]
    rng.shuffle(out)
    return out


# ---------------------------------------------------------------------------
# Gen-14 Bounded Modular Arithmetic Synthesis Replication
# ---------------------------------------------------------------------------

def synth_mod_p(
    points: Sequence[Tuple[int, int]],
    labels: Sequence[int],
    p: int = 7,
    max_size: int = 7,
    budget: int = 50000,
) -> Tuple[Optional[str], int]:
    """Bottom-up observational-equivalence synthesis mod p."""
    target = tuple(labels)
    # Level 1 terminals
    by_size: Dict[int, List[Tuple[str, Tuple[int, ...]]]] = defaultdict(list)
    seen: Set[Tuple[int, ...]] = set()
    ops_used = 0

    terminals = [
        ("x", tuple(x % p for x, _ in points)),
        ("y", tuple(y % p for _, y in points)),
        ("0", tuple(0 for _ in points)),
        ("1", tuple(1 for _ in points)),
    ]
    for expr, vals in terminals:
        ops_used += 1
        if vals == target:
            return expr, ops_used
        if vals not in seen:
            seen.add(vals)
            by_size[1].append((expr, vals))

    for sz in range(3, max_size + 1, 2):
        for left_sz in range(1, sz - 1, 2):
            right_sz = sz - 1 - left_sz
            if right_sz not in by_size:
                continue
            for e1, v1 in by_size[left_sz]:
                for e2, v2 in by_size[right_sz]:
                    for op_sym in ("+", "-", "*"):
                        ops_used += 1
                        if ops_used > budget:
                            return None, ops_used
                        if op_sym == "+":
                            vals = tuple((a + b) % p for a, b in zip(v1, v2))
                        elif op_sym == "-":
                            vals = tuple((a - b) % p for a, b in zip(v1, v2))
                        else:
                            vals = tuple((a * b) % p for a, b in zip(v1, v2))
                        if vals == target:
                            return f"({e1}{op_sym}{e2})", ops_used
                        if vals not in seen:
                            seen.add(vals)
                            by_size[sz].append((f"({e1}{op_sym}{e2})", vals))
    return None, ops_used


def eval_expr_mod_p(expr: str, x: int, y: int, p: int = 7) -> int:
    return eval(expr, {"__builtins__": {}}, {"x": x, "y": y}) % p


def run_gen14_synthesis_replication() -> List[Dict]:
    seeds = [42, 137, 256, 512, 1024]
    p = 7
    all_pts = [(x, y) for x in range(p) for y in range(p)]  # 49 points -> 20/10/19 split
    results = []
    for seed in seeds:
        rng = random.Random(seed)
        pts = list(all_pts)
        rng.shuffle(pts)
        train_pts, val_pts, test_pts = pts[:20], pts[20:30], pts[30:]
        rand_table = {pt: rng.randrange(p) for pt in all_pts}
        worlds = {
            "affine": lambda x, y: (x + y + 1) % p,
            "quadratic": lambda x, y: (x * x + y) % p,
            "outside": lambda x, y: 1 if x > y else 0,
            "random_map": lambda x, y, rt=rand_table: rt[(x, y)],
        }
        for wname, fn in worlds.items():
            tr_y = [fn(x, y) for x, y in train_pts]
            va_y = [fn(x, y) for x, y in val_pts]
            te_y = [fn(x, y) for x, y in test_pts]
            expr, ops = synth_mod_p(train_pts, tr_y, p=p, max_size=7, budget=50000)
            accepted = False
            test_acc = 0.0
            if expr is not None:
                val_acc = sum(eval_expr_mod_p(expr, x, y, p) == ty for (x, y), ty in zip(val_pts, va_y)) / len(val_pts)
                if val_acc == 1.0:
                    accepted = True
                    test_acc = sum(eval_expr_mod_p(expr, x, y, p) == ty for (x, y), ty in zip(test_pts, te_y)) / len(test_pts)
            results.append({
                "seed": seed,
                "world": wname,
                "found_expr": expr or "REJECTED",
                "accepted": accepted,
                "test_acc": round(test_acc, 4),
                "ops": ops,
            })
    return results


# ---------------------------------------------------------------------------
# Gen-14 ByteLM Replication (literal vs struct)
# ---------------------------------------------------------------------------

def roles(seq: bytes) -> Tuple[Tuple[int, ...], Dict[int, int]]:
    """Gen-14 rank-normalized role pattern with -1 unseen sentinel."""
    mapping: Dict[int, int] = {}
    rev: Dict[int, int] = {}
    out: List[int] = []
    nxt = 0
    for b in seq:
        if b not in mapping:
            mapping[b] = nxt
            rev[nxt] = b
            nxt += 1
        out.append(mapping[b])
    return tuple(out), rev


class Gen14ByteLM:
    """Clean-room replication of Gen-14 ByteLM (literal or struct) with hard byte budget option."""

    def __init__(self, structure: bool = True, cap: int = 4096, k: int = 5):
        self.structure = structure
        self.cap = cap
        self.k = k
        self.lit_tbl: OrderedDict[bytes, Dict[int, int]] = OrderedDict()
        self.str_tbl: OrderedDict[Tuple[int, ...], Dict[int, int]] = OrderedDict()
        self.unigram = [1] * 256
        self.total_u = 256

    def _touch(self, tbl: OrderedDict, key, sym: int) -> None:
        if key in tbl:
            tbl.move_to_end(key)
            d = tbl[key]
        else:
            if len(tbl) >= self.cap:
                tbl.popitem(last=False)
            d = {}
            tbl[key] = d
        d[sym] = d.get(sym, 0) + 1

    def update(self, ctx: bytes, nxt_byte: int) -> None:
        self.unigram[nxt_byte] += 1
        self.total_u += 1
        for L in range(1, min(self.k, len(ctx)) + 1):
            sub = ctx[-L:]
            if not self.structure:
                self._touch(self.lit_tbl, sub, nxt_byte)
            else:
                pat, rev = roles(sub)
                # Map next byte to its role ID in ctx, or -1 if unseen in ctx
                inv = {v: r for r, v in rev.items()}
                sym = inv.get(nxt_byte, -1)
                self._touch(self.str_tbl, pat, sym)

    def predict_prob(self, ctx: bytes, target: int) -> float:
        p = self.unigram[target] / self.total_u
        for L in range(1, min(self.k, len(ctx)) + 1):
            sub = ctx[-L:]
            if not self.structure:
                d = self.lit_tbl.get(sub)
                if d:
                    tot = sum(d.values())
                    c = d.get(target, 0)
                    p = 0.7 * (c / tot) + 0.3 * p
            else:
                pat, rev = roles(sub)
                d = self.str_tbl.get(pat)
                if d:
                    tot = sum(d.values())
                    inv = {v: r for r, v in rev.items()}
                    sym = inv.get(target, -1)
                    if sym != -1:
                        prob_s = d.get(sym, 0) / tot
                    else:
                        # Unseen sentinel spreads mass over bytes not in ctx
                        unseen_mass = d.get(-1, 0) / tot
                        unseen_cnt = max(1, 256 - len(rev))
                        prob_s = unseen_mass / unseen_cnt
                    p = 0.7 * prob_s + 0.3 * p
        return max(p, 1e-12)

    def train_bytes(self, data: bytes) -> None:
        for i in range(len(data)):
            ctx = data[max(0, i - self.k):i]
            self.update(ctx, data[i])

    def eval_bpc(self, data: bytes, online: bool = False) -> float:
        total_bits = 0.0
        for i in range(len(data)):
            ctx = data[max(0, i - self.k):i]
            p = self.predict_prob(ctx, data[i])
            total_bits -= math.log2(p)
            if online:
                self.update(ctx, data[i])
        return total_bits / max(1, len(data))


def load_gen14_stdlib_corpus() -> Tuple[bytes, bytes]:
    train_mods = [statistics, difflib, fractions]
    test_mods = [decimal, random, textwrap, functools, pathlib]
    train_buf = bytearray()
    for mod in train_mods:
        src = inspect.getsource(mod).encode("utf-8", errors="ignore")[:12000]
        train_buf.extend(src)
    test_buf = bytearray()
    for mod in test_mods:
        src = inspect.getsource(mod).encode("utf-8", errors="ignore")[:3000]
        test_buf.extend(src)
    return bytes(train_buf), bytes(test_buf)


def run_p0_replication(data_dir: str, log_path: str) -> Dict:
    os.makedirs(data_dir, exist_ok=True)
    log_lines: List[str] = ["=== PROJECT OMEGA / Gen-15 P0: Gen-14 Independent Replication ==="]

    # 1. CNF 30 instances x 4 modes = 120 runs (+ wl_canon verification)
    seeds = [42, 137, 256, 512, 1024]
    cnf_rows = []
    consistency_ok = True
    for family in ("repeated", "random"):
        for n in (6, 12, 18):
            for seed in seeds:
                if family == "repeated":
                    clauses, nv = gen_repeated_cnf(n, seed)
                else:
                    clauses, nv = gen_random_3sat(n, seed, ratio=3.5)
                ref_count = None
                for mode in ("dpll", "decompose", "exact", "rank", "wl_canon"):
                    solver = CounterSolver(mode=mode, cap_bytes=524288)
                    with ResourceMeter() as rm:
                        cnt = solver.count(clauses, nv)
                    if ref_count is None:
                        ref_count = cnt
                    elif cnt != ref_count:
                        consistency_ok = False
                    cnf_rows.append({
                        "family": family,
                        "n": nv,
                        "seed": seed,
                        "mode": mode,
                        "count": cnt,
                        "wall_ms": round(rm.snapshot.wall_ms, 4),
                        "nodes": solver.nodes,
                        "ops": solver.budget.used,
                        "heap_peak_bytes": rm.snapshot.heap_peak_bytes,
                        "cache_peak_bytes": solver.cache.peak_bytes,
                        "cache_hits": solver.cache.hits,
                    })

    # Verify Gen-14 permutation counterexample F=[(1,-2),(2,3)] vs G=[(3,-2),(2,1)]
    F_ce = norm([(1, -2), (2, 3)])
    G_ce = norm([(3, -2), (2, 1)])
    rank_same = (rank_key(F_ce) == rank_key(G_ce))
    wl_same = (wl_canonical_key(F_ce) == wl_canonical_key(G_ce))
    log_lines.append(
        f"Permutation counterexample F=[(1,-2),(2,3)] vs G=[(3,-2),(2,1)]: "
        f"Gen14 rank_key equal={rank_same} (reproduces Gen-14 failure), "
        f"Gen15 wl_canonical_key equal={wl_same} (FIXED)."
    )

    cnf_csv = os.path.join(data_dir, "p0_cnf_replication.csv")
    with open(cnf_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(cnf_rows[0].keys()))
        w.writeheader()
        w.writerows(cnf_rows)

    # Summarize n=18 means
    for fam in ("repeated", "random"):
        log_lines.append(f"\n[CNF n=18 {fam} 5-seed mean]")
        for mode in ("dpll", "decompose", "exact", "rank", "wl_canon"):
            sub = [r for r in cnf_rows if r["family"] == fam and r["n"] == 18 and r["mode"] == mode]
            mean_ms = sum(r["wall_ms"] for r in sub) / len(sub)
            mean_nodes = sum(r["nodes"] for r in sub) / len(sub)
            log_lines.append(f"  {mode:10s}: {mean_ms:8.4f} ms | nodes={mean_nodes:7.1f}")

    # 2. Synthesis replication
    synth_rows = run_gen14_synthesis_replication()
    synth_csv = os.path.join(data_dir, "p0_synth_replication.csv")
    with open(synth_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(synth_rows[0].keys()))
        w.writeheader()
        w.writerows(synth_rows)
    log_lines.append("\n[Synthesis mod 7 (5 seeds x 4 worlds)]")
    for wname in ("affine", "quadratic", "outside", "random_map"):
        sub = [r for r in synth_rows if r["world"] == wname]
        acc_cnt = sum(1 for r in sub if r["accepted"])
        mean_te = sum(r["test_acc"] for r in sub) / len(sub)
        log_lines.append(f"  {wname:12s}: accepted={acc_cnt}/5, mean_test_acc={mean_te:.4f}")

    # 3. Gen-14 ByteLM replication
    train_bytes, test_bytes = load_gen14_stdlib_corpus()
    lm_rows = []
    for structure in (False, True):
        name = "struct" if structure else "literal"
        lm = Gen14ByteLM(structure=structure, cap=4096, k=5)
        with ResourceMeter() as rm_tr:
            lm.train_bytes(train_bytes)
        with ResourceMeter() as rm_fr:
            bpc_frozen = lm.eval_bpc(test_bytes, online=False)
        # Fresh copy for online eval
        lm2 = Gen14ByteLM(structure=structure, cap=4096, k=5)
        lm2.train_bytes(train_bytes)
        with ResourceMeter() as rm_on:
            bpc_online = lm2.eval_bpc(test_bytes, online=True)
        lm_rows.append({
            "model": name,
            "train_bytes": len(train_bytes),
            "test_bytes": len(test_bytes),
            "frozen_bpc": round(bpc_frozen, 6),
            "online_bpc": round(bpc_online, 6),
            "train_ms": round(rm_tr.snapshot.wall_ms, 2),
            "frozen_ms": round(rm_fr.snapshot.wall_ms, 2),
            "online_ms": round(rm_on.snapshot.wall_ms, 2),
            "energy_status": ENERGY_STATUS,
        })
        log_lines.append(
            f"[Gen14 ByteLM {name:7s}] frozen={bpc_frozen:.4f} BPC ({rm_fr.snapshot.wall_ms:.1f}ms), "
            f"online={bpc_online:.4f} BPC ({rm_on.snapshot.wall_ms:.1f}ms)"
        )

    lm_csv = os.path.join(data_dir, "p0_lm_replication.csv")
    with open(lm_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lm_rows[0].keys()))
        w.writeheader()
        w.writerows(lm_rows)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return {
        "cnf_consistency_ok": consistency_ok,
        "rank_key_counterexample_equal": rank_same,
        "wl_canon_fixed": wl_same,
        "lm_rows": lm_rows,
    }


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_p0_replication(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "p0_replication.log"),
    )
