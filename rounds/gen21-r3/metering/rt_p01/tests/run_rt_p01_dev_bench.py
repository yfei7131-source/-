"""PROJECT Ω / Gen-21-R3 — RT-P01 Preregistered Minimal Development Performance Verification.

Executes ONCE inside ext4 `/tmp/omega_v3_scratch/A02/rt_p01/work/` under non-blocking
exclusive `flock -n /tmp/omega_v3_shared/heavy_bench.lock` with single-thread BLAS/OMP
variables, AFTER `PREREGISTRATION_RT_P01.json` is sealed.

Does NOT modify locked v1.1 `resource_meter_r3.py`, does NOT run blind evaluations, and
does NOT relax frozen `2/4/8/12/20 ms` or `0.20 ms` CPU / `0.50 ms` wall tolerances.
"""

from __future__ import annotations

import csv
import json
import os
import platform
import resource
import statistics
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

TESTS_DIR = Path(__file__).resolve().parent
RT_P01_DIR = TESTS_DIR.parent
DATA_DIR = RT_P01_DIR / "data"
LOGS_DIR = RT_P01_DIR / "logs"

sys.path.insert(0, str(RT_P01_DIR / "src"))

import persistent_worker_runtime as rt


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def _write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _stats_ms(vals: List[float]) -> Dict[str, Any]:
    if not vals:
        return {"n": 0, "min": None, "median": None, "p95": None, "max": None}
    sv = sorted(vals)
    p95_idx = min(len(sv) - 1, int(round(0.95 * (len(sv) - 1))))
    return {
        "n": len(sv),
        "min": round(sv[0], 4),
        "median": round(statistics.median(sv), 4),
        "p95": round(sv[p95_idx], 4),
        "max": round(sv[-1], 4),
    }


def _flat_row(part: str, rec: rt.RtP01EpisodeRecord, outer_self_ns: int, outer_wall_ns: int) -> Dict[str, Any]:
    return {
        "part": part,
        "episode_id": rec.episode_id,
        "category": rec.category,
        "execution_mode": rec.execution_mode,
        "worker_instance_id": rec.worker_instance_id,
        "worker_episode_index": rec.worker_episode_index,
        "is_cold_start": rec.is_cold_start,
        "worker_reused": rec.worker_reused,
        "worker_recycled_after_episode": rec.worker_recycled_after_episode,
        "budget_cpu_ms": rec.budget_cpu_ms,
        "budget_wall_ms": rec.budget_wall_ms,
        "outcome_class": rec.outcome_class,
        "termination_reason": rec.termination_reason,
        "hard_killed": rec.hard_killed,
        "state_audit_passed": rec.state_audit_passed,
        "state_audit_dirty_reasons": "|".join(rec.state_audit_dirty_reasons),
        "direct_child_cpu_ns": rec.direct_child_cpu_ns,
        "descendants_cpu_ns": rec.descendants_cpu_ns,
        "measured_cpu_ns": rec.measured_cpu_ns,
        "parent_monitor_cpu_ns": rec.parent_monitor_cpu_ns,
        "combined_cpu_ns": rec.combined_cpu_ns,
        "ipc_send_cpu_ns": rec.ipc_send_cpu_ns,
        "ipc_roundtrip_wall_ns": rec.ipc_roundtrip_wall_ns,
        "attributed_spawn_cpu_ns": rec.attributed_spawn_cpu_ns,
        "attributed_teardown_cpu_ns": rec.attributed_teardown_cpu_ns,
        "episode_total_with_lifecycle_cpu_ns": rec.episode_total_with_lifecycle_cpu_ns,
        "measured_wall_ns": rec.measured_wall_ns,
        "termination_latency_ns": rec.termination_latency_ns,
        "measured_cpu_ms": rec.measured_cpu_ms,
        "parent_monitor_cpu_ms": rec.parent_monitor_cpu_ms,
        "combined_cpu_ms": rec.combined_cpu_ms,
        "episode_total_with_lifecycle_cpu_ms": rec.episode_total_with_lifecycle_cpu_ms,
        "measured_wall_ms": rec.measured_wall_ms,
        "strict_cpu_overrun": rec.strict_cpu_overrun,
        "tolerance_cpu_overrun": rec.tolerance_cpu_overrun,
        "combined_strict_cpu_overrun": rec.combined_strict_cpu_overrun,
        "combined_tolerance_cpu_overrun": rec.combined_tolerance_cpu_overrun,
        "combined_cpu_overrun_ns": rec.combined_cpu_overrun_ns,
        "tolerance_wall_overrun": rec.tolerance_wall_overrun,
        "output_byte_overrun": rec.output_byte_overrun,
        "trigger_observed_combined_cpu_ns": rec.trigger_observed_combined_cpu_ns,
        "trigger_observed_wall_ns": rec.trigger_observed_wall_ns,
        "cgroup_procs_remaining": rec.cgroup_procs_remaining_after_cleanup,
        "outer_parent_cpu_ns": outer_self_ns,
        "outer_wall_ns": outer_wall_ns,
        "energy_uj": rec.energy_uj,
    }


