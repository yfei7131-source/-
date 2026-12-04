"""
PROJECT OMEGA-H / H00-03:
Cross-Language Per-Case / Per-Step Semantic Equivalence Verification,
Ablation Study (Dense vs Sparse CoherentPhaseMix, FP64 vs FP32 vs BF16),
End-to-End Multi-Repeat (p50/p95) Benchmarks, Multi-Core Scaling, and H01 Gate Audit.
"""

from __future__ import annotations

import csv
import ctypes
import hashlib
import json
import os
import random
import statistics
import sys
import time
from typing import Any, Dict, List, Tuple

import numpy as np

H00_02_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/omega_h_h00_02_pkg/hardware/h00-02/src"
sys.path.insert(0, H00_02_SRC)
from h00_02_e2e_benchmark import load_gen17_real_corpora, ENERGY_STATUS

from gen18_python_oracle import OmegaUQMGen18Oracle


# ---------------------------------------------------------------------------
# C ABI v2.0 Wrapper
# ---------------------------------------------------------------------------

class OmegaV2Config(ctypes.Structure):
    _fields_ = [
        ("max_order", ctypes.c_int32),
        ("max_contexts", ctypes.c_int32),
        ("window_size", ctypes.c_int32),
        ("max_atq_edges", ctypes.c_int32),
        ("max_casm_spans", ctypes.c_int32),
        ("max_casm_bindings", ctypes.c_int32),
        ("max_memory_bytes", ctypes.c_int64),
        ("max_ops", ctypes.c_int64),
        ("use_atq", ctypes.c_int32),
        ("use_casm", ctypes.c_int32),
        ("use_coherent_mix", ctypes.c_int32),
        ("use_sparse_mix", ctypes.c_int32),
    ]


class OmegaV2RunStats(ctypes.Structure):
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


class OmegaV2EvalResult(ctypes.Structure):
    _fields_ = [
        ("bpc", ctypes.c_double),
        ("mean_alpha", ctypes.c_double),
        ("tail_underflows", ctypes.c_uint64),
        ("stats", OmegaV2RunStats),
    ]


