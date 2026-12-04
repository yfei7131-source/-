"""
PROJECT OMEGA-H / H00-03-R2:
Standalone C++17 Engine (ABI V2.2) Regression, Blind-Test, Precision, Memory &
Multi-Core Audit.

NOTE ON HONEST ATTRIBUTION:
  This script benchmarks and audits the C++17 R2 engine standalone (`STANDALONE_CPP_ONLY`).
  It does NOT claim live cross-language equivalence speedup against original Gen-18;
  live equivalence and equivalent speedup are gated strictly by
  `verify_against_original_gen18.py --gen18-root <rounds/gen18> --strict`.
"""

from __future__ import annotations

import csv
import ctypes
import json
import os
import resource
import statistics
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from verify_against_original_gen18 import (
    ENERGY_STATUS,
    OmegaR2Config,
    OmegaR2EvalResult,
    OmegaR2RunStats,
    cpp_rollout,
    generate_benchmark_suites,
    load_r2_lib,
    read_rss_kb,
)


def main() -> int:
    base_dir = Path(__file__).resolve().parent.parent
    data_dir = base_dir / "data"
    logs_dir = base_dir / "logs"
    ckpt_dir = base_dir / "checkpoints"
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    lib = load_r2_lib(base_dir / "src" / "libomega_engine_v2_r2.so")
    suites = generate_benchmark_suites()

    # 1. 625 structural + 20 historical OOD_6_Mod11 + 40 blind cases
    suite_rows: List[Dict[str, Any]] = []
    structural_total = 0
    structural_pass = 0
    for sname, sdata in suites.items():
        tr = sdata["train"]
        cases = sdata["cases"]
        abstain = bool(sdata.get("abstain", False))
        cfg = OmegaR2Config()
        lib.omega_r2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
        t0 = time.perf_counter()
        assert lib.omega_r2_train(eng, tr, len(tr), None) == 0
        tr_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        correct = 0
        for prompt, target, stop_b, max_n in cases:
            out = cpp_rollout(lib, eng, prompt, max_n, stop_b, abstain)
            if out == target:
                correct += 1
        eval_ms = (time.perf_counter() - t1) * 1000.0
        lib.omega_r2_destroy(eng)

        if sname in ("OOD_1_1Hop", "OOD_2_6Hop", "OOD_3_LongCopy_CASM", "OOD_7_Ambiguity_Abstain", "T5_3Hop_MultiStep"):
            structural_total += len(cases)
            structural_pass += correct

        suite_rows.append({
            "suite": sname,
            "total": len(cases),
            "correct": correct,
            "accuracy": round(correct / len(cases), 6),
            "train_ms": round(tr_ms, 3),
            "eval_ms": round(eval_ms, 3),
        })

    with open(data_dir / "cpp_v2_2_standalone_suites.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["suite", "total", "correct", "accuracy", "train_ms", "eval_ms"])
        w.writeheader()
        w.writerows(suite_rows)

    # 2. Standalone C++ end-to-end timing, precision, checkpoint, FFI/init & MT scaling
    corpus_tr = (
        b"def compute_sum(alpha_val, beta_val):\n"
        b"    total = alpha_val + beta_val\n"
        b"    return total\n"
        b"SRC:TokenAlpha99; noise_x1=123; noise_y2=456; DST:TokenAlpha99\n"
        b"a>b;b>c;c>d;e>f;Q:a>b>c>d\n"
    ) * 40
    corpus_te = (
        b"def compute_prod(gamma_val, delta_val):\n"
        b"    total = gamma_val + delta_val\n"
        b"    return total\n"
        b"SRC:NewSpan42; filler_q=777; DST:NewSpan42\n"
        b"N>O;O>P;P>Q;R>S;Q:N>O>P>Q\n"
    ) * 20

    init_ms_list, train_wall_list, train_cpu_list = [], [], []
    eval_lin_list, eval_coh_sparse_list, eval_coh_dense_list = [], [], []
    ckpt_save_list, ckpt_load_list = [], []

    ckpt_file = ckpt_dir / "omega_engine_v2_r2_audit.bin"
    prec_summary: Dict[str, Any] = {}
    ckpt_reload_bpc_diff = 0.0

    for rep in range(5):
        cfg = OmegaR2Config()
        lib.omega_r2_default_config(ctypes.byref(cfg))
        eng = ctypes.c_void_p()
        ti = time.perf_counter()
        assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
        init_ms_list.append((time.perf_counter() - ti) * 1000.0)

        t0 = time.perf_counter()
        c0 = time.process_time()
        st = OmegaR2RunStats()
        assert lib.omega_r2_train(eng, corpus_tr, len(corpus_tr), ctypes.byref(st)) == 0
        train_wall_list.append((time.perf_counter() - t0) * 1000.0)
        train_cpu_list.append((time.process_time() - c0) * 1000.0)

        ev_lin = OmegaR2EvalResult()
        t0 = time.perf_counter()
        assert lib.omega_r2_eval_bpc(eng, corpus_te, len(corpus_te), 0, 0, 1, 0, None, None, ctypes.byref(ev_lin)) == 0
        eval_lin_list.append((time.perf_counter() - t0) * 1000.0)

        ev_coh_s = OmegaR2EvalResult()
        t0 = time.perf_counter()
        assert lib.omega_r2_eval_bpc(eng, corpus_te, len(corpus_te), 0, 1, 1, 0, None, None, ctypes.byref(ev_coh_s)) == 0
        eval_coh_sparse_list.append((time.perf_counter() - t0) * 1000.0)

        ev_coh_d = OmegaR2EvalResult()
        t0 = time.perf_counter()
        assert lib.omega_r2_eval_bpc(eng, corpus_te, len(corpus_te), 0, 1, 0, 0, None, None, ctypes.byref(ev_coh_d)) == 0
        eval_coh_dense_list.append((time.perf_counter() - t0) * 1000.0)

        t0 = time.perf_counter()
        assert lib.omega_r2_save_checkpoint(eng, str(ckpt_file).encode()) == 0
        ckpt_save_list.append((time.perf_counter() - t0) * 1000.0)

        eng2 = ctypes.c_void_p()
        t0 = time.perf_counter()
        assert lib.omega_r2_load_checkpoint(str(ckpt_file).encode(), ctypes.byref(eng2)) == 0
        ckpt_load_list.append((time.perf_counter() - t0) * 1000.0)

        if rep == 0:
            ev_reload = OmegaR2EvalResult()
            assert lib.omega_r2_eval_bpc(eng2, corpus_te, len(corpus_te), 0, 1, 1, 0, None, None, ctypes.byref(ev_reload)) == 0
            ckpt_reload_bpc_diff = abs(ev_coh_s.bpc - ev_reload.bpc)

            for pname, pmode in [("FP64", 0), ("FP32", 1), ("BF16_SIM", 2)]:
                evp = OmegaR2EvalResult()
                assert lib.omega_r2_eval_bpc(eng, corpus_te, len(corpus_te), 0, 1, 1, pmode, None, None, ctypes.byref(evp)) == 0
                prec_summary[pname] = {
                    "bpc": evp.bpc,
                    "bpc_diff_vs_fp64": abs(evp.bpc - ev_coh_s.bpc),
                    "tail_underflows": int(evp.tail_underflows),
                }

        lib.omega_r2_destroy(eng2)
        if rep == 4:
            # Multi-core batch scaling (batch=32 streams, T=1 vs T=2)
            batch_n = 32
            streams = (ctypes.c_char_p * batch_n)(*([corpus_te] * batch_n))
            lens = (ctypes.c_size_t * batch_n)(*([len(corpus_te)] * batch_n))
            bpcs_1 = (ctypes.c_double * batch_n)()
            bpcs_2 = (ctypes.c_double * batch_n)()
            st1, st2 = OmegaR2RunStats(), OmegaR2RunStats()
            assert lib.omega_r2_eval_batch_mt(eng, streams, lens, batch_n, 1, 1, 1, 0, bpcs_1, ctypes.byref(st1)) == 0
            assert lib.omega_r2_eval_batch_mt(eng, streams, lens, batch_n, 2, 1, 1, 0, bpcs_2, ctypes.byref(st2)) == 0
            mt_max_diff = max(abs(bpcs_1[i] - bpcs_2[i]) for i in range(batch_n))
            mt_summary = {
                "batch_size": batch_n,
                "t1_wall_ms": round(st1.wall_ms, 3),
                "t2_wall_ms": round(st2.wall_ms, 3),
                "mt_speedup_2cores": round(st1.wall_ms / max(1e-9, st2.wall_ms), 3),
                "t1_vs_t2_max_bpc_diff": mt_max_diff,
            }
        lib.omega_r2_destroy(eng)

    perf_report = {
        "scope": "STANDALONE_CPP_ONLY (not live original-oracle equivalence speedup)",
        "repeats": 5,
        "train_bytes": len(corpus_tr),
        "eval_bytes": len(corpus_te),
        "structural_625_pass": f"{structural_pass}/{structural_total}",
        "init_p50_ms": round(statistics.median(init_ms_list), 4),
        "train_wall_p50_ms": round(statistics.median(train_wall_list), 3),
        "train_cpu_p50_ms": round(statistics.median(train_cpu_list), 3),
        "train_throughput_kb_s": round((len(corpus_tr) / 1024.0) / (statistics.median(train_wall_list) / 1000.0), 2),
        "eval_linear_p50_ms": round(statistics.median(eval_lin_list), 3),
        "eval_coherent_sparse_p50_ms": round(statistics.median(eval_coh_sparse_list), 3),
        "eval_coherent_dense_p50_ms": round(statistics.median(eval_coh_dense_list), 3),
        "ckpt_save_p50_ms": round(statistics.median(ckpt_save_list), 3),
        "ckpt_load_p50_ms": round(statistics.median(ckpt_load_list), 3),
        "ckpt_file_bytes": ckpt_file.stat().st_size,
        "ckpt_reload_bpc_diff": ckpt_reload_bpc_diff,
        "precision_ablation": prec_summary,
        "multicore_scaling": mt_summary,
        "process_rss_kb": read_rss_kb(),
        "raw_ms": {
            "init": init_ms_list,
            "train_wall": train_wall_list,
            "train_cpu": train_cpu_list,
            "eval_linear": eval_lin_list,
            "eval_coherent_sparse": eval_coh_sparse_list,
            "eval_coherent_dense": eval_coh_dense_list,
            "ckpt_save": ckpt_save_list,
            "ckpt_load": ckpt_load_list,
        },
        "energy_status": ENERGY_STATUS,
    }

    with open(data_dir / "cpp_v2_2_standalone_perf.json", "w", encoding="utf-8") as f:
        json.dump(perf_report, f, indent=2, ensure_ascii=False)

    lines = [
        "=== PROJECT OMEGA-H / H00-03-R2: Standalone C++17 Engine Audit ===",
        f"Structural 625 Regression: {structural_pass}/{structural_total}",
    ]
    for r in suite_rows:
        lines.append(f"  {r['suite']:28s}: {r['correct']:3d}/{r['total']:3d} ({r['accuracy']*100:.1f}%)")
    lines.extend([
        f"Train p50: {perf_report['train_wall_p50_ms']} ms ({perf_report['train_throughput_kb_s']} KB/s)",
        f"Eval Linear p50: {perf_report['eval_linear_p50_ms']} ms | Coherent Sparse p50: {perf_report['eval_coherent_sparse_p50_ms']} ms | Coherent Dense p50: {perf_report['eval_coherent_dense_p50_ms']} ms",
        f"MT 2-core speedup: {mt_summary['mt_speedup_2cores']}x (max_diff={mt_summary['t1_vs_t2_max_bpc_diff']})",
        f"Checkpoint size: {perf_report['ckpt_file_bytes']} bytes, reload_diff={ckpt_reload_bpc_diff}",
        f"Energy: {ENERGY_STATUS}",
    ])
    log_txt = "\n".join(lines) + "\n"
    with open(logs_dir / "cpp_standalone_audit.log", "w", encoding="utf-8") as f:
        f.write(log_txt)
    print(log_txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
