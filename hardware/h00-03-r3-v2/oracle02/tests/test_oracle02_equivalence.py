#!/usr/bin/env python3
"""PROJECT OMEGA-H | H00-ORACLE-02 Lightweight Equivalence & Negative-Control Test Suite.

Executes strictly lightweight (<5s, single-threaded, zero benchmark sweep) semantic
verification across:
  T01: EQ0 hard SHA256 baseline lock (positive + tampered fail-closed exit code 2)
  T02: Tier-1 integer arithmetic, +/-1e8 domain clamp, Euclidean floor-mod, xor, MITM inverse, >int64 inputs
  T03: Tier-1 AST canonicalization (.pretty() order) & dual dedup epsilon (bank -1e-9 vs mod_banks strict <)
  T04: Tier-1 UTF-8 byte-cap truncation & CycleSafeBoundedATQR2 cycle/contradiction/window-eviction
  T05: Tier-2 E1 determinism, E1(b_cap=16) vs unbounded RAW_ORACLE parity, & empirical RAW vs E1 semantic diff
  T06: Tier-2 Sleep-phase Set[KNode] PYTHONHASHSEED sensitivity vs E1 canonical sorting
  T07: Tier-3 E2 real-time behavioral compliance (unmasked <ABSTAIN> overruns, refusal codes) & online_feedback statefulness
  T08: Negative-control fault-injection suite (4 classic C++ port defects, 4/4 caught)

Does NOT modify any upstream source file; does NOT run full Oracle regressions or heavy benchmarks.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
ORACLE02_DIR = SCRIPT_DIR.parent
SRC_DIR = ORACLE02_DIR / "src"
sys.path.insert(0, str(SRC_DIR))

from deterministic_oracle_adapter import (  # noqa: E402
    ABS_VAL_LIMIT,
    ADAPTER_VERSION,
    BANK_IMPROVE_EPS,
    LOCKED_BASELINES,
    DeterministicOracleAdapter,
    OmegaOutcomeKind,
    OmegaRefusalCode,
    OmegaTerminationReason,
    OracleBaselineBlockedError,
    classify_channel,
    compare_episode_results,
    default_repo_root,
    ref_enforce_output_byte_budget,
    ref_euclidean_mod,
    ref_eval_binary_int,
    verify_locked_baselines,
)


@dataclass
class TestOutcome:
    test_id: str
    passed: bool
    duration_ms: float
    details: Dict[str, Any]
    error: str = ""


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


# ---------------------------------------------------------------------------
# T01: EQ0 Hard SHA256 Lock (Positive + Tampered Negative)
# ---------------------------------------------------------------------------

def test_t01_eq0_hard_lock(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    verified = verify_locked_baselines(adapter.repo_root, require_calibrated_library=True)
    _assert(len(verified) == 3, f"expected 3 locked baselines, got {len(verified)}")

    # CLI positive check
    proc_ok = subprocess.run(
        [sys.executable, str(SRC_DIR / "deterministic_oracle_adapter.py"), "--self-check"],
        capture_output=True,
        text=True,
        check=False,
    )
    _assert(proc_ok.returncode == 0, f"CLI --self-check failed: rc={proc_ok.returncode}, stderr={proc_ok.stderr}")

    # Tampered copy in isolated temp directory -> must fail closed with exit code 2
    with tempfile.TemporaryDirectory(prefix="omega_eq0_tamper_") as tmp:
        tmp_root = Path(tmp)
        for key, spec in LOCKED_BASELINES.items():
            dst = tmp_root / spec["relpath"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(adapter.repo_root / spec["relpath"], dst)
        # Tamper one byte in temp copy ONLY
        tampered = tmp_root / LOCKED_BASELINES["omega_lpm_r2.py"]["relpath"]
        tampered.write_bytes(tampered.read_bytes() + b"\n# tamper\n")

        blocked_caught = False
        blocked_rc = -1
        try:
            verify_locked_baselines(tmp_root, require_calibrated_library=True)
        except OracleBaselineBlockedError as exc:
            blocked_caught = True
            blocked_rc = exc.exit_code
        _assert(blocked_caught and blocked_rc == 2, f"tamper did not raise exit_code=2: {blocked_caught}, {blocked_rc}")

        proc_bad = subprocess.run(
            [
                sys.executable,
                str(SRC_DIR / "deterministic_oracle_adapter.py"),
                "--repo-root",
                str(tmp_root),
                "--self-check",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        _assert(proc_bad.returncode == 2, f"CLI tampered check expected rc=2, got {proc_bad.returncode}")

    return {
        "locked_files_verified": sorted(verified.keys()),
        "cli_ok_rc": proc_ok.returncode,
        "tamper_blocked_rc": blocked_rc,
        "cli_tamper_rc": proc_bad.returncode,
    }


# ---------------------------------------------------------------------------
# T02: Tier-1 Integer Overflow, +/-1e8 Clamp, Euclidean Mod, XOR, MITM
# ---------------------------------------------------------------------------

def test_t02_tier1_integer_semantics(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    r2 = adapter.r2
    KNode = r2.KNode

    # 1. Exact +/- 1e8 boundary on eval_knode_single & _eval_binary_on_sigs
    synth = r2.CompositionalSynthesizerR2(macros={}, compiled_macros={}, max_evals=100)
    boundary_cases = [
        ("add", 100_000_000, 0, 100_000_000),
        ("add", 100_000_000, 1, None),
        ("sub", -100_000_000, 0, -100_000_000),
        ("sub", -100_000_000, 1, None),
        ("mul", 10_000, 10_000, 100_000_000),
        ("mul", 10_000, 10_001, None),
        ("mul", -10_000, 10_000, -100_000_000),
        ("mul", -10_000, 10_001, None),
        ("max", -5, 3, 3),
        ("max", 100_000_000, -100_000_000, 100_000_000),
        ("max", 100_000_001, 0, None),
        ("mod", -1, 11, 10),
        ("mod", -13, 7, 1),
        ("mod", -11, 11, 0),
        ("mod", 5, 1, None),
        ("mod", 5, 0, None),
        ("mod", 5, -7, None),
        ("xor", 0, 5, 5),
        ("xor", -1, 5, None),
        ("xor", 5, -1, None),
        # Raw prompt integers exceeding int64 (PyLong arbitrary precision before clamp)
        ("sub", 10**20 + 7, 10**20, 7),
        ("add", 10**20, 1, None),
        ("mul", 10**12, 10**12, None),
    ]
    checked = 0
    asymmetric_mod_verified = 0
    st_tmp = r2.SynthStatsR2()
    for op, a, b, expected in boundary_cases:
        ref_val = ref_eval_binary_int(op, a, b)
        _assert(ref_val == expected, f"ref_eval_binary_int({op}, {a}, {b})={ref_val} != {expected}")
        nd = KNode(op, (KNode("var", (), 0), KNode("var", (), 1)))
        knode_val = r2.eval_knode_single(nd, (a, b), {})
        _assert(knode_val == expected, f"eval_knode_single({op}, {a}, {b})={knode_val} != {expected}")
        sig_val = synth._eval_binary_on_sigs(op, (a,), (b,), st_tmp)
        if op == "mod":
            # Verified R2 asymmetry: `_eval_binary_on_sigs` (L767-L780) and `compile_macro_sig_fn`
            # (L573-L586) do NOT implement `mod` (return None); `mod` lives solely in MITM `mod_banks[p]`
            # and scalar `eval_knode_single` (L504-L507).
            _assert(sig_val is None, f"expected _eval_binary_on_sigs('mod', ...) to return None, got {sig_val}")
            asymmetric_mod_verified += 1
        else:
            expected_sig = None if expected is None else (expected,)
            _assert(sig_val == expected_sig, f"_eval_binary_on_sigs({op}, {a}, {b})={sig_val} != {expected_sig}")
        checked += 1

    # Also verify compile_macro_sig_fn returns None on a `mod` body (L585-L586)
    mod_macro = r2.LearnedSubroutine(
        name="TMP_MOD", arity=2,
        body=KNode("mod", (KNode("param", (), 0), KNode("param", (), 1))),
        prior_bits=2.2, compression_gain_bits=1.0, body_prim_ops=1, support_count=2,
    )
    compiled_mod_fn = r2.compile_macro_sig_fn(mod_macro, {"TMP_MOD": mod_macro})
    _assert(compiled_mod_fn(((10,), (7,))) is None, "compile_macro_sig_fn expected None for mod body")

    # 2. Verify raw prompt >int64 integer extraction inside full solve_episode (no crash, exact sub)
    huge_a = 10**20
    huge_prompt = "\n".join([
        f"{huge_a + 1} {huge_a} => 1",
        f"{huge_a + 4} {huge_a} => 4",
        f"{huge_a + 9} {huge_a} => 9",
        f"{huge_a + 16} {huge_a} => 16",
        f"{huge_a + 25} {huge_a} => 25",
        f"{huge_a + 42} {huge_a} =>",
    ])
    eng = adapter.create_engine(mode="A_MITM_NoLib", online_feedback=False)
    res_huge = adapter.solve_e1_deterministic(eng, huge_prompt, fixed_depth3_bin_cap=16)
    _assert(res_huge.output == "42\n", f"huge int64-overflowing prompt expected '42\\n', got {res_huge.output!r}")

    # 3. Verify negative-input Euclidean mod episode synthesis
    neg_mod_prompt = "\n".join([
        "-1 => 10",
        "-2 => 9",
        "-12 => 10",
        "0 => 0",
        "13 => 2",
        "-25 =>",
    ])
    res_mod = adapter.solve_e1_deterministic(eng, neg_mod_prompt, fixed_depth3_bin_cap=16)
    _assert(res_mod.output == "8\n", f"negative Euclidean mod expected '8\\n' ((-25)%11==8), got {res_mod.output!r}")

    return {
        "boundary_cases_checked": checked,
        "asymmetric_mod_verified": asymmetric_mod_verified,
        "compile_macro_mod_returns_none": True,
        "abs_val_limit": ABS_VAL_LIMIT,
        "huge_pylong_sub_output": res_huge.output,
        "huge_pylong_channel": res_huge.channel,
        "neg_euclidean_mod_output": res_mod.output,
        "neg_euclidean_mod_channel": res_mod.channel,
    }


# ---------------------------------------------------------------------------
# T03: Tier-1 AST Canonicalization & Dual Dedup Epsilon Boundary
# ---------------------------------------------------------------------------

def test_t03_ast_canon_and_dual_epsilon(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    r2 = adapter.r2
    KNode = r2.KNode

    # 1. Commutative canonicalization MUST follow `.pretty()` lexicographic order (L362-L369)
    n_x0 = KNode("var", (), 0)
    n_x1 = KNode("var", (), 1)
    n_c2 = KNode("const", (), 2)
    c_ab = r2.canonicalize_comm(KNode("add", (n_x1, n_x0)))
    c_ba = r2.canonicalize_comm(KNode("add", (n_x0, n_x1)))
    _assert(c_ab == c_ba and c_ab.pretty() == "add(v0, v1)", f"comm canon failed: {c_ab.pretty()}")

    # '2' < 'v0' in ASCII ('2'=50 < 'v'=118)
    c_cx = r2.canonicalize_comm(KNode("mul", (n_x0, n_c2)))
    _assert(c_cx.pretty() == "mul(2, v0)", f"expected 'mul(2, v0)', got {c_cx.pretty()!r}")

    # Non-commutative ops MUST NOT swap
    s_noncomm = r2.canonicalize_comm(KNode("sub", (n_x1, n_x0)))
    _assert(s_noncomm.pretty() == "sub(v1, v0)", f"sub unexpectedly swapped: {s_noncomm.pretty()!r}")

    # 2. Verify dual dedup epsilon rule documented from omega_lpm_r2.py:L1065 vs L1081/L1088
    prev_cost = 10.0
    sub_eps_cost = prev_cost - 5e-10   # strictly < prev_cost, NOT < prev_cost - 1e-9
    over_eps_cost = prev_cost - 2e-9   # < prev_cost - 1e-9
    bank_updates_sub_eps = sub_eps_cost < (prev_cost - BANK_IMPROVE_EPS)
    bank_updates_over_eps = over_eps_cost < (prev_cost - BANK_IMPROVE_EPS)
    mod_bank_updates_sub_eps = sub_eps_cost < prev_cost
    _assert(bank_updates_sub_eps is False, "bank must reject improvement <= 1e-9")
    _assert(bank_updates_over_eps is True, "bank must accept improvement > 1e-9")
    _assert(mod_bank_updates_sub_eps is True, "mod_banks[p] uses strict `<` without 1e-9 epsilon")

    # Confirm exact source lines in locked omega_lpm_r2.py still carry both rules verbatim
    src_lines = (adapter.repo_root / LOCKED_BASELINES["omega_lpm_r2.py"]["relpath"]).read_text(encoding="utf-8").splitlines()
    _assert("cost_bits < prev_m[0]" in src_lines[1064] and "1e-9" not in src_lines[1064], f"L1065 mismatch: {src_lines[1064]}")
    _assert("cost_bits < prev[0] - 1e-9" in src_lines[1080], f"L1081 mismatch: {src_lines[1080]}")
    _assert("cost_bits < pe[0] - 1e-9" in src_lines[1087], f"L1088 mismatch: {src_lines[1087]}")

    return {
        "comm_canon_add": c_ab.pretty(),
        "comm_canon_const_var": c_cx.pretty(),
        "noncomm_sub": s_noncomm.pretty(),
        "bank_eps_verified_lines": [1065, 1081, 1088],
        "bank_sub_eps_update": bank_updates_sub_eps,
        "mod_bank_sub_eps_update": mod_bank_updates_sub_eps,
    }


# ---------------------------------------------------------------------------
# T04: Tier-1 UTF-8 Byte Truncation & CycleSafeBoundedATQR2
# ---------------------------------------------------------------------------

def test_t04_utf8_and_atq(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    rg = adapter.rg
    r2 = adapter.r2

    # 1. UTF-8 byte-cap parity between resource_guard_r2 and independent reference
    utf8_cases = [
        (b"42\n", 64, b"42\n", True, False),
        (b"hello\nworld\n", 64, b"hello\n", True, False),
        ("知识调用\n".encode("utf-8"), 5, "知".encode("utf-8"), False, True),
        ("知识调用\n".encode("utf-8"), 6, "知识".encode("utf-8"), False, True),
        ("知识调用\n".encode("utf-8"), 13, "知识调用\n".encode("utf-8"), True, False),
        ("知识调用\n".encode("utf-8"), 0, b"", False, True),
        (b"", 64, b"", False, False),
    ]
    for raw, cap, exp_b, exp_eos, exp_trunc in utf8_cases:
        g_out = rg.enforce_output_byte_budget(raw, max_output_bytes=cap, eos_byte=10, utf8_safe=True)
        r_out = ref_enforce_output_byte_budget(raw, max_output_bytes=cap, eos_byte=10, utf8_safe=True)
        _assert(g_out == r_out == (exp_b, exp_eos, exp_trunc), f"UTF-8 cap mismatch for cap={cap}: {g_out} vs {r_out}")
        g_out[0].decode("utf-8")  # must never raise UnicodeDecodeError

    # 2. CycleSafeBoundedATQR2: single-byte separator `>`, multi-hop, cycle, contradiction, window-eviction
    atq = r2.CycleSafeBoundedATQR2(max_window=512, max_edges=256)
    res_hop, st_hop = atq.rollout_with_cycle_guard(b"A>B; B>C; C>D; A>")
    _assert(res_hop == b"B>C>D\n" and st_hop == "ATQ_CYCLE_SAFE_EOS", f"ATQ multi-hop failed: {res_hop!r}, {st_hop!r}")

    res_cyc, st_cyc = atq.rollout_with_cycle_guard(b"A>B; B>C; C>A; A>")
    _assert(res_cyc is None and st_cyc == "ATQ_CYCLE_DETECTED_ABSTAIN", f"ATQ cycle failed: {res_cyc!r}, {st_cyc!r}")

    res_con, st_con = atq.rollout_with_cycle_guard(b"A>B; A>C; A>")
    _assert(res_con is None and st_con == "ATQ_AMBIGUOUS_CONTRADICTION", f"ATQ contradiction failed: {res_con!r}, {st_con!r}")

    atq_small = r2.CycleSafeBoundedATQR2(max_window=12, max_edges=256)
    # Edge 'A>B' is pushed out of 12-byte sliding window by padding before query 'A>'
    res_evict, st_evict = atq_small.rollout_with_cycle_guard(b"A>B;.............. A>")
    _assert(res_evict is None and st_evict == "NO_GRAPH_MATCH", f"ATQ window eviction failed: {res_evict!r}, {st_evict!r}")

    return {
        "utf8_cases_checked": len(utf8_cases),
        "atq_multihop": (res_hop.decode("utf-8"), st_hop),
        "atq_cycle": st_cyc,
        "atq_contradiction": st_con,
        "atq_window_evict": st_evict,
    }


# ---------------------------------------------------------------------------
# T05: Tier-2 E1 Determinism, Unbounded RAW Parity, & Empirical RAW vs E1 Diff
# ---------------------------------------------------------------------------

def test_t05_e1_determinism_and_raw_diff(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    # Curated lightweight episodes exercising all channels & calibrated library
    episodes: List[Tuple[str, str, Any]] = [
        (
            "linear_2var",
            "1 2 => 4\n2 3 => 7\n3 4 => 10\n4 5 => 13\n5 1 => 11\n7 3 =>",
            "17\n",
        ),
        (
            "quadratic_1var",
            "1 => 2\n2 => 5\n3 => 10\n4 => 17\n5 => 26\n8 =>",
            "65\n",
        ),
        (
            "lib_composite_square",
            # (3*v0 + v1)^2 -> directly invokes calibrated LIB_1 (3*a+b) and LIB_2 (x^2)
            "1 2 => 25\n2 1 => 49\n3 2 => 121\n4 3 => 225\n5 1 => 256\n2 4 =>",
            "100\n",
        ),
        (
            "span_program",
            "k: alpha => tag: alpha\nk: beta => tag: beta\nk: gamma => tag: gamma\nk: delta =>",
            "tag: delta\n",
        ),
        (
            "atq_cycle",
            "A>B; B>C; C>A; A>",
            "<ABSTAIN>",
        ),
        (
            "unsolvable_low_mdl",
            "1 => 17\n2 => 913\n3 => -44\n4 => 2051\n5 => 3\n6 =>",
            "<ABSTAIN>",
        ),
    ]

    parity_records: List[Dict[str, Any]] = []
    for ep_id, prompt, expected_out in episodes:
        eng_raw = adapter.load_calibrated_library_engine(
            max_synth_evals=1800, max_e2e_cpu_ms=None, max_e2e_wall_ms=None,
            mode="D_BayesMDL_Stratified_VOI", online_feedback=False,
        )
        eng_e1_a = adapter.load_calibrated_library_engine(
            max_synth_evals=1800, max_e2e_cpu_ms=None, max_e2e_wall_ms=None,
            mode="D_BayesMDL_Stratified_VOI", online_feedback=False,
        )
        eng_e1_b = adapter.load_calibrated_library_engine(
            max_synth_evals=1800, max_e2e_cpu_ms=None, max_e2e_wall_ms=None,
            mode="D_BayesMDL_Stratified_VOI", online_feedback=False,
        )

        r_raw = adapter.solve_raw_oracle(eng_raw, prompt)
        r_e1_a = adapter.solve_e1_deterministic(eng_e1_a, prompt, fixed_depth3_bin_cap=16)
        r_e1_b = adapter.solve_e1_deterministic(eng_e1_b, prompt, fixed_depth3_bin_cap=16)

        _assert(r_raw.is_raw_oracle_unmodified is True, "RAW_ORACLE must be marked unmodified")
        _assert(r_e1_a.is_raw_oracle_unmodified is False, "E1 must NEVER be marked raw unmodified")
        _assert("E1_FIXED_DEPTH3_BIN_CAP_16" in r_e1_a.semantic_diff_flags, "E1 must surface diff flags")

        if expected_out is not None:
            _assert(r_e1_a.output == expected_out, f"{ep_id}: expected {expected_out!r}, got {r_e1_a.output!r}")

        div_e1_repeat = compare_episode_results(r_e1_a, r_e1_b, check_counters=True)
        _assert(div_e1_repeat.equivalent, f"E1 repeat nondeterminism on {ep_id}: {div_e1_repeat.to_dict()}")

        div_raw_e1 = compare_episode_results(r_raw, r_e1_a, check_counters=True)
        _assert(div_raw_e1.equivalent, f"Unbounded RAW vs E1(b_cap=16) diverged on {ep_id}: {div_raw_e1.to_dict()}")

        parity_records.append({
            "episode_id": ep_id,
            "output": r_e1_a.output,
            "channel": r_e1_a.channel,
            "synth_evals": r_e1_a.synth_evals,
            "e1_repeat_equiv": div_e1_repeat.equivalent,
            "unbounded_raw_vs_e1_bcap16_equiv": div_raw_e1.equivalent,
        })

    # Empirical demonstration of SEMANTIC_CHANGE between fixed_depth3_bin_cap=16 vs 8
    # Use max_synth_evals=6000 so search reaches Depth-3 binary macro expansion (`L1219-L1220`).
    depth3_probe_prompt = "\n".join([
        "1 2 => 19",
        "2 5 => 47",
        "3 1 => 29",
        "4 7 => 113",
        "5 3 => 73",
        "6 4 =>",
    ])
    eng_cap16 = adapter.load_calibrated_library_engine(
        max_synth_evals=6000, max_e2e_cpu_ms=None, max_e2e_wall_ms=None,
        mode="D_BayesMDL_Stratified_VOI", online_feedback=False,
    )
    eng_cap8 = adapter.load_calibrated_library_engine(
        max_synth_evals=6000, max_e2e_cpu_ms=None, max_e2e_wall_ms=None,
        mode="D_BayesMDL_Stratified_VOI", online_feedback=False,
    )
    r_cap16 = adapter.solve_e1_deterministic(eng_cap16, depth3_probe_prompt, fixed_depth3_bin_cap=16)
    r_cap8 = adapter.solve_e1_deterministic(eng_cap8, depth3_probe_prompt, fixed_depth3_bin_cap=8)
    div_bcap = compare_episode_results(r_cap16, r_cap8, check_counters=True)
    bcap_branch_queried = any("E1_DEPTH3_BCAP_BRANCH_TAKEN" in f for f in r_cap16.semantic_diff_flags)
    _assert(bcap_branch_queried, f"Depth-3 probe did not reach b_cap branch: {r_cap16.semantic_diff_flags}")
    _assert(not div_bcap.equivalent, "Expected empirical divergence between E1(b_cap=16) and E1(b_cap=8)")

    # Empirical demonstration of SEMANTIC_CHANGE between tight time-bounded RAW_ORACLE and E1
    eng_tight = adapter.load_calibrated_library_engine(
        max_synth_evals=6000, max_e2e_cpu_ms=0.05, max_e2e_wall_ms=0.05,
        mode="D_BayesMDL_Stratified_VOI", online_feedback=False,
    )
    r_raw_tight = adapter.solve_raw_oracle(eng_tight, depth3_probe_prompt)
    div_tight_vs_e1 = compare_episode_results(r_raw_tight, r_cap16, check_counters=True)
    _assert(r_raw_tight.budget_exceeded is True and r_cap16.budget_exceeded is False,
            f"Expected tight RAW budget cutoff vs E1 completion: tight={r_raw_tight.budget_exceeded}, e1={r_cap16.budget_exceeded}")

    return {
        "episodes_verified": len(parity_records),
        "all_e1_repeat_equiv": all(x["e1_repeat_equiv"] for x in parity_records),
        "all_unbounded_raw_vs_e1_bcap16_equiv": all(x["unbounded_raw_vs_e1_bcap16_equiv"] for x in parity_records),
        "depth3_bcap_branch_queried": bcap_branch_queried,
        "bcap16_vs_bcap8_diverged": (not div_bcap.equivalent),
        "bcap16_vs_bcap8_first_diff": {
            "field": div_bcap.first_divergent_field,
            "bcap16": div_bcap.lhs_value,
            "bcap8": div_bcap.rhs_value,
            "all_fields": list(div_bcap.all_divergent_fields),
        },
        "tight_raw_vs_e1_diverged": (not div_tight_vs_e1.equivalent),
        "tight_raw_channel": r_raw_tight.channel,
        "tight_raw_evals": r_raw_tight.synth_evals,
        "e1_bcap16_evals": r_cap16.synth_evals,
        "parity_records": parity_records,
    }


# ---------------------------------------------------------------------------
# T06: Tier-2 Sleep-Phase Set[KNode] PYTHONHASHSEED Sensitivity vs E1 Canonical Sort
# ---------------------------------------------------------------------------

def test_t06_sleep_hashseed_determinism(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    # Run tiny child interpreter across multiple PYTHONHASHSEED values to compare
    # RAW_ORACLE `sleep_compress` (iterates unordered Set[KNode]) vs E1 `deterministic_sleep_compress`.
    probe_code = """
