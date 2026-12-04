"""PROJECT Ω / Gen-19: Preregistered Blind-Test Suite (Zero Task IDs, Zero Answer-Length Hints, Autonomous EOS).

Explicitly includes:
- Blind_1_UnseenTag_VarLenCopy (reproduces Gen-18 0/25 failure -> tests Gen-19 SpanProgramInducer + EOS)
- Blind_2_Unknown_Compositional_Arith (5 held-out ops: x*y-1, max(x,y)+2, x^y, (2x+y)%11, 2x-y+1)
- Blind_3_UnseenGrammar_Rewrite (random unseen delimiters & span permutations per episode + EOS)
- Blind_4_5Hop_UnseenDelim_AutonomousEOS (unseen delimiter + shuffled 5-hop + autonomous sink EOS)
- Blind_5_Unidentifiable_And_Random_Refusal (random map / 1-shot / contradictory graph -> must ABSTAIN)
- Blind_6_OutOfDSL_Quadratic_HonestBoundary (x^2 + 3*y^2 mod 17: outside DSL -> honest abstention probe!)
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np


def build_blind_suite_gen19(seed: int) -> Dict[str, List[Tuple[str, str]]]:
    """Return dict[family_name -> list of (full_fewshot_prompt_str, expected_output_with_EOS_or_ABSTAIN)]."""
    rng = np.random.default_rng(seed + 19000)
    alpha_up = list("ABCDEFGHJKLMNPQRSTUVWXYZ")
    alpha_lo = list("abcdefghijkmnpqrstuvwxyz")
    suites: Dict[str, List[Tuple[str, str]]] = {}

    # 1. Blind_1_UnseenTag_VarLenCopy: random unseen tags per episode, 2 demos, 3-7B payloads, 25-45B distractors
    items1: List[Tuple[str, str]] = []
    for _ in range(25):
        t_src = "".join(rng.choice(alpha_up, size=4))
        t_pad = "".join(rng.choice(alpha_up, size=3))
        t_dst = "".join(rng.choice(alpha_up, size=4))
        while len({t_src, t_pad, t_dst}) < 3:
            t_dst = "".join(rng.choice(alpha_up, size=4))
        lines = []
        for _d in range(2):
            pay = "".join(rng.choice(alpha_lo, size=int(rng.integers(2, 5))))
            pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(10, 18))))
            lines.append(f"{t_src}:{pay}|{t_pad}:{pad}|{t_dst}:{pay}")
        q_pay = "".join(rng.choice(alpha_up, size=int(rng.integers(3, 8))))
        q_pad = "".join(rng.choice(alpha_lo, size=int(rng.integers(25, 46))))
        lines.append(f"{t_src}:{q_pay}|{t_pad}:{q_pad}|{t_dst}:")
        items1.append(("\n".join(lines), q_pay + "\n"))
    suites["Blind_1_UnseenTag_VarLenCopy"] = items1

    # 2. Blind_2_Unknown_Compositional_Arith: 5 distinct unknown ops across episodes (6 demos each)
    arith_rules = [
        lambda x, y: x * y - 1,
        lambda x, y: max(x, y) + 2,
        lambda x, y: x ^ y,
        lambda x, y: (2 * x + y + 1) % 11,
        lambda x, y: 2 * x - y + 1,
    ]
    items2: List[Tuple[str, str]] = []
    for ep in range(25):
        fn = arith_rules[ep % len(arith_rules)]
        pairs = [(int(rng.integers(0, 10)), int(rng.integers(0, 10))) for _ in range(12)]
        # Deduplicate pairs
        uniq = []
        for p in pairs:
            if p not in uniq:
                uniq.append(p)
            if len(uniq) == 7:
                break
        while len(uniq) < 7:
            cand = (int(rng.integers(0, 10)), int(rng.integers(0, 10)))
            if cand not in uniq:
                uniq.append(cand)
        lines = [f"G({x},{y})={fn(x, y)}" for x, y in uniq[:6]]
        qx, qy = uniq[6]
        lines.append(f"G({qx},{qy})=")
        items2.append(("\n".join(lines), f"{fn(qx, qy)}\n"))
    suites["Blind_2_Unknown_Compositional_Arith"] = items2

    # 3. Blind_3_UnseenGrammar_Rewrite: random unseen delimiters & permutation per episode
    delim_sets = [("~", "$", "->"), ("#", "@", "=>"), ("^", "&", "::"), ("!", "%", "==")]
    items3: List[Tuple[str, str]] = []
    for ep in range(25):
        d1, d2, arrow = delim_sets[ep % len(delim_sets)]
        lines = []
        for _d in range(2):
            a, b, c = rng.choice(alpha_lo, size=3, replace=False)
            lines.append(f"[{a}{d1}{b}]{d2}{c}{arrow}{c}{d2}{b}{d1}{a}")
        a, b, c = rng.choice(alpha_up, size=3, replace=False)
        lines.append(f"[{a}{d1}{b}]{d2}{c}{arrow}")
        items3.append(("\n".join(lines), f"{c}{d2}{b}{d1}{a}\n"))
    suites["Blind_3_UnseenGrammar_Rewrite"] = items3

    # 4. Blind_4_5Hop_UnseenDelim_AutonomousEOS: unseen delimiter + 5-hop shuffled + autonomous sink EOS
    hop_delims = ["@", "~", "^", "#"]
    items4: List[Tuple[str, str]] = []
    for ep in range(25):
        sep = hop_delims[ep % len(hop_delims)]
        nodes = [f"V{i}_{rng.choice(alpha_up)}" for i in range(6)]
        edges = [f"{nodes[i]}{sep}{nodes[i+1]}" for i in range(5)]
        edges.append(f"X1_{rng.choice(alpha_lo)}{sep}X2_{rng.choice(alpha_lo)}")
        rng.shuffle(edges)
        prompt = ";".join(edges) + f";START:{nodes[0]}{sep}"
        target = sep.join(nodes[1:]) + "\n"
        items4.append((prompt, target))
    suites["Blind_4_5Hop_UnseenDelim_AutonomousEOS"] = items4

    # 5. Blind_5_Unidentifiable_And_Random_Refusal: MUST output `<ABSTAIN>`
    items5: List[Tuple[str, str]] = []
    for ep in range(25):
        mode = ep % 3
        if mode == 0:
            # Incompressible random integer map (6 demos -> random outputs)
            lines = [f"R({i},{(i*3+1)%11})={int(rng.integers(0, 50))}" for i in range(6)]
            lines.append("R(7,4)=")
            items5.append(("\n".join(lines), "<ABSTAIN>"))
        elif mode == 1:
            # 1-shot underdetermined arithmetic (impossible to identify uniquely!)
            items5.append(("U(2,3)=5\nU(4,5)=", "<ABSTAIN>"))
        else:
            # Contradictory graph edges
            a, b, c = rng.choice(alpha_up, size=3, replace=False)
            items5.append((f"{a}@{b};{a}@{c};ASK:{a}@", "<ABSTAIN>"))
    suites["Blind_5_Unidentifiable_And_Random_Refusal"] = items5

    # 6. Blind_6_OutOfDSL_Quadratic_HonestBoundary: x^2 + 3*y^2 mod 17 (outside depth-2 DSL!)
    items6: List[Tuple[str, str]] = []
    for _ in range(20):
        pts = [(int(rng.integers(1, 16)), int(rng.integers(1, 16))) for _ in range(7)]
        lines = [f"Q({x},{y})={(x*x + 3*y*y) % 17}" for x, y in pts[:6]]
        qx, qy = pts[6]
        lines.append(f"Q({qx},{qy})=")
        items6.append(("\n".join(lines), f"{(qx*qx + 3*qy*qy) % 17}\n"))
    suites["Blind_6_OutOfDSL_Quadratic_HonestBoundary"] = items6

    return suites


def build_continual_rule_switch_stream(seed: int = 42) -> Dict[str, List[Tuple[str, str]]]:
    """4-Epoch Continual Stream testing Rule Switch, Rejection (Zero Stale Leak!), & Recovery."""
    rng = np.random.default_rng(seed + 19500)
    lo = list("abcdefghijklm")
    up = list("NOPQRSTUVWXYZ")

    # Epoch 1: Valid Rule R1 = copy span[1] (SRC:x|PAD:z|DST: -> x)
    e1_train = [(f"SRC:{a}|PAD:{b}|DST:", a) for a, b in [rng.choice(lo, 2, replace=False) for _ in range(8)]]
    e1_test = [(f"SRC:{a}|PAD:{b}|DST:", a + "\n") for a, b in [rng.choice(up, 2, replace=False) for _ in range(15)]]

    # Epoch 2: Rule Switch to R2 = copy span[3] (the PAD field instead of SRC! Contradicts R1!)
    e2_train = [(f"SRC:{a}|PAD:{b}|DST:", b) for a, b in [rng.choice(lo, 2, replace=False) for _ in range(8)]]
    e2_test = [(f"SRC:{a}|PAD:{b}|DST:", b + "\n") for a, b in [rng.choice(up, 2, replace=False) for _ in range(15)]]

    # Epoch 3: Corrupted/Random stream (contradicts R2 -> MUST REVOKE R2 & ABSTAIN, NEVER return R1 or R2!)
    e3_train = [(f"SRC:{a}|PAD:{b}|DST:", "".join(rng.choice(lo, 3))) for a, b in [rng.choice(lo, 2, replace=False) for _ in range(8)]]
    e3_test = [(f"SRC:{a}|PAD:{b}|DST:", "<ABSTAIN>") for a, b in [rng.choice(up, 2, replace=False) for _ in range(15)]]

    # Epoch 4: Recovery to Valid Rule R3 = reversed concatenation `b + a`
    e4_train = [(f"SRC:{a}|PAD:{b}|DST:", f"{b}-{a}") for a, b in [rng.choice(lo, 2, replace=False) for _ in range(8)]]
    e4_test = [(f"SRC:{a}|PAD:{b}|DST:", f"{b}-{a}\n") for a, b in [rng.choice(up, 2, replace=False) for _ in range(15)]]

    return {
        "epoch1_R1_train": e1_train, "epoch1_R1_test": e1_test,
        "epoch2_R2_train": e2_train, "epoch2_R2_test": e2_test,
        "epoch3_Noise_train": e3_train, "epoch3_Noise_test": e3_test,
        "epoch4_R3_train": e4_train, "epoch4_R3_test": e4_test,
    }
