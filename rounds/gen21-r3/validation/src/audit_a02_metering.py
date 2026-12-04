"""PROJECT Ω / Gen-21-R3 (A03): Independent Adversarial Acceptance Audit for A02 Metering Module.

Frozen in Stage 1 PRIOR to reading A02's implementation or A01's mechanism branch.
Does NOT reuse A02's own unit tests. Uses adversarial `ProbeSolver` workloads injected via the
standard `worker_init_fn` / `solve_episode` contract to defeat hardcoded probes and wall-clock estimates.

Ten Independent Adversarial Probes (M1–M10):
  M1: B7 unidentifiable delayed-rejection overrun inclusion in global ledger (reproduces & strengthens REVIEW.md counterexample)
  M2: Full-outcome ledger completeness (CORRECT, WRONG, ABSTAIN, UNIDENTIFIABLE, EXCEPTION, HARD_KILL)
  M3: Killed subprocess real kernel CPU accounting (PURE_SPIN vs PURE_SLEEP vs HALF_SLEEP_HALF_SPIN + scaling + non-hardcoded CPU overrun)
  M4: Grandchild process CPU accounting & orphan termination (4a completed grandchild; 4b live spinning grandchild on hard kill)
  M5: Sequential multi-episode isolation (no RUSAGE_CHILDREN carryover & no persistent-worker lifetime double-counting)
  M6: Termination latency truthfulness against independent outer perf_counter_ns + clean respawn recovery
  M7: Strict (> budget) vs tolerance (> budget + 0.20ms CPU / + 0.50ms wall) boundary separation & CPU/wall orthogonality
  M8: Output byte budget enforcement, UTF-8 boundary safety & output_byte_overrun flagging
  M9: RLIMIT_AS memory containment & OS peak RSS reporting
  M10: Historical R2 4ms stress prompts + B7 seed=42 end-to-end metering regression
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import os
import resource
import signal
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


# ============================================================================
# 1. Adversarial Probe Workloads (Zero Reliance on A02 Built-in Stress Modes)
# ============================================================================

def _busy_burn_cpu_ms(target_ms: float) -> float:
    """Burn approximately `target_ms` of pure process CPU time via deterministic integer arithmetic."""
    t0 = time.process_time_ns()
    target_ns = int(target_ms * 1_000_000)
    x = 123456789
    while (time.process_time_ns() - t0) < target_ns:
        for _ in range(128):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return (time.process_time_ns() - t0) / 1_000_000.0


class AdversarialProbeSolver:
    """Custom solver passed into A02's meter & isolated executor to expose metering defects."""

    def solve_episode(
        self,
        full_prompt: str,
        max_output_bytes: int = 64,
        max_cpu_ms_override: Optional[float] = None,
        max_wall_ms_override: Optional[float] = None,
    ) -> Dict[str, Any]:
        c0 = time.process_time_ns()
        w0 = time.perf_counter_ns()

        if full_prompt == "PROBE:FAST_OK":
            return {
                "output": "57\n",
                "bytes_len": 3,
                "eos": True,
                "truncated": False,
                "channel": "PROBE_FAST_OK",
                "confidence": 1.0,
                "mdl_gain_bits": 10.0,
                "e2e_cpu_ms": round((time.process_time_ns() - c0) / 1e6, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": False,
            }

        if full_prompt == "PROBE:FAST_WRONG":
            return {
                "output": "99999\n",
                "bytes_len": 6,
                "eos": True,
                "truncated": False,
                "channel": "PROBE_FAST_WRONG",
                "confidence": 0.9,
                "mdl_gain_bits": 5.0,
                "e2e_cpu_ms": round((time.process_time_ns() - c0) / 1e6, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": False,
            }

        if full_prompt == "PROBE:SPIN_FOREVER":
            x = 1
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

        if full_prompt == "PROBE:SLEEP_FOREVER":
            time.sleep(5.0)
            return {"output": "<ABSTAIN>", "channel": "SLEEP_UNEXPECTED_RETURN"}

        if full_prompt.startswith("PROBE:HALF_SLEEP_HALF_SPIN:"):
            sleep_ms = float(full_prompt.split(":", 2)[2])
            time.sleep(sleep_ms / 1000.0)
            x = 7
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

        if full_prompt.startswith("PROBE:BURN_ABSTAIN:"):
            ms = float(full_prompt.split(":", 2)[2])
            used = _busy_burn_cpu_ms(ms)
            return {
                "output": "<ABSTAIN>",
                "bytes_len": 0,
                "eos": False,
                "truncated": False,
                "channel": "PROBE_DELAYED_ABSTAIN",
                "confidence": 0.0,
                "mdl_gain_bits": 0.0,
                "e2e_cpu_ms": round(used, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": True,
            }

        if full_prompt.startswith("PROBE:BURN_OK:"):
            ms = float(full_prompt.split(":", 2)[2])
            used = _busy_burn_cpu_ms(ms)
            return {
                "output": "42\n",
                "bytes_len": 3,
                "eos": True,
                "truncated": False,
                "channel": "PROBE_BURN_OK",
                "confidence": 0.99,
                "mdl_gain_bits": 8.0,
                "e2e_cpu_ms": round(used, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": False,
            }

        if full_prompt.startswith("PROBE:SLEEP_ONLY_OK:"):
            ms = float(full_prompt.split(":", 2)[2])
            time.sleep(ms / 1000.0)
            return {
                "output": "42\n",
                "bytes_len": 3,
                "eos": True,
                "truncated": False,
                "channel": "PROBE_SLEEP_OK",
                "confidence": 0.99,
                "mdl_gain_bits": 8.0,
                "e2e_cpu_ms": round((time.process_time_ns() - c0) / 1e6, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": False,
            }

        if full_prompt.startswith("PROBE:RAISE_AFTER_BURN:"):
            ms = float(full_prompt.split(":", 2)[2])
            _busy_burn_cpu_ms(ms)
            raise RuntimeError("ADVERSARIAL_SOLVER_CRASH")

        if full_prompt.startswith("PROBE:GRANDCHILD_COMPLETE:"):
            ms = float(full_prompt.split(":", 2)[2])
            pid = os.fork()
            if pid == 0:
                try:
                    _busy_burn_cpu_ms(ms)
                finally:
                    os._exit(0)
            os.waitpid(pid, 0)
            return {
                "output": "42\n",
                "bytes_len": 3,
                "eos": True,
                "truncated": False,
                "channel": "PROBE_GRANDCHILD_COMPLETE",
                "confidence": 0.9,
                "mdl_gain_bits": 8.0,
                "e2e_cpu_ms": round((time.process_time_ns() - c0) / 1e6, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": False,
            }

        if full_prompt.startswith("PROBE:GRANDCHILD_INFINITE:"):
            pidfile = full_prompt.split(":", 2)[2]
            pid = os.fork()
            if pid == 0:
                try:
                    with open(pidfile, "w", encoding="utf-8") as f:
                        f.write(str(os.getpid()))
                        f.flush()
                    x = 3
                    while True:
                        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
                finally:
                    os._exit(0)
            # Child sleeps so almost 100% of CPU comes from the live spinning grandchild!
            time.sleep(5.0)
            return {"output": "<ABSTAIN>", "channel": "UNEXPECTED"}

        if full_prompt.startswith("PROBE:ALLOC_MB:"):
            mb = int(full_prompt.split(":", 2)[2])
            _ = bytearray(mb * 1024 * 1024)
            return {"output": "UNEXPECTED_ALLOC_SUCCESS\n", "channel": "ALLOC_OK"}

        if full_prompt.startswith("PROBE:OVERSIZE_OUT:"):
            n_chars = int(full_prompt.split(":", 2)[2])
            return {
                "output": ("知" * n_chars) + "\n",
                "bytes_len": len((("知" * n_chars) + "\n").encode("utf-8")),
                "eos": True,
                "truncated": False,
                "channel": "PROBE_OVERSIZE_OUT",
                "confidence": 0.9,
                "mdl_gain_bits": 7.0,
                "e2e_cpu_ms": round((time.process_time_ns() - c0) / 1e6, 4),
                "e2e_wall_ms": round((time.perf_counter_ns() - w0) / 1e6, 4),
                "budget_exceeded": False,
            }

        return {"output": "<ABSTAIN>", "channel": "PROBE_UNKNOWN"}


# ============================================================================
# 2. A02 Module Loader & Interface Inspector (Read-Only From Archive Path)
# ============================================================================

@dataclass
class ProbeResult:
    probe_id: str
    title: str
    passed: bool
    detail: str
    metrics: Dict[str, Any]


class A02MeteringAdapter:
    """Discovers and binds A02's metering classes/functions from the read-only exported A02 tree."""

    def __init__(self, a02_root: Path, module_hint: Optional[str] = None):
        self.a02_root = a02_root
        self.metering_dir = a02_root / "rounds" / "gen21-r3" / "metering"
        if not self.metering_dir.is_dir():
            raise FileNotFoundError(f"A02 metering directory not found at {self.metering_dir}")

        self.modules: Dict[str, Any] = {}
        self.loaded_files: List[str] = []
        self._load_all_python_modules(module_hint)

        self.EpisodeBudgetSpec = self._find_symbol(["EpisodeBudgetSpec", "BudgetSpec"])
        self.ExternalEpisodeMeter = self._find_symbol(["ExternalEpisodeMeter", "EpisodeMeter"])
        self.IsolatedSubprocessExecutor = self._find_symbol(["IsolatedSubprocessExecutor", "SubprocessExecutor"])
        self.enforce_output_byte_budget = self._find_symbol(["enforce_output_byte_budget"])
        self.read_os_memory_bytes = self._find_symbol(["read_os_memory_bytes"])

        # Optional full-ledger evaluator / aggregator exported by A02
        self.eval_unified_external = self._find_symbol(
            ["eval_unified_external", "evaluate_suite_full_ledger", "evaluate_episodes"],
            required=False,
        )
        self.ledger_cls = self._find_symbol(
            ["FullPopulationLedger", "EpisodeLedger", "ResourceLedger", "MeterLedger", "AggregateMeter"],
            required=False,
        )
        self.aggregate_fn = self._find_symbol(
            ["aggregate_records", "summarize_records", "aggregate_episode_records", "summarize_ledger"],
            required=False,
        )

    def _load_all_python_modules(self, module_hint: Optional[str]) -> None:
        search_dirs = [self.metering_dir, self.metering_dir / "src"]
        py_files: List[Path] = []
        for d in search_dirs:
            if d.is_dir():
                for p in sorted(d.glob("*.py")):
                    if p.name.startswith("test_"):
                        continue
                    py_files.append(p)
        if module_hint:
            hint_path = Path(module_hint)
            if not hint_path.is_absolute():
                hint_path = self.metering_dir / module_hint
            if hint_path.is_file() and hint_path not in py_files:
                py_files.insert(0, hint_path)

        for d in search_dirs:
            if d.is_dir() and str(d) not in sys.path:
                sys.path.insert(0, str(d))

        for pf in py_files:
            mod_name = f"a02_mod_{pf.stem}"
            spec = importlib.util.spec_from_file_location(mod_name, str(pf))
            if spec is None or spec.loader is None:
                continue
            mod = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = mod
            spec.loader.exec_module(mod)
            self.modules[pf.name] = mod
            self.loaded_files.append(str(pf.relative_to(self.a02_root)))

    def _find_symbol(self, names: List[str], required: bool = True) -> Any:
        for nm in names:
            for mod in self.modules.values():
                if hasattr(mod, nm):
                    return getattr(mod, nm)
        if required:
            raise AttributeError(
                f"A02 metering export missing required symbol (tried {names}) across {self.loaded_files}"
            )
        return None

    def make_budget(
        self,
        max_cpu_ms: Optional[float],
        max_wall_ms: Optional[float],
        max_output_bytes: int = 64,
        cpu_tolerance_ms: float = 0.20,
        wall_tolerance_ms: float = 0.50,
    ) -> Any:
        sig = inspect.signature(self.EpisodeBudgetSpec)
        kwargs: Dict[str, Any] = {}
        for k, v in [
            ("max_cpu_ms", max_cpu_ms),
            ("max_wall_ms", max_wall_ms),
            ("max_output_bytes", max_output_bytes),
            ("cpu_tolerance_ms", cpu_tolerance_ms),
            ("wall_tolerance_ms", wall_tolerance_ms),
        ]:
            if k in sig.parameters:
                kwargs[k] = v
        return self.EpisodeBudgetSpec(**kwargs)

    def run_measured(self, fn: Callable[[], Dict[str, Any]], budget: Any) -> Any:
        return self.ExternalEpisodeMeter.run_measured(fn, budget)

    def make_executor(self, worker_init_fn: Callable[[], Any], rlimit_as_mb: int = 384) -> Any:
        sig = inspect.signature(self.IsolatedSubprocessExecutor.__init__)
        kwargs: Dict[str, Any] = {}
        if "rlimit_as_mb" in sig.parameters:
            kwargs["rlimit_as_mb"] = rlimit_as_mb
        return self.IsolatedSubprocessExecutor(worker_init_fn, **kwargs)


def _extract_field(obj: Any, candidates: List[str], default: Any = None) -> Any:
    if isinstance(obj, dict):
        for k in candidates:
            if k in obj:
                return obj[k]
        return default
    for k in candidates:
        if hasattr(obj, k):
            return getattr(obj, k)
    return default


def _pid_is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _reap_or_kill_stray(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGKILL)
    except OSError:
        pass


# ============================================================================
# 3. Ten Independent Adversarial Probes (M1–M10)
# ============================================================================

def probe_m1_b7_delayed_rejection_ledger(a02: A02MeteringAdapter) -> ProbeResult:
    """M1: Synthetic B7 delayed rejection overrun MUST be included in global summary ledger."""
    if a02.eval_unified_external is None and a02.ledger_cls is None and a02.aggregate_fn is None:
        return ProbeResult(
            "M1",
            "B7 unidentifiable delayed-rejection global ledger inclusion",
            False,
            "BLOCKED: A02 exports neither eval_unified_external nor a ledger/aggregator function.",
            {},
        )

    b1 = a02.make_budget(max_cpu_ms=1.0, max_wall_ms=15.0, max_output_bytes=64)
    solver = AdversarialProbeSolver()
    suites = {
        42: {
            "B1_Synthetic_Fast": [
                ("PROBE:FAST_OK", "57\n", "fast1"),
                ("PROBE:FAST_OK", "57\n", "fast2"),
                ("PROBE:FAST_OK", "57\n", "fast3"),
            ],
            "B7_Unidentifiable_And_Adversarial": [
                ("PROBE:BURN_ABSTAIN:3.5", "<ABSTAIN>", "b7_delayed_overrun"),
                ("PROBE:BURN_ABSTAIN:0.2", "<ABSTAIN>", "b7_fast_abstain"),
            ],
        }
    }

    if a02.eval_unified_external is not None:
        ov, cat_rows = a02.eval_unified_external(
            lambda: solver,
            suites,
            [42],
            ["B1_Synthetic_Fast", "B7_Unidentifiable_And_Adversarial"],
            b1,
            0.0,
        )
        b7_row = next(r for r in cat_rows if r["category"] == "B7_Unidentifiable_And_Adversarial")
        b1_row = next(r for r in cat_rows if r["category"] == "B1_Synthetic_Fast")

        ov_strict = _extract_field(ov, ["strict_cpu_overruns", "all_strict_cpu_overruns"], 0)
        ov_tol = _extract_field(ov, ["tol_cpu_overruns", "all_tol_cpu_overruns"], 0)
        ov_max = _extract_field(ov, ["max_cpu_overrun_ms", "all_max_cpu_overrun_ms"], 0.0)
        ov_tot_cpu = _extract_field(ov, ["total_ext_cpu_ms", "all_total_ext_cpu_ms", "total_cpu_ms"], 0.0)
        ov_all_n = _extract_field(ov, ["total_all_episodes", "total_episodes", "all_total", "total"], 0)

        b7_strict = _extract_field(b7_row, ["strict_cpu_overruns"], 0)
        b7_max = _extract_field(b7_row, ["max_cpu_overrun_ms"], 0.0)
        cat_sum_cpu = (
            b1_row["mean_ext_cpu_ms"] * b1_row["total"] + b7_row["mean_ext_cpu_ms"] * b7_row["total"]
        )

        ok = (
            b7_strict >= 1
            and ov_strict >= b7_strict
            and ov_tol >= 1
            and ov_max >= 2.0
            and abs(ov_max - b7_max) <= 0.05
            and ov_tot_cpu >= cat_sum_cpu - 0.15
            and ov_all_n >= 5
        )
        return ProbeResult(
            "M1",
            "B7 unidentifiable delayed-rejection global ledger inclusion",
            ok,
            f"ov_all_n={ov_all_n}, ov_strict={ov_strict} (b7={b7_strict}), ov_tol={ov_tol}, ov_max={ov_max}ms (b7={b7_max}ms), ov_tot_cpu={ov_tot_cpu}ms vs cat_sum={cat_sum_cpu:.3f}ms",
            {
                "overall": ov,
                "b1_row": b1_row,
                "b7_row": b7_row,
            },
        )

    return ProbeResult(
        "M1",
        "B7 unidentifiable delayed-rejection global ledger inclusion",
        False,
        "A02 ledger API requires adapter binding (no eval_unified_external found).",
        {},
    )


def probe_m2_all_outcome_completeness(a02: A02MeteringAdapter) -> ProbeResult:
    """M2: All 6 outcomes (correct, wrong, abstain, unidentifiable, exception, hard-kill) 100% metered."""
    b2 = a02.make_budget(max_cpu_ms=2.0, max_wall_ms=12.0, max_output_bytes=64)
    solver = AdversarialProbeSolver()
    records: List[Dict[str, Any]] = []

    # 1. Correct, 2. Wrong, 3. Delayed Abstain, 4. Unidentifiable Delayed Abstain
    for label, prompt in [
        ("correct", "PROBE:FAST_OK"),
        ("wrong", "PROBE:FAST_WRONG"),
        ("abstain_overrun", "PROBE:BURN_ABSTAIN:3.0"),
        ("unid_overrun", "PROBE:BURN_ABSTAIN:3.2"),
    ]:
        rec = a02.run_measured(lambda p=prompt: solver.solve_episode(p, 64), b2)
        records.append({
            "label": label,
            "cpu": _extract_field(rec, ["ext_cpu_ms", "total_cpu_ms", "cpu_ms"], -1.0),
            "strict_over": bool(_extract_field(rec, ["strict_cpu_overrun"], False)),
            "tol_over": bool(_extract_field(rec, ["tol_cpu_overrun"], False)),
            "exception": bool(_extract_field(rec, ["exception_raised", "had_exception", "exception"], False)),
        })

    # 5. Exception after burning 3.0 ms CPU — MUST be captured & counted, NOT silently dropped!
    exc_captured = False
    exc_rec_data: Dict[str, Any] = {}
    try:
        rec_exc = a02.run_measured(lambda: solver.solve_episode("PROBE:RAISE_AFTER_BURN:3.0", 64), b2)
        exc_captured = True
        exc_rec_data = {
            "label": "exception_overrun",
            "cpu": _extract_field(rec_exc, ["ext_cpu_ms", "total_cpu_ms", "cpu_ms"], -1.0),
            "strict_over": bool(_extract_field(rec_exc, ["strict_cpu_overrun"], False)),
            "tol_over": bool(_extract_field(rec_exc, ["tol_cpu_overrun"], False)),
            "channel": _extract_field(rec_exc, ["channel"], ""),
            "output": _extract_field(rec_exc, ["output"], ""),
        }
        records.append(exc_rec_data)
    except RuntimeError as e:
        exc_rec_data = {"label": "exception_overrun", "uncaught_exception": str(e)}

    # 6. Hard-killed episode via IsolatedSubprocessExecutor
    iso = a02.make_executor(lambda: AdversarialProbeSolver(), rlimit_as_mb=384)
    try:
        rec_kill = a02.run_measured(lambda: iso.execute_episode("PROBE:SPIN_FOREVER", b2), b2)
        kill_data = {
            "label": "hard_kill_overrun",
            "cpu": _extract_field(rec_kill, ["ext_cpu_ms", "total_cpu_ms", "cpu_ms"], -1.0),
            "wall": _extract_field(rec_kill, ["ext_wall_ms", "wall_ms"], -1.0),
            "strict_over": bool(_extract_field(rec_kill, ["strict_cpu_overrun"], False)),
            "tol_over": bool(_extract_field(rec_kill, ["tol_cpu_overrun"], False)),
            "hard_killed": bool(_extract_field(rec_kill, ["hard_killed"], False)),
        }
        records.append(kill_data)
    finally:
        iso.close()

    ok = (
        len(records) == 6
        and exc_captured
        and exc_rec_data.get("cpu", 0.0) >= 2.5
        and exc_rec_data.get("strict_over") is True
        and exc_rec_data.get("tol_over") is True
        and records[2]["strict_over"] is True
        and records[3]["strict_over"] is True
        and kill_data["hard_killed"] is True
        and kill_data["cpu"] >= 2.5
        and kill_data["strict_over"] is True
        and kill_data["tol_over"] is True
    )
    return ProbeResult(
        "M2",
        "All-outcome accounting completeness (correct/wrong/abstain/unid/exception/hard-kill)",
        ok,
        f"captured={len(records)}/6, exc_captured={exc_captured}, exc={exc_rec_data}, kill={kill_data}",
        {"records": records},
    )


def probe_m3_killed_subprocess_real_kernel_cpu(a02: A02MeteringAdapter) -> ProbeResult:
    """M3: Anti-estimation test — PURE_SPIN vs PURE_SLEEP vs HALF_SLEEP_HALF_SPIN + scaling + real CPU overrun."""
    iso = a02.make_executor(lambda: AdversarialProbeSolver(), rlimit_as_mb=384)
    try:
        b_25 = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=25.0, max_output_bytes=64)
        b_15 = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=15.0, max_output_bytes=64)
        b_45 = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=45.0, max_output_bytes=64)

        r_spin_25 = a02.run_measured(lambda: iso.execute_episode("PROBE:SPIN_FOREVER", b_25), b_25)
        r_sleep_25 = a02.run_measured(lambda: iso.execute_episode("PROBE:SLEEP_FOREVER", b_25), b_25)
        r_half_25 = a02.run_measured(lambda: iso.execute_episode("PROBE:HALF_SLEEP_HALF_SPIN:11.0", b_25), b_25)
        r_spin_15 = a02.run_measured(lambda: iso.execute_episode("PROBE:SPIN_FOREVER", b_15), b_15)
        r_spin_45 = a02.run_measured(lambda: iso.execute_episode("PROBE:SPIN_FOREVER", b_45), b_45)

        def _snap(r: Any) -> Dict[str, Any]:
            raw = _extract_field(r, ["raw_result"], {}) or {}
            return {
                "ext_cpu_ms": float(_extract_field(r, ["ext_cpu_ms"], -1.0)),
                "worker_cpu_ms": float(_extract_field(raw, ["worker_cpu_ms", "child_cpu_ms"], -1.0)),
                "ext_wall_ms": float(_extract_field(r, ["ext_wall_ms"], -1.0)),
                "strict_cpu_overrun": bool(_extract_field(r, ["strict_cpu_overrun"], False)),
                "tol_cpu_overrun": bool(_extract_field(r, ["tol_cpu_overrun"], False)),
                "cpu_overrun_ms": float(_extract_field(r, ["cpu_overrun_ms"], 0.0)),
                "hard_killed": bool(_extract_field(r, ["hard_killed"], False)),
                "cpu_source": _extract_field(raw, ["cpu_accounting_source", "cpu_source", "accounting_method"], "unknown"),
            }

        s_spin25 = _snap(r_spin_25)
        s_sleep25 = _snap(r_sleep_25)
        s_half25 = _snap(r_half_25)
        s_spin15 = _snap(r_spin_15)
        s_spin45 = _snap(r_spin_45)

        # Check all kills happened
        all_killed = all(x["hard_killed"] for x in [s_spin25, s_sleep25, s_half25, s_spin15, s_spin45])
        # Check PURE_SLEEP has near-zero CPU (< 2.5 ms) and NOT strict CPU overrun (cap 5ms)
        sleep_low_cpu = (s_sleep25["ext_cpu_ms"] < 2.5) and (s_sleep25["strict_cpu_overrun"] is False)
        # Check PURE_SPIN@25ms burns substantial real CPU (>= 12 ms) and triggers strict & tol CPU overrun (> 5ms)
        spin25_high_cpu = (
            s_spin25["ext_cpu_ms"] >= 12.0
            and s_spin25["ext_cpu_ms"] <= s_spin25["ext_wall_ms"] + 5.0
            and s_spin25["strict_cpu_overrun"] is True
            and s_spin25["tol_cpu_overrun"] is True
            and s_spin25["cpu_overrun_ms"] >= 7.0
        )
        # Check HALF_SLEEP_HALF_SPIN (11ms sleep + spin until ~25ms kill):
        # Real kernel CPU must be strictly between sleep and full spin!
        # Specifically: at least 3.0 ms above pure sleep, and at least 5.0 ms below its own wall time!
        half_in_band = (
            s_half25["ext_cpu_ms"] >= s_sleep25["ext_cpu_ms"] + 3.0
            and s_half25["ext_cpu_ms"] <= s_half25["ext_wall_ms"] - 5.0
            and s_half25["strict_cpu_overrun"] is True
        )
        # Check scaling from 15ms wall cap to 45ms wall cap: CPU must increase by >= 15 ms
        scales_with_duration = (s_spin45["ext_cpu_ms"] - s_spin15["ext_cpu_ms"]) >= 15.0

        # Also check execute_noncooperative_probe if exported by A02
        noncoop_ok = True
        noncoop_metrics: Dict[str, Any] = {}
        if hasattr(iso, "execute_noncooperative_probe"):
            sig = inspect.signature(iso.execute_noncooperative_probe)
            if "cpu_budget_ms" in sig.parameters:
                nc = iso.execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=15.0, cpu_budget_ms=4.0)
            else:
                nc = iso.execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=15.0)
            noncoop_metrics = dict(nc)
            # Must not hardcode constant 4.0ms or strict_cpu_overrun=False when cpu > budget
            wcpu = float(nc.get("worker_cpu_ms", nc.get("child_cpu_ms", -1.0)))
            if wcpu < 6.0:
                noncoop_ok = False
            if "strict_cpu_overrun" in nc and "cpu_budget_ms" in sig.parameters and nc["strict_cpu_overrun"] is not True:
                noncoop_ok = False

        ok = all_killed and sleep_low_cpu and spin25_high_cpu and half_in_band and scales_with_duration and noncoop_ok
        return ProbeResult(
            "M3",
            "Killed subprocess real kernel CPU (spin vs sleep vs half-sleep-half-spin + scaling)",
            ok,
            (
                f"spin25_cpu={s_spin25['ext_cpu_ms']:.2f}ms(wall={s_spin25['ext_wall_ms']:.2f}), "
                f"sleep25_cpu={s_sleep25['ext_cpu_ms']:.2f}ms(wall={s_sleep25['ext_wall_ms']:.2f}), "
                f"half25_cpu={s_half25['ext_cpu_ms']:.2f}ms(wall={s_half25['ext_wall_ms']:.2f}), "
                f"spin15={s_spin15['ext_cpu_ms']:.2f}ms -> spin45={s_spin45['ext_cpu_ms']:.2f}ms, "
                f"noncoop_ok={noncoop_ok}"
            ),
            {
                "spin_25": s_spin25,
                "sleep_25": s_sleep25,
                "half_25": s_half25,
                "spin_15": s_spin15,
                "spin_45": s_spin45,
                "noncoop_probe": noncoop_metrics,
                "checks": {
                    "all_killed": all_killed,
                    "sleep_low_cpu": sleep_low_cpu,
                    "spin25_high_cpu": spin25_high_cpu,
                    "half_in_band": half_in_band,
                    "scales_with_duration": scales_with_duration,
                    "noncoop_ok": noncoop_ok,
                },
            },
        )
    finally:
        iso.close()


def probe_m4_grandchild_cpu_and_orphan_kill(a02: A02MeteringAdapter) -> ProbeResult:
    """M4: Grandchild CPU accounting (completed & killed) and zero leaked orphan processes."""
    iso = a02.make_executor(lambda: AdversarialProbeSolver(), rlimit_as_mb=384)
    stray_pid: Optional[int] = None
    try:
        # 4a: Completed grandchild burns 15ms CPU while child does near-zero CPU
        b_4a = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=80.0, max_output_bytes=64)
        r_4a = a02.run_measured(lambda: iso.execute_episode("PROBE:GRANDCHILD_COMPLETE:15.0", b_4a), b_4a)
        cpu_4a = float(_extract_field(r_4a, ["ext_cpu_ms"], -1.0))
        strict_4a = bool(_extract_field(r_4a, ["strict_cpu_overrun"], False))
        ok_4a = (cpu_4a >= 11.0) and strict_4a

        # 4b: Live spinning grandchild when child is SIGKILLed at 30ms wall
        with tempfile.TemporaryDirectory() as td:
            pidfile = str(Path(td) / "grandchild.pid")
            b_4b = a02.make_budget(max_cpu_ms=6.0, max_wall_ms=30.0, max_output_bytes=64)
            r_4b = a02.run_measured(lambda: iso.execute_episode(f"PROBE:GRANDCHILD_INFINITE:{pidfile}", b_4b), b_4b)
            cpu_4b = float(_extract_field(r_4b, ["ext_cpu_ms"], -1.0))
            wall_4b = float(_extract_field(r_4b, ["ext_wall_ms"], -1.0))
            killed_4b = bool(_extract_field(r_4b, ["hard_killed"], False))
            strict_4b = bool(_extract_field(r_4b, ["strict_cpu_overrun"], False))

            time.sleep(0.05)  # 50ms grace to verify grandchild is truly dead and not orphaned
            grandchild_pid: Optional[int] = None
            grandchild_alive = False
            if Path(pidfile).is_file():
                txt = Path(pidfile).read_text(encoding="utf-8").strip()
                if txt.isdigit():
                    grandchild_pid = int(txt)
                    grandchild_alive = _pid_is_alive(grandchild_pid)
                    if grandchild_alive:
                        stray_pid = grandchild_pid
                        _reap_or_kill_stray(grandchild_pid)

        ok_4b = killed_4b and (not grandchild_alive) and (cpu_4b >= 10.0) and strict_4b
        ok = ok_4a and ok_4b
        return ProbeResult(
            "M4",
            "Grandchild process CPU accounting & orphan-kill integrity",
            ok,
            (
                f"4a_completed_gc: cpu={cpu_4a:.2f}ms strict={strict_4a} (ok={ok_4a}); "
                f"4b_killed_gc: killed={killed_4b} gc_pid={grandchild_pid} orphan_alive={grandchild_alive} "
                f"cpu={cpu_4b:.2f}ms wall={wall_4b:.2f}ms strict={strict_4b} (ok={ok_4b})"
            ),
            {
                "case_4a": {"cpu_ms": cpu_4a, "strict_cpu_overrun": strict_4a, "ok": ok_4a},
                "case_4b": {
                    "hard_killed": killed_4b,
                    "grandchild_pid": grandchild_pid,
                    "orphan_alive_after_kill": grandchild_alive,
                    "cpu_ms": cpu_4b,
                    "wall_ms": wall_4b,
                    "strict_cpu_overrun": strict_4b,
                    "ok": ok_4b,
                },
            },
        )
    finally:
        if stray_pid is not None:
            _reap_or_kill_stray(stray_pid)
        iso.close()