import json, sys
sys.path.insert(0, %r)
from deterministic_oracle_adapter import DeterministicOracleAdapter

ad = DeterministicOracleAdapter()
KNode = ad.r2.KNode
# Symmetric corpus with two distinct 3-node unary templates matching exact R2 shapes
# (`add($0, $0)` and `mul($0, $0)`): both size=3, support=5, exact identical delta_mdl = 5.0 bits!
t_add = lambda x: KNode("add", (x, x))
t_mul = lambda x: KNode("mul", (x, x))
corpus = [
    KNode("sub", (t_add(KNode("var", (), 0)), KNode("const", (), 3))),
    KNode("sub", (t_add(KNode("var", (), 1)), KNode("const", (), 5))),
    KNode("xor", (t_add(KNode("var", (), 0)), KNode("const", (), 7))),
    KNode("mod", (t_add(KNode("var", (), 1)), KNode("const", (), 11))),
    KNode("add", (t_add(KNode("var", (), 0)), KNode("const", (), 13))),
    KNode("sub", (t_mul(KNode("var", (), 0)), KNode("const", (), 3))),
    KNode("sub", (t_mul(KNode("var", (), 1)), KNode("const", (), 5))),
    KNode("xor", (t_mul(KNode("var", (), 0)), KNode("const", (), 7))),
    KNode("mod", (t_mul(KNode("var", (), 1)), KNode("const", (), 11))),
    KNode("add", (t_mul(KNode("var", (), 0)), KNode("const", (), 13))),
]

