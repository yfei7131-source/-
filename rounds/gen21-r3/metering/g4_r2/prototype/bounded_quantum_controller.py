"""PROJECT Ω — G4-R2 / T03: Bounded Compute Quantum & Checkpoint Research Prototype.

Isolated research prototype under `rounds/gen21-r3/metering/g4_r2/prototype/`.
Does NOT modify locked `v1.1`, `RT-P01`, or formal `EpisodeBudgetSpec.watchdog_headroom_ms = 0.0`.

Implements Mechanism B + C (+ explicit D admission):
- Cooperative bounded-quantum execution with pre-quantum internal reserve check and graceful
  IPC checkpoint yield (`<ABSTAIN>`, zero SIGKILL teardown, zero worker respawn).
- Non-cooperative OS isolation backstop via `g4_r2` `PersistentCgroupWorkerRuntime` (delegated
  cgroup v2 `cpu.stat` + `cgroup.kill`, `watchdog_headroom_ms = 0.0`, 10-invariant `WorkerStateGuard`).
- Transparent upfront feasibility admission + full reporting of effective completed work units,
  early-stop rate, admission rejection rate, hard-kill rate, and conserved ledger summary.
"""

from __future__ import annotations

import importlib.util
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple


def _load_g4_r2_runtime() -> Any:
    mod_name = "g4_r2_persistent_worker_runtime"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    rt_path = Path(__file__).resolve().parent.parent / "rt_p01_candidate" / "persistent_worker_runtime.py"
    spec = importlib.util.spec_from_file_location(mod_name, str(rt_path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


# ============================================================================
# Cooperative Bounded-Quantum Task Specification (Picklable for Worker IPC)
# ============================================================================

@dataclass(frozen=True)
class CooperativeQuantumReserve:
    """Explicit research-only internal cooperative stop reserve (NOT formal watchdog_headroom_ms).

    Must satisfy: reserve >= declared_max_quantum + fixed_monitoring_margin so the worker
    yields gracefully before exhausting the outer EpisodeBudgetSpec.
    """
    coop_reserve_cpu_ms: float
    coop_reserve_wall_ms: float
    declared_max_quantum_cpu_ms: float
    declared_max_quantum_wall_ms: float

    def __post_init__(self) -> None:
        if self.coop_reserve_cpu_ms < 0 or self.coop_reserve_wall_ms < 0:
            raise ValueError("coop_reserve_* must be >= 0")
        if self.declared_max_quantum_cpu_ms <= 0 or self.declared_max_quantum_wall_ms <= 0:
            raise ValueError("declared_max_quantum_* must be > 0")


class IterativeHashQuantumTask:
    """Deterministic cooperative quantum workload: performs `target_quanta` bounded compute chunks.

    Each quantum runs a fixed deterministic LCG/hash loop (`iters_per_quantum`) representing real
    algorithmic compute units, and supports exact resumption from checkpoint state.
    """

    def __init__(
        self,
        *,
        target_quanta: int,
        iters_per_quantum: int = 800,
        seed: int = 42,
        rogue_noncooperative_at_quantum: Optional[int] = None,
    ) -> None:
        if target_quanta <= 0:
            raise ValueError("target_quanta must be > 0")
        self.target_quanta = int(target_quanta)
        self.iters_per_quantum = int(iters_per_quantum)
        self.seed = int(seed)
        # Explicit counterexample hook: if set, ignores quantum bound and spins infinitely!
        self.rogue_noncooperative_at_quantum = rogue_noncooperative_at_quantum

    def init_state(self) -> Dict[str, int]:
        return {"acc": (self.seed * 2654435761) & 0xFFFFFFFF, "done_quanta": 0}

    def step_quantum(self, state: Dict[str, int]) -> Tuple[Dict[str, int], int, bool, Optional[str]]:
        q_idx = state["done_quanta"]
        if self.rogue_noncooperative_at_quantum is not None and q_idx == self.rogue_noncooperative_at_quantum:
            # Counterexample CE-1: violates cooperative quantum contract -> must be caught by OS cgroup.kill!
            x = state["acc"]
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

        x = state["acc"]
        for _ in range(self.iters_per_quantum):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        done_q = q_idx + 1
        new_state = {"acc": x, "done_quanta": done_q}
        is_done = done_q >= self.target_quanta
        out = f"{x}\n" if is_done else None
        return new_state, 1, is_done, out


class _WorkerQuantumCallable:
    """Picklable worker-side cooperative quantum executor (runs inside isolated cgroup v2 worker)."""

    def __init__(
        self,
        task: IterativeHashQuantumTask,
        *,
        budget_cpu_ms: Optional[float],
        budget_wall_ms: Optional[float],
        reserve: CooperativeQuantumReserve,
    ) -> None:
        self.task = task
        self.budget_cpu_ms = budget_cpu_ms
        self.budget_wall_ms = budget_wall_ms
        self.reserve = reserve

    def __call__(self) -> Dict[str, Any]:
        t0_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        t0_wall_ns = time.perf_counter_ns()

        stop_cpu_ns: Optional[int] = None
        if self.budget_cpu_ms is not None:
            stop_cpu_ns = max(0, int(round((self.budget_cpu_ms - self.reserve.coop_reserve_cpu_ms) * 1_000_000.0)))
        stop_wall_ns: Optional[int] = None
        if self.budget_wall_ms is not None:
            stop_wall_ns = max(0, int(round((self.budget_wall_ms - self.reserve.coop_reserve_wall_ms) * 1_000_000.0)))

        state = self.task.init_state()
        total_work_units = 0
        quanta_executed = 0
        max_quantum_cpu_ns = 0
        stop_reason = "COMPLETED"
        final_output = "<ABSTAIN>"

        while True:
            elapsed_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_cpu_ns
            elapsed_wall_ns = time.perf_counter_ns() - t0_wall_ns

            if stop_cpu_ns is not None and elapsed_cpu_ns >= stop_cpu_ns:
                stop_reason = "COOP_CPU_RESERVE_STOP"
                break
            if stop_wall_ns is not None and elapsed_wall_ns >= stop_wall_ns:
                stop_reason = "COOP_WALL_RESERVE_STOP"
                break

            q0_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            state, work_units, is_done, out = self.task.step_quantum(state)
            q_cpu_ns = max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - q0_cpu_ns)
            max_quantum_cpu_ns = max(max_quantum_cpu_ns, q_cpu_ns)
            total_work_units += int(work_units)
            quanta_executed += 1

            if is_done:
                final_output = out if out is not None else "<ABSTAIN>"
                stop_reason = "COMPLETED"
                break

        e2e_cpu_ms = (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_cpu_ns) / 1e6
        e2e_wall_ms = (time.perf_counter_ns() - t0_wall_ns) / 1e6
        channel = "COOP_QUANTUM_COMPLETED" if stop_reason == "COMPLETED" else "COOP_QUANTUM_CHECKPOINT_STOP"
        # Encode compact telemetry in channel string (read by controller without altering RtP01EpisodeRecord schema)
        meta_channel = (
            f"{channel}|work={total_work_units}|quanta={quanta_executed}"
            f"|max_q_ns={max_quantum_cpu_ns}|reason={stop_reason}"
        )
        return {
            "output": final_output,
            "channel": meta_channel,
            "e2e_cpu_ms": round(e2e_cpu_ms, 4),
            "e2e_wall_ms": round(e2e_wall_ms, 4),
        }


# ============================================================================
# Admission & Outcome Tracking (Transparent Work + Rejection Accounting)
# ============================================================================

@dataclass
class BoundedQuantumEpisodeOutcome:
    episode_id: str
    status: str  # "COMPLETED" | "COOP_EARLY_STOP" | "ADMISSION_REJECTED" | "OS_HARD_KILLED" | "RUNTIME_EXCEPTION"
    admitted: bool
    admission_reject_reason: Optional[str]
    effective_work_units: int
    quanta_executed: int
    max_observed_quantum_cpu_ns: Optional[int]
    hard_killed: bool
    worker_recycled: bool
    combined_cpu_ms: Optional[float]
    measured_wall_ms: Optional[float]
    output: str
    record: Optional[Any]


def _parse_meta_channel(channel: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {"base": channel, "work": 0, "quanta": 0, "max_q_ns": None, "reason": None}
    if "|" not in channel:
        return out
    parts = channel.split("|")
    out["base"] = parts[0]
    for tok in parts[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            if k in ("work", "quanta", "max_q_ns"):
                try:
                    out[k] = int(v)
                except ValueError:
                    pass
            else:
                out[k] = v
    return out


class BoundedQuantumController:
    """Mechanism B+C+D research controller wrapping g4_r2 PersistentCgroupWorkerRuntime."""

    def __init__(self, runtime: Any, *, run_label: str = "g4_r2_t03_prototype") -> None:
        self.rt_mod = _load_g4_r2_runtime()
        self.runtime = runtime
        self.ledger = self.rt_mod.RtP01Ledger(run_label=run_label, learn_calib_cpu_ms=0.0)
        self.outcomes: List[BoundedQuantumEpisodeOutcome] = []

    def check_admission(self, budget: Any, reserve: CooperativeQuantumReserve) -> Tuple[bool, Optional[str]]:
        """Explicit conservative admission check (Option D): never launch mathematically infeasible tasks.

        Condition (T01 Eq. 2):
          usable_cpu = budget.max_cpu_ms - reserve.coop_reserve_cpu_ms >= reserve.declared_max_quantum_cpu_ms
          usable_wall = budget.max_wall_ms - reserve.coop_reserve_wall_ms >= reserve.declared_max_quantum_wall_ms
        """
        if budget.watchdog_headroom_ms != 0.0:
            raise ValueError(
                f"Formal watchdog_headroom_ms must remain 0.0 (got {budget.watchdog_headroom_ms})"
            )
        if budget.max_cpu_ms is not None:
            usable_cpu = budget.max_cpu_ms - reserve.coop_reserve_cpu_ms
            if usable_cpu < reserve.declared_max_quantum_cpu_ms:
                return (
                    False,
                    f"INFEASIBLE_CPU_BUDGET: usable_cpu={usable_cpu:.3f}ms "
                    f"(B={budget.max_cpu_ms} - H_coop={reserve.coop_reserve_cpu_ms}) "
                    f"< Q_max={reserve.declared_max_quantum_cpu_ms}ms",
                )
        if budget.max_wall_ms is not None:
            usable_wall = budget.max_wall_ms - reserve.coop_reserve_wall_ms
            if usable_wall < reserve.declared_max_quantum_wall_ms:
                return (
                    False,
                    f"INFEASIBLE_WALL_BUDGET: usable_wall={usable_wall:.3f}ms "
                    f"(B={budget.max_wall_ms} - H_coop={reserve.coop_reserve_wall_ms}) "
                    f"< Q_max={reserve.declared_max_quantum_wall_ms}ms",
                )
        return True, None

    def run_task(
        self,
        task: IterativeHashQuantumTask,
        budget: Any,
        reserve: CooperativeQuantumReserve,
        *,
        episode_id: str,
        category: str = "t03_bounded_quantum",
        expected_output: Optional[str] = None,
    ) -> BoundedQuantumEpisodeOutcome:
        admitted, rej_reason = self.check_admission(budget, reserve)
        if not admitted:
            outcome = BoundedQuantumEpisodeOutcome(
                episode_id=episode_id,
                status="ADMISSION_REJECTED",
                admitted=False,
                admission_reject_reason=rej_reason,
                effective_work_units=0,
                quanta_executed=0,
                max_observed_quantum_cpu_ns=None,
                hard_killed=False,
                worker_recycled=False,
                combined_cpu_ms=None,
                measured_wall_ms=None,
                output="<ABSTAIN>",
                record=None,
            )
            self.outcomes.append(outcome)
            return outcome

        fn = _WorkerQuantumCallable(
            task,
            budget_cpu_ms=budget.max_cpu_ms,
            budget_wall_ms=budget.max_wall_ms,
            reserve=reserve,
        )
        rec = self.runtime.run_callable(
            fn,
            budget,
            episode_id=episode_id,
            category=category,
            expected_output=expected_output,
        )
        self.ledger.record(rec)

        meta = _parse_meta_channel(rec.channel)
        if rec.hard_killed:
            status = "OS_HARD_KILLED"
        elif rec.exception_type is not None:
            status = "RUNTIME_EXCEPTION"
        elif meta["base"] == "COOP_QUANTUM_COMPLETED":
            status = "COMPLETED"
        else:
            status = "COOP_EARLY_STOP"

        outcome = BoundedQuantumEpisodeOutcome(
            episode_id=episode_id,
            status=status,
            admitted=True,
            admission_reject_reason=None,
            effective_work_units=int(meta["work"]),
            quanta_executed=int(meta["quanta"]),
            max_observed_quantum_cpu_ns=meta["max_q_ns"],
            hard_killed=rec.hard_killed,
            worker_recycled=rec.worker_recycled_after_episode,
            combined_cpu_ms=rec.combined_cpu_ms,
            measured_wall_ms=rec.measured_wall_ms,
            output=rec.output,
            record=rec,
        )
        self.outcomes.append(outcome)
        return outcome

    def summarize(self, *, runtime_lifecycle: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        total = len(self.outcomes)
        admitted_n = sum(1 for o in self.outcomes if o.admitted)
        rejected_n = sum(1 for o in self.outcomes if o.status == "ADMISSION_REJECTED")
        completed_n = sum(1 for o in self.outcomes if o.status == "COMPLETED")
        early_stop_n = sum(1 for o in self.outcomes if o.status == "COOP_EARLY_STOP")
        hard_killed_n = sum(1 for o in self.outcomes if o.status == "OS_HARD_KILLED")
        total_work = sum(o.effective_work_units for o in self.outcomes)

        ledger_summary = self.ledger.summarize(runtime_lifecycle=runtime_lifecycle)
        return {
            "total_submitted_tasks": total,
            "admitted_tasks": admitted_n,
            "admission_rejected_tasks": rejected_n,
            "completed_tasks": completed_n,
            "coop_early_stopped_tasks": early_stop_n,
            "os_hard_killed_tasks": hard_killed_n,
            "total_effective_work_units": total_work,
            "admission_rejection_rate": round(rejected_n / total, 4) if total > 0 else None,
            "non_completion_rate": round((total - completed_n) / total, 4) if total > 0 else None,
            "ledger_conservation_check": ledger_summary["conservation_check"],
            "ledger_global": ledger_summary["global_all_episodes"],
        }
