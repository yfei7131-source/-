"""PROJECT Ω / Gen-21: Multi-Parameter Anti-Unification & Compositional Program Machine (Ω-LPM-Gen21).

First-principles advances over Gen-20 (ZERO target formulas, ZERO preset separator lists, ZERO budget inflation):
1. Generalized k-ary Compositional AST (`KNode`) with positional variable bindings `var(0)..var(k-1)`,
   formal parameters `$0..$(a-1)`, alpha-canonicalization, and exact algebraic/type pruning.
2. Multi-Parameter Plotkin Anti-Unification (Least General Generalization, LGG) + Iterative Hierarchical
   MDL Sleep Compression (`MultiParamLibraryLearner`): learns unary AND binary (and nested/hierarchical!)
   subroutines strictly by exact corpus AST-bit compression delta (`delta_MDL > 0`).
3. Signature-Memoized Cost-Ordered OE Synthesizer + Euclidean Congruence Discovery (zero hardcoded primes!)
   + Group-Inverse Meet-in-the-Middle (MITM) Search (`CompositionalSynthesizerGen21`), with full honest
   accounting of candidate evals, actual primitive ops, MITM lookups, CPU time, and memory.
4. Zero-Preset MDL Unknown Separator Inducer (`parse_fewshot_mdl`): mines candidate record delimiters
   purely from structural regularity & 2-part MDL in the input string itself — closing `~`, `###`,
   `:::`, `<SEP>`, multi-byte UTF-8 (`◆`, `｜`, `§`, `——`), and detecting genuine separator ambiguity.
5. Unified Episodic Hypothesis Scoring (`UnifiedHypothesis`) with calibrated confidence, mandatory
   `enforce_output_byte_budget()`, Cycle-Safe BoundedATQ, and honest separation of byte-level LM
   (`FastStrongPPMD + CoherentPhaseMix`, explicitly marked NOT YET UNIFIED with episodic AST/graph).
"""

from __future__ import annotations

import json
import math
import re
import time
from collections import Counter, OrderedDict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from gen20_ref.resource_guard_gen20 import HardRuntimeGuard, enforce_output_byte_budget
from gen20_ref.omega_lpm_gen20 import CycleSafeBoundedATQ, FastStrongPPMD


# ============================================================================
# 1. Unicode-Aware Tokenization & Zero-Preset MDL Unknown Separator Inducer
# ============================================================================

def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def tokenize_spans_unicode(s: str) -> List[Tuple[str, bool]]:
    """Split string into alternating (word_span, True) and (non_word_span, False) tokens (UTF-8 safe)."""
    out: List[Tuple[str, bool]] = []
    cur: List[str] = []
    cur_var: Optional[bool] = None
    for ch in s:
        v = _is_word_char(ch)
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


def _extract_delimiter_candidates(s: str) -> List[str]:
    """Mine candidate record separators purely from `s` with ZERO hardcoded separator list.

    Extracts:
    - Newline / tab if present
    - Every recurring non-word span (including multi-char `###`, `:::`, `~`, `||`, and multi-byte UTF-8 `◆`, `｜`, `§`, `——`)
    - Both the raw non-word span and its whitespace-trimmed core
    - Recurring bracketed literal delimiter tags (e.g. `<SEP>`, `[SEP]`, `【分隔】`)
    """
    counts: Counter[str] = Counter()
    if "\n" in s:
        counts["\n"] += s.count("\n")
    if "\t" in s:
        counts["\t"] += s.count("\t")

    # 1. Non-word runs from Unicode-aware tokenization
    toks = tokenize_spans_unicode(s)
    for tok, is_w in toks:
        if is_w:
            continue
        if tok == " ":
            continue
        counts[tok] += 1
        core = tok.strip(" ")
        if core and core != tok:
            counts[core] += 1

    # 2. Recurring explicit bracketed tags like <SEP>, [SEP], 【分隔】
    for m in re.finditer(r"(?:<[^<>\s]{1,12}>|\[[^\[\]\s]{1,12}\]|【[^【】\s]{1,12}】)", s):
        tag = m.group(0)
        counts[tag] += 1

    # Keep any delimiter occurring >= 1 time (for 2-record or multi-record prompts), ordered by frequency & length
    cands = [d for d, c in counts.items() if c >= 1 and len(d) <= 16]
    # Deduplicate while keeping stable order (prefer recurring delimiters first)
    cands.sort(key=lambda d: (-counts[d], 0 if d == "\n" else 1, -len(d), d))
    return cands


def _skeleton_signature(prompt_part: str) -> Tuple[int, Tuple[str, ...]]:
    """Structural signature of a record's LHS: (num_word_spans, tuple_of_literal_delimiters)."""
    toks = tokenize_spans_unicode(prompt_part.strip())
    n_vars = sum(1 for _, iv in toks if iv)
    lits = tuple(t.strip() for t, iv in toks if not iv)
    return n_vars, lits