def load_v2_lib(so_path: str) -> ctypes.CDLL:
    lib = ctypes.CDLL(so_path)
    lib.omega_v2_abi_version.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32)]
    lib.omega_v2_default_config.argtypes = [ctypes.POINTER(OmegaV2Config)]
    lib.omega_v2_create.argtypes = [ctypes.POINTER(OmegaV2Config), ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_v2_create.restype = ctypes.c_int32
    lib.omega_v2_destroy.argtypes = [ctypes.c_void_p]
    lib.omega_v2_train.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OmegaV2RunStats)]
    lib.omega_v2_train.restype = ctypes.c_int32
    lib.omega_v2_eval_bpc.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(OmegaV2EvalResult),
    ]
    lib.omega_v2_eval_bpc.restype = ctypes.c_int32
    lib.omega_v2_eval_batch_mt.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p), ctypes.POINTER(ctypes.c_size_t),
        ctypes.c_size_t, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(OmegaV2RunStats),
    ]
    lib.omega_v2_eval_batch_mt.restype = ctypes.c_int32
    lib.omega_v2_rollout.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_v2_rollout.restype = ctypes.c_int32
    lib.omega_v2_save_checkpoint.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.omega_v2_save_checkpoint.restype = ctypes.c_int32
    lib.omega_v2_load_checkpoint.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_v2_load_checkpoint.restype = ctypes.c_int32
    lib.omega_v2_wide_int_fwht_contract.argtypes = [
        ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_v2_wide_int_fwht_contract.restype = ctypes.c_int32
    return lib


# ---------------------------------------------------------------------------
# Gen-18 Complete Structural / OOD / Ambiguity / Mod11 Test Suite
# ---------------------------------------------------------------------------

def build_gen18_ood_suite(seed: int) -> Dict[str, Tuple[bytes, List[Tuple[bytes, bytes, int, bool]]]]:
    """
    Each test case is (prompt, expected_target, stop_byte, expect_abstain).
    """
    rng = random.Random(seed)
    tr_s = list("abcdefghijklm")
    te_s = list("NOPQRSTUVWXYZ")
    tasks = {}

    # 1. T5_3Hop_MultiStep (previously 53.6% in H00-02 -> MUST be 100.0% & exact parity!)
    tr5 = bytearray()
    for _ in range(25):
        a, b, c, d, e, f = rng.sample(tr_s, 6)
        tr5.extend(f"{a}>{b};{b}>{c};{c}>{d};{e}>{f};Q:{a}>{b}>{c}>{d}\n".encode())
    te5 = []
    for _ in range(25):
        a, b, c, d, e, f = rng.sample(te_s, 6)
        te5.append((f"{a}>{b};{b}>{c};{c}>{d};{e}>{f};Q:{a}>".encode(), f"{b}>{c}>{d}".encode(), -1, False))
    tasks["T5_3Hop_MultiStep"] = (bytes(tr5), te5)

    # 2. OOD_1_UnseenDelim_MultiCharKV
    tr1 = bytearray()
    for _ in range(25):
        ks = rng.sample(tr_s, 6)
        tr1.extend(f"{ks[0]}{ks[1]}:{ks[2]}{ks[3]};{ks[4]}:{ks[5]};?{ks[0]}{ks[1]}:{ks[2]}{ks[3]}\n".encode())
    te1 = []
    for _ in range(25):
        ks = rng.sample(te_s, 6)
        te1.append((f"{ks[0]}{ks[1]}@{ks[2]}{ks[3]};{ks[4]}@{ks[5]};?{ks[0]}{ks[1]}@".encode(), f"{ks[2]}{ks[3]}".encode(), -1, False))
    tasks["OOD_1_UnseenDelim_MultiCharKV"] = (bytes(tr1), te1)

    # 3. OOD_2_LengthExtrap_6Hop_Shuffled (previously 76.8% in H00-02 -> MUST be 100.0% & exact parity!)
    te2 = []
    for _ in range(25):
        nodes = rng.sample(te_s, 7)
        edges = [f"{nodes[i]}#{nodes[i+1]}" for i in range(6)]
        rng.shuffle(edges)
        prompt = (";".join(edges) + f";GO:{nodes[0]}#").encode()
        target = f"{nodes[1]}#{nodes[2]}#{nodes[3]}#{nodes[4]}#{nodes[5]}#{nodes[6]}".encode()
        te2.append((prompt, target, -1, False))
    tasks["OOD_2_LengthExtrap_6Hop_Shuffled"] = (bytes(tr5), te2)

    # 4. OOD_3_VarLen_Copy_LongDistractor (CASM + autonomous stop byte '!')
    tr3 = bytearray()
    for _ in range(30):
        L = rng.randint(3, 5)
        span = "".join(rng.choices(tr_s, k=L))
        noise = "".join(rng.choices(tr_s, k=28))
        tr3.extend(f"IN:{span}|NOISE:{noise}|OUT:{span}!\n".encode())
    te3 = []
    for _ in range(25):
        L = rng.randint(3, 5)
        span = "".join(rng.choices(te_s, k=L))
        noise = "".join(rng.choices(te_s, k=32))
        te3.append((f"IN:{span}|NOISE:{noise}|OUT:".encode(), span.encode(), ord("!"), False))
    tasks["OOD_3_VarLen_Copy_LongDistractor"] = (bytes(tr3), te3)

    # 5. OOD_7_Ambiguity_Refusal (conflicting edges A>B and A>C -> MUST abstain!)
    te7 = []
    for _ in range(25):
        a, b, c, d = rng.sample(te_s, 4)
        te7.append((f"{a}>{b};{a}>{c};{c}>{d};Q:{a}>".encode(), b"", -1, True))
    tasks["OOD_7_Ambiguity_Refusal"] = (bytes(tr5), te7)

    # 6. OOD_6_Mod11_PureByte (Gen-18 known failure: pure-byte model scores 0% -> verify honest parity!)
    tr6 = bytearray()
    for x in range(7):
        tr6.extend(f"M:{x}>{(3 * x + 2) % 11}\n".encode())
    te6 = [(f"M:{x}>".encode(), str((3 * x + 2) % 11).encode(), -1, False) for x in [7, 8, 9, 10]]
    tasks["OOD_6_Mod11_PureByte_KnownFail"] = (bytes(tr6), te6)

    return tasks


def run_h00_03_all(src_dir: str, data_dir: str, ckpt_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)
    os.makedirs(ckpt_dir, exist_ok=True)

    oracle_file = os.path.join(src_dir, "gen18_python_oracle.py")
    oracle_sha = hashlib.sha256(open(oracle_file, "rb").read()).hexdigest()
    lib = load_v2_lib(os.path.join(src_dir, "libomega_engine_v2.so"))

    maj, minv = ctypes.c_int32(0), ctypes.c_int32(0)
    lib.omega_v2_abi_version(ctypes.byref(maj), ctypes.byref(minv))

    log_lines = [
        "=== PROJECT OMEGA-H / H00-03: Gen-18 Per-Case/Per-Step Parity & End-to-End Performance ===",
        f"Baseline Commit: 67519935275943cb5d545302cdbb9c1102ef1044 | ABI: v{maj.value}.{minv.value}",
        f"Python Oracle: {os.path.basename(oracle_file)} (SHA256={oracle_sha[:16]}...)",
        f"Energy Status: {ENERGY_STATUS}",
    ]

    # ------------------------------------------------------------------
    # PART 1: Per-Case Cross-Language Reasoning Equivalence (6 tasks x 5 seeds)
    # ------------------------------------------------------------------
    seeds = [42, 137, 256, 512, 1024]
    parity_rows = []
    total_cases = 0
    total_exact_parity = 0

    log_lines.append("\n[Part 1: Per-Case Cross-Language Rollout Equivalence (Python Gen-18 vs C++17 v2.0)]")
    for tname in [
        "T5_3Hop_MultiStep",
        "OOD_1_UnseenDelim_MultiCharKV",
        "OOD_2_LengthExtrap_6Hop_Shuffled",
        "OOD_3_VarLen_Copy_LongDistractor",
        "OOD_7_Ambiguity_Refusal",
        "OOD_6_Mod11_PureByte_KnownFail",
    ]:
        py_ok, cpp_ok, case_matches, n_tot = 0, 0, 0, 0
        for seed in seeds:
            tr_b, te_cases = build_gen18_ood_suite(seed)[tname]
            py_m = OmegaUQMGen18Oracle()
            py_m.train_bytes(tr_b)

            cfg = OmegaV2Config()
            lib.omega_v2_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            assert lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            assert lib.omega_v2_train(eng, tr_b, len(tr_b), ctypes.byref(OmegaV2RunStats())) == 0

            for prompt, target, stop_b, expect_abs in te_cases:
                max_l = max(len(target) + 2, 16) if stop_b >= 0 else max(len(target), 1)
                py_out, py_abs = py_m.rollout(prompt, max_l, coherent=False, stop_byte=stop_b)

                c_buf = ctypes.create_string_buffer(max_l)
                c_len = ctypes.c_size_t(0)
                c_abs = ctypes.c_int32(0)
                assert lib.omega_v2_rollout(
                    eng, prompt, len(prompt), max_l, 0, stop_b, c_buf, ctypes.byref(c_len), ctypes.byref(c_abs)
                ) == 0
                cpp_out = c_buf.raw[:c_len.value]
                cpp_abs_b = bool(c_abs.value)

                if expect_abs:
                    if py_abs:
                        py_ok += 1
                    if cpp_abs_b:
                        cpp_ok += 1
                else:
                    if (not py_abs) and py_out == target:
                        py_ok += 1
                    if (not cpp_abs_b) and cpp_out == target:
                        cpp_ok += 1

                if py_out == cpp_out and py_abs == cpp_abs_b:
                    case_matches += 1
                n_tot += 1
            lib.omega_v2_destroy(eng)

        total_cases += n_tot
        total_exact_parity += case_matches
        parity_rows.append({
            "task": tname,
            "cases": n_tot,
            "py_accuracy_pct": round(100.0 * py_ok / n_tot, 2),
            "cpp_accuracy_pct": round(100.0 * cpp_ok / n_tot, 2),
            "per_case_exact_parity_pct": round(100.0 * case_matches / n_tot, 2),
        })
        log_lines.append(
            f"  {tname:34s}: Py={100.0*py_ok/n_tot:5.1f}% | C++17={100.0*cpp_ok/n_tot:5.1f}% | "
            f"Per-Case Exact Parity={case_matches}/{n_tot} ({100.0*case_matches/n_tot:5.1f}%)"
        )

    # ------------------------------------------------------------------
    # PART 2: Step-by-Step Probability Vector Check + End-to-End 3-Corpus Benchmarks (5 repeats, p50/p95)
    # ------------------------------------------------------------------
    corpora = load_gen17_real_corpora()
    e2e_rows = []
    ablation_rows = []
    step_audit = {}
    ckpt_exact = False

    log_lines.append("\n[Part 2: Step-by-Step Probability Parity & End-to-End Benchmarks (5 repeats, p50/p95)]")
    for dom_name, (tr, te) in corpora.items():
        # Python Gen-18 Oracle
        t0 = time.perf_counter()
        py_m = OmegaUQMGen18Oracle()
        py_m.train_bytes(tr)
        py_tr_ms = (time.perf_counter() - t0) * 1000.0

        t0 = time.perf_counter()
        py_bpc_coh, py_probs = py_m.eval_bpc_with_probs(te, online=False, coherent=True)
        py_fr_coh_ms = (time.perf_counter() - t0) * 1000.0

        # C++17 v2.0 Engine (incl. create + FFI + train!)
        cfg = OmegaV2Config()
        lib.omega_v2_default_config(ctypes.byref(cfg))
        tr_times = []
        eng = ctypes.c_void_p()
        for rep in range(3):
            if eng.value:
                lib.omega_v2_destroy(eng)
            t0 = time.perf_counter()
            assert lib.omega_v2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            tr_st = OmegaV2RunStats()
            assert lib.omega_v2_train(eng, tr, len(tr), ctypes.byref(tr_st)) == 0
            tr_times.append((time.perf_counter() - t0) * 1000.0)
        cpp_tr_p50 = statistics.median(tr_times)

        # Step-by-step probability audit (FP64 SparseMix vs Python Gen-18 Oracle!)
        c_probs = (ctypes.c_double * len(te))()
        ev_sp64 = OmegaV2EvalResult()
        assert lib.omega_v2_eval_bpc(eng, te, len(te), 0, 1, 1, 0, c_probs, ctypes.byref(ev_sp64)) == 0
        diffs = [abs(py_probs[i] - c_probs[i]) for i in range(len(te))]
        max_p_diff = max(diffs)
        mean_p_diff = sum(diffs) / len(diffs)
        bpc_diff = abs(py_bpc_coh - ev_sp64.bpc)
        step_audit[dom_name] = {
            "steps_checked": len(te),
            "py_bpc": round(py_bpc_coh, 8),
            "cpp_bpc": round(ev_sp64.bpc, 8),
            "bpc_abs_diff": bpc_diff,
            "max_step_prob_diff": max_p_diff,
            "mean_step_prob_diff": mean_p_diff,
        }

        # 5-repeat Ablation: DenseMix_FP64 -> SparseMix_FP64 -> SparseMix_FP32 -> SparseMix_BF16
        for ab_name, sp_flag, prec_mode in [
            ("C++17_DenseMix_FP64", 0, 0),
            ("C++17_SparseMix_FP64", 1, 0),
            ("C++17_SparseMix_FP32", 1, 1),
            ("C++17_SparseMix_BF16", 1, 2),
        ]:
            ts = []
            ev = OmegaV2EvalResult()
            for _ in range(5):
                t0 = time.perf_counter()
                assert lib.omega_v2_eval_bpc(eng, te, len(te), 0, 1, sp_flag, prec_mode, None, ctypes.byref(ev)) == 0
                ts.append((time.perf_counter() - t0) * 1000.0)
            ts.sort()
            p50, p95 = ts[2], ts[4]
            ablation_rows.append({
                "domain": dom_name,
                "variant": ab_name,
                "bpc": round(ev.bpc, 6),
                "bpc_delta_vs_py": round(ev.bpc - py_bpc_coh, 8),
                "p50_ms": round(p50, 3),
                "p95_ms": round(p95, 3),
                "throughput_mb_s": round((len(te) / 1e6) / (p50 / 1e3), 3),
                "speedup_vs_py": round(py_fr_coh_ms / p50, 1),
                "tail_underflows": ev.tail_underflows,
            })

        # Checkpoint v2 round-trip on Real_Python_Code
        if dom_name == "Real_Python_Code":
            ck_path = os.path.join(ckpt_dir, "omega_engine_v2_gen18_python_code.bin")
            assert lib.omega_v2_save_checkpoint(eng, ck_path.encode()) == 0
            eng2 = ctypes.c_void_p()
            assert lib.omega_v2_load_checkpoint(ck_path.encode(), ctypes.byref(eng2)) == 0
            ev_rel = OmegaV2EvalResult()
            assert lib.omega_v2_eval_bpc(eng2, te, len(te), 0, 1, 1, 0, None, ctypes.byref(ev_rel)) == 0
            ckpt_exact = (abs(ev_rel.bpc - ev_sp64.bpc) == 0.0)
            log_lines.append(
                f"  [Checkpoint v2 Round-Trip] {os.path.basename(ck_path)} ({os.path.getsize(ck_path)/1e6:.2f} MB): "
                f"orig={ev_sp64.bpc:.12f}, reload={ev_rel.bpc:.12f}, bit_exact={ckpt_exact}"
            )
            lib.omega_v2_destroy(eng2)

        sp32 = next(r for r in ablation_rows if r["domain"] == dom_name and r["variant"] == "C++17_SparseMix_FP32")
        dn64 = next(r for r in ablation_rows if r["domain"] == dom_name and r["variant"] == "C++17_DenseMix_FP64")
        sp64 = next(r for r in ablation_rows if r["domain"] == dom_name and r["variant"] == "C++17_SparseMix_FP64")

        st = ev_sp64.stats
        tot_op = max(st.ppmd_ms + st.casm_ms + st.atq_ms + st.stabilizer_ms + st.anchor_ms + st.gate_mix_ms, 1e-6)
        hot = {
            "ppmd": round(100.0 * st.ppmd_ms / tot_op, 1),
            "gate_mix": round(100.0 * st.gate_mix_ms / tot_op, 1),
            "anchor": round(100.0 * st.anchor_ms / tot_op, 1),
            "stabilizer": round(100.0 * st.stabilizer_ms / tot_op, 1),
            "atq": round(100.0 * st.atq_ms / tot_op, 1),
            "casm": round(100.0 * st.casm_ms / tot_op, 1),
        }
        e2e_rows.append({
            "domain": dom_name,
            "py_train_ms": round(py_tr_ms, 2),
            "cpp_train_p50_ms": round(cpp_tr_p50, 2),
            "train_speedup_x": round(py_tr_ms / cpp_tr_p50, 1),
            "py_bpc": round(py_bpc_coh, 6),
            "cpp_fp64_bpc": round(ev_sp64.bpc, 6),
            "bpc_abs_diff": bpc_diff,
            "max_step_prob_diff": max_p_diff,
            "py_eval_ms": round(py_fr_coh_ms, 2),
            "cpp_dense64_p50_ms": dn64["p50_ms"],
            "cpp_sparse64_p50_ms": sp64["p50_ms"],
            "cpp_sparse32_p50_ms": sp32["p50_ms"],
            "sparse32_speedup_vs_py": sp32["speedup_vs_py"],
            "hotspots_pct": json.dumps(hot),
        })
        log_lines.append(
            f"  {dom_name:18s}: BPC Py={py_bpc_coh:.6f} vs C++={ev_sp64.bpc:.6f} (diff={bpc_diff:.2e}, max_step_p_diff={max_p_diff:.2e}) | "
            f"Train {py_tr_ms:.0f}ms->{cpp_tr_p50:.1f}ms ({py_tr_ms/cpp_tr_p50:.1f}x) | "
            f"Eval Py={py_fr_coh_ms:.0f}ms -> Dense64={dn64['p50_ms']:.2f}ms -> Sparse64={sp64['p50_ms']:.2f}ms -> Sparse32={sp32['p50_ms']:.2f}ms ({sp32['speedup_vs_py']:.1f}x)"
        )
        log_lines.append(f"    Remaining C++ v2 Hotspots (%): {hot}")

        # Multi-core 1T vs 2T on Real_Python_Code (B=1, 16, 64, 256)
        if dom_name == "Real_Python_Code":
            mt_rows = []
            slice_te = te[:1000]
            log_lines.append("\n[Part 3: Real Multi-Core Parallel Batch Scaling (C++17 v2 SparseMix FP32, 1000 B/stream)]")
            for B in (1, 16, 64, 256):
                c_streams = (ctypes.c_char_p * B)(*([slice_te] * B))
                c_lens = (ctypes.c_size_t * B)(*([len(slice_te)] * B))
                out_bpcs = (ctypes.c_double * B)()
                t_nt = {}
                for nt in (1, 2):
                    t0 = time.perf_counter()
                    assert lib.omega_v2_eval_batch_mt(eng, c_streams, c_lens, B, nt, 1, 1, 1, out_bpcs, None) == 0
                    t_nt[nt] = (time.perf_counter() - t0) * 1000.0
                    mt_rows.append({
                        "batch_B": B, "threads": nt, "wall_ms": round(t_nt[nt], 3),
                        "aggregate_mb_s": round((B * len(slice_te) / 1e6) / (t_nt[nt] / 1e3), 3),
                    })
                log_lines.append(
                    f"  B={B:3d}: 1T={t_nt[1]:6.2f}ms ({(B*len(slice_te)/1e6)/(t_nt[1]/1e3):5.2f}MB/s) | "
                    f"2T={t_nt[2]:6.2f}ms ({(B*len(slice_te)/1e6)/(t_nt[2]/1e3):5.2f}MB/s) | scaling={t_nt[1]/t_nt[2]:.2f}x"
                )
            with open(os.path.join(data_dir, "multicore_scaling_h00_03.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(mt_rows[0].keys()))
                w.writeheader()
                w.writerows(mt_rows)

        lib.omega_v2_destroy(eng)

    # Save CSVs & JSON
    with open(os.path.join(data_dir, "cross_lang_per_case_parity.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(parity_rows[0].keys()))
        w.writeheader()
        w.writerows(parity_rows)

    with open(os.path.join(data_dir, "e2e_gen18_parity_benchmarks.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(e2e_rows[0].keys()))
        w.writeheader()
        w.writerows(e2e_rows)

    with open(os.path.join(data_dir, "ablation_sparse_and_precision.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(ablation_rows[0].keys()))
        w.writeheader()
        w.writerows(ablation_rows)

    summary = {
        "baseline_commit": "67519935275943cb5d545302cdbb9c1102ef1044",
        "oracle_sha256": oracle_sha,
        "total_reasoning_cases": total_cases,
        "total_per_case_exact_parity": total_exact_parity,
        "checkpoint_v2_bit_exact": ckpt_exact,
        "step_by_step_prob_audit": step_audit,
        "energy_status": ENERGY_STATUS,
    }
    with open(os.path.join(data_dir, "h00_03_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return summary


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_h00_03_all(
        os.path.join(base, "src"),
        os.path.join(base, "data"),
        os.path.join(base, "checkpoints"),
        os.path.join(base, "logs", "h00_03_verify_and_bench.log"),
    )
