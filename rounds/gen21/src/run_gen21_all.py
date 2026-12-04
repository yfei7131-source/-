"""PROJECT Ω / Gen-21: Master Reproducible Benchmark, Ablation, Cost-Accounting & IR v5 Runner."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import sys
import time
import tracemalloc
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
PKG_DIR = SRC_DIR.parent
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(0, str(SRC_DIR / "gen20_ref"))

from gen20_ref.omega_lpm_gen20 import (
    ASTNode as G20ASTNode,
    LearnedMacro as G20Macro,
    OmegaLPMGen20,
    get_prim_op_counter as g20_get_prim,
    reset_prim_op_counter as g20_reset_prim,
)
from gen20_ref.preregistered_blind_suite_gen20 import build_blind_suite_gen20, build_wake_training_tasks
from gen20_ref.resource_guard_gen20 import read_os_memory_bytes
from omega_lpm_gen21 import KNode, LearnedSubroutine, OmegaLPMGen21
from preregistered_blind_suite_gen21 import (
    PREREGISTRATION_SPEC,
    build_blind_suite_gen21,
    build_wake_tasks_gen21,
)

SEEDS = PREREGISTRATION_SPEC["seeds"]


def ci95(values: List[float]) -> Tuple[float, float]:
    """Return (mean, half_width_95ci) using t-multiplier 2.776 for n=5 seeds."""
    arr = np.asarray(values, dtype=np.float64)
    mean = float(arr.mean())
    if len(arr) <= 1:
        return mean, 0.0
    se = float(arr.std(ddof=1)) / math.sqrt(len(arr))
    t_mult = 2.776 if len(arr) == 5 else 1.96
    return mean, t_mult * se


def compute_calibration(preds_conf: List[Tuple[float, int]]) -> Dict[str, float]:
    """Compute Brier score and 5-bin ECE over non-abstained predictions (conf, is_correct)."""
    if not preds_conf:
        return {"brier": 0.0, "ece": 0.0, "n_pred": 0}
    n = len(preds_conf)
    brier = sum((c - y) ** 2 for c, y in preds_conf) / n
    ece = 0.0
    for b in range(5):
        lo, hi = b * 0.2, (b + 1) * 0.2
        grp = [(c, y) for c, y in preds_conf if (lo <= c < hi) or (b == 4 and c == 1.0)]
        if grp:
            avg_c = sum(c for c, _ in grp) / len(grp)
            avg_y = sum(y for _, y in grp) / len(grp)
            ece += (len(grp) / n) * abs(avg_c - avg_y)
    return {"brier": round(brier, 4), "ece": round(ece, 4), "n_pred": n}


def make_random_library_gen21() -> Dict[str, LearnedSubroutine]:
    """Equal-capacity random macro library confound control (2 unary + 1 binary, unlearned)."""
    return {
        "RND_0": LearnedSubroutine(
            name="RND_0", arity=1,
            body=KNode("xor", (KNode("param", val=0), KNode("const", val=2))),
            prior_bits=1.8, compression_gain_bits=0.0, body_prim_ops=1,
        ),
        "RND_1": LearnedSubroutine(
            name="RND_1", arity=1,
            body=KNode("sub", (KNode("param", val=0), KNode("const", val=3))),
            prior_bits=1.8, compression_gain_bits=0.0, body_prim_ops=1,
        ),
        "RND_2": LearnedSubroutine(
            name="RND_2", arity=2,
            body=KNode("add", (KNode("xor", (KNode("param", val=0), KNode("const", val=1))), KNode("param", val=1))),
            prior_bits=2.2, compression_gain_bits=0.0, body_prim_ops=2,
        ),
    }


def make_random_library_gen20() -> Dict[str, G20Macro]:
    return {
        "RND_0": G20Macro("RND_0", 1, G20ASTNode("xor", (G20ASTNode("$0"), G20ASTNode("const", val=2))), 1.8, 0.0),
        "RND_1": G20Macro("RND_1", 1, G20ASTNode("sub", (G20ASTNode("$0"), G20ASTNode("const", val=3))), 1.8, 0.0),
    }


def run_part1_gen20_regression(data_dir: Path) -> Dict[str, Any]:
    """Requirement 1: Full Gen-20 regression (125 deep + 100 cubic) with exact CPU/evals/prim_ops/mem/train cost."""
    print("\n=== PART 1: Gen-20 Regression & Full Cost Accounting ===")
    wake_g20 = build_wake_training_tasks(seed=PREREGISTRATION_SPEC["wake_seed"])
    wake_g21 = build_wake_tasks_gen21(seed=PREREGISTRATION_SPEC["wake_seed"])

    # Train Gen-20 Wake-Sleep library
    m_g20_ws = OmegaLPMGen20(max_synth_evals=1800)
    g20_reset_prim()
    tracemalloc.start()
    t_c0, t_w0 = time.process_time(), time.perf_counter()
    g20_macros_admitted = m_g20_ws.wake_sleep_train_library(wake_g20, max_macros=4)
    g20_train_cpu_ms = (time.process_time() - t_c0) * 1000.0
    g20_train_wall_ms = (time.perf_counter() - t_w0) * 1000.0
    _, g20_train_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    g20_train_prim = g20_get_prim()

    # Train Gen-21 Unary-Only and Multi-Param libraries
    m_g21_u = OmegaLPMGen21(max_synth_evals=1800, allow_binary_macros=False, use_mitm=False)
    g21_u_admitted = m_g21_u.wake_sleep_train_library(wake_g21, max_macros=4)
    m_g21_mp = OmegaLPMGen21(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
    g21_mp_admitted = m_g21_mp.wake_sleep_train_library(wake_g21, max_macros=4)

    print(f"  Gen-20 Wake-Sleep: {[m.body.pretty() for m in g20_macros_admitted]} | train_cpu={g20_train_cpu_ms:.2f}ms, prim_ops={g20_train_prim}")
    print(f"  Gen-21 Unary-Only: {[m.body.pretty() for m in g21_u_admitted]} | train_cpu={m_g21_u.wake_train_stats['total_train_cpu_ms']:.2f}ms")
    print(f"  Gen-21 MultiParam: {[(m.name, m.arity, m.body.pretty()) for m in g21_mp_admitted]} | train_cpu={m_g21_mp.wake_train_stats['total_train_cpu_ms']:.2f}ms")

    models = [
        ("Gen20_NoLibrary_1800", "g20", OmegaLPMGen20(1800, macros=None), 0.0),
        ("Gen20_RandomLib_1800", "g20", OmegaLPMGen20(1800, macros=make_random_library_gen20()), 0.0),
        ("Gen20_WakeSleep_1800", "g20", OmegaLPMGen20(1800, macros=m_g20_ws.library.macros), g20_train_cpu_ms),
        ("Gen21_NoLib_NoMITM_1800", "g21", OmegaLPMGen21(1800, macros=None, use_mitm=False), 0.0),
        ("Gen21_RandomLib_1800", "g21", OmegaLPMGen21(1800, macros=make_random_library_gen21(), use_mitm=False), 0.0),
        ("Gen21_UnaryLib_NoMITM_1800", "g21", OmegaLPMGen21(1800, macros=m_g21_u.library.macros, use_mitm=False), m_g21_u.wake_train_stats["total_train_cpu_ms"]),
        ("Gen21_MultiParamLib_NoMITM_1800", "g21", OmegaLPMGen21(1800, macros=m_g21_mp.library.macros, use_mitm=False), m_g21_mp.wake_train_stats["total_train_cpu_ms"]),
        ("Gen21_NoLib_MITM_1800", "g21", OmegaLPMGen21(1800, macros=None, use_mitm=True), 0.0),
        ("Gen21_Full_OmegaLPM_1800", "g21", OmegaLPMGen21(1800, macros=m_g21_mp.library.macros, use_mitm=True), m_g21_mp.wake_train_stats["total_train_cpu_ms"]),
    ]

    rows: List[Dict[str, Any]] = []
    for name, kind, model, train_cpu_ms in models:
        for suite_key in ("Blind_1_Deep_Compositions", "Blind_4_OutOfBasis_Cubic_Boundary"):
            seed_accs: List[float] = []
            ok = wr = ab = tot = 0
            tot_ev = tot_prim = tot_mitm = 0
            if kind == "g20":
                g20_reset_prim()
            tc0, tw0 = time.process_time(), time.perf_counter()
            for sd in SEEDS:
                items = build_blind_suite_gen20(seed=sd)[suite_key]
                s_ok = 0
                for pr, tg in items:
                    tot += 1
                    r = model.solve_episode(pr, max_output_bytes=64)
                    if kind == "g20":
                        tot_ev += model.last_synth_evals
                    else:
                        tot_ev += model.last_synth_stats.evals
                        tot_prim += model.last_synth_stats.prim_ops
                        tot_mitm += model.last_synth_stats.mitm_lookups
                    if r["output"] == "<ABSTAIN>":
                        ab += 1
                    elif r["output"] == tg:
                        ok += 1
                        s_ok += 1
                    else:
                        wr += 1
                seed_accs.append(s_ok / len(items))
            cpu_ms = (time.process_time() - tc0) * 1000.0
            wall_ms = (time.perf_counter() - tw0) * 1000.0
            peak_b = read_os_memory_bytes()["vm_rss_bytes"]
            if kind == "g20":
                tot_prim = g20_get_prim()
            mean_acc, ci_hw = ci95(seed_accs)
            cov = (ok + wr) / tot
            cond = ok / max(1, ok + wr)
            row = {
                "model": name,
                "suite": suite_key,
                "total": tot,
                "correct": ok,
                "wrong": wr,
                "abstain": ab,
                "exact_acc_pct": round(100.0 * ok / tot, 2),
                "ci95_pct": round(100.0 * ci_hw, 2),
                "coverage_pct": round(100.0 * cov, 2),
                "cond_acc_pct": round(100.0 * cond, 2),
                "mean_evals": round(tot_ev / tot, 1),
                "total_prim_ops": tot_prim,
                "mitm_lookups": tot_mitm,
                "infer_cpu_ms": round(cpu_ms, 2),
                "train_cpu_ms": round(train_cpu_ms, 2),
                "total_amortized_cpu_ms": round(cpu_ms + train_cpu_ms, 2),
                "wall_ms": round(wall_ms, 2),
                "vm_rss_kb": round(peak_b / 1024.0, 1),
            }
            rows.append(row)
            if suite_key == "Blind_1_Deep_Compositions":
                print(
                    f"  {name:32s} | Deep125: {ok:3d}/125 ({row['exact_acc_pct']:5.1f}%±{row['ci95_pct']:4.1f}%) "
                    f"wr={wr} ab={ab:3d} | ev={row['mean_evals']:6.1f} | cpu={row['infer_cpu_ms']:7.1f}ms (+{row['train_cpu_ms']:.1f}ms tr) | prim={tot_prim:,}"
                )

    csv_path = data_dir / "part1_gen20_regression.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    return {
        "g20_train_cpu_ms": round(g20_train_cpu_ms, 3),
        "g20_train_wall_ms": round(g20_train_wall_ms, 3),
        "g20_train_prim_ops": g20_train_prim,
        "g20_train_peak_kb": round(g20_train_peak / 1024.0, 1),
        "g20_macros": [m.body.pretty() for m in g20_macros_admitted],
        "g21_unary_macros": [m.body.pretty() for m in g21_u_admitted],
        "g21_multiparam_macros": [
            {"name": m.name, "arity": m.arity, "body": m.body.pretty(), "gain_bits": m.compression_gain_bits, "prim_ops": m.body_prim_ops, "support": m.support_count}
            for m in g21_mp_admitted
        ],
        "g21_train_stats": m_g21_mp.wake_train_stats,
        "g21_u_train_stats": m_g21_u.wake_train_stats,
        "g21_u_macros_obj": m_g21_u.library.macros,
        "g21_mp_macros_obj": m_g21_mp.library.macros,
        "g20_ws_macros_obj": m_g20_ws.library.macros,
        "rows": rows,
    }


def run_part2_and_part3_blind_suite(
    data_dir: Path,
    g20_ws_macros: Dict[str, G20Macro],
    g21_u_macros: Dict[str, LearnedSubroutine],
    g21_mp_macros: Dict[str, LearnedSubroutine],
    g20_train_cpu_ms: float,
    g21_u_train_cpu_ms: float,
    g21_mp_train_cpu_ms: float,
) -> Dict[str, Any]:
    """Requirements 3 & 4: Preregistered Gen-21 Blind Suite under BOTH Regime A (1800 evals) & Regime B (12ms CPU)."""
    print("\n=== PART 2: Preregistered Gen-21 Blind Suite (Regime A: Equal Candidate Budget = 1,800) ===")
    models_a = [
        ("Gen20_Orig_WakeSleep", "g20", OmegaLPMGen20(1800, macros=g20_ws_macros), g20_train_cpu_ms),
        ("Gen21_GenericMDL_SizeOrder", "g21", OmegaLPMGen21(1800, macros=None, use_mitm=False, generic_size_order=True), 0.0),
        ("Gen21_NoLib_NoMITM", "g21", OmegaLPMGen21(1800, macros=None, use_mitm=False), 0.0),
        ("Gen21_RandomLib_EqualCap", "g21", OmegaLPMGen21(1800, macros=make_random_library_gen21(), use_mitm=False), 0.0),
        ("Gen21_UnaryLib_Only", "g21", OmegaLPMGen21(1800, macros=g21_u_macros, use_mitm=False), g21_u_train_cpu_ms),
        ("Gen21_MultiParamLib_Only", "g21", OmegaLPMGen21(1800, macros=g21_mp_macros, use_mitm=False), g21_mp_train_cpu_ms),
        ("Gen21_MITM_Only", "g21", OmegaLPMGen21(1800, macros=None, use_mitm=True), 0.0),
        ("Gen21_Full_OmegaLPM", "g21", OmegaLPMGen21(1800, macros=g21_mp_macros, use_mitm=True), g21_mp_train_cpu_ms),
    ]

    # Pre-generate all 5 seeds of the locked suite
    suites_by_seed = {sd: build_blind_suite_gen21(seed=sd) for sd in SEEDS}
    categories = list(suites_by_seed[SEEDS[0]].keys())

    summary_rows_a: List[Dict[str, Any]] = []
    per_seed_rows: List[Dict[str, Any]] = []

    for m_name, kind, model, tr_cpu in models_a:
        m_solvable_ok = m_solvable_tot = m_solvable_wr = m_solvable_ab = 0
        m_total_cpu = 0.0
        m_total_prim = 0
        cal_pairs: List[Tuple[float, int]] = []

        for cat in categories:
            is_unid = (cat == "B7_Unidentifiable_And_Adversarial")
            cat_ok = cat_wr = cat_ab = cat_tot = 0
            cat_ev = cat_prim = cat_mitm = 0
            seed_scores: List[float] = []
            if kind == "g20":
                g20_reset_prim()
            tc0 = time.process_time()
            for sd in SEEDS:
                items = suites_by_seed[sd][cat]
                s_ok = s_wr = s_ab = 0
                for pr, tg, _tag in items:
                    cat_tot += 1
                    r = model.solve_episode(pr, max_output_bytes=64)
                    if kind == "g20":
                        cat_ev += model.last_synth_evals
                    else:
                        cat_ev += model.last_synth_stats.evals
                        cat_prim += model.last_synth_stats.prim_ops
                        cat_mitm += model.last_synth_stats.mitm_lookups

                    out = r["output"]
                    if is_unid:
                        if out == "<ABSTAIN>":
                            cat_ok += 1
                            s_ok += 1
                            cat_ab += 1
                            s_ab += 1
                        else:
                            cat_wr += 1
                            s_wr += 1
                            conf = float(r.get("confidence", 0.9))
                            cal_pairs.append((conf, 0))
                    else:
                        if out == "<ABSTAIN>":
                            cat_ab += 1
                            s_ab += 1
                        elif out == tg:
                            cat_ok += 1
                            s_ok += 1
                            conf = float(r.get("confidence", 0.9))
                            cal_pairs.append((conf, 1))
                        else:
                            cat_wr += 1
                            s_wr += 1
                            conf = float(r.get("confidence", 0.9))
                            cal_pairs.append((conf, 0))
                seed_scores.append(s_ok / len(items))
                per_seed_rows.append({
                    "regime": "RegimeA_1800evals",
                    "model": m_name,
                    "category": cat,
                    "seed": sd,
                    "total": len(items),
                    "correct_or_proper_abstain": s_ok,
                    "wrong": s_wr,
                    "abstain": s_ab,
                    "score_pct": round(100.0 * s_ok / len(items), 2),
                })
            cat_cpu = (time.process_time() - tc0) * 1000.0
            if kind == "g20":
                cat_prim = g20_get_prim()
            m_total_cpu += cat_cpu
            m_total_prim += cat_prim

            if not is_unid:
                m_solvable_ok += cat_ok
                m_solvable_tot += cat_tot
                m_solvable_wr += cat_wr
                m_solvable_ab += cat_ab

            mean_s, hw_s = ci95(seed_scores)
            cov = (cat_ok + cat_wr) / cat_tot if not is_unid else (cat_wr / cat_tot)
            cond = (cat_ok / max(1, cat_ok + cat_wr)) if not is_unid else (1.0 if cat_wr == 0 else 0.0)
            summary_rows_a.append({
                "model": m_name,
                "category": cat,
                "total": cat_tot,
                "correct": cat_ok,
                "wrong": cat_wr,
                "abstain": cat_ab,
                "exact_acc_pct": round(100.0 * cat_ok / cat_tot, 2),
                "ci95_pct": round(100.0 * hw_s, 2),
                "coverage_pct": round(100.0 * cov, 2),
                "cond_acc_pct": round(100.0 * cond, 2),
                "mean_evals": round(cat_ev / cat_tot, 1),
                "prim_ops": cat_prim,
                "mitm_lookups": cat_mitm,
                "cpu_ms": round(cat_cpu, 2),
            })

        cal = compute_calibration(cal_pairs)
        print(
            f"  {m_name:28s} | Solvable(B1-B6,B8): {m_solvable_ok:3d}/{m_solvable_tot} ({100*m_solvable_ok/m_solvable_tot:5.1f}%) "
            f"wr={m_solvable_wr:2d} ab={m_solvable_ab:3d} | cpu={m_total_cpu:7.1f}ms (+{tr_cpu:.1f}ms tr) | ECE={cal['ece']:.4f} Brier={cal['brier']:.4f}"
        )

    with (data_dir / "part2_blind_equal_candidates.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows_a[0].keys()))
        w.writeheader()
        w.writerows(summary_rows_a)

    with (data_dir / "part2_per_seed_detail.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(per_seed_rows[0].keys()))
        w.writeheader()
        w.writerows(per_seed_rows)

    # ------------------------------------------------------------------
    # PART 3: Regime B — Equal Real CPU Time Budget (12.0 ms/ep, high eval cap)
    # ------------------------------------------------------------------
    print("\n=== PART 3: Regime B — Equal Real CPU Time Budget (max_cpu_ms = 12.0 ms/ep, max_evals = 500,000) ===")
    cpu_cap = PREREGISTRATION_SPEC["regime_b_equal_cpu_ms"]["max_cpu_ms"]
    eval_cap_b = PREREGISTRATION_SPEC["regime_b_equal_cpu_ms"]["max_evals"]
    math_cats = [
        "B1_Unseen_Arity_1_And_3",
        "B2_Unseen_Subroutine_Composition",
        "B3_Depth_Extrapolation",
        "B4_Symbol_Renaming_And_Formats",
        "B5_Distribution_Shift",
        "B6_NoSharedStructure_NegControl",
    ]
    models_b = [
        ("Gen21_GenericMDL_SizeOrder", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=None, use_mitm=False, generic_size_order=True), 0.0),
        ("Gen21_NoLib_NoMITM", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=None, use_mitm=False), 0.0),
        ("Gen21_RandomLib_EqualCap", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=make_random_library_gen21(), use_mitm=False), 0.0),
        ("Gen21_UnaryLib_Only", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=g21_u_macros, use_mitm=False), g21_u_train_cpu_ms),
        ("Gen21_MultiParamLib_Only", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=g21_mp_macros, use_mitm=False), g21_mp_train_cpu_ms),
        ("Gen21_MITM_Only", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=None, use_mitm=True), 0.0),
        ("Gen21_Full_OmegaLPM", OmegaLPMGen21(eval_cap_b, cpu_cap, macros=g21_mp_macros, use_mitm=True), g21_mp_train_cpu_ms),
    ]

    rows_b: List[Dict[str, Any]] = []
    for m_name, model, tr_cpu in models_b:
        ok = wr = ab = tot = 0
        tot_ev = tot_prim = tot_mitm = 0
        seed_accs: List[float] = []
        tc0 = time.process_time()
        for sd in SEEDS:
            s_ok = s_tot = 0
            for cat in math_cats:
                for pr, tg, _tag in suites_by_seed[sd][cat]:
                    tot += 1
                    s_tot += 1
                    r = model.solve_episode(pr, max_output_bytes=64)
                    tot_ev += model.last_synth_stats.evals
                    tot_prim += model.last_synth_stats.prim_ops
                    tot_mitm += model.last_synth_stats.mitm_lookups
                    if r["output"] == "<ABSTAIN>":
                        ab += 1
                    elif r["output"] == tg:
                        ok += 1
                        s_ok += 1
                    else:
                        wr += 1
            seed_accs.append(s_ok / s_tot)
        infer_cpu = (time.process_time() - tc0) * 1000.0
        peak_b = read_os_memory_bytes()["vm_rss_bytes"]
        mean_a, hw_a = ci95(seed_accs)
        row = {
            "model": m_name,
            "cpu_cap_ms_per_ep": cpu_cap,
            "total_episodes": tot,
            "correct": ok,
            "wrong": wr,
            "abstain": ab,
            "exact_acc_pct": round(100.0 * ok / tot, 2),
            "ci95_pct": round(100.0 * hw_a, 2),
            "coverage_pct": round(100.0 * (ok + wr) / tot, 2),
            "cond_acc_pct": round(100.0 * ok / max(1, ok + wr), 2),
            "mean_evals": round(tot_ev / tot, 1),
            "total_prim_ops": tot_prim,
            "mitm_lookups": tot_mitm,
            "infer_cpu_ms": round(infer_cpu, 2),
            "train_cpu_ms": round(tr_cpu, 2),
            "total_amortized_cpu_ms": round(infer_cpu + tr_cpu, 2),
            "amortized_ms_per_ep": round((infer_cpu + tr_cpu) / tot, 3),
            "vm_rss_kb": round(peak_b / 1024.0, 1),
        }
        rows_b.append(row)
        print(
            f"  {m_name:28s} | Math(B1-B6): {ok:3d}/{tot} ({row['exact_acc_pct']:5.1f}%±{row['ci95_pct']:4.1f}%) "
            f"wr={wr:2d} ab={ab:3d} | cpu={row['infer_cpu_ms']:6.1f}ms (+{tr_cpu:.1f}ms tr) | {row['amortized_ms_per_ep']:.2f}ms/ep"
        )

    with (data_dir / "part3_equal_cpu_budget.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_b[0].keys()))
        w.writeheader()
        w.writerows(rows_b)

    return {"regime_a_rows": summary_rows_a, "regime_b_rows": rows_b}


def run_part4_language_and_ir(
    data_dir: Path,
    ckpt_dir: Path,
    g21_mp_macros: Dict[str, LearnedSubroutine],
    p1_res: Dict[str, Any],
    p23_res: Dict[str, Any],
) -> Dict[str, Any]:
    """Requirement 6: Traceable isolated real-corpus language check + Checkpoint + Ω-H Workload IR v5."""
    print("\n=== PART 4: Traceable Isolated Real-Corpus Language Check & Ω-H IR v5 ===")
    py_dir = Path("/usr/lib/python3.11")
    # Strictly disjoint real Python stdlib files (traceable paths!)
    train_files = [py_dir / "json" / "decoder.py", py_dir / "json" / "encoder.py", py_dir / "csv.py"]
    test_files = [py_dir / "difflib.py"]

    train_bytes = b""
    for fp in train_files:
        if fp.exists():
            train_bytes += fp.read_bytes()
    train_bytes = train_bytes[:18_000]

    test_bytes = b""
    for fp in test_files:
        if fp.exists():
            test_bytes += fp.read_bytes()
    test_bytes = test_bytes[:5_000]

    tr_sha = hashlib.sha256(train_bytes).hexdigest()[:16]
    te_sha = hashlib.sha256(test_bytes).hexdigest()[:16]

    m_lm = OmegaLPMGen21(use_coherent_mix=True, max_order=5, macros=g21_mp_macros)
    t0 = time.perf_counter()
    m_lm.train_bytes(train_bytes)
    lm_train_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    frozen_bpc = m_lm.eval_bpc(test_bytes, online=False)
    lm_frozen_ms = (time.perf_counter() - t1) * 1000.0

    # Save bit-exact checkpoint and verify roundtrip
    ckpt_path = ckpt_dir / "omega_lpm_gen21_python_code.json"
    m_lm.save_checkpoint(ckpt_path)
    ckpt_size = ckpt_path.stat().st_size
    m_loaded = OmegaLPMGen21.load_checkpoint(ckpt_path)
    frozen_bpc_reload = m_loaded.eval_bpc(test_bytes, online=False)
    ckpt_abs_diff = abs(frozen_bpc - frozen_bpc_reload)

    # Online eval on a fresh copy loaded from checkpoint
    t2 = time.perf_counter()
    online_bpc = m_loaded.eval_bpc(test_bytes, online=True)
    lm_online_ms = (time.perf_counter() - t2) * 1000.0

    # LZ77 (zlib level 9) baseline on isolated test_bytes
    lz_online_bpc = (len(zlib.compress(test_bytes, level=9)) * 8.0) / max(1, len(test_bytes))
    lz_frozen_bpc = ((len(zlib.compress(train_bytes + test_bytes, level=9)) - len(zlib.compress(train_bytes, level=9))) * 8.0) / max(1, len(test_bytes))

    mem_now = read_os_memory_bytes()
    lang_rows = [
        {
            "domain": "Real_Python_Stdlib_Isolated",
            "train_sources": ";".join(str(f) for f in train_files),
            "test_sources": ";".join(str(f) for f in test_files),
            "train_bytes": len(train_bytes),
            "test_bytes": len(test_bytes),
            "train_sha16": tr_sha,
            "test_sha16": te_sha,
            "model": "OmegaLPM_Gen21_CoherentMix",
            "frozen_bpc": round(frozen_bpc, 6),
            "online_bpc": round(online_bpc, 6),
            "train_ms": round(lm_train_ms, 2),
            "frozen_eval_ms": round(lm_frozen_ms, 2),
            "online_eval_ms": round(lm_online_ms, 2),
            "frozen_throughput_kbps": round((len(test_bytes) / 1024.0) / max(1e-6, lm_frozen_ms / 1000.0), 2),
            "vm_rss_mb": round(mem_now["vm_rss_bytes"] / (1024 * 1024), 2),
            "ckpt_bytes": ckpt_size,
            "ckpt_roundtrip_abs_diff": ckpt_abs_diff,
            "status": "MEASURED_OK",
        },
        {
            "domain": "Real_Python_Stdlib_Isolated",
            "train_sources": ";".join(str(f) for f in train_files),
            "test_sources": ";".join(str(f) for f in test_files),
            "train_bytes": len(train_bytes),
            "test_bytes": len(test_bytes),
            "train_sha16": tr_sha,
            "test_sha16": te_sha,
            "model": "LZ77_zlib9_Baseline",
            "frozen_bpc": round(lz_frozen_bpc, 6),
            "online_bpc": round(lz_online_bpc, 6),
            "train_ms": 0.0,
            "frozen_eval_ms": 0.0,
            "online_eval_ms": 0.0,
            "frozen_throughput_kbps": 0.0,
            "vm_rss_mb": round(mem_now["vm_rss_bytes"] / (1024 * 1024), 2),
            "ckpt_bytes": 0,
            "ckpt_roundtrip_abs_diff": 0.0,
            "status": "MEASURED_OK",
        },
        {
            "domain": "Open_Chinese_NL",
            "train_sources": "NONE", "test_sources": "NONE",
            "train_bytes": 0, "test_bytes": 0, "train_sha16": "", "test_sha16": "",
            "model": "BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS",
            "frozen_bpc": -1.0, "online_bpc": -1.0, "train_ms": 0.0, "frozen_eval_ms": 0.0,
            "online_eval_ms": 0.0, "frozen_throughput_kbps": 0.0, "vm_rss_mb": 0.0,
            "ckpt_bytes": 0, "ckpt_roundtrip_abs_diff": 0.0,
            "status": "BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS",
        },
        {
            "domain": "Modern_Small_Transformer_Baseline",
            "train_sources": "NONE", "test_sources": "NONE",
            "train_bytes": 0, "test_bytes": 0, "train_sha16": "", "test_sha16": "",
            "model": "BLOCKED_OFFLINE_NO_TORCH_FRAMEWORK",
            "frozen_bpc": -1.0, "online_bpc": -1.0, "train_ms": 0.0, "frozen_eval_ms": 0.0,
            "online_eval_ms": 0.0, "frozen_throughput_kbps": 0.0, "vm_rss_mb": 0.0,
            "ckpt_bytes": 0, "ckpt_roundtrip_abs_diff": 0.0,
            "status": "BLOCKED_OFFLINE_NO_TORCH_FRAMEWORK",
        },
    ]

    with (data_dir / "part4_language_benchmark.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lang_rows[0].keys()))
        w.writeheader()
        w.writerows(lang_rows)

    print(f"  Real Python Stdlib (18KB->5KB): OmegaLPM Frozen={frozen_bpc:.4f} (LZ77={lz_frozen_bpc:.4f}), Online={online_bpc:.4f} (LZ77={lz_online_bpc:.4f}), ckpt_diff={ckpt_abs_diff:.1e}")

    # Build Versioned Workload IR v5 for Ω-H
    ir_v5 = {
        "schema_version": "omega_h_workload_ir_gen21_v5",
        "baseline_commit": "58f0dfe49dea5f431e6eb02a8afc6145f29375be",
        "generated_date": "2026-12-03",
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "physical_energy_measured": False,
        "energy_note": "能耗尚未实测 (CPU-only offline sandbox without RAPL sensors)",
        "architecture_frozen": False,
        "unification_status": "PARTIAL (Episodic Span/k-ary-AST/ATQ share UnifiedHypothesis MDL scoring; Byte-LM FastStrongPPMD+CoherentMix remains separate suffix-trie state space)",
        "reference_oracle": {
            "language_domain": "Real_Python_Stdlib_Isolated",
            "train_bytes": len(train_bytes),
            "test_bytes": len(test_bytes),
            "train_sha16": tr_sha,
            "test_sha16": te_sha,
            "train_ms": round(lm_train_ms, 3),
            "frozen_eval_ms": round(lm_frozen_ms, 3),
            "frozen_bpc_fp64_oracle": round(frozen_bpc, 9),
            "online_bpc_fp64_oracle": round(online_bpc, 9),
            "checkpoint_path": "checkpoints/omega_lpm_gen21_python_code.json",
            "checkpoint_bytes": ckpt_size,
            "checkpoint_roundtrip_abs_diff": ckpt_abs_diff,
        },
        "operators": [
            {
                "name": "PLOTKIN_ANTI_UNIFICATION_SLEEP_COMPRESSOR",
                "precision": "Exact AST structural hash + float64 MDL delta",
                "working_set_bound": "< 512 KB (<= 4 unary/binary hierarchical subroutines)",
                "measured_train_cpu_ms": p1_res["g21_train_stats"]["total_train_cpu_ms"],
                "measured_sleep_cpu_ms": p1_res["g21_train_stats"]["sleep_cpu_ms"],
                "learned_subroutines": p1_res["g21_multiparam_macros"],
            },
            {
                "name": "MEMOIZED_KARY_OE_SYNTH_WITH_MITM_AND_GCD",
                "precision": "Exact int64 signature vectors + hash table lookup + math.gcd",
                "working_set_bound": "< 2 MB per episode (OE bank + residue bank)",
                "regime_a_budget": PREREGISTRATION_SPEC["regime_a_equal_candidates"],
                "regime_b_budget": PREREGISTRATION_SPEC["regime_b_equal_cpu_ms"],
                "correctness_notes": "Algebraic symmetry/identity pruning + Euclidean GCD congruence + group-inverse MITM + uniqueness & MDL gate",
            },
            {
                "name": "ZERO_PRESET_MDL_SEPARATOR_INDUCER",
                "precision": "Exact UTF-8 string tokenization + float64 2-part MDL score",
                "working_set_bound": "< 64 KB",
                "correctness_notes": "Zero hardcoded separator list; handles ~, ###, :::, <SEP>, multi-byte UTF-8, and detects separator ambiguity",
            },
            {
                "name": "UNIFIED_OUTPUT_BYTE_GUARD",
                "precision": "Exact byte counter + UTF-8 validity check",
                "working_set_bound": "< 4 KB",
                "correctness_notes": "Mandatory on all exits; guarantees len(out) <= max_output_bytes (incl. 0, 1, 2)",
            },
            {
                "name": "CYCLE_SAFE_BOUNDED_ATQ",
                "precision": "Exact bytes + visited set + bool",
                "working_set_bound": "< 64 KB (max_window=512, max_edges=256)",
                "correctness_notes": "Detects cycles and contradictions -> clean <ABSTAIN>",
            },
            {
                "name": "FAST_PPMD_AND_SPARSE_COHERENT_LM",
                "precision": "float64 oracle",
                "working_set_bound": "2-8 MB Python (Order 0..5 LRU <= 16,384 ctx/order)",
                "correctness_notes": "Separate state space from episodic synthesizer; bit-exact checkpoint roundtrip",
            },
        ],
    }

    (data_dir / "omega_h_workload_ir_gen21_v5.json").write_text(json.dumps(ir_v5, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"lang_rows": lang_rows, "ir_v5": ir_v5}


def main() -> None:
    data_dir = PKG_DIR / "data"
    ckpt_dir = PKG_DIR / "checkpoints"
    data_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    # Save frozen preregistration spec
    (data_dir / "preregistration_spec_gen21.json").write_text(json.dumps(PREREGISTRATION_SPEC, indent=2), encoding="utf-8")

    p1 = run_part1_gen20_regression(data_dir)
    p23 = run_part2_and_part3_blind_suite(
        data_dir,
        g20_ws_macros=p1["g20_ws_macros_obj"],
        g21_u_macros=p1["g21_u_macros_obj"],
        g21_mp_macros=p1["g21_mp_macros_obj"],
        g20_train_cpu_ms=p1["g20_train_cpu_ms"],
        g21_u_train_cpu_ms=p1["g21_u_train_stats"]["total_train_cpu_ms"],
        g21_mp_train_cpu_ms=p1["g21_train_stats"]["total_train_cpu_ms"],
    )
    p4 = run_part4_language_and_ir(data_dir, ckpt_dir, p1["g21_mp_macros_obj"], p1, p23)

    master = {
        "baseline_commit": "58f0dfe49dea5f431e6eb02a8afc6145f29375be",
        "preregistration": PREREGISTRATION_SPEC,
        "part1_summary": {k: v for k, v in p1.items() if not k.endswith("_obj")},
        "part2_regime_a_count": len(p23["regime_a_rows"]),
        "part3_regime_b_rows": p23["regime_b_rows"],
        "part4_language_rows": p4["lang_rows"],
    }
    (data_dir / "gen21_master_summary.json").write_text(json.dumps(master, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== GEN-21 MASTER BENCHMARK COMPLETE ===")


if __name__ == "__main__":
    main()
