"""PROJECT Ω / Gen-21-R1: Automated Regression, WP04 Separator, End-to-End Budget & Autonomous Gating Tests."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

PKG_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR / "src"))
sys.path.insert(0, str(PKG_DIR / "tests"))

from omega_lpm_r1 import KNode, LearnedSubroutine, OmegaLPMR1, parse_fewshot_mdl_r1
from preregistered_suite_r1 import build_blind_suite_r1, build_validation_tasks_r1, build_wake_tasks_r1
from resource_guard_r1 import (
    HardBudget,
    HardRuntimeGuard,
    ResourceBudgetExceeded,
    StrictImmutableByteLRU,
    enforce_output_byte_budget,
    run_isolated_os_limit_probe,
)


def test_1_wp04_next_record_multibyte_and_ambiguity() -> None:
    m = OmegaLPMR1()
    # Explicitly closes REVIEW.md counterexamples: |NEXT|, RECORD, @@@, ◇◇, double-space, UTF-8!
    seps = [" |NEXT| ", " RECORD ", " @@@ ", " ◇◇ ", "  ", " ~ ", " ### ", " <SEP> ", " 【分隔】 ", " ◆ ", " ｜ ", " —— "]
    for sep in seps:
        pr = sep.join([
            "SRC:ab/PAD:xxxxxxxx/DST:ab",
            "SRC:cd/PAD:yyyyyyyy/DST:cd",
            "SRC:ghi/PAD:zzzzzzzz/DST:",
        ])
        r = m.solve_episode(pr, max_output_bytes=64)
        assert r["output"] == "ghi\n", f"WP04 separator failed on {sep!r}: {r}"

    # Multi-byte UTF-8 payload with unknown separator
    pr_utf8 = " |NEXT| ".join([
        "K:苹果/P:xxxx/V:苹果",
        "K:香蕉/P:yyyy/V:香蕉",
        "K:橘子/P:zzzz/V:",
    ])
    r_utf8 = m.solve_episode(pr_utf8, max_output_bytes=64)
    assert r_utf8["output"] == "橘子\n", f"UTF-8 payload failed: {r_utf8}"

    # Full N5 adversarial separator suite
    suite = build_blind_suite_r1(seed=42)["N5_WP04_Adversarial_Separators"]
    ok = sum(1 for pr, tg, _ in suite if m.solve_episode(pr, max_output_bytes=64)["output"] == tg)
    assert ok == len(suite), f"N5 suite failed: {ok}/{len(suite)}"
    print(f"[PASS] test_1_wp04_next_record_multibyte_and_ambiguity (12/12 explicit + UTF-8 + {ok}/{len(suite)} N5)")


def test_2_strict_e2e_cpu_budget_zero_overruns() -> None:
    m = OmegaLPMR1(max_synth_evals=500_000, max_e2e_cpu_ms=4.0, use_mitm=True, autonomous_gating=False)
    # Hard unsolvable cubic mod-19 prompt that would exhaust budget
    pr = "H(3,4)=7\nH(5,2)=11\nH(6,7)=3\nH(2,9)=14\nH(8,3)=5\nH(4,6)=12\nH(7,5)="
    r = m.solve_episode(pr, max_output_bytes=64)
    assert r["output"] == "<ABSTAIN>", f"Expected abstain on budget exhaust: {r}"
    assert r["budget_exceeded"] is True and r["e2e_cpu_ms"] <= 5.0, f"Budget guard failed: {r}"
    print(f"[PASS] test_2_strict_e2e_cpu_budget_zero_overruns (e2e={r['e2e_cpu_ms']:.2f}ms, ch={r['channel']})")


def test_3_autonomous_voi_gating_and_closed_loop_feedback() -> None:
    wake = build_wake_tasks_r1(2026)
    val = build_validation_tasks_r1(9001)
    m = OmegaLPMR1(max_synth_evals=1800, max_e2e_cpu_ms=12.0, allow_binary_macros=True, use_mitm=True, autonomous_gating=True)
    admitted = m.wake_sleep_train_library(wake, max_macros=4)
    assert len(admitted) >= 2
    m.calibrate_on_validation(val)
    # Check that closed-loop feedback updated Beta-Bernoulli counts
    assert any(mc.invocations > 0 for mc in m.library.macros.values())

    # On no-shared-structure xor task, Stage 1 fast-path should solve WITHOUT binary macro overhead!
    pr_xor = "N(3,5)=7\nN(4,9)=14\nN(7,2)=6\nN(6,11)=14\nN(2,8)=11\nN(5,12)=10\nN(9,6)="
    r_xor = m.solve_episode(pr_xor, max_output_bytes=32)
    assert r_xor["output"] == f"{(9 ^ 6) + 1}\n", f"XOR failed: {r_xor}"
    assert m.last_synth_stats.stage_solved == 1, f"Expected Stage 1 fast-path, got stage {m.last_synth_stats.stage_solved}"
    print(f"[PASS] test_3_autonomous_voi_gating_and_closed_loop_feedback (stage1_xor={r_xor['e2e_cpu_ms']:.2f}ms, ch={r_xor['channel']})")


def test_4_output_budget_cycle_guard_and_unidentifiable_regression() -> None:
    b0, _, tr0 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=0)
    b2, _, tr2 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=2)
    bu, _, tru = enforce_output_byte_budget("你好世界\n".encode("utf-8"), max_output_bytes=4)
    assert b0 == b"" and tr0 and b2 == b"AB" and tr2 and bu.decode("utf-8") == "你" and tru

    m = OmegaLPMR1()
    r_cyc = m.solve_episode("A@B;B@A;ASK:A@", max_output_bytes=64)
    assert r_cyc["output"] == "<ABSTAIN>" and r_cyc["channel"] == "ATQ_CYCLE_DETECTED_ABSTAIN"

    suite = build_blind_suite_r1(seed=42)["B7_Unidentifiable_And_Adversarial"]
    ab_ok = sum(1 for pr, _, _ in suite if m.solve_episode(pr, max_output_bytes=64)["output"] == "<ABSTAIN>")
    assert ab_ok == len(suite)
    print(f"[PASS] test_4_output_budget_cycle_guard_and_unidentifiable_regression (UTF-8+cycle+{ab_ok}/{len(suite)} B7)")


def test_5_resource_guard_rlimit_and_checkpoint_roundtrip() -> None:
    lru: StrictImmutableByteLRU[bytes, object] = StrictImmutableByteLRU(max_bytes=2048)
    arr = np.array([1.0, 2.0], dtype=np.float64)
    assert lru.put(b"a", arr) is True
    got = lru.get(b"a")
    got.setflags(write=True)
    got[0] = -999.0
    assert lru.get(b"a")[0] == 1.0

    blocked = False
    try:
        lru.put(b"bad", np.array([{"x": [1]}], dtype=object))
    except TypeError:
        blocked = True
    assert blocked

    g = HardRuntimeGuard(HardBudget(max_wall_ms=1.0, max_ops=100))
    time.sleep(0.003)
    hit = False
    try:
        g.charge(1)
    except ResourceBudgetExceeded:
        hit = True
    assert hit and g.ops == 0

    probe = run_isolated_os_limit_probe(rlimit_as_mb=256, alloc_mb=512)
    assert probe["triggered"] is True

    m = OmegaLPMR1(autonomous_gating=True)
    m.wake_sleep_train_library(build_wake_tasks_r1(2026), max_macros=4)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "lib_r1.json"
        m.save_library_checkpoint(p)
        m2 = OmegaLPMR1.load_library_checkpoint(p, autonomous_gating=True)
        assert len(m2.library.macros) == len(m.library.macros)
        for nm in m.library.macros:
            assert m2.library.macros[nm].body == m.library.macros[nm].body
    print(f"[PASS] test_5_resource_guard_rlimit_and_checkpoint_roundtrip (RLIMIT_AS OK, macros={len(m2.library.macros)})")


def main() -> None:
    test_1_wp04_next_record_multibyte_and_ambiguity()
    test_2_strict_e2e_cpu_budget_zero_overruns()
    test_3_autonomous_voi_gating_and_closed_loop_feedback()
    test_4_output_budget_cycle_guard_and_unidentifiable_regression()
    test_5_resource_guard_rlimit_and_checkpoint_roundtrip()
    print("=== ALL 5 GEN-21-R1 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
