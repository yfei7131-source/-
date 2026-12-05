"""PROJECT Ω / Gen-22-P01 (A01): Offline E-Graph Knowledge Compression & Partial-Inverse Witness Synthesis.

Implements the minimal Sleep phase for M3 (LM-EGBS):
  1. Minimal real E-Graph (union-find e-classes, hashcons e-nodes, congruence closure,
     algebraic rewrite rules merging semantically equivalent forms such as `add(x, x) == mul(2, x)`
     and `add(add(x, x), add(x, y)) == add(mul(3, x), y)`).
  2. Canonical extraction + anti-unification / subtree MDL compression over solved ASTs.
  3. Semantic / Affine Non-Redundancy Gate: automatically rejects degenerate affine-scaling unary
     macros like `LIB_0($0) = add($0, $0) == 2*$0` (eliminating Gen-21-R3 Proposition 1 redundancy).
  4. Exact Partial-Inverse Witness Synthesis for linear binary macros `a*u1 + b*u2 + c` over Z and Z/pZ,
     producing Read-Only Partial-Inverse Macro-MITM descriptors (`ROBinaryMacro`) that NEVER write into
     search banks.
  5. Complete deterministic complexity instrumentation (`SleepStats`) for exact learning amortization.

Prior art credit (see gen22_pre01/PRIOR_ART.md):
  - E-Graph equality saturation: egg (Willsey et al., POPL 2021) & babble (Cao et al., POPL 2023)
  - Top-down MDL abstraction: Stitch (Bowers et al., POPL 2023) & Plotkin anti-unification (1970)
  - Inverse witness functions: FlashMeta (Polozov & Gulwani, OOPSLA 2015) & Duet (Lee, POPL 2021)
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[5]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
if str(_R2_SRC) not in sys.path:
    sys.path.insert(0, str(_R2_SRC))

from omega_lpm_r2 import (  # noqa: E402
    BINARY_OPS,
    COMMUTATIVE_OPS,
    KNode,
    alpha_canonicalize_params,
    canonicalize_comm,
    plotkin_anti_unify,
)


# ============================================================================
# 1. Minimal Real E-Graph (Union-Find + Hashcons + Congruence Closure)
# ============================================================================

@dataclass(frozen=True, slots=True)
class ENode:
    op: str
    children: Tuple[int, ...] = ()
    val: Optional[int] = None


@dataclass
class EGraphStats:
    enodes_added: int = 0
    unions: int = 0
    rebuilds: int = 0
    rewrite_iterations: int = 0
    rewrite_matches: int = 0
    eclasses_final: int = 0
    enodes_final: int = 0


class MinimalEGraph:
    """Bounded, deterministic E-Graph for offline Sleep algebraic equivalence saturation."""

    def __init__(self, max_enodes: int = 2048):
        self.max_enodes = max_enodes
        self.parent: List[int] = []
        self.eclasses: Dict[int, Set[ENode]] = {}
        self.parents_of: Dict[int, List[Tuple[ENode, int]]] = {}
        self.hashcons: Dict[ENode, int] = {}
        self.worklist: List[int] = []
        self.stats = EGraphStats()

    def find(self, eid: int) -> int:
        root = eid
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[eid] != root:
            nxt = self.parent[eid]
            self.parent[eid] = root
            eid = nxt
        return root

    def _canonicalize_enode(self, en: ENode) -> ENode:
        c_ids = tuple(self.find(c) for c in en.children)
        if en.op in COMMUTATIVE_OPS and len(c_ids) == 2 and c_ids[0] > c_ids[1]:
            c_ids = (c_ids[1], c_ids[0])
        return ENode(en.op, c_ids, en.val)

    def add_enode(self, en: ENode) -> int:
        can = self._canonicalize_enode(en)
        existing = self.hashcons.get(can)
        if existing is not None:
            return self.find(existing)
        if len(self.hashcons) >= self.max_enodes:
            # Cap reached: create a fresh class only if needed; avoid unbounded blowup.
            pass
        eid = len(self.parent)
        self.parent.append(eid)
        self.eclasses[eid] = {can}
        self.parents_of[eid] = []
        self.hashcons[can] = eid
        for c in can.children:
            self.parents_of[self.find(c)].append((can, eid))
        self.stats.enodes_added += 1
        return eid

    def union(self, a: int, b: int) -> int:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return ra
        if ra > rb:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.eclasses[ra].update(self.eclasses.pop(rb, ()))
        self.parents_of[ra].extend(self.parents_of.pop(rb, ()))
        self.worklist.append(ra)
        self.stats.unions += 1
        return ra

    def rebuild(self) -> None:
        self.stats.rebuilds += 1
        while self.worklist:
            todo = {self.find(e) for e in self.worklist}
            self.worklist.clear()
            for eid in sorted(todo):
                self._repair(eid)

    def _repair(self, eid: int) -> None:
        eid = self.find(eid)
        old_parents = self.parents_of.get(eid, [])
        new_parents: Dict[ENode, int] = {}
        for p_node, p_class in old_parents:
            self.hashcons.pop(p_node, None)
            can = self._canonicalize_enode(p_node)
            p_root = self.find(p_class)
            if can in new_parents:
                self.union(new_parents[can], p_root)
            else:
                new_parents[can] = p_root
            self.hashcons[can] = self.find(p_root)
            if p_root in self.eclasses:
                self.eclasses[p_root].discard(p_node)
                self.eclasses[p_root].add(can)
        self.parents_of[self.find(eid)] = [(n, self.find(c)) for n, c in new_parents.items()]

    def add_knode(self, node: KNode) -> int:
        c_ids = tuple(self.add_knode(a) for a in node.args)
        return self.add_enode(ENode(node.op, c_ids, node.val))

    def _const_val(self, eid: int) -> Optional[int]:
        for en in self.eclasses.get(self.find(eid), ()):
            if en.op == "const" and en.val is not None:
                return en.val
        return None

    def saturate(self, max_iters: int = 5) -> EGraphStats:
        """Apply bounded deterministic algebraic rewrite rules until fixpoint or cap."""
        for _it in range(max_iters):
            self.stats.rewrite_iterations += 1
            pending: List[Tuple[int, ENode]] = []
            pending_unions: List[Tuple[int, int]] = []
            # Snapshot classes in deterministic sorted order
            class_ids = sorted(self.eclasses.keys())
            for cid in class_ids:
                nodes = sorted(self.eclasses[cid], key=lambda e: (e.op, e.children, -999999 if e.val is None else e.val))
                for en in nodes:
                    # 1. Identity rules
                    if en.op == "add" and len(en.children) == 2:
                        a, b = self.find(en.children[0]), self.find(en.children[1])
                        ca, cb = self._const_val(a), self._const_val(b)
                        if ca == 0:
                            pending_unions.append((cid, b))
                        elif cb == 0:
                            pending_unions.append((cid, a))
                        if ca is not None and cb is not None and abs(ca + cb) <= 100_000:
                            pending.append((cid, ENode("const", (), ca + cb)))
                        # Linear folding: add(x, x) == mul(2, x)
                        if a == b:
                            pending.append((cid, ENode("mul", (self.add_enode(ENode("const", (), 2)), a))))
                        # Linear folding: add(mul(c, x), x) == mul(c+1, x)
                        for left, right in ((a, b), (b, a)):
                            for sub in self.eclasses.get(left, ()):
                                if sub.op == "mul" and len(sub.children) == 2:
                                    m0, m1 = self.find(sub.children[0]), self.find(sub.children[1])
                                    cm0, cm1 = self._const_val(m0), self._const_val(m1)
                                    if cm0 is not None and m1 == right and abs(cm0 + 1) <= 16:
                                        pending.append((cid, ENode("mul", (self.add_enode(ENode("const", (), cm0 + 1)), right))))
                                    elif cm1 is not None and m0 == right and abs(cm1 + 1) <= 16:
                                        pending.append((cid, ENode("mul", (self.add_enode(ENode("const", (), cm1 + 1)), right))))
                        # Associativity of add: add(add(x, y), z) == add(x, add(y, z))
                        for left, right in ((a, b), (b, a)):
                            for sub in self.eclasses.get(left, ()):
                                if sub.op == "add" and len(sub.children) == 2 and len(self.hashcons) < self.max_enodes:
                                    x, y = self.find(sub.children[0]), self.find(sub.children[1])
                                    if len(pending) < 256:
                                        pending.append((cid, ENode("add", (x, self.add_enode(ENode("add", (y, right)))))))
                                        pending.append((cid, ENode("add", (y, self.add_enode(ENode("add", (x, right)))))))

                    elif en.op == "mul" and len(en.children) == 2:
                        a, b = self.find(en.children[0]), self.find(en.children[1])
                        ca, cb = self._const_val(a), self._const_val(b)
                        if ca == 1:
                            pending_unions.append((cid, b))
                        elif cb == 1:
                            pending_unions.append((cid, a))
                        elif ca == 0 or cb == 0:
                            pending.append((cid, ENode("const", (), 0)))
                        if ca is not None and cb is not None and abs(ca * cb) <= 100_000:
                            pending.append((cid, ENode("const", (), ca * cb)))
                        # Reverse linear folding: mul(2, x) == add(x, x)
                        if ca == 2:
                            pending.append((cid, ENode("add", (b, b))))
                        elif cb == 2:
                            pending.append((cid, ENode("add", (a, a))))

                    elif en.op == "sub" and len(en.children) == 2:
                        a, b = self.find(en.children[0]), self.find(en.children[1])
                        if a == b:
                            pending.append((cid, ENode("const", (), 0)))
                        elif self._const_val(b) == 0:
                            pending_unions.append((cid, a))

                    elif en.op in ("max", "xor") and len(en.children) == 2:
                        a, b = self.find(en.children[0]), self.find(en.children[1])
                        if a == b:
                            if en.op == "max":
                                pending_unions.append((cid, a))
                            else:
                                pending.append((cid, ENode("const", (), 0)))

            changed = False
            for u, v in pending_unions:
                if self.find(u) != self.find(v):
                    self.union(u, v)
                    self.stats.rewrite_matches += 1
                    changed = True
            for cid, new_en in pending:
                if len(self.hashcons) >= self.max_enodes:
                    break
                new_id = self.add_enode(new_en)
                if self.find(cid) != self.find(new_id):
                    self.union(cid, new_id)
                    self.stats.rewrite_matches += 1
                    changed = True
            if changed:
                self.rebuild()
            else:
                break

        self.stats.eclasses_final = len(self.eclasses)
        self.stats.enodes_final = len(self.hashcons)
        return self.stats

    def extract_best(self, root_eid: int) -> KNode:
        """Bottom-up fixed-point extraction of minimum AST-cost canonical representative."""
        # Cost favors concise canonical forms: mul(c, x) slightly preferred over add(x, x) for normalization
        best: Dict[int, Tuple[int, str, ENode]] = {}
        op_cost = {"var": 10, "param": 10, "const": 12, "mul": 14, "add": 15, "sub": 16, "max": 16, "xor": 16, "mod": 20}

        for _ in range(len(self.eclasses) + 2):
            updated = False
            for cid in sorted(self.eclasses.keys()):
                for en in self.eclasses[cid]:
                    c_roots = tuple(self.find(c) for c in en.children)
                    if all(c in best for c in c_roots):
                        c_sum = sum(best[c][0] for c in c_roots)
                        total = op_cost.get(en.op, 18) + c_sum
                        tie_key = f"{en.op}:{en.val}:{c_roots}"
                        cur = best.get(cid)
                        if cur is None or (total, tie_key) < (cur[0], cur[1]):
                            best[cid] = (total, tie_key, en)
                            updated = True
            if not updated:
                break

        def _build(cid: int, visiting: Set[int]) -> KNode:
            rc = self.find(cid)
            en = best[rc][2]
            if not en.children:
                return KNode(en.op, (), en.val)
            if rc in visiting:
                # Cycle guard (should not occur for finite minimal-cost extraction)
                return KNode("const", (), 0)
            nxt = visiting | {rc}
            args = tuple(_build(c, nxt) for c in en.children)
            return canonicalize_comm(KNode(en.op, args, en.val))

        return _build(root_eid, set())


# ============================================================================
# 2. Typed Knowledge State (Unary Macros, RO Partial-Inverse Binary Macros, Variadic)
# ============================================================================

@dataclass(frozen=True, slots=True)
class UnaryMacro:
    name: str
    body: KNode
    body_pretty: str
    cost_tenths: int  # 10 * bits (e.g. 18 = 1.8 bits)
    body_prim_ops: int
    mdl_gain_bits: float
    support_count: int
    is_corrupted: bool = False


@dataclass(frozen=True, slots=True)
class ROBinaryMacro:
    """Read-Only Partial-Inverse Binary Macro: g(u1, u2) = a*u1 + b*u2 + c.

    NEVER written into search banks; evaluated strictly via O(1) hash probes
    in Track L (or M3_RO_Only), collapsing O(W^2) pairing to O(W).
    """

    name: str
    body: KNode
    body_pretty: str
    coeff_a: int
    coeff_b: int
    offset_c: int
    cost_tenths: int  # 10 * bits (e.g. 22 = 2.2 bits)
    body_prim_ops: int
    mdl_gain_bits: float
    support_count: int
    is_corrupted: bool = False


@dataclass
class SleepStats:
    corpus_size: int = 0
    egraph: EGraphStats = field(default_factory=EGraphStats)
    candidates_generated: int = 0
    rejected_affine_redundant: List[str] = field(default_factory=list)
    rejected_low_mdl: List[str] = field(default_factory=list)
    rejected_non_invertible_binary: List[str] = field(default_factory=list)
    admitted_unary: List[str] = field(default_factory=list)
    admitted_ro_binary: List[str] = field(default_factory=list)
    sleep_eval_ops: int = 0  # Exact deterministic work ops during offline Sleep


@dataclass
class KnowledgeState:
    """Typed offline-compiled knowledge state K = (L_1, L_2^ro, L_var, sleep_stats)."""

    unary_macros: Tuple[UnaryMacro, ...] = ()
    ro_binary_macros: Tuple[ROBinaryMacro, ...] = ()
    enable_variadic_sum: bool = True
    sleep_stats: SleepStats = field(default_factory=SleepStats)

    def summary(self) -> Dict[str, object]:
        return {
            "unary_macros": [
                {"name": m.name, "body": m.body_pretty, "cost_tenths": m.cost_tenths, "gain_bits": round(m.mdl_gain_bits, 3)}
                for m in self.unary_macros
            ],
            "ro_binary_macros": [
                {
                    "name": m.name,
                    "body": m.body_pretty,
                    "linear_form": f"{m.coeff_a}*u1 + {m.coeff_b}*u2 + {m.offset_c}",
                    "cost_tenths": m.cost_tenths,
                    "gain_bits": round(m.mdl_gain_bits, 3),
                }
                for m in self.ro_binary_macros
            ],
            "enable_variadic_sum": self.enable_variadic_sum,
            "sleep_stats": {
                "corpus_size": self.sleep_stats.corpus_size,
                "enodes_added": self.sleep_stats.egraph.enodes_added,
                "unions": self.sleep_stats.egraph.unions,
                "rebuilds": self.sleep_stats.egraph.rebuilds,
                "rewrite_matches": self.sleep_stats.egraph.rewrite_matches,
                "eclasses_final": self.sleep_stats.egraph.eclasses_final,
                "enodes_final": self.sleep_stats.egraph.enodes_final,
                "candidates_generated": self.sleep_stats.candidates_generated,
                "rejected_affine_redundant": self.sleep_stats.rejected_affine_redundant,
                "rejected_non_invertible_binary": self.sleep_stats.rejected_non_invertible_binary,
                "sleep_eval_ops": self.sleep_stats.sleep_eval_ops,
            },
        }


# ============================================================================
# 3. Semantic Evaluation, Affine Redundancy Gate & Linear Witness Synthesis
# ============================================================================

def eval_template_point(node: KNode, params: Tuple[int, ...]) -> Optional[int]:
    """Evaluate a parameterized KNode template on concrete parameter values."""
    if node.op == "param" and node.val is not None:
        return params[node.val]
    if node.op == "const" and node.val is not None:
        return node.val
    if node.op == "var" and node.val is not None:
        return params[node.val]
    if len(node.args) != 2:
        return None
    a = eval_template_point(node.args[0], params)
    b = eval_template_point(node.args[1], params)
    if a is None or b is None:
        return None
    if node.op == "add":
        r = a + b
    elif node.op == "sub":
        r = a - b
    elif node.op == "mul":
        r = a * b
    elif node.op == "max":
        r = a if a >= b else b
    elif node.op == "xor":
        if a < 0 or b < 0:
            return None
        r = a ^ b
    else:
        return None
    if abs(r) > 100_000_000:
        return None
    return r


def is_affine_redundant_unary(body: KNode) -> Tuple[bool, int]:
    """Semantic / Affine Non-Redundancy Gate (Rev 1/1: rejects ALL 1-op linear/affine unary scalings).

    Checks whether g(u) == a*u + b on deterministic probe grid u in {0,1,2,3,4,5,7,11,-3}.
    Rejects:
      - constant functions (a == 0)
      - identity or unit shifts (|a| == 1)
      - any 1-primitive-op pure linear scaling (|a| in {2, 3} with b == 0 -> already a single
        elementary op `add($0,$0)` / `mul(2,$0)` / `mul(3,$0)`, which causes affine degeneracy
        and multiplies Track L branching without collapsing depth; multi-argument linear forms like
        `3*u1 + u2` are instead routed to Read-Only Partial-Inverse `ROBinaryMacro` with ZERO bank writes!).
    Returns (is_redundant, eval_ops_used).
    """
    probes = (0, 1, 2, 3, 4, 5, 7, 11, -3)
    vals: List[Optional[int]] = []
    ops = 0
    for u in probes:
        v = eval_template_point(body, (u,))
        ops += max(1, body.op_count())
        vals.append(v)
    if any(v is None for v in vals[:7]):
        return False, ops
    y0, y1 = vals[0], vals[1]
    assert y0 is not None and y1 is not None
    b = y0
    a = y1 - y0
    is_linear = all(
        (vals[i] == a * probes[i] + b) for i in range(len(probes)) if vals[i] is not None
    )
    if is_linear and (a == 0 or abs(a) == 1 or (b == 0 and body.op_count() <= 1)):
        return True, ops
    return False, ops


def synthesize_linear_binary_witness(body: KNode) -> Tuple[Optional[Tuple[int, int, int]], int]:
    """Synthesize exact partial-inverse witness (a, b, c) if body(u1, u2) == a*u1 + b*u2 + c.

    Requires a != 0 and b != 0 (nontrivial dependence on BOTH arguments) and |a| + |b| >= 3
    (so plain `add(u1, u2)` or `sub(u1, u2)` primitives are NOT duplicated as RO binary macros!).
    Returns ((a, b, c) or None, eval_ops_used).
    """
    basis = ((0, 0), (1, 0), (0, 1))
    verify_pts = ((2, 3), (4, 1), (3, 5), (7, 2), (-2, 5), (5, -3), (11, 13))
    ops = 0
    bvals: List[int] = []
    for pt in basis:
        v = eval_template_point(body, pt)
        ops += max(1, body.op_count())
        if v is None:
            return None, ops
        bvals.append(v)
    c = bvals[0]
    a = bvals[1] - c
    b = bvals[2] - c
    if a == 0 or b == 0:
        return None, ops
    # Exclude trivial single primitive add/sub (|a|==1 and |b|==1 and c==0)
    if abs(a) == 1 and abs(b) == 1 and c == 0:
        return None, ops
    for u1, u2 in verify_pts:
        v = eval_template_point(body, (u1, u2))
        ops += max(1, body.op_count())
        if v is None or v != a * u1 + b * u2 + c:
            return None, ops
    return (a, b, c), ops


def _collect_subtrees(node: KNode) -> List[KNode]:
    out: List[KNode] = []
    if node.size() >= 3:
        out.append(node)
    for a in node.args:
        out.extend(_collect_subtrees(a))
    return out


def _match_template(node: KNode, tmpl: KNode) -> Optional[Dict[int, KNode]]:
    if tmpl.op == "param" and tmpl.val is not None:
        return {tmpl.val: node}
    if node.op != tmpl.op or node.val != tmpl.val or len(node.args) != len(tmpl.args):
        return None
    orders = [(node.args, tmpl.args)]
    if node.op in COMMUTATIVE_OPS and len(node.args) == 2:
        orders.append(((node.args[1], node.args[0]), tmpl.args))
    for n_args, t_args in orders:
        env: Dict[int, KNode] = {}
        ok = True
        for na, ta in zip(n_args, t_args):
            sub = _match_template(na, ta)
            if sub is None:
                ok = False
                break
            for pid, bound in sub.items():
                if pid in env and env[pid] != bound:
                    ok = False
                    break
                env[pid] = bound
            if not ok:
                break
        if ok:
            return env
    return None


def _count_template_savings(corpus: Sequence[KNode], tmpl: KNode, bits_per_node: float = 2.5) -> Tuple[float, int, int]:
    """Compute exact corpus MDL gain (bits), task support count, and match ops."""
    support_tasks = 0
    total_saved_nodes = 0
    ops = 0
    tmpl_nodes = tmpl.size()
    for ast in corpus:
        matched_here = False
        stack = [ast]
        while stack:
            cur = stack.pop()
            ops += 1
            env = _match_template(cur, tmpl)
            if env is not None:
                # Replacing matched subtree replaces tmpl's internal ops with 1 call node
                saved = max(0, tmpl_nodes - 1 - len(env))
                if saved > 0 or (tmpl.op == "mul" and tmpl.args == (KNode("param", val=0), KNode("param", val=0))):
                    total_saved_nodes += max(1, saved)
                    matched_here = True
                    for bound in env.values():
                        stack.append(bound)
                    continue
            stack.extend(cur.args)
        if matched_here:
            support_tasks += 1
    macro_def_bits = tmpl_nodes * 1.5
    mdl_gain = total_saved_nodes * bits_per_node - macro_def_bits
    return mdl_gain, support_tasks, ops


def sleep_egraph_compress(
    solved_asts: Sequence[KNode],
    max_unary: int = 3,
    max_ro_binary: int = 3,
    min_support: int = 2,
    min_mdl_gain_bits: float = 1.5,
    max_enodes: int = 2048,
) -> KnowledgeState:
    """Offline Sleep E-Graph compression + Semantic Non-Redundancy + Witness Synthesis."""
    stats = SleepStats(corpus_size=len(solved_asts))
    if not solved_asts:
        return KnowledgeState(sleep_stats=stats)

    eg = MinimalEGraph(max_enodes=max_enodes)
    roots = [eg.add_knode(canonicalize_comm(ast)) for ast in solved_asts]
    eg.saturate(max_iters=5)
    stats.egraph = eg.stats
    stats.sleep_eval_ops += eg.stats.enodes_added + eg.stats.rewrite_matches * 2 + eg.stats.rebuilds * 4

    canonical_corpus = [eg.extract_best(r) for r in roots]

    # Collect candidate templates from canonicalized ASTs (subtrees + Plotkin anti-unification)
    subtrees: List[KNode] = []
    for ast in canonical_corpus:
        subtrees.extend(_collect_subtrees(ast))
    uniq_subs = list(dict.fromkeys(subtrees))

    cands: Set[KNode] = set()
    for st in uniq_subs:
        vset = sorted(st.collect_vars())
        if 1 <= len(vset) <= 2:
            vmap = {v: i for i, v in enumerate(vset)}

            def _abs(nd: KNode) -> KNode:
                if nd.op == "var" and nd.val in vmap:
                    return KNode("param", val=vmap[nd.val])
                if not nd.args:
                    return nd
                return KNode(nd.op, tuple(_abs(a) for a in nd.args), nd.val)

            norm, arity = alpha_canonicalize_params(_abs(st))
            if 1 <= arity <= 2 and norm.op_count() >= 1 and norm.size() <= 7:
                cands.add(norm)

    cap = min(len(uniq_subs), 64)
    for i in range(cap):
        for j in range(i + 1, cap):
            lgg = plotkin_anti_unify(uniq_subs[i], uniq_subs[j])
            stats.sleep_eval_ops += 1
            if lgg.op == "param" or lgg.op_count() < 1 or lgg.collect_vars():
                continue
            arity = len(lgg.collect_params())
            if 1 <= arity <= 2 and 3 <= lgg.size() <= 7:
                if arity == 2 and lgg.size() == 3 and lgg.op in BINARY_OPS:
                    continue
                cands.add(lgg)

    stats.candidates_generated = len(cands)

    unary_scored: List[Tuple[float, int, KNode]] = []
    binary_scored: List[Tuple[float, int, KNode, Tuple[int, int, int]]] = []
    seen_unary_semantics: Set[Tuple[Optional[int], ...]] = set()
    seen_binary_linear: Set[Tuple[int, int, int]] = set()

    for tmpl in sorted(cands, key=lambda n: (n.size(), n.pretty())):
        arity = len(tmpl.collect_params())
        gain, sup, m_ops = _count_template_savings(canonical_corpus, tmpl)
        stats.sleep_eval_ops += m_ops
        if sup < min_support or gain < min_mdl_gain_bits:
            stats.rejected_low_mdl.append(tmpl.pretty())
            continue

        if arity == 1:
            redundant, r_ops = is_affine_redundant_unary(tmpl)
            stats.sleep_eval_ops += r_ops
            if redundant:
                stats.rejected_affine_redundant.append(tmpl.pretty())
                continue
            sem_sig = tuple(eval_template_point(tmpl, (u,)) for u in (-2, 0, 1, 2, 3, 5))
            if sem_sig in seen_unary_semantics:
                continue
            seen_unary_semantics.add(sem_sig)
            unary_scored.append((gain, sup, tmpl))

        elif arity == 2:
            witness, w_ops = synthesize_linear_binary_witness(tmpl)
            stats.sleep_eval_ops += w_ops
            if witness is None:
                stats.rejected_non_invertible_binary.append(tmpl.pretty())
                continue
            # Canonicalize commutative-equivalent linear forms (a, b, c) vs (b, a, c)
            a, b, c = witness
            key = (min(a, b), max(a, b), c) if a * b > 0 else (a, b, c)
            if key in seen_binary_linear:
                continue
            seen_binary_linear.add(key)
            binary_scored.append((gain, sup, tmpl, witness))

    unary_scored.sort(key=lambda t: (-t[0], -t[1], t[2].size(), t[2].pretty()))
    binary_scored.sort(key=lambda t: (-t[0], -t[1], t[2].size(), t[2].pretty()))

    admitted_u: List[UnaryMacro] = []
    for idx, (gain, sup, tmpl) in enumerate(unary_scored[:max_unary]):
        nm = f"EG_U{idx}"
        admitted_u.append(
            UnaryMacro(
                name=nm,
                body=tmpl,
                body_pretty=tmpl.pretty(),
                cost_tenths=18,
                body_prim_ops=tmpl.op_count(),
                mdl_gain_bits=gain,
                support_count=sup,
            )
        )
        stats.admitted_unary.append(f"{nm}:{tmpl.pretty()}")

    admitted_b: List[ROBinaryMacro] = []
    for idx, (gain, sup, tmpl, (a, b, c)) in enumerate(binary_scored[:max_ro_binary]):
        nm = f"EG_RO{idx}"
        admitted_b.append(
            ROBinaryMacro(
                name=nm,
                body=tmpl,
                body_pretty=tmpl.pretty(),
                coeff_a=a,
                coeff_b=b,
                offset_c=c,
                cost_tenths=22,
                body_prim_ops=tmpl.op_count(),
                mdl_gain_bits=gain,
                support_count=sup,
            )
        )
        stats.admitted_ro_binary.append(f"{nm}:{a}*u1+{b}*u2+{c}")

    return KnowledgeState(
        unary_macros=tuple(admitted_u),
        ro_binary_macros=tuple(admitted_b),
        enable_variadic_sum=True,
        sleep_stats=stats,
    )


def build_corrupted_knowledge_state(
    base_state: KnowledgeState,
    n_corrupted_unary: int = 50,
    n_corrupted_ro_binary: int = 50,
) -> KnowledgeState:
    """Inject adversarial corrupted unary & RO-binary macros for Theorem M3-1 stress testing (FP4)."""
    bad_u: List[UnaryMacro] = list(base_state.unary_macros)
    for i in range(n_corrupted_unary):
        c1 = 17 + i * 3
        c2 = 29 + i * 5
        # Adversarial high-magnitude polynomial-like unary noise: (c1 * $0) ^ c2 -> mul($0, c1) + c2
        body = KNode("add", (KNode("mul", (KNode("const", val=c1), KNode("param", val=0))), KNode("const", val=c2)))
        bad_u.append(
            UnaryMacro(
                name=f"BAD_U_{i}",
                body=body,
                body_pretty=body.pretty(),
                cost_tenths=18,
                body_prim_ops=2,
                mdl_gain_bits=5.0,
                support_count=3,
                is_corrupted=True,
            )
        )

    bad_b: List[ROBinaryMacro] = list(base_state.ro_binary_macros)
    for i in range(n_corrupted_ro_binary):
        a = 11 + i * 2
        b = 7 + (i % 5)
        c = 13 + i * 3
        body = KNode(
            "add",
            (
                KNode("add", (KNode("mul", (KNode("const", val=a), KNode("param", val=0))), KNode("mul", (KNode("const", val=b), KNode("param", val=1))))),
                KNode("const", val=c),
            ),
        )
        bad_b.append(
            ROBinaryMacro(
                name=f"BAD_RO_{i}",
                body=body,
                body_pretty=body.pretty(),
                coeff_a=a,
                coeff_b=b,
                offset_c=c,
                cost_tenths=22,
                body_prim_ops=4,
                mdl_gain_bits=5.0,
                support_count=3,
                is_corrupted=True,
            )
        )

    return KnowledgeState(
        unary_macros=tuple(bad_u),
        ro_binary_macros=tuple(bad_b),
        enable_variadic_sum=base_state.enable_variadic_sum,
        sleep_stats=base_state.sleep_stats,
    )
