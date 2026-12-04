"""PROJECT Ω / Gen-21-R3: Full-Population Resource Metering & OS-Isolated Budget Control.

Closes the three G4 FAIL metering defects identified in
`audits/2026-12-04-gen21-r2-h00-03-r3-v1/REVIEW.md`:
1. Full-population zero-omission ledger (`FullPopulationLedger`): every episode
   (correct, wrong, abstained, unidentifiable B7/H6, runtime exception, timeout,
   and signal-killed) is accounted into global resource/overrun totals with exact
   integer nanosecond/byte conservation across disjoint category, outcome-class,
   and task-domain partitions.
2. Authentic per-episode OS subprocess accounting (`SubprocessIsolatedRunner`):
   launches each guarded task in an isolated session/process group (`os.setsid()`),
   captures all descendants via `PR_SET_CHILD_SUBREAPER` + `/proc/<pid>/task/*/children`,
   monitors live process-tree CPU via `clock_getcpuclockid(pid)`, kills the entire
   process group + any `setsid()`-escaped descendants with `SIGKILL` on limit breach,
   reaps every episode PID individually via `os.wait4(pid, 0)`, and sums exact
   per-PID `ru_utime + ru_stime` without ever touching parent cumulative
   `resource.getrusage(resource.RUSAGE_CHILDREN)` or fabricated constants.
3. Orthogonal multi-dimensional separation & honest two-tier overrun reporting:
   strictly separates CPU time, wall-clock time, peak RSS, output bytes, exit
   code/signal, trigger threshold, termination latency, and parent monitor overhead,
   and reports `strict_overrun` (`> budget_ms`), `tolerance_overrun`
   (`> budget_ms + 0.20 ms` CPU / `+ 0.50 ms` wall), and `max_overrun_ms` without
   relaxing original `2 / 4 / 8 / 12 / 20 ms` thresholds or masking non-cooperative
   overruns.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import errno
import json
import math
import os
import platform
import resource
import select
import signal
import struct
import sys
import time
from dataclasses import asdict, dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np

# ============================================================================
# 1. Frozen Protocol Constants
# ============================================================================

INTERFACE_VERSION = "omega_metering_r3_v1.0"
PARETO_CPU_BUDGETS_MS: Tuple[float, ...] = (2.0, 4.0, 8.0, 12.0, 20.0)
DEFAULT_CPU_TOLERANCE_MS: float = 0.20
DEFAULT_WALL_TOLERANCE_MS: float = 0.50
DEFAULT_MAX_OUTPUT_BYTES: int = 64
DEFAULT_RLIMIT_AS_MB: int = 384

OUTCOME_CLASSES: Tuple[str, ...] = (
    "CORRECT",
    "WRONG",
    "ABSTAIN_SOLVABLE",
    "UNIDENTIFIABLE_ABSTAIN",
    "UNIDENTIFIABLE_WRONG",
    "RUNTIME_EXCEPTION",
    "TIMEOUT_KILLED",
    "SIGNAL_KILLED",
    "PROBE_COMPLETED",
)

TASK_DOMAINS: Tuple[str, ...] = (
    "SOLVABLE",
    "UNIDENTIFIABLE",
    "SYNTHETIC_PROBE",
)

_PR_SET_CHILD_SUBREAPER = 36
_PR_GET_CHILD_SUBREAPER = 37


class PlatformMeteringBlockedError(RuntimeError):
    """Raised when required POSIX/Linux kernel metering primitives are unavailable."""


# ============================================================================
# 2. Linux Kernel Primitives (`clock_getcpuclockid`, `prctl`, `/proc`)
# ============================================================================

def _load_libc() -> Optional[ctypes.CDLL]:
    if not sys.platform.startswith("linux"):
        return None
    lib_name = ctypes.util.find_library("c") or "libc.so.6"
    try:
        libc = ctypes.CDLL(lib_name, use_errno=True)
        libc.clock_getcpuclockid.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        libc.clock_getcpuclockid.restype = ctypes.c_int
        libc.prctl.argtypes = [
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        libc.prctl.restype = ctypes.c_int
        return libc
    except (OSError, AttributeError):
        return None


_LIBC = _load_libc()


def _timeval_sec_to_ns(sec: float) -> int:
    """Convert POSIX struct timeval float seconds to exact integer nanoseconds (1 us step)."""
    return int(round(sec * 1_000_000)) * 1_000


def _ms_to_ns(ms: float) -> int:
    return int(round(ms * 1_000_000))


def _ns_to_ms(ns: int, ndigits: int = 4) -> float:
    return round(ns / 1_000_000.0, ndigits)


def get_pid_cpu_time_ns(pid: int) -> Optional[int]:
    """Read kernel CLOCK_PROCESS_CPUTIME_ID for target `pid` via `clock_getcpuclockid`."""
    if _LIBC is None:
        return None
    cid = ctypes.c_int(0)
    rc = _LIBC.clock_getcpuclockid(int(pid), ctypes.byref(cid))
    if rc != 0:
        return None
    try:
        return time.clock_gettime_ns(cid.value)
    except OSError:
        return None


def _get_child_subreaper_state() -> Optional[int]:
    if _LIBC is None:
        return None
    val = ctypes.c_int(0)
    rc = _LIBC.prctl(_PR_GET_CHILD_SUBREAPER, ctypes.addressof(val), 0, 0, 0)
    if rc != 0:
        return None
    return int(val.value)


def _set_child_subreaper_state(enabled: int) -> bool:
    if _LIBC is None:
        return False
    rc = _LIBC.prctl(_PR_SET_CHILD_SUBREAPER, int(enabled), 0, 0, 0)
    return rc == 0


def _read_direct_children(pid: int) -> Set[int]:
    """Return direct child PIDs of `pid` across all its threads from `/proc/<pid>/task/*/children`."""
    children: Set[int] = set()
    task_dir = f"/proc/{pid}/task"
    try:
        tids = os.listdir(task_dir)
    except OSError:
        return children
    for tid in tids:
        cpath = f"{task_dir}/{tid}/children"
        try:
            with open(cpath, "r", encoding="ascii") as f:
                raw = f.read().strip()
        except OSError:
            continue
        if raw:
            for tok in raw.split():
                try:
                    children.add(int(tok))
                except ValueError:
                    pass
    return children


def _collect_descendant_pids(root_pid: int) -> List[int]:
    """BFS all live descendants of `root_pid` (excluding `root_pid` itself)."""
    seen: Set[int] = {root_pid}
    order: List[int] = []
    queue: List[int] = [root_pid]
    while queue:
        cur = queue.pop(0)
        for ch in _read_direct_children(cur):
            if ch not in seen:
                seen.add(ch)
                order.append(ch)
                queue.append(ch)
    return order


def read_proc_self_memory_bytes() -> Dict[str, int]:
    """Read current process VmRSS, VmHWM, and VmSize from `/proc/self/status` (no cumulative RUSAGE_CHILDREN)."""
    vm_rss = 0
    vm_hwm = 0
    vm_size = 0
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    vm_rss = int(line.split()[1]) * 1024
                elif line.startswith("VmHWM:"):
                    vm_hwm = int(line.split()[1]) * 1024
                elif line.startswith("VmSize:"):
                    vm_size = int(line.split()[1]) * 1024
    except OSError:
        pass
    ru_self_maxrss = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    return {
        "vm_rss_bytes": vm_rss,
        "vm_hwm_bytes": vm_hwm,
        "vm_size_bytes": vm_size,
        "ru_self_maxrss_bytes": ru_self_maxrss,
    }


@dataclass(frozen=True)
class PlatformTimingCapabilities:
    """Explicit platform timing resolution and physical boundary metadata."""
    interface_version: str
    platform_system: str
    kernel_release: str
    python_version: str
    numpy_version: str
    sc_clk_tck: int
    clock_process_cputime_res_ns: Optional[float]
    clock_monotonic_res_ns: Optional[float]
    rusage_timeval_step_us: int
    rlimit_cpu_granularity_s: int
    clock_getcpuclockid_supported: bool
    pr_set_child_subreaper_supported: bool
    proc_task_children_supported: bool
    sched_setaffinity_supported: bool
    no_interpolation_or_estimation: bool
    physical_boundary_disclosure: str


def probe_platform_timing_capabilities() -> PlatformTimingCapabilities:
    """Inspect real OS clock resolutions and Linux process-group/subreaper capabilities."""
    is_linux = sys.platform.startswith("linux")
    clk_tck = int(os.sysconf("SC_CLK_TCK")) if hasattr(os, "sysconf") else -1
    proc_res_ns: Optional[float] = None
    mono_res_ns: Optional[float] = None
    if hasattr(time, "CLOCK_PROCESS_CPUTIME_ID"):
        proc_res_ns = round(time.clock_getres(time.CLOCK_PROCESS_CPUTIME_ID) * 1e9, 3)
    if hasattr(time, "CLOCK_MONOTONIC"):
        mono_res_ns = round(time.clock_getres(time.CLOCK_MONOTONIC) * 1e9, 3)

    cid_ok = (get_pid_cpu_time_ns(os.getpid()) is not None) if is_linux else False
    sr_ok = (_get_child_subreaper_state() is not None) if is_linux else False
    proc_ch_ok = os.path.isfile(f"/proc/self/task/{os.getpid()}/children") if is_linux else False
    aff_ok = hasattr(os, "sched_getaffinity") and hasattr(os, "sched_setaffinity")

    disclosure = (
        "Linux CLOCK_PROCESS_CPUTIME_ID and CLOCK_MONOTONIC report 1 ns resolution; "
        "os.wait4 rusage reports struct timeval 1 us step (empirical 1 us min step on WSL2 6.18). "
        "RLIMIT_CPU has 1 s POSIX granularity and, on Linux 6.18, setting any finite RLIMIT_CPU activates "
        "signal->cputimer.running=1 which degrades child CLOCK_PROCESS_CPUTIME_ID from live 1 ns accounting "
        "to ~4 ms tick-cached updates; therefore SubprocessIsolatedRunner disables RLIMIT_CPU by default and "
        "enforces hard CPU termination via parent clock_getcpuclockid + killpg(SIGKILL). "
        "Cross-CPU clock_getcpuclockid(child) updates on scheduler ticks (~4.0 ms at CONFIG_HZ=250); "
        "same-CPU affinity (pin_same_cpu=True) triggers kernel update_curr() on watchdog wakeups (~0.15-0.20 ms). "
        "Forked subprocess wait4 CPU includes real OS post-fork setup + do_exit() page-table teardown (~0.6-1.7 ms); "
        "user-space SIGKILL delivery + reap adds ~0.35-0.90 ms physical latency. "
        "All real measurements and overruns are reported verbatim with zero interpolation or truncation."
    )
    return PlatformTimingCapabilities(
        interface_version=INTERFACE_VERSION,
        platform_system=platform.system(),
        kernel_release=platform.release(),
        python_version=platform.python_version(),
        numpy_version=str(np.__version__),
        sc_clk_tck=clk_tck,
        clock_process_cputime_res_ns=proc_res_ns,
        clock_monotonic_res_ns=mono_res_ns,
        rusage_timeval_step_us=1,
        rlimit_cpu_granularity_s=1,
        clock_getcpuclockid_supported=cid_ok,
        pr_set_child_subreaper_supported=sr_ok,
        proc_task_children_supported=proc_ch_ok,
        sched_setaffinity_supported=aff_ok,
        no_interpolation_or_estimation=True,
        physical_boundary_disclosure=disclosure,
    )


# ============================================================================
# 3. Orthogonal Budget Spec, Output Cap & Cooperative Controller
# ============================================================================

@dataclass(frozen=True)
class EpisodeBudgetSpec:
    """Explicitly separated CPU, wall-clock, memory, and output-byte budgets."""
    max_cpu_ms: Optional[float] = None
    max_wall_ms: Optional[float] = None
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES
    cpu_tolerance_ms: float = DEFAULT_CPU_TOLERANCE_MS
    wall_tolerance_ms: float = DEFAULT_WALL_TOLERANCE_MS
    rlimit_as_mb: Optional[int] = DEFAULT_RLIMIT_AS_MB
    watchdog_headroom_ms: float = 0.0

    def __post_init__(self) -> None:
        if self.max_cpu_ms is not None:
            if isinstance(self.max_cpu_ms, bool) or not math.isfinite(self.max_cpu_ms) or self.max_cpu_ms <= 0.0:
                raise ValueError(f"max_cpu_ms must be finite > 0 or None, got {self.max_cpu_ms!r}")
        if self.max_wall_ms is not None:
            if isinstance(self.max_wall_ms, bool) or not math.isfinite(self.max_wall_ms) or self.max_wall_ms <= 0.0:
                raise ValueError(f"max_wall_ms must be finite > 0 or None, got {self.max_wall_ms!r}")
        if type(self.max_output_bytes) is not int or self.max_output_bytes < 0:
            raise ValueError(f"max_output_bytes must be non-negative int, got {self.max_output_bytes!r}")
        if isinstance(self.cpu_tolerance_ms, bool) or self.cpu_tolerance_ms < 0.0:
            raise ValueError(f"cpu_tolerance_ms must be >= 0, got {self.cpu_tolerance_ms!r}")
        if isinstance(self.wall_tolerance_ms, bool) or self.wall_tolerance_ms < 0.0:
            raise ValueError(f"wall_tolerance_ms must be >= 0, got {self.wall_tolerance_ms!r}")
        if self.rlimit_as_mb is not None and (type(self.rlimit_as_mb) is not int or self.rlimit_as_mb <= 0):
            raise ValueError(f"rlimit_as_mb must be positive int or None, got {self.rlimit_as_mb!r}")
        if isinstance(self.watchdog_headroom_ms, bool) or self.watchdog_headroom_ms < 0.0:
            raise ValueError(f"watchdog_headroom_ms must be >= 0, got {self.watchdog_headroom_ms!r}")
        if self.max_cpu_ms is not None and self.watchdog_headroom_ms >= self.max_cpu_ms:
            raise ValueError("watchdog_headroom_ms must be strictly less than max_cpu_ms")
        if self.max_wall_ms is not None and self.watchdog_headroom_ms >= self.max_wall_ms:
            raise ValueError("watchdog_headroom_ms must be strictly less than max_wall_ms")

    @property
    def trigger_threshold_cpu_ms(self) -> Optional[float]:
        if self.max_cpu_ms is None:
            return None
        return round(self.max_cpu_ms - self.watchdog_headroom_ms, 6)

    @property
    def trigger_threshold_wall_ms(self) -> Optional[float]:
        if self.max_wall_ms is None:
            return None
        return round(self.max_wall_ms - self.watchdog_headroom_ms, 6)


def enforce_output_byte_budget(
    raw_bytes: bytes,
    max_output_bytes: int,
    eos_byte: Optional[int] = 10,
    utf8_safe: bool = True,
) -> Tuple[bytes, bool, bool]:
    """UTF-8-safe output byte truncation with optional EOS stop byte."""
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


class EndToEndBudgetController:
    """R2-compatible cooperative CPU + wall-clock budget controller (standalone re-export for A01/A03)."""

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
        self.t_cpu0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        self.t_wall0_ns = time.perf_counter_ns()
        self.max_cpu_ms = max_cpu_ms
        self.max_wall_ms = max_wall_ms
        self.exceeded_reason: Optional[str] = None
        self.trip_stage: Optional[str] = None
        self.check_calls: int = 0

        if max_cpu_ms is not None:
            c_margin = safety_margin_ms if safety_margin_ms is not None else min(0.55, max(0.30, 0.06 * max_cpu_ms))
            soft_c_ms = max(0.10, max_cpu_ms - c_margin)
            self.soft_cpu_ns: Optional[int] = self.t_cpu0_ns + _ms_to_ns(soft_c_ms)
            self.hard_cpu_ns: Optional[int] = self.t_cpu0_ns + _ms_to_ns(max_cpu_ms)
        else:
            self.soft_cpu_ns = None
            self.hard_cpu_ns = None

        if max_wall_ms is not None:
            w_margin = safety_margin_ms if safety_margin_ms is not None else min(0.65, max(0.35, 0.06 * max_wall_ms))
            soft_w_ms = max(0.10, max_wall_ms - w_margin)
            self.soft_wall_ns: Optional[int] = self.t_wall0_ns + _ms_to_ns(soft_w_ms)
            self.hard_wall_ns: Optional[int] = self.t_wall0_ns + _ms_to_ns(max_wall_ms)
        else:
            self.soft_wall_ns = None
            self.hard_wall_ns = None

    def elapsed_cpu_ms(self) -> float:
        return (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - self.t_cpu0_ns) / 1_000_000.0

    def elapsed_wall_ms(self) -> float:
        return (time.perf_counter_ns() - self.t_wall0_ns) / 1_000_000.0

    def remaining_cpu_ms(self) -> float:
        if self.soft_cpu_ns is None:
            return float("inf")
        return max(0.0, (self.soft_cpu_ns - time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)) / 1_000_000.0)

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
        if self.soft_cpu_ns is not None and time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) >= self.soft_cpu_ns:
            self.exceeded_reason = "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
            self.trip_stage = stage
            return False
        if self.soft_wall_ns is not None and time.perf_counter_ns() >= self.soft_wall_ns:
            self.exceeded_reason = "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
            self.trip_stage = stage
            return False
        return True

    def hard_exceeded(self) -> Optional[str]:
        if self.hard_cpu_ns is not None and time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) > self.hard_cpu_ns:
            self.exceeded_reason = self.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
            return "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
        if self.hard_wall_ns is not None and time.perf_counter_ns() > self.hard_wall_ns:
            self.exceeded_reason = self.exceeded_reason or "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
            return "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
        return None


# ============================================================================
# 4. Authoritative Episode Record & Outcome Classification
# ============================================================================

@dataclass(frozen=True)
class MeteredEpisodeRecord:
    """Flat, JSON/CSV-serializable single-episode resource & outcome record."""
    # Identity
    episode_id: str
    category: str
    seed: Optional[int]
    execution_mode: str
    task_domain: str
    is_unidentifiable: bool
    outcome_class: str
    output: str
    channel: str

    # Budgets & explicit trigger thresholds
    budget_cpu_ms: Optional[float]
    budget_wall_ms: Optional[float]
    budget_output_bytes: int
    cpu_tolerance_ms: float
    wall_tolerance_ms: float
    trigger_threshold_cpu_ms: Optional[float]
    trigger_threshold_wall_ms: Optional[float]

    # Orthogonal CPU accounting (exact integer ns + rounded ms)
    measured_cpu_ns: int
    measured_cpu_ms: float
    child_utime_ns: int
    child_stime_ns: int
    direct_child_cpu_ns: int
    descendants_cpu_ns: int
    reaped_process_count: int
    child_pre_task_cpu_ns: Optional[int]
    child_self_clock_cpu_ns: Optional[int]
    parent_monitor_cpu_ns: int
    parent_monitor_cpu_ms: float
    combined_cpu_ns: int
    combined_cpu_ms: float
    cpu_measurement_source: str
    cpu_is_estimated: bool

    # Orthogonal wall-clock & termination latency
    measured_wall_ns: int
    measured_wall_ms: float
    signal_sent: bool
    signal_sent_num: Optional[int]
    termination_latency_ns: int
    termination_latency_ms: float
    last_observed_watchdog_cpu_ns: Optional[int]

    # Orthogonal memory (peak RSS)
    peak_rss_bytes: int
    vm_rss_before_bytes: int
    vm_rss_after_bytes: int
    vm_hwm_after_bytes: int
    rlimit_as_bytes: Optional[int]
    rlimit_as_applied: bool

    # Orthogonal output byte accounting
    output_bytes_len: int
    raw_output_bytes_len: int
    output_truncated: bool
    output_byte_overrun: bool

    # Orthogonal exit status / signal / exception
    exit_code: Optional[int]
    termination_signal: Optional[int]
    termination_reason: str
    exception_type: Optional[str]
    exception_message: Optional[str]
    hard_killed: bool

    # Two-tier overrun metrics (never masked)
    strict_cpu_overrun: bool
    tolerance_cpu_overrun: bool
    cpu_overrun_ns: int
    cpu_overrun_ms: float
    combined_strict_cpu_overrun: bool
    combined_tolerance_cpu_overrun: bool
    strict_wall_overrun: bool
    tolerance_wall_overrun: bool
    wall_overrun_ns: int
    wall_overrun_ms: float

    # Internal solver self-report (audit reference only, never trusted over OS clock)
    internal_reported_cpu_ms: Optional[float]
    internal_reported_wall_ms: Optional[float]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _classify_domain_and_outcome(
    *,
    output: str,
    expected_output: Optional[str],
    is_unidentifiable: bool,
    termination_reason: str,
    termination_signal: Optional[int],
    exception_type: Optional[str],
) -> Tuple[str, str]:
    if is_unidentifiable:
        domain = "UNIDENTIFIABLE"
    elif expected_output is not None:
        domain = "SOLVABLE"
    else:
        domain = "SYNTHETIC_PROBE"

    if termination_reason in ("WATCHDOG_CPU_LIMIT", "WATCHDOG_WALL_LIMIT"):
        return domain, "TIMEOUT_KILLED"
    if termination_signal is not None:
        return domain, "SIGNAL_KILLED"
    if exception_type is not None:
        return domain, "RUNTIME_EXCEPTION"
    if is_unidentifiable:
        return domain, ("UNIDENTIFIABLE_ABSTAIN" if output == "<ABSTAIN>" else "UNIDENTIFIABLE_WRONG")
    if expected_output is None:
        return domain, "PROBE_COMPLETED"
    if output == "<ABSTAIN>":
        return domain, "ABSTAIN_SOLVABLE"
    if output == expected_output:
        return domain, "CORRECT"
    return domain, "WRONG"


def _compute_overrun_fields(
    *,
    budget: EpisodeBudgetSpec,
    measured_cpu_ns: int,
    combined_cpu_ns: int,
    measured_wall_ns: int,
    output_bytes_len: int,
) -> Dict[str, Any]:
    if budget.max_cpu_ms is not None:
        b_cpu_ns = _ms_to_ns(budget.max_cpu_ms)
        t_cpu_ns = _ms_to_ns(budget.max_cpu_ms + budget.cpu_tolerance_ms)
        strict_cpu = measured_cpu_ns > b_cpu_ns
        tol_cpu = measured_cpu_ns > t_cpu_ns
        cpu_over_ns = max(0, measured_cpu_ns - b_cpu_ns)
        comb_strict_cpu = combined_cpu_ns > b_cpu_ns
        comb_tol_cpu = combined_cpu_ns > t_cpu_ns
    else:
        strict_cpu = False
        tol_cpu = False
        cpu_over_ns = 0
        comb_strict_cpu = False
        comb_tol_cpu = False

    if budget.max_wall_ms is not None:
        b_wall_ns = _ms_to_ns(budget.max_wall_ms)
        t_wall_ns = _ms_to_ns(budget.max_wall_ms + budget.wall_tolerance_ms)
        strict_wall = measured_wall_ns > b_wall_ns
        tol_wall = measured_wall_ns > t_wall_ns
        wall_over_ns = max(0, measured_wall_ns - b_wall_ns)
    else:
        strict_wall = False
        tol_wall = False
        wall_over_ns = 0

    return {
        "strict_cpu_overrun": strict_cpu,
        "tolerance_cpu_overrun": tol_cpu,
        "cpu_overrun_ns": cpu_over_ns,
        "cpu_overrun_ms": _ns_to_ms(cpu_over_ns),
        "combined_strict_cpu_overrun": comb_strict_cpu,
        "combined_tolerance_cpu_overrun": comb_tol_cpu,
        "strict_wall_overrun": strict_wall,
        "tolerance_wall_overrun": tol_wall,
        "wall_overrun_ns": wall_over_ns,
        "wall_overrun_ms": _ns_to_ms(wall_over_ns),
        "output_byte_overrun": output_bytes_len > budget.max_output_bytes,
    }


def _extract_output_metrics(
    raw_res: Optional[Dict[str, Any]],
    budget: EpisodeBudgetSpec,
    enforce_output_cap: bool,
) -> Tuple[str, str, int, int, bool, Optional[float], Optional[float], bool]:
    if raw_res is None:
        return "<ABSTAIN>", "NO_RESULT", 0, 0, False, None, None, False
    out_str = str(raw_res.get("output", "<ABSTAIN>"))
    channel = str(raw_res.get("channel", ""))
    int_cpu = float(raw_res["e2e_cpu_ms"]) if "e2e_cpu_ms" in raw_res and raw_res["e2e_cpu_ms"] is not None else None
    int_wall = float(raw_res["e2e_wall_ms"]) if "e2e_wall_ms" in raw_res and raw_res["e2e_wall_ms"] is not None else None
    budget_flag = bool(raw_res.get("budget_exceeded", False))
    if out_str == "<ABSTAIN>":
        return out_str, channel, 0, 0, bool(raw_res.get("truncated", False)), int_cpu, int_wall, budget_flag

    raw_bytes = out_str.encode("utf-8")
    raw_len = len(raw_bytes)
    truncated = bool(raw_res.get("truncated", False))
    if enforce_output_cap and raw_len > budget.max_output_bytes:
        cut_bytes, _eos, was_trunc = enforce_output_byte_budget(
            raw_bytes, max_output_bytes=budget.max_output_bytes, eos_byte=10, utf8_safe=True
        )
        out_str = cut_bytes.decode("utf-8", errors="replace")
        out_len = len(cut_bytes)
        truncated = truncated or was_trunc
    else:
        out_len = raw_len
    return out_str, channel, out_len, raw_len, truncated, int_cpu, int_wall, budget_flag


# ============================================================================
# 5. In-Process External Episode Metering (Zero-Fork Cooperative Path)
# ============================================================================

def meter_in_process(
    solve_fn: Callable[[], Dict[str, Any]],
    budget: EpisodeBudgetSpec,
    *,
    episode_id: str,
    category: str,
    expected_output: Optional[str] = None,
    is_unidentifiable: bool = False,
    seed: Optional[int] = None,
    enforce_output_cap: bool = False,
) -> MeteredEpisodeRecord:
    """Measure a cooperative callable in-process with external OS clocks and exception safety."""
    if not hasattr(time, "CLOCK_PROCESS_CPUTIME_ID"):
        raise PlatformMeteringBlockedError("CLOCK_PROCESS_CPUTIME_ID unavailable on this platform")

    mem0 = read_proc_self_memory_bytes()
    ru_ch0 = resource.getrusage(resource.RUSAGE_CHILDREN)
    t_cpu0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_wall0 = time.perf_counter_ns()

    raw_res: Optional[Dict[str, Any]] = None
    exc_type: Optional[str] = None
    exc_msg: Optional[str] = None
    term_reason = "NORMAL"

    try:
        raw_res = solve_fn()
        if not isinstance(raw_res, dict):
            raw_res = {"output": str(raw_res), "channel": "NON_DICT_RETURN"}
    except MemoryError as exc:
        exc_type = "MemoryError"
        exc_msg = str(exc)[:300]
        term_reason = "MEMORY_LIMIT"
    except Exception as exc:  # noqa: BLE001
        exc_type = type(exc).__name__
        exc_msg = str(exc)[:300]
        term_reason = "RUNTIME_EXCEPTION"

    t_cpu1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    t_wall1 = time.perf_counter_ns()
    ru_ch1 = resource.getrusage(resource.RUSAGE_CHILDREN)
    mem1 = read_proc_self_memory_bytes()

    self_cpu_ns = max(0, t_cpu1 - t_cpu0)
    wall_ns = max(0, t_wall1 - t_wall0)

    # Guard against hidden child processes spawned & reaped inside an IN_PROCESS callable
    ch_u_delta_ns = max(0, _timeval_sec_to_ns(ru_ch1.ru_utime) - _timeval_sec_to_ns(ru_ch0.ru_utime))
    ch_s_delta_ns = max(0, _timeval_sec_to_ns(ru_ch1.ru_stime) - _timeval_sec_to_ns(ru_ch0.ru_stime))
    ch_delta_ns = ch_u_delta_ns + ch_s_delta_ns
    if ch_delta_ns > 0:
        measured_cpu_ns = self_cpu_ns + ch_delta_ns
        cpu_src = "CLOCK_PROCESS_CPUTIME_ID+INPROCESS_REAPED_CHILDREN_DELTA"
    else:
        measured_cpu_ns = self_cpu_ns
        cpu_src = "CLOCK_PROCESS_CPUTIME_ID"

    out_str, channel, out_len, raw_len, truncated, int_cpu, int_wall, b_flag = _extract_output_metrics(
        raw_res, budget, enforce_output_cap
    )
    if exc_type is not None:
        out_str = "<ABSTAIN>"
        channel = f"EXCEPTION_{exc_type}"
        out_len = 0
        raw_len = 0
    elif b_flag and out_str == "<ABSTAIN>":
        term_reason = "COOPERATIVE_BUDGET_ABSTAIN"

    domain, outcome = _classify_domain_and_outcome(
        output=out_str,
        expected_output=expected_output,
        is_unidentifiable=is_unidentifiable,
        termination_reason=term_reason,
        termination_signal=None,
        exception_type=exc_type,
    )
    over = _compute_overrun_fields(
        budget=budget,
        measured_cpu_ns=measured_cpu_ns,
        combined_cpu_ns=measured_cpu_ns,
        measured_wall_ns=wall_ns,
        output_bytes_len=out_len,
    )
    peak_rss = max(mem0["vm_rss_bytes"], mem1["vm_rss_bytes"])

    return MeteredEpisodeRecord(
        episode_id=episode_id,
        category=category,
        seed=seed,
        execution_mode="IN_PROCESS",
        task_domain=domain,
        is_unidentifiable=is_unidentifiable,
        outcome_class=outcome,
        output=out_str,
        channel=channel,
        budget_cpu_ms=budget.max_cpu_ms,
        budget_wall_ms=budget.max_wall_ms,
        budget_output_bytes=budget.max_output_bytes,
        cpu_tolerance_ms=budget.cpu_tolerance_ms,
        wall_tolerance_ms=budget.wall_tolerance_ms,
        trigger_threshold_cpu_ms=budget.trigger_threshold_cpu_ms,
        trigger_threshold_wall_ms=budget.trigger_threshold_wall_ms,
        measured_cpu_ns=measured_cpu_ns,
        measured_cpu_ms=_ns_to_ms(measured_cpu_ns),
        child_utime_ns=ch_u_delta_ns,
        child_stime_ns=ch_s_delta_ns,
        direct_child_cpu_ns=0,
        descendants_cpu_ns=ch_delta_ns,
        reaped_process_count=0,
        child_pre_task_cpu_ns=None,
        child_self_clock_cpu_ns=self_cpu_ns,
        parent_monitor_cpu_ns=0,
        parent_monitor_cpu_ms=0.0,
        combined_cpu_ns=measured_cpu_ns,
        combined_cpu_ms=_ns_to_ms(measured_cpu_ns),
        cpu_measurement_source=cpu_src,
        cpu_is_estimated=False,
        measured_wall_ns=wall_ns,
        measured_wall_ms=_ns_to_ms(wall_ns),
        signal_sent=False,
        signal_sent_num=None,
        termination_latency_ns=0,
        termination_latency_ms=0.0,
        last_observed_watchdog_cpu_ns=None,
        peak_rss_bytes=peak_rss,
        vm_rss_before_bytes=mem0["vm_rss_bytes"],
        vm_rss_after_bytes=mem1["vm_rss_bytes"],
        vm_hwm_after_bytes=mem1["vm_hwm_bytes"],
        rlimit_as_bytes=None,
        rlimit_as_applied=False,
        output_bytes_len=out_len,
        raw_output_bytes_len=raw_len,
        output_truncated=truncated,
        exit_code=0 if exc_type is None else None,
        termination_signal=None,
        termination_reason=term_reason,
        exception_type=exc_type,
        exception_message=exc_msg,
        hard_killed=False,
        internal_reported_cpu_ms=int_cpu,
        internal_reported_wall_ms=int_wall,
        **over,
    )


# ============================================================================
# 6. Process-Group + Subreaper OS-Isolated Subprocess Runner (`os.wait4`)
# ============================================================================

def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    written = 0
    total = len(data)
    while written < total:
        n = os.write(fd, view[written:])
        if n <= 0:
            break
        written += n


def _safe_kill_pid(pid: int, sig: int) -> None:
    try:
        os.kill(pid, sig)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _safe_killpg(pgid: int, sig: int) -> None:
    if pgid <= 1 or pgid == os.getpgrp():
        return
    try:
        os.killpg(pgid, sig)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _run_builtin_noncoop_probe(probe_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Built-in adversarial / calibration probes executed inside the isolated child process."""
    if probe_name == "INFINITE_CPU":
        x = 1
        while True:
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

    if probe_name == "SLEEP_STALL":
        sleep_s = float(params.get("sleep_s", 5.0))
        time.sleep(sleep_s)
        return {"output": "<ABSTAIN>", "channel": "SLEEP_STALL_FINISHED_UNEXPECTEDLY"}

    if probe_name == "MEM_BLOWUP":
        alloc_mb = int(params.get("alloc_mb", 512))
        buf = bytearray(alloc_mb * 1024 * 1024)
        # Touch pages to ensure real physical/virtual allocation
        for i in range(0, len(buf), 4096):
            buf[i] = 1
        return {"output": "UNEXPECTED_ALLOC_OK", "channel": "MEM_BLOWUP_NOT_BLOCKED"}

    if probe_name == "UNHANDLED_EXCEPTION":
        burn_ms = float(params.get("burn_cpu_ms", 0.5))
        if burn_ms > 0.0:
            target_ns = _ms_to_ns(burn_ms)
            t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            x = 1
            while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < target_ns:
                for _ in range(200):
                    x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        raise RuntimeError(str(params.get("message", "SYNTHETIC_UNHANDLED_EXCEPTION")))

    if probe_name == "SIGTERM_IGNORE_BUSY":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        x = 1
        while True:
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

    if probe_name == "GRANDCHILD_CPU_BUSY":
        parent_sleeps = bool(params.get("parent_sleeps", True))
        gpid = os.fork()
        if gpid == 0:
            x = 1
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        if parent_sleeps:
            time.sleep(5.0)
        else:
            x = 3
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        return {"output": "<ABSTAIN>", "channel": "GRANDCHILD_UNEXPECTED_RETURN"}

    if probe_name == "GRANDCHILD_SETSID_ESCAPE":
        gpid = os.fork()
        if gpid == 0:
            os.setsid()  # Deliberately escape child's process group!
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            x = 1
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        time.sleep(5.0)
        return {"output": "<ABSTAIN>", "channel": "GRANDCHILD_SETSID_UNEXPECTED_RETURN"}

    if probe_name == "PURE_CPU_BURN_MS":
        burn_ms = float(params.get("burn_cpu_ms", 1.0))
        target_ns = _ms_to_ns(burn_ms)
        t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        x = 1
        while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < target_ns:
            for _ in range(300):
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        dt_ms = (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) / 1e6
        return {
            "output": f"BURN_OK_{x & 0xFF}\n",
            "channel": "PURE_CPU_BURN_DONE",
            "e2e_cpu_ms": round(dt_ms, 4),
            "e2e_wall_ms": round(dt_ms, 4),
        }

    raise ValueError(f"Unknown built-in probe_name: {probe_name!r}")


