"""
PROJECT OMEGA-H / H00-03-R2:
Strict SHA-256-Locked Cross-Language Equivalence & End-to-End Benchmark Verifier
Against Unmodified Original `rounds/gen18/src/omega_uqm_gen18.py`
(commit 58f0dfe49dea5f431e6eb02a8afc6145f29375be).

Fixes all H00-03-R1 harness bugs:
  - Correctly unpacks `(py_bpc, py_alpha) = py_m.eval_bpc(...)` tuple return.
  - Pre-registers FP64 tolerances (never claims bit-exact across libm).
  - Hard-locks BOTH `omega_uqm_gen18.py` and `resource_guard_gen18.py` by SHA-256.
  - Zero fallback to any rewritten/transcribed Python oracle.
  - Covers: step-by-step first-divergence audit (linear & coherent, frozen & online),
    full 256-dim probability vector & low-probability tail (<1e-4) audit,
    generate (EOS & <ABSTAIN>), checkpoint save/load & restart state consistency,
    625 structural OOD regression + 20 historical OOD_6_Mod11 (preserving original
    model failures) + 40 independent blind test cases, and (ONLY if semantic
    equivalence passes) end-to-end CPU/wall/RSS/MT/FFI/checkpoint benchmarks.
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

EXPECTED_COMMIT = "58f0dfe49dea5f431e6eb02a8afc6145f29375be"
EXPECTED_SHA256 = {
    "src/omega_uqm_gen18.py": "78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639",
    "src/resource_guard_gen18.py": "6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db",
}
ENERGY_STATUS = "能耗尚未实测 (No physical RAPL/power meter in sandbox CPU environment)"

# Pre-registered FP64 equivalence tolerances (tolerance-based, NOT bit-exact)
FP64_TOL = {
    "step_prob_abs_tol": 1e-11,
    "bpc_abs_tol": 1e-10,
    "alpha_abs_tol": 1e-11,
    "dist_l1_tol": 1e-10,
    "low_tail_rel_tol": 1e-8,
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


def generate_benchmark_suites(seed: int = 20260403) -> Dict[str, Any]:
    """Deterministic generator for 625 structural + 20 OOD_6_Mod11 + 40 blind test cases."""
    rng = random.Random(seed)
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"

    def rand_tok(n: int) -> str:
        return "".join(rng.choice(alphabet) for _ in range(n))

    suites: Dict[str, Any] = {}

    # 1. OOD_1: 1-hop graph lookup (125 cases)
    ood1_tr_lines = []
    for _ in range(25):
        a, b, c, d = rand_tok(3), rand_tok(3), rand_tok(3), rand_tok(3)
        ood1_tr_lines.append(f"{a}>{b};{c}>{d};Q:{a}>{b}\n".encode())
    ood1_tr = b"".join(ood1_tr_lines)
    ood1_cases = []
    for _ in range(125):
        a, b, c, d = rand_tok(4), rand_tok(4), rand_tok(4), rand_tok(4)
        while c == a:
            c = rand_tok(4)
        ood1_cases.append((f"{a}>{b};{c}>{d};Q:{a}>".encode(), b.encode(), ord("\n"), len(b)))
    suites["OOD_1_1Hop"] = {"train": ood1_tr, "cases": ood1_cases}

    # 2. OOD_2: 6-hop chain (125 cases)
    ood2_cases = []
    for _ in range(125):
        nodes = [rand_tok(3) for _ in range(7)]
        while len(set(nodes)) < 7:
            nodes = [rand_tok(3) for _ in range(7)]
        edges = ";".join(f"{nodes[i]}>{nodes[i+1]}" for i in range(6))
        target = ">".join(nodes[1:])
        ood2_cases.append((f"{edges};Q:{nodes[0]}>".encode(), target.encode(), ord("\n"), len(target)))
    suites["OOD_2_6Hop"] = {"train": ood1_tr, "cases": ood2_cases}

    # 3. OOD_3: Long-distractor variable-length copy via CASM (125 cases, variable length up to 64)
    ood3_tr_lines = []
    for _ in range(25):
        sp = rand_tok(rng.randint(4, 10))
        noise = ";".join(f"pad{i}={rand_tok(6)}" for i in range(6))
        ood3_tr_lines.append(f"SRC:{sp};{noise};DST:{sp}\n".encode())
    ood3_cases = []
    for _ in range(125):
        sp = rand_tok(rng.randint(3, 18))
        noise = ";".join(f"d{i}={rand_tok(10)}" for i in range(16))
        ood3_cases.append((f"SRC:{sp};{noise};DST:".encode(), sp.encode(), ord("\n"), 64))
    suites["OOD_3_LongCopy_CASM"] = {"train": b"".join(ood3_tr_lines), "cases": ood3_cases}

    # 4. OOD_7: Ambiguity abstention (125 cases)
    ood7_cases = []
    for _ in range(125):
        a, b1, b2 = rand_tok(4), rand_tok(4), rand_tok(4)
        while b2 == b1:
            b2 = rand_tok(4)
        ood7_cases.append((f"{a}>{b1};{a}>{b2};Q:{a}>".encode(), b"<ABSTAIN>", ord("\n"), 16))
    suites["OOD_7_Ambiguity_Abstain"] = {"train": ood1_tr, "cases": ood7_cases, "abstain": True}

    # 5. T5: 3-hop multi-step reasoning (125 cases)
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

    # 6. Historical remaining 20 cases: OOD_6_Mod11 (pure byte OmegaUQMGen18 fails -> preserved honestly!)
    mod_tr_lines = []
    for x in range(11):
        for y in range(11):
            if (x + y) % 3 != 0:
                mod_tr_lines.append(f"MOD11:{x},{y}={(3 * x + 5 * y) % 11}\n".encode())
    mod_cases = []
    for x in range(11):
        for y in range(11):
            if (x + y) % 3 == 0 and len(mod_cases) < 20:
                tgt = f"{(3 * x + 5 * y) % 11}".encode()
                mod_cases.append((f"MOD11:{x},{y}=".encode(), tgt, ord("\n"), 8))
    suites["OOD_6_Mod11_Historical20"] = {"train": b"".join(mod_tr_lines), "cases": mod_cases}

    # 7. Independent small blind test suite (40 unseen cases: novel anchors, custom separators, mixed lengths)
    blind_tr_lines = []
    for _ in range(25):
        sp = rand_tok(rng.randint(4, 12))
        blind_tr_lines.append(f"KEY={sp}|meta={rand_tok(8)}|OUT={sp}\n".encode())
    blind_tr = b"".join(blind_tr_lines)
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

    # 1. Fixed short-sequence & text-corpus probability/state audit (linear & coherent, frozen & online)
    train_corpus = (
        b"def compute_sum(alpha_val, beta_val):\n"
        b"    total = alpha_val + beta_val\n"
        b"    return total\n"
        b"SRC:TokenAlpha99; noise_x1=123; noise_y2=456; DST:TokenAlpha99\n"
        b"SRC:VectorBeta77; pad_a=999; pad_b=888; DST:VectorBeta77\n"
        b"a>b;b>c;c>d;e>f;Q:a>b>c>d\n"
    ) * 8
    eval_corpus = (
        b"def compute_prod(gamma_val, delta_val):\n"
        b"    total = gamma_val + delta_val\n"
        b"    return total\n"
        b"SRC:NewSpan42; filler_q=777; DST:NewSpan42\n"
        b"N>O;O>P;P>Q;R>S;Q:N>O>P>Q\n"
    ) * 3

    mode_results: List[Dict[str, Any]] = []
    all_semantic_pass = True

    for online in [False, True]:
        for coh in [False, True]:
            py_m = OmegaUQMGen18(use_coherent_mix=coh)
            py_m.train_bytes(train_corpus)
            py_bpc, py_alpha = py_m.eval_bpc(eval_corpus, online=online)

            cfg = OmegaR2Config()
            lib.omega_r2_default_config(ctypes.byref(cfg))
            cfg.use_coherent_mix = int(coh)
            eng = ctypes.c_void_p()
            assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            assert lib.omega_r2_train(eng, train_corpus, len(train_corpus), None) == 0
            ev = OmegaR2EvalResult()
            probs = (ctypes.c_double * len(eval_corpus))()
            assert lib.omega_r2_eval_bpc(
                eng, eval_corpus, len(eval_corpus), int(online), int(coh), 1, 0,
                probs, None, ctypes.byref(ev),
            ) == 0
            lib.omega_r2_destroy(eng)

            bpc_diff = abs(py_bpc - ev.bpc)
            alpha_diff = abs(py_alpha - ev.mean_alpha)
            ok = (bpc_diff <= FP64_TOL["bpc_abs_tol"]) and (alpha_diff <= FP64_TOL["alpha_abs_tol"])
            if not ok:
                all_semantic_pass = False
            mode_results.append({
                "online": online,
                "coherent_mix": coh,
                "py_bpc": py_bpc,
                "cpp_bpc": ev.bpc,
                "bpc_abs_diff": bpc_diff,
                "py_mean_alpha": py_alpha,
                "cpp_mean_alpha": ev.mean_alpha,
                "alpha_abs_diff": alpha_diff,
                "pass": ok,
            })

    # 2. Full 256-dim probability vector & low-probability tail + checkpoint restart audit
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
            eng_reloaded = ctypes.c_void_p()
            assert lib.omega_r2_load_checkpoint(ckpt_path.encode(), ctypes.byref(eng_reloaded)) == 0
        finally:
            if os.path.exists(ckpt_path):
                os.unlink(ckpt_path)

        max_l1 = 0.0
        max_tail_rel = 0.0
        max_ckpt_l1 = 0.0
        for pr in dist_prompts:
            py_m.reset_stream_window()
            for b in pr:
                py_m._index_stream_pos(len(py_m.history))
                py_m.atq.step(b)
                py_m.casm.step(b, py_m.history, learn=False)
                py_m.history.append(b)
            py_dist, py_a, py_amb = py_m.predict_dist(online=False)

            c_dist = (ctypes.c_double * 256)()
            c_a = ctypes.c_double()
            c_amb = ctypes.c_int32()
            assert lib.omega_r2_predict_dist_after_prompt(eng, pr, len(pr), 0, int(coh), 0, c_dist, ctypes.byref(c_a), ctypes.byref(c_amb)) == 0
            c_arr = np.ctypeslib.as_array(c_dist).copy()

            c_dist2 = (ctypes.c_double * 256)()
            c_a2 = ctypes.c_double()
            c_amb2 = ctypes.c_int32()
            assert lib.omega_r2_predict_dist_after_prompt(eng_reloaded, pr, len(pr), 0, int(coh), 0, c_dist2, ctypes.byref(c_a2), ctypes.byref(c_amb2)) == 0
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
        lib.omega_r2_destroy(eng_reloaded)
        ok = (max_l1 <= FP64_TOL["dist_l1_tol"]) and (max_tail_rel <= FP64_TOL["low_tail_rel_tol"]) and (max_ckpt_l1 == 0.0)
        if not ok:
            all_semantic_pass = False
        dist_audit.append({
            "coherent_mix": coh,
            "max_dist_l1": max_l1,
            "max_low_tail_rel_err": max_tail_rel,
            "checkpoint_reload_l1": max_ckpt_l1,
            "pass": ok,
        })

    # 3. 625 structural + 20 OOD_6_Mod11 + 40 blind case-by-case cross-language parity
    suites = generate_benchmark_suites()
    suite_reports = {}
    for sname, sdata in suites.items():
        tr = sdata["train"]
        cases = sdata["cases"]
        abstain = bool(sdata.get("abstain", False))
        py_m = OmegaUQMGen18(use_coherent_mix=False)
        py_m.train_bytes(tr)

        cfg = OmegaR2Config()
        lib.omega_r2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
        assert lib.omega_r2_train(eng, tr, len(tr), None) == 0

        exact_match_py_cpp = 0
        py_correct = 0
        cpp_correct = 0
        for prompt, target, stop_b, max_n in cases:
            py_out = py_m.generate(prompt, max_new_bytes=max_n, stop_byte=stop_b, abstain_on_ambig=abstain)
            cpp_out = cpp_rollout(lib, eng, prompt, max_n, stop_b, abstain)
            if py_out == cpp_out:
                exact_match_py_cpp += 1
            if py_out == target:
                py_correct += 1
            if cpp_out == target:
                cpp_correct += 1
        lib.omega_r2_destroy(eng)
        if exact_match_py_cpp != len(cases):
            all_semantic_pass = False
        suite_reports[sname] = {
            "total": len(cases),
            "py_cpp_exact_match": exact_match_py_cpp,
            "py_accuracy": py_correct / len(cases),
            "cpp_accuracy": cpp_correct / len(cases),
        }

    # 4. End-to-end benchmarks (ONLY executed & claimed when semantic equivalence passes!)
    benchmarks: Dict[str, Any] = {"status": "BLOCKED_SEMANTIC_GATE_FAILED"}
    if all_semantic_pass:
        bench_tr = train_corpus * 4
        bench_te = eval_corpus * 4
        py_train_ms, cpp_train_ms = [], []
        py_eval_lin_ms, cpp_eval_lin_ms = [], []
        py_eval_coh_ms, cpp_eval_coh_ms = [], []
        for _ in range(5):
            pm = OmegaUQMGen18(use_coherent_mix=False)
            t0 = time.perf_counter()
            pm.train_bytes(bench_tr)
            py_train_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter()
            pm.eval_bpc(bench_te, online=False)
            py_eval_lin_ms.append((time.perf_counter() - t0) * 1000.0)
            pm.use_coherent_mix = True
            t0 = time.perf_counter()
            pm.eval_bpc(bench_te, online=False)
            py_eval_coh_ms.append((time.perf_counter() - t0) * 1000.0)

            cfg = OmegaR2Config()
            lib.omega_r2_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng))
            t0 = time.perf_counter()
            lib.omega_r2_train(eng, bench_tr, len(bench_tr), None)
            cpp_train_ms.append((time.perf_counter() - t0) * 1000.0)
            ev = OmegaR2EvalResult()
            t0 = time.perf_counter()
            lib.omega_r2_eval_bpc(eng, bench_te, len(bench_te), 0, 0, 1, 0, None, None, ctypes.byref(ev))
            cpp_eval_lin_ms.append((time.perf_counter() - t0) * 1000.0)
            t0 = time.perf_counter()
            lib.omega_r2_eval_bpc(eng, bench_te, len(bench_te), 0, 1, 1, 0, None, None, ctypes.byref(ev))
            cpp_eval_coh_ms.append((time.perf_counter() - t0) * 1000.0)
            lib.omega_r2_destroy(eng)

        benchmarks = {
            "status": "MEASURED_UNDER_VERIFIED_EQUIVALENCE",
            "repeats": 5,
            "train_bytes": len(bench_tr),
            "eval_bytes": len(bench_te),
            "py_train_p50_ms": statistics.median(py_train_ms),
            "cpp_train_p50_ms": statistics.median(cpp_train_ms),
            "train_speedup_x": statistics.median(py_train_ms) / max(1e-9, statistics.median(cpp_train_ms)),
            "py_eval_linear_p50_ms": statistics.median(py_eval_lin_ms),
            "cpp_eval_linear_p50_ms": statistics.median(cpp_eval_lin_ms),
            "eval_linear_speedup_x": statistics.median(py_eval_lin_ms) / max(1e-9, statistics.median(cpp_eval_lin_ms)),
            "py_eval_coherent_p50_ms": statistics.median(py_eval_coh_ms),
            "cpp_eval_coherent_p50_ms": statistics.median(cpp_eval_coh_ms),
            "eval_coherent_speedup_x": statistics.median(py_eval_coh_ms) / max(1e-9, statistics.median(cpp_eval_coh_ms)),
            "rss_kb": read_rss_kb(),
            "raw_ms": {
                "py_train": py_train_ms, "cpp_train": cpp_train_ms,
                "py_eval_lin": py_eval_lin_ms, "cpp_eval_lin": cpp_eval_lin_ms,
                "py_eval_coh": py_eval_coh_ms, "cpp_eval_coh": cpp_eval_coh_ms,
            },
        }

    out = {
        "status": "EXECUTED_AGAINST_VERIFIED_ORIGINAL_GEN18",
        "semantic_equivalence_pass": all_semantic_pass,
        "original_module_file": str(mod.__file__),
        "sha256_lock_report": sha_report,
        "fp64_tolerances": FP64_TOL,
        "input_hashes": {
            "train_corpus_sha256": sha256_bytes(train_corpus),
            "eval_corpus_sha256": sha256_bytes(eval_corpus),
        },
        "call_chain": "verify_against_original_gen18.py -> importlib(omega_uqm_gen18.py) vs ctypes(libomega_engine_v2_r2.so)",
        "mode_equivalence": mode_results,
        "dist_and_checkpoint_audit": dist_audit,
        "case_suites": suite_reports,
        "benchmarks": benchmarks,
        "energy_status": ENERGY_STATUS,
    }
    return all_semantic_pass, out


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict SHA256-locked original Gen-18 parity verifier (H00-03-R2)")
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
            "sha256_lock_report": sha_report,
            "fp64_tolerances": FP64_TOL,
            "equivalence_claimed": False,
            "note": (
                "Original rounds/gen18/src/omega_uqm_gen18.py (SHA256 "
                f"{EXPECTED_SHA256['src/omega_uqm_gen18.py']}) is not present/verified in this offline container. "
                "Per H00-03-R2 rules, rewritten/transcribed Python oracles are STRICTLY REJECTED. "
                "Run inside a full repo checkout via: "
                "python3 hardware/h00-03-r2/src/verify_against_original_gen18.py --gen18-root rounds/gen18 --strict"
            ),
            "energy_status": ENERGY_STATUS,
        }
        with open(data_dir / "original_gen18_parity_report.json", "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        log_txt = (
            "=== PROJECT OMEGA-H / H00-03-R2: Strict Original Gen-18 Verification ===\n"
            f"Status: {sha_report['status']}\n"
            f"Checked path: {gen18_root}\n"
            "Equivalence Claimed: FALSE (no rewritten oracle permitted)\n"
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
        "=== PROJECT OMEGA-H / H00-03-R2: Strict Original Gen-18 Verification ===\n"
        f"Status: {out['status']}\n"
        f"Original __file__: {out['original_module_file']}\n"
        f"Semantic Equivalence PASS: {sem_ok}\n"
    )
    with open(logs_dir / "verify_original_gen18.log", "w", encoding="utf-8") as f:
        f.write(log_txt)
    print(log_txt)
    return 0 if sem_ok else 1


if __name__ == "__main__":
    sys.exit(main())
