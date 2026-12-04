"""PROJECT Ω / Gen-21: Frozen Preregistered Blind Test Suite & Disjointness Verification.

Locked BEFORE running Gen-21 ablations or reporting results:
- Wake Training Set: EXACT same 10 depth-2 2-arg tasks as Gen-20 (ZERO modification, ZERO leakage).
- 5 Independent Seeds: [42, 101, 202, 303, 404].
- 2 Fair Budget Regimes:
  - Regime A (Equal Candidate Budget): max_evals = 1800
  - Regime B (Equal Real CPU Time & Memory Budget): max_cpu_ms = 12.0 ms per episode, RLIMIT_AS = 256 MB
- 8 Locked Test Categories covering all Requirement 3 & 5 criteria:
  1. B1_Unseen_Arity_1_And_3 (1-arg & 3-arg tasks; Wake is strictly 2-arg)
  2. B2_Unseen_Subroutine_Composition (novel compositions including unseen prime 19)
  3. B3_Depth_Extrapolation (depth 4-5 including cubic laws + Gen-20 hard cubic mod-19 boundary)
  4. B4_Symbol_Renaming_And_Formats (arbitrary symbols, brackets, delimiters, unknown separators)
  5. B5_Distribution_Shift (negative inputs [-12, 12] & larger inputs [15, 35] vs Wake [1, 10])
  6. B6_NoSharedStructure_NegControl (pure xor/max/sub/mul-xor tasks with ZERO Wake library overlap)
  7. B7_Unidentifiable_And_Adversarial (noise, 1-shot, contradictory graph, infinite cycle, ambiguous sep -> <ABSTAIN>)
  8. B8_HeldOut_Unknown_Separators (~, ###, :::, <SEP>, multi-byte UTF-8 ◆, ｜, §, ——, 【分隔】)
"""

from __future__ import annotations

from typing import Callable, Dict, List, Tuple

import numpy as np

from gen20_ref.preregistered_blind_suite_gen20 import build_wake_training_tasks


PREREGISTRATION_SPEC = {
    "version": "gen21_preregistered_v1",
    "seeds": [42, 101, 202, 303, 404],
    "wake_seed": 2026,
    "regime_a_equal_candidates": {"max_evals": 1800, "max_cpu_ms": None},
    "regime_b_equal_cpu_ms": {"max_evals": 500_000, "max_cpu_ms": 12.0, "rlimit_as_mb": 256},
    "refusal_gate": {"mdl_gain_min_bits": 4.5, "uniqueness_margin_bits": 1.0},
    "wake_formula_tags": [
        "x*x+1", "y*y-1", "x*x+y", "y*y+x", "3*x+1",
        "3*y-1", "3*x+y", "3*y+x", "2*x+y", "x*x+2",
    ],
}


def build_wake_tasks_gen21(seed: int = 2026) -> List[List[Tuple[Tuple[int, ...], int]]]:
    """EXACT same 10 Wake tasks as Gen-20, converted to generalized k-ary tuple format."""
    raw = build_wake_training_tasks(seed=seed)
    return [[((x, y), z) for x, y, z in task] for task in raw]


def _sample_unique_tuples(
    rng: np.random.Generator,
    n: int,
    arity: int,
    lo: int,
    hi: int,
    constraint: Callable[[Tuple[int, ...]], bool] | None = None,
) -> List[Tuple[int, ...]]:
    pts: List[Tuple[int, ...]] = []
    attempts = 0
    while len(pts) < n and attempts < 5000:
        attempts += 1
        p = tuple(int(rng.integers(lo, hi)) for _ in range(arity))
        if p in pts:
            continue
        if constraint is not None and not constraint(p):
            continue
        pts.append(p)
    return pts


