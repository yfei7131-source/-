"""PROJECT Ω / Gen-21-R3-IC01-B (A03): Lossless Read-Only Compatibility Adapter for A02 Metering.

Strictly implements `IC01_INTERFACE_CONTRACT.md` (5ee825a8...) and `IC01_B_CONTRACT_ADDENDUM.md` (7994c577...):
- Zero modification to frozen `55dd9ad:rounds/gen21-r3/validation/src/audit_a02_metering.py`.
- Zero modification to locked `eb5bf8b:rounds/gen21-r3/metering/src/resource_meter_r3.py`.
- Rigid anti-falsification invariants:
  1. Never disables or weakens A02 CPU watchdog (`max_cpu_ms` passed verbatim; `watchdog_headroom_ms == 0.0`).
  2. Never hides `parent_monitor_cpu_ns` (subprocess `ext_cpu_ms` == `combined_cpu_ns / 1_000_000.0`).
  3. Exact 1x execution per `run_measured()` call; never double-counts parent `RUSAGE_CHILDREN` on subprocess records.
  4. Exact `int ns -> float64 ms` via `ns / 1_000_000.0` (zero intermediate rounding).
  5. Fail-closed on missing required fields, type mismatch, `cpu_is_estimated == True`, or ledger conservation failure.
  6. M1 uses A02 `evaluate_suite_full_population` / `FullPopulationLedger` directly (no manual re-aggregation);
     M4 performs ZERO adapter-side `os.kill`/`os.killpg`/`waitpid`;
     M8 keeps `enforce_output_cap=False` (no adapter-side output truncation).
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

_REQUIRED_RECORD_INT_FIELDS = (
    "measured_cpu_ns",
    "direct_child_cpu_ns",
    "descendants_cpu_ns",
    "parent_monitor_cpu_ns",
    "combined_cpu_ns",
    "measured_wall_ns",
    "cpu_overrun_ns",
    "wall_overrun_ns",
    "termination_latency_ns",
    "output_bytes_len",
    "raw_output_bytes_len",
    "peak_rss_bytes",
    "reaped_process_count",
)

_REQUIRED_RECORD_BOOL_FIELDS = (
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
)

_REQUIRED_RECORD_STR_FIELDS = (
    "episode_id",
    "category",
    "execution_mode",
    "task_domain",
    "outcome_class",
    "output",
    "channel",
    "cpu_measurement_source",
    "termination_reason",
)


class AdapterSemanticGapError(RuntimeError):
    """Fail-closed error raised whenever an A02 record or summary violates lossless contract invariants."""


@dataclass
class _SubprocessMeteredEnvelope:
    """Internal typed marker returned by CompatIsolatedSubprocessExecutor to prevent double-metering."""

    record: Any
    projected: Dict[str, Any]
    adapter_projection_overhead_ns: int


def _require_field(rec: Any, name: str, expected_type: type, *, non_negative: bool = False) -> Any:
    if not hasattr(rec, name):
        raise AdapterSemanticGapError(f"Missing required A02 record field: {name!r}")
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


def validate_and_project_record(rec: Any) -> Tuple[Dict[str, Any], int]:
    """Losslessly project an A02 `MeteredEpisodeRecord` to the A03 frozen-validator dictionary schema.

    Returns `(projected_dict, adapter_projection_overhead_ns)`.
    """
    t0_ns = time.perf_counter_ns()

    for f in _REQUIRED_RECORD_INT_FIELDS:
        _require_field(rec, f, int, non_negative=True)
    for f in _REQUIRED_RECORD_BOOL_FIELDS:
        _require_field(rec, f, bool)
    for f in _REQUIRED_RECORD_STR_FIELDS:
        _require_field(rec, f, str)

    if rec.cpu_is_estimated is True:
        raise AdapterSemanticGapError(f"A02 record {rec.episode_id!r} reported cpu_is_estimated=True (forbidden)")

    # Validate execution_mode BEFORE mode-scoped exact integer nanosecond conservation checks (fail-closed)
    exec_mode = rec.execution_mode
    if exec_mode not in ("IN_PROCESS", "SUBPROCESS_ISOLATED"):
        raise AdapterSemanticGapError(f"Unexpected A02 execution_mode: {exec_mode!r}")

    if rec.combined_cpu_ns != rec.measured_cpu_ns + rec.parent_monitor_cpu_ns:
        raise AdapterSemanticGapError(
            f"Combined ns conservation violated on {rec.episode_id!r}: "
            f"combined={rec.combined_cpu_ns} != measured({rec.measured_cpu_ns}) + parent_mon({rec.parent_monitor_cpu_ns})"
        )

    if exec_mode == "IN_PROCESS":
        self_clk_ns = _require_field(rec, "child_self_clock_cpu_ns", int, non_negative=True)
        if rec.direct_child_cpu_ns != 0:
            raise AdapterSemanticGapError(
                f"IN_PROCESS record {rec.episode_id!r} has non-zero direct_child_cpu_ns={rec.direct_child_cpu_ns}"
            )
        if rec.parent_monitor_cpu_ns != 0:
            raise AdapterSemanticGapError(
                f"IN_PROCESS record {rec.episode_id!r} has non-zero parent_monitor_cpu_ns={rec.parent_monitor_cpu_ns}"
            )
        if rec.measured_cpu_ns != self_clk_ns + rec.descendants_cpu_ns:
            raise AdapterSemanticGapError(
                f"IN_PROCESS ns conservation violated on {rec.episode_id!r}: "
                f"measured={rec.measured_cpu_ns} != child_self_clock({self_clk_ns}) + desc({rec.descendants_cpu_ns})"
            )
        ext_cpu_ns = rec.measured_cpu_ns
        strict_cpu_over = rec.strict_cpu_overrun
        tol_cpu_over = rec.tolerance_cpu_overrun
        cpu_over_ns = rec.cpu_overrun_ns
    else:
        # SUBPROCESS_ISOLATED: wait4 child-tree conservation (child_self_clock_cpu_ns may legitimately be None on kill)
        if rec.measured_cpu_ns != rec.direct_child_cpu_ns + rec.descendants_cpu_ns:
            raise AdapterSemanticGapError(
                f"SUBPROCESS_ISOLATED child-tree ns conservation violated on {rec.episode_id!r}: "
                f"measured={rec.measured_cpu_ns} != direct({rec.direct_child_cpu_ns}) + desc({rec.descendants_cpu_ns})"
            )
        if hasattr(rec, "child_self_clock_cpu_ns") and rec.child_self_clock_cpu_ns is not None:
            _require_field(rec, "child_self_clock_cpu_ns", int, non_negative=True)
        # IC01 / IC01-B contract: SUBPROCESS_ISOLATED MUST use honest combined CPU (parent_monitor + child_tree)
        ext_cpu_ns = rec.combined_cpu_ns
        strict_cpu_over = rec.combined_strict_cpu_overrun
        tol_cpu_over = rec.combined_tolerance_cpu_overrun
        if rec.budget_cpu_ms is not None:
            budget_cpu_ns = int(round(float(rec.budget_cpu_ms) * 1_000_000.0))
            cpu_over_ns = max(0, rec.combined_cpu_ns - budget_cpu_ns)
        else:
            cpu_over_ns = 0

    a02_full_dict = rec.to_dict()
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
        "cpu_accounting_source": rec.cpu_measurement_source,
        "cpu_is_estimated": rec.cpu_is_estimated,
        "execution_mode": rec.execution_mode,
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


class IC01BA02CompatAdapter:
    """Drop-in runtime replacement for `audit_a02_metering.A02MeteringAdapter` bound strictly to A02 `resource_meter_r3.py`.

    Preserves 100% of frozen `audit_a02_metering.py` probe functions and assertions without modifying any byte of it.
    """

    last_instance: Optional["IC01BA02CompatAdapter"] = None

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

        mod_name = "a02_prod_resource_meter_r3"
        spec = importlib.util.spec_from_file_location(mod_name, str(src_file))
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load module spec for {src_file}")
        rm = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = rm
        spec.loader.exec_module(rm)

        self.rm = rm
        self.resource_meter_file = str(src_file)
        self.resource_meter_sha256 = hashlib.sha256(src_file.read_bytes()).hexdigest()
        self.loaded_files: List[str] = [str(src_file.relative_to(self.a02_root))]

        # Sidecar telemetry for transparent GPT audit (zero impact on A02 measurement path)
        self._ep_seq: int = 0
        self.sidecar_records: List[Dict[str, Any]] = []
        self.m1_ledger_sidecars: List[Dict[str, Any]] = []
        self.total_adapter_projection_overhead_ns: int = 0

        # Bind exact A02 production symbols (fail-closed if any required symbol missing)
        self.EpisodeBudgetSpec = rm.EpisodeBudgetSpec
        self.enforce_output_byte_budget = rm.enforce_output_byte_budget
        self.read_os_memory_bytes = rm.read_proc_self_memory_bytes
        self.ledger_cls = rm.FullPopulationLedger
        self.aggregate_fn = rm.aggregate_records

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
                self._runner = rm.SubprocessIsolatedRunner()
                self._closed = False

            def _build_subproc_budget(self, budget: Any) -> Any:
                return rm.EpisodeBudgetSpec(
                    max_cpu_ms=budget.max_cpu_ms,
                    max_wall_ms=budget.max_wall_ms,
                    max_output_bytes=budget.max_output_bytes,
                    cpu_tolerance_ms=budget.cpu_tolerance_ms,
                    wall_tolerance_ms=budget.wall_tolerance_ms,
                    rlimit_as_mb=self._rlimit_as_mb,
                    watchdog_headroom_ms=0.0,  # Contract hard lock: NEVER non-zero headroom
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
                    category="ic01_b_subprocess_episode",
                    enforce_output_cap=False,  # Contract M8 lock: never truncate output in adapter
                )
                proj, ov_ns = validate_and_project_record(rec)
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
                    category="ic01_b_noncooperative_probe",
                )
                proj, ov_ns = validate_and_project_record(rec)
                adapter_ref._record_sidecar("SUBPROCESS_NONCOOP_PROBE", rec, proj, ov_ns)
                return proj

            def close(self) -> None:
                # Contract M4 lock: idempotent state mark ONLY; NEVER calls os.kill/os.killpg/waitpid
                self._closed = True

        self.ExternalEpisodeMeter = _CompatExternalEpisodeMeter
        self.IsolatedSubprocessExecutor = _CompatIsolatedSubprocessExecutor
        self.eval_unified_external = self._eval_unified_external_compat
        IC01BA02CompatAdapter.last_instance = self

    def _next_episode_id(self, prefix: str) -> str:
        self._ep_seq += 1
        return f"ic01b_{prefix}_{self._ep_seq:06d}"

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
        """Execute `fn()` EXACTLY ONCE and return lossless projected A02 measurement without double-counting."""
        prev_env = _RUN_SLOT.captured_envelope
        _RUN_SLOT.captured_envelope = None
        _RUN_SLOT.depth += 1
        ep_id = self._next_episode_id("inproc")

        def _invoke_once() -> Any:
            res = fn()
            if isinstance(res, _SubprocessMeteredEnvelope):
                # Hand dummy JSON-safe dict back to outer meter_in_process shell which will be discarded;
                # fn() was ALREADY executed exactly once inside SubprocessIsolatedRunner.
                return {"output": res.record.output, "channel": res.record.channel}
            return res

        try:
            outer_rec = self.rm.meter_in_process(
                _invoke_once,
                budget,
                episode_id=ep_id,
                category="ic01_b_run_measured",
                enforce_output_cap=False,  # Contract M8 lock: never truncate output
            )
            captured = _RUN_SLOT.captured_envelope
        finally:
            _RUN_SLOT.depth -= 1
            _RUN_SLOT.captured_envelope = prev_env

        if captured is not None:
            # Authoritative record comes from A02 SubprocessIsolatedRunner; discard outer RUSAGE_CHILDREN shell!
            return captured.projected

        proj, ov_ns = validate_and_project_record(outer_rec)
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
        """Lossless 3-tuple -> 2-tuple projection directly backed by A02 `evaluate_suite_full_population`."""
        summary, a02_cat_rows, ledger = self.rm.evaluate_suite_full_population(
            model_factory,
            suites_by_seed,
            seeds,
            categories,
            budget,
            learn_calib_cpu_ms=float(learn_calib_cpu_ms),
            execution_mode="IN_PROCESS",
            run_label="ic01_b_m1_eval_unified_external",
        )

        # Fail-closed contract checks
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
