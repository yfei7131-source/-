"""PROJECT Ω / Gen-21-R3: Automated Unit & Adversarial Verification Suite for `resource_meter_r3.py`."""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path
from typing import Any, Dict

METERING_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = METERING_DIR.parent.parent.parent
sys.path.insert(0, str(METERING_DIR / "src"))

from resource_meter_r3 import (
    DEFAULT_CPU_TOLERANCE_MS,
    DEFAULT_WALL_TOLERANCE_MS,
    INTERFACE_VERSION,
    OUTCOME_CLASSES,
    PARETO_CPU_BUDGETS_MS,
    EpisodeBudgetSpec,
    FullPopulationLedger,
    SubprocessIsolatedRunner,
    _read_direct_children,
    enforce_output_byte_budget,
    evaluate_suite_full_population,
    meter_in_process,
    probe_platform_timing_capabilities,
)


def _burn_cpu_ms(target_ms: float) -> float:
    target_ns = int(round(target_ms * 1_000_000))
    t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    x = 1
    while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < target_ns:
        for _ in range(300):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) / 1e6


def test_01_platform_capabilities_and_frozen_protocol() -> None:
    caps = probe_platform_timing_capabilities()
    assert caps.interface_version == INTERFACE_VERSION
    assert PARETO_CPU_BUDGETS_MS == (2.0, 4.0, 8.0, 12.0, 20.0)
    assert DEFAULT_CPU_TOLERANCE_MS == 0.20
    assert DEFAULT_WALL_TOLERANCE_MS == 0.50
    assert caps.no_interpolation_or_estimation is True
    assert caps.clock_getcpuclockid_supported is True
    assert caps.pr_set_child_subreaper_supported is True
    assert caps.proc_task_children_supported is True
    print(f"[PASS] test_01_platform_capabilities_and_frozen_protocol (kernel={caps.kernel_release})")


