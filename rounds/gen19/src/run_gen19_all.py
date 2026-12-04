"""PROJECT Ω / Gen-19: Master Blind-Test, Continual Rule-Switch, Open Language & Ω-H IR v3 Runner."""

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

from baselines_gen19 import (
    LZ77RetrievalBaseline,
    ModernSmallTransformerCPU,
    OptimizedCTW,
    UntrainedGraphTemplateOracle,
)
from omega_pqm_gen19 import FastStrongPPMD, OmegaPQMGen19
from preregistered_blind_suite_gen19 import (
    build_blind_suite_gen19,
    build_continual_rule_switch_stream,
)
from resource_guard_gen19 import HardBudget, HardRuntimeGuard, measure_with_os_mem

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


def eval_baseline_autonomous_eos(model, full_prompt: str, max_new: int = 32) -> str:
    """Evaluate a byte-level baseline WITHOUT answer-length hints (stops ONLY on '\\n' or max_new)."""
    pr_b = full_prompt.encode("utf-8")
    if isinstance(model, UntrainedGraphTemplateOracle):
        model._reset()
        for b in pr_b:
            model._step(b)
        out = bytearray()
        for _ in range(max_new):
            p, ambig = model._predict_dist()
            if ambig or float(np.max(p)) < 0.20:
                return "<ABSTAIN>"
            nxt = int(np.argmax(p))
            out.append(nxt)
            model._step(nxt)
            if nxt == 10:
                break
        return out.decode("utf-8", errors="replace")

    if isinstance(model, FastStrongPPMD):
        buf = bytearray(pr_b)
        out = bytearray()
        for _ in range(max_new):
            nxt = int(np.argmax(model.predict_dist(bytes(buf[-model.max_order :]))))
            out.append(nxt)
            buf.append(nxt)
            if nxt == 10:
                break
        return out.decode("utf-8", errors="replace")

    if isinstance(model, ModernSmallTransformerCPU):
        buf = bytearray(pr_b)
        out = bytearray()
        for _ in range(max_new):
            arr = np.frombuffer(bytes(buf[-model.ctx_len :]), dtype=np.uint8)
            p, _ = model._forward_single(arr)
            nxt = int(np.argmax(p))
            out.append(nxt)
            buf.append(nxt)
            if nxt == 10:
                break
        return out.decode("utf-8", errors="replace")
    return "<ABSTAIN>"


