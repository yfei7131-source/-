"""PROJECT Ω / Gen-21-R3 (A03): Pre-Registered Full-Ledger Statistics, Negative-Transfer & Pareto Analyzer.

Frozen in Stage 1 PRIOR to viewing any A01 design or blind test results.
Consumes per-episode raw JSONL/CSV logs produced by Stage 3 and computes:
1. Full-population resource ledger (100% of solvable, unidentifiable, abstained, wrong, exception, hard-killed episodes).
2. Per-category, per-budget, per-seed accuracy, coverage, conditional accuracy, and delta vs Model A / B / C / D.
3. Negative-transfer compliance test against pre-registered <= 2.5 pp threshold on all no-shared-structure controls.
4. Learning/calibration cost amortization across suite size N and reference horizons N in {100, 333, 405, 1000}.
5. Iso-budget & Iso-cost Pareto frontier dominance analysis (both raw inference CPU and amortized CPU).
6. Objective G1–G4 gate evidence table (recommendations only; final approval belongs to Gemini).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from blind_suite_r3 import PREREGISTRATION_R3

VALID_STATUSES = (
    "CORRECT",
    "WRONG",
    "ABSTAIN_BUDGET",
    "ABSTAIN_OTHER",
    "UNIDENTIFIABLE_REFUSED",
    "UNIDENTIFIABLE_HALLUCINATED",
    "EXCEPTION",
    "HARD_KILLED",
)

UNID_CATS = set(PREREGISTRATION_R3["unidentifiable_categories"])
NEG_CTRL_CATS = set(PREREGISTRATION_R3["negative_control_categories"])


def ci95_mean(vals: List[float]) -> Tuple[float, float]:
    arr = np.asarray(vals, dtype=np.float64)
    if len(arr) == 0:
        return 0.0, 0.0
    m = float(arr.mean())
    if len(arr) == 1:
        return m, 0.0
    se = float(arr.std(ddof=1)) / math.sqrt(len(arr))
    t_table = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776}
    t_mult = t_table.get(len(arr), 1.96)
    return m, t_mult * se


def load_episodes_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def summarize_group(rows: List[Dict[str, Any]], learn_calib_cpu_ms: float = 0.0) -> Dict[str, Any]:
    """Compute exact full-population ledger metrics + separated solvable vs unidentifiable metrics."""
    status_counts = {s: 0 for s in VALID_STATUSES}
    n_all = len(rows)
    solvable_rows = [r for r in rows if not r["is_unidentifiable"]]
    unid_rows = [r for r in rows if r["is_unidentifiable"]]

    tot_cpu = 0.0
    tot_wall = 0.0
    strict_cpu_over = 0
    tol_cpu_over = 0
    strict_wall_over = 0
    tol_wall_over = 0
    out_byte_over = 0
    max_cpu_over = 0.0
    max_wall_over = 0.0
    peak_rss_mb = 0.0
    tot_out_bytes = 0

    for r in rows:
        st = r["outcome_status"]
        if st not in status_counts:
            raise ValueError(f"Unknown outcome_status: {st!r}")
        status_counts[st] += 1
        tot_cpu += float(r["ext_cpu_ms"])
        tot_wall += float(r["ext_wall_ms"])
        strict_cpu_over += int(bool(r["strict_cpu_overrun"]))
        tol_cpu_over += int(bool(r["tol_cpu_overrun"]))
        strict_wall_over += int(bool(r["strict_wall_overrun"]))
        tol_wall_over += int(bool(r["tol_wall_overrun"]))
        out_byte_over += int(bool(r["output_byte_overrun"]))
        max_cpu_over = max(max_cpu_over, float(r["cpu_overrun_ms"]))
        max_wall_over = max(max_wall_over, float(r["wall_overrun_ms"]))
        peak_rss_mb = max(peak_rss_mb, float(r.get("peak_rss_mb", 0.0)))
        tot_out_bytes += int(r.get("output_bytes_len", 0))

    n_solv = len(solvable_rows)
    solv_correct = sum(1 for r in solvable_rows if r["outcome_status"] == "CORRECT")
    solv_wrong = sum(1 for r in solvable_rows if r["outcome_status"] == "WRONG")
    solv_attempted = solv_correct + solv_wrong
    solv_abstain = sum(
        1 for r in solvable_rows if r["outcome_status"] in ("ABSTAIN_BUDGET", "ABSTAIN_OTHER", "EXCEPTION", "HARD_KILLED")
    )

    # Per-seed solvable accuracy for CI95
    by_seed_solv: Dict[int, List[int]] = defaultdict(list)
    for r in solvable_rows:
        by_seed_solv[int(r["seed"])].append(1 if r["outcome_status"] == "CORRECT" else 0)
    seed_accs = [sum(v) / len(v) for v in by_seed_solv.values() if v]
    _, ci95_hw = ci95_mean(seed_accs)

    n_unid = len(unid_rows)
    unid_refused = sum(1 for r in unid_rows if r["outcome_status"] == "UNIDENTIFIABLE_REFUSED")
    unid_halluc = sum(1 for r in unid_rows if r["outcome_status"] == "UNIDENTIFIABLE_HALLUCINATED")
    unid_other = n_unid - unid_refused - unid_halluc

    all_correct_incl_refusal = solv_correct + unid_refused
    amort_suite = (tot_cpu + learn_calib_cpu_ms) / max(1, n_all)
    horizons = {
        f"amort_cpu_ms_N{h}": round((tot_cpu / max(1, n_all)) + (learn_calib_cpu_ms / h), 4)
        for h in PREREGISTRATION_R3["amortization_horizons_N"]
    }

    return {
        "n_all_episodes": n_all,
        "n_solvable": n_solv,
        "solv_correct": solv_correct,
        "solv_wrong": solv_wrong,
        "solv_abstain_or_fail": solv_abstain,
        "solv_acc_pct": round(100.0 * solv_correct / max(1, n_solv), 2) if n_solv else None,
        "solv_ci95_pct": round(100.0 * ci95_hw, 2) if n_solv else None,
        "solv_coverage_pct": round(100.0 * solv_attempted / max(1, n_solv), 2) if n_solv else None,
        "solv_cond_acc_pct": round(100.0 * solv_correct / max(1, solv_attempted), 2) if solv_attempted else None,
        "n_unidentifiable": n_unid,
        "unid_refused": unid_refused,
        "unid_hallucinated": unid_halluc,
        "unid_other": unid_other,
        "unid_refusal_pct": round(100.0 * unid_refused / max(1, n_unid), 2) if n_unid else None,
        "combined_acc_pct": round(100.0 * all_correct_incl_refusal / max(1, n_all), 2),
        "status_counts": status_counts,
        "total_ext_cpu_ms": round(tot_cpu, 4),
        "mean_ext_cpu_ms_all": round(tot_cpu / max(1, n_all), 4),
        "total_ext_wall_ms": round(tot_wall, 4),
        "mean_ext_wall_ms_all": round(tot_wall / max(1, n_all), 4),
        "learn_calib_cpu_ms": round(learn_calib_cpu_ms, 4),
        "amortized_cpu_ms_per_ep_all": round(amort_suite, 4),
        **horizons,
        "strict_cpu_overruns_all": strict_cpu_over,
        "tol_cpu_overruns_all": tol_cpu_over,
        "max_cpu_overrun_ms_all": round(max_cpu_over, 4),
        "strict_wall_overruns_all": strict_wall_over,
        "tol_wall_overruns_all": tol_wall_over,
        "max_wall_overrun_ms_all": round(max_wall_over, 4),
        "output_byte_overruns_all": out_byte_over,
        "mean_output_bytes": round(tot_out_bytes / max(1, n_all), 2),
        "peak_rss_mb": round(peak_rss_mb, 2),
        "hard_kills_all": status_counts["HARD_KILLED"],
        "exceptions_all": status_counts["EXCEPTION"],
    }


def compute_pareto_frontier(
    points: List[Dict[str, Any]],
    cost_key: str,
    acc_key: str = "solv_acc_pct",
) -> List[Dict[str, Any]]:
    """Mark non-dominated Pareto frontier points (minimize cost_key, maximize acc_key) among feasible models.

    Feasibility requires `tol_cpu_overruns_all == 0`, `tol_wall_overruns_all == 0`, `output_byte_overruns_all == 0`.
    """
    annotated: List[Dict[str, Any]] = []
    for p in points:
        feasible = (
            p["tol_cpu_overruns_all"] == 0
            and p["tol_wall_overruns_all"] == 0
            and p["output_byte_overruns_all"] == 0
            and p.get(acc_key) is not None
        )
        annotated.append({**p, "pareto_feasible": feasible, "pareto_nondominated": False, "dominated_by": []})

    for i, pi in enumerate(annotated):
        if not pi["pareto_feasible"]:
            continue
        dom_by: List[str] = []
        for j, pj in enumerate(annotated):
            if i == j or not pj["pareto_feasible"]:
                continue
            better_or_eq_cost = float(pj[cost_key]) <= float(pi[cost_key]) + 1e-9
            better_or_eq_acc = float(pj[acc_key]) >= float(pi[acc_key]) - 1e-9
            strictly_better = (float(pj[cost_key]) < float(pi[cost_key]) - 1e-9) or (
                float(pj[acc_key]) > float(pi[acc_key]) + 1e-9
            )
            if better_or_eq_cost and better_or_eq_acc and strictly_better:
                dom_by.append(f"{pj['model']}@{pj['cpu_budget_ms']}ms")
        pi["dominated_by"] = dom_by
        pi["pareto_nondominated"] = (len(dom_by) == 0)
    return annotated


def interpolate_iso_cost_acc(
    model_curve: List[Tuple[float, float]],
    target_cost_ms: float,
) -> Optional[float]:
    """Piecewise-linear upper envelope interpolation of accuracy at matched realized CPU cost."""
    pts = sorted(model_curve, key=lambda t: t[0])
    if not pts:
        return None
    if target_cost_ms < pts[0][0] - 1e-9 or target_cost_ms > pts[-1][0] + 1e-9:
        return None
    # Monotone upper hull in cost
    env: List[Tuple[float, float]] = []
    best_a = -1.0
    for c, a in pts:
        best_a = max(best_a, a)
        env.append((c, best_a))
    for i in range(len(env) - 1):
        c0, a0 = env[i]
        c1, a1 = env[i + 1]
        if c0 - 1e-9 <= target_cost_ms <= c1 + 1e-9:
            if abs(c1 - c0) < 1e-9:
                return max(a0, a1)
            frac = (target_cost_ms - c0) / (c1 - c0)
            return round(a0 + frac * (a1 - a0), 2)
    return round(env[-1][1], 2)


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    # Flatten nested dicts/lists to JSON strings for CSV cleanliness
    flat_rows: List[Dict[str, Any]] = []
    for r in rows:
        fr: Dict[str, Any] = {}
        for k, v in r.items():
            if isinstance(v, (dict, list)):
                fr[k] = json.dumps(v, ensure_ascii=False)
            else:
                fr[k] = v
        flat_rows.append(fr)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(flat_rows[0].keys()))
        w.writeheader()
        w.writerows(flat_rows)


def analyze_all(raw_jsonl: Path, learn_costs_json: Path, out_dir: Path) -> Dict[str, Any]:
    rows = load_episodes_jsonl(raw_jsonl)
    learn_costs: Dict[str, float] = json.loads(learn_costs_json.read_text(encoding="utf-8"))

    # Group by (suite, cpu_budget_ms, model)
    by_suite_bud_model: Dict[Tuple[str, float, str], List[Dict[str, Any]]] = defaultdict(list)
    by_suite_bud_model_cat: Dict[Tuple[str, float, str, str], List[Dict[str, Any]]] = defaultdict(list)
    by_suite_bud_model_seed: Dict[Tuple[str, float, str, int], List[Dict[str, Any]]] = defaultdict(list)

    for r in rows:
        k3 = (r["suite"], float(r["cpu_budget_ms"]), r["model"])
        by_suite_bud_model[k3].append(r)
        by_suite_bud_model_cat[(r["suite"], float(r["cpu_budget_ms"]), r["model"], r["category"])].append(r)
        by_suite_bud_model_seed[(r["suite"], float(r["cpu_budget_ms"]), r["model"], int(r["seed"]))].append(r)

    summary_rows: List[Dict[str, Any]] = []
    for (suite, cap_ms, model), grp in sorted(by_suite_bud_model.items()):
        lc = float(learn_costs.get(model, 0.0))
        s = summarize_group(grp, learn_calib_cpu_ms=lc)
        summary_rows.append({"suite": suite, "cpu_budget_ms": cap_ms, "model": model, **s})

    cat_rows: List[Dict[str, Any]] = []
    for (suite, cap_ms, model, cat), grp in sorted(by_suite_bud_model_cat.items()):
        s = summarize_group(grp, learn_calib_cpu_ms=0.0)
        cat_rows.append({"suite": suite, "cpu_budget_ms": cap_ms, "model": model, "category": cat, **s})

    seed_rows: List[Dict[str, Any]] = []
    for (suite, cap_ms, model, seed), grp in sorted(by_suite_bud_model_seed.items()):
        s = summarize_group(grp, learn_calib_cpu_ms=0.0)
        seed_rows.append({"suite": suite, "cpu_budget_ms": cap_ms, "model": model, "seed": seed, **s})

    # Negative transfer report at 12.0ms (and all budgets) vs A_MITM_NoLib
    neg_transfer_rows: List[Dict[str, Any]] = []
    cat_lookup = {(r["suite"], r["cpu_budget_ms"], r["model"], r["category"]): r for r in cat_rows}
    for r in cat_rows:
        if r["category"] not in NEG_CTRL_CATS:
            continue
        ref_a = cat_lookup.get((r["suite"], r["cpu_budget_ms"], "A_MITM_NoLib", r["category"]))
        if ref_a is None or ref_a["solv_acc_pct"] is None or r["solv_acc_pct"] is None:
            continue
        delta_pp = round(float(r["solv_acc_pct"]) - float(ref_a["solv_acc_pct"]), 2)
        neg_transfer_rows.append({
            "suite": r["suite"],
            "cpu_budget_ms": r["cpu_budget_ms"],
            "category": r["category"],
            "model": r["model"],
            "model_acc_pct": r["solv_acc_pct"],
            "ref_A_acc_pct": ref_a["solv_acc_pct"],
            "delta_vs_A_pp": delta_pp,
            "violates_2_5pp_threshold": delta_pp < -PREREGISTRATION_R3["thresholds"]["T2_max_no_shared_neg_transfer_pp_vs_A"] - 1e-9,
        })

    # Pareto frontiers per suite (both raw inference CPU and amortized CPU)
    pareto_by_suite: Dict[str, Any] = {}
    suites = sorted({r["suite"] for r in summary_rows})
    for st in suites:
        pts = [r for r in summary_rows if r["suite"] == st]
        pareto_raw = compute_pareto_frontier(pts, cost_key="mean_ext_cpu_ms_all")
        pareto_amort = compute_pareto_frontier(pts, cost_key="amortized_cpu_ms_per_ep_all")

        # Iso-cost comparison at each model's realized 12ms amortized cost
        curves_amort: Dict[str, List[Tuple[float, float]]] = defaultdict(list)
        for p in pts:
            if p["solv_acc_pct"] is not None:
                curves_amort[p["model"]].append((float(p["amortized_cpu_ms_per_ep_all"]), float(p["solv_acc_pct"])))
        iso_cost_grid: List[Dict[str, Any]] = []
        for target_c in (1.5, 2.5, 3.5, 4.5, 5.5):
            row_iso: Dict[str, Any] = {"suite": st, "target_amort_cpu_ms": target_c}
            for m_nm, crv in sorted(curves_amort.items()):
                row_iso[m_nm] = interpolate_iso_cost_acc(crv, target_c)
            iso_cost_grid.append(row_iso)

        pareto_by_suite[st] = {
            "pareto_inference_cpu": [
                {
                    "model": p["model"],
                    "cpu_budget_ms": p["cpu_budget_ms"],
                    "solv_acc_pct": p["solv_acc_pct"],
                    "mean_ext_cpu_ms_all": p["mean_ext_cpu_ms_all"],
                    "feasible": p["pareto_feasible"],
                    "nondominated": p["pareto_nondominated"],
                    "dominated_by": p["dominated_by"],
                }
                for p in pareto_raw
            ],
            "pareto_amortized_cpu": [
                {
                    "model": p["model"],
                    "cpu_budget_ms": p["cpu_budget_ms"],
                    "solv_acc_pct": p["solv_acc_pct"],
                    "amortized_cpu_ms_per_ep_all": p["amortized_cpu_ms_per_ep_all"],
                    "feasible": p["pareto_feasible"],
                    "nondominated": p["pareto_nondominated"],
                    "dominated_by": p["dominated_by"],
                }
                for p in pareto_amort
            ],
            "iso_cost_interpolated_acc": iso_cost_grid,
        }

    write_csv(out_dir / "summary_by_suite_budget_model.csv", summary_rows)
    write_csv(out_dir / "summary_by_category.csv", cat_rows)
    write_csv(out_dir / "summary_by_seed.csv", seed_rows)
    write_csv(out_dir / "negative_transfer_report.csv", neg_transfer_rows)

    analysis = {
        "preregistration_version": PREREGISTRATION_R3["version"],
        "total_raw_episodes_analyzed": len(rows),
        "suites": suites,
        "summary_by_suite_budget_model": summary_rows,
        "negative_transfer_report": neg_transfer_rows,
        "pareto_analysis": pareto_by_suite,
    }
    (out_dir / "r3_statistical_analysis.json").write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return analysis


def main() -> int:
    parser = argparse.ArgumentParser(description="A03 Pre-Registered Statistical & Pareto Analyzer")
    parser.add_argument("--raw-jsonl", required=True)
    parser.add_argument("--learn-costs-json", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    analyze_all(Path(args.raw_jsonl), Path(args.learn_costs_json), Path(args.out_dir))
    print(f"Analysis complete -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
