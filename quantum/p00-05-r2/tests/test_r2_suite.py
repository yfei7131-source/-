"""
PROJECT OMEGA-Q / P00-05-R2: Automated Verification & Regression Test Suite.

Verifies:
  - B03 cumulative multi-step cost accounting
  - B04 BHMT Theorem 13/15 exact/approx counting & L1->L2 surface-code factory switch
  - DKW CDF vs PMF 4x sample-complexity correction
  - B06 true OS-level RLIMIT_AS memory bomb kill & SIGKILL wall-clock timeout kill
  - B07 real Gen-15 workload execution (no proxy tasks)
  - Exp A1 exact Real-vs-Complex Born-MPS de-quantization (TVD < 1e-14)
  - Exp B equal-capacity Real_Symmetric_MMW == Q_MMW_Complex on real SO(d) drift
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from cost_model_r2 import (
    cumulative_obd_vs_mps_cost,
    ftqc_surface_code_model,
    sampling_bounds_audit,
)
from process_guard import run_in_isolated_process
from quantum_ai_math_r2 import (
    run_qmmw_equal_capacity_benchmark,
    verify_real_vs_complex_born_mps,
)


class TestOmegaQR2Closure(unittest.TestCase):
    def test_dkw_cdf_vs_pmf_4x_correction(self):
        res = sampling_bounds_audit(eps=1e-3, delta=0.01, vocab=256)
        self.assertEqual(res["N_DKW_CDF_only"], 2_649_159)
        self.assertEqual(res["N_DKW_PMF_corrected_4x"], 10_596_635)
        self.assertGreater(res["N_DKW_PMF_corrected_4x"], res["N_Hoeffding_Union_PMF"])
        self.assertGreater(res["N_Hoeffding_Union_PMF"], res["N_LeCam_Minimax_LowerBound"])
        self.assertGreaterEqual(res["mc_verification_eps002_delta005"]["max_observed_pmf_over_cdf_ratio"], 1.5)

    def test_b03_cumulative_cost_monotonic(self):
        c12 = cumulative_obd_vs_mps_cost(12, depth=10, chi=8, cut_rank=8)
        c20 = cumulative_obd_vs_mps_cost(20, depth=10, chi=8, cut_rank=8)
        self.assertGreater(c20["OBD_cumulative_flops"], c12["OBD_cumulative_flops"])
        self.assertGreater(c20["C_plan_flops"], c12["C_plan_flops"])
        self.assertLess(c20["MPS_cumulative_flops"], c20["OBD_cumulative_flops"])

    def test_b04_bhmt_thm13_worst_case_and_qec_l2_switch(self):
        # M = N/2 -> exact BHMT Thm 13 requires Theta(N) queries (no quadratic speedup)
        n = 16
        N = 1 << n
        r = ftqc_surface_code_model("worst_half", n, 60, N // 2, approx_eps=0.05)
        self.assertGreater(r["exact_BHMT_Thm13"]["queries"], N // 2)
        self.assertEqual(r["exact_BHMT_Thm13"]["factory_level"], 2)
        self.assertLess(r["approx_BHMT_Thm15_eps5pct"]["queries"], r["exact_BHMT_Thm13"]["queries"])

    def test_b06_os_process_oom_and_timeout_kills(self):
        pg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "process_guard.py")
        r_ok = run_in_isolated_process(pg_path, "_healthy_probe", {"size_mb": 4}, mem_limit_mb=512, timeout_s=5.0)
        self.assertEqual(r_ok.status, "OK")
        self.assertGreater(r_ok.child_vm_hwm_bytes, r_ok.child_tracemalloc_peak_bytes)

        r_oom = run_in_isolated_process(pg_path, "_fault_memory_bomb", {"alloc_mb": 400}, mem_limit_mb=256, timeout_s=5.0)
        self.assertEqual(r_oom.status, "OOM_OR_MEMORY_LIMIT")

        r_to = run_in_isolated_process(pg_path, "_fault_infinite_loop", {}, mem_limit_mb=256, timeout_s=0.5)
        self.assertEqual(r_to.status, "TIMEOUT_KILLED")

    def test_b07_real_gen15_bsqe_isolated(self):
        rg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "real_gen15_workloads.py")
        r = run_in_isolated_process(
            rg_path,
            "_worker_run_gen15_cnf",
            {"family": "Repeated_18v", "solver_name": "BSQE", "seed": 42},
            mem_limit_mb=512,
            timeout_s=10.0,
        )
        self.assertEqual(r.status, "OK")
        self.assertFalse(r.payload["refused"])
        self.assertGreater(r.payload["count"], 0)

    def test_exp_a1_real_vs_complex_born_mps_dequantization(self):
        res = verify_real_vs_complex_born_mps(L=8, seed=42)
        self.assertTrue(res["exact_dequantization_verified"])
        self.assertLess(res["tvd_complex_vs_real_2chi"], 1e-14)

    def test_exp_b_real_mmw_matches_qmmw_on_real_sod_drift(self):
        res = run_qmmw_equal_capacity_benchmark(d=6, T=100, seeds=[42, 137])
        r_real = res["Real_SOd_Drift"]["Real_Symmetric_MMW"]["mean_regret"]
        r_comp = res["Real_SOd_Drift"]["Q_MMW_Complex"]["mean_regret"]
        self.assertAlmostEqual(r_real, r_comp, places=3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
