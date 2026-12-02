"""
PROJECT OMEGA-H / H00-01: Automated Oracle, Precision, IR & Hardware Model Verification Suite.
"""

from __future__ import annotations

import ctypes
import json
import os
import sys
import unittest

import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))

from gen16_workload_profiler import canonical_roles_stabilizer
from opt_cpu_benchmark import compile_c_kernels, load_c_lib

GEN15_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/gen15_pkg/rounds/gen15/src"
sys.path.insert(0, GEN15_SRC)
from p1_boundary_solvers import fwht_exact_int


class TestOmegaHH0001(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        so_path = compile_c_kernels(os.path.join(BASE, "src"))
        cls.lib = load_c_lib(so_path)

    def test_c_stabilizer_roles_oracle_exact(self):
        for s in [b"def foo(x):", b"(A+B)*C=A*C+", b"123_abc_123"]:
            py_r, _ = canonical_roles_stabilizer(list(s))
            out = (ctypes.c_int16 * len(s))()
            self.lib.c_stabilizer_roles_one(s, len(s), out)
            self.assertEqual(tuple(out[i] for i in range(len(s))), py_r)

    def test_c_coherent_phase_mix_fp64_and_fp32_accuracy(self):
        rng = np.random.default_rng(7)
        p_l = rng.dirichlet(np.ones(256)).astype(np.float64)
        p_p = rng.dirichlet(np.ones(256)).astype(np.float64)
        alpha = 0.4
        psi = np.sqrt(1.0 - alpha) * np.sqrt(p_l) + np.sqrt(alpha) * np.sqrt(p_p)
        ref = (psi * psi) / np.sum(psi * psi)

        out64 = np.zeros(256, dtype=np.float64)
        self.lib.c_coherent_phase_mix_fp64(
            p_l.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            p_p.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
            alpha,
            out64.ctypes.data_as(ctypes.POINTER(ctypes.c_double)),
        )
        self.assertLess(float(np.max(np.abs(out64 - ref))), 1e-14)

        p_l32, p_p32 = p_l.astype(np.float32), p_p.astype(np.float32)
        out32 = np.zeros(256, dtype=np.float32)
        self.lib.c_coherent_phase_mix_fp32(
            p_l32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            p_p32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            ctypes.c_float(alpha),
            out32.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
        )
        self.assertLess(float(np.max(np.abs(out32.astype(np.float64) - ref))), 1e-6)

    def test_c_wide_int128_fwht_exact(self):
        rng = np.random.default_rng(123)
        k = 8
        A = rng.integers(0, 1 << 29, size=1 << k, dtype=np.int64)
        B = rng.integers(0, 1 << 29, size=1 << k, dtype=np.int64)
        hA = fwht_exact_int(A.tolist())
        hB = fwht_exact_int(B.tolist())
        z_py = sum(a * b for a, b in zip(hA, hB)) >> k

        lo, hi = ctypes.c_uint64(0), ctypes.c_int64(0)
        self.lib.c_wide_int128_fwht_contract(
            A.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
            B.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
            k,
            ctypes.byref(lo),
            ctypes.byref(hi),
        )
        z_c = (hi.value << 64) | lo.value
        self.assertEqual(z_c, z_py)

    def test_ir_trace_schema_and_oracles_exist(self):
        ir_path = os.path.join(BASE, "data", "gen16_ir_trace_v1.json")
        orc_path = os.path.join(BASE, "data", "gen16_oracles.json")
        self.assertTrue(os.path.exists(ir_path))
        self.assertTrue(os.path.exists(orc_path))
        ir = json.load(open(ir_path, encoding="utf-8"))
        self.assertEqual(ir["ir_schema_version"], "omega_h_ir_v1.0")
        self.assertEqual(len(ir["operators"]), 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
