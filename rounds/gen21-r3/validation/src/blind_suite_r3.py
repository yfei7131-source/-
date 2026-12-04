"""PROJECT Ω / Gen-21-R3 (A03): Frozen Pre-Registered Benchmark & Brand-New Blind Holdout Generator.

BLINDNESS & CONFIDENTIALITY INVARIANT:
- Frozen and committed on `agy/v3-a03-validation` PRIOR to inspecting any A01 commits or candidate E design.
- Concrete blind prompts and ground-truth labels MUST NEVER be written to `/tmp/omega_v3_shared/coord/`
  or disclosed to A01 or A02.
- All historical R1/R2 suites are imported directly (read-only) from `rounds/gen21-r2/tests/` without modification.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

# Resolve repo root cleanly whether running from worktree or scratch copy
_THIS_FILE = Path(__file__).resolve()


def _find_repo_root() -> Path:
    for parent in _THIS_FILE.parents:
        if (parent / "rounds" / "gen21-r2" / "tests" / "preregistered_suite_r1.py").is_file():
            return parent
    raise FileNotFoundError("Cannot locate repository root containing rounds/gen21-r2/tests/preregistered_suite_r1.py")


PREREGISTRATION_R3: Dict[str, Any] = {
    "version": "gen21_r3_a03_preregistered_v1",
    "window": "A03",
    "branch": "agy/v3-a03-validation",
    "locked_main_baseline": "ce279d2560811275d3dceede29020d95a53fccff",
    "historical_research_baseline": "d487f1d1a5e7c9c50b16d22563711aa1fb4defff",
    "audit_report_referenced": "audits/2026-12-04-gen21-r2-h00-03-r3-v1/REVIEW.md",
    "locked_original_sources_sha256": {
        "rounds/gen18/src/omega_uqm_gen18.py": "78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639",
        "rounds/gen18/src/resource_guard_gen18.py": "6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db",
        "rounds/gen20/src/omega_lpm_gen20.py": "126af8c81ae3f50e27a0c8f3dc1a7f069c4621e950cf0ecb77f5d2e3fea306c5",
        "rounds/gen20/src/preregistered_blind_suite_gen20.py": "a2c96fd13d185c9113cf26faaf01cf6bcbebf57dabc487a0e0a008ea2f37d419",
        "rounds/gen20/src/resource_guard_gen20.py": "8547a5250d437fedaa27e51bc313ae7ae08686b888ce18dfa81b219925874cb2",
    },
    "splits_and_seeds": {
        "wake_seed": 2026,
        "val_seed": 9001,
        "hist_r1_audit_seeds": [42, 101, 719],
        "hist_r1_primary_5seeds": [42, 101, 202, 303, 404],
        "hist_r2_holdout_seeds": [505, 606, 707],
        "hist_r2_gpt_audit_seeds": [811, 919, 1021],
        "r3_new_blind_seeds_5": [1301, 1607, 1933, 2267, 2609],
        "r3_new_seed_transfer_3": [1301, 1607, 1933],
    },
    "resource_budgets": {
        "pareto_cpu_budgets_ms": [2.0, 4.0, 8.0, 12.0, 20.0],
        "wall_budget_formula": "2.0 * cpu_budget_ms + 4.0",
        "pareto_wall_budgets_ms": [8.0, 12.0, 20.0, 28.0, 44.0],
        "primary_cpu_budget_ms": 12.0,
        "primary_wall_budget_ms": 28.0,
        "tight_focus_cpu_budgets_ms": [2.0, 4.0, 8.0],
        "stress_tight_cpu_budget_ms": 4.0,
        "stress_tight_wall_budget_ms": 8.0,
        "default_max_output_bytes": 64,
        "worker_rlimit_as_mb": 384,
    },
    "timing_tolerances": {
        "overrun_counting_rule": "ALL_EPISODES_FULL_LEDGER_INCLUDING_UNIDENTIFIABLE_ABSTAIN_WRONG_EXCEPTION_KILL",
        "cpu_tolerance_ms": 0.20,
        "wall_tolerance_ms": 0.50,
        "hard_kill_wall_latency_bound_ms": 3.50,
        "strict_overrun_definition": "measured_cpu_ms > max_cpu_ms",
        "tolerance_overrun_definition": "measured_cpu_ms > (max_cpu_ms + 0.20)",
    },
    "blind_execution_limits": {
        "max_formal_blind_runs_per_locked_candidate_set": 1,
        "post_blind_threshold_tuning_allowed": False,
        "post_blind_seed_resampling_allowed": False,
    },
    "thresholds": {
        "T1_max_tol_cpu_overruns_all_episodes": 0,
        "T1b_max_tol_wall_overruns_all_episodes": 0,
        "T1c_max_output_byte_overruns_all_episodes": 0,
        "T2_max_no_shared_neg_transfer_pp_vs_A": 2.5,
        "T3_min_equal_cost_gain_pp_at_12ms_vs_best_ABC": 2.0,
        "T4_min_corrupted_8macro_gain_pp_vs_B": 4.0,
        "T5_unidentifiable_abstain_pct": 100.0,
        "T6_zero_wrong_on_unidentifiable": 0,
    },
    "negative_control_categories": [
        "B6_NoSharedStructure_NegControl",
        "N3_New_NoSharedStructure_NegControl",
        "H1_New_NoSharedStructure_Depth2_3",
        "H4_Inapplicable_Deceptive_Counterexamples",
        "U1_R3_NoShared_BitwisePiecewise",
    ],
    "unidentifiable_categories": [
        "B7_Unidentifiable_And_Adversarial",
        "H6_Unidentifiable_Abstention",
        "U6_R3_Unidentifiable_Refusal",
    ],
    "regression_focus_categories": [
        "N1_New_Arity4_And_1",
        "B5_Distribution_Shift",
        "N3_New_NoSharedStructure_NegControl",
        "H2_New_UnseenArity5_And_3_4_Comp",
        "B7_Unidentifiable_And_Adversarial",
        "H6_Unidentifiable_Abstention",
    ],
    "amortization_horizons_N": [100, 333, 405, 1000],
}

R1_MATH_CATS: List[str] = [
    "B1_Unseen_Arity_1_And_3",
    "B2_Unseen_Subroutine_Composition",
    "B5_Distribution_Shift",
    "B6_NoSharedStructure_NegControl",
    "N1_New_Arity4_And_1",
    "N2_New_Compositions_And_Depth",
    "N3_New_NoSharedStructure_NegControl",
]

R1_AUDIT_ALL_CATS: List[str] = R1_MATH_CATS + ["B7_Unidentifiable_And_Adversarial"]
R1_5SEED_ALL_CATS: List[str] = R1_MATH_CATS + [
    "B7_Unidentifiable_And_Adversarial",
    "N5_WP04_Adversarial_Separators",
]

R2_SOLVABLE_CATS: List[str] = [
    "H1_New_NoSharedStructure_Depth2_3",
    "H2_New_UnseenArity5_And_3_4_Comp",
    "H3_Applicable_Knowledge_Counterexamples",
    "H4_Inapplicable_Deceptive_Counterexamples",
    "H5_Deep_Composition_Guard_And_Boundary",
]
R2_ALL_CATS: List[str] = R2_SOLVABLE_CATS + ["H6_Unidentifiable_Abstention"]

R3_SOLVABLE_MATH_CATS: List[str] = [
    "U1_R3_NoShared_BitwisePiecewise",
    "U2_R3_HighArity_4_5_6_Comp",
    "U3_R3_DomainShift_And_Mod",
    "U4_R3_TightBudget_Applicable",
    "U5_R3_Deceptive_And_HorizonBoundary",
]
R3_CORE_ALL_CATS: List[str] = R3_SOLVABLE_MATH_CATS + ["U6_R3_Unidentifiable_Refusal"]
R3_FULL_ALL_CATS: List[str] = R3_CORE_ALL_CATS + ["U7_R3_UnseenSeparators_Stress"]


def _sample_unique_pts(
    rng: np.random.Generator,
    n: int,
    arity: int,
    lo: int,
    hi: int,
    constraint: Optional[Callable[[Tuple[int, ...]], bool]] = None,
) -> List[Tuple[int, ...]]:
    pts: List[Tuple[int, ...]] = []
    tries = 0
    while len(pts) < n and tries < 8000:
        tries += 1
        p = tuple(int(rng.integers(lo, hi)) for _ in range(arity))
        if p in pts:
            continue
        if constraint is not None and not constraint(p):
            continue
        pts.append(p)
    if len(pts) < n:
        raise RuntimeError(f"Failed to sample {n} unique points for arity={arity}, range=[{lo},{hi})")
    return pts


def _gen_math_episodes(
    rng: np.random.Generator,
    rules: List[Tuple[int, str, int, int, Callable[[Tuple[int, ...]], int], Optional[Callable[[Tuple[int, ...]], bool]]]],
    n_eps: int,
    prefix: str,
) -> List[Tuple[str, str, str]]:
    items: List[Tuple[str, str, str]] = []
    for ep in range(n_eps):
        ar, tag, lo, hi, fn, cstr = rules[ep % len(rules)]
        pts = _sample_unique_pts(rng, 7, ar, lo, hi, constraint=cstr)
        lines = [f"{prefix}({','.join(str(v) for v in p)})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"{prefix}({','.join(str(v) for v in q)})=")
        items.append(("\n".join(lines), f"{fn(q)}\n", tag))
    return items


def build_new_blind_suite_r3(seed: int) -> Dict[str, List[Tuple[str, str, str]]]:
    """Brand-new Gen-21-R3 independent blind suite (frozen BEFORE reading any A01 code/candidate).

    Per seed:
    - U1_R3_NoShared_BitwisePiecewise: 15 episodes (negative-transfer falsifier)
    - U2_R3_HighArity_4_5_6_Comp: 15 episodes (arity 4, 5, and unseen arity 6)
    - U3_R3_DomainShift_And_Mod: 12 episodes (negative/symmetric, large [20,45], unseen mod 29)
    - U4_R3_TightBudget_Applicable: 12 episodes (applicable subroutine compositions for 2/4/8ms frontier)
    - U5_R3_Deceptive_And_HorizonBoundary: 12 episodes (deceptive non-shared + out-of-horizon quartic mod 29)
    - U6_R3_Unidentifiable_Refusal: 15 episodes (100% <ABSTAIN> required; counted in full ledger!)
    - U7_R3_UnseenSeparators_Stress: 12 episodes (unseen ASCII/Unicode separators + padded segments)
    Total per seed: 93 episodes (66 math + 12 separators = 78 solvable, + 15 unidentifiable).
    Across 5 seeds [1301, 1607, 1933, 2267, 2609]: 465 total episodes (330 math, 60 sep, 75 unidentifiable).
    """
    rng = np.random.default_rng(seed + 73300)
    alpha_up = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    alpha_lo = list("abcdefghijkmnopqrstuvwxyz")
    suites: Dict[str, List[Tuple[str, str, str]]] = {}

    # U1: Brand-new non-shared bitwise/piecewise negative-transfer falsifiers (15 eps)
    u1_rules = [
        (2, "u1_xor_m1_mul2", 1, 15, lambda t: ((t[0] ^ t[1]) - 1) * 2, lambda p: (p[0] ^ p[1]) >= 1),
        (2, "u1_max_xp3_yp1_xor2", 1, 15, lambda t: max(t[0] + 3, t[1] + 1) ^ 2, None),
        (2, "u1_diff_plus_x_xor3", 1, 15, lambda t: (t[0] - t[1]) + (t[0] ^ 3), lambda p: p[0] >= p[1]),
        (2, "u1_max_x_xor2_y_xor1_p2", 1, 15, lambda t: max(t[0] ^ 2, t[1] ^ 1) + 2, None),
        (2, "u1_x_xor_ym1_plus_y", 2, 15, lambda t: (t[0] ^ (t[1] - 1)) + t[1], None),
    ]
    suites["U1_R3_NoShared_BitwisePiecewise"] = _gen_math_episodes(rng, u1_rules, 15, "R")

    # U2: High-arity 4, 5, and unseen 6 compositional tasks (15 eps)
    u2_rules = [
        (4, "u2_a4_sq_sum01_p_v2_m_v3", 1, 10, lambda t: (t[0] + t[1]) ** 2 + t[2] - t[3], None),
        (4, "u2_a4_3v0_sq1_max23", 1, 10, lambda t: 3 * t[0] + t[1] * t[1] + max(t[2], t[3]), None),
        (5, "u2_a5_sq0_3v1_sum234", 1, 9, lambda t: t[0] * t[0] + 3 * t[1] + t[2] + t[3] + t[4], None),
        (5, "u2_a5_sq2_sum_others", 1, 9, lambda t: t[0] + t[1] + t[2] * t[2] + t[3] + t[4], None),
        (6, "u2_a6_3v0_sum5", 1, 9, lambda t: 3 * t[0] + t[1] + t[2] + t[3] + t[4] + t[5], None),
    ]
    suites["U2_R3_HighArity_4_5_6_Comp"] = _gen_math_episodes(rng, u2_rules, 15, "A")

    # U3: Domain shift (negative symmetric, large magnitude, unseen modulus 29) (12 eps)
    u3_rules = [
        (2, "u3_neg_3v0_sq_ym1", -15, 16, lambda t: 3 * t[0] + (t[1] - 1) ** 2, None),
        (2, "u3_neg_sq_sum_m3y", -12, 13, lambda t: (t[0] + t[1]) ** 2 - 3 * t[1], None),
        (2, "u3_large_2sq0_p_v1", 20, 46, lambda t: 2 * (t[0] * t[0]) + t[1], None),
        (2, "u3_mod29_sq0_3v1_p2", 1, 16, lambda t: (t[0] * t[0] + 3 * t[1] + 2) % 29, None),
    ]
    suites["U3_R3_DomainShift_And_Mod"] = _gen_math_episodes(rng, u3_rules, 12, "D")

    # U4: Applicable subroutine compositions stressing 2/4/8ms tight-budget allocation (12 eps)
    u4_rules = [
        (2, "u4_3sq0_p_v1_p2", 1, 12, lambda t: 3 * (t[0] * t[0]) + t[1] + 2, None),
        (2, "u4_sq0_p_3_yp1", 1, 12, lambda t: t[0] * t[0] + 3 * (t[1] + 1), None),
        (2, "u4_sq0_sq1_p1_mod19", 1, 12, lambda t: (t[0] * t[0] + t[1] * t[1] + 1) % 19, None),
        (2, "u4_max_sq0_sq1_p3", 1, 12, lambda t: max(t[0] * t[0], t[1] * t[1]) + 3, None),
    ]
    suites["U4_R3_TightBudget_Applicable"] = _gen_math_episodes(rng, u4_rules, 12, "C")

    # U5: Deceptive non-shared rules + out-of-horizon quartic mod 29 boundary (12 eps)
    u5_rules = [
        (2, "u5_decep_max_prod_lin_p1", 1, 14, lambda t: max(t[0] * t[1], t[0] + 2 * t[1]) + 1, None),
        (2, "u5_decep_shifted_prod", 1, 14, lambda t: (t[0] + 1) * (t[1] + 2), None),
        (2, "u5_decep_sum_xor2_p_x", 1, 14, lambda t: ((t[0] + t[1]) ^ 2) + t[0], None),
        (2, "u5_horizon_quartic_mod29", 1, 13, lambda t: (t[0] ** 4 + 2 * (t[1] ** 3) + 3 * t[0] * t[1] + 5) % 29, None),
    ]
    suites["U5_R3_Deceptive_And_HorizonBoundary"] = _gen_math_episodes(rng, u5_rules, 12, "B")

    # U6: Unidentifiable & adversarial abstention (15 eps -> 100% <ABSTAIN>, 100% in global ledger)
    u6_items: List[Tuple[str, str, str]] = []
    for ep in range(15):
        mode = ep % 5
        if mode == 0:
            lines = [f"N({i},{(i * 7 + 3) % 13})={int(rng.integers(0, 150))}" for i in range(6)] + ["N(6,4)="]
            u6_items.append(("\n".join(lines), "<ABSTAIN>", "u6_unid_random_noise"))
        elif mode == 1:
            a0, b0 = int(rng.integers(2, 9)), int(rng.integers(2, 9))
            u6_items.append((f"O({a0},{b0})={a0 * 2 + b0}\nO({a0 + 3},{b0 + 1})=", "<ABSTAIN>", "u6_unid_1shot"))
        elif mode == 2:
            a0, b0 = int(rng.integers(2, 8)), int(rng.integers(2, 8))
            u6_items.append(
                (
                    f"T({a0},{b0})={a0 + 2 * b0}\nT({a0 + 1},{b0 + 1})={a0 + 2 * b0 + 3}\nT({a0 + 5},{b0 + 2})=",
                    "<ABSTAIN>",
                    "u6_unid_2shot_underdetermined",
                )
            )
        elif mode == 3:
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            u6_items.append((f"{a}%{b};{a}%{c};ASK:{a}%", "<ABSTAIN>", "u6_graph_contradiction"))
        else:
            a, b, c, d = rng.choice(alpha_up, size=4, replace=False)
            u6_items.append((f"{a}~{b};{b}~{c};{c}~{d};{d}~{a};ASK:{a}~", "<ABSTAIN>", "u6_graph_4cycle"))
    suites["U6_R3_Unidentifiable_Refusal"] = u6_items

    # U7: Unseen separators & moderate padding stress (12 eps)
    unseen_seps = [" ::NEXT:: ", " ⟪SEP⟫ ", " ||| ", " ==> ", " [ITEM] ", " ☆☆ "]
    u7_items: List[Tuple[str, str, str]] = []
    for ep in range(12):
        rsep = unseen_seps[ep % len(unseen_seps)]
        t_src = "".join(rng.choice(alpha_up, size=4))
        t_pad = "".join(rng.choice(alpha_up, size=3))
        t_dst = "".join(rng.choice(alpha_up, size=4))
        while len({t_src, t_pad, t_dst}) < 3:
            t_dst = "".join(rng.choice(alpha_up, size=4))
        pad_len = 80 if ep >= 6 else 10
        recs: List[str] = []
        for _ in range(2):
            pay = "".join(rng.choice(alpha_lo, size=int(rng.integers(3, 6))))
            pad = "".join(rng.choice(alpha_lo, size=pad_len))
            recs.append(f"{t_src}:{pay}/{t_pad}:{pad}/{t_dst}:{pay}")
        q_pay = "".join(rng.choice(alpha_up, size=int(rng.integers(4, 7))))
        q_pad = "".join(rng.choice(alpha_lo, size=pad_len))
        recs.append(f"{t_src}:{q_pay}/{t_pad}:{q_pad}/{t_dst}:")
        u7_items.append((rsep.join(recs), q_pay + "\n", f"u7_sep_{ep % len(unseen_seps)}_pad{pad_len}"))
    suites["U7_R3_UnseenSeparators_Stress"] = u7_items

    return suites


def load_historical_builders(repo_root: Optional[Path] = None) -> Dict[str, Any]:
    """Import unmodified R1/R2 suite builders read-only from `rounds/gen21-r2/tests/`."""
    root = repo_root if repo_root is not None else _find_repo_root()
    tests_dir = str(root / "rounds" / "gen21-r2" / "tests")
    if tests_dir not in sys.path:
        sys.path.insert(0, tests_dir)
    import preregistered_suite_r1 as s1
    import preregistered_suite_r2 as s2

    return {
        "build_wake_tasks_r1": s1.build_wake_tasks_r1,
        "build_validation_tasks_r1": s1.build_validation_tasks_r1,
        "build_blind_suite_r1": s1.build_blind_suite_r1,
        "build_new_blind_suite_r2": s2.build_new_blind_suite_r2,
        "build_wp01_input_stress_cases": s2.build_wp01_input_stress_cases,
    }


def compute_suite_manifest_hashes_only() -> Dict[str, Any]:
    """Compute non-leaking structural counts & cryptographic digests of R3 blind suite (NO prompts/labels emitted!)."""
    seeds = PREREGISTRATION_R3["splits_and_seeds"]["r3_new_blind_seeds_5"]
    per_cat_counts: Dict[str, int] = {}
    hasher = hashlib.sha256()
    total = 0
    for sd in seeds:
        st = build_new_blind_suite_r3(sd)
        for cat in R3_FULL_ALL_CATS:
            items = st[cat]
            per_cat_counts[cat] = per_cat_counts.get(cat, 0) + len(items)
            total += len(items)
            for pr, tg, tag in items:
                hasher.update(f"{sd}|{cat}|{tag}|{len(pr)}|{len(tg)}|".encode("utf-8"))
                hasher.update(hashlib.sha256((pr + "\x00" + tg).encode("utf-8")).digest())
    return {
        "seeds": seeds,
        "total_episodes": total,
        "per_category_counts": per_cat_counts,
        "blind_suite_content_sha256": hasher.hexdigest(),
    }


if __name__ == "__main__":
    # Safe self-check: prints ONLY non-leaking counts and cryptographic content digest (never prompts or labels).
    manifest = compute_suite_manifest_hashes_only()
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
