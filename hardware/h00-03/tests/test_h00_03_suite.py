"""
PROJECT OMEGA-H / H00-03: Automated Cross-Language Semantic Parity,
Resource Guard, CASM/ATQ, Checkpoint v2, MT Determinism & Overflow-Safe BigInt Tests.
"""

from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import unittest

import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from gen18_python_oracle import OmegaUQMGen18Oracle
from h00_03_verify_and_bench import (
    OmegaV2Config,
    OmegaV2EvalResult,
    OmegaV2RunStats,
    build_gen18_ood_suite,
    load_v2_lib,
)

GEN15_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/gen15_pkg/rounds/gen15/src"
sys.path.insert(0, GEN15_SRC)
from p1_boundary_solvers import fwht_exact_int


class TestOmegaHH0003Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_v2_lib(os.path.join(BASE, "src", "libomega_engine_v2.so"))

    def test_abi_v2_and_budget_counterexamples(self):
        maj, minv = ctypes.c_int32(0), ctypes.c_int32(0)
        self.lib.omega_v2_abi_version(ctypes.byref(maj), ctypes.byref(minv))
        self.assertEqual((maj.value, minv.value), (2, 0))

        cfg = OmegaV2Config()
        self.lib.omega_v2_default_config(ctypes.byref(cfg))
        cfg.max_memory_bytes = -1
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)), -2)

        self.lib.omega_v2_default_config(ctypes.byref(cfg))
        cfg.max_atq_edges = 0
        self.assertEqual(self.lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)), -2)

        self.lib.omega_v2_default_config(ctypes.byref(cfg))
        cfg.max_memory_bytes = 64
        self.assertEqual(self.lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)), -3)

    def test_step_by_step_prob_parity_below_1e13(self):
        tr = b"def compute(x, y): return x * y + 1\ndef scale(a, b): return a * b + 2\n" * 6
        te = b"def compute(u, v): return u * v + 1\n"
        py_m = OmegaUQMGen18Oracle()
        py_m.train_bytes(tr)
        py_bpc, py_probs = py_m.eval_bpc_with_probs(te, online=False, coherent=True)

        cfg = OmegaV2Config()
        self.lib.omega_v2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
        self.assertEqual(self.lib.omega_v2_train(eng, tr, len(tr), ctypes.byref(OmegaV2RunStats())), 0)
        c_probs = (ctypes.c_double * len(te))()
        ev = OmegaV2EvalResult()
        self.assertEqual(self.lib.omega_v2_eval_bpc(eng, te, len(te), 0, 1, 1, 0, c_probs, ctypes.byref(ev)), 0)
        self.assertLess(abs(py_bpc - ev.bpc), 1e-13)
        for i in range(len(te)):
            self.assertLess(abs(py_probs[i] - c_probs[i]), 1e-13)
        self.lib.omega_v2_destroy(eng)

    def test_casm_ood3_and_atq_ood2_ood7_exact_parity(self):
        suite = build_gen18_ood_suite(42)
        for tname in ("OOD_2_LengthExtrap_6Hop_Shuffled", "OOD_3_VarLen_Copy_LongDistractor", "OOD_7_Ambiguity_Refusal"):
            tr_b, cases = suite[tname]
            py_m = OmegaUQMGen18Oracle()
            py_m.train_bytes(tr_b)

            cfg = OmegaV2Config()
            self.lib.omega_v2_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            self.assertEqual(self.lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
            self.assertEqual(self.lib.omega_v2_train(eng, tr_b, len(tr_b), ctypes.byref(OmegaV2RunStats())), 0)

            for prompt, target, stop_b, expect_abs in cases[:10]:
                max_l = max(len(target) + 2, 16) if stop_b >= 0 else max(len(target), 1)
                py_out, py_abs = py_m.rollout(prompt, max_l, coherent=False, stop_byte=stop_b)
                c_buf = ctypes.create_string_buffer(max_l)
                c_len, c_abs = ctypes.c_size_t(0), ctypes.c_int32(0)
                self.assertEqual(
                    self.lib.omega_v2_rollout(eng, prompt, len(prompt), max_l, 0, stop_b, c_buf, ctypes.byref(c_len), ctypes.byref(c_abs)),
                    0,
                )
                self.assertEqual(c_buf.raw[:c_len.value], py_out)
                self.assertEqual(bool(c_abs.value), py_abs)
                if expect_abs:
                    self.assertTrue(bool(c_abs.value))
                else:
                    self.assertEqual(c_buf.raw[:c_len.value], target)
            self.lib.omega_v2_destroy(eng)

    def test_checkpoint_v2_bit_exact_and_mt_determinism(self):
        cfg = OmegaV2Config()
        self.lib.omega_v2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
        data = b"IN:abc|NOISE:xyz|OUT:abc!\n" * 12
        self.assertEqual(self.lib.omega_v2_train(eng, data, len(data), ctypes.byref(OmegaV2RunStats())), 0)
        ev1 = OmegaV2EvalResult()
        self.assertEqual(self.lib.omega_v2_eval_bpc(eng, data[:80], 80, 0, 1, 1, 0, None, ctypes.byref(ev1)), 0)

        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "v2.bin").encode()
            self.assertEqual(self.lib.omega_v2_save_checkpoint(eng, p), 0)
            eng2 = ctypes.c_void_p()
            self.assertEqual(self.lib.omega_v2_load_checkpoint(p, ctypes.byref(eng2)), 0)
            ev2 = OmegaV2EvalResult()
            self.assertEqual(self.lib.omega_v2_eval_bpc(eng2, data[:80], 80, 0, 1, 1, 0, None, ctypes.byref(ev2)), 0)
            self.assertEqual(ev1.bpc, ev2.bpc)
            self.lib.omega_v2_destroy(eng2)

        streams = (ctypes.c_char_p * 8)(*([data[:80]] * 8))
        lens = (ctypes.c_size_t * 8)(*([80] * 8))
        b1, b2 = (ctypes.c_double * 8)(), (ctypes.c_double * 8)()
        self.assertEqual(self.lib.omega_v2_eval_batch_mt(eng, streams, lens, 8, 1, 1, 1, 1, b1, None), 0)
        self.assertEqual(self.lib.omega_v2_eval_batch_mt(eng, streams, lens, 8, 2, 1, 1, 1, b2, None), 0)
        for i in range(8):
            self.assertEqual(b1[i], b2[i])
        self.lib.omega_v2_destroy(eng)

    def test_wide_int_overflow_safe_bigint_fallback(self):
        rng = np.random.default_rng(77)
        k = 7
        A = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
        B = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
        z_py = sum(a * b for a, b in zip(fwht_exact_int(A.tolist()), fwht_exact_int(B.tolist()))) >> k
        limbs = (ctypes.c_uint64 * 8)()
        nl, sgn, fb = ctypes.c_size_t(0), ctypes.c_int32(0), ctypes.c_int32(0)
        self.assertEqual(
            self.lib.omega_v2_wide_int_fwht_contract(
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
