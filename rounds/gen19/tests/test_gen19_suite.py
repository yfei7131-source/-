"""PROJECT Ω / Gen-19: Adversarial Resource Counterexample & Algorithmic Regression Suite."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from omega_pqm_gen19 import BoundedATQ, OmegaPQMGen19
from preregistered_blind_suite_gen19 import build_blind_suite_gen19, build_continual_rule_switch_stream
from resource_guard_gen19 import (
    HardBudget,
    HardRuntimeGuard,
    ResourceBudgetExceeded,
    StrictImmutableByteLRU,
    run_isolated_os_limit_probe,
)


class _CustomMutableBox:
    def __init__(self, x):
        self.x = x


def test_1_numpy_setflags_and_object_array_bypass_blocked() -> None:
    lru: StrictImmutableByteLRU[bytes, object] = StrictImmutableByteLRU(max_bytes=4096)

    # 1A. Numeric ndarray: caller mutates original AND mutates returned copy via setflags(write=True)
    arr = np.array([1.0, 2.0, 3.0], dtype=np.float64)
    assert lru.put(b"vec", arr) is True
    arr[0] = 999.0  # Mutate caller array after put
    got1 = lru.get(b"vec")
    assert got1[0] == 1.0, f"Caller post-put mutation leaked: {got1}"
    got1.setflags(write=True)
    got1[:] = -777.0  # Mutate returned copy via setflags(write=True)
    got2 = lru.get(b"vec")
    assert got2[0] == 1.0, f"setflags(write=True) mutation leaked into cache: {got2}"

    # 1B. Object-dtype ndarray containing mutable dict -> MUST raise TypeError!
    obj_arr = np.array([{"nest": [1, 2]}], dtype=object)
    blocked_obj = False
    try:
        lru.put(b"obj_arr", obj_arr)
    except TypeError:
        blocked_obj = True
    assert blocked_obj, "Object-dtype NumPy array was NOT rejected!"

    # 1C. Custom mutable class -> MUST raise TypeError!
    blocked_cls = False
    try:
        lru.put(b"custom", _CustomMutableBox([1, 2]))
    except TypeError:
        blocked_cls = True
    assert blocked_cls, "Custom mutable class was NOT rejected!"
    print("[PASS] test_1_numpy_setflags_and_object_array_bypass_blocked")


def test_2_gen18_resource_regressions_and_os_rlimit() -> None:
    # Post-insert dict mutation
    lru: StrictImmutableByteLRU[bytes, dict] = StrictImmutableByteLRU(max_bytes=512)
    d = {"a": [1, 2]}
    assert lru.put(b"d", d) is True
    b0 = lru.verify_true_deep_bytes()
    d["a"].extend(range(100_000))
    assert lru.verify_true_deep_bytes() == b0 <= 512

    # Negative / zero / bool charges rejected
    g = HardRuntimeGuard(HardBudget(max_wall_ms=5000.0, max_ops=100))
    for bad in (-100, 0, True, 1.5):
        ok = False
        try:
            g.charge(bad)  # type: ignore[arg-type]
        except ValueError:
            ok = True
        assert ok

    # BoundedATQ hard cap on 3,000B newline-free stream
    atq = BoundedATQ(max_window=16, max_edges=16)
    max_e = 0
    for b in ";".join(f"k{i}=v{i}" for i in range(400)).encode():
        atq.step(b)
        max_e = max(max_e, len(atq.edges))
    assert max_e <= 16

    # Zero post-timeout ops + OS RLIMIT_AS
    g2 = HardRuntimeGuard(HardBudget(max_wall_ms=1.0, max_ops=100_000))
    time.sleep(0.003)
    exec_cnt = 0
    for _ in range(5):
        try:
            g2.charge(1)
            exec_cnt += 1
        except ResourceBudgetExceeded:
            pass
    assert exec_cnt == 0 and g2.ops == 0

    probe = run_isolated_os_limit_probe(rlimit_as_mb=256, alloc_mb=512)
    assert probe["triggered"] is True
    print(f"[PASS] test_2_gen18_resource_regressions_and_os_rlimit (max_atq={max_e}<=16, 0 post-timeout ops, RLIMIT_AS OK)")


def test_3_unseen_copy_tags_and_autonomous_eos() -> None:
    suite = build_blind_suite_gen19(seed=42)
    m = OmegaPQMGen19(use_dsl=True)
    # Blind_1: Unseen copy tags, NO answer-length hint, exact EOS `\n` required!
    ok1 = sum(1 for pr, tg in suite["Blind_1_UnseenTag_VarLenCopy"] if m.solve_episode_autonomous_eos(pr)[0] == tg)
    ok2 = sum(1 for pr, tg in suite["Blind_2_Unknown_Compositional_Arith"] if m.solve_episode_autonomous_eos(pr)[0] == tg)
    ok4 = sum(1 for pr, tg in suite["Blind_4_5Hop_UnseenDelim_AutonomousEOS"] if m.solve_episode_autonomous_eos(pr)[0] == tg)
    ok5 = sum(1 for pr, tg in suite["Blind_5_Unidentifiable_And_Random_Refusal"] if m.solve_episode_autonomous_eos(pr)[0] == tg)
    assert ok1 == 25, f"Blind_1 unseen copy tags failed: {ok1}/25"
    wrong2 = sum(1 for pr, tg in suite["Blind_2_Unknown_Compositional_Arith"] if (o := m.solve_episode_autonomous_eos(pr)[0]) not in (tg, "<ABSTAIN>"))
    assert ok2 >= 20 and wrong2 == 0, f"Blind_2 failed: ok={ok2}/25, wrong={wrong2}"
    assert ok4 == 25, f"Blind_4 5-hop autonomous EOS failed: {ok4}/25"
    assert ok5 == 25, f"Blind_5 refusal failed: {ok5}/25"
    print(f"[PASS] test_3_unseen_copy_tags_and_autonomous_eos (B1={ok1}/25, B2={ok2}/25, B4={ok4}/25, B5_refusal={ok5}/25)")


def test_4_continual_rule_switch_zero_stale_leak() -> None:
    st = build_continual_rule_switch_stream(seed=42)
    m = OmegaPQMGen19(use_dsl=True)
    # Epoch 1: R1
    for pr, tg in st["epoch1_R1_train"]:
        m.continual.observe(pr, tg)
    acc1 = sum(1 for pr, tg in st["epoch1_R1_test"] if m.continual.predict(pr) == tg) / len(st["epoch1_R1_test"])

    # Epoch 2: Switch to R2 (must revoke R1!)
    for pr, tg in st["epoch2_R2_train"]:
        m.continual.observe(pr, tg)
    acc2 = sum(1 for pr, tg in st["epoch2_R2_test"] if m.continual.predict(pr) == tg) / len(st["epoch2_R2_test"])

    # Epoch 3: Corrupted noise (must revoke R2 and ABSTAIN — 0% stale leak!)
    for pr, tg in st["epoch3_Noise_train"]:
        m.continual.observe(pr, tg)
    acc3_abstain = sum(1 for pr, tg in st["epoch3_Noise_test"] if m.continual.predict(pr) == "<ABSTAIN>") / len(st["epoch3_Noise_test"])
    stale_leaks = sum(1 for pr, _ in st["epoch3_Noise_test"] if m.continual.predict(pr) != "<ABSTAIN>")

    # Epoch 4: Recovery to R3
    for pr, tg in st["epoch4_R3_train"]:
        m.continual.observe(pr, tg)
    acc4 = sum(1 for pr, tg in st["epoch4_R3_test"] if m.continual.predict(pr) == tg) / len(st["epoch4_R3_test"])

    assert acc1 == 1.0 and acc2 == 1.0 and acc3_abstain == 1.0 and stale_leaks == 0 and acc4 == 1.0
    print(f"[PASS] test_4_continual_rule_switch_zero_stale_leak (R1=100%, R2=100%, Noise_Abstain=100%, StaleLeaks=0, R3_Recov=100%)")


def test_5_checkpoint_bit_exact_roundtrip() -> None:
    m = OmegaPQMGen19(use_coherent_mix=True)
    tr = b"def f(x):\n    return x * 2\ndef g(y):\n    return y + 3\n" * 6
    te = b"def h(z):\n    return z * 2\n"
    m.train_bytes(tr)
    b1 = m.eval_bpc(te, online=False)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ckpt19.json"
        m.save_checkpoint(p)
        m2 = OmegaPQMGen19.load_checkpoint(p)
        b2 = m2.eval_bpc(te, online=False)
    assert abs(b1 - b2) < 1e-12
    print(f"[PASS] test_5_checkpoint_bit_exact_roundtrip (diff={abs(b1-b2):.2e})")


def main() -> None:
    test_1_numpy_setflags_and_object_array_bypass_blocked()
    test_2_gen18_resource_regressions_and_os_rlimit()
    test_3_unseen_copy_tags_and_autonomous_eos()
    test_4_continual_rule_switch_zero_stale_leak()
    test_5_checkpoint_bit_exact_roundtrip()
    print("=== ALL 5 GEN-19 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
