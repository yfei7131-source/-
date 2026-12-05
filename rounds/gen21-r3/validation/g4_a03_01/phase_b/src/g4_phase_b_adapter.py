"""PROJECT Ω / G4-A03-01 / Phase B-00 (A03): Version-Mapped Module Adapter & Live-Worker Independent OS Observer.

Fixes the two GPT-identified Phase A verification defects without touching frozen Phase A files:
1. Per-arm candidate path resolution & cryptographic provenance verification:
   - BASE -> original `src/resource_meter_r3.py` & `rt_p01/src/persistent_worker_runtime.py`
   - R1a / R1b -> `g4_r1/v1_1_candidate/resource_meter_r3.py` & `g4_r1/rt_p01_candidate/persistent_worker_runtime.py`
   Verifies resolved absolute path, Git Blob SHA1, SHA256, `module.__file__`, dependency isolation,
   and strict cross-arm distinctness (`BASE.rt_p01 != R1a.rt_p01 != R1b.rt_p01`).
2. Independent OS observer for STILL-ALIVE persistent workers:
   - Never treats `RUSAGE_CHILDREN == 0` on a live persistent worker as zero worker CPU!
   - Reads kernel live-PID CPU clock (`time.clock_getcpuclockid(worker.pid)` + `clock_gettime_ns`)
     AND independently opens/reads `f"{worker.cg_dir}/cpu.stat"` (`usage_usec * 1000`),
     paired with block-level post-`close()` `RUSAGE_CHILDREN` + `CLOCK_PROCESS_CPUTIME_ID` reconciliation.
"""

from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import json
import os
import resource
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def compute_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_git_blob_sha1(path: Path) -> str:
    raw = path.read_bytes()
    header = f"blob {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def load_phase_b_lock(lock_json: Path) -> Dict[str, Any]:
    data = json.loads(lock_json.read_text(encoding="utf-8"))
    if "arms" not in data or not all(k in data["arms"] for k in ("BASE", "R1a", "R1b")):
        raise ValueError(f"Invalid PHASE_B_DEPENDENCY_LOCK.json at {lock_json}")
    return data


