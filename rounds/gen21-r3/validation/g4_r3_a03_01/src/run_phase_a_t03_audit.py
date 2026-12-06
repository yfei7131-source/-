"""PROJECT Ω — G4-R3-A03-01 V1.0: Phase A T03 Independent Data Recomputation & Theoretical Model Audit.

Strictly zero reuse of A02's `analyze_v01_v05.py` or `audit_r3_history_t04.py`.
Independently reads locked raw blobs directly via `git show` (verified against `DEPENDENCY_LOCK.json`)
and recomputes from first principles:
  1. All 31 records in `formal_v01_v05_raw.jsonl` (block, arm, full CPU/wall, tolerance excess, caller e2e wall,
     live OS observer discrepancies per episode — explicitly separating warm vs cold controller clock diffs!).
  2. All 18 completed outputs bit-exact against A03's independent mod-2^32 LCG oracle.
  3. All 9 binary 64-byte checkpoints (FNV-1a, affine LCG state, provenance_tag != 0, monotonicity, AND
     exact R3-V2-AUD-02 gap between `reported_cum_cpu_ns` and cumulative external `full_production_cpu_ns`).
  4. All 11 worker lifecycles in `formal_v01_v05_session_lifecycle.json` (spawn/retire/kill counts,
     per-worker lifetime cgroup conservation, cg+precg vs wait4 max diff).
  5. Exact `90,010 ns` session unassigned delta reconciliation (`wait4 - accounted_tree`) + breakdown.
  6. All 4 recovery chains under BOTH A02's asymmetric amortized ratio (`chain_amort / N0_unamort`) AND
     A03's fair same-boundary amortized ratio (`chain_amort / (N0_full + 1 * shared_pool_per_ep)`).
  7. Direct independent re-audit of `R3-01`'s 62-record `formal_e01_e08_raw.jsonl` against `t04_r3_historical_erratum.json`.
  8. Quantitative audit of the mathematical resource model:
       H >= S(H) - eps,   H >= 0,   B - H - M_fixed(H) > 0
     substituting empirical measurements and formalizing applicable conditions vs non-guarantees.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

SRC_DIR = Path(__file__).resolve().parent
VAL_DIR = SRC_DIR.parent
DATA_DIR = VAL_DIR / "data"

sys.path.insert(0, str(SRC_DIR))
from g4_r3_adapter import (  # noqa: E402
    CKPT_MAGIC,
    CKPT_SCHEMA_V2,
    LCG_ALGO_V1,
    TASK_LCG_V1,
    a03_decode_ckpt_v2,
    a03_lcg_affine,
    a03_lcg_expected_output,
    git_show_bytes,
    load_dependency_lock,
    verify_all_locked_dependencies,
)

CPU_TOL_NS = 200_000
WALL_TOL_NS = 500_000


def _stats(vals: List[int]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0}
    s = sorted(vals)
    return {
        "n": len(s),
        "min": s[0],
        "median": int(round(statistics.median(s))),
        "max": s[-1],
        "sum": sum(s),
    }


def _load_locked_text(lock: Dict[str, Any], key: str) -> str:
    spec = lock["locked_files"][key]
    return git_show_bytes(spec["commit"], spec["rel_path"]).decode("utf-8")


def audit_r3_v2_raw_and_lifecycle(lock: Dict[str, Any]) -> Dict[str, Any]:
    raw_lines = [ln for ln in _load_locked_text(lock, "R3_V2_RAW_JSONL").splitlines() if ln.strip()]
    records = [json.loads(ln) for ln in raw_lines]
    lifecycle_doc = json.loads(_load_locked_text(lock, "R3_V2_LIFECYCLE"))
    a02_analysis = json.loads(_load_locked_text(lock, "R3_V2_ANALYSIS"))

    lc = lifecycle_doc["lifecycle_summary"]
    vouchers = {v["episode_id"]: v for v in lc["delivery_vouchers"]}
    events = lc["events"]

    # Map lifecycle events by trigger_episode_id & owner_tag
    ev_by_trigger: Dict[str, List[Dict[str, Any]]] = {}
    ev_by_owner: Dict[str, List[Dict[str, Any]]] = {}
    for ev in events:
        if ev.get("trigger_episode_id"):
            ev_by_trigger.setdefault(ev["trigger_episode_id"], []).append(ev)
        ev_by_owner.setdefault(ev["owner_tag"], []).append(ev)

    # 1. Recompute all 31 records, 18 completed outputs, 9 checkpoints, warm N1 compliance, N0 hard-kills, observer diffs
    by_block: Dict[str, int] = {}
    completed_checks: List[Dict[str, Any]] = []
    checkpoint_checks: List[Dict[str, Any]] = []
    n1_warm_slices: List[Dict[str, Any]] = []
    n0_pressure_kills: List[Dict[str, Any]] = []
    v05_cold_records: List[Dict[str, Any]] = []
    per_episode_os_diffs: List[Dict[str, Any]] = []

    chain_slices: Dict[str, List[Dict[str, Any]]] = {}
    v04_n0_refs: Dict[int, Dict[str, Any]] = {}

    voucher_identity_all_ok = True
    for rec in records:
        eid = rec["episode_id"]
        blk = rec["block"]
        arm = rec["arm"]
        rr = rec["runner_record"]
        dv = rec["delivery_voucher"]
        obs = rec["indep_os_obs"]
        by_block[blk] = by_block.get(blk, 0) + 1

        # Cross-check raw row's embedded voucher against LIFECYCLE_SUMMARY voucher
        v_lc = vouchers[eid]
        if dv != v_lc:
            voucher_identity_all_ok = False
        if v_lc["full_production_cpu_ns"] != rr["combined_cpu_ns"] + v_lc["post_delivery_write_cpu_ns"]:
            voucher_identity_all_ok = False

        full_cpu = v_lc["full_production_cpu_ns"]
        full_wall = v_lc["full_production_wall_ns"]
        caller_wall = obs["caller_submission_to_delivery_wall_ns"]
        b_cpu = rec["budget_cpu_ns"]
        b_wall = rec["budget_wall_ns"]

        # Completed output oracle check
        if rr["status"] == "COMPLETED":
            a03_exp = a03_lcg_expected_output(rec["seed"], rec["total_iters"])
            ok = rr["output"] == a03_exp
            completed_checks.append(
                {
                    "episode_id": eid,
                    "block": blk,
                    "arm": arm,
                    "seed": rec["seed"],
                    "total_iters": rec["total_iters"],
                    "a03_oracle_match": ok,
                    "a02_claimed_output_correct": rec["output_correct"],
                }
            )

        # Checkpoint binary & mathematical audit
        if rr["has_checkpoint"]:
            dec = a03_decode_ckpt_v2(rr["checkpoint_hex"])
            a03_state = a03_lcg_affine(dec["seed"], dec["completed_iters"])
            math_ok = (
                dec["magic"] == CKPT_MAGIC
                and dec["schema_version"] == CKPT_SCHEMA_V2
                and dec["task_kind"] == TASK_LCG_V1
                and dec["algo_version"] == LCG_ALGO_V1
                and dec["checksum_valid"]
                and dec["state_x"] == a03_state
                and dec["provenance_tag"] != 0
                and 0 < dec["completed_iters"] < dec["total_iters"]
                and dec["reported_cum_cpu_ns"] == rr["checkpoint_audited_cum_cpu_ns"]
            )
            checkpoint_checks.append(
                {
                    "episode_id": eid,
                    "chain_id": rec["chain_id"],
                    "slice_num": rec["slice_num"],
                    "seed": dec["seed"],
                    "completed_iters": dec["completed_iters"],
                    "total_iters": dec["total_iters"],
                    "slice_index": dec["slice_index"],
                    "provenance_tag": hex(dec["provenance_tag"]),
                    "reported_cum_cpu_ns": dec["reported_cum_cpu_ns"],
                    "a03_math_and_format_valid": math_ok,
                    "slice_full_production_cpu_ns": full_cpu,
                }
            )

        # Track recovery chains & V04 references
        if rec["chain_id"] is not None:
            chain_slices.setdefault(rec["chain_id"], []).append(
                {
                    "episode_id": eid,
                    "slice_num": rec["slice_num"],
                    "seed": rec["seed"],
                    "budget_cpu_ns": b_cpu,
                    "status": rr["status"],
                    "ops_executed": rr["ops_executed_this_slice"],
                    "completed_iters": rr["completed_iters"],
                    "pre_delivery_cpu_ns": rr["combined_cpu_ns"],
                    "full_production_cpu_ns": full_cpu,
                    "full_production_wall_ns": full_wall,
                    "caller_e2e_wall_ns": caller_wall,
                    "checkpoint_io_cpu_ns": rr["checkpoint_io_cpu_ns"],
                    "checkpoint_math_verify_cpu_ns": rr["checkpoint_math_verify_cpu_ns"],
                    "reported_cum_cpu_ns": rr["checkpoint_audited_cum_cpu_ns"] if rr["has_checkpoint"] else None,
                    "worker_pid": rr["worker_pid"],
                    "has_checkpoint": rr["has_checkpoint"],
                }
            )
        if blk == "V04":
            v04_n0_refs[rec["seed"]] = {
                "episode_id": eid,
                "pre_delivery_cpu_ns": rr["combined_cpu_ns"],
                "full_production_cpu_ns": full_cpu,
                "full_production_wall_ns": full_wall,
                "caller_e2e_wall_ns": caller_wall,
            }

        # Warm N1 slices (V01, V02, V03 -> 4 + 4 + 9 = 17)
        if arm == "N1" and blk in ("V01", "V02", "V03"):
            cpu_excess = full_cpu - b_cpu
            wall_excess_ctrl = full_wall - b_wall
            wall_excess_caller = caller_wall - b_wall
            indep_w_cg = obs.get("indep_worker_cg_delta_ns")
            indep_c_clk = obs.get("indep_controller_clock_delta_ns")
            indep_total_cpu = (indep_w_cg + indep_c_clk) if (indep_w_cg is not None and indep_c_clk is not None) else None
            upper_bound_cpu = (max(full_cpu, indep_total_cpu) + 2_000) if indep_total_cpu is not None else None
            n1_warm_slices.append(
                {
                    "episode_id": eid,
                    "block": blk,
                    "budget_cpu_ns": b_cpu,
                    "budget_wall_ns": b_wall,
                    "full_production_cpu_ns": full_cpu,
                    "cpu_excess_ns": cpu_excess,
                    "cpu_within_200us_tol": cpu_excess <= CPU_TOL_NS,
                    "indep_total_cpu_ns": indep_total_cpu,
                    "upper_bound_cpu_with_2us_quant_ns": upper_bound_cpu,
                    "upper_bound_within_200us_tol": (upper_bound_cpu <= b_cpu + CPU_TOL_NS) if upper_bound_cpu is not None else None,
                    "full_production_wall_ns": full_wall,
                    "wall_excess_ctrl_ns": wall_excess_ctrl,
                    "caller_e2e_wall_ns": caller_wall,
                    "wall_excess_caller_ns": wall_excess_caller,
                    "wall_within_500us_tol_both": (wall_excess_ctrl <= WALL_TOL_NS and wall_excess_caller <= WALL_TOL_NS),
                    "hard_killed": rr["hard_killed"],
                    "measured_worker_cpu_ns": rr["measured_cpu_ns"],
                    "parent_plus_post_cpu_ns": rr["parent_monitor_cpu_ns"] + v_lc["post_delivery_write_cpu_ns"],
                    "checkpoint_io_cpu_ns": rr["checkpoint_io_cpu_ns"],
                }
            )

        # V02 N0 hard kills
        if blk == "V02" and arm == "N0":
            n0_pressure_kills.append(
                {
                    "episode_id": eid,
                    "budget_cpu_ns": b_cpu,
                    "hard_killed": rr["hard_killed"],
                    "status": rr["status"],
                    "full_production_cpu_ns": full_cpu,
                    "cpu_excess_ns": full_cpu - b_cpu,
                    "within_200us_tol": (full_cpu - b_cpu) <= CPU_TOL_NS,
                    "trigger_error_ns": rr["trigger_observed_combined_cpu_ns"] - b_cpu,
                    "worker_self_cpu_null": rr["worker_self_cpu_ns"] is None,
                    "worker_children_null": rr["worker_children_rusage_delta_ns"] is None,
                }
            )

        # V05 cold start
        if blk == "V05":
            v05_cold_records.append(
                {
                    "episode_id": eid,
                    "arm": arm,
                    "spawn_cpu_ns": rr["attributed_spawn_cpu_ns"],
                    "full_production_cpu_ns": full_cpu,
                    "teardown_cpu_ns": rr["attributed_teardown_cpu_ns"],
                    "worker_cold_full_cpu_ns": rr["attributed_spawn_cpu_ns"] + full_cpu + rr["attributed_teardown_cpu_ns"],
                    "worker_cold_full_wall_ns": rr["attributed_spawn_wall_ns"] + full_wall + rr["attributed_teardown_wall_ns"],
                    "caller_e2e_wall_ns": caller_wall,
                }
            )

        # Per-episode live OS observer discrepancy analysis (explaining 475,408 ns max!)
        ctrl_prod = rr["parent_monitor_cpu_ns"] + v_lc["post_delivery_write_cpu_ns"]
        ep_lc_parent = sum(e["parent_cpu_ns"] for e in ev_by_trigger.get(eid, []))
        indep_ctrl = obs.get("indep_controller_clock_delta_ns")
        diff_vs_prod_only = (indep_ctrl - ctrl_prod) if indep_ctrl is not None else None
        diff_vs_prod_plus_lc = (indep_ctrl - (ctrl_prod + ep_lc_parent)) if indep_ctrl is not None else None
        per_episode_os_diffs.append(
            {
                "episode_id": eid,
                "block": blk,
                "is_cold_start": rr["is_cold_start"],
                "same_live_worker": obs["same_live_worker_observed"],
                "worker_cg_diff_ns": obs.get("worker_cg_vs_runner_diff_ns"),
                "indep_ctrl_minus_prod_only_ns": diff_vs_prod_only,
                "ep_exclusive_lc_parent_cpu_ns": ep_lc_parent,
                "indep_ctrl_minus_prod_plus_lc_parent_ns": diff_vs_prod_plus_lc,
                "caller_minus_ctrl_wall_ns": caller_wall - full_wall,
            }
        )

    # 2. Check AUD-02 gap across all 9 historical checkpoints!
    aud02_historical_gaps: List[Dict[str, Any]] = []
    for cid, slist in sorted(chain_slices.items()):
        slist.sort(key=lambda x: x["slice_num"])
        cum_full = 0
        cum_pre = 0
        prev_rep = 0
        for sl in slist:
            cum_full += sl["full_production_cpu_ns"]
            cum_pre += sl["pre_delivery_cpu_ns"]
            if sl["has_checkpoint"] and sl["reported_cum_cpu_ns"] is not None:
                rep = sl["reported_cum_cpu_ns"]
                aud02_historical_gaps.append(
                    {
                        "chain_id": cid,
                        "episode_id": sl["episode_id"],
                        "slice_num": sl["slice_num"],
                        "reported_cum_cpu_ns": rep,
                        "external_cum_pre_delivery_cpu_ns": cum_pre,
                        "external_cum_full_prod_cpu_ns": cum_full,
                        "gap_full_minus_reported_ns": cum_full - rep,
                        "gap_pre_minus_reported_ns": cum_pre - rep,
                        "strictly_greater_than_prev": rep > prev_rep,
                    }
                )
                prev_rep = rep

    # 3. Recompute 11 worker lifecycles & 90,010 ns session reconciliation
    spawns = [e for e in events if e["event_type"] in ("COLD_SPAWN", "RESPAWN")]
    retires = [e for e in events if e["event_type"] in ("CLEAN_RETIRE", "KILL_RETIRE")]
    kills = [e for e in events if e["event_type"] == "KILL_RETIRE"]
    worker_cons_ok = all(
        e["lifetime_cg_total_ns"] == (e["lifetime_ep_sum_ns"] + e["lifetime_boot_cg_ns"] + e["lifetime_idle_teardown_cg_ns"])
        for e in retires
    )
    max_cg_vs_wait4 = max(abs(e["lifetime_cg_plus_precg_vs_wait4_diff_ns"]) for e in retires)

    sum_ep_full = sum(v["full_production_cpu_ns"] for v in lc["delivery_vouchers"])
    sum_ev_total = sum(e["total_cpu_ns"] for e in events)
    runtime_init = lc["runtime_init_cpu_ns"]
    total_worker_lc = runtime_init + sum_ev_total
    led = lc["controller_cpu_ledger"]
    non_ep_cmd = led["non_episode_cmd_sum_ns"]
    full_accounted_tree = sum_ep_full + total_worker_lc + non_ep_cmd
    wait4_tree = lifecycle_doc["wait4_controller_tree_cpu_ns"]
    unassigned_delta = wait4_tree - full_accounted_tree

    # 4. Recompute 4 recovery chains under BOTH A02 asymmetric & A03 fair same-boundary comparison!
    dbus_cpu = lifecycle_doc["dbus_init_cpu_ns"]
    shared_pool_ev_sum = sum(e["total_cpu_ns"] for e in ev_by_owner.get("SHARED_POOL", []))
    shared_pool_total_overhead = runtime_init + dbus_cpu + non_ep_cmd + shared_pool_ev_sum
    shared_pool_ep_count = sum(1 for r in records if r["block"] != "V05")  # 27
    per_shared_ep_amort = shared_pool_total_overhead / shared_pool_ep_count

    chain_recomp: List[Dict[str, Any]] = []
    for cid, slist in sorted(chain_slices.items()):
        slist.sort(key=lambda x: x["slice_num"])
        seed = slist[0]["seed"]
        n0_ref = v04_n0_refs[seed]
        slices_full_cpu = sum(s["full_production_cpu_ns"] for s in slist)
        slices_full_wall = sum(s["full_production_wall_ns"] for s in slist)
        slices_caller_wall = sum(s["caller_e2e_wall_ns"] for s in slist)
        excl_lc_cpu = sum(e["total_cpu_ns"] for e in ev_by_owner.get(cid, []))
        excl_lc_wall = sum(e["wall_ns"] for e in ev_by_owner.get(cid, []))
        full_excl_cpu = slices_full_cpu + excl_lc_cpu
        amort_add = round(len(slist) * per_shared_ep_amort)
        full_amort_cpu = full_excl_cpu + amort_add

        # Fair same-boundary N0 amortized reference (N0 also pays 1 shared-pool episode share!)
        n0_fair_amort_cpu = n0_ref["full_production_cpu_ns"] + round(per_shared_ep_amort)

        ratio_excl = round(full_excl_cpu / n0_ref["full_production_cpu_ns"], 4)
        ratio_a02_asym = round(full_amort_cpu / n0_ref["full_production_cpu_ns"], 4)
        ratio_fair_same_boundary = round(full_amort_cpu / n0_fair_amort_cpu, 4)

        chain_recomp.append(
            {
                "chain_id": cid,
                "seed": seed,
                "budget_cpu_ns": slist[0]["budget_cpu_ns"],
                "slices_count": len(slist),
                "total_ops_executed": sum(s["ops_executed"] for s in slist),
                "completed_correctly": slist[-1]["status"] == "COMPLETED" and sum(s["ops_executed"] for s in slist) == 6_400_000,
                "distinct_worker_pids": sorted({s["worker_pid"] for s in slist}),
                "slices_only_full_prod_cpu_ns": slices_full_cpu,
                "exclusive_lifecycle_cpu_ns": excl_lc_cpu,
                "full_exclusive_chain_cpu_ns": full_excl_cpu,
                "shared_pool_amort_added_cpu_ns": amort_add,
                "full_amortized_chain_cpu_ns": full_amort_cpu,
                "full_exclusive_chain_wall_ns": slices_full_wall + excl_lc_wall,
                "caller_e2e_chain_wall_plus_excl_lc_ns": slices_caller_wall + excl_lc_wall,
                "n0_ref_unamortized_full_cpu_ns": n0_ref["full_production_cpu_ns"],
                "n0_ref_fair_1ep_amortized_cpu_ns": n0_fair_amort_cpu,
                "ratio_full_exclusive_vs_n0_unamort": ratio_excl,
                "ratio_a02_asymmetric_chain_amort_vs_n0_unamort": ratio_a02_asym,
                "ratio_a03_fair_same_boundary_both_amortized": ratio_fair_same_boundary,
                "passes_4x_all_boundaries": (ratio_excl <= 4.0 and ratio_a02_asym <= 4.0 and ratio_fair_same_boundary <= 4.0),
            }
        )

    # Compare non-V05 (27) vs V05 cold-start (4) live controller clock diffs explicitly!
    non_v05_ctrl_diffs = [x["indep_ctrl_minus_prod_only_ns"] for x in per_episode_os_diffs if x["block"] != "V05" and x["indep_ctrl_minus_prod_only_ns"] is not None]
    v05_cold_diffs_prod_only = [x["indep_ctrl_minus_prod_only_ns"] for x in per_episode_os_diffs if x["block"] == "V05" and x["indep_ctrl_minus_prod_only_ns"] is not None]
    v05_cold_diffs_after_lc = [x["indep_ctrl_minus_prod_plus_lc_parent_ns"] for x in per_episode_os_diffs if x["block"] == "V05" and x["indep_ctrl_minus_prod_plus_lc_parent_ns"] is not None]
    worker_cg_diffs = [x["worker_cg_diff_ns"] for x in per_episode_os_diffs if x["worker_cg_diff_ns"] is not None]

    # Verify agreement with A02 reported headline numbers
    a02_cross_check = {
        "total_records_match_31": len(records) == 31 == a02_analysis["total_formal_submissions"],
        "completed_outputs_match_18_of_18": len(completed_checks) == 18 and all(c["a03_oracle_match"] for c in completed_checks),
        "checkpoints_match_9_of_9": len(checkpoint_checks) == 9 and all(c["a03_math_and_format_valid"] for c in checkpoint_checks),
        "warm_n1_slices_match_17_of_17": len(n1_warm_slices) == 17 and all(s["cpu_within_200us_tol"] and s["wall_within_500us_tol_both"] and not s["hard_killed"] for s in n1_warm_slices),
        "warm_n1_upper_bound_check_17_of_17": all(s["upper_bound_within_200us_tol"] is True for s in n1_warm_slices if s["upper_bound_within_200us_tol"] is not None),
        "n0_pressure_final_control_0_of_4": len(n0_pressure_kills) == 4 and sum(1 for x in n0_pressure_kills if x["within_200us_tol"]) == 0,
        "worker_lifecycles_match_11_of_11": len(spawns) == 11 and len(retires) == 11 and len(kills) == 4 and worker_cons_ok,
        "unassigned_delta_exact_90010_ns": unassigned_delta == 90010,
        "a02_asymmetric_ratios_reproduced_exactly": [c["ratio_a02_asymmetric_chain_amort_vs_n0_unamort"] for c in chain_recomp] == [1.6319, 1.3688, 1.2303, 1.1672],
    }

    return {
        "counts_by_block": by_block,
        "voucher_identity_all_ok": voucher_identity_all_ok,
        "a02_headline_cross_check": a02_cross_check,
        "completed_outputs_18": completed_checks,
        "checkpoints_9": checkpoint_checks,
        "aud02_historical_9_checkpoint_gaps": aud02_historical_gaps,
        "n1_warm_17_slices": n1_warm_slices,
        "n0_pressure_4_hard_kills": n0_pressure_kills,
        "v05_cold_4_records": v05_cold_records,
        "worker_lifecycles_11": {
            "spawns": len(spawns),
            "retires": len(retires),
            "kills": len(kills),
            "all_lifetime_cg_conserved": worker_cons_ok,
            "max_abs_cg_plus_precg_vs_wait4_ns": max_cg_vs_wait4,
        },
        "session_reconciliation": {
            "sum_episode_full_production_cpu_ns": sum_ep_full,
            "runtime_init_cpu_ns": runtime_init,
            "sum_lifecycle_events_total_cpu_ns": sum_ev_total,
            "total_worker_lifecycle_cpu_ns": total_worker_lc,
            "non_episode_cmd_cpu_ns": non_ep_cmd,
            "full_accounted_controller_tree_cpu_ns": full_accounted_tree,
            "wait4_controller_tree_cpu_ns": wait4_tree,
            "wait4_minus_accounted_ns": unassigned_delta,
            "wait4_minus_accounted_pct": round(unassigned_delta / wait4_tree * 100.0, 4),
            "controller_unattributed_before_summary_ns": led["unattributed_before_summary_print_ns"],
            "post_summary_quit_exit_residual_ns": unassigned_delta - led["unattributed_before_summary_print_ns"],
            "shared_pool_total_overhead_ns": shared_pool_total_overhead,
            "shared_pool_ep_count": shared_pool_ep_count,
            "per_shared_ep_amort_ns": round(per_shared_ep_amort, 2),
        },
        "per_task_os_observer_residual_audit": {
            "live_worker_cg_diff_stats_ns": _stats(worker_cg_diffs),
            "non_v05_27_episodes_ctrl_clock_diff_stats_ns": _stats(non_v05_ctrl_diffs),
            "v05_cold_4_episodes_ctrl_diff_prod_only_stats_ns": _stats(v05_cold_diffs_prod_only),
            "v05_cold_4_episodes_ctrl_diff_after_adding_lc_parent_stats_ns": _stats(v05_cold_diffs_after_lc),
            "explanation_of_475408ns_max": (
                "A02's live_controller_clock_max_abs_diff_ns=475,408 ns occurred strictly on the 4 V05 cold-start "
                "episodes because indep_controller_clock_delta_ns spans spawn_worker + execute + retire_worker "
                "(including 370,194–471,895 ns of exclusive lifecycle parent_cpu_ns), whereas A02 compared it against "
                "prod-only (parent_mon + post_delivery). Adding exclusive lifecycle parent_cpu_ns reduces all 4 V05 "
                "cold controller clock diffs to 1,990–3,513 ns!"
            ),
            "per_episode_details": per_episode_os_diffs,
        },
        "recovery_chains_4": chain_recomp,
        "math_model_audit": audit_math_resource_model(n1_warm_slices, v04_n0_refs),
    }


def audit_r3_01_historical_erratum(lock: Dict[str, Any]) -> Dict[str, Any]:
    """Directly re-audit all 62 raw records in R3-01 `formal_e01_e08_raw.jsonl` vs `t04_r3_historical_erratum.json`."""
    raw_lines = [ln for ln in _load_locked_text(lock, "R3_01_RAW_JSONL").splitlines() if ln.strip()]
    recs = [json.loads(ln) for ln in raw_lines]
    erratum = json.loads(_load_locked_text(lock, "R3_V2_ERRATUM"))
    hk_err = erratum["t04_hard_kill_erratum"]

    hard_kills = [r for r in recs if r["runner_record"]["hard_killed"]]
    by_block: Dict[str, int] = {}
    by_reason: Dict[str, int] = {}
    post_trigger_deltas: List[Tuple[int, str]] = []
    trigger_errors: List[int] = []
    final_excesses: List[int] = []
    for r in hard_kills:
        rr = r["runner_record"]
        blk = r["block"]
        by_block[blk] = by_block.get(blk, 0) + 1
        tr = rr.get("termination_reason", "UNKNOWN")
        by_reason[tr] = by_reason.get(tr, 0) + 1
        trig_obs = rr["trigger_observed_combined_cpu_ns"]
        final_comb = rr["combined_cpu_ns"]
        b_cpu = r["budget_cpu_ns"]
        post_trigger_deltas.append((final_comb - trig_obs, r["episode_id"]))
        trigger_errors.append(trig_obs - b_cpu)
        final_excesses.append(final_comb - b_cpu)

    min_pt_ns, min_pt_ep = min(post_trigger_deltas, key=lambda x: x[0])
    max_pt_ns, max_pt_ep = max(post_trigger_deltas, key=lambda x: x[0])
    trig_within_200 = sum(1 for e in trigger_errors if e <= CPU_TOL_NS)
    final_within_200 = sum(1 for e in final_excesses if e <= CPU_TOL_NS)

    exact_checks = {
        "total_raw_records_62": len(recs) == 62,
        "total_hard_kills_8": len(hard_kills) == 8 == hk_err["total_hard_kill_records"],
        "all8_post_trigger_min_247802_on_E05_fork_escape": (
            min_pt_ns == 247_802 == hk_err["all8_post_trigger_min_ns"]
            and min_pt_ep == hk_err["all8_post_trigger_min_episode"]
        ),
        "all8_post_trigger_max_308495_on_E03_N0_s103": (
            max_pt_ns == 308_495 == hk_err["all8_post_trigger_max_ns"]
            and max_pt_ep == hk_err["all8_post_trigger_max_episode"]
        ),
        "all8_trigger_within_200us_7_of_8": trig_within_200 == 7 == hk_err["all8_trigger_within_200us_count"],
        "all8_final_within_200us_0_of_8": final_within_200 == 0 == hk_err["all8_final_within_200us_count"],
        "all8_final_excess_min_302917_max_1220431": (
            min(final_excesses) == 302_917 == hk_err["all8_final_excess_min_ns"]
            and max(final_excesses) == 1_220_431 == hk_err["all8_final_excess_max_ns"]
        ),
    }

    return {
        "r3_01_total_raw_records": len(recs),
        "a03_recomputed_total_hard_kills": len(hard_kills),
        "a03_hard_kills_by_block": by_block,
        "a03_hard_kills_by_termination_reason": by_reason,
        "a03_all8_post_trigger_min_ns": min_pt_ns,
        "a03_all8_post_trigger_min_episode": min_pt_ep,
        "a03_all8_post_trigger_max_ns": max_pt_ns,
        "a03_all8_post_trigger_max_episode": max_pt_ep,
        "a03_all8_trigger_within_200us": trig_within_200,
        "a03_all8_final_within_200us": final_within_200,
        "a03_all8_final_excess_min_ns": min(final_excesses),
        "a03_all8_final_excess_max_ns": max(final_excesses),
        "exact_erratum_verification_checks": exact_checks,
        "erratum_matches_a03_direct_reaudit": all(exact_checks.values()),
    }


def audit_math_resource_model(
    n1_warm_slices: List[Dict[str, Any]], v04_n0_refs: Dict[int, Dict[str, Any]]
) -> Dict[str, Any]:
    """Audit inequalities: H >= S(H) - eps, H >= 0, B - H - M_fixed(H) > 0."""
    # Separate 2ms & 4ms pressure slices (V02/V03)
    p2 = [s for s in n1_warm_slices if s["budget_cpu_ns"] == 2_000_000 and s["block"] in ("V02", "V03")]
    p4 = [s for s in n1_warm_slices if s["budget_cpu_ns"] == 4_000_000 and s["block"] in ("V02", "V03")]

    H_ns = 500_000
    eps_ns = 200_000
    # Empirical M_fixed (controller parent_mon + post_delivery + checkpoint_io; note checkpoint_io is part of worker/controller)
    m_fixed_2ms = [s["parent_plus_post_cpu_ns"] for s in p2]
    m_fixed_4ms = [s["parent_plus_post_cpu_ns"] for s in p4]
    # Empirical overshoot beyond (B - H) = full_production_cpu - (B - H), which empirically bounds S(H) + M_fixed(H)
    # Wait: in omega_native_runner_v2.c, worker checks worker_cpu >= (B - H) ONLY against worker self CPU!
    # Therefore full_production_cpu = worker_cpu + parent_plus_post_cpu <= (B - H) + S_worker_stride_and_ckpt + M_fixed_ctrl!
    # Wait: THAT MEANS THE REAL INEQUALITY FOR COMBINED FULL-PRODUCTION BUDGET IS:
    #   full_cpu = (B - H) + S_worker_overshoot + M_fixed_ctrl <= B + eps
    #   <=>  H >= S_worker_overshoot + M_fixed_ctrl - eps !!
    overshoot_past_trigger_2ms = [s["full_production_cpu_ns"] - (2_000_000 - H_ns) for s in p2 if s["measured_worker_cpu_ns"] >= 1_400_000]
    overshoot_past_trigger_4ms = [s["full_production_cpu_ns"] - (4_000_000 - H_ns) for s in p4 if s["measured_worker_cpu_ns"] >= 3_400_000]

    # Empirical cost per 32,768-op check_stride from V04 N0 refs (6,400,000 iters)
    ns_per_64m = [v["full_production_cpu_ns"] for v in v04_n0_refs.values()]
    est_stride_cpu_ns = [round(t * (32_768 / 6_400_000)) for t in ns_per_64m]

    return {
        "model_inequalities": {
            "I1": "H >= S(H) - eps",
            "I2": "H >= 0",
            "I3": "B - H - M_fixed(H) > 0",
        },
        "locked_parameters_ns": {
            "B_set": [2_000_000, 4_000_000],
            "H_coop_reserve_cpu_ns": H_ns,
            "eps_cpu_tol_ns": eps_ns,
            "check_stride_ops": 32_768,
            "max_ops_per_slice": 20_000_000,
        },
        "empirical_substitutions_ns": {
            "estimated_single_32768_stride_cpu_ns": est_stride_cpu_ns,
            "2ms_pressure_ctrl_M_fixed_stats": _stats(m_fixed_2ms),
            "4ms_pressure_ctrl_M_fixed_stats": _stats(m_fixed_4ms),
            "2ms_full_slices_overshoot_above_B_minus_H_stats": _stats(overshoot_past_trigger_2ms),
            "4ms_full_slices_overshoot_above_B_minus_H_stats": _stats(overshoot_past_trigger_4ms),
            "I2_H_ge_0_satisfied": H_ns >= 0,
            "I3_2ms_B_minus_H_minus_max_M_fixed_ns": 2_000_000 - H_ns - max(m_fixed_2ms),
            "I3_4ms_B_minus_H_minus_max_M_fixed_ns": 4_000_000 - H_ns - max(m_fixed_4ms),
            "I1_empirical_margin_2ms_H_plus_eps_minus_max_overshoot_ns": (H_ns + eps_ns) - max(overshoot_past_trigger_2ms),
            "I1_empirical_margin_4ms_H_plus_eps_minus_max_overshoot_ns": (H_ns + eps_ns) - max(overshoot_past_trigger_4ms),
        },
        "critical_theoretical_findings": [
            "Worker cooperative check tests ONLY worker_self_cpu >= (B - H), NOT combined (worker + controller) CPU. Thus combined full-production budget compliance requires H >= S_worker(H) + M_fixed_ctrl(H) - eps (controller monitor + delivery CPU MUST be absorbed inside H + eps!).",
            "On 2 ms V02_2ms_N1_s102, full_production_cpu reached 2,091,197 ns (overshoot past B-H = 591,197 ns vs H+eps = 700,000 ns -> only 108.8 us empirical margin remaining; if controller poll/delivery jitter or WSL2 hypervisor preemption adds >109 us, the 2 ms tolerance can be breached!).",
            "Deterministic bound vs empirical bound separation: `max_ops_per_slice` and `check_stride` provide a TRUE deterministic bound on logical operation count only; mapping operations to CPU nanoseconds S(H) depends on CPU clock frequency, microarchitecture, thermal throttling, hypervisor scheduling, and kernel syscall latency.",
            "Therefore, finite-sample empirical satisfaction (17/17 on one WSL2 host) is NOT a provable hard real-time WCET guarantee and does NOT generalize across arbitrary workloads, non-cooperative code, or untested hardware/OS environments.",
        ],
    }


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    dep_verify = verify_all_locked_dependencies()
    lock = load_dependency_lock()

    r3_v2_audit = audit_r3_v2_raw_and_lifecycle(lock)
    r3_01_erratum = audit_r3_01_historical_erratum(lock)

    report = {
        "schema": "project_omega_g4_r3_a03_01_phase_a_t03_audit_v1",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "dependency_verification_all_ok": dep_verify["all_verified"],
        "r3_v2_independent_recomputation": r3_v2_audit,
        "r3_01_erratum_independent_reaudit": r3_01_erratum,
    }
    out_p = DATA_DIR / "phase_a_t03_independent_audit.json"
    out_p.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "a02_headline_cross_check": r3_v2_audit["a02_headline_cross_check"],
                "r3_01_erratum_reaudit_match": r3_01_erratum["erratum_matches_a03_direct_reaudit"],
                "chains_comparison": [
                    {
                        "chain_id": c["chain_id"],
                        "excl_ratio": c["ratio_full_exclusive_vs_n0_unamort"],
                        "a02_asym_ratio": c["ratio_a02_asymmetric_chain_amort_vs_n0_unamort"],
                        "a03_fair_same_boundary_ratio": c["ratio_a03_fair_same_boundary_both_amortized"],
                    }
                    for c in r3_v2_audit["recovery_chains_4"]
                ],
                "aud02_historical_9_gap_min_max_ns": [
                    min(x["gap_full_minus_reported_ns"] for x in r3_v2_audit["aud02_historical_9_checkpoint_gaps"]),
                    max(x["gap_full_minus_reported_ns"] for x in r3_v2_audit["aud02_historical_9_checkpoint_gaps"]),
                ],
                "non_v05_27_ctrl_diff_stats_ns": r3_v2_audit["per_task_os_observer_residual_audit"]["non_v05_27_episodes_ctrl_clock_diff_stats_ns"],
                "v05_cold_4_ctrl_diff_after_lc_stats_ns": r3_v2_audit["per_task_os_observer_residual_audit"]["v05_cold_4_episodes_ctrl_diff_after_adding_lc_parent_stats_ns"],
            },
            indent=2,
        )
    )
    print(f"Wrote full Phase A T03 independent audit to {out_p}")


if __name__ == "__main__":
    main()