class SubprocessIsolatedRunner:
    """Per-episode process-group + subreaper OS-isolated executor with authentic `os.wait4` accounting.

    Design invariants:
    - Launches ONE fresh forked child per episode in its own session/process group (`os.setsid()`).
    - Temporarily installs `PR_SET_CHILD_SUBREAPER` on the parent (restored in `finally`) and snapshots
      pre-existing child PIDs so unrelated caller children are NEVER touched.
    - Tracks live CPU across the child AND all live descendants via `clock_getcpuclockid(pid)` +
      `/proc/<pid>/task/*/children`, optionally pinning parent & child to a shared single core
      (`pin_same_cpu=True`) so kernel `update_curr()` flushes CPU runtime at ~0.15 ms granularity
      instead of cross-CPU `CONFIG_HZ=250` (~4.0 ms) ticks.
    - On CPU or wall limit breach, kills the entire process group (`os.killpg(pgid, SIGKILL)`) plus
      any `setsid()`-escaped descendants, reaps every episode PID via per-PID `os.wait4(pid, 0)`,
      and sums authentic `ru_utime + ru_stime` without ever using parent cumulative `RUSAGE_CHILDREN`.
    """

    def __init__(
        self,
        *,
        pin_same_cpu: bool = True,
        poll_sleep_fine_s: float = 0.0001,
        poll_sleep_coarse_s: float = 0.0004,
        set_rlimit_cpu_backstop: bool = False,
    ) -> None:
        if not sys.platform.startswith("linux") or not hasattr(os, "fork") or not hasattr(os, "wait4"):
            raise PlatformMeteringBlockedError(
                "SubprocessIsolatedRunner requires Linux POSIX fork/setsid/wait4/prctl support"
            )
        if _LIBC is None or get_pid_cpu_time_ns(os.getpid()) is None:
            raise PlatformMeteringBlockedError(
                "Linux clock_getcpuclockid/prctl unavailable in libc on this host"
            )
        self.pin_same_cpu = bool(pin_same_cpu)
        self.poll_sleep_fine_s = float(poll_sleep_fine_s)
        self.poll_sleep_coarse_s = float(poll_sleep_coarse_s)
        self.set_rlimit_cpu_backstop = bool(set_rlimit_cpu_backstop)

    def run_callable(
        self,
        task_fn: Callable[[], Dict[str, Any]],
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str,
        expected_output: Optional[str] = None,
        is_unidentifiable: bool = False,
        seed: Optional[int] = None,
        enforce_output_cap: bool = False,
    ) -> MeteredEpisodeRecord:
        return self._run_forked_task(
            task_fn=task_fn,
            budget=budget,
            episode_id=episode_id,
            category=category,
            expected_output=expected_output,
            is_unidentifiable=is_unidentifiable,
            seed=seed,
            enforce_output_cap=enforce_output_cap,
        )

    def run_noncooperative_probe(
        self,
        probe_name: str,
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str = "noncooperative_probe",
        probe_params: Optional[Dict[str, Any]] = None,
    ) -> MeteredEpisodeRecord:
        params = dict(probe_params or {})
        return self._run_forked_task(
            task_fn=lambda: _run_builtin_noncoop_probe(probe_name, params),
            budget=budget,
            episode_id=episode_id,
            category=category,
            expected_output=None,
            is_unidentifiable=False,
            seed=None,
            enforce_output_cap=False,
        )

    def _run_forked_task(
        self,
        *,
        task_fn: Callable[[], Dict[str, Any]],
        budget: EpisodeBudgetSpec,
        episode_id: str,
        category: str,
        expected_output: Optional[str],
        is_unidentifiable: bool,
        seed: Optional[int],
        enforce_output_cap: bool,
    ) -> MeteredEpisodeRecord:
        mem0 = read_proc_self_memory_bytes()
        my_pid = os.getpid()

        orig_affinity: Optional[Set[int]] = None
        if self.pin_same_cpu and hasattr(os, "sched_getaffinity"):
            try:
                orig_affinity = set(os.sched_getaffinity(0))
                if len(orig_affinity) > 1:
                    os.sched_setaffinity(0, {min(orig_affinity)})
            except OSError:
                orig_affinity = None

        prev_subreaper = _get_child_subreaper_state()
        subreaper_enabled = _set_child_subreaper_state(1)
        pre_existing_children = _read_direct_children(my_pid)

        r_ready, w_ready = os.pipe()
        r_res, w_res = os.pipe()

        lim_as_bytes = (budget.rlimit_as_mb * 1024 * 1024) if budget.rlimit_as_mb is not None else None
        trigger_cpu_ns = _ms_to_ns(budget.trigger_threshold_cpu_ms) if budget.trigger_threshold_cpu_ms is not None else None
        trigger_wall_ns = _ms_to_ns(budget.trigger_threshold_wall_ms) if budget.trigger_threshold_wall_ms is not None else None

        parent_cpu0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        wall0_ns = time.perf_counter_ns()

        try:
            c_pid = os.fork()
        except BaseException:
            for fd in (r_ready, w_ready, r_res, w_res):
                try:
                    os.close(fd)
                except OSError:
                    pass
            if subreaper_enabled and prev_subreaper is not None:
                _set_child_subreaper_state(prev_subreaper)
            if orig_affinity is not None:
                try:
                    os.sched_setaffinity(0, orig_affinity)
                except OSError:
                    pass
            raise

        if c_pid == 0:
            # --- ISOLATED CHILD PROCESS ---
            try:
                os.close(r_ready)
                os.close(r_res)
                os.setsid()

                rlimit_applied_flag = 0
                if lim_as_bytes is not None:
                    try:
                        _, hard_as = resource.getrlimit(resource.RLIMIT_AS)
                        target_as = lim_as_bytes if hard_as == resource.RLIM_INFINITY else min(lim_as_bytes, hard_as)
                        resource.setrlimit(resource.RLIMIT_AS, (target_as, hard_as))
                        rlimit_applied_flag = 1
                    except (ValueError, OSError):
                        rlimit_applied_flag = 0

                if self.set_rlimit_cpu_backstop and budget.max_cpu_ms is not None:
                    try:
                        _, hard_cpu = resource.getrlimit(resource.RLIMIT_CPU)
                        soft_sec = max(1, int(math.ceil(budget.max_cpu_ms / 1000.0)))
                        hard_sec = soft_sec + 1
                        if hard_cpu != resource.RLIM_INFINITY:
                            soft_sec = min(soft_sec, hard_cpu)
                            hard_sec = min(hard_sec, hard_cpu)
                        resource.setrlimit(resource.RLIMIT_CPU, (soft_sec, hard_sec))
                    except (ValueError, OSError):
                        pass

                pre_task_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                _write_all(w_ready, struct.pack("!qB", pre_task_cpu_ns, rlimit_applied_flag))
                os.close(w_ready)

                payload_obj: Dict[str, Any]
                try:
                    res = task_fn()
                    if not isinstance(res, dict):
                        res = {"output": str(res), "channel": "NON_DICT_RETURN"}
                    end_clk_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    payload_obj = {
                        "status": "OK",
                        "result": res,
                        "child_self_clock_cpu_ns": end_clk_ns,
                    }
                except MemoryError as exc:
                    end_clk_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    payload_obj = {
                        "status": "MEMORY_ERROR",
                        "exception_type": "MemoryError",
                        "exception_message": str(exc)[:300],
                        "child_self_clock_cpu_ns": end_clk_ns,
                    }
                except Exception as exc:  # noqa: BLE001
                    end_clk_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                    payload_obj = {
                        "status": "EXCEPTION",
                        "exception_type": type(exc).__name__,
                        "exception_message": str(exc)[:300],
                        "child_self_clock_cpu_ns": end_clk_ns,
                    }

                raw_json = json.dumps(payload_obj, ensure_ascii=False).encode("utf-8")
                _write_all(w_res, struct.pack("!I", len(raw_json)) + raw_json)
                os.close(w_res)
                os._exit(0)
            except BaseException:
                os._exit(99)

        # --- PARENT WATCHDOG & REAPER ---
        os.close(w_ready)
        os.close(w_res)

        child_pre_task_cpu_ns: Optional[int] = None
        rlimit_as_applied = False
        kill_reason: Optional[str] = None
        signal_sent = False
        signal_sent_num: Optional[int] = None
        t_sig_ns: Optional[int] = None
        last_observed_cpu_ns: Optional[int] = None
        payload_dict: Optional[Dict[str, Any]] = None

        try:
            # Step A: Wait for child handshake (setsid + rlimits installed), bounded by wall trigger
            os.set_blocking(r_ready, False)
            ready_buf = bytearray()
            while len(ready_buf) < 9:
                elapsed_ns = time.perf_counter_ns() - wall0_ns
                if trigger_wall_ns is not None and elapsed_ns >= trigger_wall_ns:
                    kill_reason = "WATCHDOG_WALL_LIMIT"
                    break
                wait_s = self.poll_sleep_fine_s
                if trigger_wall_ns is not None:
                    wait_s = min(wait_s, max(0.0, (trigger_wall_ns - elapsed_ns) / 1e9))
                rd, _, _ = select.select([r_ready], [], [], wait_s)
                if rd:
                    try:
                        chunk = os.read(r_ready, 9 - len(ready_buf))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        break  # Child died before handshake
                    ready_buf.extend(chunk)
            os.close(r_ready)
            r_ready = -1

            if len(ready_buf) == 9:
                pre_ns_val, rlim_flag = struct.unpack("!qB", bytes(ready_buf))
                child_pre_task_cpu_ns = int(pre_ns_val)
                rlimit_as_applied = bool(rlim_flag)

            # Step B: Live CPU + Wall-clock watchdog loop with length-framed IPC reading
            os.set_blocking(r_res, False)
            res_buf = bytearray()
            expected_len: Optional[int] = None

            if kill_reason is None:
                while True:
                    now_wall_ns = time.perf_counter_ns()
                    elapsed_wall_ns = now_wall_ns - wall0_ns

                    # Sum live CPU of child + all live descendants via clock_getcpuclockid
                    tree_pids = [c_pid] + _collect_descendant_pids(c_pid)
                    live_cpu_ns = 0
                    any_live = False
                    for p in tree_pids:
                        c_ns = get_pid_cpu_time_ns(p)
                        if c_ns is not None:
                            live_cpu_ns += c_ns
                            any_live = True
                    if any_live:
                        if last_observed_cpu_ns is None or live_cpu_ns > last_observed_cpu_ns:
                            last_observed_cpu_ns = live_cpu_ns

                    if trigger_cpu_ns is not None and last_observed_cpu_ns is not None and last_observed_cpu_ns >= trigger_cpu_ns:
                        kill_reason = "WATCHDOG_CPU_LIMIT"
                        break
                    if trigger_wall_ns is not None and elapsed_wall_ns >= trigger_wall_ns:
                        kill_reason = "WATCHDOG_WALL_LIMIT"
                        break

                    # Adaptive timeout on result pipe (instant wakeup on child completion!)
                    rem_candidates: List[float] = [self.poll_sleep_coarse_s]
                    if trigger_cpu_ns is not None and last_observed_cpu_ns is not None:
                        rem_c_s = max(0.0, (trigger_cpu_ns - last_observed_cpu_ns) / 1e9)
                        rem_candidates.append(self.poll_sleep_fine_s if rem_c_s <= 0.0008 else rem_c_s * 0.4)
                    if trigger_wall_ns is not None:
                        rem_w_s = max(0.0, (trigger_wall_ns - elapsed_wall_ns) / 1e9)
                        rem_candidates.append(self.poll_sleep_fine_s if rem_w_s <= 0.0008 else rem_w_s * 0.4)
                    timeout_s = max(0.00005, min(rem_candidates))

                    rd, _, _ = select.select([r_res], [], [], timeout_s)
                    if rd:
                        eof = False
                        while True:
                            try:
                                chunk = os.read(r_res, 65536)
                            except BlockingIOError:
                                break
                            if not chunk:
                                eof = True
                                break
                            res_buf.extend(chunk)
                            if expected_len is None and len(res_buf) >= 4:
                                expected_len = struct.unpack("!I", bytes(res_buf[:4]))[0]
                            if expected_len is not None and len(res_buf) >= 4 + expected_len:
                                break
                        if expected_len is not None and len(res_buf) >= 4 + expected_len:
                            payload_dict = json.loads(bytes(res_buf[4 : 4 + expected_len]).decode("utf-8"))
                            break
                        if eof:
                            if expected_len is not None and len(res_buf) >= 4 + expected_len:
                                payload_dict = json.loads(bytes(res_buf[4 : 4 + expected_len]).decode("utf-8"))
                            break

            # Step C: Terminate entire process group + any escaped descendants on limit breach
            if kill_reason is not None:
                signal_sent = True
                signal_sent_num = int(signal.SIGKILL)
                t_sig_ns = time.perf_counter_ns()
                desc_before_kill = _collect_descendant_pids(c_pid)
                _safe_killpg(c_pid, signal.SIGKILL)
                _safe_kill_pid(c_pid, signal.SIGKILL)
                for dp in desc_before_kill:
                    try:
                        d_pgid = os.getpgid(dp)
                        _safe_killpg(d_pgid, signal.SIGKILL)
                    except OSError:
                        pass
                    _safe_kill_pid(dp, signal.SIGKILL)

            # Step D: Reap direct child via per-PID os.wait4 (NEVER parent cumulative RUSAGE_CHILDREN)
            _, c_status, c_ru = os.wait4(c_pid, 0)
            direct_u_ns = _timeval_sec_to_ns(c_ru.ru_utime)
            direct_s_ns = _timeval_sec_to_ns(c_ru.ru_stime)
            direct_cpu_ns = direct_u_ns + direct_s_ns
            peak_rss_bytes = int(c_ru.ru_maxrss) * 1024
            reaped_count = 1

            # Step E: Subreaper cleanup loop for ANY unreaped/reparented descendants (even after normal exit!)
            desc_u_ns = 0
            desc_s_ns = 0
            while True:
                extra_children = _read_direct_children(my_pid) - pre_existing_children
                if not extra_children:
                    break
                for dp in sorted(extra_children):
                    # Kill subtree of dp before reaping so no escaped descendant lingers
                    for sub_p in _collect_descendant_pids(dp):
                        _safe_kill_pid(sub_p, signal.SIGKILL)
                    try:
                        d_pgid = os.getpgid(dp)
                        _safe_killpg(d_pgid, signal.SIGKILL)
                    except OSError:
                        pass
                    _safe_kill_pid(dp, signal.SIGKILL)
                    try:
                        _, _d_st, d_ru = os.wait4(dp, 0)
                        desc_u_ns += _timeval_sec_to_ns(d_ru.ru_utime)
                        desc_s_ns += _timeval_sec_to_ns(d_ru.ru_stime)
                        peak_rss_bytes = max(peak_rss_bytes, int(d_ru.ru_maxrss) * 1024)
                        reaped_count += 1
                    except ChildProcessError:
                        pass

            t_reaped_ns = time.perf_counter_ns()
            parent_cpu1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            mem1 = read_proc_self_memory_bytes()
        finally:
            if r_ready >= 0:
                try:
                    os.close(r_ready)
                except OSError:
                    pass
            try:
                os.close(r_res)
            except OSError:
                pass
            if subreaper_enabled and prev_subreaper is not None:
                _set_child_subreaper_state(prev_subreaper)
            if orig_affinity is not None:
                try:
                    os.sched_setaffinity(0, orig_affinity)
                except OSError:
                    pass

        # Assemble authoritative per-episode wait4 accounting
        total_u_ns = direct_u_ns + desc_u_ns
        total_s_ns = direct_s_ns + desc_s_ns
        desc_cpu_ns = desc_u_ns + desc_s_ns
        measured_cpu_ns = direct_cpu_ns + desc_cpu_ns
        parent_mon_cpu_ns = max(0, parent_cpu1_ns - parent_cpu0_ns)
        combined_cpu_ns = measured_cpu_ns + parent_mon_cpu_ns
        measured_wall_ns = max(0, t_reaped_ns - wall0_ns)
        term_lat_ns = max(0, t_reaped_ns - t_sig_ns) if (signal_sent and t_sig_ns is not None) else 0

        exit_code: Optional[int] = os.WEXITSTATUS(c_status) if os.WIFEXITED(c_status) else None
        term_sig: Optional[int] = os.WTERMSIG(c_status) if os.WIFSIGNALED(c_status) else None

        exc_type: Optional[str] = None
        exc_msg: Optional[str] = None
        child_self_clk_ns: Optional[int] = None
        raw_res: Optional[Dict[str, Any]] = None
        hard_killed = False

        if kill_reason is not None:
            term_reason = kill_reason
            hard_killed = True
            out_str = "<ABSTAIN>"
            channel = f"ABSTAIN_{kill_reason}"
            out_len = 0
            raw_len = 0
            truncated = False
            int_cpu = None
            int_wall = None
        elif term_sig is not None:
            term_reason = "WATCHDOG_CPU_LIMIT" if term_sig == int(signal.SIGXCPU) else "SIGNAL_TERMINATED"
            hard_killed = True
            out_str = "<ABSTAIN>"
            channel = f"ABSTAIN_SIGNAL_{term_sig}"
            out_len = 0
            raw_len = 0
            truncated = False
            int_cpu = None
            int_wall = None
        elif payload_dict is not None:
            child_self_clk_ns = payload_dict.get("child_self_clock_cpu_ns")
            p_status = payload_dict.get("status")
            if p_status == "OK":
                raw_res = payload_dict.get("result")
                out_str, channel, out_len, raw_len, truncated, int_cpu, int_wall, b_flag = _extract_output_metrics(
                    raw_res, budget, enforce_output_cap
                )
                term_reason = "COOPERATIVE_BUDGET_ABSTAIN" if (b_flag and out_str == "<ABSTAIN>") else "NORMAL"
            elif p_status == "MEMORY_ERROR":
                exc_type = str(payload_dict.get("exception_type", "MemoryError"))
                exc_msg = str(payload_dict.get("exception_message", ""))
                term_reason = "MEMORY_LIMIT"
                out_str = "<ABSTAIN>"
                channel = "ABSTAIN_WORKER_RLIMIT_AS_MEM_GUARD"
                out_len = 0
                raw_len = 0
                truncated = False
                int_cpu = None
                int_wall = None
            else:
                exc_type = str(payload_dict.get("exception_type", "Exception"))
                exc_msg = str(payload_dict.get("exception_message", ""))
                term_reason = "RUNTIME_EXCEPTION"
                out_str = "<ABSTAIN>"
                channel = f"EXCEPTION_{exc_type}"
                out_len = 0
                raw_len = 0
                truncated = False
                int_cpu = None
                int_wall = None
        else:
            term_reason = "INTERNAL_ERROR"
            exc_type = "SubprocessNoPayload"
            exc_msg = f"Child exited without IPC payload (exit_code={exit_code}, term_sig={term_sig})"
            out_str = "<ABSTAIN>"
            channel = "ABSTAIN_SUBPROCESS_NO_PAYLOAD"
            out_len = 0
            raw_len = 0
            truncated = False
            int_cpu = None
            int_wall = None

        domain, outcome = _classify_domain_and_outcome(
            output=out_str,
            expected_output=expected_output,
            is_unidentifiable=is_unidentifiable,
            termination_reason=term_reason,
            termination_signal=term_sig,
            exception_type=exc_type,
        )
        over = _compute_overrun_fields(
            budget=budget,
            measured_cpu_ns=measured_cpu_ns,
            combined_cpu_ns=combined_cpu_ns,
            measured_wall_ns=measured_wall_ns,
            output_bytes_len=out_len,
        )

        return MeteredEpisodeRecord(
            episode_id=episode_id,
            category=category,
            seed=seed,
            execution_mode="SUBPROCESS_ISOLATED",
            task_domain=domain,
            is_unidentifiable=is_unidentifiable,
            outcome_class=outcome,
            output=out_str,
            channel=channel,
            budget_cpu_ms=budget.max_cpu_ms,
            budget_wall_ms=budget.max_wall_ms,
            budget_output_bytes=budget.max_output_bytes,
            cpu_tolerance_ms=budget.cpu_tolerance_ms,
            wall_tolerance_ms=budget.wall_tolerance_ms,
            trigger_threshold_cpu_ms=budget.trigger_threshold_cpu_ms,
            trigger_threshold_wall_ms=budget.trigger_threshold_wall_ms,
            measured_cpu_ns=measured_cpu_ns,
            measured_cpu_ms=_ns_to_ms(measured_cpu_ns),
            child_utime_ns=total_u_ns,
            child_stime_ns=total_s_ns,
            direct_child_cpu_ns=direct_cpu_ns,
            descendants_cpu_ns=desc_cpu_ns,
            reaped_process_count=reaped_count,
            child_pre_task_cpu_ns=child_pre_task_cpu_ns,
            child_self_clock_cpu_ns=child_self_clk_ns,
            parent_monitor_cpu_ns=parent_mon_cpu_ns,
            parent_monitor_cpu_ms=_ns_to_ms(parent_mon_cpu_ns),
            combined_cpu_ns=combined_cpu_ns,
            combined_cpu_ms=_ns_to_ms(combined_cpu_ns),
            cpu_measurement_source="OS_WAIT4_RUSAGE_PROCESS_GROUP_SUBREAPER",
            cpu_is_estimated=False,
            measured_wall_ns=measured_wall_ns,
            measured_wall_ms=_ns_to_ms(measured_wall_ns),
            signal_sent=signal_sent,
            signal_sent_num=signal_sent_num,
            termination_latency_ns=term_lat_ns,
            termination_latency_ms=_ns_to_ms(term_lat_ns),
            last_observed_watchdog_cpu_ns=last_observed_cpu_ns,
            peak_rss_bytes=peak_rss_bytes,
            vm_rss_before_bytes=mem0["vm_rss_bytes"],
            vm_rss_after_bytes=mem1["vm_rss_bytes"],
            vm_hwm_after_bytes=mem1["vm_hwm_bytes"],
            rlimit_as_bytes=lim_as_bytes,
            rlimit_as_applied=rlimit_as_applied,
            output_bytes_len=out_len,
            raw_output_bytes_len=raw_len,
            output_truncated=truncated,
            exit_code=exit_code,
            termination_signal=term_sig,
            termination_reason=term_reason,
            exception_type=exc_type,
            exception_message=exc_msg,
            hard_killed=hard_killed,
            internal_reported_cpu_ms=int_cpu,
            internal_reported_wall_ms=int_wall,
            **over,
        )


