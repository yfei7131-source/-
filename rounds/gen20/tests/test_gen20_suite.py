"""PROJECT Ω / Gen-20: Adversarial Resource, Output-Budget, Cycle & Wake-Sleep Verification Suite."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from omega_lpm_gen20 import OmegaLPMGen20
from preregistered_blind_suite_gen20 import build_blind_suite_gen20, build_wake_training_tasks
from resource_guard_gen20 import (
    HardBudget,
    HardRuntimeGuard,
    ResourceBudgetExceeded,
    StrictImmutableByteLRU,
    enforce_output_byte_budget,
    run_isolated_os_limit_probe,
)


def test_1_output_byte_budget_0_1_2_empty_utf8() -> None:
    # 1A. Direct unit checks for 0, 1, 2, empty, and multi-byte UTF-8 ("你好世界" = 12 UTF-8 bytes)
    b0, eos0, tr0 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=0)
    assert b0 == b"" and tr0 is True and len(b0) == 0
    b1, _, tr1 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=1)
    assert b1 == b"A" and tr1 is True and len(b1) == 1
    b2, _, tr2 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=2)
    assert b2 == b"AB" and tr2 is True and len(b2) == 2
    be, _, tre = enforce_output_byte_budget(b"", max_output_bytes=10)
    assert be == b"" and tre is False
    # UTF-8 multibyte safety: "你好世界" (each char 3 bytes) capped at 4 bytes -> "你" (3 bytes, valid UTF-8!)
    bu, _, tru = enforce_output_byte_budget("你好世界\n".encode("utf-8"), max_output_bytes=4)
    assert len(bu) <= 4 and bu.decode("utf-8") == "你" and tru is True

    # 1B. End-to-end OmegaLPMGen20 solve_episode MUST obey max_output_bytes=2 (fixes Gen-19 6-byte bug!)
    m = OmegaLPMGen20()
    pr = "ALPHA:ab|PAD:z|BETA:ab\nALPHA:cd|PAD:w|BETA:cd\nALPHA:XYZUVW|PAD:q|BETA:"
    r2 = m.solve_episode(pr, max_output_bytes=2)
    assert r2["bytes_len"] <= 2 and len(r2["output"].encode("utf-8")) <= 2 and r2["truncated"] is True
    r0 = m.solve_episode(pr, max_output_bytes=0)
    assert r0["bytes_len"] == 0 and r0["output"] == ""
    print(f"[PASS] test_1_output_byte_budget_0_1_2_empty_utf8 (max=2 -> {r2['output']!r} ({r2['bytes_len']}B), UTF8_4B -> {bu.decode()!r})")


def test_2_semicolon_and_pipe_separator_fixed() -> None:
    m = OmegaLPMGen20()
    suite = build_blind_suite_gen20(seed=42)["Blind_2_Separator_Variation_Copy"]
    ok = sum(1 for pr, tg in suite if m.solve_episode(pr, max_output_bytes=64)["output"] == tg)
    assert ok == len(suite), f"Separator variation copy failed: {ok}/{len(suite)}"
    print(f"[PASS] test_2_semicolon_and_pipe_separator_fixed ({ok}/{len(suite)} across '; ', ' || ', '\\t', '\\n')")


def test_3_infinite_loop_graph_cycle_blocked() -> None:
    m = OmegaLPMGen20()
    res = m.solve_episode("A@B;B@A;ASK:A@", max_output_bytes=64)
    assert res["output"] == "<ABSTAIN>" and res["channel"] == "ATQ_CYCLE_DETECTED_ABSTAIN"
    print(f"[PASS] test_3_infinite_loop_graph_cycle_blocked (channel={res['channel']})")


def test_4_wake_sleep_library_discovers_macros_and_solves_deep_b6() -> None:
    m = OmegaLPMGen20(max_synth_evals=1800)
    wake = build_wake_training_tasks(seed=2026)
    admitted = m.wake_sleep_train_library(wake, max_macros=4)
    assert len(admitted) >= 2, f"Expected >= 2 compressed macros, got {admitted}"
    macro_bodies = [mc.body.pretty() for mc in admitted]
    assert "mul($0, $0)" in macro_bodies, f"Did not autonomously discover squaring macro! Got: {macro_bodies}"

    # Verify it solves Gen-19's B6 `(x^2 + 3*y^2) % 17` purely via composition (ZERO hardcoded B6!)
    pts = [(2, 3), (4, 1), (5, 2), (1, 6), (3, 4), (6, 2)]
    lines = [f"Q({x},{y})={(x*x + 3*y*y) % 17}" for x, y in pts]
    lines.append("Q(7,5)=")
    res = m.solve_episode("\n".join(lines), max_output_bytes=32)
    expected = f"{(7*7 + 3*5*5) % 17}\n"
    assert res["output"] == expected, f"Failed B6 via Wake-Sleep composition: {res} != {expected!r}"
    print(f"[PASS] test_4_wake_sleep_library_discovers_macros_and_solves_deep_b6 (macros={macro_bodies}, ch={res['channel']})")


def test_5_resource_regressions_rlimit_and_checkpoint() -> None:
    # NumPy setflags + object-array + negative charge + zero post-timeout + RLIMIT_AS + checkpoint
    lru: StrictImmutableByteLRU[bytes, object] = StrictImmutableByteLRU(max_bytes=2048)
    arr = np.array([1.0, 2.0], dtype=np.float64)
    assert lru.put(b"a", arr) is True
    got = lru.get(b"a")
    got.setflags(write=True)
    got[0] = -999.0
    assert lru.get(b"a")[0] == 1.0

    blocked_obj = False
    try:
        lru.put(b"bad", np.array([{"x": [1]}], dtype=object))
    except TypeError:
        blocked_obj = True
    assert blocked_obj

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

    m = OmegaLPMGen20(use_coherent_mix=True)
    tr = b"def foo(x):\n    return x * x\ndef bar(y):\n    return y + 1\n" * 6
    te = b"def baz(z):\n    return z * z\n"
    m.train_bytes(tr)
    b1 = m.eval_bpc(te, online=False)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ckpt20.json"
        m.save_checkpoint(p)
        m2 = OmegaLPMGen20.load_checkpoint(p)
        b2 = m2.eval_bpc(te, online=False)
    assert abs(b1 - b2) < 1e-12
    print(f"[PASS] test_5_resource_regressions_rlimit_and_checkpoint (RLIMIT_AS OK, ckpt diff={abs(b1-b2):.2e})")


def main() -> None:
    test_1_output_byte_budget_0_1_2_empty_utf8()
    test_2_semicolon_and_pipe_separator_fixed()
    test_3_infinite_loop_graph_cycle_blocked()
    test_4_wake_sleep_library_discovers_macros_and_solves_deep_b6()
    test_5_resource_regressions_rlimit_and_checkpoint()
    print("=== ALL 5 GEN-20 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
