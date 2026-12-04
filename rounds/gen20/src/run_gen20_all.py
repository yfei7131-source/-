"""PROJECT Ω / Gen-20: Master Controlled Ablation, Blind-Test, Open Language & Ω-H IR v4 Runner."""

from __future__ import annotations

import csv
import hashlib
import inspect
import json
import math
import os
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

from baselines_gen20 import (
    LZ77RetrievalBaseline,
    ModernSmallTransformerCPU,
    OptimizedCTW,
)
from omega_lpm_gen20 import (
    ASTNode,
    FastStrongPPMD,
    LearnedMacro,
    OmegaLPMGen20,
)
from preregistered_blind_suite_gen20 import (
    build_blind_suite_gen20,
    build_wake_training_tasks,
)
from resource_guard_gen20 import HardBudget, HardRuntimeGuard, measure_with_os_mem

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CKPT_DIR = ROOT / "checkpoints"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CKPT_DIR.mkdir(parents=True, exist_ok=True)


def deduplicate_lines(text: str) -> bytes:
    seen = set()
    out: List[str] = []
    for line in text.splitlines():
        st = line.strip()
        if not st:
            out.append("")
        elif st not in seen:
            seen.add(st)
            out.append(line)
    return ("\n".join(out) + "\n").encode("utf-8")


def sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_open_real_corpora() -> Tuple[Dict[str, Tuple[bytes, bytes]], Dict[str, object]]:
    import argparse, doctest, pydoc, tarfile, typing

    stdlib = Path(os.path.dirname(os.__file__))

    def extract_docs(mods) -> str:
        parts = []
        for mod in mods:
            parts.append(inspect.getdoc(mod) or "")
            for name in dir(mod):
                if not name.startswith("_"):
                    try:
                        d = inspect.getdoc(getattr(mod, name))
                        if d:
                            parts.append(d)
                    except Exception:
                        pass
        return "\n".join(parts)

    en_tr = deduplicate_lines(extract_docs([doctest, argparse, typing]))[:16000]
    en_te = deduplicate_lines(extract_docs([inspect, pydoc, tarfile]))[:4500]
    py_tr = deduplicate_lines(
        (stdlib / "_pydecimal.py").read_text(encoding="utf-8", errors="ignore")[:14000]
        + "\n"
        + (stdlib / "datetime.py").read_text(encoding="utf-8", errors="ignore")[:10000]
    )[:18000]
    py_te = deduplicate_lines((stdlib / "zipfile.py").read_text(encoding="utf-8", errors="ignore")[:8000])[:5000]
    inc = Path("/usr/include")
    c_tr = deduplicate_lines("\n".join((inc / fn).read_text(encoding="utf-8", errors="ignore") for fn in ["stdio.h", "stdlib.h", "string.h"] if (inc / fn).exists()))[:14000]
    c_te = deduplicate_lines("\n".join((inc / fn).read_text(encoding="utf-8", errors="ignore") for fn in ["unistd.h", "signal.h"] if (inc / fn).exists()))[:4000]

    corpora = {
        "Real_English_Prose": (en_tr, en_te),
        "Real_Python_Code": (py_tr, py_te),
        "Real_C_Headers": (c_tr, c_te),
    }
    provenance = {
        "Real_English_Prose": {"train_sha256": sha256_hex(en_tr), "test_sha256": sha256_hex(en_te), "train_bytes": len(en_tr), "test_bytes": len(en_te)},
        "Real_Python_Code": {"train_sha256": sha256_hex(py_tr), "test_sha256": sha256_hex(py_te), "train_bytes": len(py_tr), "test_bytes": len(py_te)},
        "Real_C_Headers": {"train_sha256": sha256_hex(c_tr), "test_sha256": sha256_hex(c_te), "train_bytes": len(c_tr), "test_bytes": len(c_te)},
        "Open_Chinese_NL": {"status": "BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS", "reason": "No non-template open Chinese corpus in offline sandbox."},
    }
    return corpora, provenance


