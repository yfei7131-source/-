"""PROJECT Ω / Gen-21-R2: Automated Verification Suite for WP01 Budget Credibility, WP02 Stratified VOI & Regressions."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

PKG_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR / "src"))
sys.path.insert(0, str(PKG_DIR / "tests"))

from omega_lpm_r2 import KNode, LearnedSubroutine, OmegaLPMR2
from preregistered_suite_r1 import build_blind_suite_r1, build_validation_tasks_r1, build_wake_tasks_r1
from preregistered_suite_r2 import build_new_blind_suite_r2, build_wp01_input_stress_cases
from resource_guard_r2 import (
    EpisodeBudgetSpec,
    ExternalEpisodeMeter,
    HardBudget,
    HardRuntimeGuard,
    IsolatedSubprocessExecutor,
    ResourceBudgetExceeded,
    StrictImmutableByteLRU,
    enforce_output_byte_budget,
    run_isolated_os_limit_probe,
)


def test_1_wp01_abstain_overruns_never_masked() -> None:
    """Verify ExternalEpisodeMeter counts budget overruns even when output == '<ABSTAIN>'."""
    budget = EpisodeBudgetSpec(max_cpu_ms=2.0, max_wall_ms=4.0, max_output_bytes=64)

    def _slow_abstainer():
        t0 = time.process_time()
        x = 1
        while (time.process_time() - t0) < 0.0045:
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        return {"output": "<ABSTAIN>", "channel": "FAKE_TIMEOUT_ABSTAIN", "e2e_cpu_ms": 4.5, "e2e_wall_ms": 4.5}

    rec = ExternalEpisodeMeter.run_measured(_slow_abstainer, budget)
    assert rec.output == "<ABSTAIN>"
    assert rec.strict_cpu_overrun is True, f"Failed to flag <ABSTAIN> CPU overrun: {rec}"
    assert rec.tol_cpu_overrun is True and rec.cpu_overrun_ms > 2.0
    print(f"[PASS] test_1_wp01_abstain_overruns_never_masked (overrun_ms={rec.cpu_overrun_ms:.3f}ms flagged on <ABSTAIN>)")


def test_2_wp01_cpu_wall_output_budget_separation() -> None:
    """Verify independent enforcement of CPU budget, Wall-Clock budget, and Output Byte budget."""
    # 1. Output byte budget (0, 2, multi-byte UTF-8)
    b0, _, tr0 = enforce_output_byte_budget(b"12345\n", max_output_bytes=0)
    b2, _, tr2 = enforce_output_byte_budget(b"12345\n", max_output_bytes=2)
    bu, _, tru = enforce_output_byte_budget("知识调用\n".encode("utf-8"), max_output_bytes=5)
    assert b0 == b"" and tr0 and b2 == b"12" and tr2 and bu.decode("utf-8") == "知" and tru

    # 2. Tight Wall-Clock budget with loose CPU budget via IsolatedSubprocessExecutor on sleep stall
    iso = IsolatedSubprocessExecutor(
        lambda: OmegaLPMR2(500_000, max_e2e_cpu_ms=50.0, max_e2e_wall_ms=6.0),
        rlimit_as_mb=384,
        kill_headroom_ms=2.0,
    )
    try:
        r_slp = iso.execute_noncooperative_probe("SLEEP_STALL", wall_budget_ms=6.0)
        assert r_slp["output"] == "<ABSTAIN>" and r_slp["hard_killed"] is True
        assert r_slp["termination_wall_ms"] <= 6.0 + 3.5, f"Wall kill latency exceeded bound: {r_slp}"
    finally:
        iso.close()

    # 3. Tight CPU budget (4.0 ms) with loose Wall-Clock budget (50.0 ms)
    m_cpu = OmegaLPMR2(500_000, max_e2e_cpu_ms=4.0, max_e2e_wall_ms=50.0)
    b_cpu = EpisodeBudgetSpec(max_cpu_ms=4.0, max_wall_ms=50.0, max_output_bytes=64)
    rec_c = ExternalEpisodeMeter.run_measured(
        lambda: m_cpu.solve_episode("H(3,4)=7\nH(5,2)=11\nH(6,7)=3\nH(2,9)=14\nH(8,3)=5\nH(4,6)=12\nH(7,5)=", 64),
        b_cpu,
    )
    assert rec_c.output == "<ABSTAIN>" and not rec_c.strict_cpu_overrun, f"CPU cap violated: {rec_c}"
    print(f"[PASS] test_2_wp01_cpu_wall_output_budget_separation (cpu_4ms={rec_c.ext_cpu_ms:.2f}ms, wall_kill={r_slp['termination_wall_ms']:.2f}ms)")


def test_3_wp01_4ms_historical_and_adversarial_stress_counterexamples() -> None:
    """Verify all 6 WP01 stress counterexamples (including 5000-char/seg |NEXT|, 18k noisy, 100k mega) stay <= 4.0ms."""
    wake = build_wake_tasks_r1(2026)
    val = build_validation_tasks_r1(9001)
    m = OmegaLPMR2(500_000, max_e2e_cpu_ms=4.0, max_e2e_wall_ms=8.0, mode="D_BayesMDL_Stratified_VOI")
    m.wake_sleep_train_library(wake, max_macros=4)
    m.calibrate_on_validation_counterfactual(val)

    cases = build_wp01_input_stress_cases()
    for name, prompt, cpu_b, wall_b, _exp in cases:
        spec = EpisodeBudgetSpec(max_cpu_ms=cpu_b, max_wall_ms=wall_b, max_output_bytes=64)
        rec = ExternalEpisodeMeter.run_measured(
            lambda p=prompt, c=cpu_b, w=wall_b: m.solve_episode(p, 64, max_cpu_ms_override=c, max_wall_ms_override=w),
            spec,
        )
        assert not rec.tol_cpu_overrun, f"WP01 stress overrun on {name}: {rec}"
        assert not rec.tol_wall_overrun, f"WP01 wall overrun on {name}: {rec}"
        if name == "historical_5000char_pad_4ms":
            assert rec.output == "ghi\n" and rec.ext_cpu_ms <= 4.0, f"5k |NEXT| failed: {rec}"
    print(f"[PASS] test_3_wp01_4ms_historical_and_adversarial_stress_counterexamples ({len(cases)}/{len(cases)} within 4.0ms)")


def test_4_wp01_isolated_subprocess_noncooperative_kill_and_respawn() -> None:
    """Verify persistent isolated worker kills non-cooperative infinite CPU loop, enforces RLIMIT_AS, and recovers cleanly."""
    iso = IsolatedSubprocessExecutor(
        lambda: OmegaLPMR2(500_000, max_e2e_cpu_ms=12.0, max_e2e_wall_ms=24.0, mode="A_MITM_NoLib"),
        rlimit_as_mb=384,
        kill_headroom_ms=2.0,
    )
    try:
        r_inf = iso.execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=6.0)
        assert r_inf["hard_killed"] is True and r_inf["output"] == "<ABSTAIN>"
        assert r_inf["termination_wall_ms"] <= 6.0 + 3.5, f"Kill exceeded bound: {r_inf}"

        r_mem = iso.execute_noncooperative_probe("MEM_BLOWUP", wall_budget_ms=20.0)
        assert r_mem["output"] == "<ABSTAIN>" and "MEM_GUARD" in r_mem["channel"]

        # Clean respawned worker solves normal task accurately
        r_ok = iso.execute_episode(
            "F(2,3)=7\nF(3,4)=13\nF(4,5)=21\nF(5,6)=31\nF(6,7)=43\nF(7,8)=",
            EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=24.0, max_output_bytes=64),
        )
        assert r_ok["output"] == "57\n" and r_ok["hard_killed"] is False
    finally:
        iso.close()
    print(f"[PASS] test_4_wp01_isolated_subprocess_noncooperative_kill_and_respawn (kills={iso.kills_count}, term={r_inf['termination_wall_ms']:.2f}ms)")


def test_5_wp02_stratified_voi_eliminates_n3_negative_transfer() -> None:
    """Verify Model D eliminates N3 negative transfer relative to Model A while preserving zero overruns."""
    wake = build_wake_tasks_r1(2026)
    val = build_validation_tasks_r1(9001)
    mw = OmegaLPMR2(1800, allow_binary_macros=True, use_mitm=True)
    mw.wake_sleep_train_library(wake, max_macros=4)
    md = OmegaLPMR2(500_000, 12.0, 28.0, macros=mw.library.macros, mode="D_BayesMDL_Stratified_VOI")
    md.calibrate_on_validation_counterfactual(val)

    ma = OmegaLPMR2(500_000, 12.0, 28.0, macros=None, mode="A_MITM_NoLib")
    spec = EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)

    n3_items = build_blind_suite_r1(42)["N3_New_NoSharedStructure_NegControl"]
    a_ok = d_ok = d_over = 0
    for pr, tg, _ in n3_items:
        ra = ExternalEpisodeMeter.run_measured(lambda p=pr: ma.solve_episode(p, 64), spec)
        rd = ExternalEpisodeMeter.run_measured(lambda p=pr: md.solve_episode(p, 64), spec)
        if ra.output == tg:
            a_ok += 1
        if rd.output == tg:
            d_ok += 1
        if rd.strict_cpu_overrun:
            d_over += 1
    assert d_ok >= a_ok and d_over == 0, f"N3 negative transfer persisted: D={d_ok}, A={a_ok}, over={d_over}"
    print(f"[PASS] test_5_wp02_stratified_voi_eliminates_n3_negative_transfer (D={d_ok}/12 >= A={a_ok}/12, overruns={d_over})")


def test_6_separators_unidentifiable_and_checkpoint_roundtrip() -> None:
    """Verify WP04 separators, B7 + H6 100% unidentifiable abstention, immutable LRU, and checkpoint roundtrip."""
    m = OmegaLPMR2(1800, 12.0, 28.0, mode="D_BayesMDL_Stratified_VOI")
    n5 = build_blind_suite_r1(42)["N5_WP04_Adversarial_Separators"]
    assert all(m.solve_episode(pr, 64)["output"] == tg for pr, tg, _ in n5)

    b7 = build_blind_suite_r1(42)["B7_Unidentifiable_And_Adversarial"]
    h6 = build_new_blind_suite_r2(505)["H6_Unidentifiable_Abstention"]
    assert all(m.solve_episode(pr, 64)["output"] == "<ABSTAIN>" for pr, _, _ in b7)
    assert all(m.solve_episode(pr, 64)["output"] == "<ABSTAIN>" for pr, _, _ in h6)

    lru: StrictImmutableByteLRU[bytes, object] = StrictImmutableByteLRU(max_bytes=2048)
    arr = np.array([3.0, 4.0], dtype=np.float64)
    assert lru.put(b"k", arr) is True
    got = lru.get(b"k")
    got.setflags(write=True)
    got[0] = -1.0
    assert lru.get(b"k")[0] == 3.0

    probe = run_isolated_os_limit_probe(rlimit_as_mb=256, alloc_mb=512)
    assert probe["triggered"] is True

    g = HardRuntimeGuard(HardBudget(max_wall_ms=1.0, max_ops=100))
    time.sleep(0.003)
    tripped = False
    try:
        g.charge(1)
    except ResourceBudgetExceeded:
        tripped = True
    assert tripped

    m.wake_sleep_train_library(build_wake_tasks_r1(2026), max_macros=4)
    with tempfile.TemporaryDirectory() as td:
        ckpt = Path(td) / "r2_lib.json"
        m.save_library_checkpoint(ckpt)
        m2 = OmegaLPMR2.load_library_checkpoint(ckpt)
        assert len(m2.library.macros) == len(m.library.macros)
        for nm in m.library.macros:
            assert m2.library.macros[nm].body == m.library.macros[nm].body
    print(f"[PASS] test_6_separators_unidentifiable_and_checkpoint_roundtrip (N5={len(n5)}/24, B7={len(b7)}/15, H6={len(h6)}/15)")


def main() -> None:
    test_1_wp01_abstain_overruns_never_masked()
    test_2_wp01_cpu_wall_output_budget_separation()
    test_3_wp01_4ms_historical_and_adversarial_stress_counterexamples()
    test_4_wp01_isolated_subprocess_noncooperative_kill_and_respawn()
    test_5_wp02_stratified_voi_eliminates_n3_negative_transfer()
    test_6_separators_unidentifiable_and_checkpoint_roundtrip()
    print("=== ALL 6 GEN-21-R2 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
