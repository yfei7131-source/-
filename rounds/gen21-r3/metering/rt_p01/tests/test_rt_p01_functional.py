"""PROJECT Ω / Gen-21-R3 — RT-P01 Non-Timed Deterministic Functional & Isolation Test Suite.

Tests functional correctness, fail-closed cgroup v2 enforcement, 10-invariant cross-episode
state pollution detection & auto-recycle, S3b/S3c_1/S3c_2/escaped-daemon containment,
exact integer & worker-lifetime conservation, non-zero-fill nullable semantics, v1.1 schema
compatibility, and unmodified OmegaLPMR2 output invariance.

Contains ZERO timing/performance pass thresholds (strictly non-timed functional checks).
"""

from __future__ import annotations

import builtins
import copy
import os
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
RT_P01_DIR = TESTS_DIR.parent
METERING_DIR = RT_P01_DIR.parent
REPO_ROOT = METERING_DIR.parent.parent.parent

sys.path.insert(0, str(RT_P01_DIR / "src"))

import persistent_worker_runtime as rt


def _check_env_clean() -> dict:
    return {
        "output": "CLEAN\n" if "RT_P01_POISON_ENV" not in os.environ else "DIRTY_ENV\n",
        "channel": "CHECK_ENV",
    }


def _check_modules_clean() -> dict:
    return {
        "output": "CLEAN\n" if "_rt_p01_injected_mod" not in sys.modules else "DIRTY_MOD\n",
        "channel": "CHECK_MOD",
    }


def _check_builtins_clean() -> dict:
    return {
        "output": "CLEAN\n" if not hasattr(builtins, "_rt_p01_poison_attr") else "DIRTY_BUILTINS\n",
        "channel": "CHECK_BUILTINS",
    }


def _run_r2_prompt(prompt: str, max_cpu_ms: float, max_wall_ms: float) -> dict:
    r2_src = str(REPO_ROOT / "rounds" / "gen21-r2" / "src")
    if r2_src not in sys.path:
        sys.path.insert(0, r2_src)
    from omega_lpm_r2 import OmegaLPMR2
    m = OmegaLPMR2(500_000, max_cpu_ms, max_wall_ms, macros=None, mode="A_MITM_NoLib")
    return m.solve_episode(prompt, max_output_bytes=64)


class _R2PromptTask:
    def __init__(self, prompt: str, max_cpu_ms: float, max_wall_ms: float) -> None:
        self.prompt = prompt
        self.max_cpu_ms = max_cpu_ms
        self.max_wall_ms = max_wall_ms

    def __call__(self) -> dict:
        return _run_r2_prompt(self.prompt, self.max_cpu_ms, self.max_wall_ms)


def test_01_fail_closed_and_zero_fork_delegation() -> None:
    # 1. Fail-closed on unusable cgroup root (never silent fallback)
    blocked_ok = False
    try:
        _ = rt.PersistentCgroupWorkerRuntime(force_cgroup_root="/nonexistent/omega_blocked_cgroup")
    except rt.RuntimeBlockedError:
        blocked_ok = True
    assert blocked_ok, "Expected RuntimeBlockedError when cgroup root is unusable!"

    # 2. Real delegated cgroup v2 with 0 subprocess forks & no eager numpy import
    assert "numpy" not in sys.modules, "RT-P01 runtime must not eagerly import numpy!"
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        assert runtime.delegation_method in (
            "SYSTEMD_USER_DBUS_ZERO_FORK",
            "EXISTING_DELEGATED_PARENT_CGROUP",
            "EXISTING_WRITABLE_SELF_CGROUP",
        ), f"Unexpected delegation method: {runtime.delegation_method}"
        assert runtime.runtime_init_rusage_children_delta_ns == 0, (
            f"D-Bus delegation leaked subprocess fork! delta={runtime.runtime_init_rusage_children_delta_ns}"
        )
    print(f"[PASS] test_01_fail_closed_and_zero_fork_delegation (method={runtime.delegation_method})")


