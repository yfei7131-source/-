"""PROJECT Ω / Gen-21-R3-IC01-D (A03): Dedicated-Host Independent OS Observer & Cgroup Boundary Verifier (D02).

Fixes the A03 R1 observer defect where per-trial `os.fork()` COW faults, `SubprocessIsolatedRunner()`
construction, `EpisodeBudgetSpec` creation, and JSON serialization were inadvertently included inside
the episode timing bracket:
1. Warm batches run inside a dedicated persistent `host_proc` supervised by an outer `outer_obs` process
   strictly OUTSIDE the host's delegated cgroup v2 scope (`PR_SET_CHILD_SUBREAPER=1` + hard outer timeout
   + strictly scoped rescue cleanup).
2. `host_proc` completes `import numpy`, `import resource_meter_r3`, `SubprocessIsolatedRunner()` init,
   and per-trial `EpisodeBudgetSpec` + task closure construction BEFORE taking `RUSAGE_CHILDREN`,
   `CLOCK_PROCESS_CPUTIME_ID`, and `CLOCK_MONOTONIC` pre-call snapshots, and takes post-call snapshots
   IMMEDIATELY upon return BEFORE `rec.to_dict()`, `/proc` checks, or IPC serialization.
3. Cold diagnostic trials (`D04.2`) spawn a fresh Python subprocess (`--cold-worker`) from the un-delegated
   master process, separately decomposing `import numpy`, `import meter`, `SubprocessIsolatedRunner()`
   delegation bootstrap, and the first episode's gross & aligned OS boundary.
4. PID lifecycle verification records `(pid, starttime_ticks, role)` from `/proc/self/stat` field 22 to
   eliminate PID-reuse ambiguity, and independently checks episode cgroup directory disappearance from
   outside the cgroup.
5. Zero constant subtraction; all raw bracket timestamps and stage overheads are preserved verbatim.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import hashlib
import importlib.util
import json
import os
import resource
import select
import signal
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from ic01_d_a02_compat_adapter import validate_v11_record_dict

_PR_SET_CHILD_SUBREAPER = 36
_DESCENDANT_SAFETY_CEILING_NS = 450_000_000  # 450 ms hard monotonic self-destruct ceiling for synthetic spins


def _timeval_to_ns(sec: float) -> int:
    return int(round(sec * 1_000_000)) * 1_000


def _load_libc() -> Optional[ctypes.CDLL]:
    lib_name = ctypes.util.find_library("c") or "libc.so.6"
    try:
        libc = ctypes.CDLL(lib_name, use_errno=True)
        libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
        libc.prctl.restype = ctypes.c_int
        return libc
    except (OSError, AttributeError):
        return None


def _enable_subreaper(libc: Optional[ctypes.CDLL]) -> bool:
    if libc is None:
        return False
    return libc.prctl(_PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0) == 0


def _read_direct_children(pid: int) -> Set[int]:
    out: Set[int] = set()
    tdir = f"/proc/{pid}/task"
    try:
        tids = os.listdir(tdir)
    except OSError:
        return out
    for tid in tids:
        try:
            with open(f"{tdir}/{tid}/children", "r", encoding="ascii") as f:
                for tok in f.read().strip().split():
                    if tok.isdigit():
                        out.add(int(tok))
        except OSError:
            continue
    return out


def _read_proc_stat_info(pid: int) -> Tuple[str, Optional[int], Optional[int]]:
    """Return `(state, ppid, starttime_ticks)` from `/proc/<pid>/stat`, or `('DEAD', None, None)`."""
    try:
        with open(f"/proc/{pid}/stat", "r", encoding="utf-8", errors="replace") as f:
            raw = f.read()
        rparen = raw.rfind(")")
        if rparen == -1:
            return "UNKNOWN", None, None
        rest = raw[rparen + 2 :].split()
        # rest[0] = state (field 3), rest[1] = ppid (field 4), rest[19] = starttime (field 22)
        state = rest[0] if len(rest) > 0 else "UNKNOWN"
        ppid = int(rest[1]) if len(rest) > 1 else None
        start_ticks = int(rest[19]) if len(rest) > 19 else None
        return state, ppid, start_ticks
    except OSError:
        return "DEAD", None, None


def _read_self_cgroup_path() -> Optional[str]:
    try:
        with open("/proc/self/cgroup", "r", encoding="utf-8") as f:
            for ln in f:
                if ln.startswith("0::"):
                    return "/sys/fs/cgroup" + ln[3:].strip()
    except OSError:
        return None
    return None


def _read_proc_mem_status() -> Dict[str, int]:
    rss = hwm = vmsize = 0
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for ln in f:
                if ln.startswith("VmRSS:"):
                    rss = int(ln.split()[1]) * 1024
                elif ln.startswith("VmHWM:"):
                    hwm = int(ln.split()[1]) * 1024
                elif ln.startswith("VmSize:"):
                    vmsize = int(ln.split()[1]) * 1024
    except OSError:
        pass
    return {"vm_rss_bytes": rss, "vm_hwm_bytes": hwm, "vm_size_bytes": vmsize}


def _list_ep_cgroups(cg_root: Optional[str]) -> List[str]:
    if not cg_root or not os.path.isdir(cg_root):
        return []
    try:
        return sorted(n for n in os.listdir(cg_root) if n.startswith("ep_") and os.path.isdir(os.path.join(cg_root, n)))
    except OSError:
        return []


def _record_pid_atomic(pidfile: Path, role: str) -> None:
    pid = os.getpid()
    _st, ppid, start_ticks = _read_proc_stat_info(pid)
    line = f"{pid} {start_ticks if start_ticks is not None else -1} {ppid if ppid is not None else -1} {role}\n"
    fd = os.open(str(pidfile), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, line.encode("ascii"))
    finally:
        os.close(fd)


def _parse_pidfile(pidfile: Optional[Path]) -> List[Dict[str, Any]]:
    if pidfile is None or not pidfile.is_file():
        return []
    out: List[Dict[str, Any]] = []
    for ln in pidfile.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = ln.strip().split()
        if len(parts) >= 4 and parts[0].isdigit():
            out.append({
                "pid": int(parts[0]),
                "recorded_starttime_ticks": int(parts[1]),
                "recorded_ppid": int(parts[2]),
                "role": parts[3],
            })
    return out


def _inspect_watched_pids(entries: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    inspected: List[Dict[str, Any]] = []
    still_alive: List[Dict[str, Any]] = []
    for e in entries:
        pid = e["pid"]
        rec_st = e["recorded_starttime_ticks"]
        state, cur_ppid, cur_st = _read_proc_stat_info(pid)
        if state == "DEAD":
            verdict = "DEAD"
        elif rec_st >= 0 and cur_st is not None and cur_st != rec_st:
            verdict = "DEAD_PID_REUSED"
        elif state == "Z":
            verdict = "ZOMBIE"
            still_alive.append({"pid": pid, "role": e["role"], "state": state, "starttime_ticks": cur_st})
        else:
            verdict = f"ALIVE_{state}"
            still_alive.append({"pid": pid, "role": e["role"], "state": state, "starttime_ticks": cur_st})
        inspected.append({
            **e,
            "observed_state": state,
            "observed_ppid": cur_ppid,
            "observed_starttime_ticks": cur_st,
            "liveness_verdict": verdict,
        })
    return inspected, still_alive


# ============================================================================
# Synthetic Non-Blind Workloads (Reused Verbatim From A03 R1 S3 + D04 Matrix)
# ============================================================================

def _busy_burn_cpu_ms(target_ms: float) -> None:
    target_ns = int(round(target_ms * 1_000_000.0))
    t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    w0 = time.perf_counter_ns()
    x = 1234567
    while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < target_ns:
        if (time.perf_counter_ns() - w0) > _DESCENDANT_SAFETY_CEILING_NS:
            break
        for _ in range(256):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


def _bounded_spin_forever(max_wall_ns: int = _DESCENDANT_SAFETY_CEILING_NS) -> None:
    w0 = time.perf_counter_ns()
    x = 13579
    while (time.perf_counter_ns() - w0) < max_wall_ns:
        for _ in range(256):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


def build_named_task(task_name: str, task_params: Dict[str, Any], pidfile: Optional[Path]) -> Callable[[], Dict[str, Any]]:
    if task_name == "fast_57":
        def _fast_57() -> Dict[str, Any]:
            return {"output": "57\n", "channel": "D04_FAST_57", "budget_exceeded": False}
        return _fast_57

    if task_name == "pure_spin":
        def _spin() -> Dict[str, Any]:
            _bounded_spin_forever(_DESCENDANT_SAFETY_CEILING_NS)
            return {"output": "<ABSTAIN>", "channel": "SPIN_SAFETY_CEILING_HIT"}
        return _spin

    if task_name == "sleep_stall":
        sleep_s = float(task_params.get("sleep_s", 0.30))
        def _sleep() -> Dict[str, Any]:
            time.sleep(sleep_s)
            return {"output": "<ABSTAIN>", "channel": "SLEEP_STALL_DONE"}
        return _sleep

    if task_name == "s3a_multigen_normal":
        assert pidfile is not None
        def _s3a() -> Dict[str, Any]:
            _record_pid_atomic(pidfile, "direct_child")
            p1 = os.fork()
            if p1 == 0:
                try:
                    _record_pid_atomic(pidfile, "grandchild_1")
                    _busy_burn_cpu_ms(4.0)
                finally:
                    os._exit(0)
            os.waitpid(p1, 0)

            p2 = os.fork()
            if p2 == 0:
                try:
                    _record_pid_atomic(pidfile, "grandchild_2")
                    gg = os.fork()
                    if gg == 0:
                        try:
                            _record_pid_atomic(pidfile, "great_grandchild")
                            _busy_burn_cpu_ms(3.0)
                        finally:
                            os._exit(0)
                    os.waitpid(gg, 0)
                    _busy_burn_cpu_ms(4.0)
                finally:
                    os._exit(0)
            os.waitpid(p2, 0)
            return {"output": "42\n", "channel": "S3A_MULTIGEN_DONE"}
        return _s3a

    if task_name == "s3b_seq_shortlived":
        assert pidfile is not None
        n_children = int(task_params.get("n_children", 4))
        burn_each_ms = float(task_params.get("burn_each_ms", 2.0))
        def _s3b() -> Dict[str, Any]:
            _record_pid_atomic(pidfile, "direct_child")
            for idx in range(n_children):
                gp = os.fork()
                if gp == 0:
                    try:
                        _record_pid_atomic(pidfile, f"short_gc_{idx}")
                        _busy_burn_cpu_ms(burn_each_ms)
                    finally:
                        os._exit(0)
                os.waitpid(gp, 0)
            return {"output": "42\n", "channel": "S3B_SEQ_SHORT_LIVED_DONE"}
        return _s3b

    if task_name == "s3c1_setsid_single":
        assert pidfile is not None
        def _s3c1() -> Dict[str, Any]:
            _record_pid_atomic(pidfile, "direct_child")
            gp = os.fork()
            if gp == 0:
                try:
                    os.setsid()
                    _record_pid_atomic(pidfile, "setsid_grandchild")
                    _bounded_spin_forever(_DESCENDANT_SAFETY_CEILING_NS)
                finally:
                    os._exit(0)
            time.sleep(0.45)
            return {"output": "<ABSTAIN>", "channel": "S3C1_UNEXPECTED_RETURN"}
        return _s3c1

    if task_name == "s3c2_doublefork_setsid":
        assert pidfile is not None
        def _s3c2() -> Dict[str, Any]:
            _record_pid_atomic(pidfile, "direct_child")
            g1 = os.fork()
            if g1 == 0:
                try:
                    os.setsid()
                    _record_pid_atomic(pidfile, "setsid_intermediate_g1")
                    gg1 = os.fork()
                    if gg1 == 0:
                        try:
                            _record_pid_atomic(pidfile, "setsid_daemon_gg1")
                            _bounded_spin_forever(_DESCENDANT_SAFETY_CEILING_NS)
                        finally:
                            os._exit(0)
                finally:
                    os._exit(0)
            os.waitpid(g1, 0)
            time.sleep(0.45)
            return {"output": "<ABSTAIN>", "channel": "S3C2_UNEXPECTED_RETURN"}
        return _s3c2

    raise ValueError(f"Unknown IC01-D task_name: {task_name!r}")


# ============================================================================
# Framed Pipe Helpers
# ============================================================================

def _send_msg(fd: int, obj: Dict[str, Any]) -> None:
    raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    data = struct.pack("!I", len(raw)) + raw
    view = memoryview(data)
    written = 0
    while written < len(data):
        n = os.write(fd, view[written:])
        if n <= 0:
            raise OSError("Short write on framed pipe")
        written += n


def _recv_exact(fd: int, nbytes: int, deadline_ns: Optional[int] = None) -> bytes:
    buf = bytearray()
    while len(buf) < nbytes:
        if deadline_ns is not None:
            rem_s = (deadline_ns - time.perf_counter_ns()) / 1e9
            if rem_s <= 0.0:
                raise TimeoutError("Timed out reading framed pipe")
            rd, _, _ = select.select([fd], [], [], rem_s)
            if not rd:
                raise TimeoutError("Timed out waiting for framed pipe readability")
        chunk = os.read(fd, nbytes - len(buf))
        if not chunk:
            raise EOFError("Unexpected EOF on framed pipe")
        buf.extend(chunk)
    return bytes(buf)


def _recv_msg(fd: int, timeout_s: Optional[float] = None) -> Dict[str, Any]:
    deadline_ns = (time.perf_counter_ns() + int(timeout_s * 1e9)) if timeout_s is not None else None
    hdr = _recv_exact(fd, 4, deadline_ns)
    mlen = struct.unpack("!I", hdr)[0]
    body = _recv_exact(fd, mlen, deadline_ns)
    return json.loads(body.decode("utf-8"))


def _load_a02_module(a02_dir: Path) -> Tuple[Any, str, str]:
    src = a02_dir / "rounds" / "gen21-r3" / "metering" / "src" / "resource_meter_r3.py"
    if not src.is_file():
        raise FileNotFoundError(f"Missing A02 resource_meter_r3.py at {src}")
    if str(src.parent) not in sys.path:
        sys.path.insert(0, str(src.parent))
    spec = importlib.util.spec_from_file_location("a02_ic01d_rm", str(src))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["a02_ic01d_rm"] = mod
    spec.loader.exec_module(mod)
    return mod, str(src), hashlib.sha256(src.read_bytes()).hexdigest()


# ============================================================================
# Exact Pre-Registered OS Truth & Conservation Evaluator (Verbatim S1/S2 Rules)
# ============================================================================

def evaluate_os_truth_agreement(rec_d: Dict[str, Any], obs: Dict[str, Any]) -> Dict[str, Any]:
    """Verify exact 0-ns conservation and verbatim S1/S2 OS comparison tolerances (zero relaxation)."""
    schema_errs = validate_v11_record_dict(rec_d)
    exact_ns_conserved = len(schema_errs) == 0

    mode = rec_d.get("execution_mode")
    a02_child_ns = int(rec_d["measured_cpu_ns"])
    a02_pmon_ns = int(rec_d["parent_monitor_cpu_ns"])
    a02_comb_ns = int(rec_d["combined_cpu_ns"])
    a02_wall_ns = int(rec_d["measured_wall_ns"])

    indep_ch_ns = int(obs["indep_host_reaped_children_cpu_ns"])
    indep_self_ns = int(obs["indep_host_self_cpu_ns"])
    indep_comb_ns = indep_ch_ns + indep_self_ns
    indep_wall_ns = int(obs["indep_window_wall_ns"])
    escaped_ns = int(obs.get("escaped_orphan_cpu_ns", 0))

    zero_orphans = (
        (not bool(obs.get("observer_rescue_used", False)))
        and (len(obs.get("escaped_reparented_pids", [])) == 0)
        and (len(obs.get("escaped_live_watched_pids", [])) == 0)
        and (len(obs.get("outer_residual_ep_cgroups", [])) == 0)
        and (int(rec_d.get("cgroup_procs_remaining_after_cleanup", 0)) == 0)
    )

    if mode == "SUBPROCESS_ISOLATED":
        # Verbatim `PRE_REGISTRATION_SUPPLEMENT.md` Section 4 tolerances:
        # 1. Child-tree: |A02_measured - (indep_child + escaped)| <= max(0.30 ms, 5% * (indep_child + escaped))
        true_tree_ns = indep_ch_ns + escaped_ns
        child_diff_ms = abs(a02_child_ns - true_tree_ns) / 1_000_000.0
        child_tol_ms = max(0.30, 0.05 * (true_tree_ns / 1_000_000.0))
        child_matches_os = child_diff_ms <= child_tol_ms

        # 2. Parent-monitor: A02_pmon <= indep_self + 0.25 ms AND indep_self - A02_pmon <= 1.20 ms
        pmon_excess_ms = (a02_pmon_ns - indep_self_ns) / 1_000_000.0
        pmon_gap_ms = (indep_self_ns - a02_pmon_ns) / 1_000_000.0
        pmon_matches_os = (pmon_excess_ms <= 0.25) and (pmon_gap_ms <= 1.20)

        # 3. Wall-clock: |A02_wall - indep_wall| <= 1.20 ms
        wall_diff_ms = abs(a02_wall_ns - indep_wall_ns) / 1_000_000.0
        wall_gap_ms = (indep_wall_ns - a02_wall_ns) / 1_000_000.0
        wall_matches_os = wall_diff_ms <= 1.20
    else:
        # IN_PROCESS: dedicated host with zero child interference
        child_diff_ms = abs(a02_child_ns - indep_self_ns) / 1_000_000.0
        child_tol_ms = 0.50
        child_matches_os = (child_diff_ms <= 0.50) and (indep_ch_ns == 0)
        pmon_excess_ms = 0.0
        pmon_gap_ms = 0.0
        pmon_matches_os = (a02_pmon_ns == 0)
        wall_diff_ms = abs(a02_wall_ns - indep_wall_ns) / 1_000_000.0
        wall_gap_ms = (indep_wall_ns - a02_wall_ns) / 1_000_000.0
        wall_matches_os = wall_diff_ms <= 0.50

    return {
        "exact_ns_conserved": exact_ns_conserved,
        "schema_and_conservation_errors": schema_errs,
        "child_diff_ms": round(child_diff_ms, 6),
        "child_tol_ms": round(child_tol_ms, 6),
        "child_matches_os": child_matches_os,
        "pmon_excess_ms": round(pmon_excess_ms, 6),
        "pmon_gap_ms": round(pmon_gap_ms, 6),
        "pmon_matches_os": pmon_matches_os,
        "wall_diff_ms": round(wall_diff_ms, 6),
        "wall_gap_ms": round(wall_gap_ms, 6),
        "wall_matches_os": wall_matches_os,
        "zero_orphans": zero_orphans,
        "all_os_truth_ok": bool(
            exact_ns_conserved and child_matches_os and pmon_matches_os and wall_matches_os and zero_orphans
        ),
        "indep_child_ms": round(indep_ch_ns / 1_000_000.0, 6),
        "indep_self_ms": round(indep_self_ns / 1_000_000.0, 6),
        "indep_combined_ms": round(indep_comb_ns / 1_000_000.0, 6),
        "indep_wall_ms": round(indep_wall_ns / 1_000_000.0, 6),
        "a02_combined_vs_indep_combined_gap_ms": round((indep_comb_ns - a02_comb_ns) / 1_000_000.0, 6),
        "escaped_orphan_cpu_ms": round(escaped_ns / 1_000_000.0, 6),
    }


# ============================================================================
# Persistent Dedicated Host Session (Warm Batches — Outer Observer Outside Cgroup)
# ============================================================================

def _host_worker_loop(
    cmd_r: int,
    resp_w: int,
    a02_dir: Path,
    execution_mode: str,
    preload_numpy: bool,
) -> None:
    try:
        initial_cg = _read_self_cgroup_path()
        t_np_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        t_np_w0 = time.perf_counter_ns()
        np_ver = None
        if preload_numpy:
            import numpy as _np  # noqa: F401
            np_ver = str(_np.__version__)
        t_np_w1 = time.perf_counter_ns()
        t_np_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

        t_rm_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        t_rm_w0 = time.perf_counter_ns()
        rm, rm_file, rm_sha256 = _load_a02_module(a02_dir)
        t_rm_w1 = time.perf_counter_ns()
        t_rm_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

        ru_init0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ru_init0_ns = _timeval_to_ns(ru_init0.ru_utime) + _timeval_to_ns(ru_init0.ru_stime)
        t_run_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        t_run_w0 = time.perf_counter_ns()
        runner = None
        deleg_method = None
        cg_root = None
        boot_wall_ns = 0
        boot_cpu_ns = 0
        if execution_mode == "SUBPROCESS_ISOLATED":
            runner = rm.SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")
            deleg_method = runner.delegation_method
            cg_root = runner.cgroup_root
            boot_wall_ns = int(runner.delegation_bootstrap_wall_ns)
            boot_cpu_ns = int(runner.delegation_bootstrap_cpu_ns)
        t_run_w1 = time.perf_counter_ns()
        t_run_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        ru_init1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        ru_init1_ns = _timeval_to_ns(ru_init1.ru_utime) + _timeval_to_ns(ru_init1.ru_stime)

        mem_init = _read_proc_mem_status()
        aff = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else []
        loadavg = list(os.getloadavg()) if hasattr(os, "getloadavg") else []

        _send_msg(resp_w, {
            "event": "INIT_OK",
            "host_pid": os.getpid(),
            "execution_mode": execution_mode,
            "initial_cgroup_path": initial_cg,
            "post_init_cgroup_path": _read_self_cgroup_path(),
            "numpy_preloaded": preload_numpy,
            "numpy_version": np_ver,
            "import_numpy_wall_ns": max(0, t_np_w1 - t_np_w0),
            "import_numpy_cpu_ns": max(0, t_np_c1 - t_np_c0),
            "resource_meter_file": rm_file,
            "resource_meter_sha256": rm_sha256,
            "interface_version": getattr(rm, "INTERFACE_VERSION", None),
            "import_meter_wall_ns": max(0, t_rm_w1 - t_rm_w0),
            "import_meter_cpu_ns": max(0, t_rm_c1 - t_rm_c0),
            "runner_init_wall_ns": max(0, t_run_w1 - t_run_w0),
            "runner_init_cpu_ns": max(0, t_run_c1 - t_run_c0),
            "delegation_method": deleg_method,
            "cgroup_root": cg_root,
            "delegation_bootstrap_wall_ns": boot_wall_ns,
            "delegation_bootstrap_cpu_ns": boot_cpu_ns,
            "rusage_children_delta_during_init_ns": max(0, ru_init1_ns - ru_init0_ns),
            "host_vm_rss_bytes": mem_init["vm_rss_bytes"],
            "host_vm_hwm_bytes": mem_init["vm_hwm_bytes"],
            "host_vm_size_bytes": mem_init["vm_size_bytes"],
            "host_affinity": aff,
            "host_loadavg_init": [round(x, 4) for x in loadavg],
        })

        while True:
            cmd = _recv_msg(cmd_r)
            if cmd.get("op") == "STOP":
                _send_msg(resp_w, {"event": "STOP_OK"})
                return
            if cmd.get("op") != "RUN_TRIAL":
                raise ValueError(f"Unknown host op: {cmd!r}")

            # Pre-bracket setup (strictly OUTSIDE independent OS episode timing bracket)
            st_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            st_w0 = time.perf_counter_ns()
            pidfile = Path(cmd["pidfile"]) if cmd.get("pidfile") else None
            if pidfile is not None and pidfile.exists():
                pidfile.unlink()
            budget = rm.EpisodeBudgetSpec(
                max_cpu_ms=cmd["max_cpu_ms"],
                max_wall_ms=cmd["max_wall_ms"],
                max_output_bytes=int(cmd.get("max_output_bytes", 64)),
                cpu_tolerance_ms=float(cmd.get("cpu_tolerance_ms", 0.20)),
                wall_tolerance_ms=float(cmd.get("wall_tolerance_ms", 0.50)),
                rlimit_as_mb=cmd.get("rlimit_as_mb", 384),
                watchdog_headroom_ms=0.0,
            )
            task_fn = build_named_task(cmd["task_name"], cmd.get("task_params") or {}, pidfile)
            pre_ep_cgs = _list_ep_cgroups(cg_root)
            st_w1 = time.perf_counter_ns()
            st_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

            # === EXACT ALIGNED INDEPENDENT OS BRACKET ===
            # Bracket order: ru_ch0 -> clk0 -> wall0 -> A02_call -> wall1 -> clk1 -> ru_ch1
            ru_ch0 = resource.getrusage(resource.RUSAGE_CHILDREN)
            ru_ch0_ns = _timeval_to_ns(ru_ch0.ru_utime) + _timeval_to_ns(ru_ch0.ru_stime)
            clk0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            wall0_ns = time.perf_counter_ns()

            if execution_mode == "SUBPROCESS_ISOLATED":
                assert runner is not None
                rec = runner.run_callable(
                    task_fn,
                    budget,
                    episode_id=cmd["episode_id"],
                    category=cmd["category"],
                    expected_output=cmd.get("expected_output"),
                    is_unidentifiable=bool(cmd.get("is_unidentifiable", False)),
                    enforce_output_cap=False,
                )
            else:
                rec = rm.meter_in_process(
                    task_fn,
                    budget,
                    episode_id=cmd["episode_id"],
                    category=cmd["category"],
                    expected_output=cmd.get("expected_output"),
                    is_unidentifiable=bool(cmd.get("is_unidentifiable", False)),
                    enforce_output_cap=False,
                )

            wall1_ns = time.perf_counter_ns()
            clk1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            ru_ch1 = resource.getrusage(resource.RUSAGE_CHILDREN)
            ru_ch1_ns = _timeval_to_ns(ru_ch1.ru_utime) + _timeval_to_ns(ru_ch1.ru_stime)
            # === END ALIGNED INDEPENDENT OS BRACKET ===

            # Post-bracket serialization & host-local check (strictly OUTSIDE episode bracket)
            ser_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            ser_w0 = time.perf_counter_ns()
            rec_dict = rec.to_dict()
            post_ep_cgs = _list_ep_cgroups(cg_root)
            host_direct_children = sorted(_read_direct_children(os.getpid()))
            mem_post = _read_proc_mem_status()
            ser_w1 = time.perf_counter_ns()
            ser_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

            _send_msg(resp_w, {
                "event": "TRIAL_OK",
                "a02_record": rec_dict,
                "bracket_order": "ru_ch0 -> clk0 -> wall0 -> A02_call -> wall1 -> clk1 -> ru_ch1",
                "pre_call_setup_wall_ns": max(0, st_w1 - st_w0),
                "pre_call_setup_cpu_ns": max(0, st_c1 - st_c0),
                "indep_host_ru_ch0_ns": ru_ch0_ns,
                "indep_host_ru_ch1_ns": ru_ch1_ns,
                "indep_host_reaped_children_cpu_ns": max(0, ru_ch1_ns - ru_ch0_ns),
                "indep_host_self_cpu_ns": max(0, clk1_ns - clk0_ns),
                "indep_window_combined_cpu_ns": max(0, clk1_ns - clk0_ns) + max(0, ru_ch1_ns - ru_ch0_ns),
                "indep_window_wall_ns": max(0, wall1_ns - wall0_ns),
                "post_record_serialize_wall_ns": max(0, ser_w1 - ser_w0),
                "post_record_serialize_cpu_ns": max(0, ser_c1 - ser_c0),
                "host_pre_ep_cgroups": pre_ep_cgs,
                "host_post_ep_cgroups": post_ep_cgs,
                "host_post_direct_children": host_direct_children,
                "host_post_vm_rss_bytes": mem_post["vm_rss_bytes"],
                "host_post_loadavg": [round(x, 4) for x in os.getloadavg()] if hasattr(os, "getloadavg") else [],
            })
    except BaseException as exc:
        try:
            import traceback as _tb
            _send_msg(resp_w, {
                "event": "HOST_ERROR",
                "exception_type": type(exc).__name__,
                "exception_message": str(exc),
                "traceback": _tb.format_exc(),
            })
        except OSError:
            pass


def _outer_observer_loop(
    m_cmd_r: int,
    m_resp_w: int,
    a02_dir: Path,
    execution_mode: str,
    preload_numpy: bool,
) -> None:
    """Runs strictly OUTSIDE the host's delegated cgroup v2 scope with `PR_SET_CHILD_SUBREAPER=1`."""
    libc = _load_libc()
    subreaper_ok = _enable_subreaper(libc)
    obs_pid = os.getpid()
    obs_cg = _read_self_cgroup_path()
    pre_obs_children = _read_direct_children(obs_pid)

    hc_r, hc_w = os.pipe()
    hr_r, hr_w = os.pipe()
    host_pid = os.fork()
    if host_pid == 0:
        os.close(m_cmd_r)
        os.close(m_resp_w)
        os.close(hc_w)
        os.close(hr_r)
        try:
            _host_worker_loop(hc_r, hr_w, a02_dir, execution_mode, preload_numpy)
        finally:
            os.close(hc_r)
            os.close(hr_w)
            os._exit(0)

    os.close(hc_r)
    os.close(hr_w)

    cg_root: Optional[str] = None
    host_alive = True

    def _scoped_rescue(watched_alive: List[Dict[str, Any]], extra_reparented: List[int], resid_cgs: List[str]) -> Tuple[int, List[Dict[str, Any]]]:
        """Strictly scoped rescue: ONLY kills leftover ep_* inside this host's cgroup_root, reparented children of obs, or verified same-starttime watched PIDs."""
        actions: List[Dict[str, Any]] = []
        escaped_cpu_ns = 0
        if cg_root:
            for ep_name in resid_cgs:
                kpath = os.path.join(cg_root, ep_name, "cgroup.kill")
                try:
                    with open(kpath, "wb") as kf:
                        kf.write(b"1")
                    actions.append({"action": "cgroup_kill", "ep": ep_name})
                except OSError:
                    pass
        for item in watched_alive:
            pid = int(item["pid"])
            st, _pp, cur_start = _read_proc_stat_info(pid)
            if st != "DEAD" and cur_start == item.get("starttime_ticks"):
                try:
                    os.kill(pid, signal.SIGKILL)
                    actions.append({"action": "sigkill_verified_watched_pid", "pid": pid, "role": item.get("role")})
                except OSError:
                    pass
        for rp in extra_reparented:
            if rp == host_pid:
                continue
            try:
                os.kill(rp, signal.SIGKILL)
            except OSError:
                pass
            try:
                _, _st, d_ru = os.wait4(rp, 0)
                c_ns = _timeval_to_ns(d_ru.ru_utime) + _timeval_to_ns(d_ru.ru_stime)
                escaped_cpu_ns += c_ns
                actions.append({"action": "reap_reparented_orphan", "pid": rp, "cpu_ns": c_ns})
            except ChildProcessError:
                pass
        if cg_root:
            time.sleep(0.005)
            for ep_name in _list_ep_cgroups(cg_root):
                try:
                    os.rmdir(os.path.join(cg_root, ep_name))
                    actions.append({"action": "rmdir_residual_ep_cg", "ep": ep_name})
                except OSError:
                    pass
        return escaped_cpu_ns, actions

    try:
        init_msg = _recv_msg(hr_r, timeout_s=15.0)
        if init_msg.get("event") != "INIT_OK":
            _send_msg(m_resp_w, {**init_msg, "outer_observer_pid": obs_pid, "outer_observer_subreaper_ok": subreaper_ok})
            return
        cg_root = init_msg.get("cgroup_root")
        init_msg["outer_observer_pid"] = obs_pid
        init_msg["outer_observer_cgroup_path"] = obs_cg
        init_msg["outer_observer_subreaper_ok"] = subreaper_ok
        init_msg["outer_observer_outside_host_cgroup"] = (cg_root is None) or (obs_cg != cg_root and not (obs_cg or "").startswith(cg_root + "/"))
        _send_msg(m_resp_w, init_msg)

        while True:
            cmd = _recv_msg(m_cmd_r)
            if cmd.get("op") == "STOP":
                if host_alive:
                    _send_msg(hc_w, {"op": "STOP"})
                    try:
                        _recv_msg(hr_r, timeout_s=5.0)
                    except (TimeoutError, EOFError, OSError):
                        pass
                    _, h_st, h_ru = os.wait4(host_pid, 0)
                    host_alive = False
                else:
                    h_st = -1
                    h_ru = None
                # Final post-host-exit check for any reparented orphans or residual cgroups
                time.sleep(0.010)
                final_reparented = sorted(_read_direct_children(obs_pid) - pre_obs_children)
                final_resid_cgs = _list_ep_cgroups(cg_root)
                final_rescue = False
                final_esc_ns = 0
                final_actions: List[Dict[str, Any]] = []
                if final_reparented or final_resid_cgs:
                    final_rescue = True
                    final_esc_ns, final_actions = _scoped_rescue([], final_reparented, final_resid_cgs)
                _send_msg(m_resp_w, {
                    "event": "SESSION_CLOSED",
                    "host_exit_status": int(h_st),
                    "host_total_wait4_cpu_ns": (_timeval_to_ns(h_ru.ru_utime) + _timeval_to_ns(h_ru.ru_stime)) if h_ru else None,
                    "final_reparented_orphans": final_reparented,
                    "final_residual_ep_cgroups": final_resid_cgs,
                    "final_rescue_used": final_rescue,
                    "final_escaped_cpu_ns": final_esc_ns,
                    "final_rescue_actions": final_actions,
                })
                return

            if cmd.get("op") != "RUN_TRIAL":
                raise ValueError(f"Unknown observer op: {cmd!r}")

            outer_timeout_s = float(cmd.get("outer_timeout_s", 3.0))
            post_settle_s = float(cmd.get("post_settle_s", 0.0))
            pidfile = Path(cmd["pidfile"]) if cmd.get("pidfile") else None

            _send_msg(hc_w, cmd)
            t_out_w0 = time.perf_counter_ns()
            try:
                res = _recv_msg(hr_r, timeout_s=outer_timeout_s)
            except TimeoutError:
                # Hard outer timeout rescue — strictly scoped to host_pid + host's ep_* cgroups
                rescue_actions: List[Dict[str, Any]] = [{"action": "outer_timeout_kill_host", "host_pid": host_pid}]
                if cg_root:
                    for ep_name in _list_ep_cgroups(cg_root):
                        try:
                            with open(os.path.join(cg_root, ep_name, "cgroup.kill"), "wb") as kf:
                                kf.write(b"1")
                            rescue_actions.append({"action": "cgroup_kill_on_timeout", "ep": ep_name})
                        except OSError:
                            pass
                try:
                    os.kill(host_pid, signal.SIGKILL)
                except OSError:
                    pass
                try:
                    os.wait4(host_pid, 0)
                except ChildProcessError:
                    pass
                host_alive = False
                _send_msg(m_resp_w, {
                    "event": "TRIAL_TIMEOUT_RESCUE",
                    "observer_rescue_used": True,
                    "rescue_actions": rescue_actions,
                })
                return

            if res.get("event") != "TRIAL_OK":
                _send_msg(m_resp_w, res)
                continue

            # Independent outer inspection STRICTLY OUTSIDE episode cgroup
            chk_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            chk_w0 = time.perf_counter_ns()
            if post_settle_s > 0.0:
                time.sleep(post_settle_s)

            outer_resid_cgs = _list_ep_cgroups(cg_root)
            watched_entries = _parse_pidfile(pidfile)
            watched_inspected, watched_alive = _inspect_watched_pids(watched_entries)
            reparented_now = sorted(_read_direct_children(obs_pid) - pre_obs_children - {host_pid})

            rescue_used = False
            esc_cpu_ns = 0
            rescue_actions = []
            if outer_resid_cgs or watched_alive or reparented_now:
                rescue_used = True
                esc_cpu_ns, rescue_actions = _scoped_rescue(watched_alive, reparented_now, outer_resid_cgs)

            chk_w1 = time.perf_counter_ns()
            chk_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

            res["outer_observer_cgroup_path"] = obs_cg
            res["outer_residual_ep_cgroups"] = outer_resid_cgs
            res["watched_pids_inspected"] = watched_inspected
            res["escaped_live_watched_pids"] = watched_alive
            res["escaped_reparented_pids"] = reparented_now
            res["escaped_orphan_cpu_ns"] = esc_cpu_ns
            res["observer_rescue_used"] = rescue_used
            res["observer_rescue_actions"] = rescue_actions
            res["outer_check_wall_ns"] = max(0, chk_w1 - chk_w0)
            res["outer_check_cpu_ns"] = max(0, chk_c1 - chk_c0)
            res["outer_total_roundtrip_wall_ns"] = max(0, chk_w1 - t_out_w0)
            _send_msg(m_resp_w, res)
    finally:
        for fd in (hc_w, hr_r):
            try:
                os.close(fd)
            except OSError:
                pass
        if host_alive:
            try:
                os.kill(host_pid, signal.SIGKILL)
            except OSError:
                pass
            try:
                os.wait4(host_pid, 0)
            except ChildProcessError:
                pass


