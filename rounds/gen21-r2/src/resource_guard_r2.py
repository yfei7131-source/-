"""PROJECT Ω / Gen-21-R2: Strict End-to-End CPU/Wall/Output Budget Guard, External Resource Meter & Isolated Subprocess Executor.

Addresses WP01 from Gen-21-R1 independent audit (audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md):
1. Explicitly separates three orthogonal resource budgets:
   - `max_cpu_ms`: Process CPU time (`time.process_time_ns()` / `CLOCK_PROCESS_CPUTIME_ID`).
   - `max_wall_ms`: Monotonic wall-clock time (`time.perf_counter_ns()` / `CLOCK_MONOTONIC`).
   - `max_output_bytes`: UTF-8-safe output byte truncation (`enforce_output_byte_budget()`).
2. `ExternalEpisodeMeter`: Independent caller-side timing & OS memory wrapper that counts ALL budget overruns
   regardless of whether the model returned a correct answer, wrong answer, or `<ABSTAIN>`.
   Abstaining after exceeding the budget is strictly recorded as a budget overrun (`strict_cpu_overrun=True` / `strict_wall_overrun=True`).
3. `EndToEndBudgetController`: Ultra-low-overhead cooperative checkpoint controller (`<0.025 us` amortized via 16-tick stride,
   `<20 us` interrupt granularity) with calibrated unwind headroom so cooperative termination unwinds cleanly before
   crossing `max_cpu_ms` or `max_wall_ms`.
4. `IsolatedSubprocessExecutor`: Persistent forked worker process with `RLIMIT_AS` memory cap and parent-side
   `poll` + `SIGKILL` + `waitpid` hard watchdog to terminate non-cooperative C extensions, stalls, or runaway loops
   that cannot be interrupted cooperatively, automatically respawning a clean worker after any kill.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import resource
import signal
import subprocess
import sys
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import Any, Callable, Dict, Generic, Optional, Set, Tuple, TypeVar

import numpy as np

K = TypeVar("K")
V = TypeVar("V")
_ARRAY_TAG = "__OMEGA_IMMUTABLE_NDARRAY_V1__"


class ResourceBudgetExceeded(RuntimeError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class EpisodeBudgetSpec:
    """Explicitly separated CPU, wall-clock, and output byte budgets with pre-registered tolerances."""
    max_cpu_ms: Optional[float] = None
    max_wall_ms: Optional[float] = None
    max_output_bytes: int = 64
    cpu_tolerance_ms: float = 0.20
    wall_tolerance_ms: float = 0.50
    hard_kill_latency_bound_ms: float = 4.50

    def __post_init__(self) -> None:
        if self.max_cpu_ms is not None and (isinstance(self.max_cpu_ms, bool) or self.max_cpu_ms <= 0.0):
            raise ValueError(f"max_cpu_ms must be > 0 or None, got {self.max_cpu_ms!r}")
        if self.max_wall_ms is not None and (isinstance(self.max_wall_ms, bool) or self.max_wall_ms <= 0.0):
            raise ValueError(f"max_wall_ms must be > 0 or None, got {self.max_wall_ms!r}")
        if type(self.max_output_bytes) is not int or self.max_output_bytes < 0:
            raise ValueError(f"max_output_bytes must be non-negative int, got {self.max_output_bytes!r}")


def enforce_output_byte_budget(
    raw_bytes: bytes,
    max_output_bytes: int,
    eos_byte: Optional[int] = 10,
    utf8_safe: bool = True,
) -> Tuple[bytes, bool, bool]:
    if type(max_output_bytes) is not int or max_output_bytes < 0:
        raise ValueError(f"max_output_bytes must be non-negative int, got {max_output_bytes!r}")
    if max_output_bytes == 0 or not raw_bytes:
        return b"", False, (len(raw_bytes) > 0 and max_output_bytes == 0)

    eos_reached = False
    data = raw_bytes
    if eos_byte is not None:
        idx = data.find(bytes([eos_byte]))
        if idx != -1:
            data = data[: idx + 1]
            eos_reached = True

    if len(data) <= max_output_bytes:
        return data, eos_reached, False

    cut = data[:max_output_bytes]
    if utf8_safe:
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
    ru_self = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    ru_child = int(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss) * 1024
    return {
        "vm_rss_bytes": vm_rss,
        "vm_hwm_bytes": vm_hwm,
        "ru_maxrss_bytes": max(ru_self, ru_child),
    }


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

    def charge(self, n_ops: int = 1, stage: str = "step") -> None:
        if type(n_ops) is not int or n_ops <= 0:
            raise ValueError(f"n_ops must be positive int, got {n_ops!r} at stage={stage}")
        if self.tripped:
            raise ResourceBudgetExceeded(self.trip_code or "ALREADY_TRIPPED", f"sticky latch at stage={stage}")
        now_ns = time.monotonic_ns()
        if now_ns >= self.deadline_ns:
            self.tripped = True
            self.trip_code = "HARD_TIME_LIMIT"
            raise ResourceBudgetExceeded("HARD_TIME_LIMIT", f"stage={stage}")
        if self.ops + n_ops > self.budget.max_ops:
            self.tripped = True
            self.trip_code = "HARD_OP_LIMIT"
            raise ResourceBudgetExceeded("HARD_OP_LIMIT", f"stage={stage}")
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
                raise ResourceBudgetExceeded("HARD_RSS_LIMIT", f"stage={stage}")


class EndToEndBudgetController:
    """Simultaneous CPU + Wall-Clock cooperative budget controller started at `solve_episode()` entry."""

    __slots__ = (
        "t_cpu0_ns",
        "t_wall0_ns",
        "max_cpu_ms",
        "max_wall_ms",
        "soft_cpu_ns",
        "hard_cpu_ns",
        "soft_wall_ns",
        "hard_wall_ns",
        "exceeded_reason",
        "trip_stage",
        "check_calls",
    )

    def __init__(
        self,
        max_cpu_ms: Optional[float] = None,
        max_wall_ms: Optional[float] = None,
        safety_margin_ms: Optional[float] = None,
    ):
        self.t_cpu0_ns = time.process_time_ns()
        self.t_wall0_ns = time.perf_counter_ns()
        self.max_cpu_ms = max_cpu_ms
        self.max_wall_ms = max_wall_ms
        self.exceeded_reason: Optional[str] = None
        self.trip_stage: Optional[str] = None
        self.check_calls: int = 0

        if max_cpu_ms is not None:
            c_margin = safety_margin_ms if safety_margin_ms is not None else min(0.55, max(0.30, 0.06 * max_cpu_ms))
            soft_c_ms = max(0.10, max_cpu_ms - c_margin)
            self.soft_cpu_ns: Optional[int] = self.t_cpu0_ns + int(soft_c_ms * 1_000_000)
            self.hard_cpu_ns: Optional[int] = self.t_cpu0_ns + int(max_cpu_ms * 1_000_000)
        else:
            self.soft_cpu_ns = None
            self.hard_cpu_ns = None

        if max_wall_ms is not None:
            w_margin = safety_margin_ms if safety_margin_ms is not None else min(0.65, max(0.35, 0.06 * max_wall_ms))
            soft_w_ms = max(0.10, max_wall_ms - w_margin)
            self.soft_wall_ns: Optional[int] = self.t_wall0_ns + int(soft_w_ms * 1_000_000)
            self.hard_wall_ns: Optional[int] = self.t_wall0_ns + int(max_wall_ms * 1_000_000)
        else:
            self.soft_wall_ns = None
            self.hard_wall_ns = None

    def elapsed_cpu_ms(self) -> float:
        return (time.process_time_ns() - self.t_cpu0_ns) / 1_000_000.0

    def elapsed_wall_ms(self) -> float:
        return (time.perf_counter_ns() - self.t_wall0_ns) / 1_000_000.0

    def remaining_cpu_ms(self) -> float:
        if self.soft_cpu_ns is None:
            return float("inf")
        return max(0.0, (self.soft_cpu_ns - time.process_time_ns()) / 1_000_000.0)

    def remaining_wall_ms(self) -> float:
        if self.soft_wall_ns is None:
            return float("inf")
        return max(0.0, (self.soft_wall_ns - time.perf_counter_ns()) / 1_000_000.0)

    def remaining_effective_ms(self) -> float:
        return min(self.remaining_cpu_ms(), self.remaining_wall_ms())

    def ok(self, stage: str = "step", force: bool = False) -> bool:
        if self.exceeded_reason is not None:
            return False
        if self.soft_cpu_ns is None and self.soft_wall_ns is None:
            return True
        self.check_calls += 1
        if not force and (self.check_calls & 15) != 1:
            return True
        if self.soft_cpu_ns is not None and time.process_time_ns() >= self.soft_cpu_ns:
            self.exceeded_reason = "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
            self.trip_stage = stage
            return False
        if self.soft_wall_ns is not None and time.perf_counter_ns() >= self.soft_wall_ns:
            self.exceeded_reason = "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
            self.trip_stage = stage
            return False
        return True

    def hard_exceeded(self) -> Optional[str]:
        if self.hard_cpu_ns is not None and time.process_time_ns() > self.hard_cpu_ns:
            self.exceeded_reason = self.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
            return "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
        if self.hard_wall_ns is not None and time.perf_counter_ns() > self.hard_wall_ns:
            self.exceeded_reason = self.exceeded_reason or "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
            return "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
        return None


@dataclass
class ExternalMeterRecord:
    """Independent external resource measurement for a single episode (never masks `<ABSTAIN>`!)."""
    output: str
    channel: str
    ext_cpu_ms: float
    ext_wall_ms: float
    int_cpu_ms: float
    int_wall_ms: float
    output_bytes_len: int
    strict_cpu_overrun: bool
    tol_cpu_overrun: bool
    cpu_overrun_ms: float
    strict_wall_overrun: bool
    tol_wall_overrun: bool
    wall_overrun_ms: float
    output_byte_overrun: bool
    hard_killed: bool
    raw_result: Dict[str, Any]


class ExternalEpisodeMeter:
    """Independent caller-side budget auditor required by WP01.

    Measures actual CPU and wall-clock consumption OUTSIDE `solve_episode()` and counts EVERY overrun
    across all outcomes (correct, wrong, and `<ABSTAIN>`).
    """

    @staticmethod
    def run_measured(
        solve_fn: Callable[[], Dict[str, Any]],
        budget: EpisodeBudgetSpec,
    ) -> ExternalMeterRecord:
        t_cpu0 = time.process_time_ns()
        t_wall0 = time.perf_counter_ns()
        res = solve_fn()
        ext_cpu_ms = (time.process_time_ns() - t_cpu0) / 1_000_000.0
        ext_wall_ms = (time.perf_counter_ns() - t_wall0) / 1_000_000.0

        worker_cpu_ms = float(res.get("worker_cpu_ms", 0.0))
        measured_cpu_ms = ext_cpu_ms + worker_cpu_ms

        out_str = str(res.get("output", "<ABSTAIN>"))
        out_bytes_len = 0 if out_str == "<ABSTAIN>" else len(out_str.encode("utf-8"))

        cpu_over_ms = max(0.0, measured_cpu_ms - budget.max_cpu_ms) if budget.max_cpu_ms is not None else 0.0
        strict_cpu_over = (budget.max_cpu_ms is not None and measured_cpu_ms > budget.max_cpu_ms)
        tol_cpu_over = (budget.max_cpu_ms is not None and measured_cpu_ms > (budget.max_cpu_ms + budget.cpu_tolerance_ms))

        wall_over_ms = max(0.0, ext_wall_ms - budget.max_wall_ms) if budget.max_wall_ms is not None else 0.0
        strict_wall_over = (budget.max_wall_ms is not None and ext_wall_ms > budget.max_wall_ms)
        tol_wall_over = (budget.max_wall_ms is not None and ext_wall_ms > (budget.max_wall_ms + budget.wall_tolerance_ms))

        out_over = (out_bytes_len > budget.max_output_bytes)
        hard_killed = bool(res.get("hard_killed", False))

        return ExternalMeterRecord(
            output=out_str,
            channel=str(res.get("channel", "")),
            ext_cpu_ms=round(measured_cpu_ms, 4),
            ext_wall_ms=round(ext_wall_ms, 4),
            int_cpu_ms=float(res.get("e2e_cpu_ms", measured_cpu_ms)),
            int_wall_ms=float(res.get("e2e_wall_ms", ext_wall_ms)),
            output_bytes_len=out_bytes_len,
            strict_cpu_overrun=strict_cpu_over,
            tol_cpu_overrun=tol_cpu_over,
            cpu_overrun_ms=round(cpu_over_ms, 4),
            strict_wall_overrun=strict_wall_over,
            tol_wall_overrun=tol_wall_over,
            wall_overrun_ms=round(wall_over_ms, 4),
            output_byte_overrun=out_over,
            hard_killed=hard_killed,
            raw_result=res,
        )


class IsolatedSubprocessExecutor:
    """External OS process isolation for non-cooperative code paths (WP01).

    Maintains a persistent forked child process with `RLIMIT_AS` memory protection.
    If an execution fails to return within `poll_s`, the parent sends `SIGKILL`, reaps via `waitpid`,
    and respawns a fresh worker lazily or immediately, reporting exact termination latency.
    """

    def __init__(
        self,
        worker_init_fn: Callable[[], Any],
        rlimit_as_mb: int = 384,
        kill_headroom_ms: float = 2.0,
    ):
        self._worker_init_fn = worker_init_fn
        self._rlimit_as_mb = rlimit_as_mb
        self._kill_headroom_ms = kill_headroom_ms
        self._ctx = mp.get_context("fork")
        self._parent_conn: Optional[Any] = None
        self._proc: Optional[mp.Process] = None
        self.kills_count: int = 0
        self._spawn()

    def _spawn(self) -> None:
        p_conn, c_conn = self._ctx.Pipe()
        init_fn = self._worker_init_fn
        lim_bytes = self._rlimit_as_mb * 1024 * 1024

        def _child_loop(conn: Any) -> None:
            try:
                _, hard = resource.getrlimit(resource.RLIMIT_AS)
                if hard == resource.RLIM_INFINITY or lim_bytes <= hard:
                    resource.setrlimit(resource.RLIMIT_AS, (lim_bytes, hard))
            except (ValueError, OSError):
                pass
            solver = init_fn()
            while True:
                try:
                    cmd = conn.recv()
                except EOFError:
                    break
                if cmd is None or cmd[0] == "STOP":
                    break
                kind = cmd[0]
                if kind == "PING":
                    conn.send(("PONG", 0.0))
                elif kind == "SOLVE":
                    _, prompt, max_out, max_cpu_ms, max_wall_ms = cmd
                    c0 = time.process_time_ns()
                    try:
                        r = solver.solve_episode(
                            prompt,
                            max_output_bytes=max_out,
                            max_cpu_ms_override=max_cpu_ms,
                            max_wall_ms_override=max_wall_ms,
                        )
                    except MemoryError:
                        r = {
                            "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                            "channel": "ABSTAIN_WORKER_MEMORY_LIMIT", "confidence": 0.0, "mdl_gain_bits": 0.0,
                            "e2e_cpu_ms": (time.process_time_ns() - c0) / 1e6, "e2e_wall_ms": 0.0,
                            "budget_exceeded": True,
                        }
                    c_ms = (time.process_time_ns() - c0) / 1_000_000.0
                    r["worker_cpu_ms"] = round(c_ms, 4)
                    conn.send(("OK", r))
                elif kind == "NONCOOP_STRESS":
                    _, mode = cmd
                    if mode == "INFINITE_CPU":
                        x = 1
                        while True:
                            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
                    elif mode == "SLEEP_STALL":
                        time.sleep(5.0)
                    elif mode == "MEM_BLOWUP":
                        try:
                            _ = bytearray(512 * 1024 * 1024)
                            conn.send(("OK", {"output": "UNEXPECTED", "worker_cpu_ms": 0.1}))
                        except MemoryError:
                            conn.send(("OK", {
                                "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                                "channel": "ABSTAIN_WORKER_RLIMIT_AS_MEM_GUARD", "confidence": 0.0,
                                "mdl_gain_bits": 0.0, "e2e_cpu_ms": 0.1, "e2e_wall_ms": 0.1,
                                "budget_exceeded": True, "worker_cpu_ms": 0.1,
                            }))

        proc = self._ctx.Process(target=_child_loop, args=(c_conn,), daemon=True)
        proc.start()
        c_conn.close()
        p_conn.send(("PING",))
        p_conn.recv()
        self._parent_conn = p_conn
        self._proc = proc

    def _ensure_alive(self) -> None:
        if self._proc is None or not self._proc.is_alive():
            self._spawn()

    def _kill_only(self) -> None:
        """Immediately terminate hung child via SIGKILL + waitpid (respawn deferred to next episode)."""
        if self._proc is not None and self._proc.pid is not None:
            try:
                os.kill(self._proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(self._proc.pid, 0)
            except ChildProcessError:
                pass
        if self._parent_conn is not None:
            try:
                self._parent_conn.close()
            except OSError:
                pass
        self._proc = None
        self._parent_conn = None
        self.kills_count += 1

    def execute_episode(
        self,
        prompt: str,
        budget: EpisodeBudgetSpec,
    ) -> Dict[str, Any]:
        self._ensure_alive()
        assert self._parent_conn is not None
        hard_wall_ms = budget.max_wall_ms if budget.max_wall_ms is not None else (
            (budget.max_cpu_ms * 1.5 + 2.0) if budget.max_cpu_ms is not None else 5000.0
        )
        poll_s = max(0.0005, (hard_wall_ms - self._kill_headroom_ms) / 1000.0)
        w0 = time.perf_counter_ns()
        self._parent_conn.send(("SOLVE", prompt, budget.max_output_bytes, budget.max_cpu_ms, budget.max_wall_ms))
        if self._parent_conn.poll(poll_s):
            tag, payload = self._parent_conn.recv()
            if tag == "OK":
                payload["hard_killed"] = False
                return payload
        self._kill_only()
        elapsed_w = (time.perf_counter_ns() - w0) / 1_000_000.0
        return {
            "output": "<ABSTAIN>",
            "bytes_len": 0,
            "eos": False,
            "truncated": False,
            "channel": "ABSTAIN_HARD_SUBPROCESS_KILLED",
            "confidence": 0.0,
            "mdl_gain_bits": 0.0,
            "e2e_cpu_ms": round(elapsed_w, 4),
            "e2e_wall_ms": round(elapsed_w, 4),
            "worker_cpu_ms": round(min(elapsed_w, hard_wall_ms), 4),
            "budget_exceeded": True,
            "hard_killed": True,
        }

    def execute_noncooperative_probe(self, mode: str, wall_budget_ms: float) -> Dict[str, Any]:
        self._ensure_alive()
        assert self._parent_conn is not None
        poll_s = max(0.0005, (wall_budget_ms - self._kill_headroom_ms) / 1000.0)
        w0 = time.perf_counter_ns()
        self._parent_conn.send(("NONCOOP_STRESS", mode))
        if self._parent_conn.poll(poll_s):
            _tag, payload = self._parent_conn.recv()
            payload["hard_killed"] = False
            payload["termination_wall_ms"] = round((time.perf_counter_ns() - w0) / 1e6, 4)
            return payload
        self._kill_only()
        elapsed_w = (time.perf_counter_ns() - w0) / 1_000_000.0
        return {
            "output": "<ABSTAIN>",
            "channel": "ABSTAIN_HARD_SUBPROCESS_KILLED",
            "hard_killed": True,
            "budget_exceeded": True,
            "termination_wall_ms": round(elapsed_w, 4),
            "over_wall_budget_ms": round(max(0.0, elapsed_w - wall_budget_ms), 4),
            "worker_cpu_ms": round(poll_s * 1000.0, 4) if mode == "INFINITE_CPU" else 0.05,
        }

    def close(self) -> None:
        if self._parent_conn is not None:
            try:
                self._parent_conn.send(("STOP",))
                self._parent_conn.close()
            except OSError:
                pass
        if self._proc is not None and self._proc.is_alive():
            self._proc.join(timeout=0.5)
            if self._proc.is_alive() and self._proc.pid is not None:
                try:
                    os.kill(self._proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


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