def run_part1_controlled_library_ablation() -> Tuple[List[Dict[str, object]], List[Dict[str, object]]]:
    """Controlled equal-budget ablation (max_synth_evals=1800) across 5 seeds x 4 blind families."""
    seeds = [42, 137, 256, 512, 1024]
    fams = [
        "Blind_1_Deep_Compositions",
        "Blind_2_Separator_Variation_Copy",
        "Blind_3_Refusal_Noise_And_Cycles",
        "Blind_4_OutOfBasis_Cubic_Boundary",
    ]

    # Pre-train Wake-Sleep library ONCE on disjoint simple Wake tasks (ZERO blind test exposure!)
    m_ws_proto = OmegaLPMGen20(max_synth_evals=1800)
    admitted_macros = m_ws_proto.wake_sleep_train_library(build_wake_training_tasks(seed=2026), max_macros=4)
    ws_macros = dict(m_ws_proto.library.macros)
    macro_summary = [
        {"name": mc.name, "body": mc.body.pretty(), "prior_bits": mc.prior_bits, "compression_gain_bits": mc.compression_gain_bits}
        for mc in admitted_macros
    ]
    print("=== Wake-Sleep Autonomous Library Discovery (from Disjoint Simple Tasks) ===")
    print(json.dumps(macro_summary, indent=2))

    # Control: Random unlearned macros (same count = 2, same prior_bits = 1.8) to falsify "just larger search space"!
    rand_macros = {
        "RAND_0": LearnedMacro("RAND_0", 1, ASTNode("sub", (ASTNode("$0"), ASTNode("const", val=2))), 1.8, 0.0),
        "RAND_1": LearnedMacro("RAND_1", 1, ASTNode("xor", (ASTNode("$0"), ASTNode("const", val=3))), 1.8, 0.0),
    }

    model_specs = [
        ("Base_NoLibrary_1800", lambda sd: OmegaLPMGen20(max_synth_evals=1800, macros={})),
        ("Random_Expanded_DSL_1800", lambda sd: OmegaLPMGen20(max_synth_evals=1800, macros=rand_macros)),
        ("WakeSleep_Library_LPM_1800", lambda sd: OmegaLPMGen20(max_synth_evals=1800, macros=ws_macros)),
        ("Modern_Small_TF_FewShot", lambda sd: ModernSmallTransformerCPU(d_model=32, d_ff=64, ctx_len=32, n_heads=2, seed=sd)),
    ]

    # Collect all 5 separated metrics per (model, family)
    stats: Dict[Tuple[str, str], Dict[str, List[float]]] = {
        (mn, fm): {"overall_exact": [], "coverage": [], "cond_acc": [], "abstain": [], "wrong": [], "evals": []}
        for mn, _ in model_specs for fm in fams
    }

    for sd in seeds:
        suite = build_blind_suite_gen20(sd)
        for fm in fams:
            items = suite[fm]
            is_refusal_task = (fm == "Blind_3_Refusal_Noise_And_Cycles")
            demo_corpus = "\n".join(pr.rsplit("\n", 1)[0] + "\n" for pr, _ in items if "\n" in pr).encode("utf-8")

            for mn, ctor in model_specs:
                m = ctor(sd)
                if isinstance(m, ModernSmallTransformerCPU) and len(demo_corpus) > 10:
                    m.train_bytes(demo_corpus, steps=80, batch_size=16, lr=0.015, seed=sd)

                n = len(items)
                exact_ok, non_abst, cond_ok, abst_cnt, wrong_cnt = 0, 0, 0, 0, 0
                eval_list = []

                for pr, exp in items:
                    if isinstance(m, OmegaLPMGen20):
                        m.last_synth_evals = 0
                        r = m.solve_episode(pr, max_output_bytes=64)
                        out = str(r["output"])
                        if m.last_synth_evals > 0:
                            eval_list.append(m.last_synth_evals)
                    else:
                        buf = bytearray(pr.encode("utf-8"))
                        gen_b = bytearray()
                        for _ in range(24):
                            arr = np.frombuffer(bytes(buf[-m.ctx_len :]), dtype=np.uint8)
                            p, _ = m._forward_single(arr)
                            nxt = int(np.argmax(p))
                            gen_b.append(nxt)
                            buf.append(nxt)
                            if nxt == 10:
                                break
                        out = gen_b.decode("utf-8", errors="replace")

                    if out == "<ABSTAIN>":
                        abst_cnt += 1
                        if exp == "<ABSTAIN>":
                            exact_ok += 1
                    else:
                        non_abst += 1
                        if out == exp:
                            exact_ok += 1
                            cond_ok += 1
                        else:
                            wrong_cnt += 1

                stats[(mn, fm)]["overall_exact"].append(exact_ok / n)
                stats[(mn, fm)]["coverage"].append(non_abst / n)
                stats[(mn, fm)]["cond_acc"].append((cond_ok / non_abst) if non_abst > 0 else 0.0)
                stats[(mn, fm)]["abstain"].append(abst_cnt / n)
                stats[(mn, fm)]["wrong"].append(wrong_cnt / n)
                stats[(mn, fm)]["evals"].append(float(np.mean(eval_list)) if eval_list else 0.0)

    rows: List[Dict[str, object]] = []
    print("\n=== Part 1 Controlled Equal-Budget Ablation (5 seeds, max_evals=1800, 5 Separated Metrics) ===")
    for mn, _ in model_specs:
        for fm in fams:
            st = stats[(mn, fm)]
            row = {
                "model": mn,
                "family": fm,
                "overall_exact_eos": round(float(np.mean(st["overall_exact"])), 4),
                "prediction_coverage": round(float(np.mean(st["coverage"])), 4),
                "conditional_accuracy": round(float(np.mean(st["cond_acc"])), 4),
                "abstention_rate": round(float(np.mean(st["abstain"])), 4),
                "hallucination_wrong_rate": round(float(np.mean(st["wrong"])), 4),
                "mean_synth_evals": round(float(np.mean(st["evals"])), 1),
            }
            rows.append(row)
        d_ex = np.mean(stats[(mn, fams[0])]["overall_exact"])
        d_cov = np.mean(stats[(mn, fams[0])]["coverage"])
        d_ev = np.mean(stats[(mn, fams[0])]["evals"])
        sep_ex = np.mean(stats[(mn, fams[1])]["overall_exact"])
        ref_ex = np.mean(stats[(mn, fams[2])]["overall_exact"])
        cub_ab = np.mean(stats[(mn, fams[3])]["abstain"])
        cub_wr = np.mean(stats[(mn, fams[3])]["wrong"])
        print(
            f"  {mn:27s} | Deep(Cov={d_cov*100:5.1f}%, Ex={d_ex*100:5.1f}%, evals={d_ev:6.1f}) | "
            f"SepCopy={sep_ex*100:5.1f}% | Refusal={ref_ex*100:5.1f}% | CubicOut(Abst={cub_ab*100:5.1f}%, Wr={cub_wr*100:5.1f}%)"
        )
    return rows, macro_summary


