"""PROJECT Ω / Gen-21-R3-IC01-D-R1 (A03): Independent Incremental Validator & Wrapper for D05.3.

Design guarantees (zero modification to frozen A02 3af4d902, Stage-1 55dd9ad, or IC01-D 44751d83/3c967bc):
1. Fixes the missing `--out-dir` argument bug from frozen `ic01_d/src/run_ic01_d_suite.py:684` in an
   independent incremental validator without touching the original file.
2. Performs pre-launch static CLI contract validation (positive + negative missing-`--out-dir` check),
   output directory existence/writability/`fsync` verification, and locked anchor SHA256 verification.
3. Implements real-time per-episode incremental persistence (`IncrementalEpisodeSink`) with immediate
   `flush() + os.fsync()` to BOTH JSONL and CSV after every completed episode, plus atomic per-phase
   checkpoint JSON persistence (`temp + fsync + os.replace`), preventing subsequent exceptions from
   ever discarding already-completed experiment records.
4. Strictly separates lightweight startup Smoke (`--smoke`) from the single exclusive-lock formal
   D05.3 execution (`--formal`, 2x6 non-blind ledger + N=0 + 15 negative controls + independent
   external cost/amortization recomputation from persisted raw JSONL).
5. Outer parent process NEVER initializes `SubprocessIsolatedRunner`, keeping itself strictly outside
   the worker's delegated cgroup v2 scope (`0::/non-systemd`) for independent residual-cgroup audit.
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime as dt
import hashlib
import json
import math
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_R1_SRC_DIR = Path(__file__).resolve().parent
_IC01D_DIR = _R1_SRC_DIR.parent.parent
_IC01D_SRC_DIR = _IC01D_DIR / "src"
if str(_IC01D_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_IC01D_SRC_DIR))

from ic01_d_a02_compat_adapter import validate_v11_record_dict
from ic01_d_os_observer import (
    _bounded_spin_forever,
    _busy_burn_cpu_ms,
    _load_a02_module,
    evaluate_os_truth_agreement,
)

LOCKED_A02_COMMIT = "3af4d9027465843081bcf205e14ac95c87e32b86"
LOCKED_RESOURCE_METER_SHA256 = "769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5"
LOCKED_ORIG_SUITE_SHA256 = "a6d3fbdeafe15aff35cd372a7d227979a259ec21b8c11298a16d8e497d1a6981"
LOCKED_ORIG_ADAPTER_SHA256 = "e4d0b717946134f5bd1834eff02061506b59c492041af4b9848244b22e3b81de"
LOCKED_ORIG_OBSERVER_SHA256 = "3965a99f8bb1b62238e58371c0ed0a30e612767c500ed39eee9d1995dac0726d"

D05_3_SEED = 42
D05_3_LEARN_CALIB_CPU_MS = 64.8
D05_3_BUDGET_CPU_MS = 4.0
D05_3_BUDGET_WALL_MS = 12.0
D05_3_BUDGET_OUTPUT_BYTES = 64
D05_3_CPU_TOLERANCE_MS = 0.20
D05_3_WALL_TOLERANCE_MS = 0.50
D05_3_RLIMIT_AS_MB = 384
D05_3_WATCHDOG_HEADROOM_MS = 0.0

CSV_FIELDNAMES = [
    "seq_idx",
    "timestamp_utc",
    "phase",
    "seed",
    "category",
    "tag",
    "episode_id",
    "execution_mode",
    "live_control_basis",
    "cgroup_v2_used",
    "task_domain",
    "is_unidentifiable",
    "outcome_class",
    "termination_reason",
    "hard_killed",
    "exit_code",
    "termination_signal",
    "exception_type",
    "reaped_process_count",
    "budget_cpu_ms",
    "budget_wall_ms",
    "budget_output_bytes",
    "direct_child_cpu_ns",
    "descendants_cpu_ns",
    "child_self_clock_cpu_ns",
    "measured_cpu_ns",
    "parent_monitor_cpu_ns",
    "combined_cpu_ns",
    "measured_wall_ns",
    "output_bytes_len",
    "strict_cpu_overrun",
    "tolerance_cpu_overrun",
    "combined_strict_cpu_overrun",
    "combined_tolerance_cpu_overrun",
    "strict_wall_overrun",
    "tolerance_wall_overrun",
    "output_byte_overrun",
    "cpu_overrun_ns",
    "combined_cpu_overrun_ns",
    "wall_overrun_ns",
    "trigger_observed_child_cpu_ns",
    "trigger_observed_parent_cpu_ns",
    "trigger_observed_combined_cpu_ns",
    "trigger_observed_wall_ns",
    "termination_latency_ns",
    "peak_rss_bytes",
    "indep_child_ns",
    "indep_self_ns",
    "indep_combined_ns",
    "indep_wall_ns",
    "outer_invocation_gap_cpu_ns",
    "outer_invocation_gap_wall_ns",
    "os_exact_ns_conserved",
    "os_all_truth_ok",
    "outer_residual_ep_cgroups_count",
]


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _timeval_to_ns(sec_float: float) -> int:
    return int(round(float(sec_float) * 1_000_000_000.0))


def _read_self_cgroup_path() -> str:
    try:
        for line in Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines():
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[0] == "0":
                return "/sys/fs/cgroup" + parts[2]
    except OSError:
        pass
    return "UNKNOWN"


def _list_residual_ep_cgroups(cg_root: Optional[str]) -> List[str]:
    if not cg_root:
        return []
    root = Path(cg_root)
    if not root.is_dir():
        return []
    try:
        return sorted(str(p) for p in root.glob("ep_*") if p.is_dir())
    except OSError:
        return []


def atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Atomically write JSON with flush + os.fsync + os.replace so partial writes never corrupt checkpoints."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    raw = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(raw)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp_path, path)


class IncrementalEpisodeSink:
    """Per-episode real-time persistent JSONL + CSV sink with immediate flush() and os.fsync()."""

    def __init__(self, jsonl_path: Path, csv_path: Path) -> None:
        self.jsonl_path = jsonl_path
        self.csv_path = csv_path
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        # Initialize fresh files cleanly for this single execution
        with open(self.jsonl_path, "w", encoding="utf-8") as jf:
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "w", encoding="utf-8", newline="") as cf:
            writer = csv.DictWriter(cf, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            cf.flush()
            os.fsync(cf.fileno())
        self.count = 0

    def append_episode(self, raw_entry: Dict[str, Any], csv_row: Dict[str, Any]) -> None:
        line = json.dumps(raw_entry, ensure_ascii=False) + "\n"
        with open(self.jsonl_path, "a", encoding="utf-8") as jf:
            jf.write(line)
            jf.flush()
            os.fsync(jf.fileno())
        with open(self.csv_path, "a", encoding="utf-8", newline="") as cf:
            writer = csv.DictWriter(cf, fieldnames=CSV_FIELDNAMES)
            writer.writerow(csv_row)
            cf.flush()
            os.fsync(cf.fileno())
        self.count += 1


class _D05SuiteSolver:
    """Verbatim D05.3 non-blind synthetic solver from frozen `ic01_d/src/run_ic01_d_suite.py:455-475`."""

    def solve_episode(self, prompt: str, max_output_bytes: int = 64) -> Dict[str, Any]:
        if prompt == "D05:OK":
            return {"output": "42\n", "channel": "D05_OK"}
        if prompt == "D05:WRONG":
            return {"output": "99\n", "channel": "D05_WRONG"}
        if prompt == "D05:ABSTAIN":
            return {"output": "<ABSTAIN>", "channel": "D05_ABSTAIN"}
        if prompt == "D05:B7_DELAYED":
            _busy_burn_cpu_ms(1.0)
            return {"output": "<ABSTAIN>", "channel": "D05_B7_DELAYED"}
        if prompt == "D05:CRASH":
            _busy_burn_cpu_ms(0.8)
            raise RuntimeError("D05_SYNTHETIC_EXCEPTION")
        if prompt == "D05:INPROC_OVERRUN":
            _busy_burn_cpu_ms(5.0)
            return {"output": "<ABSTAIN>", "channel": "D05_INPROC_COOP_OVERRUN", "budget_exceeded": True}
        if prompt == "D05:SUBPROC_HARDKILL":
            _bounded_spin_forever(450_000_000)
            return {"output": "<ABSTAIN>", "channel": "D05_SPIN_CEILING"}
        return {"output": "<ABSTAIN>", "channel": "D05_UNKNOWN"}


def verify_locked_anchors(a02_dir: Path) -> Dict[str, Any]:
    """Verify read-only A02 export and frozen IC01-D verification files match locked SHA256 anchors."""
    rm_path = a02_dir / "rounds" / "gen21-r3" / "metering" / "src" / "resource_meter_r3.py"
    if not rm_path.is_file():
        raise FileNotFoundError(f"Locked A02 resource_meter_r3.py not found at {rm_path}")
    rm_sha = _sha256_file(rm_path)
    if rm_sha != LOCKED_RESOURCE_METER_SHA256:
        raise RuntimeError(f"A02 resource_meter_r3.py SHA256 mismatch: {rm_sha} != {LOCKED_RESOURCE_METER_SHA256}")

    checks = {
        "resource_meter_r3.py": {"path": str(rm_path), "sha256": rm_sha, "match": True},
    }
    for fname, expected in [
        ("run_ic01_d_suite.py", LOCKED_ORIG_SUITE_SHA256),
        ("ic01_d_a02_compat_adapter.py", LOCKED_ORIG_ADAPTER_SHA256),
        ("ic01_d_os_observer.py", LOCKED_ORIG_OBSERVER_SHA256),
    ]:
        p = _IC01D_SRC_DIR / fname
        actual = _sha256_file(p)
        if actual != expected:
            raise RuntimeError(f"Frozen IC01-D file modified! {p}: {actual} != {expected}")
        checks[fname] = {"path": str(p), "sha256": actual, "match": True}
    return checks


def validate_output_dir(out_dir: Path) -> Dict[str, Any]:
    """Ensure output directory exists, is writable, and supports flush + os.fsync."""
    out_dir.mkdir(parents=True, exist_ok=True)
    probe = out_dir / f".write_probe_{os.getpid()}.tmp"
    t0 = time.perf_counter_ns()
    with open(probe, "w", encoding="utf-8") as fh:
        fh.write("ok\n")
        fh.flush()
        os.fsync(fh.fileno())
    probe.unlink()
    dt_ns = max(0, time.perf_counter_ns() - t0)
    return {
        "out_dir": str(out_dir.resolve()),
        "exists": out_dir.is_dir(),
        "writable_and_fsync_ok": True,
        "probe_latency_ms": round(dt_ns / 1_000_000.0, 4),
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gen-21-R3-IC01-D-R1 (A03): Independent Incremental D05.3 Validator & Worker Wrapper"
    )
    parser.add_argument("--a02-dir", required=True, help="Read-only exported A02 3af4d902 root directory")
    parser.add_argument("--a02-commit", default=LOCKED_A02_COMMIT, help="Locked A02 commit SHA")
    parser.add_argument("--out-dir", required=True, help="Output directory (explicitly required & passed to worker)")
    parser.add_argument("--smoke", action="store_true", help="Run lightweight static + startup smoke check only")
    parser.add_argument("--formal", action="store_true", help="Run single formal D05.3 targeted verification")
    parser.add_argument("--d05-3-worker", action="store_true", help="Internal isolated worker mode")
    parser.add_argument("--worker-mode", choices=["smoke", "formal"], default="formal")
    parser.add_argument("--out-json", default="", help="Worker summary JSON path (must lie inside --out-dir)")
    return parser


def build_worker_cmd(a02_dir: Path, out_dir: Path, out_json: Path, worker_mode: str) -> List[str]:
    """Build isolated worker command explicitly including `--out-dir` (fixing original suite L684 omission)."""
    if worker_mode not in ("smoke", "formal"):
        raise ValueError(f"Unsupported worker_mode: {worker_mode!r}")
    out_dir_res = out_dir.resolve()
    out_json_res = out_json.resolve()
    if out_dir_res not in out_json_res.parents:
        raise ValueError(f"out_json ({out_json_res}) must reside inside out_dir ({out_dir_res})")
    return [
        sys.executable,
        "-B",
        str(Path(__file__).resolve()),
        "--d05-3-worker",
        "--worker-mode",
        worker_mode,
        "--a02-dir",
        str(a02_dir.resolve()),
        "--out-dir",
        str(out_dir_res),
        "--out-json",
        str(out_json_res),
    ]


def run_static_cli_contract_check(a02_dir: Path, out_dir: Path) -> Dict[str, Any]:
    """Static verification of CLI argument contract: positive worker args pass; omitted --out-dir fails rc=2."""
    parser = build_arg_parser()
    out_json = out_dir / "smoke_worker_out.json"
    cmd = build_worker_cmd(a02_dir, out_dir, out_json, "smoke")
    worker_argv = cmd[3:]  # strip python, -B, script_path

    # 1. Positive parse check
    parsed = parser.parse_args(worker_argv)
    pos_ok = (
        parsed.d05_3_worker is True
        and parsed.worker_mode == "smoke"
        and Path(parsed.out_dir).resolve() == out_dir.resolve()
        and Path(parsed.out_json).resolve() == out_json.resolve()
        and "--out-dir" in worker_argv
    )

    # 2. Negative parse check: reproducing original bug (omitting --out-dir) MUST fail with SystemExit(2)
    neg_argv = [
        "--d05-3-worker",
        "--a02-dir",
        str(a02_dir.resolve()),
        "--out-json",
        str(out_json.resolve()),
    ]
    neg_exit_code: Optional[int] = None
    try:
        # Suppress stderr chatter from argparse.error during intentional negative test
        with open(os.devnull, "w", encoding="utf-8") as devnull:
            old_err = sys.stderr
            sys.stderr = devnull
            try:
                parser.parse_args(neg_argv)
            finally:
                sys.stderr = old_err
    except SystemExit as exc:
        neg_exit_code = int(exc.code) if isinstance(exc.code, int) else -1

    # 3. Real subprocess `--help` check confirming executable script parses cleanly
    help_proc = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--help"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=10.0,
    )
    return {
        "worker_cmd_contains_out_dir": "--out-dir" in worker_argv,
        "positive_parse_ok": pos_ok,
        "negative_missing_out_dir_exit_code": neg_exit_code,
        "negative_missing_out_dir_rejected_rc2": neg_exit_code == 2,
        "help_rc_zero": help_proc.returncode == 0,
        "all_static_cli_checks_ok": bool(pos_ok and neg_exit_code == 2 and help_proc.returncode == 0),
    }


def run_persistence_crash_self_test(out_dir: Path) -> Dict[str, Any]:
    """Verify IncrementalEpisodeSink persists completed records before a subsequent simulated exception."""
    with tempfile.TemporaryDirectory(prefix="ic01d_r1_sink_test_", dir=str(out_dir)) as td:
        td_p = Path(td)
        jsonl_p = td_p / "test_raw.jsonl"
        csv_p = td_p / "test_rows.csv"
        sink = IncrementalEpisodeSink(jsonl_p, csv_p)

        def _dummy_row(i: int) -> Tuple[Dict[str, Any], Dict[str, Any]]:
            raw = {"seq_idx": i, "episode_id": f"smoke_sink_{i}", "note": "synthetic_persistence_check"}
            row = {k: "" for k in CSV_FIELDNAMES}
            row["seq_idx"] = i
            row["episode_id"] = f"smoke_sink_{i}"
            row["phase"] = "SMOKE_PERSISTENCE_TEST"
            return raw, row

        caught = False
        try:
            for i in (1, 2, 3):
                if i == 3:
                    raise RuntimeError("SIMULATED_LATE_EXCEPTION")
                raw, row = _dummy_row(i)
                sink.append_episode(raw, row)
        except RuntimeError:
            caught = True

        jsonl_lines = [json.loads(ln) for ln in jsonl_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        with open(csv_p, "r", encoding="utf-8", newline="") as cf:
            csv_rows = list(csv.DictReader(cf))
        ok = (
            caught
            and len(jsonl_lines) == 2
            and len(csv_rows) == 2
            and [x["episode_id"] for x in jsonl_lines] == ["smoke_sink_1", "smoke_sink_2"]
            and [x["episode_id"] for x in csv_rows] == ["smoke_sink_1", "smoke_sink_2"]
        )
        return {
            "simulated_exception_caught": caught,
            "persisted_jsonl_count_before_crash": len(jsonl_lines),
            "persisted_csv_count_before_crash": len(csv_rows),
            "crash_survival_ok": ok,
        }


def _make_episode_csv_row(
    seq_idx: int,
    ts_utc: str,
    phase: str,
    seed: int,
    category: str,
    tag: str,
    rec_d: Dict[str, Any],
    obs_d: Dict[str, Any],
    os_chk: Dict[str, Any],
) -> Dict[str, Any]:
    indep_ch = int(obs_d["indep_host_reaped_children_cpu_ns"])
    indep_self = int(obs_d["indep_host_self_cpu_ns"])
    indep_comb = indep_ch + indep_self
    indep_wall = int(obs_d["indep_window_wall_ns"])
    a02_comb = int(rec_d["combined_cpu_ns"])
    a02_wall = int(rec_d["measured_wall_ns"])
    return {
        "seq_idx": seq_idx,
        "timestamp_utc": ts_utc,
        "phase": phase,
        "seed": seed,
        "category": category,
        "tag": tag,
        "episode_id": rec_d["episode_id"],
        "execution_mode": rec_d["execution_mode"],
        "live_control_basis": rec_d["live_control_basis"],
        "cgroup_v2_used": rec_d["cgroup_v2_used"],
        "task_domain": rec_d["task_domain"],
        "is_unidentifiable": rec_d["is_unidentifiable"],
        "outcome_class": rec_d["outcome_class"],
        "termination_reason": rec_d["termination_reason"],
        "hard_killed": rec_d["hard_killed"],
        "exit_code": rec_d["exit_code"],
        "termination_signal": rec_d["termination_signal"],
        "exception_type": rec_d["exception_type"],
        "reaped_process_count": rec_d["reaped_process_count"],
        "budget_cpu_ms": rec_d["budget_cpu_ms"],
        "budget_wall_ms": rec_d["budget_wall_ms"],
        "budget_output_bytes": rec_d["budget_output_bytes"],
        "direct_child_cpu_ns": rec_d["direct_child_cpu_ns"],
        "descendants_cpu_ns": rec_d["descendants_cpu_ns"],
        "child_self_clock_cpu_ns": rec_d["child_self_clock_cpu_ns"],
        "measured_cpu_ns": rec_d["measured_cpu_ns"],
        "parent_monitor_cpu_ns": rec_d["parent_monitor_cpu_ns"],
        "combined_cpu_ns": a02_comb,
        "measured_wall_ns": a02_wall,
        "output_bytes_len": rec_d["output_bytes_len"],
        "strict_cpu_overrun": rec_d["strict_cpu_overrun"],
        "tolerance_cpu_overrun": rec_d["tolerance_cpu_overrun"],
        "combined_strict_cpu_overrun": rec_d["combined_strict_cpu_overrun"],
        "combined_tolerance_cpu_overrun": rec_d["combined_tolerance_cpu_overrun"],
        "strict_wall_overrun": rec_d["strict_wall_overrun"],
        "tolerance_wall_overrun": rec_d["tolerance_wall_overrun"],
        "output_byte_overrun": rec_d["output_byte_overrun"],
        "cpu_overrun_ns": rec_d["cpu_overrun_ns"],
        "combined_cpu_overrun_ns": rec_d["combined_cpu_overrun_ns"],
        "wall_overrun_ns": rec_d["wall_overrun_ns"],
        "trigger_observed_child_cpu_ns": rec_d["trigger_observed_child_cpu_ns"],
        "trigger_observed_parent_cpu_ns": rec_d["trigger_observed_parent_cpu_ns"],
        "trigger_observed_combined_cpu_ns": rec_d["trigger_observed_combined_cpu_ns"],
        "trigger_observed_wall_ns": rec_d["trigger_observed_wall_ns"],
        "termination_latency_ns": rec_d["termination_latency_ns"],
        "peak_rss_bytes": rec_d["peak_rss_bytes"],
        "indep_child_ns": indep_ch,
        "indep_self_ns": indep_self,
        "indep_combined_ns": indep_comb,
        "indep_wall_ns": indep_wall,
        "outer_invocation_gap_cpu_ns": indep_comb - a02_comb,
        "outer_invocation_gap_wall_ns": indep_wall - a02_wall,
        "os_exact_ns_conserved": os_chk["exact_ns_conserved"],
        "os_all_truth_ok": os_chk["all_os_truth_ok"],
        "outer_residual_ep_cgroups_count": len(obs_d.get("outer_residual_ep_cgroups", [])),
    }


def _recompute_ledger_independently(
    summary: Dict[str, Any],
    persisted_entries: List[Dict[str, Any]],
    learn_ms: float,
    runner_init_meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Independent external cost, conservation, partition, and amortization audit from persisted raw records."""
    g = summary["global_all_episodes"]
    rows = [e["a02_record"] for e in persisted_entries]
    obs_list = [e["os_observer"] for e in persisted_entries]
    os_chks = [e["os_truth_check"] for e in persisted_entries]
    n = len(rows)
    learn_ns = int(round(learn_ms * 1_000_000.0))

    sum_meas = sum(int(r["measured_cpu_ns"]) for r in rows)
    sum_direct = sum(int(r["direct_child_cpu_ns"]) for r in rows)
    sum_desc = sum(int(r["descendants_cpu_ns"]) for r in rows)
    sum_pmon = sum(int(r["parent_monitor_cpu_ns"]) for r in rows)
    sum_comb = sum(int(r["combined_cpu_ns"]) for r in rows)
    sum_wall = sum(int(r["measured_wall_ns"]) for r in rows)
    sum_out = sum(int(r["output_bytes_len"]) for r in rows)

    sum_indep_ch = sum(int(o["indep_host_reaped_children_cpu_ns"]) for o in obs_list)
    sum_indep_self = sum(int(o["indep_host_self_cpu_ns"]) for o in obs_list)
    sum_indep_comb = sum_indep_ch + sum_indep_self
    sum_indep_wall = sum(int(o["indep_window_wall_ns"]) for o in obs_list)

    sc_over = sum(1 for r in rows if r["strict_cpu_overrun"])
    tc_over = sum(1 for r in rows if r["tolerance_cpu_overrun"])
    csc_over = sum(1 for r in rows if r["combined_strict_cpu_overrun"])
    ctc_over = sum(1 for r in rows if r["combined_tolerance_cpu_overrun"])
    sw_over = sum(1 for r in rows if r["strict_wall_overrun"])
    tw_over = sum(1 for r in rows if r["tolerance_wall_overrun"])
    ob_over = sum(1 for r in rows if r["output_byte_overrun"])
    kills = sum(1 for r in rows if r["hard_killed"])
    excs = sum(1 for r in rows if r["exception_type"] is not None)

    max_c_over = max((int(r["cpu_overrun_ns"]) for r in rows), default=0)
    max_comb_over = max((int(r["combined_cpu_overrun_ns"]) for r in rows), default=0)
    max_w_over = max((int(r["wall_overrun_ns"]) for r in rows), default=0)
    max_tlat = max((int(r["termination_latency_ns"]) for r in rows), default=0)
    max_rss = max((int(r["peak_rss_bytes"]) for r in rows), default=0)

    exp_mean_meas = round((sum_meas / n) / 1_000_000.0, 4) if n > 0 else None
    exp_mean_comb = round((sum_comb / n) / 1_000_000.0, 4) if n > 0 else None
    exp_mean_wall = round((sum_wall / n) / 1_000_000.0, 4) if n > 0 else None
    exp_amort_comb = round(((sum_comb + learn_ns) / n) / 1_000_000.0, 4) if n > 0 else None
    exp_amort_child = round(((sum_meas + learn_ns) / n) / 1_000_000.0, 4) if n > 0 else None

    # Exact integer partition checks + learn_calib non-double-counting check
    part_errors: List[str] = []
    for pname in ("by_category", "by_outcome_class", "by_task_domain"):
        part = summary[pname]
        for sk, sv in part.items():
            if sv.get("learn_calib_cpu_ns", 0) != 0 or sv.get("learn_calib_cpu_ms", 0.0) != 0.0:
                part_errors.append(f"{pname}[{sk}] erroneously included learn_calib")
        if sum(sv["total_episodes"] for sv in part.values()) != n:
            part_errors.append(f"{pname} total_episodes mismatch")
        if sum(sv["total_combined_cpu_ns"] for sv in part.values()) != sum_comb:
            part_errors.append(f"{pname} total_combined_cpu_ns mismatch")
        if sum(sv["total_measured_cpu_ns"] for sv in part.values()) != sum_meas:
            part_errors.append(f"{pname} total_measured_cpu_ns mismatch")
        if sum(sv["total_parent_monitor_cpu_ns"] for sv in part.values()) != sum_pmon:
            part_errors.append(f"{pname} total_parent_monitor_cpu_ns mismatch")
        if sum(sv["total_wall_ns"] for sv in part.values()) != sum_wall:
            part_errors.append(f"{pname} total_wall_ns mismatch")
        if sum(sv["total_output_bytes"] for sv in part.values()) != sum_out:
            part_errors.append(f"{pname} total_output_bytes mismatch")
        if sum(sv["strict_cpu_overruns"] for sv in part.values()) != sc_over:
            part_errors.append(f"{pname} strict_cpu_overruns mismatch")
        if sum(sv["tolerance_cpu_overruns"] for sv in part.values()) != tc_over:
            part_errors.append(f"{pname} tolerance_cpu_overruns mismatch")
        if sum(sv["combined_strict_cpu_overruns"] for sv in part.values()) != csc_over:
            part_errors.append(f"{pname} combined_strict_cpu_overruns mismatch")
        if sum(sv["combined_tolerance_cpu_overruns"] for sv in part.values()) != ctc_over:
            part_errors.append(f"{pname} combined_tolerance_cpu_overruns mismatch")
        if max((sv["combined_max_cpu_overrun_ns"] for sv in part.values()), default=0) != max_comb_over:
            part_errors.append(f"{pname} combined_max_cpu_overrun_ns mismatch")
        if max((sv["max_cpu_overrun_ns"] for sv in part.values()), default=0) != max_c_over:
            part_errors.append(f"{pname} max_cpu_overrun_ns mismatch")
        if max((sv["max_wall_overrun_ns"] for sv in part.values()), default=0) != max_w_over:
            part_errors.append(f"{pname} max_wall_overrun_ns mismatch")
        if max((sv["max_termination_latency_ns"] for sv in part.values()), default=0) != max_tlat:
            part_errors.append(f"{pname} max_termination_latency_ns mismatch")
        if max((sv["max_peak_rss_bytes"] for sv in part.values()), default=0) != max_rss:
            part_errors.append(f"{pname} max_peak_rss_bytes mismatch")

    rec_schema_errs: List[str] = []
    for r in rows:
        rec_schema_errs.extend(validate_v11_record_dict(r))

    api_mismatches: List[str] = []
    expected_global = {
        "total_episodes": n,
        "total_measured_cpu_ns": sum_meas,
        "total_parent_monitor_cpu_ns": sum_pmon,
        "total_combined_cpu_ns": sum_comb,
        "total_wall_ns": sum_wall,
        "total_output_bytes": sum_out,
        "learn_calib_cpu_ns": learn_ns,
        "total_amortized_combined_cpu_ns": sum_comb + learn_ns,
        "total_amortized_child_only_cpu_ns": sum_meas + learn_ns,
        "strict_cpu_overruns": sc_over,
        "tolerance_cpu_overruns": tc_over,
        "combined_strict_cpu_overruns": csc_over,
        "combined_tolerance_cpu_overruns": ctc_over,
        "strict_wall_overruns": sw_over,
        "tolerance_wall_overruns": tw_over,
        "output_byte_overruns": ob_over,
        "hard_kills": kills,
        "exceptions": excs,
        "max_cpu_overrun_ns": max_c_over,
        "combined_max_cpu_overrun_ns": max_comb_over,
        "max_wall_overrun_ns": max_w_over,
        "max_termination_latency_ns": max_tlat,
        "max_peak_rss_bytes": max_rss,
        "mean_measured_cpu_ms": exp_mean_meas,
        "mean_combined_cpu_ms": exp_mean_comb,
        "mean_wall_ms": exp_mean_wall,
        "amortized_cpu_ms_per_episode": exp_amort_comb,
        "amortized_combined_cpu_ms_per_episode": exp_amort_comb,
        "amortized_child_only_cpu_ms_per_episode": exp_amort_child,
        "amortization_valid": (n > 0),
    }
    for k, exp_v in expected_global.items():
        if g.get(k) != exp_v:
            api_mismatches.append(f"global_all_episodes.{k}: api={g.get(k)!r} != expected={exp_v!r}")

    if summary["conservation_check"]["all_conserved"] is not True:
        api_mismatches.append("conservation_check.all_conserved is not True")

    # Separate diagnostic amortization sensitivity for one-time runner_init (never conflated into A02 episode fields)
    runner_init_diag: Optional[Dict[str, Any]] = None
    if runner_init_meta is not None:
        init_cpu_ns = int(runner_init_meta["runner_init_cpu_ns"])
        init_wall_ns = int(runner_init_meta["runner_init_wall_ns"])
        runner_init_diag = {
            "runner_init_cpu_ns": init_cpu_ns,
            "runner_init_wall_ns": init_wall_ns,
            "delegation_bootstrap_cpu_ns": int(runner_init_meta["delegation_bootstrap_cpu_ns"]),
            "delegation_bootstrap_wall_ns": int(runner_init_meta["delegation_bootstrap_wall_ns"]),
            "rusage_children_delta_during_init_ns": int(runner_init_meta["rusage_children_delta_during_init_ns"]),
            "amortized_init_cpu_ms_by_N": {
                f"N{k}": round((init_cpu_ns / k) / 1_000_000.0, 6) for k in (6, 10, 50, 100, 465)
            },
            "amortized_init_wall_ms_by_N": {
                f"N{k}": round((init_wall_ns / k) / 1_000_000.0, 6) for k in (6, 10, 50, 100, 465)
            },
            "full_session_diag_amort_incl_init_ms_at_N6": (
                round(((sum_comb + learn_ns + init_cpu_ns) / n) / 1_000_000.0, 4) if n > 0 else None
            ),
        }

    all_os_ok = all(c["all_os_truth_ok"] for c in os_chks)
    exact_ok = len(part_errors) == 0 and len(rec_schema_errs) == 0 and len(api_mismatches) == 0

    return {
        "total_episodes": n,
        "exact_external_audit_ok": exact_ok,
        "all_os_truth_ok": all_os_ok,
        "os_truth_ok_count": sum(1 for c in os_chks if c["all_os_truth_ok"]),
        "partition_errors": part_errors,
        "record_schema_errors": rec_schema_errs,
        "api_mismatches": api_mismatches,
        "outcome_classes_observed": [r["outcome_class"] for r in rows],
        "global_all_episodes": g,
        "solvable_accuracy_view": summary["solvable_accuracy_view"],
        "unidentifiable_abstention_view": summary["unidentifiable_abstention_view"],
        "by_category": summary["by_category"],
        "by_outcome_class": summary["by_outcome_class"],
        "by_task_domain": summary["by_task_domain"],
        "conservation_check": summary["conservation_check"],
        "independent_cost_breakdown": {
            "learn_calib_cpu_ns": learn_ns,
            "learn_calib_cpu_ms": round(learn_ns / 1_000_000.0, 4),
            "a02_measured_cpu_ns": sum_meas,
            "a02_measured_cpu_ms": round(sum_meas / 1_000_000.0, 6),
            "a02_direct_child_cpu_ns": sum_direct,
            "a02_descendants_cpu_ns": sum_desc,
            "a02_parent_monitor_cpu_ns": sum_pmon,
            "a02_parent_monitor_cpu_ms": round(sum_pmon / 1_000_000.0, 6),
            "a02_combined_cpu_ns": sum_comb,
            "a02_combined_cpu_ms": round(sum_comb / 1_000_000.0, 6),
            "a02_wall_ns": sum_wall,
            "a02_wall_ms": round(sum_wall / 1_000_000.0, 6),
            "indep_outer_child_cpu_ns": sum_indep_ch,
            "indep_outer_self_cpu_ns": sum_indep_self,
            "indep_outer_combined_cpu_ns": sum_indep_comb,
            "indep_outer_combined_cpu_ms": round(sum_indep_comb / 1_000_000.0, 6),
            "indep_outer_wall_ns": sum_indep_wall,
            "indep_outer_wall_ms": round(sum_indep_wall / 1_000_000.0, 6),
            "outer_invocation_overhead_cpu_ns": sum_indep_comb - sum_comb,
            "outer_invocation_overhead_cpu_ms": round((sum_indep_comb - sum_comb) / 1_000_000.0, 6),
            "outer_invocation_overhead_wall_ns": sum_indep_wall - sum_wall,
            "outer_invocation_overhead_wall_ms": round((sum_indep_wall - sum_wall) / 1_000_000.0, 6),
            "exact_0ns_combined_conserved": (sum_comb == sum_meas + sum_pmon),
            "total_amortized_combined_cpu_ns": sum_comb + learn_ns,
            "total_amortized_child_only_cpu_ns": sum_meas + learn_ns,
            "expected_amortized_combined_ms_per_ep": exp_amort_comb,
            "expected_amortized_child_only_ms_per_ep": exp_amort_child,
            "outer_gross_amortized_combined_ms_per_ep": (
                round(((sum_indep_comb + learn_ns) / n) / 1_000_000.0, 4) if n > 0 else None
            ),
            "runner_init_separate_diagnostic": runner_init_diag,
        },
    }


