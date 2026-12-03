"""
PROJECT OMEGA-H / H00-02 (Part 1 & 2):
End-to-End Correctness, Precision, Throughput, Memory & Reasoning Comparison:
  - Real Gen-17 Open Corpora (Real_English_Prose, Real_Python_Code, Real_C_Headers)
  - Full End-to-End C++17 Engine (libomega_engine.so, incl. FFI + init) vs Python Reference
  - Full-Model Precision Audit (FP64 vs FP32 vs BF16_SIM)
  - Structural & OOD Multi-Step Reasoning (T5_3Hop, OOD_1, OOD_2 across 5 seeds)
  - Bit-Exact Binary Checkpoint Round-Trip
  - Overflow-Safe Wide-Integer Contraction (__int128 fast path + >128-bit BigInt fallback)
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import datetime
import doctest
import inspect
import json
import math
import os
import pydoc
import random
import resource
import sys
import tarfile
import time
import typing
import zipfile
import _pydecimal
from typing import Any, Dict, List, Tuple

import numpy as np

H00_01_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/omega_h_h00_01_pkg/hardware/h00-01/src"
GEN15_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/gen15_pkg/rounds/gen15/src"
sys.path.insert(0, H00_01_SRC)
sys.path.insert(0, GEN15_SRC)

from gen16_workload_profiler import ProfiledOmegaUQMGen16, ENERGY_STATUS, read_vm_hwm_bytes
from p1_boundary_solvers import fwht_exact_int


# ---------------------------------------------------------------------------
# C ABI ctypes Wrapper (omega_engine_abi v1.0)
# ---------------------------------------------------------------------------

class OmegaConfig(ctypes.Structure):
    _fields_ = [
        ("max_order", ctypes.c_int32),
        ("max_contexts", ctypes.c_int32),
        ("window_size", ctypes.c_int32),
        ("max_atq_edges", ctypes.c_int32),
        ("max_memory_bytes", ctypes.c_int64),
        ("max_ops", ctypes.c_int64),
        ("use_atq", ctypes.c_int32),
        ("use_coherent_mix", ctypes.c_int32),
    ]


class OmegaRunStats(ctypes.Structure):
    _fields_ = [
        ("wall_ms", ctypes.c_double),
        ("ppmd_ms", ctypes.c_double),
        ("stabilizer_ms", ctypes.c_double),
        ("anchor_ms", ctypes.c_double),
        ("atq_ms", ctypes.c_double),
        ("gate_mix_ms", ctypes.c_double),
        ("bytes_processed", ctypes.c_uint64),
        ("ops_executed", ctypes.c_uint64),
        ("current_mem_bytes", ctypes.c_uint64),
        ("peak_mem_bytes", ctypes.c_uint64),
        ("evictions", ctypes.c_uint64),
        ("atq_edge_caps_hit", ctypes.c_uint64),
    ]


class OmegaEvalResult(ctypes.Structure):
    _fields_ = [
        ("bpc", ctypes.c_double),
        ("mean_alpha", ctypes.c_double),
        ("tail_underflows", ctypes.c_uint64),
        ("stats", OmegaRunStats),
    ]


def load_omega_engine_lib(so_path: str) -> ctypes.CDLL:
    lib = ctypes.CDLL(so_path)
    lib.omega_abi_version.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32)]
    lib.omega_default_config.argtypes = [ctypes.POINTER(OmegaConfig)]
    lib.omega_engine_create.argtypes = [ctypes.POINTER(OmegaConfig), ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_engine_create.restype = ctypes.c_int32
    lib.omega_engine_destroy.argtypes = [ctypes.c_void_p]
    lib.omega_engine_reset_stream.argtypes = [ctypes.c_void_p]

    lib.omega_engine_train.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OmegaRunStats)
    ]
    lib.omega_engine_train.restype = ctypes.c_int32

    lib.omega_engine_eval_bpc.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.POINTER(OmegaEvalResult)
    ]
    lib.omega_engine_eval_bpc.restype = ctypes.c_int32

    lib.omega_engine_eval_batch_mt.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_char_p),
        ctypes.POINTER(ctypes.c_size_t),
        ctypes.c_size_t,
        ctypes.c_int32,
        ctypes.c_int32,
        ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double),
        ctypes.POINTER(OmegaRunStats),
    ]
    lib.omega_engine_eval_batch_mt.restype = ctypes.c_int32

    lib.omega_engine_rollout.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_char_p
    ]
    lib.omega_engine_rollout.restype = ctypes.c_int32

    lib.omega_engine_save_checkpoint.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.omega_engine_save_checkpoint.restype = ctypes.c_int32
    lib.omega_engine_load_checkpoint.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_engine_load_checkpoint.restype = ctypes.c_int32

    lib.omega_wide_int_fwht_contract.argtypes = [
        ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32)
    ]
    lib.omega_wide_int_fwht_contract.restype = ctypes.c_int32
    return lib


# ---------------------------------------------------------------------------
# Exact Gen-17 Real Open Corpora (strictly disjoint train/test, deduplicated)
# ---------------------------------------------------------------------------

def deduplicate_lines(text: str) -> bytes:
    seen = set()
    out = []
    for line in text.splitlines(keepends=True):
        k = line.strip()
        if not k or k not in seen:
            seen.add(k)
            out.append(line)
    return "".join(out).encode("utf-8", errors="ignore")


def load_gen17_real_corpora() -> Dict[str, Tuple[bytes, bytes]]:
    # 1. Real_English_Prose: doctest, argparse, typing (16KB) vs inspect, pydoc, tarfile (4.5KB)
    en_tr_str = "\n".join(inspect.getdoc(m) or "" for m in (doctest, argparse, typing))
    for m in (doctest, argparse, typing):
        for a in dir(m):
            if not a.startswith("_"):
                d = inspect.getdoc(getattr(m, a))
                if d:
                    en_tr_str += "\n" + d
    en_te_str = "\n".join(inspect.getdoc(m) or "" for m in (inspect, pydoc, tarfile))
    for m in (inspect, pydoc, tarfile):
        for a in dir(m):
            if not a.startswith("_"):
                d = inspect.getdoc(getattr(m, a))
                if d:
                    en_te_str += "\n" + d
    en_tr = deduplicate_lines(en_tr_str)[:16000]
    en_te = deduplicate_lines(en_te_str)[:4500]

    # 2. Real_Python_Code: _pydecimal[:14000] + datetime[:10000] (18KB) vs zipfile[:8000] (5KB)
    py_tr_str = inspect.getsource(_pydecimal)[:14000] + "\n" + inspect.getsource(datetime)[:10000]
    py_te_str = inspect.getsource(zipfile)[:8000]
    py_tr = deduplicate_lines(py_tr_str)[:18000]
    py_te = deduplicate_lines(py_te_str)[:5000]

    # 3. Real_C_Headers: /usr/include/{stdio,stdlib,string}.h (14KB) vs {unistd,signal}.h (4KB)
    def read_headers(names: List[str]) -> str:
        buf = []
        for nm in names:
            p = os.path.join("/usr/include", nm)
            if os.path.exists(p):
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    buf.append(f.read()[:8000])
        return "\n".join(buf)

    c_tr = deduplicate_lines(read_headers(["stdio.h", "stdlib.h", "string.h"]))[:14000]
    c_te = deduplicate_lines(read_headers(["unistd.h", "signal.h"]))[:4000]

    return {
        "Real_English_Prose": (en_tr, en_te),
        "Real_Python_Code": (py_tr, py_te),
        "Real_C_Headers": (c_tr, c_te),
    }


def build_gen17_reasoning_suite(seed: int) -> Dict[str, Tuple[bytes, List[Tuple[bytes, bytes]]]]:
    rng = random.Random(seed)
    tr_syms = list("abcdefghijklm")
    te_syms = list("NOPQRSTUVWXYZ")
    tasks = {}

    # T5_3Hop_MultiStep: 3-hop chain with multi-byte target rollout
    tr5 = bytearray()
    for _ in range(30):
        a, b, c, d, e, f = rng.sample(tr_syms, 6)
        tr5.extend(f"{a}>{b};{b}>{c};{c}>{d};{e}>{f};Q:{a}>{b}>{c}>{d}\n".encode())
    te5 = []
    for _ in range(25):
        a, b, c, d, e, f = rng.sample(te_syms, 6)
        te5.append((f"{a}>{b};{b}>{c};{c}>{d};{e}>{f};Q:{a}>".encode(), f"{b}>{c}>{d}".encode()))
    tasks["T5_3Hop_MultiStep"] = (bytes(tr5), te5)

    # OOD_1: Unseen delimiter '@' & multi-char KV
    tr1 = bytearray()
    for _ in range(30):
        ks = rng.sample(tr_syms, 6)
        tr1.extend(f"{ks[0]}{ks[1]}:{ks[2]}{ks[3]};{ks[4]}:{ks[5]};?{ks[0]}{ks[1]}:{ks[2]}{ks[3]}\n".encode())
    te1 = []
    for _ in range(25):
        ks = rng.sample(te_syms, 6)
        te1.append((f"{ks[0]}{ks[1]}@{ks[2]}{ks[3]};{ks[4]}@{ks[5]};?{ks[0]}{ks[1]}@".encode(), f"{ks[2]}{ks[3]}".encode()))
    tasks["OOD_1_UnseenDelim_MultiCharKV"] = (bytes(tr1), te1)

    # OOD_2: 6-hop shuffled length extrapolation
    te2 = []
    for _ in range(25):
        nodes = rng.sample(te_syms, 7)
        edges = [f"{nodes[i]}#{nodes[i+1]}" for i in range(6)]
        rng.shuffle(edges)
        prompt = (";".join(edges) + f";GO:{nodes[0]}#").encode()
        target = f"{nodes[1]}#{nodes[2]}#{nodes[3]}".encode()
        te2.append((prompt, target))
    tasks["OOD_2_LengthExtrap_6Hop_Shuffled"] = (bytes(tr5), te2)

    return tasks


def run_e2e_benchmarks(src_dir: str, data_dir: str, ckpt_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(ckpt_dir, exist_ok=True)
    so_path = os.path.join(src_dir, "libomega_engine.so")
    lib = load_omega_engine_lib(so_path)

    maj, minv = ctypes.c_int32(0), ctypes.c_int32(0)
    lib.omega_abi_version(ctypes.byref(maj), ctypes.byref(minv))

    log_lines = [
        "=== PROJECT OMEGA-H / H00-02: End-to-End C++17 Engine vs Python Gen-17 Oracle ===",
        f"ABI Version: v{maj.value}.{minv.value} | Compiler: g++ 12.2.0 -O3 -march=native -std=c++17 -pthread",
    ]

    corpora = load_gen17_real_corpora()
    e2e_rows = []
    prec_rows = []
    ckpt_verified = False

    for dom_name, (tr, te) in corpora.items():
        log_lines.append(f"\n--- Domain: {dom_name} (train={len(tr)} B, test={len(te)} B) ---")

        # 1. Python End-to-End Reference
        py_m = ProfiledOmegaUQMGen16()
        t0 = time.perf_counter()
        py_m.reset_stream_window()
        for b in tr:
            py_m.step_predict_and_update(b, update_model=True, online_ev=False, coherent=False)
        py_tr_ms = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        py_m.reset_stream_window()
        bits_l = 0.0
        for b in te:
            bits_l -= math.log2(py_m.step_predict_and_update(b, update_model=False, online_ev=False, coherent=False))
        py_fr_lin_ms = (time.perf_counter() - t0) * 1000.0
        py_fr_lin_bpc = bits_l / len(te)

        t0 = time.perf_counter()
        py_m.reset_stream_window()
        bits_c = 0.0
        for b in te:
            bits_c -= math.log2(py_m.step_predict_and_update(b, update_model=False, online_ev=False, coherent=True))
        py_fr_coh_ms = (time.perf_counter() - t0) * 1000.0
        py_fr_coh_bpc = bits_c / len(te)

        # 2. C++17 End-to-End Engine (INCLUDING full FFI + create + train + eval!)
        cfg = OmegaConfig()
        lib.omega_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        t_ffi0 = time.perf_counter()
        assert lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
        tr_stats = OmegaRunStats()
        assert lib.omega_engine_train(eng, tr, len(tr), ctypes.byref(tr_stats)) == 0
        c_tr_total_ms = (time.perf_counter() - t_ffi0) * 1000.0  # includes create + FFI + train!

        ev_fr_lin = OmegaEvalResult()
        t0 = time.perf_counter()
        assert lib.omega_engine_eval_bpc(eng, te, len(te), 0, 0, 0, ctypes.byref(ev_fr_lin)) == 0
        c_fr_lin_ms = (time.perf_counter() - t0) * 1000.0

        ev_fr_coh64 = OmegaEvalResult()
        t0 = time.perf_counter()
        assert lib.omega_engine_eval_bpc(eng, te, len(te), 0, 1, 0, ctypes.byref(ev_fr_coh64)) == 0
        c_fr_coh64_ms = (time.perf_counter() - t0) * 1000.0

        # Full-Model Precision Audit: FP32 & BF16_SIM on FULL model!
        ev_fr_coh32 = OmegaEvalResult()
        t0 = time.perf_counter()
        assert lib.omega_engine_eval_bpc(eng, te, len(te), 0, 1, 1, ctypes.byref(ev_fr_coh32)) == 0
        c_fr_coh32_ms = (time.perf_counter() - t0) * 1000.0

        ev_fr_coh_bf16 = OmegaEvalResult()
        t0 = time.perf_counter()
        assert lib.omega_engine_eval_bpc(eng, te, len(te), 0, 1, 2, ctypes.byref(ev_fr_coh_bf16)) == 0
        c_fr_coh_bf16_ms = (time.perf_counter() - t0) * 1000.0

        # Online Coherent evaluation (on a fresh trained copy)
        eng_on = ctypes.c_void_p()
        assert lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng_on)) == 0
        assert lib.omega_engine_train(eng_on, tr, len(tr), ctypes.byref(OmegaRunStats())) == 0
        ev_on_coh = OmegaEvalResult()
        t0 = time.perf_counter()
        assert lib.omega_engine_eval_bpc(eng_on, te, len(te), 1, 1, 0, ctypes.byref(ev_on_coh)) == 0
        c_on_coh_ms = (time.perf_counter() - t0) * 1000.0
        lib.omega_engine_destroy(eng_on)

        # Bit-exact binary checkpoint round-trip on Real_Python_Code
        if dom_name == "Real_Python_Code":
            ckpt_path = os.path.join(ckpt_dir, "omega_engine_gen17_python_code.bin")
            assert lib.omega_engine_save_checkpoint(eng, ckpt_path.encode()) == 0
            eng_rel = ctypes.c_void_p()
            assert lib.omega_engine_load_checkpoint(ckpt_path.encode(), ctypes.byref(eng_rel)) == 0
            ev_rel = OmegaEvalResult()
            assert lib.omega_engine_eval_bpc(eng_rel, te, len(te), 0, 1, 0, ctypes.byref(ev_rel)) == 0
            ckpt_verified = (abs(ev_rel.bpc - ev_fr_coh64.bpc) == 0.0)
            log_lines.append(
                f"  [Binary Checkpoint Round-Trip] {os.path.basename(ckpt_path)} ({os.path.getsize(ckpt_path)/1e6:.2f} MB): "
                f"orig={ev_fr_coh64.bpc:.12f}, reload={ev_rel.bpc:.12f}, bit_exact={ckpt_verified}"
            )
            lib.omega_engine_destroy(eng_rel)

        # C++ per-operator remaining hotspot breakdown (Frozen Coherent FP64)
        st = ev_fr_coh64.stats
        tot_op = max(st.ppmd_ms + st.stabilizer_ms + st.anchor_ms + st.atq_ms + st.gate_mix_ms, 1e-6)
        c_hotspots = {
            "ppmd": round(100.0 * st.ppmd_ms / tot_op, 1),
            "stabilizer": round(100.0 * st.stabilizer_ms / tot_op, 1),
            "anchor": round(100.0 * st.anchor_ms / tot_op, 1),
            "atq": round(100.0 * st.atq_ms / tot_op, 1),
            "gate_mix": round(100.0 * st.gate_mix_ms / tot_op, 1),
        }

        log_lines.append(
            f"  Train End-to-End      : Py={py_tr_ms:8.1f}ms | C++17={c_tr_total_ms:6.2f}ms (Speedup={py_tr_ms/c_tr_total_ms:6.1f}x, Mem={tr_stats.peak_mem_bytes/1e6:.2f}MB)"
        )
        log_lines.append(
            f"  Frozen Linear         : Py={py_fr_lin_bpc:.4f} BPC ({py_fr_lin_ms:6.1f}ms) | "
            f"C++17={ev_fr_lin.bpc:.4f} BPC ({c_fr_lin_ms:5.2f}ms, {py_fr_lin_ms/c_fr_lin_ms:5.1f}x)"
        )
        log_lines.append(
            f"  Frozen Coherent (FP64): Py={py_fr_coh_bpc:.4f} BPC ({py_fr_coh_ms:6.1f}ms) | "
            f"C++17={ev_fr_coh64.bpc:.4f} BPC ({c_fr_coh64_ms:5.2f}ms, {py_fr_coh_ms/c_fr_coh64_ms:5.1f}x, {(len(te)/1e6)/(c_fr_coh64_ms/1e3):.2f} MB/s)"
        )
        log_lines.append(
            f"  Online Coherent (FP64): C++17={ev_on_coh.bpc:.4f} BPC ({c_on_coh_ms:5.2f}ms) | "
            f"Remaining C++ Hotspots (%): {c_hotspots}"
        )
        log_lines.append(
            f"  Full-Model Precision  : FP64={ev_fr_coh64.bpc:.6f} | "
            f"FP32={ev_fr_coh32.bpc:.6f} (delta={ev_fr_coh32.bpc-ev_fr_coh64.bpc:+.2e}, {c_fr_coh32_ms:.2f}ms) | "
            f"BF16={ev_fr_coh_bf16.bpc:.6f} (delta={ev_fr_coh_bf16.bpc-ev_fr_coh64.bpc:+.2e}, uf={ev_fr_coh_bf16.tail_underflows})"
        )

        e2e_rows.append({
            "domain": dom_name,
            "train_bytes": len(tr),
            "test_bytes": len(te),
            "py_train_ms": round(py_tr_ms, 2),
            "cpp_train_ms": round(c_tr_total_ms, 2),
            "train_speedup_x": round(py_tr_ms / c_tr_total_ms, 1),
            "py_frozen_coh_bpc": round(py_fr_coh_bpc, 4),
            "cpp_frozen_coh_bpc": round(ev_fr_coh64.bpc, 4),
            "py_frozen_coh_ms": round(py_fr_coh_ms, 2),
            "cpp_frozen_coh_ms": round(c_fr_coh64_ms, 2),
            "frozen_coh_speedup_x": round(py_fr_coh_ms / c_fr_coh64_ms, 1),
            "cpp_online_coh_bpc": round(ev_on_coh.bpc, 4),
            "cpp_online_coh_ms": round(c_on_coh_ms, 2),
            "cpp_peak_mem_mb": round(tr_stats.peak_mem_bytes / 1e6, 2),
            "cpp_hotspot_ppmd_pct": c_hotspots["ppmd"],
            "cpp_hotspot_stab_pct": c_hotspots["stabilizer"],
            "cpp_hotspot_anchor_pct": c_hotspots["anchor"],
            "cpp_hotspot_atq_pct": c_hotspots["atq"],
            "cpp_hotspot_gatemix_pct": c_hotspots["gate_mix"],
            "energy_status": ENERGY_STATUS,
        })
        prec_rows.append({
            "domain": dom_name,
            "fp64_bpc": round(ev_fr_coh64.bpc, 6),
            "fp32_bpc": round(ev_fr_coh32.bpc, 6),
            "fp32_delta_bpc": round(ev_fr_coh32.bpc - ev_fr_coh64.bpc, 8),
            "bf16_bpc": round(ev_fr_coh_bf16.bpc, 6),
            "bf16_delta_bpc": round(ev_fr_coh_bf16.bpc - ev_fr_coh64.bpc, 8),
            "fp32_ms": round(c_fr_coh32_ms, 2),
            "bf16_ms": round(c_fr_coh_bf16_ms, 2),
            "bf16_tail_underflows": ev_fr_coh_bf16.tail_underflows,
        })
        lib.omega_engine_destroy(eng)

    # 3. End-to-End Structural Reasoning & OOD Rollout (5 seeds x 25 test = 125/task)
    seeds = [42, 137, 256, 512, 1024]
    reason_agg: Dict[str, List[float]] = {}
    log_lines.append("\n[End-to-End C++17 Structural & OOD Multi-Step Reasoning (5 seeds x 25 = 125/task)]")
    for seed in seeds:
        tasks = build_gen17_reasoning_suite(seed)
        for tname, (tr_b, te_pairs) in tasks.items():
            cfg = OmegaConfig()
            lib.omega_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            assert lib.omega_engine_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            assert lib.omega_engine_train(eng, tr_b, len(tr_b), ctypes.byref(OmegaRunStats())) == 0
            exact_hits = 0
            for prompt, target in te_pairs:
                out_buf = ctypes.create_string_buffer(len(target))
                assert lib.omega_engine_rollout(eng, prompt, len(prompt), len(target), 0, out_buf) == 0
                if out_buf.raw == target:
                    exact_hits += 1
            reason_agg.setdefault(tname, []).append(exact_hits / len(te_pairs))
            lib.omega_engine_destroy(eng)

    for tname, accs in reason_agg.items():
        log_lines.append(f"  {tname:34s}: full-rollout exact={100.0*sum(accs)/len(accs):5.1f}%")

    # 4. Overflow-Safe Wide-Integer Contraction Verification (__int128 + >128-bit BigInt fallback!)
    rng = np.random.default_rng(42)
    k = 8
    # Case 1: Safe __int128 path
    A1 = rng.integers(0, 1 << 25, size=1 << k, dtype=np.int64)
    B1 = rng.integers(0, 1 << 25, size=1 << k, dtype=np.int64)
    z_py1 = sum(a * b for a, b in zip(fwht_exact_int(A1.tolist()), fwht_exact_int(B1.tolist()))) >> k
    limbs = (ctypes.c_uint64 * 8)()
    n_limbs, sign, used_fb = ctypes.c_size_t(0), ctypes.c_int32(0), ctypes.c_int32(0)
    assert lib.omega_wide_int_fwht_contract(
        A1.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
        B1.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
        k, limbs, 8, ctypes.byref(n_limbs), ctypes.byref(sign), ctypes.byref(used_fb)
    ) == 0
    z_c1 = sum(limbs[i] << (64 * i) for i in range(n_limbs.value)) * sign.value
    assert z_c1 == z_py1 and used_fb.value == 0

    # Case 2: Forced >128-bit overflow triggering exact BigInt fallback!
    A2 = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
    B2 = rng.integers(1 << 58, 1 << 61, size=1 << k, dtype=np.int64)
    z_py2 = sum(a * b for a, b in zip(fwht_exact_int(A2.tolist()), fwht_exact_int(B2.tolist()))) >> k
    assert lib.omega_wide_int_fwht_contract(
        A2.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
        B2.ctypes.data_as(ctypes.POINTER(ctypes.c_int64)),
        k, limbs, 8, ctypes.byref(n_limbs), ctypes.byref(sign), ctypes.byref(used_fb)
    ) == 0
    z_c2 = sum(limbs[i] << (64 * i) for i in range(n_limbs.value)) * sign.value
    assert z_c2 == z_py2 and used_fb.value == 1
    log_lines.append(
        f"\n[Overflow-Safe Wide-Integer Contraction] Case1(__int128): exact=True, fallback={used_fb.value==0}; "
        f"Case2(>128-bit, {z_py2.bit_length()} bits): exact={z_c2==z_py2}, bigint_fallback_triggered={used_fb.value==1}"
    )

    with open(os.path.join(data_dir, "e2e_cpp_vs_python.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(e2e_rows[0].keys()))
        w.writeheader()
        w.writerows(e2e_rows)

    with open(os.path.join(data_dir, "full_model_precision_audit.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(prec_rows[0].keys()))
        w.writeheader()
        w.writerows(prec_rows)

    summary = {
        "abi_version": f"{maj.value}.{minv.value}",
        "checkpoint_bit_exact": ckpt_verified,
        "e2e_rows": e2e_rows,
        "precision_rows": prec_rows,
        "reasoning_5seed_mean": {k: round(sum(v) / len(v), 4) for k, v in reason_agg.items()},
        "wide_int_bigint_fallback_bits": z_py2.bit_length(),
        "energy_status": ENERGY_STATUS,
    }
    with open(os.path.join(data_dir, "e2e_cpp_vs_python.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return summary


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_e2e_benchmarks(
        os.path.join(base, "src"),
        os.path.join(base, "data"),
        os.path.join(base, "checkpoints"),
        os.path.join(base, "logs", "e2e_cpp_vs_python.log"),
    )
