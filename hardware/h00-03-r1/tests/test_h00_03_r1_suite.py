"""
PROJECT OMEGA-H / H00-03-R1: Portable Automated Test Suite (ZERO hardcoded paths).

Verifies:
  1. Strict SHA-256 oracle lock rejects missing or rewritten/tampered Python oracle files
  2. ABI v2.1 & negative/zero/insufficient budget guards
  3. Fixed BoundedATQ (non-sticky ambiguity + cross-delimiter chain -> T5 3-hop & OOD_2 6-hop)
  4. Fixed CASM (insertion-order tie-breaking + OOD_3 variable-length copy + autonomous '!')
  5. Checkpoint v2.1 bit-exact round-trip, 1T==2T determinism, and >128-bit BigInt fallback
"""

from __future__ import annotations

import ctypes
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "src"))

from verify_against_original_gen18 import (
    OmegaR1Config,
    OmegaR1EvalResult,
    OmegaR1RunStats,
    load_r1_lib,
    verify_original_gen18_dir,
)
from cpp_standalone_audit import build_ood_tasks


def fwht_py(vec):
    a = list(vec)
    n = len(a)
    h = 1
    while h < n:
        for i in range(0, n, h << 1):
            for j in range(i, i + h):
                u, v = a[j], a[j + h]
                a[j], a[j + h] = u + v, u - v
        h <<= 1
    return a


class TestOmegaHH0003R1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_r1_lib(BASE / "src" / "libomega_engine_v2_r1.so")

    def test_sha256_lock_rejects_rewritten_oracle(self):
        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td) / "rounds" / "gen18"
            (fake_root / "src").mkdir(parents=True)
            (fake_root / "src" / "omega_uqm_gen18.py").write_text("# rewritten fake oracle\n", encoding="utf-8")
            (fake_root / "src" / "resource_guard_gen18.py").write_text("# fake\n", encoding="utf-8")
            ok, rep = verify_original_gen18_dir(fake_root)
            self.assertFalse(ok)
            self.assertEqual(rep["status"], "REJECTED_SHA256_MISMATCH_OR_MISSING")

    def test_abi_v2_1_and_budget_rejection(self):
        maj, minv = ctypes.c_int32(0), ctypes.c_int32(0)
        self.lib.omega_r1_abi_version(ctypes.byref(maj), ctypes.byref(minv))
        self.assertEqual((maj.value, minv.value), (2, 1))

        cfg = OmegaR1Config()
        self.lib.omega_r1_default_config(ctypes.byref(cfg))
        cfg.max_memory_bytes = -1
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)), -2)

        self.lib.omega_r1_default_config(ctypes.byref(cfg))
        cfg.max_memory_bytes = 32
        self.assertEqual(self.lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)), -3)

    def test_fixed_atq_and_casm_ood_tasks(self):
        tasks = build_ood_tasks(42)
        for tname in ("OOD_1_UnseenDelim_MultiCharKV", "OOD_2_LengthExtrap_6Hop_Shuffled", "OOD_3_VarLen_Copy_LongDistractor", "OOD_7_Ambiguity_Refusal"):
            tr_b, cases = tasks[tname]
            cfg = OmegaR1Config()
            self.lib.omega_r1_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            self.assertEqual(self.lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
            self.assertEqual(self.lib.omega_r1_train(eng, tr_b, len(tr_b), ctypes.byref(OmegaR1RunStats())), 0)
            for prompt, target, stop_b, expect_abs in cases[:10]:
                max_l = max(len(target) + 2, 16) if stop_b >= 0 else max(len(target), 1)
                buf = ctypes.create_string_buffer(max_l)
                clen, cabs = ctypes.c_size_t(0), ctypes.c_int32(0)
                self.assertEqual(self.lib.omega_r1_rollout(eng, prompt, len(prompt), max_l, 0, stop_b, buf, ctypes.byref(clen), ctypes.byref(cabs)), 0)
                if expect_abs:
                    self.assertEqual(cabs.value, 1)
                else:
                    self.assertEqual(cabs.value, 0)
                    self.assertEqual(buf.raw[:clen.value], target)
            self.lib.omega_r1_destroy(eng)

    def test_checkpoint_v2_1_and_mt_determinism(self):
        cfg = OmegaR1Config()
        self.lib.omega_r1_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
        data = b"IN:abc|NOISE:xyz|OUT:abc!\n" * 10
        self.assertEqual(self.lib.omega_r1_train(eng, data, len(data), ctypes.byref(OmegaR1RunStats())), 0)
        ev1 = OmegaR1EvalResult()
        self.assertEqual(self.lib.omega_r1_eval_bpc(eng, data[:80], 80, 0, 1, 1, 0, None, ctypes.byref(ev1)), 0)

        with tempfile.TemporaryDirectory() as td:
            p = (Path(td) / "v2_1.bin")
            self.assertEqual(self.lib.omega_r1_save_checkpoint(eng, str(p).encode()), 0)
            eng2 = ctypes.c_void_p()
            self.assertEqual(self.lib.omega_r1_load_checkpoint(str(p).encode(), ctypes.byref(eng2)), 0)
            ev2 = OmegaR1EvalResult()
            self.assertEqual(self.lib.omega_r1_eval_bpc(eng2, data[:80], 80, 0, 1, 1, 0, None, ctypes.byref(ev2)), 0)
            self.assertEqual(ev1.bpc, ev2.bpc)
            self.lib.omega_r1_destroy(eng2)

        streams = (ctypes.c_char_p * 8)(*([data[:80]] * 8))
        lens = (ctypes.c_size_t * 8)(*([80] * 8))
        b1, b2 = (ctypes.c_double * 8)(), (ctypes.c_double * 8)()
        self.assertEqual(self.lib.omega_r1_eval_batch_mt(eng, streams, lens, 8, 1, 1, 1, 1, b1, None), 0)
        self.assertEqual(self.lib.omega_r1_eval_batch_mt(eng, streams, lens, 8, 2, 1, 1, 1, b2, None), 0)
        for i in range(8):
            self.assertEqual(b1[i], b2[i])
        self.lib.omega_r1_destroy(eng)

    def test_wide_int_overflow_safe_bigint_fallback(self):
        rng = np.random.default_rng(77)
        k = 7
        A = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
        B = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
        z_py = sum(a * b for a, b in zip(fwht_py(A.tolist()), fwht_py(B.tolist()))) >> k
        limbs = (ctypes.c_uint64 * 8)()
        nl, sgn, fb = ctypes.c_size_t(0), ctypes.c_int32(0), ctypes.c_int32(0)
        self.assertEqual(
            self.lib.omega_r1_wide_int_fwht_contract(
                A.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
                B.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
                k, limbs, 8, ctypes.byref(nl), ctypes.byref(sgn), ctypes.byref(fb),
            ),
            0,
        )
        self.assertEqual(fb.value, 1)
        z_c = sum(limbs[i] << (64 * i) for i in range(nl.value)) * sgn.value
        self.assertEqual(z_c, z_py)


if __name__ == "__main__":
    unittest.main(verbosity=2)
