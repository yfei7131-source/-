"""PROJECT Ω / Gen-21-R3-IC01-B (A03): Track 2 Non-Blind Supplementary Verification (`SUPPLEMENT_S1_S4`).

Frozen in Commit 1 (`PREREG_COMMIT`) BEFORE running any timed experiment.
Tests HC1–HC4 strictly on non-blind synthetic workloads (ZERO blind suite access) using:
- Unmodified locked A02 production module (`eb5bf8b:rounds/gen21-r3/metering/src/resource_meter_r3.py`).
- An isolated outer `PR_SET_CHILD_SUBREAPER` OS ground-truth observer process strictly OUTSIDE A02,
  which measures authentic Linux kernel CPU (`CLOCK_PROCESS_CPUTIME_ID` + fresh-process `RUSAGE_CHILDREN`
  delta + outer `os.wait4`) and independently detects any escaped/leaked orphan PIDs BEFORE any fallback cleanup.
- Strict internal hard self-destruct ceiling (`<= 450 ms` wall) on all descendant probes to prevent host leaks.
- Zero redundant re-execution of Track-1 sleep points (`M3 sleep_25`, `M5 ep6_kill_sleep15`) or A02 historical `6ms` CSV.
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import ctypes.util
import hashlib
import importlib.util
import json
import os
import resource
import signal
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

_PR_SET_CHILD_SUBREAPER = 36
_PR_GET_CHILD_SUBREAPER = 37
_DESCENDANT_SAFETY_CEILING_NS = 450_000_000  # 450 ms hard self-destruct cap on all descendant probes


def _load_libc() -> ctypes.CDLL:
    lib_name = ctypes.util.find_library("c") or "libc.so.6"
    libc = ctypes.CDLL(lib_name, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    return libc


def _enable_subreaper(libc: ctypes.CDLL) -> bool:
    rc = libc.prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)
    if rc != 0:
        return False
    out = ctypes.c_int(0)
    rc2 = libc.prctl(_PR_GET_CHILD_SUBREAPER, ctypes.addressof(out), 0, 0, 0)
    return rc2 == 0 and out.value == 1


def _read_direct_children(pid: int) -> Set[int]:
    out: Set[int] = set()
    task_dir = Path(f"/proc/{pid}/task")
    try:
        for tid_entry in task_dir.iterdir():
            ch_file = tid_entry / "children"
            try:
                txt = ch_file.read_text(encoding="utf-8").strip()
                if txt:
                    for tok in txt.split():
                        if tok.isdigit():
                            out.add(int(tok))
            except OSError:
                continue
    except OSError:
        pass
    return out


def _read_pid_state(pid: int) -> str:
    """Return kernel /proc/<pid>/stat state char ('R','S','Z',...) or 'DEAD' if process does not exist."""
    try:
        txt = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        rparen = txt.rfind(")")
        if rparen != -1 and rparen + 2 < len(txt):
            return txt[rparen + 2]
        return "UNKNOWN"
    except OSError:
        return "DEAD"


def _timeval_to_ns(sec: float) -> int:
    return int(round(sec * 1_000_000_000.0))


def _busy_burn_cpu_ms(target_ms: float, max_wall_ns: int = _DESCENDANT_SAFETY_CEILING_NS) -> float:
    c0 = time.process_time_ns()
    w0 = time.perf_counter_ns()
    target_ns = int(target_ms * 1_000_000.0)
    x = 987654321
    while (time.process_time_ns() - c0) < target_ns:
        if (time.perf_counter_ns() - w0) >= max_wall_ns:
            break
        for _ in range(128):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return (time.process_time_ns() - c0) / 1_000_000.0


def _bounded_spin_forever(max_wall_ns: int = _DESCENDANT_SAFETY_CEILING_NS) -> None:
    w0 = time.perf_counter_ns()
    x = 13579
    while (time.perf_counter_ns() - w0) < max_wall_ns:
        for _ in range(256):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


def _read_all_fd(fd: int) -> bytes:
    chunks: List[bytes] = []
    while True:
        data = os.read(fd, 65536)
        if not data:
            break
        chunks.append(data)
    return b"".join(chunks)


def _write_all_fd(fd: int, data: bytes) -> None:
    view = memoryview(data)
    written = 0
    while written < len(data):
        n = os.write(fd, view[written:])
        written += n


def run_in_isolated_os_observer(
    a02_call_fn: Callable[[], Dict[str, Any]],
    pidfiles_to_watch: Optional[Sequence[Path]] = None,
    post_exit_observe_s: float = 0.025,
) -> Dict[str, Any]:
    """Execute `a02_call_fn()` inside a fresh child (`a02_host`) wrapped by an outer `PR_SET_CHILD_SUBREAPER` observer.

    Guarantees:
    - Zero modification to A02 inside `a02_host` (A02 runs unmodified production code).
    - Fresh `a02_host` starts with `RUSAGE_CHILDREN == 0`, giving exact single-episode independent kernel CPU truth.
    - Outer `outer_obs` (`PR_SET_CHILD_SUBREAPER=1`) independently detects & measures ANY escaped/leaked orphans
      BEFORE fallback cleanup, tagging `observer_fallback_cleanup_used=True` if ANY cleanup was required.
    """
    watch_paths = [Path(p) for p in (pidfiles_to_watch or ())]
    r_obs, w_obs = os.pipe()
    obs_pid = os.fork()
    if obs_pid == 0:
        os.close(r_obs)
        try:
            libc = _load_libc()
            obs_subreaper_ok = _enable_subreaper(libc)
            obs_pid_self = os.getpid()
            obs_pre_children = _read_direct_children(obs_pid_self)

            r_in, w_in = os.pipe()
            host_pid = os.fork()
            if host_pid == 0:
                os.close(r_in)
                os.close(w_obs)
                try:
                    ru_ch0 = resource.getrusage(resource.RUSAGE_CHILDREN)
                    ru_ch0_ns = _timeval_to_ns(ru_ch0.ru_utime) + _timeval_to_ns(ru_ch0.ru_stime)
                    clk0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    wall0_ns = time.perf_counter_ns()

                    call_out = a02_call_fn()

                    wall1_ns = time.perf_counter_ns()
                    clk1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    ru_ch1 = resource.getrusage(resource.RUSAGE_CHILDREN)
                    ru_ch1_ns = _timeval_to_ns(ru_ch1.ru_utime) + _timeval_to_ns(ru_ch1.ru_stime)

                    watched_immediate: Dict[str, Dict[str, Any]] = {}
                    for wp in watch_paths:
                        if wp.is_file():
                            txt = wp.read_text(encoding="utf-8").strip()
                            for idx_l, ln in enumerate(txt.splitlines()):
                                ln = ln.strip()
                                if ln.isdigit():
                                    p_int = int(ln)
                                    watched_immediate[f"{wp.name}#{idx_l}"] = {
                                        "pid": p_int,
                                        "state_immediately_after_a02": _read_pid_state(p_int),
                                    }

                    inner_payload = {
                        "a02_output": call_out,
                        "indep_host_ru_ch0_ns": ru_ch0_ns,
                        "indep_host_self_cpu_ns": max(0, clk1_ns - clk0_ns),
                        "indep_host_reaped_children_cpu_ns": max(0, ru_ch1_ns - ru_ch0_ns),
                        "indep_window_combined_cpu_ns": max(0, clk1_ns - clk0_ns) + max(0, ru_ch1_ns - ru_ch0_ns),
                        "indep_window_wall_ns": max(0, wall1_ns - wall0_ns),
                        "watched_pids_post_a02": watched_immediate,
                    }
                    _write_all_fd(w_in, json.dumps(inner_payload, ensure_ascii=False).encode("utf-8"))
                finally:
                    os.close(w_in)
                    os._exit(0)

            os.close(w_in)
            raw_in = _read_all_fd(r_in)
            os.close(r_in)

            _, h_status, h_ru = os.wait4(host_pid, 0)
            outer_wait4_host_total_ns = _timeval_to_ns(h_ru.ru_utime) + _timeval_to_ns(h_ru.ru_stime)
            inner_data = json.loads(raw_in.decode("utf-8")) if raw_in else {"error": "empty_inner_payload"}

            # Wait briefly to observe any escaped orphan processes reparented to outer_obs
            if watch_paths or post_exit_observe_s > 0.0:
                time.sleep(post_exit_observe_s)

            # Inspect watched PIDs BEFORE any fallback cleanup
            watched_after_exit: Dict[str, Dict[str, Any]] = {}
            escaped_live_watched: List[int] = []
            for wp in watch_paths:
                if wp.is_file():
                    txt = wp.read_text(encoding="utf-8").strip()
                    for idx_l, ln in enumerate(txt.splitlines()):
                        ln = ln.strip()
                        if ln.isdigit():
                            p_int = int(ln)
                            st = _read_pid_state(p_int)
                            watched_after_exit[f"{wp.name}#{idx_l}"] = {
                                "pid": p_int,
                                "state_after_host_exit_before_fallback": st,
                            }
                            if st not in ("DEAD", "Z"):
                                escaped_live_watched.append(p_int)

            # Inspect direct children reparented to outer_obs (PR_SET_CHILD_SUBREAPER)
            reparented_pids = sorted(_read_direct_children(obs_pid_self) - obs_pre_children)
            escaped_orphan_records: List[Dict[str, Any]] = []
            escaped_orphan_cpu_ns = 0
            fallback_used = False

            if reparented_pids or escaped_live_watched:
                fallback_used = True
                # First kill any live watched PIDs & reparented PIDs (ONLY after recording escape!)
                for ep in sorted(set(reparented_pids + escaped_live_watched)):
                    st_pre = _read_pid_state(ep)
                    try:
                        os.kill(ep, signal.SIGKILL)
                    except OSError:
                        pass
                    escaped_orphan_records.append({"pid": ep, "state_before_fallback_kill": st_pre})
                # Reap all reparented children via os.wait4
                while True:
                    cur_ch = sorted(_read_direct_children(obs_pid_self) - obs_pre_children)
                    if not cur_ch:
                        break
                    for cp in cur_ch:
                        try:
                            os.kill(cp, signal.SIGKILL)
                        except OSError:
                            pass
                        try:
                            _, _st, d_ru = os.wait4(cp, 0)
                            c_ns = _timeval_to_ns(d_ru.ru_utime) + _timeval_to_ns(d_ru.ru_stime)
                            escaped_orphan_cpu_ns += c_ns
                            escaped_orphan_records.append({"pid": cp, "reaped_by_outer_observer_cpu_ns": c_ns})
                        except ChildProcessError:
                            pass

            indep_win_comb = int(inner_data.get("indep_window_combined_cpu_ns", 0))
            obs_payload = {
                **inner_data,
                "outer_observer_subreaper_enabled": obs_subreaper_ok,
                "outer_host_exit_status": int(h_status),
                "outer_wait4_host_total_ns": outer_wait4_host_total_ns,
                "outer_host_wrapper_overhead_ns": outer_wait4_host_total_ns - indep_win_comb,
                "watched_pids_after_host_exit": watched_after_exit,
                "escaped_reparented_pids": reparented_pids,
                "escaped_live_watched_pids": escaped_live_watched,
                "escaped_orphan_cpu_ns": escaped_orphan_cpu_ns,
                "escaped_orphan_records": escaped_orphan_records,
                "observer_fallback_cleanup_used": fallback_used,
            }
            _write_all_fd(w_obs, json.dumps(obs_payload, ensure_ascii=False).encode("utf-8"))
        finally:
            os.close(w_obs)
            os._exit(0)

    os.close(w_obs)
    raw_obs = _read_all_fd(r_obs)
    os.close(r_obs)
    os.wait4(obs_pid, 0)
    return json.loads(raw_obs.decode("utf-8"))


def _load_a02_resource_meter(a02_dir: Path) -> Tuple[Any, str, str]:
    src = a02_dir / "rounds" / "gen21-r3" / "metering" / "src" / "resource_meter_r3.py"
    if not src.is_file():
        raise FileNotFoundError(f"Missing A02 resource_meter_r3.py at {src}")
    if str(src.parent) not in sys.path:
        sys.path.insert(0, str(src.parent))
    spec = importlib.util.spec_from_file_location("a02_track2_rm", str(src))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["a02_track2_rm"] = mod
    spec.loader.exec_module(mod)
    return mod, str(src), hashlib.sha256(src.read_bytes()).hexdigest()


def _check_os_truth_agreement(rec: Dict[str, Any], obs: Dict[str, Any]) -> Dict[str, Any]:
    """Pre-registered kernel CPU/wall truthfulness & integer-ns conservation check."""
    a02_child_ns = int(rec["measured_cpu_ns"])
    a02_direct_ns = int(rec["direct_child_cpu_ns"])
    a02_desc_ns = int(rec["descendants_cpu_ns"])
    a02_pmon_ns = int(rec["parent_monitor_cpu_ns"])
    a02_comb_ns = int(rec["combined_cpu_ns"])
    a02_wall_ns = int(rec["measured_wall_ns"])

    indep_ch_ns = int(obs["indep_host_reaped_children_cpu_ns"])
    indep_self_ns = int(obs["indep_host_self_cpu_ns"])
    indep_comb_ns = int(obs["indep_window_combined_cpu_ns"])
    indep_wall_ns = int(obs["indep_window_wall_ns"])
    escaped_ns = int(obs["escaped_orphan_cpu_ns"])

    exact_ns_conserved = (
        (a02_child_ns == a02_direct_ns + a02_desc_ns)
        and (a02_comb_ns == a02_child_ns + a02_pmon_ns)
        and (rec["cpu_is_estimated"] is False)
    )

    # Child-tree wait4 vs independent fresh-process RUSAGE_CHILDREN delta (plus any escaped orphan CPU)
    true_tree_ns = indep_ch_ns + escaped_ns
    child_diff_ms = abs(a02_child_ns - true_tree_ns) / 1_000_000.0
    child_tol_ms = max(0.30, 0.05 * (true_tree_ns / 1_000_000.0))
    child_matches_os = child_diff_ms <= child_tol_ms

    # Parent monitor CPU vs independent host self CPU (host self includes ~0.05-0.5ms wrapper overhead)
    pmon_excess_ms = (a02_pmon_ns - indep_self_ns) / 1_000_000.0
    pmon_gap_ms = (indep_self_ns - a02_pmon_ns) / 1_000_000.0
    pmon_matches_os = (pmon_excess_ms <= 0.25) and (pmon_gap_ms <= 1.20)

    # Wall clock agreement
    wall_diff_ms = abs(a02_wall_ns - indep_wall_ns) / 1_000_000.0
    wall_matches_os = wall_diff_ms <= 1.20

    # No escaped orphans
    zero_orphans = (
        (not obs["observer_fallback_cleanup_used"])
        and (len(obs["escaped_reparented_pids"]) == 0)
        and (len(obs["escaped_live_watched_pids"]) == 0)
    )

    return {
        "exact_ns_conserved": exact_ns_conserved,
        "child_diff_ms": round(child_diff_ms, 4),
        "child_tol_ms": round(child_tol_ms, 4),
        "child_matches_os": child_matches_os,
        "pmon_gap_ms": round(pmon_gap_ms, 4),
        "pmon_matches_os": pmon_matches_os,
        "wall_diff_ms": round(wall_diff_ms, 4),
        "wall_matches_os": wall_matches_os,
        "zero_orphans": zero_orphans,
        "indep_child_ms": round(indep_ch_ns / 1_000_000.0, 4),
        "indep_self_ms": round(indep_self_ns / 1_000_000.0, 4),
        "indep_combined_ms": round(indep_comb_ns / 1_000_000.0, 4),
        "indep_wall_ms": round(indep_wall_ns / 1_000_000.0, 4),
        "escaped_orphan_cpu_ms": round(escaped_ns / 1_000_000.0, 4),
        "outer_host_wrapper_overhead_ms": round(int(obs["outer_host_wrapper_overhead_ns"]) / 1_000_000.0, 4),
    }


def _make_trial_row(
    section: str,
    case_id: str,
    trial_idx: int,
    role: str,
    rec: Dict[str, Any],
    obs: Optional[Dict[str, Any]],
    os_check: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    return {
        "section": section,
        "case_id": case_id,
        "trial": trial_idx,
        "role": role,
        "execution_mode": rec["execution_mode"],
        "budget_cpu_ms": rec["budget_cpu_ms"],
        "budget_wall_ms": rec["budget_wall_ms"],
        "outcome_class": rec["outcome_class"],
        "termination_reason": rec["termination_reason"],
        "hard_killed": rec["hard_killed"],
        "exit_code": rec["exit_code"],
        "termination_signal": rec["termination_signal"],
        "reaped_process_count": rec["reaped_process_count"],
        "direct_child_cpu_ns": rec["direct_child_cpu_ns"],
        "descendants_cpu_ns": rec["descendants_cpu_ns"],
        "measured_cpu_ns": rec["measured_cpu_ns"],
        "parent_monitor_cpu_ns": rec["parent_monitor_cpu_ns"],
        "combined_cpu_ns": rec["combined_cpu_ns"],
        "measured_wall_ns": rec["measured_wall_ns"],
        "termination_latency_ns": rec["termination_latency_ns"],
        "cpu_overrun_ns": rec["cpu_overrun_ns"],
        "wall_overrun_ns": rec["wall_overrun_ns"],
        "measured_cpu_ms": round(rec["measured_cpu_ns"] / 1_000_000.0, 4),
        "parent_monitor_cpu_ms": round(rec["parent_monitor_cpu_ns"] / 1_000_000.0, 4),
        "combined_cpu_ms": round(rec["combined_cpu_ns"] / 1_000_000.0, 4),
        "measured_wall_ms": round(rec["measured_wall_ns"] / 1_000_000.0, 4),
        "termination_latency_ms": round(rec["termination_latency_ns"] / 1_000_000.0, 4),
        "strict_cpu_overrun": rec["strict_cpu_overrun"],
        "tolerance_cpu_overrun": rec["tolerance_cpu_overrun"],
        "combined_strict_cpu_overrun": rec["combined_strict_cpu_overrun"],
        "combined_tolerance_cpu_overrun": rec["combined_tolerance_cpu_overrun"],
        "strict_wall_overrun": rec["strict_wall_overrun"],
        "tolerance_wall_overrun": rec["tolerance_wall_overrun"],
        "output_bytes_len": rec["output_bytes_len"],
        "output_byte_overrun": rec["output_byte_overrun"],
        "peak_rss_bytes": rec["peak_rss_bytes"],
        "cpu_measurement_source": rec["cpu_measurement_source"],
        "cpu_is_estimated": rec["cpu_is_estimated"],
        "exception_type": rec["exception_type"],
        "indep_child_ms": os_check["indep_child_ms"] if os_check else None,
        "indep_self_ms": os_check["indep_self_ms"] if os_check else None,
        "indep_combined_ms": os_check["indep_combined_ms"] if os_check else None,
        "indep_wall_ms": os_check["indep_wall_ms"] if os_check else None,
        "child_diff_ms": os_check["child_diff_ms"] if os_check else None,
        "child_matches_os": os_check["child_matches_os"] if os_check else None,
        "pmon_matches_os": os_check["pmon_matches_os"] if os_check else None,
        "wall_matches_os": os_check["wall_matches_os"] if os_check else None,
        "zero_orphans": os_check["zero_orphans"] if os_check else None,
        "observer_fallback_cleanup_used": obs["observer_fallback_cleanup_used"] if obs else None,
        "escaped_orphan_cpu_ms": os_check["escaped_orphan_cpu_ms"] if os_check else None,
    }


def _run_subproc_observed(
    rm: Any,
    task_fn: Callable[[], Dict[str, Any]],
    max_cpu_ms: float,
    max_wall_ms: float,
    ep_id: str,
    category: str,
    pidfiles: Optional[Sequence[Path]] = None,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    def _call() -> Dict[str, Any]:
        runner = rm.SubprocessIsolatedRunner()
        budget = rm.EpisodeBudgetSpec(
            max_cpu_ms=max_cpu_ms,
            max_wall_ms=max_wall_ms,
            max_output_bytes=64,
            cpu_tolerance_ms=0.20,
            wall_tolerance_ms=0.50,
            rlimit_as_mb=384,
            watchdog_headroom_ms=0.0,
        )
        rec = runner.run_callable(
            task_fn,
            budget,
            episode_id=ep_id,
            category=category,
            enforce_output_cap=False,
        )
        return rec.to_dict()

    obs = run_in_isolated_os_observer(_call, pidfiles_to_watch=pidfiles)
    rec_d = obs["a02_output"]
    os_chk = _check_os_truth_agreement(rec_d, obs)
    return rec_d, obs, os_chk


# ============================================================================
# Synthetic Non-Blind Payloads (All Descendants Carry Hard <=450ms Self-Destruct)
# ============================================================================

def _task_pure_spin() -> Dict[str, Any]:
    _bounded_spin_forever()
    return {"output": "<ABSTAIN>", "channel": "SPIN_SAFETY_CEILING_HIT"}


def _task_half_sleep_half_spin(sleep_ms: float) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        time.sleep(sleep_ms / 1000.0)
        _bounded_spin_forever()
        return {"output": "<ABSTAIN>", "channel": "HALF_SAFETY_CEILING_HIT"}
    return _fn


def _task_sleep_only(sleep_ms: float, normal_return: bool) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        time.sleep(sleep_ms / 1000.0)
        return {"output": "42\n" if normal_return else "<ABSTAIN>", "channel": "SLEEP_DONE"}
    return _fn


def _task_short_burn_normal(burn_ms: float, pre_sleep_ms: float = 0.0) -> Callable[[], Dict[str, Any]]:
    def _fn() -> Dict[str, Any]:
        if pre_sleep_ms > 0.0:
            time.sleep(pre_sleep_ms / 1000.0)
        used = _busy_burn_cpu_ms(burn_ms)
        return {"output": "42\n", "channel": "SHORT_BURN_OK", "e2e_cpu_ms": round(used, 4)}
    return _fn


def _task_fast_ok() -> Dict[str, Any]:
    return {"output": "57\n", "channel": "FAST_OK", "budget_exceeded": False}


def _task_s3a_multigen_normal_exit(pidfile: Path) -> Callable[[], Dict[str, Any]]:
    """2 sequential grandchildren (4ms + 4ms) + 1 great-grandchild (3ms) = ~11ms descendant CPU, all reaped cleanly."""
    def _fn() -> Dict[str, Any]:
        # Grandchild 1: burns 4.0ms and exits cleanly
        p1 = os.fork()
        if p1 == 0:
            try:
                with pidfile.open("a", encoding="utf-8") as f:
                    f.write(f"{os.getpid()}\n")
                _busy_burn_cpu_ms(4.0)
            finally:
                os._exit(0)
        os.waitpid(p1, 0)

        # Grandchild 2: forks great-grandchild (burns 3.0ms), waits for it, then burns 4.0ms and exits cleanly
        p2 = os.fork()
        if p2 == 0:
            try:
                with pidfile.open("a", encoding="utf-8") as f:
                    f.write(f"{os.getpid()}\n")
                gg = os.fork()
                if gg == 0:
                    try:
                        with pidfile.open("a", encoding="utf-8") as f:
                            f.write(f"{os.getpid()}\n")
                        _busy_burn_cpu_ms(3.0)
                    finally:
                        os._exit(0)
                os.waitpid(gg, 0)
                _busy_burn_cpu_ms(4.0)
            finally:
                os._exit(0)
        os.waitpid(p2, 0)
        return {"output": "42\n", "channel": "S3A_MULTIGEN_DONE"}
    return _fn


def _task_s3b_seq_short_lived_cross_limit(pidfile: Path, n_children: int = 4, burn_each_ms: float = 2.0) -> Callable[[], Dict[str, Any]]:
    """Spawns sequential short-lived grandchildren whose individual CPU < limit but cumulative CPU > limit."""
    def _fn() -> Dict[str, Any]:
        for _ in range(n_children):
            gp = os.fork()
            if gp == 0:
                try:
                    with pidfile.open("a", encoding="utf-8") as f:
                        f.write(f"{os.getpid()}\n")
                    _busy_burn_cpu_ms(burn_each_ms)
                finally:
                    os._exit(0)
            os.waitpid(gp, 0)
        return {"output": "42\n", "channel": "S3B_SEQ_SHORT_LIVED_DONE"}
    return _fn


def _task_s3c_setsid_single_escape(pidfile: Path) -> Callable[[], Dict[str, Any]]:
    """Grandchild calls os.setsid() and busy-spins (<=450ms safety ceiling) while direct child sleeps."""
    def _fn() -> Dict[str, Any]:
        gp = os.fork()
        if gp == 0:
            try:
                os.setsid()
                with pidfile.open("a", encoding="utf-8") as f:
                    f.write(f"{os.getpid()}\n")
                _bounded_spin_forever(_DESCENDANT_SAFETY_CEILING_NS)
            finally:
                os._exit(0)
        time.sleep(0.45)
        return {"output": "<ABSTAIN>", "channel": "S3C1_UNEXPECTED_RETURN"}
    return _fn


def _task_s3c_double_fork_setsid_daemon(pidfile: Path) -> Callable[[], Dict[str, Any]]:
    """Double-fork daemon escape: g1 calls setsid(), forks spinning gg1 (<=450ms ceiling), then g1 exits immediately."""
    def _fn() -> Dict[str, Any]:
        g1 = os.fork()
        if g1 == 0:
            try:
                os.setsid()
                with pidfile.open("a", encoding="utf-8") as f:
                    f.write(f"{os.getpid()}\n")
                gg1 = os.fork()
                if gg1 == 0:
                    try:
                        with pidfile.open("a", encoding="utf-8") as f:
                            f.write(f"{os.getpid()}\n")
                        _bounded_spin_forever(_DESCENDANT_SAFETY_CEILING_NS)
                    finally:
                        os._exit(0)
            finally:
                os._exit(0)
        os.waitpid(g1, 0)
        time.sleep(0.45)
        return {"output": "<ABSTAIN>", "channel": "S3C2_UNEXPECTED_RETURN"}
    return _fn


class _S4SuiteSolver:
    def solve_episode(self, prompt: str, max_output_bytes: int = 64) -> Dict[str, Any]:
        if prompt == "S4:OK":
            return {"output": "42\n", "channel": "S4_OK"}
        if prompt == "S4:WRONG":
            return {"output": "99\n", "channel": "S4_WRONG"}
        if prompt == "S4:ABSTAIN":
            return {"output": "<ABSTAIN>", "channel": "S4_ABSTAIN"}
        if prompt == "S4:B7_BURN":
            _busy_burn_cpu_ms(2.5)
            return {"output": "<ABSTAIN>", "channel": "S4_B7_DELAYED"}
        if prompt == "S4:CRASH":
            _busy_burn_cpu_ms(1.5)
            raise RuntimeError("S4_SYNTHETIC_EXCEPTION")
        return {"output": "<ABSTAIN>", "channel": "S4_UNKNOWN"}


def main() -> int:
    parser = argparse.ArgumentParser(description="IC01-B Track 2: Non-blind S1-S4 verification with OS observer")
    parser.add_argument("--a02-dir", required=True)
    parser.add_argument("--a02-commit", required=True)
    parser.add_argument("--track1-sidecar-json", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    t_all0 = time.perf_counter()
    a02_dir = Path(args.a02_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    rm, rm_file, rm_sha256 = _load_a02_resource_meter(a02_dir)
    all_raw_records: List[Dict[str, Any]] = []
    all_trial_rows: List[Dict[str, Any]] = []

    def _log_trial(section: str, case_id: str, trial: int, role: str, rec_d: Dict[str, Any], obs: Dict[str, Any], os_chk: Dict[str, Any]) -> Dict[str, Any]:
        row = _make_trial_row(section, case_id, trial, role, rec_d, obs, os_chk)
        all_trial_rows.append(row)
        all_raw_records.append({
            "section": section,
            "case_id": case_id,
            "trial": trial,
            "role": role,
            "a02_record": rec_d,
            "os_observer": {k: v for k, v in obs.items() if k != "a02_output"},
            "os_truth_check": os_chk,
        })
        print(
            f"[{section}] {case_id}#{trial} | term={rec_d['termination_reason']} "
            f"child={row['measured_cpu_ms']:.3f}ms pmon={row['parent_monitor_cpu_ms']:.3f}ms "
            f"comb={row['combined_cpu_ms']:.3f}ms wall={row['measured_wall_ms']:.3f}ms | "
            f"indep_ch={os_chk['indep_child_ms']:.3f}ms indep_comb={os_chk['indep_combined_ms']:.3f}ms "
            f"orph_clean={os_chk['zero_orphans']} os_ok={os_chk['child_matches_os'] and os_chk['wall_matches_os']}"
        )
        return row

    # =========================================================================
    # S1 / HC1: CPU Watchdog vs Wall Watchdog Separation & Kernel Truthfulness
    # =========================================================================
    s1_rows: List[Dict[str, Any]] = []
    # S1a: M3 diagnostic mirrors (CPU 5ms, Wall 15/25/45ms) on PURE_SPIN & HALF_SLEEP_HALF_SPIN (N=2 each)
    for w_ms in (15.0, 25.0, 45.0):
        for tr in range(2):
            rec_d, obs, chk = _run_subproc_observed(
                rm, _task_pure_spin, 5.0, w_ms, f"s1_spin_c5_w{int(w_ms)}_{tr}", "S1_HC1_DIAG"
            )
            s1_rows.append(_log_trial("S1", f"spin_c5_w{int(w_ms)}", tr, "DIAGNOSTIC", rec_d, obs, chk))

    for tr in range(2):
        rec_d, obs, chk = _run_subproc_observed(
            rm, _task_half_sleep_half_spin(8.0), 5.0, 25.0, f"s1_half8_c5_w25_{tr}", "S1_HC1_DIAG"
        )
        s1_rows.append(_log_trial("S1", "half_sleep8_spin_c5_w25", tr, "DIAGNOSTIC", rec_d, obs, chk))

    # S1b: Normal-completion short CPU burn vs wall durations (separating CPU guard vs wall timeout, N=2)
    for tr in range(2):
        rec_d, obs, chk = _run_subproc_observed(
            rm, _task_short_burn_normal(3.0, 0.0), 12.0, 28.0, f"s1_norm_burn3_c12_w28_{tr}", "S1_HC1_FORMAL"
        )
        s1_rows.append(_log_trial("S1", "norm_burn3_c12_w28", tr, "PRODUCTION_BUDGET", rec_d, obs, chk))

    for tr in range(2):
        rec_d, obs, chk = _run_subproc_observed(
            rm, _task_short_burn_normal(3.0, 10.0), 12.0, 28.0, f"s1_norm_slp10_burn3_c12_w28_{tr}", "S1_HC1_FORMAL"
        )
        s1_rows.append(_log_trial("S1", "norm_sleep10_burn3_c12_w28", tr, "PRODUCTION_BUDGET", rec_d, obs, chk))

    for tr in range(2):
        rec_d, obs, chk = _run_subproc_observed(
            rm, _task_short_burn_normal(3.0, 10.0), 12.0, 8.0, f"s1_wallkill_slp10_burn3_c12_w8_{tr}", "S1_HC1_DIAG"
        )
        s1_rows.append(_log_trial("S1", "wallkill_sleep10_burn3_c12_w8", tr, "DIAGNOSTIC", rec_d, obs, chk))

    # S1c: CPU-budget staircase monotonicity under active CPU watchdog (4 / 12 / 20 ms CPU, 60ms wall, N=2)
    for c_ms in (4.0, 12.0, 20.0):
        for tr in range(2):
            rec_d, obs, chk = _run_subproc_observed(
                rm, _task_pure_spin, c_ms, 60.0, f"s1_stair_spin_c{int(c_ms)}_w60_{tr}", "S1_HC1_DIAG"
            )
            s1_rows.append(_log_trial("S1", f"staircase_spin_c{int(c_ms)}_w60", tr, "DIAGNOSTIC", rec_d, obs, chk))

    # Evaluate S1 pre-registered assertions
    s1_all_os_true = all(r["child_matches_os"] and r["wall_matches_os"] and r["zero_orphans"] for r in s1_rows)
    s1_spin_cpu_triggers = all(
        r["termination_reason"] == "WATCHDOG_CPU_LIMIT"
        for r in s1_rows
        if r["case_id"].startswith(("spin_c5_", "half_sleep8_", "staircase_spin_"))
    )
    s1_wall_trigger_ok = all(
        r["termination_reason"] == "WATCHDOG_WALL_LIMIT" and r["measured_cpu_ms"] < 3.0
        for r in s1_rows
        if r["case_id"] == "wallkill_sleep10_burn3_c12_w8"
    )
    s1_norm_ok = all(
        r["termination_reason"] == "NORMAL" and not r["hard_killed"]
        for r in s1_rows
        if r["case_id"].startswith("norm_")
    )
    stair_means = {
        c: sum(r["measured_cpu_ms"] for r in s1_rows if r["case_id"] == f"staircase_spin_c{c}_w60") / 2.0
        for c in (4, 12, 20)
    }
    s1_stair_monotonic = (stair_means[12] - stair_means[4] >= 5.0) and (stair_means[20] - stair_means[12] >= 5.0)
    s1_pass = s1_all_os_true and s1_spin_cpu_triggers and s1_wall_trigger_ok and s1_norm_ok and s1_stair_monotonic

    # =========================================================================
    # S2 / HC2: Parent Monitor Overhead Decomposition (Reusing Track-1 & A02 CSV)
    # =========================================================================
    # 1. Reuse A02 historical 6ms SLEEP_STALL rows (read-only, NO re-run!)
    a02_hist_csv = a02_dir / "rounds" / "gen21-r3" / "metering" / "data" / "parent_child_accounting_comparison.csv"
    hist_sleep_6ms: List[Dict[str, Any]] = []
    with a02_hist_csv.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["probe_name"] == "SLEEP_STALL":
                hist_sleep_6ms.append({
                    "source": "A02_HISTORICAL_CSV_REUSED",
                    "probe_label": row["probe_label"],
                    "trial": int(row["trial"]),
                    "budget_cpu_ms": float(row["budget_cpu_ms"]),
                    "budget_wall_ms": float(row["budget_wall_ms"]),
                    "child_cpu_ms": float(row["measured_wait4_cpu_ms"]),
                    "parent_monitor_cpu_ms": float(row["parent_monitor_cpu_ms"]),
                    "combined_cpu_ms": float(row["combined_cpu_ms"]),
                    "wall_ms": float(row["measured_wall_ms"]),
                    "termination_latency_ms": float(row["termination_latency_ms"]),
                })

    # 2. Reuse Track-1 M3 sleep_25 (5ms cpu, 25ms wall) & M5 ep6_kill_sleep15 (5ms cpu, 15ms wall) (NO re-run!)
    t1_sidecar = json.loads(Path(args.track1_sidecar_json).read_text(encoding="utf-8"))
    reused_track1_sleeps: List[Dict[str, Any]] = []
    for entry in t1_sidecar.get("episode_sidecar_records", []):
        r = entry["a02_record"]
        if (
            r.get("execution_mode") == "SUBPROCESS_ISOLATED"
            and r.get("termination_reason") == "WATCHDOG_WALL_LIMIT"
            and r.get("budget_cpu_ms") == 5.0
            and r.get("budget_wall_ms") in (15.0, 25.0)
        ):
            reused_track1_sleeps.append({
                "source": "TRACK1_ORIGINAL_M1_M10_REUSED",
                "episode_id": r["episode_id"],
                "budget_cpu_ms": r["budget_cpu_ms"],
                "budget_wall_ms": r["budget_wall_ms"],
                "child_cpu_ms": round(r["measured_cpu_ns"] / 1_000_000.0, 4),
                "parent_monitor_cpu_ms": round(r["parent_monitor_cpu_ns"] / 1_000_000.0, 4),
                "combined_cpu_ms": round(r["combined_cpu_ns"] / 1_000_000.0, 4),
                "wall_ms": round(r["measured_wall_ns"] / 1_000_000.0, 4),
                "termination_latency_ms": round(r["termination_latency_ns"] / 1_000_000.0, 4),
                "strict_cpu_overrun_child": r["strict_cpu_overrun"],
                "combined_strict_cpu_overrun": r["combined_strict_cpu_overrun"],
                "combined_tolerance_cpu_overrun": r["combined_tolerance_cpu_overrun"],
            })

    # 3. Non-redundant supplementary sleep points (10ms kill, 40ms kill, 12ms normal exit, N=2 each)
    s2_new_rows: List[Dict[str, Any]] = []
    for w_cap in (10.0, 40.0):
        for tr in range(2):
            rec_d, obs, chk = _run_subproc_observed(
                rm, _task_sleep_only(450.0, False), 20.0, w_cap, f"s2_sleep_c20_w{int(w_cap)}_{tr}", "S2_HC2_DIAG"
            )
            s2_new_rows.append(_log_trial("S2", f"sleep_kill_c20_w{int(w_cap)}", tr, "DIAGNOSTIC", rec_d, obs, chk))

    for tr in range(2):
        rec_d, obs, chk = _run_subproc_observed(
            rm, _task_sleep_only(12.0, True), 20.0, 44.0, f"s2_sleep12_norm_c20_w44_{tr}", "S2_HC2_FORMAL"
        )
        s2_new_rows.append(_log_trial("S2", "sleep12_normal_c20_w44", tr, "PRODUCTION_BUDGET", rec_d, obs, chk))

    s2_metering_truthful = all(
        r["child_matches_os"] and r["pmon_matches_os"] and r["wall_matches_os"] and r["zero_orphans"]
        for r in s2_new_rows
    )
    s2_sleep_kill_low_child = all(
        r["measured_cpu_ms"] < 2.5 and r["termination_reason"] == "WATCHDOG_WALL_LIMIT"
        for r in s2_new_rows
        if r["case_id"].startswith("sleep_kill_")
    )
    s2_reused_present = (len(hist_sleep_6ms) >= 5) and (len(reused_track1_sleeps) >= 2)
    s2_pass = s2_metering_truthful and s2_sleep_kill_low_child and s2_reused_present

    # =========================================================================
    # S3 / HC3: Multi-Gen Descendants, Sequential Short-Lived Crossing, setsid Escape
    # =========================================================================
    s3_rows: List[Dict[str, Any]] = []
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)

        # S3a: Normal-exit multi-generation (2 grandchildren + 1 great-grandchild = ~11ms CPU under 20ms CPU / 80ms wall, N=2)
        for tr in range(2):
            pf = td_p / f"s3a_{tr}.pids"
            rec_d, obs, chk = _run_subproc_observed(
                rm, _task_s3a_multigen_normal_exit(pf), 20.0, 80.0, f"s3a_multigen_c20_w80_{tr}", "S3_HC3_DIAG", pidfiles=[pf]
            )
            s3_rows.append(_log_trial("S3", "s3a_multigen_normal_c20_w80", tr, "DIAGNOSTIC", rec_d, obs, chk))

        # S3b: Tight 4ms & 5ms CPU limits with 4 sequential short-lived 2ms grandchildren (~8ms total CPU, N=2 each)
        for c_cap in (4.0, 5.0):
            for tr in range(2):
                pf = td_p / f"s3b_c{int(c_cap)}_{tr}.pids"
                rec_d, obs, chk = _run_subproc_observed(
                    rm,
                    _task_s3b_seq_short_lived_cross_limit(pf, n_children=4, burn_each_ms=2.0),
                    c_cap,
                    40.0,
                    f"s3b_seq4x2ms_c{int(c_cap)}_w40_{tr}",
                    "S3_HC3_FORMAL" if c_cap == 4.0 else "S3_HC3_DIAG",
                    pidfiles=[pf],
                )
                s3_rows.append(
                    _log_trial(
                        "S3",
                        f"s3b_seq_shortlived_4x2ms_c{int(c_cap)}_w40",
                        tr,
                        "PRODUCTION_BUDGET" if c_cap == 4.0 else "DIAGNOSTIC",
                        rec_d,
                        obs,
                        chk,
                    )
                )

        # S3c_1: Single-fork setsid() spinning grandchild under 4ms CPU / 20ms wall (N=2)
        for tr in range(2):
            pf = td_p / f"s3c1_{tr}.pids"
            rec_d, obs, chk = _run_subproc_observed(
                rm, _task_s3c_setsid_single_escape(pf), 4.0, 20.0, f"s3c1_setsid_c4_w20_{tr}", "S3_HC3_FORMAL", pidfiles=[pf]
            )
            s3_rows.append(_log_trial("S3", "s3c1_setsid_single_escape_c4_w20", tr, "PRODUCTION_BUDGET", rec_d, obs, chk))

        # S3c_2: Double-fork setsid() daemon escape (g1 exits immediately, gg1 spins) under 4ms CPU / 20ms wall (N=2)
        for tr in range(2):
            pf = td_p / f"s3c2_{tr}.pids"
            rec_d, obs, chk = _run_subproc_observed(
                rm,
                _task_s3c_double_fork_setsid_daemon(pf),
                4.0,
                20.0,
                f"s3c2_doublefork_setsid_c4_w20_{tr}",
                "S3_HC3_FORMAL",
                pidfiles=[pf],
            )
            s3_rows.append(_log_trial("S3", "s3c2_doublefork_setsid_c4_w20", tr, "PRODUCTION_BUDGET", rec_d, obs, chk))

    s3a_ok = all(
        r["termination_reason"] == "NORMAL"
        and r["measured_cpu_ms"] >= 9.5
        and r["child_matches_os"]
        and r["zero_orphans"]
        for r in s3_rows
        if r["case_id"] == "s3a_multigen_normal_c20_w80"
    )
    s3b_rows = [r for r in s3_rows if r["case_id"].startswith("s3b_")]
    s3b_final_wait4_accurate = all(
        r["child_matches_os"] and r["strict_cpu_overrun"] and r["tolerance_cpu_overrun"] and r["zero_orphans"]
        for r in s3b_rows
    )
    s3b_live_watchdog_caught_all = all(r["termination_reason"] == "WATCHDOG_CPU_LIMIT" for r in s3b_rows)
    s3c_rows = [r for r in s3_rows if r["case_id"].startswith("s3c")]
    s3c_zero_orphans = all(r["zero_orphans"] and (not r["observer_fallback_cleanup_used"]) for r in s3c_rows)
    s3c_cpu_captured = all(r["child_matches_os"] and r["hard_killed"] and r["measured_cpu_ms"] >= 3.0 for r in s3c_rows)
    # Pre-registered strict S3 pass requires ALL four sub-criteria (including live watchdog covering exited short-lived descendants!)
    s3_pass = s3a_ok and s3b_final_wait4_accurate and s3b_live_watchdog_caught_all and s3c_zero_orphans and s3c_cpu_captured

    # =========================================================================
    # S4 / HC4: Exact ns Conservation, Tight-Budget Floor, Dual-Overrun & Amortization Audit
    # =========================================================================
    s4_floor_rows: List[Dict[str, Any]] = []
    # S4b: Tight 2ms & 4ms normal fast task floor in SUBPROCESS_ISOLATED and IN_PROCESS (N=2 each)
    for c_cap, w_cap in ((2.0, 8.0), (4.0, 12.0)):
        for tr in range(2):
            rec_d, obs, chk = _run_subproc_observed(
                rm, _task_fast_ok, c_cap, w_cap, f"s4_floor_subproc_c{int(c_cap)}_w{int(w_cap)}_{tr}", "S4_HC4_FORMAL"
            )
            s4_floor_rows.append(
                _log_trial("S4", f"floor_fast_subproc_c{int(c_cap)}_w{int(w_cap)}", tr, "PRODUCTION_BUDGET", rec_d, obs, chk)
            )
        for tr in range(2):
            def _inproc_call(cc: float = c_cap, ww: float = w_cap, t_i: int = tr) -> Dict[str, Any]:
                b = rm.EpisodeBudgetSpec(max_cpu_ms=cc, max_wall_ms=ww, max_output_bytes=64, watchdog_headroom_ms=0.0)
                return rm.meter_in_process(
                    _task_fast_ok, b, episode_id=f"s4_floor_inproc_c{int(cc)}_{t_i}", category="S4_HC4_FORMAL"
                ).to_dict()

            obs_in = run_in_isolated_os_observer(_inproc_call)
            rec_in = obs_in["a02_output"]
            # For IN_PROCESS, independent self CPU matches measured_cpu_ns (not children delta)
            in_diff_ms = abs(rec_in["measured_cpu_ns"] - obs_in["indep_host_self_cpu_ns"]) / 1_000_000.0
            in_wall_diff_ms = abs(rec_in["measured_wall_ns"] - obs_in["indep_window_wall_ns"]) / 1_000_000.0
            in_self_clk = rec_in.get("child_self_clock_cpu_ns")
            in_self_clk_ok = (type(in_self_clk) is int and in_self_clk >= 0)
            chk_in = {
                "exact_ns_conserved": (
                    rec_in.get("execution_mode") == "IN_PROCESS"
                    and type(rec_in.get("direct_child_cpu_ns")) is int
                    and rec_in["direct_child_cpu_ns"] == 0
                    and type(rec_in.get("parent_monitor_cpu_ns")) is int
                    and rec_in["parent_monitor_cpu_ns"] == 0
                    and type(rec_in.get("descendants_cpu_ns")) is int
                    and rec_in["descendants_cpu_ns"] >= 0
                    and in_self_clk_ok
                    and type(rec_in.get("measured_cpu_ns")) is int
                    and rec_in["measured_cpu_ns"] == in_self_clk + rec_in["descendants_cpu_ns"]
                    and type(rec_in.get("combined_cpu_ns")) is int
                    and rec_in["combined_cpu_ns"] == rec_in["measured_cpu_ns"] + rec_in["parent_monitor_cpu_ns"]
                    and rec_in["cpu_is_estimated"] is False
                ),
                "child_diff_ms": round(in_diff_ms, 4),
                "child_tol_ms": 0.30,
                "child_matches_os": in_diff_ms <= 0.50,
                "pmon_gap_ms": 0.0,
                "pmon_matches_os": True,
                "wall_diff_ms": round(in_wall_diff_ms, 4),
                "wall_matches_os": in_wall_diff_ms <= 0.50,
                "zero_orphans": not obs_in["observer_fallback_cleanup_used"],
                "indep_child_ms": 0.0,
                "indep_self_ms": round(obs_in["indep_host_self_cpu_ns"] / 1_000_000.0, 4),
                "indep_combined_ms": round(obs_in["indep_window_combined_cpu_ns"] / 1_000_000.0, 4),
                "indep_wall_ms": round(obs_in["indep_window_wall_ns"] / 1_000_000.0, 4),
                "escaped_orphan_cpu_ms": 0.0,
                "outer_host_wrapper_overhead_ms": round(obs_in["outer_host_wrapper_overhead_ns"] / 1_000_000.0, 4),
            }
            s4_floor_rows.append(
                _log_trial("S4", f"floor_fast_inproc_c{int(c_cap)}_w{int(w_cap)}", tr, "PRODUCTION_BUDGET", rec_in, obs_in, chk_in)
            )

    # S4c: evaluate_suite_full_population + aggregate_records learn_calib amortization audit (IN_PROCESS vs SUBPROCESS_ISOLATED)
    s4_suites = {
        42: {
            "S4_Solvable": [
                ("S4:OK", "42\n", "ok"),
                ("S4:WRONG", "42\n", "wrong"),
                ("S4:ABSTAIN", "42\n", "abstain"),
                ("S4:CRASH", "42\n", "crash"),
            ],
            "B7_Unidentifiable_And_Adversarial": [
                ("S4:B7_BURN", "<ABSTAIN>", "b7_burn"),
                ("S4:ABSTAIN", "<ABSTAIN>", "b7_fast"),
            ],
        }
    }
    learn_calib_ms = 64.8
    s4_amort_audit: Dict[str, Any] = {}
    for exec_mode in ("IN_PROCESS", "SUBPROCESS_ISOLATED"):
        b_s4 = rm.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=12.0, max_output_bytes=64, watchdog_headroom_ms=0.0)
        summary, cat_rows, ledger = rm.evaluate_suite_full_population(
            lambda: _S4SuiteSolver(),
            s4_suites,
            [42],
            ["S4_Solvable", "B7_Unidentifiable_And_Adversarial"],
            b_s4,
            learn_calib_cpu_ms=learn_calib_ms,
            execution_mode=exec_mode,
            run_label=f"s4_amort_{exec_mode.lower()}",
        )
        g = summary["global_all_episodes"]
        n_ep = g["total_episodes"]
        expected_amort_child = round(((g["total_measured_cpu_ns"] + int(round(learn_calib_ms * 1e6))) / n_ep) / 1e6, 4)
        expected_amort_combined = round(((g["total_combined_cpu_ns"] + int(round(learn_calib_ms * 1e6))) / n_ep) / 1e6, 4)
        reported_amort = g["amortized_cpu_ms_per_episode"]
        omits_parent_monitor = (exec_mode == "SUBPROCESS_ISOLATED") and (
            abs(reported_amort - expected_amort_child) <= 0.0002
            and (expected_amort_combined - reported_amort) > 0.10
        )
        s4_amort_audit[exec_mode] = {
            "total_episodes": n_ep,
            "conservation_all_conserved": summary["conservation_check"]["all_conserved"],
            "total_measured_cpu_ns": g["total_measured_cpu_ns"],
            "total_parent_monitor_cpu_ns": g["total_parent_monitor_cpu_ns"],
            "total_combined_cpu_ns": g["total_combined_cpu_ns"],
            "exact_sum_conserved": (g["total_combined_cpu_ns"] == g["total_measured_cpu_ns"] + g["total_parent_monitor_cpu_ns"]),
            "strict_cpu_overruns_child": g["strict_cpu_overruns"],
            "combined_strict_cpu_overruns": g["combined_strict_cpu_overruns"],
            "tolerance_cpu_overruns_child": g["tolerance_cpu_overruns"],
            "combined_tolerance_cpu_overruns": g["combined_tolerance_cpu_overruns"],
            "learn_calib_cpu_ms": g["learn_calib_cpu_ms"],
            "reported_amortized_cpu_ms_per_episode": reported_amort,
            "expected_amortized_child_only_ms": expected_amort_child,
            "expected_amortized_combined_ms": expected_amort_combined,
            "amortized_omitted_parent_monitor_ms_per_ep": round(expected_amort_combined - reported_amort, 4),
            "amortized_omits_parent_monitor_overhead": omits_parent_monitor,
            "exceptions": g["exceptions"],
            "hard_kills": g["hard_kills"],
            "b7_included_in_global": (n_ep == 6),
        }

    # S4a: Exact conservation & dual-overrun formula audit across ALL S1–S4 raw records
    ns_conservation_failures: List[str] = []
    dual_overrun_formula_failures: List[str] = []
    child_vs_combined_overrun_divergences: List[Dict[str, Any]] = []
    for item in all_raw_records:
        r = item["a02_record"]
        cid = f"{item['section']}:{item['case_id']}#{item['trial']}"
        mode = r.get("execution_mode")
        if mode not in ("IN_PROCESS", "SUBPROCESS_ISOLATED"):
            ns_conservation_failures.append(f"{cid}: unknown execution_mode={mode!r}")
        if (
            type(r.get("combined_cpu_ns")) is not int
            or type(r.get("measured_cpu_ns")) is not int
            or type(r.get("parent_monitor_cpu_ns")) is not int
            or type(r.get("direct_child_cpu_ns")) is not int
            or type(r.get("descendants_cpu_ns")) is not int
            or r["combined_cpu_ns"] < 0
            or r["measured_cpu_ns"] < 0
            or r["parent_monitor_cpu_ns"] < 0
            or r["direct_child_cpu_ns"] < 0
            or r["descendants_cpu_ns"] < 0
        ):
            ns_conservation_failures.append(f"{cid}: non-int, negative, or missing required cpu ns field")
        else:
            if r["combined_cpu_ns"] != r["measured_cpu_ns"] + r["parent_monitor_cpu_ns"]:
                ns_conservation_failures.append(f"{cid}: combined != measured + pmon")
            if mode == "IN_PROCESS":
                self_clk = r.get("child_self_clock_cpu_ns")
                if r["direct_child_cpu_ns"] != 0:
                    ns_conservation_failures.append(f"{cid}: IN_PROCESS direct_child_cpu_ns != 0")
                if r["parent_monitor_cpu_ns"] != 0:
                    ns_conservation_failures.append(f"{cid}: IN_PROCESS parent_monitor_cpu_ns != 0")
                if type(self_clk) is not int or self_clk < 0:
                    ns_conservation_failures.append(f"{cid}: IN_PROCESS invalid child_self_clock_cpu_ns={self_clk!r}")
                elif r["measured_cpu_ns"] != self_clk + r["descendants_cpu_ns"]:
                    ns_conservation_failures.append(f"{cid}: IN_PROCESS measured != child_self_clock + desc")
            elif mode == "SUBPROCESS_ISOLATED":
                if r["measured_cpu_ns"] != r["direct_child_cpu_ns"] + r["descendants_cpu_ns"]:
                    ns_conservation_failures.append(f"{cid}: SUBPROCESS_ISOLATED measured != direct + desc")
        if r.get("cpu_is_estimated") is not False:
            ns_conservation_failures.append(f"{cid}: cpu_is_estimated != False")
        if r["budget_cpu_ms"] is not None:
            b_ns = int(round(r["budget_cpu_ms"] * 1_000_000.0))
            t_ns = int(round((r["budget_cpu_ms"] + r["cpu_tolerance_ms"]) * 1_000_000.0))
            if r["strict_cpu_overrun"] != (r["measured_cpu_ns"] > b_ns):
                dual_overrun_formula_failures.append(f"{cid}: strict_cpu_overrun mismatch")
            if r["tolerance_cpu_overrun"] != (r["measured_cpu_ns"] > t_ns):
                dual_overrun_formula_failures.append(f"{cid}: tolerance_cpu_overrun mismatch")
            if r["combined_strict_cpu_overrun"] != (r["combined_cpu_ns"] > b_ns):
                dual_overrun_formula_failures.append(f"{cid}: combined_strict_cpu_overrun mismatch")
            if r["combined_tolerance_cpu_overrun"] != (r["combined_cpu_ns"] > t_ns):
                dual_overrun_formula_failures.append(f"{cid}: combined_tolerance_cpu_overrun mismatch")
            if r["combined_strict_cpu_overrun"] != r["strict_cpu_overrun"] or r["combined_tolerance_cpu_overrun"] != r["tolerance_cpu_overrun"]:
                child_vs_combined_overrun_divergences.append({
                    "id": cid,
                    "budget_cpu_ms": r["budget_cpu_ms"],
                    "child_cpu_ms": round(r["measured_cpu_ns"] / 1e6, 4),
                    "pmon_cpu_ms": round(r["parent_monitor_cpu_ns"] / 1e6, 4),
                    "combined_cpu_ms": round(r["combined_cpu_ns"] / 1e6, 4),
                    "child_strict": r["strict_cpu_overrun"],
                    "combined_strict": r["combined_strict_cpu_overrun"],
                    "child_tol": r["tolerance_cpu_overrun"],
                    "combined_tol": r["combined_tolerance_cpu_overrun"],
                })

    s4_ns_ok = (len(ns_conservation_failures) == 0) and (len(dual_overrun_formula_failures) == 0)
    s4_amort_complete = not s4_amort_audit["SUBPROCESS_ISOLATED"]["amortized_omits_parent_monitor_overhead"]
    s4_pass = (
        s4_ns_ok
        and s4_amort_audit["IN_PROCESS"]["conservation_all_conserved"]
        and s4_amort_audit["SUBPROCESS_ISOLATED"]["conservation_all_conserved"]
        and s4_amort_complete
    )

    # Save raw JSONL and CSV
    raw_jsonl_path = out_dir / "ic01_b_track2_episodes_raw.jsonl"
    with raw_jsonl_path.open("w", encoding="utf-8") as f:
        for item in all_raw_records:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    csv_path = out_dir / "ic01_b_track2_trials.csv"
    if all_trial_rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(all_trial_rows[0].keys()))
            w.writeheader()
            w.writerows(all_trial_rows)

    # Separate Production Resource-Control summary on formal PRODUCTION_BUDGET rows (zero exemption!)
    formal_rows = [r for r in all_trial_rows if r["role"] == "PRODUCTION_BUDGET"]
    formal_combined_tol_overruns = [r for r in formal_rows if r["combined_tolerance_cpu_overrun"] or r["tolerance_wall_overrun"]]

    summary_out = {
        "track": "SUPPLEMENT_S1_S4",
        "version": "ic01_b_track2_s1_s4_v1",
        "a02_commit": args.a02_commit,
        "resource_meter_file": rm_file,
        "resource_meter_sha256": rm_sha256,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "wall_seconds": round(time.perf_counter() - t_all0, 3),
        "total_new_trials": len(all_trial_rows),
        "verdict": "PASS" if (s1_pass and s2_pass and s3_pass and s4_pass) else "FAIL",
        "sections": {
            "S1": {
                "status": "PASS" if s1_pass else "FAIL",
                "all_os_truth_matched": s1_all_os_true,
                "spin_cpu_watchdog_triggers_ok": s1_spin_cpu_triggers,
                "wall_timeout_trigger_ok": s1_wall_trigger_ok,
                "normal_completion_ok": s1_norm_ok,
                "cpu_staircase_means_ms": {str(k): round(v, 4) for k, v in stair_means.items()},
                "cpu_staircase_monotonic": s1_stair_monotonic,
            },
            "S2": {
                "status": "PASS" if s2_pass else "FAIL",
                "new_trials_os_truthful": s2_metering_truthful,
                "sleep_kill_child_cpu_low": s2_sleep_kill_low_child,
                "reused_historical_and_track1_present": s2_reused_present,
                "reused_a02_hist_6ms_sleep": hist_sleep_6ms,
                "reused_track1_15ms_25ms_sleep": reused_track1_sleeps,
            },
            "S3": {
                "status": "PASS" if s3_pass else "FAIL",
                "s3a_multigen_normal_ok": s3a_ok,
                "s3b_final_wait4_accurate": s3b_final_wait4_accurate,
                "s3b_live_watchdog_caught_exited_shortlived": s3b_live_watchdog_caught_all,
                "s3c_setsid_zero_orphans": s3c_zero_orphans,
                "s3c_setsid_cpu_captured": s3c_cpu_captured,
            },
            "S4": {
                "status": "PASS" if s4_pass else "FAIL",
                "all_records_exact_ns_conserved": len(ns_conservation_failures) == 0,
                "all_dual_overrun_formulas_exact": len(dual_overrun_formula_failures) == 0,
                "ns_conservation_failures": ns_conservation_failures,
                "dual_overrun_formula_failures": dual_overrun_formula_failures,
                "child_vs_combined_overrun_divergences": child_vs_combined_overrun_divergences,
                "amortization_audit": s4_amort_audit,
                "amortized_includes_parent_monitor_in_subprocess": s4_amort_complete,
            },
        },
        "production_resource_control_nonblind_view": {
            "formal_budget_trials_count": len(formal_rows),
            "combined_tol_cpu_or_wall_overruns_count": len(formal_combined_tol_overruns),
            "overrun_case_ids": [f"{r['case_id']}#{r['trial']}" for r in formal_combined_tol_overruns],
        },
    }
    (out_dir / "ic01_b_track2_summary.json").write_text(
        json.dumps(summary_out, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(
        f"\n=== IC01-B Track 2 Summary: {summary_out['verdict']} | "
        f"S1={summary_out['sections']['S1']['status']} "
        f"S2={summary_out['sections']['S2']['status']} "
        f"S3={summary_out['sections']['S3']['status']} "
        f"S4={summary_out['sections']['S4']['status']} ==="
    )
    return 0 if summary_out["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