def test_02_warm_reuse_and_lifetime_conservation() -> None:
    b8 = rt.EpisodeBudgetSpec(max_cpu_ms=8.0, max_wall_ms=20.0, max_output_bytes=64)
    ledger = rt.RtP01Ledger(run_label="t02_warm_reuse")
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        r0 = runtime.run_probe("FAST_OK", b8, episode_id="ep0", expected_output="42\n")
        r1 = runtime.run_probe("FAST_OK", b8, episode_id="ep1", expected_output="42\n")
        r2 = runtime.run_probe("FAST_OK", b8, episode_id="ep2", expected_output="42\n")
        for r in (r0, r1, r2):
            ledger.record(r)

        assert r0.is_cold_start is True and r0.worker_reused is False and r0.worker_episode_index == 0
        assert r0.attributed_spawn_cpu_ns > 0
        assert r1.is_cold_start is False and r1.worker_reused is True and r1.worker_episode_index == 1
        assert r2.is_cold_start is False and r2.worker_reused is True and r2.worker_episode_index == 2
        assert r0.worker_instance_id == r1.worker_instance_id == r2.worker_instance_id
        assert r1.attributed_spawn_cpu_ns == 0 and r2.attributed_spawn_cpu_ns == 0
        assert all(r.state_audit_passed is True for r in (r0, r1, r2))
        assert all(r.worker_recycled_after_episode is False for r in (r0, r1, r2))
        assert all(r.energy_uj is None for r in (r0, r1, r2))

    lc = runtime.lifecycle_summary()
    summary = ledger.summarize(runtime_lifecycle=lc)
    assert lc["worker_spawns_count"] == 1
    assert lc["worker_retires_count"] == 1
    assert lc["worker_lifetime_conservation_all_ok"] is True
    assert summary["conservation_check"]["all_conserved"] is True
    print(
        f"[PASS] test_02_warm_reuse_and_lifetime_conservation "
        f"(spawns=1, warm_eps=2, lifetime_cg_vs_w4_diff={lc['max_abs_lifetime_cg_vs_wait4_diff_ns']}ns)"
    )


def test_03_state_pollution_detection_and_auto_recycle() -> None:
    b12 = rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64, rlimit_as_mb=384)
    cases = [
        ("POLLUTE_ENV", "ENV_MUTATED", _check_env_clean),
        ("POLLUTE_MODULES", "SYS_MODULES_MUTATED", _check_modules_clean),
        ("POLLUTE_BUILTINS", "BUILTINS_MUTATED", _check_builtins_clean),
        ("LEAK_FD", "FD_LEAK", None),
        ("LEAK_THREAD", "THREAD_LEAK", None),
        ("POLLUTE_SIGNAL", "SIGNAL_HANDLER_MUTATED", None),
        ("UNHANDLED_EXCEPTION", "RUNTIME_EXCEPTION", None),
        ("MEM_BLOWUP", "RUNTIME_EXCEPTION", None),
    ]
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True, rlimit_as_mb=384) as runtime:
        for probe_name, expected_reason, verify_clean_fn in cases:
            r_dirty = runtime.run_probe(
                probe_name,
                b12,
                episode_id=f"dirty_{probe_name}",
                probe_params={"alloc_mb": 512, "burn_cpu_ms": 0.2},
            )
            assert r_dirty.state_audit_passed is False, f"{probe_name} failed to flag dirty state!"
            assert expected_reason in r_dirty.state_audit_dirty_reasons, (
                f"{probe_name}: expected {expected_reason}, got {r_dirty.state_audit_dirty_reasons}"
            )
            assert r_dirty.worker_recycled_after_episode is True, f"{probe_name} did not auto-recycle worker!"
            assert r_dirty.attributed_teardown_cpu_ns > 0
            if probe_name == "MEM_BLOWUP":
                assert r_dirty.exception_type == "MemoryError"
                assert r_dirty.termination_reason == "MEMORY_LIMIT"

            # Next episode MUST get a brand-new worker with zero state residue
            if verify_clean_fn is not None:
                r_next = runtime.run_callable(
                    verify_clean_fn, b12, episode_id=f"clean_after_{probe_name}", expected_output="CLEAN\n"
                )
            else:
                r_next = runtime.run_probe("FAST_OK", b12, episode_id=f"clean_after_{probe_name}", expected_output="42\n")
            assert r_next.worker_instance_id != r_dirty.worker_instance_id, (
                f"Worker was NOT replaced after {probe_name}!"
            )
            assert r_next.outcome_class == "CORRECT", f"State leaked across recycle for {probe_name}: {r_next.output!r}"
            assert r_next.state_audit_passed is True

    lc = runtime.lifecycle_summary()
    assert lc["worker_lifetime_conservation_all_ok"] is True
    assert all(e["cgroup_procs_remaining"] == 0 for e in lc["events"])
    print(f"[PASS] test_03_state_pollution_detection_and_auto_recycle ({len(cases)}/8 vectors isolated & auto-recycled)")


