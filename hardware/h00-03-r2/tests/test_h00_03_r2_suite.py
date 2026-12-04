"""
PROJECT OMEGA-H / H00-03-R2:
Portable G3 Automated Test Suite (8 tests).
Exits non-zero immediately on any failure.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "src"))

from verify_against_original_gen18 import (
    OmegaR2Config,
    OmegaR2EvalResult,
    OmegaR2RunStats,
    cpp_rollout,
    load_r2_lib,
    verify_original_gen18_dir,
)

LIB = load_r2_lib(BASE_DIR / "src" / "libomega_engine_v2_r2.so")


def test_1_abi_version_and_invalid_budgets() -> None:
    maj, mn = ctypes.c_int32(), ctypes.c_int32()
    LIB.omega_r2_abi_version(ctypes.byref(maj), ctypes.byref(mn))
    assert (maj.value, mn.value) == (2, 2), f"Unexpected ABI {(maj.value, mn.value)}"

    cfg = OmegaR2Config()
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    cfg.max_ops = -10
    eng = ctypes.c_void_p()
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == -2  # OMEGA_R2_ERR_INVALID_BUDGET

    LIB.omega_r2_default_config(ctypes.byref(cfg))
    cfg.max_wall_ms = 0.0
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == -2


def test_2_sha256_lock_rejects_missing_and_tampered_oracle() -> None:
    with tempfile.TemporaryDirectory() as td:
        fake_root = Path(td) / "gen18"
        ok_miss, rep_miss = verify_original_gen18_dir(fake_root)
        assert not ok_miss and rep_miss["status"] == "BLOCKED_OFFLINE_MISSING_ORIGINAL_GEN18_FILE"

        (fake_root / "src").mkdir(parents=True)
        (fake_root / "src" / "omega_uqm_gen18.py").write_text("# rewritten fake oracle\n", encoding="utf-8")
        (fake_root / "src" / "resource_guard_gen18.py").write_text("# fake guard\n", encoding="utf-8")
        ok_tamp, rep_tamp = verify_original_gen18_dir(fake_root)
        assert not ok_tamp and rep_tamp["status"] == "REJECTED_SHA256_MISMATCH_OR_MISSING"

        # Verify --strict CLI exits non-zero on tampered oracle
        proc = subprocess.run(
            [sys.executable, str(BASE_DIR / "src" / "verify_against_original_gen18.py"), "--gen18-root", str(fake_root), "--strict"],
            capture_output=True, text=True, timeout=15,
        )
        assert proc.returncode != 0, "Expected non-zero exit under --strict for tampered oracle"


def test_3_thread_safety_batch_mt_and_concurrent_engines() -> None:
    tr = b"def f(a, b):\n    return a + b\nSRC:Tok123; pad=1; DST:Tok123\n" * 10
    te = b"def g(x, y):\n    return x + y\nSRC:Tok999; pad=2; DST:Tok999\n" * 4

    cfg = OmegaR2Config()
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    eng = ctypes.c_void_p()
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    assert LIB.omega_r2_train(eng, tr, len(tr), None) == 0

    batch_n = 16
    streams = (ctypes.c_char_p * batch_n)(*([te] * batch_n))
    lens = (ctypes.c_size_t * batch_n)(*([len(te)] * batch_n))
    bpcs1 = (ctypes.c_double * batch_n)()
    bpcs4 = (ctypes.c_double * batch_n)()
    assert LIB.omega_r2_eval_batch_mt(eng, streams, lens, batch_n, 1, 1, 1, 0, bpcs1, None) == 0
    assert LIB.omega_r2_eval_batch_mt(eng, streams, lens, batch_n, 4, 1, 1, 0, bpcs4, None) == 0
    for i in range(batch_n):
        assert bpcs1[i] == bpcs4[i], f"MT nondeterminism at idx {i}: {bpcs1[i]} != {bpcs4[i]}"
    LIB.omega_r2_destroy(eng)

    # Concurrent independent engine instances across Python threads
    results = [None] * 4
    def worker(idx: int) -> None:
        c = OmegaR2Config()
        LIB.omega_r2_default_config(ctypes.byref(c))
        e = ctypes.c_void_p()
        assert LIB.omega_r2_create(ctypes.byref(c), ctypes.byref(e)) == 0
        assert LIB.omega_r2_train(e, tr, len(tr), None) == 0
        ev = OmegaR2EvalResult()
        assert LIB.omega_r2_eval_bpc(e, te, len(te), 0, 1, 1, 0, None, None, ctypes.byref(ev)) == 0
        results[idx] = ev.bpc
        LIB.omega_r2_destroy(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert len(set(results)) == 1, f"Concurrent engines diverged: {results}"


def test_4_wide_int_fwht_exact_and_bigint_overflow_fallback() -> None:
    # Case A: Normal __int128 path (no fallback)
    A = (ctypes.c_int64 * 4)(10000000000, -20000000000, 30000000000, 40000000000)
    B = (ctypes.c_int64 * 4)(5, 6, 7, 8)
    limbs = (ctypes.c_uint64 * 8)()
    n_limbs, sign, used_fb = ctypes.c_size_t(), ctypes.c_int32(), ctypes.c_int32()
    assert LIB.omega_r2_wide_int_fwht_contract(A, B, 2, limbs, 8, ctypes.byref(n_limbs), ctypes.byref(sign), ctypes.byref(used_fb)) == 0
    val = sum(limbs[i] << (64 * i) for i in range(n_limbs.value)) * sign.value
    exp = sum(A[i] * B[i] for i in range(4))
    assert val == exp and used_fb.value == 0

    # Case B: Forced >128-bit overflow triggering BigInt fallback
    # 16 elements of (2^62)^2 = 16 * 2^124 = 2^128 > INT128_MAX (2^127 - 1)
    n = 16
    big = 1 << 62
    A2 = (ctypes.c_int64 * n)(*([big] * n))
    B2 = (ctypes.c_int64 * n)(*([big] * n))
    assert LIB.omega_r2_wide_int_fwht_contract(A2, B2, 4, limbs, 8, ctypes.byref(n_limbs), ctypes.byref(sign), ctypes.byref(used_fb)) == 0
    val2 = sum(limbs[i] << (64 * i) for i in range(n_limbs.value)) * sign.value
    exp2 = n * big * big
    assert val2 == exp2 and used_fb.value == 1, f"BigInt mismatch: {val2} != {exp2}, fb={used_fb.value}"


def test_5_hard_resource_limits_ops_mem_and_wall_timeout() -> None:
    data = b"abcdefghij0123456789" * 2000
    # Op limit
    cfg = OmegaR2Config()
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    cfg.max_ops = 100
    eng = ctypes.c_void_p()
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    assert LIB.omega_r2_train(eng, data, len(data), None) == -3  # OMEGA_R2_ERR_BUDGET_EXCEEDED
    LIB.omega_r2_destroy(eng)

    # Memory limit
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    cfg.max_memory_bytes = 512
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    assert LIB.omega_r2_train(eng, data, len(data), None) == -3  # OMEGA_R2_ERR_BUDGET_EXCEEDED
    LIB.omega_r2_destroy(eng)

    # Hard wall-time timeout (0.001 ms)
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    cfg.max_wall_ms = 0.001
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    rc = LIB.omega_r2_train(eng, data, len(data), None)
    assert rc == -7, f"Expected OMEGA_R2_ERR_TIMEOUT (-7), got {rc}"
    LIB.omega_r2_destroy(eng)


def test_6_checkpoint_roundtrip_and_corrupt_rejection() -> None:
    tr = b"SRC:Hello99; x=1; DST:Hello99\na>b;b>c;Q:a>b>c\n" * 5
    te = b"SRC:World42; x=2; DST:World42\n"
    cfg = OmegaR2Config()
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    eng = ctypes.c_void_p()
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    assert LIB.omega_r2_train(eng, tr, len(tr), None) == 0
    ev1 = OmegaR2EvalResult()
    assert LIB.omega_r2_eval_bpc(eng, te, len(te), 0, 1, 1, 0, None, None, ctypes.byref(ev1)) == 0

    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tf:
        p = Path(tf.name)
    try:
        assert LIB.omega_r2_save_checkpoint(eng, str(p).encode()) == 0
        eng2 = ctypes.c_void_p()
        assert LIB.omega_r2_load_checkpoint(str(p).encode(), ctypes.byref(eng2)) == 0
        ev2 = OmegaR2EvalResult()
        assert LIB.omega_r2_eval_bpc(eng2, te, len(te), 0, 1, 1, 0, None, None, ctypes.byref(ev2)) == 0
        assert ev1.bpc == ev2.bpc, f"Checkpoint BPC mismatch: {ev1.bpc} != {ev2.bpc}"
        LIB.omega_r2_destroy(eng2)

        # Corrupt 1 byte -> must return OMEGA_R2_ERR_CORRUPT_CKPT (-5)
        raw = bytearray(p.read_bytes())
        raw[len(raw) // 2] ^= 0xFF
        p.write_bytes(bytes(raw))
        eng3 = ctypes.c_void_p()
        rc = LIB.omega_r2_load_checkpoint(str(p).encode(), ctypes.byref(eng3))
        assert rc == -5, f"Expected corrupt checkpoint error (-5), got {rc}"
    finally:
        if p.exists():
            p.unlink()
    LIB.omega_r2_destroy(eng)


def test_7_generate_eos_and_ambiguity_abstention() -> None:
    tr = b"a>b;b>c;Q:a>b>c\n" * 10
    cfg = OmegaR2Config()
    LIB.omega_r2_default_config(ctypes.byref(cfg))
    eng = ctypes.c_void_p()
    assert LIB.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    assert LIB.omega_r2_train(eng, tr, len(tr), None) == 0

    # Normal EOS termination
    out_ok = cpp_rollout(LIB, eng, b"N>O;O>P;Q:N>", 32, ord("\n"), True)
    assert out_ok == b"O>P", f"Expected b'O>P', got {out_ok!r}"

    # Contradictory graph edges -> honest <ABSTAIN>
    out_amb = cpp_rollout(LIB, eng, b"N>O;N>X;Q:N>", 32, ord("\n"), True)
    assert out_amb == b"<ABSTAIN>", f"Expected b'<ABSTAIN>', got {out_amb!r}"
    LIB.omega_r2_destroy(eng)


def test_8_r1_vs_r2_first_divergence_script() -> None:
    proc = subprocess.run(
        [sys.executable, str(BASE_DIR / "src" / "r1_vs_r2_divergence_repro.py")],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, f"First-divergence script failed: {proc.stderr}"
    assert (BASE_DIR / "data" / "first_divergence_trace_r2.json").exists()


def main() -> int:
    tests = [
        test_1_abi_version_and_invalid_budgets,
        test_2_sha256_lock_rejects_missing_and_tampered_oracle,
        test_3_thread_safety_batch_mt_and_concurrent_engines,
        test_4_wide_int_fwht_exact_and_bigint_overflow_fallback,
        test_5_hard_resource_limits_ops_mem_and_wall_timeout,
        test_6_checkpoint_roundtrip_and_corrupt_rejection,
        test_7_generate_eos_and_ambiguity_abstention,
        test_8_r1_vs_r2_first_divergence_script,
    ]
    passed = 0
    lines = ["=== PROJECT OMEGA-H / H00-03-R2: Portable G3 Test Suite ==="]
    for fn in tests:
        try:
            fn()
            lines.append(f"[PASS] {fn.__name__}")
            passed += 1
        except Exception as exc:
            lines.append(f"[FAIL] {fn.__name__}: {exc}")
            out = "\n".join(lines) + "\n"
            print(out)
            (BASE_DIR / "logs").mkdir(parents=True, exist_ok=True)
            (BASE_DIR / "logs" / "tests_h00_03_r2.log").write_text(out, encoding="utf-8")
            return 1
    lines.append(f"Summary: {passed}/{len(tests)} PASS")
    out = "\n".join(lines) + "\n"
    print(out)
    (BASE_DIR / "logs").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "logs" / "tests_h00_03_r2.log").write_text(out, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