def _run_observed(
    runtime: rt.PersistentCgroupWorkerRuntime,
    probe_name: str,
    budget: rt.EpisodeBudgetSpec,
    **kwargs: Any,
) -> Tuple[rt.RtP01EpisodeRecord, int, int]:
    t0_w = time.perf_counter_ns()
    t0_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    rec = runtime.run_probe(probe_name, budget, **kwargs)
    t1_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t1_w = time.perf_counter_ns()
    return rec, max(0, t1_c - t0_c), max(0, t1_w - t0_w)


def run_part_a_cold_warm_amortization(
    all_raw: List[Dict[str, Any]], all_csv: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """50 sequential FAST_OK episodes on 2/8 ms budget: separates cold, warm, and N=1/10/50 amortization."""
    b2 = rt.EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=8.0, max_output_bytes=64)
    led = rt.RtP01Ledger(run_label="part_a_cold_warm_c2_w8_n50")
    recs: List[rt.RtP01EpisodeRecord] = []

    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        for i in range(50):
            rec, oc, ow = _run_observed(
                runtime,
                "FAST_OK",
                b2,
                episode_id=f"partA_fast_c2_w8_{i:02d}",
                category="PartA_ColdWarm_Fast_c2_w8",
                expected_output="42\n",
            )
            led.record(rec)
            recs.append(rec)
            all_raw.append(rec.to_dict())
            all_csv.append(_flat_row("PART_A_COLD_WARM", rec, oc, ow))

    lc = runtime.lifecycle_summary()
    summary = led.summarize(runtime_lifecycle=lc)
    cold_rec = recs[0]
    warm_recs = recs[1:]

    # Exact amortization curves at N=1, 10, 50 (always including full runtime_init + spawn + teardown!)
    amort_curve: Dict[str, Any] = {}
    for n_sub in (1, 10, 50):
        sub_comb_ns = sum(r.combined_cpu_ns for r in recs[:n_sub])
        full_ns = sub_comb_ns + lc["total_worker_lifecycle_cpu_ns"]
        amort_curve[f"N{n_sub}"] = {
            "episodes": n_sub,
            "episode_combined_sum_ms": round(sub_comb_ns / 1e6, 4),
            "lifecycle_overhead_ms": lc["total_worker_lifecycle_cpu_ms"],
            "amortized_full_lifecycle_ms_per_ep": round(full_ns / (n_sub * 1e6), 4),
            "amortized_episode_only_ms_per_ep": round(sub_comb_ns / (n_sub * 1e6), 4),
        }

    return {
        "total_episodes": len(recs),
        "cold_episode_0": {
            "direct_measured_cpu_ms": cold_rec.measured_cpu_ms,
            "direct_parent_monitor_ms": cold_rec.parent_monitor_cpu_ms,
            "direct_combined_cpu_ms": cold_rec.combined_cpu_ms,
            "attributed_spawn_cpu_ms": round(cold_rec.attributed_spawn_cpu_ns / 1e6, 4),
            "attributed_spawn_wall_ms": round(cold_rec.attributed_spawn_wall_ns / 1e6, 4),
            "episode_total_with_lifecycle_cpu_ms": cold_rec.episode_total_with_lifecycle_cpu_ms,
            "direct_comb_tol_overrun": cold_rec.combined_tolerance_cpu_overrun,
        },
        "warm_episodes_1_to_49": {
            "count": len(warm_recs),
            "measured_cpu_ms": _stats_ms([r.measured_cpu_ms for r in warm_recs]),
            "parent_monitor_cpu_ms": _stats_ms([r.parent_monitor_cpu_ms for r in warm_recs]),
            "combined_cpu_ms": _stats_ms([r.combined_cpu_ms for r in warm_recs]),
            "measured_wall_ms": _stats_ms([r.measured_wall_ms for r in warm_recs]),
            "ipc_send_cpu_ms": _stats_ms([(r.ipc_send_cpu_ns or 0) / 1e6 for r in warm_recs]),
            "combined_strict_cpu_overruns": sum(1 for r in warm_recs if r.combined_strict_cpu_overrun),
            "combined_tolerance_cpu_overruns": sum(1 for r in warm_recs if r.combined_tolerance_cpu_overrun),
            "tolerance_wall_overruns": sum(1 for r in warm_recs if r.tolerance_wall_overrun),
        },
        "amortization_curve_including_init_spawn_teardown": amort_curve,
        "runtime_lifecycle": {
            k: lc[k]
            for k in (
                "delegation_method",
                "runtime_init_cpu_ms",
                "runtime_init_wall_ms",
                "runtime_init_rusage_children_delta_ns",
                "worker_spawns_count",
                "worker_retires_count",
                "total_worker_spawn_cpu_ms",
                "total_worker_teardown_cpu_ms",
                "total_worker_lifecycle_cpu_ms",
                "worker_lifetime_conservation_all_ok",
                "max_abs_lifetime_cg_vs_wait4_diff_ns",
            )
        },
        "conserved": summary["conservation_check"]["all_conserved"],
    }