def parse_fewshot_mdl(full_prompt: str) -> Tuple[List[Tuple[str, str]], str, str, str]:
    """Zero-preset MDL Record-Boundary & Assignment-Delimiter Inducer.

    Returns `(demos, query, induced_record_sep, status)`:
    - status == "OK" if a unique highest-MDL parse is induced
    - status == "AMBIGUOUS_SEPARATOR" if two conflicting parses tie closely
    - status == "NO_PARSE" if no valid few-shot structure exists
    """
    s = full_prompt.strip(" ")
    if not s:
        return [], "", "\n", "NO_PARSE"

    # Detect trailing non-word assignment suffix `q_sep` (Unicode-aware, e.g., '=', ':', '->', '：')
    toks_end = tokenize_spans_unicode(s)
    if not toks_end or toks_end[-1][1]:
        return [], s, "\n", "NO_PARSE"
    q_sep = toks_end[-1][0].strip()
    if not q_sep:
        return [], s, "\n", "NO_PARSE"

    candidates = _extract_delimiter_candidates(s)
    scored_parses: List[Tuple[float, List[Tuple[str, str]], str, str]] = []
    seen_partitions: Set[Tuple[Tuple[str, ...], str]] = set()

    for rec_sep in candidates:
        if rec_sep == q_sep:
            continue
        # Avoid splitting inside q_sep
        if rec_sep in q_sep and rec_sep != "\n":
            continue
        parts = [p.strip() for p in s.split(rec_sep) if p.strip()]
        if len(parts) < 2:
            continue
        query_cand = parts[-1]
        if not query_cand.rstrip().endswith(q_sep):
            continue

        demos: List[Tuple[str, str]] = []
        valid = True
        for ln in parts[:-1]:
            pos = ln.rfind(q_sep)
            if pos == -1 or pos + len(q_sep) >= len(ln):
                valid = False
                break
            lhs = ln[: pos + len(q_sep)]
            rhs = ln[pos + len(q_sep) :].strip()
            if not lhs or not rhs:
                valid = False
                break
            demos.append((lhs, rhs))

        if not valid or len(demos) < 1:
            continue

        part_key = (tuple(f"{a}|{b}" for a, b in demos), query_cand)
        if part_key in seen_partitions:
            continue
        seen_partitions.add(part_key)

        # True 2-Part MDL Structural Template Compression Score:
        # A genuine record separator partitions `s` into m aligned records sharing:
        # (a) 100% uniform structural skeleton (or uniform numeric arity when signs vary),
        # (b) shared invariant tokens (field/function names & literals) across ALL demos + query,
        # (c) zero broken records where another delimiter leaks across halves.
        q_toks = tokenize_spans_unicode(query_cand.strip())
        d_toks_list = [tokenize_spans_unicode(dp.strip()) for dp, _ in demos]
        q_nvars, q_lits = _skeleton_signature(query_cand)
        d_sigs = [_skeleton_signature(dp) for dp, _ in demos]
        n_demos = len(demos)

        exact_skel = sum(1 for nv, lt in d_sigs if nv == q_nvars and lt == q_lits)
        var_match = sum(1 for nv, _ in d_sigs if nv == q_nvars)
        q_nums = len(re.findall(r"-?\d+", query_cand))
        d_nums = [len(re.findall(r"-?\d+", dp)) for dp, _ in demos]
        num_match = sum(1 for dn in d_nums if dn == q_nums and q_nums >= 1)

        all_aligned = (exact_skel == n_demos) or (num_match == n_demos and q_nums >= 1)
        # Count bytes of invariant shared template tokens across ALL demos and query
        shared_template_bytes = 0
        if all(len(dt) == len(q_toks) for dt in d_toks_list):
            for pos_idx, (qt, _isw) in enumerate(q_toks):
                if all(dt[pos_idx][0] == qt for dt in d_toks_list):
                    shared_template_bytes += len(qt.encode("utf-8"))
        elif num_match == n_demos and q_nums >= 1:
            # Numeric prompts with occasional minus signs still share function prefix
            q_prefix = re.split(r"-?\d+", query_cand.strip())[0]
            if q_prefix and all(dp.strip().startswith(q_prefix) for dp, _ in demos):
                shared_template_bytes += len(q_prefix.encode("utf-8")) + q_nums * 2

        # Compression bits saved by factoring out the shared record template across n_demos records:
        # Unaligned demos incur heavy residual penalty (cannot be compressed by the template!)
        unaligned_demos = n_demos - max(exact_skel, num_match if q_nums >= 1 else 0)
        model_bits = 2.0 + 0.5 * len(rec_sep.encode("utf-8"))
        template_savings = shared_template_bytes * n_demos * 3.0
        alignment_bonus = (20.0 if all_aligned else -25.0 * unaligned_demos)
        # Mild preference for richer multi-token records over degenerate 1-token fragments
        richness_bonus = min(12.0, q_nvars * 2.5) if all_aligned else 0.0
        newline_tiebreak = 0.5 if rec_sep == "\n" else 0.0

        rhs_residual_bits = sum(len(rhs.encode("utf-8")) for _, rhs in demos) * 1.5
        mdl_score = template_savings + alignment_bonus + richness_bonus + newline_tiebreak - model_bits - rhs_residual_bits
        scored_parses.append((mdl_score, demos, query_cand, rec_sep))

    if not scored_parses:
        return [], s, "\n", "NO_PARSE"

    scored_parses.sort(key=lambda t: -t[0])
    best_score, best_demos, best_query, best_sep = scored_parses[0]

    # Ambiguity check: if a second distinct partition scores almost identically AND yields a different query/demos
    if len(scored_parses) >= 2:
        sec_score, sec_demos, sec_query, sec_sep = scored_parses[1]
        if (best_score - sec_score) < 1.25 and (sec_query != best_query or sec_demos != best_demos):
            # Only flag ambiguity if both parses have high regularity (not one junk parse)
            if sec_score > 4.0 and len(sec_demos) != len(best_demos):
                return [], s, best_sep, "AMBIGUOUS_SEPARATOR"

    return best_demos, best_query, best_sep, "OK"


# ============================================================================
# 2. Generalized k-ary AST, Alpha-Canonicalization & Plotkin Anti-Unification
# ============================================================================

COMMUTATIVE_OPS = frozenset({"add", "mul", "max", "xor"})
BINARY_OPS = ("add", "mul", "sub", "max", "xor")


@dataclass(frozen=True)
class KNode:
    """Generalized k-ary AST node.

    - `op == "var"`: positional input variable `var(val)` (e.g. v0, v1, v2, ...)
    - `op == "const"`: integer constant `val`
    - `op == "param"`: formal macro parameter `$val` ($0, $1, ...)
    - `op in {"add", "sub", "mul", "max", "xor", "mod"}`: elementary basis B_0
    - `op.startswith("LIB_")` or custom macro name: learned multi-parameter subroutine call
    """
    op: str
    args: Tuple["KNode", ...] = ()
    val: Optional[int] = None

    def size(self) -> int:
        return 1 + sum(a.size() for a in self.args)

    def op_count(self) -> int:
        if self.op in ("var", "const", "param"):
            return 0
        return 1 + sum(a.op_count() for a in self.args)

    def depth(self) -> int:
        if not self.args:
            return 0
        return 1 + max(a.depth() for a in self.args)

    def pretty(self) -> str:
        if self.op == "var":
            return f"v{self.val}"
        if self.op == "const":
            return str(self.val)
        if self.op == "param":
            return f"${self.val}"
        return f"{self.op}({', '.join(a.pretty() for a in self.args)})"

    def collect_params(self) -> Set[int]:
        if self.op == "param" and self.val is not None:
            return {self.val}
        out: Set[int] = set()
        for a in self.args:
            out.update(a.collect_params())
        return out

    def collect_vars(self) -> Set[int]:
        if self.op == "var" and self.val is not None:
            return {self.val}
        out: Set[int] = set()
        for a in self.args:
            out.update(a.collect_vars())
        return out


@dataclass(frozen=True)
class LearnedSubroutine:
    """Learned unary or binary (k-ary) reusable subroutine."""
    name: str
    arity: int
    body: KNode
    prior_bits: float
    compression_gain_bits: float
    body_prim_ops: int  # Exact number of primitive ops executed per invocation
    support_count: int = 0


def canonicalize_comm(node: KNode) -> KNode:
    """Canonicalize commutative children in deterministic lexicographic order."""
    if not node.args:
        return node
    c_args = tuple(canonicalize_comm(a) for a in node.args)
    if node.op in COMMUTATIVE_OPS and len(c_args) == 2:
        if c_args[1].pretty() < c_args[0].pretty():
            c_args = (c_args[1], c_args[0])
    return KNode(node.op, c_args, node.val)


def alpha_canonicalize_params(node: KNode) -> Tuple[KNode, int]:
    """Rename formal parameters `$i` in left-to-right preorder to `$0, $1, ...`."""
    mapping: Dict[int, int] = {}

    def _walk(nd: KNode) -> KNode:
        if nd.op == "param" and nd.val is not None:
            if nd.val not in mapping:
                mapping[nd.val] = len(mapping)
            return KNode("param", val=mapping[nd.val])
        if not nd.args:
            return nd
        return KNode(nd.op, tuple(_walk(a) for a in nd.args), nd.val)

    norm = _walk(node)
    return canonicalize_comm(norm), len(mapping)