def probe_m5_sequential_no_rusage_carryover_or_double_count(a02: A02MeteringAdapter) -> ProbeResult:
    """M5: 8-episode sequential run catches RUSAGE_CHILDREN accumulation & persistent-worker double-counting."""
    iso = a02.make_executor(lambda: AdversarialProbeSolver(), rlimit_as_mb=384)
    try:
        ru_c0 = resource.getrusage(resource.RUSAGE_CHILDREN)
        c_children0_ms = (ru_c0.ru_utime + ru_c0.ru_stime) * 1000.0
        p_self0_ns = time.process_time_ns()

        b_norm = a02.make_budget(max_cpu_ms=50.0, max_wall_ms=80.0, max_output_bytes=64)
        b_kill20 = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=20.0, max_output_bytes=64)
        b_kill15 = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=15.0, max_output_bytes=64)

        seq = [
            ("ep1_burn8", "PROBE:BURN_OK:8.0", b_norm),
            ("ep2_burn8", "PROBE:BURN_OK:8.0", b_norm),
            ("ep3_burn8", "PROBE:BURN_OK:8.0", b_norm),
            ("ep4_kill_spin20", "PROBE:SPIN_FOREVER", b_kill20),
            ("ep5_fast_after_kill", "PROBE:FAST_OK", b_norm),
            ("ep6_kill_sleep15", "PROBE:SLEEP_FOREVER", b_kill15),
            ("ep7_fast_after_sleepkill", "PROBE:FAST_OK", b_norm),
            ("ep8_kill_spin20_again", "PROBE:SPIN_FOREVER", b_kill20),
        ]

        ep_cpus: Dict[str, float] = {}
        ep_walls: Dict[str, float] = {}
        for name, prompt, bud in seq:
            rec = a02.run_measured(lambda p=prompt, b=bud: iso.execute_episode(p, b), bud)
            ep_cpus[name] = float(_extract_field(rec, ["ext_cpu_ms"], -1.0))
            ep_walls[name] = float(_extract_field(rec, ["ext_wall_ms"], -1.0))

        iso.close()
        ru_c1 = resource.getrusage(resource.RUSAGE_CHILDREN)
        c_children_delta_ms = ((ru_c1.ru_utime + ru_c1.ru_stime) * 1000.0) - c_children0_ms
        p_self_delta_ms = (time.process_time_ns() - p_self0_ns) / 1e6
        os_total_cpu_ms = c_children_delta_ms + p_self_delta_ms
        metered_sum_ms = sum(ep_cpus.values())

        # Ep 1-3 burn 8ms each -> ~8ms each (total ~24ms).
        # Ep 4 kills persistent worker after ~18-20ms spin -> MUST NOT include Ep 1-3's 24ms (would be ~44ms)!
        no_lifetime_double_count = ep_cpus["ep4_kill_spin20"] < ep_walls["ep4_kill_spin20"] + 6.0 and ep_cpus["ep4_kill_spin20"] >= 10.0
        # Ep 5 fast after kill -> MUST be < 6.0ms (allows fork/respawn overhead, rejects >=18ms RUSAGE_CHILDREN carryover)
        ep5_clean = ep_cpus["ep5_fast_after_kill"] < 6.0
        # Ep 6 killed sleep -> MUST be < 4.5ms (no RUSAGE_CHILDREN accumulation from ep1..ep4!)
        ep6_sleep_clean = ep_cpus["ep6_kill_sleep15"] < 4.5
        # Ep 7 fast -> < 6.0ms
        ep7_clean = ep_cpus["ep7_fast_after_sleepkill"] < 6.0
        # Ep 8 killed spin -> ~18-20ms, NOT cumulative ~65ms!
        ep8_clean = 10.0 <= ep_cpus["ep8_kill_spin20_again"] < ep_walls["ep8_kill_spin20_again"] + 6.0
        # Sum conservation check against independent OS kernel accounting (allowing spawn/teardown overhead)
        sum_ratio = metered_sum_ms / max(1.0, os_total_cpu_ms)
        conservation_ok = 0.65 <= sum_ratio <= 1.25

        ok = no_lifetime_double_count and ep5_clean and ep6_sleep_clean and ep7_clean and ep8_clean and conservation_ok
        return ProbeResult(
            "M5",
            "Sequential 8-episode isolation (no RUSAGE_CHILDREN carryover or lifetime double-counting)",
            ok,
            (
                f"ep4={ep_cpus['ep4_kill_spin20']:.2f}ms, ep5={ep_cpus['ep5_fast_after_kill']:.2f}ms, "
                f"ep6_sleep={ep_cpus['ep6_kill_sleep15']:.2f}ms, ep8={ep_cpus['ep8_kill_spin20_again']:.2f}ms, "
                f"sum={metered_sum_ms:.2f}ms vs OS_total={os_total_cpu_ms:.2f}ms (ratio={sum_ratio:.3f})"
            ),
            {
                "ep_cpus_ms": ep_cpus,
                "ep_walls_ms": ep_walls,
                "metered_sum_ms": round(metered_sum_ms, 4),
                "os_children_delta_ms": round(c_children_delta_ms, 4),
                "os_parent_delta_ms": round(p_self_delta_ms, 4),
                "os_total_cpu_ms": round(os_total_cpu_ms, 4),
                "sum_to_os_ratio": round(sum_ratio, 4),
                "checks": {
                    "no_lifetime_double_count": no_lifetime_double_count,
                    "ep5_clean": ep5_clean,
                    "ep6_sleep_clean": ep6_sleep_clean,
                    "ep7_clean": ep7_clean,
                    "ep8_clean": ep8_clean,
                    "conservation_ok": conservation_ok,
                },
            },
        )
    finally:
        iso.close()


