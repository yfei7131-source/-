"""PROJECT Ω / Gen-21-R1: Unified Fair Experiment Harness for A (MITM NoLib), B (FixedLib), C (VOI-Gated Anytime)."""

from __future__ import annotations

import csv
import json
import math
import platform
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
PKG_DIR = SRC_DIR.parent
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(0, str(PKG_DIR / "tests"))

from omega_lpm_r1 import KNode, LearnedSubroutine, OmegaLPMR1
from preregistered_suite_r1 import (
    PREREGISTRATION_R1,
    build_blind_suite_r1,
    build_validation_tasks_r1,
    build_wake_tasks_r1,
)
from resource_guard_r1 import read_os_memory_bytes

SEEDS = PREREGISTRATION_R1["seeds"]
EXTRA_SEEDS = PREREGISTRATION_R1["extra_heldout_seeds"]
MATH_CATS = [
    "B1_Unseen_Arity_1_And_3",
    "B2_Unseen_Subroutine_Composition",
    "B5_Distribution_Shift",
    "B6_NoSharedStructure_NegControl",
    "N1_New_Arity4_And_1",
    "N2_New_Compositions_And_Depth",
    "N3_New_NoSharedStructure_NegControl",
]


def ci95(vals: List[float]) -> Tuple[float, float]:
    arr = np.asarray(vals, dtype=np.float64)
    m = float(arr.mean())
    if len(arr) <= 1:
        return m, 0.0
    se = float(arr.std(ddof=1)) / math.sqrt(len(arr))
    t_mult = 2.776 if len(arr) == 5 else 1.96
    return m, t_mult * se


def make_corrupted_macros(clean_macros: Dict[str, LearnedSubroutine]) -> Dict[str, LearnedSubroutine]:
    """Inject 3 useless/harmful random macros alongside learned subroutines for N4 stress test."""
    out: Dict[str, LearnedSubroutine] = {}
    for nm, m in clean_macros.items():
        out[nm] = LearnedSubroutine(
            name=m.name, arity=m.arity, body=m.body, prior_bits=m.prior_bits,
            compression_gain_bits=m.compression_gain_bits, body_prim_ops=m.body_prim_ops,
            support_count=m.support_count, beta_alpha=1.5, beta_beta=1.5,
        )
    out["BAD_0"] = LearnedSubroutine(
        name="BAD_0", arity=1, body=KNode("xor", (KNode("param", val=0), KNode("const", val=2))),
        prior_bits=1.8, compression_gain_bits=4.0, body_prim_ops=1, beta_alpha=1.5, beta_beta=1.5,
    )
    out["BAD_1"] = LearnedSubroutine(
        name="BAD_1", arity=1, body=KNode("sub", (KNode("param", val=0), KNode("const", val=3))),
        prior_bits=1.8, compression_gain_bits=4.0, body_prim_ops=1, beta_alpha=1.5, beta_beta=1.5,
    )
    out["BAD_2"] = LearnedSubroutine(
        name="BAD_2", arity=2,
        body=KNode("add", (KNode("xor", (KNode("param", val=0), KNode("const", val=1))), KNode("param", val=1))),
        prior_bits=2.2, compression_gain_bits=6.0, body_prim_ops=2, beta_alpha=1.5, beta_beta=1.5,
    )
    return out