def test_02_full_population_b7_inclusion_and_exact_conservation() -> None:
    """Defect 1 closure: B7 unidentifiable delayed rejection + exceptions + kills MUST be conserved in global totals."""
    ledger = FullPopulationLedger(run_label="conservation_unit")
    runner = SubprocessIsolatedRunner(pin_same_cpu=True)
    b_tight = EpisodeBudgetSpec(max_cpu_ms=1.0, max_wall_ms=15.0, max_output_bytes=64)
    b_norm = EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)

    # 1. CORRECT solvable
    ledger.record(meter_in_process(
        lambda: {"output": "42\n", "channel": "OK"},
        b_norm, episode_id="ep_correct", category="B1_Solvable", expected_output="42\n",
    ))
    # 2. WRONG solvable
    ledger.record(meter_in_process(
        lambda: {"output": "99\n", "channel": "OK"},
        b_norm, episode_id="ep_wrong", category="B1_Solvable", expected_output="42\n",
    ))
    # 3. ABSTAIN_SOLVABLE
    ledger.record(meter_in_process(
        lambda: {"output": "<ABSTAIN>", "channel": "ABSTAIN_NO_MDL_WINNER"},
        b_norm, episode_id="ep_abstain", category="B1_Solvable", expected_output="42\n",
    ))
    # 4. UNIDENTIFIABLE_ABSTAIN with DELIBERATE CPU OVERRUN (reproduces Defect 1 counterexample!)
    def _delayed_b7() -> Dict[str, Any]:
        dt = _burn_cpu_ms(2.5)
        return {"output": "<ABSTAIN>", "channel": "DELAYED_B7", "e2e_cpu_ms": dt}

    r_b7_over = meter_in_process(
        _delayed_b7, b_tight, episode_id="ep_b7_overrun",
        category="B7_Unidentifiable_And_Adversarial", is_unidentifiable=True,
    )
    assert r_b7_over.outcome_class == "UNIDENTIFIABLE_ABSTAIN"
    assert r_b7_over.strict_cpu_overrun is True
    assert r_b7_over.tolerance_cpu_overrun is True
    ledger.record(r_b7_over)

    # 5. UNIDENTIFIABLE_WRONG
    ledger.record(meter_in_process(
        lambda: {"output": "7\n", "channel": "FALSE_POS"},
        b_norm, episode_id="ep_b7_wrong",
        category="B7_Unidentifiable_And_Adversarial", is_unidentifiable=True,
    ))
    # 6. RUNTIME_EXCEPTION (after burning CPU)
    def _boom() -> Dict[str, Any]:
        _burn_cpu_ms(1.5)
        raise ZeroDivisionError("synthetic_div0")

    r_exc = meter_in_process(
        _boom, b_tight, episode_id="ep_exc", category="C_RuntimeErr", expected_output="1\n",
    )
    assert r_exc.outcome_class == "RUNTIME_EXCEPTION"
    assert r_exc.exception_type == "ZeroDivisionError"
    assert r_exc.strict_cpu_overrun is True
    ledger.record(r_exc)

    # 7. TIMEOUT_KILLED (non-cooperative busy loop)
    r_kill = runner.run_noncooperative_probe(
        "INFINITE_CPU",
        EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0, max_output_bytes=64),
        episode_id="ep_timeout_kill",
        category="D_NonCoopKill",
    )
    assert r_kill.outcome_class == "TIMEOUT_KILLED"
    assert r_kill.hard_killed is True
    assert r_kill.strict_cpu_overrun is True
    ledger.record(r_kill)

    # 8. SIGNAL_KILLED (process terminates from non-watchdog signal SIGUSR1; avoids Ubuntu apport core-dump handler on SIGABRT)
    def _self_sigusr1() -> Dict[str, Any]:
        os.kill(os.getpid(), signal.SIGUSR1)
        return {"output": "<ABSTAIN>"}

    r_sig = runner.run_callable(
        _self_sigusr1, b_norm, episode_id="ep_sigusr1", category="E_SignalKill",
    )
    assert r_sig.outcome_class == "SIGNAL_KILLED"
    assert r_sig.termination_signal == int(signal.SIGUSR1)
    ledger.record(r_sig)

    # 9. PROBE_COMPLETED
    r_probe = runner.run_noncooperative_probe(
        "PURE_CPU_BURN_MS", b_norm, episode_id="ep_probe", category="F_Probe",
        probe_params={"burn_cpu_ms": 0.5},
    )
    assert r_probe.outcome_class == "PROBE_COMPLETED"
    ledger.record(r_probe)

    summary = ledger.assert_conservation()
    g = summary["global_all_episodes"]
    assert g["total_episodes"] == 9
    assert set(summary["by_outcome_class"].keys()) == set(OUTCOME_CLASSES)
    # B7 overrun + exception overrun + timeout kill overrun MUST all appear in global total (>= 3)
    assert g["strict_cpu_overruns"] >= 3, f"Expected >= 3 global strict CPU overruns, got {g['strict_cpu_overruns']}"
    assert g["exceptions"] == 1
    assert g["hard_kills"] == 2
    assert g["any_estimated_cpu"] is False
    assert summary["conservation_check"]["all_conserved"] is True
    # Also verify exact integer ns conservation across all 3 partitions explicitly
    for part_name in ("by_category", "by_outcome_class", "by_task_domain"):
        part = summary[part_name]
        assert sum(v["total_measured_cpu_ns"] for v in part.values()) == g["total_measured_cpu_ns"]
        assert sum(v["strict_cpu_overruns"] for v in part.values()) == g["strict_cpu_overruns"]
        assert sum(v["tolerance_cpu_overruns"] for v in part.values()) == g["tolerance_cpu_overruns"]
        assert max(v["max_cpu_overrun_ns"] for v in part.values()) == g["max_cpu_overrun_ns"]
    print(
        f"[PASS] test_02_full_population_b7_inclusion_and_exact_conservation "
        f"(n=9, all 9 outcome classes, global_strict_overruns={g['strict_cpu_overruns']}, 0 ns drift)"
    )