def test_04_descendant_differential_and_escape_containment() -> None:
    before_children = rt._read_direct_children(os.getpid())
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        # 1. Normal multi-gen exit (S3a)
        r_s3a = runtime.run_probe(
            "S3A_MULTIGEN_NORMAL",
            rt.EpisodeBudgetSpec(max_cpu_ms=25.0, max_wall_ms=80.0),
            episode_id="s3a_func",
            probe_params={"count": 2, "each_ms": 2.0},
            expected_output="MULTIGEN_OK\n",
        )
        assert r_s3a.outcome_class == "CORRECT"
        assert r_s3a.descendants_cpu_ns > 0 and r_s3a.worker_children_rusage_delta_ns > 0
        assert "SPAWNED_DESCENDANTS" in r_s3a.state_audit_dirty_reasons
        assert r_s3a.worker_recycled_after_episode is True

        # 2. Sequential short-lived exited grandchildren (S3b)
        r_s3b = runtime.run_probe(
            "S3B_SEQ_SHORTLIVED",
            rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=40.0),
            episode_id="s3b_func",
            probe_params={"count": 4, "each_ms": 2.0},
        )
        assert r_s3b.hard_killed is True
        assert r_s3b.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert r_s3b.child_self_clock_cpu_ns is None
        assert r_s3b.state_audit_passed is None
        assert r_s3b.cgroup_procs_remaining_after_cleanup == 0
        assert r_s3b.trigger_observed_combined_cpu_ns is not None

        # 3. Single-fork setsid escape (S3c_1)
        r_s3c1 = runtime.run_probe(
            "S3C1_SETSID_SINGLE",
            rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0),
            episode_id="s3c1_func",
        )
        assert r_s3c1.hard_killed is True and r_s3c1.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert r_s3c1.cgroup_procs_remaining_after_cleanup == 0

        # 4. Double-fork orphan setsid escape (S3c_2)
        r_s3c2 = runtime.run_probe(
            "S3C2_DOUBLEFORK_SETSID",
            rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=25.0),
            episode_id="s3c2_func",
        )
        assert r_s3c2.hard_killed is True and r_s3c2.termination_reason == "WATCHDOG_CPU_LIMIT"
        assert r_s3c2.cgroup_procs_remaining_after_cleanup == 0

        # 5. Escaped background daemon returning early (post-reply cgroup.procs security trap!)
        r_bg = runtime.run_probe(
            "ESCAPED_BG_DAEMON_RETURN",
            rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0),
            episode_id="bg_daemon_func",
        )
        assert r_bg.hard_killed is True
        assert r_bg.termination_reason == "ESCAPED_DESCENDANT_PROC"
        assert r_bg.outcome_class == "TIMEOUT_KILLED"
        assert r_bg.output == "<ABSTAIN>"
        assert r_bg.cgroup_procs_remaining_after_cleanup == 0

    assert rt._read_direct_children(os.getpid()) == before_children, "Orphan child process leaked!"
    lc = runtime.lifecycle_summary()
    assert lc["worker_lifetime_conservation_all_ok"] is True
    assert lc["worker_kills_count"] == 4
    print(
        f"[PASS] test_04_descendant_differential_and_escape_containment "
        f"(S3a/S3b/S3c1/S3c2/EscapedDaemon all contained, 0 orphans)"
    )


def test_05_non_zero_fill_and_v1_1_compatibility() -> None:
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        r_ok = runtime.run_probe(
            "FAST_OK", rt.EpisodeBudgetSpec(max_cpu_ms=8.0, max_wall_ms=20.0), episode_id="compat_ok", expected_output="42\n"
        )
        r_kill = runtime.run_probe(
            "INFINITE_CPU", rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0), episode_id="compat_kill"
        )

    # Normal record: non-triggered fields and unmeasured fields MUST be None (not 0)
    assert r_ok.trigger_observed_combined_cpu_ns is None
    assert r_ok.energy_uj is None
    assert r_ok.child_utime_ns is None and r_ok.child_stime_ns is None
    assert r_ok.child_self_clock_cpu_ns is not None

    # Killed record: child self clock & state_audit MUST be None (not 0 / False)
    assert r_kill.child_self_clock_cpu_ns is None
    assert r_kill.worker_children_rusage_delta_ns is None
    assert r_kill.state_audit_passed is None
    assert r_kill.trigger_observed_combined_cpu_ns is not None

    # v1.1 projection contains required v1.1 keys
    d11 = r_ok.to_v1_1_dict()
    for req_k in (
        "episode_id", "measured_cpu_ns", "parent_monitor_cpu_ns", "combined_cpu_ns",
        "combined_cpu_overrun_ns", "live_control_basis", "cgroup_v2_used",
        "cgroup_procs_remaining_after_cleanup", "trigger_observed_combined_cpu_ns",
    ):
        assert req_k in d11, f"Missing v1.1 key {req_k}"
    assert "worker_instance_id" not in d11

    # Strict non-neg int validator rejects bool and drift
    bad_bool = copy.deepcopy(r_ok)
    bad_bool.parent_monitor_cpu_ns = True  # type: ignore[assignment]
    try:
        rt.validate_record_conservation(bad_bool)
        raise AssertionError("bool was erroneously accepted as int!")
    except ValueError:
        pass

    bad_sum = copy.deepcopy(r_ok)
    bad_sum.combined_cpu_ns += 1
    try:
        rt.validate_record_conservation(bad_sum)
        raise AssertionError("Broken combined conservation was not rejected!")
    except ValueError:
        pass
    print("[PASS] test_05_non_zero_fill_and_v1_1_compatibility")