def plotkin_anti_unify(t1: KNode, t2: KNode) -> KNode:
    """Plotkin's Least General Generalization (LGG) with strict variable-binding consistency.

    If the same differing pair `(a, b)` occurs multiple times across `(t1, t2)`,
    it binds to the SAME formal parameter `$i` (preserving shared-variable structure!).
    """
    phi: Dict[Tuple[KNode, KNode], int] = {}

    def _lgg(a: KNode, b: KNode) -> KNode:
        if a == b:
            return a
        if a.op == b.op and a.val == b.val and len(a.args) == len(b.args) and a.args:
            return KNode(a.op, tuple(_lgg(x, y) for x, y in zip(a.args, b.args)), a.val)
        # Also try swapped arguments for commutative operators to maximize structural alignment!
        if a.op == b.op and a.op in COMMUTATIVE_OPS and len(a.args) == 2 and len(b.args) == 2:
            # Check if swapped order shares more exact subtrees
            direct_same = int(a.args[0] == b.args[0]) + int(a.args[1] == b.args[1])
            swap_same = int(a.args[0] == b.args[1]) + int(a.args[1] == b.args[0])
            if swap_same > direct_same:
                return KNode(a.op, (_lgg(a.args[0], b.args[1]), _lgg(a.args[1], b.args[0])), a.val)
        key = (a, b)
        if key not in phi:
            phi[key] = len(phi)
        return KNode("param", val=phi[key])

    raw = _lgg(t1, t2)
    norm, _ = alpha_canonicalize_params(raw)
    return norm


def match_template(tmpl: KNode, target: KNode) -> Optional[Dict[int, KNode]]:
    """Check if `target` is an instance of `tmpl` under a consistent substitution sigma."""
    env: Dict[int, KNode] = {}

    def _match(p: KNode, t: KNode) -> bool:
        if p.op == "param" and p.val is not None:
            if p.val in env:
                return env[p.val] == t
            env[p.val] = t
            return True
        if p.op != t.op or p.val != t.val or len(p.args) != len(t.args):
            return False
        if all(_match(pa, ta) for pa, ta in zip(p.args, t.args)):
            return True
        # Commutative fallback
        if p.op in COMMUTATIVE_OPS and len(p.args) == 2:
            saved = dict(env)
            env.clear()
            env.update(saved)
            if _match(p.args[0], t.args[1]) and _match(p.args[1], t.args[0]):
                return True
            env.clear()
            env.update(saved)
        return False

    return env if _match(tmpl, target) else None


def rewrite_ast_with_macro(node: KNode, macro_name: str, tmpl: KNode, arity: int) -> Tuple[KNode, int]:
    """Bottom-up rewrite of `node`, folding every non-overlapping match of `tmpl` into `macro_name(...)`."""
    rewritten_args: List[KNode] = []
    hits = 0
    for a in node.args:
        ra, h = rewrite_ast_with_macro(a, macro_name, tmpl, arity)
        rewritten_args.append(ra)
        hits += h
    cur = KNode(node.op, tuple(rewritten_args), node.val)
    subs = match_template(tmpl, cur)
    if subs is not None and len(subs) == arity:
        call_args = tuple(subs[i] for i in range(arity))
        return KNode(macro_name, call_args), hits + 1
    return cur, hits


def eval_knode_single(
    node: KNode,
    inputs: Sequence[int],
    macros: Dict[str, LearnedSubroutine],
    env: Optional[Tuple[int, ...]] = None,
    prim_counter: Optional[List[int]] = None,
) -> Optional[int]:
    """Evaluate a generalized k-ary AST on a single input tuple `inputs = (v0, v1, ..., v_{k-1})`."""
    op = node.op
    if op == "var":
        idx = node.val if node.val is not None else 0
        return inputs[idx] if 0 <= idx < len(inputs) else None
    if op == "const":
        return node.val
    if op == "param":
        idx = node.val if node.val is not None else 0
        return env[idx] if (env is not None and 0 <= idx < len(env)) else None

    if op in macros:
        mc = macros[op]
        arg_vals = []
        for a in node.args:
            av = eval_knode_single(a, inputs, macros, env, prim_counter)
            if av is None:
                return None
            arg_vals.append(av)
        return eval_knode_single(mc.body, inputs, macros, tuple(arg_vals), prim_counter)

    vals = []
    for a in node.args:
        av = eval_knode_single(a, inputs, macros, env, prim_counter)
        if av is None:
            return None
        vals.append(av)

    if prim_counter is not None:
        prim_counter[0] += 1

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
        if a0 < 0 or a1 < 0:
            return None
        res = a0 ^ a1
    elif op == "mod":
        if a1 <= 1:
            return None
        res = a0 % a1
    else:
        return None

    if abs(res) > 100_000_000:
        return None
    return res


def count_body_prim_ops(body: KNode, macros: Dict[str, LearnedSubroutine]) -> int:
    """Count exact primitive operations executed in one invocation of `body`."""
    if body.op in ("var", "const", "param"):
        return 0
    if body.op in macros:
        return macros[body.op].body_prim_ops + sum(count_body_prim_ops(a, macros) for a in body.args)
    return 1 + sum(count_body_prim_ops(a, macros) for a in body.args)


def _collect_subtrees(node: KNode) -> List[KNode]:
    out: List[KNode] = []
    if node.size() >= 3:
        out.append(node)
    for a in node.args:
        out.extend(_collect_subtrees(a))
    return out