def test_03_two_tier_overrun_and_orthogonal_output_bytes() -> None:
    # Output byte enforcement: 0, 2, multi-byte UTF-8
    b0, _, tr0 = enforce_output_byte_budget(b"12345\n", max_output_bytes=0)
    b2, _, tr2 = enforce_output_byte_budget(b"12345\n", max_output_bytes=2)
    bu, _, tru = enforce_output_byte_budget("知识调用\n".encode("utf-8"), max_output_bytes=5)
    assert b0 == b"" and tr0 and b2 == b"12" and tr2 and bu.decode("utf-8") == "知" and tru

    # Output byte overrun flagged without CPU/wall overrun
    b_out = EpisodeBudgetSpec(max_cpu_ms=10.0, max_wall_ms=20.0, max_output_bytes=4)
    rec_over_out = meter_in_process(
        lambda: {"output": "123456789\n", "channel": "OK"},
        b_out, episode_id="ep_out_over", category="OutTest", expected_output="123456789\n",
        enforce_output_cap=False,
    )
    assert rec_over_out.output_byte_overrun is True
    assert rec_over_out.output_bytes_len == 10
    assert rec_over_out.strict_cpu_overrun is False

    # Two-tier CPU overrun: burn 2.08ms against 2.0ms budget (0.20ms tol) -> strict=True, tol=False
    # Note: on noisy OS, test strictly > 2.0ms and check exact consistency with measured_cpu_ns
    b2ms = EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=20.0, max_output_bytes=64, cpu_tolerance_ms=0.20)
    r_mid = meter_in_process(
        lambda: {"output": "ok\n", "channel": "OK", "e2e_cpu_ms": _burn_cpu_ms(2.05)},
        b2ms, episode_id="ep_tier", category="TierTest",
    )
    assert r_mid.strict_cpu_overrun == (r_mid.measured_cpu_ns > 2_000_000)
    assert r_mid.tolerance_cpu_overrun == (r_mid.measured_cpu_ns > 2_200_000)
    assert r_mid.strict_cpu_overrun is True

    # Wall-only overrun (sleep 5ms under 20ms CPU, 3ms wall) -> strict_wall=True, strict_cpu=False
    b_wall = EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=3.0, max_output_bytes=64)
    def _sleep5() -> Dict[str, Any]:
        time.sleep(0.005)
        return {"output": "<ABSTAIN>", "channel": "SLEPT"}

    r_w = meter_in_process(_sleep5, b_wall, episode_id="ep_wall_only", category="WallTest")
    assert r_w.strict_wall_overrun is True
    assert r_w.strict_cpu_overrun is False
    print(
        f"[PASS] test_03_two_tier_overrun_and_orthogonal_output_bytes "
        f"(cpu_tier={r_mid.measured_cpu_ms:.3f}ms, wall_only={r_w.measured_wall_ms:.2f}ms/cpu={r_w.measured_cpu_ms:.3f}ms)"
    )