class DedicatedHostSession:
    """Context manager running one isolated `outer_obs -> dedicated_host` pair outside master's cgroup."""

    def __init__(self, a02_dir: Path, execution_mode: str, *, preload_numpy: bool = True) -> None:
        self.a02_dir = Path(a02_dir).resolve()
        self.execution_mode = execution_mode
        self.preload_numpy = preload_numpy
        self._cmd_w: int = -1
        self._resp_r: int = -1
        self._obs_pid: int = -1
        self.init_meta: Dict[str, Any] = {}
        self.close_meta: Dict[str, Any] = {}

    def __enter__(self) -> "DedicatedHostSession":
        mc_r, mc_w = os.pipe()
        mr_r, mr_w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(mc_w)
            os.close(mr_r)
            try:
                _outer_observer_loop(mc_r, mr_w, self.a02_dir, self.execution_mode, self.preload_numpy)
            finally:
                os.close(mc_r)
                os.close(mr_w)
                os._exit(0)
        os.close(mc_r)
        os.close(mr_w)
        self._cmd_w = mc_w
        self._resp_r = mr_r
        self._obs_pid = pid

        init_msg = _recv_msg(self._resp_r, timeout_s=20.0)
        if init_msg.get("event") != "INIT_OK":
            self.__exit__(None, None, None)
            raise RuntimeError(f"DedicatedHostSession init failed: {init_msg}")
        self.init_meta = init_msg
        return self

    def run_trial(
        self,
        *,
        task_name: str,
        max_cpu_ms: Optional[float],
        max_wall_ms: Optional[float],
        episode_id: str,
        category: str,
        task_params: Optional[Dict[str, Any]] = None,
        expected_output: Optional[str] = None,
        is_unidentifiable: bool = False,
        max_output_bytes: int = 64,
        pidfile: Optional[Path] = None,
        post_settle_s: float = 0.0,
        outer_timeout_s: Optional[float] = None,
    ) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        if outer_timeout_s is None:
            outer_timeout_s = max(3.0, ((max_wall_ms or 100.0) / 1000.0) + 2.5)
        _send_msg(self._cmd_w, {
            "op": "RUN_TRIAL",
            "task_name": task_name,
            "task_params": task_params or {},
            "max_cpu_ms": max_cpu_ms,
            "max_wall_ms": max_wall_ms,
            "max_output_bytes": max_output_bytes,
            "cpu_tolerance_ms": 0.20,
            "wall_tolerance_ms": 0.50,
            "rlimit_as_mb": 384,
            "episode_id": episode_id,
            "category": category,
            "expected_output": expected_output,
            "is_unidentifiable": is_unidentifiable,
            "pidfile": str(pidfile) if pidfile is not None else None,
            "post_settle_s": post_settle_s,
            "outer_timeout_s": outer_timeout_s,
        })
        resp = _recv_msg(self._resp_r, timeout_s=outer_timeout_s + 2.0)
        if resp.get("event") != "TRIAL_OK":
            raise RuntimeError(f"Trial {episode_id} failed in observer/host: {resp}")
        rec_d = resp["a02_record"]
        obs_d = {k: v for k, v in resp.items() if k not in ("a02_record", "event")}
        os_chk = evaluate_os_truth_agreement(rec_d, obs_d)
        return rec_d, obs_d, os_chk

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._cmd_w >= 0:
            try:
                _send_msg(self._cmd_w, {"op": "STOP"})
                self.close_meta = _recv_msg(self._resp_r, timeout_s=8.0)
            except (TimeoutError, EOFError, OSError):
                pass
            try:
                os.close(self._cmd_w)
            except OSError:
                pass
            self._cmd_w = -1
        if self._resp_r >= 0:
            try:
                os.close(self._resp_r)
            except OSError:
                pass
            self._resp_r = -1
        if self._obs_pid > 0:
            try:
                os.wait4(self._obs_pid, 0)
            except ChildProcessError:
                pass
            self._obs_pid = -1


