"""
PROJECT OMEGA-H / H00-02: Automated Cross-Language ABI, Budget-Guard,
Overflow-Safe BigInt, Checkpoint, Multi-Thread, & Precision Test Suite.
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

from h00_02_e2e_benchmark import (
    OmegaConfig,
    OmegaEvalResult,
    OmegaRunStats,
    load_omega_engine_lib,
)

GEN15_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/gen15_pkg/rounds/gen15/src"
sys.path.insert(0, GEN15_SRC)
from p1_boundary_solvers import fwht_exact_int


class TestOmegaHH0002Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = load_omega_engine_lib(os.path.join(BASE, "src", "libomega_engine.so"))

    def test_abi_version_and_negative_budget_rejected(self):
        maj, minv = ctypes.c_int32(0), ctypes.c_int32(0)
        self.lib.omega_abi_version(ctypes.byref(maj), ctypes.byref(minv))
        self.assertEqual((maj.value, minv.value), (1, 0))

        cfg = OmegaConfig()
        self.lib.omega_default_config(ctypes.byref(cfg))
        cfg.max_memory_bytes = -100
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)), -2)

        self.lib.omega_default_config(ctypes.byref(cfg))
        cfg.max_atq_edges = 0
        self.assertEqual(self.lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)), -2)

        # Memory budget smaller than engine flat allocation must fail with OMEGA_ERR_BUDGET_EXCEEDED (-3)
        self.lib.omega_default_config(ctypes.byref(cfg))
        cfg.max_memory_bytes = 1024
        self.assertEqual(self.lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)), -3)

    def test_atq_hard_edge_cap_enforced(self):
        cfg = OmegaConfig()
        self.lib.omega_default_config(ctypes.byref(cfg))
        cfg.max_atq_edges = 8
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
        # Single episode without '\n' containing 40 distinct edges -> must cap at 8 edges
        stream = ";".join(f"k{i}>v{i}" for i in range(40)).encode()
        st = OmegaRunStats()
        self.assertEqual(self.lib.omega_engine_train(eng, stream, len(stream), ctypes.byref(st)), 0)
        self.assertGreater(st.atq_edge_caps_hit, 0)
        self.lib.omega_engine_destroy(eng)

    def test_checkpoint_bit_exact_roundtrip(self):
        cfg = OmegaConfig()
        self.lib.omega_default_config(ctypes.byref(cfg))
        cfg.max_contexts = 1024
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
        data = b"def add(a, b): return a + b\ndef mul(x, y): return x * y\n" * 6
        self.assertEqual(self.lib.omega_engine_train(eng, data, len(data), ctypes.byref(OmegaRunStats())), 0)
        ev1 = OmegaEvalResult()
        self.assertEqual(self.lib.omega_engine_eval_bpc(eng, data[:100], 100, 0, 1, 0, ctypes.byref(ev1)), 0)

        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "test.bin").encode()
            self.assertEqual(self.lib.omega_engine_save_checkpoint(eng, p), 0)
            eng2 = ctypes.c_void_p()
            self.assertEqual(self.lib.omega_engine_load_checkpoint(p, ctypes.byref(eng2)), 0)
            ev2 = OmegaEvalResult()
            self.assertEqual(self.lib.omega_engine_eval_bpc(eng2, data[:100], 100, 0, 1, 0, ctypes.byref(ev2)), 0)
            self.assertEqual(ev1.bpc, ev2.bpc)
            self.lib.omega_engine_destroy(eng2)
        self.lib.omega_engine_destroy(eng)

    def test_multithread_batch_matches_single_thread_exact(self):
        cfg = OmegaConfig()
        self.lib.omega_default_config(ctypes.byref(cfg))
        cfg.max_contexts = 1024
        eng = ctypes.c_void_p()
        self.assertEqual(self.lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)), 0)
        tr = b"alpha=1;beta=2;gamma=3;delta=4;\n" * 10
        self.assertEqual(self.lib.omega_engine_train(eng, tr, len(tr), ctypes.byref(OmegaRunStats())), 0)
        streams = (ctypes.c_char_p * 8)(*([tr[:60]] * 8))
        lens = (ctypes.c_size_t * 8)(*([60] * 8))
        out1 = (ctypes.c_double * 8)()
        out2 = (ctypes.c_double * 8)()
        self.assertEqual(self.lib.omega_engine_eval_batch_mt(eng, streams, lens, 8, 1, 1, 1, out1, None), 0)
        self.assertEqual(self.lib.omega_engine_eval_batch_mt(eng, streams, lens, 8, 2, 1, 1, out2, None), 0)
        for i in range(8):
            self.assertEqual(out1[i], out2[i])
        self.lib.omega_engine_destroy(eng)

    def test_wide_int_overflow_safe_bigint_fallback(self):
        rng = np.random.default_rng(99)
        k = 7
        A = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
        B = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
        z_py = sum(a * b for a, b in zip(fwht_exact_int(A.tolist()), fwht_exact_int(B.tolist()))) >> k
        limbs = (ctypes.c_uint64 * 8)()
        nl, sgn, fb = ctypes.c_size_t(0), ctypes.c_int32(0), ctypes.c_int32(0)
        rc = self.lib.omega_wide_int_fwht_contract(
            A.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
            B.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
            k, limbs, 8, ctypes.byref(nl), ctypes.byref(sgn), ctypes.byref(fb),
        )
        self.assertEqual(rc, 0)
        self.assertEqual(fb.value, 1)  # Must trigger arbitrary-precision BigInt fallback!
        z_c = sum(limbs[i] << (64 * i) for i in range(nl.value)) * sgn.value
        self.assertEqual(z_c, z_py)


if __name__ == "__main__":
    unittest.main(verbosity=2)
