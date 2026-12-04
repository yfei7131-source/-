"""PROJECT Ω / Gen-21-R3 (A01): Preserved Archive of Falsified Candidate E Prototypes.

STATUS: WITHDRAWN_FALSIFIED_IN_DEV (DO NOT DEPLOY TO A03 BLIND EVALUATION).

Preserves the exact three development-stage Candidate E variants evaluated under the
pre-registered <= 2 dev tuning-revision budget:
  - `E_init` (0 revisions): L_inf expanding-prefix shell ordering + scale-debiased VOC.
    Falsified on synthetic S3 (0/16 vs A/D 8/16): bimodal costs (Atom=2.0 vs Depth-1=7.3)
    cause L_inf shell to starve asymmetric (Atom, Depth-1) pairs behind (Depth-1, Depth-1),
    compounded by Stage-1 tie-breaking eviction of `add(2, v1)` (Theorem 4).
  - `E_rev1` (Revision 1/2): Exact L_1 MDL sum-of-costs (c_i + c_j) pair ordering +
    Proposition 2 permutation-equivariant variable probing.
    Improved S1 high-arity (12/12 at 4.75ms vs D 9/12 at 7.81ms) but remained falsified
    on S3 (5/16 at 12ms, 0/16 at 4/6ms) due to Theorem 3 small-sample R^2 multiple-testing
    inflation and Theorem 4 Stage-1 tie-breaking eviction.
  - `E_rev2` (Revision 2/2 — FINAL): Phased Two-Track (`L-Core` + protected `E-Fast`
    [Var x elem_bank[:32]]) + Theorem 3 probe cap.
    Improved S1 (12/12 at 4.12ms) and S2 at 4/6ms (9/12 vs D 6/12), but remained falsified
    on S3 (5/16 vs A/D 8/16 even at 20ms) and val at 2ms (10/15 vs D 12/15), exposing
    Theorem 4 (Stage-1 tie-breaking fragility of fixed elem_cap=32).

All evaluations here are strictly confined to the disjoint validation split (`val_seed=9001`)
and an independently generated synthetic controlled dev suite (`seed=202612`).
"""

from __future__ import annotations

import gc
import math
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Tuple

import numpy as np

# Locate read-only Gen-21-R2 baseline source without modifying or duplicating it
_THIS_FILE = Path(__file__).resolve()
_REPO_ROOT = _THIS_FILE.parents[4]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
if str(_R2_SRC) not in sys.path:
    sys.path.insert(0, str(_R2_SRC))

from omega_lpm_r2 import (  # noqa: E402
    BINARY_OPS,
    CompositionalSynthesizerR2,
    KNode,
    LearnedSubroutine,
    OmegaLPMR2,
    SpanProgramInducerR2,
    SynthStatsR2,
    _INT_RE,
    _mdl_to_confidence,
    canonicalize_comm,
    eval_knode_single,
    parse_fewshot_mdl_r2,
)
from resource_guard_r2 import (  # noqa: E402
    EndToEndBudgetController,
    HardRuntimeGuard,
    enforce_output_byte_budget,
)

CANDIDATE_E_STATUS = "WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2"


def _fast_r2_precentered(a: Tuple[int, ...], y_cent: Tuple[float, ...], ss_y: float) -> float:
    n = len(a)
    if n < 2 or ss_y <= 1e-12:
        return 0.0
    ma = sum(a) / n
    num = 0.0
    da = 0.0
    for x, yc in zip(a, y_cent):
        dx = x - ma
        num += dx * yc
        da += dx * dx
    if da <= 1e-12:
        return 0.0
    r2 = (num * num) / (da * ss_y)
    return 1.0 if r2 > 1.0 else (0.0 if r2 < 0.0 else r2)


def _fast_r2_pair(a: Tuple[int, ...], b: Tuple[int, ...]) -> float:
    n = len(a)
    if n < 2:
        return 0.0
    ma = sum(a) / n
    mb = sum(b) / n
    num = da = db = 0.0
    for x, y in zip(a, b):
        dx = x - ma
        dy = y - mb
        num += dx * dy
        da += dx * dx
        db += dy * dy
    if da <= 1e-12 or db <= 1e-12:
        return 0.0
    r2 = (num * num) / (da * db)
    return 1.0 if r2 > 1.0 else (0.0 if r2 < 0.0 else r2)


