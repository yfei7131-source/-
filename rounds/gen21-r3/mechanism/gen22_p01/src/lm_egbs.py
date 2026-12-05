"""PROJECT Ω / Gen-22-P01 (A01): Core M3 (LM-EGBS) Engine.

Implements:
  1. Cost-Indexed Bottom-Up Search (`BeeTrack`, inspired by Bee Search [Ameen & Lelis, JAIR 2023]):
     - Exact quantized 0.1-bit integer cost buckets (20=var, 25=const, 28=binary_op, 18=unary_macro, 22=ro_macro)
     - ZERO fixed `elem_cap=32` or `b_cap=8` truncation cliffs (candidate completeness preserved!)
     - Strict **Variable Permutation Invariance**: all atom orderings, commutative canonicalizations,
       and bucket traversals are determined purely by data signatures (never variable index `vi`).
  2. Strict Dual-Track Physical Isolation (`Track 0` pi_0 vs `Track L` pi_L):
     - Completely disjoint signature banks (`B_0`, `B_L`), cost buckets (`Q_0`, `Q_L`), and modular banks.
     - Work-Weighted Deficit Round-Robin Levin-Mixture Scheduler:
       Track 0 receives `(1 - lambda)` share of true work units (arithmetic ops + hash lookups + hash inserts),
       Track L receives `lambda` share. Even with 100 corrupted unary/binary macros in Track L,
       Work_mix(T0*) <= Work_0(T0*) / (1 - lambda) + O(1) strictly holds!
  3. Read-Only Partial-Inverse Macro-MITM (`RO-Macro-MITM`):
     - Zero bank writes for binary macros (`ROBinaryMacro`).
     - Yields chunked probes (<= 4 RO macros per scheduling quantum) so adversarial library size |L_2^ro|
       cannot cause single-step work spikes!
  4. Exact MDL Verification & Strict `<ABSTAIN>` Semantics:
     - Fixes Gen-21-R2 Defect D1 cleanly inside the prototype (`solved_ok()` requires `cost <= null_bits - 4.5`).
     - Ambiguity check over top solutions within `min_cost + 1.0 bit`, PLUS demo-colliding variable ambiguity
       check (ensuring permutation-invariant `<ABSTAIN>` when distinct variables share identical demo columns
       but differ on the query!).
     - Cooperative external stop callback (`should_stop() -> bool`) ready for future A02 metering integration.
"""

from __future__ import annotations

import math
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Generator, List, Optional, Sequence, Set, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[5]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
if str(_R2_SRC) not in sys.path:
    sys.path.insert(0, str(_R2_SRC))

from omega_lpm_r2 import BINARY_OPS, COMMUTATIVE_OPS, KNode  # noqa: E402

from egraph_sleep import KnowledgeState, ROBinaryMacro, UnaryMacro, eval_template_point  # noqa: E402


# Exact 0.1-bit integer cost units matching Ω-LPM-R2 bit scale
COST_VAR = 20        # 2.0 bits
COST_CONST = 25      # 2.5 bits
COST_BINOP = 28      # 2.8 bits
COST_VARIADIC = 22   # 2.2 bits
MIN_MDL_GAIN_BITS = 4.5
OVERFLOW_LIMIT = 100_000_000


def _is_prime(n: int) -> bool:
    if n < 2:
        return False
    for d in range(2, int(n ** 0.5) + 1):
        if n % d == 0:
            return False
    return True


def _eval_knode_with_knowledge(
    node: KNode,
    inputs: Tuple[int, ...],
    unary_map: Dict[str, UnaryMacro],
    ro_map: Dict[str, ROBinaryMacro],
) -> Optional[int]:
    """Evaluate an AST (supporting primitives, mod, EG_U*, EG_RO*, and VARIADIC_SUM) on a single input tuple."""
    op = node.op
    if op == "var" and node.val is not None:
        return inputs[node.val]
    if op == "const" and node.val is not None:
        return node.val
    if op == "SUM_ALL":
        total = 0
        for a in node.args:
            v = _eval_knode_with_knowledge(a, inputs, unary_map, ro_map)
            if v is None:
                return None
            total += v
            if abs(total) > OVERFLOW_LIMIT:
                return None
        return total
    if op in unary_map:
        v0 = _eval_knode_with_knowledge(node.args[0], inputs, unary_map, ro_map)
        if v0 is None:
            return None
        return eval_template_point(unary_map[op].body, (v0,))
    if op in ro_map:
        v0 = _eval_knode_with_knowledge(node.args[0], inputs, unary_map, ro_map)
        v1 = _eval_knode_with_knowledge(node.args[1], inputs, unary_map, ro_map)
        if v0 is None or v1 is None:
            return None
        m = ro_map[op]
        res = m.coeff_a * v0 + m.coeff_b * v1 + m.offset_c
        return None if abs(res) > OVERFLOW_LIMIT else res
    if len(node.args) != 2:
        return None
    a0 = _eval_knode_with_knowledge(node.args[0], inputs, unary_map, ro_map)
    a1 = _eval_knode_with_knowledge(node.args[1], inputs, unary_map, ro_map)
    if a0 is None or a1 is None:
        return None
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
    return None if abs(res) > OVERFLOW_LIMIT else res


