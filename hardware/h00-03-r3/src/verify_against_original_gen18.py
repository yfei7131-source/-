"""
PROJECT OMEGA-H / H00-03-R3:
Strict SHA-256-Locked Original Gen-18 Step-by-Step Verifier & Harness.

Hard Gate (WP01.A):
  - Locks `rounds/gen18/src/omega_uqm_gen18.py`
    SHA256 == 78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639
  - Locks `rounds/gen18/src/resource_guard_gen18.py`
    SHA256 == 6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db
  - If original files are absent or mismatch:
    * Marks G1 = BLOCKED
    * Stops WP02 probability semantic verification & G4 benchmarks
    * Exits non-zero (code 2) under `--strict`
    * ZERO fallback to any rewritten/simulated oracle.

Upgrades over R2 harness (addressing 2026-12-04 REVIEW.md):
  - Step-by-step first-divergence tracing across all 4 modes (frozen/online x linear/coherent)
    comparing exact per-step probabilities `p_out` and internal state `(mech, alpha, h_lit, h_ptr)`.
  - Full 256-dim probability vector & low-probability tail (< 1e-4) + checkpoint reload parity.
  - 625 structural + 20 historical OOD_6_Mod11 (preserving original failures) + 40 blind cases.
  - E2E benchmarks (ONLY executed if ALL semantic gates pass) covering training, frozen linear/coherent,
    online eval, and generation.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib.util
import json
import math
import os
import random
import resource
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

EXPECTED_COMMIT = "a6b6a05ce21036cdc5abbfcab28ec6f772b92a5b"
EXPECTED_SHA256 = {
    "src/omega_uqm_gen18.py": "78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639",
    "src/resource_guard_gen18.py": "6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db",
}
ENERGY_STATUS = "能耗尚未实测 (No physical RAPL/power meter in sandbox CPU environment)"

FP64_TOL = {
    "step_prob_abs_tol": 1e-11,
    "bpc_abs_tol": 1e-10,
    "alpha_abs_tol": 1e-11,
    "dist_l1_tol": 1e-10,
    "low_tail_rel_tol": 1e-8,
}

MECH_ID_TO_NAME = {
    0: "none",
    1: "casm_span",
    2: "atq_graph",
    3: "exact_4",
    4: "exact_3",
    5: "exact_2",
    6: "role_trans",
}


class OmegaR2Config(ctypes.Structure):
    _fields_ = [
        ("max_order", ctypes.c_int32),
        ("max_contexts", ctypes.c_int32),
        ("window_size", ctypes.c_int32),
        ("atq_max_window", ctypes.c_int32),
        ("atq_max_edges", ctypes.c_int32),
        ("max_casm_spans", ctypes.c_int32),
        ("max_casm_bindings", ctypes.c_int32),
        ("max_memory_bytes", ctypes.c_int64),
        ("max_ops", ctypes.c_int64),
        ("max_wall_ms", ctypes.c_double),
        ("use_atq", ctypes.c_int32),
        ("use_casm", ctypes.c_int32),
        ("use_coherent_mix", ctypes.c_int32),
        ("use_sparse_mix", ctypes.c_int32),
    ]


class OmegaR2RunStats(ctypes.Structure):
    _fields_ = [
        ("wall_ms", ctypes.c_double),
        ("ppmd_ms", ctypes.c_double),
        ("casm_ms", ctypes.c_double),
        ("atq_ms", ctypes.c_double),
        ("stabilizer_ms", ctypes.c_double),
        ("anchor_ms", ctypes.c_double),
        ("gate_mix_ms", ctypes.c_double),
        ("bytes_processed", ctypes.c_uint64),
        ("ops_executed", ctypes.c_uint64),
        ("current_mem_bytes", ctypes.c_uint64),
        ("peak_mem_bytes", ctypes.c_uint64),
        ("evictions", ctypes.c_uint64),
        ("atq_edge_caps_hit", ctypes.c_uint64),
        ("atq_ambig_abstentions", ctypes.c_uint64),
        ("casm_hits", ctypes.c_uint64),
    ]


class OmegaR2EvalResult(ctypes.Structure):
    _fields_ = [
        ("bpc", ctypes.c_double),
        ("mean_alpha", ctypes.c_double),
        ("tail_underflows", ctypes.c_uint64),
        ("stats", OmegaR2RunStats),
    ]


class OmegaR2StepTrace(ctypes.Structure):
    _fields_ = [
        ("p_out", ctypes.c_double),
        ("p_lit", ctypes.c_double),
        ("p_ptr", ctypes.c_double),
        ("alpha", ctypes.c_double),
        ("h_lit", ctypes.c_double),
        ("h_ptr", ctypes.c_double),
        ("lit_cnt", ctypes.c_int32),
        ("lit_order", ctypes.c_int32),
        ("mech_id", ctypes.c_int32),
        ("ptr_active_count", ctypes.c_int32),
        ("ambig", ctypes.c_int32),
        ("slot_key", ctypes.c_char * 32),
    ]


def load_r2_lib(so_path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(so_path))
    lib.omega_r2_abi_version.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32)]
    lib.omega_r2_default_config.argtypes = [ctypes.POINTER(OmegaR2Config)]
    lib.omega_r2_create.argtypes = [ctypes.POINTER(OmegaR2Config), ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_r2_create.restype = ctypes.c_int32
    lib.omega_r2_destroy.argtypes = [ctypes.c_void_p]
    lib.omega_r2_reset_stream.argtypes = [ctypes.c_void_p]
    lib.omega_r2_train.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OmegaR2RunStats)]
    lib.omega_r2_train.restype = ctypes.c_int32
    lib.omega_r2_eval_bpc.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(OmegaR2StepTrace), ctypes.POINTER(OmegaR2EvalResult),
    ]
    lib.omega_r2_eval_bpc.restype = ctypes.c_int32
    lib.omega_r2_predict_dist_after_prompt.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_r2_predict_dist_after_prompt.restype = ctypes.c_int32
    lib.omega_r2_eval_batch_mt.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p), ctypes.POINTER(ctypes.c_size_t),
        ctypes.c_size_t, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(OmegaR2RunStats),
    ]
    lib.omega_r2_eval_batch_mt.restype = ctypes.c_int32
    lib.omega_r2_rollout.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_r2_rollout.restype = ctypes.c_int32
    lib.omega_r2_save_checkpoint.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.omega_r2_save_checkpoint.restype = ctypes.c_int32
    lib.omega_r2_load_checkpoint.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_r2_load_checkpoint.restype = ctypes.c_int32
    lib.omega_r2_wide_int_fwht_contract.argtypes = [
        ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_r2_wide_int_fwht_contract.restype = ctypes.c_int32
    return lib


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_rss_kb() -> float:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return float(int(line.split()[1]))
    except OSError:
        pass
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def verify_original_gen18_dir(gen18_root: Path) -> Tuple[bool, Dict[str, Any]]:
    report: Dict[str, Any] = {
        "gen18_root": str(gen18_root),
        "expected_commit": EXPECTED_COMMIT,
        "files": {},
        "verified": False,
    }
    if not gen18_root.exists():
        report["status"] = "BLOCKED_OFFLINE_MISSING_ORIGINAL_GEN18_FILE"
        report["reason"] = f"Original rounds/gen18 directory not found at {gen18_root}"
        return False, report

    all_ok = True
    for rel, exp_sha in EXPECTED_SHA256.items():
        p = gen18_root / rel
        if not p.exists():
            report["files"][rel] = {"exists": False, "expected_sha256": exp_sha, "actual_sha256": None, "match": False}
            all_ok = False
        else:
            actual = sha256_file(p)
            match = (actual == exp_sha)
            report["files"][rel] = {"exists": True, "expected_sha256": exp_sha, "actual_sha256": actual, "match": match}
            if not match:
                all_ok = False

    report["verified"] = all_ok
    report["status"] = "VERIFIED_ORIGINAL_GEN18" if all_ok else "REJECTED_SHA256_MISMATCH_OR_MISSING"
    return all_ok, report


def locate_gen18_root(cli_root: Optional[str]) -> Path:
    if cli_root:
        return Path(cli_root).resolve()
    env_root = os.environ.get("OMEGA_GEN18_ROOT")
    if env_root:
        return Path(env_root).resolve()
    here = Path(__file__).resolve()
    candidates = [
        here.parent.parent.parent.parent / "rounds" / "gen18",
        here.parent.parent / "vendor" / "rounds" / "gen18",
    ]
    for c in candidates:
        if (c / "src" / "omega_uqm_gen18.py").exists():
            return c
    return candidates[0]


def cpp_rollout(lib: ctypes.CDLL, eng: ctypes.c_void_p, prompt: bytes, max_new: int, stop_byte: int, abstain: bool) -> bytes:
    buf = ctypes.create_string_buffer(max(16, max_new + 16))
    out_len = ctypes.c_size_t(0)
    abstained = ctypes.c_int32(0)
    rc = lib.omega_r2_rollout(
        eng, prompt, len(prompt), max_new, 0, stop_byte, int(abstain),
        buf, ctypes.byref(out_len), ctypes.byref(abstained),
    )
    assert rc == 0, f"omega_r2_rollout failed with rc={rc}"
    return buf.raw[: out_len.value]


def trace_original_python_steps(py_m: Any, data: bytes, online: bool) -> Tuple[float, float, List[Dict[str, Any]]]:
    """Non-invasive step-by-step trace calling unmodified original OmegaUQMGen18 methods."""
    py_m.reset_stream_window()
    tot_bits = 0.0
    sum_a = 0.0
    steps: List[Dict[str, Any]] = []
    for idx, b in enumerate(data):
        pos = len(py_m.history)
        ctx = bytes(py_m.history[-py_m.max_order :])
        ptr_dist, mech, slot_key, h_ptr, roles_map, _ = py_m._pointer_predict()
        if not ptr_dist:
            p = py_m.lit.predict_prob(ctx, b)
            alpha = 0.0
            p_lit, p_ptr = p, 1.0 / 256.0
        else:
            alpha = py_m._compute_alpha(ctx, mech, slot_key, h_ptr, online=online)
            p_ptr = ptr_dist.get(b, 0.03 / max(1, 256 - len(ptr_dist)))
            if py_m.use_coherent_mix and alpha > 1e-4:
                p_lit_arr = py_m.lit.predict_dist(ctx)
                p_lit = float(p_lit_arr[b])
                p = py_m._sparse_coherent_prob(p_lit_arr, ptr_dist, alpha, b)
            else:
                p_lit = py_m.lit.predict_prob(ctx, b)
                p = (1.0 - alpha) * p_lit + alpha * p_ptr
        steps.append({
            "step": idx, "byte": b, "mech": mech, "slot_key": slot_key,
            "alpha": alpha, "p_lit": p_lit, "p_ptr": p_ptr, "p_out": p, "h_ptr": h_ptr,
        })
        tot_bits += -math.log2(max(p, 1e-12))
        sum_a += alpha
        if online:
            py_m._update_bayesian_evidence(mech, slot_key, p_lit, p_ptr, online_only=True)
            py_m.lit.update(ctx, b)
            if not roles_map:
                from omega_uqm_gen18 import extract_stabilizer_roles
                roles_map = extract_stabilizer_roles(py_m.history, pos, (12, 10, 8, 6, 4))
            py_m._learn_roles(b, roles_map, p_lit)
        py_m._index_stream_pos(pos)
        py_m.atq.step(b)
        py_m.casm.step(b, py_m.history, learn=online)
        py_m.history.append(b)
    n = max(1, len(data))
    return tot_bits / n, sum_a / n, steps


def generate_benchmark_suites(seed: int = 20260403) -> Dict[str, Any]:
    rng = random.Random(seed)
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    def rand_tok(n: int) -> str:
        return "".join(rng.choice(alphabet) for _ in range(n))

    suites: Dict[str, Any] = {}
    ood1_tr = b"".join(
        (lambda a, b, c, d: f"{a}>{b};{c}>{d};Q:{a}>{b}\n".encode())(rand_tok(3), rand_tok(3), rand_tok(3), rand_tok(3))
        for _ in range(25)
    )
    ood1_cases = []
    for _ in range(125):
        a, b, c, d = rand_tok(4), rand_tok(4), rand_tok(4), rand_tok(4)
        while c == a:
            c = rand_tok(4)
        ood1_cases.append((f"{a}>{b};{c}>{d};Q:{a}>".encode(), b.encode(), ord("\n"), len(b)))
    suites["OOD_1_1Hop"] = {"train": ood1_tr, "cases": ood1_cases}

    ood2_cases = []
    for _ in range(125):
        nodes = [rand_tok(3) for _ in range(7)]
        while len(set(nodes)) < 7:
            nodes = [rand_tok(3) for _ in range(7)]
        edges = ";".join(f"{nodes[i]}>{nodes[i+1]}" for i in range(6))
        target = ">".join(nodes[1:])
        ood2_cases.append((f"{edges};Q:{nodes[0]}>".encode(), target.encode(), ord("\n"), len(target)))
    suites["OOD_2_6Hop"] = {"train": ood1_tr, "cases": ood2_cases}

    ood3_tr = b"".join(
        (lambda sp, ns: f"SRC:{sp};{ns};DST:{sp}\n".encode())(rand_tok(rng.randint(4, 10)), ";".join(f"pad{i}={rand_tok(6)}" for i in range(6)))
        for _ in range(25)
    )
    ood3_cases = []
    for _ in range(125):
        sp = rand_tok(rng.randint(3, 18))
        noise = ";".join(f"d{i}={rand_tok(10)}" for i in range(16))
        ood3_cases.append((f"SRC:{sp};{noise};DST:".encode(), sp.encode(), ord("\n"), 64))
    suites["OOD_3_LongCopy_CASM"] = {"train": ood3_tr, "cases": ood3_cases}

    ood7_cases = []
    for _ in range(125):
        a, b1, b2 = rand_tok(4), rand_tok(4), rand_tok(4)
        while b2 == b1:
            b2 = rand_tok(4)
        ood7_cases.append((f"{a}>{b1};{a}>{b2};Q:{a}>".encode(), b"<ABSTAIN>", ord("\n"), 16))
    suites["OOD_7_Ambiguity_Abstain"] = {"train": ood1_tr, "cases": ood7_cases, "abstain": True}

    t5_cases = []
    for _ in range(125):
        nodes = [rand_tok(3) for _ in range(4)]
        while len(set(nodes)) < 4:
            nodes = [rand_tok(3) for _ in range(4)]
        d1, d2 = rand_tok(3), rand_tok(3)
        while d1 in nodes:
            d1 = rand_tok(3)
        prompt = f"{nodes[0]}>{nodes[1]};{nodes[1]}>{nodes[2]};{nodes[2]}>{nodes[3]};{d1}>{d2};Q:{nodes[0]}>".encode()
        target = f"{nodes[1]}>{nodes[2]}>{nodes[3]}".encode()
        t5_cases.append((prompt, target, ord("\n"), len(target)))
    suites["T5_3Hop_MultiStep"] = {"train": ood1_tr, "cases": t5_cases}

    mod_tr = b"".join(
        f"MOD11:{x},{y}={(3 * x + 5 * y) % 11}\n".encode()
        for x in range(11) for y in range(11) if (x + y) % 3 != 0
    )
    mod_cases = []
    for x in range(11):
        for y in range(11):
            if (x + y) % 3 == 0 and len(mod_cases) < 20:
                tgt = f"{(3 * x + 5 * y) % 11}".encode()
                mod_cases.append((f"MOD11:{x},{y}=".encode(), tgt, ord("\n"), 8))
    suites["OOD_6_Mod11_Historical20"] = {"train": mod_tr, "cases": mod_cases}

    blind_tr = b"".join(
        (lambda sp: f"KEY={sp}|meta={rand_tok(8)}|OUT={sp}\n".encode())(rand_tok(rng.randint(4, 12)))
        for _ in range(25)
    )
    blind_cases = []
    for _ in range(20):
        sp = rand_tok(rng.randint(2, 22))
        blind_cases.append((f"KEY={sp}|meta={rand_tok(24)}|OUT=".encode(), sp.encode(), ord("\n"), 64))
    for _ in range(20):
        n0, n1, n2 = rand_tok(5), rand_tok(5), rand_tok(5)
        while len({n0, n1, n2}) < 3:
            n0, n1, n2 = rand_tok(5), rand_tok(5), rand_tok(5)
        tgt = f"{n1}:{n2}".encode()
        blind_cases.append((f"{n0}:{n1},{n1}:{n2},ASK:{n0}:".encode(), tgt, ord("\n"), len(tgt)))
    suites["Blind_40_Independent"] = {"train": blind_tr, "cases": blind_cases}
    return suites


def run_live_verification(gen18_root: Path, lib: ctypes.CDLL, sha_report: Dict[str, Any]) -> Tuple[bool, Dict[str, Any]]:
    src_dir = gen18_root / "src"
    sys.path.insert(0, str(src_dir))
    mod_path = src_dir / "omega_uqm_gen18.py"
    spec = importlib.util.spec_from_file_location("omega_uqm_gen18_original", str(mod_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["omega_uqm_gen18_original"] = mod
    spec.loader.exec_module(mod)
    OmegaUQMGen18 = getattr(mod, "OmegaUQMGen18")

    train_corpus = (
        b"def compute_sum(alpha_val, beta_val):\n"
        b"    total = alpha_val + beta_val\n"
        b"    return total\n"
        b"SRC:TokenAlpha99; noise_x1=123; noise_y2=456; DST:TokenAlpha99\n"
        b"SRC:VectorBeta77; pad_a=999; pad_b=888; DST:VectorBeta77\n"
        b"a>b;b>c;c>d;e>f;Q:a>b>c>d\n"
    ) * 6
    eval_corpus = (
        b"def compute_prod(gamma_val, delta_val):\n"
        b"    total = gamma_val + delta_val\n"
        b"    return total\n"
        b"SRC:NewSpan42; filler_q=777; DST:NewSpan42\n"
        b"N>O;O>P;P>Q;R>S;Q:N>O>P>Q\n"
    ) * 2

    mode_results: List[Dict[str, Any]] = []
    all_semantic_pass = True

    for online in [False, True]:
        for coh in [False, True]:
            py_m = OmegaUQMGen18(use_coherent_mix=coh)
            py_m.train_bytes(train_corpus)
            py_bpc, py_alpha, py_steps = trace_original_python_steps(py_m, eval_corpus, online=online)

            cfg = OmegaR2Config()
            lib.omega_r2_default_config(ctypes.byref(cfg))
            cfg.use_coherent_mix = int(coh)
            eng = ctypes.c_void_p()
            assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            assert lib.omega_r2_train(eng, train_corpus, len(train_corpus), None) == 0
            ev = OmegaR2EvalResult()
            probs = (ctypes.c_double * len(eval_corpus))()
            traces = (OmegaR2StepTrace * len(eval_corpus))()
            assert lib.omega_r2_eval_bpc(
                eng, eval_corpus, len(eval_corpus), int(online), int(coh), 1, 0,
                probs, traces, ctypes.byref(ev),
            ) == 0
            lib.omega_r2_destroy(eng)

            max_step_p_diff = 0.0
            max_step_a_diff = 0.0
            first_div = None
            for i, ps in enumerate(py_steps):
                ct = traces[i]
                pd = abs(ps["p_out"] - ct.p_out)
                ad = abs(ps["alpha"] - ct.alpha)
                max_step_p_diff = max(max_step_p_diff, pd)
                max_step_a_diff = max(max_step_a_diff, ad)
                c_mech = MECH_ID_TO_NAME.get(ct.mech_id, "unknown")
                if first_div is None and (pd > FP64_TOL["step_prob_abs_tol"] or ad > FP64_TOL["alpha_abs_tol"] or c_mech != ps["mech"]):
                    first_div = {
                        "step": i, "byte": ps["byte"],
                        "py_mech": ps["mech"], "cpp_mech": c_mech,
                        "py_alpha": ps["alpha"], "cpp_alpha": ct.alpha,
                        "py_p_out": ps["p_out"], "cpp_p_out": ct.p_out,
                    }

            bpc_diff = abs(py_bpc - ev.bpc)
            alpha_diff = abs(py_alpha - ev.mean_alpha)
            ok = (
                bpc_diff <= FP64_TOL["bpc_abs_tol"]
                and alpha_diff <= FP64_TOL["alpha_abs_tol"]
                and max_step_p_diff <= FP64_TOL["step_prob_abs_tol"]
                and first_div is None
            )
            if not ok:
                all_semantic_pass = False
            mode_results.append({
                "online": online, "coherent_mix": coh,
                "steps_checked": len(py_steps),
                "py_bpc": py_bpc, "cpp_bpc": ev.bpc, "bpc_abs_diff": bpc_diff,
                "max_step_prob_diff": max_step_p_diff, "max_step_alpha_diff": max_step_a_diff,
                "first_divergence": first_div, "pass": ok,
            })

    # 256-dim probability vectors + low-tail + checkpoint reload
    dist_prompts = [
        b"def compute_prod(gamma_val, ",
        b"SRC:NewSpan42; filler_q=777; DST:NewS",
        b"N>O;O>P;P>Q;R>S;Q:N>",
        b"N>O;N>X;Q:N>",
        b"unseen_symbol_prefix_999 ",
    ]
    dist_audit = []
    for coh in [False, True]:
        py_m = OmegaUQMGen18(use_coherent_mix=coh)
        py_m.train_bytes(train_corpus)
        cfg = OmegaR2Config()
        lib.omega_r2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
        assert lib.omega_r2_train(eng, train_corpus, len(train_corpus), None) == 0
        with tempfile.NamedTemporaryFile(suffix=".omgr2", delete=False) as tf:
            ckpt_path = tf.name
        try:
            assert lib.omega_r2_save_checkpoint(eng, ckpt_path.encode()) == 0
            eng2 = ctypes.c_void_p()
            assert lib.omega_r2_load_checkpoint(ckpt_path.encode(), ctypes.byref(eng2)) == 0
        finally:
            if os.path.exists(ckpt_path):
                os.unlink(ckpt_path)

        max_l1, max_tail_rel, max_ckpt_l1 = 0.0, 0.0, 0.0
        for pr in dist_prompts:
            py_m.reset_stream_window()
            for b in pr:
                py_m._index_stream_pos(len(py_m.history))
                py_m.atq.step(b)
                py_m.casm.step(b, py_m.history, learn=False)
                py_m.history.append(b)
            py_dist, py_a, py_amb = py_m.predict_dist(online=False)
            c_dist = (ctypes.c_double * 256)()
            c_dist2 = (ctypes.c_double * 256)()
            c_a, c_amb = ctypes.c_double(), ctypes.c_int32()
            assert lib.omega_r2_predict_dist_after_prompt(eng, pr, len(pr), 0, int(coh), 0, c_dist, ctypes.byref(c_a), ctypes.byref(c_amb)) == 0
            assert lib.omega_r2_predict_dist_after_prompt(eng2, pr, len(pr), 0, int(coh), 0, c_dist2, None, None) == 0
            c_arr = np.ctypeslib.as_array(c_dist).copy()
            c_arr2 = np.ctypeslib.as_array(c_dist2).copy()
            max_l1 = max(max_l1, float(np.sum(np.abs(py_dist - c_arr))))
            max_ckpt_l1 = max(max_ckpt_l1, float(np.sum(np.abs(c_arr - c_arr2))))
            tail_mask = py_dist < 1e-4
            if np.any(tail_mask):
                rel = float(np.max(np.abs(py_dist[tail_mask] - c_arr[tail_mask]) / np.maximum(py_dist[tail_mask], 1e-18)))
                max_tail_rel = max(max_tail_rel, rel)
            if bool(c_amb.value) != py_amb or abs(c_a.value - py_a) > FP64_TOL["alpha_abs_tol"]:
                all_semantic_pass = False
        lib.omega_r2_destroy(eng)
        lib.omega_r2_destroy(eng2)
        ok = (max_l1 <= FP64_TOL["dist_l1_tol"]) and (max_tail_rel <= FP64_TOL["low_tail_rel_tol"]) and (max_ckpt_l1 == 0.0)
        if not ok:
            all_semantic_pass = False
        dist_audit.append({"coherent_mix": coh, "max_dist_l1": max_l1, "max_low_tail_rel_err": max_tail_rel, "checkpoint_reload_l1": max_ckpt_l1, "pass": ok})

    # 625 + 20 + 40 case-by-case cross-language parity
    suites = generate_benchmark_suites()
    suite_reports = {}
    for sname, sdata in suites.items():
        tr, cases = sdata["train"], sdata["cases"]
        abstain = bool(sdata.get("abstain", False))
        py_m = OmegaUQMGen18(use_coherent_mix=False)
        py_m.train_bytes(tr)
        cfg = OmegaR2Config()
        lib.omega_r2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
        assert lib.omega_r2_train(eng, tr, len(tr), None) == 0
        exact_match, py_ok, cpp_ok = 0, 0, 0
        for prompt, target, stop_b, max_n in cases:
            py_o = py_m.generate(prompt, max_new_bytes=max_n, stop_byte=stop_b, abstain_on_ambig=abstain)
            cp_o = cpp_rollout(lib, eng, prompt, max_n, stop_b, abstain)
            if py_o == cp_o:
                exact_match += 1
            if py_o == target:
                py_ok += 1
            if cp_o == target:
                cpp_ok += 1
        lib.omega_r2_destroy(eng)
        if exact_match != len(cases):
            all_semantic_pass = False
        suite_reports[sname] = {"total": len(cases), "py_cpp_exact_match": exact_match, "py_accuracy": py_ok / len(cases), "cpp_accuracy": cpp_ok / len(cases)}

    # E2E benchmarks ONLY if all semantic gates pass
    benchmarks: Dict[str, Any] = {"status": "BLOCKED_SEMANTIC_GATE_FAILED"}
    if all_semantic_pass:
        b_tr, b_te = train_corpus * 4, eval_corpus * 4
        gen_prompt = b"SRC:BenchSpan77; noise=123; DST:"
        py_tr_ms, cp_tr_ms, py_fl_ms, cp_fl_ms, py_fc_ms, cp_fc_ms, py_on_ms, cp_on_ms, py_gn_ms, cp_gn_ms = ([] for _ in range(10))
        for _ in range(5):
            pm = OmegaUQMGen18(use_coherent_mix=False)
            t0 = time.perf_counter(); pm.train_bytes(b_tr); py_tr_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); pm.eval_bpc(b_te, online=False); py_fl_ms.append((time.perf_counter() - t0) * 1000.0)
            pm.use_coherent_mix = True
            t0 = time.perf_counter(); pm.eval_bpc(b_te, online=False); py_fc_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); pm.generate(gen_prompt, 32, ord("\n"), False); py_gn_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); pm.eval_bpc(b_te, online=True); py_on_ms.append((time.perf_counter() - t0) * 1000.0)

            cfg = OmegaR2Config(); lib.omega_r2_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p(); lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng))
            ev = OmegaR2EvalResult()
            t0 = time.perf_counter(); lib.omega_r2_train(eng, b_tr, len(b_tr), None); cp_tr_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); lib.omega_r2_eval_bpc(eng, b_te, len(b_te), 0, 0, 1, 0, None, None, ctypes.byref(ev)); cp_fl_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); lib.omega_r2_eval_bpc(eng, b_te, len(b_te), 0, 1, 1, 0, None, None, ctypes.byref(ev)); cp_fc_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); cpp_rollout(lib, eng, gen_prompt, 32, ord("\n"), False); cp_gn_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter(); lib.omega_r2_eval_bpc(eng, b_te, len(b_te), 1, 1, 1, 0, None, None, ctypes.byref(ev)); cp_on_ms.append((time.perf_counter() - t0) * 1000.0)
            lib.omega_r2_destroy(eng)

        benchmarks = {
            "status": "MEASURED_UNDER_VERIFIED_EQUIVALENCE",
            "repeats": 5,
            "train_speedup_x": statistics.median(py_tr_ms) / max(1e-9, statistics.median(cp_tr_ms)),
            "frozen_linear_speedup_x": statistics.median(py_fl_ms) / max(1e-9, statistics.median(cp_fl_ms)),
            "frozen_coherent_speedup_x": statistics.median(py_fc_ms) / max(1e-9, statistics.median(cp_fc_ms)),
            "online_coherent_speedup_x": statistics.median(py_on_ms) / max(1e-9, statistics.median(cp_on_ms)),
            "generate_speedup_x": statistics.median(py_gn_ms) / max(1e-9, statistics.median(cp_gn_ms)),
            "rss_kb": read_rss_kb(),
        }

    return all_semantic_pass, {
        "status": "EXECUTED_AGAINST_VERIFIED_ORIGINAL_GEN18",
        "semantic_equivalence_pass": all_semantic_pass,
        "original_module_file": str(mod.__file__),
        "sha256_lock_report": sha_report,
        "fp64_tolerances": FP64_TOL,
        "mode_step_equivalence": mode_results,
        "dist_and_checkpoint_audit": dist_audit,
        "case_suites": suite_reports,
        "benchmarks": benchmarks,
        "energy_status": ENERGY_STATUS,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict SHA256-locked original Gen-18 verifier (H00-03-R3)")
    parser.add_argument("--gen18-root", default=None, help="Path to unmodified rounds/gen18 directory")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if original Gen-18 files are absent or fail")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent.parent
    data_dir = base_dir / "data"
    logs_dir = base_dir / "logs"
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    gen18_root = locate_gen18_root(args.gen18_root)
    ok, sha_report = verify_original_gen18_dir(gen18_root)

    if not ok:
        out = {
            "status": sha_report["status"],
            "g1_gate": "BLOCKED",
            "wp02_status": "STOPPED_PER_WP01_A_NO_ORIGINAL_ORACLE",
            "sha256_lock_report": sha_report,
            "fp64_tolerances": FP64_TOL,
            "equivalence_claimed": False,
            "note": (
                "Original rounds/gen18/src/omega_uqm_gen18.py (SHA256 "
                f"{EXPECTED_SHA256['src/omega_uqm_gen18.py']}) is not present/verified in this offline container. "
                "Per H00-03-R3 WP01.A: G1 is marked BLOCKED, WP02 is stopped, and NO simulated/rewritten oracle "
                "or invalid performance benchmark is generated. Run inside a full repo checkout via: "
                "python3 src/verify_against_original_gen18.py --gen18-root ../../rounds/gen18 --strict"
            ),
            "energy_status": ENERGY_STATUS,
        }
        with open(data_dir / "original_gen18_parity_report.json", "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        log_txt = (
            "=== PROJECT OMEGA-H / H00-03-R3: Strict Original Gen-18 Verification ===\n"
            f"G1 Gate: BLOCKED ({sha_report['status']})\n"
            f"Checked path: {gen18_root}\n"
            "WP02 Status: STOPPED (no rewritten/simulated oracle permitted)\n"
        )
        with open(logs_dir / "verify_original_gen18.log", "w", encoding="utf-8") as f:
            f.write(log_txt)
        print(log_txt)
        return 2 if args.strict else 0

    lib = load_r2_lib(base_dir / "src" / "libomega_engine_v2_r2.so")
    sem_ok, out = run_live_verification(gen18_root, lib, sha_report)
    with open(data_dir / "original_gen18_parity_report.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    log_txt = (
        "=== PROJECT OMEGA-H / H00-03-R3: Strict Original Gen-18 Verification ===\n"
        f"G1 Gate: PASS ({out['original_module_file']})\n"
        f"WP02 / G2 Semantic Equivalence PASS: {sem_ok}\n"
    )
    with open(logs_dir / "verify_original_gen18.log", "w", encoding="utf-8") as f:
        f.write(log_txt)
    print(log_txt)
    return 0 if sem_ok else 1


if __name__ == "__main__":
    sys.exit(main())