# ============================================================================
# 7. Full-Population Zero-Omission Ledger & Exact Conservation Proof
# ============================================================================

_ADDITIVE_FIELDS: Tuple[str, ...] = (
    "total_episodes",
    "total_measured_cpu_ns",
    "total_parent_monitor_cpu_ns",
    "total_combined_cpu_ns",
    "total_wall_ns",
    "total_output_bytes",
    "strict_cpu_overruns",
    "tolerance_cpu_overruns",
    "combined_strict_cpu_overruns",
    "combined_tolerance_cpu_overruns",
    "strict_wall_overruns",
    "tolerance_wall_overruns",
    "output_byte_overruns",
    "hard_kills",
    "exceptions",
)

_MAX_FIELDS: Tuple[str, ...] = (
    "max_cpu_overrun_ns",
    "max_wall_overrun_ns",
    "max_termination_latency_ns",
    "max_peak_rss_bytes",
)


def aggregate_records(records: Sequence[MeteredEpisodeRecord], *, learn_calib_cpu_ms: float = 0.0) -> Dict[str, Any]:
    """Compute exact integer-conserved aggregate statistics over a sequence of episode records."""
    n = len(records)
    tot_cpu_ns = sum(r.measured_cpu_ns for r in records)
    tot_pmon_ns = sum(r.parent_monitor_cpu_ns for r in records)
    tot_comb_ns = sum(r.combined_cpu_ns for r in records)
    tot_wall_ns = sum(r.measured_wall_ns for r in records)
    tot_out_bytes = sum(r.output_bytes_len for r in records)

    sc_over = sum(1 for r in records if r.strict_cpu_overrun)
    tc_over = sum(1 for r in records if r.tolerance_cpu_overrun)
    csc_over = sum(1 for r in records if r.combined_strict_cpu_overrun)
    ctc_over = sum(1 for r in records if r.combined_tolerance_cpu_overrun)
    sw_over = sum(1 for r in records if r.strict_wall_overrun)
    tw_over = sum(1 for r in records if r.tolerance_wall_overrun)
    ob_over = sum(1 for r in records if r.output_byte_overrun)
    kills = sum(1 for r in records if r.hard_killed)
    excs = sum(1 for r in records if r.exception_type is not None)

    max_c_over_ns = max((r.cpu_overrun_ns for r in records), default=0)
    max_w_over_ns = max((r.wall_overrun_ns for r in records), default=0)
    max_tlat_ns = max((r.termination_latency_ns for r in records), default=0)
    max_rss = max((r.peak_rss_bytes for r in records), default=0)

    outcome_counts = {oc: 0 for oc in OUTCOME_CLASSES}
    for r in records:
        outcome_counts[r.outcome_class] = outcome_counts.get(r.outcome_class, 0) + 1

    learn_ns = _ms_to_ns(learn_calib_cpu_ms)
    denom = max(1, n)
    return {
        "total_episodes": n,
        "total_measured_cpu_ns": tot_cpu_ns,
        "total_measured_cpu_ms": _ns_to_ms(tot_cpu_ns),
        "mean_measured_cpu_ms": round((tot_cpu_ns / denom) / 1_000_000.0, 4),
        "total_parent_monitor_cpu_ns": tot_pmon_ns,
        "total_parent_monitor_cpu_ms": _ns_to_ms(tot_pmon_ns),
        "total_combined_cpu_ns": tot_comb_ns,
        "total_combined_cpu_ms": _ns_to_ms(tot_comb_ns),
        "mean_combined_cpu_ms": round((tot_comb_ns / denom) / 1_000_000.0, 4),
        "learn_calib_cpu_ms": round(learn_calib_cpu_ms, 4),
        "amortized_cpu_ms_per_episode": round(((tot_cpu_ns + learn_ns) / denom) / 1_000_000.0, 4),
        "total_wall_ns": tot_wall_ns,
        "total_wall_ms": _ns_to_ms(tot_wall_ns),
        "mean_wall_ms": round((tot_wall_ns / denom) / 1_000_000.0, 4),
        "total_output_bytes": tot_out_bytes,
        "strict_cpu_overruns": sc_over,
        "tolerance_cpu_overruns": tc_over,
        "combined_strict_cpu_overruns": csc_over,
        "combined_tolerance_cpu_overruns": ctc_over,
        "max_cpu_overrun_ns": max_c_over_ns,
        "max_cpu_overrun_ms": _ns_to_ms(max_c_over_ns),
        "strict_wall_overruns": sw_over,
        "tolerance_wall_overruns": tw_over,
        "max_wall_overrun_ns": max_w_over_ns,
        "max_wall_overrun_ms": _ns_to_ms(max_w_over_ns),
        "output_byte_overruns": ob_over,
        "hard_kills": kills,
        "exceptions": excs,
        "max_termination_latency_ns": max_tlat_ns,
        "max_termination_latency_ms": _ns_to_ms(max_tlat_ns),
        "max_peak_rss_bytes": max_rss,
        "max_peak_rss_mb": round(max_rss / (1024 * 1024), 3),
        "any_estimated_cpu": any(r.cpu_is_estimated for r in records),
        "outcome_counts": outcome_counts,
    }


