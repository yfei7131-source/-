"""PROJECT Ω / Gen-21-R3-IC01-D (A03): Lossless Read-Only Compatibility Adapter for A02 v1.1 Metering.

Strictly implements D01 requirements against locked A02 commit `3af4d9027465843081bcf205e14ac95c87e32b86`
(`omega_metering_r3_v1.1`):
- Zero modification to frozen `55dd9ad:rounds/gen21-r3/validation/src/audit_a02_metering.py`.
- Zero modification to historical `rounds/gen21-r3/validation/ic01_b/*`.
- Zero modification to locked A02 `resource_meter_r3.py`.
- Rigid anti-falsification & v1.1 schema invariants:
  1. Never disables/weakens A02 CPU watchdog (`max_cpu_ms` passed verbatim; `watchdog_headroom_ms == 0.0`;
     `live_control_basis == "COMBINED_CPU_NS"` in `SUBPROCESS_ISOLATED`).
  2. Never hides `parent_monitor_cpu_ns` (subprocess `ext_cpu_ms == combined_cpu_ns / 1_000_000.0`).
  3. Exact 1x execution per `run_measured()` call; never double-counts parent `RUSAGE_CHILDREN`.
  4. Exact `int ns -> float64 ms` via `ns / 1_000_000.0` (zero intermediate rounding).
  5. Fail-closed exact integer conservation (`0 ns` tolerance) across BOTH modes, strict `None` vs missing
     distinction, strict exact-`int` check (rejecting `bool`, `float`, negative ints).
  6. Validates all v1.1 additive fields (`combined_cpu_overrun_ns`, `live_control_basis`, `cgroup_v2_used`,
     `cgroup_cpu_stat_usage_ns`, `child_pre_cgroup_cpu_ns`, `cgroup_procs_remaining_after_cleanup`,
     `trigger_observed_child/parent/combined/wall_ns`) without ever confusing legacy child-only
     `last_observed_watchdog_cpu_ns` with combined trigger telemetry.
  7. M1 backed 100% by A02 `evaluate_suite_full_population` / `FullPopulationLedger`; M4 has ZERO
     adapter `kill/killpg/waitpid`; M8 keeps `enforce_output_cap=False`.
"""

from __future__ import annotations

import hashlib
import importlib.util
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

_REQUIRED_RECORD_INT_FIELDS: Tuple[str, ...] = (
    "measured_cpu_ns",
    "child_utime_ns",
    "child_stime_ns",
    "direct_child_cpu_ns",
    "descendants_cpu_ns",
    "parent_monitor_cpu_ns",
    "combined_cpu_ns",
    "measured_wall_ns",
    "cpu_overrun_ns",
    "combined_cpu_overrun_ns",
    "wall_overrun_ns",
    "termination_latency_ns",
    "output_bytes_len",
    "raw_output_bytes_len",
    "peak_rss_bytes",
    "reaped_process_count",
    "cgroup_procs_remaining_after_cleanup",
)

_REQUIRED_RECORD_BOOL_FIELDS: Tuple[str, ...] = (
    "cpu_is_estimated",
    "hard_killed",
    "strict_cpu_overrun",
    "tolerance_cpu_overrun",
    "combined_strict_cpu_overrun",
    "combined_tolerance_cpu_overrun",
    "strict_wall_overrun",
    "tolerance_wall_overrun",
    "output_byte_overrun",
    "rlimit_as_applied",
    "cgroup_v2_used",
    "signal_sent",
    "output_truncated",
)

_REQUIRED_RECORD_STR_FIELDS: Tuple[str, ...] = (
    "episode_id",
    "category",
    "execution_mode",
    "task_domain",
    "outcome_class",
    "output",
    "channel",
    "cpu_measurement_source",
    "termination_reason",
    "live_control_basis",
)

_OPTIONAL_NONNEG_INT_FIELDS: Tuple[str, ...] = (
    "child_pre_task_cpu_ns",
    "child_self_clock_cpu_ns",
    "last_observed_watchdog_cpu_ns",
    "cgroup_cpu_stat_usage_ns",
    "child_pre_cgroup_cpu_ns",
    "trigger_observed_child_cpu_ns",
    "trigger_observed_parent_cpu_ns",
    "trigger_observed_combined_cpu_ns",
    "trigger_observed_wall_ns",
)


class AdapterSemanticGapError(RuntimeError):
    """Fail-closed error raised whenever an A02 v1.1 record or summary violates lossless contract invariants."""


