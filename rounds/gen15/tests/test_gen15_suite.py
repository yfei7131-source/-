"""
PROJECT OMEGA / Gen-15: Automated Unit & Regression Test Suite.

Covers:
  - All 9 Gen-14 regression tests (checkpoint, free_vars, memory_negative,
    rank_boundary, roles, scan_budget, sentinel, solver_random, synth)
  - 8 Gen-15 verification tests (hard byte budget, op budget, WL permutation
    invariance, FWHT Parseval exactness, signed float64 cancellation proof,
    P1 multi-solver exactness vs brute force, OmegaUQM exact checkpoint
    round-trip, and zero-shot unseen-symbol reasoning vs global-mix collapse).
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

from p0_gen14_replication import (
    CounterSolver,
    Gen14ByteLM,
    gen_random_3sat,
    gen_repeated_cnf,
    norm,
    permute_cnf,
    rank_key,
    roles,
    synth_mod_p,
    wl_canonical_key,
)
from p1_boundary_solvers import (
    BSQESolver,
    CDCLCounter,
    TensorNetworkCounter,
    TreewidthDPCounter,
    brute_force_count,
    demonstrate_signed_cancellation_failure,
    fwht_exact_int,
    gen_ladder_grid_cnf,
)
from p3_unified_quotient import (
    OmegaUQM,
    build_unseen_reasoning_tasks,
    eval_reasoning_model,
)
from resource_meter import ByteBoundedLRU, OpBudget, OpBudgetExceeded


class TestGen14Regressions(unittest.TestCase):
    def test_checkpoint(self):
        m = OmegaUQM(mode="local_gated")
        data = b"def foo(x): return x + 1\ndef bar(y): return y + 2\n" * 4
        m.train_bytes(data)
        bpc_orig, _ = m.eval_bpc(data[:40], online=False)
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "ckpt.json")
            m.save_checkpoint(path)
            m2 = OmegaUQM.load_checkpoint(path)
            bpc_rel, _ = m2.eval_bpc(data[:40], online=False)
        self.assertAlmostEqual(bpc_orig, bpc_rel, places=12)

    def test_free_vars(self):
        # Single clause (1,) over 4 total vars -> 1 * 2^3 = 8 satisfying assignments
        c = CounterSolver("dpll")
        self.assertEqual(c.count([(1,)], 4), 8)

    def test_memory_negative(self):
        with self.assertRaises(ValueError):
            ByteBoundedLRU(max_bytes=-1)

    def test_rank_boundary(self):
        # Gen-14 known failure: order-preserving rank_key is NOT arbitrary permutation invariant
        F = norm([(1, -2), (2, 3)])
        G = norm([(3, -2), (2, 1)])
        self.assertNotEqual(rank_key(F), rank_key(G))
        self.assertEqual(CounterSolver("rank").count(F, 3), CounterSolver("rank").count(G, 3))

    def test_roles(self):
        pat1, rev1 = roles(b"abac")
        pat2, rev2 = roles(b"xyxz")
        self.assertEqual(pat1, (0, 1, 0, 2))
        self.assertEqual(pat1, pat2)
        self.assertEqual(rev1[0], ord("a"))
        self.assertEqual(rev2[0], ord("x"))

    def test_scan_budget(self):
        b = OpBudget(max_ops=5)
        for _ in range(5):
            b.charge(1)
        with self.assertRaises(OpBudgetExceeded):
            b.charge(1)

    def test_sentinel(self):
        lm = Gen14ByteLM(structure=True, cap=64, k=3)
        lm.train_bytes(b"abcabcabd")
        p = lm.predict_prob(b"abc", ord("z"))  # unseen byte triggers -1 sentinel
        self.assertGreater(p, 0.0)
        self.assertLess(p, 1.0)

    def test_solver_random(self):
        clauses, n = gen_random_3sat(10, seed=42, ratio=3.0)
        bf = brute_force_count(clauses, n)
        for mode in ("dpll", "decompose", "exact", "rank", "wl_canon"):
            self.assertEqual(CounterSolver(mode).count(clauses, n), bf)

    def test_synth(self):
        pts = [(x, y) for x in range(7) for y in range(7)][:20]
        labels = [(x + y + 1) % 7 for x, y in pts]
        expr, _ = synth_mod_p(pts, labels, p=7, max_size=7, budget=50000)
        self.assertIsNotNone(expr)


class TestGen15Verification(unittest.TestCase):
    def test_hard_byte_budget_enforcement(self):
        lru = ByteBoundedLRU(max_bytes=1024)
        for i in range(100):
            lru.put(f"key_{i}", "x" * 64)
            self.assertLessEqual(lru.current_bytes, 1024)
        self.assertGreater(lru.evictions, 0)

    def test_wl_permutation_invariance(self):
        F = norm([(1, -2), (2, 3)])
        G = norm([(3, -2), (2, 1)])
        self.assertEqual(wl_canonical_key(F), wl_canonical_key(G))
        c, n = gen_repeated_cnf(12, seed=42, block_size=6)
        c_perm = permute_cnf(c, n, seed=1234)
        self.assertEqual(wl_canonical_key(norm(c)), wl_canonical_key(norm(c_perm)))

    def test_fwht_parseval_exactness(self):
        A = [3, 0, 5, 1, 0, 7, 2, 4]
        B = [1, 6, 0, 2, 8, 1, 0, 3]
        direct = sum(a * b for a, b in zip(A, B))
        hA = fwht_exact_int(A)
        hB = fwht_exact_int(B)
        parseval = sum(a * b for a, b in zip(hA, hB))
        self.assertEqual(parseval % len(A), 0)
        self.assertEqual(parseval // len(A), direct)

    def test_signed_cancellation_counterexample(self):
        res = demonstrate_signed_cancellation_failure()
        self.assertEqual(res["exact_int_abs_error"], 0)
        self.assertGreater(res["float64_abs_error"], 0.0)

    def test_p1_multi_solver_exactness(self):
        for clauses, n in [
            gen_repeated_cnf(12, seed=42, block_size=6),
            gen_ladder_grid_cnf(12, seed=137),
            gen_random_3sat(12, seed=256, ratio=3.0),
        ]:
            bf = brute_force_count(clauses, n)
            self.assertEqual(CDCLCounter().count(clauses, n), bf)
            self.assertEqual(TreewidthDPCounter(max_width=14).count(clauses, n), bf)
            self.assertEqual(TensorNetworkCounter(max_rank=14).count(clauses, n), bf)
            self.assertEqual(BSQESolver(max_cut=10).count(clauses, n), bf)

    def test_uqm_zero_shot_unseen_symbols_and_collapse(self):
        tasks = build_unseen_reasoning_tasks(seed=42)
        tr2, te2 = tasks["T2_Associative_KV"]
        tr3, te3 = tasks["T3_2Hop_Composition"]
        acc_g2 = eval_reasoning_model("UQM_Global_Mix", tr2, te2, seed=42)
        acc_l2 = eval_reasoning_model("UQM_Local_Entropy_Gated", tr2, te2, seed=42)
        acc_l3 = eval_reasoning_model("UQM_Local_Entropy_Gated", tr3, te3, seed=42)
        # Global mix collapses; Local-Entropy-Gated succeeds zero-shot
        self.assertLess(acc_g2, 0.2)
        self.assertGreaterEqual(acc_l2, 0.95)
        self.assertGreaterEqual(acc_l3, 0.95)


if __name__ == "__main__":
    unittest.main(verbosity=2)
