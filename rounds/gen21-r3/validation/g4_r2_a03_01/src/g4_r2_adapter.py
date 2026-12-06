"""PROJECT Ω / G4-R2-A03-01 V2.0 (A03): Version-Mapped Loader, Provenance Guard, & Independent OS Observer.

Reuses A03's Phase B live-worker OS observer design (`libc.clock_getcpuclockid(worker.pid)` + independent
read-only `cpu.stat` + post-`close()` `RUSAGE_CHILDREN`) and adds:
1. Strict 3-arm provenance mapping for `R1b` (`bec65b8`), `R2a` (`dbd9a31`), and final `R2` (`0fefd81`),
   explicitly forbidding accidental fallback to original BASE `v1.1` (`769624ed...`).
2. `R2` 18-file `SHA256SUMS` verification & `bounded_quantum_controller.py` cryptographic lock.
3. Lightweight per-poll requested-sleep vs actual-wakeup latency recorder (`PollWakeupTrace`) with
   separate overhead accounting so poll wakeup behavior is directly captured in raw JSONLs.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import importlib.util
import json
import os
import resource
import select
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple


_LIBC = None
try:
    _LIBC = ctypes.CDLL("libc.so.6", use_errno=True)
    _LIBC.clock_getcpuclockid.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    _LIBC.clock_getcpuclockid.restype = ctypes.c_int
except Exception:
    _LIBC = None


def compute_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_git_blob_sha1(path: Path) -> str:
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def load_dependency_lock(lock_json: Path) -> Dict[str, Any]:
    return json.loads(lock_json.read_text(encoding="utf-8"))


def verify_r2_delivery_sha256sums(r2_root: Path, lock: Dict[str, Any]) -> Dict[str, Any]:
    spec = lock["arms"]["R2"]
    sums_path = (r2_root / spec["delivery_sha256sums_rel_path"]).resolve()
    if not sums_path.is_file():
        raise RuntimeError(f"Missing R2 SHA256SUMS: {sums_path}")
    base_dir = sums_path.parent
    entries: List[Dict[str, Any]] = []
    mismatches: List[str] = []
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        expected_sha, rel = line.split(None, 1)
        rel = rel.lstrip("*").strip()
        target = (base_dir / rel).resolve()
        if not target.is_file():
            mismatches.append(f"MISSING:{rel}")
            entries.append({"rel_path": rel, "expected": expected_sha, "actual": None, "ok": False})
            continue
        actual_sha = compute_sha256(target)
        ok = actual_sha == expected_sha
        if not ok:
            mismatches.append(f"MISMATCH:{rel}")
        entries.append({"rel_path": rel, "expected": expected_sha, "actual": actual_sha, "ok": ok})
    expected_cnt = int(spec["delivery_sha256sums_expected_count"])
    if len(entries) != expected_cnt or mismatches:
        raise RuntimeError(
            f"R2 SHA256SUMS verification failed: count={len(entries)} (expected {expected_cnt}), mismatches={mismatches}"
        )
    return {
        "sha256sums_path": str(sums_path),
        "verified_count": len(entries),
        "expected_count": expected_cnt,
        "all_ok": True,
        "entries": entries,
    }


def _import_isolated_module(mod_name: str, file_path: Path) -> Any:
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load spec for {file_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_arm_modules(
    arm_name: str,
    arm_root: Path,
    lock: Dict[str, Any],
    *,
    tag: str = "run",
    load_bqc: bool = False,
) -> Tuple[Any, Any, Optional[Any], Dict[str, Any]]:
    """Load and cryptographically verify `v1_1`, `rt_p01` (and optional `bqc`) for a locked arm."""
    if arm_name not in lock["arms"]:
        raise ValueError(f"Unknown arm {arm_name!r}")
    arm_spec = lock["arms"][arm_name]
    arm_root_res = arm_root.resolve()
    forbidden_base_sha = lock["forbidden_base_v1_1_sha256"]

    v11_path = (arm_root_res / arm_spec["v1_1"]["rel_path"]).resolve()
    rt_path = (arm_root_res / arm_spec["rt_p01"]["rel_path"]).resolve()
    for label, p in (("v1_1", v11_path), ("rt_p01", rt_path)):
        if not p.is_file():
            raise RuntimeError(f"[{arm_name}] Missing {label} file: {p}")

    v11_sha = compute_sha256(v11_path)
    v11_blob = compute_git_blob_sha1(v11_path)
    rt_sha = compute_sha256(rt_path)
    rt_blob = compute_git_blob_sha1(rt_path)

    if v11_sha == forbidden_base_sha:
        raise RuntimeError(f"[{arm_name}] FORBIDDEN BASE v1.1 module loaded: {v11_path}")
    if v11_sha != arm_spec["v1_1"]["sha256"] or v11_blob != arm_spec["v1_1"]["git_blob"]:
        raise RuntimeError(
            f"[{arm_name}] v1_1 mismatch: got sha={v11_sha} blob={v11_blob}, "
            f"expected sha={arm_spec['v1_1']['sha256']} blob={arm_spec['v1_1']['git_blob']}"
        )
    if rt_sha != arm_spec["rt_p01"]["sha256"] or rt_blob != arm_spec["rt_p01"]["git_blob"]:
        raise RuntimeError(
            f"[{arm_name}] rt_p01 mismatch: got sha={rt_sha} blob={rt_blob}, "
            f"expected sha={arm_spec['rt_p01']['sha256']} blob={arm_spec['rt_p01']['git_blob']}"
        )

    pre_modules = set(sys.modules.keys())
    v11_mod_name = f"g4_r2_{arm_name}_v11_{tag}_{os.getpid()}"
    rt_mod_name = f"g4_r2_{arm_name}_rtp01_{tag}_{os.getpid()}"
    v11_mod = _import_isolated_module(v11_mod_name, v11_path)
    rt_mod = _import_isolated_module(rt_mod_name, rt_path)

    if Path(v11_mod.__file__).resolve() != v11_path:
        raise RuntimeError(f"[{arm_name}] v11 __file__ mismatch: {v11_mod.__file__}")
    if Path(rt_mod.__file__).resolve() != rt_path:
        raise RuntimeError(f"[{arm_name}] rt_p01 __file__ mismatch: {rt_mod.__file__}")

    bqc_mod = None
    bqc_prov = None
    if load_bqc:
        if "bqc" not in arm_spec:
            raise ValueError(f"[{arm_name}] No bqc module in dependency lock")
        bqc_path = (arm_root_res / arm_spec["bqc"]["rel_path"]).resolve()
        bqc_sha = compute_sha256(bqc_path)
        bqc_blob = compute_git_blob_sha1(bqc_path)
        if bqc_sha != arm_spec["bqc"]["sha256"] or bqc_blob != arm_spec["bqc"]["git_blob"]:
            raise RuntimeError(f"[{arm_name}] bqc mismatch: sha={bqc_sha} blob={bqc_blob}")
        # Bind `g4_r2_persistent_worker_runtime` to the EXACT verified rt_mod so BQC cannot load another copy!
        sys.modules["g4_r2_persistent_worker_runtime"] = rt_mod
        bqc_mod_name = f"g4_r2_{arm_name}_bqc_{tag}_{os.getpid()}"
        bqc_mod = _import_isolated_module(bqc_mod_name, bqc_path)
        if Path(bqc_mod.__file__).resolve() != bqc_path:
            raise RuntimeError(f"[{arm_name}] bqc __file__ mismatch: {bqc_mod.__file__}")
        bqc_prov = {
            "abs_path": str(bqc_path),
            "module_file": str(Path(bqc_mod.__file__).resolve()),
            "module_name": bqc_mod_name,
            "git_blob": bqc_blob,
            "sha256": bqc_sha,
        }

    post_modules = set(sys.modules.keys()) - pre_modules
    suspicious: List[str] = []
    for mn in sorted(post_modules):
        m = sys.modules.get(mn)
        mf = getattr(m, "__file__", None)
        if mf and ("rounds/gen21-r3/metering" in str(mf) or "rounds\\gen21-r3\\metering" in str(mf)):
            if not str(Path(mf).resolve()).startswith(str(arm_root_res)):
                suspicious.append(f"{mn}:{mf}")
    if suspicious:
        raise RuntimeError(f"[{arm_name}] Cross-arm/repo dependency contamination: {suspicious}")

    prov = {
        "arm": arm_name,
        "commit_sha": arm_spec["commit_sha"],
        "arm_root": str(arm_root_res),
        "v1_1": {
            "abs_path": str(v11_path),
            "module_file": str(Path(v11_mod.__file__).resolve()),
            "module_name": v11_mod_name,
            "git_blob": v11_blob,
            "sha256": v11_sha,
            "interface_version": getattr(v11_mod, "INTERFACE_VERSION", None),
        },
        "rt_p01": {
            "abs_path": str(rt_path),
            "module_file": str(Path(rt_mod.__file__).resolve()),
            "module_name": rt_mod_name,
            "git_blob": rt_blob,
            "sha256": rt_sha,
            "interface_version": getattr(rt_mod, "INTERFACE_VERSION", None),
            "has_compute_poll_timeout": hasattr(rt_mod, "_compute_poll_timeout_s"),
            "has_lifecycle_completeness_states": hasattr(rt_mod, "LIFECYCLE_COMPLETENESS_STATES"),
        },
        "bqc": bqc_prov,
        "newly_loaded_module_count": len(post_modules),
        "suspicious_dependencies": suspicious,
        "provenance_verified": True,
    }
    return v11_mod, rt_mod, bqc_mod, prov


def verify_all_arms_provenance(
    arm_dirs: Dict[str, Path],
    lock: Dict[str, Any],
) -> Dict[str, Any]:
    r2_sums = verify_r2_delivery_sha256sums(arm_dirs["R2"], lock)
    results: Dict[str, Any] = {}
    rt_shas: Dict[str, str] = {}
    v11_shas: Dict[str, str] = {}
    for arm in ("R1b", "R2a", "R2"):
        _, _, _, prov = load_arm_modules(
            arm, arm_dirs[arm], lock, tag="prov", load_bqc=(arm == "R2")
        )
        results[arm] = prov
        rt_shas[arm] = prov["rt_p01"]["sha256"]
        v11_shas[arm] = prov["v1_1"]["sha256"]

    three_way_distinct = len(set(rt_shas.values())) == 3
    all_v11_candidate = len(set(v11_shas.values())) == 1 and next(iter(v11_shas.values())) != lock["forbidden_base_v1_1_sha256"]
    if not three_way_distinct:
        raise RuntimeError(f"RT-P01 NOT 3-way distinct across R1b/R2a/R2: {rt_shas}")
    if not all_v11_candidate:
        raise RuntimeError(f"v1.1 candidate lock violation: {v11_shas}")

    return {
        "all_three_arms_verified": True,
        "rt_p01_three_way_distinct": three_way_distinct,
        "v1_1_candidate_consistent_and_non_base": all_v11_candidate,
        "r2_delivery_sha256sums": {
            "verified_count": r2_sums["verified_count"],
            "expected_count": r2_sums["expected_count"],
            "all_ok": r2_sums["all_ok"],
        },
        "arms": results,
    }


def _timeval_to_ns(sec: float) -> int:
    return int(round(float(sec) * 1_000_000_000.0))


def read_rusage_children_ns() -> int:
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return _timeval_to_ns(ru.ru_utime) + _timeval_to_ns(ru.ru_stime)


def read_live_pid_cpu_ns(pid: int) -> Optional[int]:
    """Independent 1-ns POSIX live-PID CPU clock via libc clock_getcpuclockid."""
    try:
        if hasattr(time, "clock_getcpuclockid"):
            cid = time.clock_getcpuclockid(int(pid))
            return int(time.clock_gettime_ns(cid))
        if _LIBC is None:
            return None
        cid_val = ctypes.c_int()
        rc = _LIBC.clock_getcpuclockid(int(pid), ctypes.byref(cid_val))
        if rc != 0:
            return None
        return int(time.clock_gettime_ns(int(cid_val.value)))
    except (OSError, ProcessLookupError, PermissionError, AttributeError, ValueError):
        return None


def read_cgroup_stat_usage_ns_independent(cg_dir: Optional[str]) -> Optional[int]:
    """Independent read-only open of cgroup v2 cpu.stat (never reusing A02's FD or cache)."""
    if not cg_dir:
        return None
    stat_p = Path(cg_dir) / "cpu.stat"
    try:
        for line in stat_p.read_text(encoding="ascii").splitlines():
            if line.startswith("usage_usec "):
                return int(line.split()[1]) * 1000
    except (OSError, ValueError, IndexError):
        return None
    return None


def read_self_cgroup_path() -> str:
    try:
        for line in Path("/proc/self/cgroup").read_text(encoding="utf-8").splitlines():
            parts = line.split(":", 2)
            if len(parts) == 3 and parts[0] == "0":
                return "/sys/fs/cgroup" + parts[2]
    except OSError:
        pass
    return "UNKNOWN"


def list_residual_worker_cgroups(cg_root: Optional[str]) -> List[str]:
    if not cg_root:
        return []
    root = Path(cg_root)
    if not root.is_dir():
        return []
    try:
        return sorted(str(p) for p in root.iterdir() if p.is_dir() and p.name.startswith(("w_", "ep_")))
    except OSError:
        return []


@contextlib.contextmanager
def capture_poll_wakeups(rt_mod: Any) -> Iterator[List[Dict[str, Any]]]:
    """Non-invasive lightweight wrapper around `rt_mod.select.select` capturing requested vs actual wakeup ns.

    Records ONLY waits with an explicit timeout (`timeout is not None`) inside the watchdog loop (excluding
    the 0.05s write-drain path `wlist != []`), adding < 0.2 us per poll and reporting exact wrapper count.
    """
    events: List[Dict[str, Any]] = []
    sel_mod = getattr(rt_mod, "select", select)
    orig_select = sel_mod.select

    def _traced_select(rlist: Any, wlist: Any, xlist: Any, timeout: Optional[float] = None) -> Any:
        if timeout is not None and rlist and not wlist:
            req_ns = max(0, int(round(float(timeout) * 1_000_000_000.0)))
            t0 = time.perf_counter_ns()
            res = orig_select(rlist, wlist, xlist, timeout)
            dt_ns = max(0, time.perf_counter_ns() - t0)
            woke_by_io = bool(res[0])
            events.append(
                {
                    "api": "select.select",
                    "requested_ns": req_ns,
                    "actual_ns": dt_ns,
                    "woke_by_io": woke_by_io,
                    "wakeup_overshoot_ns": (dt_ns - req_ns) if not woke_by_io else None,
                }
            )
            return res
        return orig_select(rlist, wlist, xlist, timeout)

    sel_mod.select = _traced_select  # type: ignore[assignment]
    try:
        yield events
    finally:
        sel_mod.select = orig_select  # type: ignore[assignment]


def observe_persistent_episode(
    runtime: Any,
    rt_mod: Any,
    call_fn: Any,
) -> Tuple[Any, Dict[str, Any]]:
    """Independent OS bracket around a single PersistentCgroupWorkerRuntime call (with poll wakeup trace)."""
    pre_w = getattr(runtime, "_worker", None)
    pre_pid: Optional[int] = int(pre_w.pid) if (pre_w is not None and getattr(pre_w, "alive", False)) else None
    pre_cg_dir: Optional[str] = str(pre_w.cg_dir) if pre_pid is not None else None

    pre_live_pid_ns = read_live_pid_cpu_ns(pre_pid) if pre_pid is not None else None
    pre_indep_cg_ns = read_cgroup_stat_usage_ns_independent(pre_cg_dir) if pre_cg_dir is not None else None

    ru0_ns = read_rusage_children_ns()
    clk0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    wall0_ns = time.perf_counter_ns()

    with capture_poll_wakeups(rt_mod) as poll_events:
        res = call_fn()

    wall1_ns = time.perf_counter_ns()
    clk1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru1_ns = read_rusage_children_ns()

    post_w = getattr(runtime, "_worker", None)
    post_pid: Optional[int] = int(post_w.pid) if (post_w is not None and getattr(post_w, "alive", False)) else None
    post_cg_dir: Optional[str] = str(post_w.cg_dir) if post_pid is not None else None

    same_live_worker = pre_pid is not None and post_pid == pre_pid
    post_live_pid_ns = read_live_pid_cpu_ns(post_pid) if post_pid is not None else None
    post_indep_cg_ns = read_cgroup_stat_usage_ns_independent(post_cg_dir) if post_cg_dir is not None else None

    indep_live_pid_delta_ns = (
        max(0, post_live_pid_ns - pre_live_pid_ns)
        if (same_live_worker and pre_live_pid_ns is not None and post_live_pid_ns is not None)
        else None
    )
    indep_cg_delta_ns = (
        max(0, post_indep_cg_ns - pre_indep_cg_ns)
        if (same_live_worker and pre_indep_cg_ns is not None and post_indep_cg_ns is not None)
        else None
    )
    indep_self_ns = max(0, clk1_ns - clk0_ns)
    indep_reaped_children_ns = max(0, ru1_ns - ru0_ns)
    indep_wall_ns = max(0, wall1_ns - wall0_ns)

    if same_live_worker:
        live_worker_unreaped = True
        per_ep_indep_worker_cpu_ns = indep_cg_delta_ns if indep_cg_delta_ns is not None else indep_live_pid_delta_ns
        if indep_cg_delta_ns is not None and indep_live_pid_delta_ns is not None:
            per_ep_indep_worker_source = "INDEP_CGROUP_CPU_STAT_AND_PID_CLOCK"
        elif indep_cg_delta_ns is not None:
            per_ep_indep_worker_source = "INDEP_CGROUP_CPU_STAT_ONLY"
        elif indep_live_pid_delta_ns is not None:
            per_ep_indep_worker_source = "INDEP_LIVE_PID_CLOCK_ONLY"
        else:
            per_ep_indep_worker_source = "INDEP_LIVE_UNAVAILABLE"
    else:
        live_worker_unreaped = post_pid is not None
        per_ep_indep_worker_cpu_ns = None if live_worker_unreaped else indep_reaped_children_ns
        per_ep_indep_worker_source = (
            "DEFERRED_TO_BLOCK_POST_CLOSE_RUSAGE" if live_worker_unreaped else "INDEP_RUSAGE_CHILDREN_LIFETIME"
        )

    timeout_overshoots = [e["wakeup_overshoot_ns"] for e in poll_events if e["wakeup_overshoot_ns"] is not None]
    obs = {
        "pre_worker_pid": pre_pid,
        "post_worker_pid": post_pid,
        "same_live_worker": same_live_worker,
        "live_worker_unreaped": live_worker_unreaped,
        "indep_self_cpu_ns": indep_self_ns,
        "indep_reaped_children_rusage_ns": indep_reaped_children_ns,
        "indep_live_pid_clock_delta_ns": indep_live_pid_delta_ns,
        "indep_cgroup_stat_delta_ns": indep_cg_delta_ns,
        "per_ep_indep_worker_cpu_ns": per_ep_indep_worker_cpu_ns,
        "per_ep_indep_worker_source": per_ep_indep_worker_source,
        "indep_wall_ns": indep_wall_ns,
        "poll_trace_count": len(poll_events),
        "poll_timeout_expiry_count": len(timeout_overshoots),
        "poll_max_wakeup_overshoot_ns": max(timeout_overshoots) if timeout_overshoots else None,
        "poll_events": poll_events,
    }
    return res, obs


def reconcile_block_after_close(
    *,
    ru0_ns: int,
    clk0_ns: int,
    wall0_ns: int,
    a02_ep_combined_cpu_ns: int,
    a02_lifecycle_cpu_ns: int,
    cg_root: Optional[str],
    between_ep_harness_self_cpu_ns: int = 0,
) -> Dict[str, Any]:
    wall1_ns = time.perf_counter_ns()
    clk1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru1_ns = read_rusage_children_ns()

    indep_children_ns = max(0, ru1_ns - ru0_ns)
    indep_self_ns = max(0, clk1_ns - clk0_ns)
    indep_total_ns = indep_children_ns + indep_self_ns
    indep_wall_ns = max(0, wall1_ns - wall0_ns)
    a02_total_ns = int(a02_ep_combined_cpu_ns) + int(a02_lifecycle_cpu_ns)
    raw_gap_ns = indep_total_ns - a02_total_ns
    residuals = list_residual_worker_cgroups(cg_root)

    return {
        "indep_block_children_rusage_ns": indep_children_ns,
        "indep_block_self_cpu_ns": indep_self_ns,
        "indep_block_total_cpu_ns": indep_total_ns,
        "indep_block_wall_ns": indep_wall_ns,
        "a02_ep_combined_cpu_ns": int(a02_ep_combined_cpu_ns),
        "a02_lifecycle_cpu_ns": int(a02_lifecycle_cpu_ns),
        "a02_total_accounted_cpu_ns": a02_total_ns,
        "raw_observer_plus_unaccounted_gap_ns": raw_gap_ns,
        "between_ep_harness_self_cpu_ns": int(between_ep_harness_self_cpu_ns),
        "a02_to_indep_raw_ratio": round(a02_total_ns / indep_total_ns, 4) if indep_total_ns > 0 else None,
        "residual_worker_cgroups": residuals,
    }