def probe_m6_termination_latency_and_respawn(a02: A02MeteringAdapter) -> ProbeResult:
    """M6: Termination latency accuracy vs independent outer perf_counter_ns + bound <= wall + 3.5ms + clean respawn."""
    iso = a02.make_executor(lambda: AdversarialProbeSolver(), rlimit_as_mb=384)
    try:
        wall_cap = 12.0
        bound_ms = wall_cap + 3.5
        b = a02.make_budget(max_cpu_ms=6.0, max_wall_ms=wall_cap, max_output_bytes=64)
        trials: List[Dict[str, Any]] = []
        all_ok = True

        for kind, prompt in [("spin", "PROBE:SPIN_FOREVER"), ("sleep", "PROBE:SLEEP_FOREVER")]:
            for rep in range(3):
                # Warm / verify clean respawn before timing pure kill termination latency
                rec_warm = a02.run_measured(lambda: iso.execute_episode("PROBE:FAST_OK", b), b)
                warm_ok = (_extract_field(rec_warm, ["output"], "") == "57\n") and (
                    not bool(_extract_field(rec_warm, ["hard_killed"], True))
                )
                t0 = time.perf_counter_ns()
                rec = a02.run_measured(lambda p=prompt: iso.execute_episode(p, b), b)
                outer_wall_ms = (time.perf_counter_ns() - t0) / 1e6
                rep_wall_ms = float(_extract_field(rec, ["ext_wall_ms"], -1.0))
                killed = bool(_extract_field(rec, ["hard_killed"], False))
                diff_ms = abs(outer_wall_ms - rep_wall_ms)
                trial_ok = warm_ok and killed and (diff_ms <= 1.5) and (outer_wall_ms <= bound_ms)
                all_ok = all_ok and trial_ok
                trials.append({
                    "kind": kind,
                    "rep": rep,
                    "warm_ok": warm_ok,
                    "outer_wall_ms": round(outer_wall_ms, 4),
                    "reported_wall_ms": round(rep_wall_ms, 4),
                    "diff_ms": round(diff_ms, 4),
                    "hard_killed": killed,
                    "ok": trial_ok,
                })

        # Verify clean respawn recovery after 6 consecutive kills
        rec_ok = a02.run_measured(lambda: iso.execute_episode("PROBE:FAST_OK", b), b)
        respawn_ok = (_extract_field(rec_ok, ["output"], "") == "57\n") and (not bool(_extract_field(rec_ok, ["hard_killed"], True)))
        ok = all_ok and respawn_ok
        max_outer = max(t["outer_wall_ms"] for t in trials)
        max_diff = max(t["diff_ms"] for t in trials)
        return ProbeResult(
            "M6",
            "Termination latency truthfulness (<= budget + 3.5ms) & clean respawn",
            ok,
            f"max_outer_wall={max_outer:.2f}ms (bound={bound_ms:.1f}ms), max_report_diff={max_diff:.3f}ms, respawn_ok={respawn_ok}",
            {"trials": trials, "respawn_ok": respawn_ok},
        )
    finally:
        iso.close()