class FalsifiedCandidateESynthesizer(CompositionalSynthesizerR2):
    """Unified parameterized implementation of the 3 falsified dev prototypes (`E_init`, `E_rev1`, `E_rev2`)."""

    def __init__(
        self,
        macros: Dict[str, LearnedSubroutine],
        compiled_macros: Dict[str, Callable],
        variant: str = "E_rev2",
        max_evals: int = 1800,
        use_mitm: bool = True,
        use_gcd_mod: bool = True,
        online_feedback: bool = True,
    ):
        if variant not in ("E_init", "E_rev1", "E_rev2"):
            raise ValueError(f"Unknown falsified prototype variant: {variant}")
        self.variant = variant
        super().__init__(
            macros=macros,
            compiled_macros=compiled_macros,
            max_evals=max_evals,
            use_mitm=use_mitm,
            use_gcd_mod=use_gcd_mod,
            mode=f"FALSIFIED_{variant}",
            online_feedback=online_feedback,
        )

    def _compute_voc(
        self,
        var_sigs: List[Tuple[int, ...]],
        elem_top_items: List[Tuple[float, KNode, Tuple[int, ...]]],
        elem_bank_keys: Set[Tuple[int, ...]],
        target_sig: Tuple[int, ...],
        mitm_moduli: List[int],
        stats: SynthStatsR2,
        clock: EndToEndBudgetController,
    ) -> Tuple[Dict[str, float], float, float, bool, List[Tuple[float, KNode, Tuple[int, ...]]]]:
        t0 = time.process_time()
        n = len(target_sig)
        my = sum(target_sig) / n
        y_cent = tuple(y - my for y in target_sig)
        ss_y = sum(yc * yc for yc in y_cent)

        r2_elem1 = 0.0
        scored_non_atom: List[Tuple[float, Tuple[float, KNode, Tuple[int, ...]]]] = []
        for item in elem_top_items:
            if not clock.ok("voc_e_elem"):
                break
            r2_e = _fast_r2_precentered(item[2], y_cent, ss_y)
            if r2_e > r2_elem1:
                r2_elem1 = r2_e
            if item[1].op not in ("var", "const"):
                scored_non_atom.append((r2_e, item))

        scored_non_atom.sort(key=lambda t: -t[0])
        top_q_elem = [it for _, it in scored_non_atom[:4]]
        mod_uncertain = bool(mitm_moduli) and (r2_elem1 < 0.55)

        k = len(var_sigs)
        var_imp = [_fast_r2_precentered(var_sigs[vi], y_cent, ss_y) for vi in range(k)]

        voc_scores: Dict[str, float] = {}
        best_u_delta = -1.0
        best_b_delta = -1.0

        unary_items = [(nm, mc) for nm, mc in self.macros.items() if mc.arity == 1]
        binary_items = [(nm, mc) for nm, mc in self.macros.items() if mc.arity == 2]

        for nm, mc in unary_items:
            if not clock.ok("voc_e_m"):
                break
            theta = mc.posterior_utility()
            if theta < 0.30:
                voc_scores[nm] = 0.0
                continue
            fn = self.compiled_macros[nm]
            r2_mac = -1.0
            probes: List[Tuple[float, Tuple[int, ...]]] = []
            for vi in range(k):
                if not clock.ok("voc_e_u"):
                    break
                su = fn((var_sigs[vi],))
                stats.prim_ops += mc.body_prim_ops * n
                if su is not None:
                    r2_u = _fast_r2_precentered(su, y_cent, ss_y)
                    if r2_u > var_imp[vi]:
                        var_imp[vi] = r2_u
                    if _fast_r2_pair(su, var_sigs[vi]) < 0.9999:
                        probes.append((r2_u, su))
                        r2_mac = max(r2_mac, r2_u)

            if self.variant in ("E_init", "E_rev1"):
                # Pre-Theorem-3 versions included top_q_elem in u_delta (causing multiple-testing FP inflation)
                for _ce, _nde, se in top_q_elem:
                    if not clock.ok("voc_e_uq"):
                        break
                    suq = fn((se,))
                    stats.prim_ops += mc.body_prim_ops * n
                    if suq is not None and suq not in elem_bank_keys and _fast_r2_pair(suq, se) < 0.9999:
                        r2_mac = max(r2_mac, _fast_r2_precentered(suq, y_cent, ss_y))
                top_v = list(range(min(k, 3))) if self.variant == "E_init" else sorted(range(k), key=lambda i: -var_imp[i])[:3]
                for _, pr_sig in probes[:4]:
                    for vi in top_v:
                        comb = tuple(a + b for a, b in zip(pr_sig, var_sigs[vi]))
                        if comb not in elem_bank_keys:
                            r2_mac = max(r2_mac, _fast_r2_precentered(comb, y_cent, ss_y))
            else:
                # E_rev2: Theorem 3 cap (top-2 x top-2, excluding top_q_elem from regime trigger)
                probes.sort(key=lambda t: -t[0])
                top_v = sorted(range(k), key=lambda i: -var_imp[i])[:2]
                for _, pr_sig in probes[:2]:
                    for vi in top_v:
                        comb = tuple(a + b for a, b in zip(pr_sig, var_sigs[vi]))
                        if comb not in elem_bank_keys:
                            r2_mac = max(r2_mac, _fast_r2_precentered(comb, y_cent, ss_y))

            d_r2 = (r2_mac - r2_elem1) if r2_mac >= 0.0 else -1.0
            best_u_delta = max(best_u_delta, d_r2)
            mdl_val = max(1.0, mc.compression_gain_bits)
            cost_norm = max(1.0, float(mc.body_prim_ops))
            eff_d = 0.05 if mod_uncertain else d_r2
            voc_scores[nm] = (theta * max(0.10, min(1.50, 0.70 + 1.20 * eff_d)) * mdl_val) / cost_norm

        top_v3 = sorted(range(k), key=lambda i: -var_imp[i])[:3]
        for nm, mc in binary_items:
            if not clock.ok("voc_e_m"):
                break
            theta = mc.posterior_utility()
            if theta < 0.30:
                voc_scores[nm] = 0.0
                continue
            fn = self.compiled_macros[nm]
            r2_mac = -1.0
            probes_b: List[Tuple[float, Tuple[int, ...]]] = []
            if k >= 2:
                if self.variant == "E_init":
                    checked = 0
                    for vi in range(k):
                        for vj in range(k):
                            if vi == vj:
                                continue
                            if not clock.ok("voc_e_b"):
                                break
                            sb = fn((var_sigs[vi], var_sigs[vj]))
                            stats.prim_ops += mc.body_prim_ops * n
                            if sb is not None:
                                r2_b = _fast_r2_precentered(sb, y_cent, ss_y)
                                probes_b.append((r2_b, sb))
                                r2_mac = max(r2_mac, r2_b)
                            checked += 1
                            if checked >= 6:
                                break
                        if checked >= 6:
                            break
                else:
                    for vi in top_v3:
                        for vj in top_v3:
                            if vi == vj:
                                continue
                            if not clock.ok("voc_e_b"):
                                break
                            sb = fn((var_sigs[vi], var_sigs[vj]))
                            stats.prim_ops += mc.body_prim_ops * n
                            if sb is not None:
                                r2_b = _fast_r2_precentered(sb, y_cent, ss_y)
                                probes_b.append((r2_b, sb))
                                r2_mac = max(r2_mac, r2_b)
            if self.variant in ("E_init", "E_rev1"):
                v_sub = list(range(min(k, 3))) if self.variant == "E_init" else top_v3
                for _, pr_sig in probes_b[:4]:
                    for vi in v_sub:
                        comb = tuple(a + b for a, b in zip(pr_sig, var_sigs[vi]))
                        if comb not in elem_bank_keys:
                            r2_mac = max(r2_mac, _fast_r2_precentered(comb, y_cent, ss_y))
            else:
                probes_b.sort(key=lambda t: -t[0])
                for _, pr_sig in probes_b[:2]:
                    for vi in top_v3[:2]:
                        comb = tuple(a + b for a, b in zip(pr_sig, var_sigs[vi]))
                        if comb not in elem_bank_keys:
                            r2_mac = max(r2_mac, _fast_r2_precentered(comb, y_cent, ss_y))

            d_r2 = (r2_mac - r2_elem1) if r2_mac >= 0.0 else -1.0
            best_b_delta = max(best_b_delta, d_r2)
            mdl_val = max(1.0, mc.compression_gain_bits)
            cost_norm = max(1.0, float(mc.body_prim_ops)) * 5.0
            eff_d = 0.05 if mod_uncertain else d_r2
            voc_scores[nm] = (theta * max(0.10, min(1.50, 0.70 + 1.20 * eff_d)) * mdl_val) / cost_norm

        stats.decision_cpu_ms += (time.process_time() - t0) * 1000.0
        stats.delta_r2_bin = round(best_b_delta if best_b_delta > -0.99 else 0.0, 4)
        return voc_scores, best_u_delta, best_b_delta, mod_uncertain, top_q_elem

    def synthesize(
        self,
        samples: List[Tuple[Tuple[int, ...], int]],
        query_inputs: Tuple[int, ...],
        clock: EndToEndBudgetController,
        guard: Optional[HardRuntimeGuard] = None,
    ) -> Tuple[Optional[int], Optional[KNode], float, str, SynthStatsR2]:
        t_s0 = time.process_time()
        stats = SynthStatsR2()
        self.last_stats = stats

        if not clock.ok("synth_entry", force=True):
            stats.budget_exceeded = True
            return None, None, 0.0, clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED", stats
        if len(samples) < 4:
            return None, None, 0.0, "ABSTAIN_FEW_SAMPLES", stats

        n_samples = len(samples)
        arity_in = len(samples[0][0])
        if arity_in < 1 or any(len(inp) != arity_in for inp, _ in samples) or len(query_inputs) != arity_in:
            return None, None, 0.0, "ABSTAIN_ARITY_MISMATCH", stats

        target_sig = tuple(s[1] for s in samples)
        target_nonneg = all(z >= 0 for z in target_sig)
        target_max = max(target_sig)
        target_min = min(target_sig)

        def _is_prime(n: int) -> bool:
            if n < 2:
                return False
            for d in range(2, int(n ** 0.5) + 1):
                if n % d == 0:
                    return False
            return True

        mitm_moduli: List[int] = []
        if self.use_mitm and self.use_gcd_mod and target_nonneg and 2 <= target_max <= 30:
            for p_cand in range(max(3, target_max + 1), min(32, target_max + 10)):
                if _is_prime(p_cand):
                    mitm_moduli.append(p_cand)
        mod_banks: Dict[int, Dict[Tuple[int, ...], Tuple[float, KNode]]] = {p: {} for p in mitm_moduli}

        null_bits = n_samples * math.log2(max(4, target_max - target_min + 2))
        max_valid_sol_cost = null_bits - 4.5 + 1e-9
        bank: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}
        elem_bank: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}
        solutions: List[Tuple[float, KNode]] = []
        pure_elem_solutions: List[Tuple[float, KNode]] = []
        best_sol_cost = float("inf")
        invoked_macro_names: Set[str] = set()
        macro_names_set = set(self.macros.keys())

        def solved_ok() -> bool:
            return bool(solutions) and best_sol_cost <= max_valid_sol_cost

        def budget_ok(eval_cap: int = self.max_evals, stage: str = "synth", force: bool = False) -> bool:
            if stats.evals >= eval_cap:
                return False
            if not clock.ok(stage, force=force):
                stats.budget_exceeded = True
                return False
            return True

        def record_solution(cost_bits: float, cand_nd: KNode) -> None:
            nonlocal best_sol_cost
            solutions.append((cost_bits, cand_nd))
            if cost_bits < best_sol_cost:
                best_sol_cost = cost_bits
            if not macro_names_set or not (cand_nd.collect_ops() & macro_names_set):
                pure_elem_solutions.append((cost_bits, cand_nd))

        def check_solution_and_mitm(node: KNode, cost_bits: float, sig: Tuple[int, ...]) -> None:
            if sig == target_sig:
                record_solution(cost_bits, node)
            if self.use_gcd_mod and target_nonneg and node.op not in ("const", "mod"):
                g = 0
                for sv, tz in zip(sig, target_sig):
                    g = math.gcd(g, abs(sv - tz))
                    if g == 1:
                        break
                stats.prim_ops += n_samples
                if target_max < g <= 256:
                    cand_ps = [g]
                    if not _is_prime(g):
                        for d in range(target_max + 1, min(g, 64)):
                            if g % d == 0 and _is_prime(d):
                                cand_ps.append(d)
                                break
                    for p_val in cand_ps:
                        if all((sv % p_val) == tz for sv, tz in zip(sig, target_sig)):
                            record_solution(cost_bits + 2.5 + math.log2(p_val) * 0.5, KNode("mod", (node, KNode("const", val=p_val))))
                            break
            if self.use_mitm and cost_bits < best_sol_cost:
                rem_add = tuple(t - s for t, s in zip(target_sig, sig))
                stats.prim_ops += n_samples
                stats.mitm_lookups += 1
                hit = bank.get(rem_add)
                if hit is not None:
                    record_solution(cost_bits + hit[0] + 2.8, canonicalize_comm(KNode("add", (node, hit[1]))))
                rem_sub1 = tuple(s - t for t, s in zip(target_sig, sig))
                rem_sub2 = tuple(s + t for t, s in zip(target_sig, sig))
                stats.prim_ops += 2 * n_samples
                stats.mitm_lookups += 2
                hit1 = bank.get(rem_sub1)
                if hit1 is not None:
                    record_solution(cost_bits + hit1[0] + 2.8, KNode("sub", (node, hit1[1])))
                hit2 = bank.get(rem_sub2)
                if hit2 is not None:
                    record_solution(cost_bits + hit2[0] + 2.8, KNode("sub", (hit2[1], node)))
                if all(s != 0 and (t % s == 0) for t, s in zip(target_sig, sig)):
                    rem_mul = tuple(t // s for t, s in zip(target_sig, sig))
                    stats.prim_ops += n_samples
                    stats.mitm_lookups += 1
                    hit_m = bank.get(rem_mul)
                    if hit_m is not None:
                        record_solution(cost_bits + hit_m[0] + 2.8, canonicalize_comm(KNode("mul", (node, hit_m[1]))))
                if target_nonneg and all(s >= 0 for s in sig):
                    rem_xor = tuple(t ^ s for t, s in zip(target_sig, sig))
                    stats.prim_ops += n_samples
                    stats.mitm_lookups += 1
                    hit_x = bank.get(rem_xor)
                    if hit_x is not None:
                        record_solution(cost_bits + hit_x[0] + 2.8, canonicalize_comm(KNode("xor", (node, hit_x[1]))))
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
                            record_solution(c_tot, KNode("mod", (canonicalize_comm(KNode("add", (node, hit_mp[1]))), KNode("const", val=p_val))))
                        prev_m = mb.get(msig)
                        if prev_m is None or cost_bits < prev_m[0]:
                            mb[msig] = (cost_bits, node)

        def register_sig(node: KNode, cost_bits: float, sig: Tuple[int, ...], eval_cap: int = self.max_evals, is_pure_elem_core: bool = False) -> bool:
            if not budget_ok(eval_cap, "register_sig"):
                return False
            stats.evals += 1
            if guard is not None:
                guard.charge(1, "oe_synth_e")
            prev = bank.get(sig)
            if prev is None or cost_bits < prev[0] - 1e-9:
                bank[sig] = (cost_bits, node)
                check_solution_and_mitm(node, cost_bits, sig)
            else:
                stats.canon_pruned += 1
            if is_pure_elem_core:
                pe = elem_bank.get(sig)
                if pe is None or cost_bits < pe[0] - 1e-9:
                    elem_bank[sig] = (cost_bits, node)
            return True

        def _sorted_frontier(src: Dict[Tuple[int, ...], Tuple[float, KNode]], cap: int) -> List[Tuple[float, KNode, Tuple[int, ...]]]:
            if not clock.ok("sort_frontier", force=True):
                stats.budget_exceeded = True
                return []
            items = [(c, nd, s) for s, (c, nd) in src.items()]
            items.sort(key=lambda t: (t[0], t[1].size()))
            return items[:cap]

        def _stratified_upgraded_frontier(elem_cap: int, lib_cap: int, upgrade_and_sort: bool) -> List[Tuple[float, KNode, Tuple[int, ...]]]:
            f_e = _sorted_frontier(elem_bank, elem_cap)
            if stats.budget_exceeded:
                return []
            seen_s = {s for _, _, s in f_e}
            if upgrade_and_sort:
                upgraded = [(bank[s][0], bank[s][1], s) if s in bank else (c, nd, s) for c, nd, s in f_e]
                if lib_cap > 0:
                    f_all = _sorted_frontier(bank, elem_cap + lib_cap + 16)
                    upgraded.extend([t for t in f_all if t[2] not in seen_s][:lib_cap])
                upgraded.sort(key=lambda t: (t[0], t[1].size()))
                return upgraded
            if lib_cap > 0:
                f_all = _sorted_frontier(bank, elem_cap + lib_cap + 16)
                return f_e + [t for t in f_all if t[2] not in seen_s][:lib_cap]
            return f_e

        def _eval_pair(ci, ni, si, cj, nj, sj, same_idx, depth, eval_cap, mark_elem=False):
            if ni.op == "const" and nj.op == "const" and depth >= 2:
                stats.canon_pruned += 1
                return
            pc = ci + cj
            for op in BINARY_OPS:
                if solved_ok() or stats.budget_exceeded:
                    break
                if same_idx and op in ("sub", "xor", "max"):
                    stats.canon_pruned += 1
                    continue
                if op == "mul" and ((ni.op == "const" and ni.val == 1) or (nj.op == "const" and nj.val == 1)):
                    stats.canon_pruned += 1
                    continue
                sig_op = self._eval_binary_on_sigs(op, si, sj, stats)
                if sig_op is not None:
                    if not register_sig(canonicalize_comm(KNode(op, (ni, nj))), pc + 2.8, sig_op, eval_cap, is_pure_elem_core=mark_elem):
                        break
            if not same_idx and not solved_ok() and not stats.budget_exceeded:
                sig_rev = self._eval_binary_on_sigs("sub", sj, si, stats)
                if sig_rev is not None:
                    register_sig(KNode("sub", (nj, ni)), pc + 2.8, sig_rev, eval_cap, is_pure_elem_core=mark_elem)

        def _expand_elem_shell(fr, depth, eval_cap, mark_elem=False, reserve_ms=0.0, min_shell=0):
            for r in range(len(fr)):
                if not budget_ok(eval_cap, "elem_shell", force=True) or solved_ok():
                    break
                if reserve_ms > 0.0 and r >= min_shell and clock.remaining_effective_ms() <= reserve_ms:
                    break
                cr, nr, sr = fr[r]
                for s in range(r + 1):
                    if not budget_ok(eval_cap, "elem_inner") or solved_ok():
                        break
                    cs, ns, ss = fr[s]
                    _eval_pair(cs, ns, ss, cr, nr, sr, same_idx=(s == r), depth=depth, eval_cap=eval_cap, mark_elem=mark_elem)

        def _expand_elem_l1(fr, depth, eval_cap, mark_elem=False, reserve_ms=0.0, min_pc=11.5, done_pairs=None):
            w = len(fr)
            pairs = sorted([(fr[i][0] + fr[j][0], i, j) for i in range(w) for j in range(i, w)])
            for p_idx, (pc, i, j) in enumerate(pairs):
                if (p_idx & 7) == 0:
                    if not budget_ok(eval_cap, "elem_l1", force=True) or solved_ok():
                        break
                    if reserve_ms > 0.0 and pc > min_pc and clock.remaining_effective_ms() <= reserve_ms:
                        break
                elif solved_ok() or stats.budget_exceeded:
                    break
                ci, ni, si = fr[i]
                cj, nj, sj = fr[j]
                if done_pairs is not None:
                    pk = (si, sj) if si <= sj else (sj, si)
                    if pk in done_pairs:
                        continue
                    done_pairs.add(pk)
                _eval_pair(ci, ni, si, cj, nj, sj, same_idx=(i == j), depth=depth, eval_cap=eval_cap, mark_elem=mark_elem)

        def _expand_var_elem_fast(f_e, eval_cap, done_pairs):
            var_entries = [t for t in f_e if t[1].op == "var"]
            p_cnt = 0
            for ci, ni, si in var_entries:
                if not budget_ok(eval_cap, "efast_outer", force=True) or solved_ok():
                    break
                for cj, nj, sj in f_e:
                    if (p_cnt & 7) == 0:
                        if not budget_ok(eval_cap, "efast_inner", force=True) or solved_ok():
                            break
                    elif solved_ok() or stats.budget_exceeded:
                        break
                    if nj.op in ("var", "const"):
                        continue
                    pk = (si, sj) if si <= sj else (sj, si)
                    if pk in done_pairs:
                        continue
                    done_pairs.add(pk)
                    p_cnt += 1
                    _eval_pair(ci, ni, si, cj, nj, sj, same_idx=(si == sj), depth=2, eval_cap=eval_cap)

        def _expand_lib_core(f_lc, eval_cap, done_pairs, max_pc=10.2):
            w = len(f_lc)
            pairs = []
            for i in range(w):
                ci, ni, _ = f_lc[i]
                im = (ni.op in macro_names_set)
                for j in range(i, w):
                    cj, nj, _ = f_lc[j]
                    if (im or nj.op in macro_names_set) and (ci + cj <= max_pc):
                        pairs.append((ci + cj, i, j))
            pairs.sort()
            for p_idx, (_pc, i, j) in enumerate(pairs):
                if (p_idx & 7) == 0:
                    if not budget_ok(eval_cap, "lcore_pair", force=True) or solved_ok():
                        break
                elif solved_ok() or stats.budget_exceeded:
                    break
                ci, ni, si = f_lc[i]
                cj, nj, sj = f_lc[j]
                pk = (si, sj) if si <= sj else (sj, si)
                if pk in done_pairs:
                    continue
                done_pairs.add(pk)
                _eval_pair(ci, ni, si, cj, nj, sj, same_idx=(i == j), depth=2, eval_cap=eval_cap)

        def _expand_macros(ml, fr, eval_cap, bin_cap=16):
            for mc in ml:
                if not budget_ok(eval_cap, "macro_outer", force=True) or solved_ok():
                    break
                fn = self.compiled_macros[mc.name]
                invoked_macro_names.add(mc.name)
                if mc.arity == 1:
                    for ca, na, sa in fr:
                        if not budget_ok(eval_cap, "macro_u") or solved_ok():
                            break
                        stats.macros_invoked += 1
                        stats.prim_ops += mc.body_prim_ops * n_samples
                        su = fn((sa,))
                        if su is not None and not register_sig(KNode(mc.name, (na,)), ca + mc.prior_bits, su, eval_cap):
                            break
                elif mc.arity == 2:
                    bf = fr[:bin_cap]
                    wb = len(bf)
                    if self.variant == "E_init":
                        pairs_b = [(bf[s][0] + bf[r][0], s, r) for r in range(wb) for s in range(r + 1)]
                    else:
                        pairs_b = sorted([(bf[i][0] + bf[j][0], i, j) for i in range(wb) for j in range(i, wb)])
                    for p_idx, (pc, i, j) in enumerate(pairs_b):
                        if (p_idx & 7) == 0:
                            if not budget_ok(eval_cap, "macro_b1", force=True) or solved_ok():
                                break
                        elif solved_ok() or stats.budget_exceeded:
                            break
                        ci, ni, si = bf[i]
                        cj, nj, sj = bf[j]
                        stats.macros_invoked += 1
                        stats.prim_ops += mc.body_prim_ops * n_samples
                        sb1 = fn((si, sj))
                        if sb1 is not None and not register_sig(KNode(mc.name, (ni, nj)), pc + mc.prior_bits, sb1, eval_cap):
                            break
                        if i < j and not solved_ok() and not stats.budget_exceeded:
                            stats.macros_invoked += 1
                            stats.prim_ops += mc.body_prim_ops * n_samples
                            sb2 = fn((sj, si))
                            if sb2 is not None and not register_sig(KNode(mc.name, (nj, ni)), pc + mc.prior_bits, sb2, eval_cap):
                                break

        # Stage 1
        t_d1_0 = time.process_time()
        var_sigs: List[Tuple[int, ...]] = []
        for vi in range(arity_in):
            sv = tuple(inp[vi] for inp, _ in samples)
            var_sigs.append(sv)
            if not register_sig(KNode("var", val=vi), 2.0, sv, is_pure_elem_core=True):
                break
        for c_val in (1, 2, 3):
            if not register_sig(KNode("const", val=c_val), 2.5, (c_val,) * n_samples, is_pure_elem_core=True):
                break
        f0 = _sorted_frontier(bank, 18)
        if self.variant == "E_init":
            _expand_elem_shell(f0, depth=1, eval_cap=self.max_evals, mark_elem=True)
        else:
            _expand_elem_l1(f0, depth=1, eval_cap=self.max_evals, mark_elem=True)
        tau_hat_ms = max(0.002, max(0.01, (time.process_time() - t_d1_0) * 1000.0) / max(1, stats.evals))
        if solved_ok():
            stats.stage_solved = 1

        # Stage 2
        if not solved_ok() and budget_ok(stage="e_stage2", force=True):
            if not self.macros:
                for depth in (2, 3):
                    if not budget_ok(stage=f"e_nolib_d{depth}", force=True) or solved_ok():
                        break
                    fn_exp = _expand_elem_shell if self.variant == "E_init" else _expand_elem_l1
                    fn_exp(_sorted_frontier(bank, 32), depth=depth, eval_cap=self.max_evals)
            else:
                eligible = [mc for mc in self.macros.values() if mc.posterior_utility() >= 0.30]
                elig_u = [m for m in eligible if m.arity == 1]
                elig_b = [m for m in eligible if m.arity == 2]
                l1, l2, a0 = len(elig_u), len(elig_b), arity_in + 3

                rem_ms = clock.remaining_effective_ms()
                e_rem = rem_ms / tau_hat_ms if math.isfinite(rem_ms) else 100_000.0
                if elig_u and e_rem >= 1.5 * l1 * a0:
                    _expand_macros(elig_u, f0, eval_cap=self.max_evals)

                if not solved_ok() and budget_ok(stage="e_voc", force=True):
                    elem_top32 = _sorted_frontier(elem_bank, 32)
                    voc_map, u_delta, b_delta, mod_uncertain, top_q_elem = self._compute_voc(
                        var_sigs, elem_top32, set(elem_bank.keys()), target_sig, mitm_moduli, stats, clock
                    )
                    elig_u.sort(key=lambda m: -voc_map.get(m.name, 0.0))
                    elig_b.sort(key=lambda m: -voc_map.get(m.name, 0.0))

                    if elig_u and top_q_elem and budget_ok(stage="e_utopq", force=True):
                        _expand_macros(elig_u, top_q_elem, eval_cap=self.max_evals)

                    best_delta = max(u_delta, b_delta)
                    regime = "STRONG_LIB" if best_delta >= -0.05 else ("UNCERTAIN" if (mod_uncertain or best_delta >= -0.15) else "LOW_LIB")

                    rem_ms = clock.remaining_effective_ms()
                    e_rem = rem_ms / tau_hat_ms if math.isfinite(rem_ms) else 100_000.0
                    if not solved_ok() and elig_u and regime != "LOW_LIB" and budget_ok(stage="e_d2_u", force=True):
                        wu = min(22, max(6, int((0.15 * e_rem) / max(1, l1))))
                        if wu > 0:
                            _expand_macros(elig_u, _sorted_frontier(bank, wu), eval_cap=self.max_evals)

                    if not solved_ok() and elig_b and regime != "LOW_LIB" and budget_ok(stage="e_d2_b", force=True):
                        rem_ms = clock.remaining_effective_ms()
                        e_rem = rem_ms / tau_hat_ms if math.isfinite(rem_ms) else 100_000.0
                        wb_arity = min(16, a0 + min(l1, 2) * arity_in)
                        alpha_b = 0.24 if regime == "STRONG_LIB" else 0.12
                        b_cap_d2 = min(wb_arity, int(math.sqrt(max(0.0, alpha_b * e_rem / max(1, l2)))))
                        if b_cap_d2 >= a0 or (b_cap_d2 >= 4 and regime == "STRONG_LIB"):
                            _expand_macros(elig_b, _sorted_frontier(bank, b_cap_d2), eval_cap=self.max_evals, bin_cap=b_cap_d2)

                    done_pairs: Optional[Set[Tuple[Tuple[int, ...], Tuple[int, ...]]]] = set() if self.variant == "E_rev2" else None
                    if self.variant == "E_rev2" and not solved_ok() and budget_ok(stage="e_twotrack", force=True):
                        assert done_pairs is not None
                        if regime == "STRONG_LIB":
                            _expand_lib_core(_sorted_frontier(bank, min(20, a0 + 2 * arity_in + 4)), self.max_evals, done_pairs, 10.2)
                            if not solved_ok() and budget_ok(stage="e_efast_s", force=True):
                                _expand_var_elem_fast(elem_top32, self.max_evals, done_pairs)
                        elif regime == "UNCERTAIN":
                            _expand_var_elem_fast(elem_top32, self.max_evals, done_pairs)
                            if not solved_ok() and budget_ok(stage="e_lcore_u", force=True):
                                _expand_lib_core(_sorted_frontier(bank, min(16, a0 + 2 * arity_in + 2)), self.max_evals, done_pairs, 10.0)
                        else:
                            _expand_var_elem_fast(elem_top32, self.max_evals, done_pairs)

                    if not solved_ok() and budget_ok(stage="e_d2_elem", force=True):
                        rem_ms = clock.remaining_effective_ms()
                        if regime == "STRONG_LIB":
                            f_d2 = _stratified_upgraded_frontier(32, min(12, max(6, 2 * arity_in)), True)
                            res3 = (0.28 * rem_ms) if (math.isfinite(rem_ms) and rem_ms >= 3.0) else 0.0
                            if self.variant == "E_init":
                                _expand_elem_shell(f_d2, 2, self.max_evals, False, res3, min(len(f_d2), 18))
                            else:
                                _expand_elem_l1(f_d2, 2, self.max_evals, False, res3, 11.5, done_pairs)
                        elif regime == "UNCERTAIN":
                            f_d2 = _stratified_upgraded_frontier(32, 4, True)
                            res3 = (0.18 * rem_ms) if (math.isfinite(rem_ms) and rem_ms >= 3.5) else 0.0
                            if self.variant == "E_init":
                                _expand_elem_shell(f_d2, 2, self.max_evals, False, res3, min(len(f_d2), 24))
                            else:
                                _expand_elem_l1(f_d2, 2, self.max_evals, False, res3, 11.5, done_pairs)
                        else:
                            f_d2 = _stratified_upgraded_frontier(32, 0, False)
                            if self.variant == "E_init":
                                _expand_elem_shell(f_d2, 2, self.max_evals, False, 0.0, 0)
                            else:
                                _expand_elem_l1(f_d2, 2, self.max_evals, False, 0.0, 11.5, done_pairs)

                    if not solved_ok() and budget_ok(stage="e_d3", force=True):
                        fn_exp = _expand_elem_shell if self.variant == "E_init" else _expand_elem_l1
                        if regime == "LOW_LIB":
                            fn_exp(_sorted_frontier(elem_bank, 24), 3, self.max_evals)
                            if not solved_ok() and elig_u and budget_ok(stage="e_d3_u_fb", force=True):
                                _expand_macros(elig_u, _sorted_frontier(bank, 16), eval_cap=self.max_evals)
                        else:
                            if elig_u and budget_ok(stage="e_d3_u", force=True):
                                _expand_macros(elig_u, _sorted_frontier(bank, 22), eval_cap=self.max_evals)
                            if not solved_ok() and elig_b and budget_ok(stage="e_d3_b", force=True):
                                rem_ms3 = clock.remaining_effective_ms()
                                e_rem3 = rem_ms3 / tau_hat_ms if math.isfinite(rem_ms3) else 100_000.0
                                b_cap_d3 = min(16, int(math.sqrt(max(0.0, 0.65 * e_rem3 / max(1, l2)))))
                                if b_cap_d3 >= 6:
                                    _expand_macros(elig_b, _sorted_frontier(bank, b_cap_d3), eval_cap=self.max_evals, bin_cap=b_cap_d3)
                            if not solved_ok() and budget_ok(stage="e_d3_elem", force=True):
                                fn_exp(_stratified_upgraded_frontier(16, 16, True), 3, self.max_evals)
                if solutions:
                    stats.stage_solved = 2

        stats.bank_size = len(bank)
        stats.elem_bank_size = len(elem_bank)
        stats.search_cpu_ms = (time.process_time() - t_s0) * 1000.0

        hard_reason = clock.hard_exceeded()
        if hard_reason is not None or stats.budget_exceeded:
            stats.budget_exceeded = True
            return None, None, 0.0, hard_reason or clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED", stats
        if not solutions:
            return None, None, 0.0, "ABSTAIN_BUDGET_OR_NO_MATCH", stats

        solutions.sort(key=lambda t: (t[0], t[1].size()))
        min_cost = solutions[0][0]
        mdl_gain = null_bits - min_cost
        if mdl_gain < 4.5:
            return None, None, round(mdl_gain, 3), "ABSTAIN_LOW_MDL_GAIN", stats

        top = [nd for c, nd in solutions if c <= min_cost + 1.0][:16]
        preds: Set[int] = set()
        for nd in top:
            if not clock.ok("verify_top", force=True):
                stats.budget_exceeded = True
                return None, None, 0.0, clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED", stats
            pv = eval_knode_single(nd, query_inputs, self.macros, clock=clock)
            if pv is not None:
                preds.add(pv)
        if stats.budget_exceeded or clock.hard_exceeded() is not None:
            stats.budget_exceeded = True
            return None, None, 0.0, clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED", stats
        if len(preds) != 1:
            return None, None, round(mdl_gain, 3), "ABSTAIN_AMBIGUOUS_ASTS", stats
        return next(iter(preds)), top[0], round(mdl_gain, 3), f"SOLVED_{self.variant}", stats


class FalsifiedOmegaLPME(OmegaLPMR2):
    """Wrapper around OmegaLPMR2 substituting FalsifiedCandidateESynthesizer (archived for falsification replay)."""

    def __init__(self, *args, variant: str = "E_rev2", **kwargs):
        self.variant = variant
        super().__init__(*args, **kwargs)

    def solve_episode(self, full_prompt: str, max_output_bytes: int = 64, guard=None, max_cpu_ms_override=None, max_wall_ms_override=None):
        eff_cpu_ms = max_cpu_ms_override if max_cpu_ms_override is not None else self.max_e2e_cpu_ms
        eff_wall_ms = max_wall_ms_override if max_wall_ms_override is not None else self.max_e2e_wall_ms
        margin_ms = min(1.15, max(0.35, 0.07 * eff_cpu_ms)) if eff_cpu_ms is not None else None
        clock = EndToEndBudgetController(max_cpu_ms=eff_cpu_ms, max_wall_ms=eff_wall_ms, safety_margin_ms=margin_ms)
        self.last_synth_stats = SynthStatsR2()
        was_gc = gc.isenabled()
        if was_gc:
            gc.disable()
        try:
            if guard is not None:
                guard.charge(4, "lpm_e_start")
            demos, query, rec_sep, parse_status = parse_fewshot_mdl_r2(full_prompt, clock=clock)
            if parse_status == "BUDGET_EXCEEDED" or not clock.ok("post_parse", force=True):
                return {"output": "<ABSTAIN>", "channel": clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED", "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4), "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4), "budget_exceeded": True}
            if parse_status == "AMBIGUOUS_SEPARATOR":
                return {"output": "<ABSTAIN>", "channel": "ABSTAIN_AMBIGUOUS_SEPARATOR", "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4), "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4), "budget_exceeded": False}
            candidates = []
            if len(demos) >= 2 and clock.ok("pre_span", force=True):
                prog, gain = SpanProgramInducerR2.induce(demos, clock=clock)
                if prog is not None and clock.ok("pre_span_exec", force=True):
                    ans = prog.execute(query, clock=clock)
                    if ans is not None:
                        candidates.append((gain, (ans + "\n").encode("utf-8"), f"SPAN_PROG(sep={rec_sep!r})", _mdl_to_confidence(gain, 6.0), len(prog.ops), ()))
            numeric_episode = False
            if len(demos) >= 1 and clock.ok("pre_num_extract", force=True):
                parsed_in, parsed_out, ok_num = [], [], True
                for dpr, dans in demos:
                    if not clock.ok("num_extract_demo") or len(dpr) > 512 or len(dans) > 256:
                        ok_num = False
                        break
                    in_n = [int(x) for x in _INT_RE.findall(dpr)]
                    out_n = [int(x) for x in _INT_RE.findall(dans)]
                    if len(in_n) >= 1 and len(out_n) == 1:
                        parsed_in.append(tuple(in_n))
                        parsed_out.append(out_n[0])
                    else:
                        ok_num = False
                        break
                q_n = tuple(int(x) for x in _INT_RE.findall(query)) if (ok_num and len(query) <= 512) else ()
                if ok_num and len(parsed_in) == len(demos) and len(q_n) >= 1 and all(len(p) == len(q_n) for p in parsed_in):
                    numeric_episode = True
                    synth = FalsifiedCandidateESynthesizer(
                        macros=self.library.macros,
                        compiled_macros=self.compiled_macros,
                        variant=self.variant,
                        max_evals=self.max_synth_evals,
                        use_mitm=self.use_mitm,
                        online_feedback=self.online_feedback,
                    )
                    pred, ast, gain_a, _st, st_obj = synth.synthesize(list(zip(parsed_in, parsed_out)), q_n, clock=clock, guard=guard)
                    self.last_synth_stats = st_obj
                    if pred is not None and ast is not None and clock.hard_exceeded() is None and not st_obj.budget_exceeded:
                        used_macs = tuple(sorted(ast.collect_ops() & set(self.library.macros.keys())))
                        candidates.append((gain_a, f"{pred}\n".encode("utf-8"), f"OE_{self.variant}({ast.pretty()})", _mdl_to_confidence(gain_a, 4.5), ast.size(), used_macs))
            if not numeric_episode and not candidates and clock.ok("pre_atq", force=True):
                raw_g, g_st = self.atq.rollout_with_cycle_guard(full_prompt.encode("utf-8"), clock=clock)
                if g_st in ("ATQ_AMBIGUOUS_CONTRADICTION", "ATQ_CYCLE_DETECTED_ABSTAIN"):
                    return {"output": "<ABSTAIN>", "channel": g_st, "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4), "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4), "budget_exceeded": False}
                if raw_g is not None:
                    candidates.append((12.0, raw_g, g_st, _mdl_to_confidence(12.0, 4.5), 1, ()))
            hard_reason = clock.hard_exceeded()
            if hard_reason is not None or self.last_synth_stats.budget_exceeded or clock.exceeded_reason is not None:
                return {"output": "<ABSTAIN>", "channel": hard_reason or clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED", "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4), "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4), "budget_exceeded": True}
            if not candidates:
                return {"output": "<ABSTAIN>", "channel": "ABSTAIN_NO_MDL_WINNER", "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4), "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4), "budget_exceeded": False}
            candidates.sort(key=lambda t: -t[0])
            best_gain, raw_out, ch_tag, conf, win_sz, used_macs = candidates[0]
            bounded, eos_ok, trunc = enforce_output_byte_budget(raw_out, max_output_bytes=max_output_bytes, eos_byte=10)
            return {
                "output": bounded.decode("utf-8", errors="replace"),
                "bytes_len": len(bounded), "eos": eos_ok, "truncated": trunc,
                "channel": ch_tag, "confidence": round(conf, 4), "mdl_gain_bits": round(best_gain, 3),
                "winning_ast_size": win_sz, "used_macros": used_macs,
                "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4), "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
                "budget_exceeded": False,
            }
        finally:
            if was_gc:
                gc.enable()


