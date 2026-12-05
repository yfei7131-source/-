"""PROJECT Ω / G4-A02-01 (R1b) — Non-Timed Safety & Behavioral Verification for sleep_kill Polling Candidate.

Verifies that the minimal R1b polling optimization (`_compute_poll_timeout_s` + microsecond
`select.select()` wait):
1. Does NOT modify watchdog_headroom_ms=0.0, CPU/wall budgets, or tolerances.
2. Deterministically reduces poll wakeup iterations on wall-bound sleeps (`5/25 ms`, `20/40 ms`).
3. Does NOT harm CPU overrun detection, including adversarial sleep-then-spin delayed CPU bursts.
4. Does NOT harm wall deadline enforcement, descendant control (S3a/S3b/S3c_1/S3c_2/EscapedDaemon),
   unpinned multi-CPU fallback, zero-orphan cleanup, or integer/lifetime conservation.

NOTE: Non-timed behavioral checks only; formal performance benchmarking is owned independently by A03.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import time
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
G4_R1_DIR = TESTS_DIR.parent
CAND_PATH = G4_R1_DIR / "rt_p01_candidate" / "persistent_worker_runtime.py"


def _load_cand() -> Any:
    spec = importlib.util.spec_from_file_location("r1b_persistent_worker_runtime", str(CAND_PATH))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["r1b_persistent_worker_runtime"] = mod
    spec.loader.exec_module(mod)
    return mod


def _delayed_burst_after_sleep() -> dict:
    time.sleep(0.008)
    x = 1
    while True:
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF


def test_01_timeout_policy_deterministic_math(rt: Any) -> None:
    # Frozen protocol defaults unchanged
    b = rt.EpisodeBudgetSpec(max_cpu_ms=5.0, max_wall_ms=25.0, max_output_bytes=64)
    assert b.watchdog_headroom_ms == 0.0
    assert b.cpu_tolerance_ms == 0.20
    assert b.wall_tolerance_ms == 0.50
    assert b.trigger_threshold_cpu_ms == 5.0
    assert b.trigger_threshold_wall_ms == 25.0

    # 1. Idle + 1-CPU pinned + wall-bound (rem_wall=0.5ms <= rem_cpu=3.5ms) -> direct 0.5ms sleep (no 100us spin)
    t_wall_idle = rt._compute_poll_timeout_s(
        trig_cpu_ns=5_000_000,
        trig_wall_ns=25_000_000,
        cpu_metric_ns=1_500_000,
        live_wall_ns=24_500_000,
        worker_idle_this_interval=True,
        single_cpu_pinned=True,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    assert abs(t_wall_idle - 0.0005) < 1e-9, f"Expected direct 0.5ms sleep, got {t_wall_idle}"

    # 2. Idle + 1-CPU pinned + CPU-headroom-bound (rem_cpu=3.5ms < rem_wall=20ms) -> 0.80 * 3.5ms = 2.8ms
    t_cpu_idle = rt._compute_poll_timeout_s(
        trig_cpu_ns=5_000_000,
        trig_wall_ns=25_000_000,
        cpu_metric_ns=1_500_000,
        live_wall_ns=5_000_000,
        worker_idle_this_interval=True,
        single_cpu_pinned=True,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    assert abs(t_cpu_idle - 0.0028) < 1e-9, f"Expected 2.8ms idle backoff, got {t_cpu_idle}"

    # 3. Active CPU burn (worker_idle=False) -> immediately reverts to conservative 0.45 * rem_s / fine_s
    t_active = rt._compute_poll_timeout_s(
        trig_cpu_ns=5_000_000,
        trig_wall_ns=25_000_000,
        cpu_metric_ns=1_500_000,
        live_wall_ns=5_000_000,
        worker_idle_this_interval=False,
        single_cpu_pinned=True,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    assert abs(t_active - (0.0035 * 0.45)) < 1e-9, f"Expected 1.575ms active backoff, got {t_active}"

    # 4. Multi-CPU unpinned host -> idle optimization DISABLED (strictly conservative)
    t_unpinned = rt._compute_poll_timeout_s(
        trig_cpu_ns=5_000_000,
        trig_wall_ns=25_000_000,
        cpu_metric_ns=1_500_000,
        live_wall_ns=24_500_000,
        worker_idle_this_interval=True,
        single_cpu_pinned=False,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    assert abs(t_unpinned - 0.0001) < 1e-9, f"Unpinned multi-CPU must use conservative fine_s, got {t_unpinned}"

    # 5. Deterministic 25ms sleep wakeup-count simulation (old 0.45 policy vs R1b)
    def _sim_wakeups(mode: str) -> int:
        wall_ms = 0.0
        cpu_ms = 1.2
        steps = 0
        idle = False
        while wall_ms < 25.0 and steps < 500:
            if mode == "old":
                rem = min(5.0 - cpu_ms, 25.0 - wall_ms)
                dt_ms = 0.1 if rem <= 0.8 else min(8.0, max(0.1, rem * 0.45))
                # POSIX poll() rounds sub-ms up to 1ms
                dt_ms = max(1.0, float(int(dt_ms + 0.999999)))
            else:
                dt_ms = rt._compute_poll_timeout_s(
                    trig_cpu_ns=5_000_000,
                    trig_wall_ns=25_000_000,
                    cpu_metric_ns=int(cpu_ms * 1e6),
                    live_wall_ns=int(wall_ms * 1e6),
                    worker_idle_this_interval=idle,
                    single_cpu_pinned=True,
                    poll_sleep_fine_s=0.0001,
                    poll_sleep_coarse_s=0.008,
                ) * 1000.0
            wall_ms += dt_ms
            idle = True
            steps += 1
        return steps

    old_n = _sim_wakeups("old")
    new_n = _sim_wakeups("r1b")
    assert new_n < old_n, f"Expected R1b simulated wakeups ({new_n}) < old ({old_n})"
    print(f"[PASS] test_01_timeout_policy_deterministic_math (sim 25ms sleep wakeups: old={old_n} -> r1b={new_n})")


def test_02_sleep_kill_wall_deadline_and_poll_count(rt: Any) -> None:
    before_children = rt._read_direct_children(os.getpid())
    cases = [
        ("sleep_c5_w25", 5.0, 25.0, 12),
        ("sleep_c20_w6", 20.0, 6.0, 6),
        ("sleep_c20_w40", 20.0, 40.0, 10),
    ]
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        assert runtime._single_cpu_pinned is True
        for cid, c_ms, w_ms, max_expected_polls in cases:
            rec = runtime.run_probe(
                "SLEEP_STALL",
                rt.EpisodeBudgetSpec(max_cpu_ms=c_ms, max_wall_ms=w_ms, max_output_bytes=64),
                episode_id=cid,
                probe_params={"sleep_s": 5.0},
            )
            polls = runtime.last_episode_poll_iterations
            assert rec.hard_killed is True
            assert rec.termination_reason == "WATCHDOG_WALL_LIMIT"
            assert rec.strict_wall_overrun is True
            assert rec.cgroup_procs_remaining_after_cleanup == 0
            assert polls <= max_expected_polls, f"{cid}: poll_iters={polls} exceeded bound {max_expected_polls}"
            print(
                f"  [DIAG-INFO non-gating] {cid}: polls={polls} (bound<={max_expected_polls}) "
                f"pmon={rec.parent_monitor_cpu_ms}ms wall={rec.measured_wall_ms}ms"
            )
    lc = runtime.lifecycle_summary()
    assert lc["worker_lifetime_conservation_all_ok"] is True
    assert rt._read_direct_children(os.getpid()) == before_children
    print("[PASS] test_02_sleep_kill_wall_deadline_and_poll_count")


def test_03_delayed_cpu_burst_after_sleep_still_caught(rt: Any) -> None:
    before_children = rt._read_direct_children(os.getpid())
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        rec = runtime.run_callable(
            _delayed_burst_after_sleep,
            rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=30.0, max_output_bytes=64),
            episode_id="delayed_burst_after_8ms_sleep",
        )
        assert rec.hard_killed is True
        assert rec.termination_reason == "WATCHDOG_CPU_LIMIT", (
            f"Expected WATCHDOG_CPU_LIMIT on delayed burst after sleep, got {rec.termination_reason}"
        )
        assert rec.trigger_observed_combined_cpu_ns is not None
        assert rec.cgroup_procs_remaining_after_cleanup == 0
        print(
            f"  [DIAG-INFO non-gating] delayed_burst: term={rec.termination_reason} "
            f"polls={runtime.last_episode_poll_iterations} trig_comb={rec.trigger_observed_combined_cpu_ns/1e6:.3f}ms "
            f"final_comb={rec.combined_cpu_ms}ms wall={rec.measured_wall_ms}ms"
        )
    assert runtime.lifecycle_summary()["worker_lifetime_conservation_all_ok"] is True
    assert rt._read_direct_children(os.getpid()) == before_children
    print("[PASS] test_03_delayed_cpu_burst_after_sleep_still_caught")


def test_04_cpu_overrun_descendants_and_cleanup_unharmed(rt: Any) -> None:
    before_children = rt._read_direct_children(os.getpid())
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        r_inf = runtime.run_probe("INFINITE_CPU", rt.EpisodeBudgetSpec(4.0, 20.0), episode_id="r1b_inf")
        assert r_inf.hard_killed is True and r_inf.termination_reason == "WATCHDOG_CPU_LIMIT"

        r_sig = runtime.run_probe("SIGTERM_IGNORE_BUSY", rt.EpisodeBudgetSpec(4.0, 20.0), episode_id="r1b_sigterm")
        assert r_sig.hard_killed is True and r_sig.termination_reason == "WATCHDOG_CPU_LIMIT"

        r_s3a = runtime.run_probe(
            "S3A_MULTIGEN_NORMAL",
            rt.EpisodeBudgetSpec(25.0, 80.0),
            episode_id="r1b_s3a",
            probe_params={"count": 2, "each_ms": 2.0},
            expected_output="MULTIGEN_OK\n",
        )
        assert r_s3a.outcome_class == "CORRECT" and r_s3a.descendants_cpu_ns > 0 and r_s3a.worker_recycled_after_episode is True

        r_s3b = runtime.run_probe(
            "S3B_SEQ_SHORTLIVED",
            rt.EpisodeBudgetSpec(4.0, 40.0),
            episode_id="r1b_s3b",
            probe_params={"count": 4, "each_ms": 2.0},
        )
        assert r_s3b.hard_killed is True and r_s3b.termination_reason == "WATCHDOG_CPU_LIMIT"

        r_s3c1 = runtime.run_probe("S3C1_SETSID_SINGLE", rt.EpisodeBudgetSpec(4.0, 25.0), episode_id="r1b_s3c1")
        assert r_s3c1.hard_killed is True and r_s3c1.termination_reason == "WATCHDOG_CPU_LIMIT"

        r_s3c2 = runtime.run_probe("S3C2_DOUBLEFORK_SETSID", rt.EpisodeBudgetSpec(4.0, 25.0), episode_id="r1b_s3c2")
        assert r_s3c2.hard_killed is True and r_s3c2.termination_reason == "WATCHDOG_CPU_LIMIT"

        r_bg = runtime.run_probe("ESCAPED_BG_DAEMON_RETURN", rt.EpisodeBudgetSpec(12.0, 28.0), episode_id="r1b_bg")
        assert r_bg.hard_killed is True and r_bg.termination_reason == "ESCAPED_DESCENDANT_PROC"

    lc = runtime.lifecycle_summary()
    assert lc["worker_lifetime_conservation_all_ok"] is True
    assert all(e["cgroup_procs_remaining"] == 0 for e in lc["events"])
    assert rt._read_direct_children(os.getpid()) == before_children
    print("[PASS] test_04_cpu_overrun_descendants_and_cleanup_unharmed (7/7 adversarial & descendant checks clean)")


def test_05_unpinned_multi_cpu_fallback_safety(rt: Any) -> None:
    before_children = rt._read_direct_children(os.getpid())
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=False) as runtime:
        if hasattr(os, "sched_getaffinity") and len(os.sched_getaffinity(0)) > 1:
            assert runtime._single_cpu_pinned is False
        r_slp = runtime.run_probe(
            "SLEEP_STALL", rt.EpisodeBudgetSpec(5.0, 25.0), episode_id="r1b_unpinned_slp", probe_params={"sleep_s": 5.0}
        )
        assert r_slp.hard_killed is True and r_slp.termination_reason == "WATCHDOG_WALL_LIMIT"
        r_cpu = runtime.run_probe("INFINITE_CPU", rt.EpisodeBudgetSpec(4.0, 25.0), episode_id="r1b_unpinned_cpu")
        assert r_cpu.hard_killed is True and r_cpu.termination_reason == "WATCHDOG_CPU_LIMIT"
    assert runtime.lifecycle_summary()["worker_lifetime_conservation_all_ok"] is True
    assert rt._read_direct_children(os.getpid()) == before_children
    print("[PASS] test_05_unpinned_multi_cpu_fallback_safety")


def main() -> None:
    rt = _load_cand()
    test_01_timeout_policy_deterministic_math(rt)
    test_02_sleep_kill_wall_deadline_and_poll_count(rt)
    test_03_delayed_cpu_burst_after_sleep_still_caught(rt)
    test_04_cpu_overrun_descendants_and_cleanup_unharmed(rt)
    test_05_unpinned_multi_cpu_fallback_safety(rt)
    print("=== ALL 5 G4-A02-01 R1b SLEEP_KILL POLLING SAFETY TESTS PASSED ===")


if __name__ == "__main__":
    main()