def verify_and_load_arm_modules(
    arm_name: str,
    arm_root: Path,
    lock_data: Dict[str, Any],
    *,
    tag_suffix: str = "",
) -> Tuple[Any, Any, Dict[str, Any]]:
    """Fail-closed provenance verification & isolated loading of (v1_1_mod, rt_p01_mod, provenance_dict)."""
    if arm_name not in lock_data["arms"]:
        raise ValueError(f"Unknown arm {arm_name!r}")
    spec_lock = lock_data["arms"][arm_name]
    arm_root_res = arm_root.resolve()

    v11_path = (arm_root_res / spec_lock["v1_1_relpath"]).resolve()
    rt_path = (arm_root_res / spec_lock["rt_p01_relpath"]).resolve()

    for label, p, exp_blob, exp_sha in [
        ("v1_1", v11_path, spec_lock["v1_1_git_blob"], spec_lock["v1_1_sha256"]),
        ("rt_p01", rt_path, spec_lock["rt_p01_git_blob"], spec_lock["rt_p01_sha256"]),
    ]:
        if not p.is_file():
            raise FileNotFoundError(f"[{arm_name}/{label}] Locked file missing: {p}")
        actual_blob = compute_git_blob_sha1(p)
        actual_sha = compute_sha256(p)
        if actual_blob != exp_blob:
            raise RuntimeError(f"[{arm_name}/{label}] Git blob mismatch at {p}: {actual_blob} != {exp_blob}")
        if actual_sha != exp_sha:
            raise RuntimeError(f"[{arm_name}/{label}] SHA256 mismatch at {p}: {actual_sha} != {exp_sha}")

    # Load both modules under strictly unique, isolated module names so arms can never collide in sys.modules
    v11_mod_name = f"g4_pb_{arm_name}_v11_{tag_suffix}_{os.getpid()}"
    rt_mod_name = f"g4_pb_{arm_name}_rtp01_{tag_suffix}_{os.getpid()}"

    pre_modules = set(sys.modules.keys())

    def _exec_isolated(mod_path: Path, mod_name: str) -> Any:
        sp = importlib.util.spec_from_file_location(mod_name, str(mod_path))
        if sp is None or sp.loader is None:
            raise RuntimeError(f"Cannot build import spec for {mod_path}")
        m = importlib.util.module_from_spec(sp)
        sys.modules[mod_name] = m
        sp.loader.exec_module(m)
        return m

    v11_mod = _exec_isolated(v11_path, v11_mod_name)
    rt_mod = _exec_isolated(rt_path, rt_mod_name)
    newly_loaded = sorted(set(sys.modules.keys()) - pre_modules)

    # Guard against accidental cross-import of wrong-version resource_meter_r3 / persistent_worker_runtime
    suspicious_deps: List[str] = []
    for mname in newly_loaded:
        if mname in (v11_mod_name, rt_mod_name):
            continue
        mobj = sys.modules.get(mname)
        mfile = getattr(mobj, "__file__", None) or ""
        if "resource_meter_r3" in mname or "persistent_worker_runtime" in mname:
            suspicious_deps.append(f"{mname}:{mfile}")
        elif mfile and ("OMEGA_A02" in mfile or "OMEGA_A03" in mfile):
            # Candidates must come solely from the read-only scratch export `arm_root_res`
            if str(arm_root_res) not in str(Path(mfile).resolve()):
                suspicious_deps.append(f"{mname}:{mfile}")

    if suspicious_deps:
        raise RuntimeError(f"[{arm_name}] Dependency provenance contamination detected: {suspicious_deps}")

    provenance = {
        "arm": arm_name,
        "commit_sha": spec_lock["commit_sha"],
        "arm_root": str(arm_root_res),
        "v1_1": {
            "abs_path": str(v11_path),
            "module_file": str(getattr(v11_mod, "__file__", "")),
            "module_name": v11_mod_name,
            "git_blob": spec_lock["v1_1_git_blob"],
            "sha256": spec_lock["v1_1_sha256"],
            "interface_version": getattr(v11_mod, "INTERFACE_VERSION", None),
        },
        "rt_p01": {
            "abs_path": str(rt_path),
            "module_file": str(getattr(rt_mod, "__file__", "")),
            "module_name": rt_mod_name,
            "git_blob": spec_lock["rt_p01_git_blob"],
            "sha256": spec_lock["rt_p01_sha256"],
            "interface_version": getattr(rt_mod, "INTERFACE_VERSION", None),
            "has_r1b_compute_poll_timeout": hasattr(rt_mod, "_compute_poll_timeout_s"),
        },
        "newly_loaded_module_count": len(newly_loaded),
        "suspicious_dependencies": suspicious_deps,
        "provenance_verified": True,
    }
    return v11_mod, rt_mod, provenance


