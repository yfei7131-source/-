"""PROJECT Ω / Gen-17: Automated Test Suite & Audit Counterexample Verification.

Verifies:
1. Counterexample 1 (Nested-Object Memory Bypass): Demonstrates Gen-16 shallow-size bypass
   vs Gen-17 `DeepByteBoundedLRU` strict recursive byte enforcement.
2. Counterexample 2 (Post-Timeout Continued Operations): Demonstrates Gen-16 stride-64
   post-timeout leak vs Gen-17 `HardRuntimeGuard` ZERO post-timeout ops + sticky latch.
3. OS-Level Subprocess Isolation (`RLIMIT_AS=256MB` triggers `MemoryError` cleanly).
4. Probability Normalization & Bit-Exact Checkpoint Roundtrip (`diff < 1e-12`).
5. `T5_3Hop_MultiStep` 3-hop conflict fix (`>= 96%` full 5-byte rollout vs Gen-16's `86.4%`).
6. Independent OOD sanity checks (`OOD_1_UnseenDelim_MultiCharKV`, `OOD_2_LengthExtrap_6Hop_Shuffled`).
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from omega_uqm_gen17 import OmegaUQMGen17
from ood_benchmarks_gen17 import build_independent_ood_suite, build_legacy_t1_t5_regression
from resource_guard_gen17 import (
    DeepByteBoundedLRU,
    HardBudget,
    HardRuntimeGuard,
    ResourceBudgetExceeded,
    deep_object_bytes,
    run_isolated_os_limit_probe,
)


def test_1_nested_object_memory_counterexample() -> None:
    # Nested payload whose shallow dict size looks small (1 key), but deep size is > 80 KB!
    nested_payload = {"inner": [i for i in range(10000)]}
    shallow_est_gen16 = 96 + 4 + (len(nested_payload) * 48 + 64)  # Gen-16 saw ~212 bytes!
    true_deep_bytes = deep_object_bytes(nested_payload)
    assert shallow_est_gen16 < 512 and true_deep_bytes > 50_000, "Counterexample setup invalid"

    # Gen-17 DeepByteBoundedLRU MUST reject this 80+ KB nested object under a 4 KB ceiling!
    lru: DeepByteBoundedLRU[bytes, dict] = DeepByteBoundedLRU(max_bytes=4096)
    inserted = lru.put(b"nest", nested_payload)
    assert inserted is False, "DeepByteBoundedLRU failed to reject oversized nested object!"
    assert lru.used_bytes == 0 and lru.verify_true_deep_bytes() == 0

    # Normal small nested objects fit cleanly and never exceed ceiling
    for i in range(50):
        lru.put(f"k{i}".encode(), {"a": [i, i + 1]})
        assert lru.verify_true_deep_bytes() <= 4096
    print(f"[PASS] test_1_nested_object_memory_counterexample (Gen16_shallow={shallow_est_gen16}B vs true_deep={true_deep_bytes}B -> REJECTED)")


def test_2_post_timeout_zero_ops_counterexample() -> None:
    # Set a 1.0 ms hard deadline, sleep 3.0 ms so deadline has already passed,
    # then verify ZERO ops can execute and sticky latch blocks any subsequent call!
    guard = HardRuntimeGuard(HardBudget(max_wall_ms=1.0, max_ops=1_000_000))
    time.sleep(0.003)
    ops_executed_after_timeout = 0
    for _ in range(10):
        try:
            guard.charge(1, "post_timeout_probe")
            ops_executed_after_timeout += 1
        except ResourceBudgetExceeded as e:
            assert e.code == "HARD_TIME_LIMIT"
    assert ops_executed_after_timeout == 0, f"Executed {ops_executed_after_timeout} ops after timeout!"
    assert guard.ops == 0 and guard.tripped is True
    print("[PASS] test_2_post_timeout_zero_ops_counterexample (0 post-timeout ops, sticky latch verified)")


def test_3_os_subprocess_rlimit_as() -> None:
    res = run_isolated_os_limit_probe(rlimit_as_mb=256, alloc_mb=512)
    assert res["triggered"] is True, f"OS RLIMIT_AS failed: {res}"
    print(f"[PASS] test_3_os_subprocess_rlimit_as (triggered=True, ru_maxrss={res['ru_maxrss_bytes']/1e6:.1f} MB)")


def test_4_prob_norm_and_checkpoint_roundtrip() -> None:
    tr = b"def add(x, y):\n    return x + y\ndef mul(a, b):\n    return a * b\n" * 8
    te = b"def sub(u, v):\n    return u - v\n"
    m = OmegaUQMGen17(use_atq=True, use_coherent_mix=True)
    m.train_bytes(tr)
    m.reset_stream_window()
    for b in te[:10]:
        m._index_stream_pos(len(m.history))
        m.atq.step(b)
        m.history.append(b)
    p_dist, alpha = m.predict_dist(online=False)
    assert abs(float(np.sum(p_dist)) - 1.0) < 1e-12
    assert float(np.min(p_dist)) >= 0.0 and 0.0 <= alpha <= 1.0

    bpc1, _ = m.eval_bpc(te, online=False)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ckpt17.json"
        m.save_checkpoint(p)
        m2 = OmegaUQMGen17.load_checkpoint(p)
        bpc2, _ = m2.eval_bpc(te, online=False)
    assert abs(bpc1 - bpc2) < 1e-12, f"Checkpoint mismatch: {bpc1} vs {bpc2}"
    print(f"[PASS] test_4_prob_norm_and_checkpoint_roundtrip (diff={abs(bpc1 - bpc2):.2e})")


def test_5_t5_3hop_conflict_fixed_and_ood_sanity() -> None:
    leg = build_legacy_t1_t5_regression(seed=42)
    tr5, te5 = leg["T5_3Hop_MultiStep"]
    m = OmegaUQMGen17(use_atq=True)
    m.train_bytes(tr5)
    acc5 = sum(1 for pr, tg in te5 if m.generate(pr, max_new_bytes=len(tg)) == tg) / len(te5)
    assert acc5 >= 0.96, f"T5 3-hop conflict not fixed: {acc5}"

    ood = build_independent_ood_suite(seed=42)
    tr1, te1 = ood["OOD_1_UnseenDelim_MultiCharKV"]
    m1 = OmegaUQMGen17(use_atq=True)
    m1.train_bytes(tr1)
    acc_o1 = sum(1 for pr, tg in te1 if m1.generate(pr, max_new_bytes=len(tg)) == tg) / len(te1)

    tr2, te2 = ood["OOD_2_LengthExtrap_6Hop_Shuffled"]
    m2 = OmegaUQMGen17(use_atq=True)
    m2.train_bytes(tr2)
    acc_o2 = sum(1 for pr, tg in te2 if m2.generate(pr, max_new_bytes=len(tg)) == tg) / len(te2)

    assert acc_o1 >= 0.96, f"OOD_1 UnseenDelim KV failed: {acc_o1}"
    assert acc_o2 >= 0.96, f"OOD_2 6-Hop Shuffled failed: {acc_o2}"
    print(f"[PASS] test_5_t5_3hop_conflict_fixed_and_ood_sanity (T5={acc5*100:.1f}%, OOD1={acc_o1*100:.1f}%, OOD2_6Hop={acc_o2*100:.1f}%)")


def main() -> None:
    test_1_nested_object_memory_counterexample()
    test_2_post_timeout_zero_ops_counterexample()
    test_3_os_subprocess_rlimit_as()
    test_4_prob_norm_and_checkpoint_roundtrip()
    test_5_t5_3hop_conflict_fixed_and_ood_sanity()
    print("=== ALL 5 GEN-17 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