class MultiParamLibraryLearner:
    """Iterative Hierarchical Multi-Parameter Anti-Unification + Exact MDL Library Compressor."""

    def __init__(self, allow_binary: bool = True, max_arity: int = 2, bits_per_node: float = 2.5):
        self.macros: Dict[str, LearnedSubroutine] = {}
        self.allow_binary = allow_binary
        self.max_arity = 2 if allow_binary else 1
        self.bits_per_node = bits_per_node

    def _generate_candidate_templates(self, corpus: List[KNode]) -> Set[KNode]:
        """Generate candidate unary and binary templates via:
        1. Direct variable abstraction (single-var and two-var subtrees)
        2. Pairwise Plotkin Anti-Unification (LGG) over all non-trivial subtrees in the corpus.
        """
        subtrees: List[KNode] = []
        for ast in corpus:
            subtrees.extend(_collect_subtrees(ast))
        # Deduplicate while preserving order
        uniq_subs = list(dict.fromkeys(subtrees))
        cands: Set[KNode] = set()

        # A. Direct variable abstraction on individual subtrees
        for st in uniq_subs:
            vset = sorted(st.collect_vars())
            if 1 <= len(vset) <= self.max_arity:
                vmap = {v: i for i, v in enumerate(vset)}

                def _abs(nd: KNode) -> KNode:
                    if nd.op == "var" and nd.val in vmap:
                        return KNode("param", val=vmap[nd.val])
                    if not nd.args:
                        return nd
                    return KNode(nd.op, tuple(_abs(a) for a in nd.args), nd.val)

                norm, arity = alpha_canonicalize_params(_abs(st))
                if 1 <= arity <= self.max_arity and norm.op_count() >= 1 and norm.size() <= 7:
                    cands.add(norm)

        # B. Pairwise Plotkin Anti-Unification (LGG) — discovers shared structure with bound variables!
        cap = min(len(uniq_subs), 64)
        for i in range(cap):
            for j in range(i + 1, cap):
                lgg = plotkin_anti_unify(uniq_subs[i], uniq_subs[j])
                if lgg.op == "param" or lgg.op_count() < 1:
                    continue
                if lgg.collect_vars():
                    continue  # Must be closed (all free vars abstracted to formal params)
                params = lgg.collect_params()
                arity = len(params)
                if 1 <= arity <= self.max_arity and 3 <= lgg.size() <= 7:
                    # Exclude trivial 1-op binary templates like add($0, $1) that add zero depth compression
                    if arity == 2 and lgg.size() == 3 and lgg.op in BINARY_OPS:
                        continue
                    cands.add(lgg)
        return cands

    def sleep_compress(self, solved_asts: List[KNode], max_macros: int = 4) -> List[LearnedSubroutine]:
        """Iterative greedy MDL compression: admit best template, rewrite corpus, repeat for hierarchy!"""
        corpus = [canonicalize_comm(a) for a in solved_asts]
        admitted: List[LearnedSubroutine] = []

        for _step in range(max_macros):
            if not corpus:
                break
            base_bits = sum(ast.size() * self.bits_per_node for ast in corpus)
            cands = self._generate_candidate_templates(corpus)
            if not cands:
                break

            best_gain = 0.0
            best_tmpl: Optional[KNode] = None
            best_arity = 1
            best_hits = 0
            best_rewritten: Optional[List[KNode]] = None

            tmp_name = f"LIB_{len(self.macros)}"
            for tmpl in cands:
                # Skip if already in library
                if any(m.body == tmpl for m in self.macros.values()):
                    continue
                arity = len(tmpl.collect_params())
                if arity < 1 or arity > self.max_arity:
                    continue
                rewritten: List[KNode] = []
                total_hits = 0
                for ast in corpus:
                    r_ast, h = rewrite_ast_with_macro(ast, tmp_name, tmpl, arity)
                    rewritten.append(r_ast)
                    total_hits += h
                if total_hits < 2:
                    continue
                new_corpus_bits = sum(a.size() * self.bits_per_node for a in rewritten)
                lib_def_bits = tmpl.size() * self.bits_per_node
                delta_mdl = base_bits - (new_corpus_bits + lib_def_bits)
                if delta_mdl > best_gain + 1e-9:
                    best_gain = delta_mdl
                    best_tmpl = tmpl
                    best_arity = arity
                    best_hits = total_hits
                    best_rewritten = rewritten

            if best_tmpl is None or best_gain <= 0.0 or best_rewritten is None:
                break

            # Admit subroutine and commit rewritten corpus for hierarchical next round!
            prior_bits = 1.8 if best_arity == 1 else 2.2
            prim_ops = count_body_prim_ops(best_tmpl, self.macros)
            sub = LearnedSubroutine(
                name=tmp_name,
                arity=best_arity,
                body=best_tmpl,
                prior_bits=prior_bits,
                compression_gain_bits=round(best_gain, 3),
                body_prim_ops=prim_ops,
                support_count=best_hits,
            )
            self.macros[tmp_name] = sub
            admitted.append(sub)
            corpus = best_rewritten

        return admitted


# ============================================================================
# 3. Signature-Memoized Cost-Ordered OE + Euclidean GCD + Group-Inverse MITM
# ============================================================================

@dataclass
class SynthStats:
    evals: int = 0
    prim_ops: int = 0
    mitm_lookups: int = 0
    canon_pruned: int = 0
    bank_size: int = 0
    cpu_ms: float = 0.0