def test_06_empty_and_full_lifecycle_ledger_conservation() -> None:
    # 1. Empty batch
    empty_led = rt.RtP01Ledger(run_label="empty", learn_calib_cpu_ms=64.8)
    esum = empty_led.summarize()
    assert esum["global_all_episodes"]["amortization_valid"] is False
    assert esum["global_all_episodes"]["amortized_cpu_ms_per_episode"] is None
    assert esum["global_all_episodes"]["mean_measured_cpu_ms"] is None
    assert esum["conservation_check"]["all_conserved"] is True

    # 2. Mixed batch with cold, warm, abstain, exception, output overrun, kill, and learn_calib_cpu_ms
    b12 = rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
    b4 = rt.EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=20.0, max_output_bytes=64)
    led = rt.RtP01Ledger(run_label="mixed_6", learn_calib_cpu_ms=64.8)
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        led.record(runtime.run_probe("FAST_OK", b12, episode_id="m0", category="Solvable", expected_output="42\n"))
        led.record(runtime.run_probe("FAST_OK", b12, episode_id="m1", category="Solvable", expected_output="42\n"))
        led.record(runtime.run_probe("UNIDENTIFIABLE_ABSTAIN", b12, episode_id="m2", category="B7_Unid", is_unidentifiable=True))
        led.record(runtime.run_probe("OUTPUT_OVERFLOW", b12, episode_id="m3", category="OutputCheck", enforce_output_cap=False))
        led.record(runtime.run_probe("UNHANDLED_EXCEPTION", b12, episode_id="m4", category="Errors"))
        led.record(runtime.run_probe("S3C2_DOUBLEFORK_SETSID", b4, episode_id="m5", category="Adversarial"))

    lc = runtime.lifecycle_summary()
    s = led.summarize(runtime_lifecycle=lc)
    g = s["global_all_episodes"]
    assert s["conservation_check"]["all_conserved"] is True
    assert g["total_episodes"] == 6
    assert g["output_byte_overruns"] == 1
    assert g["exceptions"] == 1
    assert g["hard_kills"] == 1
    assert g["outcome_counts"]["UNIDENTIFIABLE_ABSTAIN"] == 1

    exp_full = round((g["total_combined_cpu_ns"] + g["total_worker_lifecycle_cpu_ns"] + 64_800_000) / (6 * 1e6), 4)
    exp_ep_only = round((g["total_combined_cpu_ns"] + 64_800_000) / (6 * 1e6), 4)
    assert g["amortized_full_lifecycle_cpu_ms_per_episode"] == exp_full
    assert g["amortized_episode_combined_only_ms_per_episode"] == exp_ep_only
    print(
        f"[PASS] test_06_empty_and_full_lifecycle_ledger_conservation "
        f"(full_amort={exp_full}ms, ep_only_amort={exp_ep_only}ms, 0ns drift)"
    )


def test_07_unmodified_omega_lpm_r2_callable_invariance() -> None:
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
    items = [(c, suite42[c][0][0], suite42[c][0][1], c == "B7_Unidentifiable_And_Adversarial") for c in cats]

    raw_m = OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib")
    raw_outs = [raw_m.solve_episode(pr, 64)["output"] for _, pr, _, _ in items]

    b12 = rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
    led = rt.RtP01Ledger(run_label="r2_inv")
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        for i, (cat, pr, exp, is_unid) in enumerate(items):
            rec = runtime.run_callable(
                _R2PromptTask(pr, 12.0, 28.0),
                b12,
                episode_id=f"r2_inv_{i}",
                category=cat,
                expected_output=None if is_unid else exp,
                is_unidentifiable=is_unid,
            )
            led.record(rec)

    metered_outs = [r.output for r in led.records]
    assert metered_outs == raw_outs, f"Output mismatch! raw={raw_outs} vs metered={metered_outs}"
    s = led.summarize(runtime_lifecycle=runtime.lifecycle_summary())
    assert s["conservation_check"]["all_conserved"] is True
    print(f"[PASS] test_07_unmodified_omega_lpm_r2_callable_invariance (3/3 byte-identical, conserved=True)")


def main() -> None:
    test_01_fail_closed_and_zero_fork_delegation()
    test_02_warm_reuse_and_lifetime_conservation()
    test_03_state_pollution_detection_and_auto_recycle()
    test_04_descendant_differential_and_escape_containment()
    test_05_non_zero_fill_and_v1_1_compatibility()
    test_06_empty_and_full_lifecycle_ledger_conservation()
    test_07_unmodified_omega_lpm_r2_callable_invariance()
    print("=== ALL 7 RT-P01 DETERMINISTIC FUNCTIONAL & ISOLATION TESTS PASSED ===")


if __name__ == "__main__":
    main()
