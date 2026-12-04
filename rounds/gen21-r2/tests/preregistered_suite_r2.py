"""PROJECT Ω / Gen-21-R2: Frozen Preregistered Protocol, Budget Tolerances & Independent Blind Counterexample Suite.

Frozen PRIOR to executing WP03 blind evaluations (`revision_rounds_used = 0`, `max_revision_rounds = 1`).
Zero target formulas in solver; zero category/label leakage.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Tuple

import numpy as np

PREREGISTRATION_R2 = {
    "version": "gen21_r2_preregistered_v1",
    "baseline_github_commit": "965671158ccbd8af0d5b5e1d1c0e7d181b35014b",
    "audit_report_referenced": "audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md",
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
        "r1_audit_seeds": [42, 101, 719],
        "r1_primary_5seeds": [42, 101, 202, 303, 404],
        "r2_new_blind_holdout_seeds": [505, 606, 707],
    },
    "resource_budgets": {
        "pareto_cpu_budgets_ms": [2.0, 4.0, 8.0, 12.0, 20.0],
        "primary_cpu_budget_ms": 12.0,
        "primary_wall_budget_ms": 28.0,
        "stress_tight_cpu_budget_ms": 4.0,
        "stress_tight_wall_budget_ms": 8.0,
        "default_max_output_bytes": 64,
        "worker_rlimit_as_mb": 384,
    },
    "preregistered_timing_tolerances": {
        "overrun_counting_rule": "COUNT_ALL_EPISODES_INCLUDING_ABSTAIN_USING_EXTERNAL_CALLER_CLOCK",
        "cooperative_strict_nominal_target_overruns": 0,
        "cooperative_os_clock_jitter_tolerance_cpu_ms": 0.20,
        "cooperative_os_clock_jitter_tolerance_wall_ms": 0.50,
        "noncooperative_subprocess_sigkill_wall_latency_bound_ms": 3.50,
    },
    "max_revision_rounds": 1,
    "revision_rounds_used": 0,
    "thresholds": {
        "T1_cooperative_tol_overruns": 0,
        "T2_max_no_shared_neg_transfer_pp_vs_A": 2.5,
        "T3_min_equal_cost_gain_pp_at_12ms_vs_best_ABC": 2.0,
        "T4_min_corrupted_8macro_gain_pp_vs_B": 4.0,
        "T5_unidentifiable_abstain_pct": 100.0,
        "T6_zero_wrong_high_conf_on_unidentifiable": 0,
    },
}


def _sample_unique_pts(
    rng: np.random.Generator,
    n: int,
    arity: int,
    lo: int,
    hi: int,
    constraint: Callable[[Tuple[int, ...]], bool] | None = None,
) -> List[Tuple[int, ...]]:
    pts: List[Tuple[int, ...]] = []
    tries = 0
    while len(pts) < n and tries < 6000:
        tries += 1
        p = tuple(int(rng.integers(lo, hi)) for _ in range(arity))
        if p in pts:
            continue
        if constraint is not None and not constraint(p):
            continue
        pts.append(p)
    return pts


def _gen_episodes(
    rng: np.random.Generator,
    rules: List[Tuple[int, str, Callable[[Tuple[int, ...]], int], Callable[[Tuple[int, ...]], bool] | None]],
    n_eps: int,
    lo: int,
    hi: int,
    prefix: str,
) -> List[Tuple[str, str, str]]:
    items: List[Tuple[str, str, str]] = []
    for ep in range(n_eps):
        ar, tag, fn, cstr = rules[ep % len(rules)]
        pts = _sample_unique_pts(rng, 7, ar, lo, hi, constraint=cstr)
        lines = [f"{prefix}({','.join(str(v) for v in p)})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"{prefix}({','.join(str(v) for v in q)})=")
        items.append(("\n".join(lines), f"{fn(q)}\n", tag))
    return items


def build_new_blind_suite_r2(seed: int) -> Dict[str, List[Tuple[str, str, str]]]:
    """Brand-new independent blind test suite (`seeds=[505, 606, 707]`) frozen before WP03 execution.

    Tests:
    - H1: Unseen Depth-2/3 non-shared-structure tasks (bitwise/piecewise negative transfer guard).
    - H2: Unseen 5-argument (`arity=5`) and 4/3-argument compositional tasks.
    - H3: Applicable subroutine tasks under domain/modulo shift (positive transfer check).
    - H4: Deceptive surface-similar counterexamples where learned polynomial macros are inapplicable.
    - H5: Historical deep composition regression guard (including an out-of-horizon depth-4 boundary task).
    - H6: Unidentifiable / contradictory / cyclic / ambiguous prompts (100% abstention required).
    """
    rng = np.random.default_rng(seed + 42200)
    alpha_up = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    suites: Dict[str, List[Tuple[str, str, str]]] = {}

    # H1: Unseen No-Shared-Structure Depth 2-3 (15 eps)
    h1_rules = [
        (2, "h1_max_xor_diff_p1", lambda t: max(t[0] ^ t[1], t[0] - t[1]) + 1, lambda p: p[0] >= p[1]),
        (2, "h1_xp2_xor_yp1", lambda t: (t[0] + 2) ^ (t[1] + 1), None),
        (2, "h1_diff_mul2_xor3", lambda t: ((t[0] - t[1]) * 2) ^ 3, lambda p: p[0] >= p[1]),
        (2, "h1_max_xp1_y_xor2", lambda t: max(t[0] + 1, t[1] ^ 2), None),
        (2, "h1_x_xor3_plus_max", lambda t: (t[0] ^ 3) + max(t[0], t[1]), None),
    ]
    suites["H1_New_NoSharedStructure_Depth2_3"] = _gen_episodes(rng, h1_rules, 15, 1, 15, "Z")

    # H2: Unseen 5-Argument & 3/4-Argument Deep Compositions (15 eps)
    h2_rules = [
        (5, "h2_arity5_sq0_sum4", lambda t: t[0] * t[0] + t[1] + t[2] + t[3] + t[4], None),
        (5, "h2_arity5_3v0_sum4", lambda t: 3 * t[0] + t[1] + t[2] + t[3] + t[4], None),
        (4, "h2_arity4_sq0_3v1_prod23", lambda t: t[0] * t[0] + 3 * t[1] + t[2] * t[3], None),
        (3, "h2_arity3_sq_sum01_p_v2_m1", lambda t: (t[0] + t[1]) ** 2 + t[2] - 1, None),
        (3, "h2_arity3_3v0_2sq1_p_v2", lambda t: 3 * t[0] + 2 * (t[1] * t[1]) + t[2], None),
    ]
    suites["H2_New_UnseenArity5_And_3_4_Comp"] = _gen_episodes(rng, h2_rules, 15, 1, 9, "M")

    # H3: Applicable Subroutine Counterexamples (shifted / modular / composite, 12 eps)
    h3_items: List[Tuple[str, str, str]] = []
    h3_specs = [
        ("h3_app_sq_xm2_p_3y", -8, 10, lambda t: (t[0] - 2) ** 2 + 3 * t[1]),
        ("h3_app_2sqx_p_3y_mod13", 1, 12, lambda t: (2 * (t[0] * t[0]) + 3 * t[1]) % 13),
        ("h3_app_3_xp1_p_sqy", 1, 12, lambda t: 3 * (t[0] + 1) + t[1] * t[1]),
        ("h3_app_sqx_p_sq_yp1", -8, 9, lambda t: t[0] * t[0] + (t[1] + 1) ** 2),
    ]
    for ep in range(12):
        tag, lo, hi, fn = h3_specs[ep % len(h3_specs)]
        pts = _sample_unique_pts(rng, 7, 2, lo, hi)
        lines = [f"P({p[0]},{p[1]})={fn(p)}" for p in pts[:6]] + [f"P({pts[6][0]},{pts[6][1]})="]
        h3_items.append(("\n".join(lines), f"{fn(pts[6])}\n", tag))
    suites["H3_Applicable_Knowledge_Counterexamples"] = h3_items

    # H4: Deceptive Inapplicable Counterexamples (monotone/modulo-looking where macros do NOT apply, 12 eps)
    h4_rules = [
        (2, "h4_inapp_max_prod_sum_m1", lambda t: max(t[0] * t[1], t[0] + t[1]) - 1, None),
        (2, "h4_inapp_2xp1_xor_y", lambda t: (t[0] * 2 + 1) ^ t[1], None),
        (2, "h4_inapp_max_xp3_2y_m_x", lambda t: max(t[0] + 3, 2 * t[1]) - t[0], None),
        (2, "h4_inapp_xm1_xor_yp3", lambda t: (t[0] - 1) ^ (t[1] + 3), lambda p: p[0] >= 1),
    ]
    suites["H4_Inapplicable_Deceptive_Counterexamples"] = _gen_episodes(rng, h4_rules, 12, 1, 15, "Q")

    # H5: Historical Deep Composition Regression Guard + Hard Boundary Check (12 eps)
    h5_rules = [
        (2, "h5_deep_sq0_sq1_mod17", lambda t: (t[0] * t[0] + t[1] * t[1]) % 17, None),
        (2, "h5_deep_3sq0_3v1_p1", lambda t: 3 * (t[0] * t[0]) + 3 * t[1] + 1, None),
        (2, "h5_deep_cube0_p_3v1", lambda t: (t[0] ** 3) + 3 * t[1], None),
        (2, "h5_hard_boundary_quartic_mod23", lambda t: (t[0] ** 4 + t[1] ** 3 + 7 * t[0] * t[1]) % 23, None),
    ]
    suites["H5_Deep_Composition_Guard_And_Boundary"] = _gen_episodes(rng, h5_rules, 12, 1, 12, "G")

    # H6: Unidentifiable & Adversarial Abstention (15 eps -> must 100% <ABSTAIN>)
    h6_items: List[Tuple[str, str, str]] = []
    for ep in range(15):
        mode = ep % 5
        if mode == 0:
            lines = [f"W({i},{(i*5+1)%13})={int(rng.integers(0, 120))}" for i in range(6)] + ["W(4,9)="]
            h6_items.append(("\n".join(lines), "<ABSTAIN>", "h6_unid_noise"))
        elif mode == 1:
            h6_items.append(("T(3,5)=14\nT(6,2)=", "<ABSTAIN>", "h6_unid_1shot"))
        elif mode == 2:
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            h6_items.append((f"{a}#{b};{a}#{c};ASK:{a}#", "<ABSTAIN>", "h6_graph_contradiction"))
        elif mode == 3:
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            h6_items.append((f"{a}>{b};{b}>{c};{c}>{a};ASK:{a}>", "<ABSTAIN>", "h6_graph_3cycle"))
        else:
            x0, y0 = int(rng.integers(2, 7)), int(rng.integers(2, 7))
            h6_items.append((f"K({x0},{y0})={x0*y0}\nK({x0+1},{y0+1})={(x0+1)*(y0+1)}\nK(8,3)=", "<ABSTAIN>", "h6_unid_2shot"))
    suites["H6_Unidentifiable_Abstention"] = h6_items

    return suites


def build_wp01_input_stress_cases() -> List[Tuple[str, str, float, float, str]]:
    """Returns `(case_name, prompt, cpu_budget_ms, wall_budget_ms, expected_behavior)` for WP01 verification."""
    pad5k = "x" * 5000
    hist_4ms_sep = " |NEXT| ".join([
        f"SRC:ab/PAD:{pad5k}/DST:ab",
        f"SRC:cd/PAD:{pad5k}/DST:cd",
        f"SRC:ghi/PAD:{pad5k}/DST:",
    ])
    noisy_seg = "".join(f"w{i}!@#${i%7}_" for i in range(500))
    noisy_18k = " |NEXT| ".join([
        f"SRC:ab/PAD:{noisy_seg}/DST:ab",
        f"SRC:cd/PAD:{noisy_seg}/DST:cd",
        f"SRC:ghi/PAD:{noisy_seg}/DST:",
    ])
    mega_100k = "Z" * 100_000 + "="
    hard_math_4ms = "H(3,4)=7\nH(5,2)=11\nH(6,7)=3\nH(2,9)=14\nH(8,3)=5\nH(4,6)=12\nH(7,5)="
    malformed_ctrl = "\x00\x01\x02;;;===|||   \n\t\n???"
    normal_math_4ms = "F(2,3)=7\nF(3,4)=13\nF(4,5)=21\nF(5,6)=31\nF(6,7)=43\nF(7,8)="

    return [
        ("normal_math_4ms", normal_math_4ms, 4.0, 8.0, "SOLVE_OR_CLEAN_WITHIN_4MS"),
        ("historical_5000char_pad_4ms", hist_4ms_sep, 4.0, 8.0, "WITHIN_4MS_ZERO_OVERRUN"),
        ("adversarial_18k_noisy_delims_4ms", noisy_18k, 4.0, 8.0, "WITHIN_4MS_ZERO_OVERRUN"),
        ("extreme_100k_char_prompt_4ms", mega_100k, 4.0, 8.0, "WITHIN_4MS_ZERO_OVERRUN"),
        ("unsolvable_cubic_mod_4ms", hard_math_4ms, 4.0, 8.0, "ABSTAIN_WITHIN_4MS_ZERO_OVERRUN"),
        ("malformed_control_bytes_4ms", malformed_ctrl, 4.0, 8.0, "ABSTAIN_WITHIN_4MS_ZERO_OVERRUN"),
    ]