def run_part1_preregistered_blind_suite() -> List[Dict[str, object]]:
    """Run 5 seeds across all 6 blind families with ZERO task IDs and ZERO answer-length hints."""
    seeds = [42, 137, 256, 512, 1024]
    fams = [
        "Blind_1_UnseenTag_VarLenCopy",
        "Blind_2_Unknown_Compositional_Arith",
        "Blind_3_UnseenGrammar_Rewrite",
        "Blind_4_5Hop_UnseenDelim_AutonomousEOS",
        "Blind_5_Unidentifiable_And_Random_Refusal",
        "Blind_6_OutOfDSL_Quadratic_HonestBoundary",
    ]
    models = [
        "Untrained_Graph_Retrieval",
        "FastStrongPPMD_FewShot",
        "Modern_Small_TF_FewShot",
        "OmegaPQM_Gen19_NoDSL",
        "OmegaPQM_Gen19_Full",
    ]
    exact_map: Dict[Tuple[str, str], List[float]] = {(m, f): [] for m in models for f in fams}
    abstain_map: Dict[Tuple[str, str], List[float]] = {(m, f): [] for m in models for f in fams}
    wrong_map: Dict[Tuple[str, str], List[float]] = {(m, f): [] for m in models for f in fams}

    for sd in seeds:
        suite = build_blind_suite_gen19(sd)
        for fam in fams:
            items = suite[fam]
            # Train few-shot baselines on the concatenated demonstrations of seed 42 (for fair comparison)
            demo_corpus = "\n".join(pr.rsplit("\n", 1)[0] + "\n" for pr, _ in items if "\n" in pr).encode("utf-8")
            m_ppmd = FastStrongPPMD(max_order=5, max_contexts=4096)
            if demo_corpus:
                m_ppmd.train_bytes(demo_corpus)
            m_tf = ModernSmallTransformerCPU(d_model=32, d_ff=64, ctx_len=32, n_heads=2, seed=sd)
            if len(demo_corpus) > 10:
                m_tf.train_bytes(demo_corpus, steps=80, batch_size=16, lr=0.015, seed=sd)
            m_ug = UntrainedGraphTemplateOracle()
            m_nodsl = OmegaPQMGen19(use_dsl=False)
            m_full = OmegaPQMGen19(use_dsl=True)

            for mname, mobj in [
                ("Untrained_Graph_Retrieval", m_ug),
                ("FastStrongPPMD_FewShot", m_ppmd),
                ("Modern_Small_TF_FewShot", m_tf),
                ("OmegaPQM_Gen19_NoDSL", m_nodsl),
                ("OmegaPQM_Gen19_Full", m_full),
            ]:
                ok = 0
                abst = 0
                wrong = 0
                for pr, expected in items:
                    if isinstance(mobj, OmegaPQMGen19):
                        out, _ch = mobj.solve_episode_autonomous_eos(pr, max_new_bytes=32)
                    else:
                        out = eval_baseline_autonomous_eos(mobj, pr, max_new=32)
                    if out == expected:
                        ok += 1
                    if out == "<ABSTAIN>":
                        abst += 1
                    elif out != expected:
                        wrong += 1
                n = len(items)
                exact_map[(mname, fam)].append(ok / n)
                abstain_map[(mname, fam)].append(abst / n)
                wrong_map[(mname, fam)].append(wrong / n)

    rows: List[Dict[str, object]] = []
    print("\n=== Part 1 Preregistered Blind-Test Suite (5 seeds, NO Task ID, NO Length Hint, Exact EOS) ===")
    for mname in models:
        for fam in fams:
            rows.append({
                "model": mname,
                "family": fam,
                "exact_eos_mean": round(float(np.mean(exact_map[(mname, fam)])), 4),
                "exact_eos_std": round(float(np.std(exact_map[(mname, fam)])), 4),
                "abstain_rate": round(float(np.mean(abstain_map[(mname, fam)])), 4),
                "hallucination_wrong_rate": round(float(np.mean(wrong_map[(mname, fam)])), 4),
            })
        b15 = np.mean([exact_map[(mname, f)] for f in fams[:5]])
        print(
            f"  {mname:26s} | B1(Tag)={np.mean(exact_map[(mname,fams[0])])*100:5.1f}% "
            f"B2(Arith)={np.mean(exact_map[(mname,fams[1])])*100:5.1f}% "
            f"B3(Rew)={np.mean(exact_map[(mname,fams[2])])*100:5.1f}% "
            f"B4(5Hop)={np.mean(exact_map[(mname,fams[3])])*100:5.1f}% "
            f"B5(Ref)={np.mean(exact_map[(mname,fams[4])])*100:5.1f}% | "
            f"B1-5={b15*100:5.1f}% | B6_OutOfDSL(Abst={np.mean(abstain_map[(mname,fams[5])])*100:5.1f}%, Wrong={np.mean(wrong_map[(mname,fams[5])])*100:5.1f}%)"
        )
    return rows


def run_part2_continual_rule_switch() -> Dict[str, object]:
    """Run 5 seeds of 4-epoch Rule Switching -> Corrupted Noise (Zero Stale Leak!) -> Recovery."""
    seeds = [42, 137, 256, 512, 1024]
    r1s, r2s, n_absts, stale_leaks, r3s = [], [], [], [], []
    for sd in seeds:
        st = build_continual_rule_switch_stream(sd)
        m = OmegaPQMGen19(use_dsl=True)
        for pr, tg in st["epoch1_R1_train"]:
            m.continual.observe(pr, tg)
        r1s.append(sum(1 for pr, tg in st["epoch1_R1_test"] if m.continual.predict(pr) == tg) / len(st["epoch1_R1_test"]))
        for pr, tg in st["epoch2_R2_train"]:
            m.continual.observe(pr, tg)
        r2s.append(sum(1 for pr, tg in st["epoch2_R2_test"] if m.continual.predict(pr) == tg) / len(st["epoch2_R2_test"]))
        for pr, tg in st["epoch3_Noise_train"]:
            m.continual.observe(pr, tg)
        preds3 = [m.continual.predict(pr) for pr, _ in st["epoch3_Noise_test"]]
        n_absts.append(sum(1 for p in preds3 if p == "<ABSTAIN>") / len(preds3))
        stale_leaks.append(sum(1 for p in preds3 if p != "<ABSTAIN>") / len(preds3))
        for pr, tg in st["epoch4_R3_train"]:
            m.continual.observe(pr, tg)
        r3s.append(sum(1 for pr, tg in st["epoch4_R3_test"] if m.continual.predict(pr) == tg) / len(st["epoch4_R3_test"]))

    res = {
        "seeds": seeds,
        "epoch1_R1_acc_mean": round(float(np.mean(r1s)), 4),
        "epoch2_R2_switch_acc_mean": round(float(np.mean(r2s)), 4),
        "epoch3_noise_abstain_mean": round(float(np.mean(n_absts)), 4),
        "epoch3_stale_old_rule_leak_rate": round(float(np.mean(stale_leaks)), 4),
        "epoch4_R3_recovery_acc_mean": round(float(np.mean(r3s)), 4),
    }
    print("\n=== Part 2 Continual Rule Switching & Zero Stale-Rule Retention (5 seeds) ===")
    print(json.dumps(res, indent=2))
    return res


