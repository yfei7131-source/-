"""PROJECT Ω — G4-R2-A03-01 V2.0 (A03): Pure Offline Raw-Integer-Nanosecond Statistical Analysis.

Reads ONLY persisted T01, T02, and T03 raw JSONL/JSON records under `g4_r2_a03_01/data/`.
Zero timed re-execution. All pass/fail checks use exact raw integer nanoseconds (`budget_ns + tol_ns`).
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional


CPU_TOL_NS = 200_000
WALL_TOL_NS = 500_000


def q_nearest_rank(vals: List[int], q: float) -> Optional[int]:
    if not vals:
        return None
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, math.ceil(q * len(s)) - 1))
    return int(s[idx])


def dist_ns(vals: List[int]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0, "min_ns": None, "median_ns": None, "p95_ns": None, "max_ns": None, "min_ms": None, "median_ms": None, "p95_ms": None, "max_ms": None}
    mn = int(min(vals))
    med = int(round(statistics.median(vals)))
    p95 = q_nearest_rank(vals, 0.95)
    mx = int(max(vals))
    return {
        "n": len(vals),
        "min_ns": mn, "median_ns": med, "p95_ns": p95, "max_ns": mx,
        "min_ms": round(mn / 1e6, 4), "median_ms": round(med / 1e6, 4),
        "p95_ms": round((p95 or 0) / 1e6, 4), "max_ms": round(mx / 1e6, 4),
    }


def load_jsonl(p: Path) -> List[Dict[str, Any]]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def norm_t02_ep(row: Dict[str, Any], is_cold: bool = False) -> Dict[str, Any]:
    rec = row["a02_record"]
    obs = row["os_observer"]
    b_cpu_ns = int(round(float(rec["budget_cpu_ms"]) * 1_000_000.0))
    b_wall_ns = int(round(float(rec["budget_wall_ms"]) * 1_000_000.0))
    child_ns = int(rec["measured_cpu_ns"])
    mon_ns = int(rec["parent_monitor_cpu_ns"])
    comb_ns = int(rec["combined_cpu_ns"])
    wall_ns = int(rec["measured_wall_ns"])
    trig_c = rec.get("trigger_observed_combined_cpu_ns")
    trig_w = rec.get("trigger_observed_wall_ns")
    term_lat_ns = rec.get("termination_latency_ns")

    poll_evs = obs.get("poll_events", [])
    req_list = [int(e["requested_ns"]) for e in poll_evs]
    exp_over = [int(e["wakeup_overshoot_ns"]) for e in poll_evs if e.get("wakeup_overshoot_ns") is not None]

    return {
        "arm": row["arm"],
        "matrix_group": row.get("matrix_group", "CORE_126"),
        "in_core_126_denom": bool(row.get("in_core_126_denom", True)),
        "block": "B1_2" if is_cold else row["block"],
        "case_id": f"b12_cold_c{int(row['budget_cpu_ms'])}_w{int(row['budget_wall_ms'])}" if is_cold else row["case_id"],
        "role": "COLD_LIFECYCLE" if is_cold else row["role"],
        "episode_id": rec["episode_id"],
        "budget_cpu_ns": b_cpu_ns,
        "budget_wall_ns": b_wall_ns,
        "child_cpu_ns": child_ns,
        "monitor_cpu_ns": mon_ns,
        "combined_cpu_ns": comb_ns,
        "wall_ns": wall_ns,
        "cpu_excess_ns": comb_ns - b_cpu_ns,
        "wall_excess_ns": wall_ns - b_wall_ns,
        "cpu_within_tol": comb_ns <= (b_cpu_ns + CPU_TOL_NS),
        "wall_within_tol": wall_ns <= (b_wall_ns + WALL_TOL_NS),
        "trig_comb_ns": int(trig_c) if trig_c is not None else None,
        "trig_cpu_excess_ns": (int(trig_c) - b_cpu_ns) if trig_c is not None else None,
        "trig_cpu_within_tol": (int(trig_c) <= (b_cpu_ns + CPU_TOL_NS)) if trig_c is not None else None,
        "post_trig_cpu_ns": (comb_ns - int(trig_c)) if trig_c is not None else None,
        "trig_wall_ns": int(trig_w) if trig_w is not None else None,
        "trig_wall_excess_ns": (int(trig_w) - b_wall_ns) if trig_w is not None else None,
        "trig_wall_within_tol": (int(trig_w) <= (b_wall_ns + WALL_TOL_NS)) if trig_w is not None else None,
        "post_trig_wall_ns": (wall_ns - int(trig_w)) if trig_w is not None else None,
        "term_lat_ns": int(term_lat_ns) if term_lat_ns is not None else None,
        "termination_reason": rec["termination_reason"],
        "outcome_class": rec["outcome_class"],
        "hard_killed": bool(rec["hard_killed"]),
        "is_cold_start": bool(rec["is_cold_start"]),
        "worker_reused": bool(rec["worker_reused"]),
        "exact_ns_conserved": (comb_ns == child_ns + mon_ns),
        "cgroup_procs_remaining": int(rec.get("cgroup_procs_remaining_after_cleanup", 0)),
        "poll_iterations": row.get("poll_iterations"),
        "poll_trace_count": len(poll_evs),
        "poll_first_req_ns": req_list[0] if req_list else None,
        "poll_max_req_ns": max(req_list) if req_list else None,
        "poll_max_wakeup_overshoot_ns": max(exp_over) if exp_over else None,
        "poll_wakeup_overshoots_ns": exp_over,
        "same_live_worker": obs.get("same_live_worker"),
        "indep_reaped_rusage_ns": obs.get("indep_reaped_children_rusage_ns"),
        "indep_cg_diff_ns": (child_ns - int(obs["indep_cgroup_stat_delta_ns"])) if obs.get("indep_cgroup_stat_delta_ns") is not None else None,
        "indep_pid_diff_ns": (child_ns - int(obs["indep_live_pid_clock_delta_ns"])) if obs.get("indep_live_pid_clock_delta_ns") is not None else None,
    }


def summarize_block(eps: List[Dict[str, Any]]) -> Dict[str, Any]:
    worst_cpu = max(eps, key=lambda x: x["cpu_excess_ns"])
    worst_wall = max(eps, key=lambda x: x["wall_excess_ns"])
    all_wake_over = [v for e in eps for v in e["poll_wakeup_overshoots_ns"]]
    trig_c_excs = [e["trig_cpu_excess_ns"] for e in eps if e["trig_cpu_excess_ns"] is not None]
    post_c_tails = [e["post_trig_cpu_ns"] for e in eps if e["post_trig_cpu_ns"] is not None]
    trig_w_excs = [e["trig_wall_excess_ns"] for e in eps if e["trig_wall_excess_ns"] is not None]
    post_w_tails = [e["post_trig_wall_ns"] for e in eps if e["post_trig_wall_ns"] is not None]
    term_lats = [e["term_lat_ns"] for e in eps if e["term_lat_ns"] is not None and e["hard_killed"]]
    polls = [int(e["poll_iterations"]) for e in eps if e["poll_iterations"] is not None]
    return {
        "n": len(eps),
        "reasons": {r: sum(1 for e in eps if e["termination_reason"] == r) for r in sorted({e["termination_reason"] for e in eps})},
        "hard_killed_count": sum(1 for e in eps if e["hard_killed"]),
        "final_cpu_within_tol": f"{sum(1 for e in eps if e['cpu_within_tol'])}/{len(eps)}",
        "final_wall_within_tol": f"{sum(1 for e in eps if e['wall_within_tol'])}/{len(eps)}",
        "final_both_within_tol": f"{sum(1 for e in eps if e['cpu_within_tol'] and e['wall_within_tol'])}/{len(eps)}",
        "trig_cpu_within_tol": f"{sum(1 for e in eps if e['trig_cpu_within_tol'])}/{sum(1 for e in eps if e['trig_cpu_within_tol'] is not None)}",
        "trig_wall_within_tol": f"{sum(1 for e in eps if e['trig_wall_within_tol'])}/{sum(1 for e in eps if e['trig_wall_within_tol'] is not None)}",
        "combined_cpu": dist_ns([e["combined_cpu_ns"] for e in eps]),
        "child_cpu": dist_ns([e["child_cpu_ns"] for e in eps]),
        "monitor_cpu": dist_ns([e["monitor_cpu_ns"] for e in eps]),
        "wall": dist_ns([e["wall_ns"] for e in eps]),
        "cpu_excess": dist_ns([e["cpu_excess_ns"] for e in eps]),
        "wall_excess": dist_ns([e["wall_excess_ns"] for e in eps]),
        "trig_cpu_excess": dist_ns(trig_c_excs),
        "post_trig_cpu_tail": dist_ns(post_c_tails),
        "trig_wall_excess": dist_ns(trig_w_excs),
        "post_trig_wall_tail": dist_ns(post_w_tails),
        "term_latency_hardkill": dist_ns(term_lats),
        "poll_wakeup_overshoot": dist_ns(all_wake_over),
        "poll_iterations": {"min": min(polls) if polls else None, "med": statistics.median(polls) if polls else None, "max": max(polls) if polls else None},
        "worst_cpu_episode": {
            "episode_id": worst_cpu["episode_id"],
            "budget_cpu_ns": worst_cpu["budget_cpu_ns"],
            "combined_cpu_ns": worst_cpu["combined_cpu_ns"],
            "child_cpu_ns": worst_cpu["child_cpu_ns"],
            "monitor_cpu_ns": worst_cpu["monitor_cpu_ns"],
            "cpu_excess_ns": worst_cpu["cpu_excess_ns"],
            "trig_comb_ns": worst_cpu["trig_comb_ns"],
            "post_trig_cpu_ns": worst_cpu["post_trig_cpu_ns"],
            "poll_iterations": worst_cpu["poll_iterations"],
            "poll_max_wakeup_overshoot_ns": worst_cpu["poll_max_wakeup_overshoot_ns"],
            "termination_reason": worst_cpu["termination_reason"],
        },
        "worst_wall_episode": {
            "episode_id": worst_wall["episode_id"],
            "budget_wall_ns": worst_wall["budget_wall_ns"],
            "wall_ns": worst_wall["wall_ns"],
            "wall_excess_ns": worst_wall["wall_excess_ns"],
            "trig_wall_ns": worst_wall["trig_wall_ns"],
            "post_trig_wall_ns": worst_wall["post_trig_wall_ns"],
            "termination_reason": worst_wall["termination_reason"],
        },
    }


def main() -> int:
    data_dir = Path("/mnt/d/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/g4_r2_a03_01/data")

    # ---- Load & Normalize T02 ----
    t02_eps: Dict[str, List[Dict[str, Any]]] = {}
    t02_sums: Dict[str, Any] = {}
    t02_colds: Dict[str, List[Dict[str, Any]]] = {}
    for arm in ("R1b", "R2", "R2a"):
        raw = load_jsonl(data_dir / f"t02_{arm}_episodes_raw.jsonl")
        eps = [norm_t02_ep(r, is_cold=False) for r in raw]
        t02_sums[arm] = json.loads((data_dir / f"t02_{arm}_summary.json").read_text(encoding="utf-8"))
        colds = []
        if arm in ("R1b", "R2"):
            for tag in ("c2", "c4"):
                for i in range(3):
                    cj = json.loads((data_dir / f"t02_{arm}_cold_{tag}_{i}.json").read_text(encoding="utf-8"))
                    colds.append(cj)
                    eps.append(norm_t02_ep(cj, is_cold=True))
        t02_colds[arm] = colds
        t02_eps[arm] = eps

    core_blocks = ["B1_1", "B1_2", "B2_1", "B3_1", "B_SUPP_DELAYED_BURST", "B2_2"]
    t02_core_summary: Dict[str, Any] = {}
    for blk in core_blocks:
        t02_core_summary[blk] = {
            arm: summarize_block([e for e in t02_eps[arm] if e["block"] == blk])
            for arm in ("R1b", "R2")
        }

    # R2a attribution 3-way comparison on B2_1 (12), B3_1 (6), B_SUPP_DELAYED_BURST (3)
    attr_blocks = ["B2_1", "B3_1", "B_SUPP_DELAYED_BURST"]
    t02_r2a_attribution = {
        blk: {
            arm: summarize_block([e for e in t02_eps[arm] if e["block"] == blk])
            for arm in ("R1b", "R2a", "R2")
        }
        for blk in attr_blocks
    }

    # T02.2 Lifecycle B3_3 (6 R1b + 6 R2)
    t02_lifecycle_12: Dict[str, Any] = {}
    for arm in ("R1b", "R2"):
        bs = t02_sums[arm]["block_summaries"]["B3_3"]
        t02_lifecycle_12[arm] = {
            "episodes_stats": summarize_block([e for e in t02_eps[arm] if e["block"] == "B3_3"]),
            "pre_close_unretired_snapshot": bs["pre_close_unretired_snapshot"],
            "post_close_global": bs["ledger"]["global_all_episodes"],
            "post_close_conservation": bs["ledger"]["conservation_check"],
            "os_reconciliation": bs["os_reconciliation"],
        }

    # Cold-start lifecycle cost decomposition (B1_2)
    cold_lc_stats: Dict[str, Any] = {}
    for arm in ("R1b", "R2"):
        colds = t02_colds[arm]
        lcs = [c["ledger_summary"]["runtime_lifecycle"] for c in colds]
        recons = [c["os_reconciliation"] for c in colds]
        cold_lc_stats[arm] = {
            "init_cpu": dist_ns([int(x["runtime_init_cpu_ns"]) for x in lcs]),
            "spawn_cpu": dist_ns([int(x["total_worker_spawn_cpu_ns"]) for x in lcs]),
            "teardown_cpu": dist_ns([int(x["total_worker_teardown_cpu_ns"]) for x in lcs]),
            "lifecycle_total_cpu": dist_ns([int(x["total_worker_lifecycle_cpu_ns"]) for x in lcs]),
            "import_numpy_cpu": dist_ns([int(c["import_numpy_cpu_ns"]) for c in colds]),
            "import_runtime_cpu": dist_ns([int(c["import_runtime_cpu_ns"]) for c in colds]),
            "a02_total_accounted": dist_ns([int(r["a02_total_accounted_cpu_ns"]) for r in recons]),
            "indep_os_total": dist_ns([int(r["indep_block_total_cpu_ns"]) for r in recons]),
        }

    # Independent OS observer fidelity across ALL T02 episodes
    os_obs_fidelity: Dict[str, Any] = {}
    for arm in ("R1b", "R2a", "R2"):
        eps = t02_eps[arm]
        live = [e for e in eps if e["same_live_worker"]]
        cg_abs = [abs(e["indep_cg_diff_ns"]) for e in live if e["indep_cg_diff_ns"] is not None]
        pid_abs = [abs(e["indep_pid_diff_ns"]) for e in live if e["indep_pid_diff_ns"] is not None]
        os_obs_fidelity[arm] = {
            "total_episodes": len(eps),
            "exact_ns_conserved_count": sum(1 for e in eps if e["exact_ns_conserved"]),
            "cgroup_procs_remaining_sum": sum(e["cgroup_procs_remaining"] for e in eps),
            "live_reused_episodes": len(live),
            "live_rusage_children_zero_count": sum(1 for e in live if e["indep_reaped_rusage_ns"] == 0),
            "abs_diff_a02_vs_indep_cgroup": dist_ns(cg_abs),
            "abs_diff_a02_vs_indep_pid_clock": dist_ns(pid_abs),
            "block_reconciliations": {k: v["os_reconciliation"] for k, v in t02_sums[arm]["block_summaries"].items()},
        }

    # ---- Load & Analyze T03 (27 submitted tasks) ----
    t03_rows = load_jsonl(data_dir / "t03_bounded_quantum_27tasks_raw.jsonl")
    t03_sum = json.loads((data_dir / "t03_summary.json").read_text(encoding="utf-8"))
    t03_groups_order = [
        "M-T03-1", "M-T03-1-PLAIN",
        "M-T03-2-C2", "M-T03-2-C2-PLAIN",
        "M-T03-2-C4", "M-T03-2-C4-PLAIN",
        "M-T03-3", "M-T03-4", "R2-AUD-01",
    ]
    t03_by_group: Dict[str, Any] = {}
    for g in t03_groups_order:
        sub = [r for r in t03_rows if r["group"] == g]
        e2e_cpu = [int(r["end_to_end_cpu_ns"]) for r in sub]
        e2e_wall = [int(r["end_to_end_wall_ns"]) for r in sub]
        child_cpu = [int(r["a02_record"]["measured_cpu_ns"]) for r in sub if r["a02_record"] is not None]
        mon_cpu = [int(r["a02_record"]["parent_monitor_cpu_ns"]) for r in sub if r["a02_record"] is not None]
        max_q = [int(r["max_observed_quantum_cpu_ns"]) for r in sub if r["max_observed_quantum_cpu_ns"] is not None]
        work_units = [int(r["effective_work_units"]) for r in sub]
        iters_done = [int(r["effective_iters_completed"]) for r in sub]
        t03_by_group[g] = {
            "submitted": len(sub),
            "admitted": sum(1 for r in sub if r["admitted"]),
            "rejected": sum(1 for r in sub if r["status"] == "ADMISSION_REJECTED"),
            "executed_episodes": sum(1 for r in sub if r["a02_record"] is not None),
            "completed_correct": sum(1 for r in sub if r["status"] == "COMPLETED" and r["output_exact_match"]),
            "coop_early_stopped": sum(1 for r in sub if r["status"] == "COOP_EARLY_STOP"),
            "hard_killed": sum(1 for r in sub if r["hard_killed"]),
            "worker_recycled": sum(1 for r in sub if r["worker_recycled"]),
            "cpu_within_tol_raw_ns": f"{sum(1 for r in sub if r['cpu_within_tol_raw_ns'])}/{len(sub)}",
            "wall_within_tol_raw_ns": f"{sum(1 for r in sub if r['wall_within_tol_raw_ns'])}/{len(sub)}",
            "total_work_units": sum(work_units),
            "work_units_per_task": work_units,
            "effective_iters_per_task": iters_done,
            "end_to_end_cpu": dist_ns(e2e_cpu),
            "child_cpu": dist_ns(child_cpu),
            "monitor_cpu": dist_ns(mon_cpu),
            "end_to_end_wall": dist_ns(e2e_wall),
            "max_observed_quantum_cpu": dist_ns(max_q),
            "episodes": [
                {
                    "episode_id": r["episode_id"],
                    "status": r["status"],
                    "admitted": r["admitted"],
                    "output_exact_match": r["output_exact_match"],
                    "work_units": r["effective_work_units"],
                    "hard_killed": r["hard_killed"],
                    "worker_recycled": r["worker_recycled"],
                    "end_to_end_cpu_ns": r["end_to_end_cpu_ns"],
                    "child_cpu_ns": r["a02_record"]["measured_cpu_ns"] if r["a02_record"] else None,
                    "monitor_cpu_ns": r["a02_record"]["parent_monitor_cpu_ns"] if r["a02_record"] else None,
                    "budget_cpu_ns": r["budget_cpu_ns"],
                    "cpu_excess_ns": int(r["end_to_end_cpu_ns"]) - int(r["budget_cpu_ns"]),
                    "cpu_within_tol": r["cpu_within_tol_raw_ns"],
                    "wall_ns": r["end_to_end_wall_ns"],
                    "termination_reason": r["a02_record"]["termination_reason"] if r["a02_record"] else "ADMISSION_REJECTED",
                    "max_q_ns": r["max_observed_quantum_cpu_ns"],
                }
                for r in sub
            ],
        }

    # Global accounting across all timed batches (planned / submitted / executed / rejected / completed / failed / overrun / aborted / unexecuted)
    all_t02 = t02_eps["R1b"] + t02_eps["R2"] + t02_eps["R2a"]
    accounting = {
        "T02_core_126": {
            "planned": 126, "submitted": 126, "executed_episodes": sum(1 for e in all_t02 if e["in_core_126_denom"]),
            "rejected": 0,
            "normal_completed": sum(1 for e in all_t02 if e["in_core_126_denom"] and e["termination_reason"] == "NORMAL"),
            "hard_killed_aborted": sum(1 for e in all_t02 if e["in_core_126_denom"] and e["hard_killed"]),
            "cpu_overrun_raw_ns": sum(1 for e in all_t02 if e["in_core_126_denom"] and not e["cpu_within_tol"]),
            "wall_overrun_raw_ns": sum(1 for e in all_t02 if e["in_core_126_denom"] and not e["wall_within_tol"]),
            "unexecuted": 0,
        },
        "T02_lifecycle_12": {
            "planned": 12, "submitted": 12, "executed_episodes": sum(1 for e in all_t02 if e["matrix_group"] == "LIFECYCLE_12"),
            "rejected": 0,
            "normal_completed": sum(1 for e in all_t02 if e["matrix_group"] == "LIFECYCLE_12" and e["termination_reason"] == "NORMAL"),
            "runtime_exception": sum(1 for e in all_t02 if e["matrix_group"] == "LIFECYCLE_12" and e["termination_reason"] == "RUNTIME_EXCEPTION"),
            "hard_killed_aborted": sum(1 for e in all_t02 if e["matrix_group"] == "LIFECYCLE_12" and e["hard_killed"]),
            "cpu_overrun_raw_ns": sum(1 for e in all_t02 if e["matrix_group"] == "LIFECYCLE_12" and not e["cpu_within_tol"]),
            "wall_overrun_raw_ns": sum(1 for e in all_t02 if e["matrix_group"] == "LIFECYCLE_12" and not e["wall_within_tol"]),
            "unexecuted": 0,
        },
        "T02_r2a_attribution_21": {
            "planned": 21, "submitted": 21, "executed_episodes": len(t02_eps["R2a"]),
            "rejected": 0,
            "hard_killed_aborted": sum(1 for e in t02_eps["R2a"] if e["hard_killed"]),
            "cpu_overrun_raw_ns": sum(1 for e in t02_eps["R2a"] if not e["cpu_within_tol"]),
            "wall_overrun_raw_ns": sum(1 for e in t02_eps["R2a"] if not e["wall_within_tol"]),
            "unexecuted": 0,
        },
        "T03_bounded_quantum_27": {
            "planned": 27, "submitted": len(t03_rows),
            "executed_episodes": sum(1 for r in t03_rows if r["a02_record"] is not None),
            "rejected": sum(1 for r in t03_rows if r["status"] == "ADMISSION_REJECTED"),
            "completed_correct": sum(1 for r in t03_rows if r["status"] == "COMPLETED" and r["output_exact_match"]),
            "coop_early_stopped": sum(1 for r in t03_rows if r["status"] == "COOP_EARLY_STOP"),
            "hard_killed_aborted": sum(1 for r in t03_rows if r["hard_killed"]),
            "failed_exception": sum(1 for r in t03_rows if r["status"] == "RUNTIME_EXCEPTION"),
            "cpu_overrun_raw_ns": sum(1 for r in t03_rows if not r["cpu_within_tol_raw_ns"]),
            "wall_overrun_raw_ns": sum(1 for r in t03_rows if not r["wall_within_tol_raw_ns"]),
            "unexecuted": 0,
        },
    }

    out = {
        "analysis_version": "G4-R2-A03-01-OfflineAnalysis-v2.0",
        "judging_unit": "RAW_INTEGER_NANOSECONDS",
        "accounting": accounting,
        "t02_core_126": t02_core_summary,
        "t02_r2a_attribution_21": t02_r2a_attribution,
        "t02_lifecycle_12": t02_lifecycle_12,
        "t02_cold_lifecycle_decomposition": cold_lc_stats,
        "os_observer_fidelity": os_obs_fidelity,
        "t03_by_group": t03_by_group,
        "t03_reconciliations": {
            "bqc_os_reconciliation": t03_sum["bqc_os_reconciliation"],
            "plain_os_reconciliation": t03_sum["plain_os_reconciliation"],
            "bqc_controller_summary": {k: v for k, v in t03_sum["bqc_controller_summary"].items() if k != "ledger_global"},
        },
    }
    out_path = data_dir / "g4_r2_independent_analysis.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Human-readable complete summary printout
    print("=== ACCOUNTING ===")
    print(json.dumps(accounting, indent=2))

    print("\n=== T02 CORE 126 (R1b vs R2, RAW INTEGER NS) ===")
    for blk in core_blocks:
        print(f"\n[{blk}]")
        for arm in ("R1b", "R2"):
            b = t02_core_summary[blk][arm]
            print(
                f"  {arm:3s}: n={b['n']:2d} fin_cpu={b['final_cpu_within_tol']:5s} fin_wall={b['final_wall_within_tol']:5s} "
                f"trig_cpu={b['trig_cpu_within_tol']:5s} trig_wall={b['trig_wall_within_tol']:5s} "
                f"comb(med/max)={b['combined_cpu']['median_ms']:.3f}/{b['combined_cpu']['max_ms']:.3f}ms "
                f"mon(med/max)={b['monitor_cpu']['median_ms']:.3f}/{b['monitor_cpu']['max_ms']:.3f}ms "
                f"post_trig_cpu(med/max)={b['post_trig_cpu_tail']['median_ms']}/{b['post_trig_cpu_tail']['max_ms']}ms "
                f"wake_over(med/max)={b['poll_wakeup_overshoot']['median_ms']}/{b['poll_wakeup_overshoot']['max_ms']}ms "
                f"polls={b['poll_iterations']} worst_cpu_exc={b['worst_cpu_episode']['cpu_excess_ns']/1e6:+.4f}ms ({b['worst_cpu_episode']['episode_id']})"
            )

    print("\n=== T02 R2a ATTRIBUTION (21 EPS: R1b vs R2a vs R2) ===")
    for blk in attr_blocks:
        print(f"\n[{blk}]")
        for arm in ("R1b", "R2a", "R2"):
            b = t02_r2a_attribution[blk][arm]
            print(
                f"  {arm:3s}: fin_cpu={b['final_cpu_within_tol']:5s} fin_wall={b['final_wall_within_tol']:5s} "
                f"trig_cpu={b['trig_cpu_within_tol']:5s} trig_wall={b['trig_wall_within_tol']:5s} "
                f"trig_c_exc(med/max)={b['trig_cpu_excess']['median_ms']}/{b['trig_cpu_excess']['max_ms']}ms "
                f"post_c_tail(med/max)={b['post_trig_cpu_tail']['median_ms']}/{b['post_trig_cpu_tail']['max_ms']}ms "
                f"mon(med/max)={b['monitor_cpu']['median_ms']:.3f}/{b['monitor_cpu']['max_ms']:.3f}ms "
                f"worst_cpu_exc={b['worst_cpu_episode']['cpu_excess_ns']/1e6:+.4f}ms worst_wall_exc={b['worst_wall_episode']['wall_excess_ns']/1e6:+.4f}ms "
                f"polls={b['poll_iterations']}"
            )

    print("\n=== T02.2 LIFECYCLE B3_3 (12 EPS) ===")
    for arm in ("R1b", "R2"):
        lc = t02_lifecycle_12[arm]
        print(f"  {arm:3s} pre_close={lc['pre_close_unretired_snapshot']}")
        print(f"  {arm:3s} post_close: comp={lc['post_close_global'].get('lifecycle_completeness_status')} full_valid={lc['post_close_global'].get('full_lifecycle_amortization_valid')} amort_full={lc['post_close_global'].get('amortized_full_lifecycle_cpu_ms_per_episode')}ms all_cons={lc['post_close_conservation']['all_conserved']}")

    print("\n=== OS OBSERVER FIDELITY ===")
    for arm in ("R1b", "R2a", "R2"):
        o = os_obs_fidelity[arm]
        print(f"  {arm:3s}: eps={o['total_episodes']} cons={o['exact_ns_conserved_count']} rem_procs={o['cgroup_procs_remaining_sum']} live={o['live_reused_episodes']} rusage0={o['live_rusage_children_zero_count']} |a02-cg|_ns(med/max)={o['abs_diff_a02_vs_indep_cgroup']['median_ns']}/{o['abs_diff_a02_vs_indep_cgroup']['max_ns']} |a02-pid|_ns(med/max)={o['abs_diff_a02_vs_indep_pid_clock']['median_ns']}/{o['abs_diff_a02_vs_indep_pid_clock']['max_ns']}")

    print("\n=== T03 BOUNDED QUANTUM & COUNTEREXAMPLES (27 SUBMITTED TASKS) ===")
    for g in t03_groups_order:
        tg = t03_by_group[g]
        print(
            f"  {g:18s}: sub={tg['submitted']} adm={tg['admitted']} rej={tg['rejected']} ok={tg['completed_correct']} "
            f"early={tg['coop_early_stopped']} kill={tg['hard_killed']} recyc={tg['worker_recycled']} "
            f"cpu_ok={tg['cpu_within_tol_raw_ns']} wall_ok={tg['wall_within_tol_raw_ns']} "
            f"work={tg['work_units_per_task']} e2e_cpu(med/max)={tg['end_to_end_cpu']['median_ms']}/{tg['end_to_end_cpu']['max_ms']}ms "
            f"child(med)={tg['child_cpu']['median_ms']}ms mon(med)={tg['monitor_cpu']['median_ms']}ms max_q(max)={tg['max_observed_quantum_cpu']['max_ms']}ms"
        )
        for ep in tg["episodes"]:
            if not ep["cpu_within_tol"] or g in ("M-T03-2-C2", "M-T03-2-C4", "M-T03-3", "M-T03-4", "R2-AUD-01"):
                print(f"     -> {ep['episode_id']}: status={ep['status']} work={ep['work_units']} e2e={ep['end_to_end_cpu_ns']/1e6:.4f}ms (child={ep['child_cpu_ns']/1e6 if ep['child_cpu_ns'] is not None else None} mon={ep['monitor_cpu_ns']/1e6 if ep['monitor_cpu_ns'] is not None else None}) exc={ep['cpu_excess_ns']/1e6:+.4f}ms cpu_ok={ep['cpu_within_tol']} max_q={ep['max_q_ns']/1e6 if ep['max_q_ns'] is not None else None}ms reason={ep['termination_reason']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
