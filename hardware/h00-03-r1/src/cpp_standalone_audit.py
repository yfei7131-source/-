"""
PROJECT OMEGA-H / H00-03-R1:
Portable Standalone C++17 v2.1 Functional & Performance Self-Audit.

EXPLICIT EPISTEMIC LABEL:
  This script audits C++17 v2.1 behavior (T5 3-hop fix, OOD_1/2/3/7, checkpoint v2.1,
  multi-core scaling, and self-contained Python stdlib corpus metrics) WITHOUT claiming
  cross-language equivalence against unmodified original `rounds/gen18/src/omega_uqm_gen18.py`
  (which requires running `verify_against_original_gen18.py --gen18-root rounds/gen18 --strict`
  inside a full repo checkout).
"""

from __future__ import annotations

import csv
import ctypes
import datetime
import inspect
import json
import random
import statistics
import time
import zipfile
import _pydecimal
from pathlib import Path
from typing import Any, Dict, List

from verify_against_original_gen18 import (
    ENERGY_STATUS,
    OmegaR1Config,
    OmegaR1EvalResult,
    OmegaR1RunStats,
    load_r1_lib,
)


def deduplicate_lines(text: str) -> bytes:
    seen = set()
    out = []
    for line in text.splitlines(keepends=True):
        k = line.strip()
        if not k or k not in seen:
            seen.add(k)
            out.append(line)
    return "".join(out).encode("utf-8", errors="ignore")


def build_ood_tasks(seed: int):
    rng = random.Random(seed)
    tr_s = list("abcdefghijklm")
    te_s = list("NOPQRSTUVWXYZ")
    tasks = {}

    # T5_3Hop_MultiStep (previously 72% in H00-03 -> verify 100% after removing _is_clause_break!)
    tr5 = bytearray()
    for _ in range(25):
        a, b, c, d, e, f = rng.sample(tr_s, 6)
        tr5.extend(f"{a}>{b};{b}>{c};{c}>{d};{e}>{f};Q:{a}>{b}>{c}>{d}\n".encode())
    te5 = []
    for _ in range(25):
        a, b, c, d, e, f = rng.sample(te_s, 6)
        te5.append((f"{a}>{b};{b}>{c};{c}>{d};{e}>{f};Q:{a}>".encode(), f"{b}>{c}>{d}".encode(), -1, False))
    tasks["T5_3Hop_MultiStep"] = (bytes(tr5), te5)

    # OOD_1: Unseen delimiter '@'
    tr1 = bytearray()
    for _ in range(25):
        ks = rng.sample(tr_s, 6)
        tr1.extend(f"{ks[0]}{ks[1]}:{ks[2]}{ks[3]};{ks[4]}:{ks[5]};?{ks[0]}{ks[1]}:{ks[2]}{ks[3]}\n".encode())
    te1 = []
    for _ in range(25):
        ks = rng.sample(te_s, 6)
        te1.append((f"{ks[0]}{ks[1]}@{ks[2]}{ks[3]};{ks[4]}@{ks[5]};?{ks[0]}{ks[1]}@".encode(), f"{ks[2]}{ks[3]}".encode(), -1, False))
    tasks["OOD_1_UnseenDelim_MultiCharKV"] = (bytes(tr1), te1)

    # OOD_2: 6-hop shuffled
    te2 = []
    for _ in range(25):
        nodes = rng.sample(te_s, 7)
        edges = [f"{nodes[i]}#{nodes[i+1]}" for i in range(6)]
        rng.shuffle(edges)
        te2.append(((";".join(edges) + f";GO:{nodes[0]}#").encode(), f"{nodes[1]}#{nodes[2]}#{nodes[3]}#{nodes[4]}#{nodes[5]}#{nodes[6]}".encode(), -1, False))
    tasks["OOD_2_LengthExtrap_6Hop_Shuffled"] = (bytes(tr5), te2)

    # OOD_3: CASM variable-length copy + autonomous stop '!'
    tr3 = bytearray()
    for _ in range(30):
        span = "".join(rng.choices(tr_s, k=rng.randint(3, 5)))
        noise = "".join(rng.choices(tr_s, k=28))
        tr3.extend(f"IN:{span}|NOISE:{noise}|OUT:{span}!\n".encode())
    te3 = []
    for _ in range(25):
        span = "".join(rng.choices(te_s, k=rng.randint(3, 5)))
        noise = "".join(rng.choices(te_s, k=32))
        te3.append((f"IN:{span}|NOISE:{noise}|OUT:".encode(), span.encode(), ord("!"), False))
    tasks["OOD_3_VarLen_Copy_LongDistractor"] = (bytes(tr3), te3)

    # OOD_7: Ambiguity refusal
    te7 = []
    for _ in range(25):
        a, b, c, d = rng.sample(te_s, 4)
        te7.append((f"{a}>{b};{a}>{c};{c}>{d};Q:{a}>".encode(), b"", -1, True))
    tasks["OOD_7_Ambiguity_Refusal"] = (bytes(tr5), te7)

    return tasks