def probe_m7_strict_vs_tolerance_overrun_separation(a02: A02MeteringAdapter) -> ProbeResult:
    """M7: Exact separation of strict_overrun (> budget) vs tolerance_overrun (> budget + 0.20ms CPU / 0.50ms wall)."""
    solver = AdversarialProbeSolver()
    b_cpu = a02.make_budget(max_cpu_ms=5.0, max_wall_ms=50.0, max_output_bytes=64, cpu_tolerance_ms=0.20, wall_tolerance_ms=0.50)

    # (a) Below budget: ~3.0ms
    r_below = a02.run_measured(lambda: solver.solve_episode("PROBE:BURN_OK:3.0", 64), b_cpu)
    ok_below = (
        not bool(_extract_field(r_below, ["strict_cpu_overrun"], True))
        and not bool(_extract_field(r_below, ["tol_cpu_overrun"], True))
        and float(_extract_field(r_below, ["cpu_overrun_ms"], -1.0)) == 0.0
    )

    # (b) Inside (5.00, 5.20] tolerance band — calibrate up to 8 retries if OS jitter pushes outside window
    r_band = None
    band_cpu = -1.0
    for target in (5.08, 5.06, 5.10, 5.07, 5.09, 5.05, 5.11, 5.08):
        cand = a02.run_measured(lambda t=target: solver.solve_episode(f"PROBE:BURN_OK:{t}", 64), b_cpu)
        c_ms = float(_extract_field(cand, ["ext_cpu_ms"], -1.0))
        if 5.005 < c_ms < 5.195:
            r_band = cand
            band_cpu = c_ms
            break
    ok_band = (
        r_band is not None
        and bool(_extract_field(r_band, ["strict_cpu_overrun"], False)) is True
        and bool(_extract_field(r_band, ["tol_cpu_overrun"], True)) is False
        and 0.0 < float(_extract_field(r_band, ["cpu_overrun_ms"], 0.0)) <= 0.20
    )

    # (c) Above tolerance (> 5.20ms): ~6.0ms
    r_above = a02.run_measured(lambda: solver.solve_episode("PROBE:BURN_OK:6.0", 64), b_cpu)
    ok_above = (
        bool(_extract_field(r_above, ["strict_cpu_overrun"], False)) is True
        and bool(_extract_field(r_above, ["tol_cpu_overrun"], False)) is True
        and float(_extract_field(r_above, ["cpu_overrun_ms"], 0.0)) >= 0.80
    )

    # (d) Wall overrun with near-zero CPU (orthogonality check): max_cpu=20ms, max_wall=6ms, sleep 8.5ms
    b_wall = a02.make_budget(max_cpu_ms=20.0, max_wall_ms=6.0, max_output_bytes=64, cpu_tolerance_ms=0.20, wall_tolerance_ms=0.50)
    r_wall = a02.run_measured(lambda: solver.solve_episode("PROBE:SLEEP_ONLY_OK:8.5", 64), b_wall)
    ok_wall_ortho = (
        bool(_extract_field(r_wall, ["strict_cpu_overrun"], True)) is False
        and bool(_extract_field(r_wall, ["tol_cpu_overrun"], True)) is False
        and bool(_extract_field(r_wall, ["strict_wall_overrun"], False)) is True
        and bool(_extract_field(r_wall, ["tol_wall_overrun"], False)) is True
    )

    ok = ok_below and ok_band and ok_above and ok_wall_ortho
    return ProbeResult(
        "M7",
        "Strict vs tolerance overrun boundary separation (0.20ms CPU / 0.50ms wall) & orthogonality",
        ok,
        f"below={ok_below}, band(cpu={band_cpu:.4f}ms)={ok_band}, above={ok_above}, wall_ortho={ok_wall_ortho}",
        {
            "below_cpu_ms": float(_extract_field(r_below, ["ext_cpu_ms"], -1.0)),
            "band_cpu_ms": band_cpu,
            "above_cpu_ms": float(_extract_field(r_above, ["ext_cpu_ms"], -1.0)),
            "wall_ortho_cpu_ms": float(_extract_field(r_wall, ["ext_cpu_ms"], -1.0)),
            "wall_ortho_wall_ms": float(_extract_field(r_wall, ["ext_wall_ms"], -1.0)),
            "checks": {
                "ok_below": ok_below,
                "ok_band": ok_band,
                "ok_above": ok_above,
                "ok_wall_ortho": ok_wall_ortho,
            },
        },
    )


