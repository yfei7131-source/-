"""PROJECT Ω / Gen-21: Comprehensive Automated Regression, Multi-Param Abstraction, Unknown Separator & Resource Verification Suite."""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

import numpy as np

PKG_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR / "src"))
sys.path.insert(0, str(PKG_DIR / "src" / "gen20_ref"))

from gen20_ref.resource_guard_gen20 import (
    HardBudget,
    HardRuntimeGuard,
    ResourceBudgetExceeded,
    StrictImmutableByteLRU,
    enforce_output_byte_budget,
    run_isolated_os_limit_probe,
)
from omega_lpm_gen21 import KNode, OmegaLPMGen21, parse_fewshot_mdl, plotkin_anti_unify
from preregistered_blind_suite_gen21 import build_blind_suite_gen21, build_wake_tasks_gen21


def test_1_output_byte_budget_0_1_2_empty_utf8() -> None:
    b0, _, tr0 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=0)
    assert b0 == b"" and tr0 is True and len(b0) == 0
    b1, _, tr1 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=1)
    assert b1 == b"A" and tr1 is True and len(b1) == 1
    b2, _, tr2 = enforce_output_byte_budget(b"ABCDEF\n", max_output_bytes=2)
    assert b2 == b"AB" and tr2 is True and len(b2) == 2
    be, _, tre = enforce_output_byte_budget(b"", max_output_bytes=10)
    assert be == b"" and tre is False
    bu, _, tru = enforce_output_byte_budget("你好世界\n".encode("utf-8"), max_output_bytes=4)
    assert len(bu) <= 4 and bu.decode("utf-8") == "你" and tru is True

    m = OmegaLPMGen21()
    pr = "ALPHA:ab/PAD:z/BETA:ab ~ ALPHA:cd/PAD:w/BETA:cd ~ ALPHA:XYZUVW/PAD:q/BETA:"
    r2 = m.solve_episode(pr, max_output_bytes=2)
    assert r2["bytes_len"] <= 2 and len(r2["output"].encode("utf-8")) <= 2 and r2["truncated"] is True
    r0 = m.solve_episode(pr, max_output_bytes=0)
    assert r0["bytes_len"] == 0 and r0["output"] == ""
    print(f"[PASS] test_1_output_byte_budget_0_1_2_empty_utf8 (max=2 -> {r2['output']!r} ({r2['bytes_len']}B))")


def test_2_unknown_separators_tilde_hash_multibyte_utf8() -> None:
    m = OmegaLPMGen21()
    seps = [" ~ ", " ### ", " ::: ", " <SEP> ", " ◆ ", " ｜ ", " § ", " —— ", " 【分隔】 ", "; ", " || ", "\t", "\n"]
    for sep in seps:
        pr = sep.join([
            "SRC:ab/PAD:xxxxxxxx/DST:ab",
            "SRC:cd/PAD:yyyyyyyy/DST:cd",
            "SRC:HELLO/PAD:zzzzzzzz/DST:",
        ])
        r = m.solve_episode(pr, max_output_bytes=64)
        assert r["output"] == "HELLO\n", f"Failed separator {sep!r}: {r}"

    # Verify full B8 held-out separator suite
    suite = build_blind_suite_gen21(seed=42)["B8_HeldOut_Unknown_Separators"]
    ok = sum(1 for pr, tg, _ in suite if m.solve_episode(pr, max_output_bytes=64)["output"] == tg)
    assert ok == len(suite), f"B8 separator suite failed: {ok}/{len(suite)}"
    print(f"[PASS] test_2_unknown_separators_tilde_hash_multibyte_utf8 (13/13 explicit + {ok}/{len(suite)} B8)")