@dataclass
class TrackCounters:
    candidate_evals: int = 0
    novel_regs: int = 0
    dup_hits: int = 0
    prim_arith_ops: int = 0
    hash_lookups: int = 0
    hash_inserts: int = 0
    mitm_probes: int = 0
    ro_macro_probes: int = 0
    mod_probes: int = 0
    max_cost_level_reached: int = 0
    cost_levels_visited: List[int] = field(default_factory=list)

    @property
    def work_units(self) -> int:
        """Exact honest work-unit metric: arithmetic ops + 2*hash_lookups + 3*hash_inserts."""
        return self.prim_arith_ops + 2 * self.hash_lookups + 3 * self.hash_inserts


@dataclass(frozen=True, slots=True)
class BucketEntry:
    cost_tenths: int
    sig: Tuple[int, ...]
    shape_key: str  # Variable-index-free canonical tie-break key!
    node: KNode
    is_const: bool


class BeeTrack:
    """Single isolated cost-indexed bottom-up search track (either pure Track 0 or Track L).

    Guarantees:
      - Zero fixed `elem_cap=32` or `b_cap=8` truncation cliffs.
      - Strict variable permutation invariance (ordering uses data signature tuples, never variable indices).
      - Yields after every atomic evaluation or bounded chunk of <= 4 RO-Macro-MITM probes,
        enabling exact work-weighted dual-track interleaving.
    """

    def __init__(
        self,
        track_name: str,
        samples: Sequence[Tuple[Tuple[int, ...], int]],
        library: Optional[KnowledgeState] = None,
        allow_unary_macros: bool = False,
        allow_ro_binary_macros: bool = False,
        allow_variadic: bool = False,
        max_cost_tenths: int = 260,
        ro_probe_chunk: int = 4,
    ):
        self.track_name = track_name
        self.samples = samples
        self.n_samples = len(samples)
        self.arity = len(samples[0][0])
        self.target_sig = tuple(y for _, y in samples)
        self.target_nonneg = all(z >= 0 for z in self.target_sig)
        self.target_max = max(self.target_sig)
        self.target_min = min(self.target_sig)

        self.null_bits = self.n_samples * math.log2(max(4, self.target_max - self.target_min + 2))
        self.max_valid_cost_bits = self.null_bits - MIN_MDL_GAIN_BITS + 1e-9

        self.library = library if library is not None else KnowledgeState()
        self.unary_macros: Tuple[UnaryMacro, ...] = self.library.unary_macros if allow_unary_macros else ()
        self.ro_binary_macros: Tuple[ROBinaryMacro, ...] = self.library.ro_binary_macros if allow_ro_binary_macros else ()
        self.allow_variadic = allow_variadic and self.library.enable_variadic_sum and self.arity >= 3
        self.max_cost_tenths = max_cost_tenths
        self.ro_probe_chunk = max(1, ro_probe_chunk)

        # On-demand prime moduli for small non-negative bounded targets (matching R2 domain)
        self.moduli: List[int] = []
        if self.target_nonneg and 2 <= self.target_max <= 30:
            for p_cand in range(max(3, self.target_max + 1), min(32, self.target_max + 10)):
                if _is_prime(p_cand):
                    self.moduli.append(p_cand)

        # Completely private state (ZERO shared mutable state across tracks!)
        self.bank: Dict[Tuple[int, ...], Tuple[int, str, KNode]] = {}
        self.buckets: Dict[int, List[BucketEntry]] = defaultdict(list)
        self.mod_banks: Dict[int, Dict[Tuple[int, ...], Tuple[int, str, KNode]]] = {p: {} for p in self.moduli}
        self.solutions: List[Tuple[float, str, KNode]] = []
        self.best_sol_cost: float = float("inf")
        self.counters = TrackCounters()
        self.exhausted = False

        # Track colliding input columns for permutation-invariant unidentifiability detection
        self.var_sig_groups: Dict[Tuple[int, ...], List[int]] = defaultdict(list)
        self._init_var_groups()
        self._gen: Generator[None, None, None] = self._run_generator()

    def _init_var_groups(self) -> None:
        for vi in range(self.arity):
            sig = tuple(inp[vi] for inp, _ in self.samples)
            self.var_sig_groups[sig].append(vi)

    def solved_ok(self) -> bool:
        return bool(self.solutions) and self.best_sol_cost <= self.max_valid_cost_bits

    def _record_solution(self, cost_bits: float, shape_key: str, node: KNode) -> None:
        self.solutions.append((cost_bits, shape_key, node))
        if cost_bits < self.best_sol_cost:
            self.best_sol_cost = cost_bits

    def _canonical_comm(self, op: str, e1: BucketEntry, e2: BucketEntry) -> Tuple[KNode, str]:
        if op in COMMUTATIVE_OPS:
            k1 = (e1.cost_tenths, e1.sig, e1.shape_key)
            k2 = (e2.cost_tenths, e2.sig, e2.shape_key)
            if k2 < k1:
                return KNode(op, (e2.node, e1.node)), f"{op}({e2.shape_key},{e1.shape_key})"
        return KNode(op, (e1.node, e2.node)), f"{op}({e1.shape_key},{e2.shape_key})"

    def _check_primitive_mitm(self, node: KNode, cost_tenths: int, sig: Tuple[int, ...], shape_key: str) -> None:
        c_bits = cost_tenths / 10.0
        n = self.n_samples
        tgt = self.target_sig

        if sig == tgt:
            self._record_solution(c_bits, shape_key, node)

        # Exact GCD modulus check (matches R2)
        if self.target_nonneg and node.op not in ("const", "mod"):
            g = 0
            for sv, tz in zip(sig, tgt):
                g = math.gcd(g, abs(sv - tz))
                if g == 1:
                    break
            self.counters.prim_arith_ops += n
            if self.target_max < g <= 256:
                cand_ps = [g]
                if not _is_prime(g):
                    for d in range(self.target_max + 1, min(g, 64)):
                        if g % d == 0 and _is_prime(d):
                            cand_ps.append(d)
                            break
                for p_val in cand_ps:
                    if all((sv % p_val) == tz for sv, tz in zip(sig, tgt)):
                        m_cost = c_bits + 2.5 + math.log2(p_val) * 0.5
                        self._record_solution(m_cost, f"mod({shape_key},{p_val})", KNode("mod", (node, KNode("const", val=p_val))))
                        break

        if c_bits >= self.best_sol_cost:
            return

        # 1. add MITM
        rem_add = tuple(t - s for t, s in zip(tgt, sig))
        self.counters.prim_arith_ops += n
        self.counters.hash_lookups += 1
        self.counters.mitm_probes += 1
        hit = self.bank.get(rem_add)
        if hit is not None:
            hc, hsk, hnd = hit
            self._record_solution(c_bits + hc / 10.0 + 2.8, f"add_m({min(shape_key, hsk)},{max(shape_key, hsk)})", KNode("add", (node, hnd)))

        # 2. sub MITM (both directions)
        rem_sub1 = tuple(s - t for t, s in zip(tgt, sig))
        rem_sub2 = tuple(s + t for t, s in zip(tgt, sig))
        self.counters.prim_arith_ops += 2 * n
        self.counters.hash_lookups += 2
        self.counters.mitm_probes += 2
        hit1 = self.bank.get(rem_sub1)
        if hit1 is not None:
            hc, hsk, hnd = hit1
            self._record_solution(c_bits + hc / 10.0 + 2.8, f"sub({shape_key},{hsk})", KNode("sub", (node, hnd)))
        hit2 = self.bank.get(rem_sub2)
        if hit2 is not None:
            hc, hsk, hnd = hit2
            self._record_solution(c_bits + hc / 10.0 + 2.8, f"sub({hsk},{shape_key})", KNode("sub", (hnd, node)))

        # 3. exact mul MITM
        if all(s != 0 and (t % s == 0) for t, s in zip(tgt, sig)):
            rem_mul = tuple(t // s for t, s in zip(tgt, sig))
            self.counters.prim_arith_ops += n
            self.counters.hash_lookups += 1
            self.counters.mitm_probes += 1
            hit_m = self.bank.get(rem_mul)
            if hit_m is not None:
                hc, hsk, hnd = hit_m
                self._record_solution(c_bits + hc / 10.0 + 2.8, f"mul_m({min(shape_key, hsk)},{max(shape_key, hsk)})", KNode("mul", (node, hnd)))

        # 4. non-negative xor MITM
        if self.target_nonneg and all(s >= 0 for s in sig):
            rem_xor = tuple(t ^ s for t, s in zip(tgt, sig))
            self.counters.prim_arith_ops += n
            self.counters.hash_lookups += 1
            self.counters.mitm_probes += 1
            hit_x = self.bank.get(rem_xor)
            if hit_x is not None:
                hc, hsk, hnd = hit_x
                self._record_solution(c_bits + hc / 10.0 + 2.8, f"xor_m({min(shape_key, hsk)},{max(shape_key, hsk)})", KNode("xor", (node, hnd)))

        # 5. modular add MITM (on-demand small bounded targets)
        if self.moduli and node.op not in ("const", "mod"):
            for p_val in self.moduli:
                mb = self.mod_banks[p_val]
                msig = tuple(s % p_val for s in sig)
                rem_m = tuple((t - ms) % p_val for t, ms in zip(tgt, msig))
                self.counters.prim_arith_ops += 2 * n
                self.counters.hash_lookups += 1
                self.counters.mod_probes += 1
                hit_mp = mb.get(rem_m)
                if hit_mp is not None:
                    hc, hsk, hnd = hit_mp
                    c_tot = c_bits + hc / 10.0 + 2.8 + 2.5 + math.log2(p_val) * 0.5
                    self._record_solution(
                        c_tot,
                        f"mod(add({min(shape_key, hsk)},{max(shape_key, hsk)}),{p_val})",
                        KNode("mod", (KNode("add", (node, hnd)), KNode("const", val=p_val))),
                    )
                prev_m = mb.get(msig)
                self.counters.hash_lookups += 1
                if prev_m is None or cost_tenths < prev_m[0]:
                    mb[msig] = (cost_tenths, shape_key, node)
                    self.counters.hash_inserts += 1

    def _check_ro_macro_mitm_chunked(
        self,
        node: KNode,
        cost_tenths: int,
        sig: Tuple[int, ...],
        shape_key: str,
    ) -> Generator[None, None, None]:
        """Read-Only Partial-Inverse Macro-MITM yielding every `ro_probe_chunk` macros.

        ZERO bank writes; bounded per-yield work even when |L_2^ro| = 100 corrupted macros!
        """
        if not self.ro_binary_macros:
            return
        c_bits = cost_tenths / 10.0
        if c_bits >= self.best_sol_cost:
            return
        n = self.n_samples
        tgt = self.target_sig

        checked_in_chunk = 0
        for m in self.ro_binary_macros:
            a, b, off = m.coeff_a, m.coeff_b, m.offset_c
            mc_bits = m.cost_tenths / 10.0

            # Case A: sig is u1 -> check u2 = (tgt - off - a*sig) / b in bank
            if all((t - off - a * s) % b == 0 for t, s in zip(tgt, sig)):
                rem_u2 = tuple((t - off - a * s) // b for t, s in zip(tgt, sig))
                self.counters.prim_arith_ops += 2 * n
                self.counters.hash_lookups += 1
                self.counters.ro_macro_probes += 1
                hit = self.bank.get(rem_u2)
                if hit is not None:
                    hc, hsk, hnd = hit
                    self._record_solution(c_bits + hc / 10.0 + mc_bits, f"{m.name}({shape_key},{hsk})", KNode(m.name, (node, hnd)))
            else:
                self.counters.prim_arith_ops += n
                self.counters.ro_macro_probes += 1

            # Case B: sig is u2 -> check u1 = (tgt - off - b*sig) / a in bank
            if all((t - off - b * s) % a == 0 for t, s in zip(tgt, sig)):
                rem_u1 = tuple((t - off - b * s) // a for t, s in zip(tgt, sig))
                self.counters.prim_arith_ops += 2 * n
                self.counters.hash_lookups += 1
                self.counters.ro_macro_probes += 1
                hit = self.bank.get(rem_u1)
                if hit is not None:
                    hc, hsk, hnd = hit
                    self._record_solution(c_bits + hc / 10.0 + mc_bits, f"{m.name}({hsk},{shape_key})", KNode(m.name, (hnd, node)))
            else:
                self.counters.prim_arith_ops += n
                self.counters.ro_macro_probes += 1

            # Case C: modular RO-Macro-MITM: (a*u1 + b*u2 + off) % p == tgt
            if self.moduli and node.op not in ("const", "mod"):
                for p_val in self.moduli:
                    mb = self.mod_banks[p_val]
                    msig = tuple(s % p_val for s in sig)
                    mod_extra = 2.5 + math.log2(p_val) * 0.5
                    if b % p_val != 0:
                        inv_b = pow(b % p_val, -1, p_val)
                        rem_m2 = tuple(((t - off - a * ms) * inv_b) % p_val for t, ms in zip(tgt, msig))
                        self.counters.prim_arith_ops += 2 * n
                        self.counters.hash_lookups += 1
                        self.counters.ro_macro_probes += 1
                        self.counters.mod_probes += 1
                        hit = mb.get(rem_m2)
                        if hit is not None:
                            hc, hsk, hnd = hit
                            self._record_solution(
                                c_bits + hc / 10.0 + mc_bits + mod_extra,
                                f"mod({m.name}({shape_key},{hsk}),{p_val})",
                                KNode("mod", (KNode(m.name, (node, hnd)), KNode("const", val=p_val))),
                            )
                    if a % p_val != 0:
                        inv_a = pow(a % p_val, -1, p_val)
                        rem_m1 = tuple(((t - off - b * ms) * inv_a) % p_val for t, ms in zip(tgt, msig))
                        self.counters.prim_arith_ops += 2 * n
                        self.counters.hash_lookups += 1
                        self.counters.ro_macro_probes += 1
                        self.counters.mod_probes += 1
                        hit = mb.get(rem_m1)
                        if hit is not None:
                            hc, hsk, hnd = hit
                            self._record_solution(
                                c_bits + hc / 10.0 + mc_bits + mod_extra,
                                f"mod({m.name}({hsk},{shape_key}),{p_val})",
                                KNode("mod", (KNode(m.name, (hnd, node)), KNode("const", val=p_val))),
                            )

            checked_in_chunk += 1
            if checked_in_chunk >= self.ro_probe_chunk:
                checked_in_chunk = 0
                yield  # Yield control back to work-weighted dual-track scheduler!

    def _register_and_yield(
        self,
        node: KNode,
        cost_tenths: int,
        sig: Tuple[int, ...],
        shape_key: str,
        is_const: bool = False,
    ) -> Generator[None, None, None]:
        self.counters.candidate_evals += 1
        self.counters.hash_lookups += 1
        prev = self.bank.get(sig)
        if prev is None or cost_tenths < prev[0]:
            self.counters.novel_regs += 1
            self.counters.hash_inserts += 1
            self.bank[sig] = (cost_tenths, shape_key, node)
            self.buckets[cost_tenths].append(BucketEntry(cost_tenths, sig, shape_key, node, is_const))
            self._check_primitive_mitm(node, cost_tenths, sig, shape_key)
            if self.ro_binary_macros:
                yield from self._check_ro_macro_mitm_chunked(node, cost_tenths, sig, shape_key)
        else:
            self.counters.dup_hits += 1
            # Still record competing equal/near-equal cost ASTs that exactly match target_sig for ambiguity abstention!
            if sig == self.target_sig and cost_tenths <= prev[0] + 10:
                self._record_solution(cost_tenths / 10.0, shape_key, node)
        yield

    def _eval_binary_sig(self, op: str, sa: Tuple[int, ...], sb: Tuple[int, ...]) -> Optional[Tuple[int, ...]]:
        self.counters.prim_arith_ops += self.n_samples
        if op == "add":
            r = tuple(a + b for a, b in zip(sa, sb))
        elif op == "sub":
            r = tuple(a - b for a, b in zip(sa, sb))
        elif op == "mul":
            r = tuple(a * b for a, b in zip(sa, sb))
        elif op == "max":
            r = tuple(a if a >= b else b for a, b in zip(sa, sb))
        elif op == "xor":
            if any(a < 0 or b < 0 for a, b in zip(sa, sb)):
                return None
            r = tuple(a ^ b for a, b in zip(sa, sb))
        else:
            return None
        if any(abs(v) > OVERFLOW_LIMIT for v in r):
            return None
        return r

    def _eval_unary_macro_sig(self, um: UnaryMacro, sa: Tuple[int, ...]) -> Optional[Tuple[int, ...]]:
        self.counters.prim_arith_ops += self.n_samples * max(1, um.body_prim_ops)
        out: List[int] = []
        for x in sa:
            v = eval_template_point(um.body, (x,))
            if v is None or abs(v) > OVERFLOW_LIMIT:
                return None
            out.append(v)
        return tuple(out)

    def _next_reachable_cost(self, prev_cost: int) -> Optional[int]:
        """Find the smallest exact cost level > prev_cost achievable from currently populated buckets."""
        keys = sorted(self.buckets.keys())
        nxt: Optional[int] = None
        for c1 in keys:
            # Unary macros
            for um in self.unary_macros:
                cu = c1 + um.cost_tenths
                if prev_cost < cu <= self.max_cost_tenths and (nxt is None or cu < nxt):
                    nxt = cu
            # Binary elementary ops
            for c2 in keys:
                if c2 < c1:
                    continue
                cb = c1 + c2 + COST_BINOP
                if prev_cost < cb <= self.max_cost_tenths and (nxt is None or cb < nxt):
                    nxt = cb
        return nxt

    def _run_generator(self) -> Generator[None, None, None]:
        # 1. Seed atoms in STRICTLY VARIABLE-PERMUTATION-INVARIANT canonical signature order!
        self.counters.cost_levels_visited.append(COST_VAR)
        self.counters.max_cost_level_reached = COST_VAR
        for sig in sorted(self.var_sig_groups.keys()):
            rep_vi = self.var_sig_groups[sig][0]
            sk = f"var[{sig}]"
            yield from self._register_and_yield(KNode("var", val=rep_vi), COST_VAR, sig, sk, is_const=False)

        # Optional permutation-invariant variadic fold SUM_ALL(v0, ..., v_{k-1}) in Track L for k >= 3
        if self.allow_variadic:
            sum_sig = tuple(sum(inp) for inp, _ in self.samples)
            self.counters.prim_arith_ops += self.n_samples * self.arity
            if all(abs(v) <= OVERFLOW_LIMIT for v in sum_sig):
                # Order args canonically by signature so AST is permutation-invariant
                ordered_vars = tuple(
                    KNode("var", val=vi)
                    for sig in sorted(self.var_sig_groups.keys())
                    for vi in self.var_sig_groups[sig]
                )
                yield from self._register_and_yield(
                    KNode("SUM_ALL", ordered_vars),
                    COST_VARIADIC,
                    sum_sig,
                    "SUM_ALL",
                    is_const=False,
                )

        self.counters.cost_levels_visited.append(COST_CONST)
        self.counters.max_cost_level_reached = COST_CONST
        for cv in (1, 2, 3):
            csig = (cv,) * self.n_samples
            yield from self._register_and_yield(KNode("const", val=cv), COST_CONST, csig, f"const[{cv}]", is_const=True)

        # 2. Exact monotone cost-level bottom-up enumeration (ZERO hard cap truncation!)
        cur_cost = COST_CONST
        while True:
            target_c = self._next_reachable_cost(cur_cost)
            if target_c is None:
                break
            cur_cost = target_c
            self.counters.cost_levels_visited.append(target_c)
            self.counters.max_cost_level_reached = target_c

            # 2a. Unary macros in Track L at exact cost c_arg + um.cost_tenths == target_c
            # (Rev 1/1: disallow immediate self-nesting u(u(x)) to prevent runaway x^4 -> x^8 -> x^16 chains)
            if self.unary_macros:
                unary_names = {u.name for u in self.unary_macros}
                for um in self.unary_macros:
                    c_arg = target_c - um.cost_tenths
                    if c_arg not in self.buckets:
                        continue
                    src = sorted(self.buckets[c_arg], key=lambda e: (e.sig, e.shape_key))
                    for ent in src:
                        if ent.is_const or ent.node.op in unary_names:
                            continue
                        r = self._eval_unary_macro_sig(um, ent.sig)
                        if r is not None:
                            yield from self._register_and_yield(
                                KNode(um.name, (ent.node,)),
                                target_c,
                                r,
                                f"{um.name}({ent.shape_key})",
                                is_const=False,
                            )

            # 2b. Binary elementary ops at exact cost c1 + c2 + COST_BINOP == target_c
            need = target_c - COST_BINOP
            bucket_keys = sorted(self.buckets.keys())
            for c1 in bucket_keys:
                c2 = need - c1
                if c2 < c1 or c2 not in self.buckets:
                    continue
                b1 = sorted(self.buckets[c1], key=lambda e: (e.sig, e.shape_key))
                b2 = sorted(self.buckets[c2], key=lambda e: (e.sig, e.shape_key))
                for i, e1 in enumerate(b1):
                    j_start = i if c1 == c2 else 0
                    for j in range(j_start, len(b2)):
                        e2 = b2[j]
                        # Rev 1/1: skip pure (const, const) binary pairs (constants only combine with expressions)
                        if e1.is_const and e2.is_const:
                            continue
                        same = (c1 == c2 and i == j)
                        for op in BINARY_OPS:
                            if same and op in ("sub", "xor", "max"):
                                continue
                            if op == "mul" and (
                                (e1.node.op == "const" and e1.node.val == 1)
                                or (e2.node.op == "const" and e2.node.val == 1)
                            ):
                                continue
                            r = self._eval_binary_sig(op, e1.sig, e2.sig)
                            if r is not None:
                                nd, sk = self._canonical_comm(op, e1, e2)
                                yield from self._register_and_yield(nd, target_c, r, sk, is_const=False)
                        if not same:
                            r_rev = self._eval_binary_sig("sub", e2.sig, e1.sig)
                            if r_rev is not None:
                                yield from self._register_and_yield(
                                    KNode("sub", (e2.node, e1.node)),
                                    target_c,
                                    r_rev,
                                    f"sub({e2.shape_key},{e1.shape_key})",
                                    is_const=False,
                                )

        self.exhausted = True

    def step(self) -> bool:
        """Advance this track by exactly one atomic step. Returns False if exhausted."""
        if self.exhausted:
            return False
        try:
            next(self._gen)
            return True
        except StopIteration:
            self.exhausted = True
            return False


# ============================================================================
# 3. Dual-Track Work-Weighted Levin-Mixture Engine (`LMEGBSSolver`)
# ============================================================================

@dataclass
class EpisodeResult:
    arm_id: str
    status: str
    prediction: Optional[int]
    ast_pretty: Optional[str]
    mdl_gain_bits: float
    winning_track: str
    used_macros: Tuple[str, ...]
    candidate_evals: int
    novel_regs: int
    dup_hits: int
    prim_arith_ops: int
    hash_lookups: int
    hash_inserts: int
    mitm_probes: int
    ro_macro_probes: int
    mod_probes: int
    sched_ticks: int
    total_work_units: int
    track0_work_units: int
    trackL_work_units: int
    bank0_size: int
    bankL_size: int
    max_cost_level_track0: int
    max_cost_level_trackL: int


class LMEGBSSolver:
    """M3 (LM-EGBS) Dual-Track Cost-Indexed Levin-Mixture Synthesizer.

    Supports all preregistered M3 / ablation configurations cleanly:
      - `A1_Bee_Pi0`: lambda=0.0, pure Track 0, zero library
      - `M3_RO_Only`: single track with RO-Macro-MITM only (zero macro bank writes)
      - `M3_Full_lam020` / `M3_Full_lam035` / arbitrary lambda in (0, 1):
        strictly isolated Track 0 + Track L interleaved by exact Work-Weighted Deficit scheduling.
    """

    def __init__(
        self,
        arm_id: str,
        library: Optional[KnowledgeState] = None,
        lam: float = 0.20,
        ro_only_mode: bool = False,
        max_cost_tenths: int = 260,
    ):
        if not (0.0 <= lam < 1.0):
            raise ValueError(f"lambda must lie in [0, 1), got {lam}")
        self.arm_id = arm_id
        self.library = library if library is not None else KnowledgeState()
        self.lam = lam
        self.ro_only_mode = ro_only_mode
        self.max_cost_tenths = max_cost_tenths
        self.unary_map = {m.name: m for m in self.library.unary_macros}
        self.ro_map = {m.name: m for m in self.library.ro_binary_macros}

    def _collect_used_macros(self, node: KNode) -> Tuple[str, ...]:
        used: Set[str] = set()

        def _walk(nd: KNode) -> None:
            if nd.op in self.unary_map or nd.op in self.ro_map or nd.op == "SUM_ALL":
                used.add(nd.op)
            for a in nd.args:
                _walk(a)

        _walk(node)
        return tuple(sorted(used))

    def _check_colliding_var_ambiguity(
        self,
        node: KNode,
        query_inputs: Tuple[int, ...],
        var_sig_groups: Dict[Tuple[int, ...], List[int]],
    ) -> bool:
        """Return True if any used variable shares identical demo column with another var whose query value differs."""
        used_vars = node.collect_vars()
        for group in var_sig_groups.values():
            if len(group) > 1 and any(vi in used_vars for vi in group):
                q_vals = {query_inputs[vi] for vi in group}
                if len(q_vals) > 1:
                    return True
        return False

    def _finalize_from_tracks(
        self,
        track0: BeeTrack,
        trackL: Optional[BeeTrack],
        query_inputs: Tuple[int, ...],
        sched_ticks: int,
        external_stopped: bool,
    ) -> EpisodeResult:
        c0 = track0.counters
        cL = trackL.counters if trackL is not None else TrackCounters()

        def _make(
            status: str,
            pred: Optional[int],
            ast_nd: Optional[KNode],
            mdl_gain: float,
            win_tr: str,
        ) -> EpisodeResult:
            return EpisodeResult(
                arm_id=self.arm_id,
                status=status,
                prediction=pred,
                ast_pretty=ast_nd.pretty() if ast_nd is not None else None,
                mdl_gain_bits=round(mdl_gain, 3),
                winning_track=win_tr,
                used_macros=self._collect_used_macros(ast_nd) if ast_nd is not None else (),
                candidate_evals=c0.candidate_evals + cL.candidate_evals,
                novel_regs=c0.novel_regs + cL.novel_regs,
                dup_hits=c0.dup_hits + cL.dup_hits,
                prim_arith_ops=c0.prim_arith_ops + cL.prim_arith_ops,
                hash_lookups=c0.hash_lookups + cL.hash_lookups,
                hash_inserts=c0.hash_inserts + cL.hash_inserts,
                mitm_probes=c0.mitm_probes + cL.mitm_probes,
                ro_macro_probes=c0.ro_macro_probes + cL.ro_macro_probes,
                mod_probes=c0.mod_probes + cL.mod_probes,
                sched_ticks=sched_ticks,
                total_work_units=c0.work_units + cL.work_units,
                track0_work_units=c0.work_units,
                trackL_work_units=cL.work_units,
                bank0_size=len(track0.bank),
                bankL_size=len(trackL.bank) if trackL is not None else 0,
                max_cost_level_track0=c0.max_cost_level_reached,
                max_cost_level_trackL=cL.max_cost_level_reached,
            )

        if external_stopped:
            return _make("ABSTAIN_EXTERNAL_DEADLINE", None, None, 0.0, "none")

        all_sols: List[Tuple[float, str, str, KNode]] = [
            (c, sk, "track0", nd) for c, sk, nd in track0.solutions
        ]
        if trackL is not None:
            all_sols.extend((c, sk, "trackL", nd) for c, sk, nd in trackL.solutions)

        if not all_sols:
            return _make("ABSTAIN_OP_BUDGET_EXHAUSTED", None, None, 0.0, "none")

        # Deterministic variable-index-independent ordering!
        all_sols.sort(key=lambda t: (round(t[0], 6), t[3].size(), t[1], t[2]))
        min_cost = all_sols[0][0]
        mdl_gain = track0.null_bits - min_cost
        if mdl_gain < MIN_MDL_GAIN_BITS - 1e-9:
            return _make("ABSTAIN_LOW_MDL_GAIN", None, None, mdl_gain, "none")

        # Check all top solutions within min_cost + 1.0 bit for prediction uniqueness
        top = [t for t in all_sols if t[0] <= min_cost + 1.0][:16]
        preds: Set[int] = set()
        for _c, _sk, _tr, nd in top:
            if self._check_colliding_var_ambiguity(nd, query_inputs, track0.var_sig_groups):
                return _make("ABSTAIN_AMBIGUOUS_ASTS", None, None, mdl_gain, "none")
            pv = _eval_knode_with_knowledge(nd, query_inputs, self.unary_map, self.ro_map)
            if pv is not None:
                preds.add(pv)

        if len(preds) != 1:
            return _make("ABSTAIN_AMBIGUOUS_ASTS", None, None, mdl_gain, "none")

        win_cost, _win_sk, win_tr, win_nd = top[0]
        return _make("SOLVED", next(iter(preds)), win_nd, track0.null_bits - win_cost, win_tr)

    def solve(
        self,
        samples: Sequence[Tuple[Tuple[int, ...], int]],
        query_inputs: Tuple[int, ...],
        op_budget: int = 1800,
        work_budget: Optional[int] = None,
        should_stop: Optional[Callable[[], bool]] = None,
    ) -> EpisodeResult:
        """Run deterministic LM-EGBS synthesis with optional op_budget, work_budget, and external stop hook."""
        if should_stop is not None and should_stop():
            return EpisodeResult(
                arm_id=self.arm_id, status="ABSTAIN_EXTERNAL_DEADLINE", prediction=None,
                ast_pretty=None, mdl_gain_bits=0.0, winning_track="none", used_macros=(),
                candidate_evals=0, novel_regs=0, dup_hits=0, prim_arith_ops=0,
                hash_lookups=0, hash_inserts=0, mitm_probes=0, ro_macro_probes=0,
                mod_probes=0, sched_ticks=0, total_work_units=0, track0_work_units=0,
                trackL_work_units=0, bank0_size=0, bankL_size=0,
                max_cost_level_track0=0, max_cost_level_trackL=0,
            )

        if len(samples) < 4:
            return EpisodeResult(
                arm_id=self.arm_id, status="ABSTAIN_FEW_SAMPLES", prediction=None,
                ast_pretty=None, mdl_gain_bits=0.0, winning_track="none", used_macros=(),
                candidate_evals=0, novel_regs=0, dup_hits=0, prim_arith_ops=0,
                hash_lookups=0, hash_inserts=0, mitm_probes=0, ro_macro_probes=0,
                mod_probes=0, sched_ticks=0, total_work_units=0, track0_work_units=0,
                trackL_work_units=0, bank0_size=0, bankL_size=0,
                max_cost_level_track0=0, max_cost_level_trackL=0,
            )

        arity_in = len(samples[0][0])
        if arity_in < 1 or any(len(inp) != arity_in for inp, _ in samples) or len(query_inputs) != arity_in:
            return EpisodeResult(
                arm_id=self.arm_id, status="ABSTAIN_ARITY_MISMATCH", prediction=None,
                ast_pretty=None, mdl_gain_bits=0.0, winning_track="none", used_macros=(),
                candidate_evals=0, novel_regs=0, dup_hits=0, prim_arith_ops=0,
                hash_lookups=0, hash_inserts=0, mitm_probes=0, ro_macro_probes=0,
                mod_probes=0, sched_ticks=0, total_work_units=0, track0_work_units=0,
                trackL_work_units=0, bank0_size=0, bankL_size=0,
                max_cost_level_track0=0, max_cost_level_trackL=0,
            )

        if self.ro_only_mode:
            track0 = BeeTrack(
                "track0_ro",
                samples,
                library=self.library,
                allow_unary_macros=False,
                allow_ro_binary_macros=True,
                allow_variadic=False,
                max_cost_tenths=self.max_cost_tenths,
            )
            trackL: Optional[BeeTrack] = None
        else:
            track0 = BeeTrack(
                "track0",
                samples,
                library=None,
                allow_unary_macros=False,
                allow_ro_binary_macros=False,
                allow_variadic=False,
                max_cost_tenths=self.max_cost_tenths,
            )
            trackL = (
                BeeTrack(
                    "trackL",
                    samples,
                    library=self.library,
                    allow_unary_macros=True,
                    allow_ro_binary_macros=True,
                    allow_variadic=True,
                    max_cost_tenths=self.max_cost_tenths,
                )
                if self.lam > 0.0
                else None
            )

        sched_ticks = 0
        external_stopped = False

        while True:
            if should_stop is not None and should_stop():
                external_stopped = True
                break

            total_evals = track0.counters.candidate_evals + (trackL.counters.candidate_evals if trackL is not None else 0)
            total_work = track0.counters.work_units + (trackL.counters.work_units if trackL is not None else 0)
            if total_evals >= op_budget:
                break
            if work_budget is not None and total_work >= work_budget:
                break

            if track0.solved_ok() or (trackL is not None and trackL.solved_ok()):
                break

            if trackL is None or trackL.exhausted:
                if track0.exhausted:
                    break
                track0.step()
                sched_ticks += 1
            elif track0.exhausted:
                trackL.step()
                sched_ticks += 1
            else:
                # Exact Work-Weighted Levin-Mixture dispatch:
                # Guarantee W_L / (W_0 + W_L) <= lambda -> dispatch Track L iff W_L*(1-lam) < W_0*lam
                w0 = track0.counters.work_units
                wL = trackL.counters.work_units
                if wL * (1.0 - self.lam) < w0 * self.lam:
                    trackL.step()
                else:
                    track0.step()
                sched_ticks += 1

        return self._finalize_from_tracks(track0, trackL, query_inputs, sched_ticks, external_stopped)