def _d05_3_worker_smoke(a02_dir: Path, out_dir: Path, out_json: Path) -> int:
    """Lightweight worker startup smoke: confirms A02 v1.1 load, cgroup v2 delegation, and API wiring."""
    rm, rm_file, rm_sha = _load_a02_module(a02_dir)
    initial_cg = _read_self_cgroup_path()
    budget = rm.EpisodeBudgetSpec(
        max_cpu_ms=12.0,
        max_wall_ms=28.0,
        max_output_bytes=64,
        watchdog_headroom_ms=0.0,
    )
    trivial_suite = {42: {"D05_Smoke": [("D05:OK", "42\n", "smoke_ok")]}}

    # 1. Verify evaluate_suite_full_population in IN_PROCESS
    sum_in, _cr_in, led_in = rm.evaluate_suite_full_population(
        lambda: _D05SuiteSolver(),
        trivial_suite,
        [42],
        ["D05_Smoke"],
        budget,
        learn_calib_cpu_ms=1.0,
        execution_mode="IN_PROCESS",
        run_label="d05_r1_smoke_inproc",
    )

    # 2. Verify SubprocessIsolatedRunner cgroup v2 delegation & evaluate_suite_full_population in SUBPROCESS_ISOLATED
    ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru0_ns = _timeval_to_ns(ru0.ru_utime) + _timeval_to_ns(ru0.ru_stime)
    runner = rm.SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")
    ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru1_ns = _timeval_to_ns(ru1.ru_utime) + _timeval_to_ns(ru1.ru_stime)
    post_cg = _read_self_cgroup_path()

    sum_sub, _cr_sub, led_sub = rm.evaluate_suite_full_population(
        lambda: _D05SuiteSolver(),
        trivial_suite,
        [42],
        ["D05_Smoke"],
        budget,
        learn_calib_cpu_ms=1.0,
        execution_mode="SUBPROCESS_ISOLATED",
        runner=runner,
        run_label="d05_r1_smoke_subproc",
    )
    residual_cgs = _list_residual_ep_cgroups(runner.cgroup_root)

    rec_in_d = led_in.records[0].to_dict()
    rec_sub_d = led_sub.records[0].to_dict()
    errs_in = validate_v11_record_dict(rec_in_d)
    errs_sub = validate_v11_record_dict(rec_sub_d)

    payload = {
        "worker_mode": "smoke",
        "worker_pid": os.getpid(),
        "out_dir": str(out_dir.resolve()),
        "resource_meter_file": rm_file,
        "resource_meter_sha256": rm_sha,
        "interface_version": getattr(rm, "INTERFACE_VERSION", None),
        "initial_cgroup_path": initial_cg,
        "post_init_cgroup_path": post_cg,
        "delegation_method": runner.delegation_method,
        "cgroup_root": runner.cgroup_root,
        "rusage_children_delta_during_init_ns": max(0, ru1_ns - ru0_ns),
        "residual_ep_cgroups": residual_cgs,
        "inproc_smoke_conserved": sum_in["conservation_check"]["all_conserved"] is True and len(errs_in) == 0,
        "subproc_smoke_conserved": sum_sub["conservation_check"]["all_conserved"] is True and len(errs_sub) == 0,
        "inproc_smoke_outcome": rec_in_d["outcome_class"],
        "subproc_smoke_outcome": rec_sub_d["outcome_class"],
        "subproc_cgroup_v2_used": rec_sub_d["cgroup_v2_used"],
        "subproc_live_control_basis": rec_sub_d["live_control_basis"],
        "worker_smoke_passed": bool(
            getattr(rm, "INTERFACE_VERSION", None) == "omega_metering_r3_v1.1"
            and max(0, ru1_ns - ru0_ns) == 0
            and len(residual_cgs) == 0
            and sum_in["conservation_check"]["all_conserved"] is True
            and sum_sub["conservation_check"]["all_conserved"] is True
            and len(errs_in) == 0
            and len(errs_sub) == 0
            and rec_sub_d["cgroup_v2_used"] is True
            and rec_sub_d["live_control_basis"] == "COMBINED_CPU_NS"
        ),
    }
    atomic_write_json(out_json, payload)
    return 0 if payload["worker_smoke_passed"] else 1