@dataclass
class _SubprocessMeteredEnvelope:
    """Internal typed marker returned by CompatIsolatedSubprocessExecutor to prevent double-metering."""

    record: Any
    projected: Dict[str, Any]
    adapter_projection_overhead_ns: int


def _require_field(rec: Any, name: str, expected_type: type, *, non_negative: bool = False) -> Any:
    if not hasattr(rec, name):
        raise AdapterSemanticGapError(f"Missing required A02 v1.1 record field: {name!r}")
    val = getattr(rec, name)
    if expected_type is int and (type(val) is not int):
        raise AdapterSemanticGapError(f"Field {name!r} expected exact int, got {type(val).__name__}: {val!r}")
    if expected_type is int and non_negative and val < 0:
        raise AdapterSemanticGapError(f"Field {name!r} expected non-negative int, got {val!r}")
    if expected_type is bool and (type(val) is not bool):
        raise AdapterSemanticGapError(f"Field {name!r} expected exact bool, got {type(val).__name__}: {val!r}")
    if expected_type is str and (type(val) is not str):
        raise AdapterSemanticGapError(f"Field {name!r} expected exact str, got {type(val).__name__}: {val!r}")
    return val


def _require_optional_nonneg_int(rec: Any, name: str) -> Optional[int]:
    """Strictly distinguish missing field (raises) from explicit `None` vs exact non-negative `int`."""
    if not hasattr(rec, name):
        raise AdapterSemanticGapError(f"Missing required A02 v1.1 optional-int attribute: {name!r}")
    val = getattr(rec, name)
    if val is None:
        return None
    if type(val) is not int or val < 0:
        raise AdapterSemanticGapError(
            f"Field {name!r} expected None or non-negative exact int, got {type(val).__name__}: {val!r}"
        )
    return val