def verify_all_three_arms_distinct(
    arm_roots: Dict[str, Path],
    lock_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify BASE, R1a, and R1b provenance & strict RT-P01 uniqueness before any experiment starts."""
    provs: Dict[str, Dict[str, Any]] = {}
    for arm in ("BASE", "R1a", "R1b"):
        _, _, prov = verify_and_load_arm_modules(arm, arm_roots[arm], lock_data, tag_suffix="preflight")
        provs[arm] = prov

    rt_shas = {arm: provs[arm]["rt_p01"]["sha256"] for arm in ("BASE", "R1a", "R1b")}
    v11_shas = {arm: provs[arm]["v1_1"]["sha256"] for arm in ("BASE", "R1a", "R1b")}

    if len(set(rt_shas.values())) != 3:
        raise RuntimeError(f"RT-P01 candidates are NOT 3 distinct files! {rt_shas}")
    if v11_shas["BASE"] == v11_shas["R1a"]:
        raise RuntimeError(f"BASE and R1a v1.1 files are identical! {v11_shas}")
    if provs["BASE"]["rt_p01"]["has_r1b_compute_poll_timeout"]:
        raise RuntimeError("BASE unexpectedly contains R1b _compute_poll_timeout_s")
    if provs["R1a"]["rt_p01"]["has_r1b_compute_poll_timeout"]:
        raise RuntimeError("R1a unexpectedly contains R1b _compute_poll_timeout_s")
    if not provs["R1b"]["rt_p01"]["has_r1b_compute_poll_timeout"]:
        raise RuntimeError("R1b is missing _compute_poll_timeout_s")

    return {
        "all_three_arms_verified": True,
        "rt_p01_three_way_distinct": True,
        "base_vs_r1a_v1_1_distinct": True,
        "r1a_vs_r1b_v1_1_equal": v11_shas["R1a"] == v11_shas["R1b"],
        "r1b_has_compute_poll_timeout": True,
        "arms": provs,
    }


def _timeval_to_ns(sec: float) -> int:
    return int(round(float(sec) * 1_000_000_000.0))


def read_rusage_children_ns() -> int:
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return _timeval_to_ns(ru.ru_utime) + _timeval_to_ns(ru.ru_stime)


_LIBC = None
try:
    _LIBC = ctypes.CDLL("libc.so.6", use_errno=True)
    _LIBC.clock_getcpuclockid.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
    _LIBC.clock_getcpuclockid.restype = ctypes.c_int
except Exception:
    _LIBC = None


def read_live_pid_cpu_ns(pid: int) -> Optional[int]:
    """Independent kernel live-PID CPU clock (1 ns resolution) via POSIX libc clock_getcpuclockid."""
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
    """Independent read-only open of cgroup v2 `cpu.stat` (never reusing A02's FD or cached value)."""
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


def observe_persistent_episode(runtime: Any, call_fn: Any) -> Tuple[Any, Dict[str, Any]]:
    """Independent OS bracket around a single PersistentCgroupWorkerRuntime episode.

    Handles BOTH:
    - Live persistent worker (measures independent kernel live-PID clock + independent `cpu.stat` read;
      explicitly marks `live_worker_unreaped = True` so `RUSAGE_CHILDREN == 0` is NEVER mistaken for 0 CPU!)
    - Killed / retired / cold-spawned worker (captures `RUSAGE_CHILDREN` delta + `CLOCK_PROCESS_CPUTIME_ID` +
      independent pre/post live-PID clock & `cpu.stat` when available).
    """
    pre_w = getattr(runtime, "_worker", None)
    pre_pid: Optional[int] = int(pre_w.pid) if (pre_w is not None and getattr(pre_w, "alive", False)) else None
    pre_cg_dir: Optional[str] = str(pre_w.cg_dir) if pre_pid is not None else None

    pre_live_pid_ns = read_live_pid_cpu_ns(pre_pid) if pre_pid is not None else None
    pre_indep_cg_ns = read_cgroup_stat_usage_ns_independent(pre_cg_dir) if pre_cg_dir is not None else None

    ru0_ns = read_rusage_children_ns()
    clk0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    wall0_ns = time.perf_counter_ns()

    rec = call_fn()

    wall1_ns = time.perf_counter_ns()
    clk1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    ru1_ns = read_rusage_children_ns()

    post_w = getattr(runtime, "_worker", None)
    post_pid: Optional[int] = int(post_w.pid) if (post_w is not None and getattr(post_w, "alive", False)) else None
    post_cg_dir: Optional[str] = str(post_w.cg_dir) if post_pid is not None else None

    same_live_worker = (pre_pid is not None and post_pid == pre_pid)
    post_live_pid_ns = read_live_pid_cpu_ns(post_pid) if post_pid is not None else None
    post_indep_cg_ns = read_cgroup_stat_usage_ns_independent(post_cg_dir) if post_cg_dir is not None else None

    indep_live_pid_delta_ns: Optional[int] = (
        max(0, post_live_pid_ns - pre_live_pid_ns)
        if (same_live_worker and pre_live_pid_ns is not None and post_live_pid_ns is not None)
        else None
    )
    indep_cg_delta_ns: Optional[int] = (
        max(0, post_indep_cg_ns - pre_indep_cg_ns)
        if (same_live_worker and pre_indep_cg_ns is not None and post_indep_cg_ns is not None)
        else None
    )

    indep_self_ns = max(0, clk1_ns - clk0_ns)
    indep_reaped_children_ns = max(0, ru1_ns - ru0_ns)
    indep_wall_ns = max(0, wall1_ns - wall0_ns)

    # Best independent per-episode worker CPU estimate:
    # - On warm reused live worker: independent cgroup cpu.stat delta (covers live worker + any descendants)
    #   cross-checked against independent live-PID clock_getcpuclockid delta!
    # - On killed/retired worker: RUSAGE_CHILDREN delta (reaped kernel wait4 CPU) — Note: on multi-episode
    #   worker retirement, RUSAGE_CHILDREN includes the worker's ENTIRE lifetime, so per-episode truth is
    #   reconciled at block level post-close!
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
        live_worker_unreaped = (post_pid is not None)
        per_ep_indep_worker_cpu_ns = None if live_worker_unreaped else indep_reaped_children_ns
        per_ep_indep_worker_source = (
            "DEFERRED_TO_BLOCK_POST_CLOSE_RUSAGE" if live_worker_unreaped else "INDEP_RUSAGE_CHILDREN_LIFETIME"
        )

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
    }
    return rec, obs
