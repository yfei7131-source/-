"""PROJECT Ω / G4-A03-01 / Phase B: Independent Offline Statistical Analysis (Pure Read-Only).

Reads ONLY persisted Phase B-01 & Phase B-02 raw JSONLs and JSON receipts.
Zero timed re-execution. Computes exact min / median / p95 / max, worst-case samples,
independent OS observer reconciliation, separated 5-dimension verdicts, and
strictly isolated R1a-vs-BASE and R1b-vs-R1a comparisons.
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional


ARMS = ["BASE", "R1a", "R1b"]
CPU_TOL_MS = 0.20
WALL_TOL_MS = 0.50


def quantile_nearest_rank(vals: List[float], q: float) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, math.ceil(q * len(s)) - 1))
    return float(s[idx])


def summarize_dist(vals: List[float]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0, "min": None, "median": None, "p95": None, "max": None, "mean": None}
    return {
        "n": len(vals),
        "min": round(min(vals), 6),
        "median": round(statistics.median(vals), 6),
        "p95": round(quantile_nearest_rank(vals, 0.95), 6),
        "max": round(max(vals), 6),
        "mean": round(statistics.mean(vals), 6),
    }


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def extract_ep_metrics(row: Dict[str, Any], is_cold_file: bool = False) -> Dict[str, Any]:
    rec = row["a02_record"]
    obs = row["os_observer"]

    if is_cold_file:
        block = "B1_2"
        case_id = f"COLD_cpu{int(row['budget_cpu_ms'])}ms_wall{int(row['budget_wall_ms'])}ms"
        role = "COLD_LIFECYCLE"
        trial = int(row["trial"])
        polls = None
        in_frozen = True
    else:
        block = str(row["block"])
        case_id = str(row["case_id"])
        role = str(row["role"])
        trial = int(row["trial"])
        polls = row.get("poll_iterations")
        in_frozen = bool(row.get("in_frozen_252_denom", True))

    b_cpu = float(rec["budget_cpu_ms"])
    b_wall = float(rec["budget_wall_ms"])
    child_cpu_ms = float(rec["measured_cpu_ns"]) / 1e6
    mon_cpu_ms = float(rec["parent_monitor_cpu_ns"]) / 1e6
    comb_cpu_ms = float(rec["combined_cpu_ns"]) / 1e6
    wall_ms = float(rec["measured_wall_ns"]) / 1e6

    trig_comb_ns = rec.get("trigger_observed_combined_cpu_ns")
    trig_comb_ms = (float(trig_comb_ns) / 1e6) if trig_comb_ns is not None else None
    trig_child_ns = rec.get("trigger_observed_child_cpu_ns")
    trig_child_ms = (float(trig_child_ns) / 1e6) if trig_child_ns is not None else None
    trig_parent_ns = rec.get("trigger_observed_parent_cpu_ns")
    trig_parent_ms = (float(trig_parent_ns) / 1e6) if trig_parent_ns is not None else None
    trig_wall_ns = rec.get("trigger_observed_wall_ns")
    trig_wall_ms = (float(trig_wall_ns) / 1e6) if trig_wall_ns is not None else None

    final_cpu_excess_ms = comb_cpu_ms - b_cpu
    final_wall_excess_ms = wall_ms - b_wall
    final_cpu_within_tol = comb_cpu_ms <= (b_cpu + CPU_TOL_MS)
    final_wall_within_tol = wall_ms <= (b_wall + WALL_TOL_MS)
    trig_cpu_within_tol = (
        (trig_comb_ms <= (b_cpu + CPU_TOL_MS)) if trig_comb_ms is not None else None
    )

    indep_pid_ns = obs.get("indep_live_pid_clock_delta_ns")
    indep_cg_ns = obs.get("indep_cgroup_stat_delta_ns")
    indep_self_ns = obs.get("indep_self_cpu_ns")
    indep_reaped_ns = obs.get("indep_reaped_children_rusage_ns")

    a02_vs_indep_cg_diff_ns = (
        (int(rec["measured_cpu_ns"]) - int(indep_cg_ns))
        if indep_cg_ns is not None
        else None
    )
    a02_vs_indep_pid_diff_ns = (
        (int(rec["measured_cpu_ns"]) - int(indep_pid_ns))
        if indep_pid_ns is not None
        else None
    )

    return {
        "episode_id": rec["episode_id"],
        "block": block,
        "case_id": case_id,
        "role": role,
        "trial": trial,
        "in_frozen_252_denom": in_frozen,
        "max_cpu_ms": b_cpu,
        "max_wall_ms": b_wall,
        "termination_reason": rec["termination_reason"],
        "outcome_class": rec["outcome_class"],
        "hard_killed": bool(rec.get("hard_killed", False)),
        "is_cold_start": bool(rec.get("is_cold_start", False)),
        "worker_reused": bool(rec.get("worker_reused", False)),
        "state_audit_passed": rec.get("state_audit_passed"),
        "state_audit_dirty_reasons": rec.get("state_audit_dirty_reasons", []),
        "child_cpu_ms": round(child_cpu_ms, 6),
        "monitor_cpu_ms": round(mon_cpu_ms, 6),
        "combined_cpu_ms": round(comb_cpu_ms, 6),
        "wall_ms": round(wall_ms, 6),
        "trig_comb_ms": round(trig_comb_ms, 6) if trig_comb_ms is not None else None,
        "trig_child_ms": round(trig_child_ms, 6) if trig_child_ms is not None else None,
        "trig_parent_ms": round(trig_parent_ms, 6) if trig_parent_ms is not None else None,
        "trig_wall_ms": round(trig_wall_ms, 6) if trig_wall_ms is not None else None,
        "termination_latency_ms": rec.get("termination_latency_ms"),
        "final_cpu_excess_ms": round(final_cpu_excess_ms, 6),
        "final_wall_excess_ms": round(final_wall_excess_ms, 6),
        "final_cpu_within_tol": bool(final_cpu_within_tol),
        "final_wall_within_tol": bool(final_wall_within_tol),
        "trig_cpu_within_tol": trig_cpu_within_tol,
        "poll_iterations": polls,
        "peak_rss_bytes": rec.get("peak_rss_bytes"),
        "output_bytes_len": rec.get("output_bytes_len"),
        "output_truncated": rec.get("output_truncated"),
        "same_live_worker": obs.get("same_live_worker"),
        "live_worker_unreaped": obs.get("live_worker_unreaped"),
        "indep_reaped_children_rusage_ns": indep_reaped_ns,
        "indep_live_pid_clock_delta_ns": indep_pid_ns,
        "indep_cgroup_stat_delta_ns": indep_cg_ns,
        "indep_self_cpu_ns": indep_self_ns,
        "a02_vs_indep_cg_diff_ns": a02_vs_indep_cg_diff_ns,
        "a02_vs_indep_pid_diff_ns": a02_vs_indep_pid_diff_ns,
        "exact_ns_conserved": (
            int(rec["combined_cpu_ns"])
            == int(rec["measured_cpu_ns"]) + int(rec["parent_monitor_cpu_ns"])
        ),
        "lifecycle_total_cpu_ms": round(float(rec.get("episode_total_with_lifecycle_cpu_ns", 0)) / 1e6, 6),
    }


def analyze_arm(arm: str, data_dir: Path) -> Dict[str, Any]:
    raw_rows = load_jsonl(data_dir / f"phase_b_{arm}_episodes_raw.jsonl")
    summary_json = json.loads((data_dir / f"phase_b_{arm}_summary.json").read_text(encoding="utf-8"))
    cold_jsons = [
        json.loads((data_dir / f"phase_b_{arm}_cold_{tag}_{i}.json").read_text(encoding="utf-8"))
        for tag in ("c2", "c4")
        for i in range(3)
    ]

    eps_inworker = [extract_ep_metrics(r, is_cold_file=False) for r in raw_rows]
    eps_cold = [extract_ep_metrics(c, is_cold_file=True) for c in cold_jsons]

    frozen_eps = [e for e in eps_inworker if e["in_frozen_252_denom"]] + eps_cold
    supp_eps = [e for e in eps_inworker if not e["in_frozen_252_denom"]]

    assert len(frozen_eps) == 84, f"{arm}: expected 84 frozen episodes, got {len(frozen_eps)}"
    assert len(supp_eps) == 3, f"{arm}: expected 3 supp episodes, got {len(supp_eps)}"

    # Check roles & fixed 28 warm production denominator
    role_counts = {
        r: sum(1 for e in frozen_eps if e["role"] == r)
        for r in sorted({e["role"] for e in frozen_eps})
    }
    warm_prod = [e for e in frozen_eps if e["role"] == "PRODUCTION_BUDGET"]
    assert len(warm_prod) == 28, f"{arm}: expected 28 PRODUCTION_BUDGET, got {len(warm_prod)}"

    blocks_order = ["B1_1", "B1_2", "B1_3", "B2_1", "B2_2", "B3_1", "B3_2", "B3_3", "B_SUPP_DELAYED_BURST"]
    all_eps = frozen_eps + supp_eps
    by_block: Dict[str, Any] = {}
    for b in blocks_order:
        b_eps = [e for e in all_eps if e["block"] == b]
        comb_vals = [e["combined_cpu_ms"] for e in b_eps]
        child_vals = [e["child_cpu_ms"] for e in b_eps]
        mon_vals = [e["monitor_cpu_ms"] for e in b_eps]
        wall_vals = [e["wall_ms"] for e in b_eps]
        cpu_ex_vals = [e["final_cpu_excess_ms"] for e in b_eps]
        wall_ex_vals = [e["final_wall_excess_ms"] for e in b_eps]
        polls_vals = [float(e["poll_iterations"]) for e in b_eps if e["poll_iterations"] is not None]
        trig_vals = [e["trig_comb_ms"] for e in b_eps if e["trig_comb_ms"] is not None]
        term_lat_vals = [float(e["termination_latency_ms"]) for e in b_eps if e["termination_latency_ms"] is not None]

        worst_cpu_ep = max(b_eps, key=lambda x: x["final_cpu_excess_ms"]) if b_eps else None
        worst_wall_ep = max(b_eps, key=lambda x: x["final_wall_excess_ms"]) if b_eps else None

        by_block[b] = {
            "n": len(b_eps),
            "roles": sorted({e["role"] for e in b_eps}),
            "termination_reasons": {
                r: sum(1 for e in b_eps if e["termination_reason"] == r)
                for r in sorted({e["termination_reason"] for e in b_eps})
            },
            "final_cpu_within_tol_count": sum(1 for e in b_eps if e["final_cpu_within_tol"]),
            "final_wall_within_tol_count": sum(1 for e in b_eps if e["final_wall_within_tol"]),
            "combined_cpu_ms": summarize_dist(comb_vals),
            "child_cpu_ms": summarize_dist(child_vals),
            "monitor_cpu_ms": summarize_dist(mon_vals),
            "wall_ms": summarize_dist(wall_vals),
            "final_cpu_excess_ms": summarize_dist(cpu_ex_vals),
            "final_wall_excess_ms": summarize_dist(wall_ex_vals),
            "trig_comb_ms": summarize_dist(trig_vals),
            "termination_latency_ms": summarize_dist(term_lat_vals),
            "poll_iterations": summarize_dist(polls_vals),
            "worst_cpu_episode": {
                "episode_id": worst_cpu_ep["episode_id"],
                "case_id": worst_cpu_ep["case_id"],
                "max_cpu_ms": worst_cpu_ep["max_cpu_ms"],
                "max_wall_ms": worst_cpu_ep["max_wall_ms"],
                "combined_cpu_ms": worst_cpu_ep["combined_cpu_ms"],
                "child_cpu_ms": worst_cpu_ep["child_cpu_ms"],
                "monitor_cpu_ms": worst_cpu_ep["monitor_cpu_ms"],
                "trig_comb_ms": worst_cpu_ep["trig_comb_ms"],
                "final_cpu_excess_ms": worst_cpu_ep["final_cpu_excess_ms"],
                "wall_ms": worst_cpu_ep["wall_ms"],
                "poll_iterations": worst_cpu_ep["poll_iterations"],
                "termination_reason": worst_cpu_ep["termination_reason"],
            } if worst_cpu_ep else None,
            "worst_wall_episode": {
                "episode_id": worst_wall_ep["episode_id"],
                "case_id": worst_wall_ep["case_id"],
                "max_wall_ms": worst_wall_ep["max_wall_ms"],
                "wall_ms": worst_wall_ep["wall_ms"],
                "final_wall_excess_ms": worst_wall_ep["final_wall_excess_ms"],
                "combined_cpu_ms": worst_wall_ep["combined_cpu_ms"],
                "termination_reason": worst_wall_ep["termination_reason"],
            } if worst_wall_ep else None,
        }

    # Cell-level breakdown
    sub_groups: Dict[str, List[Dict[str, Any]]] = {}
    for e in all_eps:
        key = f"{e['block']}|{e['case_id']}|cpu={e['max_cpu_ms']}ms|wall={e['max_wall_ms']}ms"
        sub_groups.setdefault(key, []).append(e)

    by_cell: Dict[str, Any] = {}
    for k, grp in sorted(sub_groups.items()):
        worst = max(grp, key=lambda x: x["final_cpu_excess_ms"])
        by_cell[k] = {
            "n": len(grp),
            "role": grp[0]["role"],
            "reasons": {r: sum(1 for x in grp if x["termination_reason"] == r) for r in sorted({x["termination_reason"] for x in grp})},
            "cpu_within_tol": f"{sum(1 for x in grp if x['final_cpu_within_tol'])}/{len(grp)}",
            "wall_within_tol": f"{sum(1 for x in grp if x['final_wall_within_tol'])}/{len(grp)}",
            "comb_cpu_ms": summarize_dist([x["combined_cpu_ms"] for x in grp]),
            "child_cpu_ms": summarize_dist([x["child_cpu_ms"] for x in grp]),
            "mon_cpu_ms": summarize_dist([x["monitor_cpu_ms"] for x in grp]),
            "wall_ms": summarize_dist([x["wall_ms"] for x in grp]),
            "trig_comb_ms": summarize_dist([x["trig_comb_ms"] for x in grp if x["trig_comb_ms"] is not None]),
            "polls": summarize_dist([float(x["poll_iterations"]) for x in grp if x["poll_iterations"] is not None]),
            "worst_cpu_excess_ms": worst["final_cpu_excess_ms"],
            "worst_ep_id": worst["episode_id"],
        }

    # Warm production fixed-denominator summary (28/arm: B1_1 + B1_3 + B2_1 or exact role check)
    warm_cpu_pass = sum(1 for e in warm_prod if e["final_cpu_within_tol"])
    warm_wall_pass = sum(1 for e in warm_prod if e["final_wall_within_tol"])
    warm_both_pass = sum(1 for e in warm_prod if e["final_cpu_within_tol"] and e["final_wall_within_tol"])
    warm_overruns = [
        {
            "episode_id": e["episode_id"],
            "block": e["block"],
            "case_id": e["case_id"],
            "max_cpu_ms": e["max_cpu_ms"],
            "max_wall_ms": e["max_wall_ms"],
            "combined_cpu_ms": e["combined_cpu_ms"],
            "child_cpu_ms": e["child_cpu_ms"],
            "monitor_cpu_ms": e["monitor_cpu_ms"],
            "trig_comb_ms": e["trig_comb_ms"],
            "final_cpu_excess_ms": e["final_cpu_excess_ms"],
            "wall_ms": e["wall_ms"],
            "final_wall_excess_ms": e["final_wall_excess_ms"],
            "poll_iterations": e["poll_iterations"],
            "termination_reason": e["termination_reason"],
        }
        for e in warm_prod
        if not (e["final_cpu_within_tol"] and e["final_wall_within_tol"])
    ]

    # Independent OS observer live-worker cross-check
    live_eps = [e for e in all_eps if e["same_live_worker"]]
    cg_diffs_us = [abs(e["a02_vs_indep_cg_diff_ns"]) / 1e3 for e in live_eps if e["a02_vs_indep_cg_diff_ns"] is not None]
    pid_diffs_us = [abs(e["a02_vs_indep_pid_diff_ns"]) / 1e3 for e in live_eps if e["a02_vs_indep_pid_diff_ns"] is not None]
    live_rusage_zero_count = sum(1 for e in live_eps if e["indep_reaped_children_rusage_ns"] == 0)

    # Block reconciliations & cold lifecycle costs
    block_recs = {
        bk: bv["os_block_reconciliation"]
        for bk, bv in summary_json.get("block_summaries", {}).items()
    }
    block_ledgers = {
        bk: bv["ledger"]
        for bk, bv in summary_json.get("block_summaries", {}).items()
    }
    cold_recs = [c.get("os_block_reconciliation", {}) for c in cold_jsons]
    cold_lcs = [c.get("ledger_summary", {}).get("runtime_lifecycle", {}) for c in cold_jsons]
    cold_init_cpu_ms = [float(lc.get("runtime_init_cpu_ns", 0)) / 1e6 for lc in cold_lcs]
    cold_init_wall_ms = [float(lc.get("runtime_init_wall_ns", 0)) / 1e6 for lc in cold_lcs]
    cold_spawn_cpu_ms = [float(lc.get("total_worker_spawn_cpu_ns", 0)) / 1e6 for lc in cold_lcs]
    cold_teardown_cpu_ms = [float(lc.get("total_worker_teardown_cpu_ns", 0)) / 1e6 for lc in cold_lcs]
    cold_lifecycle_cpu_ms = [float(lc.get("total_worker_lifecycle_cpu_ns", 0)) / 1e6 for lc in cold_lcs]
    cold_total_a02_ms = [float(br.get("a02_total_accounted_cpu_ns", 0)) / 1e6 for br in cold_recs]
    cold_total_indep_ms = [float(br.get("indep_block_total_cpu_ns", 0)) / 1e6 for br in cold_recs]
    cold_import_numpy_ms = [float(c.get("import_numpy_cpu_ns", 0)) / 1e6 for c in cold_jsons]
    cold_import_rt_ms = [float(c.get("import_runtime_cpu_ns", 0)) / 1e6 for c in cold_jsons]

    residual_cgroups_any = []
    for bk, br in block_recs.items():
        residual_cgroups_any.extend(br.get("residual_worker_cgroups", []))
    for br in cold_recs:
        residual_cgroups_any.extend(br.get("residual_worker_cgroups", []))

    return {
        "arm": arm,
        "provenance": summary_json["provenance"],
        "role_counts_frozen_84": role_counts,
        "counts": {
            "frozen_total": len(frozen_eps),
            "warm_production_denom": len(warm_prod),
            "cold_total": len(eps_cold),
            "supp_delayed_burst": len(supp_eps),
            "grand_total_executed": len(all_eps),
            "exact_ns_conserved_count": sum(1 for e in all_eps if e["exact_ns_conserved"]),
            "residual_cgroups_count": len(residual_cgroups_any),
        },
        "warm_production_summary": {
            "denom": len(warm_prod),
            "final_cpu_within_tol": warm_cpu_pass,
            "final_wall_within_tol": warm_wall_pass,
            "final_both_within_tol": warm_both_pass,
            "overrun_count": len(warm_overruns),
            "overrun_episodes": warm_overruns,
        },
        "indep_os_observer_check": {
            "live_reused_episodes_count": len(live_eps),
            "live_rusage_children_was_zero_count": live_rusage_zero_count,
            "a02_vs_indep_cgroup_abs_diff_us": summarize_dist(cg_diffs_us),
            "a02_vs_indep_pid_clock_abs_diff_us": summarize_dist(pid_diffs_us),
            "block_reconciliations": block_recs,
            "cold_init_cpu_ms": summarize_dist(cold_init_cpu_ms),
            "cold_init_wall_ms": summarize_dist(cold_init_wall_ms),
            "cold_spawn_cpu_ms": summarize_dist(cold_spawn_cpu_ms),
            "cold_teardown_cpu_ms": summarize_dist(cold_teardown_cpu_ms),
            "cold_lifecycle_cpu_ms": summarize_dist(cold_lifecycle_cpu_ms),
            "cold_total_a02_accounted_cpu_ms": summarize_dist(cold_total_a02_ms),
            "cold_total_indep_os_cpu_ms": summarize_dist(cold_total_indep_ms),
            "cold_import_numpy_cpu_ms": summarize_dist(cold_import_numpy_ms),
            "cold_import_runtime_cpu_ms": summarize_dist(cold_import_rt_ms),
        },
        "block_ledgers": block_ledgers,
        "by_block": by_block,
        "by_cell": by_cell,
        "supp_delayed_burst_episodes": supp_eps,
    }


def main() -> int:
    data_dir = Path("/mnt/d/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/g4_a03_01/phase_b/data")
    arm_stats = {arm: analyze_arm(arm, data_dir) for arm in ARMS}
    b01_summary = json.loads((data_dir / "phase_b01_correctness_summary.json").read_text(encoding="utf-8"))

    key_blocks = ["B1_1", "B1_2", "B1_3", "B2_1", "B2_2", "B3_1", "B3_2", "B3_3", "B_SUPP_DELAYED_BURST"]
    cross_arm: Dict[str, Any] = {}
    for b in key_blocks:
        cross_arm[b] = {}
        for arm in ARMS:
            bb = arm_stats[arm]["by_block"][b]
            cross_arm[b][arm] = {
                "n": bb["n"],
                "roles": bb["roles"],
                "cpu_within_tol": f"{bb['final_cpu_within_tol_count']}/{bb['n']}",
                "wall_within_tol": f"{bb['final_wall_within_tol_count']}/{bb['n']}",
                "comb_med_ms": bb["combined_cpu_ms"]["median"],
                "comb_max_ms": bb["combined_cpu_ms"]["max"],
                "mon_med_ms": bb["monitor_cpu_ms"]["median"],
                "mon_max_ms": bb["monitor_cpu_ms"]["max"],
                "wall_med_ms": bb["wall_ms"]["median"],
                "wall_max_ms": bb["wall_ms"]["max"],
                "polls_med": bb["poll_iterations"]["median"],
                "polls_max": bb["poll_iterations"]["max"],
                "worst_cpu_excess_ms": bb["worst_cpu_episode"]["final_cpu_excess_ms"],
                "worst_wall_excess_ms": bb["worst_wall_episode"]["final_wall_excess_ms"],
                "reasons": bb["termination_reasons"],
            }

    out = {
        "analysis_version": "G4-A03-01-PhaseB-IndependentStats-v1",
        "phase_b01_37_counts": {
            arm: {
                "passed": b01_summary["arms_37"][arm]["checks_passed"],
                "total": b01_summary["arms_37"][arm]["checks_total"],
                "failed_ids": b01_summary["arms_37"][arm]["failed_check_ids"],
            }
            for arm in ARMS
        },
        "phase_b01_diff": {
            k: v["counts"] for k, v in b01_summary.get("differentials_37", b01_summary.get("diff_37", {})).items()
        },
        "cross_arm_by_block": cross_arm,
        "arms": arm_stats,
    }
    out_path = data_dir / "phase_b_independent_stats.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")

    print("\n=== ROLE COUNTS & WARM PRODUCTION SUMMARY ===")
    for arm in ARMS:
        print(f"  {arm} roles (frozen 84): {arm_stats[arm]['role_counts_frozen_84']}")
        w = arm_stats[arm]["warm_production_summary"]
        print(f"  {arm}: denom={w['denom']} cpu_within_tol={w['final_cpu_within_tol']}/{w['denom']} wall_within_tol={w['final_wall_within_tol']}/{w['denom']} both={w['final_both_within_tol']}/{w['denom']} overruns={w['overrun_count']}")
        for ov in w["overrun_episodes"]:
            print(f"     OVERRUN: {ov['episode_id']} ({ov['block']} {ov['case_id']} b_cpu={ov['max_cpu_ms']} b_wall={ov['max_wall_ms']}): comb={ov['combined_cpu_ms']:.4f}ms (child={ov['child_cpu_ms']:.4f} + mon={ov['monitor_cpu_ms']:.4f}, trig={ov['trig_comb_ms']}, exc={ov['final_cpu_excess_ms']:+.4f}ms) wall={ov['wall_ms']:.4f}ms (exc={ov['final_wall_excess_ms']:+.4f}ms) polls={ov['poll_iterations']} reason={ov['termination_reason']}")

    print("\n=== CROSS-ARM BY BLOCK ===")
    for b in key_blocks:
        print(f"\n[{b}]")
        for arm in ARMS:
            c = cross_arm[b][arm]
            print(f"  {arm:3s}: n={c['n']:2d} cpu_ok={c['cpu_within_tol']:5s} wall_ok={c['wall_within_tol']:5s} comb(med/max)={c['comb_med_ms']:.3f}/{c['comb_max_ms']:.3f}ms mon(med/max)={c['mon_med_ms']:.3f}/{c['mon_max_ms']:.3f}ms wall(med/max)={c['wall_med_ms']:.3f}/{c['wall_max_ms']:.3f}ms polls(med/max)={c['polls_med']}/{c['polls_max']} worst_exc(cpu/wall)={c['worst_cpu_excess_ms']:+.3f}/{c['worst_wall_excess_ms']:+.3f}ms reasons={c['reasons']}")

    print("\n=== CELL-LEVEL HIGHLIGHTS (B1_1, B1_3, B2_1, B2_2, B3_1, B_SUPP_DELAYED_BURST) ===")
    for cell_k in sorted(arm_stats["BASE"]["by_cell"].keys()):
        if cell_k.startswith(("B1_1|", "B1_3|", "B2_1|", "B2_2|", "B3_1|", "B_SUPP_DELAYED_BURST|")):
            print(f"  CELL {cell_k}:")
            for arm in ARMS:
                cc = arm_stats[arm]["by_cell"][cell_k]
                print(f"    {arm:3s}: cpu={cc['cpu_within_tol']} wall={cc['wall_within_tol']} comb(med/p95/max)={cc['comb_cpu_ms']['median']:.3f}/{cc['comb_cpu_ms']['p95']:.3f}/{cc['comb_cpu_ms']['max']:.3f}ms mon(med/max)={cc['mon_cpu_ms']['median']:.3f}/{cc['mon_cpu_ms']['max']:.3f}ms wall(med/max)={cc['wall_ms']['median']:.3f}/{cc['wall_ms']['max']:.3f}ms polls(med/max)={cc['polls']['median']}/{cc['polls']['max']} worst_exc={cc['worst_cpu_excess_ms']:+.3f}ms reasons={cc['reasons']}")

    print("\n=== INDEPENDENT OS OBSERVER & COLD LIFECYCLE CHECK ===")
    for arm in ARMS:
        obs = arm_stats[arm]["indep_os_observer_check"]
        print(f"  {arm:3s}: live_eps={obs['live_reused_episodes_count']} rusage0={obs['live_rusage_children_was_zero_count']} |a02-cg|_us(med/max)={obs['a02_vs_indep_cgroup_abs_diff_us']['median']}/{obs['a02_vs_indep_cgroup_abs_diff_us']['max']} |a02-pid|_us(med/max)={obs['a02_vs_indep_pid_clock_abs_diff_us']['median']}/{obs['a02_vs_indep_pid_clock_abs_diff_us']['max']}")
        print(f"       cold_init_cpu={obs['cold_init_cpu_ms']['median']}/{obs['cold_init_cpu_ms']['max']}ms cold_spawn={obs['cold_spawn_cpu_ms']['median']}/{obs['cold_spawn_cpu_ms']['max']}ms cold_teardown={obs['cold_teardown_cpu_ms']['median']}/{obs['cold_teardown_cpu_ms']['max']}ms cold_lc_tot={obs['cold_lifecycle_cpu_ms']['median']}/{obs['cold_lifecycle_cpu_ms']['max']}ms cold_a02_tot={obs['cold_total_a02_accounted_cpu_ms']['median']}ms cold_indep_tot={obs['cold_total_indep_os_cpu_ms']['median']}ms numpy_imp={obs['cold_import_numpy_cpu_ms']['median']}ms rt_imp={obs['cold_import_runtime_cpu_ms']['median']}ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