def validate_v11_record_dict(d: Dict[str, Any]) -> List[str]:
    """Fail-closed exact v1.1 schema + 0-ns conservation audit on a serialized record dict.

    Returns an empty list on 100% conformance, or a list of exact failure strings.
    """
    errs: List[str] = []
    ep_id = d.get("episode_id", "<missing>")

    for f in _REQUIRED_RECORD_INT_FIELDS:
        if f not in d:
            errs.append(f"{ep_id}: missing required int key {f!r}")
        elif type(d[f]) is not int or d[f] < 0:
            errs.append(f"{ep_id}: key {f!r} expected non-negative exact int, got {type(d[f]).__name__}={d[f]!r}")
    for f in _REQUIRED_RECORD_BOOL_FIELDS:
        if f not in d:
            errs.append(f"{ep_id}: missing required bool key {f!r}")
        elif type(d[f]) is not bool:
            errs.append(f"{ep_id}: key {f!r} expected exact bool, got {type(d[f]).__name__}={d[f]!r}")
    for f in _REQUIRED_RECORD_STR_FIELDS:
        if f not in d:
            errs.append(f"{ep_id}: missing required str key {f!r}")
        elif type(d[f]) is not str:
            errs.append(f"{ep_id}: key {f!r} expected exact str, got {type(d[f]).__name__}={d[f]!r}")
    for f in _OPTIONAL_NONNEG_INT_FIELDS:
        if f not in d:
            errs.append(f"{ep_id}: missing required optional-int key {f!r}")
        else:
            v = d[f]
            if v is not None and (type(v) is not int or v < 0):
                errs.append(f"{ep_id}: key {f!r} expected None or non-neg exact int, got {type(v).__name__}={v!r}")

    if errs:
        return errs

    if d["cpu_is_estimated"] is not False:
        errs.append(f"{ep_id}: cpu_is_estimated must be False")

    mode = d["execution_mode"]
    if mode not in ("IN_PROCESS", "SUBPROCESS_ISOLATED"):
        errs.append(f"{ep_id}: invalid execution_mode={mode!r}")
        return errs

    if d["combined_cpu_ns"] != d["measured_cpu_ns"] + d["parent_monitor_cpu_ns"]:
        errs.append(
            f"{ep_id}: combined({d['combined_cpu_ns']}) != measured({d['measured_cpu_ns']}) + pmon({d['parent_monitor_cpu_ns']})"
        )

    if mode == "IN_PROCESS":
        if d["direct_child_cpu_ns"] != 0:
            errs.append(f"{ep_id}: IN_PROCESS direct_child_cpu_ns={d['direct_child_cpu_ns']} != 0")
        if d["parent_monitor_cpu_ns"] != 0:
            errs.append(f"{ep_id}: IN_PROCESS parent_monitor_cpu_ns={d['parent_monitor_cpu_ns']} != 0")
        if d["cgroup_v2_used"] is not False:
            errs.append(f"{ep_id}: IN_PROCESS cgroup_v2_used must be False")
        if d["cgroup_procs_remaining_after_cleanup"] != 0:
            errs.append(f"{ep_id}: IN_PROCESS cgroup_procs_remaining_after_cleanup != 0")
        if d["live_control_basis"] != "IN_PROCESS_EXTERNAL_CLOCK":
            errs.append(f"{ep_id}: IN_PROCESS unexpected live_control_basis={d['live_control_basis']!r}")
        self_clk = d["child_self_clock_cpu_ns"]
        if type(self_clk) is not int or self_clk < 0:
            errs.append(f"{ep_id}: IN_PROCESS child_self_clock_cpu_ns must be non-neg exact int, got {self_clk!r}")
        elif d["measured_cpu_ns"] != self_clk + d["descendants_cpu_ns"]:
            errs.append(
                f"{ep_id}: IN_PROCESS measured({d['measured_cpu_ns']}) != self_clk({self_clk}) + desc({d['descendants_cpu_ns']})"
            )
    else:
        if d["measured_cpu_ns"] != d["direct_child_cpu_ns"] + d["descendants_cpu_ns"]:
            errs.append(
                f"{ep_id}: SUBPROCESS measured({d['measured_cpu_ns']}) != direct({d['direct_child_cpu_ns']}) + desc({d['descendants_cpu_ns']})"
            )
        if d["measured_cpu_ns"] != d["child_utime_ns"] + d["child_stime_ns"]:
            errs.append(
                f"{ep_id}: SUBPROCESS measured({d['measured_cpu_ns']}) != utime({d['child_utime_ns']}) + stime({d['child_stime_ns']})"
            )
        if d["cgroup_v2_used"] is not True:
            errs.append(f"{ep_id}: SUBPROCESS cgroup_v2_used must be True")
        if d["live_control_basis"] != "COMBINED_CPU_NS":
            errs.append(f"{ep_id}: SUBPROCESS expected live_control_basis='COMBINED_CPU_NS', got {d['live_control_basis']!r}")
        if d["cgroup_cpu_stat_usage_ns"] is None:
            errs.append(f"{ep_id}: SUBPROCESS cgroup_cpu_stat_usage_ns must not be None")
        if d["termination_reason"] in ("WATCHDOG_CPU_LIMIT", "WATCHDOG_WALL_LIMIT"):
            for tf in (
                "trigger_observed_child_cpu_ns",
                "trigger_observed_parent_cpu_ns",
                "trigger_observed_combined_cpu_ns",
                "trigger_observed_wall_ns",
            ):
                if d[tf] is None:
                    errs.append(f"{ep_id}: watchdog kill missing {tf}")
            if (
                d["trigger_observed_child_cpu_ns"] is not None
                and d["trigger_observed_parent_cpu_ns"] is not None
                and d["trigger_observed_combined_cpu_ns"] is not None
                and d["trigger_observed_combined_cpu_ns"]
                != d["trigger_observed_child_cpu_ns"] + d["trigger_observed_parent_cpu_ns"]
            ):
                errs.append(f"{ep_id}: trigger_observed_combined != trigger_child + trigger_parent")

    # Two-tier CPU and wall overrun exact integer checks
    b_cpu = d.get("budget_cpu_ms")
    if b_cpu is not None:
        b_ns = int(round(float(b_cpu) * 1_000_000.0))
        t_ns = int(round((float(b_cpu) + float(d["cpu_tolerance_ms"])) * 1_000_000.0))
        if d["strict_cpu_overrun"] != (d["measured_cpu_ns"] > b_ns):
            errs.append(f"{ep_id}: strict_cpu_overrun formula mismatch")
        if d["tolerance_cpu_overrun"] != (d["measured_cpu_ns"] > t_ns):
            errs.append(f"{ep_id}: tolerance_cpu_overrun formula mismatch")
        if d["cpu_overrun_ns"] != max(0, d["measured_cpu_ns"] - b_ns):
            errs.append(f"{ep_id}: cpu_overrun_ns formula mismatch")
        if d["combined_strict_cpu_overrun"] != (d["combined_cpu_ns"] > b_ns):
            errs.append(f"{ep_id}: combined_strict_cpu_overrun formula mismatch")
        if d["combined_tolerance_cpu_overrun"] != (d["combined_cpu_ns"] > t_ns):
            errs.append(f"{ep_id}: combined_tolerance_cpu_overrun formula mismatch")
        if d["combined_cpu_overrun_ns"] != max(0, d["combined_cpu_ns"] - b_ns):
            errs.append(f"{ep_id}: combined_cpu_overrun_ns formula mismatch")

    b_wall = d.get("budget_wall_ms")
    if b_wall is not None:
        bw_ns = int(round(float(b_wall) * 1_000_000.0))
        tw_ns = int(round((float(b_wall) + float(d["wall_tolerance_ms"])) * 1_000_000.0))
        if d["strict_wall_overrun"] != (d["measured_wall_ns"] > bw_ns):
            errs.append(f"{ep_id}: strict_wall_overrun formula mismatch")
        if d["tolerance_wall_overrun"] != (d["measured_wall_ns"] > tw_ns):
            errs.append(f"{ep_id}: tolerance_wall_overrun formula mismatch")
        if d["wall_overrun_ns"] != max(0, d["measured_wall_ns"] - bw_ns):
            errs.append(f"{ep_id}: wall_overrun_ns formula mismatch")

    if d["output_byte_overrun"] != (d["output_bytes_len"] > d["budget_output_bytes"]):
        errs.append(f"{ep_id}: output_byte_overrun formula mismatch")

    return errs


