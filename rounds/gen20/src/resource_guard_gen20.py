"""PROJECT Ω / Gen-20: Airtight Hard Runtime Guard, Strict Immutable Cache & Unified Output Byte Budget.

Inherits Gen-19's NumPy/custom-object immutable cache & zero-gap deadline guard, and closes
Gen-19's independent audit output-budget vulnerability (`max_output=2` still outputting 6 bytes):
- `enforce_output_byte_budget()`: Mandatory single exit gate for ALL generation/program paths,
  enforcing `len(out_bytes) <= max_output_bytes` (including limits 0, 1, 2, empty output, and
  multi-byte UTF-8 boundary safety!).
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
_ARRAY_TAG = "__OMEGA_IMMUTABLE_NDARRAY_V1__"


class ResourceBudgetExceeded(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def enforce_output_byte_budget(
    raw_bytes: bytes,
    max_output_bytes: int,
    eos_byte: Optional[int] = 10,
    utf8_safe: bool = True,
) -> Tuple[bytes, bool, bool]:
    """Mandatory output byte-budget enforcer across ALL model exits.

    Returns `(bounded_bytes, eos_reached, was_truncated)` guaranteeing:
    `len(bounded_bytes) <= max_output_bytes` ALWAYS (including 0, 1, 2 and multi-byte UTF-8!).
    """
    if type(max_output_bytes) is not int or max_output_bytes < 0:
        raise ValueError(f"max_output_bytes must be non-negative int, got {max_output_bytes!r}")
    if max_output_bytes == 0 or not raw_bytes:
        return b"", False, (len(raw_bytes) > 0 and max_output_bytes == 0)

    # Stop at first EOS byte if present
    eos_reached = False
    data = raw_bytes
    if eos_byte is not None:
        idx = data.find(bytes([eos_byte]))
        if idx != -1:
            data = data[: idx + 1]
            eos_reached = True

    if len(data) <= max_output_bytes:
        return data, eos_reached, False

    # Hard byte truncation
    cut = data[:max_output_bytes]
    if utf8_safe:
        # Trim any incomplete trailing UTF-8 multibyte sequence so output stays valid UTF-8 & <= max_output_bytes
        while cut:
            try:
                cut.decode("utf-8")
                break
            except UnicodeDecodeError:
                cut = cut[:-1]
    eos_after = (eos_byte is not None and len(cut) > 0 and cut[-1] == eos_byte)
    return cut, eos_after, True


def deep_freeze_strict(obj: Any) -> Any:
    if obj is None or type(obj) in (int, float, str, bytes, bool):
        return obj
    if isinstance(obj, bytearray):
        return bytes(obj)
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, np.ndarray):
        if obj.dtype == object or obj.dtype.hasobject:
            raise TypeError("Object-dtype NumPy arrays are forbidden in StrictImmutableByteLRU")
        return (_ARRAY_TAG, obj.tobytes(), tuple(int(d) for d in obj.shape), str(obj.dtype))
    if type(obj) is dict:
        return tuple(sorted((deep_freeze_strict(k), deep_freeze_strict(v)) for k, v in obj.items()))
    if type(obj) in (list, tuple, deque):
        return tuple(deep_freeze_strict(x) for x in obj)
    if type(obj) in (set, frozenset):
        return frozenset(deep_freeze_strict(x) for x in obj)
    raise TypeError(f"Mutable or custom object type forbidden in immutable cache: {type(obj).__name__}")


def thaw_copy(frozen: Any) -> Any:
    if type(frozen) is tuple and len(frozen) == 4 and frozen[0] == _ARRAY_TAG:
        _, raw_bytes, shape, dt_str = frozen
        return np.frombuffer(raw_bytes, dtype=np.dtype(dt_str)).reshape(shape).copy()
    if type(frozen) is tuple:
        return tuple(thaw_copy(x) for x in frozen)
    return frozen


def deep_object_bytes(obj: Any, seen: Optional[Set[int]] = None) -> int:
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
    return {"vm_rss_bytes": vm_rss, "vm_hwm_bytes": vm_hwm, "ru_maxrss_bytes": ru_maxrss}


@dataclass
class HardBudget:
    max_wall_ms: float = 30_000.0
    max_ops: int = 50_000_000
    max_rss_delta_bytes: int = 256 * 1024 * 1024
    rss_check_stride: int = 512

    def __post_init__(self) -> None:
        if isinstance(self.max_wall_ms, bool) or self.max_wall_ms <= 0:
            raise ValueError(f"max_wall_ms must be > 0, got {self.max_wall_ms!r}")
        if type(self.max_ops) is not int or self.max_ops <= 0:
            raise ValueError(f"max_ops must be positive int, got {self.max_ops!r}")
        if type(self.max_rss_delta_bytes) is not int or self.max_rss_delta_bytes <= 0:
            raise ValueError(f"max_rss_delta_bytes must be positive int, got {self.max_rss_delta_bytes!r}")
        if type(self.rss_check_stride) is not int or self.rss_check_stride <= 0:
            raise ValueError(f"rss_check_stride must be positive int, got {self.rss_check_stride!r}")


class HardRuntimeGuard:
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
        if type(n_ops) is not int or n_ops <= 0:
            raise ValueError(f"n_ops must be positive int, got {n_ops!r} at stage={stage}")
        if self.tripped:
            raise ResourceBudgetExceeded(self.trip_code or "ALREADY_TRIPPED", f"sticky latch at stage={stage}")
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


class StrictImmutableByteLRU(Generic[K, V]):
    def __init__(self, max_bytes: int):
        if type(max_bytes) is not int or max_bytes <= 0:
            raise ValueError("max_bytes must be positive int")
        self.max_bytes = max_bytes
        self.used_bytes = 0
        self._data: OrderedDict[Any, Tuple[Any, int]] = OrderedDict()

    def get(self, key: K) -> Optional[Any]:
        fk = deep_freeze_strict(key)
        item = self._data.get(fk)
        if item is None:
            return None
        self._data.move_to_end(fk)
        return thaw_copy(item[0])

    def put(self, key: K, val: V) -> bool:
        fk = deep_freeze_strict(key)
        fv = deep_freeze_strict(val)
        sz = deep_object_bytes(fk) + deep_object_bytes(fv) + 64
        if sz > self.max_bytes:
            return False
        if fk in self._data:
            _, old_sz = self._data.pop(fk)
            self.used_bytes -= old_sz
        while self._data and self.used_bytes + sz > self.max_bytes:
            _, (_, ev_sz) = self._data.popitem(last=False)
            self.used_bytes -= ev_sz
        self._data[fk] = (fv, sz)
        self.used_bytes += sz
        return True

    def verify_true_deep_bytes(self) -> int:
        return sum(deep_object_bytes(k) + deep_object_bytes(v) + 64 for k, (v, _) in self._data.items())

    def __len__(self) -> int:
        return len(self._data)


def measure_with_os_mem(fn) -> Tuple[Any, Dict[str, float]]:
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


def run_isolated_os_limit_probe(rlimit_as_mb: int = 256, alloc_mb: int = 512) -> Dict[str, object]:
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