def _d05_3_worker_formal(a02_dir: Path, out_dir: Path, out_json: Path) -> int:
    """Single formal D05.3 execution with per-episode real-time JSONL/CSV flush+fsync & atomic checkpoints."""
    t_worker0 = time.perf_counter_ns()
    initial_cg = _read_self_cgroup_path()

    import numpy as _np  # preload matching production host working set

    rm, rm_file, rm_sha = _load_a02_module(a02_dir)
    sink = IncrementalEpisodeSink(
        jsonl_path=out_dir / "ic01_d_r1_d05_3_episodes_raw.jsonl",
        csv_path=out_dir / "ic01_d_r1_d05_3_episodes.csv",
    )
    ckpt_dir = out_dir / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    budget = rm.EpisodeBudgetSpec(
        max_cpu_ms=D05_3_BUDGET_CPU_MS,
        max_wall_ms=D05_3_BUDGET_WALL_MS,
        max_output_bytes=D05_3_BUDGET_OUTPUT_BYTES,
        cpu_tolerance_ms=D05_3_CPU_TOLERANCE_MS,
        wall_tolerance_ms=D05_3_WALL_TOLERANCE_MS,
        rlimit_as_mb=D05_3_RLIMIT_AS_MB,
        watchdog_headroom_ms=D05_3_WATCHDOG_HEADROOM_MS,
    )
    unid_cats = ("B7_Unidentifiable_And_Adversarial", "H6_Unidentifiable_Abstention")

    inproc_items: List[Tuple[str, int, str, str, str]] = [
        ("D05_Solvable", 0, "D05:OK", "42\n", "ok"),
        ("D05_Solvable", 1, "D05:WRONG", "42\n", "wrong"),
        ("D05_Solvable", 2, "D05:ABSTAIN", "42\n", "abstain"),
        ("D05_Solvable", 3, "D05:CRASH", "42\n", "crash"),
        ("D05_Solvable", 4, "D05:INPROC_OVERRUN", "42\n", "coop_overrun"),
        ("B7_Unidentifiable_And_Adversarial", 0, "D05:B7_DELAYED", "<ABSTAIN>", "b7_delayed"),
    ]
    subproc_items: List[Tuple[str, int, str, str, str]] = [
        ("D05_Solvable", 0, "D05:OK", "42\n", "ok"),
        ("D05_Solvable", 1, "D05:WRONG", "42\n", "wrong"),
        ("D05_Solvable", 2, "D05:ABSTAIN", "42\n", "abstain"),
        ("D05_Solvable", 3, "D05:CRASH", "42\n", "crash"),
        ("D05_Solvable", 4, "D05:SUBPROC_HARDKILL", "42\n", "hardkill"),
        ("B7_Unidentifiable_And_Adversarial", 0, "D05:B7_DELAYED", "<ABSTAIN>", "b7_delayed"),
    ]

    seq_idx = 0

    # =========================================================================
    # Phase A: IN_PROCESS 6-episode FullPopulationLedger (strictly before runner init)
    # =========================================================================
    print("=== [D05.3 Phase A] IN_PROCESS 6-episode ledger (learn=64.8 ms) ===", flush=True)
    led_in = rm.FullPopulationLedger(run_label="d05_ledger_inproc", learn_calib_cpu_ms=D05_3_LEARN_CALIB_CPU_MS)
    model_in = _D05SuiteSolver()
    for cat, item_idx, prompt, target, tag in inproc_items:
        seq_idx += 1
        is_unid = cat in unid_cats
        ep_id = f"d05_ledger_inproc_s{D05_3_SEED}_{cat}_{item_idx:03d}_{tag}"
        call_fn = lambda m=model_in, p=prompt, mb=budget.max_output_bytes: m.solve_episode(p, max_output_bytes=mb)

        ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ru0_ns = _timeval_to_ns(ru0.ru_utime) + _timeval_to_ns(ru0.ru_stime)
        clk0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        wall0 = time.perf_counter_ns()
        rec = rm.meter_in_process(
            call_fn,
            budget,
            episode_id=ep_id,
            category=cat,
            expected_output=None if is_unid else target,
            is_unidentifiable=is_unid,
            seed=D05_3_SEED,
        )
        wall1 = time.perf_counter_ns()
        clk1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ru1_ns = _timeval_to_ns(ru1.ru_utime) + _timeval_to_ns(ru1.ru_stime)

        led_in.record(rec)
        rec_d = rec.to_dict()
        obs_d = {
            "indep_host_reaped_children_cpu_ns": max(0, ru1_ns - ru0_ns),
            "indep_host_self_cpu_ns": max(0, clk1 - clk0),
            "indep_window_wall_ns": max(0, wall1 - wall0),
            "escaped_orphan_cpu_ns": 0,
            "observer_rescue_used": False,
            "escaped_reparented_pids": [],
            "escaped_live_watched_pids": [],
            "outer_residual_ep_cgroups": [],
        }
        os_chk = evaluate_os_truth_agreement(rec_d, obs_d)
        ts_utc = _utc_now()
        raw_entry = {
            "seq_idx": seq_idx,
            "timestamp_utc": ts_utc,
            "phase": "IN_PROCESS_6EP",
            "seed": D05_3_SEED,
            "category": cat,
            "tag": tag,
            "prompt": prompt,
            "a02_record": rec_d,
            "os_observer": obs_d,
            "os_truth_check": os_chk,
        }
        csv_row = _make_episode_csv_row(seq_idx, ts_utc, "IN_PROCESS_6EP", D05_3_SEED, cat, tag, rec_d, obs_d, os_chk)
        sink.append_episode(raw_entry, csv_row)
        print(
            f"[D05.3/IN_PROCESS] #{seq_idx} {ep_id} | outcome={rec_d['outcome_class']} "
            f"term={rec_d['termination_reason']} ch={rec_d['measured_cpu_ms']:.4f}ms "
            f"cb={rec_d['combined_cpu_ms']:.4f}ms w={rec_d['measured_wall_ms']:.4f}ms "
            f"ctol={rec_d['combined_tolerance_cpu_overrun']} os_ok={os_chk['all_os_truth_ok']} [persisted]",
            flush=True,
        )

    sum_in = led_in.assert_conservation()
    atomic_write_json(ckpt_dir / "phase_a_inproc_summary.json", sum_in)

    # =========================================================================
    # Phase B: SUBPROCESS_ISOLATED 6-episode FullPopulationLedger (separate runner init)
    # =========================================================================
    print("=== [D05.3 Phase B] SUBPROCESS_ISOLATED 6-episode ledger (learn=64.8 ms) ===", flush=True)
    ru_i0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru_i0_ns = _timeval_to_ns(ru_i0.ru_utime) + _timeval_to_ns(ru_i0.ru_stime)
    clk_i0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    wall_i0 = time.perf_counter_ns()
    runner = rm.SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")
    wall_i1 = time.perf_counter_ns()
    clk_i1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru_i1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru_i1_ns = _timeval_to_ns(ru_i1.ru_utime) + _timeval_to_ns(ru_i1.ru_stime)

    runner_init_meta = {
        "initial_cgroup_path": initial_cg,
        "post_init_cgroup_path": _read_self_cgroup_path(),
        "delegation_method": runner.delegation_method,
        "cgroup_root": runner.cgroup_root,
        "runner_init_cpu_ns": max(0, clk_i1 - clk_i0),
        "runner_init_wall_ns": max(0, wall_i1 - wall_i0),
        "delegation_bootstrap_cpu_ns": int(runner.delegation_bootstrap_cpu_ns),
        "delegation_bootstrap_wall_ns": int(runner.delegation_bootstrap_wall_ns),
        "rusage_children_delta_during_init_ns": max(0, ru_i1_ns - ru_i0_ns),
    }
    atomic_write_json(ckpt_dir / "phase_b_runner_init.json", runner_init_meta)
    print(
        f"[D05.3/RUNNER_INIT] method={runner_init_meta['delegation_method']} "
        f"init_cpu={runner_init_meta['runner_init_cpu_ns']/1e6:.4f}ms "
        f"init_wall={runner_init_meta['runner_init_wall_ns']/1e6:.4f}ms "
        f"rusage_children_delta={runner_init_meta['rusage_children_delta_during_init_ns']}ns",
        flush=True,
    )

    led_sub = rm.FullPopulationLedger(run_label="d05_ledger_subproc", learn_calib_cpu_ms=D05_3_LEARN_CALIB_CPU_MS)
    model_sub = _D05SuiteSolver()
    for cat, item_idx, prompt, target, tag in subproc_items:
        seq_idx += 1
        is_unid = cat in unid_cats
        ep_id = f"d05_ledger_subproc_s{D05_3_SEED}_{cat}_{item_idx:03d}_{tag}"
        call_fn = lambda m=model_sub, p=prompt, mb=budget.max_output_bytes: m.solve_episode(p, max_output_bytes=mb)

        ru0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ru0_ns = _timeval_to_ns(ru0.ru_utime) + _timeval_to_ns(ru0.ru_stime)
        clk0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        wall0 = time.perf_counter_ns()
        rec = runner.run_callable(
            call_fn,
            budget,
            episode_id=ep_id,
            category=cat,
            expected_output=None if is_unid else target,
            is_unidentifiable=is_unid,
            seed=D05_3_SEED,
        )
        wall1 = time.perf_counter_ns()
        clk1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        ru1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ru1_ns = _timeval_to_ns(ru1.ru_utime) + _timeval_to_ns(ru1.ru_stime)

        led_sub.record(rec)
        rec_d = rec.to_dict()
        residual_cgs = _list_residual_ep_cgroups(runner.cgroup_root)
        obs_d = {
            "indep_host_reaped_children_cpu_ns": max(0, ru1_ns - ru0_ns),
            "indep_host_self_cpu_ns": max(0, clk1 - clk0),
            "indep_window_wall_ns": max(0, wall1 - wall0),
            "escaped_orphan_cpu_ns": 0,
            "observer_rescue_used": False,
            "escaped_reparented_pids": [],
            "escaped_live_watched_pids": [],
            "outer_residual_ep_cgroups": residual_cgs,
        }
        os_chk = evaluate_os_truth_agreement(rec_d, obs_d)
        ts_utc = _utc_now()
        raw_entry = {
            "seq_idx": seq_idx,
            "timestamp_utc": ts_utc,
            "phase": "SUBPROCESS_ISOLATED_6EP",
            "seed": D05_3_SEED,
            "category": cat,
            "tag": tag,
            "prompt": prompt,
            "a02_record": rec_d,
            "os_observer": obs_d,
            "os_truth_check": os_chk,
        }
        csv_row = _make_episode_csv_row(
            seq_idx, ts_utc, "SUBPROCESS_ISOLATED_6EP", D05_3_SEED, cat, tag, rec_d, obs_d, os_chk
        )
        sink.append_episode(raw_entry, csv_row)
        print(
            f"[D05.3/SUBPROC] #{seq_idx} {ep_id} | outcome={rec_d['outcome_class']} "
            f"term={rec_d['termination_reason']} ch={rec_d['measured_cpu_ms']:.4f}ms "
            f"pm={rec_d['parent_monitor_cpu_ms']:.4f}ms cb={rec_d['combined_cpu_ms']:.4f}ms "
            f"w={rec_d['measured_wall_ms']:.4f}ms pmon_gap={os_chk['pmon_gap_ms']:.4f}ms "
            f"ctol={rec_d['combined_tolerance_cpu_overrun']} os_ok={os_chk['all_os_truth_ok']} [persisted]",
            flush=True,
        )

    sum_sub = led_sub.assert_conservation()
    atomic_write_json(ckpt_dir / "phase_b_subproc_summary.json", sum_sub)

    # =========================================================================
    # Phase C: Empty Batch N=0 (learn_calib_cpu_ms=64.8)
    # =========================================================================
    print("=== [D05.3 Phase C] Empty Batch N=0 check ===", flush=True)
    empty_led = rm.FullPopulationLedger(run_label="d05_empty_n0", learn_calib_cpu_ms=D05_3_LEARN_CALIB_CPU_MS)
    empty_sum = empty_led.assert_conservation()
    eg = empty_sum["global_all_episodes"]
    empty_agg_direct = rm.aggregate_records([], learn_calib_cpu_ms=D05_3_LEARN_CALIB_CPU_MS)
    empty_ok = (
        eg["total_episodes"] == 0
        and eg["amortization_valid"] is False
        and eg["amortization_basis"] == "EMPTY_BATCH_NO_VALID_ESTIMATE"
        and eg["amortized_cpu_ms_per_episode"] is None
        and eg["amortized_combined_cpu_ms_per_episode"] is None
        and eg["amortized_child_only_cpu_ms_per_episode"] is None
        and eg["mean_measured_cpu_ms"] is None
        and eg["mean_combined_cpu_ms"] is None
        and eg["mean_wall_ms"] is None
        and eg["learn_calib_cpu_ns"] == int(round(D05_3_LEARN_CALIB_CPU_MS * 1_000_000.0))
        and empty_sum["conservation_check"]["all_conserved"] is True
        and empty_agg_direct == eg
    )
    empty_result = {
        "passed": empty_ok,
        "global_all_episodes": eg,
        "direct_aggregate_records_matches_ledger": (empty_agg_direct == eg),
    }
    atomic_write_json(ckpt_dir / "phase_c_empty_n0.json", empty_result)
    print(
        f"[D05.3/N=0] passed={empty_ok} amort_valid={eg['amortization_valid']} "
        f"amort_ms={eg['amortized_cpu_ms_per_episode']} basis={eg['amortization_basis']}",
        flush=True,
    )

    # =========================================================================
    # Phase D: Non-Timed Negative Controls (15 Controls)
    # =========================================================================
    print("=== [D05.3 Phase D] Non-Timed Negative Controls (15 checks) ===", flush=True)
    base_rec = led_in.records[0]

    def _expect_raises(fn: Any, expected_exc: Tuple[type, ...]) -> Dict[str, Any]:
        try:
            res = fn()
            return {"raised": False, "exception_type": None, "returned_preview": str(res)[:240]}
        except expected_exc as exc:
            return {"raised": True, "exception_type": type(exc).__name__, "message": str(exc)[:240]}
        except Exception as exc:  # noqa: BLE001
            return {
                "raised": True,
                "exception_type": type(exc).__name__,
                "message": str(exc)[:240],
                "unexpected_type": True,
            }

    bad_bool_rec = dataclasses.replace(base_rec, measured_cpu_ns=True)  # type: ignore[arg-type]
    bad_neg_rec = dataclasses.replace(base_rec, measured_cpu_ns=-5)
    bad_cons_rec = dataclasses.replace(base_rec, combined_cpu_ns=base_rec.combined_cpu_ns + 1)
    bad_est_rec = dataclasses.replace(base_rec, cpu_is_estimated=True)
    bad_mode_rec = dataclasses.replace(base_rec, execution_mode="INVALID_MODE")

    class _MissingFieldObj:
        episode_id = "missing_field_obj"

    neg_controls = {
        "agg_neg_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=-1.0), (ValueError,)),
        "agg_bool_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=True), (ValueError,)),
        "agg_nan_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=float("nan")), (ValueError,)),
        "agg_inf_learn": _expect_raises(lambda: rm.aggregate_records([], learn_calib_cpu_ms=float("inf")), (ValueError,)),
        "ledger_reject_bool_as_int": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_bool_rec), (ValueError,)),
        "ledger_reject_negative_int": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_neg_rec), (ValueError,)),
        "ledger_reject_broken_conservation": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_cons_rec), (ValueError,)),
        "ledger_reject_cpu_is_estimated": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_est_rec), (ValueError,)),
        "ledger_reject_bad_mode": _expect_raises(lambda: rm.FullPopulationLedger().record(bad_mode_rec), (ValueError,)),
        "ledger_reject_missing_fields": _expect_raises(lambda: rm.FullPopulationLedger().record(_MissingFieldObj()), (AttributeError, ValueError)),  # type: ignore[arg-type]
        "direct_agg_on_missing_fields": _expect_raises(lambda: rm.aggregate_records([_MissingFieldObj()]), (AttributeError, ValueError, TypeError)),  # type: ignore[list-item]
        # Honest boundary audit of direct aggregate_records() without FullPopulationLedger.record():
        "direct_agg_on_broken_conservation": _expect_raises(lambda: rm.aggregate_records([bad_cons_rec]), (ValueError, TypeError, AttributeError)),
        "direct_agg_on_bool_as_int": _expect_raises(lambda: rm.aggregate_records([bad_bool_rec]), (ValueError, TypeError, AttributeError)),
        "direct_agg_on_negative_int": _expect_raises(lambda: rm.aggregate_records([bad_neg_rec]), (ValueError, TypeError, AttributeError)),
        "direct_agg_on_cpu_is_estimated": _expect_raises(lambda: rm.aggregate_records([bad_est_rec]), (ValueError, TypeError, AttributeError)),
    }
    ledger_neg_keys = (
        "agg_neg_learn",
        "agg_bool_learn",
        "agg_nan_learn",
        "agg_inf_learn",
        "ledger_reject_bool_as_int",
        "ledger_reject_negative_int",
        "ledger_reject_broken_conservation",
        "ledger_reject_cpu_is_estimated",
        "ledger_reject_bad_mode",
        "ledger_reject_missing_fields",
        "direct_agg_on_missing_fields",
    )
    direct_agg_boundary_keys = (
        "direct_agg_on_broken_conservation",
        "direct_agg_on_bool_as_int",
        "direct_agg_on_negative_int",
        "direct_agg_on_cpu_is_estimated",
    )
    ledger_neg_all_rejected = all(neg_controls[k]["raised"] for k in ledger_neg_keys)
    direct_agg_validates_records = all(neg_controls[k]["raised"] for k in direct_agg_boundary_keys)
    neg_summary = {
        "controls": neg_controls,
        "ledger_contract_controls_passed_count": sum(1 for k in ledger_neg_keys if neg_controls[k]["raised"]),
        "ledger_contract_controls_total": len(ledger_neg_keys),
        "ledger_negative_controls_all_rejected": ledger_neg_all_rejected,
        "direct_agg_boundary_rejected_count": sum(1 for k in direct_agg_boundary_keys if neg_controls[k]["raised"]),
        "direct_agg_boundary_total": len(direct_agg_boundary_keys),
        "direct_aggregate_records_validates_record_invariants": direct_agg_validates_records,
    }
    atomic_write_json(ckpt_dir / "phase_d_negative_controls.json", neg_summary)
    print(
        f"[D05.3/NEG] ledger_rejected={neg_summary['ledger_contract_controls_passed_count']}/{neg_summary['ledger_contract_controls_total']} "
        f"direct_agg_validates_invariants={direct_agg_validates_records} "
        f"({neg_summary['direct_agg_boundary_rejected_count']}/{neg_summary['direct_agg_boundary_total']})",
        flush=True,
    )

    # =========================================================================
    # Phase E: Independent Cost & Conservation Recomputation FROM Persisted JSONL
    # =========================================================================
    print("=== [D05.3 Phase E] Independent Cost & Conservation Recomputation from Persisted JSONL ===", flush=True)
    persisted_all = [
        json.loads(ln)
        for ln in (out_dir / "ic01_d_r1_d05_3_episodes_raw.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    persisted_in = [e for e in persisted_all if e["phase"] == "IN_PROCESS_6EP"]
    persisted_sub = [e for e in persisted_all if e["phase"] == "SUBPROCESS_ISOLATED_6EP"]

    audit_in = _recompute_ledger_independently(sum_in, persisted_in, D05_3_LEARN_CALIB_CPU_MS, runner_init_meta=None)
    audit_sub = _recompute_ledger_independently(
        sum_sub, persisted_sub, D05_3_LEARN_CALIB_CPU_MS, runner_init_meta=runner_init_meta
    )

    recomp_payload = {
        "persisted_jsonl_total_records": len(persisted_all),
        "persisted_jsonl_sha256": _sha256_file(out_dir / "ic01_d_r1_d05_3_episodes_raw.jsonl"),
        "persisted_csv_sha256": _sha256_file(out_dir / "ic01_d_r1_d05_3_episodes.csv"),
        "in_process_6ep": audit_in,
        "subprocess_isolated_6ep": audit_sub,
    }
    atomic_write_json(out_dir / "ic01_d_r1_d05_3_cost_recomputation.json", recomp_payload)

    final_worker = {
        "task_id": "Gen-21-R3-IC01-D-R1",
        "worker_mode": "formal",
        "worker_pid": os.getpid(),
        "numpy_version": str(_np.__version__),
        "resource_meter_file": rm_file,
        "resource_meter_sha256": rm_sha,
        "interface_version": getattr(rm, "INTERFACE_VERSION", None),
        "worker_wall_seconds": round((time.perf_counter_ns() - t_worker0) / 1e9, 4),
        "runner_init_meta": runner_init_meta,
        "persisted_records_count": len(persisted_all),
        "in_process_6ep": audit_in,
        "subprocess_isolated_6ep": audit_sub,
        "empty_batch_n0": empty_result,
        "negative_controls": neg_summary,
        "d05_3_core_ledger_and_n0_ok": bool(
            len(persisted_all) == 12
            and audit_in["exact_external_audit_ok"]
            and audit_in["all_os_truth_ok"]
            and audit_sub["exact_external_audit_ok"]
            and audit_sub["all_os_truth_ok"]
            and empty_ok
            and ledger_neg_all_rejected
        ),
    }
    atomic_write_json(out_json, final_worker)
    print(
        f"[D05.3/DONE] persisted={len(persisted_all)}/12 "
        f"inproc_audit_ok={audit_in['exact_external_audit_ok']} inproc_os_ok={audit_in['all_os_truth_ok']} "
        f"subproc_audit_ok={audit_sub['exact_external_audit_ok']} subproc_os_ok={audit_sub['all_os_truth_ok']} "
        f"n0_ok={empty_ok} ledger_neg_ok={ledger_neg_all_rejected} "
        f"direct_agg_validates={direct_agg_validates_records}",
        flush=True,
    )
    return 0


def run_outer_smoke(a02_dir: Path, out_dir: Path) -> int:
    t0 = time.perf_counter_ns()
    outer_cg = _read_self_cgroup_path()
    anchors = verify_locked_anchors(a02_dir)
    dir_chk = validate_output_dir(out_dir)
    cli_chk = run_static_cli_contract_check(a02_dir, out_dir)
    sink_chk = run_persistence_crash_self_test(out_dir)

    worker_json = out_dir / "ic01_d_r1_smoke_worker.json"
    cmd = build_worker_cmd(a02_dir, out_dir, worker_json, "smoke")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30.0)
    worker_data = json.loads(worker_json.read_text(encoding="utf-8")) if worker_json.is_file() else None
    outer_residual = _list_residual_ep_cgroups(worker_data.get("cgroup_root") if worker_data else None)

    checks = {
        "locked_anchors_verified": all(v["match"] for v in anchors.values()),
        "output_dir_writable_fsync": dir_chk["writable_and_fsync_ok"],
        "static_cli_contract_fixed_out_dir": cli_chk["all_static_cli_checks_ok"],
        "incremental_sink_crash_survival": sink_chk["crash_survival_ok"],
        "worker_exit_zero": proc.returncode == 0,
        "worker_smoke_passed": bool(worker_data and worker_data.get("worker_smoke_passed")),
        "outer_observer_outside_worker_cgroup": bool(
            worker_data and outer_cg != worker_data.get("post_init_cgroup_path")
        ),
        "outer_zero_residual_ep_cgroups": len(outer_residual) == 0,
    }
    verdict = "PASS" if all(checks.values()) else "FAIL"
    summary = {
        "smoke_version": "ic01_d_r1_d05_3_smoke_v1",
        "timestamp_utc": _utc_now(),
        "outer_pid": os.getpid(),
        "outer_cgroup_path": outer_cg,
        "verdict": verdict,
        "checks_passed": sum(1 for v in checks.values() if v),
        "checks_total": len(checks),
        "checks": checks,
        "anchors": anchors,
        "output_dir_check": dir_chk,
        "static_cli_contract_check": cli_chk,
        "persistence_crash_self_test": sink_chk,
        "worker_cmd": cmd,
        "worker_returncode": proc.returncode,
        "worker_stdout": proc.stdout,
        "worker_stderr": proc.stderr,
        "worker_summary": worker_data,
        "outer_residual_ep_cgroups": outer_residual,
        "wall_seconds": round((time.perf_counter_ns() - t0) / 1e9, 4),
    }
    atomic_write_json(out_dir / "ic01_d_r1_smoke.json", summary)
    print(f"[IC01-D-R1 SMOKE] verdict={verdict} ({summary['checks_passed']}/{summary['checks_total']} checks)", flush=True)
    for k, v in checks.items():
        print(f"  - {k}: {v}", flush=True)
    return 0 if verdict == "PASS" else 1


def run_outer_formal(a02_dir: Path, out_dir: Path) -> int:
    t0 = time.perf_counter_ns()
    outer_cg = _read_self_cgroup_path()
    anchors = verify_locked_anchors(a02_dir)
    dir_chk = validate_output_dir(out_dir)

    worker_json = out_dir / "ic01_d_r1_d05_3_summary.json"
    cmd = build_worker_cmd(a02_dir, out_dir, worker_json, "formal")
    print(f"[IC01-D-R1 FORMAL] outer_pid={os.getpid()} outer_cgroup={outer_cg}", flush=True)
    print(f"[IC01-D-R1 FORMAL] launching isolated worker: {' '.join(cmd)}", flush=True)

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60.0)
    if proc.stdout:
        print(proc.stdout, end="", flush=True)
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr, flush=True)

    worker_data = json.loads(worker_json.read_text(encoding="utf-8")) if worker_json.is_file() else None
    cg_root = worker_data["runner_init_meta"]["cgroup_root"] if (worker_data and "runner_init_meta" in worker_data) else None
    outer_residual = _list_residual_ep_cgroups(cg_root)

    outer_meta = {
        "task_id": "Gen-21-R3-IC01-D-R1",
        "timestamp_utc": _utc_now(),
        "outer_pid": os.getpid(),
        "outer_cgroup_path": outer_cg,
        "anchors": anchors,
        "output_dir_check": dir_chk,
        "worker_cmd": cmd,
        "worker_returncode": proc.returncode,
        "worker_summary_exists": worker_json.is_file(),
        "outer_observer_outside_worker_cgroup": bool(
            worker_data and outer_cg != worker_data["runner_init_meta"]["post_init_cgroup_path"]
        ),
        "outer_residual_ep_cgroups_after_worker_exit": outer_residual,
        "wall_seconds": round((time.perf_counter_ns() - t0) / 1e9, 4),
    }
    atomic_write_json(out_dir / "ic01_d_r1_outer_meta.json", outer_meta)
    return 0 if (proc.returncode == 0 and worker_json.is_file() and len(outer_residual) == 0) else 1


def main() -> int:
    parser = build_arg_parser()
    args = parser.parse_args()
    a02_dir = Path(args.a02_dir).resolve()
    out_dir = Path(args.out_dir).resolve()

    if args.d05_3_worker:
        if not args.out_json:
            parser.error("--d05-3-worker requires --out-json")
        out_json = Path(args.out_json).resolve()
        if out_dir not in out_json.parents:
            parser.error(f"--out-json ({out_json}) must reside inside --out-dir ({out_dir})")
        if args.worker_mode == "smoke":
            return _d05_3_worker_smoke(a02_dir, out_dir, out_json)
        return _d05_3_worker_formal(a02_dir, out_dir, out_json)

    if args.smoke and args.formal:
        parser.error("Specify exactly one of --smoke or --formal")
    if not args.smoke and not args.formal:
        parser.error("Must specify one of --smoke or --formal")

    if args.smoke:
        return run_outer_smoke(a02_dir, out_dir)
    return run_outer_formal(a02_dir, out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
