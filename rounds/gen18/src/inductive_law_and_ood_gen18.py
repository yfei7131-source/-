"""PROJECT Ω / Gen-18: Independent OOD, Continual Learning, Ambiguity Refusal & Inductive Math Law Suite.

Explicitly separates:
- Pure Memory/Quotient generalization (`OOD_1`–`OOD_5`, `OOD_7`)
- Inductive Algebraic Rule Search (`OOD_6_Unknown_Math_Law_Mod11` + `OOD_6b_RandomMap_Refusal`)
- Continual Multi-Task Retention (`OOD_4_Continual_MultiTask`: measures catastrophic forgetting)
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import numpy as np


class MDLModularInductionChannel:
    """Explicit Inductive Hypothesis-Search Channel over F_p affine laws z = (a*x + b*y + c) mod p.

    Demonstrates the strict mathematical boundary between:
    - Byte-level Quotient Memory (which CANNOT induce latent modular arithmetic on unseen (x, y)), vs.
    - MDL-gated Algebraic Rule Search (which induces the exact law from 6+ examples and cleanly
      REFUSES incompressible random maps when MDL description length offers no compression!).
    """

    def __init__(self, candidate_primes: Tuple[int, ...] = (7, 11, 13)):
        self.candidate_primes = candidate_primes
        self.fitted_law: Optional[Tuple[int, int, int, int]] = None  # (p, a, b, c)
        self.mdl_gain_bits: float = 0.0
        self.status: str = "UNFITTED"

    @staticmethod
    def _solve_mod_p(samples: List[Tuple[int, int, int]], p: int) -> Optional[Tuple[int, int, int]]:
        """Exact Gaussian elimination over F_p for a*x + b*y + c = z (mod p)."""
        if len(samples) < 3:
            return None
        # Try triples until an invertible 3x3 system is found
        for i in range(min(len(samples), 12)):
            for j in range(i + 1, min(len(samples), 12)):
                for k in range(j + 1, min(len(samples), 12)):
                    x1, y1, z1 = samples[i]
                    x2, y2, z2 = samples[j]
                    x3, y3, z3 = samples[k]
                    det = (x1 * (y2 - y3) - y1 * (x2 - x3) + (x2 * y3 - x3 * y2)) % p
                    if det == 0:
                        continue
                    inv_det = pow(det, -1, p)
                    # Cramer's rule mod p
                    da = (z1 * (y2 - y3) - y1 * (z2 - z3) + (z2 * y3 - z3 * y2)) % p
                    db = (x1 * (z2 - z3) - z1 * (x2 - x3) + (x2 * z3 - x3 * z2)) % p
                    dc = (x1 * (y2 * z3 - y3 * z2) - y1 * (x2 * z3 - x3 * z2) + z1 * (x2 * y3 - x3 * y2)) % p
                    a = (da * inv_det) % p
                    b = (db * inv_det) % p
                    c = (dc * inv_det) % p
                    if all((a * x + b * y + c) % p == z for x, y, z in samples):
                        return (a, b, c)
        return None

    def fit(self, samples: List[Tuple[int, int, int]]) -> bool:
        """Fit via MDL gate: accept ONLY if hypothesis bits + 0 residual < null bits - 10 bits."""
        n = len(samples)
        if n < 6:
            self.status = "REFUSED_INSUFFICIENT_DATA"
            return False
        max_val = max(max(x, y, z) for x, y, z in samples)
        for p in self.candidate_primes:
            if max_val >= p:
                continue
            sol = self._solve_mod_p(samples, p)
            if sol is not None:
                null_bits = n * math.log2(p)
                hyp_bits = 3.0 * math.log2(p) + math.log2(len(self.candidate_primes))
                gain = null_bits - hyp_bits
                if gain >= 10.0:
                    self.fitted_law = (p, sol[0], sol[1], sol[2])
                    self.mdl_gain_bits = round(gain, 3)
                    self.status = "ACCEPTED_AFFINE_MOD_P"
                    return True
        self.fitted_law = None
        self.mdl_gain_bits = 0.0
        self.status = "REFUSED_NO_MDL_LAW"
        return False

    def predict(self, x: int, y: int) -> Optional[int]:
        if self.fitted_law is None:
            return None
        p, a, b, c = self.fitted_law
        return (a * x + b * y + c) % p


def build_independent_ood_suite_gen18(seed: int) -> Dict[str, Tuple[bytes, List[Tuple[bytes, bytes]]]]:
    """Preregistered Gen-18 independent OOD suite (ZERO hardcoded SRC/DST!)."""
    rng = np.random.default_rng(seed + 18000)
    tr_syms = list("abcdefghijklm")
    te_syms = list("NOPQRSTUVWXYZ")
    tasks: Dict[str, Tuple[bytes, List[Tuple[bytes, bytes]]]] = {}

    # OOD_1: Unseen delimiters `@` / `|` + multi-char keys
    tr, te = [], []
    for _ in range(40):
        s = rng.choice(tr_syms, size=6, replace=False)
        qi = int(rng.integers(0, 3))
        tr.append(f"{s[0]}={s[1]};{s[2]}={s[3]};{s[4]}={s[5]};Q:{s[2*qi]}={s[2*qi+1]}\n")
    for _ in range(25):
        ks = []
        while len(ks) < 3:
            cand = f"{rng.choice(te_syms)}{rng.integers(1,9)}"
            if cand not in ks:
                ks.append(cand)
        vs = [f"{rng.choice(te_syms)}{rng.integers(10,99)}" for _ in range(3)]
        qi = int(rng.integers(0, 3))
        te.append((f"{ks[0]}@{vs[0]}|{ks[1]}@{vs[1]}|{ks[2]}@{vs[2]}|ASK:{ks[qi]}@".encode(), vs[qi].encode()))
    tasks["OOD_1_UnseenDelim_MultiCharKV"] = ("".join(tr).encode(), te)

    # OOD_2: Length extrapolation (train 2-hop -> test 6-hop shuffled with distractors)
    tr, te = [], []
    for _ in range(40):
        a, b, c = rng.choice(tr_syms, size=3, replace=False)
        tr.append(f"{a}>{b};{b}>{c};GO:{a}>{b}>{c}\n")
    for _ in range(25):
        nodes = [f"N{i}_{rng.choice(te_syms)}" for i in range(7)]
        edges = [f"{nodes[i]}>{nodes[i+1]}" for i in range(6)]
        edges.append(f"D1_{rng.choice(te_syms)}>D2_{rng.choice(te_syms)}")
        edges.append(f"D3_{rng.choice(te_syms)}>D4_{rng.choice(te_syms)}")
        rng.shuffle(edges)
        te.append((";".join(edges).encode() + f";GO:{nodes[0]}>".encode(), ">".join(nodes[1:]).encode()))
    tasks["OOD_2_LengthExtrap_6Hop_Shuffled"] = ("".join(tr).encode(), te)

    # OOD_3: Long-distractor variable-length copy using NON-SRC/DST procedural anchor tags (`KEY:` / `VAL:`)!
    # Train: 2-3 byte payload + 12B noise; Test: 3-6 byte unseen payload + 40-60B noise!
    tr, te = [], []
    for _ in range(40):
        plen = int(rng.integers(2, 4))
        pay = "".join(rng.choice(tr_syms, size=plen))
        pad = "".join(rng.choice(tr_syms, size=12))
        tr.append(f"KEY:{pay}|JUNK:{pad}|OUT:{pay}\n")
    for _ in range(25):
        plen = int(rng.integers(3, 7))
        pay = "".join(rng.choice(te_syms, size=plen, replace=False))
        pad_len = int(rng.integers(40, 61))
        pad = "".join(rng.choice(te_syms, size=pad_len))
        te.append((f"KEY:{pay}|JUNK:{pad}|OUT:".encode(), pay.encode()))
    tasks["OOD_3_VarLen_Copy_LongDistractor"] = ("".join(tr).encode(), te)

    # OOD_5: Unknown procedural grammar rewrite `(a # b) & c => b & c # a`
    tr, te = [], []
    for _ in range(40):
        a, b, c = rng.choice(tr_syms, size=3, replace=False)
        tr.append(f"({a}#{b})&{c}=>{b}&{c}#{a}\n")
    for _ in range(25):
        a, b, c = rng.choice(te_syms, size=3, replace=False)
        te.append((f"({a}#{b})&{c}=>".encode(), f"{b}&{c}#{a}".encode()))
    tasks["OOD_5_Procedural_Rewrite"] = ("".join(tr).encode(), te)

    # OOD_7: Ambiguity / Missing-Key Refusal (expected: `<ABSTAIN>`)
    tr, te = [], []
    for _ in range(20):
        s = rng.choice(tr_syms, size=4, replace=False)
        tr.append(f"{s[0]}={s[1]};{s[2]}={s[3]};Q:{s[0]}={s[1]}\n")
    for i in range(20):
        s = rng.choice(te_syms, size=4, replace=False)
        if i % 2 == 0:
            # Contradictory edge for s[0]: s[0]=s[1] AND s[0]=s[2]!
            te.append((f"{s[0]}={s[1]};{s[0]}={s[2]};Q:{s[0]}=".encode(), b"<ABSTAIN>"))
        else:
            # Missing key s[3] never defined!
            te.append((f"{s[0]}={s[1]};Q:{s[3]}=".encode(), b"<ABSTAIN>"))
    tasks["OOD_7_Ambiguity_Refusal"] = ("".join(tr).encode(), te)

    return tasks


def build_math_induction_tasks(seed: int) -> Dict[str, object]:
    """OOD_6: Linear modular law (3x + 5y + 2) mod 11 on unseen pairs + Random Map Refusal."""
    rng = np.random.default_rng(seed + 18600)
    p = 11
    all_pairs = [(x, y) for x in range(p) for y in range(p)]
    rng.shuffle(all_pairs)
    tr_pairs = all_pairs[:25]
    te_pairs = all_pairs[25:55]

    law_tr = [(x, y, (3 * x + 5 * y + 2) % p) for x, y in tr_pairs]
    law_te = [(x, y, (3 * x + 5 * y + 2) % p) for x, y in te_pairs]

    rand_tr = [(x, y, int(rng.integers(0, p))) for x, y in tr_pairs]
    return {"affine_mod11_train": law_tr, "affine_mod11_test": law_te, "random_map_train": rand_tr}
