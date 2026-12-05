"""PROJECT Ω — G4-R2 / A02 (R2b-T02): Minimal Polling Revision Verification Suite.

Verifies:
1. A03 SUPP-04 differential check:
   - Locked R1b (`g4_r1`) returns 100.0 us when only 50.0 us of CPU & wall budget remain (FAIL).
   - G4-R2 T02 (`g4_r2`) returns <= 50.0 us for both idle and busy paths (PASS).
2. Exhaustive mathematical upper-bound invariant:
   - For all combinations of remaining CPU/wall budgets, idle/busy, pinned/unpinned, and first/later poll,
     `0.0 <= timeout_s <= min(rem_cpu_s, rem_wall_s)` and `timeout_s <= poll_sleep_coarse_s`.
3. Delayed-burst & first-poll requested-sleep reductions vs R1b:
   - Delayed-burst CPU-bound idle wait reduced from R1b's 3040 us to <= 1500 us.
   - First-poll wait on 2 ms budget reduced from R1b's 864 us to <= 250 us.
   - Wall-bound idle sleep efficiency (`rem_wall <= rem_cpu`) preserved.
4. Non-timed live functional safety checks (NO timing pass thresholds):
   - Formal defaults (`watchdog_headroom_ms=0.0`, tolerances, Pareto budgets) unchanged.
   - `SLEEP_STALL`, `INFINITE_CPU`, delayed burst, `S3c_2`, `ESCAPED_BG_DAEMON_RETURN`, and unpinned
     `pin_same_cpu=False` all terminate cleanly with 0 orphans and exact conservation.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
G4_R2_DIR = TESTS_DIR.parent
METERING_DIR = G4_R2_DIR.parent


def _load_mod(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_01_supp04_differential(r1b: Any, t02: Any) -> dict:
    # Exact A03 Phase B SUPP-04 parameters: trig_cpu=4ms, trig_wall=12ms, rem_cpu=50us, rem_wall=50us
    kwargs = dict(
        trig_cpu_ns=4_000_000,
        trig_wall_ns=12_000_000,
        cpu_metric_ns=3_950_000,
        live_wall_ns=11_950_000,
        single_cpu_pinned=True,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    r1b_idle_us = round(r1b._compute_poll_timeout_s(worker_idle_this_interval=True, **kwargs) * 1e6, 3)
    r1b_busy_us = round(r1b._compute_poll_timeout_s(worker_idle_this_interval=False, **kwargs) * 1e6, 3)
    assert r1b_idle_us == 100.0 and r1b_busy_us == 100.0, f"Expected R1b SUPP-04 overshoot=100us, got {r1b_idle_us}, {r1b_busy_us}"

    t02_idle_us = round(t02._compute_poll_timeout_s(worker_idle_this_interval=True, **kwargs) * 1e6, 3)
    t02_busy_us = round(t02._compute_poll_timeout_s(worker_idle_this_interval=False, **kwargs) * 1e6, 3)
    t02_first_us = round(t02._compute_poll_timeout_s(worker_idle_this_interval=False, is_first_poll=True, **kwargs) * 1e6, 3)
    assert 0.0 <= t02_idle_us <= 50.0, f"T02 idle overslept: {t02_idle_us}us"
    assert 0.0 <= t02_busy_us <= 50.0, f"T02 busy overslept: {t02_busy_us}us"
    assert 0.0 <= t02_first_us <= 50.0, f"T02 first overslept: {t02_first_us}us"

    out = {
        "r1b_idle_us": r1b_idle_us,
        "r1b_busy_us": r1b_busy_us,
        "t02_idle_us": t02_idle_us,
        "t02_busy_us": t02_busy_us,
        "t02_first_us": t02_first_us,
        "supp04_passed": True,
    }
    print(f"[PASS] test_01_supp04_differential: {json.dumps(out)}")
    return out


def test_02_exhaustive_timeout_upper_bound_and_mitigations(r1b: Any, t02: Any) -> dict:
    # 1. Exhaustive sweep verifying 0 <= timeout_s <= min(rem_cpu_s, rem_wall_s) and <= coarse_s
    rem_us_grid = (0, 1, 10, 50, 99, 100, 150, 400, 800, 1500, 3800, 10_000, 30_000)
    fine_s = 0.0001
    coarse_s = 0.008
    checked = 0
    for rem_c_us in rem_us_grid:
        for rem_w_us in rem_us_grid:
            for idle in (False, True):
                for pinned in (False, True):
                    for first in (False, True):
                        t_s = t02._compute_poll_timeout_s(
                            trig_cpu_ns=50_000_000,
                            trig_wall_ns=50_000_000,
                            cpu_metric_ns=50_000_000 - rem_c_us * 1000,
                            live_wall_ns=50_000_000 - rem_w_us * 1000,
                            worker_idle_this_interval=idle,
                            single_cpu_pinned=pinned,
                            poll_sleep_fine_s=fine_s,
                            poll_sleep_coarse_s=coarse_s,
                            is_first_poll=first,
                        )
                        rem_min_s = min(rem_c_us, rem_w_us) / 1e6
                        assert 0.0 <= t_s <= rem_min_s + 1e-12, (
                            f"Overshoot: rem_c={rem_c_us}us rem_w={rem_w_us}us idle={idle} pinned={pinned} "
                            f"first={first} -> {t_s*1e6:.3f}us > {rem_min_s*1e6:.3f}us"
                        )
                        assert t_s <= coarse_s + 1e-12
                        checked += 1

    # 2. Delayed-burst after sleep scenario (rem_cpu=3.8 ms, rem_wall=20.0 ms, idle=True, pinned=True)
    db_kwargs = dict(
        trig_cpu_ns=4_000_000,
        trig_wall_ns=25_000_000,
        cpu_metric_ns=200_000,
        live_wall_ns=5_000_000,
        worker_idle_this_interval=True,
        single_cpu_pinned=True,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    r1b_db_us = round(r1b._compute_poll_timeout_s(**db_kwargs) * 1e6, 3)
    t02_db_us = round(t02._compute_poll_timeout_s(**db_kwargs) * 1e6, 3)
    assert r1b_db_us == 3040.0, f"Expected R1b delayed-burst idle=3040us, got {r1b_db_us}"
    assert t02_db_us <= 1500.0, f"Expected T02 delayed-burst idle<=1500us, got {t02_db_us}"

    # 3. First-poll scenario on 2ms budget (rem_cpu=1.92 ms, rem_wall=60.0 ms)
    fp_kwargs = dict(
        trig_cpu_ns=2_000_000,
        trig_wall_ns=60_000_000,
        cpu_metric_ns=80_000,
        live_wall_ns=100_000,
        worker_idle_this_interval=False,
        single_cpu_pinned=True,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    r1b_fp_us = round(r1b._compute_poll_timeout_s(**fp_kwargs) * 1e6, 3)
    t02_fp_us = round(t02._compute_poll_timeout_s(is_first_poll=True, **fp_kwargs) * 1e6, 3)
    assert r1b_fp_us == 864.0, f"Expected R1b first-poll=864us, got {r1b_fp_us}"
    assert t02_fp_us <= 250.0, f"Expected T02 first-poll<=250us, got {t02_fp_us}"

    # 4. Wall-bound idle efficiency preserved (rem_cpu=10ms, rem_wall=6ms, idle=True, pinned=True -> 6000us)
    wb_us = round(
        t02._compute_poll_timeout_s(
            trig_cpu_ns=12_000_000,
            trig_wall_ns=12_000_000,
            cpu_metric_ns=2_000_000,
            live_wall_ns=6_000_000,
            worker_idle_this_interval=True,
            single_cpu_pinned=True,
            poll_sleep_fine_s=0.0001,
            poll_sleep_coarse_s=0.008,
            is_first_poll=False,
        ) * 1e6,
        3,
    )
    assert wb_us == 6000.0, f"Expected wall-bound idle=6000us, got {wb_us}"

    out = {
        "grid_cases_checked": checked,
        "delayed_burst_idle_us": {"r1b": r1b_db_us, "t02": t02_db_us},
        "first_poll_2ms_us": {"r1b": r1b_fp_us, "t02": t02_fp_us},
        "wall_bound_idle_us": wb_us,
    }
    print(f"[PASS] test_02_exhaustive_timeout_upper_bound_and_mitigations: {json.dumps(out)}")
    return out


def test_03_live_nontimed_functional_safety(t02: Any) -> None:
    # Verify formal defaults untouched
    b_def = t02.EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=12.0)
    assert b_def.watchdog_headroom_ms == 0.0
    assert b_def.cpu_tolerance_ms == 0.20
    assert b_def.wall_tolerance_ms == 0.50
    assert b_def.trigger_threshold_cpu_ms == 2.0
    assert b_def.trigger_threshold_wall_ms == 12.0

    before_children = t02._read_direct_children(os.getpid())
    led = t02.RtP01Ledger(run_label="t02_nontimed_safety")
    with t02.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        # 1. SLEEP_STALL wall kill
        r_sleep = runtime.run_probe(
            "SLEEP_STALL",
            t02.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=12.0),
            episode_id="t02_sleep_stall",
            probe_params={"sleep_s": 2.0},
        )
        assert r_sleep.hard_killed is True and r_sleep.termination_reason == "WATCHDOG_WALL_LIMIT"
        assert r_sleep.cgroup_procs_remaining_after_cleanup == 0
        led.record(r_sleep)

        # 2. Delayed burst after sleep (sleeps 5 ms, then burns 15 ms CPU under 4 ms CPU / 40 ms wall)
        r_burst = runtime.run_probe(
            "SLEEP_MS",
            t02.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=40.0),
            episode_id="t02_delayed_burst",
            probe_params={"sleep_ms": 5.0, "burn_cpu_ms": 15.0},
        )
        assert r_burst.hard_killed is True and r_burst.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert r_burst.cgroup_procs_remaining_after_cleanup == 0
        led.record(r_burst)

        # 3. S3c_2 double-fork setsid escape
        r_s3c2 = runtime.run_probe(
            "S3C2_DOUBLEFORK_SETSID",
            t02.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0),
            episode_id="t02_s3c2",
        )
        assert r_s3c2.hard_killed is True and r_s3c2.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert r_s3c2.cgroup_procs_remaining_after_cleanup == 0
        led.record(r_s3c2)

        # 4. Escaped background daemon on clean return
        r_bg = runtime.run_probe(
            "ESCAPED_BG_DAEMON_RETURN",
            t02.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0),
            episode_id="t02_bg",
        )
        assert r_bg.hard_killed is True and r_bg.termination_reason == "ESCAPED_DESCENDANT_PROC"
        assert r_bg.cgroup_procs_remaining_after_cleanup == 0
        led.record(r_bg)

    # 5. Unpinned multi-CPU fallback (`pin_same_cpu=False`)
    with t02.PersistentCgroupWorkerRuntime(pin_same_cpu=False) as rt_unpinned:
        r_unp = rt_unpinned.run_probe(
            "INFINITE_CPU",
            t02.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0),
            episode_id="t02_unpinned_kill",
        )
        assert r_unp.hard_killed is True and r_unp.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert r_unp.cgroup_procs_remaining_after_cleanup == 0

    assert t02._read_direct_children(os.getpid()) == before_children, "Orphan child process leaked!"
    s = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
    assert s["conservation_check"]["all_conserved"] is True
    assert s["global_all_episodes"]["lifecycle_completeness_status"] == "COMPLETE"
    print(
        "[PASS] test_03_live_nontimed_functional_safety "
        "(headroom=0.0 unchanged, SLEEP_STALL/delayed_burst/S3c2/EscapedDaemon/unpinned all safe, 0 orphans, conserved=True)"
    )


def main() -> None:
    r1b = _load_mod("r1b_locked_for_t02", METERING_DIR / "g4_r1" / "rt_p01_candidate" / "persistent_worker_runtime.py")
    t02 = _load_mod("t02_cand_for_t02", G4_R2_DIR / "rt_p01_candidate" / "persistent_worker_runtime.py")
    test_01_supp04_differential(r1b, t02)
    test_02_exhaustive_timeout_upper_bound_and_mitigations(r1b, t02)
    test_03_live_nontimed_functional_safety(t02)
    print("=== ALL G4-R2 R2b-T02 POLLING REVISION TESTS PASSED ===")


if __name__ == "__main__":
    main()
