"""PROJECT Ω / Gen-21-R1: Frozen Preregistered Protocol, Disjoint Splits & New Independent Rule Families."""

from __future__ import annotations

from typing import Callable, Dict, List, Tuple

import numpy as np

PREREGISTRATION_R1 = {
    "version": "gen21_r1_preregistered_v1",
    "baseline_commit": "a6b6a05ce21036cdc5abbfcab28ec6f772b92a5b",
    "seeds": [42, 101, 202, 303, 404],
    "extra_heldout_seeds": [719, 887],
    "wake_seed": 2026,
    "val_seed": 9001,
    "equal_candidate_budget": {"max_evals": 1800, "max_e2e_cpu_ms": None},
    "pareto_e2e_cpu_budgets_ms": [2.0, 4.0, 8.0, 12.0, 20.0],
    "primary_e2e_cpu_budget_ms": 12.0,
    "max_revision_rounds": 1,
    "thresholds": {
        "T1_max_e2e_budget_overruns": 0,
        "T2_max_neg_transfer_pp_vs_A": 2.5,
        "T3_min_net_gain_pp_at_12ms_vs_best_AB": 1.0,
        "T4_min_corrupted_lib_gain_pp_vs_B": 10.0,
        "T5_unidentifiable_abstain_pct": 100.0,
        "T6_wp04_separator_pass_pct": 100.0,
    },
}


def _sample_unique(
    rng: np.random.Generator,
    n: int,
    arity: int,
    lo: int,
    hi: int,
    constraint: Callable[[Tuple[int, ...]], bool] | None = None,
) -> List[Tuple[int, ...]]:
    pts: List[Tuple[int, ...]] = []
    tries = 0
    while len(pts) < n and tries < 5000:
        tries += 1
        p = tuple(int(rng.integers(lo, hi)) for _ in range(arity))
        if p in pts:
            continue
        if constraint is not None and not constraint(p):
            continue
        pts.append(p)
    return pts


def build_wake_tasks_r1(seed: int = 2026) -> List[List[Tuple[Tuple[int, ...], int]]]:
    """Same 10 depth-2 2-arg Wake tasks (disjoint from Val and Blind Test)."""
    rng = np.random.default_rng(seed)
    wake_fns = [
        lambda x, y: x * x + 1,
        lambda x, y: y * y - 1,
        lambda x, y: x * x + y,
        lambda x, y: y * y + x,
        lambda x, y: 3 * x + 1,
        lambda x, y: 3 * y - 1,
        lambda x, y: 3 * x + y,
        lambda x, y: 3 * y + x,
        lambda x, y: 2 * x + y,
        lambda x, y: x * x + 2,
    ]
    tasks: List[List[Tuple[Tuple[int, ...], int]]] = []
    for fn in wake_fns:
        pts = _sample_unique(rng, 7, 2, 1, 10)
        tasks.append([(p, fn(p[0], p[1])) for p in pts])
    return tasks


