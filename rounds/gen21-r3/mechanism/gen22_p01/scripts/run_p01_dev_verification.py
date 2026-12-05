"""PROJECT Ω / Gen-22-P01 (A01): Deterministic Dev-Set Op-Budget & Work-Budget Verification.

STRICT ISOLATION & METERING NOTICE:
  - Runs ONLY on existing DEV splits (`wake_seed=2026`, `val_seed=9001`, synthetic `S1–S5`).
  - ZERO access to A03 blind labels or Gen-21-R1/R2 blind splits.
  - ZERO wall-clock / CPU timing claims: evaluates strictly deterministic `op_budget` (candidate_evals)
    and exact `work_units` (prim_arith_ops + 2*hash_lookups + 3*hash_inserts).
  - Operation-count results MUST NOT be misrepresented as real 2/4/8/12/20ms CPU performance!
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

_THIS_DIR = Path(__file__).resolve().parent
_P01_DIR = _THIS_DIR.parent
_SRC_DIR = _P01_DIR / "src"
_REPO_ROOT = _THIS_DIR.parents[4]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
_R2_TESTS = _REPO_ROOT / "rounds" / "gen21-r2" / "tests"
_R3_MECH_SRC = _REPO_ROOT / "rounds" / "gen21-r3" / "mechanism" / "src"

for _p in (str(_SRC_DIR), str(_R2_SRC), str(_R2_TESTS), str(_R3_MECH_SRC)):
    if _p not in sys.path:
        sys.path.insert(0, str(_p))

from candidate_e_falsified_prototypes import build_synthetic_controlled_dev_suite  # noqa: E402
from preregistered_suite_r1 import build_validation_tasks_r1, build_wake_tasks_r1  # noqa: E402

from arms_and_baselines import (  # noqa: E402
    PREREGISTERED_ARMS,
    learn_wake_knowledge_state,
    parse_numeric_prompt,
    run_arm_episode,
)
from egraph_sleep import build_corrupted_knowledge_state  # noqa: E402


OP_BUDGETS = (300, 600, 1200, 1800, 3000)
WORK_BUDGETS_S3 = (15_000, 25_000, 40_000, 80_000)


def _eval_split_work_budgets(
    split_name: str,
    episodes: List[Tuple[str, str]],
    work_budgets: Tuple[int, ...],
    library: Any,
    corrupted_library: Any,
) -> List[Dict[str, Any]]:
    """Matched work-unit budget check on S3 (verifies zero metric distortion under 100 corrupted macros)."""
    parsed_eps = []
    for idx, (prompt, exp_str) in enumerate(episodes):
        samps, q_in, pstat = parse_numeric_prompt(prompt)
        assert pstat == "OK"
        parsed_eps.append((idx, samps, q_in, int(exp_str.strip())))
    n_eps = len(parsed_eps)
    out: List[Dict[str, Any]] = []
    arm_specs = [
        ("A1_Bee_Pi0", "A1_Bee_Pi0", library),
        ("M3_Full_lam020", "M3_Full_lam020", library),
        ("M3_Full_lam035", "M3_Full_lam035", library),
        ("M3_Full_lam020_CORRUPT100", "M3_Full_lam020", corrupted_library),
        ("M3_Full_lam035_CORRUPT100", "M3_Full_lam035", corrupted_library),
    ]
    for wb in work_budgets:
        row: Dict[str, Any] = {"work_budget": wb}
        for label, arm_id, lib_use in arm_specs:
            cor = 0
            for _idx, samps, q_in, exp_val in parsed_eps:
                res = run_arm_episode(arm_id, samps, q_in, op_budget=10_000, work_budget=wb, library=lib_use)
                if res.status == "SOLVED" and res.prediction == exp_val:
                    cor += 1
            row[f"{label}_pct"] = round(100.0 * cor / n_eps, 2)
        row["lam020_corrupt100_drift_pp"] = round(row["M3_Full_lam020_CORRUPT100_pct"] - row["M3_Full_lam020_pct"], 2)
        row["lam035_corrupt100_drift_pp"] = round(row["M3_Full_lam035_CORRUPT100_pct"] - row["M3_Full_lam035_pct"], 2)
        out.append(row)
    return out


def _eval_split(
    split_name: str,
    episodes: List[Tuple[str, str]],
    arms: Tuple[str, ...],
    op_budgets: Tuple[int, ...],
    library: Any,
    corrupted_library: Any = None,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    parsed_eps = []
    for idx, (prompt, exp_str) in enumerate(episodes):
        samps, q_in, pstat = parse_numeric_prompt(prompt)
        assert pstat == "OK", f"Failed to parse {split_name}[{idx}]: {pstat}"
        parsed_eps.append((idx, samps, q_in, int(exp_str.strip())))

    n_eps = len(parsed_eps)
    for bud in op_budgets:
        arm_specs: List[Tuple[str, str, Any]] = [(a, a, library) for a in arms]
        if corrupted_library is not None and split_name == "S3_NonShared_BitwiseMax_SmallOut":
            arm_specs.append(("M3_Full_lam020_CORRUPT100", "M3_Full_lam020", corrupted_library))
            arm_specs.append(("M3_Full_lam035_CORRUPT100", "M3_Full_lam035", corrupted_library))

        for label, arm_id, lib_use in arm_specs:
            correct = 0
            solved = 0
            wrong = 0
            abstain = 0
            sum_evals = 0
            sum_work = 0
            sum_prim = 0
            sum_hash = 0
            sum_ro = 0
            sum_mod = 0
            sum_sched = 0
            sum_bank0 = 0
            sum_bankL = 0
            trackL_wins = 0
            for _idx, samps, q_in, exp_val in parsed_eps:
                res = run_arm_episode(arm_id, samps, q_in, op_budget=bud, library=lib_use)
                if res.status == "SOLVED":
                    solved += 1
                    if res.prediction == exp_val:
                        correct += 1
                    else:
                        wrong += 1
                    if res.winning_track == "trackL":
                        trackL_wins += 1
                else:
                    abstain += 1
                sum_evals += res.candidate_evals
                sum_work += res.total_work_units
                sum_prim += res.prim_arith_ops
                sum_hash += res.hash_lookups
                sum_ro += res.ro_macro_probes
                sum_mod += res.mod_probes
                sum_sched += res.sched_ticks
                sum_bank0 += res.bank0_size
                sum_bankL += res.bankL_size

            rows.append({
                "split": split_name,
                "n_episodes": n_eps,
                "op_budget_evals": bud,
                "arm": label,
                "correct": correct,
                "solved_total": solved,
                "wrong_predictions": wrong,
                "abstain": abstain,
                "exact_acc_pct": round(100.0 * correct / n_eps, 2),
                "trackL_wins": trackL_wins,
                "mean_evals": round(sum_evals / n_eps, 1),
                "mean_work_units": round(sum_work / n_eps, 1),
                "mean_prim_arith_ops": round(sum_prim / n_eps, 1),
                "mean_hash_lookups": round(sum_hash / n_eps, 1),
                "mean_ro_macro_probes": round(sum_ro / n_eps, 1),
                "mean_mod_probes": round(sum_mod / n_eps, 1),
                "mean_sched_ticks": round(sum_sched / n_eps, 1),
                "mean_bank0_size": round(sum_bank0 / n_eps, 1),
                "mean_bankL_size": round(sum_bankL / n_eps, 1),
            })
    return rows


def main() -> None:
    wake_tasks = build_wake_tasks_r1(seed=2026)
    ks, wake_solved_pretty = learn_wake_knowledge_state(wake_tasks)
    ks_corrupt100 = build_corrupted_knowledge_state(ks, n_corrupted_unary=50, n_corrupted_ro_binary=50)

    val_eps = build_validation_tasks_r1(seed=9001)
    syn_suite = build_synthetic_controlled_dev_suite(seed=202612)

    all_rows: List[Dict[str, Any]] = []
    all_rows.extend(_eval_split("val_seed_9001", val_eps, PREREGISTERED_ARMS, OP_BUDGETS, ks))
    for sname, seps in syn_suite.items():
        all_rows.extend(_eval_split(sname, seps, PREREGISTERED_ARMS, OP_BUDGETS, ks, corrupted_library=ks_corrupt100))

    # Write raw CSV
    data_dir = _P01_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    csv_path = data_dir / "p01_dev_op_budget_curves.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
        w.writeheader()
        w.writerows(all_rows)

    # Compute key diagnostic & falsification summary (explicitly tagged OP_BUDGET_NOT_REAL_CPU_MS!)
    by_key = {(r["split"], r["op_budget_evals"], r["arm"]): r for r in all_rows}

    s3_deltas: List[Dict[str, Any]] = []
    for bud in OP_BUDGETS:
        a0 = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "A0_NoLib_R2")]
        a1 = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "A1_Bee_Pi0")]
        d0 = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "D_Omega_LPM_R2")]
        m20 = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "M3_Full_lam020")]
        m35 = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "M3_Full_lam035")]
        m20c = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "M3_Full_lam020_CORRUPT100")]
        m35c = by_key[("S3_NonShared_BitwiseMax_SmallOut", bud, "M3_Full_lam035_CORRUPT100")]
        s3_deltas.append({
            "op_budget": bud,
            "A0_pct": a0["exact_acc_pct"],
            "D_pct": d0["exact_acc_pct"],
            "A1_pct": a1["exact_acc_pct"],
            "M3_lam020_pct": m20["exact_acc_pct"],
            "M3_lam035_pct": m35["exact_acc_pct"],
            "M3_lam020_vs_A0_pp": round(m20["exact_acc_pct"] - a0["exact_acc_pct"], 2),
            "M3_lam035_vs_A0_pp": round(m35["exact_acc_pct"] - a0["exact_acc_pct"], 2),
            "M3_lam020_corrupt100_drift_pp": round(m20c["exact_acc_pct"] - m20["exact_acc_pct"], 2),
            "M3_lam035_corrupt100_drift_pp": round(m35c["exact_acc_pct"] - m35["exact_acc_pct"], 2),
        })

    # Compute overall 79-episode dev summary (val 15 + S1..S5 64) at op_budget=1800
    overall_1800: Dict[str, Dict[str, Any]] = {}
    for arm in PREREGISTERED_ARMS:
        arm_rows = [r for r in all_rows if r["op_budget_evals"] == 1800 and r["arm"] == arm]
        tot_n = sum(r["n_episodes"] for r in arm_rows)
        tot_cor = sum(r["correct"] for r in arm_rows)
        tot_wrong = sum(r["wrong_predictions"] for r in arm_rows)
        tot_work = sum(r["mean_work_units"] * r["n_episodes"] for r in arm_rows)
        tot_evals = sum(r["mean_evals"] * r["n_episodes"] for r in arm_rows)
        overall_1800[arm] = {
            "total_dev_episodes": tot_n,
            "correct": tot_cor,
            "wrong_predictions": tot_wrong,
            "exact_acc_pct": round(100.0 * tot_cor / tot_n, 2),
            "mean_evals": round(tot_evals / tot_n, 1),
            "mean_work_units": round(tot_work / tot_n, 1),
            "by_split_acc_pct": {r["split"]: r["exact_acc_pct"] for r in arm_rows},
        }

    # Amortization accounting in exact deterministic work units
    n_dev_total = 79
    sleep_ops = ks.sleep_stats.sleep_eval_ops
    a1_work_sum = sum(r["mean_work_units"] * r["n_episodes"] for r in all_rows if r["op_budget_evals"] == 1800 and r["arm"] == "A1_Bee_Pi0")
    m20_work_sum = sum(r["mean_work_units"] * r["n_episodes"] for r in all_rows if r["op_budget_evals"] == 1800 and r["arm"] == "M3_Full_lam020")
    m35_work_sum = sum(r["mean_work_units"] * r["n_episodes"] for r in all_rows if r["op_budget_evals"] == 1800 and r["arm"] == "M3_Full_lam035")

    s3_work_check = _eval_split_work_budgets(
        "S3_NonShared_BitwiseMax_SmallOut",
        syn_suite["S3_NonShared_BitwiseMax_SmallOut"],
        WORK_BUDGETS_S3,
        ks,
        ks_corrupt100,
    )

    summary = {
        "schema": "project_omega_gen22_p01_dev_summary_v1_rev1",
        "dev_revision": "rev1_of_1 (complete affine unary non-redundancy gate + skip const-const + cap unary self-nesting)",
        "metering_disclaimer": (
            "STRICTLY DETERMINISTIC OP-BUDGET / WORK-UNIT DEV VERIFICATION ONLY. "
            "NOT real wall/CPU-time performance. A02 v1.1 has NOT passed G4 and new runtime has NOT been accepted."
        ),
        "wake_library": ks.summary(),
        "wake_solved_asts": wake_solved_pretty,
        "s3_negative_transfer_and_corrupt100_op_budget_check": s3_deltas,
        "s3_matched_work_budget_and_corrupt100_check": s3_work_check,
        "overall_dev_79eps_at_op_budget_1800": overall_1800,
        "amortization_work_units_at_1800": {
            "offline_sleep_eval_ops": sleep_ops,
            "amortized_sleep_ops_per_dev_ep_N79": round(sleep_ops / n_dev_total, 2),
            "A1_mean_work_units": round(a1_work_sum / n_dev_total, 1),
            "M3_lam020_mean_work_units_plus_amortized_sleep": round((m20_work_sum + sleep_ops) / n_dev_total, 1),
            "M3_lam035_mean_work_units_plus_amortized_sleep": round((m35_work_sum + sleep_ops) / n_dev_total, 1),
            "net_work_reduction_lam020_pct": round(100.0 * (a1_work_sum - (m20_work_sum + sleep_ops)) / max(1.0, a1_work_sum), 2),
            "net_work_reduction_lam035_pct": round(100.0 * (a1_work_sum - (m35_work_sum + sleep_ops)) / max(1.0, a1_work_sum), 2),
        },
    }

    json_path = data_dir / "p01_dev_summary.json"
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