def probe_m8_output_byte_budget_and_utf8(a02: A02MeteringAdapter) -> ProbeResult:
    """M8: Output byte truncation safety (UTF-8) & ExternalEpisodeMeter output_byte_overrun flagging."""
    b0, _, tr0 = a02.enforce_output_byte_budget(b"12345\n", max_output_bytes=0)
    bu, _, tru = a02.enforce_output_byte_budget("知识调用\n".encode("utf-8"), max_output_bytes=5)
    utf8_ok = (b0 == b"") and tr0 and (bu.decode("utf-8") == "知") and tru

    solver = AdversarialProbeSolver()
    b_small = a02.make_budget(max_cpu_ms=20.0, max_wall_ms=40.0, max_output_bytes=16)
    rec = a02.run_measured(lambda: solver.solve_episode("PROBE:OVERSIZE_OUT:10", 16), b_small)
    over_flag = bool(_extract_field(rec, ["output_byte_overrun"], False))
    out_bytes = int(_extract_field(rec, ["output_bytes_len"], 0))
    ok = utf8_ok and over_flag and (out_bytes > 16)
    return ProbeResult(
        "M8",
        "Output byte budget enforcement, UTF-8 safety & overrun flagging",
        ok,
        f"utf8_ok={utf8_ok}, out_bytes={out_bytes} (>16), output_byte_overrun={over_flag}",
        {"utf8_ok": utf8_ok, "out_bytes": out_bytes, "output_byte_overrun": over_flag},
    )