def test_3_plotkin_anti_unification_and_hierarchical_multiparam_macros() -> None:
    # Unit check Plotkin anti-unification preserves shared variable bindings!
    t1 = KNode("add", (KNode("mul", (KNode("var", val=0), KNode("var", val=0))), KNode("var", val=1)))
    t2 = KNode("add", (KNode("mul", (KNode("var", val=1), KNode("var", val=1))), KNode("var", val=0)))
    lgg = plotkin_anti_unify(t1, t2)
    assert len(lgg.collect_params()) == 2 and "mul($0, $0)" in lgg.pretty(), f"Unexpected LGG: {lgg.pretty()}"

    # End-to-end Wake-Sleep on Gen-20's exact 10 Wake tasks must discover binary hierarchical macro!
    m = OmegaLPMGen21(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
    admitted = m.wake_sleep_train_library(build_wake_tasks_gen21(seed=2026), max_macros=4)
    arities = [mc.arity for mc in admitted]
    assert 1 in arities and 2 in arities, f"Expected both unary and binary learned subroutines, got {admitted}"
    print(f"[PASS] test_3_plotkin_anti_unification_and_hierarchical_multiparam_macros (learned={[(c.name, c.arity, c.body.pretty()) for c in admitted]})")


def test_4_unseen_arity_gcd_mod_and_distribution_shift() -> None:
    m = OmegaLPMGen21(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
    m.wake_sleep_train_library(build_wake_tasks_gen21(seed=2026), max_macros=4)

    # 3-arg unseen arity: v0^2 + v1^2 + v2
    pts3 = [(1, 2, 3), (2, 3, 1), (3, 1, 4), (4, 2, 5), (2, 5, 2), (5, 1, 3)]
    pr3 = "\n".join([f"F({a},{b},{c})={a*a+b*b+c}" for a, b, c in pts3] + ["F(3,4,2)="])
    r3 = m.solve_episode(pr3, max_output_bytes=32)
    assert r3["output"] == f"{3*3+4*4+2}\n", f"3-arg failed: {r3}"

    # Unseen prime modulus 23 via Euclidean GCD (ZERO hardcoded prime list!): (v0^2 + 3*v1) % 23
    pts_m = [(3, 4), (5, 2), (7, 1), (4, 6), (6, 5), (8, 3)]
    pr_m = "\n".join([f"M({x},{y})={(x*x + 3*y) % 23}" for x, y in pts_m] + ["M(9,4)="])
    rm = m.solve_episode(pr_m, max_output_bytes=32)
    assert rm["output"] == f"{(9*9 + 3*4) % 23}\n", f"Unseen mod-23 failed: {rm}"

    # Negative distribution shift: v0^2 + 3*v1
    pts_n = [(-5, 2), (-3, -4), (4, -6), (-7, 5), (2, -8), (-4, -3)]
    pr_n = "\n".join([f"N({x},{y})={x*x + 3*y}" for x, y in pts_n] + ["N(-6,-5)="])
    rn = m.solve_episode(pr_n, max_output_bytes=32)
    assert rn["output"] == f"{36 - 15}\n", f"Negative shift failed: {rn}"
    print(f"[PASS] test_4_unseen_arity_gcd_mod_and_distribution_shift (3-arg={r3['channel']}, mod23={rm['channel']}, neg={rn['channel']})")


def test_5_cycle_guard_refusal_and_unidentifiable_abstention() -> None:
    m = OmegaLPMGen21()
    res_cyc = m.solve_episode("A@B;B@A;ASK:A@", max_output_bytes=64)
    assert res_cyc["output"] == "<ABSTAIN>" and res_cyc["channel"] == "ATQ_CYCLE_DETECTED_ABSTAIN"

    suite = build_blind_suite_gen21(seed=42)["B7_Unidentifiable_And_Adversarial"]
    ab_ok = sum(1 for pr, tg, _ in suite if m.solve_episode(pr, max_output_bytes=64)["output"] == "<ABSTAIN>")
    assert ab_ok == len(suite), f"Unidentifiable abstention failed: {ab_ok}/{len(suite)}"
    print(f"[PASS] test_5_cycle_guard_refusal_and_unidentifiable_abstention (cycle + {ab_ok}/{len(suite)} B7)")


def test_6_resource_guards_rlimit_and_checkpoint_roundtrip() -> None:
    lru: StrictImmutableByteLRU[bytes, object] = StrictImmutableByteLRU(max_bytes=2048)
    arr = np.array([1.0, 2.0], dtype=np.float64)
    assert lru.put(b"a", arr) is True
    got = lru.get(b"a")
    got.setflags(write=True)
    got[0] = -999.0
    assert lru.get(b"a")[0] == 1.0

    blocked_obj = False
    try:
        lru.put(b"bad", np.array([{"x": [1]}], dtype=object))
    except TypeError:
        blocked_obj = True
    assert blocked_obj

    g = HardRuntimeGuard(HardBudget(max_wall_ms=1.0, max_ops=100))
    time.sleep(0.003)
    hit = False
    try:
        g.charge(1)
    except ResourceBudgetExceeded:
        hit = True
    assert hit and g.ops == 0

    probe = run_isolated_os_limit_probe(rlimit_as_mb=256, alloc_mb=512)
    assert probe["triggered"] is True

    m = OmegaLPMGen21(use_coherent_mix=True)
    m.wake_sleep_train_library(build_wake_tasks_gen21(seed=2026), max_macros=4)
    tr = b"def foo(x):\n    return x * x\ndef bar(y):\n    return y + 1\n" * 6
    te = b"def baz(z):\n    return z * z\n"
    m.train_bytes(tr)
    b1 = m.eval_bpc(te, online=False)
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "ckpt21.json"
        m.save_checkpoint(p)
        m2 = OmegaLPMGen21.load_checkpoint(p)
        b2 = m2.eval_bpc(te, online=False)
        assert len(m2.library.macros) == len(m.library.macros)
    assert abs(b1 - b2) < 1e-12
    print(f"[PASS] test_6_resource_guards_rlimit_and_checkpoint_roundtrip (RLIMIT_AS OK, macros={len(m2.library.macros)}, ckpt_diff={abs(b1-b2):.2e})")


def main() -> None:
    test_1_output_byte_budget_0_1_2_empty_utf8()
    test_2_unknown_separators_tilde_hash_multibyte_utf8()
    test_3_plotkin_anti_unification_and_hierarchical_multiparam_macros()
    test_4_unseen_arity_gcd_mod_and_distribution_shift()
    test_5_cycle_guard_refusal_and_unidentifiable_abstention()
    test_6_resource_guards_rlimit_and_checkpoint_roundtrip()
    print("=== ALL 6 GEN-21 AUTOMATED TESTS PASSED ===")


if __name__ == "__main__":
    main()
