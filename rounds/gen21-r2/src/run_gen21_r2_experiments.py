"""PROJECT Ω / Gen-21-R2: Unified External-Meter Experiment Runner (G1 Provenance, WP01 Budget Audit, WP02 N3 Isolation, WP03 A/B/C/D).

Strictly enforces all WP01–WP03 methodological rules:
- Every episode across A, B, C, and D is measured externally via `ExternalEpisodeMeter` (`time.process_time_ns()` &
  `time.perf_counter_ns()` outside `solve_episode()`).
- ALL budget overruns are counted regardless of whether output is correct, wrong, or `<ABSTAIN>`.
- Separately reports strict nominal overruns (`> budget_ms`), tolerance-exceeding overruns (`> budget_ms + tol`),
  maximum overrun (`max_overrun_cpu_ms`, `max_overrun_wall_ms`), CPU time, wall-clock time, OS memory (`VmRSS`, `VmHWM`),
  and amortized Wake-Sleep + Validation knowledge-learning cost.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

SRC_DIR = Path(__file__).resolve().parent
PKG_DIR = SRC_DIR.parent
sys.path.insert(0, str(SRC_DIR))
sys.path.insert(0, str(PKG_DIR / "tests"))

from omega_lpm_r1 import OmegaLPMR1
from omega_lpm_r2 import KNode, LearnedSubroutine, OmegaLPMR2
from preregistered_suite_r1 import (
    build_blind_suite_r1,
    build_validation_tasks_r1,
    build_wake_tasks_r1,
)
from preregistered_suite_r2 import (
    PREREGISTRATION_R2,
    build_new_blind_suite_r2,
    build_wp01_input_stress_cases,
)
from resource_guard_r2 import (
    EpisodeBudgetSpec,
    ExternalEpisodeMeter,
    IsolatedSubprocessExecutor,
    read_os_memory_bytes,
)

R1_MATH_CATS = [
    "B1_Unseen_Arity_1_And_3",
    "B2_Unseen_Subroutine_Composition",
    "B5_Distribution_Shift",
    "B6_NoSharedStructure_NegControl",
    "N1_New_Arity4_And_1",
    "N2_New_Compositions_And_Depth",
    "N3_New_NoSharedStructure_NegControl",
]

R2_SOLVABLE_CATS = [
    "H1_New_NoSharedStructure_Depth2_3",
    "H2_New_UnseenArity5_And_3_4_Comp",
    "H3_Applicable_Knowledge_Counterexamples",
    "H4_Inapplicable_Deceptive_Counterexamples",
    "H5_Deep_Composition_Guard_And_Boundary",
]


def ci95(vals: List[float]) -> Tuple[float, float]:
    arr = np.asarray(vals, dtype=np.float64)
    m = float(arr.mean())
    if len(arr) <= 1:
        return m, 0.0
    se = float(arr.std(ddof=1)) / math.sqrt(len(arr))
    t_mult = 4.303 if len(arr) == 3 else (2.776 if len(arr) == 5 else 1.96)
    return m, t_mult * se


def make_corrupted_8macros(clean_macros: Dict[str, LearnedSubroutine]) -> Dict[str, LearnedSubroutine]:
    """3 Wake-Sleep learned subroutines + 5 adversarial/deceptive wrong subroutines (8 total)."""
    out: Dict[str, LearnedSubroutine] = {}
    for nm, m in clean_macros.items():
        out[nm] = LearnedSubroutine(
            name=m.name, arity=m.arity, body=m.body, prior_bits=m.prior_bits,
            compression_gain_bits=m.compression_gain_bits, body_prim_ops=m.body_prim_ops,
            support_count=m.support_count, beta_alpha=1.5, beta_beta=1.5,
        )
    out["BAD_0"] = LearnedSubroutine(
        name="BAD_0", arity=1, body=KNode("xor", (KNode("param", val=0), KNode("const", val=2))),
        prior_bits=1.8, compression_gain_bits=4.0, body_prim_ops=1,
    )
    out["BAD_1"] = LearnedSubroutine(
        name="BAD_1", arity=1, body=KNode("sub", (KNode("param", val=0), KNode("const", val=3))),
        prior_bits=1.8, compression_gain_bits=4.0, body_prim_ops=1,
    )
    out["BAD_2"] = LearnedSubroutine(
        name="BAD_2", arity=2,
        body=KNode("add", (KNode("xor", (KNode("param", val=0), KNode("const", val=1))), KNode("param", val=1))),
        prior_bits=2.2, compression_gain_bits=6.0, body_prim_ops=2,
    )
    out["BAD_3"] = LearnedSubroutine(
        name="BAD_3", arity=2,
        body=KNode("max", (KNode("sub", (KNode("param", val=0), KNode("const", val=2))), KNode("param", val=1))),
        prior_bits=2.2, compression_gain_bits=5.5, body_prim_ops=2,
    )
    out["BAD_4"] = LearnedSubroutine(
        name="BAD_4", arity=1,
        body=KNode("xor", (KNode("add", (KNode("param", val=0), KNode("const", val=1))), KNode("const", val=3))),
        prior_bits=1.8, compression_gain_bits=5.0, body_prim_ops=2,
    )
    return out


def verify_g1_locked_original_sources() -> Dict[str, Any]:
    """Verify SHA256 of the 5 locked reference files and run locked `OmegaLPMGen20` directly without rewriting."""
    expected = PREREGISTRATION_R2["locked_original_sources_sha256"]
    candidate_roots = [
        Path(os.environ["OMEGA_COMMON_INPUTS_DIR"]) if "OMEGA_COMMON_INPUTS_DIR" in os.environ else None,
        PKG_DIR.parent / "inputs" / "common",
        PKG_DIR.parent.parent,
        PKG_DIR.parent,
    ]
    found_root: Optional[Path] = None
    for cand in candidate_roots:
        if cand is not None and (cand / "rounds" / "gen20" / "src" / "omega_lpm_gen20.py").is_file():
            found_root = cand
            break

    if found_root is None:
        return {
            "status": "SKIPPED_STANDALONE_UNPACK_NO_COMMON_ROOT",
            "note": "Set OMEGA_COMMON_INPUTS_DIR to unpacked OMEGA_GEMINI_COMMON_INPUTS directory to re-run raw Gen-20 check.",
        }

    file_checks: Dict[str, Any] = {}
    all_match = True
    for rel_path, exp_hash in expected.items():
        fp = found_root / rel_path
        if not fp.is_file():
            file_checks[rel_path] = {"present": False, "sha256_ok": False}
            all_match = False
            continue
        actual_hash = hashlib.sha256(fp.read_bytes()).hexdigest()
        ok = (actual_hash == exp_hash)
        all_match = all_match and ok
        file_checks[rel_path] = {"present": True, "sha256": actual_hash, "sha256_ok": ok}

    gen20_run: Dict[str, Any] = {}
    if all_match:
        gen20_src = str(found_root / "rounds" / "gen20" / "src")
        sys.path.insert(0, gen20_src)
        try:
            import omega_lpm_gen20 as g20
            import preregistered_blind_suite_gen20 as g20_suite

            t0 = time.process_time()
            wake20 = g20_suite.build_wake_training_tasks(seed=2026)
            m20_nolib = g20.OmegaLPMGen20(max_synth_evals=1800)
            m20_lib = g20.OmegaLPMGen20(max_synth_evals=1800)
            admitted20 = m20_lib.wake_sleep_train_library(wake20, max_macros=4)
            ok_nolib = ok_lib = tot_125 = 0
            for sd20 in [42, 101, 202, 303, 404]:
                deep_cat = g20_suite.build_blind_suite_gen20(seed=sd20)["Blind_1_Deep_Compositions"]
                tot_125 += len(deep_cat)
                ok_nolib += sum(1 for pr, tg in deep_cat if m20_nolib.solve_episode(pr, 64)["output"] == tg)
                ok_lib += sum(1 for pr, tg in deep_cat if m20_lib.solve_episode(pr, 64)["output"] == tg)
            gen20_run = {
                "wake_admitted_macros": [f"{mc.name}: {mc.body.pretty()}" for mc in admitted20],
                "deep_5seeds_total": tot_125,
                "gen20_nolib_correct": ok_nolib,
                "gen20_learned_lib_correct": ok_lib,
                "verify_cpu_ms": round((time.process_time() - t0) * 1000.0, 2),
            }
        finally:
            if gen20_src in sys.path:
                sys.path.remove(gen20_src)

    return {
        "status": "PASS_ALL_5_LOCKED_SOURCES_SHA256_VERIFIED" if all_match else "FAIL_HASH_MISMATCH",
        "common_root": str(found_root.name),
        "files_verified": file_checks,
        "locked_gen20_direct_check": gen20_run,
    }


def eval_unified_external(
    model_factory: Callable[[], Any],
    suites_by_seed: Dict[int, Dict[str, List[Tuple[str, str, str]]]],
    seeds: List[int],
    categories: List[str],
    budget: EpisodeBudgetSpec,
    learn_calib_cpu_ms: float,
    unid_cats: Tuple[str, ...] = ("B7_Unidentifiable_And_Adversarial", "H6_Unidentifiable_Abstention"),
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Evaluate any model under `ExternalEpisodeMeter` — counting ALL overruns including `<ABSTAIN>`."""
    cat_agg: Dict[str, Dict[str, Any]] = {
        c: {
            "ok": 0, "wr": 0, "ab": 0, "tot": 0,
            "ext_cpu": 0.0, "ext_wall": 0.0,
            "strict_cpu_over": 0, "tol_cpu_over": 0, "max_cpu_over_ms": 0.0,
            "strict_wall_over": 0, "tol_wall_over": 0, "max_wall_over_ms": 0.0,
            "out_byte_over": 0, "seed_accs": [],
        }
        for c in categories
    }
    seed_solvable_accs: List[float] = []

    for sd in seeds:
        model = model_factory()
        s_ok = s_tot = 0
        for cat in categories:
            is_unid = cat in unid_cats
            items = suites_by_seed[sd][cat]
            c_ok = c_wr = c_ab = 0
            d = cat_agg[cat]
            for pr, tg, _tag in items:
                rec = ExternalEpisodeMeter.run_measured(
                    lambda p=pr: model.solve_episode(p, max_output_bytes=budget.max_output_bytes),
                    budget,
                )
                d["ext_cpu"] += rec.ext_cpu_ms
                d["ext_wall"] += rec.ext_wall_ms
                if rec.strict_cpu_overrun:
                    d["strict_cpu_over"] += 1
                if rec.tol_cpu_overrun:
                    d["tol_cpu_over"] += 1
                if rec.cpu_overrun_ms > d["max_cpu_over_ms"]:
                    d["max_cpu_over_ms"] = rec.cpu_overrun_ms
                if rec.strict_wall_overrun:
                    d["strict_wall_over"] += 1
                if rec.tol_wall_overrun:
                    d["tol_wall_over"] += 1
                if rec.wall_overrun_ms > d["max_wall_over_ms"]:
                    d["max_wall_over_ms"] = rec.wall_overrun_ms
                if rec.output_byte_overrun:
                    d["out_byte_over"] += 1

                if is_unid:
                    if rec.output == "<ABSTAIN>":
                        c_ok += 1
                        c_ab += 1
                    else:
                        c_wr += 1
                else:
                    if rec.output == "<ABSTAIN>":
                        c_ab += 1
                    elif rec.output == tg:
                        c_ok += 1
                    else:
                        c_wr += 1
                    s_tot += 1
                    if rec.output == tg:
                        s_ok += 1

            d["ok"] += c_ok
            d["wr"] += c_wr
            d["ab"] += c_ab
            d["tot"] += len(items)
            d["seed_accs"].append(c_ok / len(items))
        if s_tot > 0:
            seed_solvable_accs.append(s_ok / s_tot)

    cat_rows: List[Dict[str, Any]] = []
    tot_ok = tot_wr = tot_ab = tot_n = 0
    tot_cpu = tot_wall = 0.0
    tot_sc_over = tot_tc_over = tot_sw_over = tot_tw_over = tot_ob_over = 0
    max_c_over = max_w_over = 0.0

    for cat in categories:
        d = cat_agg[cat]
        is_unid = cat in unid_cats
        _ma, hw_a = ci95(d["seed_accs"])
        cov = ((d["ok"] + d["wr"]) / d["tot"]) if not is_unid else (d["wr"] / d["tot"])
        cat_rows.append({
            "category": cat,
            "total": d["tot"],
            "correct": d["ok"],
            "wrong": d["wr"],
            "abstain": d["ab"],
            "acc_pct": round(100.0 * d["ok"] / d["tot"], 2),
            "ci95_pct": round(100.0 * hw_a, 2),
            "coverage_pct": round(100.0 * cov, 2),
            "mean_ext_cpu_ms": round(d["ext_cpu"] / d["tot"], 3),
            "mean_ext_wall_ms": round(d["ext_wall"] / d["tot"], 3),
            "strict_cpu_overruns": d["strict_cpu_over"],
            "tol_cpu_overruns": d["tol_cpu_over"],
            "max_cpu_overrun_ms": round(d["max_cpu_over_ms"], 4),
            "strict_wall_overruns": d["strict_wall_over"],
            "max_wall_overrun_ms": round(d["max_wall_over_ms"], 4),
            "output_byte_overruns": d["out_byte_over"],
        })
        if not is_unid:
            tot_ok += d["ok"]
            tot_wr += d["wr"]
            tot_ab += d["ab"]
            tot_n += d["tot"]
            tot_cpu += d["ext_cpu"]
            tot_wall += d["ext_wall"]
            tot_sc_over += d["strict_cpu_over"]
            tot_tc_over += d["tol_cpu_over"]
            tot_sw_over += d["strict_wall_over"]
            tot_tw_over += d["tol_wall_over"]
            tot_ob_over += d["out_byte_over"]
            max_c_over = max(max_c_over, d["max_cpu_over_ms"])
            max_w_over = max(max_w_over, d["max_wall_over_ms"])

    _mo, hw_o = ci95(seed_solvable_accs) if seed_solvable_accs else (0.0, 0.0)
    mem = read_os_memory_bytes()
    overall = {
        "total": tot_n,
        "correct": tot_ok,
        "wrong": tot_wr,
        "abstain": tot_ab,
        "acc_pct": round(100.0 * tot_ok / max(1, tot_n), 2),
        "ci95_pct": round(100.0 * hw_o, 2),
        "coverage_pct": round(100.0 * (tot_ok + tot_wr) / max(1, tot_n), 2),
        "mean_ext_cpu_ms": round(tot_cpu / max(1, tot_n), 3),
        "mean_ext_wall_ms": round(tot_wall / max(1, tot_n), 3),
        "total_ext_cpu_ms": round(tot_cpu, 2),
        "total_ext_wall_ms": round(tot_wall, 2),
        "learn_calib_cpu_ms": round(learn_calib_cpu_ms, 2),
        "amortized_cpu_ms_per_ep": round((tot_cpu + learn_calib_cpu_ms) / max(1, tot_n), 3),
        "strict_cpu_overruns": tot_sc_over,
        "tol_cpu_overruns": tot_tc_over,
        "max_cpu_overrun_ms": round(max_c_over, 4),
        "strict_wall_overruns": tot_sw_over,
        "tol_wall_overruns": tot_tw_over,
        "max_wall_overrun_ms": round(max_w_over, 4),
        "output_byte_overruns": tot_ob_over,
        "vm_rss_mb": round(mem["vm_rss_bytes"] / (1024 * 1024), 2),
        "vm_hwm_mb": round(mem["vm_hwm_bytes"] / (1024 * 1024), 2),
    }
    return overall, cat_rows


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    t_all0 = time.perf_counter()
    data_dir = PKG_DIR / "data"
    ckpt_dir = PKG_DIR / "checkpoints"
    data_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    (data_dir / "preregistration_r2.json").write_text(
        json.dumps(PREREGISTRATION_R2, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # ==================================================================
    # G1: Locked Original Reference Sources Verification
    # ==================================================================
    print("=== G1: LOCKED ORIGINAL SOURCES SHA256 & DIRECT GEN-20 VERIFICATION ===")
    g1_info = verify_g1_locked_original_sources()
    (data_dir / "g1_locked_sources_verification.json").write_text(
        json.dumps(g1_info, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"  G1 Status: {g1_info['status']}")
    if g1_info.get("locked_gen20_direct_check"):
        g20c = g1_info["locked_gen20_direct_check"]
        print(f"  Locked Gen-20 Direct Check ({g20c['deep_5seeds_total']} deep eps): NoLib={g20c['gen20_nolib_correct']}/{g20c['deep_5seeds_total']}, Lib={g20c['gen20_learned_lib_correct']}/{g20c['deep_5seeds_total']} ({g20c['verify_cpu_ms']}ms)")

    # ==================================================================
    # Wake-Sleep Training + Validation Calibration (Disjoint Splits)
    # ==================================================================
    wake_tasks = build_wake_tasks_r1(PREREGISTRATION_R2["splits_and_seeds"]["wake_seed"])
    val_tasks = build_validation_tasks_r1(PREREGISTRATION_R2["splits_and_seeds"]["val_seed"])

    # R1 reference training & calibration (unmodified OmegaLPMR1 for WP01 audit reproduction)
    r1_wake = OmegaLPMR1(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
    r1_wake.wake_sleep_train_library(wake_tasks, max_macros=4)
    r1_clean = r1_wake.library.macros
    r1_cal = OmegaLPMR1(1800, 12.0, macros=r1_clean, use_mitm=True, autonomous_gating=True, online_feedback=True)
    r1_cal.calibrate_on_validation(val_tasks)
    r1_c_macros = r1_cal.library.macros

    # R2 unified training & calibration
    m_wake = OmegaLPMR2(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
    m_wake.wake_sleep_train_library(wake_tasks, max_macros=4)
    wake_cpu_ms = m_wake.wake_train_stats["total_train_cpu_ms"]
    clean_macros = m_wake.library.macros

    m_c_cal = OmegaLPMR2(1800, 12.0, 28.0, macros=clean_macros, mode="C_Gen21_R1_VOI")
    m_c_cal.calibrate_r1_style(val_tasks)
    val_c_cpu_ms = m_c_cal.val_calib_stats["val_calib_cpu_ms"]
    c_macros = m_c_cal.library.macros

    m_d_cal = OmegaLPMR2(1800, 12.0, 28.0, macros=clean_macros, mode="D_BayesMDL_Stratified_VOI")
    m_d_cal.calibrate_on_validation_counterfactual(val_tasks)
    val_d_cpu_ms = m_d_cal.val_calib_stats["val_calib_cpu_ms"]
    d_macros = m_d_cal.library.macros

    ckpt_path = ckpt_dir / "omega_lpm_r2_calibrated_library.json"
    m_d_cal.save_library_checkpoint(ckpt_path)

    print("\n=== WAKE-SLEEP TRAINING & EXCHANGEABLE COUNTERFACTUAL CALIBRATION ===")
    print(f"  Wake CPU: {wake_cpu_ms:.2f}ms | C Val CPU: {val_c_cpu_ms:.2f}ms | D Val CPU: {val_d_cpu_ms:.2f}ms")
    print("  D Calibrated Posteriors:", m_d_cal.val_calib_stats["macro_posteriors"])

    audit_seeds = PREREGISTRATION_R2["splits_and_seeds"]["r1_audit_seeds"]
    seeds_5 = PREREGISTRATION_R2["splits_and_seeds"]["r1_primary_5seeds"]
    r2_blind_seeds = PREREGISTRATION_R2["splits_and_seeds"]["r2_new_blind_holdout_seeds"]

    r1_suites = {sd: build_blind_suite_r1(sd) for sd in sorted(set(audit_seeds + seeds_5))}
    r2_suites = {sd: build_new_blind_suite_r2(sd) for sd in r2_blind_seeds}
    b12 = EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)

    # ==================================================================
    # WP01: Audit Reproduction on Unmodified R1 vs Repaired R2 + Stress Tests
    # ==================================================================
    print("\n=== WP01: UNMODIFIED GEN-21-R1 AUDIT OVERRUN REPRODUCTION (seeds=[42,101,719], 12.0ms) ===")
    wp01_audit_rows: List[Dict[str, Any]] = []
    for r1_name, r1_fac in [
        ("R1_Raw_A_MITM_NoLib", lambda: OmegaLPMR1(500_000, 12.0, macros=None, use_mitm=True, autonomous_gating=False)),
        ("R1_Raw_B_FixedLib", lambda: OmegaLPMR1(500_000, 12.0, macros=r1_clean, use_mitm=True, autonomous_gating=False)),
        ("R1_Raw_C_VOI_Anytime", lambda: OmegaLPMR1(500_000, 12.0, macros=r1_c_macros, use_mitm=True, autonomous_gating=True, online_feedback=True)),
    ]:
        ov, _ = eval_unified_external(r1_fac, r1_suites, audit_seeds, R1_MATH_CATS, b12, 0.0)
        wp01_audit_rows.append({"implementation": r1_name, **ov})
        print(
            f"  {r1_name:24s} | {ov['correct']}/288 ({ov['acc_pct']:.2f}%) | mean_cpu={ov['mean_ext_cpu_ms']:.2f}ms | "
            f"strict_overruns={ov['strict_cpu_overruns']} max_overrun={ov['max_cpu_overrun_ms']:.3f}ms"
        )
    write_csv(data_dir / "wp01_r1_audit_reproduction.csv", wp01_audit_rows)

    print("\n=== WP01: 4ms INPUT STRESS COUNTEREXAMPLES & ISOLATED SUBPROCESS HARD-KILL ===")
    stress_rows: List[Dict[str, Any]] = []
    m_r1_4 = OmegaLPMR1(500_000, 4.0, macros=r1_c_macros, use_mitm=True, autonomous_gating=True)
    m_r2_4 = OmegaLPMR2(500_000, 4.0, 8.0, macros=d_macros, mode="D_BayesMDL_Stratified_VOI")
    iso_exec = IsolatedSubprocessExecutor(
        lambda: OmegaLPMR2(500_000, 4.0, 8.0, macros=d_macros, mode="D_BayesMDL_Stratified_VOI"),
        rlimit_as_mb=384,
        kill_headroom_ms=2.0,
    )
    try:
        for cname, cprompt, c_cpu, c_wall, _cexp in build_wp01_input_stress_cases():
            spec4 = EpisodeBudgetSpec(max_cpu_ms=c_cpu, max_wall_ms=c_wall, max_output_bytes=64)
            # R1 raw (skip 100k on R1? No, test 5k and 18k on R1 too — skip only 100k on R1 to save 8s, or run it? 100k single-symbol 'Z'*100k+'=' has 2 tokens so R1 is fast too!)
            rec_r1 = ExternalEpisodeMeter.run_measured(lambda p=cprompt: m_r1_4.solve_episode(p, 64), spec4)
            rec_r2 = ExternalEpisodeMeter.run_measured(lambda p=cprompt: m_r2_4.solve_episode(p, 64, max_cpu_ms_override=c_cpu, max_wall_ms_override=c_wall), spec4)
            rec_iso = ExternalEpisodeMeter.run_measured(lambda p=cprompt, s=spec4: iso_exec.execute_episode(p, s), spec4)
            for tag_s, rc in [("Gen21_R1_Raw", rec_r1), ("Gen21_R2_Cooperative", rec_r2), ("Gen21_R2_IsolatedWorker", rec_iso)]:
                stress_rows.append({
                    "stress_case": cname,
                    "runner": tag_s,
                    "cpu_budget_ms": c_cpu,
                    "wall_budget_ms": c_wall,
                    "ext_cpu_ms": rc.ext_cpu_ms,
                    "ext_wall_ms": rc.ext_wall_ms,
                    "strict_cpu_overrun": rc.strict_cpu_overrun,
                    "cpu_overrun_ms": rc.cpu_overrun_ms,
                    "strict_wall_overrun": rc.strict_wall_overrun,
                    "wall_overrun_ms": rc.wall_overrun_ms,
                    "output_preview": rc.output.strip()[:24],
                    "channel": rc.channel[:36],
                })
            print(
                f"  {cname:34s} | R1={rec_r1.ext_cpu_ms:7.2f}ms (over={rec_r1.strict_cpu_overrun}) | "
                f"R2_Coop={rec_r2.ext_cpu_ms:5.2f}ms (over={rec_r2.strict_cpu_overrun}) | "
                f"R2_Subproc={rec_iso.ext_wall_ms:5.2f}msw"
            )

        # Non-cooperative adversarial probes (INFINITE_CPU, SLEEP_STALL, MEM_BLOWUP)
        for nc_mode, w_bud in [("INFINITE_CPU", 6.0), ("SLEEP_STALL", 6.0), ("MEM_BLOWUP", 20.0)]:
            nc_r = iso_exec.execute_noncooperative_probe(nc_mode, wall_budget_ms=w_bud)
            stress_rows.append({
                "stress_case": f"noncoop_{nc_mode.lower()}",
                "runner": "Gen21_R2_IsolatedWorker",
                "cpu_budget_ms": w_bud,
                "wall_budget_ms": w_bud,
                "ext_cpu_ms": nc_r.get("worker_cpu_ms", 0.0),
                "ext_wall_ms": nc_r["termination_wall_ms"],
                "strict_cpu_overrun": False,
                "cpu_overrun_ms": 0.0,
                "strict_wall_overrun": nc_r["termination_wall_ms"] > w_bud,
                "wall_overrun_ms": round(max(0.0, nc_r["termination_wall_ms"] - w_bud), 4),
                "output_preview": nc_r["output"],
                "channel": nc_r["channel"],
            })
            print(f"  noncoop_{nc_mode.lower():26s} | HardKill={nc_r['hard_killed']} term_wall={nc_r['termination_wall_ms']:.2f}ms (cap={w_bud}ms) ch={nc_r['channel']}")
    finally:
        iso_exec.close()
    write_csv(data_dir / "wp01_budget_stress_and_subprocess.csv", stress_rows)

    # ==================================================================
    # WP02: Controlled 6-Factor N3 Root-Cause Isolation Experiment
    # ==================================================================
    print("\n=== WP02: CONTROLLED 6-FACTOR N3 ROOT-CAUSE ISOLATION (seeds=[42,101,719]) ===")
    wp02_rows: List[Dict[str, Any]] = []
    wp02_specs = [
        ("0_Ref_A_MITM_NoLib", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib"), b12, "Reference without library"),
        ("1_Base_C_Gen21_R1_12ms", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=c_macros, mode="C_Gen21_R1_VOI", online_feedback=True), b12, "R1 baseline (N3 collapse)"),
        ("2_Factor_NoHistoricalTransfer", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=clean_macros, mode="C_Gen21_R1_VOI", online_feedback=False), b12, "Uncalibrated Beta(1.5,1.5) + no online updates"),
        ("3_Factor_RoutingCostCompensated_13ms", lambda: OmegaLPMR2(500_000, 13.0, 30.0, macros=c_macros, mode="C_Gen21_R1_VOI", online_feedback=True), EpisodeBudgetSpec(13.0, 30.0, 64), "+1.0ms (>25x VOC decision cost)"),
        ("4_Factor_UnboundedBudget_150ms", lambda: OmegaLPMR2(500_000, 150.0, 300.0, macros=c_macros, mode="C_Gen21_R1_VOI", online_feedback=True), EpisodeBudgetSpec(150.0, 300.0, 64), "12.5x CPU cap: tests budget vs permanent frontier eviction"),
        ("5_Model_D_Stratified_VOI_12ms", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=d_macros, mode="D_BayesMDL_Stratified_VOI", online_feedback=True), b12, "Fixes frontier eviction + sub-MDL stop + binary VOC gate"),
    ]
    for f_name, f_fac, f_bud, f_desc in wp02_specs:
        ov_all, crows = eval_unified_external(f_fac, r1_suites, audit_seeds, R1_MATH_CATS, f_bud, 0.0)
        n3_row = next(r for r in crows if r["category"] == "N3_New_NoSharedStructure_NegControl")
        wp02_rows.append({
            "condition": f_name,
            "hypothesis_tested": f_desc,
            "n3_correct": n3_row["correct"],
            "n3_total": n3_row["total"],
            "n3_acc_pct": n3_row["acc_pct"],
            "n3_mean_cpu_ms": n3_row["mean_ext_cpu_ms"],
            "overall_288_correct": ov_all["correct"],
            "overall_288_acc_pct": ov_all["acc_pct"],
            "overall_mean_cpu_ms": ov_all["mean_ext_cpu_ms"],
            "strict_cpu_overruns": ov_all["strict_cpu_overruns"],
        })
        print(
            f"  {f_name:36s} | N3={n3_row['correct']:2d}/36 ({n3_row['acc_pct']:5.1f}%, {n3_row['mean_ext_cpu_ms']:5.2f}ms) | "
            f"All={ov_all['correct']}/288 ({ov_all['acc_pct']:5.1f}%) over={ov_all['strict_cpu_overruns']}"
        )
    write_csv(data_dir / "wp02_n3_root_cause_isolation.csv", wp02_rows)

    # ==================================================================
    # WP03 EXP 1: Primary 12.0ms Equal-Budget Comparison on Audit 3-Seed & Full 5-Seed
    # ==================================================================
    print("\n=== WP03 EXP 1: UNIFIED 12.0ms EQUAL-BUDGET COMPARISON (A vs B vs C vs D) ===")
    r1_all_cats = R1_MATH_CATS + ["B7_Unidentifiable_And_Adversarial", "N5_WP04_Adversarial_Separators"]
    abcd_12ms_specs = [
        ("A_MITM_NoLib", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib"), 0.0),
        ("B_FixedLib_MITM", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=clean_macros, mode="B_FixedLib_MITM"), wake_cpu_ms),
        ("C_Gen21_R1_VOI", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=c_macros, mode="C_Gen21_R1_VOI", online_feedback=True), wake_cpu_ms + val_c_cpu_ms),
        ("D_Gen21_R2_StratifiedVOI", lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=d_macros, mode="D_BayesMDL_Stratified_VOI", online_feedback=True), wake_cpu_ms + val_d_cpu_ms),
    ]

    exp1_3seed_cats: List[Dict[str, Any]] = []
    exp1_3seed_summary: Dict[str, Any] = {}
    exp1_5seed_rows: List[Dict[str, Any]] = []
    for mname, fac, learn_ms in abcd_12ms_specs:
        ov3, crows3 = eval_unified_external(fac, r1_suites, audit_seeds, R1_MATH_CATS + ["B7_Unidentifiable_And_Adversarial"], b12, learn_ms)
        exp1_3seed_summary[mname] = ov3
        for cr in crows3:
            exp1_3seed_cats.append({"model": mname, **cr})
        n3_c = next(r for r in crows3 if r["category"] == "N3_New_NoSharedStructure_NegControl")["correct"]

        ov5, crows5 = eval_unified_external(fac, r1_suites, seeds_5, r1_all_cats, b12, learn_ms)
        n3_5 = next(r for r in crows5 if r["category"] == "N3_New_NoSharedStructure_NegControl")["correct"]
        b7_5 = next(r for r in crows5 if r["category"] == "B7_Unidentifiable_And_Adversarial")
        exp1_5seed_rows.append({"model": mname, "n3_5seed_correct_of_60": n3_5, "b7_abstain_pct": b7_5["acc_pct"], **ov5})
        print(
            f"  {mname:26s} | 3-Seed Math: {ov3['correct']}/288 ({ov3['acc_pct']:5.2f}%) N3={n3_c}/36 cpu={ov3['mean_ext_cpu_ms']:.2f}ms over={ov3['strict_cpu_overruns']} | "
            f"5-Seed(600): {ov5['correct']}/600 ({ov5['acc_pct']:5.2f}%±{ov5['ci95_pct']:.2f}%) N3={n3_5}/60 B7={b7_5['acc_pct']:.0f}% over={ov5['strict_cpu_overruns']}"
        )
    write_csv(data_dir / "wp03_r1_audit_12ms_by_cat.csv", exp1_3seed_cats)
    write_csv(data_dir / "wp03_r1_5seed_12ms_summary.csv", exp1_5seed_rows)

    # ==================================================================
    # WP03 EXP 2: Strict End-to-End Accuracy–Cost Pareto Frontier ([2, 4, 8, 12, 20] ms)
    # ==================================================================
    print("\n=== WP03 EXP 2: ACCURACY-COST PARETO FRONTIER ([2, 4, 8, 12, 20] ms CPU, seeds=[42,101,719]) ===")
    pareto_rows: List[Dict[str, Any]] = []
    for cap_ms in PREREGISTRATION_R2["resource_budgets"]["pareto_cpu_budgets_ms"]:
        w_cap = 2.0 * cap_ms + 4.0
        b_spec = EpisodeBudgetSpec(max_cpu_ms=cap_ms, max_wall_ms=w_cap, max_output_bytes=64)
        for mname, mode_id, macs, learn_ms in [
            ("A_MITM_NoLib", "A_MITM_NoLib", None, 0.0),
            ("B_FixedLib_MITM", "B_FixedLib_MITM", clean_macros, wake_cpu_ms),
            ("C_Gen21_R1_VOI", "C_Gen21_R1_VOI", c_macros, wake_cpu_ms + val_c_cpu_ms),
            ("D_Gen21_R2_StratifiedVOI", "D_BayesMDL_Stratified_VOI", d_macros, wake_cpu_ms + val_d_cpu_ms),
        ]:
            ov_p, _ = eval_unified_external(
                lambda c=cap_ms, w=w_cap, md=mode_id, mc=macs: OmegaLPMR2(500_000, c, w, macros=mc, mode=md, online_feedback=True),
                r1_suites, audit_seeds, R1_MATH_CATS, b_spec, learn_ms,
            )
            pareto_rows.append({"cpu_budget_ms": cap_ms, "wall_budget_ms": w_cap, "model": mname, **ov_p})
            print(
                f"  cap={cap_ms:4.1f}ms | {mname:26s} | {ov_p['correct']:3d}/288 ({ov_p['acc_pct']:5.2f}%) "
                f"wr={ov_p['wrong']} | cpu={ov_p['mean_ext_cpu_ms']:.2f}ms amort={ov_p['amortized_cpu_ms_per_ep']:.2f}ms | "
                f"strict_over={ov_p['strict_cpu_overruns']} max_over={ov_p['max_cpu_overrun_ms']:.4f}ms"
            )
    write_csv(data_dir / "wp03_pareto_frontier_e2e.csv", pareto_rows)

    # ==================================================================
    # WP03 EXP 3: Brand-New Frozen R2 Blind Holdout (seeds=[505,606,707], H1-H6)
    # ==================================================================
    print("\n=== WP03 EXP 3: BRAND-NEW FROZEN BLIND HOLDOUT (seeds=[505,606,707], H1-H6, 12.0ms & 4.0ms) ===")
    r2_all_cats = R2_SOLVABLE_CATS + ["H6_Unidentifiable_Abstention"]
    blind_cat_rows: List[Dict[str, Any]] = []
    blind_summary_rows: List[Dict[str, Any]] = []
    for cap_ms in (12.0, 4.0):
        w_cap = 28.0 if cap_ms == 12.0 else 8.0
        b_spec = EpisodeBudgetSpec(max_cpu_ms=cap_ms, max_wall_ms=w_cap, max_output_bytes=64)
        for mname, mode_id, macs, learn_ms in [
            ("A_MITM_NoLib", "A_MITM_NoLib", None, 0.0),
            ("B_FixedLib_MITM", "B_FixedLib_MITM", clean_macros, wake_cpu_ms),
            ("C_Gen21_R1_VOI", "C_Gen21_R1_VOI", c_macros, wake_cpu_ms + val_c_cpu_ms),
            ("D_Gen21_R2_StratifiedVOI", "D_BayesMDL_Stratified_VOI", d_macros, wake_cpu_ms + val_d_cpu_ms),
        ]:
            ov_h, crows_h = eval_unified_external(
                lambda c=cap_ms, w=w_cap, md=mode_id, mc=macs: OmegaLPMR2(500_000, c, w, macros=mc, mode=md, online_feedback=True),
                r2_suites, r2_blind_seeds, r2_all_cats, b_spec, learn_ms,
            )
            h1_c = next(r for r in crows_h if r["category"] == "H1_New_NoSharedStructure_Depth2_3")["correct"]
            h6_acc = next(r for r in crows_h if r["category"] == "H6_Unidentifiable_Abstention")["acc_pct"]
            blind_summary_rows.append({"cpu_budget_ms": cap_ms, "model": mname, "h1_noshared_correct_of_45": h1_c, "h6_abstain_pct": h6_acc, **ov_h})
            if cap_ms == 12.0:
                for cr in crows_h:
                    blind_cat_rows.append({"model": mname, **cr})
            print(
                f"  Holdout {cap_ms:4.1f}ms | {mname:26s} | Solvable: {ov_h['correct']:3d}/{ov_h['total']} ({ov_h['acc_pct']:5.2f}%±{ov_h['ci95_pct']:.2f}%) "
                f"wr={ov_h['wrong']} H1={h1_c}/45 H6={h6_acc:.0f}% | cpu={ov_h['mean_ext_cpu_ms']:.2f}ms over={ov_h['strict_cpu_overruns']}"
            )
    write_csv(data_dir / "wp03_new_blind_holdout_by_cat.csv", blind_cat_rows)
    write_csv(data_dir / "wp03_new_blind_holdout_summary.csv", blind_summary_rows)

    # ==================================================================
    # WP03 EXP 4: Adversarial Bloated/Corrupted Library (3 Learned + 5 Wrong = 8 Macros, 12.0ms)
    # ==================================================================
    print("\n=== WP03 EXP 4: ADVERSARIAL 8-MACRO CORRUPTED LIBRARY STRESS TEST (12.0ms) ===")
    corr8_raw = make_corrupted_8macros(clean_macros)
    m_c_corr8 = OmegaLPMR2(1800, 12.0, 28.0, macros=corr8_raw, mode="C_Gen21_R1_VOI")
    m_c_corr8.calibrate_r1_style(val_tasks)
    c_corr8_ms = m_c_corr8.val_calib_stats["val_calib_cpu_ms"]

    m_d_corr8 = OmegaLPMR2(1800, 12.0, 28.0, macros=corr8_raw, mode="D_BayesMDL_Stratified_VOI")
    m_d_corr8.calibrate_on_validation_counterfactual(val_tasks)
    d_corr8_ms = m_d_corr8.val_calib_stats["val_calib_cpu_ms"]
    print("  D Corrupted-8 Posteriors:", m_d_corr8.val_calib_stats["macro_posteriors"])

    corr_rows: List[Dict[str, Any]] = []
    for suite_label, s_dict, s_seeds, s_cats in [
        ("R1_Audit_288", r1_suites, audit_seeds, R1_MATH_CATS),
        ("R2_Blind_Holdout_198", r2_suites, r2_blind_seeds, R2_SOLVABLE_CATS),
    ]:
        for mname, mode_id, macs, learn_ms in [
            ("A_MITM_NoLib", "A_MITM_NoLib", None, 0.0),
            ("B_FixedLib_Corrupted8", "B_FixedLib_MITM", corr8_raw, wake_cpu_ms),
            ("C_Gen21_R1_Corrupted8", "C_Gen21_R1_VOI", m_c_corr8.library.macros, wake_cpu_ms + c_corr8_ms),
            ("D_Gen21_R2_Corrupted8", "D_BayesMDL_Stratified_VOI", m_d_corr8.library.macros, wake_cpu_ms + d_corr8_ms),
        ]:
            ov_c, _ = eval_unified_external(
                lambda md=mode_id, mc=macs: OmegaLPMR2(500_000, 12.0, 28.0, macros=mc, mode=md, online_feedback=True),
                s_dict, s_seeds, s_cats, b12, learn_ms,
            )
            corr_rows.append({"benchmark": suite_label, "model": mname, **ov_c})
            print(
                f"  {suite_label:20s} | {mname:24s} | {ov_c['correct']:3d}/{ov_c['total']} ({ov_c['acc_pct']:5.2f}%) "
                f"wr={ov_c['wrong']} | cpu={ov_c['mean_ext_cpu_ms']:.2f}ms over={ov_c['strict_cpu_overruns']}"
            )
    write_csv(data_dir / "wp03_corrupted_8macros_stress.csv", corr_rows)

    total_wall_s = round(time.perf_counter() - t_all0, 2)
    master = {
        "preregistration": PREREGISTRATION_R2,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "total_experiment_wall_seconds": total_wall_s,
        "g1_locked_sources_verification": g1_info,
        "wake_train_stats": m_wake.wake_train_stats,
        "c_val_calib_stats": m_c_cal.val_calib_stats,
        "d_val_calib_stats": m_d_cal.val_calib_stats,
        "d_corr8_val_calib_stats": m_d_corr8.val_calib_stats,
        "wp01_r1_audit_reproduction": wp01_audit_rows,
        "wp02_n3_root_cause_isolation": wp02_rows,
        "wp03_exp1_3seed_12ms_summary": exp1_3seed_summary,
        "wp03_exp1_5seed_12ms_rows": exp1_5seed_rows,
        "wp03_exp2_pareto_rows": pareto_rows,
        "wp03_exp3_new_blind_summary": blind_summary_rows,
        "wp03_exp4_corrupted_8macros": corr_rows,
    }
    (data_dir / "gen21_r2_master_summary.json").write_text(
        json.dumps(master, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n=== GEN-21-R2 ALL EXPERIMENTS COMPLETE IN {total_wall_s:.2f}s ===")


if __name__ == "__main__":
    main()