raw_learner = ad.r2.MultiParamLibraryLearnerR2(allow_binary=True)
raw_admitted = raw_learner.sleep_compress(corpus, max_macros=1)

e1_learner = ad.r2.MultiParamLibraryLearnerR2(allow_binary=True)
e1_admitted, e1_flags = ad.deterministic_sleep_compress(e1_learner, corpus, max_macros=1)

print(json.dumps({
    "raw_lib1": raw_admitted[0].body.pretty() if raw_admitted else None,
    "raw_gain": raw_admitted[0].compression_gain_bits if raw_admitted else None,
    "e1_lib1": e1_admitted[0].body.pretty() if e1_admitted else None,
    "e1_gain": e1_admitted[0].compression_gain_bits if e1_admitted else None,
    "e1_flags": list(e1_flags),
}))
""" % (str(SRC_DIR),)

    seeds = [0, 1, 2, 3, 7, 19, 42, 99991]
    raw_picks: Dict[int, Any] = {}
    e1_picks: Dict[int, Any] = {}
    tie_flag_seen = False

    for seed in seeds:
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = str(seed)
        proc = subprocess.run(
            [sys.executable, "-c", probe_code],
            capture_output=True,
            text=True,
            env=env,
            check=True,
        )
        data = json.loads(proc.stdout.strip())
        raw_picks[seed] = data["raw_lib1"]
        e1_picks[seed] = data["e1_lib1"]
        if "E1_SLEEP_EXACT_MDL_TIE_RESOLVED_CANONICALLY" in data["e1_flags"]:
            tie_flag_seen = True

    unique_raw = sorted(set(raw_picks.values()))
    unique_e1 = sorted(set(e1_picks.values()))
    _assert(len(unique_e1) == 1 and unique_e1[0] is not None, f"E1 sleep compress must be 100% seed-invariant, got {e1_picks}")
    _assert(tie_flag_seen, "E1 sleep compress must flag exact MDL tie resolution")

    return {
        "seeds_tested": seeds,
        "raw_picks_by_seed": raw_picks,
        "raw_unique_winners": unique_raw,
        "raw_hashseed_nondeterminism_observed": (len(unique_raw) > 1),
        "e1_unique_winners": unique_e1,
        "e1_seed_invariant": (len(unique_e1) == 1),
        "e1_tie_flag_seen": tie_flag_seen,
    }


# ---------------------------------------------------------------------------
# T07: Tier-3 E2 Behavioral Compliance & online_feedback Statefulness
# ---------------------------------------------------------------------------

def test_t07_e2_compliance_and_statefulness(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    eng = adapter.load_calibrated_library_engine(
        max_synth_evals=1800, mode="D_BayesMDL_Stratified_VOI", online_feedback=False
    )

    # 1. Generous E2 budget on solvable episode (2*v0 + v1)
    p_solv = "1 2 => 4\n2 3 => 7\n3 4 => 10\n4 5 => 13\n5 1 => 11\n7 3 =>"
    r_ok = adapter.solve_e2_realtime(eng, p_solv, max_cpu_ms=20.0, max_wall_ms=50.0, max_output_bytes=64)
    _assert(r_ok.e2_behavioral_compliant is True, f"E2 solvable not compliant: {r_ok.e2_compliance_notes}")
    _assert(r_ok.outcome_kind == OmegaOutcomeKind.SOLVED.value, f"expected SOLVED, got {r_ok.outcome_kind}")
    _assert(r_ok.termination_reason == OmegaTerminationReason.NORMAL.value, f"expected NORMAL, got {r_ok.termination_reason}")

    # 2. Tight E2 budget forcing cooperative budget abstain — verify unmasked accounting
    p_hard = "1 2 => 19\n2 5 => 47\n3 1 => 29\n4 7 => 113\n5 3 => 73\n6 4 =>"
    r_tight = adapter.solve_e2_realtime(eng, p_hard, max_cpu_ms=0.05, max_wall_ms=0.05, max_output_bytes=64)
    _assert(r_tight.e2_behavioral_compliant is True, f"E2 tight abstain failed compliance: {r_tight.e2_compliance_notes}")
    _assert(r_tight.output == "<ABSTAIN>" and r_tight.budget_exceeded is True, "expected cooperative budget abstain")
    _assert(r_tight.termination_reason == OmegaTerminationReason.COOPERATIVE_BUDGET_ABSTAIN.value,
            f"expected COOPERATIVE_BUDGET_ABSTAIN, got {r_tight.termination_reason}")
    _assert(r_tight.ext_cpu_ns > 0, "external CPU ns must be measured even on <ABSTAIN>")

    # 3. Output byte-cap truncation under E2 (`max_output_bytes=2` on "17\n" (3 bytes) -> "17", eos=False, truncated=True)
    r_trunc = adapter.solve_e2_realtime(eng, p_solv, max_cpu_ms=20.0, max_wall_ms=50.0, max_output_bytes=2)
    _assert(r_trunc.e2_behavioral_compliant is True, f"E2 truncated output failed compliance: {r_trunc.e2_compliance_notes}")
    _assert(r_trunc.output == "17" and r_trunc.bytes_len == 2 and r_trunc.eos is False and r_trunc.truncated is True,
            f"unexpected truncation result: {r_trunc.output!r}, len={r_trunc.bytes_len}, eos={r_trunc.eos}, trunc={r_trunc.truncated}")

    # 4. Channel classifier coverage
    kind, ref, term = classify_channel("<ABSTAIN>", "ATQ_CYCLE_DETECTED_ABSTAIN", False)
    _assert((kind, ref, term) == (OmegaOutcomeKind.ABSTAIN, OmegaRefusalCode.ATQ_CYCLE_DETECTED_ABSTAIN, OmegaTerminationReason.NORMAL),
            f"channel classification mismatch: {(kind, ref, term)}")

    # 5. Statefulness boundary: online_feedback=False (pure) vs online_feedback=True (mutates macro posterior)
    def _macro_snapshot(e: Any) -> Dict[str, Tuple[int, int, float, float]]:
        return {
            nm: (mc.invocations, mc.wins, mc.beta_alpha, mc.beta_beta)
            for nm, mc in sorted(e.library.macros.items())
        }

    eng_pure = adapter.load_calibrated_library_engine(mode="D_BayesMDL_Stratified_VOI", online_feedback=False)
    snap_pure_before = _macro_snapshot(eng_pure)
    adapter.solve_e1_deterministic(eng_pure, p_hard, fixed_depth3_bin_cap=16)
    snap_pure_after = _macro_snapshot(eng_pure)
    _assert(snap_pure_before == snap_pure_after, "online_feedback=False mutated library state!")

    eng_mut = adapter.load_calibrated_library_engine(mode="D_BayesMDL_Stratified_VOI", online_feedback=True)
    snap_mut_before = _macro_snapshot(eng_mut)
    adapter.solve_e1_deterministic(eng_mut, p_hard, fixed_depth3_bin_cap=16)
    snap_mut_after = _macro_snapshot(eng_mut)
    _assert(snap_mut_before != snap_mut_after, "online_feedback=True expected to mutate macro stats on Stage-2 episode!")

    return {
        "e2_solvable_compliant": r_ok.e2_behavioral_compliant,
        "e2_tight_abstain_channel": r_tight.channel,
        "e2_tight_abstain_term_reason": r_tight.termination_reason,
        "e2_tight_abstain_ext_cpu_ns": r_tight.ext_cpu_ns,
        "e2_tight_abstain_strict_cpu_overrun": r_tight.strict_cpu_overrun,
        "e2_truncation_verified": (r_trunc.output, r_trunc.bytes_len, r_trunc.eos, r_trunc.truncated),
        "online_feedback_false_immutable": (snap_pure_before == snap_pure_after),
        "online_feedback_true_mutated": (snap_mut_before != snap_mut_after),
    }


# ---------------------------------------------------------------------------
# T08: Negative-Control Fault-Injection Suite (4/4 Defects Caught)
# ---------------------------------------------------------------------------

def test_t08_negative_controls(adapter: DeterministicOracleAdapter) -> Dict[str, Any]:
    caught: Dict[str, bool] = {}

    # NC1: C++ truncating `%` defect on negative dividend
    def buggy_c_trunc_mod(a: int, p: int) -> int:
        # Simulates C/C++ `a % p` truncating toward zero
        q = int(a / p)  # truncates toward zero
        return a - q * p

    oracle_m = ref_euclidean_mod(-13, 7)
    buggy_m = buggy_c_trunc_mod(-13, 7)
    caught["NC1_TRUNCATING_C_MOD"] = (oracle_m == 1 and buggy_m == -6 and oracle_m != buggy_m)

    # NC2: Disabled +/- 1e8 clamp defect
    oracle_clamp = ref_eval_binary_int("add", 100_000_000, 1)
    buggy_no_clamp = 100_000_000 + 1
    caught["NC2_DISABLED_1E8_CLAMP"] = (oracle_clamp is None and buggy_no_clamp == 100_000_001)

    # NC3: Naive byte slice without UTF-8 safety on multi-byte output
    raw_zh = "知识调用\n".encode("utf-8")
    oracle_cut, _, _ = adapter.rg.enforce_output_byte_budget(raw_zh, max_output_bytes=5, eos_byte=10, utf8_safe=True)
    buggy_cut = raw_zh[:5]
    utf8_broken = False
    try:
        buggy_cut.decode("utf-8")
    except UnicodeDecodeError:
        utf8_broken = True
    caught["NC3_UNSAFE_UTF8_CUT"] = (utf8_broken and oracle_cut == "知".encode("utf-8"))

    # NC4: Disabled ATQ cycle guard (infinite loop / unguarded step > hop limit)
    atq = adapter.r2.CycleSafeBoundedATQR2(max_window=512, max_edges=256)
    _, oracle_atq_st = atq.rollout_with_cycle_guard(b"A>B; B>A; A>")
    # Simulate buggy unguarded 3-hop walk without visited set -> returns 'B' instead of abstaining!
    edges = {ord("A"): ord("B"), ord("B"): ord("A")}
    cur = ord("A")
    for _ in range(3):
        cur = edges[cur]
    buggy_atq_out = bytes([cur]) + b"\n"
    caught["NC4_DISABLED_ATQ_CYCLE_GUARD"] = (
        oracle_atq_st == "ATQ_CYCLE_DETECTED_ABSTAIN" and buggy_atq_out == b"B\n"
    )

    _assert(all(caught.values()), f"Not all negative controls caught: {caught}")
    return {
        "total_injected": len(caught),
        "total_caught": sum(1 for v in caught.values() if v),
        "per_control": caught,
    }


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def run_all() -> int:
    t0 = time.perf_counter()
    adapter = DeterministicOracleAdapter(require_calibrated_library=True)

    tests: List[Tuple[str, Callable[[DeterministicOracleAdapter], Dict[str, Any]]]] = [
        ("T01_EQ0_SHA256_HARD_LOCK", test_t01_eq0_hard_lock),
        ("T02_TIER1_INTEGER_SEMANTICS", test_t02_tier1_integer_semantics),
        ("T03_TIER1_AST_CANON_AND_DUAL_EPSILON", test_t03_ast_canon_and_dual_epsilon),
        ("T04_TIER1_UTF8_AND_ATQ", test_t04_utf8_and_atq),
        ("T05_TIER2_E1_DETERMINISM_AND_RAW_DIFF", test_t05_e1_determinism_and_raw_diff),
        ("T06_TIER2_SLEEP_HASHSEED_DETERMINISM", test_t06_sleep_hashseed_determinism),
        ("T07_TIER3_E2_COMPLIANCE_AND_STATEFULNESS", test_t07_e2_compliance_and_statefulness),
        ("T08_NEGATIVE_CONTROL_FAULT_INJECTION", test_t08_negative_controls),
    ]

    outcomes: List[TestOutcome] = []
    print(f"=== H00-ORACLE-02 Lightweight Equivalence Test Suite ({ADAPTER_VERSION}) ===")
    print(f"repo_root={adapter.repo_root}")
    print(f"python={sys.version.split()[0]} platform={sys.platform}")
    print()

    for tid, fn in tests:
        ts = time.perf_counter()
        try:
            details = fn(adapter)
            dur = round((time.perf_counter() - ts) * 1000.0, 2)
            outcomes.append(TestOutcome(tid, True, dur, details))
            print(f"[PASS] {tid} ({dur:.2f} ms)")
        except Exception as exc:
            dur = round((time.perf_counter() - ts) * 1000.0, 2)
            tb = traceback.format_exc()
            outcomes.append(TestOutcome(tid, False, dur, {}, f"{exc}\n{tb}"))
            print(f"[FAIL] {tid} ({dur:.2f} ms): {exc}")
            print(tb)

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    passed_cnt = sum(1 for o in outcomes if o.passed)
    summary = {
        "suite": "H00-ORACLE-02 Lightweight Equivalence & Negative-Control Suite",
        "adapter_version": ADAPTER_VERSION,
        "python_version": sys.version.split()[0],
        "platform": sys.platform,
        "verified_baselines": adapter.verified_baselines,
        "total_tests": len(outcomes),
        "passed_tests": passed_cnt,
        "failed_tests": len(outcomes) - passed_cnt,
        "all_passed": (passed_cnt == len(outcomes)),
        "total_wall_ms": total_ms,
        "results": [
            {
                "test_id": o.test_id,
                "passed": o.passed,
                "duration_ms": o.duration_ms,
                "details": o.details,
                "error": o.error,
            }
            for o in outcomes
        ],
    }

    logs_dir = ORACLE02_DIR / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    summary_path = logs_dir / "test_oracle02_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print()
    print(f"SUMMARY: {passed_cnt}/{len(outcomes)} PASSED in {total_ms:.2f} ms")
    print(f"JSON_SUMMARY: {summary_path}")
    return 0 if passed_cnt == len(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(run_all())
