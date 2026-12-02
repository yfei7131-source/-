"""
PROJECT OMEGA-Q / P00-05-R2 (Closes B06):
True OS-Level Process Isolation, Kernel RLIMIT_AS Memory Cap, Hard SIGKILL
Wall-Clock Timeout, and Separated OS Peak RSS (VmHWM / ru_maxrss) vs tracemalloc.

Unlike cooperative in-process checks, this guard spawns an isolated child process
so C/NumPy allocations and infinite loops are strictly enforced by the Linux kernel.
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional


ENERGY_STATUS = "能耗尚未实测 (No physical RAPL/power sensor in sandbox CPU environment)"


@dataclass
class ProcessGuardResult:
    status: str  # "OK", "TIMEOUT_KILLED", "OOM_OR_MEMORY_LIMIT", "ERROR"
    returncode: Optional[int]
    wall_ms: float
    child_max_rss_bytes: int
    child_vm_hwm_bytes: int
    child_tracemalloc_peak_bytes: int
    mem_limit_mb: int
    timeout_s: float
    payload: Optional[Dict[str, Any]] = None
    stderr_tail: str = ""
    energy_status: str = ENERGY_STATUS

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


_WRAPPER_CODE = r'''
import json, os, resource, sys, tracemalloc, importlib.util

def read_vm_hwm_bytes():
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024

def main():
    mem_mb = int(sys.argv[1])
    cpu_s = int(sys.argv[2])
    out_path = sys.argv[3]
    target_script = sys.argv[4]
    target_func = sys.argv[5]
    kwargs_json = sys.argv[6]

    # Enforce kernel-level hard memory limit (RLIMIT_AS) and CPU limit (RLIMIT_CPU)
    if mem_mb > 0:
        limit_bytes = mem_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))
    if cpu_s > 0:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))

    tracemalloc.start()
    try:
        spec = importlib.util.spec_from_file_location("_guarded_mod", target_script)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["_guarded_mod"] = mod
        sys.path.insert(0, os.path.dirname(os.path.abspath(target_script)))
        spec.loader.exec_module(mod)
        fn = getattr(mod, target_func)
        kwargs = json.loads(kwargs_json)
        res = fn(**kwargs)
        _, tm_peak = tracemalloc.get_traced_memory()
        vm_hwm = read_vm_hwm_bytes()
        max_rss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({
                "status": "OK",
                "payload": res,
                "child_tracemalloc_peak_bytes": tm_peak,
                "child_vm_hwm_bytes": vm_hwm,
                "child_max_rss_bytes": max_rss,
            }, f)
    except MemoryError as e:
        _, tm_peak = tracemalloc.get_traced_memory()
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({
                "status": "OOM_OR_MEMORY_LIMIT",
                "error": str(e),
                "child_tracemalloc_peak_bytes": tm_peak,
                "child_vm_hwm_bytes": read_vm_hwm_bytes(),
                "child_max_rss_bytes": int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024,
            }, f)
        sys.exit(137)

if __name__ == "__main__":
    main()
'''


def run_in_isolated_process(
    target_script: str,
    target_func: str,
    kwargs: Optional[Dict[str, Any]] = None,
    mem_limit_mb: int = 512,
    timeout_s: float = 15.0,
) -> ProcessGuardResult:
    """
    Execute `target_func(**kwargs)` from `target_script` in a fresh OS subprocess
    with kernel-enforced RLIMIT_AS, RLIMIT_CPU, and hard SIGKILL wall-clock timeout.
    """
    kwargs = kwargs or {}
    with tempfile.TemporaryDirectory(prefix="omega_q_guard_") as td:
        wrapper_path = os.path.join(td, "wrapper.py")
        out_path = os.path.join(td, "result.json")
        with open(wrapper_path, "w", encoding="utf-8") as f:
            f.write(_WRAPPER_CODE)

        cpu_s = max(1, int(timeout_s) + 1)
        cmd = [
            sys.executable,
            wrapper_path,
            str(mem_limit_mb),
            str(cpu_s),
            out_path,
            os.path.abspath(target_script),
            target_func,
            json.dumps(kwargs),
        ]

        t0 = time.perf_counter()
        env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        try:
            _, stderr = proc.communicate(timeout=timeout_s)
            wall_ms = (time.perf_counter() - t0) * 1000.0
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            proc.kill()
            _, stderr = proc.communicate()
            wall_ms = (time.perf_counter() - t0) * 1000.0
            return ProcessGuardResult(
                status="TIMEOUT_KILLED",
                returncode=-9,
                wall_ms=round(wall_ms, 3),
                child_max_rss_bytes=0,
                child_vm_hwm_bytes=0,
                child_tracemalloc_peak_bytes=0,
                mem_limit_mb=mem_limit_mb,
                timeout_s=timeout_s,
                payload=None,
                stderr_tail=(stderr or "")[-400:],
            )

        if os.path.exists(out_path):
            with open(out_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return ProcessGuardResult(
                status=data.get("status", "ERROR"),
                returncode=rc,
                wall_ms=round(wall_ms, 3),
                child_max_rss_bytes=int(data.get("child_max_rss_bytes", 0)),
                child_vm_hwm_bytes=int(data.get("child_vm_hwm_bytes", 0)),
                child_tracemalloc_peak_bytes=int(data.get("child_tracemalloc_peak_bytes", 0)),
                mem_limit_mb=mem_limit_mb,
                timeout_s=timeout_s,
                payload=data.get("payload"),
                stderr_tail=(stderr or "")[-400:],
            )

        # Killed by OS signal (e.g. SIGKILL/SIGSEGV/MemoryError before JSON write)
        status = "OOM_OR_MEMORY_LIMIT" if (rc in (-9, 137, 134) or "MemoryError" in (stderr or "")) else "ERROR"
        return ProcessGuardResult(
            status=status,
            returncode=rc,
            wall_ms=round(wall_ms, 3),
            child_max_rss_bytes=0,
            child_vm_hwm_bytes=0,
            child_tracemalloc_peak_bytes=0,
            mem_limit_mb=mem_limit_mb,
            timeout_s=timeout_s,
            payload=None,
            stderr_tail=(stderr or "")[-400:],
        )


# ---------------------------------------------------------------------------
# Active Fault-Injection Targets for B06 Verification
# ---------------------------------------------------------------------------

def _fault_memory_bomb(alloc_mb: int = 400) -> Dict[str, Any]:
    import numpy as np
    arr = np.ones((alloc_mb * 1024 * 1024 // 8,), dtype=np.float64)
    return {"sum": float(arr[0])}


def _fault_infinite_loop() -> Dict[str, Any]:
    x = 0
    while True:
        x = (x + 1) & 0xFFFFFFFF


def _healthy_probe(size_mb: int = 8) -> Dict[str, Any]:
    import numpy as np
    arr = np.arange(size_mb * 1024 * 1024 // 8, dtype=np.float64)
    return {"len": int(arr.size), "checksum": float(arr[-1])}


def verify_b06_process_guards(data_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)
    this_file = os.path.abspath(__file__)

    r_ok = run_in_isolated_process(this_file, "_healthy_probe", {"size_mb": 8}, mem_limit_mb=512, timeout_s=5.0)
    r_oom = run_in_isolated_process(this_file, "_fault_memory_bomb", {"alloc_mb": 400}, mem_limit_mb=256, timeout_s=5.0)
    r_to = run_in_isolated_process(this_file, "_fault_infinite_loop", {}, mem_limit_mb=256, timeout_s=0.6)

    summary = {
        "healthy_probe": r_ok.to_dict(),
        "oom_fault_injection": r_oom.to_dict(),
        "timeout_fault_injection": r_to.to_dict(),
        "b06_all_passed": (
            r_ok.status == "OK"
            and r_ok.child_vm_hwm_bytes > r_ok.child_tracemalloc_peak_bytes
            and r_oom.status == "OOM_OR_MEMORY_LIMIT"
            and r_to.status == "TIMEOUT_KILLED"
        ),
    }
    with open(os.path.join(data_dir, "b06_process_guard_audit.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    lines = [
        "=== PROJECT OMEGA-Q / P00-05-R2 (B06): True OS Process-Level Memory & Timeout Guard ===",
        f"1. Healthy 8MB NumPy probe (RLIMIT_AS=512MB): status={r_ok.status}, wall={r_ok.wall_ms:.1f}ms, "
        f"OS_VmHWM={r_ok.child_vm_hwm_bytes/1e6:.2f}MB, tracemalloc={r_ok.child_tracemalloc_peak_bytes/1e6:.2f}MB",
        f"2. 400MB C/NumPy memory bomb (RLIMIT_AS=256MB): status={r_oom.status}, rc={r_oom.returncode}, wall={r_oom.wall_ms:.1f}ms",
        f"3. Infinite loop hang (timeout=0.6s): status={r_to.status}, rc={r_to.returncode}, wall={r_to.wall_ms:.1f}ms",
        f"B06 Kernel Guard Closure Verdict: {'PASS' if summary['b06_all_passed'] else 'FAIL'}",
    ]
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return summary


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    verify_b06_process_guards(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "b06_process_guard.log"),
    )