def validate_and_project_record(rec: Any, rm: Optional[Any] = None) -> Tuple[Dict[str, Any], int]:
    """Losslessly validate and project an A02 v1.1 `MeteredEpisodeRecord` to the A03 frozen-validator dict schema."""
    t0_ns = time.perf_counter_ns()

    for f in _REQUIRED_RECORD_INT_FIELDS:
        _require_field(rec, f, int, non_negative=True)
    for f in _REQUIRED_RECORD_BOOL_FIELDS:
        _require_field(rec, f, bool)
    for f in _REQUIRED_RECORD_STR_FIELDS:
        _require_field(rec, f, str)
    for f in _OPTIONAL_NONNEG_INT_FIELDS:
        _require_optional_nonneg_int(rec, f)

    if rm is not None and hasattr(rm, "validate_record_conservation"):
        rm.validate_record_conservation(rec)

    a02_full_dict = rec.to_dict()
    errs = validate_v11_record_dict(a02_full_dict)
    if errs:
        raise AdapterSemanticGapError(f"A02 v1.1 record contract violation: {errs}")

    exec_mode = rec.execution_mode
    if exec_mode == "IN_PROCESS":
        ext_cpu_ns = rec.measured_cpu_ns
        strict_cpu_over = rec.strict_cpu_overrun
        tol_cpu_over = rec.tolerance_cpu_overrun
        cpu_over_ns = rec.cpu_overrun_ns
    else:
        # Honest combined CPU projection (never hides parent_monitor_cpu_ns; zero early rounding)
        ext_cpu_ns = rec.combined_cpu_ns
        strict_cpu_over = rec.combined_strict_cpu_overrun
        tol_cpu_over = rec.combined_tolerance_cpu_overrun
        cpu_over_ns = rec.combined_cpu_overrun_ns

    raw_result: Dict[str, Any] = {
        "worker_cpu_ms": rec.measured_cpu_ns / 1_000_000.0,
        "child_cpu_ms": rec.measured_cpu_ns / 1_000_000.0,
        "direct_child_cpu_ms": rec.direct_child_cpu_ns / 1_000_000.0,
        "descendants_cpu_ms": rec.descendants_cpu_ns / 1_000_000.0,
        "parent_monitor_cpu_ms": rec.parent_monitor_cpu_ns / 1_000_000.0,
        "combined_cpu_ms": rec.combined_cpu_ns / 1_000_000.0,
        "child_strict_cpu_overrun": rec.strict_cpu_overrun,
        "child_tolerance_cpu_overrun": rec.tolerance_cpu_overrun,
        "combined_strict_cpu_overrun": rec.combined_strict_cpu_overrun,
        "combined_tolerance_cpu_overrun": rec.combined_tolerance_cpu_overrun,
        "combined_cpu_overrun_ns": rec.combined_cpu_overrun_ns,
        "combined_cpu_overrun_ms": rec.combined_cpu_overrun_ns / 1_000_000.0,
        "cpu_accounting_source": rec.cpu_measurement_source,
        "cpu_is_estimated": rec.cpu_is_estimated,
        "execution_mode": rec.execution_mode,
        "live_control_basis": rec.live_control_basis,
        "cgroup_v2_used": rec.cgroup_v2_used,
        "cgroup_cpu_stat_usage_ns": rec.cgroup_cpu_stat_usage_ns,
        "child_pre_cgroup_cpu_ns": rec.child_pre_cgroup_cpu_ns,
        "cgroup_procs_remaining_after_cleanup": rec.cgroup_procs_remaining_after_cleanup,
        # Strictly preserve legacy child-only watchdog max separate from v1.1 trigger snapshot
        "last_observed_watchdog_cpu_ns": rec.last_observed_watchdog_cpu_ns,
        "trigger_observed_child_cpu_ns": rec.trigger_observed_child_cpu_ns,
        "trigger_observed_parent_cpu_ns": rec.trigger_observed_parent_cpu_ns,
        "trigger_observed_combined_cpu_ns": rec.trigger_observed_combined_cpu_ns,
        "trigger_observed_wall_ns": rec.trigger_observed_wall_ns,
        "outcome_class": rec.outcome_class,
        "termination_reason": rec.termination_reason,
        "exit_code": rec.exit_code,
        "termination_signal": rec.termination_signal,
        "signal_sent": rec.signal_sent,
        "signal_sent_num": rec.signal_sent_num,
        "termination_latency_ms": rec.termination_latency_ns / 1_000_000.0,
        "reaped_process_count": rec.reaped_process_count,
        "peak_rss_bytes": rec.peak_rss_bytes,
        "rlimit_as_bytes": rec.rlimit_as_bytes,
        "rlimit_as_applied": rec.rlimit_as_applied,
        "exception_type": rec.exception_type,
        "exception_message": rec.exception_message,
        "a02_record": a02_full_dict,
    }

    projected: Dict[str, Any] = {
        "episode_id": rec.episode_id,
        "output": rec.output,
        "channel": rec.channel,
        "ext_cpu_ms": ext_cpu_ns / 1_000_000.0,
        "ext_wall_ms": rec.measured_wall_ns / 1_000_000.0,
        "strict_cpu_overrun": strict_cpu_over,
        "tol_cpu_overrun": tol_cpu_over,
        "cpu_overrun_ms": cpu_over_ns / 1_000_000.0,
        "strict_wall_overrun": rec.strict_wall_overrun,
        "tol_wall_overrun": rec.tolerance_wall_overrun,
        "wall_overrun_ms": rec.wall_overrun_ns / 1_000_000.0,
        "output_bytes_len": rec.output_bytes_len,
        "output_byte_overrun": rec.output_byte_overrun,
        "hard_killed": rec.hard_killed,
        "exception_raised": rec.exception_type is not None,
        "termination_wall_ms": rec.measured_wall_ns / 1_000_000.0,
        "worker_cpu_ms": rec.measured_cpu_ns / 1_000_000.0,
        "child_cpu_ms": rec.measured_cpu_ns / 1_000_000.0,
        "parent_monitor_cpu_ms": rec.parent_monitor_cpu_ns / 1_000_000.0,
        "combined_cpu_ms": rec.combined_cpu_ns / 1_000_000.0,
        "raw_result": raw_result,
    }

    overhead_ns = max(0, time.perf_counter_ns() - t0_ns)
    return projected, overhead_ns