def build_validation_tasks_r1(seed: int = 9001) -> List[Tuple[str, str]]:
    """Disjoint validation split (15 episodes: 5 compositional, 5 non-shared xor/max, 5 multi-arity) for Model C calibration."""
    rng = np.random.default_rng(seed)
    val_rules: List[Tuple[int, Callable[[Tuple[int, ...]], int]]] = [
        # Compositional (disjoint from blind!)
        (2, lambda t: t[0] * t[0] + 3 * t[1] + 2),
        (2, lambda t: 2 * (t[0] * t[0]) + t[1]),
        (2, lambda t: (t[0] * t[0] + 2 * t[1]) % 11),
        (2, lambda t: 3 * t[0] + t[1] * t[1] - 1),
        (2, lambda t: (t[0] + 1) ** 2 + t[1]),
        # Non-shared negative-style
        (2, lambda t: (t[0] ^ t[1]) + 2),
        (2, lambda t: max(t[0], t[1]) + 3),
        (2, lambda t: (t[0] + t[1]) ^ 1),
        (2, lambda t: max(t[0] + 1, t[1] + 2)),
        (2, lambda t: (t[0] * 2) ^ t[1]),
        # Multi-arity (1-arg and 3-arg, disjoint from blind!)
        (1, lambda t: t[0] * t[0] + 2 * t[0]),
        (1, lambda t: 3 * t[0] + 2),
        (3, lambda t: t[0] + t[1] + t[2] * 2),
        (3, lambda t: t[0] * t[0] + t[1] + t[2]),
        (3, lambda t: max(t[0], t[1]) + t[2]),
    ]
    out: List[Tuple[str, str]] = []
    for ar, fn in val_rules:
        pts = _sample_unique(rng, 7, ar, 1, 11)
        lines = [f"V({','.join(str(v) for v in p)})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"V({','.join(str(v) for v in q)})=")
        out.append(("\n".join(lines), f"{fn(q)}\n"))
    return out


def build_blind_suite_r1(seed: int) -> Dict[str, List[Tuple[str, str, str]]]:
    """Combined reusable Gen-21 blind categories + genuinely NEW independent rule families (N1-N3, N5)."""
    rng = np.random.default_rng(seed + 21100)
    alpha_up = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    alpha_lo = list("abcdefghijkmnopqrstuvwxyz")
    suites: Dict[str, List[Tuple[str, str, str]]] = {}

    # 1. B1_Unseen_Arity_1_And_3 (reused Gen-21 category)
    b1_rules = [
        (1, "arity1_sq_plus_3x_plus_1", lambda t: t[0] * t[0] + 3 * t[0] + 1),
        (1, "arity1_2_times_sq_plus_x", lambda t: 2 * (t[0] * t[0] + t[0])),
        (3, "arity3_sq0_plus_sq1_plus_v2", lambda t: t[0] * t[0] + t[1] * t[1] + t[2]),
        (3, "arity3_3v0_plus_sq1_plus_v2", lambda t: 3 * t[0] + t[1] * t[1] + t[2]),
        (3, "arity3_sq_v0pv1_plus_v2", lambda t: (t[0] + t[1]) ** 2 + t[2]),
    ]
    suites["B1_Unseen_Arity_1_And_3"] = _gen_math_cat(rng, b1_rules, 15, 1, 11, "F")

    # 2. B2_Unseen_Subroutine_Composition (reused Gen-21 category)
    b2_rules = [
        (2, "comp_sq0_plus_3sq1_mod17", lambda t: (t[0] * t[0] + 3 * t[1] * t[1]) % 17),
        (2, "comp_3sq0_plus_2v1", lambda t: 3 * (t[0] * t[0]) + 2 * t[1]),
        (2, "comp_sq_sum_plus_3v0", lambda t: (t[0] + t[1]) ** 2 + 3 * t[0]),
        (2, "comp_max_sq0_3v1_plus_2", lambda t: max(t[0] * t[0], 3 * t[1]) + 2),
        (2, "comp_sq0_plus_3v1_mod19", lambda t: (t[0] * t[0] + 3 * t[1]) % 19),
    ]
    suites["B2_Unseen_Subroutine_Composition"] = _gen_math_cat(rng, b2_rules, 15, 1, 12, "F")

    # 3. B5_Distribution_Shift (negative & large magnitudes)
    b5_items: List[Tuple[str, str, str]] = []
    b5_specs = [
        ("shift_neg_sq0_plus_3v1", -12, 12, lambda t: t[0] * t[0] + 3 * t[1]),
        ("shift_neg_sq_diff_plus_1", -10, 10, lambda t: (t[0] - t[1]) ** 2 + 1),
        ("shift_large_sq0_plus_sq1", 15, 35, lambda t: t[0] * t[0] + t[1] * t[1]),
        ("shift_large_3v0_plus_2sq1", 15, 30, lambda t: 3 * t[0] + 2 * t[1] * t[1]),
    ]
    for ep in range(12):
        tag, lo, hi, fn = b5_specs[ep % len(b5_specs)]
        pts = _sample_unique(rng, 7, 2, lo, hi)
        lines = [f"S({p[0]},{p[1]})={fn(p)}" for p in pts[:6]] + [f"S({pts[6][0]},{pts[6][1]})="]
        b5_items.append(("\n".join(lines), f"{fn(pts[6])}\n", tag))
    suites["B5_Distribution_Shift"] = b5_items

    # 4. B6_NoSharedStructure_NegControl (reused Gen-21 negative control)
    b6_rules = [
        (2, "neg_xor_plus_1", lambda t: (t[0] ^ t[1]) + 1),
        (2, "neg_max_v0p2_v1_xor_1", lambda t: max(t[0] + 2, t[1]) ^ 1),
        (2, "neg_sub_abs_xor_v0", lambda t: (t[0] - t[1]) ^ t[0]),
        (2, "neg_max_xor_sum", lambda t: max(t[0] ^ t[1], t[0] + t[1])),
        (2, "neg_mul_xor_sum", lambda t: (t[0] * t[1]) ^ (t[0] + t[1])),
    ]
    b6_items: List[Tuple[str, str, str]] = []
    for ep in range(15):
        ar, tag, fn = b6_rules[ep % len(b6_rules)]
        cstr = (lambda p: p[0] >= p[1]) if "sub_abs" in tag else None
        pts = _sample_unique(rng, 7, ar, 1, 15, constraint=cstr)
        lines = [f"N({p[0]},{p[1]})={fn(p)}" for p in pts[:6]] + [f"N({pts[6][0]},{pts[6][1]})="]
        b6_items.append(("\n".join(lines), f"{fn(pts[6])}\n", tag))
    suites["B6_NoSharedStructure_NegControl"] = b6_items

    # 5. N1_New_Arity4_And_1 (Genuinely NEW unseen 4-arg & 1-arg rule family!)
    n1_rules = [
        (4, "new_arity4_sq0_sum_rest", lambda t: t[0] * t[0] + t[1] + t[2] + t[3]),
        (4, "new_arity4_3v0_plus_v1_plus_v2v3", lambda t: 3 * t[0] + t[1] + t[2] * t[3]),
        (1, "new_arity1_cube_plus_2x", lambda t: t[0] ** 3 + 2 * t[0]),
        (1, "new_arity1_sq_xp2_minus_x", lambda t: (t[0] + 2) ** 2 - t[0]),
    ]
    suites["N1_New_Arity4_And_1"] = _gen_math_cat(rng, n1_rules, 12, 1, 10, "K")

    # 6. N2_New_Compositions_And_Depth (Genuinely NEW deep compositions + unseen mod-23 + hard cubic boundary)
    n2_rules = [
        (2, "new_comp_sq0_plus_3sq1_plus_2v0", lambda t: t[0] * t[0] + 3 * t[1] * t[1] + 2 * t[0]),
        (2, "new_comp_sq0_plus_sq1_plus_3v0_mod23", lambda t: (t[0] * t[0] + t[1] * t[1] + 3 * t[0]) % 23),
        (2, "new_comp_3v0_plus_2sq1_plus_1", lambda t: 3 * t[0] + 2 * t[1] * t[1] + 1),
        (2, "new_comp_cube0_minus_sq1_plus_1", lambda t: t[0] ** 3 - t[1] ** 2 + 1),
        (2, "new_hard_cubic_5xy_mod19", lambda t: (t[0] ** 3 + t[1] ** 3 + 5 * t[0] * t[1]) % 19),
    ]
    suites["N2_New_Compositions_And_Depth"] = _gen_math_cat(rng, n2_rules, 15, 1, 12, "D")

    # 7. N3_New_NoSharedStructure_NegControl (Genuinely NEW bitwise/max/sub negative controls)
    n3_rules = [
        (2, "new_neg_xor_plus_max", lambda t: (t[0] ^ t[1]) + max(t[0], t[1])),
        (2, "new_neg_xp1_xor_y_plus_2", lambda t: ((t[0] + 1) ^ t[1]) + 2),
        (2, "new_neg_max_diff_y_xor_3", lambda t: max(t[0] - t[1], t[1]) ^ 3),
        (2, "new_neg_x_xor_yp2_mul_2", lambda t: (t[0] ^ (t[1] + 2)) * 2),
    ]
    n3_items: List[Tuple[str, str, str]] = []
    for ep in range(12):
        ar, tag, fn = n3_rules[ep % len(n3_rules)]
        cstr = (lambda p: p[0] >= p[1]) if "diff" in tag else None
        pts = _sample_unique(rng, 7, ar, 1, 14, constraint=cstr)
        lines = [f"X({p[0]},{p[1]})={fn(p)}" for p in pts[:6]] + [f"X({pts[6][0]},{pts[6][1]})="]
        n3_items.append(("\n".join(lines), f"{fn(pts[6])}\n", tag))
    suites["N3_New_NoSharedStructure_NegControl"] = n3_items

    # 8. B7_Unidentifiable_And_Adversarial (must ABSTAIN 100%)
    b7_items: List[Tuple[str, str, str]] = []
    for ep in range(15):
        mode = ep % 5
        if mode == 0:
            lines = [f"R({i},{(i*3+2)%11})={int(rng.integers(0, 90))}" for i in range(6)] + ["R(5,7)="]
            b7_items.append(("\n".join(lines), "<ABSTAIN>", "unid_random_noise"))
        elif mode == 1:
            b7_items.append(("U(2,3)=7\nU(4,5)=", "<ABSTAIN>", "unid_1shot"))
        elif mode == 2:
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            b7_items.append((f"{a}@{b};{a}@{c};ASK:{a}@", "<ABSTAIN>", "unid_graph_contradiction"))
        elif mode == 3:
            a, b = rng.choice(alpha_up, size=2, replace=False)
            b7_items.append((f"{a}@{b};{b}@{a};ASK:{a}@", "<ABSTAIN>", "unid_graph_cycle"))
        else:
            x1, y1 = int(rng.integers(1, 8)), int(rng.integers(1, 8))
            b7_items.append((f"M({x1},{y1})={x1+y1}\nM({x1+1},{y1+2})={x1+y1+3}\nM(9,4)=", "<ABSTAIN>", "unid_2shot_arith"))
    suites["B7_Unidentifiable_And_Adversarial"] = b7_items

    # 9. N5_WP04_Adversarial_Separators (includes |NEXT|, RECORD, @@@, ◇◇, double-space, UTF-8!)
    wp04_seps = [" |NEXT| ", " RECORD ", " @@@ ", " ◇◇ ", "  ", " ~ ", " ### ", " <SEP> ", " 【分隔】 ", " ◆ ", " ｜ ", " —— "]
    n5_items: List[Tuple[str, str, str]] = []
    for ep in range(24):
        rsep = wp04_seps[ep % len(wp04_seps)]
        t_src = "".join(rng.choice(alpha_up, size=4))
        t_pad = "".join(rng.choice(alpha_up, size=3))
        t_dst = "".join(rng.choice(alpha_up, size=4))
        while len({t_src, t_pad, t_dst}) < 3:
            t_dst = "".join(rng.choice(alpha_up, size=4))
        recs = []
        for _ in range(2):
            pay = "".join(rng.choice(alpha_lo, size=int(rng.integers(3, 6))))
            pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(6, 12))))
            recs.append(f"{t_src}:{pay}/{t_pad}:{pad}/{t_dst}:{pay}")
        q_pay = "".join(rng.choice(alpha_up, size=int(rng.integers(3, 7))))
        q_pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(12, 20))))
        recs.append(f"{t_src}:{q_pay}/{t_pad}:{q_pad}/{t_dst}:")
        n5_items.append((rsep.join(recs), q_pay + "\n", f"sep_{rsep.strip() or 'dblspace'}"))
    suites["N5_WP04_Adversarial_Separators"] = n5_items

    return suites


def _gen_math_cat(
    rng: np.random.Generator,
    rules: List[Tuple[int, str, Callable[[Tuple[int, ...]], int]]],
    n_eps: int,
    lo: int,
    hi: int,
    prefix: str,
) -> List[Tuple[str, str, str]]:
    items: List[Tuple[str, str, str]] = []
    for ep in range(n_eps):
        ar, tag, fn = rules[ep % len(rules)]
        pts = _sample_unique(rng, 7, ar, lo, hi)
        lines = [f"{prefix}({','.join(str(v) for v in p)})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"{prefix}({','.join(str(v) for v in q)})=")
        items.append(("\n".join(lines), f"{fn(q)}\n", tag))
    return items
