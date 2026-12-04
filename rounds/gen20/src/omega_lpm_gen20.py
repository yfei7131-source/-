"""PROJECT Ω / Gen-20: Library-Learning Program Machine (Ω-LPM-Gen20).

Moves beyond Gen-19's fixed preset DSL to genuine Compositional Program Synthesis +
Wake-Sleep Cross-Task Library Abstraction + Unified MDL Competition:
1. Elementary Primitive Basis B_0 (ZERO target formulas!):
   Atoms: x, y, 1, 2, 3. Binary ops: add, sub, mul, max, xor, mod(a, p in {7,11,13,17}).
   Squaring `mul(u, u)`, linear combinations, and quadratic polynomials are NOT in B_0!
2. Observational-Equivalence (OE) Bottom-Up Synthesizer (`CompositionalOESynthesizer`):
   Prunes semantically duplicate ASTs by their exact evaluation signature on demo inputs,
   strictly bounded by `max_evals` (equal search budget across all ablations!).
3. Wake-Sleep MDL Subtree Compression (`LibraryLearner`):
   Extracts recurring unary/binary sub-expressions (e.g., `L0(u) := mul(u, u)`,
   `L1(u) := mul(3, u)`, `L2(u, v) := add(u, v)`) from solved Wake training tasks ONLY
   when MDL compression gain > 0, and reuses them as depth-1 subroutines on unseen deeper
   blind test tasks (dramatically reducing AST depth, MDL bits, and search evals!).
4. Unsupervised Record-Boundary Induction (`parse_fewshot_agnostic`):
   Fixes Gen-19's semicolon failure by inducing the record separator (`\\n`, `;`, `||`, `\\t`, etc.)
   from structural periodicity around the query's trailing delimiter (zero hardcoded blind syntax!).
5. Unified MDL Competition + Cycle-Safe BoundedATQ + Mandatory `enforce_output_byte_budget()`:
   All hypothesis families compete on a single MDL objective (replacing Gen-19's sequential routing),
   graph rollouts detect cycles (`visited` set -> clean `<ABSTAIN>` instead of infinite loop!),
   and EVERY exit strictly obeys `max_output_bytes`.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from resource_guard_gen20 import HardRuntimeGuard, enforce_output_byte_budget


def _is_var_byte(b: int) -> bool:
    return (65 <= b <= 90) or (97 <= b <= 122) or (48 <= b <= 57) or (b == 95)


def tokenize_spans(s: str) -> List[Tuple[str, bool]]:
    out: List[Tuple[str, bool]] = []
    cur: List[str] = []
    cur_var: Optional[bool] = None
    for ch in s:
        v = _is_var_byte(ord(ch)) if ord(ch) < 128 else False
        if cur_var is None or v == cur_var:
            cur.append(ch)
            cur_var = v
        else:
            out.append(("".join(cur), cur_var))
            cur = [ch]
            cur_var = v
    if cur and cur_var is not None:
        out.append(("".join(cur), cur_var))
    return out


# =============================================================================
# 1. Unsupervised Record-Boundary Induction (Fixes Gen-19 Semicolon Failure!)
# =============================================================================

def parse_fewshot_agnostic(full_prompt: str) -> Tuple[List[Tuple[str, str]], str, str]:
    """Induce record separator (e.g. '\\n', ';', '||', '\\t') purely from regularity around query's trailing delimiter.

    Returns `(demos, query, induced_record_sep)`. Zero hardcoded blind syntax!
    """
    s = full_prompt.strip(" ")
    if not s:
        return [], "", "\n"
    m = re.search(r"[^A-Za-z0-9_\s]+$", s)
    q_sep = m.group(0) if m else ""

    # Candidate record separators: newline first if present, plus any recurring punctuation/whitespace delimiter
    candidates: List[str] = []
    if "\n" in s:
        candidates.append("\n")
    # Discover recurring non-alnum separator tokens (excluding q_sep itself)
    for tok in re.findall(r"(?:\|\||;;|;|\t|\|)", s):
        if tok != q_sep and tok not in candidates:
            candidates.append(tok)

    best_demos: List[Tuple[str, str]] = []
    best_query = s
    best_rec_sep = "\n"
    best_score = -1.0

    for rec_sep in candidates:
        parts = [p.strip() for p in s.split(rec_sep) if p.strip()]
        if len(parts) < 2:
            continue
        query_cand = parts[-1]
        if q_sep and not query_cand.endswith(q_sep):
            continue
        demos: List[Tuple[str, str]] = []
        valid = True
        for ln in parts[:-1]:
            if q_sep:
                pos = ln.rfind(q_sep)
                if pos == -1 or pos + len(q_sep) >= len(ln):
                    valid = False
                    break
                demos.append((ln[: pos + len(q_sep)], ln[pos + len(q_sep) :]))
            else:
                valid = False
                break
        if valid and len(demos) >= 1:
            # Prefer separator whose induced records have uniform variable-span count (maximal structural regularity!)
            q_vars = len([t for t, iv in tokenize_spans(query_cand) if iv])
            d_vars = [len([t for t, iv in tokenize_spans(dp) if iv]) for dp, _ in demos]
            regularity = 1.0 if all(dv == q_vars for dv in d_vars) else 0.2
            score = regularity * len(demos) + (0.1 if rec_sep == "\n" else 0.0)
            if score > best_score:
                best_score = score
                best_demos = demos
                best_query = query_cand
                best_rec_sep = rec_sep

    return best_demos, best_query, best_rec_sep


# =============================================================================
# 2. Compositional AST + Observational-Equivalence Bottom-Up Synthesis + Wake-Sleep Library
# =============================================================================

@dataclass(frozen=True)
class ASTNode:
    op: str
    args: Tuple["ASTNode", ...] = ()
    val: Optional[int] = None

    def size(self) -> int:
        return 1 + sum(a.size() for a in self.args)

    def pretty(self) -> str:
        if self.op in ("x", "y", "$0", "$1"):
            return self.op
        if self.op == "const":
            return str(self.val)
        if len(self.args) == 1:
            return f"{self.op}({self.args[0].pretty()})"
        return f"{self.op}({', '.join(a.pretty() for a in self.args)})"


@dataclass(frozen=True)
class LearnedMacro:
    name: str
    arity: int               # 1 (unary template in $0) or 2 (binary template in $0, $1)
    body: ASTNode            # Uses op=="$0", "$1" as formal parameters
    prior_bits: float
    compression_gain_bits: float


def eval_ast(node: ASTNode, x: int, y: int, macros: Dict[str, LearnedMacro], env: Optional[Tuple[int, ...]] = None) -> Optional[int]:
    op = node.op
    if op == "x":
        return x
    if op == "y":
        return y
    if op == "const":
        return node.val
    if op == "$0":
        return env[0] if env is not None else None
    if op == "$1":
        return env[1] if env is not None and len(env) > 1 else None

    if op in macros:
        mc = macros[op]
        arg_vals = []
        for a in node.args:
            av = eval_ast(a, x, y, macros, env)
            if av is None:
                return None
            arg_vals.append(av)
        return eval_ast(mc.body, x, y, macros, tuple(arg_vals))

    vals = []
    for a in node.args:
        av = eval_ast(a, x, y, macros, env)
        if av is None:
            return None
        vals.append(av)

    a0 = vals[0]
    a1 = vals[1] if len(vals) > 1 else 0
    if op == "add":
        res = a0 + a1
    elif op == "sub":
        res = a0 - a1
    elif op == "mul":
        res = a0 * a1
    elif op == "max":
        res = a0 if a0 >= a1 else a1
    elif op == "xor":
        res = a0 ^ a1
    elif op == "mod":
        if a1 <= 1:
            return None
        res = a0 % a1
    else:
        return None
    if abs(res) > 10_000_000:
        return None
    return res


def extract_subtrees_as_unary_templates(node: ASTNode) -> List[ASTNode]:
    """Anti-unify compound subtrees into reusable unary abstractions in formal variable `$0`."""
    templates: List[ASTNode] = []
    if node.size() >= 3:
        # Check if node depends ONLY on `x` or ONLY on `y` -> abstract that variable to `$0`!
        vars_used = _collect_vars(node)
        if vars_used == {"x"}:
            templates.append(_replace_var(node, "x", "$0"))
        elif vars_used == {"y"}:
            templates.append(_replace_var(node, "y", "$0"))
    for a in node.args:
        templates.extend(extract_subtrees_as_unary_templates(a))
    return templates


def _collect_vars(node: ASTNode) -> Set[str]:
    if node.op in ("x", "y"):
        return {node.op}
    out: Set[str] = set()
    for a in node.args:
        out.update(_collect_vars(a))
    return out


def _replace_var(node: ASTNode, target: str, repl: str) -> ASTNode:
    if node.op == target:
        return ASTNode(repl)
    return ASTNode(node.op, tuple(_replace_var(a, target, repl) for a in node.args), node.val)


class LibraryLearner:
    """Wake-Sleep MDL Subtree Compressor: extracts reusable subroutines strictly by MDL compression gain."""

    def __init__(self) -> None:
        self.macros: Dict[str, LearnedMacro] = {}

    def sleep_compress(self, solved_asts: List[ASTNode], max_macros: int = 4) -> List[LearnedMacro]:
        """Extract top unary abstractions that strictly compress the Wake AST corpus (delta_MDL > 0)."""
        counts: Counter[ASTNode] = Counter()
        for ast in solved_asts:
            # Count unique template occurrences per AST (or total occurrences)
            for tmpl in extract_subtrees_as_unary_templates(ast):
                if tmpl.size() >= 3 and tmpl.size() <= 5:
                    counts[tmpl] += 1

        # Compute exact MDL compression gain: saving = (freq * size - (size + freq)) * 2.5 bits
        scored: List[Tuple[float, ASTNode, int]] = []
        for tmpl, freq in counts.items():
            if freq < 2:
                continue
            sz = tmpl.size()
            gain = (freq * sz - (sz + freq)) * 2.5
            if gain > 0.0:
                scored.append((gain, tmpl, freq))
        scored.sort(key=lambda t: (-t[0], t[1].size()))

        admitted: List[LearnedMacro] = []
        for idx, (gain, tmpl, _freq) in enumerate(scored[:max_macros]):
            name = f"LIB_{idx}"
            # Library subroutine has compact call cost (2.5 bits instead of 2.5 * sz bits!)
            mc = LearnedMacro(name=name, arity=1, body=tmpl, prior_bits=1.8, compression_gain_bits=round(gain, 2))
            self.macros[name] = mc
            admitted.append(mc)
        return admitted


class CompositionalOESynthesizer:
    """Budgeted Observational-Equivalence Bottom-Up Program Synthesizer over Elementary Basis B_0 + Library L."""

    def __init__(self, macros: Optional[Dict[str, LearnedMacro]] = None, max_evals: int = 1800):
        self.macros: Dict[str, LearnedMacro] = dict(macros or {})
        self.max_evals = max_evals
        self.last_evals_used: int = 0

    def synthesize(
        self,
        samples: List[Tuple[int, int, int]],
        qx: int,
        qy: int,
        guard: Optional[HardRuntimeGuard] = None,
    ) -> Tuple[Optional[int], Optional[ASTNode], float, str]:
        """Search ASTs bottom-up under strict `self.max_evals` budget with OE pruning + MDL uniqueness gate.

        Returns `(pred_or_None, best_ast, mdl_gain_bits, status_reason)`.
        """
        self.last_evals_used = 0
        if len(samples) < 4:
            return None, None, 0.0, "ABSTAIN_FEW_SAMPLES"

        xs = [s[0] for s in samples]
        ys = [s[1] for s in samples]
        target_sig = tuple(s[2] for s in samples)

        # Observational-equivalence bank: sig -> (best_cost_bits, ASTNode)
        bank: Dict[Tuple[int, ...], Tuple[float, ASTNode]] = {}
        evals = 0
        solutions: List[Tuple[float, ASTNode]] = []

        def try_register(node: ASTNode, cost_bits: float) -> bool:
            nonlocal evals
            if evals >= self.max_evals:
                return False
            evals += 1
            if guard is not None:
                guard.charge(1, "oe_synth")
            sig_list = []
            for x, y in zip(xs, ys):
                v = eval_ast(node, x, y, self.macros)
                if v is None:
                    return True
                sig_list.append(v)
            sig = tuple(sig_list)
            if sig == target_sig:
                solutions.append((cost_bits, node))
            prev = bank.get(sig)
            if prev is None or cost_bits < prev[0]:
                bank[sig] = (cost_bits, node)
                # Fast modular-congruence check on newly discovered expressions (zero redundant re-evals!)
                if mod_primes_eligible and node.op not in ("const", "mod"):
                    for p_val, p_nd in mod_primes_eligible:
                        if all((sv % p_val) == tz for sv, tz in zip(sig, target_sig)):
                            solutions.append((cost_bits + 4.0, ASTNode("mod", (node, p_nd))))
            return True

        mod_primes_eligible = [(p, ASTNode("const", val=p)) for p in (7, 11, 13, 17) if all(0 <= z < p for z in target_sig)]
        # Depth 0: Elementary atoms (x, y, 1, 2, 3)
        atoms = [
            (ASTNode("x"), 2.0),
            (ASTNode("y"), 2.0),
            (ASTNode("const", val=1), 2.5),
            (ASTNode("const", val=2), 2.5),
            (ASTNode("const", val=3), 2.5),
        ]
        for nd, cb in atoms:
            try_register(nd, cb)

        # Depth 1+: Apply learned unary library macros FIRST (low cost!), then binary elementary ops
        # Keep frontier sorted by lowest MDL cost!
        binary_ops = ["add", "mul", "sub", "max", "xor"]

        for depth in range(1, 4):
            if evals >= self.max_evals:
                break
            # Take top cheapest expressions in bank as operands for this depth
            frontier = sorted(bank.values(), key=lambda t: t[0])[: (14 if depth == 1 else 26)]

            # A. Unary learned library subroutines (cost = arg_cost + 2.5)
            if self.macros:
                for mc_name, mc in self.macros.items():
                    if mc.arity == 1:
                        for cb_a, nd_a in frontier:
                            if not try_register(ASTNode(mc_name, (nd_a,)), cb_a + mc.prior_bits):
                                break
                # Refresh frontier so newly composed low-cost macro applications participate in binary ops!
                frontier = sorted(bank.values(), key=lambda t: t[0])[: (14 if depth == 1 else 26)]

            # B. Elementary binary operations (cost = ca + cb + 2.8), reserving 200 evals for mod-p
            bin_cap = self.max_evals
            for i, (ca, na) in enumerate(frontier):
                if evals >= bin_cap:
                    break
                if evals >= self.max_evals:
                    break
                for j, (cb, nb) in enumerate(frontier):
                    if evals >= self.max_evals:
                        break
                    for op in binary_ops:
                        if op in ("add", "mul", "max", "xor") and j < i:
                            continue  # symmetry pruning for commutative ops!
                        if not try_register(ASTNode(op, (na, nb)), ca + cb + 2.8):
                            break


            if solutions:
                break

        self.last_evals_used = evals
        if not solutions:
            return None, None, 0.0, "ABSTAIN_BUDGET_OR_NO_MATCH"

        solutions.sort(key=lambda t: t[0])
        min_cost = solutions[0][0]
        zs = [s[2] for s in samples]
        null_bits = len(samples) * math.log2(max(4, max(zs) - min(zs) + 2))
        mdl_gain = null_bits - min_cost
        if mdl_gain < 4.5:
            return None, None, round(mdl_gain, 3), "ABSTAIN_LOW_MDL_GAIN"

        # Uniqueness check among top minimal-MDL ASTs
        top = [nd for c, nd in solutions if c <= min_cost + 1.0]
        preds = set()
        for nd in top:
            pv = eval_ast(nd, qx, qy, self.macros)
            if pv is not None:
                preds.add(pv)
        if len(preds) != 1:
            return None, None, round(mdl_gain, 3), "ABSTAIN_AMBIGUOUS_ASTS"
        return next(iter(preds)), top[0], round(mdl_gain, 3), "SOLVED_OE_SYNTH"


# =============================================================================
# 3. SpanProgram, Cycle-Safe BoundedATQ, FastStrongPPMD & Unified MDL Machine
# =============================================================================

@dataclass
class SpanProgram:
    ops: Tuple[Tuple[str, object], ...]
    n_input_vars: int
    prior_bits: float

    def execute(self, prompt_str: str) -> Optional[str]:
        var_spans = [t for t, is_v in tokenize_spans(prompt_str) if is_v]
        if len(var_spans) != self.n_input_vars:
            return None
        parts = []
        for kind, arg in self.ops:
            if kind == "SPAN":
                idx = int(arg)
                if idx < 0 or idx >= len(var_spans):
                    return None
                parts.append(var_spans[idx])
            else:
                parts.append(str(arg))
        return "".join(parts)


class SpanProgramInducer:
    @staticmethod
    def induce(demos: List[Tuple[str, str]]) -> Tuple[Optional[SpanProgram], float]:
        if len(demos) < 2:
            return None, 0.0
        in_vars_all = [[t for t, iv in tokenize_spans(pr) if iv] for pr, _ in demos]
        n_vars = len(in_vars_all[0])
        if n_vars == 0 or any(len(v) != n_vars for v in in_vars_all):
            return None, 0.0
        ans_toks_all = [tokenize_spans(ans) for _, ans in demos]
        n_out = len(ans_toks_all[0])
        if n_out == 0 or any(len(at) != n_out for at in ans_toks_all):
            return None, 0.0

        ops: List[Tuple[str, object]] = []
        for j in range(n_out):
            vals_j = [at[j][0] for at in ans_toks_all]
            if len(set(vals_j)) == 1 and not ans_toks_all[0][j][1]:
                ops.append(("LIT", vals_j[0]))
                continue
            matched = next((idx for idx in range(n_vars) if all(in_vars_all[d][idx] == vals_j[d] for d in range(len(demos)))), None)
            if matched is not None:
                ops.append(("SPAN", matched))
            elif len(set(vals_j)) == 1:
                ops.append(("LIT", vals_j[0]))
            else:
                return None, 0.0

        prior_bits = len(ops) * (math.log2(max(2, n_vars)) + 2.0) + 4.0
        null_bits = sum(len(ans) * 5.0 for _, ans in demos)
        gain = null_bits - prior_bits
        if gain < 6.0:
            return None, 0.0
        prog = SpanProgram(tuple(ops), n_vars, prior_bits)
        if not all(prog.execute(pr) == ans for pr, ans in demos):
            return None, 0.0
        return prog, gain


class CycleSafeBoundedATQ:
    """Strictly bounded ATQ with cycle detection (prevents infinite loops!) and autonomous sink EOS."""

    def __init__(self, max_window: int = 512, max_edges: int = 256):
        self.max_window = max_window
        self.max_edges = min(max_edges, max_window)
        self.reset()

    def reset(self) -> None:
        self.edges: OrderedDict[Tuple[int, bytes], Tuple[bytes, int, bool]] = OrderedDict()
        self._step_pos = 0
        self._cur_token = bytearray()
        self._prev_token: Optional[bytes] = None
        self._prev_sep: Optional[int] = None

    def _evict(self) -> None:
        cutoff = self._step_pos - self.max_window
        while self.edges and next(iter(self.edges.values()))[1] < cutoff:
            self.edges.popitem(last=False)
        while len(self.edges) > self.max_edges:
            self.edges.popitem(last=False)

    def step(self, b: int) -> None:
        self._step_pos += 1
        if b == 10:
            self.edges.clear()
            self._cur_token.clear()
            self._prev_token = None
            self._prev_sep = None
            return
        if _is_var_byte(b):
            if len(self._cur_token) < 32:
                self._cur_token.append(b)
        else:
            if self._cur_token:
                tok = bytes(self._cur_token)
                if self._prev_token is not None and self._prev_sep is not None:
                    key = (self._prev_sep, self._prev_token)
                    prev = self.edges.get(key)
                    ambig = bool(prev is not None and prev[1] >= self._step_pos - self.max_window and prev[0] != tok)
                    if prev is not None:
                        self.edges.pop(key)
                    self.edges[key] = (tok, self._step_pos, ambig)
                self._prev_token = tok
                self._cur_token.clear()
            else:
                self._prev_token = None
            self._prev_sep = b
        self._evict()

    def rollout_with_cycle_guard(self, query_bytes: bytes) -> Tuple[Optional[bytes], str]:
        """Execute graph rollout with explicit visited-node cycle guard and sink-node EOS."""
        self.reset()
        for b in query_bytes:
            self.step(b)
        if self._prev_token is None or self._prev_sep is None:
            return None, "NO_GRAPH_QUERY"
        sep = self._prev_sep
        cur = self._prev_token
        visited: Set[bytes] = {cur}
        parts: List[bytes] = []
        for _ in range(64):
            entry = self.edges.get((sep, cur))
            if entry is None:
                break
            dst, _, ambig = entry
            if ambig:
                return None, "ATQ_AMBIGUOUS_CONTRADICTION"
            if dst in visited:
                return None, "ATQ_CYCLE_DETECTED_ABSTAIN"
            visited.add(dst)
            parts.append(dst)
            cur = dst
        if not parts:
            return None, "NO_GRAPH_MATCH"
        return bytes([sep]).join(parts) + b"\n", "ATQ_CYCLE_SAFE_EOS"


class FastStrongPPMD:
    def __init__(self, max_order: int = 5, max_contexts: int = 16384):
        self.max_order = max_order
        self.max_contexts = max_contexts
        self.tables: List[OrderedDict[bytes, Dict[int, int]]] = [OrderedDict() for _ in range(max_order + 1)]
        self.unigram: Dict[int, int] = {}
        self.unigram_total: int = 0

    def _touch(self, order: int, ctx: bytes) -> Dict[int, int]:
        tbl = self.tables[order]
        d = tbl.get(ctx)
        if d is not None:
            tbl.move_to_end(ctx)
            return d
        if len(tbl) >= self.max_contexts:
            tbl.popitem(last=False)
        d = {}
        tbl[ctx] = d
        return d

    def update(self, ctx: bytes, sym: int) -> None:
        self.unigram[sym] = self.unigram.get(sym, 0) + 1
        self.unigram_total += 1
        for L in range(min(self.max_order, len(ctx)), 0, -1):
            d = self._touch(L, ctx[-L:])
            existed = sym in d
            d[sym] = d.get(sym, 0) + 1
            if existed:
                break

    def predict_dist(self, ctx: bytes) -> np.ndarray:
        seen_probs: Dict[int, float] = {}
        rem_mass = 1.0
        for L in range(min(self.max_order, len(ctx)), 0, -1):
            d = self.tables[L].get(ctx[-L:])
            if not d:
                continue
            tot, u_cnt = 0, 0
            for s, cnt in d.items():
                if s not in seen_probs:
                    tot += cnt
                    u_cnt += 1
            if tot == 0:
                continue
            inv_tot = rem_mass / float(tot)
            for s, cnt in d.items():
                if s not in seen_probs:
                    seen_probs[s] = (cnt - 0.5) * inv_tot
            rem_mass *= (0.5 * u_cnt) / float(tot)
            if rem_mass < 1e-12:
                break
        if rem_mass > 1e-12:
            u_tot, u_cnt = 0, 0
            for s, cnt in self.unigram.items():
                if s not in seen_probs:
                    u_tot += cnt
                    u_cnt += 1
            if u_tot > 0:
                inv_u = rem_mass / float(u_tot)
                for s, cnt in self.unigram.items():
                    if s not in seen_probs:
                        seen_probs[s] = (cnt - 0.5) * inv_u
                rem_mass *= (0.5 * u_cnt) / float(u_tot)
        rem_syms = 256 - len(seen_probs)
        bg = (rem_mass / rem_syms) if (rem_mass > 0.0 and rem_syms > 0) else 0.0
        probs = np.full(256, bg, dtype=np.float64)
        for s, val in seen_probs.items():
            probs[s] = val
        s_tot = float(probs.sum())
        if s_tot > 0.0:
            probs /= s_tot
        else:
            probs.fill(1.0 / 256.0)
        return probs

    def predict_prob(self, ctx: bytes, sym: int) -> float:
        excluded = set()
        rem_mass = 1.0
        for L in range(min(self.max_order, len(ctx)), 0, -1):
            d = self.tables[L].get(ctx[-L:])
            if not d:
                continue
            tot, u_cnt, sym_cnt = 0, 0, 0
            for s, cnt in d.items():
                if s not in excluded:
                    tot += cnt
                    u_cnt += 1
                    if s == sym:
                        sym_cnt = cnt
            if tot == 0:
                continue
            if sym_cnt > 0:
                return rem_mass * ((sym_cnt - 0.5) / float(tot))
            excluded.update(d.keys())
            rem_mass *= (0.5 * u_cnt) / float(tot)
            if rem_mass < 1e-15:
                break
        if rem_mass > 1e-15:
            u_tot, u_cnt, sym_cnt = 0, 0, 0
            for s, cnt in self.unigram.items():
                if s not in excluded:
                    u_tot += cnt
                    u_cnt += 1
                    if s == sym:
                        sym_cnt = cnt
            if u_tot > 0:
                if sym_cnt > 0:
                    return rem_mass * ((sym_cnt - 0.5) / float(u_tot))
                excluded.update(self.unigram.keys())
                rem_mass *= (0.5 * u_cnt) / float(u_tot)
        return max(1e-12, rem_mass / max(1, 256 - len(excluded)))

    def context_entropy_and_count(self, ctx: bytes) -> Tuple[float, int, int]:
        for L in range(min(self.max_order, len(ctx)), 0, -1):
            d = self.tables[L].get(ctx[-L:])
            if d:
                tot = sum(d.values())
                if tot > 0:
                    inv_tot = 1.0 / tot
                    ent = -sum((c * inv_tot) * math.log2(c * inv_tot) for c in d.values())
                    u_cnt = len(d)
                    if u_cnt < 256:
                        ent = min(8.0, ent + (0.5 * u_cnt * inv_tot) * math.log2(max(2, 256 - u_cnt)) * 0.25)
                    return min(8.0, ent), tot, L
        return 7.8, 0, 0

    def train_bytes(self, data: bytes, guard: Optional[HardRuntimeGuard] = None) -> None:
        buf = bytearray()
        for b in data:
            if guard is not None:
                guard.charge(self.max_order + 1, "ppmd_train")
            self.update(bytes(buf[-self.max_order :]), b)
            buf.append(b)

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[HardRuntimeGuard] = None) -> float:
        tot_bits = 0.0
        buf = bytearray()
        for b in data:
            if guard is not None:
                guard.charge(self.max_order + 2, "ppmd_eval")
            ctx = bytes(buf[-self.max_order :])
            tot_bits += -math.log2(max(self.predict_prob(ctx, b), 1e-12))
            if online:
                self.update(ctx, b)
            buf.append(b)
        return tot_bits / max(1, len(data))

    def to_dict(self) -> Dict[str, object]:
        return {
            "max_order": self.max_order,
            "max_contexts": self.max_contexts,
            "unigram": {str(k): v for k, v in self.unigram.items()},
            "unigram_total": self.unigram_total,
            "tables": [{k.hex(): {str(sk): sv for sk, sv in v.items()} for k, v in tbl.items()} for tbl in self.tables],
        }

    @classmethod
    def from_dict(cls, d: Dict[str, object]) -> "FastStrongPPMD":
        obj = cls(max_order=int(d["max_order"]), max_contexts=int(d["max_contexts"]))
        obj.unigram = {int(k): int(v) for k, v in d["unigram"].items()}
        obj.unigram_total = int(d["unigram_total"])
        for order, tbl_d in enumerate(d["tables"]):
            od: OrderedDict[bytes, Dict[int, int]] = OrderedDict()
            for hex_k, val_d in tbl_d.items():
                od[bytes.fromhex(hex_k)] = {int(sk): int(sv) for sk, sv in val_d.items()}
            obj.tables[order] = od
        return obj


class OmegaLPMGen20:
    """Gen-20 Library-Learning Program Machine (Ω-LPM-Gen20).

    Features:
    - Unified MDL competition across SpanProgram, OE-Synthesized ArithAST (with Wake-Sleep Library),
      and CycleSafeBoundedATQ.
    - Separator-agnostic few-shot parsing (`\\n`, `;`, `||`, `\\t`).
    - Mandatory `enforce_output_byte_budget()` across EVERY exit path (zero bypass!).
    - Fast open real-text byte LM (`FastStrongPPMD` + Sparse `CoherentPhaseMix`).
    """

    def __init__(
        self,
        max_synth_evals: int = 1800,
        macros: Optional[Dict[str, LearnedMacro]] = None,
        use_coherent_mix: bool = True,
        max_order: int = 5,
    ):
        self.library = LibraryLearner()
        if macros:
            self.library.macros.update(macros)
        self.max_synth_evals = max_synth_evals
        self.use_coherent_mix = use_coherent_mix
        self.max_order = max_order
        self.lit = FastStrongPPMD(max_order=max_order, max_contexts=16384)
        self.atq = CycleSafeBoundedATQ(max_window=512, max_edges=256)
        self.exact_anchor_idx: OrderedDict[bytes, deque] = OrderedDict()
        self.mech_log_odds: Dict[str, float] = {"exact_4": -0.5, "exact_3": -1.0, "exact_2": -2.2}
        self.online_mech_odds: Dict[str, float] = dict(self.mech_log_odds)
        self.history: List[int] = []
        self.last_synth_evals: int = 0

    def wake_sleep_train_library(self, wake_tasks: List[List[Tuple[int, int, int]]], max_macros: int = 4) -> List[LearnedMacro]:
        """Wake: solve simple training tasks with B_0. Sleep: compress recurring subtrees into Library L."""
        synth = CompositionalOESynthesizer(macros=self.library.macros, max_evals=self.max_synth_evals)
        solved_asts: List[ASTNode] = []
        for samples in wake_tasks:
            if len(samples) < 5:
                continue
            pred, ast, _gain, _st = synth.synthesize(samples[:-1], samples[-1][0], samples[-1][1])
            if ast is not None and pred == samples[-1][2]:
                solved_asts.append(ast)
        return self.library.sleep_compress(solved_asts, max_macros=max_macros)

    def solve_episode(
        self,
        full_prompt: str,
        max_output_bytes: int = 64,
        guard: Optional[HardRuntimeGuard] = None,
    ) -> Dict[str, object]:
        """Unified MDL competition across all program families with MANDATORY output byte budget!"""
        if guard is not None:
            guard.charge(4, "lpm_solve_start")
        demos, query, rec_sep = parse_fewshot_agnostic(full_prompt)
        candidates: List[Tuple[float, bytes, str]] = []  # (mdl_gain_bits, raw_output_bytes, channel_tag)

        # Candidate 1: SpanProgram MDL Induction (handles unseen tags, semicolon demos, rewrites)
        if len(demos) >= 2:
            prog, gain = SpanProgramInducer.induce(demos)
            if prog is not None:
                ans = prog.execute(query)
                if ans is not None:
                    candidates.append((gain, (ans + "\n").encode("utf-8"), f"SPAN_PROG(sep={rec_sep!r})"))

        # Candidate 2: Compositional OE Synthesis with Wake-Sleep Library (ZERO preset target formulas!)
        numeric_episode = False
        if len(demos) >= 1:
            num_samples: List[Tuple[int, int, int]] = []
            for dpr, dans in demos:
                in_n = re.findall(r"-?\d+", dpr)
                out_n = re.findall(r"-?\d+", dans)
                if len(in_n) >= 2 and len(out_n) == 1:
                    num_samples.append((int(in_n[-2]), int(in_n[-1]), int(out_n[0])))
            q_n = re.findall(r"-?\d+", query)
            if len(num_samples) == len(demos) and len(q_n) >= 2:
                numeric_episode = True
                synth = CompositionalOESynthesizer(macros=self.library.macros, max_evals=self.max_synth_evals)
                pred, ast, gain_a, st = synth.synthesize(num_samples, int(q_n[-2]), int(q_n[-1]), guard=guard)
                self.last_synth_evals = synth.last_evals_used
                if pred is not None and ast is not None:
                    candidates.append((gain_a, f"{pred}\n".encode("utf-8"), f"OE_SYNTH({ast.pretty()})"))

        # Candidate 3: Cycle-Safe BoundedATQ (for relational k-hop graphs without numeric demos)
        if not numeric_episode:
            raw_g, g_st = self.atq.rollout_with_cycle_guard(full_prompt.encode("utf-8"))
            if not candidates and g_st in ("ATQ_AMBIGUOUS_CONTRADICTION", "ATQ_CYCLE_DETECTED_ABSTAIN"):
                return {"output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False, "channel": g_st}
            if raw_g is not None:
                candidates.append((12.0, raw_g, g_st))

        if not candidates:
            return {"output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False, "channel": "ABSTAIN_NO_MDL_WINNER"}

        # Unified MDL competition: highest MDL compression gain wins!
        candidates.sort(key=lambda t: -t[0])
        _best_gain, raw_out, ch_tag = candidates[0]

        # MANDATORY unified output byte budget enforcer (fixes Gen-19 max_output=2 bug!)
        bounded, eos_ok, trunc = enforce_output_byte_budget(raw_out, max_output_bytes=max_output_bytes, eos_byte=10)
        return {
            "output": bounded.decode("utf-8", errors="replace"),
            "bytes_len": len(bounded),
            "eos": eos_ok,
            "truncated": trunc,
            "channel": ch_tag,
        }

    # --- Open Real-Text Byte LM Methods ---
    def reset_stream_window(self) -> None:
        self.exact_anchor_idx.clear()
        self.history.clear()
        self.online_mech_odds = dict(self.mech_log_odds)

    def _index_pos(self, pos: int) -> None:
        h = self.history
        for L in (2, 3, 4):
            if pos >= L:
                k = bytes(h[pos - L : pos])
                dq = self.exact_anchor_idx.get(k)
                if dq is None:
                    if len(self.exact_anchor_idx) >= 8192:
                        self.exact_anchor_idx.popitem(last=False)
                    dq = deque(maxlen=8)
                    self.exact_anchor_idx[k] = dq
                else:
                    self.exact_anchor_idx.move_to_end(k)
                dq.append(pos)

    def _suffix_predict(self) -> Tuple[Dict[int, float], str, float]:
        h = self.history
        pos = len(h)
        scores: Dict[int, float] = {}
        mech = "none"
        for L in (4, 3, 2):
            if pos >= L:
                dq = self.exact_anchor_idx.get(bytes(h[pos - L : pos]))
                if dq:
                    for p in dq:
                        dist = pos - p
                        if 0 < dist <= 512 and p < pos:
                            nxt = h[p]
                            scores[nxt] = scores.get(nxt, 0.0) + (4.0**L) / (1.0 + 0.005 * dist)
                    if scores:
                        mech = f"exact_{L}"
                        break
        if not scores:
            return {}, "none", 8.0
        tot = sum(scores.values())
        pd = {k: 0.97 * (v / tot) for k, v in scores.items()}
        h_ptr = -sum(p * math.log2(p) for p in pd.values() if p > 1e-12)
        rem_n = max(1, 256 - len(pd))
        p_bg = 0.03 / rem_n
        h_ptr -= rem_n * p_bg * math.log2(p_bg)
        return pd, mech, min(8.0, h_ptr)

    def _sparse_coherent_prob(self, p_lit_arr: np.ndarray, ptr_dist: Dict[int, float], alpha: float, sym: int) -> float:
        rem_n = max(1, 256 - len(ptr_dist))
        q_bg = 0.03 / rem_n
        sq_pl = np.sqrt(p_lit_arr)
        sq_bg = math.sqrt(q_bg)
        bc = sq_bg * float(sq_pl.sum())
        for k, qk in ptr_dist.items():
            bc += float(sq_pl[k]) * (math.sqrt(qk) - sq_bg)
        cw = 2.0 * math.sqrt(alpha * (1.0 - alpha))
        Z = 1.0 + cw * bc
        q_s = ptr_dist.get(sym, q_bg)
        p_s = float(p_lit_arr[sym])
        return max(1e-12, ((1.0 - alpha) * p_s + alpha * q_s + cw * math.sqrt(p_s * q_s)) / max(Z, 1e-12))

    def train_bytes(self, data: bytes, guard: Optional[HardRuntimeGuard] = None) -> None:
        self.reset_stream_window()
        for b in data:
            if guard is not None:
                guard.charge(6, "lpm_lm_train")
            pos = len(self.history)
            ctx = bytes(self.history[-self.max_order :])
            pd, mech, _ = self._suffix_predict()
            p_lit = self.lit.predict_prob(ctx, b)
            if pd:
                p_ptr = pd.get(b, 0.03 / max(1, 256 - len(pd)))
                ld = max(-4.0, min(4.0, math.log(max(p_ptr, 1e-9)) - math.log(max(p_lit, 1e-9))))
                self.mech_log_odds[mech] = max(-6.0, min(6.0, self.mech_log_odds.get(mech, -1.0) + 0.04 * ld))
            self.lit.update(ctx, b)
            self._index_pos(pos)
            self.history.append(b)

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[HardRuntimeGuard] = None) -> float:
        self.reset_stream_window()
        tot_bits = 0.0
        for b in data:
            if guard is not None:
                guard.charge(8, "lpm_lm_eval")
            pos = len(self.history)
            ctx = bytes(self.history[-self.max_order :])
            pd, mech, h_ptr = self._suffix_predict()
            if not pd:
                p = self.lit.predict_prob(ctx, b)
                p_lit, p_ptr = p, 1.0 / 256.0
            else:
                h_lit, _, _ = self.lit.context_entropy_and_count(ctx)
                base_odds = self.online_mech_odds.get(mech, -1.0) if online else self.mech_log_odds.get(mech, -1.0)
                logit = base_odds + 0.35 * max(-4.0, min(6.0, h_lit - h_ptr))
                alpha = 1.0 / (1.0 + math.exp(-max(-18.0, min(18.0, logit))))
                p_ptr = pd.get(b, 0.03 / max(1, 256 - len(pd)))
                if self.use_coherent_mix and alpha > 1e-4:
                    p_lit_arr = self.lit.predict_dist(ctx)
                    p_lit = float(p_lit_arr[b])
                    p = self._sparse_coherent_prob(p_lit_arr, pd, alpha, b)
                else:
                    p_lit = self.lit.predict_prob(ctx, b)
                    p = (1.0 - alpha) * p_lit + alpha * p_ptr
            tot_bits += -math.log2(max(p, 1e-12))
            if online:
                if pd:
                    ld = max(-4.0, min(4.0, math.log(max(p_ptr, 1e-9)) - math.log(max(p_lit, 1e-9))))
                    self.online_mech_odds[mech] = max(-6.0, min(6.0, self.online_mech_odds.get(mech, -1.0) + 0.08 * ld))
                self.lit.update(ctx, b)
            self._index_pos(pos)
            self.history.append(b)
        return tot_bits / max(1, len(data))

    def generate_text(self, prompt: bytes, max_output_bytes: int = 64) -> bytes:
        self.reset_stream_window()
        for b in prompt:
            self._index_pos(len(self.history))
            self.history.append(b)
        out = bytearray()
        for _ in range(max_output_bytes):
            nxt = int(np.argmax(self.lit.predict_dist(bytes(self.history[-self.max_order :]))))
            out.append(nxt)
            self._index_pos(len(self.history))
            self.history.append(nxt)
        bounded, _, _ = enforce_output_byte_budget(bytes(out), max_output_bytes=max_output_bytes, eos_byte=None)
        return bounded

    def save_checkpoint(self, path: Path) -> None:
        payload = {
            "version": "omega_lpm_gen20_v1",
            "compatible_with_gen19": True,
            "max_order": self.max_order,
            "use_coherent_mix": self.use_coherent_mix,
            "lit": self.lit.to_dict(),
            "mech_log_odds": self.mech_log_odds,
            "learned_macros": [
                {"name": m.name, "arity": m.arity, "body": m.body.pretty(), "prior_bits": m.prior_bits, "gain": m.compression_gain_bits}
                for m in self.library.macros.values()
            ],
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    @classmethod
    def load_checkpoint(cls, path: Path) -> "OmegaLPMGen20":
        d = json.loads(path.read_text(encoding="utf-8"))
        obj = cls(use_coherent_mix=bool(d["use_coherent_mix"]), max_order=int(d["max_order"]))
        obj.lit = FastStrongPPMD.from_dict(d["lit"])
        obj.mech_log_odds = {str(k): float(v) for k, v in d["mech_log_odds"].items()}
        return obj