class _ActiveRunMeasuredSlot(threading.local):
    def __init__(self) -> None:
        super().__init__()
        self.depth: int = 0
        self.captured_envelope: Optional[_SubprocessMeteredEnvelope] = None


_RUN_SLOT = _ActiveRunMeasuredSlot()


class IC01DA02CompatAdapter:
    """Drop-in runtime replacement for `audit_a02_metering.A02MeteringAdapter` bound strictly to A02 v1.1."""

    last_instance: Optional["IC01DA02CompatAdapter"] = None

    def __init__(self, a02_root: Path, module_hint: Optional[str] = None):
        self.a02_root = Path(a02_root).resolve()
        self.metering_dir = self.a02_root / "rounds" / "gen21-r3" / "metering"
        if not self.metering_dir.is_dir():
            raise FileNotFoundError(f"A02 metering directory not found at {self.metering_dir}")

        src_file = self.metering_dir / "src" / "resource_meter_r3.py"
        if module_hint:
            cand = Path(module_hint)
            if not cand.is_absolute():
                cand = self.metering_dir / cand
            if cand.is_file():
                src_file = cand
        if not src_file.is_file():
            raise FileNotFoundError(f"A02 production metering source not found at {src_file}")

        src_dir_str = str(src_file.parent)
        if src_dir_str not in sys.path:
            sys.path.insert(0, src_dir_str)

        mod_name = "a02_v11_resource_meter_r3"
        spec = importlib.util.spec_from_file_location(mod_name, str(src_file))
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load module spec for {src_file}")
        rm = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = rm
        spec.loader.exec_module(rm)

        if getattr(rm, "INTERFACE_VERSION", None) != "omega_metering_r3_v1.1":
            raise AdapterSemanticGapError(
                f"Expected A02 INTERFACE_VERSION='omega_metering_r3_v1.1', got {getattr(rm, 'INTERFACE_VERSION', None)!r}"
            )

        self.rm = rm
        self.interface_version = str(rm.INTERFACE_VERSION)
        self.resource_meter_file = str(src_file)
        self.resource_meter_sha256 = hashlib.sha256(src_file.read_bytes()).hexdigest()
        self.loaded_files: List[str] = [str(src_file.relative_to(self.a02_root))]

        self._ep_seq: int = 0
        self.sidecar_records: List[Dict[str, Any]] = []
        self.m1_ledger_sidecars: List[Dict[str, Any]] = []
        self.runner_init_records: List[Dict[str, Any]] = []
        self.total_adapter_projection_overhead_ns: int = 0

        # Bind exact A02 v1.1 production symbols (fail-closed if missing)
        self.EpisodeBudgetSpec = rm.EpisodeBudgetSpec
        self.enforce_output_byte_budget = rm.enforce_output_byte_budget
        self.read_os_memory_bytes = rm.read_proc_self_memory_bytes
        self.ledger_cls = rm.FullPopulationLedger
        self.aggregate_fn = rm.aggregate_records
        self.validate_record_conservation = rm.validate_record_conservation

        adapter_ref = self

        class _CompatExternalEpisodeMeter:
            @staticmethod
            def run_measured(solve_fn: Callable[[], Any], budget: Any) -> Dict[str, Any]:
                return adapter_ref.run_measured(solve_fn, budget)

        class _CompatIsolatedSubprocessExecutor:
            def __init__(self, worker_init_fn: Callable[[], Any], rlimit_as_mb: int = 384) -> None:
                if type(rlimit_as_mb) is not int or rlimit_as_mb <= 0:
                    raise AdapterSemanticGapError(f"rlimit_as_mb must be positive int, got {rlimit_as_mb!r}")
                self._rlimit_as_mb = rlimit_as_mb
                self._solver = worker_init_fn()
                self._runner = rm.SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")
                adapter_ref.runner_init_records.append({
                    "delegation_method": self._runner.delegation_method,
                    "cgroup_root": self._runner.cgroup_root,
                    "delegation_bootstrap_wall_ns": self._runner.delegation_bootstrap_wall_ns,
                    "delegation_bootstrap_cpu_ns": self._runner.delegation_bootstrap_cpu_ns,
                    "live_control_basis": self._runner.live_control_basis,
                })
                self._closed = False

            def _build_subproc_budget(self, budget: Any) -> Any:
                return rm.EpisodeBudgetSpec(
                    max_cpu_ms=budget.max_cpu_ms,
                    max_wall_ms=budget.max_wall_ms,
                    max_output_bytes=budget.max_output_bytes,
                    cpu_tolerance_ms=budget.cpu_tolerance_ms,
                    wall_tolerance_ms=budget.wall_tolerance_ms,
                    rlimit_as_mb=self._rlimit_as_mb,
                    watchdog_headroom_ms=0.0,  # Hard lock: NEVER non-zero headroom
                )

            def execute_episode(self, prompt: str, budget: Any) -> Any:
                if self._closed:
                    raise RuntimeError("CompatIsolatedSubprocessExecutor already closed")
                sub_budget = self._build_subproc_budget(budget)
                ep_id = adapter_ref._next_episode_id("subproc")
                rec = self._runner.run_callable(
                    lambda p=prompt, mb=sub_budget.max_output_bytes: self._solver.solve_episode(p, mb),
                    sub_budget,
                    episode_id=ep_id,
                    category="ic01_d_subprocess_episode",
                    enforce_output_cap=False,  # Contract M8 lock: zero adapter truncation
                )
                proj, ov_ns = validate_and_project_record(rec, rm=adapter_ref.rm)
                adapter_ref._record_sidecar("SUBPROCESS_ISOLATED", rec, proj, ov_ns)
                env = _SubprocessMeteredEnvelope(record=rec, projected=proj, adapter_projection_overhead_ns=ov_ns)
                if _RUN_SLOT.depth > 0:
                    _RUN_SLOT.captured_envelope = env
                    return env
                return proj

            def execute_noncooperative_probe(
                self,
                probe_name: str,
                wall_budget_ms: float,
                cpu_budget_ms: Optional[float] = None,
            ) -> Dict[str, Any]:
                if self._closed:
                    raise RuntimeError("CompatIsolatedSubprocessExecutor already closed")
                sub_budget = rm.EpisodeBudgetSpec(
                    max_cpu_ms=cpu_budget_ms,
                    max_wall_ms=wall_budget_ms,
                    max_output_bytes=64,
                    cpu_tolerance_ms=0.20,
                    wall_tolerance_ms=0.50,
                    rlimit_as_mb=self._rlimit_as_mb,
                    watchdog_headroom_ms=0.0,
                )
                ep_id = adapter_ref._next_episode_id("noncoop")
                rec = self._runner.run_noncooperative_probe(
                    probe_name,
                    sub_budget,
                    episode_id=ep_id,
                    category="ic01_d_noncooperative_probe",
                )
                proj, ov_ns = validate_and_project_record(rec, rm=adapter_ref.rm)
                adapter_ref._record_sidecar("SUBPROCESS_NONCOOP_PROBE", rec, proj, ov_ns)
                return proj

            def close(self) -> None:
                # Contract M4 lock: idempotent state mark ONLY; NEVER calls os.kill/os.killpg/waitpid
                self._closed = True

        self.ExternalEpisodeMeter = _CompatExternalEpisodeMeter
        self.IsolatedSubprocessExecutor = _CompatIsolatedSubprocessExecutor
        self.eval_unified_external = self._eval_unified_external_compat
        IC01DA02CompatAdapter.last_instance = self

    def _next_episode_id(self, prefix: str) -> str:
        self._ep_seq += 1
        return f"ic01d_{prefix}_{self._ep_seq:06d}"

    def _record_sidecar(self, path_tag: str, rec: Any, proj: Dict[str, Any], overhead_ns: int) -> None:
        self.total_adapter_projection_overhead_ns += overhead_ns
        self.sidecar_records.append({
            "adapter_path": path_tag,
            "adapter_projection_overhead_ns": overhead_ns,
            "projected_ext_cpu_ms": proj["ext_cpu_ms"],
            "projected_ext_wall_ms": proj["ext_wall_ms"],
            "projected_strict_cpu_overrun": proj["strict_cpu_overrun"],
            "projected_tol_cpu_overrun": proj["tol_cpu_overrun"],
            "a02_record": rec.to_dict(),
        })

    def make_budget(
        self,
        max_cpu_ms: Optional[float],
        max_wall_ms: Optional[float],
        max_output_bytes: int = 64,
        cpu_tolerance_ms: float = 0.20,
        wall_tolerance_ms: float = 0.50,
    ) -> Any:
        return self.rm.EpisodeBudgetSpec(
            max_cpu_ms=max_cpu_ms,
            max_wall_ms=max_wall_ms,
            max_output_bytes=max_output_bytes,
            cpu_tolerance_ms=cpu_tolerance_ms,
            wall_tolerance_ms=wall_tolerance_ms,
            rlimit_as_mb=384,
            watchdog_headroom_ms=0.0,
        )

    def make_executor(self, worker_init_fn: Callable[[], Any], rlimit_as_mb: int = 384) -> Any:
        return self.IsolatedSubprocessExecutor(worker_init_fn, rlimit_as_mb=rlimit_as_mb)

    def run_measured(self, fn: Callable[[], Any], budget: Any) -> Dict[str, Any]:
        """Execute `fn()` EXACTLY ONCE and return lossless projected A02 v1.1 measurement without double-counting."""
        prev_env = _RUN_SLOT.captured_envelope
        _RUN_SLOT.captured_envelope = None
        _RUN_SLOT.depth += 1
        ep_id = self._next_episode_id("inproc")

        def _invoke_once() -> Any:
            res = fn()
            if isinstance(res, _SubprocessMeteredEnvelope):
                return {"output": res.record.output, "channel": res.record.channel}
            return res

        try:
            outer_rec = self.rm.meter_in_process(
                _invoke_once,
                budget,
                episode_id=ep_id,
                category="ic01_d_run_measured",
                enforce_output_cap=False,
            )
            captured = _RUN_SLOT.captured_envelope
        finally:
            _RUN_SLOT.depth -= 1
            _RUN_SLOT.captured_envelope = prev_env

        if captured is not None:
            return captured.projected

        proj, ov_ns = validate_and_project_record(outer_rec, rm=self.rm)
        self._record_sidecar("IN_PROCESS", outer_rec, proj, ov_ns)
        return proj

    def _eval_unified_external_compat(
        self,
        model_factory: Callable[[], Any],
        suites_by_seed: Dict[int, Dict[str, List[Tuple[str, str, str]]]],
        seeds: Sequence[int],
        categories: Sequence[str],
        budget: Any,
        learn_calib_cpu_ms: float = 0.0,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Lossless 3-tuple -> 2-tuple projection directly backed by A02 v1.1 `evaluate_suite_full_population`."""
        summary, a02_cat_rows, ledger = self.rm.evaluate_suite_full_population(
            model_factory,
            suites_by_seed,
            seeds,
            categories,
            budget,
            learn_calib_cpu_ms=float(learn_calib_cpu_ms),
            execution_mode="IN_PROCESS",
            run_label="ic01_d_m1_eval_unified_external",
        )

        cc = summary.get("conservation_check")
        if not isinstance(cc, dict) or cc.get("all_conserved") is not True:
            raise AdapterSemanticGapError(f"A02 FullPopulationLedger conservation failed: {cc!r}")
        g = summary.get("global_all_episodes")
        if not isinstance(g, dict):
            raise AdapterSemanticGapError("A02 summary missing global_all_episodes")
        if g.get("any_estimated_cpu") is not False:
            raise AdapterSemanticGapError("A02 summary reported any_estimated_cpu != False")

        t0_ns = time.perf_counter_ns()
        ov: Dict[str, Any] = {
            **g,
            "total_all_episodes": g["total_episodes"],
            "total": g["total_episodes"],
            "tol_cpu_overruns": g["tolerance_cpu_overruns"],
            "tol_wall_overruns": g["tolerance_wall_overruns"],
            "max_cpu_overrun_ms": g["max_cpu_overrun_ns"] / 1_000_000.0,
            "max_wall_overrun_ms": g["max_wall_overrun_ns"] / 1_000_000.0,
            "total_ext_cpu_ms": g["total_measured_cpu_ns"] / 1_000_000.0,
            "total_ext_wall_ms": g["total_wall_ns"] / 1_000_000.0,
            "conservation_check": cc,
            "solvable_accuracy_view": summary.get("solvable_accuracy_view"),
            "unidentifiable_abstention_view": summary.get("unidentifiable_abstention_view"),
        }

        by_cat = summary.get("by_category", {})
        cat_rows: List[Dict[str, Any]] = []
        for row in a02_cat_rows:
            cat_name = row["category"]
            if cat_name not in by_cat:
                raise AdapterSemanticGapError(f"Category {cat_name!r} missing from A02 summary['by_category']")
            c_agg = by_cat[cat_name]
            n_ep = c_agg["total_episodes"]
            cat_rows.append({
                **row,
                "total": n_ep,
                "mean_ext_cpu_ms": (c_agg["total_measured_cpu_ns"] / max(1, n_ep)) / 1_000_000.0,
                "mean_ext_wall_ms": (c_agg["total_wall_ns"] / max(1, n_ep)) / 1_000_000.0,
                "tol_cpu_overruns": row["tolerance_cpu_overruns"],
                "tol_wall_overruns": row["tolerance_wall_overruns"],
                "max_cpu_overrun_ms": c_agg["max_cpu_overrun_ns"] / 1_000_000.0,
                "max_wall_overrun_ms": c_agg["max_wall_overrun_ns"] / 1_000_000.0,
            })

        ov_ns = max(0, time.perf_counter_ns() - t0_ns)
        self.total_adapter_projection_overhead_ns += ov_ns
        self.m1_ledger_sidecars.append({
            "adapter_projection_overhead_ns": ov_ns,
            "summary": summary,
            "a02_cat_rows": a02_cat_rows,
            "episode_rows": ledger.to_episode_rows(),
        })
        return ov, cat_rows
