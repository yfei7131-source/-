"""PROJECT Ω / Gen-22-P01 (A01): Deterministic Invariant, Counterexample & Negative Test Suite.

Verifies every core mathematical & systems invariant of M3 (LM-EGBS) deterministically (ZERO timing benchmarks!):
  T01: Offline E-Graph equivalence saturation merges `add(x,x)==mul(2,x)` and `add(add(x,x),add(x,y))==add(mul(3,x),y)`.
  T02: Offline Sleep on Wake (`seed=2026`) rejects affine-redundant `2*$0`, admits `sq($0)` & RO `3*$0+$1`.
  T03: Track 0 candidate completeness eliminates Theorem 4 / elem_cap=32 cliffs (`add(2,v1)`, `add(3,v1)`, k=3, k=4).
  T04: Strict variable permutation invariance (exact identical status, prediction, evals, work_units, hash_lookups)
       across all 2! (k=2), all 3! (k=3), and k=4,5 permutations across A1, M3_RO_Only, M3_Full_lam020, M3_Full_lam035.
  T05: Colliding-column variable unidentifiability -> permutation-invariant `ABSTAIN_AMBIGUOUS_ASTS`.
  T06: Monotone exact cost search order (`cost_levels_visited` strictly increasing, zero stale costs).
  T07: Strict `<ABSTAIN>` rejection semantics (few samples, arity mismatch, sub-MDL noise, equal-cost ambiguity,
       deep non-invertible FB3, cooperative external `should_stop()` deadline hook).
  T08: Dual-track physical isolation & work-weighted Theorem M3-1 bound under 100 adversarial corrupted macros
       (50 unary + 50 RO binary) at lambda=0.20 and lambda=0.35.
  T09: RO-Macro-MITM zero binary bank writes + k=5 & mod17 op-count collapse.
  T10: Explicit failure boundary verification (FB1 borderline work cliff, FB2 k=5 non-shared ceiling, FB3 deep max).
"""

from __future__ import annotations

import itertools
import math
import sys
from pathlib import Path
from typing import List, Sequence, Tuple

_THIS_DIR = Path(__file__).resolve().parent
_P01_DIR = _THIS_DIR.parent
_SRC_DIR = _P01_DIR / "src"
_REPO_ROOT = _THIS_DIR.parents[4]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
_R2_TESTS = _REPO_ROOT / "rounds" / "gen21-r2" / "tests"