def test_04_noncoop_infinite_cpu_vs_sleep_stall_vs_sigterm_ignore() -> None:
    """Defects 2 & 3 closure: real OS wait4 CPU, distinct CPU vs wall triggers, SIGTERM-ignore immunity."""
    runner = SubprocessIsolatedRunner(pin_same_cpu=True)

    # A. Tight CPU (4.0ms), loose wall (25.0ms) on INFINITE_CPU -> must trigger CPU limit, flag strict_cpu_overrun=True
    r_cpu = runner.run_noncooperative_probe(
        "INFINITE_CPU",
        EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0, max_output_bytes=64),
        episode_id="nc_inf_cpu_4ms",
    )
    assert r_cpu.hard_killed is True
    assert r_cpu.termination_reason == "WATCHDOG_CPU_LIMIT"
    assert r_cpu.termination_signal == int(signal.SIGKILL)
    assert r_cpu.cpu_is_estimated is False
    assert r_cpu.strict_cpu_overrun is True, f"Defect 3 false negative! {r_cpu}"
    assert r_cpu.cpu_overrun_ms > 0.0
    assert r_cpu.strict_wall_overrun is False
    assert r_cpu.termination_latency_ns > 0
    assert r_cpu.parent_monitor_cpu_ns > 0
    assert r_cpu.peak_rss_bytes > 0

    # B. Loose CPU (20.0ms), tight wall (6.0ms) on SLEEP_STALL -> triggers WALL limit, strict_cpu_overrun=False, real wait4 CPU
    r_slp = runner.run_noncooperative_probe(
        "SLEEP_STALL",
        EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=6.0, max_output_bytes=64),
        episode_id="nc_sleep_6ms",
    )
    assert r_slp.hard_killed is True
    assert r_slp.termination_reason == "WATCHDOG_WALL_LIMIT"
    assert r_slp.strict_wall_overrun is True
    assert r_slp.strict_cpu_overrun is False
    assert r_slp.measured_cpu_ms < 5.0  # Real wait4 fork+teardown CPU, never fabricated 0.05
    assert r_slp.measured_cpu_ms != 0.05
    assert r_slp.cpu_is_estimated is False

    # C. SIGTERM_IGNORE_BUSY -> SIGKILL kills process group regardless of SIG_IGN
    r_ign = runner.run_noncooperative_probe(
        "SIGTERM_IGNORE_BUSY",
        EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0, max_output_bytes=64),
        episode_id="nc_sigterm_ign_4ms",
    )
    assert r_ign.hard_killed is True
    assert r_ign.termination_reason == "WATCHDOG_CPU_LIMIT"
    assert r_ign.termination_signal == int(signal.SIGKILL)
    assert r_ign.strict_cpu_overrun is True
    print(
        f"[PASS] test_04_noncoop_infinite_cpu_vs_sleep_stall_vs_sigterm_ignore "
        f"(inf_cpu={r_cpu.measured_cpu_ms:.3f}ms/lat={r_cpu.termination_latency_ms:.3f}ms, "
        f"sleep_cpu={r_slp.measured_cpu_ms:.3f}ms/wall={r_slp.measured_wall_ms:.2f}ms, "
        f"sigterm_ign={r_ign.measured_cpu_ms:.3f}ms)"
    )


def test_05_grandchild_and_setsid_escape_subreaper_accounting() -> None:
    """Verify grandchildren (including setsid()-escaping ones) are detected, killed, reaped, and leave 0 orphans."""
    runner = SubprocessIsolatedRunner(pin_same_cpu=True)
    before_children = _read_direct_children(os.getpid())

    # 1. Parent sleeps while grandchild burns CPU (tight CPU=4ms, loose wall=25ms)
    r_gc = runner.run_noncooperative_probe(
        "GRANDCHILD_CPU_BUSY",
        EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0, max_output_bytes=64),
        episode_id="nc_grandchild_busy",
        probe_params={"parent_sleeps": True},
    )
    assert r_gc.hard_killed is True
    assert r_gc.termination_reason == "WATCHDOG_CPU_LIMIT"
    assert r_gc.reaped_process_count >= 2, f"Expected child+grandchild reaped, got {r_gc.reaped_process_count}"
    assert r_gc.descendants_cpu_ns > 0, f"Grandchild CPU missing! {r_gc}"
    assert r_gc.measured_cpu_ns == r_gc.direct_child_cpu_ns + r_gc.descendants_cpu_ns
    assert r_gc.strict_cpu_overrun is True
    assert _read_direct_children(os.getpid()) == before_children

    # 2. Adversarial grandchild calls os.setsid() + ignores SIGTERM to escape process group
    r_esc = runner.run_noncooperative_probe(
        "GRANDCHILD_SETSID_ESCAPE",
        EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0, max_output_bytes=64),
        episode_id="nc_grandchild_setsid_escape",
    )
    assert r_esc.hard_killed is True
    assert r_esc.termination_reason == "WATCHDOG_CPU_LIMIT"
    assert r_esc.reaped_process_count >= 2
    assert r_esc.descendants_cpu_ns > 0
    assert r_esc.strict_cpu_overrun is True
    # Confirm zero lingering children under parent
    assert _read_direct_children(os.getpid()) == before_children
    print(
        f"[PASS] test_05_grandchild_and_setsid_escape_subreaper_accounting "
        f"(gc_reaped={r_gc.reaped_process_count}/desc={r_gc.descendants_cpu_ns/1e6:.3f}ms, "
        f"setsid_esc_reaped={r_esc.reaped_process_count}/desc={r_esc.descendants_cpu_ns/1e6:.3f}ms)"
    )