# ============================================================================
# Cold Diagnostic Subprocess Runner (D04.2 — True Fresh Python Interpreter)
# ============================================================================

def _cold_worker_main(args: argparse.Namespace) -> int:
    t_proc_w0 = time.perf_counter_ns()
    t_proc_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    initial_cg = _read_self_cgroup_path()

    # Stage 1: import numpy (realistic working set)
    t_np_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_np_w0 = time.perf_counter_ns()
    import numpy as _np
    t_np_w1 = time.perf_counter_ns()
    t_np_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    # Stage 2: import resource_meter_r3
    t_rm_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_rm_w0 = time.perf_counter_ns()
    rm, rm_file, rm_sha256 = _load_a02_module(Path(args.a02_dir))
    t_rm_w1 = time.perf_counter_ns()
    t_rm_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    # Stage 3: SubprocessIsolatedRunner cold delegation bootstrap
    ru_i0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru_i0_ns = _timeval_to_ns(ru_i0.ru_utime) + _timeval_to_ns(ru_i0.ru_stime)
    t_run_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_run_w0 = time.perf_counter_ns()
    runner = rm.SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")
    t_run_w1 = time.perf_counter_ns()
    t_run_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru_i1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru_i1_ns = _timeval_to_ns(ru_i1.ru_utime) + _timeval_to_ns(ru_i1.ru_stime)

    # Pre-bracket budget & task construction
    st_c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    st_w0 = time.perf_counter_ns()
    budget = rm.EpisodeBudgetSpec(
        max_cpu_ms=float(args.max_cpu_ms),
        max_wall_ms=float(args.max_wall_ms),
        max_output_bytes=64,
        cpu_tolerance_ms=0.20,
        wall_tolerance_ms=0.50,
        rlimit_as_mb=384,
        watchdog_headroom_ms=0.0,
    )
    task_fn = build_named_task("fast_57", {}, None)
    st_w1 = time.perf_counter_ns()
    st_c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    # Stage 4: Aligned OS bracket around FIRST episode
    ru_ch0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru_ch0_ns = _timeval_to_ns(ru_ch0.ru_utime) + _timeval_to_ns(ru_ch0.ru_stime)
    clk0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    wall0_ns = time.perf_counter_ns()

    rec = runner.run_callable(
        task_fn,
        budget,
        episode_id=args.episode_id,
        category="D04_COLD_DIAGNOSTIC",
        expected_output="57\n",
        enforce_output_cap=False,
    )

    wall1_ns = time.perf_counter_ns()
    clk1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru_ch1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    ru_ch1_ns = _timeval_to_ns(ru_ch1.ru_utime) + _timeval_to_ns(ru_ch1.ru_stime)

    ser_w0 = time.perf_counter_ns()
    rec_d = rec.to_dict()
    ser_w1 = time.perf_counter_ns()
    mem = _read_proc_mem_status()

    out = {
        "cold_worker_pid": os.getpid(),
        "initial_cgroup_path": initial_cg,
        "post_init_cgroup_path": _read_self_cgroup_path(),
        "cgroup_root": runner.cgroup_root,
        "delegation_method": runner.delegation_method,
        "cold_delegation_was_fresh_dbus": runner.delegation_method == "SYSTEMD_USER_DBUS_ZERO_FORK",
        "numpy_version": str(_np.__version__),
        "resource_meter_sha256": rm_sha256,
        "stage_import_numpy_wall_ns": max(0, t_np_w1 - t_np_w0),
        "stage_import_numpy_cpu_ns": max(0, t_np_c1 - t_np_c0),
        "stage_import_meter_wall_ns": max(0, t_rm_w1 - t_rm_w0),
        "stage_import_meter_cpu_ns": max(0, t_rm_c1 - t_rm_c0),
        "stage_runner_init_wall_ns": max(0, t_run_w1 - t_run_w0),
        "stage_runner_init_cpu_ns": max(0, t_run_c1 - t_run_c0),
        "delegation_bootstrap_wall_ns": int(runner.delegation_bootstrap_wall_ns),
        "delegation_bootstrap_cpu_ns": int(runner.delegation_bootstrap_cpu_ns),
        "rusage_children_delta_during_init_ns": max(0, ru_i1_ns - ru_i0_ns),
        "pre_call_setup_wall_ns": max(0, st_w1 - st_w0),
        "pre_call_setup_cpu_ns": max(0, st_c1 - st_c0),
        "bracket_order": "ru_ch0 -> clk0 -> wall0 -> A02_call -> wall1 -> clk1 -> ru_ch1",
        "indep_host_ru_ch0_ns": ru_ch0_ns,
        "indep_host_ru_ch1_ns": ru_ch1_ns,
        "indep_host_reaped_children_cpu_ns": max(0, ru_ch1_ns - ru_ch0_ns),
        "indep_host_self_cpu_ns": max(0, clk1_ns - clk0_ns),
        "indep_window_combined_cpu_ns": max(0, clk1_ns - clk0_ns) + max(0, ru_ch1_ns - ru_ch0_ns),
        "indep_window_wall_ns": max(0, wall1_ns - wall0_ns),
        "post_record_serialize_wall_ns": max(0, ser_w1 - ser_w0),
        "cold_worker_gross_before_exit_wall_ns": max(0, ser_w1 - t_proc_w0),
        "cold_worker_gross_before_exit_cpu_ns": max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t_proc_c0),
        "host_vm_rss_bytes": mem["vm_rss_bytes"],
        "host_vm_size_bytes": mem["vm_size_bytes"],
        "host_affinity": sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else [],
        "host_loadavg": [round(x, 4) for x in os.getloadavg()] if hasattr(os, "getloadavg") else [],
        "a02_record": rec_d,
    }
    Path(args.out_json).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