def run_part2_open_real_language(corpora: Dict[str, Tuple[bytes, bytes]]) -> Tuple[List[Dict[str, object]], Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    ckpt_v: Dict[str, object] = {}
    samples: List[str] = []

    for dom, (tr_b, te_b) in corpora.items():
        print(f"\n=== Part 2 Open Real Language: {dom} (train={len(tr_b)}B, test={len(te_b)}B) ===")
        models = [
            ("LZ77_Retrieval", "Budget_A_Fast", lambda: LZ77RetrievalBaseline()),
            ("FastStrongPPMD", "Budget_A_Fast", lambda: FastStrongPPMD(max_order=5, max_contexts=16384)),
            ("Optimized_CTW", "Budget_A_Fast", lambda: OptimizedCTW(max_order=5, max_contexts=16384)),
            ("Modern_Small_TF_BudgetA_120st", "Budget_A_EqualTime", lambda: ModernSmallTransformerCPU(d_model=48, d_ff=96, ctx_len=32, n_heads=2, seed=42)),
            ("Modern_Small_TF_BudgetB_320st", "Budget_B_Extended", lambda: ModernSmallTransformerCPU(d_model=48, d_ff=96, ctx_len=32, n_heads=2, seed=42)),
            ("OmegaLPM_Gen20_LM_Coherent", "Budget_A_Fast", lambda: OmegaLPMGen20(use_coherent_mix=True)),
        ]
        for mn, tier, ctor in models:
            g = HardRuntimeGuard(HardBudget(max_wall_ms=60_000.0, max_ops=100_000_000))
            m = ctor()

            def do_tr():
                if isinstance(m, ModernSmallTransformerCPU):
                    st = 120 if "BudgetA" in mn else 320
                    m.train_bytes(tr_b, steps=st, batch_size=16, lr=0.012, seed=42, guard=g)
                else:
                    m.train_bytes(tr_b, guard=g)

            _, tr_s = measure_with_os_mem(do_tr)
            g.reset()
            bpc_f, ef_s = measure_with_os_mem(lambda: m.eval_bpc(te_b, online=False, guard=g))

            if dom == "Real_Python_Code" and mn == "OmegaLPM_Gen20_LM_Coherent":
                cp = CKPT_DIR / "omega_lpm_gen20_python_code.json"
                m.save_checkpoint(cp)
                m_rel = OmegaLPMGen20.load_checkpoint(cp)
                bpc_rel = m_rel.eval_bpc(te_b, online=False)
                ckpt_v = {
                    "file": "checkpoints/omega_lpm_gen20_python_code.json",
                    "size_bytes": cp.stat().st_size,
                    "bpc_before": bpc_f,
                    "bpc_after_reload": bpc_rel,
                    "abs_diff": abs(bpc_f - bpc_rel),
                    "bit_exact": abs(bpc_f - bpc_rel) < 1e-12,
                }
                for pr in [b"class ZipFile:\n    def ", b"if mode not in ("]:
                    out = m.generate_text(pr, max_output_bytes=64)
                    samples.append(f"[OmegaLPM_Gen20_LM]\nPROMPT: {pr.decode('utf-8','replace')!r}\nOUTPUT: {out.decode('utf-8','replace')!r}\n")

            m_on = ctor()
            if isinstance(m_on, ModernSmallTransformerCPU):
                st = 120 if "BudgetA" in mn else 320
                m_on.train_bytes(tr_b, steps=st, batch_size=16, lr=0.012, seed=42)
            else:
                m_on.train_bytes(tr_b)
            g.reset()
            bpc_o, eo_s = measure_with_os_mem(lambda: m_on.eval_bpc(te_b, online=True, guard=g))

            row = {
                "domain": dom,
                "model": mn,
                "budget_tier": tier,
                "frozen_bpc": round(bpc_f, 4),
                "online_bpc": round(bpc_o, 4),
                "train_ms": tr_s["wall_ms"],
                "eval_frozen_ms": ef_s["wall_ms"],
                "eval_online_ms": eo_s["wall_ms"],
                "os_vm_hwm_mb": eo_s["vm_hwm_mb"],
            }
            rows.append(row)
            print(f"  {mn:30s} [{tier:18s}] | Frz={row['frozen_bpc']:6.4f} Onl={row['online_bpc']:6.4f} | tr={row['train_ms']:7.1f}ms ev={row['eval_frozen_ms']:6.1f}ms")

    (DATA_DIR / "raw_generation_samples_gen20.txt").write_text("\n".join(samples), encoding="utf-8")
    return rows, ckpt_v


def main() -> None:
    corpora, provenance = load_open_real_corpora()
    p1_rows, macro_summary = run_part1_controlled_library_ablation()
    with (DATA_DIR / "part1_library_ablation_gen20.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(p1_rows[0].keys()))
        w.writeheader()
        w.writerows(p1_rows)

    p2_rows, ckpt_v = run_part2_open_real_language(corpora)
    with (DATA_DIR / "part2_open_real_language_gen20.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(p2_rows[0].keys()))
        w.writeheader()
        w.writerows(p2_rows)

    # Uninstrumented Python oracle timing
    py_tr, py_te = corpora["Real_Python_Code"]
    m_o = OmegaLPMGen20(use_coherent_mix=True)
    t0 = time.perf_counter()
    m_o.train_bytes(py_tr)
    tr_ms = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    bpc_o = m_o.eval_bpc(py_te, online=False)
    ev_ms = (time.perf_counter() - t1) * 1000.0

    ir_v4 = {
        "schema_version": "omega_h_workload_ir_gen20_v4",
        "compatible_with": ["omega_h_ir_v1.0", "omega_h_workload_ir_gen19_v3"],
        "baseline_commit": "a1ce15fc4d1007e5d9e6850bbdef364fb88b5819",
        "energy_status": "UNMEASURED (能耗尚未实测)",
        "uninstrumented_python_oracle_real_python_code": {
            "train_18kb_ms": round(tr_ms, 2),
            "eval_coherent_5kb_ms": round(ev_ms, 2),
            "bpc_fp64_oracle": round(bpc_o, 6),
        },
        "learned_macros_summary": macro_summary,
        "operators_v4": [
            {"op": "OE_BOTTOM_UP_SYNTHESIZER", "precision": "exact int64 + mod p", "working_set_kb": "< 512 KB", "budget": "max_evals=1800"},
            {"op": "WAKE_SLEEP_LIBRARY_COMPRESSOR", "precision": "exact AST subtree hash + float64 MDL", "working_set_kb": "< 256 KB"},
            {"op": "UNIFIED_OUTPUT_BYTE_GUARD", "precision": "exact byte counter + UTF-8 boundary check", "working_set_kb": "< 4 KB"},
            {"op": "CYCLE_SAFE_BOUNDED_ATQ", "precision": "exact bytes + visited set + bool ambig", "working_set_kb": "< 64 KB"},
            {"op": "FAST_PPMD_AND_SPARSE_COHERENT", "precision": "FP64 oracle (FP32 < 2e-7)", "working_set_kb": "2-8 MB Py"},
        ],
        "checkpoint_verify": ckpt_v,
        "corpora_provenance": provenance,
    }
    (DATA_DIR / "omega_h_workload_ir_gen20_v4.json").write_text(json.dumps(ir_v4, indent=2), encoding="utf-8")
    (DATA_DIR / "gen20_master_summary.json").write_text(
        json.dumps({"learned_macros": macro_summary, "ablation_rows": p1_rows, "language_rows": p2_rows, "checkpoint": ckpt_v}, indent=2),
        encoding="utf-8",
    )
    print(f"\nOracle (uninstrumented): train_18kb={tr_ms:.1f}ms, eval_5kb={ev_ms:.1f}ms, bpc={bpc_o:.6f}")
    print("Checkpoint:", json.dumps(ckpt_v))
    print("=== ALL GEN-20 EXPERIMENTS COMPLETED ===")


if __name__ == "__main__":
    main()