def _verify_partition_conservation(
    global_agg: Dict[str, Any],
    partition_aggs: Dict[str, Dict[str, Any]],
    partition_name: str,
) -> Dict[str, Any]:
    mismatches: List[str] = []
    for field in _ADDITIVE_FIELDS:
        g_val = int(global_agg[field])
        s_val = sum(int(sub[field]) for sub in partition_aggs.values())
        if g_val != s_val:
            mismatches.append(f"{partition_name}.{field}: global={g_val} != sum={s_val}")
    for field in _MAX_FIELDS:
        g_val = int(global_agg[field])
        m_val = max((int(sub[field]) for sub in partition_aggs.values()), default=0)
        if g_val != m_val:
            mismatches.append(f"{partition_name}.{field}: global={g_val} != max={m_val}")
    return {
        "partition": partition_name,
        "subset_count": len(partition_aggs),
        "conserved": len(mismatches) == 0,
        "mismatches": mismatches,
    }


class FullPopulationLedger:
    """Zero-omission ledger with automatic exact conservation verification."""

    def __init__(self, *, run_label: str = "", learn_calib_cpu_ms: float = 0.0) -> None:
        self.run_label = run_label
        self.learn_calib_cpu_ms = float(learn_calib_cpu_ms)
        self.records: List[MeteredEpisodeRecord] = []
        self.platform_capabilities = asdict(probe_platform_timing_capabilities())

    def record(self, rec: MeteredEpisodeRecord) -> None:
        if rec.cpu_is_estimated:
            raise ValueError(f"Fabricated/estimated CPU record forbidden in FullPopulationLedger: {rec.episode_id}")
        if rec.outcome_class not in OUTCOME_CLASSES:
            raise ValueError(f"Invalid outcome_class: {rec.outcome_class!r}")
        self.records.append(rec)

    def summarize(self) -> Dict[str, Any]:
        global_agg = aggregate_records(self.records, learn_calib_cpu_ms=self.learn_calib_cpu_ms)

        by_cat_lists: Dict[str, List[MeteredEpisodeRecord]] = {}
        by_out_lists: Dict[str, List[MeteredEpisodeRecord]] = {}
        by_dom_lists: Dict[str, List[MeteredEpisodeRecord]] = {}
        for r in self.records:
            by_cat_lists.setdefault(r.category, []).append(r)
            by_out_lists.setdefault(r.outcome_class, []).append(r)
            by_dom_lists.setdefault(r.task_domain, []).append(r)

        by_category = {k: aggregate_records(v) for k, v in sorted(by_cat_lists.items())}
        by_outcome = {k: aggregate_records(v) for k, v in sorted(by_out_lists.items())}
        by_domain = {k: aggregate_records(v) for k, v in sorted(by_dom_lists.items())}

        cons_cat = _verify_partition_conservation(global_agg, by_category, "by_category")
        cons_out = _verify_partition_conservation(global_agg, by_outcome, "by_outcome_class")
        cons_dom = _verify_partition_conservation(global_agg, by_domain, "by_task_domain")
        all_conserved = cons_cat["conserved"] and cons_out["conserved"] and cons_dom["conserved"]

        # Convenience accuracy views explicitly labeled as SUBSET views (never replacing global_all_episodes)
        solv_recs = by_dom_lists.get("SOLVABLE", [])
        solv_ok = sum(1 for r in solv_recs if r.outcome_class == "CORRECT")
        solv_wr = sum(1 for r in solv_recs if r.outcome_class == "WRONG")
        solv_ab = sum(1 for r in solv_recs if r.outcome_class == "ABSTAIN_SOLVABLE")
        solv_other = len(solv_recs) - (solv_ok + solv_wr + solv_ab)

        unid_recs = by_dom_lists.get("UNIDENTIFIABLE", [])
        unid_ab = sum(1 for r in unid_recs if r.outcome_class == "UNIDENTIFIABLE_ABSTAIN")
        unid_wr = sum(1 for r in unid_recs if r.outcome_class == "UNIDENTIFIABLE_WRONG")
        unid_other = len(unid_recs) - (unid_ab + unid_wr)

        return {
            "interface_version": INTERFACE_VERSION,
            "run_label": self.run_label,
            "platform_capabilities": self.platform_capabilities,
            "global_all_episodes": global_agg,
            "solvable_accuracy_view": {
                "note": "Subset view for accuracy only; ALL resource/overrun totals live in global_all_episodes.",
                "total": len(solv_recs),
                "correct": solv_ok,
                "wrong": solv_wr,
                "abstain": solv_ab,
                "exception_or_killed": solv_other,
                "acc_pct": round(100.0 * solv_ok / max(1, len(solv_recs)), 2),
                "coverage_pct": round(100.0 * (solv_ok + solv_wr) / max(1, len(solv_recs)), 2),
            },
            "unidentifiable_abstention_view": {
                "note": "Subset view for B7/H6 abstention only; its resource/overrun totals are 100% included in global_all_episodes.",
                "total": len(unid_recs),
                "abstain_correct": unid_ab,
                "wrong_answered": unid_wr,
                "exception_or_killed": unid_other,
                "abstain_pct": round(100.0 * unid_ab / max(1, len(unid_recs)), 2),
            },
            "by_category": by_category,
            "by_outcome_class": by_outcome,
            "by_task_domain": by_domain,
            "conservation_check": {
                "all_conserved": all_conserved,
                "partitions": [cons_cat, cons_out, cons_dom],
            },
        }

    def assert_conservation(self) -> Dict[str, Any]:
        summary = self.summarize()
        cc = summary["conservation_check"]
        if not cc["all_conserved"]:
            details = [m for p in cc["partitions"] for m in p["mismatches"]]
            raise AssertionError(f"Full-population conservation violated: {details}")
        return summary

    def to_episode_rows(self) -> List[Dict[str, Any]]:
        return [r.to_dict() for r in self.records]


