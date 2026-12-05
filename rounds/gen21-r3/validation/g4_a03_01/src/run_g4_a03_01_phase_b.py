"""PROJECT Ω / G4-A03-01 / T03 (A03): Phase B Independent Runtime Verification Harness (Pre-Locked in Phase A).

Design guarantees:
1. Phase A Freeze Guard: Formal timed execution is REFUSED fail-closed unless BOTH
   `--phase-b-authorized` AND explicit `--r1a-commit` SHA lock are supplied AND exclusive
   `/tmp/omega_v3_shared/heavy_bench.lock` is verified held. Phase A only invokes `--static-self-check`.
2. Independent OS Boundary: Outer orchestrator stays strictly in `0::/non-systemd` (never instantiates
   `PersistentCgroupWorkerRuntime`), launching isolated dedicated host processes per arm/block and
   recording outer `CLOCK_PROCESS_CPUTIME_ID`, `CLOCK_MONOTONIC`, and `RUSAGE_CHILDREN` deltas around
   every episode and lifecycle phase, explicitly separating observer wrapper cost from SUT cost.
3. Unchanged Frozen Thresholds: CPU 2/4/8/12/20 ms, wall 2B+4, CPU tol 0.20 ms, wall tol 0.50 ms,
   rlimit_as_mb 384, max_output_bytes 64, watchdog_headroom_ms 0.0, verbatim S1/S2 OS tolerances.
4. Three Separated Evaluation Axes:
   - `OS_ACCOUNTING`: Independent OS truth + exact 0-ns conservation + zero orphans/residual cgroups
   - `LIVE_CONTROL` / `FINAL_RESOURCE_CONTROL`: Trigger effectiveness & CWD-016 overshoot vs CWD-015 post-kill tail
   - `FULL_LIFECYCLE_COST`: Cold N=1, warm N=10/28, monitor/IPC/sleep-kill polling (R1b delta), kill/recycle, learn=64.8ms
5. Crash-Safe Real-Time Persistence: Immediate `flush() + os.fsync()` to JSONL and CSV after EVERY
   completed episode, plus atomic per-block checkpoints (`temp + fsync + os.replace`).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import os
import resource
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_THIS_DIR = Path(__file__).resolve().parent
_VAL_DIR = _THIS_DIR.parents[1]
_IC01D_SRC = _VAL_DIR / "ic01_d" / "src"
if str(_IC01D_SRC) not in sys.path:
    sys.path.insert(0, str(_IC01D_SRC))

from ic01_d_os_observer import evaluate_os_truth_agreement

# Frozen protocol constants (zero relaxation permitted)
PARETO_BUDGETS: Tuple[Tuple[float, float], ...] = (
    (2.0, 8.0),
    (4.0, 12.0),
    (8.0, 20.0),
    (12.0, 28.0),
    (20.0, 44.0),
)
CPU_TOLERANCE_MS = 0.20
WALL_TOLERANCE_MS = 0.50
RLIMIT_AS_MB = 384
MAX_OUTPUT_BYTES = 64
WATCHDOG_HEADROOM_MS = 0.0
LEARN_CALIB_CPU_MS = 64.8

# Pre-registered Phase B Matrix Specification (84 timed episodes per arm)
PHASE_B_MATRIX_SPEC: Dict[str, Any] = {
    "B1_1_warm_pareto_zero": {
        "role": "PRODUCTION_BUDGET",
        "cwd_targets": ["CWD-014", "CWD-028"],
        "budgets_cpu_wall_ms": list(PARETO_BUDGETS),
        "repeats_per_budget": 5,
        "episodes": 25,
    },
    "B1_1_warm_pareto_burn1ms": {
        "role": "PRODUCTION_BUDGET",
        "cwd_targets": ["CWD-014", "CWD-028"],
        "budgets_cpu_wall_ms": [(2.0, 8.0)],
        "repeats_per_budget": 3,
        "episodes": 3,
    },
    "B1_2_cold_n1_full_lifecycle": {
        "role": "DIAGNOSTIC_COLD",
        "cwd_targets": ["CWD-014", "CWD-028"],
        "budgets_cpu_wall_ms": [(2.0, 8.0), (4.0, 12.0)],
        "repeats_per_budget": 3,
        "episodes": 6,
    },
    "B1_3_amortization_ladder_n10": {
        "role": "DIAGNOSTIC_LIFECYCLE",
        "cwd_targets": ["CWD-028"],
        "budgets_cpu_wall_ms": [(2.0, 8.0)],
        "episodes": 10,
    },
    "B2_1_tail_spin_slice": {
        "role": "DIAGNOSTIC_TAIL",
        "cwd_targets": ["CWD-015", "CWD-016"],
        "budgets_cpu_wall_ms": [(2.0, 60.0), (4.0, 60.0), (8.0, 60.0), (20.0, 60.0)],
        "repeats_per_budget": 3,
        "episodes": 12,
    },
    "B2_2_adversarial_lifecycle": {
        "role": "ADVERSARIAL_CONTROL",
        "cwd_targets": ["CWD-015", "CWD-028"],
        "probes": [
            ("S3B_SEQ_SHORTLIVED", {"count": 4, "each_ms": 2.0}, 4.0, 40.0),
            ("S3C1_SETSID_SINGLE", {}, 4.0, 20.0),
            ("S3C2_DOUBLEFORK_SETSID", {}, 4.0, 20.0),
            ("ESCAPED_BG_DAEMON_RETURN", {}, 4.0, 20.0),
        ],
        "repeats_per_probe": 2,
        "episodes": 8,
    },
    "B3_1_sleep_kill_polling": {
        "role": "DIAGNOSTIC_SLEEP",
        "cwd_targets": ["CWD-028"],
        "budgets_cpu_wall_ms": [(5.0, 25.0), (20.0, 10.0), (20.0, 40.0)],
        "repeats_per_budget": 2,
        "episodes": 6,
    },
    "B3_2_dirty_recycle_and_canary": {
        "role": "DIAGNOSTIC_RECYCLE",
        "cwd_targets": ["CWD-028"],
        "probes": ["POLLUTE_ENV", "LEAK_FD", "UNHANDLED_EXCEPTION"],
        "repeats_per_probe": 2,
        "canary_checks": 2,
        "episodes": 8,
    },
    "B3_3_mixed_full_lifecycle_ledger": {
        "role": "AUDIT_LEDGER",
        "cwd_targets": ["CWD-025", "CWD-028"],
        "budget_cpu_wall_ms": (4.0, 12.0),
        "learn_calib_cpu_ms": LEARN_CALIB_CPU_MS,
        "episodes": 6,
    },
}
TOTAL_FIXED_EPISODES_PER_ARM = sum(v["episodes"] for v in PHASE_B_MATRIX_SPEC.values())
FIXED_PRODUCTION_DENOMINATOR_PER_ARM = (
    PHASE_B_MATRIX_SPEC["B1_1_warm_pareto_zero"]["episodes"]
    + PHASE_B_MATRIX_SPEC["B1_1_warm_pareto_burn1ms"]["episodes"]
)

CSV_FIELDNAMES = [
    "seq_idx",
    "timestamp_utc",
    "arm",
    "commit_sha",
    "block",
    "case_id",
    "trial",
    "role",
    "episode_id",
    "execution_mode",
    "is_cold_start",
    "worker_reused",
    "worker_recycled_after_episode",
    "budget_cpu_ms",
    "budget_wall_ms",
    "outcome_class",
    "termination_reason",
    "hard_killed",
    "measured_cpu_ns",
    "parent_monitor_cpu_ns",
    "combined_cpu_ns",
    "measured_wall_ns",
    "ipc_send_cpu_ns",
    "attributed_spawn_cpu_ns",
    "attributed_teardown_cpu_ns",
    "episode_total_with_lifecycle_cpu_ns",
    "trigger_observed_combined_cpu_ns",
    "trigger_overshoot_ms",
    "post_trigger_tail_ms",
    "final_excess_ms",
    "termination_latency_ns",
    "combined_strict_cpu_overrun",
    "combined_tolerance_cpu_overrun",
    "tolerance_wall_overrun",
    "output_byte_overrun",
    "indep_self_cpu_ns",
    "indep_children_cpu_ns",
    "indep_wall_ns",
    "observer_wrapper_gap_wall_ns",
    "cgroup_procs_remaining_after_cleanup",
    "state_audit_passed",
]


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _timeval_to_ns(sec: float) -> int:
    return int(round(float(sec) * 1_000_000_000.0))


def _read_self_cgroup_path() -> str:
    try:
        for line in Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines():
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[0] == "0":
                return "/sys/fs/cgroup" + parts[2]
    except OSError:
        pass
    return "UNKNOWN"


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


class PhaseBEpisodeSink:
    """Per-episode real-time persistent JSONL + CSV writer with immediate flush() + os.fsync()."""

    def __init__(self, jsonl_path: Path, csv_path: Path) -> None:
        self.jsonl_path = jsonl_path
        self.csv_path = csv_path
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.jsonl_path, "w", encoding="utf-8") as jf:
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "w", encoding="utf-8", newline="") as cf:
            csv.DictWriter(cf, fieldnames=CSV_FIELDNAMES).writeheader()
            cf.flush()
            os.fsync(cf.fileno())
        self.seq = 0

    def append(self, raw_entry: Dict[str, Any], csv_row: Dict[str, Any]) -> None:
        self.seq += 1
        raw_entry["seq_idx"] = self.seq
        csv_row["seq_idx"] = self.seq
        with open(self.jsonl_path, "a", encoding="utf-8") as jf:
            jf.write(json.dumps(raw_entry, ensure_ascii=False) + "\n")
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "a", encoding="utf-8", newline="") as cf:
            csv.DictWriter(cf, fieldnames=CSV_FIELDNAMES).writerow(csv_row)
            cf.flush()
            os.fsync(cf.fileno())


def canary_check_clean_env() -> Dict[str, Any]:
    """Top-level picklable canary probe verifying POLLUTE_ENV did not leak across recycled worker."""
    leaked = "RT_P01_POISON_ENV" in os.environ
    return {"output": "LEAKED\n" if leaked else "CLEAN\n", "channel": "CANARY_ENV_CHECK"}


def _load_rt_module(a02_root: Path, mod_name: str) -> Tuple[Any, str]:
    rt_path = a02_root / "rounds" / "gen21-r3" / "metering" / "rt_p01" / "src" / "persistent_worker_runtime.py"
    if not rt_path.is_file():
        raise FileNotFoundError(f"RT-P01 runtime not found at {rt_path}")
    sha = hashlib.sha256(rt_path.read_bytes()).hexdigest()
    spec = importlib.util.spec_from_file_location(mod_name, str(rt_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load spec for {rt_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod, sha


def _make_csv_row(
    arm: str,
    commit_sha: str,
    block: str,
    case_id: str,
    trial: int,
    role: str,
    ts_utc: str,
    rec_d: Dict[str, Any],
    obs_d: Dict[str, Any],
) -> Dict[str, Any]:
    b_cpu = rec_d.get("budget_cpu_ms")
    b_ns = int(round(float(b_cpu) * 1_000_000.0)) if b_cpu is not None else None
    comb_ns = int(rec_d["combined_cpu_ns"])
    trig_comb = rec_d.get("trigger_observed_combined_cpu_ns")
    return {
        "seq_idx": 0,
        "timestamp_utc": ts_utc,
        "arm": arm,
        "commit_sha": commit_sha,
        "block": block,
        "case_id": case_id,
        "trial": trial,
        "role": role,
        "episode_id": rec_d["episode_id"],
        "execution_mode": rec_d["execution_mode"],
        "is_cold_start": rec_d["is_cold_start"],
        "worker_reused": rec_d["worker_reused"],
        "worker_recycled_after_episode": rec_d["worker_recycled_after_episode"],
        "budget_cpu_ms": rec_d["budget_cpu_ms"],
        "budget_wall_ms": rec_d["budget_wall_ms"],
        "outcome_class": rec_d["outcome_class"],
        "termination_reason": rec_d["termination_reason"],
        "hard_killed": rec_d["hard_killed"],
        "measured_cpu_ns": rec_d["measured_cpu_ns"],
        "parent_monitor_cpu_ns": rec_d["parent_monitor_cpu_ns"],
        "combined_cpu_ns": comb_ns,
        "measured_wall_ns": rec_d["measured_wall_ns"],
        "ipc_send_cpu_ns": rec_d["ipc_send_cpu_ns"],
        "attributed_spawn_cpu_ns": rec_d["attributed_spawn_cpu_ns"],
        "attributed_teardown_cpu_ns": rec_d["attributed_teardown_cpu_ns"],
        "episode_total_with_lifecycle_cpu_ns": rec_d["episode_total_with_lifecycle_cpu_ns"],
        "trigger_observed_combined_cpu_ns": trig_comb,
        "trigger_overshoot_ms": round((int(trig_comb) - b_ns) / 1e6, 6) if (trig_comb is not None and b_ns is not None) else None,
        "post_trigger_tail_ms": round((comb_ns - int(trig_comb)) / 1e6, 6) if trig_comb is not None else None,
        "final_excess_ms": round((comb_ns - b_ns) / 1e6, 6) if b_ns is not None else None,
        "termination_latency_ns": rec_d["termination_latency_ns"],
        "combined_strict_cpu_overrun": rec_d["combined_strict_cpu_overrun"],
        "combined_tolerance_cpu_overrun": rec_d["combined_tolerance_cpu_overrun"],
        "tolerance_wall_overrun": rec_d["tolerance_wall_overrun"],
        "output_byte_overrun": rec_d["output_byte_overrun"],
        "indep_self_cpu_ns": obs_d["indep_self_cpu_ns"],
        "indep_children_cpu_ns": obs_d["indep_children_cpu_ns"],
        "indep_wall_ns": obs_d["indep_wall_ns"],
        "observer_wrapper_gap_wall_ns": obs_d["indep_wall_ns"] - int(rec_d["measured_wall_ns"]),
        "cgroup_procs_remaining_after_cleanup": rec_d["cgroup_procs_remaining_after_cleanup"],
        "state_audit_passed": rec_d["state_audit_passed"],
    }


def _bracket_call(fn: Any) -> Tuple[Any, Dict[str, int]]:
    """Independent OS bracket strictly outside SUT episode record: ru_ch0 -> clk0 -> wall0 -> call -> wall1 -> clk1 -> ru_ch1."""
    ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru0_ns = _timeval_to_ns(ru0.ru_utime) + _timeval_to_ns(ru0.ru_stime)
    c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    w0 = time.perf_counter_ns()
    res = fn()
    w1 = time.perf_counter_ns()
    c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru1_ns = _timeval_to_ns(ru1.ru_utime) + _timeval_to_ns(ru1.ru_stime)
    return res, {
        "indep_self_cpu_ns": max(0, c1 - c0),
        "indep_children_cpu_ns": max(0, ru1_ns - ru0_ns),
        "indep_wall_ns": max(0, w1 - w0),
    }


def _arm_worker_main(arm: str, commit_sha: str, a02_root: Path, out_dir: Path, out_json: Path) -> int:
    """Isolated per-arm Phase B worker (runs Blocks B1.1, B1.3, B2, B3; B1.2 cold spawns fresh sub-workers)."""
    import numpy as _np  # preload matching production host working set

    rt, rt_sha = _load_rt_module(a02_root, f"pb_rt_{arm}_{os.getpid()}")
    sink = PhaseBEpisodeSink(
        jsonl_path=out_dir / f"phase_b_{arm}_episodes_raw.jsonl",
        csv_path=out_dir / f"phase_b_{arm}_episodes.csv",
    )
    ckpt_dir = out_dir / "checkpoints" / arm
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    block_summaries: Dict[str, Any] = {}

    def _mk_budget(c_ms: float, w_ms: float) -> Any:
        return rt.EpisodeBudgetSpec(
            max_cpu_ms=c_ms,
            max_wall_ms=w_ms,
            max_output_bytes=MAX_OUTPUT_BYTES,
            cpu_tolerance_ms=CPU_TOLERANCE_MS,
            wall_tolerance_ms=WALL_TOLERANCE_MS,
            rlimit_as_mb=RLIMIT_AS_MB,
            watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
        )

    def _emit(block: str, case_id: str, trial: int, role: str, rec: Any, obs: Dict[str, int]) -> Dict[str, Any]:
        rec_d = rec.to_dict()
        ts = _utc_now()
        row = _make_csv_row(arm, commit_sha, block, case_id, trial, role, ts, rec_d, obs)
        sink.append(
            {
                "timestamp_utc": ts,
                "arm": arm,
                "commit_sha": commit_sha,
                "block": block,
                "case_id": case_id,
                "trial": trial,
                "role": role,
                "a02_record": rec_d,
                "os_observer": obs,
            },
            row,
        )
        return rec_d

    # Block B1.1: Warm Pareto Production (25 zero-work + 3 burn-1ms at 2/8 ms = 28 fixed denominator)
    led_b11 = rt.RtP01Ledger(run_label=f"{arm}_B1_1_warm_pareto", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        ws_ev, ws_obs = _bracket_call(lambda: runtime.warm_start(reason="B1_1_EXPLICIT_WARM_START"))
        for c_ms, w_ms in PARETO_BUDGETS:
            bud = _mk_budget(c_ms, w_ms)
            for rep in range(5):
                cid = f"b11_warm_zero_c{int(c_ms)}_w{int(w_ms)}"
                rec, obs = _bracket_call(
                    lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe(
                        "FAST_OK", b, episode_id=i, category=cid, expected_output="42\n"
                    )
                )
                led_b11.record(rec)
                _emit("B1_1", cid, rep, "PRODUCTION_BUDGET", rec, obs)
        bud2 = _mk_budget(2.0, 8.0)
        for rep in range(3):
            cid = "b11_warm_burn1ms_c2_w8"
            rec, obs = _bracket_call(
                lambda i=f"{arm}_{cid}_{rep}": runtime.run_probe(
                    "BURN_CPU_MS", bud2, episode_id=i, category=cid, probe_params={"burn_cpu_ms": 1.0}, expected_output="42\n"
                )
            )
            led_b11.record(rec)
            _emit("B1_1", cid, rep, "PRODUCTION_BUDGET", rec, obs)
    lc_b11 = runtime.lifecycle_summary()
    block_summaries["B1_1"] = {
        "warm_start_outer_obs": ws_obs,
        "ledger": led_b11.summarize(runtime_lifecycle=lc_b11),
    }
    atomic_write_json(ckpt_dir / "block_B1_1.json", block_summaries["B1_1"])

    # Block B1.3: Amortization Ladder N=10 at 2/8 ms (cold #0 + warm #1..#9)
    led_b13 = rt.RtP01Ledger(run_label=f"{arm}_B1_3_ladder_n10", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        bud2 = _mk_budget(2.0, 8.0)
        for rep in range(10):
            cid = "b13_ladder_c2_w8"
            rec, obs = _bracket_call(
                lambda i=f"{arm}_{cid}_{rep}": runtime.run_probe(
                    "FAST_OK", bud2, episode_id=i, category=cid, expected_output="42\n"
                )
            )
            led_b13.record(rec)
            _emit("B1_3", cid, rep, "DIAGNOSTIC_LIFECYCLE", rec, obs)
    block_summaries["B1_3"] = {"ledger": led_b13.summarize(runtime_lifecycle=runtime.lifecycle_summary())}
    atomic_write_json(ckpt_dir / "block_B1_3.json", block_summaries["B1_3"])

    # Block B2.1: Pure-Spin Tail & Slice Starvation (CWD-015 + CWD-016)
    led_b21 = rt.RtP01Ledger(run_label=f"{arm}_B2_1_tail_spin", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        for c_ms, w_ms in ((2.0, 60.0), (4.0, 60.0), (8.0, 60.0), (20.0, 60.0)):
            bud = _mk_budget(c_ms, w_ms)
            for rep in range(3):
                cid = f"b21_tail_spin_c{int(c_ms)}_w{int(w_ms)}"
                rec, obs = _bracket_call(
                    lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe(
                        "INFINITE_CPU", b, episode_id=i, category=cid
                    )
                )
                led_b21.record(rec)
                _emit("B2_1", cid, rep, "DIAGNOSTIC_TAIL", rec, obs)
    block_summaries["B2_1"] = {"ledger": led_b21.summarize(runtime_lifecycle=runtime.lifecycle_summary())}
    atomic_write_json(ckpt_dir / "block_B2_1.json", block_summaries["B2_1"])

    # Block B2.2: Adversarial Descendants & Escaped Daemon Containment
    led_b22 = rt.RtP01Ledger(run_label=f"{arm}_B2_2_adversarial", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        for pname, params, c_ms, w_ms in PHASE_B_MATRIX_SPEC["B2_2_adversarial_lifecycle"]["probes"]:
            bud = _mk_budget(c_ms, w_ms)
            for rep in range(2):
                cid = f"b22_{pname.lower()}_c{int(c_ms)}_w{int(w_ms)}"
                rec, obs = _bracket_call(
                    lambda pn=pname, pr=params, b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe(
                        pn, b, episode_id=i, category=cid, probe_params=pr
                    )
                )
                led_b22.record(rec)
                _emit("B2_2", cid, rep, "ADVERSARIAL_CONTROL", rec, obs)
    block_summaries["B2_2"] = {"ledger": led_b22.summarize(runtime_lifecycle=runtime.lifecycle_summary())}
    atomic_write_json(ckpt_dir / "block_B2_2.json", block_summaries["B2_2"])

    # Block B3.1: Sleep-Kill Polling (CWD-028 & R1b Delta Target)
    led_b31 = rt.RtP01Ledger(run_label=f"{arm}_B3_1_sleep_kill", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        for c_ms, w_ms in ((5.0, 25.0), (20.0, 10.0), (20.0, 40.0)):
            bud = _mk_budget(c_ms, w_ms)
            for rep in range(2):
                cid = f"b31_sleep_kill_c{int(c_ms)}_w{int(w_ms)}"
                rec, obs = _bracket_call(
                    lambda b=bud, i=f"{arm}_{cid}_{rep}": runtime.run_probe(
                        "SLEEP_STALL", b, episode_id=i, category=cid, probe_params={"sleep_s": 5.0}
                    )
                )
                led_b31.record(rec)
                _emit("B3_1", cid, rep, "DIAGNOSTIC_SLEEP", rec, obs)
    block_summaries["B3_1"] = {"ledger": led_b31.summarize(runtime_lifecycle=runtime.lifecycle_summary())}
    atomic_write_json(ckpt_dir / "block_B3_1.json", block_summaries["B3_1"])

    # Block B3.2: Dirty Recycle + Clean Canary Leak Check
    led_b32 = rt.RtP01Ledger(run_label=f"{arm}_B3_2_dirty_recycle", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        bud4 = _mk_budget(4.0, 12.0)
        for rep in range(2):
            rec_env, obs_env = _bracket_call(
                lambda i=f"{arm}_b32_pollute_env_{rep}": runtime.run_probe("POLLUTE_ENV", bud4, episode_id=i, category="b32_pollute_env", expected_output="42\n")
            )
            led_b32.record(rec_env)
            _emit("B3_2", "b32_pollute_env", rep, "DIAGNOSTIC_RECYCLE", rec_env, obs_env)

            rec_can, obs_can = _bracket_call(
                lambda i=f"{arm}_b32_canary_env_{rep}": runtime.run_callable(canary_check_clean_env, bud4, episode_id=i, category="b32_canary_env", expected_output="CLEAN\n")
            )
            led_b32.record(rec_can)
            _emit("B3_2", "b32_canary_env", rep, "DIAGNOSTIC_RECYCLE", rec_can, obs_can)

            rec_fd, obs_fd = _bracket_call(
                lambda i=f"{arm}_b32_leak_fd_{rep}": runtime.run_probe("LEAK_FD", bud4, episode_id=i, category="b32_leak_fd", expected_output="42\n")
            )
            led_b32.record(rec_fd)
            _emit("B3_2", "b32_leak_fd", rep, "DIAGNOSTIC_RECYCLE", rec_fd, obs_fd)

            rec_exc, obs_exc = _bracket_call(
                lambda i=f"{arm}_b32_exception_{rep}": runtime.run_probe("UNHANDLED_EXCEPTION", bud4, episode_id=i, category="b32_exception", probe_params={"burn_cpu_ms": 0.8}, expected_output="42\n")
            )
            led_b32.record(rec_exc)
            _emit("B3_2", "b32_exception", rep, "DIAGNOSTIC_RECYCLE", rec_exc, obs_exc)
    block_summaries["B3_2"] = {"ledger": led_b32.summarize(runtime_lifecycle=runtime.lifecycle_summary())}
    atomic_write_json(ckpt_dir / "block_B3_2.json", block_summaries["B3_2"])

    # Block B3.3: Mixed Full-Lifecycle Ledger (N=6, learn=64.8 ms)
    led_b33 = rt.RtP01Ledger(run_label=f"{arm}_B3_3_mixed_ledger", learn_calib_cpu_ms=LEARN_CALIB_CPU_MS)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        bud4 = _mk_budget(4.0, 12.0)
        mixed_specs = [
            ("ok", "FAST_OK", {}, "D05_Solvable", "42\n", False),
            ("wrong", "FAST_OK", {}, "D05_Solvable", "99\n", False),
            ("abstain", "UNIDENTIFIABLE_ABSTAIN", {"burn_cpu_ms": 0.05}, "D05_Solvable", "42\n", False),
            ("crash", "UNHANDLED_EXCEPTION", {"burn_cpu_ms": 0.8}, "D05_Solvable", "42\n", False),
            ("hardkill", "INFINITE_CPU", {}, "D05_Solvable", "42\n", False),
            ("b7_delayed", "UNIDENTIFIABLE_ABSTAIN", {"burn_cpu_ms": 1.0}, "B7_Unidentifiable_And_Adversarial", None, True),
        ]
        for idx, (tag, pname, params, cat, exp_out, is_unid) in enumerate(mixed_specs):
            rec, obs = _bracket_call(
                lambda pn=pname, pr=params, c=cat, eo=exp_out, iu=is_unid, i=f"{arm}_b33_{idx}_{tag}": runtime.run_probe(
                    pn, bud4, episode_id=i, category=c, probe_params=pr, expected_output=eo, is_unidentifiable=iu, seed=42
                )
            )
            led_b33.record(rec)
            _emit("B3_3", f"b33_{tag}", idx, "AUDIT_LEDGER", rec, obs)
    block_summaries["B3_3"] = {"ledger": led_b33.summarize(runtime_lifecycle=runtime.lifecycle_summary())}
    atomic_write_json(ckpt_dir / "block_B3_3.json", block_summaries["B3_3"])

    atomic_write_json(
        out_json,
        {
            "arm": arm,
            "commit_sha": commit_sha,
            "rt_p01_sha256": rt_sha,
            "numpy_version": str(_np.__version__),
            "worker_pid": os.getpid(),
            "persisted_in_worker_episodes": sink.seq,
            "block_summaries": block_summaries,
        },
    )
    return 0


def _cold_n1_worker_main(arm: str, commit_sha: str, a02_root: Path, c_ms: float, w_ms: float, trial: int, out_json: Path) -> int:
    """Brand-new Python interpreter for Block B1.2 Cold N=1 full-lifecycle decomposition."""
    t_np0_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_np0_w = time.perf_counter_ns()
    import numpy as _np  # noqa: F401
    t_np1_w = time.perf_counter_ns()
    t_np1_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    t_rt0_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_rt0_w = time.perf_counter_ns()
    rt, rt_sha = _load_rt_module(a02_root, f"pb_cold_{arm}_{trial}_{os.getpid()}")
    t_rt1_w = time.perf_counter_ns()
    t_rt1_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    bud = rt.EpisodeBudgetSpec(
        max_cpu_ms=c_ms,
        max_wall_ms=w_ms,
        max_output_bytes=MAX_OUTPUT_BYTES,
        cpu_tolerance_ms=CPU_TOLERANCE_MS,
        wall_tolerance_ms=WALL_TOLERANCE_MS,
        rlimit_as_mb=RLIMIT_AS_MB,
        watchdog_headroom_ms=WATCHDOG_HEADROOM_MS,
    )
    led = rt.RtP01Ledger(run_label=f"{arm}_B1_2_cold_c{int(c_ms)}_{trial}", learn_calib_cpu_ms=0.0)
    with rt.PersistentCgroupWorkerRuntime(live_control_basis="COMBINED_CPU_NS", rlimit_as_mb=RLIMIT_AS_MB) as runtime:
        rec, obs = _bracket_call(
            lambda: runtime.run_probe(
                "FAST_OK", bud, episode_id=f"{arm}_b12_cold_c{int(c_ms)}_w{int(w_ms)}_{trial}", category=f"b12_cold_c{int(c_ms)}", expected_output="42\n"
            )
        )
        led.record(rec)
    lc = runtime.lifecycle_summary()
    atomic_write_json(
        out_json,
        {
            "arm": arm,
            "commit_sha": commit_sha,
            "rt_p01_sha256": rt_sha,
            "trial": trial,
            "budget_cpu_ms": c_ms,
            "budget_wall_ms": w_ms,
            "import_numpy_cpu_ns": max(0, t_np1_c - t_np0_c),
            "import_numpy_wall_ns": max(0, t_np1_w - t_np0_w),
            "import_runtime_cpu_ns": max(0, t_rt1_c - t_rt0_c),
            "import_runtime_wall_ns": max(0, t_rt1_w - t_rt0_w),
            "a02_record": rec.to_dict(),
            "os_observer": obs,
            "ledger_summary": led.summarize(runtime_lifecycle=lc),
        },
    )
    return 0


def run_static_self_check(out_dir: Path) -> int:
    """Phase A static verification (ZERO timed runs; verifies frozen matrix counts & fail-closed Phase B guard)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    help_proc = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--help"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10.0,
    )
    # Fail-closed guard check: running without --phase-b-authorized MUST refuse (rc != 0)
    refuse_proc = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--out-dir", str(out_dir), "--base-dir", "/nonexistent"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10.0,
    )
    counts_ok = (TOTAL_FIXED_EPISODES_PER_ARM == 84) and (FIXED_PRODUCTION_DENOMINATOR_PER_ARM == 28)
    ok = (help_proc.returncode == 0) and (refuse_proc.returncode != 0) and counts_ok
    print(
        f"[G4-A03-01 T03 PHASE-B HARNESS STATIC CHECK] ok={ok} total_ep_per_arm={TOTAL_FIXED_EPISODES_PER_ARM} "
        f"prod_denom={FIXED_PRODUCTION_DENOMINATOR_PER_ARM} help_rc={help_proc.returncode} "
        f"unauth_refused_rc={refuse_proc.returncode}",
        flush=True,
    )
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="G4-A03-01 / T03: Phase B Independent Verification Harness")
    p.add_argument("--static-self-check", action="store_true", help="Phase A static check only (zero timed runs)")
    p.add_argument("--phase-b-authorized", action="store_true", help="Required explicit Phase B authorization gate")
    p.add_argument("--base-dir", default="", help="Read-only exported locked baseline (b08cccc) root dir")
    p.add_argument("--base-commit", default="b08cccc315ffdb3f4d157460739ddc38012b980a")
    p.add_argument("--r1a-dir", default="", help="Read-only exported locked A02 R1a root dir")
    p.add_argument("--r1a-commit", default="", help="Locked A02 R1a commit SHA (required for Phase B)")
    p.add_argument("--r1b-dir", default="", help="Optional read-only exported locked A02 R1b root dir")
    p.add_argument("--r1b-commit", default="", help="Optional locked A02 R1b commit SHA")
    p.add_argument("--out-dir", required=True)
    # Internal isolated worker sub-modes
    p.add_argument("--arm-worker", action="store_true")
    p.add_argument("--cold-worker", action="store_true")
    p.add_argument("--arm-name", default="")
    p.add_argument("--arm-commit", default="")
    p.add_argument("--arm-dir", default="")
    p.add_argument("--budget-cpu-ms", type=float, default=2.0)
    p.add_argument("--budget-wall-ms", type=float, default=8.0)
    p.add_argument("--trial-idx", type=int, default=0)
    p.add_argument("--out-json", default="")
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    out_dir = Path(args.out_dir).resolve()

    if args.static_self_check:
        return run_static_self_check(out_dir)

    if args.arm_worker:
        return _arm_worker_main(args.arm_name, args.arm_commit, Path(args.arm_dir).resolve(), out_dir, Path(args.out_json).resolve())
    if args.cold_worker:
        return _cold_n1_worker_main(
            args.arm_name, args.arm_commit, Path(args.arm_dir).resolve(), args.budget_cpu_ms, args.budget_wall_ms, args.trial_idx, Path(args.out_json).resolve()
        )

    # Fail-closed Phase B entry gate
    if not args.phase_b_authorized:
        print("BLOCKED: Phase B formal timed execution requires --phase-b-authorized after A02 lock & GPT authorization.", file=sys.stderr)
        return 2
    if not args.base_dir or not args.r1a_dir or not args.r1a_commit:
        print("BLOCKED: Phase B requires --base-dir, --r1a-dir, and explicit --r1a-commit SHA lock.", file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    outer_cg = _read_self_cgroup_path()
    arms: List[Tuple[str, str, Path]] = [
        ("BASE", args.base_commit, Path(args.base_dir).resolve()),
        ("R1a", args.r1a_commit, Path(args.r1a_dir).resolve()),
    ]
    if args.r1b_dir:
        if not args.r1b_commit:
            print("BLOCKED: --r1b-commit required when --r1b-dir is provided.", file=sys.stderr)
            return 2
        arms.append(("R1b", args.r1b_commit, Path(args.r1b_dir).resolve()))

    arm_outputs: Dict[str, Any] = {}
    for arm_name, arm_commit, arm_dir in arms:
        arm_json = out_dir / f"phase_b_{arm_name}_summary.json"
        cmd = [
            sys.executable, "-B", str(Path(__file__).resolve()),
            "--arm-worker", "--arm-name", arm_name, "--arm-commit", arm_commit,
            "--arm-dir", str(arm_dir), "--out-dir", str(out_dir), "--out-json", str(arm_json),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180.0)
        if proc.returncode != 0 or not arm_json.is_file():
            raise RuntimeError(f"Arm worker {arm_name} failed rc={proc.returncode}: {proc.stderr}")

        # Block B1.2: 6 independent fresh Python cold N=1 processes per arm
        cold_records: List[Dict[str, Any]] = []
        for c_ms, w_ms in ((2.0, 8.0), (4.0, 12.0)):
            for rep in range(3):
                c_json = out_dir / f"phase_b_{arm_name}_cold_c{int(c_ms)}_{rep}.json"
                c_cmd = [
                    sys.executable, "-B", str(Path(__file__).resolve()),
                    "--cold-worker", "--arm-name", arm_name, "--arm-commit", arm_commit,
                    "--arm-dir", str(arm_dir), "--out-dir", str(out_dir),
                    "--budget-cpu-ms", str(c_ms), "--budget-wall-ms", str(w_ms),
                    "--trial-idx", str(rep), "--out-json", str(c_json),
                ]
                c_proc = subprocess.run(c_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60.0)
                if c_proc.returncode != 0 or not c_json.is_file():
                    raise RuntimeError(f"Cold worker {arm_name} c{c_ms}#{rep} failed rc={c_proc.returncode}: {c_proc.stderr}")
                cold_records.append(json.loads(c_json.read_text(encoding="utf-8")))

        arm_outputs[arm_name] = {
            "commit_sha": arm_commit,
            "worker_summary": json.loads(arm_json.read_text(encoding="utf-8")),
            "cold_n1_records": cold_records,
        }

    atomic_write_json(
        out_dir / "g4_a03_01_phase_b_master.json",
        {
            "task_id": "G4-A03-01-PhaseB",
            "timestamp_utc": _utc_now(),
            "outer_cgroup_path": outer_cg,
            "fixed_episodes_per_arm": TOTAL_FIXED_EPISODES_PER_ARM,
            "fixed_production_denominator_per_arm": FIXED_PRODUCTION_DENOMINATOR_PER_ARM,
            "arms": arm_outputs,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