def test_06_memory_limit_exception_and_anti_double_counting() -> None:
    """Verify RLIMIT_AS memory guard, uncaught subprocess exception, and ZERO cross-episode accumulation."""
    runner = SubprocessIsolatedRunner(pin_same_cpu=True)

    # 1. RLIMIT_AS=384MB vs 512MB alloc -> catches MemoryError cleanly with real wait4 CPU
    r_mem = runner.run_noncooperative_probe(
        "MEM_BLOWUP",
        EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=20.0, max_output_bytes=64, rlimit_as_mb=384),
        episode_id="nc_mem_blowup",
        probe_params={"alloc_mb": 512},
    )
    assert r_mem.rlimit_as_applied is True
    assert r_mem.outcome_class == "RUNTIME_EXCEPTION"
    assert r_mem.exception_type == "MemoryError"
    assert r_mem.termination_reason == "MEMORY_LIMIT"
    assert r_mem.cpu_is_estimated is False
    assert r_mem.measured_cpu_ns > 0 and r_mem.measured_cpu_ms != 0.1

    # 2. Unhandled exception in subprocess (also verifies child CLOCK_PROCESS_CPUTIME_ID is NOT tick-frozen by RLIMIT_CPU)
    r_exc = runner.run_noncooperative_probe(
        "UNHANDLED_EXCEPTION",
        EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=10.0, max_output_bytes=64),
        episode_id="nc_exc",
        probe_params={"burn_cpu_ms": 1.0},
    )
    assert r_exc.outcome_class == "RUNTIME_EXCEPTION", f"Expected RUNTIME_EXCEPTION, got {r_exc}"
    assert r_exc.exception_type == "RuntimeError"
    assert r_exc.child_pre_task_cpu_ns is not None and r_exc.child_self_clock_cpu_ns is not None
    assert r_exc.child_self_clock_cpu_ns - r_exc.child_pre_task_cpu_ns >= 900_000, "Child CLOCK_PROCESS_CPUTIME_ID appeared frozen!"
    assert r_exc.measured_cpu_ms >= 0.9 and r_exc.measured_cpu_ms < 3.8, f"Unexpected CPU inflation on 1ms burn: {r_exc.measured_cpu_ms}"

    # 3. Anti-double-counting / anti-RUSAGE_CHILDREN-accumulation proof:
    # Run Episode A burning 10ms CPU, then Episode B burning 1ms CPU.
    # If cumulative RUSAGE_CHILDREN were wrongly used, Episode B would report >= 11ms!
    b20 = EpisodeBudgetSpec(max_cpu_ms=25.0, max_wall_ms=50.0, max_output_bytes=64)
    r_a = runner.run_noncooperative_probe(
        "PURE_CPU_BURN_MS", b20, episode_id="seq_burn_10ms", probe_params={"burn_cpu_ms": 10.0}
    )
    r_b = runner.run_noncooperative_probe(
        "PURE_CPU_BURN_MS", b20, episode_id="seq_burn_1ms", probe_params={"burn_cpu_ms": 1.0}
    )
    assert r_a.measured_cpu_ms >= 9.5, f"Ep A too low: {r_a.measured_cpu_ms}"
    assert r_b.measured_cpu_ms < 6.0, f"Cross-episode RUSAGE_CHILDREN leakage detected! Ep B={r_b.measured_cpu_ms}ms"
    assert r_b.measured_cpu_ms < r_a.measured_cpu_ms * 0.6
    print(
        f"[PASS] test_06_memory_limit_exception_and_anti_double_counting "
        f"(mem_cpu={r_mem.measured_cpu_ms:.3f}ms, epA={r_a.measured_cpu_ms:.3f}ms -> epB={r_b.measured_cpu_ms:.3f}ms)"
    )


