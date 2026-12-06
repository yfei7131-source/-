"""PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: T04 Historical Statistical Erratum & R3 Gap Audit.

Reads ONLY locked read-only R3 artifacts under `g4_r3_a02_01/data/` without modifying them:
1. Re-verifies all 8 R3 hard-kill records (E03 x3, E04 x3, E05_G2_2, E05_G2_3) and produces the
   exact T04 (R3-AUD-06) erratum correcting the misstated `261,793 ns` lower bound to the true
   `247,802 ns` (from `E05_G2_3_fork_escape_setsid_bclass`) and clarifying the slice-only scope
   of R3's `1.059–1.197x` N1/N0 chain cost ratio.
2. Quantitatively decomposes R3's `8,790,997 ns` unattributed controller+worker tree CPU gap
   (R3-AUD-02/03/05) to guide the T02 V2 accounting architecture.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from pathlib import Path
from typing import Any, Dict, List

SRC_DIR = Path(__file__).resolve().parent
R302_DIR = SRC_DIR.parent
R301_DIR = R302_DIR.parent / "g4_r3_a02_01"
R301_RAW = R301_DIR / "data" / "formal_e01_e08_raw.jsonl"
R301_LC = R301_DIR / "data" / "formal_session_lifecycle.json"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_audit() -> Dict[str, Any]:
    raw_rows: List[Dict[str, Any]] = [
        json.loads(line)
        for line in R301_RAW.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    lc_doc: Dict[str, Any] = json.loads(R301_LC.read_text(encoding="utf-8"))

    # --- 1. Exact 8-record R3 hard-kill audit (T04 / R3-AUD-06) ---
    hk_rows = [r for r in raw_rows if r["runner_record"].get("hard_killed")]
    hk_table: List[Dict[str, Any]] = []
    for r in hk_rows:
        rr = r["runner_record"]
        budget = int(rr["budget_cpu_ns"])
        trig = int(rr["trigger_observed_combined_cpu_ns"])
        final = int(rr["combined_cpu_ns"])
        post_trig = final - trig
        trig_err = trig - budget
        final_exc = final - budget
        wall_tlat = int(rr["termination_latency_ns"])
        hk_table.append(
            {
                "experiment": r["block"],
                "episode_id": r["episode_id"],
                "budget_cpu_ns": budget,
                "trigger_observed_combined_cpu_ns": trig,
                "trigger_error_ns": trig_err,
                "post_trigger_additional_cpu_ns": post_trig,
                "final_combined_cpu_ns": final,
                "final_excess_ns": final_exc,
                "wall_termination_latency_ns": wall_tlat,
                "trigger_within_200us": trig_err <= 200_000,
                "final_within_200us": final_exc <= 200_000,
            }
        )

    post_vals = [x["post_trigger_additional_cpu_ns"] for x in hk_table]
    trig_errs = [x["trigger_error_ns"] for x in hk_table]
    fin_excs = [x["final_excess_ns"] for x in hk_table]
    tlat_vals = [x["wall_termination_latency_ns"] for x in hk_table]

    e03_e04_only = [x["post_trigger_additional_cpu_ns"] for x in hk_table if x["experiment"] in ("E03", "E04")]
    min_rec = min(hk_table, key=lambda x: x["post_trigger_additional_cpu_ns"])
    max_rec = max(hk_table, key=lambda x: x["post_trigger_additional_cpu_ns"])

    # --- 2. R3 chain ratio scope audit (slices-only vs full lifecycle) ---
    e07_rows = [r for r in raw_rows if r["block"] == "E07"]
    n0_ref_by_seed = {int(r["seed"]): int(r["runner_record"]["combined_cpu_ns"]) for r in e07_rows}
    chains_by_id: Dict[str, List[Dict[str, Any]]] = {}
    for r in raw_rows:
        cid = r.get("chain_id")
        if cid:
            chains_by_id.setdefault(str(cid), []).append(r)

    r3_chain_ratios: List[Dict[str, Any]] = []
    for cid in sorted(chains_by_id.keys()):
        slices = chains_by_id[cid]
        seed = int(slices[0]["seed"])
        slice_only_sum = sum(int(r["runner_record"]["combined_cpu_ns"]) for r in slices)
        r3_chain_ratios.append(
            {
                "chain_id": cid,
                "slices": len(slices),
                "slice_only_combined_cpu_ns": slice_only_sum,
                "n0_e07_ref_combined_cpu_ns": n0_ref_by_seed[seed],
                "slice_only_ratio_vs_n0": round(slice_only_sum / n0_ref_by_seed[seed], 4),
                "note": "R3 slice-only ratio EXCLUDED post-delivery JSON/write CPU and cross-process swap lifecycle",
            }
        )

    # --- 3. R3 8,790,997 ns unattributed gap decomposition (T02 / R3-AUD-02/03/05) ---
    ep_comb_sum = sum(int(r["runner_record"]["combined_cpu_ns"]) for r in raw_rows)
    ep_parent_sum = sum(int(r["runner_record"]["parent_monitor_cpu_ns"]) for r in raw_rows)
    ep_worker_sum = sum(int(r["runner_record"]["measured_cpu_ns"]) for r in raw_rows)
    indep_ctrl_sum = sum(
        int(r["indep_os_obs"]["indep_controller_clock_delta_ns"])
        for r in raw_rows
        if (r.get("indep_os_obs") or {}).get("indep_controller_clock_delta_ns") is not None
    )
    indep_ctrl_count = sum(
        1
        for r in raw_rows
        if (r.get("indep_os_obs") or {}).get("indep_controller_clock_delta_ns") is not None
    )

    wait4_tree = int(lc_doc["wait4_controller_tree_cpu_ns"])
    runner_lc = int(lc_doc["lifecycle_summary"]["total_worker_lifecycle_cpu_ns"])
    dbus_init = int(lc_doc["dbus_init_cpu_ns"])
    accounted_r3 = ep_comb_sum + runner_lc
    unattributed_gap = wait4_tree - accounted_r3
    unattributed_pct = (unattributed_gap / wait4_tree) * 100.0
    delivery_plus_post_info_excess = indep_ctrl_sum - ep_parent_sum

    summary: Dict[str, Any] = {
        "schema": "g4_r3_a02_02_t04_historical_erratum_v1",
        "source_artifacts_readonly": {
            "formal_e01_e08_raw_jsonl": str(R301_RAW),
            "formal_e01_e08_raw_sha256": sha256_file(R301_RAW),
            "formal_session_lifecycle_json": str(R301_LC),
            "formal_session_lifecycle_sha256": sha256_file(R301_LC),
        },
        "t04_hard_kill_erratum": {
            "total_hard_kill_records": len(hk_table),
            "r3_report_erroneous_lower_bound_ns": 261_793,
            "r3_report_error_root_cause": (
                "R3 text cited E04_N0_s103 (261,793 ns) from E03/E04 A-class subset instead of the "
                "all-8 minimum 247,802 ns from E05_G2_3_fork_escape_setsid_bclass."
            ),
            "e03_e04_subset_post_trigger_min_ns": min(e03_e04_only),
            "e03_e04_subset_post_trigger_max_ns": max(e03_e04_only),
            "all8_post_trigger_min_ns": min(post_vals),
            "all8_post_trigger_min_episode": min_rec["episode_id"],
            "all8_post_trigger_max_ns": max(post_vals),
            "all8_post_trigger_max_episode": max_rec["episode_id"],
            "all8_post_trigger_median_ns": int(round(statistics.median(post_vals))),
            "all8_trigger_error_min_ns": min(trig_errs),
            "all8_trigger_error_max_ns": max(trig_errs),
            "all8_trigger_within_200us_count": sum(1 for x in hk_table if x["trigger_within_200us"]),
            "all8_final_excess_min_ns": min(fin_excs),
            "all8_final_excess_max_ns": max(fin_excs),
            "all8_final_within_200us_count": sum(1 for x in hk_table if x["final_within_200us"]),
            "all8_wall_termination_latency_min_ns": min(tlat_vals),
            "all8_wall_termination_latency_max_ns": max(tlat_vals),
            "conclusion_unchanged": True,
            "conclusion_note": "All 8/8 hard-kill records exceed +200 us final excess (0/8 pass); FINAL_RESOURCE_CONTROL remains FAIL.",
            "records": hk_table,
        },
        "t04_chain_ratio_scope_erratum": {
            "r3_reported_ratio_range": [
                min(x["slice_only_ratio_vs_n0"] for x in r3_chain_ratios),
                max(x["slice_only_ratio_vs_n0"] for x in r3_chain_ratios),
            ],
            "erratum_statement": (
                "R3's 1.059-1.197x N1/N0 chain cost ratio represents slice-only combined CPU before "
                "post-delivery JSON/stdout write and excluding cross-process worker swap lifecycle "
                "and D-Bus session initialization; it must NOT be cited as full end-to-end cost."
            ),
            "chains": r3_chain_ratios,
        },
        "t02_r3_unattributed_gap_diagnosis": {
            "r3_wait4_controller_tree_cpu_ns": wait4_tree,
            "r3_episodes_count": len(raw_rows),
            "r3_sum_episode_worker_cpu_ns": ep_worker_sum,
            "r3_sum_episode_parent_monitor_cpu_ns": ep_parent_sum,
            "r3_sum_episode_combined_cpu_ns": ep_comb_sum,
            "r3_runner_lifecycle_cpu_ns": runner_lc,
            "r3_accounted_sum_ns": accounted_r3,
            "r3_unattributed_gap_ns": unattributed_gap,
            "r3_unattributed_gap_pct_of_wait4": round(unattributed_pct, 3),
            "r3_dbus_init_cpu_ns_outside_wait4": dbus_init,
            "r3_indep_controller_clock_observed_episodes": indep_ctrl_count,
            "r3_sum_indep_controller_clock_delta_ns": indep_ctrl_sum,
            "r3_indep_ctrl_minus_runner_parent_mon_ns": delivery_plus_post_info_excess,
            "diagnosed_root_causes": [
                {
                    "id": "GAP-CAUSE-1",
                    "name": "Unattributed command receive (fgets) and post-pcpu1 JSON/printf/fflush delivery",
                    "evidence": (
                        f"Across {indep_ctrl_count} episodes, independent controller clock delta totaled "
                        f"{indep_ctrl_sum:,} ns vs runner parent_monitor_cpu_ns {ep_parent_sum:,} ns "
                        f"(+{delivery_plus_post_info_excess:,} ns excess, combining delivery write and post-episode INFO)."
                    ),
                },
                {
                    "id": "GAP-CAUSE-2",
                    "name": "Observer INFO IPC pollution inside controller process",
                    "evidence": (
                        "R3 native_harness.py invoked self.get_info() (sending 'INFO' over stdin/stdout) "
                        "BEFORE and AFTER every episode (~112 observer commands inside controller wait4)."
                    ),
                },
                {
                    "id": "GAP-CAUSE-3",
                    "name": "Pre-main ELF dynamic loader and libc startup CPU discarded at main() entry",
                    "evidence": (
                        "R3 computed runtime_init_cpu_ns = now_proc_cpu_ns() - init_cpu0, subtracting "
                        "the controller's pre-main startup CPU instead of booking it into runtime_init_cpu_ns."
                    ),
                },
                {
                    "id": "GAP-CAUSE-4",
                    "name": "Non-episode control command framing (WARM_START, RETIRE_WORKER, QUIT summary) and OS clock/wait4 resolution",
                    "evidence": (
                        "R3 did not record controller CPU outside RUN/spawn/retire blocks, and wait4() "
                        "reports struct timeval (1 us unit / tick-adjusted cputime) vs CLOCK_PROCESS_CPUTIME_ID / cgroup cpu.stat."
                    ),
                },
            ],
        },
    }

    out_json = R302_DIR / "data" / "t04_r3_historical_erratum.json"
    out_log = R302_DIR / "logs" / "t04_historical_erratum.log"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_log.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    lines = [
        "=== PROJECT OMEGA G4-R3-A02-02 — T04 HISTORICAL ERRATUM & R3 GAP DIAGNOSIS ===",
        f"Read-only R3 raw JSONL SHA256: {summary['source_artifacts_readonly']['formal_e01_e08_raw_sha256']}",
        f"Read-only R3 lifecycle SHA256: {summary['source_artifacts_readonly']['formal_session_lifecycle_sha256']}",
        "",
        "--- T04 (R3-AUD-06): Exact 8 R3 Hard-Kill Records ---",
        "episode_id | budget_ns | trig_err_ns | post_trig_cpu_ns | final_exc_ns | wall_tlat_ns",
    ]
    for x in hk_table:
        lines.append(
            f"{x['episode_id']} | {x['budget_cpu_ns']} | {x['trigger_error_ns']:+d} | "
            f"{x['post_trigger_additional_cpu_ns']} | {x['final_excess_ns']:+d} | {x['wall_termination_latency_ns']}"
        )
    lines.extend(
        [
            "",
            f"All-8 post-trigger CPU range: {min(post_vals)} .. {max(post_vals)} ns "
            f"(median {int(round(statistics.median(post_vals)))} ns); min episode = {min_rec['episode_id']}.",
            f"Erratum: R3 cited 261,793 ns (E03/E04 subset min) instead of true all-8 min 247,802 ns (E05_G2_3).",
            f"All-8 final excess <= +200 us: {sum(1 for x in hk_table if x['final_within_200us'])}/8 (verdict UNCHANGED: FAIL).",
            "",
            "--- T04 Chain Ratio Scope Erratum ---",
            f"R3 reported 1.059-1.197x (computed: {min(x['slice_only_ratio_vs_n0'] for x in r3_chain_ratios):.3f}-"
            f"{max(x['slice_only_ratio_vs_n0'] for x in r3_chain_ratios):.3f}x) was SLICE-ONLY combined CPU "
            "(excluded post-delivery write CPU, cross-process swap lifecycle, and D-Bus init).",
            "",
            "--- T02 Historical Diagnosis of R3 8,790,997 ns Gap ---",
            f"R3 wait4 controller tree CPU: {wait4_tree:,} ns",
            f"R3 accounted (episodes {ep_comb_sum:,} + runner_lc {runner_lc:,}): {accounted_r3:,} ns",
            f"R3 unattributed gap: {unattributed_gap:,} ns ({unattributed_pct:.3f}% of wait4)",
            f"R3 D-Bus init CPU (outside controller wait4): {dbus_init:,} ns",
            f"R3 indep_ctrl_clock sum ({indep_ctrl_sum:,}) - runner parent_mon sum ({ep_parent_sum:,}) = "
            f"+{delivery_plus_post_info_excess:,} ns (post-pcpu1 delivery + observer INFO IPC).",
        ]
    )
    out_log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    res = run_audit()
    print(f"T04 audit complete: hard_kill={res['t04_hard_kill_erratum']['total_hard_kill_records']}, "
          f"min_post_trig={res['t04_hard_kill_erratum']['all8_post_trigger_min_ns']} ns, "
          f"r3_gap={res['t02_r3_unattributed_gap_diagnosis']['r3_unattributed_gap_ns']} ns")
