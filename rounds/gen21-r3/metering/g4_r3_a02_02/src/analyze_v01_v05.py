"""PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: Locked V01–V05 Analysis & A03 Admission Evaluator.

Computes all production metrics strictly on the FULL submission-to-delivery boundary
(`full_production_cpu_ns = combined_cpu_ns + post_delivery_write_cpu_ns`,
`full_production_wall_ns = measured_wall_ns + post_delivery_write_wall_ns`),
separates the 5 cost scopes (A–E), separates Algebraic Ledger Conservation from
Independent OS Reconciliation, and evaluates all 8 Section-8 A03 admission criteria.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.dont_write_bytecode = True

SRC_DIR = Path(__file__).resolve().parent
R302_DIR = SRC_DIR.parent
DATA_DIR = R302_DIR / "data"
LOGS_DIR = R302_DIR / "logs"

CPU_TOL_NS = 200_000
WALL_TOL_NS = 500_000
MAX_CHAIN_RATIO_VS_N0 = 4.0


def stats_block(vals: List[int]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0, "min": None, "median": None, "max": None, "sum": 0}
    return {
        "n": len(vals),
        "min": min(vals),
        "median": int(round(statistics.median(vals))),
        "max": max(vals),
        "sum": sum(vals),
    }


def analyze() -> Dict[str, Any]:
    raw_path = DATA_DIR / "formal_v01_v05_raw.jsonl"
    lc_path = DATA_DIR / "formal_v01_v05_session_lifecycle.json"
    ce_path = DATA_DIR / "counterexample_reproduction_r3_vs_v2.json"

    rows: List[Dict[str, Any]] = [
        json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    sess_doc: Dict[str, Any] = json.loads(lc_path.read_text(encoding="utf-8"))
    ce_doc: Dict[str, Any] = json.loads(ce_path.read_text(encoding="utf-8")) if ce_path.exists() else {}

    lc = sess_doc["lifecycle_summary"]
    ledger = lc["controller_cpu_ledger"]
    events: List[Dict[str, Any]] = lc.get("events", [])
    vouchers: List[Dict[str, Any]] = lc.get("delivery_vouchers", [])
    vouchers_by_ep = {v["episode_id"]: v for v in vouchers}

    # Verify 1-to-1 voucher presence and exact integer consistency
    voucher_all_present = True
    voucher_identity_all_ok = True
    enriched_rows: List[Dict[str, Any]] = []
    for r in rows:
        rr = r["runner_record"]
        ep_id = r["episode_id"]
        v = r.get("delivery_voucher") or vouchers_by_ep.get(ep_id)
        if v is None:
            voucher_all_present = False
            post_cpu = 0
            post_wall = 0
            full_cpu = int(rr["combined_cpu_ns"])
            full_wall = int(rr["measured_wall_ns"])
        else:
            post_cpu = int(v["post_delivery_write_cpu_ns"])
            post_wall = int(v["post_delivery_write_wall_ns"])
            full_cpu = int(v["full_production_cpu_ns"])
            full_wall = int(v["full_production_wall_ns"])
            if full_cpu != int(rr["combined_cpu_ns"]) + post_cpu:
                voucher_identity_all_ok = False
            if full_wall != int(rr["measured_wall_ns"]) + post_wall:
                voucher_identity_all_ok = False

        budget_cpu = int(r["budget_cpu_ns"])
        budget_wall = int(r["budget_wall_ns"])
        obs = r.get("indep_os_obs") or {}
        enriched_rows.append(
            {
                "seq_idx": r["seq_idx"],
                "block": r["block"],
                "episode_id": ep_id,
                "arm": r["arm"],
                "seed": int(r["seed"]),
                "total_iters": int(r["total_iters"]),
                "chain_id": r.get("chain_id"),
                "slice_num": r.get("slice_num"),
                "cross_process_resumed": bool(r.get("cross_process_resumed", False)),
                "status": rr["status"],
                "admitted": bool(rr["admitted"]),
                "hard_killed": bool(rr["hard_killed"]),
                "output_correct": bool(r["output_correct"]),
                "ops_executed": int(rr["ops_executed_this_slice"]),
                "completed_iters": int(rr["completed_iters"]),
                "worker_pid": int(rr["worker_pid"]),
                "is_cold_start": bool(rr["is_cold_start"]),
                "worker_reused": bool(rr["worker_reused"]),
                "budget_cpu_ns": budget_cpu,
                "budget_wall_ns": budget_wall,
                "worker_cg_cpu_ns": int(rr["measured_cpu_ns"]),
                "parent_mon_cpu_ns": int(rr["parent_monitor_cpu_ns"]),
                "pre_delivery_combined_cpu_ns": int(rr["combined_cpu_ns"]),
                "post_delivery_write_cpu_ns": post_cpu,
                "full_production_cpu_ns": full_cpu,
                "pre_delivery_wall_ns": int(rr["measured_wall_ns"]),
                "post_delivery_write_wall_ns": post_wall,
                "full_production_wall_ns": full_wall,
                "caller_submission_to_delivery_wall_ns": obs.get("caller_submission_to_delivery_wall_ns"),
                "full_cpu_excess_ns": full_cpu - budget_cpu,
                "full_wall_excess_ns": full_wall - budget_wall,
                "full_within_cpu_tol": full_cpu <= budget_cpu + CPU_TOL_NS,
                "full_within_wall_tol": full_wall <= budget_wall + WALL_TOL_NS,
                "checkpoint_io_cpu_ns": int(rr.get("checkpoint_io_cpu_ns", 0)),
                "checkpoint_math_verify_cpu_ns": int(rr.get("checkpoint_math_verify_cpu_ns", 0)),
                "attributed_spawn_cpu_ns": int(rr["attributed_spawn_cpu_ns"]),
                "attributed_spawn_wall_ns": int(rr["attributed_spawn_wall_ns"]),
                "attributed_teardown_cpu_ns": int(rr["attributed_teardown_cpu_ns"]),
                "attributed_teardown_wall_ns": int(rr["attributed_teardown_wall_ns"]),
                "worker_cold_start_full_cpu_ns": int(rr["attributed_spawn_cpu_ns"]) + full_cpu + int(rr["attributed_teardown_cpu_ns"]),
                "worker_cold_start_full_wall_ns": int(rr["attributed_spawn_wall_ns"]) + full_wall + int(rr["attributed_teardown_wall_ns"]),
                "trigger_observed_combined_cpu_ns": rr.get("trigger_observed_combined_cpu_ns"),
                "termination_latency_ns": int(rr["termination_latency_ns"]),
                "worker_self_cpu_ns": rr.get("worker_self_cpu_ns"),
                "worker_children_rusage_delta_ns": rr.get("worker_children_rusage_delta_ns"),
                "indep_worker_cg_delta_ns": obs.get("indep_worker_cg_delta_ns"),
                "indep_worker_clock_delta_ns": obs.get("indep_worker_clock_delta_ns"),
                "indep_controller_clock_delta_ns": obs.get("indep_controller_clock_delta_ns"),
                "worker_cg_vs_runner_diff_ns": obs.get("worker_cg_vs_runner_diff_ns"),
                "observer_ipc_calls": obs.get("observer_ipc_calls_during_episode"),
            }
        )

    # --- Scope (A): Warm Single-Task Production Costs ---
    v01_n0 = [x for x in enriched_rows if x["block"] == "V01" and x["arm"] == "N0"]
    v01_n1 = [x for x in enriched_rows if x["block"] == "V01" and x["arm"] == "N1"]
    v02_n0 = [x for x in enriched_rows if x["block"] == "V02" and x["arm"] == "N0"]
    v02_n1 = [x for x in enriched_rows if x["block"] == "V02" and x["arm"] == "N1"]
    v03_n1 = [x for x in enriched_rows if x["block"] == "V03"]
    v04_n0 = [x for x in enriched_rows if x["block"] == "V04"]
    v05_all = [x for x in enriched_rows if x["block"] == "V05"]
    v05_n0 = [x for x in v05_all if x["arm"] == "N0"]
    v05_n1 = [x for x in v05_all if x["arm"] == "N1"]

    all_n1_warm = v01_n1 + v02_n1 + v03_n1
    all_n1_warm_cpu_ok = all(x["full_within_cpu_tol"] for x in all_n1_warm)
    all_n1_warm_wall_ok = all(x["full_within_wall_tol"] for x in all_n1_warm)
    all_n1_warm_no_hk = all(not x["hard_killed"] for x in all_n1_warm)
    n1_warm_violations = [
        {
            "episode_id": x["episode_id"],
            "full_cpu_ns": x["full_production_cpu_ns"],
            "budget_cpu_ns": x["budget_cpu_ns"],
            "full_cpu_excess_ns": x["full_cpu_excess_ns"],
            "full_wall_ns": x["full_production_wall_ns"],
            "budget_wall_ns": x["budget_wall_ns"],
            "full_wall_excess_ns": x["full_wall_excess_ns"],
            "hard_killed": x["hard_killed"],
        }
        for x in all_n1_warm
        if (not x["full_within_cpu_tol"]) or (not x["full_within_wall_tol"]) or x["hard_killed"]
    ]

    # N0 hard-kill summary in V02
    v02_n0_hk_table = []
    for x in v02_n0:
        trig = x["trigger_observed_combined_cpu_ns"]
        post_trig_pre_deliv = (x["pre_delivery_combined_cpu_ns"] - trig) if trig is not None else None
        post_trig_full = (x["full_production_cpu_ns"] - trig) if trig is not None else None
        v02_n0_hk_table.append(
            {
                "episode_id": x["episode_id"],
                "budget_cpu_ns": x["budget_cpu_ns"],
                "hard_killed": x["hard_killed"],
                "trigger_observed_combined_cpu_ns": trig,
                "trigger_error_ns": (trig - x["budget_cpu_ns"]) if trig is not None else None,
                "post_trigger_pre_delivery_cpu_ns": post_trig_pre_deliv,
                "post_trigger_full_prod_cpu_ns": post_trig_full,
                "full_production_cpu_ns": x["full_production_cpu_ns"],
                "full_cpu_excess_ns": x["full_cpu_excess_ns"],
                "wall_termination_latency_ns": x["termination_latency_ns"],
                "worker_self_cpu_is_null": x["worker_self_cpu_ns"] is None,
                "worker_children_rusage_is_null": x["worker_children_rusage_delta_ns"] is None,
            }
        )

    # --- Scope (B): Worker Cold-Start Cost (V05 — explicitly NOT whole-system cold start!) ---
    scope_b_worker_cold_start = {
        "scope_definition": (
            "Worker cold-start cost ONLY (spawn worker cgroup + execute + delivery + retire worker). "
            "Explicitly excludes controller startup & D-Bus delegation init; NEVER labeled whole-system cold start."
        ),
        "N0_worker_cold_start_full_cpu_ns": stats_block([x["worker_cold_start_full_cpu_ns"] for x in v05_n0]),
        "N1_worker_cold_start_full_cpu_ns": stats_block([x["worker_cold_start_full_cpu_ns"] for x in v05_n1]),
        "N0_worker_cold_start_full_wall_ns": stats_block([x["worker_cold_start_full_wall_ns"] for x in v05_n0]),
        "N1_worker_cold_start_full_wall_ns": stats_block([x["worker_cold_start_full_wall_ns"] for x in v05_n1]),
        "v05_all_completed_correctly": all(x["output_correct"] for x in v05_all),
        "v05_all_full_episode_within_budget_tol": all(
            x["full_within_cpu_tol"] and x["full_within_wall_tol"] for x in v05_all
        ),
        "v05_records": [
            {
                "episode_id": x["episode_id"],
                "arm": x["arm"],
                "attributed_spawn_cpu_ns": x["attributed_spawn_cpu_ns"],
                "full_production_cpu_ns": x["full_production_cpu_ns"],
                "attributed_teardown_cpu_ns": x["attributed_teardown_cpu_ns"],
                "worker_cold_start_full_cpu_ns": x["worker_cold_start_full_cpu_ns"],
                "worker_cold_start_full_wall_ns": x["worker_cold_start_full_wall_ns"],
                "output_correct": x["output_correct"],
            }
            for x in v05_all
        ],
    }

    # --- Scope (C): Full Session Accounting & Algebraic vs OS Reconciliation ---
    sum_ep_worker_cg = sum(x["worker_cg_cpu_ns"] for x in enriched_rows)
    sum_ep_parent_mon = sum(x["parent_mon_cpu_ns"] for x in enriched_rows)
    sum_ep_post_deliv = sum(x["post_delivery_write_cpu_ns"] for x in enriched_rows)
    sum_ep_full_prod = sum(x["full_production_cpu_ns"] for x in enriched_rows)

    events_by_owner: Dict[str, int] = {}
    for ev in events:
        tag = str(ev.get("owner_tag", "SHARED_POOL"))
        events_by_owner[tag] = events_by_owner.get(tag, 0) + int(ev["total_cpu_ns"])
    sum_all_lc_events_total = sum(int(ev["total_cpu_ns"]) for ev in events)
    sum_all_lc_events_parent = sum(int(ev["parent_cpu_ns"]) for ev in events)

    runtime_init_total = int(lc["runtime_init_cpu_ns"])
    non_ep_cmd_cpu = int(ledger["non_episode_cmd_sum_ns"])
    dbus_init_cpu = int(sess_doc["dbus_init_cpu_ns"])
    dbus_init_wall = int(sess_doc["dbus_init_wall_ns"])
    wait4_tree_cpu = int(sess_doc["wait4_controller_tree_cpu_ns"])

    # Exact algebraic sum of controller+worker tree CPU (zero double-counting!)
    # Note: lc["total_worker_lifecycle_cpu_ns"] == runtime_init_total + sum_all_lc_events_total
    lc_identity_ok = (int(lc["total_worker_lifecycle_cpu_ns"]) == runtime_init_total + sum_all_lc_events_total)
    owner_partition_ok = (sum(events_by_owner.values()) == sum_all_lc_events_total)
    full_accounted_controller_tree_cpu_ns = (
        sum_ep_full_prod + runtime_init_total + sum_all_lc_events_total + non_ep_cmd_cpu
    )
    full_session_with_dbus_cpu_ns = full_accounted_controller_tree_cpu_ns + dbus_init_cpu
    wait4_minus_accounted_ns = wait4_tree_cpu - full_accounted_controller_tree_cpu_ns
    wait4_minus_accounted_pct = (wait4_minus_accounted_ns / wait4_tree_cpu) * 100.0 if wait4_tree_cpu > 0 else 0.0

    # Independent per-episode OS consistency checks (zero observer INFO contamination!)
    live_cg_diffs = [
        x["worker_cg_vs_runner_diff_ns"]
        for x in enriched_rows
        if x["worker_cg_vs_runner_diff_ns"] is not None
    ]
    live_ctrl_diffs = [
        x["indep_controller_clock_delta_ns"] - (x["parent_mon_cpu_ns"] + x["post_delivery_write_cpu_ns"])
        for x in enriched_rows
        if x["indep_controller_clock_delta_ns"] is not None
    ]
    max_abs_live_cg_diff = max((abs(d) for d in live_cg_diffs), default=None)
    max_abs_live_ctrl_diff = max((abs(d) for d in live_ctrl_diffs), default=None)
    all_zero_observer_ipc = all(x["observer_ipc_calls"] == 0 for x in enriched_rows)

    # --- Scope (D): Cross-Checkpoint Chain Full Cumulative Cost ---
    n0_ref_full_by_seed = {x["seed"]: x["full_production_cpu_ns"] for x in v04_n0}
    n0_ref_pre_by_seed = {x["seed"]: x["pre_delivery_combined_cpu_ns"] for x in v04_n0}

    shared_pool_events_cpu = events_by_owner.get("SHARED_POOL", 0)
    shared_pool_total_overhead_cpu_ns = (
        runtime_init_total + dbus_init_cpu + non_ep_cmd_cpu + shared_pool_events_cpu
    )
    shared_pool_episodes_count = len([x for x in enriched_rows if x["block"] != "V05"])
    per_shared_ep_amort_cpu_ns = (
        shared_pool_total_overhead_cpu_ns / shared_pool_episodes_count
        if shared_pool_episodes_count > 0
        else 0.0
    )

    chain_ids = ("CHAIN_2ms_s101", "CHAIN_2ms_s102", "CHAIN_4ms_s101", "CHAIN_4ms_s102")
    chains_report: List[Dict[str, Any]] = []
    for cid in chain_ids:
        slices = [x for x in enriched_rows if x["chain_id"] == cid]
        slices.sort(key=lambda z: z["slice_num"] or 0)
        seed = slices[0]["seed"]
        n0_ref_full = n0_ref_full_by_seed[seed]
        n0_ref_pre = n0_ref_pre_by_seed[seed]

        slices_pre_sum = sum(x["pre_delivery_combined_cpu_ns"] for x in slices)
        slices_full_sum = sum(x["full_production_cpu_ns"] for x in slices)
        slices_full_wall_sum = sum(x["full_production_wall_ns"] for x in slices)
        slices_ckpt_io_sum = sum(x["checkpoint_io_cpu_ns"] for x in slices)
        slices_ckpt_mv_sum = sum(x["checkpoint_math_verify_cpu_ns"] for x in slices)
        slices_ops_sum = sum(x["ops_executed"] for x in slices)

        excl_lc_cpu = events_by_owner.get(cid, 0)
        excl_lc_wall = sum(int(ev["wall_ns"]) for ev in events if ev.get("owner_tag") == cid)
        full_exclusive_cpu = slices_full_sum + excl_lc_cpu
        full_exclusive_wall = slices_full_wall_sum + excl_lc_wall
        shared_amort_cpu = int(round(len(slices) * per_shared_ep_amort_cpu_ns))
        full_amortized_cpu = full_exclusive_cpu + shared_amort_cpu

        swap_info = (sess_doc.get("chain_cross_process_swaps") or {}).get(cid)
        completed_ok = bool(slices) and slices[-1]["status"] == "COMPLETED" and slices[-1]["output_correct"]
        all_slices_within_tol = all(x["full_within_cpu_tol"] and x["full_within_wall_tol"] and (not x["hard_killed"]) for x in slices)

        chains_report.append(
            {
                "chain_id": cid,
                "seed": seed,
                "budget_cpu_ns": slices[0]["budget_cpu_ns"],
                "slices_count": len(slices),
                "completed_correctly": completed_ok,
                "total_ops_executed": slices_ops_sum,
                "ops_exact_match_6_4M": slices_ops_sum == 6_400_000,
                "all_slices_within_full_tol": all_slices_within_tol,
                "cross_process_swap": swap_info,
                "n0_v04_ref_full_prod_cpu_ns": n0_ref_full,
                "n0_v04_ref_pre_delivery_cpu_ns": n0_ref_pre,
                "slices_only_pre_delivery_cpu_ns": slices_pre_sum,
                "slices_only_full_prod_cpu_ns": slices_full_sum,
                "exclusive_lifecycle_cpu_ns": excl_lc_cpu,
                "exclusive_lifecycle_wall_ns": excl_lc_wall,
                "full_exclusive_chain_cpu_ns": full_exclusive_cpu,
                "full_exclusive_chain_wall_ns": full_exclusive_wall,
                "prereg_shared_pool_amort_cpu_ns": shared_amort_cpu,
                "full_amortized_chain_cpu_ns": full_amortized_cpu,
                "checkpoint_io_cpu_sum_ns": slices_ckpt_io_sum,
                "checkpoint_math_verify_cpu_sum_ns": slices_ckpt_mv_sum,
                "ratio_slices_only_vs_n0_full": round(slices_full_sum / n0_ref_full, 4),
                "ratio_full_exclusive_vs_n0_full": round(full_exclusive_cpu / n0_ref_full, 4),
                "ratio_full_amortized_vs_n0_full": round(full_amortized_cpu / n0_ref_full, 4),
                "passes_4x_full_exclusive": (full_exclusive_cpu / n0_ref_full) <= MAX_CHAIN_RATIO_VS_N0,
                "passes_4x_full_amortized": (full_amortized_cpu / n0_ref_full) <= MAX_CHAIN_RATIO_VS_N0,
            }
        )

    # --- Evaluate all 8 Section-8 A03 Admission Criteria ---
    det_t01_ok = bool((ce_doc.get("v2_closures") or {}).get("T01_checkpoint_counterexamples"))
    det_t03_ok = bool(((ce_doc.get("v2_closures") or {}).get("T03_strict_parameter_validation") or {}).get("all_rejected_zero_worker_spawn"))
    cross_proc_2ms_ok = any(
        c["chain_id"].startswith("CHAIN_2ms_") and (c["cross_process_swap"] or {}).get("distinct_os_process") and c["completed_correctly"]
        for c in chains_report
    )
    cross_proc_4ms_ok = any(
        c["chain_id"].startswith("CHAIN_4ms_") and (c["cross_process_swap"] or {}).get("distinct_os_process") and c["completed_correctly"]
        for c in chains_report
    )

    c1_t01 = det_t01_ok and all(c["completed_correctly"] and c["ops_exact_match_6_4M"] for c in chains_report) and cross_proc_2ms_ok and cross_proc_4ms_ok
    c2_t03 = det_t03_ok and bool(sess_doc.get("formal_mode", False))
    c3_t02_ledger = (
        voucher_all_present
        and voucher_identity_all_ok
        and lc_identity_ok
        and owner_partition_ok
        and bool(lc["worker_lifetime_conservation_all_ok"])
        and int(lc["unretired_workers_count"]) == 0
        and abs(int(ledger["unattributed_before_summary_print_ns"])) <= 200_000
        and abs(wait4_minus_accounted_pct) <= 5.0
        and all_zero_observer_ipc
    )
    c4_n1_full_budget = all_n1_warm_cpu_ok and all_n1_warm_wall_ok and all_n1_warm_no_hk and all(x["output_correct"] for x in v01_n1)
    c5_chains = (
        len(chains_report) == 4
        and all(c["completed_correctly"] and c["all_slices_within_full_tol"] for c in chains_report)
        and all(c["passes_4x_full_exclusive"] and c["passes_4x_full_amortized"] for c in chains_report)
    )
    c6_cleanup = (
        int(sess_doc["residual_cgroups_after_close"]) == 0
        and int(lc["unretired_workers_count"]) == 0
        and all(x["worker_self_cpu_is_null"] and x["worker_children_rusage_is_null"] for x in v02_n0_hk_table)
    )
    c7_t04_erratum = (DATA_DIR / "t04_r3_historical_erratum.json").exists()
    c8_prereg_and_cap = len(rows) <= 42 and all(c["slices_count"] <= 6 for c in chains_report)

    admission_criteria = {
        "1_T01_checkpoint_semantic_provenance_and_cross_process": c1_t01,
        "2_T03_strict_parameter_validation_and_formal_mode": c2_t03,
        "3_T02_complete_ledger_and_os_reconciliation": c3_t02_ledger,
        "4_N1_full_production_budget_compliance": c4_n1_full_budget,
        "5_chains_full_exclusive_and_amortized_within_4x": c5_chains,
        "6_zero_residual_and_no_zero_fill": c6_cleanup,
        "7_T04_historical_erratum_recorded": c7_t04_erratum,
        "8_prereg_locked_within_42_cap": c8_prereg_and_cap,
    }
    all_8_pass = all(admission_criteria.values())
    recommendation = "CANDIDATE_FOR_INDEPENDENT_VALIDATION" if all_8_pass else "PARTIAL_RESEARCH_VALUE"

    analysis: Dict[str, Any] = {
        "schema": "g4_r3_a02_02_formal_analysis_v1",
        "total_formal_submissions": len(rows),
        "submissions_by_block": {
            b: len([x for x in enriched_rows if x["block"] == b])
            for b in ("V01", "V02", "V03", "V04", "V05")
        },
        "scope_A_warm_single_task": {
            "V01_N0_full_cpu_ns": stats_block([x["full_production_cpu_ns"] for x in v01_n0]),
            "V01_N1_full_cpu_ns": stats_block([x["full_production_cpu_ns"] for x in v01_n1]),
            "V01_N0_full_wall_ns": stats_block([x["full_production_wall_ns"] for x in v01_n0]),
            "V01_N1_full_wall_ns": stats_block([x["full_production_wall_ns"] for x in v01_n1]),
            "V01_N0_caller_e2e_wall_ns": stats_block([x["caller_submission_to_delivery_wall_ns"] for x in v01_n0 if x["caller_submission_to_delivery_wall_ns"] is not None]),
            "V01_N1_caller_e2e_wall_ns": stats_block([x["caller_submission_to_delivery_wall_ns"] for x in v01_n1 if x["caller_submission_to_delivery_wall_ns"] is not None]),
            "V01_all_output_correct": all(x["output_correct"] for x in (v01_n0 + v01_n1)),
            "V02_N1_full_cpu_ns": stats_block([x["full_production_cpu_ns"] for x in v02_n1]),
            "V03_N1_full_cpu_ns": stats_block([x["full_production_cpu_ns"] for x in v03_n1]),
            "V04_N0_ref_full_cpu_ns": stats_block([x["full_production_cpu_ns"] for x in v04_n0]),
            "V04_N0_ref_all_correct": all(x["output_correct"] for x in v04_n0),
            "post_delivery_write_cpu_ns_all_episodes": stats_block([x["post_delivery_write_cpu_ns"] for x in enriched_rows]),
            "post_delivery_write_wall_ns_all_episodes": stats_block([x["post_delivery_write_wall_ns"] for x in enriched_rows]),
            "all_N1_warm_slices_count": len(all_n1_warm),
            "all_N1_warm_full_cpu_within_tol": all_n1_warm_cpu_ok,
            "all_N1_warm_full_wall_within_tol": all_n1_warm_wall_ok,
            "all_N1_warm_zero_hard_kills": all_n1_warm_no_hk,
            "N1_warm_max_full_cpu_excess_ns": max((x["full_cpu_excess_ns"] for x in all_n1_warm), default=None),
            "N1_warm_max_full_wall_excess_ns": max((x["full_wall_excess_ns"] for x in all_n1_warm), default=None),
            "N1_warm_violations": n1_warm_violations,
            "V02_N0_hard_kills": v02_n0_hk_table,
        },
        "scope_B_worker_cold_start": scope_b_worker_cold_start,
        "scope_C_session_full_and_reconciliation": {
            "clock_resolutions": sess_doc["clock_resolutions"],
            "algebraic_conservation": {
                "delivery_vouchers_all_present": voucher_all_present,
                "delivery_voucher_identity_all_ok": voucher_identity_all_ok,
                "worker_lifetime_conservation_all_ok": bool(lc["worker_lifetime_conservation_all_ok"]),
                "unretired_workers_count": int(lc["unretired_workers_count"]),
                "lifecycle_total_identity_ok": lc_identity_ok,
                "owner_tag_partition_exact_ok": owner_partition_ok,
                "controller_pre_main_startup_cpu_ns": int(lc["controller_pre_main_startup_cpu_ns"]),
                "controller_init_cpu_ns": int(lc["controller_init_cpu_ns"]),
                "runtime_init_total_cpu_ns": runtime_init_total,
                "sum_episode_worker_cg_cpu_ns": sum_ep_worker_cg,
                "sum_episode_parent_mon_cpu_ns": sum_ep_parent_mon,
                "sum_episode_post_delivery_cpu_ns": sum_ep_post_deliv,
                "sum_episode_full_production_cpu_ns": sum_ep_full_prod,
                "sum_lifecycle_events_total_cpu_ns": sum_all_lc_events_total,
                "sum_lifecycle_events_parent_cpu_ns": sum_all_lc_events_parent,
                "non_episode_cmd_cpu_ns": non_ep_cmd_cpu,
                "lifecycle_by_owner_tag_ns": events_by_owner,
                "controller_proc_clock_at_summary_ns": int(ledger["proc_clock_at_summary_ns"]),
                "controller_accounted_sum_ns": int(ledger["accounted_sum_ns"]),
                "controller_unattributed_before_summary_print_ns": int(ledger["unattributed_before_summary_print_ns"]),
                "full_accounted_controller_tree_cpu_ns": full_accounted_controller_tree_cpu_ns,
                "dbus_init_cpu_ns_outside_controller_tree": dbus_init_cpu,
                "dbus_init_wall_ns_outside_controller_tree": dbus_init_wall,
                "full_session_with_dbus_cpu_ns": full_session_with_dbus_cpu_ns,
                "session_controller_lifetime_wall_ns": sess_doc["session_controller_lifetime_wall_ns"],
                "session_full_external_wall_ns": sess_doc["session_full_external_wall_ns"],
            },
            "independent_os_reconciliation": {
                "wait4_controller_tree_cpu_ns": wait4_tree_cpu,
                "full_accounted_controller_tree_cpu_ns": full_accounted_controller_tree_cpu_ns,
                "wait4_minus_accounted_ns": wait4_minus_accounted_ns,
                "wait4_minus_accounted_pct": round(wait4_minus_accounted_pct, 4),
                "max_abs_worker_lifetime_cg_vs_wait4_diff_ns": lc.get("max_abs_lifetime_cg_vs_wait4_diff_ns"),
                "live_worker_cg_samples": len(live_cg_diffs),
                "live_worker_cg_max_abs_diff_ns": max_abs_live_cg_diff,
                "live_controller_clock_samples": len(live_ctrl_diffs),
                "live_controller_clock_diff_stats_ns": stats_block(live_ctrl_diffs),
                "live_controller_clock_max_abs_diff_ns": max_abs_live_ctrl_diff,
                "observer_ipc_zero_across_all_episodes": all_zero_observer_ipc,
                "residual_cgroups_after_close": int(sess_doc["residual_cgroups_after_close"]),
            },
        },
        "scope_D_checkpoint_chains": {
            "shared_pool_amortization_formula": (
                "shared_pool_overhead = runtime_init_cpu_ns + dbus_init_cpu_ns + non_episode_cmd_cpu_ns "
                "+ sum(SHARED_POOL lifecycle events); per_episode = shared_pool_overhead / shared_pool_episodes_count "
                "(V05 cold-start episodes excluded because they pay exclusive COLD_* lifecycle)."
            ),
            "shared_pool_total_overhead_cpu_ns": shared_pool_total_overhead_cpu_ns,
            "shared_pool_episodes_count": shared_pool_episodes_count,
            "per_shared_episode_amort_cpu_ns": round(per_shared_ep_amort_cpu_ns, 2),
            "chains": chains_report,
        },
        "scope_E_pure_research_observer": sess_doc["independent_observer"],
        "a03_admission_criteria": admission_criteria,
        "all_8_criteria_pass": all_8_pass,
        "recommendation": recommendation,
        "enriched_episodes": enriched_rows,
    }

    out_json = DATA_DIR / "formal_v01_v05_analysis.json"
    out_log = LOGS_DIR / "formal_v01_v05_analysis.log"
    out_json.write_text(json.dumps(analysis, indent=2) + "\n", encoding="utf-8")

    lines = [
        "=== PROJECT OMEGA G4-R3-A02-02 — V01-V05 FORMAL ANALYSIS SUMMARY ===",
        f"Submissions: {len(rows)}/42  by_block={analysis['submissions_by_block']}",
        f"Recommendation: {recommendation}  (all_8_pass={all_8_pass})",
        "",
        "--- Scope (A) Warm Single-Task (FULL Production Boundary) ---",
        f"V01 short N0 full_cpu: {analysis['scope_A_warm_single_task']['V01_N0_full_cpu_ns']}",
        f"V01 short N1 full_cpu: {analysis['scope_A_warm_single_task']['V01_N1_full_cpu_ns']}",
        f"All N1 warm slices ({len(all_n1_warm)}): cpu_tol_ok={all_n1_warm_cpu_ok}, wall_tol_ok={all_n1_warm_wall_ok}, "
        f"zero_hk={all_n1_warm_no_hk}, max_full_cpu_excess={analysis['scope_A_warm_single_task']['N1_warm_max_full_cpu_excess_ns']} ns",
        f"Post-delivery write CPU across all {len(rows)} eps: {analysis['scope_A_warm_single_task']['post_delivery_write_cpu_ns_all_episodes']}",
        "",
        "--- Scope (B) Worker Cold-Start (V05, NOT whole-system) ---",
        f"V05 N0 worker_cold_full_cpu: {scope_b_worker_cold_start['N0_worker_cold_start_full_cpu_ns']}",
        f"V05 N1 worker_cold_full_cpu: {scope_b_worker_cold_start['N1_worker_cold_start_full_cpu_ns']}",
        "",
        "--- Scope (C) Full Session & OS Reconciliation ---",
        f"Controller unattributed before summary print: {ledger['unattributed_before_summary_print_ns']} ns",
        f"Full accounted controller tree CPU: {full_accounted_controller_tree_cpu_ns:,} ns",
        f"Independent wait4 controller tree CPU: {wait4_tree_cpu:,} ns",
        f"wait4 - full_accounted: {wait4_minus_accounted_ns:+,} ns ({wait4_minus_accounted_pct:+.4f}%)",
        f"D-Bus init CPU (outside controller tree): {dbus_init_cpu:,} ns; Full session w/ D-Bus: {full_session_with_dbus_cpu_ns:,} ns",
        f"Live worker cg max abs diff: {max_abs_live_cg_diff} ns; Live ctrl clock max abs diff: {max_abs_live_ctrl_diff} ns",
        "",
        "--- Scope (D) Cross-Checkpoint Chains (FULL Production + Exclusive + Amortized) ---",
    ]
    for c in chains_report:
        sw = c["cross_process_swap"]
        sw_s = f"CROSS_PID({sw['worker_pid_before_swap']}->{sw['worker_pid_after_swap']})" if sw else "SAME_WORKER"
        lines.append(
            f"  {c['chain_id']} [{sw_s}] slices={c['slices_count']} ok={c['completed_correctly']} "
            f"slices_full={c['slices_only_full_prod_cpu_ns']:,} ({c['ratio_slices_only_vs_n0_full']:.3f}x) "
            f"excl_lc={c['exclusive_lifecycle_cpu_ns']:,} full_excl={c['full_exclusive_chain_cpu_ns']:,} "
            f"({c['ratio_full_exclusive_vs_n0_full']:.3f}x) full_amort={c['full_amortized_chain_cpu_ns']:,} "
            f"({c['ratio_full_amortized_vs_n0_full']:.3f}x)"
        )
    lines.extend(["", "--- Section-8 A03 Admission Criteria ---"])
    for k, v in admission_criteria.items():
        lines.append(f"  {k}: {'PASS' if v else 'FAIL'}")
    out_log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return analysis


if __name__ == "__main__":
    res = analyze()
    print(f"Analysis complete: recommendation={res['recommendation']} all_8_pass={res['all_8_criteria_pass']}")
