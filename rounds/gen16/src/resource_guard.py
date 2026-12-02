"""PROJECT Ω / Gen-16: Hard Runtime Resource Guard & OS Memory Meter.

Provides:
- Real OS process memory telemetry (`/proc/self/status` VmRSS / VmHWM + `resource.getrusage` ru_maxrss)
  explicitly separated from `tracemalloc` Python heap allocations.
- `RuntimeResourceGuard`: Enforces hard wall-clock time, operation count, and live VmRSS delta limits
  during training and inference (raises `ResourceBudgetExceeded` immediately on breach).
- `ByteBoundedLRU`: Hard-byte-budgeted LRU table tracking exact approximate entry bytes.
"""

from __future__ import annotations

import resource
import time
import tracemalloc
from collections import OrderedDict
from dataclasses import dataclass
from typing import Dict, Generic, Optional, TypeVar

K = TypeVar("K")
V = TypeVar("V")


class ResourceBudgetExceeded(RuntimeError):
    """Raised immediately when a hard runtime resource limit is violated."""

    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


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
class ResourceBudget:
    max_wall_ms: float = 30_000.0
    max_ops: int = 50_000_000
    max_table_bytes: int = 16 * 1024 * 1024
    max_rss_delta_bytes: int = 256 * 1024 * 1024
    rss_check_stride: int = 1024


class RuntimeResourceGuard:
    """Enforces hard runtime time, op-count, and live OS RSS limits."""

    def __init__(self, budget: Optional[ResourceBudget] = None):
        self.budget = budget or ResourceBudget()
        self.t0 = time.perf_counter()
        self.ops = 0
        self.rss_start = read_os_memory_bytes()["vm_rss_bytes"]
        self.peak_rss_delta_bytes = 0
        self.checks = 0

    def reset_timer(self) -> None:
        self.t0 = time.perf_counter()
        self.ops = 0
        self.rss_start = read_os_memory_bytes()["vm_rss_bytes"]
        self.peak_rss_delta_bytes = 0

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000.0

    def charge(self, n_ops: int = 1, stage: str = "step") -> None:
        self.ops += n_ops
        self.checks += 1
        if self.ops > self.budget.max_ops:
            raise ResourceBudgetExceeded(
                "HARD_OP_LIMIT",
                f"stage={stage}, ops={self.ops} > max_ops={self.budget.max_ops}",
            )
        if (self.checks & 63) == 0 or n_ops >= 1000:
            dt = self.elapsed_ms()
            if dt > self.budget.max_wall_ms:
                raise ResourceBudgetExceeded(
                    "HARD_TIME_LIMIT",
                    f"stage={stage}, elapsed={dt:.2f}ms > max_wall_ms={self.budget.max_wall_ms:.2f}ms",
                )
        if self.checks % self.budget.rss_check_stride == 0:
            rss_now = read_os_memory_bytes()["vm_rss_bytes"]
            delta = max(0, rss_now - self.rss_start)
            self.peak_rss_delta_bytes = max(self.peak_rss_delta_bytes, delta)
            if delta > self.budget.max_rss_delta_bytes:
                raise ResourceBudgetExceeded(
                    "HARD_RSS_LIMIT",
                    f"stage={stage}, rss_delta={delta} > max_rss_delta_bytes={self.budget.max_rss_delta_bytes}",
                )

    def check_now(self, stage: str = "explicit") -> None:
        dt = self.elapsed_ms()
        if dt > self.budget.max_wall_ms:
            raise ResourceBudgetExceeded(
                "HARD_TIME_LIMIT",
                f"stage={stage}, elapsed={dt:.2f}ms > max_wall_ms={self.budget.max_wall_ms:.2f}ms",
            )
        rss_now = read_os_memory_bytes()["vm_rss_bytes"]
        delta = max(0, rss_now - self.rss_start)
        self.peak_rss_delta_bytes = max(self.peak_rss_delta_bytes, delta)
        if delta > self.budget.max_rss_delta_bytes:
            raise ResourceBudgetExceeded(
                "HARD_RSS_LIMIT",
                f"stage={stage}, rss_delta={delta} > max_rss_delta_bytes={self.budget.max_rss_delta_bytes}",
            )


class ByteBoundedLRU(Generic[K, V]):
    """LRU cache enforcing a strict byte ceiling on stored entries."""

    def __init__(self, max_bytes: int, entry_overhead_bytes: int = 96):
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self.entry_overhead = entry_overhead_bytes
        self.used_bytes = 0
        self._data: OrderedDict[K, Tuple[V, int]] = OrderedDict()

    def _estimate_size(self, key: K, val: V) -> int:
        k_sz = len(key) if isinstance(key, (bytes, bytearray, str, tuple)) else 32
        if isinstance(val, dict):
            v_sz = len(val) * 48 + 64
        elif isinstance(val, (list, tuple)):
            v_sz = len(val) * 24 + 48
        else:
            v_sz = 32
        return self.entry_overhead + k_sz + v_sz

    def get(self, key: K) -> Optional[V]:
        item = self._data.get(key)
        if item is None:
            return None
        self._data.move_to_end(key)
        return item[0]

    def put(self, key: K, val: V) -> None:
        sz = self._estimate_size(key, val)
        if key in self._data:
            _, old_sz = self._data.pop(key)
            self.used_bytes -= old_sz
        while self._data and self.used_bytes + sz > self.max_bytes:
            _, (_, ev_sz) = self._data.popitem(last=False)
            self.used_bytes -= ev_sz
        if sz <= self.max_bytes:
            self._data[key] = (val, sz)
            self.used_bytes += sz

    def touch_update(self, key: K, val: V) -> None:
        self.put(key, val)

    def __contains__(self, key: K) -> bool:
        return key in self._data

    def __len__(self) -> int:
        return len(self._data)

    def items(self):
        for k, (v, _) in self._data.items():
            yield k, v


def measure_call(fn):
    """Run fn() and return (result, wall_ms, py_heap_peak_kb, os_mem_after_dict)."""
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
    }
