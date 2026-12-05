"""PROJECT Ω — G4-R2 / T03: Deterministic Non-Timed Functional Tests for Bounded Quantum Prototype.

Verifies (strictly non-timed functional invariants — NO timing pass thresholds):
1. Useful work completion: short cooperative quantum task finishes all quanta, returns exact
   deterministic output, stays warm (`hard_killed=False`, `worker_recycled=False`), reports
   `effective_work_units == target_quanta`.
2. Graceful cooperative early-stop: long cooperative quantum task stops cleanly via internal
   cooperative reserve (`status == "COOP_EARLY_STOP"`, `effective_work_units > 0`, `hard_killed=False`,
   `worker_recycled=False`, zero SIGKILL teardown) while formal `watchdog_headroom_ms == 0.0` stays intact.
3. Transparent conservative admission rejection (CE-2): infeasible quantum/budget pair is rejected
   explicitly (`status == "ADMISSION_REJECTED"`, `admission_rejection_rate > 0`, never silently dropped).
4. Non-cooperative OS isolation backstop counterexample (CE-1): rogue task that ignores quantum
   checkpoints and spins infinitely STILL gets caught by cgroup v2 `WATCHDOG_CPU_LIMIT` + `cgroup.kill`
   (`status == "OS_HARD_KILLED"`, `hard_killed=True`, `worker_recycled=True`, `0` orphans).
5. Full conserved ledger summary (`all_conserved=True`, `lifecycle_completeness_status="COMPLETE"`).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
G4_R2_DIR = TESTS_DIR.parent
sys.path.insert(0, str(G4_R2_DIR / "prototype"))

import bounded_quantum_controller as bqc


def _expected_hash_output(target_quanta: int, iters_per_quantum: int, seed: int) -> str:
    task = bqc.IterativeHashQuantumTask(
        target_quanta=target_quanta, iters_per_quantum=iters_per_quantum, seed=seed
    )
    st = task.init_state()
    out = None
    for _ in range(target_quanta):
        st, _, _, out = task.step_quantum(st)
    assert out is not None
    return out


def main() -> None:
    rt_mod = bqc._load_g4_r2_runtime()
    before_children = rt_mod._read_direct_children(os.getpid())

    b_gen = rt_mod.EpisodeBudgetSpec(max_cpu_ms=40.0, max_wall_ms=100.0, max_output_bytes=64)
    b_coop = rt_mod.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=40.0, max_output_bytes=64)
    b_kill = rt_mod.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0, max_output_bytes=64)
    b_tight = rt_mod.EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=12.0, max_output_bytes=64)
    assert (
        b_gen.watchdog_headroom_ms == 0.0
        and b_coop.watchdog_headroom_ms == 0.0
        and b_kill.watchdog_headroom_ms == 0.0
        and b_tight.watchdog_headroom_ms == 0.0
    )

    # Reserve explicitly accounts for Q_max + parent_monitor + IPC + WorkerStateGuard (T01 Eq. 1/2)
    reserve_ok = bqc.CooperativeQuantumReserve(
        coop_reserve_cpu_ms=3.0,
        coop_reserve_wall_ms=6.0,
        declared_max_quantum_cpu_ms=0.25,
        declared_max_quantum_wall_ms=0.50,
    )
    reserve_kill_ce1 = bqc.CooperativeQuantumReserve(
        coop_reserve_cpu_ms=1.5,
        coop_reserve_wall_ms=4.0,
        declared_max_quantum_cpu_ms=0.25,
        declared_max_quantum_wall_ms=0.50,
    )
    reserve_infeasible = bqc.CooperativeQuantumReserve(
        coop_reserve_cpu_ms=0.8,
        coop_reserve_wall_ms=2.0,
        declared_max_quantum_cpu_ms=1.5,  # 2.0 - 0.8 = 1.2 < 1.5 -> mathematically infeasible!
        declared_max_quantum_wall_ms=0.5,
    )

    with rt_mod.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        runtime.warm_start(reason="T03_PROTOTYPE_WARM_START")
        ctrl = bqc.BoundedQuantumController(runtime, run_label="t03_functional_demo")

        # 1. Cooperative solvable task completes exact work on warm worker (no SIGKILL, no recycle)
        exp_out = _expected_hash_output(target_quanta=5, iters_per_quantum=600, seed=7)
        o1 = ctrl.run_task(
            bqc.IterativeHashQuantumTask(target_quanta=5, iters_per_quantum=600, seed=7),
            b_gen,
            reserve_ok,
            episode_id="t03_coop_complete",
            expected_output=exp_out,
        )
        assert o1.status == "COMPLETED"
        assert o1.admitted is True
        assert o1.effective_work_units == 5 and o1.quanta_executed == 5
        assert o1.output == exp_out
        assert o1.hard_killed is False and o1.worker_recycled is False
        assert o1.record.outcome_class == "CORRECT"

        # 2. Cooperative long task yields gracefully at internal reserve (real partial work > 0, zero SIGKILL!)
        o2 = ctrl.run_task(
            bqc.IterativeHashQuantumTask(target_quanta=200_000, iters_per_quantum=800, seed=11),
            b_coop,
            reserve_ok,
            episode_id="t03_coop_early_stop",
        )
        assert o2.status == "COOP_EARLY_STOP", f"Expected COOP_EARLY_STOP, got {o2.status} ({o2.record.termination_reason})"
        assert o2.effective_work_units > 0, "Graceful stop must report real completed work units (> 0)"
        assert o2.hard_killed is False, "Cooperative early stop must NOT trigger SIGKILL!"
        assert o2.worker_recycled is False, "Cooperative early stop must keep warm worker alive!"
        assert o2.output == "<ABSTAIN>"
        assert o2.record.worker_instance_id == o1.record.worker_instance_id, "Worker should be reused warm!"

        # 3. Counterexample CE-2: Infeasible quantum rejected transparently by admission gate
        o3 = ctrl.run_task(
            bqc.IterativeHashQuantumTask(target_quanta=3, iters_per_quantum=600, seed=13),
            b_tight,
            reserve_infeasible,
            episode_id="t03_infeasible_reject",
        )
        assert o3.status == "ADMISSION_REJECTED"
        assert o3.admitted is False
        assert o3.admission_reject_reason is not None and "INFEASIBLE_CPU_BUDGET" in o3.admission_reject_reason
        assert o3.effective_work_units == 0
        assert o3.record is None

        # 4. Counterexample CE-1: Non-cooperative rogue task violating quantum bound -> caught by OS cgroup.kill!
        o4 = ctrl.run_task(
            bqc.IterativeHashQuantumTask(
                target_quanta=10, iters_per_quantum=400, seed=19, rogue_noncooperative_at_quantum=1
            ),
            b_kill,
            reserve_kill_ce1,
            episode_id="t03_rogue_noncoop_ce1",
        )
        assert o4.status == "OS_HARD_KILLED"
        assert o4.hard_killed is True
        assert o4.worker_recycled is True
        assert o4.record.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert o4.record.cgroup_procs_remaining_after_cleanup == 0
        assert o4.record.worker_children_rusage_delta_ns is None  # F01 invariant intact!

    assert rt_mod._read_direct_children(os.getpid()) == before_children, "Orphan process leaked!"

    lc = runtime.lifecycle_summary()
    summary = ctrl.summarize(runtime_lifecycle=lc)
    assert summary["total_submitted_tasks"] == 4
    assert summary["admitted_tasks"] == 3
    assert summary["admission_rejected_tasks"] == 1
    assert summary["completed_tasks"] == 1
    assert summary["coop_early_stopped_tasks"] == 1
    assert summary["os_hard_killed_tasks"] == 1
    assert summary["total_effective_work_units"] > 5
    assert summary["admission_rejection_rate"] == 0.25
    assert summary["ledger_conservation_check"]["all_conserved"] is True
    assert summary["ledger_global"]["lifecycle_completeness_status"] == "COMPLETE"

    report = {
        "episodes": [
            {
                "id": o.episode_id,
                "status": o.status,
                "admitted": o.admitted,
                "work_units": o.effective_work_units,
                "hard_killed": o.hard_killed,
                "worker_recycled": o.worker_recycled,
                "combined_cpu_ms": o.combined_cpu_ms,
                "measured_wall_ms": o.measured_wall_ms,
            }
            for o in ctrl.outcomes
        ],
        "summary": {
            k: v for k, v in summary.items() if k not in ("ledger_global", "ledger_conservation_check")
        },
        "all_conserved": summary["ledger_conservation_check"]["all_conserved"],
        "lifecycle_completeness_status": summary["ledger_global"]["lifecycle_completeness_status"],
    }
    print(json.dumps(report, indent=2))
    print("[PASS] ALL G4-R2 T03 BOUNDED-QUANTUM PROTOTYPE FUNCTIONAL & COUNTEREXAMPLE TESTS PASSED")


if __name__ == "__main__":
    main()