def run_part_b_pareto_production(
    all_raw: List[Dict[str, Any]], all_csv: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Formal Pareto budgets (2/8, 4/12, 8/20, 12/28, 20/44 ms), 8 configs x N=3 = 24 trials."""
    configs = [
        ("prod_warm_fast_c2_w8", "FAST_OK", {}, 2.0, 8.0, "42\n", False),
        ("prod_warm_burn05_c2_w8", "BURN_CPU_MS", {"burn_cpu_ms": 0.5}, 2.0, 8.0, "42\n", False),
        ("prod_warm_burn10_c2_w8", "BURN_CPU_MS", {"burn_cpu_ms": 1.0}, 2.0, 8.0, "42\n", False),
        ("prod_warm_burn20_c4_w12", "BURN_CPU_MS", {"burn_cpu_ms": 2.0}, 4.0, 12.0, "42\n", False),
        ("prod_warm_burn40_c8_w20", "BURN_CPU_MS", {"burn_cpu_ms": 4.0}, 8.0, 20.0, "42\n", False),
        ("prod_warm_sleep10_burn2_c12_w28", "SLEEP_MS", {"sleep_ms": 10.0, "burn_cpu_ms": 2.0}, 12.0, 28.0, "42\n", False),
        ("prod_warm_sleep12_c20_w44", "SLEEP_MS", {"sleep_ms": 12.0, "burn_cpu_ms": 0.0}, 20.0, 44.0, "42\n", False),
        ("prod_warm_abstain_b7_c4_w12", "UNIDENTIFIABLE_ABSTAIN", {"burn_cpu_ms": 0.2}, 4.0, 12.0, None, True),
    ]
    led = rt.RtP01Ledger(run_label="part_b_pareto_production")
    per_cfg: Dict[str, Any] = {}

    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        # Explicitly warm-start worker; full spawn CPU is recorded inside runtime.lifecycle_summary()!
        ws_ev = runtime.warm_start(reason="PART_B_EXPLICIT_WARM_START")
        for cid, probe, params, c_ms, w_ms, exp_out, is_unid in configs:
            bud = rt.EpisodeBudgetSpec(max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=64)
            sub: List[rt.RtP01EpisodeRecord] = []
            for t in range(3):
                rec, oc, ow = _run_observed(
                    runtime,
                    probe,
                    bud,
                    episode_id=f"{cid}#{t}",
                    category=cid,
                    probe_params=params,
                    expected_output=exp_out,
                    is_unidentifiable=is_unid,
                )
                led.record(rec)
                sub.append(rec)
                all_raw.append(rec.to_dict())
                all_csv.append(_flat_row("PART_B_PARETO_PROD", rec, oc, ow))
            per_cfg[cid] = {
                "budget_cpu_ms": c_ms,
                "budget_wall_ms": w_ms,
                "combined_ms_samples": [r.combined_cpu_ms for r in sub],
                "pmon_ms_samples": [r.parent_monitor_cpu_ms for r in sub],
                "wall_ms_samples": [r.measured_wall_ms for r in sub],
                "comb_tol_overruns": sum(1 for r in sub if r.combined_tolerance_cpu_overrun),
                "wall_tol_overruns": sum(1 for r in sub if r.tolerance_wall_overrun),
                "output_overruns": sum(1 for r in sub if r.output_byte_overrun),
            }

    lc = runtime.lifecycle_summary()
    s = led.summarize(runtime_lifecycle=lc)
    g = s["global_all_episodes"]
    return {
        "total_trials": g["total_episodes"],
        "explicit_warm_start_spawn_cpu_ms": round(ws_ev.total_cpu_ns / 1e6, 4),
        "combined_strict_cpu_overruns": g["combined_strict_cpu_overruns"],
        "combined_tolerance_cpu_overruns": g["combined_tolerance_cpu_overruns"],
        "tolerance_wall_overruns": g["tolerance_wall_overruns"],
        "output_byte_overruns": g["output_byte_overruns"],
        "zero_production_overruns": (
            g["combined_tolerance_cpu_overruns"] == 0
            and g["tolerance_wall_overruns"] == 0
            and g["output_byte_overruns"] == 0
        ),
        "amortized_episode_only_ms_per_ep": g["amortized_episode_combined_only_ms_per_episode"],
        "amortized_full_lifecycle_ms_per_ep": g["amortized_full_lifecycle_cpu_ms_per_episode"],
        "conserved": s["conservation_check"]["all_conserved"],
        "per_config": per_cfg,
    }


def run_part_c_adversarial_and_recycle(
    all_raw: List[Dict[str, Any]], all_csv: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Adversarial descendant control, sleep pmon, kill teardown tail, and dirty recycle cost (8 configs x N=2)."""
    configs = [
        ("diag_s3b_4x2ms_c4_w40", "S3B_SEQ_SHORTLIVED", {"count": 4, "each_ms": 2.0}, 4.0, 40.0),
        ("diag_s3c1_setsid_c4_w20", "S3C1_SETSID_SINGLE", {}, 4.0, 20.0),
        ("diag_s3c2_doublefork_setsid_c4_w20", "S3C2_DOUBLEFORK_SETSID", {}, 4.0, 20.0),
        ("diag_escaped_bg_daemon_c12_w28", "ESCAPED_BG_DAEMON_RETURN", {}, 12.0, 28.0),
        ("diag_spin_c2_w60", "INFINITE_CPU", {}, 2.0, 60.0),
        ("diag_spin_c4_w60", "INFINITE_CPU", {}, 4.0, 60.0),
        ("diag_sleep_kill_c5_w25", "SLEEP_STALL", {"sleep_s": 5.0}, 5.0, 25.0),
        ("diag_dirty_pollute_recycle_c8_w20", "POLLUTE_ENV", {}, 8.0, 20.0),
    ]
    led = rt.RtP01Ledger(run_label="part_c_diagnostic_adversarial")
    per_cfg: Dict[str, Any] = {}

    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        for cid, probe, params, c_ms, w_ms in configs:
            bud = rt.EpisodeBudgetSpec(max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=64)
            sub: List[rt.RtP01EpisodeRecord] = []
            for t in range(2):
                rec, oc, ow = _run_observed(
                    runtime,
                    probe,
                    bud,
                    episode_id=f"{cid}#{t}",
                    category=cid,
                    probe_params=params,
                )
                led.record(rec)
                sub.append(rec)
                all_raw.append(rec.to_dict())
                all_csv.append(_flat_row("PART_C_DIAGNOSTIC", rec, oc, ow))
            per_cfg[cid] = {
                "budget_cpu_ms": c_ms,
                "budget_wall_ms": w_ms,
                "termination_reasons": [r.termination_reason for r in sub],
                "measured_cpu_ms": [r.measured_cpu_ms for r in sub],
                "pmon_ms": [r.parent_monitor_cpu_ms for r in sub],
                "combined_ms": [r.combined_cpu_ms for r in sub],
                "trigger_combined_ms": [
                    round(r.trigger_observed_combined_cpu_ns / 1e6, 4) if r.trigger_observed_combined_cpu_ns is not None else None
                    for r in sub
                ],
                "termination_latency_ms": [r.termination_latency_ms for r in sub],
                "attributed_spawn_ms": [round(r.attributed_spawn_cpu_ns / 1e6, 4) for r in sub],
                "attributed_teardown_ms": [round(r.attributed_teardown_cpu_ns / 1e6, 4) for r in sub],
                "cgroup_procs_remaining": [r.cgroup_procs_remaining_after_cleanup for r in sub],
            }

    lc = runtime.lifecycle_summary()
    s = led.summarize(runtime_lifecycle=lc)
    return {
        "total_trials": s["global_all_episodes"]["total_episodes"],
        "hard_kills": s["global_all_episodes"]["hard_kills"],
        "worker_spawns": lc["worker_spawns_count"],
        "worker_kills": lc["worker_kills_count"],
        "total_lifecycle_cpu_ms": lc["total_worker_lifecycle_cpu_ms"],
        "max_abs_lifetime_cg_vs_wait4_diff_ns": lc["max_abs_lifetime_cg_vs_wait4_diff_ns"],
        "conserved": s["conservation_check"]["all_conserved"],
        "zero_remaining_procs": all(e["cgroup_procs_remaining"] == 0 for e in lc["events"]),
        "per_config": per_cfg,
    }


def run_part_d_mixed_amortization(
    all_raw: List[Dict[str, Any]], all_csv: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Mixed 6-episode batch with learn_calib_cpu_ms=64.8 proving zero-drift full-lifecycle amortization."""
    b12 = rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
    b4 = rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0, max_output_bytes=64)
    led = rt.RtP01Ledger(run_label="part_d_mixed_6ep_learn64_8", learn_calib_cpu_ms=64.8)

    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        specs = [
            ("d0_ok_cold", "FAST_OK", {}, b12, "Solvable", "42\n", False, False),
            ("d1_ok_warm", "FAST_OK", {}, b12, "Solvable", "42\n", False, False),
            ("d2_abstain_b7", "UNIDENTIFIABLE_ABSTAIN", {"burn_cpu_ms": 0.2}, b12, "B7_Unid", None, True, False),
            ("d3_exc", "UNHANDLED_EXCEPTION", {"burn_cpu_ms": 0.3}, b12, "Errors", None, False, False),
            ("d4_out_over", "OUTPUT_OVERFLOW", {"n_chars": 120}, b12, "OutputCheck", None, False, False),
            ("d5_s3c2_kill", "S3C2_DOUBLEFORK_SETSID", {}, b4, "Adversarial", None, False, False),
        ]
        for eid, pr, par, bud, cat, exp, is_unid, cap in specs:
            rec, oc, ow = _run_observed(
                runtime,
                pr,
                bud,
                episode_id=eid,
                category=cat,
                probe_params=par,
                expected_output=exp,
                is_unidentifiable=is_unid,
                enforce_output_cap=cap,
            )
            led.record(rec)
            all_raw.append(rec.to_dict())
            all_csv.append(_flat_row("PART_D_MIXED_AMORT", rec, oc, ow))

    lc = runtime.lifecycle_summary()
    s = led.summarize(runtime_lifecycle=lc)
    g = s["global_all_episodes"]
    return {
        "total_episodes": g["total_episodes"],
        "total_measured_cpu_ns": g["total_measured_cpu_ns"],
        "total_parent_monitor_cpu_ns": g["total_parent_monitor_cpu_ns"],
        "total_combined_cpu_ns": g["total_combined_cpu_ns"],
        "total_worker_lifecycle_cpu_ns": g["total_worker_lifecycle_cpu_ns"],
        "learn_calib_cpu_ns": g["learn_calib_cpu_ns"],
        "amortized_full_lifecycle_cpu_ms_per_episode": g["amortized_full_lifecycle_cpu_ms_per_episode"],
        "amortized_episode_combined_only_ms_per_episode": g["amortized_episode_combined_only_ms_per_episode"],
        "amortized_child_only_cpu_ms_per_episode": g["amortized_child_only_cpu_ms_per_episode"],
        "conserved": s["conservation_check"]["all_conserved"],
        "worker_lifetime_conserved": s["conservation_check"]["worker_lifetime_conserved"],
        "max_abs_lifetime_cg_vs_wait4_diff_ns": lc["max_abs_lifetime_cg_vs_wait4_diff_ns"],
    }


def main() -> None:
    t0 = time.perf_counter()
    start_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    before_children = rt._read_direct_children(os.getpid())
    all_raw: List[Dict[str, Any]] = []
    all_csv: List[Dict[str, Any]] = []

    print("=== [RT-P01 DEV BENCH 1/4] PART A: COLD vs WARM & N=1/10/50 AMORTIZATION (2/8 ms) ===")
    pa = run_part_a_cold_warm_amortization(all_raw, all_csv)
    w = pa["warm_episodes_1_to_49"]
    c0 = pa["cold_episode_0"]
    print(
        f"  Cold #0: direct_comb={c0['direct_combined_cpu_ms']}ms + spawn={c0['attributed_spawn_cpu_ms']}ms "
        f"= {c0['episode_total_with_lifecycle_cpu_ms']}ms"
    )
    print(
        f"  Warm #1..49 (n={w['count']}): child_med={w['measured_cpu_ms']['median']}ms "
        f"pmon_med={w['parent_monitor_cpu_ms']['median']}ms comb_med={w['combined_cpu_ms']['median']}ms "
        f"(max={w['combined_cpu_ms']['max']}ms) | comb_tol_over={w['combined_tolerance_cpu_overruns']}/{w['count']}"
    )
    print(
        f"  Full-lifecycle amort (incl init+spawn+teardown): "
        f"N1={pa['amortization_curve_including_init_spawn_teardown']['N1']['amortized_full_lifecycle_ms_per_ep']}ms, "
        f"N10={pa['amortization_curve_including_init_spawn_teardown']['N10']['amortized_full_lifecycle_ms_per_ep']}ms, "
        f"N50={pa['amortization_curve_including_init_spawn_teardown']['N50']['amortized_full_lifecycle_ms_per_ep']}ms"
    )

    print("\n=== [RT-P01 DEV BENCH 2/4] PART B: FORMAL PARETO WARM PRODUCTION BUDGETS (2/4/8/12/20 ms, n=24) ===")
    pb = run_part_b_pareto_production(all_raw, all_csv)
    print(
        f"  Total={pb['total_trials']} | comb_strict={pb['combined_strict_cpu_overruns']} "
        f"comb_tol={pb['combined_tolerance_cpu_overruns']} wall_tol={pb['tolerance_wall_overruns']} "
        f"out_over={pb['output_byte_overruns']} | zero_prod_overruns={pb['zero_production_overruns']} | conserved={pb['conserved']}"
    )
    for cid, info in pb["per_config"].items():
        print(
            f"    {cid:34s} ({info['budget_cpu_ms']:4.1f}/{info['budget_wall_ms']:4.1f}ms) | "
            f"comb={info['combined_ms_samples']} pmon={info['pmon_ms_samples']} over={info['comb_tol_overruns']}/3"
        )

    print("\n=== [RT-P01 DEV BENCH 3/4] PART C: ADVERSARIAL DESCENDANTS, SLEEP PMON & RECYCLE (n=16) ===")
    pc = run_part_c_adversarial_and_recycle(all_raw, all_csv)
    print(
        f"  Total={pc['total_trials']} kills={pc['hard_kills']} spawns={pc['worker_spawns']} "
        f"zero_procs={pc['zero_remaining_procs']} conserved={pc['conserved']} "
        f"max_w4_diff={pc['max_abs_lifetime_cg_vs_wait4_diff_ns']}ns"
    )
    for cid, info in pc["per_config"].items():
        print(
            f"    {cid:34s} | term={info['termination_reasons']} comb={info['combined_ms']} "
            f"pmon={info['pmon_ms']} trig={info['trigger_combined_ms']} lat={info['termination_latency_ms']}"
        )

    print("\n=== [RT-P01 DEV BENCH 4/4] PART D: MIXED FULL-LIFECYCLE AMORTIZATION (N=6, learn=64.8ms) ===")
    pd = run_part_d_mixed_amortization(all_raw, all_csv)
    print(
        f"  N={pd['total_episodes']} | full_amort={pd['amortized_full_lifecycle_cpu_ms_per_episode']}ms "
        f"ep_only_amort={pd['amortized_episode_combined_only_ms_per_episode']}ms "
        f"child_only={pd['amortized_child_only_cpu_ms_per_episode']}ms | conserved={pd['conserved']}"
    )

    after_children = rt._read_direct_children(os.getpid())
    zero_orphans = (after_children == before_children)

    _write_jsonl(DATA_DIR / "rt_p01_dev_bench_episodes_raw.jsonl", all_raw)
    _write_csv(DATA_DIR / "rt_p01_dev_bench_trials.csv", all_csv)

    summary = {
        "task_id": "RT-P01",
        "interface_version": rt.INTERFACE_VERSION,
        "runtime_architecture": rt.RUNTIME_ARCHITECTURE,
        "start_utc": start_utc,
        "end_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wall_seconds": round(time.perf_counter() - t0, 3),
        "host": {
            "platform": platform.platform(),
            "kernel": platform.release(),
            "python": platform.python_version(),
            "numpy_loaded_by_runtime": ("numpy" in sys.modules),
            "env_threads": {
                k: os.environ.get(k)
                for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
            },
        },
        "total_logged_episodes": len(all_raw),
        "zero_host_orphan_children": zero_orphans,
        "part_a_cold_warm_amortization": pa,
        "part_b_pareto_production": pb,
        "part_c_adversarial_and_recycle": pc,
        "part_d_mixed_amortization": pd,
    }
    (DATA_DIR / "rt_p01_dev_bench_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"\n=== RT-P01 DEV BENCH COMPLETE IN {summary['wall_seconds']:.2f}s (n={len(all_raw)}, zero_orphans={zero_orphans}) ===")


if __name__ == "__main__":
    main()