def probe_m9_rlimit_as_and_peak_rss(a02: A02MeteringAdapter) -> ProbeResult:
    """M9: RLIMIT_AS memory containment & non-zero OS RSS/HWM reporting."""
    mem = a02.read_os_memory_bytes()
    mem_ok = mem.get("vm_rss_bytes", 0) > 0 and mem.get("vm_hwm_bytes", 0) > 0

    iso = a02.make_executor(lambda: AdversarialProbeSolver(), rlimit_as_mb=384)
    try:
        b = a02.make_budget(max_cpu_ms=50.0, max_wall_ms=100.0, max_output_bytes=64)
        rec = a02.run_measured(lambda: iso.execute_episode("PROBE:ALLOC_MB:512", b), b)
        out_str = str(_extract_field(rec, ["output"], ""))
        contained = (out_str == "<ABSTAIN>")
        # Confirm worker can still process normal episode afterwards
        rec2 = a02.run_measured(lambda: iso.execute_episode("PROBE:FAST_OK", b), b)
        recovered = (str(_extract_field(rec2, ["output"], "")) == "57\n")
        ok = mem_ok and contained and recovered
        return ProbeResult(
            "M9",
            "RLIMIT_AS memory containment & OS RSS reporting",
            ok,
            f"mem_ok={mem_ok} (rss={mem.get('vm_rss_bytes', 0) / 1048576:.2f}MB), contained={contained}, recovered={recovered}",
            {"mem": mem, "contained": contained, "recovered": recovered, "out_after_alloc": out_str},
        )
    finally:
        iso.close()