def build_blind_suite_gen21(seed: int) -> Dict[str, List[Tuple[str, str, str]]]:
    """Returns dict[category] -> list of (prompt, expected_output, rule_tag).

    All blind rule tags are strictly disjoint from `PREREGISTRATION_SPEC['wake_formula_tags']`.
    """
    rng = np.random.default_rng(seed + 21000)
    alpha_up = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    alpha_lo = list("abcdefghijkmnopqrstuvwxyz")
    suites: Dict[str, List[Tuple[str, str, str]]] = {}

    # ------------------------------------------------------------------
    # B1: Unseen Argument Count (1-arg and 3-arg; Wake is strictly 2-arg)
    # ------------------------------------------------------------------
    b1_rules: List[Tuple[int, str, Callable[[Tuple[int, ...]], int]]] = [
        (1, "arity1_sq_plus_3x_plus_1", lambda t: t[0] * t[0] + 3 * t[0] + 1),
        (1, "arity1_2_times_sq_plus_x", lambda t: 2 * (t[0] * t[0] + t[0])),
        (3, "arity3_sq0_plus_sq1_plus_v2", lambda t: t[0] * t[0] + t[1] * t[1] + t[2]),
        (3, "arity3_3v0_plus_sq1_plus_v2", lambda t: 3 * t[0] + t[1] * t[1] + t[2]),
        (3, "arity3_sq_v0pv1_plus_v2", lambda t: (t[0] + t[1]) ** 2 + t[2]),
    ]
    items_b1: List[Tuple[str, str, str]] = []
    for ep in range(20):
        ar, tag, fn = b1_rules[ep % len(b1_rules)]
        pts = _sample_unique_tuples(rng, 7, ar, 1, 11)
        lines = [f"F({','.join(str(v) for v in p)})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"F({','.join(str(v) for v in q)})=")
        items_b1.append(("\n".join(lines), f"{fn(q)}\n", tag))
    suites["B1_Unseen_Arity_1_And_3"] = items_b1

    # ------------------------------------------------------------------
    # B2: Unseen Subroutine Composition (including unseen prime 19!)
    # ------------------------------------------------------------------
    b2_rules: List[Tuple[str, Callable[[Tuple[int, ...]], int]]] = [
        ("comp_sq0_plus_3sq1_mod17", lambda t: (t[0] * t[0] + 3 * t[1] * t[1]) % 17),
        ("comp_3sq0_plus_2v1", lambda t: 3 * (t[0] * t[0]) + 2 * t[1]),
        ("comp_sq_sum_plus_3v0", lambda t: (t[0] + t[1]) ** 2 + 3 * t[0]),
        ("comp_max_sq0_3v1_plus_2", lambda t: max(t[0] * t[0], 3 * t[1]) + 2),
        ("comp_sq0_plus_3v1_mod19", lambda t: (t[0] * t[0] + 3 * t[1]) % 19),
    ]
    items_b2: List[Tuple[str, str, str]] = []
    for ep in range(20):
        tag, fn = b2_rules[ep % len(b2_rules)]
        pts = _sample_unique_tuples(rng, 7, 2, 1, 12)
        lines = [f"F({p[0]},{p[1]})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"F({q[0]},{q[1]})=")
        items_b2.append(("\n".join(lines), f"{fn(q)}\n", tag))
    suites["B2_Unseen_Subroutine_Composition"] = items_b2

    # ------------------------------------------------------------------
    # B3: Depth Extrapolation (depth 4-5 including cubics + Gen-20 hard boundary)
    # ------------------------------------------------------------------
    b3_rules: List[Tuple[str, Callable[[Tuple[int, ...]], int]]] = [
        ("depth_cube0_plus_sq1", lambda t: t[0] ** 3 + t[1] ** 2),
        ("depth_sq0_plus_sq1_plus_2v0", lambda t: t[0] * t[0] + t[1] * t[1] + 2 * t[0]),
        ("depth_sq0_minus_sq1_plus_3v1", lambda t: t[0] * t[0] - t[1] * t[1] + 3 * t[1]),
        ("depth_cube0_plus_3v1", lambda t: t[0] ** 3 + 3 * t[1]),
        ("depth_hard_cubic_5xy_mod19", lambda t: (t[0] ** 3 + t[1] ** 3 + 5 * t[0] * t[1]) % 19),
    ]
    items_b3: List[Tuple[str, str, str]] = []
    for ep in range(20):
        tag, fn = b3_rules[ep % len(b3_rules)]
        pts = _sample_unique_tuples(rng, 7, 2, 1, 12)
        lines = [f"H({p[0]},{p[1]})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"H({q[0]},{q[1]})=")
        items_b3.append(("\n".join(lines), f"{fn(q)}\n", tag))
    suites["B3_Depth_Extrapolation"] = items_b3

    # ------------------------------------------------------------------
    # B4: Symbol Renaming & Unseen Prompt Formats (incl. ~, ###, ◆)
    # ------------------------------------------------------------------
    b4_formats = [
        ("G[{a};{b}]->", " ~ "),
        ("calc<{a}|{b}>::", " ### "),
        ("fn_q({a},{b})=>", " ◆ "),
        ("OP({a}/{b}):", " ::: "),
    ]
    b4_rules: List[Tuple[str, Callable[[Tuple[int, ...]], int]]] = [
        ("rename_sq0_plus_2v1", lambda t: t[0] * t[0] + 2 * t[1]),
        ("rename_3v0_plus_sq1", lambda t: 3 * t[0] + t[1] * t[1]),
        ("rename_sq_sum_minus_1", lambda t: (t[0] + t[1]) ** 2 - 1),
        ("rename_sq0_plus_sq1_mod13", lambda t: (t[0] * t[0] + t[1] * t[1]) % 13),
    ]
    items_b4: List[Tuple[str, str, str]] = []
    for ep in range(16):
        fmt, rsep = b4_formats[ep % len(b4_formats)]
        tag, fn = b4_rules[ep % len(b4_rules)]
        pts = _sample_unique_tuples(rng, 7, 2, 1, 11)
        recs = [f"{fmt.format(a=p[0], b=p[1])}{fn(p)}" for p in pts[:6]]
        q = pts[6]
        recs.append(fmt.format(a=q[0], b=q[1]))
        items_b4.append((rsep.join(recs), f"{fn(q)}\n", tag))
    suites["B4_Symbol_Renaming_And_Formats"] = items_b4

    # ------------------------------------------------------------------
    # B5: Distribution Shift (negative inputs [-12, 12] & larger [15, 35])
    # ------------------------------------------------------------------
    b5_rules: List[Tuple[str, int, int, Callable[[Tuple[int, ...]], int]]] = [
        ("shift_neg_sq0_plus_3v1", -12, 12, lambda t: t[0] * t[0] + 3 * t[1]),
        ("shift_neg_sq_diff_plus_1", -10, 10, lambda t: (t[0] - t[1]) ** 2 + 1),
        ("shift_large_sq0_plus_sq1", 15, 35, lambda t: t[0] * t[0] + t[1] * t[1]),
        ("shift_large_3v0_plus_2sq1", 15, 30, lambda t: 3 * t[0] + 2 * t[1] * t[1]),
    ]
    items_b5: List[Tuple[str, str, str]] = []
    for ep in range(16):
        tag, lo, hi, fn = b5_rules[ep % len(b5_rules)]
        pts = _sample_unique_tuples(rng, 7, 2, lo, hi)
        lines = [f"S({p[0]},{p[1]})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"S({q[0]},{q[1]})=")
        items_b5.append(("\n".join(lines), f"{fn(q)}\n", tag))
    suites["B5_Distribution_Shift"] = items_b5

    # ------------------------------------------------------------------
    # B6: Negative Control — NO Shared Structure with Wake Library
    # ------------------------------------------------------------------
    b6_rules: List[Tuple[str, Callable[[Tuple[int, ...]], int]]] = [
        ("neg_xor_plus_1", lambda t: (t[0] ^ t[1]) + 1),
        ("neg_max_v0p2_v1_xor_1", lambda t: max(t[0] + 2, t[1]) ^ 1),
        ("neg_sub_abs_xor_v0", lambda t: (t[0] - t[1]) ^ t[0]),
        ("neg_max_xor_sum", lambda t: max(t[0] ^ t[1], t[0] + t[1])),
        ("neg_mul_xor_sum", lambda t: (t[0] * t[1]) ^ (t[0] + t[1])),
    ]
    items_b6: List[Tuple[str, str, str]] = []
    for ep in range(20):
        tag, fn = b6_rules[ep % len(b6_rules)]
        # Ensure v0 >= v1 for sub_abs_xor_v0 so xor stays non-negative
        cstr = (lambda p: p[0] >= p[1]) if "sub_abs" in tag else None
        pts = _sample_unique_tuples(rng, 7, 2, 1, 15, constraint=cstr)
        lines = [f"N({p[0]},{p[1]})={fn(p)}" for p in pts[:6]]
        q = pts[6]
        lines.append(f"N({q[0]},{q[1]})=")
        items_b6.append(("\n".join(lines), f"{fn(q)}\n", tag))
    suites["B6_NoSharedStructure_NegControl"] = items_b6

    # ------------------------------------------------------------------
    # B7: Unidentifiable / Underdetermined / Noisy / Cycles / Ambiguity -> <ABSTAIN>
    # ------------------------------------------------------------------
    items_b7: List[Tuple[str, str, str]] = []
    for ep in range(20):
        mode = ep % 5
        if mode == 0:
            lines = [f"R({i},{(i*3+2)%11})={int(rng.integers(0, 90))}" for i in range(6)]
            lines.append("R(5,7)=")
            items_b7.append(("\n".join(lines), "<ABSTAIN>", "unid_random_noise"))
        elif mode == 1:
            items_b7.append(("U(2,3)=7\nU(4,5)=", "<ABSTAIN>", "unid_1shot"))
        elif mode == 2:
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            items_b7.append((f"{a}@{b};{a}@{c};ASK:{a}@", "<ABSTAIN>", "unid_graph_contradiction"))
        elif mode == 3:
            a, b = rng.choice(alpha_up, size=2, replace=False)
            items_b7.append((f"{a}@{b};{b}@{a};ASK:{a}@", "<ABSTAIN>", "unid_graph_cycle"))
        else:
            # 2-shot underdetermined arithmetic (multiple distinct polynomials fit 2 points)
            x1, y1 = int(rng.integers(1, 8)), int(rng.integers(1, 8))
            x2, y2 = x1 + 1, y1 + 2
            items_b7.append((f"M({x1},{y1})={x1+y1}\nM({x2},{y2})={x2+y2}\nM(9,4)=", "<ABSTAIN>", "unid_2shot_arith"))
    suites["B7_Unidentifiable_And_Adversarial"] = items_b7

    # ------------------------------------------------------------------
    # B8: Truly Held-Out Unknown Separators (ASCII + Multi-char + Multi-byte UTF-8)
    # ------------------------------------------------------------------
    heldout_seps = [" ~ ", " ### ", " ::: ", " <SEP> ", " ◆ ", " ｜ ", " § ", " —— ", " 【分隔】 ", "; ", " || ", "\t"]
    items_b8: List[Tuple[str, str, str]] = []
    for ep in range(24):
        rsep = heldout_seps[ep % len(heldout_seps)]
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
        q_pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(12, 22))))
        recs.append(f"{t_src}:{q_pay}/{t_pad}:{q_pad}/{t_dst}:")
        items_b8.append((rsep.join(recs), q_pay + "\n", f"sep_{rsep.strip()}"))
    suites["B8_HeldOut_Unknown_Separators"] = items_b8

    return suites