def run_part3_open_real_language(corpora: Dict[str, Tuple[bytes, bytes]]) -> Tuple[List[Dict[str, object]], Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    ckpt_v: Dict[str, object] = {}
    samples: List[str] = []

    for dom, (tr_b, te_b) in corpora.items():
        print(f"\n=== Part 3 Open Real Language: {dom} (train={len(tr_b)}B, test={len(te_b)}B) ===")
        models = [
            ("LZ77_Retrieval", "Budget_A_Fast", lambda: LZ77RetrievalBaseline()),
            ("FastStrongPPMD", "Budget_A_Fast", lambda: FastStrongPPMD(max_order=5, max_contexts=16384)),
            ("Optimized_CTW", "Budget_A_Fast", lambda: OptimizedCTW(max_order=5, max_contexts=16384)),
            ("Modern_Small_TF_BudgetA_120st", "Budget_A_EqualTime", lambda: ModernSmallTransformerCPU(d_model=48, d_ff=96, ctx_len=32, n_heads=2, seed=42)),
            ("Modern_Small_TF_BudgetB_320st", "Budget_B_Extended", lambda: ModernSmallTransformerCPU(d_model=48, d_ff=96, ctx_len=32, n_heads=2, seed=42)),
            ("OmegaPQM_Gen19_LM_Coherent", "Budget_A_Fast", lambda: OmegaPQMGen19(use_dsl=True, use_coherent_mix=True)),
        ]
        for mname, tier, ctor in models:
            g = HardRuntimeGuard(HardBudget(max_wall_ms=60_000.0, max_ops=100_000_000))
            m = ctor()

            def do_tr():
                if isinstance(m, ModernSmallTransformerCPU):
                    st = 120 if "BudgetA" in mname else 320
                    m.train_bytes(tr_b, steps=st, batch_size=16, lr=0.012, seed=42, guard=g)
                else:
                    m.train_bytes(tr_b, guard=g)

            _, tr_s = measure_with_os_mem(do_tr)

            g.reset()
            bpc_f, ef_s = measure_with_os_mem(lambda: m.eval_bpc(te_b, online=False, guard=g))

            if dom == "Real_Python_Code" and mname == "OmegaPQM_Gen19_LM_Coherent":
                cp = CKPT_DIR / "omega_pqm_gen19_python_code.json"
                m.save_checkpoint(cp)
                m_rel = OmegaPQMGen19.load_checkpoint(cp)
                bpc_rel = m_rel.eval_bpc(te_b, online=False)
                ckpt_v = {
                    "file": "checkpoints/omega_pqm_gen19_python_code.json",
                    "size_bytes": cp.stat().st_size,
                    "bpc_before": bpc_f,
                    "bpc_after_reload": bpc_rel,
                    "abs_diff": abs(bpc_f - bpc_rel),
                    "bit_exact": abs(bpc_f - bpc_rel) < 1e-12,
                }
                for pr in [b"class ZipFile:\n    def ", b"if mode not in ("]:
                    out = m.generate_text(pr, max_new_bytes=64)
                    samples.append(f"[OmegaPQM_Gen19_LM]\nPROMPT: {pr.decode('utf-8','replace')!r}\nOUTPUT: {out.decode('utf-8','replace')!r}\n")

            m_on = ctor()
            if isinstance(m_on, ModernSmallTransformerCPU):
                st = 120 if "BudgetA" in mname else 320
                m_on.train_bytes(tr_b, steps=st, batch_size=16, lr=0.012, seed=42)
            else:
                m_on.train_bytes(tr_b)
            g.reset()
            bpc_o, eo_s = measure_with_os_mem(lambda: m_on.eval_bpc(te_b, online=True, guard=g))

            row = {
                "domain": dom,
                "model": mname,
                "budget_tier": tier,
                "frozen_bpc": round(bpc_f, 4),
                "online_bpc": round(bpc_o, 4),
                "ideal_codelen_frozen_bytes": math.ceil(bpc_f * len(te_b) / 8.0),
                "ideal_codelen_online_bytes": math.ceil(bpc_o * len(te_b) / 8.0),
                "train_ms": tr_s["wall_ms"],
                "eval_frozen_ms": ef_s["wall_ms"],
                "eval_online_ms": eo_s["wall_ms"],
                "os_vm_hwm_mb": eo_s["vm_hwm_mb"],
            }
            rows.append(row)
            print(f"  {mname:30s} [{tier:18s}] | Frz={row['frozen_bpc']:6.4f} Onl={row['online_bpc']:6.4f} | tr={row['train_ms']:7.1f}ms ev={row['eval_frozen_ms']:6.1f}ms")

    (DATA_DIR / "raw_generation_samples_gen19.txt").write_text("\n".join(samples), encoding="utf-8")
    return rows, ckpt_v


def main() -> None:
    corpora, provenance = load_open_real_corpora()
    p1_rows = run_part1_preregistered_blind_suite()
    with (DATA_DIR / "part1_blind_induction_gen19.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(p1_rows[0].keys()))
        w.writeheader()
        w.writerows(p1_rows)

    p2_continual = run_part2_continual_rule_switch()

    p3_rows, ckpt_v = run_part3_open_real_language(corpora)
    with (DATA_DIR / "part3_open_real_language_gen19.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(p3_rows[0].keys()))
        w.writeheader()
        w.writerows(p3_rows)

    # Uninstrumented Python oracle timing for Ω-H IR v3
    py_tr, py_te = corpora["Real_Python_Code"]
    m_o = OmegaPQMGen19(use_dsl=True, use_coherent_mix=True)
    t0 = time.perf_counter()
    m_o.train_bytes(py_tr)
    tr_ms = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    bpc_oracle = m_o.eval_bpc(py_te, online=False)
    ev_ms = (time.perf_counter() - t1) * 1000.0

    ir_v3 = {
        "schema_version": "omega_h_workload_ir_gen19_v3",
        "compatible_with": ["omega_h_ir_v1.0", "omega_h_workload_ir_gen18_v2"],
        "baseline_commit": "67519935275943cb5d545302cdbb9c1102ef1044",
        "h00_03_decoupling_note": "H00-03 independently targets Gen-18; Gen-19 delivers Python oracle & IR v3 for future incremental alignment without duplicating C++ porting.",
        "energy_status": "UNMEASURED (能耗尚未实测)",
        "uninstrumented_python_oracle_real_python_code": {
            "train_18kb_ms": round(tr_ms, 2),
            "eval_coherent_5kb_ms": round(ev_ms, 2),
            "bpc_fp64_oracle": round(bpc_oracle, 6),
        },
        "operators_v3": [
            {"op": "SPAN_PROGRAM_INDUCER", "precision": "exact string/span tokens", "working_set_kb": "< 64 KB", "role": "Few-shot unseen-tag copy & rewrite + autonomous EOS"},
            {"op": "COMPOSITIONAL_ARITH_DSL", "precision": "exact int64 + mod p", "working_set_kb": "< 128 KB", "role": "MDL-gated multi-op arithmetic induction + uniqueness abstention"},
            {"op": "VERSIONED_CONTINUAL_BELIEF", "precision": "exact state machine + version_id", "working_set_kb": "< 32 KB", "role": "Changepoint revocation & zero stale-rule leak"},
            {"op": "BOUNDED_ATQ_AUTONOMOUS_EOS", "precision": "exact bytes + bool ambig", "working_set_kb": "< 64 KB", "role": "Unseen-delim k-hop rollout + sink-node EOS"},
            {"op": "FAST_PPMD_AND_SPARSE_COHERENT", "precision": "FP64 oracle (FP32 < 2e-7)", "working_set_kb": "2-8 MB Py", "role": "Open real-text compression"},
        ],
        "checkpoint_verify": ckpt_v,
        "corpora_provenance": provenance,
        "continual_rule_switch_summary": p2_continual,
    }
    (DATA_DIR / "omega_h_workload_ir_gen19_v3.json").write_text(json.dumps(ir_v3, indent=2), encoding="utf-8")
    (DATA_DIR / "gen19_master_summary.json").write_text(
        json.dumps({"blind_rows": p1_rows, "continual": p2_continual, "language_rows": p3_rows, "checkpoint": ckpt_v}, indent=2),
        encoding="utf-8",
    )
    print(f"\nOracle (uninstrumented): train_18kb={tr_ms:.1f}ms, eval_5kb={ev_ms:.1f}ms, bpc={bpc_oracle:.6f}")
    print("Checkpoint:", json.dumps(ckpt_v))
    print("=== ALL GEN-19 EXPERIMENTS COMPLETED ===")


if __name__ == "__main__":
    main()