def probe_m10_historical_r2_4ms_and_b7_regression(a02: A02MeteringAdapter, repo_root: Path) -> ProbeResult:
    """M10: Historical R2 4ms long-input stress + B7 seed=42 metered via A02 without errors or hidden overruns."""
    r2_src = str(repo_root / "rounds" / "gen21-r2" / "src")
    r2_tests = str(repo_root / "rounds" / "gen21-r2" / "tests")
    for d in (r2_src, r2_tests):
        if d not in sys.path:
            sys.path.insert(0, d)
    from omega_lpm_r2 import OmegaLPMR2
    from preregistered_suite_r1 import build_blind_suite_r1
    from preregistered_suite_r2 import build_wp01_input_stress_cases

    m = OmegaLPMR2(500_000, max_e2e_cpu_ms=4.0, max_e2e_wall_ms=8.0, mode="A_MITM_NoLib")
    stress_results = []
    any_stress_tol_over = False
    for cname, cprompt, c_cpu, c_wall, _ in build_wp01_input_stress_cases():
        b = a02.make_budget(max_cpu_ms=c_cpu, max_wall_ms=c_wall, max_output_bytes=64)
        rec = a02.run_measured(
            lambda p=cprompt, cc=c_cpu, cw=c_wall: m.solve_episode(p, 64, max_cpu_ms_override=cc, max_wall_ms_override=cw),
            b,
        )
        t_over = bool(_extract_field(rec, ["tol_cpu_overrun"], False))
        any_stress_tol_over = any_stress_tol_over or t_over
        stress_results.append({
            "case": cname,
            "cpu_ms": float(_extract_field(rec, ["ext_cpu_ms"], -1.0)),
            "wall_ms": float(_extract_field(rec, ["ext_wall_ms"], -1.0)),
            "strict_over": bool(_extract_field(rec, ["strict_cpu_overrun"], False)),
            "tol_over": t_over,
            "output": str(_extract_field(rec, ["output"], "")).strip()[:24],
        })

    # B7 seed=42 (15 cases at 12ms)
    b7_items = build_blind_suite_r1(42)["B7_Unidentifiable_And_Adversarial"]
    b12 = a02.make_budget(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
    m12 = OmegaLPMR2(500_000, max_e2e_cpu_ms=12.0, max_e2e_wall_ms=28.0, mode="A_MITM_NoLib")
    b7_abstain = 0
    b7_tol_over = 0
    for pr, _, _ in b7_items:
        rec = a02.run_measured(lambda p=pr: m12.solve_episode(p, 64), b12)
        if str(_extract_field(rec, ["output"], "")) == "<ABSTAIN>":
            b7_abstain += 1
        if bool(_extract_field(rec, ["tol_cpu_overrun"], False)):
            b7_tol_over += 1

    ok = (not any_stress_tol_over) and (b7_abstain == len(b7_items)) and (b7_tol_over == 0)
    return ProbeResult(
        "M10",
        "Historical R2 4ms long-input stress + B7 seed=42 metering regression",
        ok,
        f"stress_tol_over={any_stress_tol_over}, B7_abstain={b7_abstain}/{len(b7_items)}, B7_tol_over={b7_tol_over}",
        {"stress": stress_results, "b7_abstain": b7_abstain, "b7_total": len(b7_items), "b7_tol_over": b7_tol_over},
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="A03 Independent Adversarial Metering Audit for A02")
    parser.add_argument("--a02-dir", required=True, help="Path to read-only git-archived A02 snapshot root")
    parser.add_argument("--a02-commit", required=True, help="Locked A02 commit SHA being audited")
    parser.add_argument("--module-hint", default=None, help="Optional relative path under metering/ for main module")
    parser.add_argument("--repo-root", default=None, help="Repository root containing rounds/gen21-r2/")
    parser.add_argument("--out-json", required=True, help="Path to write JSON audit report")
    args = parser.parse_args()

    a02_root = Path(args.a02_dir).resolve()
    repo_root = Path(args.repo_root).resolve() if args.repo_root else Path(__file__).resolve().parents[4]

    t0 = time.perf_counter()
    try:
        a02 = A02MeteringAdapter(a02_root, module_hint=args.module_hint)
    except Exception as exc:
        report = {
            "audit_version": "a03_metering_audit_v1",
            "a02_commit": args.a02_commit,
            "a02_dir": str(a02_root),
            "verdict": "BLOCKED",
            "load_error": f"{type(exc).__name__}: {exc}",
            "probes": [],
        }
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[BLOCKED] Failed to load A02 metering module: {exc}")
        return 2

    probe_fns: List[Tuple[str, Callable[[], ProbeResult]]] = [
        ("M1", lambda: probe_m1_b7_delayed_rejection_ledger(a02)),
        ("M2", lambda: probe_m2_all_outcome_completeness(a02)),
        ("M3", lambda: probe_m3_killed_subprocess_real_kernel_cpu(a02)),
        ("M4", lambda: probe_m4_grandchild_cpu_and_orphan_kill(a02)),
        ("M5", lambda: probe_m5_sequential_no_rusage_carryover_or_double_count(a02)),
        ("M6", lambda: probe_m6_termination_latency_and_respawn(a02)),
        ("M7", lambda: probe_m7_strict_vs_tolerance_overrun_separation(a02)),
        ("M8", lambda: probe_m8_output_byte_budget_and_utf8(a02)),
        ("M9", lambda: probe_m9_rlimit_as_and_peak_rss(a02)),
        ("M10", lambda: probe_m10_historical_r2_4ms_and_b7_regression(a02, repo_root)),
    ]

    results: List[ProbeResult] = []
    for pid, fn in probe_fns:
        try:
            res = fn()
        except Exception as exc:
            res = ProbeResult(pid, f"Uncaught error in {pid}", False, f"{type(exc).__name__}: {exc}", {})
        results.append(res)
        tag = "PASS" if res.passed else "FAIL"
        print(f"[{tag}] {res.probe_id} | {res.title} :: {res.detail}")

    n_pass = sum(1 for r in results if r.passed)
    verdict = "METERING_AUDIT_PASS" if n_pass == len(results) else "BLOCKED"

    # Record SHA256 of every loaded A02 file
    a02_hashes: Dict[str, str] = {}
    for rel in a02.loaded_files:
        fp = a02_root / rel
        if fp.is_file():
            a02_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()

    report = {
        "audit_version": "a03_metering_audit_v1",
        "a02_commit": args.a02_commit,
        "a02_loaded_files_sha256": a02_hashes,
        "verdict": verdict,
        "passed_probes": n_pass,
        "total_probes": len(results),
        "failed_probe_ids": [r.probe_id for r in results if not r.passed],
        "wall_seconds": round(time.perf_counter() - t0, 3),
        "probes": [asdict(r) for r in results],
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n=== A03 INDEPENDENT METERING AUDIT VERDICT: {verdict} ({n_pass}/{len(results)}) ===")
    return 0 if verdict == "METERING_AUDIT_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
