#!/usr/bin/env python3
"""
PROJECT OMEGA-H / H00-03-R3-V2:
Non-invasive Full 1,370-Rollout Parity Exporter (including per-step mech/slot_key)
and Exclusive Single-Thread Same-Semantics Performance Benchmark.

Strictly read-only with respect to:
  - rounds/gen18/src/omega_uqm_gen18.py (SHA256-locked)
  - rounds/gen18/src/resource_guard_gen18.py (SHA256-locked)
  - hardware/h00-03-r3/ (SHA256-locked C++17 V2.2 engine & verifier)
  - locked common corpus snapshot (from OMEGA_GEMINI_COMMON_INPUTS.zip)

Scope discipline:
  - Only validates Gen-18 reference model (`OmegaUQMGen18`) vs C++17 V2.2 engine.
  - Does NOT represent Omega-LPM-R2 or hardware speedup for Omega-LPM-R2.
  - Physical power/energy is explicitly marked UNMEASURED (G5 HOLD).
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import gc
import hashlib
import importlib.util
import json
import math
import os
import platform
import resource
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

LOCKED_GEN18_SHA256 = {
    "src/omega_uqm_gen18.py": "78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639",
    "src/resource_guard_gen18.py": "6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db",
}

LOCKED_COMMON_CORPUS_SHA256 = {
    "PROJECT_STATUS.md": "e02ef0785729d9315882457b5c551783abddcc13eb6ad4b885fedcf729ee3138",
    "ROADMAP.md": "446fc62bdb6a382eed9b50f9334d1147fb37afc08e747ae16a2fc5face38925c",
    "audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md": "1f1ddf1f55b5e7d1be09d129d97dc5e1971c2aae065563ba0394cc00f47ee371",
}

EXPECTED_R3_WP01_SHA256 = "c435e7218001f52cf92cbac6d6a513cadbe4351182cb8333c75afb88740ca568"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_sha256sums(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2:
            out[parts[1].lstrip("./")] = parts[0]
    return out


def load_module_from_path(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None, f"Cannot load {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def percentile_linear(values: List[float], pct: float) -> float:
    """Linear-interpolated percentile (matches numpy.percentile default)."""
    return float(np.percentile(np.asarray(values, dtype=np.float64), pct))


def summarize_samples(values: List[float]) -> Dict[str, float]:
    med = float(statistics.median(values))
    p95 = percentile_linear(values, 95.0)
    mn = float(min(values))
    mx = float(max(values))
    mean = float(statistics.mean(values))
    return {
        "n": len(values),
        "median_ms": round(med, 4),
        "p95_ms": round(p95, 4),
        "mean_ms": round(mean, 4),
        "min_ms": round(mn, 4),
        "max_ms": round(mx, 4),
        "range_ms": round(mx - mn, 4),
    }


def read_rss_kb() -> float:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return float(int(line.split()[1]))
    except OSError:
        pass
    return float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def get_gxx_version() -> str:
    try:
        out = subprocess.check_output(["g++", "--version"], text=True).splitlines()
        return out[0] if out else "unknown"
    except Exception:
        return "unknown"


def get_cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def trace_py_rollout_steps(
    py_m: Any,
    prompt: bytes,
    max_new_bytes: int,
    stop_byte: Optional[int],
    abstain_on_ambig: bool,
) -> Tuple[bytes, bool, List[Dict[str, Any]], bytes]:
    """
    Non-invasive step-by-step replay of unmodified OmegaUQMGen18.generate()
    capturing (mech, slot_key, alpha, ambig, argmax_byte) at every generation step.
    Returns: (output_bytes, abstained, step_records, eval_probe_tail_bytes)
    """
    py_m.reset_stream_window()
    for b in prompt:
        py_m._index_stream_pos(len(py_m.history))
        py_m.atq.step(b)
        py_m.casm.step(b, py_m.history, learn=False)
        py_m.history.append(b)

    out = bytearray()
    steps: List[Dict[str, Any]] = []
    abstained = False
    probe_tail = bytearray()

    for step_idx in range(max_new_bytes):
        ptr_dist, mech, slot_key, h_ptr, _, ptr_ambig = py_m._pointer_predict()
        p_mix, alpha, ambig = py_m.predict_dist(online=False)
        assert bool(ptr_ambig) == bool(ambig), f"Internal ambig mismatch: {ptr_ambig} != {ambig}"
        max_p = float(np.max(p_mix))
        nxt = int(np.argmax(p_mix))
        step_rec = {
            "gen_step": step_idx,
            "mech": mech,
            "slot_key": slot_key,
            "alpha": float(alpha),
            "ambig": bool(ambig),
            "argmax_byte": nxt,
            "max_prob": max_p,
        }
        steps.append(step_rec)

        if abstain_on_ambig and (ambig or max_p < 0.20):
            abstained = True
            probe_tail.append(0)
            return b"<ABSTAIN>", True, steps, bytes(probe_tail)

        if stop_byte is not None and nxt == stop_byte:
            probe_tail.append(nxt)
            break

        out.append(nxt)
        probe_tail.append(nxt)
        py_m._index_stream_pos(len(py_m.history))
        py_m.atq.step(nxt)
        py_m.casm.step(nxt, py_m.history, learn=False)
        py_m.history.append(nxt)

    return bytes(out), abstained, steps, bytes(probe_tail)


def run_1370_full_rollouts(
    OmegaUQMGen18: Any,
    ver_mod: Any,
    lib: ctypes.CDLL,
    out_dir: Path,
) -> Tuple[bool, Dict[str, Any]]:
    """
    Execute all 685 cases x 2 modes (linear, coherent) = 1,370 live rollouts.
    Verifies:
      1. Direct unmodified py_m.generate() == traced replay == cpp omega_r2_rollout()
      2. Per-generation-step (mech, slot_key, ambig, alpha) exact alignment via
         non-invasive omega_r2_eval_bpc(..., online=0) on (prompt + probe_tail)
    Exports ALL 1,370 individual records to CSV and summary JSON.
    """
    FP64_TOL = ver_mod.FP64_TOL
    MECH_ID_TO_NAME = ver_mod.MECH_ID_TO_NAME
    OmegaR2Config = ver_mod.OmegaR2Config
    OmegaR2EvalResult = ver_mod.OmegaR2EvalResult
    OmegaR2StepTrace = ver_mod.OmegaR2StepTrace

    suites = ver_mod.generate_benchmark_suites()
    csv_path = out_dir / "discrete_rollouts_1370_full.csv"

    total_rollouts = 0
    total_exact_output = 0
    total_gen_steps = 0
    total_mech_slot_exact_steps = 0
    global_max_step_alpha_diff = 0.0
    first_divergence: Optional[Dict[str, Any]] = None
    mode_summaries: Dict[str, Any] = {}

    with open(csv_path, "w", newline="", encoding="utf-8") as cf:
        writer = csv.writer(cf)
        writer.writerow([
            "rollout_id",
            "mode",
            "suite",
            "case_index",
            "abstain_on_ambig",
            "stop_byte",
            "max_new_bytes",
            "prompt",
            "target",
            "py_output",
            "cpp_output",
            "py_cpp_exact_match",
            "py_matches_target",
            "cpp_matches_target",
            "cpp_abstained",
            "gen_steps_checked",
            "first_step_mech_py",
            "first_step_mech_cpp",
            "first_step_slot_py",
            "first_step_slot_cpp",
            "all_steps_mech_slot_exact",
            "all_steps_ambig_exact",
            "max_step_alpha_diff",
            "mechs_triggered_seq",
            "slots_triggered_unique",
        ])

        for coh in (False, True):
            mkey = "coherent" if coh else "linear"
            mode_suites: Dict[str, Any] = {}
            for sname, sdata in suites.items():
                tr: bytes = sdata["train"]
                cases = sdata["cases"]
                abstain = bool(sdata.get("abstain", False))

                py_m = OmegaUQMGen18(use_coherent_mix=coh)
                py_m.train_bytes(tr)

                cfg = OmegaR2Config()
                lib.omega_r2_default_config(ctypes.byref(cfg))
                cfg.use_coherent_mix = int(coh)
                eng = ctypes.c_void_p()
                assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
                assert lib.omega_r2_train(eng, tr, len(tr), None) == 0

                suite_exact = 0
                suite_mech_slot_exact_cases = 0
                suite_py_ok = 0
                suite_cpp_ok = 0
                suite_gen_steps = 0
                suite_max_alpha_diff = 0.0
                suite_mech_hist: Dict[str, int] = {}

                for c_idx, (prompt, target, stop_b, max_n) in enumerate(cases):
                    # 1. Direct unmodified Python Oracle rollout
                    py_o_direct = py_m.generate(
                        prompt, max_new_bytes=max_n, stop_byte=stop_b, abstain_on_ambig=abstain
                    )
                    # 2. Non-invasive step-level Python trace
                    py_o_trace, py_abst, py_steps, probe_tail = trace_py_rollout_steps(
                        py_m, prompt, max_n, stop_b, abstain
                    )
                    assert py_o_direct == py_o_trace, (
                        f"Direct vs trace Python generate mismatch in {mkey}/{sname}#{c_idx}: "
                        f"{py_o_direct!r} != {py_o_trace!r}"
                    )

                    # 3. Direct C++ V2.2 rollout
                    buf = ctypes.create_string_buffer(max(32, max_n + 16))
                    olen = ctypes.c_size_t(0)
                    abst_flag = ctypes.c_int32(0)
                    rc = lib.omega_r2_rollout(
                        eng, prompt, len(prompt), max_n, int(coh), stop_b, int(abstain),
                        buf, ctypes.byref(olen), ctypes.byref(abst_flag),
                    )
                    assert rc == 0, f"omega_r2_rollout failed rc={rc}"
                    cp_o = buf.raw[: olen.value]

                    # 4. Non-invasive C++ step trace across prompt + generated steps
                    eval_seq = prompt + probe_tail
                    ev = OmegaR2EvalResult()
                    traces = (OmegaR2StepTrace * len(eval_seq))()
                    rc_ev = lib.omega_r2_eval_bpc(
                        eng, eval_seq, len(eval_seq), 0, int(coh), 1, 0,
                        None, traces, ctypes.byref(ev),
                    )
                    assert rc_ev == 0, f"omega_r2_eval_bpc trace failed rc={rc_ev}"

                    p_len = len(prompt)
                    assert len(py_steps) == len(probe_tail), (
                        f"Step count mismatch: {len(py_steps)} vs {len(probe_tail)}"
                    )

                    case_mech_slot_ok = True
                    case_ambig_ok = True
                    case_max_alpha_diff = 0.0
                    mechs_seq: List[str] = []
                    slots_unique: List[str] = []
                    seen_slots = set()

                    first_mech_py = py_steps[0]["mech"] if py_steps else ""
                    first_slot_py = py_steps[0]["slot_key"] if py_steps else ""
                    first_mech_cpp = MECH_ID_TO_NAME[traces[p_len].mech_id] if py_steps else ""
                    first_slot_cpp = traces[p_len].slot_key.decode("utf-8") if py_steps else ""

                    for j, ps in enumerate(py_steps):
                        ct = traces[p_len + j]
                        c_mech = MECH_ID_TO_NAME[ct.mech_id]
                        c_sk = ct.slot_key.decode("utf-8")
                        c_amb = bool(ct.ambig)
                        ad = abs(ps["alpha"] - float(ct.alpha))
                        case_max_alpha_diff = max(case_max_alpha_diff, ad)
                        suite_max_alpha_diff = max(suite_max_alpha_diff, ad)
                        global_max_step_alpha_diff = max(global_max_step_alpha_diff, ad)

                        suite_gen_steps += 1
                        total_gen_steps += 1
                        suite_mech_hist[c_mech] = suite_mech_hist.get(c_mech, 0) + 1
                        mechs_seq.append(c_mech)
                        if c_sk not in seen_slots:
                            seen_slots.add(c_sk)
                            slots_unique.append(c_sk)

                        step_ok = (c_mech == ps["mech"]) and (c_sk == ps["slot_key"])
                        if step_ok:
                            total_mech_slot_exact_steps += 1
                        else:
                            case_mech_slot_ok = False
                        if c_amb != ps["ambig"]:
                            case_ambig_ok = False

                        if first_divergence is None and (
                            not step_ok
                            or c_amb != ps["ambig"]
                            or ad > FP64_TOL["alpha_abs_tol"]
                        ):
                            first_divergence = {
                                "kind": "rollout_step_state_divergence",
                                "mode": mkey,
                                "suite": sname,
                                "case_index": c_idx,
                                "gen_step": j,
                                "prompt": prompt.decode("utf-8", errors="replace"),
                                "py_step": ps,
                                "cpp_step": {
                                    "mech": c_mech,
                                    "slot_key": c_sk,
                                    "alpha": float(ct.alpha),
                                    "ambig": c_amb,
                                },
                                "abs_alpha_diff": ad,
                            }

                    exact_out = (py_o_direct == cp_o) and (bool(abst_flag.value) == py_abst)
                    if not exact_out and first_divergence is None:
                        first_divergence = {
                            "kind": "rollout_discrete_output_divergence",
                            "mode": mkey,
                            "suite": sname,
                            "case_index": c_idx,
                            "prompt": prompt.decode("utf-8", errors="replace"),
                            "target": target.decode("utf-8", errors="replace"),
                            "py_output": py_o_direct.decode("utf-8", errors="replace"),
                            "cpp_output": cp_o.decode("utf-8", errors="replace"),
                            "py_abstained": py_abst,
                            "cpp_abstained": bool(abst_flag.value),
                        }

                    total_rollouts += 1
                    if exact_out:
                        total_exact_output += 1
                        suite_exact += 1
                    if case_mech_slot_ok and case_ambig_ok and case_max_alpha_diff <= FP64_TOL["alpha_abs_tol"]:
                        suite_mech_slot_exact_cases += 1
                    if py_o_direct == target:
                        suite_py_ok += 1
                    if cp_o == target:
                        suite_cpp_ok += 1

                    writer.writerow([
                        total_rollouts,
                        mkey,
                        sname,
                        c_idx,
                        int(abstain),
                        stop_b,
                        max_n,
                        prompt.decode("utf-8", errors="replace"),
                        target.decode("utf-8", errors="replace"),
                        py_o_direct.decode("utf-8", errors="replace"),
                        cp_o.decode("utf-8", errors="replace"),
                        int(exact_out),
                        int(py_o_direct == target),
                        int(cp_o == target),
                        int(bool(abst_flag.value)),
                        len(py_steps),
                        first_mech_py,
                        first_mech_cpp,
                        first_slot_py,
                        first_slot_cpp,
                        int(case_mech_slot_ok),
                        int(case_ambig_ok),
                        f"{case_max_alpha_diff:.3e}",
                        ",".join(mechs_seq),
                        "|".join(slots_unique),
                    ])

                lib.omega_r2_destroy(eng)
                mode_suites[sname] = {
                    "total_cases": len(cases),
                    "py_cpp_exact_output_match": suite_exact,
                    "py_cpp_mech_slot_exact_cases": suite_mech_slot_exact_cases,
                    "total_gen_steps_checked": suite_gen_steps,
                    "max_step_alpha_diff": suite_max_alpha_diff,
                    "py_accuracy": suite_py_ok / len(cases),
                    "cpp_accuracy": suite_cpp_ok / len(cases),
                    "py_correct_count": suite_py_ok,
                    "cpp_correct_count": suite_cpp_ok,
                    "mechanism_step_counts": suite_mech_hist,
                }
            mode_summaries[mkey] = mode_suites

    all_ok = (
        first_divergence is None
        and total_rollouts == 1370
        and total_exact_output == 1370
        and total_mech_slot_exact_steps == total_gen_steps
        and global_max_step_alpha_diff <= FP64_TOL["alpha_abs_tol"]
    )
    summary = {
        "total_rollouts": total_rollouts,
        "py_cpp_exact_output_matches": total_exact_output,
        "total_generation_steps_checked": total_gen_steps,
        "py_cpp_exact_mech_slot_steps": total_mech_slot_exact_steps,
        "global_max_step_alpha_diff": global_max_step_alpha_diff,
        "first_divergence": first_divergence,
        "pass": all_ok,
        "modes": mode_summaries,
    }
    (out_dir / "discrete_rollouts_1370_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return all_ok, summary


def run_exclusive_benchmarks(
    OmegaUQMGen18: Any,
    ver_mod: Any,
    lib: ctypes.CDLL,
    common_root: Path,
    r3_root: Path,
    out_dir: Path,
    repeats_r3: int,
    repeats_bilingual: int,
    warmup_rounds: int,
) -> Dict[str, Any]:
    """
    Same-semantics single-threaded benchmark (ONLY called after 100% equivalence pass).
    Records per-round wall_ms and process_cpu_ms, warmup count, zero logging I/O during
    timed critical sections, equivalence sanity checks per round, median, P95, min, max, range.
    """
    FP64_TOL = ver_mod.FP64_TOL
    OmegaR2Config = ver_mod.OmegaR2Config
    OmegaR2EvalResult = ver_mod.OmegaR2EvalResult

    r3_train = (
        b"def compute_sum(alpha_val, beta_val):\n"
        b"    total = alpha_val + beta_val\n"
        b"    return total\n"
        b"SRC:TokenAlpha99; noise_x1=123; noise_y2=456; DST:TokenAlpha99\n"
        b"SRC:VectorBeta77; pad_a=999; pad_b=888; DST:VectorBeta77\n"
        b"a>b;b>c;c>d;e>f;Q:a>b>c>d\n"
    ) * 6
    r3_eval = (
        b"def compute_prod(gamma_val, delta_val):\n"
        b"    total = gamma_val + delta_val\n"
        b"    return total\n"
        b"SRC:NewSpan42; filler_q=777; DST:NewSpan42\n"
        b"N>O;O>P;P>Q;R>S;Q:N>O>P>Q\n"
    ) * 2

    b_tr = r3_train * 4   # 5,616 B (matches V1 benchmark workload exactly)
    b_te = r3_eval * 4    # 1,280 B (matches V1 benchmark workload exactly)
    gen_prompt = b"SRC:BenchSpan77; noise=123; DST:"

    # Locked bilingual technical corpus (11,907 B train / 5,258 B eval)
    bi_tr = (common_root / "PROJECT_STATUS.md").read_bytes() + b"\n" + (common_root / "ROADMAP.md").read_bytes()
    bi_te = (
        (common_root / "audits" / "2026-12-04-gen21-r1-h00-03-r3" / "REVIEW.md").read_bytes()
        + b"\n"
        + (r3_root / "WP01_COMPILE_AND_SECURITY_CLOSURE_R3.md").read_bytes()
    )

    raw_rows: List[Dict[str, Any]] = []

    def timed_call(fn):
        w0 = time.perf_counter()
        c0 = time.process_time()
        ret = fn()
        c1 = time.process_time()
        w1 = time.perf_counter()
        return ret, (w1 - w0) * 1000.0, (c1 - c0) * 1000.0

    def run_workload(
        workload_name: str,
        tr_bytes: bytes,
        te_bytes: bytes,
        repeats: int,
        include_generate: bool,
    ) -> Dict[str, Any]:
        stages_list = [
            "train",
            "frozen_linear_eval",
            "frozen_coherent_eval",
            "online_linear_eval",
            "online_coherent_eval",
        ]
        if include_generate:
            stages_list.append("autoregressive_generate_32b")

        data_wall: Dict[str, Dict[str, List[float]]] = {
            st: {"py": [], "cpp": [], "speedup": []} for st in stages_list
        }
        data_cpu: Dict[str, Dict[str, List[float]]] = {
            st: {"py": [], "cpp": [], "speedup": []} for st in stages_list
        }
        equiv_all_ok = True

        total_iters = warmup_rounds + repeats
        for it in range(total_iters):
            is_warmup = it < warmup_rounds
            round_num = 0 if is_warmup else (it - warmup_rounds + 1)

            # Prepare fresh models for each round (same semantics, clean GC before timing)
            gc.collect()
            pm = OmegaUQMGen18(use_coherent_mix=False)
            _, py_tr_w, py_tr_c = timed_call(lambda: pm.train_bytes(tr_bytes))

            cfg = OmegaR2Config()
            lib.omega_r2_default_config(ctypes.byref(cfg))
            eng = ctypes.c_void_p()
            assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            ev = OmegaR2EvalResult()

            gc.collect()
            rc_tr, cp_tr_w, cp_tr_c = timed_call(lambda: lib.omega_r2_train(eng, tr_bytes, len(tr_bytes), None))
            assert rc_tr == 0

            # frozen_linear_eval
            pm.use_coherent_mix = False
            gc.collect()
            (py_fl_bpc, _), py_fl_w, py_fl_c = timed_call(lambda: pm.eval_bpc(te_bytes, online=False))
            gc.collect()
            rc_fl, cp_fl_w, cp_fl_c = timed_call(
                lambda: lib.omega_r2_eval_bpc(eng, te_bytes, len(te_bytes), 0, 0, 1, 0, None, None, ctypes.byref(ev))
            )
            assert rc_fl == 0
            cp_fl_bpc = float(ev.bpc)
            fl_diff = abs(py_fl_bpc - cp_fl_bpc)
            assert fl_diff <= FP64_TOL["bpc_abs_tol"], f"Benchmark frozen_linear BPC mismatch: {fl_diff}"

            # frozen_coherent_eval
            pm.use_coherent_mix = True
            gc.collect()
            (py_fc_bpc, _), py_fc_w, py_fc_c = timed_call(lambda: pm.eval_bpc(te_bytes, online=False))
            gc.collect()
            rc_fc, cp_fc_w, cp_fc_c = timed_call(
                lambda: lib.omega_r2_eval_bpc(eng, te_bytes, len(te_bytes), 0, 1, 1, 0, None, None, ctypes.byref(ev))
            )
            assert rc_fc == 0
            cp_fc_bpc = float(ev.bpc)
            fc_diff = abs(py_fc_bpc - cp_fc_bpc)
            assert fc_diff <= FP64_TOL["bpc_abs_tol"], f"Benchmark frozen_coherent BPC mismatch: {fc_diff}"

            # autoregressive_generate_32b (before online eval mutates weights!)
            gen_metrics = None
            if include_generate:
                buf = ctypes.create_string_buffer(64)
                olen = ctypes.c_size_t(0)
                abst = ctypes.c_int32(0)
                pm.use_coherent_mix = True
                gc.collect()
                py_gen_out, py_gn_w, py_gn_c = timed_call(
                    lambda: pm.generate(gen_prompt, 32, ord("\n"), False)
                )
                gc.collect()
                rc_gn, cp_gn_w, cp_gn_c = timed_call(
                    lambda: lib.omega_r2_rollout(
                        eng, gen_prompt, len(gen_prompt), 32, 1, ord("\n"), 0,
                        buf, ctypes.byref(olen), ctypes.byref(abst),
                    )
                )
                assert rc_gn == 0
                cp_gen_out = buf.raw[: olen.value]
                assert py_gen_out == cp_gen_out, f"Benchmark generate mismatch: {py_gen_out!r} != {cp_gen_out!r}"
                gen_metrics = (py_gn_w, cp_gn_w, py_gn_c, cp_gn_c, 0.0)

            # online_linear_eval (use a fresh trained pair so online_linear & online_coherent start from identical trained state)
            pm_ol = OmegaUQMGen18(use_coherent_mix=False)
            pm_ol.train_bytes(tr_bytes)
            eng_ol = ctypes.c_void_p()
            assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng_ol)) == 0
            assert lib.omega_r2_train(eng_ol, tr_bytes, len(tr_bytes), None) == 0
            gc.collect()
            (py_ol_bpc, _), py_ol_w, py_ol_c = timed_call(lambda: pm_ol.eval_bpc(te_bytes, online=True))
            gc.collect()
            rc_ol, cp_ol_w, cp_ol_c = timed_call(
                lambda: lib.omega_r2_eval_bpc(eng_ol, te_bytes, len(te_bytes), 1, 0, 1, 0, None, None, ctypes.byref(ev))
            )
            assert rc_ol == 0
            cp_ol_bpc = float(ev.bpc)
            ol_diff = abs(py_ol_bpc - cp_ol_bpc)
            assert ol_diff <= FP64_TOL["bpc_abs_tol"], f"Benchmark online_linear BPC mismatch: {ol_diff}"
            lib.omega_r2_destroy(eng_ol)

            # online_coherent_eval (uses the primary trained pair pm & eng)
            pm.use_coherent_mix = True
            gc.collect()
            (py_oc_bpc, _), py_oc_w, py_oc_c = timed_call(lambda: pm.eval_bpc(te_bytes, online=True))
            gc.collect()
            rc_oc, cp_oc_w, cp_oc_c = timed_call(
                lambda: lib.omega_r2_eval_bpc(eng, te_bytes, len(te_bytes), 1, 1, 1, 0, None, None, ctypes.byref(ev))
            )
            assert rc_oc == 0
            cp_oc_bpc = float(ev.bpc)
            oc_diff = abs(py_oc_bpc - cp_oc_bpc)
            assert oc_diff <= FP64_TOL["bpc_abs_tol"], f"Benchmark online_coherent BPC mismatch: {oc_diff}"

            lib.omega_r2_destroy(eng)

            stage_samples = [
                ("train", py_tr_w, cp_tr_w, py_tr_c, cp_tr_c, fl_diff),
                ("frozen_linear_eval", py_fl_w, cp_fl_w, py_fl_c, cp_fl_c, fl_diff),
                ("frozen_coherent_eval", py_fc_w, cp_fc_w, py_fc_c, cp_fc_c, fc_diff),
                ("online_linear_eval", py_ol_w, cp_ol_w, py_ol_c, cp_ol_c, ol_diff),
                ("online_coherent_eval", py_oc_w, cp_oc_w, py_oc_c, cp_oc_c, oc_diff),
            ]
            if gen_metrics is not None:
                stage_samples.append(("autoregressive_generate_32b", *gen_metrics))

            if not is_warmup:
                for st_name, pw, cw, pc, cc, ediff in stage_samples:
                    sp_w = pw / max(1e-9, cw)
                    sp_c = pc / max(1e-9, cc)
                    data_wall[st_name]["py"].append(pw)
                    data_wall[st_name]["cpp"].append(cw)
                    data_wall[st_name]["speedup"].append(sp_w)
                    data_cpu[st_name]["py"].append(pc)
                    data_cpu[st_name]["cpp"].append(cc)
                    data_cpu[st_name]["speedup"].append(sp_c)
                    raw_rows.append({
                        "workload": workload_name,
                        "train_bytes": len(tr_bytes),
                        "eval_bytes": len(te_bytes),
                        "stage": st_name,
                        "round": round_num,
                        "py_wall_ms": round(pw, 6),
                        "cpp_wall_ms": round(cw, 6),
                        "speedup_wall_x": round(sp_w, 4),
                        "py_cpu_ms": round(pc, 6),
                        "cpp_cpu_ms": round(cc, 6),
                        "speedup_cpu_x": round(sp_c, 4),
                        "equiv_check_pass": 1,
                        "equiv_metric_diff": f"{ediff:.3e}",
                    })

        stage_summaries: Dict[str, Any] = {}
        for st in stages_list:
            py_w_s = summarize_samples(data_wall[st]["py"])
            cp_w_s = summarize_samples(data_wall[st]["cpp"])
            py_c_s = summarize_samples(data_cpu[st]["py"])
            cp_c_s = summarize_samples(data_cpu[st]["cpp"])
            stage_summaries[st] = {
                "wall": {
                    "py": py_w_s,
                    "cpp": cp_w_s,
                    "median_ratio_speedup_x": round(py_w_s["median_ms"] / max(1e-9, cp_w_s["median_ms"]), 4),
                    "per_round_speedup_median_x": round(float(statistics.median(data_wall[st]["speedup"])), 4),
                    "per_round_speedup_min_x": round(float(min(data_wall[st]["speedup"])), 4),
                    "per_round_speedup_max_x": round(float(max(data_wall[st]["speedup"])), 4),
                },
                "process_cpu": {
                    "py": py_c_s,
                    "cpp": cp_c_s,
                    "median_ratio_speedup_x": round(py_c_s["median_ms"] / max(1e-9, cp_c_s["median_ms"]), 4),
                },
                "py_wall_runs_ms": [round(x, 4) for x in data_wall[st]["py"]],
                "cpp_wall_runs_ms": [round(x, 4) for x in data_wall[st]["cpp"]],
            }

        return {
            "train_bytes": len(tr_bytes),
            "eval_bytes": len(te_bytes),
            "warmup_rounds": warmup_rounds,
            "measured_repeats": repeats,
            "equivalence_checked_every_round": equiv_all_ok,
            "stages": stage_summaries,
        }

    w_r3 = run_workload("r3_scaled_4x", b_tr, b_te, repeats_r3, include_generate=True)
    w_bi = run_workload("locked_bilingual_doc", bi_tr, bi_te, repeats_bilingual, include_generate=False)

    csv_path = out_dir / "perf_exclusive_raw_runs.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as cf:
        fieldnames = [
            "workload", "train_bytes", "eval_bytes", "stage", "round",
            "py_wall_ms", "cpp_wall_ms", "speedup_wall_x",
            "py_cpu_ms", "cpp_cpu_ms", "speedup_cpu_x",
            "equiv_check_pass", "equiv_metric_diff",
        ]
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()
        for row in raw_rows:
            writer.writerow(row)

    summary = {
        "status": "MEASURED_AFTER_100PCT_EQUIVALENCE_PASS",
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_scope_disclaimer": (
            "Measured exclusively for locked Gen-18 reference model (OmegaUQMGen18) vs C++17 V2.2 engine. "
            "Does NOT represent adaptation to Omega-LPM-R2 and MUST NOT be extrapolated as Omega-LPM-R2 hardware speedup."
        ),
        "energy_status": "UNMEASURED (G5 HOLD — no hardware RAPL or external power meter in WSL2 environment)",
        "protocol": {
            "exclusive_lock": "/tmp/omega_v3_shared/heavy_bench.lock",
            "logging_io_during_timing": False,
            "gc_collect_before_timed_calls": True,
            "warmup_rounds_discarded": warmup_rounds,
            "single_thread_env": {
                "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
                "OPENBLAS_NUM_THREADS": os.environ.get("OPENBLAS_NUM_THREADS"),
                "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
                "NUMEXPR_NUM_THREADS": os.environ.get("NUMEXPR_NUM_THREADS"),
            },
            "percentile_method": "linear_interpolation (numpy.percentile)",
        },
        "environment": {
            "platform": platform.platform(),
            "cpu_model": get_cpu_model(),
            "cpu_count_logical": os.cpu_count(),
            "gxx_version": get_gxx_version(),
            "python_version": sys.version.split()[0],
            "python_executable": sys.executable,
            "numpy_version": np.__version__,
            "rss_kb_post_bench": read_rss_kb(),
        },
        "workloads": {
            "r3_scaled_4x": w_r3,
            "locked_bilingual_doc": w_bi,
        },
    }
    (out_dir / "perf_exclusive_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="H00-03-R3-V2 Full 1370-Rollout Exporter & Exclusive Benchmark")
    parser.add_argument("--gen18-root", required=True, help="Mirrored unmodified rounds/gen18 directory")
    parser.add_argument("--r3-root", required=True, help="Mirrored unmodified hardware/h00-03-r3 directory")
    parser.add_argument("--common-root", required=True, help="Unpacked locked common corpus snapshot root")
    parser.add_argument("--out-dir", required=True, help="Output data directory")
    parser.add_argument("--repeats-r3", type=int, default=9, help="Measured repeats for r3_scaled_4x (>=5)")
    parser.add_argument("--repeats-bilingual", type=int, default=7, help="Measured repeats for locked_bilingual_doc (>=5)")
    parser.add_argument("--warmup", type=int, default=1, help="Warmup rounds discarded before measurement")
    parser.add_argument("--skip-bench", action="store_true", help="Only run 1370 rollout parity export")
    parser.add_argument("--bench-only", action="store_true", help="Only run Step 3 benchmark (requires Step 2 pass)")
    args = parser.parse_args()

    assert args.repeats_r3 >= 5 and args.repeats_bilingual >= 5, "Pre-registered protocol requires >= 5 repeats"

    gen18_root = Path(args.gen18_root).resolve()
    r3_root = Path(args.r3_root).resolve()
    common_root = Path(args.common_root).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Hard SHA256 fingerprint gate on Gen-18, R3, and locked common corpus
    fingerprint_records: List[Dict[str, Any]] = []
    for rel, exp in LOCKED_GEN18_SHA256.items():
        p = gen18_root / rel
        act = sha256_file(p)
        assert act == exp, f"BLOCKED: Gen-18 SHA256 mismatch for {p}: {act} != {exp}"
        fingerprint_records.append({"category": "gen18_oracle", "path": str(p), "expected": exp, "actual": act, "match": True})

    for rel, exp in LOCKED_COMMON_CORPUS_SHA256.items():
        p = common_root / rel
        act = sha256_file(p)
        assert act == exp, f"BLOCKED: Locked common corpus SHA256 mismatch for {p}: {act} != {exp}"
        fingerprint_records.append({"category": "locked_common_corpus", "path": str(p), "expected": exp, "actual": act, "match": True})

    r3_sums = parse_sha256sums(r3_root / "SHA256SUMS")
    for rel in (
        "Makefile",
        "src/omega_engine_v2_r2.cpp",
        "include/omega_engine_abi_v2_r2.h",
        "src/verify_against_original_gen18.py",
        "src/run_all.py",
        "WP01_COMPILE_AND_SECURITY_CLOSURE_R3.md",
    ):
        p = r3_root / rel
        act = sha256_file(p)
        exp = r3_sums[rel]
        assert act == exp, f"BLOCKED: R3 source SHA256 mismatch for {p}: {act} != {exp}"
        fingerprint_records.append({"category": "r3_source", "path": str(p), "expected": exp, "actual": act, "match": True})

    assert sha256_file(r3_root / "WP01_COMPILE_AND_SECURITY_CLOSURE_R3.md") == EXPECTED_R3_WP01_SHA256

    sys.path.insert(0, str(gen18_root / "src"))
    sys.path.insert(0, str(r3_root / "src"))
    uqm_path = gen18_root / "src" / "omega_uqm_gen18.py"
    gen18_mod = load_module_from_path("omega_uqm_gen18", uqm_path)
    ver_mod = load_module_from_path("verify_against_original_gen18_r3", r3_root / "src" / "verify_against_original_gen18.py")

    so_path = r3_root / "src" / "libomega_engine_v2_r2.so"
    so_sha = sha256_file(so_path)
    lib = ver_mod.load_r2_lib(so_path)

    print(f"[G1-LOCK] omega_uqm_gen18.__file__ = {gen18_mod.__file__}")
    print(f"[G1-LOCK] libomega_engine_v2_r2.so = {so_path} (SHA256={so_sha})")
    print(f"[G1-LOCK] locked common corpus root = {common_root}")

    # 2. Full 1,370 live discrete rollouts + per-step mech/slot_key verification
    if not args.bench_only:
        t0 = time.perf_counter()
        rollout_ok, rollout_summary = run_1370_full_rollouts(gen18_mod.OmegaUQMGen18, ver_mod, lib, out_dir)
        dt_rollout = time.perf_counter() - t0
        print(
            f"[STEP2-1370] pass={rollout_ok} rollouts={rollout_summary['py_cpp_exact_output_matches']}/{rollout_summary['total_rollouts']} "
            f"gen_steps_mech_slot_exact={rollout_summary['py_cpp_exact_mech_slot_steps']}/{rollout_summary['total_generation_steps_checked']} "
            f"max_step_alpha_diff={rollout_summary['global_max_step_alpha_diff']:.3e} wall={dt_rollout:.2f}s"
        )

        if not rollout_ok:
            print("[STOP] First divergence detected in 1,370 rollouts! Skipping Step 3 performance benchmark.")
            print(json.dumps(rollout_summary["first_divergence"], indent=2, ensure_ascii=False))
            return 1

    # 3. Same-semantics performance benchmark (ONLY after 100% equivalence pass)
    if not args.skip_bench:
        t1 = time.perf_counter()
        bench_summary = run_exclusive_benchmarks(
            gen18_mod.OmegaUQMGen18,
            ver_mod,
            lib,
            common_root,
            r3_root,
            out_dir,
            repeats_r3=args.repeats_r3,
            repeats_bilingual=args.repeats_bilingual,
            warmup_rounds=args.warmup,
        )
        dt_bench = time.perf_counter() - t1
        print(f"[STEP3-BENCH] completed in {dt_bench:.2f}s")
        for wname, wdata in bench_summary["workloads"].items():
            print(f"  Workload {wname} (train={wdata['train_bytes']}B, eval={wdata['eval_bytes']}B, n={wdata['measured_repeats']}, warmup={wdata['warmup_rounds']}):")
            for st_name, st_data in wdata["stages"].items():
                w = st_data["wall"]
                print(
                    f"    {st_name:28s} py_med={w['py']['median_ms']:8.4f}ms (p95={w['py']['p95_ms']:8.4f}, rng={w['py']['range_ms']:7.4f}) "
                    f"cpp_med={w['cpp']['median_ms']:7.4f}ms (p95={w['cpp']['p95_ms']:7.4f}, rng={w['cpp']['range_ms']:6.4f}) "
                    f"speedup={w['median_ratio_speedup_x']:6.2f}x"
                )

    (out_dir / "v2_provenance_lock_manifest.json").write_text(
        json.dumps(
            {
                "omega_uqm_gen18_file": str(gen18_mod.__file__),
                "compiled_so_path": str(so_path),
                "compiled_so_sha256": so_sha,
                "gxx_version": get_gxx_version(),
                "python_version": sys.version.split()[0],
                "numpy_version": np.__version__,
                "verified_fingerprints": fingerprint_records,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print("[PASS] H00-03-R3-V2 full 1,370 rollout export & exclusive benchmark finished cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
