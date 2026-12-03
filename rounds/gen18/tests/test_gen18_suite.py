"""PROJECT Ω / Gen-18: Automated Verification & Audit Regression Suite.

Tests ALL FOUR Gen-17 independent audit resource counterexamples + algorithmic correctness:
1. Post-Insertion Object Mutation Memory Bypass (`ImmutableByteBoundedLRU` blocks >1MB mutation).
2. Negative Operation Budget & Negative Limit Bypass (`HardRuntimeGuard` raises `ValueError`).
3. Bounded ATQ Relation Table (`max_window=16` on 2,000B newline-free stream stays <= 16 edges, NOT 1,999).
4. Zero Post-Timeout Ops + OS-level Subprocess `RLIMIT_AS=256MB`.
5. Sparse `CoherentPhaseMix` Exactness (`|p_sparse - p_dense| < 1e-14`, `|sum(p) - 1| < 1e-12`).
6. OOD_3 Long-Distractor Variable-Length Copy (`>= 96%` on unseen non-SRC/DST anchors!) + OOD_7 Ambiguity Refusal + Checkpoint Roundtrip.
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from inductive_law_and_ood_gen18 import MDLModularInductionChannel, build_independent_ood_suite_gen18, build_math_induction_tasks
from omega_uqm_gen18 import BoundedATQ, OmegaUQMGen18
from resource_guard_gen18 import (
    HardBudget,
    HardRuntimeGuard,
    ImmutableByteBoundedLRU,
    ResourceBudgetExceeded,
    run_isolated_os_limit_probe,
)


def test_1_post_insert_mutation_blocked() -> None:
    lru: ImmutableByteBoundedLRU[bytes, dict] = ImmutableByteBoundedLRU(max_bytes=512)
    payload = {"k": [1, 2]}
    ok = lru.put(b"item", payload)
    assert ok is True
    bytes_before = lru.verify_true_deep_bytes()
    assert bytes_before <= 512

    # Attacker mutates the original object AFTER insertion to > 1 MB!
    payload["k"].extend(range(100_000))
    bytes_after = lru.verify_true_deep_bytes()
    assert bytes_after == bytes_before <= 512, f"Post-insert mutation leaked: {bytes_after}B!"
    print(f"[PASS] test_1_post_insert_mutation_blocked (cached stayed {bytes_after}B <= 512B despite >1MB caller mutation)")


def test_2_negative_budget_and_charge_rejected() -> None:
    guard = HardRuntimeGuard(HardBudget(max_wall_ms=5000.0, max_ops=100))
    guard.charge(50, "valid")
    for bad in (-1000, -1, 0, True, 1.5):
        raised = False
        try:
            guard.charge(bad, "bad_charge")  # type: ignore[arg-type]
        except ValueError:
            raised = True
        assert raised, f"charge({bad!r}) was not rejected!"
    assert guard.ops == 50

    for bad_kw in ({"max_ops": -10}, {"max_wall_ms": -1.0}, {"max_rss_delta_bytes": 0}):
        raised = False
        try:
            HardBudget(**bad_kw)  # type: ignore[arg-type]
        except ValueError:
            raised = True
        assert raised, f"HardBudget({bad_kw}) was not rejected!"
    print("[PASS] test_2_negative_budget_and_charge_rejected")


def test_3_bounded_atq_no_unbounded_growth() -> None:
    # Gen-17 audit bug: max_window=16 accumulated 1,999 keys on a long newline-free stream!
    atq = BoundedATQ(max_window=16, max_edges=16)
    stream = ";".join(f"k{i}=v{i}" for i in range(400)).encode()  # > 3,000 bytes, NO newlines!
    max_seen = 0
    for b in stream:
        atq.step(b)
        max_seen = max(max_seen, len(atq.edges))
    assert max_seen <= 16, f"BoundedATQ exceeded max_window=16: {max_seen}"
    print(f"[PASS] test_3_bounded_atq_no_unbounded_growth (3000+B no-newline stream, max_edges={max_seen} <= 16)")


def test_4_zero_post_timeout_and_os_rlimit() -> None:
    guard = HardRuntimeGuard(HardBudget(max_wall_ms=1.0, max_ops=100_000))
    time.sleep(0.003)
    executed = 0
    for _ in range(5):
        try:
            guard.charge(1, "after_deadline")
            executed += 1
        except ResourceBudgetExceeded as e:
            assert e.code == "HARD_TIME_LIMIT"
    assert executed == 0 and guard.ops == 0

    res = run_isolated_os_limit_probe(rlimit_as_mb=256, alloc_mb=512)
    assert res["triggered"] is True
    print(f"[PASS] test_4_zero_post_timeout_and_os_rlimit (0 post-timeout ops, RLIMIT_AS triggered, ru_maxrss={res['ru_maxrss_bytes']/1e6:.1f}MB)")


def test_5_sparse_coherent_mix_bit_exact() -> None:
    m = OmegaUQMGen18(use_coherent_mix=True)
    tr = b"def foo(x):\n    return x + 1\ndef bar(y):\n    return y * 2\n" * 6
    m.train_bytes(tr)
    m.reset_stream_window()
    for b in b"def baz(z):\n    ret":
        m._index_stream_pos(len(m.history))
        m.atq.step(b)
        m.casm.step(b, m.history, learn=False)
        m.history.append(b)
    ctx = bytes(m.history[-5:])
    p_lit_arr = m.lit.predict_dist(ctx)
    ptr_d, _, _, _, _, _ = m._pointer_predict()
    alpha = 0.35
    dense_dist = m._coherent_full_dist(p_lit_arr, ptr_d, alpha)
    assert abs(float(dense_dist.sum()) - 1.0) < 1e-12
    max_diff = max(abs(float(dense_dist[s]) - m._sparse_coherent_prob(p_lit_arr, ptr_d, alpha, s)) for s in range(256))
    assert max_diff < 1e-14, f"Sparse coherent mismatch: {max_diff}"
    print(f"[PASS] test_5_sparse_coherent_mix_bit_exact (max_diff={max_diff:.2e}, sum_err={abs(float(dense_dist.sum())-1.0):.2e})")


def test_6_ood3_solved_ood7_refusal_and_math_law() -> None:
    suite = build_independent_ood_suite_gen18(seed=42)
    # OOD_3: Gen-17 was 0.0%!
    tr3, te3 = suite["OOD_3_VarLen_Copy_LongDistractor"]
    m = OmegaUQMGen18(use_casm=True, use_atq=True)
    m.train_bytes(tr3)
    acc3 = sum(1 for pr, tg in te3 if m.generate(pr, max_new_bytes=len(tg)) == tg) / len(te3)
    assert acc3 >= 0.96, f"OOD_3 failed: {acc3}"

    # Checkpoint bit-exact roundtrip
    bpc1, _ = m.eval_bpc(tr3[:200], online=False)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ckpt18.json"
        m.save_checkpoint(p)
        m2 = OmegaUQMGen18.load_checkpoint(p)
        bpc2, _ = m2.eval_bpc(tr3[:200], online=False)
    assert abs(bpc1 - bpc2) < 1e-12

    # OOD_7: Ambiguity / missing-key abstention
    tr7, te7 = suite["OOD_7_Ambiguity_Refusal"]
    m7 = OmegaUQMGen18(use_casm=True, use_atq=True)
    m7.train_bytes(tr7)
    acc7 = sum(1 for pr, tg in te7 if m7.generate(pr, max_new_bytes=1, abstain_on_ambig=True) == tg) / len(te7)
    assert acc7 >= 0.90, f"OOD_7 abstention too low: {acc7}"

    # OOD_6: Inductive math law mod 11 + random map refusal
    mt = build_math_induction_tasks(seed=42)
    ch = MDLModularInductionChannel()
    assert ch.fit(mt["affine_mod11_train"]) is True
    acc_m = sum(1 for x, y, z in mt["affine_mod11_test"] if ch.predict(x, y) == z) / len(mt["affine_mod11_test"])
    assert acc_m == 1.0
    ch_rand = MDLModularInductionChannel()
    assert ch_rand.fit(mt["random_map_train"]) is False and ch_rand.status == "REFUSED_NO_MDL_LAW"
    print(f"[PASS] test_6_ood3_solved_ood7_refusal_and_math_law (OOD3={acc3*100:.1f}%, OOD7_abstain={acc7*100:.1f}%, OOD6_mod11={acc_m*100:.1f}%, RandRefused=True)")


def main() -> None:
    test_1_post_insert_mutation_blocked()
    test_2_negative_budget_and_charge_rejected()
    test_3_bounded_atq_no_unbounded_growth()
    test_4_zero_post_timeout_and_os_rlimit()
    test_5_sparse_coherent_mix_bit_exact()
    test_6_ood3_solved_ood7_refusal_and_math_law()
    print("=== ALL 6 GEN-18 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