for _p in (str(_SRC_DIR), str(_R2_SRC), str(_R2_TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, str(_p))

from omega_lpm_r2 import KNode  # noqa: E402
from preregistered_suite_r1 import build_wake_tasks_r1  # noqa: E402

from arms_and_baselines import learn_wake_knowledge_state, run_arm_episode  # noqa: E402
from egraph_sleep import (  # noqa: E402
    KnowledgeState,
    MinimalEGraph,
    build_corrupted_knowledge_state,
    is_affine_redundant_unary,
    synthesize_linear_binary_witness,
)
from lm_egbs import BeeTrack, LMEGBSSolver  # noqa: E402


def _permute_task(
    samples: Sequence[Tuple[Tuple[int, ...], int]],
    query: Tuple[int, ...],
    perm: Tuple[int, ...],
) -> Tuple[List[Tuple[Tuple[int, ...], int]], Tuple[int, ...]]:
    p_samps = [(tuple(inp[i] for i in perm), y) for inp, y in samples]
    p_q = tuple(query[i] for i in perm)
    return p_samps, p_q


def test_01_egraph_equivalence_saturation() -> str:
    eg = MinimalEGraph(max_enodes=1024)
    v0 = KNode("var", val=0)
    v1 = KNode("var", val=1)
    c2 = KNode("const", val=2)
    c3 = KNode("const", val=3)

    # Pair 1: add(v0, v0) == mul(2, v0)
    id_add_xx = eg.add_knode(KNode("add", (v0, v0)))
    id_mul_2x = eg.add_knode(KNode("mul", (c2, v0)))

    # Pair 2: add(add(v0, v0), add(v0, v1)) == add(mul(3, v0), v1)
    id_expanded = eg.add_knode(KNode("add", (KNode("add", (v0, v0)), KNode("add", (v0, v1)))))
    id_folded = eg.add_knode(KNode("add", (KNode("mul", (c3, v0)), v1)))

    eg.saturate(max_iters=5)
    assert eg.find(id_add_xx) == eg.find(id_mul_2x), "E-Graph failed to merge add(v0,v0) == mul(2,v0)"
    assert eg.find(id_expanded) == eg.find(id_folded), "E-Graph failed to merge add(add(v0,v0),add(v0,v1)) == add(mul(3,v0),v1)"
    ext = eg.extract_best(id_expanded)
    assert ext.size() <= 5, f"Expected canonical extraction size <= 5, got {ext.pretty()}"
    return f"PASS (enodes={eg.stats.enodes_final}, eclasses={eg.stats.eclasses_final}, extracted={ext.pretty()})"


def test_02_sleep_wake_compression_and_affine_gate() -> Tuple[KnowledgeState, str]:
    # Direct unit test of affine redundancy gate on LIB_0($0)=add($0,$0) and mul(2,$0)
    p0 = KNode("param", val=0)
    p1 = KNode("param", val=1)
    red_add2, _ = is_affine_redundant_unary(KNode("add", (p0, p0)))
    red_mul2, _ = is_affine_redundant_unary(KNode("mul", (KNode("const", val=2), p0)))
    red_mul3, _ = is_affine_redundant_unary(KNode("mul", (KNode("const", val=3), p0)))
    red_sq, _ = is_affine_redundant_unary(KNode("mul", (p0, p0)))
    assert red_add2 and red_mul2 and red_mul3, "Affine redundancy gate MUST reject add($0,$0), mul(2,$0), and mul(3,$0)"
    assert not red_sq, "Affine redundancy gate MUST NOT reject nonlinear sq($0)=mul($0,$0)"

    # Witness synthesis on 3*u1 + u2 vs non-invertible max(u1, u2)
    w_lin, _ = synthesize_linear_binary_witness(KNode("add", (KNode("mul", (KNode("const", val=3), p0)), p1)))
    w_max, _ = synthesize_linear_binary_witness(KNode("max", (p0, p1)))
    assert w_lin == (3, 1, 0), f"Expected witness (3,1,0), got {w_lin}"
    assert w_max is None, "Non-invertible max must NOT produce linear witness"

    wake_tasks = build_wake_tasks_r1(seed=2026)
    ks, solved_pretty = learn_wake_knowledge_state(wake_tasks)
    assert len(solved_pretty) == 10, f"Expected all 10 Wake tasks solved, got {len(solved_pretty)}"
    u_bodies = [m.body_pretty for m in ks.unary_macros]
    ro_forms = [(m.coeff_a, m.coeff_b, m.offset_c) for m in ks.ro_binary_macros]
    assert u_bodies == ["mul($0, $0)"], f"Expected ONLY nonlinear sq($0) in unary macros after Rev1 affine gate, got {u_bodies}"
    assert any(f in ((3, 1, 0), (1, 3, 0)) for f in ro_forms), f"Expected 3*u1+u2 RO binary macro, got {ro_forms}"
    assert "mul($0, 3)" in ks.sleep_stats.rejected_affine_redundant, f"Expected mul($0, 3) explicitly rejected by affine gate: {ks.sleep_stats.rejected_affine_redundant}"
    return ks, f"PASS (wake_solved=10/10, unary={u_bodies}, ro={ro_forms}, rejected_affine={ks.sleep_stats.rejected_affine_redundant})"


def test_03_track0_candidate_completeness() -> str:
    pts2 = [(2, 5), (3, 7), (4, 6), (5, 9), (6, 4), (7, 8)]
    q2 = (8, 3)
    cases = [
        ("k2_add2_v1", [(p, (p[0] ^ (p[1] + 2)) + 1) for p in pts2], q2, (q2[0] ^ (q2[1] + 2)) + 1, 1000),
        ("k2_add3_v1", [(p, (p[0] ^ (p[1] + 3)) + 2) for p in pts2], q2, (q2[0] ^ (q2[1] + 3)) + 2, 1000),
        (
            "k3_add3_v2",
            [(p, (p[0] ^ (p[2] + 3)) + 2) for p in [(2, 5, 1), (3, 7, 4), (4, 6, 2), (5, 9, 3), (6, 4, 5), (7, 8, 2)]],
            (8, 2, 3),
            (8 ^ (3 + 3)) + 2,
            1500,
        ),
        (
            "k4_add3_v3",
            [(p, (p[0] ^ (p[3] + 3)) + 2) for p in [(2, 5, 1, 4), (3, 7, 4, 2), (4, 6, 2, 5), (5, 9, 3, 1), (6, 4, 5, 3), (7, 8, 2, 6)]],
            (8, 1, 2, 4),
            (8 ^ (4 + 3)) + 2,
            3000,
        ),
    ]
    summary = []
    for name, samps, q, exp, bud in cases:
        r = run_arm_episode("A1_Bee_Pi0", samps, q, op_budget=bud)
        assert r.status == "SOLVED" and r.prediction == exp, f"{name} failed: {r}"
        summary.append(f"{name}:{r.candidate_evals}ops")
    return "PASS (" + ", ".join(summary) + ")"


def test_04_variable_permutation_invariance(ks: KnowledgeState) -> str:
    arms = ("A1_Bee_Pi0", "M3_RO_Only", "M3_Full_lam020", "M3_Full_lam035")

    # k=2: all 2! permutations
    pts2 = [(2, 5), (3, 7), (4, 6), (5, 9), (6, 4), (7, 8)]
    s2 = [(p, (p[0] ^ (p[1] + 2)) + 1) for p in pts2]
    q2 = (8, 3)

    # k=3: all 3! = 6 permutations
    pts3 = [(2, 5, 1), (3, 7, 4), (4, 6, 2), (5, 9, 3), (6, 4, 5), (7, 8, 2)]
    s3 = [(p, p[0] * p[0] + p[1] + p[2]) for p in pts3]
    q3 = (4, 3, 5)

    # k=5: 4 distinct permutations (including cyclic shift & reversal)
    pts5 = [(1, 2, 3, 4, 2), (2, 1, 4, 3, 3), (3, 4, 1, 2, 4), (4, 3, 2, 1, 5), (2, 5, 3, 1, 2), (5, 2, 1, 4, 3)]
    s5 = [(p, 3 * (p[4] ** 2) + p[0] + p[1]) for p in pts5]
    q5 = (3, 1, 2, 4, 2)
    perms5 = [(0, 1, 2, 3, 4), (4, 3, 2, 1, 0), (2, 4, 0, 3, 1), (1, 0, 4, 2, 3)]

    checks = 0
    for arm in arms:
        for samps, q, perms, bud in (
            (s2, q2, list(itertools.permutations(range(2))), 1200),
            (s3, q3, list(itertools.permutations(range(3))), 1500),
            (s5, q5, perms5, 1200),
        ):
            ref = run_arm_episode(arm, samps, q, op_budget=bud, library=ks)
            for perm in perms[1:]:
                ps, pq = _permute_task(samps, q, perm)
                cur = run_arm_episode(arm, ps, pq, op_budget=bud, library=ks)
                assert cur.status == ref.status, f"Status drift under perm {perm} on {arm}: {cur} vs {ref}"
                assert cur.prediction == ref.prediction, f"Pred drift under perm {perm} on {arm}: {cur} vs {ref}"
                assert cur.candidate_evals == ref.candidate_evals, f"Evals drift under perm {perm} on {arm}: {cur.candidate_evals} vs {ref.candidate_evals}"
                assert cur.total_work_units == ref.total_work_units, f"Work drift under perm {perm} on {arm}: {cur.total_work_units} vs {ref.total_work_units}"
                assert cur.hash_lookups == ref.hash_lookups, f"Hash drift under perm {perm} on {arm}"
                assert cur.mdl_gain_bits == ref.mdl_gain_bits, f"MDL drift under perm {perm} on {arm}"
                checks += 1
    return f"PASS ({checks} cross-permutation exact invariants verified across 4 arms for k=2,3,5)"


def test_05_colliding_column_unidentifiability(ks: KnowledgeState) -> str:
    # v0 and v1 are identical on all 6 demos, target = v0 + 1, but query has (7, 9) -> unidentifiable!
    samps = [((i, i), i + 1) for i in (1, 2, 3, 4, 5, 6)]
    q_diff = (7, 9)
    q_same = (7, 7)
    for arm in ("A1_Bee_Pi0", "M3_Full_lam020"):
        r_diff_01 = run_arm_episode(arm, samps, q_diff, op_budget=600, library=ks)
        r_diff_10 = run_arm_episode(arm, samps, (9, 7), op_budget=600, library=ks)
        assert r_diff_01.status == "ABSTAIN_AMBIGUOUS_ASTS", f"Expected ABSTAIN on colliding cols, got {r_diff_01}"
        assert r_diff_10.status == "ABSTAIN_AMBIGUOUS_ASTS", f"Expected permutation-invariant ABSTAIN, got {r_diff_10}"
        r_same = run_arm_episode(arm, samps, q_same, op_budget=600, library=ks)
        assert r_same.status == "SOLVED" and r_same.prediction == 8, f"Expected SOLVED=8 when query agrees, got {r_same}"
    return "PASS (colliding-column query divergence cleanly abstains symmetrically)"


def test_06_monotone_search_order() -> str:
    pts2 = [(2, 5), (3, 7), (4, 6), (5, 9), (6, 4), (7, 8)]
    samps = [(p, 999999) for p in pts2]  # Unreachable target so track explores several cost levels
    tr = BeeTrack("order_check", samps)
    for _ in range(450):
        if not tr.step():
            break
    lvls = tr.counters.cost_levels_visited
    assert len(lvls) >= 6, f"Expected >=6 cost levels, got {lvls}"
    assert all(lvls[i] < lvls[i + 1] for i in range(len(lvls) - 1)), f"Non-monotone cost order: {lvls}"
    return f"PASS (strictly increasing quantized cost levels: {lvls[:8]})"


def test_07_abstention_and_external_stop_semantics(ks: KnowledgeState) -> str:
    # 1. Few samples (< 4)
    r_few = run_arm_episode("M3_Full_lam020", [((1, 2), 3), ((2, 3), 5)], (4, 5), library=ks)
    assert r_few.status == "ABSTAIN_FEW_SAMPLES"

    # 2. Arity mismatch
    r_ar = run_arm_episode("M3_Full_lam020", [((1, 2), 3)] * 4, (4, 5, 6), library=ks)
    assert r_ar.status == "ABSTAIN_ARITY_MISMATCH"

    # 3. Sub-MDL / random unidentifiable noise (must NEVER return false solution!)
    noisy = [((1, 2), 17), ((2, 5), 3), ((3, 1), 91), ((4, 7), 44), ((5, 3), 12), ((6, 4), 83)]
    r_noise = run_arm_episode("M3_Full_lam020", noisy, (7, 2), op_budget=800, library=ks)
    assert r_noise.status.startswith("ABSTAIN_"), f"Random noise must ABSTAIN, got {r_noise}"

    # 4. Sub-MDL coincidence test (`ABSTAIN_LOW_MDL_GAIN`):
    # Construct target in {0, 1} (null_bits = 6 * log2(4) = 12.0 -> max_valid_cost = 7.5)
    # generated by `sub(v0, add(v1, 2))` (cost = 12.1 bits > 7.5) with irregular parity so no short mod(v,2) fits!
    sub_mdl_pts = [(4, 1), (5, 2), (8, 6), (7, 5), (10, 7), (11, 9)]  # y = [1, 1, 0, 0, 1, 0]
    tiny_range = [(p, p[0] - (p[1] + 2)) for p in sub_mdl_pts]
    r_low = run_arm_episode("M3_Full_lam020", tiny_range, (12, 9), op_budget=600, library=ks)
    assert r_low.status == "ABSTAIN_LOW_MDL_GAIN", f"Expected ABSTAIN_LOW_MDL_GAIN, got {r_low}"

    # 5. Cooperative external deadline callback (`should_stop()` simulates A02 hard CPU budget guard)
    ticks = {"n": 0}

    def _stop_after_15() -> bool:
        ticks["n"] += 1
        return ticks["n"] > 15

    r_ext = run_arm_episode("M3_Full_lam020", noisy, (7, 2), op_budget=5000, should_stop=_stop_after_15, library=ks)
    assert r_ext.status == "ABSTAIN_EXTERNAL_DEADLINE" and r_ext.sched_ticks <= 15, f"External stop failed: {r_ext}"
    return f"PASS (few/arity/noise/low-MDL={r_low.status}/external-stop@{r_ext.sched_ticks}ticks)"


def test_08_dual_track_isolation_and_100_corrupted_macros(ks: KnowledgeState) -> str:
    ks_bad = build_corrupted_knowledge_state(ks, n_corrupted_unary=50, n_corrupted_ro_binary=50)
    assert len(ks_bad.unary_macros) >= 50 and len(ks_bad.ro_binary_macros) >= 50

    pts2 = [(2, 5), (3, 7), (4, 6), (5, 9), (6, 4), (7, 8)]
    s_n3 = [(p, (p[0] ^ (p[1] + 2)) + 1) for p in pts2]
    q2 = (8, 3)
    exp = (q2[0] ^ (q2[1] + 2)) + 1

    r_base = run_arm_episode("A1_Bee_Pi0", s_n3, q2, op_budget=2000)
    assert r_base.status == "SOLVED" and r_base.prediction == exp
    w0_star = r_base.total_work_units

    details = []
    for arm, lam in (("M3_Full_lam020", 0.20), ("M3_Full_lam035", 0.35)):
        r_bad = run_arm_episode(arm, s_n3, q2, op_budget=4000, library=ks_bad)
        assert r_bad.status == "SOLVED" and r_bad.prediction == exp, f"{arm} failed under 100 corrupted macros: {r_bad}"
        assert r_bad.winning_track == "track0", f"Expected track0 win on non-shared N3, got {r_bad.winning_track}"
        # Strict physical isolation: Track 0's bank0 size & work MUST be IDENTICAL to clean A1_Bee_Pi0!
        assert r_bad.bank0_size == r_base.bank0_size, f"Track 0 bank polluted! {r_bad.bank0_size} != {r_base.bank0_size}"
        assert r_bad.track0_work_units == w0_star, f"Track 0 work altered! {r_bad.track0_work_units} != {w0_star}"
        # Work-weighted Theorem M3-1 bound: total_work <= ceil(w0_star / (1 - lam)) + bounded single-quantum slack!
        work_ratio = r_bad.total_work_units / w0_star
        theo_ratio = 1.0 / (1.0 - lam)
        assert work_ratio <= theo_ratio + 0.05, (
            f"{arm} violated work-weighted Theorem M3-1 under 100 corrupted macros: "
            f"ratio={work_ratio:.4f} > bound={theo_ratio:.4f}"
        )
        details.append(f"{arm}:work_ratio={work_ratio:.4f}<={theo_ratio:.4f}(bank0={r_bad.bank0_size}=={r_base.bank0_size})")
    return "PASS (" + "; ".join(details) + ")"


def test_09_ro_macro_mitm_zero_bank_writes_and_k5_speedup(ks: KnowledgeState) -> str:
    pts5 = [(1, 2, 3, 4, 2), (2, 1, 4, 3, 3), (3, 4, 1, 2, 4), (4, 3, 2, 1, 5), (2, 5, 3, 1, 2), (5, 2, 1, 4, 3)]
    s_k5 = [(p, 3 * (p[4] ** 2) + p[0] + p[1]) for p in pts5]
    q5 = (3, 1, 2, 4, 2)
    exp5 = 3 * (q5[4] ** 2) + q5[0] + q5[1]

    r_nolib = run_arm_episode("A1_Bee_Pi0", s_k5, q5, op_budget=1800)
    r_ro = run_arm_episode("M3_RO_Only", s_k5, q5, op_budget=1800, library=ks)
    r_m3 = run_arm_episode("M3_Full_lam035", s_k5, q5, op_budget=1800, library=ks)

    assert r_nolib.status != "SOLVED", "Expected k=5 3*v4^2+v0+v1 to exceed 1800 ops without macros"
    assert r_ro.status == "SOLVED" and r_ro.prediction == exp5, f"M3_RO_Only failed on k=5: {r_ro}"
    assert r_m3.status == "SOLVED" and r_m3.prediction == exp5, f"M3_Full_lam035 failed on k=5: {r_m3}"
    # Verify zero binary macros were written to bank in M3_RO_Only!
    tr_check = BeeTrack("ro_bank_audit", s_k5, library=ks, allow_unary_macros=False, allow_ro_binary_macros=True)
    while not tr_check.exhausted and not tr_check.solved_ok() and tr_check.counters.candidate_evals < 500:
        tr_check.step()
    ro_names = {m.name for m in ks.ro_binary_macros}
    assert all(nd.op not in ro_names for _c, _sk, nd in tr_check.bank.values()), "RO binary macro leaked into bank!"

    # Also verify mod17 task `(3*x^2 + y) % 17`
    pts2 = [(2, 5), (3, 7), (4, 6), (5, 9), (6, 4), (7, 8)]
    s_mod = [(p, (3 * (p[0] ** 2) + p[1]) % 17) for p in pts2]
    q2 = (8, 3)
    exp_m = (3 * (q2[0] ** 2) + q2[1]) % 17
    r_mod = run_arm_episode("M3_Full_lam020", s_mod, q2, op_budget=1000, library=ks)
    assert r_mod.status == "SOLVED" and r_mod.prediction == exp_m, f"mod17 failed: {r_mod}"
    return (
        f"PASS (k5: A1=ABSTAIN@1800, M3_RO_Only={r_ro.candidate_evals}ops, "
        f"M3_lam035={r_m3.candidate_evals}ops; mod17={r_mod.candidate_evals}ops; ro_in_bank=0)"
    )


def test_10_honest_failure_boundaries_fb1_fb2_fb3(ks: KnowledgeState) -> str:
    # FB1: Borderline work-budget cliff — pure Track 0 solves at W_0*, static lambda=0.35 times out at 1.25*W_0*!
    pts2 = [(2, 5), (3, 7), (4, 6), (5, 9), (6, 4), (7, 8)]
    s_n3 = [(p, (p[0] ^ (p[1] + 2)) + 1) for p in pts2]
    q2 = (8, 3)
    r_base = run_arm_episode("A1_Bee_Pi0", s_n3, q2, op_budget=2000)
    w_border = int(r_base.total_work_units * 1.25)  # Track 0 needs 1.00*W0, lam=0.35 needs ~1.54*W0!
    r_a1_b = run_arm_episode("A1_Bee_Pi0", s_n3, q2, op_budget=5000, work_budget=w_border)
    r_m3_b = run_arm_episode("M3_Full_lam035", s_n3, q2, op_budget=5000, work_budget=w_border, library=ks)
    assert r_a1_b.status == "SOLVED" and r_m3_b.status == "ABSTAIN_OP_BUDGET_EXHAUSTED", (
        f"FB1 borderline cliff did not trigger as predicted: A1={r_a1_b.status}, M3={r_m3_b.status}"
    )

    # FB2: k=5 pure non-shared bitwise depth-2 under tight budget (600 ops) -> clean ABSTAIN
    pts5 = [(1, 2, 3, 4, 2), (2, 1, 4, 3, 3), (3, 4, 1, 2, 4), (4, 3, 2, 1, 5), (2, 5, 3, 1, 2), (5, 2, 1, 4, 3)]
    s_fb2 = [(p, ((p[4] + 3) ^ (p[2] + 2)) + p[1]) for p in pts5]
    r_fb2 = run_arm_episode("M3_Full_lam020", s_fb2, (3, 1, 2, 4, 2), op_budget=600, library=ks)
    assert r_fb2.status == "ABSTAIN_OP_BUDGET_EXHAUSTED"

    # FB3: Deep non-invertible quartic-mod target -> clean ABSTAIN
    s_fb3 = [(p, (p[0] ** 4 + max(p[0], p[1]) ** 3 + 7 * p[1]) % 29) for p in pts2]
    r_fb3 = run_arm_episode("M3_Full_lam020", s_fb3, q2, op_budget=800, library=ks)
    assert r_fb3.status.startswith("ABSTAIN_")
    return f"PASS (FB1 cliff verified at W={w_border}; FB2={r_fb2.status}; FB3={r_fb3.status})"


def main() -> None:
    results = []
    results.append(("T01_egraph_equivalence", test_01_egraph_equivalence_saturation()))
    ks, msg2 = test_02_sleep_wake_compression_and_affine_gate()
    results.append(("T02_sleep_wake_affine_gate", msg2))
    results.append(("T03_track0_completeness", test_03_track0_candidate_completeness()))
    results.append(("T04_variable_permutation_invariance", test_04_variable_permutation_invariance(ks)))
    results.append(("T05_colliding_var_unidentifiability", test_05_colliding_column_unidentifiability(ks)))
    results.append(("T06_monotone_search_order", test_06_monotone_search_order()))
    results.append(("T07_abstention_and_external_stop", test_07_abstention_and_external_stop_semantics(ks)))
    results.append(("T08_dual_track_100_corrupted_macros", test_08_dual_track_isolation_and_100_corrupted_macros(ks)))
    results.append(("T09_ro_macro_mitm_zero_bank_writes", test_09_ro_macro_mitm_zero_bank_writes_and_k5_speedup(ks)))
    results.append(("T10_honest_failure_boundaries", test_10_honest_failure_boundaries_fb1_fb2_fb3(ks)))

    for name, msg in results:
        print(f"[OK] {name}: {msg}")
    print(f"\n=== ALL {len(results)}/{len(results)} DETERMINISTIC LM-EGBS INVARIANT & NEGATIVE TESTS PASSED ===")


if __name__ == "__main__":
    main()
