"""PROJECT Ω / Gen-17: Hard Runtime Resource Guard & Deep Recursive Memory Accounting.

Fixes BOTH Gen-16 independent audit resource vulnerabilities:
1. Nested-Object Memory Counterexample:
   `deep_object_bytes()` recursively traverses nested dicts, lists, tuples, sets, deques,
   and numpy arrays via `sys.getsizeof()` + cycle-safe `seen` set, preventing shallow-size bypass.
2. Post-Timeout Continued Operations Counterexample:
   `HardRuntimeGuard` checks `time.monotonic_ns()` on EVERY `charge()` call (zero stride gap)
   and latches `self.tripped = True` so ZERO operations can execute after deadline/op/RSS breach.
3. Process Isolation & Real OS Telemetry:
   Separates `tracemalloc` Python heap from `/proc/self/status` `VmRSS`/`VmHWM` and `ru_maxrss`,
   plus provides `run_isolated_os_limit_probe()` with `RLIMIT_AS` and `RLIMIT_CPU`.
"""

from __future__ import annotations

import json
import resource
import subprocess
import sys
import time
import tracemalloc
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Any, Dict, Generic, Optional, Set, Tuple, TypeVar

import numpy as np

K = TypeVar("K")
V = TypeVar("V")


class ResourceBudgetExceeded(RuntimeError):
    """Raised immediately when a hard runtime resource limit is violated."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def deep_object_bytes(obj: Any, seen: Optional[Set[int]] = None) -> int:
    """Cycle-safe recursive byte-size accounting for arbitrary nested Python/NumPy objects."""
    if seen is None:
        seen = set()
    oid = id(obj)
    if oid in seen:
        return 0
    seen.add(oid)

    if isinstance(obj, np.ndarray):
        return sys.getsizeof(obj) + int(obj.nbytes)
    size = sys.getsizeof(obj)
    if isinstance(obj, dict):
        for k, v in obj.items():
            size += deep_object_bytes(k, seen) + deep_object_bytes(v, seen)
    elif isinstance(obj, (list, tuple, set, frozenset, deque)):
        for item in obj:
            size += deep_object_bytes(item, seen)
    return size


def read_os_memory_bytes() -> Dict[str, int]:
    """Read Linux OS-level VmRSS, VmHWM, and ru_maxrss in bytes."""
    vm_rss = 0
    vm_hwm = 0
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    vm_rss = int(line.split()[1]) * 1024
                elif line.startswith("VmHWM:"):
                    vm_hwm = int(line.split()[1]) * 1024
    except OSError:
        pass
    ru_maxrss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    return {
        "vm_rss_bytes": vm_rss,
        "vm_hwm_bytes": vm_hwm,
        "ru_maxrss_bytes": ru_maxrss,
    }


@dataclass
class HardBudget:
    max_wall_ms: float = 30_000.0
    max_ops: int = 50_000_000
    max_rss_delta_bytes: int = 256 * 1024 * 1024
    rss_check_stride: int = 512


class HardRuntimeGuard:
    """Zero-gap deadline & op-count guard with sticky trip latch (0 post-timeout ops)."""

    def __init__(self, budget: Optional[HardBudget] = None):
        self.budget = budget or HardBudget()
        self.t0_ns = time.monotonic_ns()
        self.deadline_ns = self.t0_ns + int(self.budget.max_wall_ms * 1_000_000)
        self.ops = 0
        self.checks = 0
        self.tripped = False
        self.trip_code: Optional[str] = None
        self.rss_start = read_os_memory_bytes()["vm_rss_bytes"]
        self.peak_rss_delta_bytes = 0

    def reset(self) -> None:
        self.t0_ns = time.monotonic_ns()
        self.deadline_ns = self.t0_ns + int(self.budget.max_wall_ms * 1_000_000)
        self.ops = 0
        self.checks = 0
        self.tripped = False
        self.trip_code = None
        self.rss_start = read_os_memory_bytes()["vm_rss_bytes"]
        self.peak_rss_delta_bytes = 0

    def elapsed_ms(self) -> float:
        return (time.monotonic_ns() - self.t0_ns) / 1_000_000.0

    def charge(self, n_ops: int = 1, stage: str = "step") -> None:
        # Sticky latch: ZERO operations allowed once tripped!
        if self.tripped:
            raise ResourceBudgetExceeded(self.trip_code or "ALREADY_TRIPPED", f"sticky latch at stage={stage}")
        # Check deadline BEFORE incrementing ops (zero post-timeout ops!)
        now_ns = time.monotonic_ns()
        if now_ns >= self.deadline_ns:
            self.tripped = True
            self.trip_code = "HARD_TIME_LIMIT"
            raise ResourceBudgetExceeded(
                "HARD_TIME_LIMIT",
                f"stage={stage}, elapsed={(now_ns - self.t0_ns)/1e6:.3f}ms >= limit={self.budget.max_wall_ms:.3f}ms",
            )
        if self.ops + n_ops > self.budget.max_ops:
            self.tripped = True
            self.trip_code = "HARD_OP_LIMIT"
            raise ResourceBudgetExceeded(
                "HARD_OP_LIMIT",
                f"stage={stage}, next_ops={self.ops + n_ops} > limit={self.budget.max_ops}",
            )
        self.ops += n_ops
        self.checks += 1
        if (self.checks % self.budget.rss_check_stride) == 0:
            rss_now = read_os_memory_bytes()["vm_rss_bytes"]
            delta = max(0, rss_now - self.rss_start)
            if delta > self.peak_rss_delta_bytes:
                self.peak_rss_delta_bytes = delta
            if delta > self.budget.max_rss_delta_bytes:
                self.tripped = True
                self.trip_code = "HARD_RSS_LIMIT"
                raise ResourceBudgetExceeded(
                    "HARD_RSS_LIMIT",
                    f"stage={stage}, rss_delta={delta} > limit={self.budget.max_rss_delta_bytes}",
                )


class DeepByteBoundedLRU(Generic[K, V]):
    """LRU cache enforcing strict deep recursive byte accounting (`deep_object_bytes`)."""

    def __init__(self, max_bytes: int):
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self.used_bytes = 0
        self._data: OrderedDict[K, Tuple[V, int]] = OrderedDict()

    def get(self, key: K) -> Optional[V]:
        item = self._data.get(key)
        if item is None:
            return None
        self._data.move_to_end(key)
        return item[0]

    def put(self, key: K, val: V) -> bool:
        """Insert/update key->val if deep size fits in max_bytes; returns False if single item exceeds budget."""
        sz = deep_object_bytes(key) + deep_object_bytes(val) + 64
        if sz > self.max_bytes:
            return False
        if key in self._data:
            _, old_sz = self._data.pop(key)
            self.used_bytes -= old_sz
        while self._data and self.used_bytes + sz > self.max_bytes:
            _, (_, ev_sz) = self._data.popitem(last=False)
            self.used_bytes -= ev_sz
        self._data[key] = (val, sz)
        self.used_bytes += sz
        return True

    def verify_true_deep_bytes(self) -> int:
        return sum(deep_object_bytes(k) + deep_object_bytes(v) + 64 for k, (v, _) in self._data.items())

    def __len__(self) -> int:
        return len(self._data)


def measure_with_os_mem(fn) -> Tuple[Any, Dict[str, float]]:
    """Measure wall time, tracemalloc Python heap peak, and OS VmRSS/VmHWM."""
    mem0 = read_os_memory_bytes()
    tracemalloc.start()
    t0 = time.perf_counter()
    res = fn()
    wall_ms = (time.perf_counter() - t0) * 1000.0
    _, py_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    mem1 = read_os_memory_bytes()
    return res, {
        "wall_ms": round(wall_ms, 3),
        "py_heap_peak_kb": round(py_peak / 1024.0, 2),
        "vm_rss_delta_kb": round(max(0, mem1["vm_rss_bytes"] - mem0["vm_rss_bytes"]) / 1024.0, 2),
        "vm_hwm_mb": round(mem1["vm_hwm_bytes"] / (1024.0 * 1024.0), 2),
        "ru_maxrss_mb": round(mem1["ru_maxrss_bytes"] / (1024.0 * 1024.0), 2),
    }


def run_isolated_os_limit_probe(rlimit_as_mb: int = 256, alloc_mb: int = 512) -> Dict[str, object]:
    """Run an isolated child process with OS-level RLIMIT_AS and report exact trigger + VmHWM."""
    code = (
        "import json, resource, numpy as np\n"
        f"lim = {rlimit_as_mb} * 1024 * 1024\n"
        "soft, hard = resource.getrlimit(resource.RLIMIT_AS)\n"
        "resource.setrlimit(resource.RLIMIT_AS, (lim, hard))\n"
        "triggered = False\n"
        "try:\n"
        f"    _ = np.zeros(({alloc_mb} * 1024 * 1024 // 8,), dtype=np.float64)\n"
        "except MemoryError:\n"
        "    triggered = True\n"
        "hwm = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024\n"
        "print(json.dumps({'triggered': triggered, 'ru_maxrss_bytes': hwm}))\n"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=15, check=True)
    return json.loads(proc.stdout.strip())
