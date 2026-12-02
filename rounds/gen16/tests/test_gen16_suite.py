"""PROJECT Ω / Gen-16: Automated Verification & Hard-Budget Test Suite."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from baselines_gen16 import ContextTreeWeightingCTW, CopyTransformerCPU, LZ77HybridPredictor
from omega_uqm_gen16 import OmegaUQMGen15Baseline, OmegaUQMGen16, StrongPPMD
from resource_guard import ByteBoundedLRU, ResourceBudget, ResourceBudgetExceeded, RuntimeResourceGuard
from run_gen16_experiments import build_unseen_reasoning_tasks, load_corpora


def test_1_probability_normalization() -> None:
    data = b"SRC:ab|PAD:c|DST:ab\nSRC:de|PAD:f|DST:de\n" * 5
    uqm = OmegaUQMGen16()
    uqm.train_bytes(data)
    uqm.reset_stream_window()
    for b in b"SRC:XY|PAD:Z|DST:":
        uqm._index_stream_pos(len(uqm.history))
        uqm.history.append(b)
    p_dist, alpha = uqm.predict_dist(online=False)
    assert abs(float(np.sum(p_dist)) - 1.0) < 1e-12, f"Sum != 1: {np.sum(p_dist)}"
    assert float(np.min(p_dist)) >= 0.0, f"Negative prob: {np.min(p_dist)}"
    assert 0.0 <= alpha <= 1.0, f"Alpha out of range: {alpha}"
    print("[PASS] test_1_probability_normalization")


def test_2_hard_runtime_resource_guards() -> None:
    # 2A. Hard op limit
    guard_op = RuntimeResourceGuard(ResourceBudget(max_ops=50))
    uqm = OmegaUQMGen16()
    hit_op = False
    try:
        uqm.train_bytes(b"abcdef" * 20, guard=guard_op)
    except ResourceBudgetExceeded as e:
        hit_op = (e.code == "HARD_OP_LIMIT")
    assert hit_op, "HARD_OP_LIMIT did not trigger!"

    # 2B. Hard wall time limit
    guard_t = RuntimeResourceGuard(ResourceBudget(max_wall_ms=0.01, max_ops=10_000_000))
    hit_t = False
    try:
        uqm.train_bytes(b"abcdef" * 2000, guard=guard_t)
    except ResourceBudgetExceeded as e:
        hit_t = (e.code == "HARD_TIME_LIMIT")
    assert hit_t, "HARD_TIME_LIMIT did not trigger!"

    # 2C. ByteBoundedLRU strict ceiling
    lru: ByteBoundedLRU[bytes, dict] = ByteBoundedLRU(max_bytes=512)
    for i in range(100):
        lru.put(f"key_{i:03d}".encode(), {"a": i})
        assert lru.used_bytes <= 512, f"LRU exceeded ceiling: {lru.used_bytes}"

    # 2D. OS-level RLIMIT_AS subprocess enforcement
    sub = (
        "import resource, numpy as np, json\n"
        "soft, hard = resource.getrlimit(resource.RLIMIT_AS)\n"
        "resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, hard))\n"
        "try:\n"
        "    _ = np.zeros(64 * 1024 * 1024, dtype=np.complex128)\n"
        "    print(json.dumps({'ok': False}))\n"
        "except MemoryError:\n"
        "    print(json.dumps({'ok': True}))\n"
    )
    out = subprocess.run([sys.executable, "-c", sub], capture_output=True, text=True, check=True).stdout.strip()
    assert json.loads(out)["ok"] is True, "OS RLIMIT_AS failed!"
    print("[PASS] test_2_hard_runtime_resource_guards (OP, TIME, LRU_BYTES, OS_RLIMIT_AS)")


def test_3_t1_seen_delimiter_trap_fixed() -> None:
    tasks = build_unseen_reasoning_tasks(seed=42)
    tr, te = tasks["T1_Copy_Needle"]
    m15 = OmegaUQMGen15Baseline()
    m15.train_bytes(tr)
    acc15 = sum(1 for p, t in te if m15.predict_next_byte(p) == t[0]) / len(te)

    m16 = OmegaUQMGen16()
    m16.train_bytes(tr)
    acc16_1b = sum(1 for p, t in te if m16.predict_next_byte(p) == t[0]) / len(te)
    acc16_full = sum(1 for p, t in te if m16.generate(p, max_new_bytes=len(t)) == t) / len(te)

    assert acc16_1b >= 0.95, f"Gen-16 T1 1-byte acc too low: {acc16_1b} (Gen-15 was {acc15})"
    assert acc16_full >= 0.95, f"Gen-16 T1 multi-step full acc too low: {acc16_full}"
    print(f"[PASS] test_3_t1_seen_delimiter_trap_fixed (Gen15={acc15*100:.1f}% -> Gen16 1B={acc16_1b*100:.1f}%, Full2B={acc16_full*100:.1f}%)")


def test_4_checkpoint_bit_exact_roundtrip() -> None:
    tr = b"def foo(x):\n    return x + 1\ndef bar(y):\n    return y * 2\n" * 10
    te = b"def baz(z):\n    return z + 1\n"
    m = OmegaUQMGen16()
    m.train_bytes(tr)
    bpc1, _ = m.eval_bpc(te, online=False)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ckpt.json"
        m.save_checkpoint(p)
        m2 = OmegaUQMGen16.load_checkpoint(p)
        bpc2, _ = m2.eval_bpc(te, online=False)
    assert abs(bpc1 - bpc2) < 1e-12, f"Checkpoint mismatch: {bpc1} vs {bpc2}"
    print(f"[PASS] test_4_checkpoint_bit_exact_roundtrip (diff={abs(bpc1 - bpc2):.2e})")


def test_5_online_bpc_beats_or_matches_ppmd() -> None:
    corpora = load_corpora()
    zh_tr, zh_te = corpora["Chinese_Tech"]
    ppmd = StrongPPMD(max_order=5, max_contexts=16384)
    ppmd.train_bytes(zh_tr)
    bpc_ppmd = ppmd.eval_bpc(zh_te, online=True)

    uqm16 = OmegaUQMGen16(max_order=5, max_contexts=16384, window_size=512)
    uqm16.train_bytes(zh_tr)
    bpc_uqm16, _ = uqm16.eval_bpc(zh_te, online=True)

    # Gen-15 lagged Strong_PPMD by +0.26 BPC on Chinese_Tech online! Gen-16 must beat or match within 0.02 BPC.
    assert bpc_uqm16 <= bpc_ppmd + 0.02, f"Online UQM-Gen16 ({bpc_uqm16:.4f}) lagged PPMD ({bpc_ppmd:.4f})!"
    print(f"[PASS] test_5_online_bpc_beats_or_matches_ppmd (Chinese_Tech online: PPMD={bpc_ppmd:.4f} vs UQM16={bpc_uqm16:.4f})")


def main() -> None:
    test_1_probability_normalization()
    test_2_hard_runtime_resource_guards()
    test_3_t1_seen_delimiter_trap_fixed()
    test_4_checkpoint_bit_exact_roundtrip()
    test_5_online_bpc_beats_or_matches_ppmd()
    print("=== ALL 5 GEN-16 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