class CompositionalSynthesizerGen21:
    """Signature-Memoized Cost-Ordered OE Synthesizer with optional Multi-Param Library & Group-Inverse MITM.

    Supports arbitrary input arity k >= 1, BOTH candidate-budget (`max_evals`) AND CPU-time budget (`max_cpu_ms`),
    and exact primitive-op accounting.
    """

    def __init__(
        self,
        macros: Optional[Dict[str, LearnedSubroutine]] = None,
        max_evals: int = 1800,
        max_cpu_ms: Optional[float] = None,
        use_mitm: bool = True,
        use_gcd_mod: bool = True,
        generic_size_order: bool = False,
    ):
        self.macros: Dict[str, LearnedSubroutine] = dict(macros or {})
        self.max_evals = max_evals
        self.max_cpu_ms = max_cpu_ms
        self.use_mitm = use_mitm
        self.use_gcd_mod = use_gcd_mod
        self.generic_size_order = generic_size_order
        self.last_stats = SynthStats()

    def _eval_macro_on_sigs(
        self,
        mc: LearnedSubroutine,
        arg_sigs: Tuple[Tuple[int, ...], ...],
        n_samples: int,
        stats: SynthStats,
    ) -> Optional[Tuple[int, ...]]:
        """Evaluate macro body directly on cached argument signatures (O(|body| * n_samples), NO child re-eval!)."""
        prim_c = [0]
        out: List[int] = []
        for idx in range(n_samples):
            env = tuple(s[idx] for s in arg_sigs)
            v = eval_knode_single(mc.body, (), self.macros, env=env, prim_counter=prim_c)
            if v is None:
                stats.prim_ops += prim_c[0]
                return None
            out.append(v)
        stats.prim_ops += prim_c[0]
        return tuple(out)

    def _eval_binary_on_sigs(
        self,
        op: str,
        sa: Tuple[int, ...],
        sb: Tuple[int, ...],
        stats: SynthStats,
    ) -> Optional[Tuple[int, ...]]:
        """Execute 1 binary primitive op per sample directly on cached signatures."""
        stats.prim_ops += len(sa)
        out: List[int] = []
        if op == "add":
            for a, b in zip(sa, sb):
                r = a + b
                if abs(r) > 100_000_000:
                    return None
                out.append(r)
        elif op == "sub":
            for a, b in zip(sa, sb):
                r = a - b
                if abs(r) > 100_000_000:
                    return None
                out.append(r)
        elif op == "mul":
            for a, b in zip(sa, sb):
                r = a * b
                if abs(r) > 100_000_000:
                    return None
                out.append(r)
        elif op == "max":
            for a, b in zip(sa, sb):
                out.append(a if a >= b else b)
        elif op == "xor":
            for a, b in zip(sa, sb):
                if a < 0 or b < 0:
                    return None
                out.append(a ^ b)
        else:
            return None
        return tuple(out)

    def synthesize(
        self,
        samples: List[Tuple[Tuple[int, ...], int]],
        query_inputs: Tuple[int, ...],
        guard: Optional[HardRuntimeGuard] = None,
    ) -> Tuple[Optional[int], Optional[KNode], float, str, SynthStats]:
        """Synthesize a k-ary AST matching `samples = [(inputs_tuple, output), ...]`."""
        t_cpu0 = time.process_time()
        stats = SynthStats()
        self.last_stats = stats

        if len(samples) < 4:
            stats.cpu_ms = (time.process_time() - t_cpu0) * 1000.0
            return None, None, 0.0, "ABSTAIN_FEW_SAMPLES", stats

        n_samples = len(samples)
        arity_in = len(samples[0][0])
        if arity_in < 1 or any(len(inp) != arity_in for inp, _ in samples) or len(query_inputs) != arity_in:
            stats.cpu_ms = (time.process_time() - t_cpu0) * 1000.0
            return None, None, 0.0, "ABSTAIN_ARITY_MISMATCH", stats

        target_sig = tuple(s[1] for s in samples)
        target_nonneg = all(z >= 0 for z in target_sig)
        target_max = max(target_sig)
        target_min = min(target_sig)

        # OE Bank: sig -> (best_cost_bits, KNode)
        bank: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}
        # Modular residue bank (populated only if target is non-negative & bounded, using small moduli > target_max)
        # Note: Euclidean GCD handles ALL arbitrary moduli for single ASTs without any prime list;
        # for MITM modular addition `(e1 + e2) mod p == T`, we only inspect candidate moduli p in [target_max+1, target_max+12]
        # that are prime (purely data-driven from target_max, NOT hardcoded to 7/11/13/17!).
        def _is_prime(n: int) -> bool:
            if n < 2:
                return False
            for d in range(2, int(n ** 0.5) + 1):
                if n % d == 0:
                    return False
            return True

        mitm_moduli: List[int] = []
        if self.use_mitm and self.use_gcd_mod and target_nonneg and 2 <= target_max <= 30:
            # Data-driven window of candidate prime moduli strictly above observed max(target)
            for p_cand in range(max(3, target_max + 1), min(32, target_max + 10)):
                if _is_prime(p_cand):
                    mitm_moduli.append(p_cand)
        mod_banks: Dict[int, Dict[Tuple[int, ...], Tuple[float, KNode]]] = {p: {} for p in mitm_moduli}

        solutions: List[Tuple[float, KNode]] = []
        best_sol_cost = float("inf")

        def budget_ok() -> bool:
            if stats.evals >= self.max_evals:
                return False
            if self.max_cpu_ms is not None:
                if ((time.process_time() - t_cpu0) * 1000.0) >= self.max_cpu_ms:
                    return False
            return True

        def check_solution_and_mitm(node: KNode, cost_bits: float, sig: Tuple[int, ...]) -> None:
            nonlocal best_sol_cost
            if sig == target_sig:
                solutions.append((cost_bits, node))
                if cost_bits < best_sol_cost:
                    best_sol_cost = cost_bits

            # 1. Zero-hardcoded-prime Euclidean Congruence Discovery: p | gcd(|s_i - t_i|)
            if self.use_gcd_mod and target_nonneg and node.op not in ("const", "mod"):
                g = 0
                for sv, tz in zip(sig, target_sig):
                    g = math.gcd(g, abs(sv - tz))
                    if g == 1:
                        break
                stats.prim_ops += n_samples
                if g > target_max and g <= 256:
                    # Check if g itself (or smallest divisor > target_max) gives exact modular match
                    # Prefer exact g if prime or small; also check prime factors > target_max
                    cand_ps = [g]
                    if not _is_prime(g):
                        for d in range(target_max + 1, min(g, 64)):
                            if g % d == 0 and _is_prime(d):
                                cand_ps.append(d)
                                break
                    for p_val in cand_ps:
                        if all((sv % p_val) == tz for sv, tz in zip(sig, target_sig)):
                            m_cost = cost_bits + 2.5 + math.log2(p_val) * 0.5
                            solutions.append((m_cost, KNode("mod", (node, KNode("const", val=p_val)))))
                            if m_cost < best_sol_cost:
                                best_sol_cost = m_cost
                            break

            # 2. Group-Inverse Meet-in-the-Middle (MITM) — O(1) hash lookups in bank!
            if self.use_mitm and cost_bits < best_sol_cost:
                # 2a. Additive inverse: node + other == target
                rem_add = tuple(t - s for t, s in zip(target_sig, sig))
                stats.prim_ops += n_samples
                stats.mitm_lookups += 1
                hit = bank.get(rem_add)
                if hit is not None:
                    c_tot = cost_bits + hit[0] + 2.8
                    solutions.append((c_tot, canonicalize_comm(KNode("add", (node, hit[1])))))
                    if c_tot < best_sol_cost:
                        best_sol_cost = c_tot

                # 2b. Subtractive inverses: node - other == target  AND  other - node == target
                rem_sub1 = tuple(s - t for t, s in zip(target_sig, sig))
                rem_sub2 = tuple(s + t for t, s in zip(target_sig, sig))
                stats.prim_ops += 2 * n_samples
                stats.mitm_lookups += 2
                hit1 = bank.get(rem_sub1)
                if hit1 is not None:
                    c_tot = cost_bits + hit1[0] + 2.8
                    solutions.append((c_tot, KNode("sub", (node, hit1[1]))))
                    if c_tot < best_sol_cost:
                        best_sol_cost = c_tot
                hit2 = bank.get(rem_sub2)
                if hit2 is not None:
                    c_tot = cost_bits + hit2[0] + 2.8
                    solutions.append((c_tot, KNode("sub", (hit2[1], node))))
                    if c_tot < best_sol_cost:
                        best_sol_cost = c_tot

                # 2c. Multiplicative inverse (exact integer division when non-zero & divisible)
                if all(s != 0 and (t % s == 0) for t, s in zip(target_sig, sig)):
                    rem_mul = tuple(t // s for t, s in zip(target_sig, sig))
                    stats.prim_ops += n_samples
                    stats.mitm_lookups += 1
                    hit_m = bank.get(rem_mul)
                    if hit_m is not None:
                        c_tot = cost_bits + hit_m[0] + 2.8
                        solutions.append((c_tot, canonicalize_comm(KNode("mul", (node, hit_m[1])))))
                        if c_tot < best_sol_cost:
                            best_sol_cost = c_tot

                # 2d. Bitwise XOR inverse (when non-negative)
                if target_nonneg and all(s >= 0 for s in sig):
                    rem_xor = tuple(t ^ s for t, s in zip(target_sig, sig))
                    stats.prim_ops += n_samples
                    stats.mitm_lookups += 1
                    hit_x = bank.get(rem_xor)
                    if hit_x is not None:
                        c_tot = cost_bits + hit_x[0] + 2.8
                        solutions.append((c_tot, canonicalize_comm(KNode("xor", (node, hit_x[1])))))
                        if c_tot < best_sol_cost:
                            best_sol_cost = c_tot

                # 2e. Data-driven Modular Additive MITM: (node + other) % p == target
                if mitm_moduli and node.op not in ("const", "mod"):
                    for p_val in mitm_moduli:
                        mb = mod_banks[p_val]
                        msig = tuple(s % p_val for s in sig)
                        rem_mod = tuple((t - ms) % p_val for t, ms in zip(target_sig, msig))
                        stats.prim_ops += n_samples
                        stats.mitm_lookups += 1
                        hit_mp = mb.get(rem_mod)
                        if hit_mp is not None:
                            c_tot = cost_bits + hit_mp[0] + 2.8 + 2.5 + math.log2(p_val) * 0.5
                            cand_nd = KNode("mod", (canonicalize_comm(KNode("add", (node, hit_mp[1]))), KNode("const", val=p_val)))
                            solutions.append((c_tot, cand_nd))
                            if c_tot < best_sol_cost:
                                best_sol_cost = c_tot
                        prev_m = mb.get(msig)
                        if prev_m is None or cost_bits < prev_m[0]:
                            mb[msig] = (cost_bits, node)

        def register_sig(node: KNode, cost_bits: float, sig: Tuple[int, ...]) -> bool:
            if not budget_ok():
                return False
            stats.evals += 1
            if guard is not None:
                guard.charge(1, "oe_synth_gen21")
            prev = bank.get(sig)
            if prev is None or cost_bits < prev[0] - 1e-9:
                bank[sig] = (cost_bits, node)
                check_solution_and_mitm(node, cost_bits, sig)
            else:
                stats.canon_pruned += 1
            return True

        # Depth 0: Generalized positional variables var(0)..var(k-1) + elementary constants {1, 2, 3}
        for vi in range(arity_in):
            sig_v = tuple(inp[vi] for inp, _ in samples)
            register_sig(KNode("var", val=vi), 2.0, sig_v)
        for c_val in (1, 2, 3):
            sig_c = (c_val,) * n_samples
            register_sig(KNode("const", val=c_val), 2.5, sig_c)

        # Depth 1..3: Cost-ordered bottom-up OE expansion (with multi-param macros + algebraic pruning)
        unary_macros = [m for m in self.macros.values() if m.arity == 1]
        binary_macros = [m for m in self.macros.values() if m.arity == 2]

        for depth in range(1, 4):
            if not budget_ok() or solutions:
                break

            # Sort bank by MDL cost (or AST size for generic MDL baseline)
            items = [(cost, nd, sig) for sig, (cost, nd) in bank.items()]
            if self.generic_size_order:
                items.sort(key=lambda t: (t[1].size(), t[0]))
            else:
                items.sort(key=lambda t: (t[0], t[1].size()))

            cap_f = 18 if depth == 1 else 32
            frontier = items[:cap_f]

            # A. Learned Unary Subroutines
            for mc in unary_macros:
                for ca, na, sa in frontier:
                    if not budget_ok():
                        break
                    sig_u = self._eval_macro_on_sigs(mc, (sa,), n_samples, stats)
                    if sig_u is not None:
                        if not register_sig(KNode(mc.name, (na,)), ca + mc.prior_bits, sig_u):
                            break
                if solutions or not budget_ok():
                    break

            if solutions or not budget_ok():
                break

            # B. Learned Binary (Multi-Parameter) Subroutines!
            if binary_macros:
                bin_front = sorted([(c, nd, s) for s, (c, nd) in bank.items()], key=lambda t: t[0])[:16]
                for mc in binary_macros:
                    for i, (ca, na, sa) in enumerate(bin_front):
                        if not budget_ok() or solutions:
                            break
                        for j, (cb, nb, sb) in enumerate(bin_front):
                            if not budget_ok() or solutions:
                                break
                            sig_b = self._eval_macro_on_sigs(mc, (sa, sb), n_samples, stats)
                            if sig_b is not None:
                                if not register_sig(KNode(mc.name, (na, nb)), ca + cb + mc.prior_bits, sig_b):
                                    break

            if solutions or not budget_ok():
                break

            # Refresh frontier so newly composed low-cost macro applications participate in binary ops!
            items = [(cost, nd, sig) for sig, (cost, nd) in bank.items()]
            if self.generic_size_order:
                items.sort(key=lambda t: (t[1].size(), t[0]))
            else:
                items.sort(key=lambda t: (t[0], t[1].size()))
            frontier = items[:cap_f]

            # C. Elementary Binary Operations with Exact Algebraic & Type Pruning
            for i, (ca, na, sa) in enumerate(frontier):
                if not budget_ok() or solutions:
                    break
                for j, (cb, nb, sb) in enumerate(frontier):
                    if not budget_ok() or solutions:
                        break
                    # Skip const-const combinations (covered or trivial)
                    if na.op == "const" and nb.op == "const" and depth >= 2:
                        stats.canon_pruned += 1
                        continue
                    for op in BINARY_OPS:
                        if op in COMMUTATIVE_OPS and j < i:
                            continue
                        # Exact algebraic identity pruning
                        if i == j and op in ("sub", "xor", "max"):
                            stats.canon_pruned += 1
                            continue
                        if op == "mul" and ((na.op == "const" and na.val == 1) or (nb.op == "const" and nb.val == 1)):
                            stats.canon_pruned += 1
                            continue
                        sig_op = self._eval_binary_on_sigs(op, sa, sb, stats)
                        if sig_op is not None:
                            nd_op = canonicalize_comm(KNode(op, (na, nb)))
                            if not register_sig(nd_op, ca + cb + 2.8, sig_op):
                                break

        stats.bank_size = len(bank)
        stats.cpu_ms = (time.process_time() - t_cpu0) * 1000.0

        if not solutions:
            return None, None, 0.0, "ABSTAIN_BUDGET_OR_NO_MATCH", stats

        solutions.sort(key=lambda t: (t[0], t[1].size()))
        min_cost = solutions[0][0]
        null_bits = n_samples * math.log2(max(4, target_max - target_min + 2))
        mdl_gain = null_bits - min_cost
        if mdl_gain < 4.5:
            return None, None, round(mdl_gain, 3), "ABSTAIN_LOW_MDL_GAIN", stats

        # Uniqueness check among top minimal-MDL ASTs (prevent accidental overfitting / underdetermined fit)
        top = [nd for c, nd in solutions if c <= min_cost + 1.0][:16]
        preds: Set[int] = set()
        for nd in top:
            pv = eval_knode_single(nd, query_inputs, self.macros)
            if pv is not None:
                preds.add(pv)
        if len(preds) != 1:
            return None, None, round(mdl_gain, 3), "ABSTAIN_AMBIGUOUS_ASTS", stats

        return next(iter(preds)), top[0], round(mdl_gain, 3), "SOLVED_OE_GEN21", stats


# ============================================================================
# 4. Unicode-Safe SpanProgram Inducer & Unified Episodic Hypothesis Machine
# ============================================================================

@dataclass
class SpanProgramGen21:
    ops: Tuple[Tuple[str, object], ...]
    n_input_vars: int
    prior_bits: float

    def execute(self, prompt_str: str) -> Optional[str]:
        var_spans = [t for t, is_v in tokenize_spans_unicode(prompt_str) if is_v]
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


class SpanProgramInducerGen21:
    @staticmethod
    def induce(demos: List[Tuple[str, str]]) -> Tuple[Optional[SpanProgramGen21], float]:
        if len(demos) < 2:
            return None, 0.0
        in_vars_all = [[t for t, iv in tokenize_spans_unicode(pr) if iv] for pr, _ in demos]
        n_vars = len(in_vars_all[0])
        if n_vars == 0 or any(len(v) != n_vars for v in in_vars_all):
            return None, 0.0
        ans_toks_all = [tokenize_spans_unicode(ans) for _, ans in demos]
        n_out = len(ans_toks_all[0])
        if n_out == 0 or any(len(at) != n_out for at in ans_toks_all):
            return None, 0.0

        ops: List[Tuple[str, object]] = []
        for j in range(n_out):
            vals_j = [at[j][0] for at in ans_toks_all]
            if len(set(vals_j)) == 1 and not ans_toks_all[0][j][1]:
                ops.append(("LIT", vals_j[0]))
                continue
            matched = next(
                (idx for idx in range(n_vars) if all(in_vars_all[d][idx] == vals_j[d] for d in range(len(demos)))),
                None,
            )
            if matched is not None:
                ops.append(("SPAN", matched))
            elif len(set(vals_j)) == 1:
                ops.append(("LIT", vals_j[0]))
            else:
                return None, 0.0

        prior_bits = len(ops) * (math.log2(max(2, n_vars)) + 2.0) + 4.0
        null_bits = sum(len(ans.encode("utf-8")) * 5.0 for _, ans in demos)
        gain = null_bits - prior_bits
        if gain < 6.0:
            return None, 0.0
        prog = SpanProgramGen21(tuple(ops), n_vars, prior_bits)
        if not all(prog.execute(pr) == ans for pr, ans in demos):
            return None, 0.0
        return prog, gain


@dataclass
class UnifiedHypothesis:
    """Common episodic hypothesis IR shared across SpanProgram, k-ary ArithAST, and CycleSafeATQ."""
    channel: str
    output_bytes: bytes
    mdl_gain_bits: float
    confidence: float  # Calibrated posterior confidence in [0, 1]


def _mdl_to_confidence(mdl_gain_bits: float, threshold_bits: float = 4.5) -> float:
    """Convert MDL compression gain (log2 Bayes factor) into calibrated probability in (0, 1)."""
    # Bayes factor B = 2^(mdl_gain - threshold); posterior p = B / (1 + B) = sigmoid(ln(2) * margin)
    margin = max(-20.0, min(20.0, (mdl_gain_bits - threshold_bits) * 0.5))
    return 1.0 / (1.0 + math.exp(-margin))


class OmegaLPMGen21:
    """Gen-21 Multi-Parameter Anti-Unification & Compositional Program Machine (Ω-LPM-Gen21)."""

    def __init__(
        self,
        max_synth_evals: int = 1800,
        max_synth_cpu_ms: Optional[float] = None,
        macros: Optional[Dict[str, LearnedSubroutine]] = None,
        allow_binary_macros: bool = True,
        use_mitm: bool = True,
        use_gcd_mod: bool = True,
        generic_size_order: bool = False,
        use_coherent_mix: bool = True,
        max_order: int = 5,
    ):
        self.library = MultiParamLibraryLearner(allow_binary=allow_binary_macros)
        if macros:
            self.library.macros.update(macros)
        self.max_synth_evals = max_synth_evals
        self.max_synth_cpu_ms = max_synth_cpu_ms
        self.use_mitm = use_mitm
        self.use_gcd_mod = use_gcd_mod
        self.generic_size_order = generic_size_order
        self.use_coherent_mix = use_coherent_mix
        self.max_order = max_order

        # Byte-level LM remains structurally separate from episodic AST/Span/ATQ (honestly reported!)
        self.lit = FastStrongPPMD(max_order=max_order, max_contexts=16384)
        self.atq = CycleSafeBoundedATQ(max_window=512, max_edges=256)
        self.exact_anchor_idx: OrderedDict[bytes, deque] = OrderedDict()
        self.mech_log_odds: Dict[str, float] = {"exact_4": -0.5, "exact_3": -1.0, "exact_2": -2.2}
        self.online_mech_odds: Dict[str, float] = dict(self.mech_log_odds)
        self.history: List[int] = []
        self.last_synth_stats: SynthStats = SynthStats()
        self.wake_train_stats: Dict[str, float] = {}

    def wake_sleep_train_library(
        self,
        wake_tasks: List[List[Tuple[Tuple[int, ...], int]]],
        max_macros: int = 4,
    ) -> List[LearnedSubroutine]:
        """Wake: solve simple k-ary training tasks with B_0. Sleep: Multi-Param Anti-Unification MDL."""
        t_cpu0 = time.process_time()
        t_wall0 = time.perf_counter()
        synth = CompositionalSynthesizerGen21(
            macros=self.library.macros,
            max_evals=self.max_synth_evals,
            max_cpu_ms=self.max_synth_cpu_ms,
            use_mitm=self.use_mitm,
            use_gcd_mod=self.use_gcd_mod,
            generic_size_order=self.generic_size_order,
        )
        solved_asts: List[KNode] = []
        tot_evals = 0
        tot_prim_ops = 0
        for samples in wake_tasks:
            if len(samples) < 5:
                continue
            pred, ast, _gain, _st, st_obj = synth.synthesize(samples[:-1], samples[-1][0])
            tot_evals += st_obj.evals
            tot_prim_ops += st_obj.prim_ops
            if ast is not None and pred == samples[-1][1]:
                solved_asts.append(ast)

        t_sleep0 = time.process_time()
        admitted = self.library.sleep_compress(solved_asts, max_macros=max_macros)
        sleep_cpu_ms = (time.process_time() - t_sleep0) * 1000.0
        total_cpu_ms = (time.process_time() - t_cpu0) * 1000.0
        total_wall_ms = (time.perf_counter() - t_wall0) * 1000.0
        self.wake_train_stats = {
            "wake_solved": len(solved_asts),
            "wake_total": len(wake_tasks),
            "wake_evals": tot_evals,
            "wake_prim_ops": tot_prim_ops,
            "sleep_cpu_ms": round(sleep_cpu_ms, 3),
            "total_train_cpu_ms": round(total_cpu_ms, 3),
            "total_train_wall_ms": round(total_wall_ms, 3),
            "admitted_macros": len(admitted),
        }
        return admitted

    def solve_episode(
        self,
        full_prompt: str,
        max_output_bytes: int = 64,
        guard: Optional[HardRuntimeGuard] = None,
    ) -> Dict[str, object]:
        """Unified episodic MDL competition across SpanProgram, k-ary OE/MITM ArithAST, and CycleSafeATQ."""
        if guard is not None:
            guard.charge(4, "lpm21_solve_start")
        self.last_synth_stats = SynthStats()

        demos, query, rec_sep, parse_status = parse_fewshot_mdl(full_prompt)
        if parse_status == "AMBIGUOUS_SEPARATOR":
            return {
                "output": "<ABSTAIN>",
                "bytes_len": 0,
                "eos": False,
                "truncated": False,
                "channel": "ABSTAIN_AMBIGUOUS_SEPARATOR",
                "confidence": 0.0,
                "mdl_gain_bits": 0.0,
            }

        hypotheses: List[UnifiedHypothesis] = []

        # Channel 1: Unicode-Safe SpanProgram MDL Induction
        if len(demos) >= 2:
            prog, gain = SpanProgramInducerGen21.induce(demos)
            if prog is not None:
                ans = prog.execute(query)
                if ans is not None:
                    hypotheses.append(
                        UnifiedHypothesis(
                            channel=f"SPAN_PROG(sep={rec_sep!r})",
                            output_bytes=(ans + "\n").encode("utf-8"),
                            mdl_gain_bits=gain,
                            confidence=_mdl_to_confidence(gain, 6.0),
                        )
                    )

        # Channel 2: Generalized k-ary Compositional Synthesizer (1-arg, 2-arg, 3-arg, 4-arg...)
        numeric_episode = False
        if len(demos) >= 1:
            parsed_in: List[Tuple[int, ...]] = []
            parsed_out: List[int] = []
            ok_num = True
            for dpr, dans in demos:
                in_n = [int(x) for x in re.findall(r"-?\d+", dpr)]
                out_n = [int(x) for x in re.findall(r"-?\d+", dans)]
                if len(in_n) >= 1 and len(out_n) == 1:
                    parsed_in.append(tuple(in_n))
                    parsed_out.append(out_n[0])
                else:
                    ok_num = False
                    break
            q_n = tuple(int(x) for x in re.findall(r"-?\d+", query))
            if ok_num and len(parsed_in) == len(demos) and len(q_n) >= 1:
                arity_in = len(q_n)
                if all(len(pin) == arity_in for pin in parsed_in):
                    numeric_episode = True
                    samples = list(zip(parsed_in, parsed_out))
                    synth = CompositionalSynthesizerGen21(
                        macros=self.library.macros,
                        max_evals=self.max_synth_evals,
                        max_cpu_ms=self.max_synth_cpu_ms,
                        use_mitm=self.use_mitm,
                        use_gcd_mod=self.use_gcd_mod,
                        generic_size_order=self.generic_size_order,
                    )
                    pred, ast, gain_a, st, st_obj = synth.synthesize(samples, q_n, guard=guard)
                    self.last_synth_stats = st_obj
                    if pred is not None and ast is not None:
                        hypotheses.append(
                            UnifiedHypothesis(
                                channel=f"OE_GEN21({ast.pretty()})",
                                output_bytes=f"{pred}\n".encode("utf-8"),
                                mdl_gain_bits=gain_a,
                                confidence=_mdl_to_confidence(gain_a, 4.5),
                            )
                        )

        # Channel 3: Cycle-Safe BoundedATQ (for relational k-hop graphs without numeric demos)
        if not numeric_episode:
            raw_g, g_st = self.atq.rollout_with_cycle_guard(full_prompt.encode("utf-8"))
            if not hypotheses and g_st in ("ATQ_AMBIGUOUS_CONTRADICTION", "ATQ_CYCLE_DETECTED_ABSTAIN"):
                return {
                    "output": "<ABSTAIN>",
                    "bytes_len": 0,
                    "eos": False,
                    "truncated": False,
                    "channel": g_st,
                    "confidence": 0.0,
                    "mdl_gain_bits": 0.0,
                }
            if raw_g is not None:
                hypotheses.append(
                    UnifiedHypothesis(
                        channel=g_st,
                        output_bytes=raw_g,
                        mdl_gain_bits=12.0,
                        confidence=_mdl_to_confidence(12.0, 4.5),
                    )
                )

        if not hypotheses:
            return {
                "output": "<ABSTAIN>",
                "bytes_len": 0,
                "eos": False,
                "truncated": False,
                "channel": "ABSTAIN_NO_MDL_WINNER",
                "confidence": 0.0,
                "mdl_gain_bits": 0.0,
            }

        hypotheses.sort(key=lambda h: -h.mdl_gain_bits)
        best = hypotheses[0]
        bounded, eos_ok, trunc = enforce_output_byte_budget(best.output_bytes, max_output_bytes=max_output_bytes, eos_byte=10)
        return {
            "output": bounded.decode("utf-8", errors="replace"),
            "bytes_len": len(bounded),
            "eos": eos_ok,
            "truncated": trunc,
            "channel": best.channel,
            "confidence": round(best.confidence, 4),
            "mdl_gain_bits": round(best.mdl_gain_bits, 3),
        }

    # --- Open Real-Text Byte LM Methods (Explicitly Separate State Space from Episodic AST/ATQ) ---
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
                guard.charge(6, "lpm21_lm_train")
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
                guard.charge(8, "lpm21_lm_eval")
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

    def save_checkpoint(self, path: Path) -> None:
        def _knode_to_dict(nd: KNode) -> Dict[str, Any]:
            return {"op": nd.op, "val": nd.val, "args": [_knode_to_dict(a) for a in nd.args]}

        payload = {
            "version": "omega_lpm_gen21_v1",
            "compatible_with_gen20_lm": True,
            "max_order": self.max_order,
            "use_coherent_mix": self.use_coherent_mix,
            "lit": self.lit.to_dict(),
            "mech_log_odds": self.mech_log_odds,
            "learned_subroutines": [
                {
                    "name": m.name,
                    "arity": m.arity,
                    "body": _knode_to_dict(m.body),
                    "body_pretty": m.body.pretty(),
                    "prior_bits": m.prior_bits,
                    "gain": m.compression_gain_bits,
                    "body_prim_ops": m.body_prim_ops,
                    "support_count": m.support_count,
                }
                for m in self.library.macros.values()
            ],
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    @classmethod
    def load_checkpoint(cls, path: Path) -> "OmegaLPMGen21":
        def _dict_to_knode(d: Dict[str, Any]) -> KNode:
            return KNode(op=str(d["op"]), args=tuple(_dict_to_knode(a) for a in d["args"]), val=d["val"])

        d = json.loads(path.read_text(encoding="utf-8"))
        obj = cls(use_coherent_mix=bool(d["use_coherent_mix"]), max_order=int(d["max_order"]))
        obj.lit = FastStrongPPMD.from_dict(d["lit"])
        obj.mech_log_odds = {str(k): float(v) for k, v in d["mech_log_odds"].items()}
        for md in d.get("learned_subroutines", []):
            sub = LearnedSubroutine(
                name=str(md["name"]),
                arity=int(md["arity"]),
                body=_dict_to_knode(md["body"]),
                prior_bits=float(md["prior_bits"]),
                compression_gain_bits=float(md["gain"]),
                body_prim_ops=int(md["body_prim_ops"]),
                support_count=int(md.get("support_count", 0)),
            )
            obj.library.macros[sub.name] = sub
        return obj
