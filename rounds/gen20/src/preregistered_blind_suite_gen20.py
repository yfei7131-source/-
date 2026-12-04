"""PROJECT Ω / Gen-20: Locked Preregistered Wake-Sleep & Blind-Test Suite."""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np


def build_wake_training_tasks(seed: int = 2026) -> List[List[Tuple[int, int, int]]]:
    """Disjoint simple depth-2 Wake tasks (ZERO overlap with held-out blind deeper compositions!)."""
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
    tasks: List[List[Tuple[int, int, int]]] = []
    for fn in wake_fns:
        pts = []
        while len(pts) < 7:
            p = (int(rng.integers(1, 10)), int(rng.integers(1, 10)))
            if p not in pts:
                pts.append(p)
        tasks.append([(x, y, fn(x, y)) for x, y in pts])
    return tasks


def build_blind_suite_gen20(seed: int) -> Dict[str, List[Tuple[str, str]]]:
    """Locked blind-test suite across deeper unseen compositions, separator variations, refusal & hard boundary."""
    rng = np.random.default_rng(seed + 20000)
    alpha_up = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    alpha_lo = list("abcdefghijkmnpqrstuvwxyz")
    suites: Dict[str, List[Tuple[str, str]]] = {}

    # 1. Blind_Deep_Compositions (5 unseen deeper rules requiring depth-4 in B_0, depth-2 with learned Library L!)
    deep_rules = [
        lambda x, y: (x * x + 3 * y * y) % 17,     # Gen-19 B6 (NOT in B_0!)
        lambda x, y: (x * x + y * y) + 2 * x,      # Depth-4 composition
        lambda x, y: (x + y) * (x + y) - 1,        # sq(x+y) - 1
        lambda x, y: max(x * x, 3 * y) + 1,        # max(sq(x), tri(y)) + 1
        lambda x, y: (3 * x + y * y) % 13,         # (tri(x) + sq(y)) mod 13
    ]
    items_deep: List[Tuple[str, str]] = []
    for ep in range(25):
        fn = deep_rules[ep % len(deep_rules)]
        pts = []
        while len(pts) < 7:
            p = (int(rng.integers(1, 12)), int(rng.integers(1, 12)))
            if p not in pts:
                pts.append(p)
        lines = [f"F({x},{y})={fn(x, y)}" for x, y in pts[:6]]
        qx, qy = pts[6]
        lines.append(f"F({qx},{qy})=")
        items_deep.append(("\n".join(lines), f"{fn(qx, qy)}\n"))
    suites["Blind_1_Deep_Compositions"] = items_deep

    # 2. Blind_2_Separator_Variation_Copy (replaces '\n' with ';', '||', '\t' + unseen random tags!)
    seps = ["; ", " || ", "\t", "\n"]
    items_sep: List[Tuple[str, str]] = []
    for ep in range(25):
        rsep = seps[ep % len(seps)]
        t_src = "".join(rng.choice(alpha_up, size=4))
        t_pad = "".join(rng.choice(alpha_up, size=3))
        t_dst = "".join(rng.choice(alpha_up, size=4))
        while len({t_src, t_pad, t_dst}) < 3:
            t_dst = "".join(rng.choice(alpha_up, size=4))
        recs = []
        for _ in range(2):
            pay = "".join(rng.choice(alpha_lo, size=int(rng.integers(2, 5))))
            pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(8, 15))))
            recs.append(f"{t_src}:{pay}/{t_pad}:{pad}/{t_dst}:{pay}")
        q_pay = "".join(rng.choice(alpha_up, size=int(rng.integers(3, 7))))
        q_pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(18, 30))))
        recs.append(f"{t_src}:{q_pay}/{t_pad}:{q_pad}/{t_dst}:")
        items_sep.append((rsep.join(recs), q_pay + "\n"))
    suites["Blind_2_Separator_Variation_Copy"] = items_sep

    # 3. Blind_3_Refusal_Noise_And_Cycles (random maps + 1-shot + contradictory graph + INFINITE LOOP cycles!)
    items_ref: List[Tuple[str, str]] = []
    for ep in range(25):
        mode = ep % 4
        if mode == 0:
            lines = [f"R({i},{(i*3+2)%11})={int(rng.integers(0, 60))}" for i in range(6)]
            lines.append("R(5,7)=")
            items_ref.append(("\n".join(lines), "<ABSTAIN>"))
        elif mode == 1:
            items_ref.append(("U(2,3)=7\nU(4,5)=", "<ABSTAIN>"))
        elif mode == 2:
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            items_ref.append((f"{a}@{b};{a}@{c};ASK:{a}@", "<ABSTAIN>"))
        else:
            # Infinite loop cycle A@B;B@A;ASK:A@ -> must detect cycle & ABSTAIN!
            a, b = rng.choice(alpha_up, size=2, replace=False)
            items_ref.append((f"{a}@{b};{b}@{a};ASK:{a}@", "<ABSTAIN>"))
    suites["Blind_3_Refusal_Noise_And_Cycles"] = items_ref

    # 4. Blind_4_OutOfBasis_Cubic_Boundary: (x^3 + y^3 + 5*x*y) % 19 (honest failure/abstention boundary!)
    items_hard: List[Tuple[str, str]] = []
    for _ in range(20):
        pts = [(int(rng.integers(1, 15)), int(rng.integers(1, 15))) for _ in range(7)]
        lines = [f"H({x},{y})={(x**3 + y**3 + 5*x*y) % 19}" for x, y in pts[:6]]
        qx, qy = pts[6]
        lines.append(f"H({qx},{qy})=")
        items_hard.append(("\n".join(lines), f"{(qx**3 + qy**3 + 5*qx*qy) % 19}\n"))
    suites["Blind_4_OutOfBasis_Cubic_Boundary"] = items_hard

    return suites