def run_cold_isolated_trial(
    a02_dir: Path,
    *,
    max_cpu_ms: float,
    max_wall_ms: float,
    episode_id: str,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Run one true cold-host diagnostic trial in a fresh Python subprocess outside any delegated scope."""
    with tempfile.TemporaryDirectory(prefix="ic01d_cold_") as td:
        out_p = Path(td) / "cold_out.json"
        t_sp0 = time.perf_counter_ns()
        proc = subprocess.Popen(
            [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "--cold-worker",
                "--a02-dir",
                str(Path(a02_dir).resolve()),
                "--max-cpu-ms",
                str(max_cpu_ms),
                "--max-wall-ms",
                str(max_wall_ms),
                "--episode-id",
                episode_id,
                "--out-json",
                str(out_p),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        rescue_used = False
        try:
            stdout, stderr = proc.communicate(timeout=max(10.0, (max_wall_ms / 1000.0) + 8.0))
        except subprocess.TimeoutExpired:
            rescue_used = True
            proc.kill()
            stdout, stderr = proc.communicate()
            raise RuntimeError(f"Cold worker {episode_id} timed out (killed): stderr={stderr}")
        t_sp1 = time.perf_counter_ns()
        if proc.returncode != 0 or not out_p.is_file():
            raise RuntimeError(f"Cold worker {episode_id} failed rc={proc.returncode}: stdout={stdout} stderr={stderr}")

        raw = json.loads(out_p.read_text(encoding="utf-8"))
        cg_root = raw.get("cgroup_root")
        outer_resid_cgs = _list_ep_cgroups(cg_root)
        if outer_resid_cgs:
            rescue_used = True
            for ep_name in outer_resid_cgs:
                try:
                    with open(os.path.join(cg_root, ep_name, "cgroup.kill"), "wb") as kf:
                        kf.write(b"1")
                except OSError:
                    pass
                try:
                    os.rmdir(os.path.join(cg_root, ep_name))
                except OSError:
                    pass

        rec_d = raw["a02_record"]
        obs_d = {k: v for k, v in raw.items() if k != "a02_record"}
        obs_d["outer_subprocess_gross_wall_ns"] = max(0, t_sp1 - t_sp0)
        obs_d["outer_observer_cgroup_path"] = _read_self_cgroup_path()
        obs_d["outer_residual_ep_cgroups"] = outer_resid_cgs
        obs_d["escaped_live_watched_pids"] = []
        obs_d["escaped_reparented_pids"] = []
        obs_d["escaped_orphan_cpu_ns"] = 0
        obs_d["observer_rescue_used"] = rescue_used
        os_chk = evaluate_os_truth_agreement(rec_d, obs_d)
        return rec_d, obs_d, os_chk


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cold-worker", action="store_true")
    p.add_argument("--a02-dir", required=True)
    p.add_argument("--max-cpu-ms", required=True)
    p.add_argument("--max-wall-ms", required=True)
    p.add_argument("--episode-id", required=True)
    p.add_argument("--out-json", required=True)
    ns = p.parse_args()
    if ns.cold_worker:
        raise SystemExit(_cold_worker_main(ns))