def test_07_unmodified_r2_solver_output_invariance() -> None:
    """Verify wrapping unmodified Gen-21-R2 OmegaLPMR2 produces 100% byte-identical outputs & conserved ledger."""
    r2_src = str(REPO_ROOT / "rounds" / "gen21-r2" / "src")
    r2_tests = str(REPO_ROOT / "rounds" / "gen21-r2" / "tests")
    sys.path.insert(0, r2_src)
    sys.path.insert(0, r2_tests)
    try:
        from omega_lpm_r2 import OmegaLPMR2
        from preregistered_suite_r1 import build_blind_suite_r1
    finally:
        if r2_src in sys.path:
            sys.path.remove(r2_src)
        if r2_tests in sys.path:
            sys.path.remove(r2_tests)

    suite42 = build_blind_suite_r1(42)
    cats = ["B1_Unseen_Arity_1_And_3", "B7_Unidentifiable_And_Adversarial", "N5_WP04_Adversarial_Separators"]
    # Slice small deterministic subset (3 items per cat = 9 episodes)
    mini = {42: {c: suite42[c][:3] for c in cats}}

    # Raw baseline outputs directly from unmodified OmegaLPMR2
    raw_model = OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib")
    raw_outputs = [
        raw_model.solve_episode(pr, max_output_bytes=64)["output"]
        for c in cats for pr, _, _ in mini[42][c]
    ]

    # Metered outputs via evaluate_suite_full_population
    budget = EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
    summary, cat_rows, ledger = evaluate_suite_full_population(
        lambda: OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib"),
        mini, [42], cats, budget, run_label="r2_invariance",
    )
    metered_outputs = [r.output for r in ledger.records]
    assert metered_outputs == raw_outputs, f"Output mismatch!\nraw={raw_outputs}\nmetered={metered_outputs}"
    assert summary["global_all_episodes"]["total_episodes"] == 9
    assert summary["solvable_accuracy_view"]["total"] == 6
    assert summary["unidentifiable_abstention_view"]["total"] == 3
    assert summary["unidentifiable_abstention_view"]["abstain_pct"] == 100.0
    assert summary["conservation_check"]["all_conserved"] is True
    assert len(cat_rows) == 3
    print(
        f"[PASS] test_07_unmodified_r2_solver_output_invariance "
        f"(9/9 byte-identical outputs, B7 included in global n=9, conserved=True)"
    )


def main() -> None:
    test_01_platform_capabilities_and_frozen_protocol()
    test_02_full_population_b7_inclusion_and_exact_conservation()
    test_03_two_tier_overrun_and_orthogonal_output_bytes()
    test_04_noncoop_infinite_cpu_vs_sleep_stall_vs_sigterm_ignore()
    test_05_grandchild_and_setsid_escape_subreaper_accounting()
    test_06_memory_limit_exception_and_anti_double_counting()
    test_07_unmodified_r2_solver_output_invariance()
    print("=== ALL 7 GEN-21-R3 METERING UNIT & ADVERSARIAL TESTS PASSED ===")


if __name__ == "__main__":
    main()
