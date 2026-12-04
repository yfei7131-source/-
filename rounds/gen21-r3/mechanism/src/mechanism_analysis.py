"""PROJECT Ω / Gen-21-R3 (A01): Phase-1 Static Mechanism Analysis & Falsification Evidence Generator.

Generates all raw CSV/JSON evidence under `rounds/gen21-r3/mechanism/data/`:
  1. `theorem3_small_sample_r2_null.csv`: Closed-form Beta(1/2, (m-2)/2) vs Monte Carlo
     multiple-testing false-positive rates at m=6 across P in {1, 4, 8, 12, 20} probes.
  2. `theorem4_arity_retention_and_ties.csv`: Exact Stage-1 elementary signature counts,
     tied (cost=7.3, size=3) pools, (var, const) retention in elem_bank[:32] for k=1..5,
     and row-major vs L1 insertion-order rank of `add(2, v1)` on S3[1,5,9,13].
  3. `r2_stage_and_cost_law.json`: Runtime-observable-only stage latency breakdown, empirical
     cost law tau_new(M_mod) vs tau_dup, and exact Defect D1 (line-1135 sub-MDL premature break)
     episode counts on historical Gen-21-R2 trajectories (zero formula printing).
  4. `candidate_e_falsification_dev_results.csv`: Preserved Phase-1 dev falsification record
     comparing A, C, D vs E_init, E_rev1, E_rev2 on `val_seed=9001` and synthetic S1-S5.
     (Explicitly tagged Phase-1 non-formal dev exploration; no formal budget timing claims.)

Can be invoked directly or via `--out-dir` when staging execution on ext4 scratch.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import platform
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

_THIS_DIR = Path(__file__).resolve().parent
_MECH_DIR = _THIS_DIR.parent
_REPO_ROOT = _THIS_DIR.parents[3]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
_R2_TESTS = _REPO_ROOT / "rounds" / "gen21-r2" / "tests"

for _p in (str(_THIS_DIR), str(_R2_SRC), str(_R2_TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from candidate_e_falsified_prototypes import (  # noqa: E402
    CANDIDATE_E_STATUS,
    FalsifiedOmegaLPME,
    build_synthetic_controlled_dev_suite,
)
from omega_lpm_r2 import (  # noqa: E402
    BINARY_OPS,
    COMMUTATIVE_OPS,
    KNode,
    OmegaLPMR2,
    _INT_RE,
    _r2_determination,
    canonicalize_comm,
    parse_fewshot_mdl_r2,
)
from preregistered_suite_r1 import (  # noqa: E402
    build_blind_suite_r1,
    build_validation_tasks_r1,
    build_wake_tasks_r1,
)
from preregistered_suite_r2 import build_new_blind_suite_r2  # noqa: E402
from resource_guard_r2 import EndToEndBudgetController  # noqa: E402


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def generate_theorem3_table(out_csv: Path, seed: int = 20261204, n_trials: int = 20_000) -> List[Dict[str, Any]]:
    """Closed-form Beta(1/2, 2) survival S(r)=1 - 1.5*sqrt(r) + 0.5*r^(3/2) vs Monte Carlo at m=6."""
    rng = np.random.default_rng(seed)
    m = 6
    rows: List[Dict[str, Any]] = []
    # Pre-generate independent standard normal pairs (null independent vectors in R^6)
    y = rng.standard_normal((n_trials, m))
    y = y - y.mean(axis=1, keepdims=True)
    ss_y = np.sum(y * y, axis=1)

    max_p = 20
    u = rng.standard_normal((n_trials, max_p, m))
    u = u - u.mean(axis=2, keepdims=True)
    ss_u = np.sum(u * u, axis=2)
    dots = np.einsum("tpm,tm->tp", u, y)
    r2_mat = (dots * dots) / (ss_u * ss_y[:, None])

    for p_probes in (1, 4, 8, 12, 20):
        max_r2 = r2_mat[:, :p_probes].max(axis=1)
        for r_thr in (0.50, 0.70, 0.80):
            s_single = 1.0 - 1.5 * math.sqrt(r_thr) + 0.5 * (r_thr ** 1.5)
            p_theory = 1.0 - ((1.0 - s_single) ** p_probes)
            p_mc = float(np.mean(max_r2 >= r_thr))
            rows.append({
                "m_samples": m,
                "num_probes_P": p_probes,
                "r2_threshold": r_thr,
                "single_probe_tail_theory": round(s_single, 6),
                "max_probe_fp_theory": round(p_theory, 6),
                "max_probe_fp_mc_20k": round(p_mc, 6),
                "abs_err": round(abs(p_theory - p_mc), 6),
            })
    write_csv(out_csv, rows)
    return rows


def _stage1_elem_bank_sorted(samples: List[Tuple[Tuple[int, ...], int]], order: str) -> List[Tuple[float, str, int, str]]:
    n = len(samples)
    k = len(samples[0][0])
    eb: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}

    def reg(nd: KNode, c: float, s: Tuple[int, ...]) -> None:
        prev = eb.get(s)
        if prev is None or c < prev[0] - 1e-9:
            eb[s] = (c, nd)

    for vi in range(k):
        reg(KNode("var", val=vi), 2.0, tuple(inp[vi] for inp, _ in samples))
    for cv in (1, 2, 3):
        reg(KNode("const", val=cv), 2.5, (cv,) * n)

    f0 = sorted([(c, nd, s) for s, (c, nd) in eb.items()], key=lambda t: (t[0], t[1].size()))

    def eval_op(op: str, sa: Tuple[int, ...], sb: Tuple[int, ...]) -> Tuple[int, ...] | None:
        if op == "add":
            return tuple(a + b for a, b in zip(sa, sb))
        if op == "sub":
            return tuple(a - b for a, b in zip(sa, sb))
        if op == "mul":
            return tuple(a * b for a, b in zip(sa, sb))
        if op == "max":
            return tuple(a if a >= b else b for a, b in zip(sa, sb))
        if op == "xor":
            if any(a < 0 or b < 0 for a, b in zip(sa, sb)):
                return None
            return tuple(a ^ b for a, b in zip(sa, sb))
        return None

    if order == "row_major":
        for i, (ca, na, sa) in enumerate(f0):
            for j, (cb, nb, sb) in enumerate(f0):
                for op in BINARY_OPS:
                    if op in COMMUTATIVE_OPS and j < i:
                        continue
                    if i == j and op in ("sub", "xor", "max"):
                        continue
                    if op == "mul" and ((na.op == "const" and na.val == 1) or (nb.op == "const" and nb.val == 1)):
                        continue
                    r = eval_op(op, sa, sb)
                    if r is not None:
                        reg(canonicalize_comm(KNode(op, (na, nb))), ca + cb + 2.8, r)
    else:
        pairs = sorted([(f0[i][0] + f0[j][0], i, j) for i in range(len(f0)) for j in range(i, len(f0))])
        for pc, i, j in pairs:
            ca, na, sa = f0[i]
            cb, nb, sb = f0[j]
            for op in BINARY_OPS:
                if i == j and op in ("sub", "xor", "max"):
                    continue
                if op == "mul" and ((na.op == "const" and na.val == 1) or (nb.op == "const" and nb.val == 1)):
                    continue
                r = eval_op(op, sa, sb)
                if r is not None:
                    reg(canonicalize_comm(KNode(op, (na, nb))), pc + 2.8, r)
            if i < j:
                r = eval_op("sub", sb, sa)
                if r is not None:
                    reg(KNode("sub", (nb, na)), pc + 2.8, r)

    out: List[Tuple[float, str, int, str]] = []
    for _s, (c, nd) in eb.items():
        kind = "atom" if nd.op in ("var", "const") else (
            "var_var" if all(a.op == "var" for a in nd.args) else (
                "const_const" if all(a.op == "const" for a in nd.args) else "var_const"
            )
        )
        out.append((c, nd.pretty(), nd.size(), kind))
    out.sort(key=lambda t: (t[0], t[2]))
    return out


def generate_theorem4_table(out_csv: Path, seed: int = 202612) -> List[Dict[str, Any]]:
    """Measure exact elem_bank size, tied (7.3, 3) count, (var, const) retention, and b_cap=8 unary-lift slots for k=1..5."""
    rng = np.random.default_rng(seed)
    rows: List[Dict[str, Any]] = []
    for k in (1, 2, 3, 4, 5):
        pts = []
        while len(pts) < 6:
            p = tuple(int(rng.integers(1, 15)) for _ in range(k))
            if p not in pts:
                pts.append(p)
        samps = [(p, sum(p)) for p in pts]
        top_row = _stage1_elem_bank_sorted(samps, "row_major")
        n_tot = len(top_row)
        n_lt73 = sum(1 for c, _, _, _ in top_row if c < 7.29)
        n_tied73 = sum(1 for c, _, sz, _ in top_row if abs(c - 7.3) < 1e-6 and sz == 3)
        vc_tot = sum(1 for _, _, _, kd in top_row if kd == "var_const")
        vc_in32 = sum(1 for _, _, _, kd in top_row[:32] if kd == "var_const")
        a0 = k + 3
        bcap8_unary_slots = min(2 * k, max(0, 8 - a0))
        rows.append({
            "case_type": f"arity_k={k}",
            "arity_k": k,
            "atoms_A0": a0,
            "bcap8_unary_lift_slots": bcap8_unary_slots,
            "unary_lifts_total_L1_2": 2 * k,
            "elem_bank_size": n_tot,
            "top32_retention_pct": round(100.0 * min(32, n_tot) / n_tot, 2),
            "entries_cost_lt_7_3": n_lt73,
            "tied_at_7_3_size3": n_tied73,
            "var_const_total": vc_tot,
            "var_const_in_top32": vc_in32,
            "var_const_retention_pct": round(100.0 * vc_in32 / max(1, vc_tot), 2),
            "add_2_v1_rank_row_major": next((i for i, (_, p, _, _) in enumerate(top_row) if p == "add(2, v1)"), -1),
            "add_2_v1_rank_l1_stage1": next((i for i, (_, p, _, _) in enumerate(_stage1_elem_bank_sorted(samps, "l1")) if p == "add(2, v1)"), -1),
        })

    # Also record exact S3[1, 5, 9, 13] counterexamples
    syn = build_synthetic_controlled_dev_suite(202612)
    for idx in (1, 5, 9, 13):
        pr, _ = syn["S3_NonShared_BitwiseMax_SmallOut"][idx]
        demos, _, _, _ = parse_fewshot_mdl_r2(pr)
        samps = [(tuple(int(x) for x in _INT_RE.findall(a)), int(_INT_RE.findall(b)[0])) for a, b in demos]
        top_row = _stage1_elem_bank_sorted(samps, "row_major")
        top_l1 = _stage1_elem_bank_sorted(samps, "l1")
        n_tot = len(top_row)
        vc_tot = sum(1 for _, _, _, kd in top_row if kd == "var_const")
        vc_in32 = sum(1 for _, _, _, kd in top_row[:32] if kd == "var_const")
        rows.append({
            "case_type": f"S3_counterexample_{idx}",
            "arity_k": 2,
            "atoms_A0": 5,
            "bcap8_unary_lift_slots": 3,
            "unary_lifts_total_L1_2": 4,
            "elem_bank_size": n_tot,
            "top32_retention_pct": round(100.0 * min(32, n_tot) / n_tot, 2),
            "entries_cost_lt_7_3": sum(1 for c, _, _, _ in top_row if c < 7.29),
            "tied_at_7_3_size3": sum(1 for c, _, sz, _ in top_row if abs(c - 7.3) < 1e-6 and sz == 3),
            "var_const_total": vc_tot,
            "var_const_in_top32": vc_in32,
            "var_const_retention_pct": round(100.0 * vc_in32 / max(1, vc_tot), 2),
            "add_2_v1_rank_row_major": next((i for i, (_, p, _, _) in enumerate(top_row) if p == "add(2, v1)"), -1),
            "add_2_v1_rank_l1_stage1": next((i for i, (_, p, _, _) in enumerate(top_l1) if p == "add(2, v1)"), -1),
        })
    write_csv(out_csv, rows)
    return rows


def _extract_numeric(prompt: str):
    demos, query, _, st = parse_fewshot_mdl_r2(prompt)
    if st != "OK":
        return None
    pin, pout = [], []
    for dpr, dans in demos:
        in_n = [int(x) for x in _INT_RE.findall(dpr)]
        out_n = [int(x) for x in _INT_RE.findall(dans)]
        if len(in_n) >= 1 and len(out_n) == 1:
            pin.append(tuple(in_n))
            pout.append(out_n[0])
        else:
            return None
    qn = tuple(int(x) for x in _INT_RE.findall(query))
    return list(zip(pin, pout)), qn


def _profile_model_d_single(md: OmegaLPMR2, samples, cpu_cap_ms: float) -> Dict[str, Any]:
    """Exact runtime-observable trace mirroring Model D (counts line-1135 skips, stage ms, tau_new/dup)."""
    margin_ms = min(1.15, max(0.35, 0.07 * cpu_cap_ms))
    clock = EndToEndBudgetController(max_cpu_ms=cpu_cap_ms, max_wall_ms=2.0 * cpu_cap_ms + 4.0, safety_margin_ms=margin_ms)
    n_samples = len(samples)
    arity_in = len(samples[0][0])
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

    mitm_moduli = [p for p in range(max(3, target_max + 1), min(32, target_max + 10)) if _is_prime(p)] if (target_nonneg and 2 <= target_max <= 30) else []
    mod_banks = {p: {} for p in mitm_moduli}
    null_bits = n_samples * math.log2(max(4, target_max - target_min + 2))
    max_valid_sol_cost = null_bits - 4.5 + 1e-9

    bank: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}
    elem_bank: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}
    solutions: List[Tuple[float, KNode]] = []
    best_sol_cost = float("inf")
    line1135_skips = 0
    new_evals = dup_evals = 0
    t_new_us = t_dup_us = 0.0
    macros = md.library.macros
    compiled = md.compiled_macros

    def solved_ok() -> bool:
        return bool(solutions) and best_sol_cost <= max_valid_sol_cost

    def record_solution(c: float, nd: KNode) -> None:
        nonlocal best_sol_cost
        solutions.append((c, nd))
        if c < best_sol_cost:
            best_sol_cost = c

    def check_sol(node: KNode, cost_bits: float, sig: Tuple[int, ...]) -> None:
        if sig == target_sig:
            record_solution(cost_bits, node)
        if target_nonneg and node.op not in ("const", "mod"):
            g = 0
            for sv, tz in zip(sig, target_sig):
                g = math.gcd(g, abs(sv - tz))
                if g == 1:
                    break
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
        if cost_bits < best_sol_cost:
            hit = bank.get(tuple(t - s for t, s in zip(target_sig, sig)))
            if hit is not None:
                record_solution(cost_bits + hit[0] + 2.8, canonicalize_comm(KNode("add", (node, hit[1]))))
            hit1 = bank.get(tuple(s - t for t, s in zip(target_sig, sig)))
            if hit1 is not None:
                record_solution(cost_bits + hit1[0] + 2.8, KNode("sub", (node, hit1[1])))
            hit2 = bank.get(tuple(s + t for t, s in zip(target_sig, sig)))
            if hit2 is not None:
                record_solution(cost_bits + hit2[0] + 2.8, KNode("sub", (hit2[1], node)))
            if all(s != 0 and (t % s == 0) for t, s in zip(target_sig, sig)):
                hit_m = bank.get(tuple(t // s for t, s in zip(target_sig, sig)))
                if hit_m is not None:
                    record_solution(cost_bits + hit_m[0] + 2.8, canonicalize_comm(KNode("mul", (node, hit_m[1]))))
            if target_nonneg and all(s >= 0 for s in sig):
                hit_x = bank.get(tuple(t ^ s for t, s in zip(target_sig, sig)))
                if hit_x is not None:
                    record_solution(cost_bits + hit_x[0] + 2.8, canonicalize_comm(KNode("xor", (node, hit_x[1]))))
            if mitm_moduli and node.op not in ("const", "mod"):
                for p_val in mitm_moduli:
                    mb = mod_banks[p_val]
                    msig = tuple(s % p_val for s in sig)
                    hit_mp = mb.get(tuple((t - ms) % p_val for t, ms in zip(target_sig, msig)))
                    if hit_mp is not None:
                        c_tot = cost_bits + hit_mp[0] + 2.8 + 2.5 + math.log2(p_val) * 0.5
                        record_solution(c_tot, KNode("mod", (canonicalize_comm(KNode("add", (node, hit_mp[1]))), KNode("const", val=p_val))))
                    prev_m = mb.get(msig)
                    if prev_m is None or cost_bits < prev_m[0]:
                        mb[msig] = (cost_bits, node)

    def reg(node: KNode, cost_bits: float, sig: Tuple[int, ...], is_elem: bool = False) -> bool:
        nonlocal new_evals, dup_evals, t_new_us, t_dup_us
        if not clock.ok("reg"):
            return False
        t0 = time.process_time_ns()
        prev = bank.get(sig)
        if prev is None or cost_bits < prev[0] - 1e-9:
            bank[sig] = (cost_bits, node)
            check_sol(node, cost_bits, sig)
            new_evals += 1
            t_new_us += (time.process_time_ns() - t0) / 1000.0
        else:
            dup_evals += 1
            t_dup_us += (time.process_time_ns() - t0) / 1000.0
        if is_elem:
            pe = elem_bank.get(sig)
            if pe is None or cost_bits < pe[0] - 1e-9:
                elem_bank[sig] = (cost_bits, node)
        return True

    def sorted_f(src, cap):
        if not clock.ok("sort", force=True):
            return []
        items = [(c, nd, s) for s, (c, nd) in src.items()]
        items.sort(key=lambda t: (t[0], t[1].size()))
        return items[:cap]

    def strat_f(ec, lc):
        fe = sorted_f(elem_bank, ec)
        seen = {s for _, _, s in fe}
        fa = sorted_f(bank, ec + lc + 14)
        return fe + [t for t in fa if t[2] not in seen][:lc]

    def exp_elem(fr, depth, mark_elem=False):
        nonlocal line1135_skips
        for i, (ca, na, sa) in enumerate(fr):
            if not clock.ok("eo", force=True) or solved_ok():
                break
            for j, (cb, nb, sb) in enumerate(fr):
                if not clock.ok("ei") or solved_ok():
                    break
                if na.op == "const" and nb.op == "const" and depth >= 2:
                    continue
                for op in BINARY_OPS:
                    if solutions:
                        if not solved_ok():
                            line1135_skips += 1
                        break
                    if op in COMMUTATIVE_OPS and j < i:
                        continue
                    if i == j and op in ("sub", "xor", "max"):
                        continue
                    if op == "mul" and ((na.op == "const" and na.val == 1) or (nb.op == "const" and nb.val == 1)):
                        continue
                    if op == "add":
                        r = tuple(a + b for a, b in zip(sa, sb))
                    elif op == "sub":
                        r = tuple(a - b for a, b in zip(sa, sb))
                    elif op == "mul":
                        r = tuple(a * b for a, b in zip(sa, sb))
                    elif op == "max":
                        r = tuple(a if a >= b else b for a, b in zip(sa, sb))
                    else:
                        r = None if any(a < 0 or b < 0 for a, b in zip(sa, sb)) else tuple(a ^ b for a, b in zip(sa, sb))
                    if r is not None and not any(abs(v) > 100_000_000 for v in r):
                        if not reg(canonicalize_comm(KNode(op, (na, nb))), ca + cb + 2.8, r, mark_elem):
                            break

    def exp_macs(ml, fr, bcap=16):
        for mc in ml:
            if not clock.ok("mo", force=True) or solved_ok():
                break
            fn = compiled[mc.name]
            if mc.arity == 1:
                for ca, na, sa in fr:
                    if not clock.ok("mu") or solved_ok():
                        break
                    su = fn((sa,))
                    if su is not None and not reg(KNode(mc.name, (na,)), ca + mc.prior_bits, su):
                        break
            elif mc.arity == 2:
                bf = fr[:bcap]
                for ca, na, sa in bf:
                    if not clock.ok("mb1", force=True) or solved_ok():
                        break
                    for cb, nb, sb in bf:
                        if not clock.ok("mb2") or solved_ok():
                            break
                        sb_r = fn((sa, sb))
                        if sb_r is not None and not reg(KNode(mc.name, (na, nb)), ca + cb + mc.prior_bits, sb_r):
                            break

    stages_ms: Dict[str, float] = {}
    t = time.process_time()
    var_sigs = []
    for vi in range(arity_in):
        sv = tuple(inp[vi] for inp, _ in samples)
        var_sigs.append(sv)
        reg(KNode("var", val=vi), 2.0, sv, True)
    for cv in (1, 2, 3):
        reg(KNode("const", val=cv), 2.5, (cv,) * n_samples, True)
    f0 = sorted_f(bank, 18)
    exp_elem(f0, 1, True)
    stages_ms["d1_elem"] = (time.process_time() - t) * 1000.0

    mod_regime = False
    lib_app = False
    solved_at = "d1" if solved_ok() else None

    if not solved_ok() and clock.ok("s2", force=True):
        t = time.process_time()
        r2_elem1 = 0.0
        for es in elem_bank.keys():
            if not clock.ok("ve"):
                break
            r2_elem1 = max(r2_elem1, _r2_determination(es, target_sig))
        mod_regime = bool(mitm_moduli) and (r2_elem1 < 0.55)
        d_r2: Dict[str, float] = {}
        for nm, mc in macros.items():
            if mc.posterior_utility() < 0.30:
                d_r2[nm] = -1.0
                continue
            fn = compiled[nm]
            r2_m = 0.0
            probes = []
            if mc.arity == 1:
                for vi in range(arity_in):
                    su = fn((var_sigs[vi],))
                    if su is not None:
                        probes.append(su)
                        r2_m = max(r2_m, _r2_determination(su, target_sig))
            elif mc.arity == 2 and arity_in >= 2:
                chk = 0
                for vi in range(arity_in):
                    for vj in range(arity_in):
                        if vi == vj:
                            continue
                        sb = fn((var_sigs[vi], var_sigs[vj]))
                        if sb is not None:
                            probes.append(sb)
                            r2_m = max(r2_m, _r2_determination(sb, target_sig))
                        chk += 1
                        if chk >= 6:
                            break
                    if chk >= 6:
                        break
            for ps in probes[:4]:
                for vs in var_sigs[:3]:
                    r2_m = max(r2_m, _r2_determination(tuple(a + b for a, b in zip(ps, vs)), target_sig))
            d_r2[nm] = 0.05 if mod_regime else (r2_m - r2_elem1)
        stages_ms["voc"] = (time.process_time() - t) * 1000.0

        eligible = [mc for mc in macros.values() if mc.posterior_utility() >= 0.30]
        elig_u = [m for m in eligible if m.arity == 1]
        elig_b = [m for m in eligible if m.arity == 2]

        t = time.process_time()
        if elig_u:
            exp_macs(elig_u, f0)
        stages_ms["u0"] = (time.process_time() - t) * 1000.0
        if solved_ok() and solved_at is None:
            solved_at = "u0"

        lib_app = mod_regime or any(d_r2.get(m.name, -1.0) >= -0.12 for m in eligible)
        for depth in (2, 3):
            if not clock.ok(f"d{depth}", force=True) or solved_ok():
                break
            t = time.process_time()
            if elig_u and (depth == 3 or lib_app):
                exp_macs(elig_u, sorted_f(bank, 22))
            stages_ms[f"d{depth}_u"] = (time.process_time() - t) * 1000.0
            if solved_ok() and solved_at is None:
                solved_at = f"d{depth}_u"

            t = time.process_time()
            if not solved_ok() and elig_b and clock.ok(f"db{depth}", force=True):
                if depth == 2:
                    bcap = 8 if lib_app else 0
                else:
                    rem = clock.remaining_effective_ms()
                    bcap = 16 if rem >= 5.5 else (12 if rem >= 2.5 else 8)
                if bcap > 0:
                    exp_macs(elig_b, sorted_f(bank, bcap), bcap=bcap)
            stages_ms[f"d{depth}_b"] = (time.process_time() - t) * 1000.0
            if solved_ok() and solved_at is None:
                solved_at = f"d{depth}_b"

            t = time.process_time()
            if not solved_ok() and clock.ok(f"de{depth}", force=True):
                fs = strat_f(32, 6 if lib_app else 2) if depth == 2 else strat_f(16, 16)
                exp_elem(fs, depth, False)
            stages_ms[f"d{depth}_elem"] = (time.process_time() - t) * 1000.0
            if solved_ok() and solved_at is None:
                solved_at = f"d{depth}_elem"

    return {
        "n_mod": len(mitm_moduli),
        "mod_reg": mod_regime,
        "lib_app": lib_app,
        "solved_at": solved_at,
        "line1135_skips": line1135_skips,
        "new_evals": new_evals,
        "dup_evals": dup_evals,
        "tau_new_us": t_new_us / max(1, new_evals),
        "tau_dup_us": t_dup_us / max(1, dup_evals),
        "stages_ms": stages_ms,
    }


def generate_r2_cost_law_and_stage_json(out_json: Path, md: OmegaLPMR2) -> Dict[str, Any]:
    r1_suites = {sd: build_blind_suite_r1(sd) for sd in (42, 101, 719)}
    r2_suites = {sd: build_new_blind_suite_r2(sd) for sd in (505, 606, 707)}

    tau_by_mod: Dict[int, List[float]] = defaultdict(list)
    tau_dup_all: List[float] = []
    cat_summary: Dict[str, Any] = {}

    for cat, suites, sds in (
        ("N3_New_NoSharedStructure_NegControl", r1_suites, (42, 101, 719)),
        ("B2_Unseen_Subroutine_Composition", r1_suites, (42, 101, 719)),
        ("B5_Distribution_Shift", r1_suites, (42, 101, 719)),
        ("N1_New_Arity4_And_1", r1_suites, (42, 101, 719)),
        ("H2_New_UnseenArity5_And_3_4_Comp", r2_suites, (505, 606, 707)),
    ):
        st_sums: Dict[str, float] = defaultdict(float)
        solved_where: Dict[str, int] = defaultdict(int)
        lib_app_true = mod_reg_true = l1135_eps = 0
        l1135_skip_counts: List[int] = []
        n = 0
        for sd in sds:
            for pr, _tg, _ in suites[sd][cat]:
                ext = _extract_numeric(pr)
                if ext is None:
                    continue
                n += 1
                p = _profile_model_d_single(md, ext[0], 12.0)
                if p["new_evals"] >= 20:
                    tau_by_mod[p["n_mod"]].append(p["tau_new_us"])
                if p["dup_evals"] >= 20:
                    tau_dup_all.append(p["tau_dup_us"])
                solved_where[str(p["solved_at"])] += 1
                lib_app_true += int(p["lib_app"])
                mod_reg_true += int(p["mod_reg"])
                if p["line1135_skips"] > 0:
                    l1135_eps += 1
                    l1135_skip_counts.append(p["line1135_skips"])
                for sk, sv in p["stages_ms"].items():
                    st_sums[sk] += sv
        cat_summary[cat] = {
            "numeric_episodes": n,
            "lib_app_true_count": lib_app_true,
            "mod_regime_true_count": mod_reg_true,
            "line1135_bug_episodes": l1135_eps,
            "line1135_skips_min_max": [min(l1135_skip_counts), max(l1135_skip_counts)] if l1135_skip_counts else [0, 0],
            "solved_stage_counts": dict(solved_where),
            "mean_stage_cpu_ms": {k: round(v / max(1, n), 4) for k, v in sorted(st_sums.items())},
        }

    cost_law = {
        "note": "Phase-1 mechanism cost-model profiling (non-formal timing; A02 metering owns formal budget claims).",
        "tau_new_us_by_n_mod": {
            str(nm): {
                "n": len(vals),
                "median_us": round(float(np.median(vals)), 3),
                "mean_us": round(float(np.mean(vals)), 3),
            }
            for nm, vals in sorted(tau_by_mod.items())
        },
        "tau_dup_us": {
            "n": len(tau_dup_all),
            "median_us": round(float(np.median(tau_dup_all)), 3),
            "mean_us": round(float(np.mean(tau_dup_all)), 3),
        },
    }

    payload = {
        "schema": "a01_r2_mechanism_profile_v1",
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "candidate_e_status": CANDIDATE_E_STATUS,
        "empirical_cost_law": cost_law,
        "category_stage_profiles_12ms": cat_summary,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def generate_candidate_e_falsification_csv(out_csv: Path, mc_macros, md_macros) -> List[Dict[str, Any]]:
    """Reproduce full Phase-1 dev falsification across val_seed=9001 and synthetic S1-S5 (A/C/D vs E_init/E_rev1/E_rev2)."""
    val = build_validation_tasks_r1(9001)
    syn = build_synthetic_controlled_dev_suite(202612)
    models = [
        ("A_MITM_NoLib", lambda cap: OmegaLPMR2(500_000, cap, 2.0 * cap + 4.0, macros=None, mode="A_MITM_NoLib", online_feedback=False)),
        ("C_Gen21_R1_VOI", lambda cap: OmegaLPMR2(500_000, cap, 2.0 * cap + 4.0, macros=mc_macros, mode="C_Gen21_R1_VOI", online_feedback=False)),
        ("D_Gen21_R2_StratifiedVOI", lambda cap: OmegaLPMR2(500_000, cap, 2.0 * cap + 4.0, macros=md_macros, mode="D_BayesMDL_Stratified_VOI", online_feedback=False)),
        ("E_init_FALSIFIED", lambda cap: FalsifiedOmegaLPME(500_000, cap, 2.0 * cap + 4.0, macros=md_macros, variant="E_init", online_feedback=False)),
        ("E_rev1_FALSIFIED", lambda cap: FalsifiedOmegaLPME(500_000, cap, 2.0 * cap + 4.0, macros=md_macros, variant="E_rev1", online_feedback=False)),
        ("E_rev2_FALSIFIED", lambda cap: FalsifiedOmegaLPME(500_000, cap, 2.0 * cap + 4.0, macros=md_macros, variant="E_rev2", online_feedback=False)),
    ]

    rows: List[Dict[str, Any]] = []
    # 1. Official disjoint validation split
    for cap in (2.0, 4.0, 8.0, 12.0):
        for mname, fac in models:
            m = fac(cap)
            ok = wr = ab = 0
            tot_ms = 0.0
            for pr, tg in val:
                r = m.solve_episode(pr, 64)
                if r["output"] == tg:
                    ok += 1
                elif r["output"] == "<ABSTAIN>":
                    ab += 1
                else:
                    wr += 1
                tot_ms += float(r["e2e_cpu_ms"])
            rows.append({
                "split": "val_seed_9001",
                "category": "ALL_VAL_15",
                "cpu_cap_ms": cap,
                "model": mname,
                "total": len(val),
                "correct": ok,
                "wrong": wr,
                "abstain": ab,
                "acc_pct": round(100.0 * ok / len(val), 2),
                "mean_internal_cpu_ms": round(tot_ms / len(val), 3),
            })

    # 2. Synthetic controlled dev suite
    for cap in (2.0, 4.0, 6.0, 12.0, 20.0):
        for cat, items in syn.items():
            for mname, fac in models:
                m = fac(cap)
                ok = wr = ab = 0
                tot_ms = 0.0
                for pr, tg in items:
                    r = m.solve_episode(pr, 64)
                    if r["output"] == tg:
                        ok += 1
                    elif r["output"] == "<ABSTAIN>":
                        ab += 1
                    else:
                        wr += 1
                    tot_ms += float(r["e2e_cpu_ms"])
                rows.append({
                    "split": "synthetic_dev_202612",
                    "category": cat,
                    "cpu_cap_ms": cap,
                    "model": mname,
                    "total": len(items),
                    "correct": ok,
                    "wrong": wr,
                    "abstain": ab,
                    "acc_pct": round(100.0 * ok / len(items), 2),
                    "mean_internal_cpu_ms": round(tot_ms / len(items), 3),
                })

    write_csv(out_csv, rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="A01 Phase-1 Mechanism Analysis & Falsification Evidence Generator")
    parser.add_argument("--out-dir", type=Path, default=_MECH_DIR / "data", help="Output directory for CSV/JSON artifacts")
    args = parser.parse_args()
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    print("=== A01 PHASE-1 MECHANISM ANALYSIS & FALSIFICATION REPLAY ===")
    print(f"Python: {platform.python_version()} | NumPy: {np.__version__} | Status: {CANDIDATE_E_STATUS}")

    # Train & calibrate identically to Gen-21-R2 (disjoint wake=2026, val=9001)
    wake = build_wake_tasks_r1(2026)
    val = build_validation_tasks_r1(9001)
    mw = OmegaLPMR2(1800, allow_binary_macros=True, use_mitm=True)
    mw.wake_sleep_train_library(wake, max_macros=4)
    clean_macros = mw.library.macros

    mc_cal = OmegaLPMR2(1800, 12.0, 28.0, macros=clean_macros, mode="C_Gen21_R1_VOI")
    mc_cal.calibrate_r1_style(val)
    md_cal = OmegaLPMR2(1800, 12.0, 28.0, macros=clean_macros, mode="D_BayesMDL_Stratified_VOI")
    md_cal.calibrate_on_validation_counterfactual(val)

    print("\n[1/4] Generating Theorem 3 small-sample R^2 multiple-testing table...")
    t3 = generate_theorem3_table(out_dir / "theorem3_small_sample_r2_null.csv")
    for r in t3:
        if r["num_probes_P"] in (1, 12, 20) and r["r2_threshold"] in (0.50, 0.70):
            print(f"  m=6 P={r['num_probes_P']:2d} r>={r['r2_threshold']:.2f} | theory={r['max_probe_fp_theory']:.4f} mc={r['max_probe_fp_mc_20k']:.4f}")

    print("\n[2/4] Generating Theorem 4 arity retention & Stage-1 tie-breaking table...")
    t4 = generate_theorem4_table(out_dir / "theorem4_arity_retention_and_ties.csv")
    for r in t4:
        print(f"  {r['case_type']:22s} | elem={r['elem_bank_size']:3d} top32={r['top32_retention_pct']:5.1f}% vc_ret={r['var_const_retention_pct']:5.1f}% bcap8_u={r['bcap8_unary_lift_slots']} add2v1_row={r['add_2_v1_rank_row_major']} add2v1_l1={r['add_2_v1_rank_l1_stage1']}")

    print("\n[3/4] Profiling R2 Model D empirical cost law & Defect D1 (line-1135) counts...")
    r2_prof = generate_r2_cost_law_and_stage_json(out_dir / "r2_stage_and_cost_law.json", md_cal)
    print("  tau_new_us_by_n_mod:", r2_prof["empirical_cost_law"]["tau_new_us_by_n_mod"])
    print("  tau_dup_us:", r2_prof["empirical_cost_law"]["tau_dup_us"])
    for cat, info in r2_prof["category_stage_profiles_12ms"].items():
        print(f"  {cat:36s} | n={info['numeric_episodes']:2d} lib_app={info['lib_app_true_count']:2d} line1135_eps={info['line1135_bug_episodes']:2d} skips={info['line1135_skips_min_max']}")

    print("\n[4/4] Replaying full Phase-1 Candidate E dev falsification record (val + synthetic S1-S5)...")
    dev_rows = generate_candidate_e_falsification_csv(out_dir / "candidate_e_falsification_dev_results.csv", mc_cal.library.macros, md_cal.library.macros)
    # Print concise summary for S3 (N3-type) and S1 (k=4,5) at 12.0ms and 4.0ms
    for cap in (4.0, 12.0, 20.0):
        print(f"  --- Synthetic dev summary @ {cap:.1f}ms ---")
        for cat in ("S1_HighArity_4_5_Comp", "S2_ComposedUnary_Shifted", "S3_NonShared_BitwiseMax_SmallOut", "S4_DeepMod_SubMDL_Risk"):
            sub = [r for r in dev_rows if r["split"] == "synthetic_dev_202612" and r["category"] == cat and r["cpu_cap_ms"] == cap]
            line = " | ".join(f"{r['model'].split('_')[0] if not r['model'].startswith('E_') else r['model'][:6]}={r['correct']}/{r['total']}({r['mean_internal_cpu_ms']:.2f}ms)" for r in sub)
            print(f"    {cat:34s} | {line}")

    print(f"\n=== A01 PHASE-1 ANALYSIS COMPLETE IN {time.perf_counter() - t0:.2f}s ===")


if __name__ == "__main__":
    main()