def eval_model_on_cats(
    model_factory,
    suites_by_seed: Dict[int, Dict[str, List[Tuple[str, str, str]]]],
    seeds: List[int],
    categories: List[str],
    budget_ms: Optional[float],
    train_amort_cpu_ms: float,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Evaluate a fresh model instance per seed (preventing cross-seed leakage) and collect full metrics."""
    cat_agg: Dict[str, Dict[str, Any]] = {
        c: {"ok": 0, "wr": 0, "ab": 0, "tot": 0, "ev": 0, "prim": 0, "mitm": 0, "mac_inv": 0,
            "e2e_cpu": 0.0, "e2e_wall": 0.0, "dec_cpu": 0.0, "overruns": 0, "seed_accs": []}
        for c in categories
    }
    seed_overall_accs: List[float] = []
    per_seed_rows: List[Dict[str, Any]] = []

    for sd in seeds:
        model = model_factory()
        s_ok_all = s_tot_all = 0
        for cat in categories:
            is_unid = (cat == "B7_Unidentifiable_And_Adversarial")
            items = suites_by_seed[sd][cat]
            c_ok = c_wr = c_ab = c_over = 0
            c_e2e_cpu = 0.0
            for pr, tg, _tag in items:
                r = model.solve_episode(pr, max_output_bytes=64)
                st = model.last_synth_stats
                e2e_cpu = float(r["e2e_cpu_ms"])
                e2e_wall = float(r["e2e_wall_ms"])
                # Strictly check actual measured e2e CPU against nominal budget_ms!
                is_over = (budget_ms is not None and e2e_cpu > budget_ms and r["output"] != "<ABSTAIN>")
                if is_over:
                    c_over += 1
                out = r["output"]
                if is_unid:
                    if out == "<ABSTAIN>":
                        c_ok += 1
                        c_ab += 1
                    else:
                        c_wr += 1
                else:
                    if out == "<ABSTAIN>":
                        c_ab += 1
                    elif out == tg:
                        c_ok += 1
                    else:
                        c_wr += 1
                    s_tot_all += 1
                    if out == tg:
                        s_ok_all += 1
                d = cat_agg[cat]
                d["ev"] += st.evals
                d["prim"] += st.prim_ops
                d["mitm"] += st.mitm_lookups
                d["mac_inv"] += st.macros_invoked
                d["e2e_cpu"] += e2e_cpu
                d["e2e_wall"] += e2e_wall
                d["dec_cpu"] += st.decision_cpu_ms
                c_e2e_cpu += e2e_cpu
            d = cat_agg[cat]
            d["ok"] += c_ok
            d["wr"] += c_wr
            d["ab"] += c_ab
            d["tot"] += len(items)
            d["overruns"] += c_over
            d["seed_accs"].append(c_ok / len(items))
            per_seed_rows.append({
                "seed": sd, "category": cat, "total": len(items),
                "correct": c_ok, "wrong": c_wr, "abstain": c_ab,
                "acc_pct": round(100.0 * c_ok / len(items), 2),
                "e2e_cpu_ms": round(c_e2e_cpu, 3), "overruns": c_over,
            })
        if s_tot_all > 0:
            seed_overall_accs.append(s_ok_all / s_tot_all)

    cat_rows: List[Dict[str, Any]] = []
    tot_ok = tot_wr = tot_ab = tot_n = tot_ev = tot_prim = tot_mitm = tot_mac = tot_over = 0
    tot_cpu = tot_wall = tot_dec = 0.0
    for cat in categories:
        d = cat_agg[cat]
        is_unid = (cat == "B7_Unidentifiable_And_Adversarial")
        mean_a, hw_a = ci95(d["seed_accs"])
        cov = ((d["ok"] + d["wr"]) / d["tot"]) if not is_unid else (d["wr"] / d["tot"])
        cond = (d["ok"] / max(1, d["ok"] + d["wr"])) if not is_unid else (1.0 if d["wr"] == 0 else 0.0)
        cat_rows.append({
            "category": cat, "total": d["tot"], "correct": d["ok"], "wrong": d["wr"], "abstain": d["ab"],
            "acc_pct": round(100.0 * d["ok"] / d["tot"], 2), "ci95_pct": round(100.0 * hw_a, 2),
            "coverage_pct": round(100.0 * cov, 2), "cond_acc_pct": round(100.0 * cond, 2),
            "mean_evals": round(d["ev"] / d["tot"], 1), "prim_ops": d["prim"],
            "mitm_lookups": d["mitm"], "macros_invoked": d["mac_inv"],
            "e2e_cpu_ms": round(d["e2e_cpu"], 2), "dec_cpu_ms": round(d["dec_cpu"], 2),
            "e2e_wall_ms": round(d["e2e_wall"], 2), "overruns": d["overruns"],
        })
        if not is_unid:
            tot_ok += d["ok"]; tot_wr += d["wr"]; tot_ab += d["ab"]; tot_n += d["tot"]
            tot_ev += d["ev"]; tot_prim += d["prim"]; tot_mitm += d["mitm"]; tot_mac += d["mac_inv"]
            tot_cpu += d["e2e_cpu"]; tot_wall += d["e2e_wall"]; tot_dec += d["dec_cpu"]
            tot_over += d["overruns"]

    mean_o, hw_o = ci95(seed_overall_accs) if seed_overall_accs else (0.0, 0.0)
    rss_mb = round(read_os_memory_bytes()["vm_rss_bytes"] / (1024 * 1024), 2)
    overall = {
        "total": tot_n, "correct": tot_ok, "wrong": tot_wr, "abstain": tot_ab,
        "acc_pct": round(100.0 * tot_ok / max(1, tot_n), 2), "ci95_pct": round(100.0 * hw_o, 2),
        "coverage_pct": round(100.0 * (tot_ok + tot_wr) / max(1, tot_n), 2),
        "cond_acc_pct": round(100.0 * tot_ok / max(1, tot_ok + tot_wr), 2),
        "mean_evals": round(tot_ev / max(1, tot_n), 1), "total_prim_ops": tot_prim,
        "mitm_lookups": tot_mitm, "macros_invoked": tot_mac,
        "e2e_infer_cpu_ms": round(tot_cpu, 2), "decision_cpu_ms": round(tot_dec, 2),
        "train_val_cpu_ms": round(train_amort_cpu_ms, 2),
        "total_amortized_cpu_ms": round(tot_cpu + train_amort_cpu_ms, 2),
        "amortized_ms_per_ep": round((tot_cpu + train_amort_cpu_ms) / max(1, tot_n), 3),
        "e2e_wall_ms": round(tot_wall, 2), "overruns": tot_over, "vm_rss_mb": rss_mb,
    }
    return overall, cat_rows, per_seed_rows


def main() -> None:
    data_dir = PKG_DIR / "data"
    ckpt_dir = PKG_DIR / "checkpoints"
    data_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    (data_dir / "preregistration_r1.json").write_text(json.dumps(PREREGISTRATION_R1, indent=2), encoding="utf-8")

    # 1. Wake-Sleep Library Learning (10 Wake tasks) + Validation Calibration (15 disjoint Val tasks)
    wake_tasks = build_wake_tasks_r1(PREREGISTRATION_R1["wake_seed"])
    val_tasks = build_validation_tasks_r1(PREREGISTRATION_R1["val_seed"])

    m_wake = OmegaLPMR1(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
    admitted = m_wake.wake_sleep_train_library(wake_tasks, max_macros=4)
    wake_cpu_ms = m_wake.wake_train_stats["total_train_cpu_ms"]
    clean_macros = m_wake.library.macros

    # Calibrate Model C on disjoint validation split (measuring exact calibration CPU!)
    m_c_cal = OmegaLPMR1(
        max_synth_evals=1800, max_e2e_cpu_ms=12.0, macros=clean_macros,
        use_mitm=True, autonomous_gating=True, online_feedback=True,
    )
    m_c_cal.calibrate_on_validation(val_tasks)
    val_cpu_ms = m_c_cal.val_calib_stats["val_calib_cpu_ms"]
    calibrated_macros = m_c_cal.library.macros

    # Save calibrated Model C library checkpoint
    ckpt_path = ckpt_dir / "omega_lpm_r1_calibrated_library.json"
    m_c_cal.save_library_checkpoint(ckpt_path)

    print("=== WAKE-SLEEP TRAINING & DISJOINT VALIDATION CALIBRATION ===")
    print(f"  Wake Train CPU: {wake_cpu_ms:.2f}ms | Val Calib CPU: {val_cpu_ms:.2f}ms (15 disjoint val tasks)")
    for nm, m in calibrated_macros.items():
        print(f"  {nm}(arity={m.arity}): {m.body.pretty()} | gain={m.compression_gain_bits}b | post_util={m.posterior_utility():.3f} (a={m.beta_alpha:.2f}, b={m.beta_beta:.2f})")

    # Pre-generate all 5 primary seeds + 2 extra held-out seeds
    all_seeds = SEEDS + EXTRA_SEEDS
    suites_by_seed = {sd: build_blind_suite_r1(sd) for sd in all_seeds}
    all_cats = list(suites_by_seed[SEEDS[0]].keys())

    # ------------------------------------------------------------------
    # EXP 1: Equal Candidate Budget (max_evals = 1,800) across ALL 9 Categories (5 seeds)
    # ------------------------------------------------------------------
    print("\n=== EXP 1: Equal Candidate Budget (max_evals=1800, 5 seeds, All 9 Categories) ===")
    exp1_specs = [
        ("A_MITM_NoLib", lambda: OmegaLPMR1(1800, None, macros=None, use_mitm=True, autonomous_gating=False), 0.0),
        ("B_FixedLib_MITM", lambda: OmegaLPMR1(1800, None, macros=clean_macros, use_mitm=True, autonomous_gating=False), wake_cpu_ms),
        ("C_VOI_Anytime_Gated", lambda: OmegaLPMR1(1800, None, macros=calibrated_macros, use_mitm=True, autonomous_gating=True, online_feedback=True), wake_cpu_ms + val_cpu_ms),
    ]
    exp1_cat_all: List[Dict[str, Any]] = []
    exp1_seed_all: List[Dict[str, Any]] = []
    exp1_summary: Dict[str, Any] = {}
    for name, factory, tr_ms in exp1_specs:
        ov, crows, srows = eval_model_on_cats(factory, suites_by_seed, SEEDS, all_cats, None, tr_ms)
        exp1_summary[name] = ov
        for r in crows:
            r["model"] = name
            exp1_cat_all.append(r)
        for r in srows:
            r["model"] = name
            exp1_seed_all.append(r)
        print(
            f"  {name:22s} | Solvable(600): {ov['correct']:3d}/{ov['total']} ({ov['acc_pct']:5.1f}%±{ov['ci95_pct']:4.1f}%) "
            f"wr={ov['wrong']} ab={ov['abstain']:3d} | e2e_cpu={ov['e2e_infer_cpu_ms']:6.1f}ms (+{tr_ms:5.1f}ms tr/val) | dec={ov['decision_cpu_ms']:.1f}ms"
        )

    with (data_dir / "exp1_equal_candidates_by_cat.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["model"] + [k for k in exp1_cat_all[0].keys() if k != "model"])
        w.writeheader()
        w.writerows(exp1_cat_all)
    with (data_dir / "exp1_per_seed_detail.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["model"] + [k for k in exp1_seed_all[0].keys() if k != "model"])
        w.writeheader()
        w.writerows(exp1_seed_all)

    # ------------------------------------------------------------------
    # EXP 2: Strict End-to-End CPU Pareto Frontier ([2, 4, 8, 12, 20] ms, max_evals=500,000)
    # ------------------------------------------------------------------
    print("\n=== EXP 2: Strict End-to-End CPU Pareto Frontier (Math B1,B2,B5,B6,N1,N2,N3 = 480 eps, 5 seeds) ===")
    pareto_rows: List[Dict[str, Any]] = []
    primary_12ms_cats: List[Dict[str, Any]] = []
    for cap_ms in PREREGISTRATION_R1["pareto_e2e_cpu_budgets_ms"]:
        specs_p = [
            ("A_MITM_NoLib", lambda c=cap_ms: OmegaLPMR1(500_000, c, macros=None, use_mitm=True, autonomous_gating=False), 0.0),
            ("B_FixedLib_MITM", lambda c=cap_ms: OmegaLPMR1(500_000, c, macros=clean_macros, use_mitm=True, autonomous_gating=False), wake_cpu_ms),
            ("C_VOI_Anytime_Gated", lambda c=cap_ms: OmegaLPMR1(500_000, c, macros=calibrated_macros, use_mitm=True, autonomous_gating=True, online_feedback=True), wake_cpu_ms + val_cpu_ms),
        ]
        for name, factory, tr_ms in specs_p:
            ov, crows, _ = eval_model_on_cats(factory, suites_by_seed, SEEDS, MATH_CATS, cap_ms, tr_ms)
            row = {"budget_e2e_cpu_ms": cap_ms, "model": name, **ov}
            pareto_rows.append(row)
            if cap_ms == PREREGISTRATION_R1["primary_e2e_cpu_budget_ms"]:
                for cr in crows:
                    primary_12ms_cats.append({"model": name, **cr})
            print(
                f"  cap={cap_ms:4.1f}ms | {name:22s} | {ov['correct']:3d}/{ov['total']} ({ov['acc_pct']:5.1f}%±{ov['ci95_pct']:4.1f}%) "
                f"wr={ov['wrong']} overruns={ov['overruns']} | amort={ov['amortized_ms_per_ep']:.2f}ms/ep (inf={ov['e2e_infer_cpu_ms']:.1f}ms, dec={ov['decision_cpu_ms']:.1f}ms)"
            )

    # Extra held-out seeds [719, 887] at primary 12.0 ms budget
    print("\n=== EXP 2B: Extra Held-Out Seeds [719, 887] at Strict 12.0 ms End-to-End CPU ===")
    extra_rows: List[Dict[str, Any]] = []
    for name, factory, tr_ms in [
        ("A_MITM_NoLib", lambda: OmegaLPMR1(500_000, 12.0, macros=None, use_mitm=True, autonomous_gating=False), 0.0),
        ("B_FixedLib_MITM", lambda: OmegaLPMR1(500_000, 12.0, macros=clean_macros, use_mitm=True, autonomous_gating=False), wake_cpu_ms),
        ("C_VOI_Anytime_Gated", lambda: OmegaLPMR1(500_000, 12.0, macros=calibrated_macros, use_mitm=True, autonomous_gating=True, online_feedback=True), wake_cpu_ms + val_cpu_ms),
    ]:
        ov, _, _ = eval_model_on_cats(factory, suites_by_seed, EXTRA_SEEDS, MATH_CATS, 12.0, tr_ms)
        extra_rows.append({"seeds": "719,887", "budget_e2e_cpu_ms": 12.0, "model": name, **ov})
        print(f"  [719,887] 12.0ms | {name:22s} | {ov['correct']:3d}/{ov['total']} ({ov['acc_pct']:5.1f}%) wr={ov['wrong']} overruns={ov['overruns']} | amort={ov['amortized_ms_per_ep']:.2f}ms/ep")

    with (data_dir / "exp2_pareto_e2e_cpu.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(pareto_rows[0].keys()))
        w.writeheader()
        w.writerows(pareto_rows)
    with (data_dir / "exp2_primary_12ms_by_cat.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(primary_12ms_cats[0].keys()))
        w.writeheader()
        w.writerows(primary_12ms_cats)

    # ------------------------------------------------------------------
    # EXP 3: Adversarial Corrupted Knowledge Stress Test (N4, strict 12.0 ms CPU)
    # ------------------------------------------------------------------
    print("\n=== EXP 3: Adversarial Corrupted Knowledge Stress Test (3 Learned + 3 Wrong Macros, 12.0ms E2E CPU) ===")
    corrupted_raw = make_corrupted_macros(clean_macros)
    # Calibrate Model C on the same disjoint 15 validation tasks using the corrupted library!
    m_c_corr_cal = OmegaLPMR1(
        max_synth_evals=1800, max_e2e_cpu_ms=12.0, macros=corrupted_raw,
        use_mitm=True, autonomous_gating=True, online_feedback=True,
    )
    m_c_corr_cal.calibrate_on_validation(val_tasks)
    corr_val_ms = m_c_corr_cal.val_calib_stats["val_calib_cpu_ms"]
    corrupted_cal_macros = m_c_corr_cal.library.macros
    print("  Post-Val Corrupted Macro Posteriors:", {k: round(v.posterior_utility(), 3) for k, v in corrupted_cal_macros.items()})

    exp3_rows: List[Dict[str, Any]] = []
    for name, factory, tr_ms in [
        ("A_MITM_NoLib", lambda: OmegaLPMR1(500_000, 12.0, macros=None, use_mitm=True, autonomous_gating=False), 0.0),
        ("B_FixedLib_Corrupted", lambda: OmegaLPMR1(500_000, 12.0, macros=corrupted_raw, use_mitm=True, autonomous_gating=False), wake_cpu_ms),
        ("C_VOI_Anytime_Corrupted", lambda: OmegaLPMR1(500_000, 12.0, macros=corrupted_cal_macros, use_mitm=True, autonomous_gating=True, online_feedback=True), wake_cpu_ms + corr_val_ms),
    ]:
        ov, _, _ = eval_model_on_cats(factory, suites_by_seed, SEEDS, MATH_CATS, 12.0, tr_ms)
        exp3_rows.append({"test": "N4_Corrupted_Knowledge_12ms", "model": name, **ov})
        print(f"  {name:24s} | {ov['correct']:3d}/{ov['total']} ({ov['acc_pct']:5.1f}%±{ov['ci95_pct']:4.1f}%) wr={ov['wrong']} overruns={ov['overruns']} | amort={ov['amortized_ms_per_ep']:.2f}ms/ep")

    with (data_dir / "exp3_corrupted_knowledge.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(exp3_rows[0].keys()))
        w.writeheader()
        w.writerows(exp3_rows)

    master = {
        "preregistration": PREREGISTRATION_R1,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "gen20_raw_comparison_status": "BLOCKED_NO_VERIFIED_ORIGINAL_GEN20_BYTES_IN_OFFLINE_VM",
        "wake_train_stats": m_wake.wake_train_stats,
        "val_calib_stats": m_c_cal.val_calib_stats,
        "calibrated_macro_posteriors": {
            k: {"arity": v.arity, "body": v.body.pretty(), "post_util": round(v.posterior_utility(), 4), "alpha": v.beta_alpha, "beta": v.beta_beta}
            for k, v in calibrated_macros.items()
        },
        "exp1_equal_candidates_summary": exp1_summary,
        "exp2_pareto_rows": pareto_rows,
        "exp2b_extra_seeds_12ms": extra_rows,
        "exp3_corrupted_knowledge": exp3_rows,
    }
    (data_dir / "gen21_r1_master_summary.json").write_text(json.dumps(master, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== GEN-21-R1 ALL EXPERIMENTS COMPLETE ===")


if __name__ == "__main__":
    main()
