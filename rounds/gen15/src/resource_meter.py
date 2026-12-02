"""
PROJECT OMEGA / Gen-15: Full-System Resource Accounting & Hard Byte-Budget Enforcement.

Closes Gen-14 open defect: replaces entry-count-only caps with true byte-budget
tracking, OS RSS measurement, Python heap peak tracking (tracemalloc), operation
counts, and data-movement accounting. Energy is explicitly marked unmeasured
when no physical RAPL sensor is available.
"""

from __future__ import annotations

import os
import resource
import sys
import time
import tracemalloc
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple


ENERGY_STATUS = "能耗尚未实测 (No physical RAPL/power sensor in sandbox CPU environment)"


def get_rss_bytes() -> int:
    """Return current resident set size (VmRSS) in bytes on Linux, or ru_maxrss fallback."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return int(parts[1]) * 1024
    except OSError:
        pass
    # Fallback: ru_maxrss is in KiB on Linux
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def get_max_rss_bytes() -> int:
    """Return peak resident set size in bytes."""
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


def estimate_obj_bytes(obj: Any) -> int:
    """Conservative, fast byte-size estimate for keys/values stored in bounded caches."""
    if isinstance(obj, (bytes, bytearray)):
        return sys.getsizeof(obj)
    if isinstance(obj, str):
        return sys.getsizeof(obj)
    if isinstance(obj, int):
        return sys.getsizeof(obj)
    if isinstance(obj, float):
        return 24
    if isinstance(obj, tuple):
        return sys.getsizeof(obj) + sum(estimate_obj_bytes(x) for x in obj)
    if isinstance(obj, list):
        return sys.getsizeof(obj) + sum(estimate_obj_bytes(x) for x in obj)
    if isinstance(obj, dict):
        return sys.getsizeof(obj) + sum(
            estimate_obj_bytes(k) + estimate_obj_bytes(v) for k, v in obj.items()
        )
    return sys.getsizeof(obj)


@dataclass
class ResourceSnapshot:
    wall_ms: float = 0.0
    rss_start_bytes: int = 0
    rss_end_bytes: int = 0
    max_rss_bytes: int = 0
    heap_peak_bytes: int = 0
    ops: int = 0
    bytes_moved: int = 0
    cache_bytes_peak: int = 0
    evictions: int = 0
    energy_status: str = ENERGY_STATUS

    def to_dict(self) -> Dict[str, Any]:
        return {
            "wall_ms": round(self.wall_ms, 4),
            "rss_start_bytes": self.rss_start_bytes,
            "rss_end_bytes": self.rss_end_bytes,
            "max_rss_bytes": self.max_rss_bytes,
            "heap_peak_bytes": self.heap_peak_bytes,
            "ops": self.ops,
            "bytes_moved": self.bytes_moved,
            "cache_bytes_peak": self.cache_bytes_peak,
            "evictions": self.evictions,
            "energy_status": self.energy_status,
        }


class ResourceMeter:
    """Context manager measuring full-lifecycle wall time, RSS, heap peak, ops, and bytes moved."""

    def __init__(self, track_heap: bool = True):
        self.track_heap = track_heap
        self.snapshot = ResourceSnapshot()
        self._t0 = 0.0
        self._started_tm = False

    def __enter__(self) -> "ResourceMeter":
        self.snapshot.rss_start_bytes = get_rss_bytes()
        if self.track_heap:
            if not tracemalloc.is_tracing():
                tracemalloc.start()
                self._started_tm = True
            else:
                tracemalloc.reset_peak()
        self._t0 = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.snapshot.wall_ms = (time.perf_counter() - self._t0) * 1000.0
        self.snapshot.rss_end_bytes = get_rss_bytes()
        self.snapshot.max_rss_bytes = get_max_rss_bytes()
        if self.track_heap and tracemalloc.is_tracing():
            _, peak = tracemalloc.get_traced_memory()
            self.snapshot.heap_peak_bytes = peak
            if self._started_tm:
                tracemalloc.stop()


class ByteBoundedLRU:
    """
    Hard byte-budget LRU cache (closes Gen-14's entry-count-only cap defect).
    Tracks exact estimated bytes of every stored key + value + dict overhead,
    evicting least-recently-used entries whenever adding/updating would exceed
    `max_bytes`.
    """

    ENTRY_OVERHEAD = 112  # OrderedDict node + hash table slot overhead

    def __init__(self, max_bytes: int = 262144):
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = int(max_bytes)
        self._data: OrderedDict[Any, Tuple[Any, int]] = OrderedDict()
        self.current_bytes: int = 0
        self.peak_bytes: int = 0
        self.hits: int = 0
        self.misses: int = 0
        self.evictions: int = 0
        self.bytes_moved: int = 0

    def __len__(self) -> int:
        return len(self._data)

    def get(self, key: Any) -> Tuple[bool, Any]:
        entry = self._data.get(key)
        if entry is None:
            self.misses += 1
            return False, None
        val, sz = entry
        self._data.move_to_end(key)
        self.hits += 1
        self.bytes_moved += sz
        return True, val

    def put(self, key: Any, value: Any) -> bool:
        sz = estimate_obj_bytes(key) + estimate_obj_bytes(value) + self.ENTRY_OVERHEAD
        if sz > self.max_bytes:
            # Single item exceeds entire hard byte budget: reject insertion cleanly
            return False
        if key in self._data:
            _, old_sz = self._data.pop(key)
            self.current_bytes -= old_sz
        while self._data and (self.current_bytes + sz > self.max_bytes):
            _, (_, ev_sz) = self._data.popitem(last=False)
            self.current_bytes -= ev_sz
            self.evictions += 1
        self._data[key] = (value, sz)
        self.current_bytes += sz
        self.bytes_moved += sz
        if self.current_bytes > self.peak_bytes:
            self.peak_bytes = self.current_bytes
        return True


class OpBudgetExceeded(RuntimeError):
    """Raised when an algorithm exhausts its hard operation budget."""


class OpBudget:
    """Hard operation-count budget (closes Gen-14's recursion-node-only budget defect)."""

    def __init__(self, max_ops: int = 5_000_000):
        self.max_ops = int(max_ops)
        self.used: int = 0

    def charge(self, amount: int = 1) -> None:
        self.used += amount
        if self.used > self.max_ops:
            raise OpBudgetExceeded(f"Operation budget exceeded: {self.used} > {self.max_ops}")