def build_synthetic_controlled_dev_suite(seed: int = 202612) -> Dict[str, List[Tuple[str, str]]]:
    """Independently generated synthetic controlled dev suite (zero overlap with R1/R2/A03 blind suites)."""
    rng = np.random.default_rng(seed)

    def mk_prompt(fn, arity, lo, hi, n_demo=6):
        pts = []
        while len(pts) < n_demo + 1:
            p = tuple(int(rng.integers(lo, hi)) for _ in range(arity))
            if p not in pts:
                pts.append(p)
        lines = [f"G({','.join(map(str, p))})={fn(p)}" for p in pts[:-1]]
        lines.append(f"G({','.join(map(str, pts[-1]))})=")
        return "\n".join(lines), f"{fn(pts[-1])}\n"

    suite: Dict[str, List[Tuple[str, str]]] = {
        "S1_HighArity_4_5_Comp": [],
        "S2_ComposedUnary_Shifted": [],
        "S3_NonShared_BitwiseMax_SmallOut": [],
        "S4_DeepMod_SubMDL_Risk": [],
        "S5_TightBudget_Mixed": [],
    }
    for _ in range(4):
        suite["S1_HighArity_4_5_Comp"].append(mk_prompt(lambda t: 3 * (t[0] ** 2) + t[2] + t[3], 4, 1, 9))
        suite["S1_HighArity_4_5_Comp"].append(mk_prompt(lambda t: (t[1] ** 2) + 3 * t[3] + t[4], 5, 1, 9))
        suite["S1_HighArity_4_5_Comp"].append(mk_prompt(lambda t: 3 * (t[4] ** 2) + t[0] + t[1], 5, 1, 8))
    for _ in range(4):
        suite["S2_ComposedUnary_Shifted"].append(mk_prompt(lambda t: (t[0] - t[1]) ** 2 + 2, 2, 12, 26))
        suite["S2_ComposedUnary_Shifted"].append(mk_prompt(lambda t: (t[0] + t[1]) ** 2 - 3, 2, -14, -2))
        suite["S2_ComposedUnary_Shifted"].append(mk_prompt(lambda t: (t[0] - 2) ** 2 + t[1], 2, 10, 24))
    for _ in range(4):
        suite["S3_NonShared_BitwiseMax_SmallOut"].append(mk_prompt(lambda t: ((t[0] + 1) ^ t[1]) + 2, 2, 1, 12))
        suite["S3_NonShared_BitwiseMax_SmallOut"].append(mk_prompt(lambda t: (t[0] ^ (t[1] + 2)) + 1, 2, 1, 12))
        suite["S3_NonShared_BitwiseMax_SmallOut"].append(mk_prompt(lambda t: max(t[0] - 1, t[1]) ^ 3, 2, 1, 14))
        suite["S3_NonShared_BitwiseMax_SmallOut"].append(mk_prompt(lambda t: max(t[0] + 2, t[1] + 1) ^ t[0], 2, 1, 12))
    for _ in range(4):
        suite["S4_DeepMod_SubMDL_Risk"].append(mk_prompt(lambda t: (t[0] ** 2 + t[1] ** 2) % 13, 2, 1, 12))
        suite["S4_DeepMod_SubMDL_Risk"].append(mk_prompt(lambda t: (3 * (t[0] ** 2) + t[1]) % 17, 2, 1, 12))
        suite["S4_DeepMod_SubMDL_Risk"].append(mk_prompt(lambda t: (2 * (t[0] ** 2) + t[1] ** 2) % 19, 2, 1, 12))
    for _ in range(4):
        suite["S5_TightBudget_Mixed"].append(mk_prompt(lambda t: t[0] ** 2 + 2 * t[1] + t[2], 3, 1, 10))
        suite["S5_TightBudget_Mixed"].append(mk_prompt(lambda t: (t[0] + 1) ** 2 + 2 * t[1], 2, 1, 10))
        suite["S5_TightBudget_Mixed"].append(mk_prompt(lambda t: 3 * (t[0] ** 2) + t[1] ** 2, 2, 1, 10))
    return suite