# ============================================================================
# 8. Drop-In Conserved Suite Evaluator (Replaces Buggy R2 eval_unified_external)
# ============================================================================

def evaluate_suite_full_population(
    model_factory: Callable[[], Any],
    suites_by_seed: Dict[int, Dict[str, List[Tuple[str, str, str]]]],
    seeds: Sequence[int],
    categories: Sequence[str],
    budget: EpisodeBudgetSpec,
    *,
    learn_calib_cpu_ms: float = 0.0,
    unid_cats: Tuple[str, ...] = ("B7_Unidentifiable_And_Adversarial", "H6_Unidentifiable_Abstention"),
    execution_mode: str = "IN_PROCESS",
    runner: Optional[SubprocessIsolatedRunner] = None,
    run_label: str = "",
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], FullPopulationLedger]:
    """Evaluate a solver factory across seeds & categories with 100% full-population conservation."""
    if execution_mode not in ("IN_PROCESS", "SUBPROCESS_ISOLATED"):
        raise ValueError(f"Unsupported execution_mode: {execution_mode!r}")
    if execution_mode == "SUBPROCESS_ISOLATED" and runner is None:
        runner = SubprocessIsolatedRunner()

    ledger = FullPopulationLedger(run_label=run_label, learn_calib_cpu_ms=learn_calib_cpu_ms)
    ep_idx = 0
    for sd in seeds:
        model = model_factory()
        for cat in categories:
            is_unid = cat in unid_cats
            items = suites_by_seed[sd][cat]
            for item_idx, (prompt, target, tag) in enumerate(items):
                ep_idx += 1
                ep_id = f"{run_label or 'eval'}_s{sd}_{cat}_{item_idx:03d}_{tag}"
                call_fn = lambda m=model, p=prompt, mb=budget.max_output_bytes: m.solve_episode(p, max_output_bytes=mb)
                if execution_mode == "IN_PROCESS":
                    rec = meter_in_process(
                        call_fn,
                        budget,
                        episode_id=ep_id,
                        category=cat,
                        expected_output=None if is_unid else target,
                        is_unidentifiable=is_unid,
                        seed=int(sd),
                    )
                else:
                    assert runner is not None
                    rec = runner.run_callable(
                        call_fn,
                        budget,
                        episode_id=ep_id,
                        category=cat,
                        expected_output=None if is_unid else target,
                        is_unidentifiable=is_unid,
                        seed=int(sd),
                    )
                ledger.record(rec)

    summary = ledger.assert_conservation()
    cat_rows: List[Dict[str, Any]] = []
    for cat in categories:
        if cat not in summary["by_category"]:
            continue
        c_agg = summary["by_category"][cat]
        oc = c_agg["outcome_counts"]
        is_unid = cat in unid_cats
        n = c_agg["total_episodes"]
        ok = oc["UNIDENTIFIABLE_ABSTAIN"] if is_unid else oc["CORRECT"]
        wr = oc["UNIDENTIFIABLE_WRONG"] if is_unid else oc["WRONG"]
        ab = oc["UNIDENTIFIABLE_ABSTAIN"] if is_unid else oc["ABSTAIN_SOLVABLE"]
        cat_rows.append({
            "category": cat,
            "is_unidentifiable": is_unid,
            "total_episodes": n,
            "correct": ok,
            "wrong": wr,
            "abstain": ab,
            "exceptions": c_agg["exceptions"],
            "hard_kills": c_agg["hard_kills"],
            "acc_pct": round(100.0 * ok / max(1, n), 2),
            "total_measured_cpu_ms": c_agg["total_measured_cpu_ms"],
            "mean_measured_cpu_ms": c_agg["mean_measured_cpu_ms"],
            "mean_wall_ms": c_agg["mean_wall_ms"],
            "strict_cpu_overruns": c_agg["strict_cpu_overruns"],
            "tolerance_cpu_overruns": c_agg["tolerance_cpu_overruns"],
            "max_cpu_overrun_ms": c_agg["max_cpu_overrun_ms"],
            "strict_wall_overruns": c_agg["strict_wall_overruns"],
            "tolerance_wall_overruns": c_agg["tolerance_wall_overruns"],
            "max_wall_overrun_ms": c_agg["max_wall_overrun_ms"],
            "output_byte_overruns": c_agg["output_byte_overruns"],
            "max_peak_rss_mb": c_agg["max_peak_rss_mb"],
        })
    return summary, cat_rows, ledger