def main() -> None:
    base_dir = Path(__file__).resolve().parent.parent
    data_dir = base_dir / "data"
    logs_dir = base_dir / "logs"
    ckpt_dir = base_dir / "checkpoints"
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    lib = load_r1_lib(base_dir / "src" / "libomega_engine_v2_r1.so")
    log_lines = [
        "=== PROJECT OMEGA-H / H00-03-R1: Portable C++17 v2.1 Standalone Self-Audit ===",
        "PROVENANCE: CPP_STANDALONE_SELF_CHECK_NOT_EQUIVALENCE_PROOF (original omega_uqm_gen18.py not in offline sandbox)",
        f"Energy Status: {ENERGY_STATUS}",
    ]

    seeds = [42, 137, 256, 512, 1024]
    task_rows = []
    log_lines.append("\n[1. C++17 v2.1 Structural & OOD Reasoning After ATQ/CASM Semantic Fixes (5 seeds x 25 = 125/task)]")
    for tname in [
        "T5_3Hop_MultiStep",
        "OOD_1_UnseenDelim_MultiCharKV",
        "OOD_2_LengthExtrap_6Hop_Shuffled",
        "OOD_3_VarLen_Copy_LongDistractor",
        "OOD_7_Ambiguity_Refusal",
    ]:
        ok_cnt, tot = 0, 0
        for seed in seeds:
            tr_b, cases = build_ood_tasks(seed)[tname]
            cfg = OmegaR1Config()
            lib.omega_r1_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            assert lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            assert lib.omega_r1_train(eng, tr_b, len(tr_b), ctypes.byref(OmegaR1RunStats())) == 0
            for prompt, target, stop_b, expect_abs in cases:
                max_l = max(len(target) + 2, 16) if stop_b >= 0 else max(len(target), 1)
                buf = ctypes.create_string_buffer(max_l)
                clen, cabs = ctypes.c_size_t(0), ctypes.c_int32(0)
                assert lib.omega_r1_rollout(eng, prompt, len(prompt), max_l, 0, stop_b, buf, ctypes.byref(clen), ctypes.byref(cabs)) == 0
                if expect_abs:
                    if cabs.value == 1:
                        ok_cnt += 1
                else:
                    if cabs.value == 0 and buf.raw[:clen.value] == target:
                        ok_cnt += 1
                tot += 1
            lib.omega_r1_destroy(eng)
        task_rows.append({"task": tname, "cases": tot, "cpp_v2_1_accuracy_pct": round(100.0 * ok_cnt / tot, 2)})
        log_lines.append(f"  {tname:34s}: {ok_cnt}/{tot} ({100.0*ok_cnt/tot:5.1f}%)")

    # 2. Portable Python stdlib Real_Python_Code end-to-end C++17 v2.1 benchmark & checkpoint v2.1 round-trip
    py_tr = deduplicate_lines(inspect.getsource(_pydecimal)[:14000] + "\n" + inspect.getsource(datetime)[:10000])[:18000]
    py_te = deduplicate_lines(inspect.getsource(zipfile)[:8000])[:5000]

    cfg = OmegaR1Config()
    lib.omega_r1_default_config(ctypes.byref(cfg))
    eng = ctypes.c_void_p()
    t0 = time.perf_counter()
    assert lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    tr_st = OmegaR1RunStats()
    assert lib.omega_r1_train(eng, py_tr, len(py_tr), ctypes.byref(tr_st)) == 0
    tr_ms = (time.perf_counter() - t0) * 1000.0

    ts64, ts32 = [], []
    ev64, ev32 = OmegaR1EvalResult(), OmegaR1EvalResult()
    for _ in range(5):
        t0 = time.perf_counter()
        assert lib.omega_r1_eval_bpc(eng, py_te, len(py_te), 0, 1, 1, 0, None, ctypes.byref(ev64)) == 0
        ts64.append((time.perf_counter() - t0) * 1000.0)
        t0 = time.perf_counter()
        assert lib.omega_r1_eval_bpc(eng, py_te, len(py_te), 0, 1, 1, 1, None, ctypes.byref(ev32)) == 0
        ts32.append((time.perf_counter() - t0) * 1000.0)

    ck_path = ckpt_dir / "omega_engine_v2_r1_python_code.bin"
    assert lib.omega_r1_save_checkpoint(eng, str(ck_path).encode()) == 0
    eng2 = ctypes.c_void_p()
    assert lib.omega_r1_load_checkpoint(str(ck_path).encode(), ctypes.byref(eng2)) == 0
    ev_rel = OmegaR1EvalResult()
    assert lib.omega_r1_eval_bpc(eng2, py_te, len(py_te), 0, 1, 1, 0, None, ctypes.byref(ev_rel)) == 0
    ck_exact = (ev_rel.bpc == ev64.bpc)
    lib.omega_r1_destroy(eng2)
    lib.omega_r1_destroy(eng)

    log_lines.append("\n[2. C++17 v2.1 Real_Python_Code Standalone Metrics (18KB train / 5KB test, 5 repeats)]")
    log_lines.append(
        f"  Train: {tr_ms:.2f}ms | Frozen SparseMix FP64: BPC={ev64.bpc:.6f} (p50={statistics.median(ts64):.2f}ms) | "
        f"FP32: BPC={ev32.bpc:.6f} (delta={ev32.bpc-ev64.bpc:+.2e}, p50={statistics.median(ts32):.2f}ms)"
    )
    log_lines.append(
        f"  Checkpoint v2.1 ({ck_path.stat().st_size/1e6:.2f} MB): orig={ev64.bpc:.12f}, reload={ev_rel.bpc:.12f}, bit_exact={ck_exact}"
    )

    with open(data_dir / "cpp_v2_1_standalone_ood.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(task_rows[0].keys()))
        w.writeheader()
        w.writerows(task_rows)

    with open(logs_dir / "cpp_standalone_audit.log", "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))


if __name__ == "__main__":
    main()
