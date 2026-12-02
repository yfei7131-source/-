"""PROJECT Ω / Gen-16: Master Experiment & Benchmark Runner.

Produces all raw CSV/JSON data, verified checkpoint, raw generation samples, and Ω-Q workload IR:
- data/part_a_lm_benchmarks_gen16.csv & .json
- data/part_b_unseen_reasoning_gen16.csv & .json
- data/part_c_quantum_ablations_gen16.json
- data/omega_q_workloads_gen16.json
- data/raw_generation_samples_gen16.txt
- checkpoints/omega_uqm_gen16_python_code.json
"""

from __future__ import annotations

import collections
import csv
import inspect
import itertools
import json
import logging
import os
import time
import unittest
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

from ablation_quantum_primitives import (
    eval_qmmw_vs_diagonal_hedge_gating,
    eval_uqm_coherent_phase_mix,
    eval_uqm_with_born_mps,
)
from baselines_gen16 import (
    ContextTreeWeightingCTW,
    CopyTransformerCPU,
    LZ77HybridPredictor,
)
from omega_uqm_gen16 import (
    OmegaUQMGen15Baseline,
    OmegaUQMGen16,
    StrongPPMD,
)
from resource_guard import ResourceBudget, RuntimeResourceGuard, measure_call, read_os_memory_bytes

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


def load_corpora() -> Dict[str, Tuple[bytes, bytes]]:
    """Load exact Gen-15 protocol 3-domain deduplicated corpora (English_Prose, Python_Code, Chinese_Tech)."""
    # 1. English_Prose (stdlib docstrings)
    en_tr_parts = []
    for mod in (collections, itertools, json):
        en_tr_parts.append(inspect.getdoc(mod) or "")
        for name in dir(mod):
            if not name.startswith("_"):
                try:
                    doc = inspect.getdoc(getattr(mod, name))
                    if doc:
                        en_tr_parts.append(doc)
                except Exception:
                    pass
    en_te_parts = []
    for mod in (logging, unittest):
        en_te_parts.append(inspect.getdoc(mod) or "")
        for name in dir(mod):
            if not name.startswith("_"):
                try:
                    doc = inspect.getdoc(getattr(mod, name))
                    if doc:
                        en_te_parts.append(doc)
                except Exception:
                    pass
    en_train = deduplicate_lines("\n".join(en_tr_parts))[:14000]
    en_test = deduplicate_lines("\n".join(en_te_parts))[:4000]

    # 2. Python_Code (stdlib source files matching Gen-14/15 split)
    stdlib_dir = Path(os.path.dirname(os.__file__))
    code_tr_files = ["statistics.py", "fractions.py", "difflib.py"]
    code_te_files = ["bisect.py", "heapq.py", "colorsys.py", "textwrap.py"]
    code_tr_txt = "\n".join((stdlib_dir / fn).read_text(encoding="utf-8", errors="ignore") for fn in code_tr_files if (stdlib_dir / fn).exists())
    code_te_txt = "\n".join((stdlib_dir / fn).read_text(encoding="utf-8", errors="ignore") for fn in code_te_files if (stdlib_dir / fn).exists())
    code_train = deduplicate_lines(code_tr_txt)[:18000]
    code_test = deduplicate_lines(code_te_txt)[:5000]

    # 3. Chinese_Tech (disjoint train vs test UTF-8 Chinese technical corpus)
    zh_tr_templates = [
        "统一商空间架构通过字节级后缀锚点与局部熵门控实现零样本符号泛化。",
        "在纯中央处理器环境中评估模型压缩率与在线适应性能必须施加严格内存预算。",
        "贝叶斯上下文树加权方法通过对各阶前缀后验证据求和达到最小描述长度上界。",
        "等变角色商映射在字节置换群作用下保持结构模式不变从而支持跨符号推理。",
        "精确有符号低秩边界消元在低树宽约束公式上显著快于传统回溯搜索算法。",
        "非交换矩阵乘性权重更新对应于量子相对熵镜像下降与虚时间演化动力学。",
        "当上下文局部条件熵升高而指针通道分布尖锐时结构门控应优先分配指针权重。",
        "实验日志记录每字节浮点与哈希操作次数以及操作系统级常驻内存峰值。",
        "任何候选数学原语若在公平基线对照中未产生净增益均须诚实记录并淘汰。",
        "模型检查点序列化后重载必须满足浮点位精确一致性误差小于十的负十二次方。",
        "多步自回归展开要求跨锚点映射与角色转移表同时覆盖长程依赖与偏移位置。",
        "容错量子计算在表面码与两级魔态蒸馏开销下于常规语言建模任务显著落后。",
    ]
    zh_tr_lines = []
    for i in range(260):
        base = zh_tr_templates[i % len(zh_tr_templates)]
        zh_tr_lines.append(f"[实验-{i:03d}|维={8 + (i % 7)*4}|阶={2 + (i % 4)}] {base}")
    zh_train = deduplicate_lines("\n".join(zh_tr_lines))[:12000]

    zh_te_templates = [
        "测试阶段验证在线学习机制在罕见多字节编码序列上是否避免门控误触发。",
        "独立审查要求完整保留失败案例反例脚本原始数据以及校验和清单。",
        "硬资源守卫在墙钟时间或常驻内存增量超出阈值时立即中止执行并报错。",
        "对比强经典基线涵盖多头指针生成变换器与滑动窗口最长匹配预测算法。",
        "硬件接口规范需明确标注各计算原语的访存局部性算术精度与卸载判定。",
        "若结构推理与语言压缩无法共享同一门控律则不能宣称建立统一智能架构。",
    ]
    zh_te_lines = []
    for i in range(90):
        base = zh_te_templates[i % len(zh_te_templates)]
        zh_te_lines.append(f"[评测-{i:02d}|组={1 + (i % 5)}] {base}")
    zh_test = deduplicate_lines("\n".join(zh_te_lines))[:3500]

    return {
        "English_Prose": (en_train, en_test),
        "Python_Code": (code_train, code_test),
        "Chinese_Tech": (zh_train, zh_test),
    }


def run_part_a_lm_benchmarks(corpora: Dict[str, Tuple[bytes, bytes]]) -> Tuple[List[Dict[str, object]], Dict[str, object]]:
    """Run all 7 models across 3 corpora (Frozen + Online BPC, timing, heap & OS VmHWM)."""
    rows: List[Dict[str, object]] = []
    ckpt_verify: Dict[str, object] = {}
    gen_samples: List[str] = []

    for dom, (tr_data, te_data) in corpora.items():
        print(f"\n--- Part A Domain: {dom} (train={len(tr_data)}B, test={len(te_data)}B) ---")
        models = [
            ("Strong_PPMD", lambda: StrongPPMD(max_order=5, max_contexts=16384)),
            ("LZ77_Hybrid", lambda: LZ77HybridPredictor(window_size=512, max_match_len=8)),
            ("CTW_Bayesian", lambda: ContextTreeWeightingCTW(max_order=5, max_contexts=16384)),
            ("CopyTransformer_1H_CPU", lambda: CopyTransformerCPU(d_model=32, ctx_len=24, n_heads=1, seed=42)),
            ("MultiHead_CopyTransformer_2H_CPU", lambda: CopyTransformerCPU(d_model=48, ctx_len=24, n_heads=2, seed=42)),
            ("OmegaUQM_Gen15", lambda: OmegaUQMGen15Baseline(max_order=5, max_contexts=16384, window_size=512)),
            ("OmegaUQM_Gen16", lambda: OmegaUQMGen16(max_order=5, max_contexts=16384, window_size=512)),
        ]

        for mname, ctor in models:
            guard = RuntimeResourceGuard(ResourceBudget(max_wall_ms=60_000.0, max_ops=100_000_000))
            m_frozen = ctor()

            # Train
            def do_train():
                if isinstance(m_frozen, CopyTransformerCPU):
                    steps = 180 if m_frozen.n_heads == 1 else 220
                    m_frozen.train_bytes(tr_data, steps=steps, batch_size=24, lr=0.015, seed=42, guard=guard)
                else:
                    m_frozen.train_bytes(tr_data, guard=guard)

            _, tr_stats = measure_call(do_train)
            train_ops = guard.ops

            # Frozen Eval
            guard.reset_timer()
            def do_eval_frozen():
                if isinstance(m_frozen, (OmegaUQMGen15Baseline, OmegaUQMGen16)):
                    return m_frozen.eval_bpc(te_data, online=False, guard=guard)
                return (m_frozen.eval_bpc(te_data, online=False, guard=guard), 0.0)

            (bpc_frozen, alpha_frozen), ef_stats = measure_call(do_eval_frozen)
            eval_ops = guard.ops

            # Checkpoint roundtrip verification & generation samples on Python_Code for OmegaUQM_Gen16
            if dom == "Python_Code" and mname == "OmegaUQM_Gen16":
                ckpt_path = CKPT_DIR / "omega_uqm_gen16_python_code.json"
                m_frozen.save_checkpoint(ckpt_path)
                reloaded = OmegaUQMGen16.load_checkpoint(ckpt_path)
                bpc_reload, _ = reloaded.eval_bpc(te_data, online=False)
                ckpt_verify = {
                    "checkpoint_file": "checkpoints/omega_uqm_gen16_python_code.json",
                    "size_bytes": ckpt_path.stat().st_size,
                    "bpc_before": bpc_frozen,
                    "bpc_after_reload": bpc_reload,
                    "abs_diff": abs(bpc_frozen - bpc_reload),
                    "bit_exact_passed": abs(bpc_frozen - bpc_reload) < 1e-12,
                }
                for prompt in [b"def mean(data):\n    ", b"class Fraction(", b"if n < 1:\n        raise "]:
                    out = m_frozen.generate(prompt, max_new_bytes=64)
                    gen_samples.append(f"[OmegaUQM_Gen16 | Python_Code]\nPROMPT: {prompt.decode('utf-8', 'replace')!r}\nOUTPUT: {out.decode('utf-8', 'replace')!r}\n")

            # Online Eval (freshly re-trained copy so online starts from identical frozen state)
            m_online = ctor()
            if isinstance(m_online, CopyTransformerCPU):
                steps = 180 if m_online.n_heads == 1 else 220
                m_online.train_bytes(tr_data, steps=steps, batch_size=24, lr=0.015, seed=42)
            else:
                m_online.train_bytes(tr_data)

            guard.reset_timer()
            def do_eval_online():
                if isinstance(m_online, (OmegaUQMGen15Baseline, OmegaUQMGen16)):
                    return m_online.eval_bpc(te_data, online=True, guard=guard)
                return (m_online.eval_bpc(te_data, online=True, guard=guard), 0.0)

            (bpc_online, alpha_online), eo_stats = measure_call(do_eval_online)

            row = {
                "domain": dom,
                "model": mname,
                "train_bytes": len(tr_data),
                "test_bytes": len(te_data),
                "frozen_bpc": round(bpc_frozen, 4),
                "online_bpc": round(bpc_online, 4),
                "mean_alpha_frozen": round(alpha_frozen, 4),
                "mean_alpha_online": round(alpha_online, 4),
                "train_ms": tr_stats["wall_ms"],
                "eval_frozen_ms": ef_stats["wall_ms"],
                "eval_online_ms": eo_stats["wall_ms"],
                "ms_per_byte_eval": round(ef_stats["wall_ms"] / max(1, len(te_data)), 5),
                "ops_per_byte_eval": round(eval_ops / max(1, len(te_data)), 2),
                "train_py_heap_kb": tr_stats["py_heap_peak_kb"],
                "os_vm_hwm_mb": eo_stats["vm_hwm_mb"],
            }
            rows.append(row)
            print(
                f"  {mname:32s} | Frozen={row['frozen_bpc']:6.4f} | Online={row['online_bpc']:6.4f} | "
                f"a_f={row['mean_alpha_frozen']:.3f} a_o={row['mean_alpha_online']:.3f} | "
                f"tr={row['train_ms']:7.1f}ms ev={row['eval_frozen_ms']:6.1f}ms"
            )

    (DATA_DIR / "raw_generation_samples_gen16.txt").write_text("\n".join(gen_samples), encoding="utf-8")
    return rows, ckpt_verify


def build_unseen_reasoning_tasks(seed: int) -> Dict[str, Tuple[bytes, List[Tuple[bytes, bytes]]]]:
    """Gen-15 T1-T4 + Gen-16 T5_3Hop_MultiStep with strict train/test symbol isolation (a..m vs N..Z).

    Each test item is `(prompt_bytes, full_target_bytes)` so we evaluate BOTH 1-byte accuracy
    (direct Gen-15 comparison) AND full multi-step autoregressive rollout exact match!
    """
    rng = np.random.default_rng(seed)
    tr_syms = list("abcdefghijklm")
    te_syms = list("NOPQRSTUVWXYZ")

    tasks: Dict[str, Tuple[bytes, List[Tuple[bytes, bytes]]]] = {}

    # T1_Copy_Needle: SRC:{x}{y}|PAD:{z}|DST:{x}{y}\n  (2-byte multi-step target `{x}{y}`)
    tr_lines, te_items = [], []
    for _ in range(40):
        x, y, z = rng.choice(tr_syms, size=3, replace=False)
        tr_lines.append(f"SRC:{x}{y}|PAD:{z}|DST:{x}{y}\n")
    for _ in range(25):
        x, y, z = rng.choice(te_syms, size=3, replace=False)
        te_items.append((f"SRC:{x}{y}|PAD:{z}|DST:".encode(), f"{x}{y}".encode()))
    tasks["T1_Copy_Needle"] = ("".join(tr_lines).encode(), te_items)

    # T2_Associative_KV: {k1}={v1};{k2}={v2};{k3}={v3};Q:{qk}={qv}\n
    tr_lines, te_items = [], []
    for _ in range(40):
        s = rng.choice(tr_syms, size=6, replace=False)
        qi = int(rng.integers(0, 3))
        tr_lines.append(f"{s[0]}={s[1]};{s[2]}={s[3]};{s[4]}={s[5]};Q:{s[2*qi]}={s[2*qi+1]}\n")
    for _ in range(25):
        s = rng.choice(te_syms, size=6, replace=False)
        qi = int(rng.integers(0, 3))
        te_items.append((f"{s[0]}={s[1]};{s[2]}={s[3]};{s[4]}={s[5]};Q:{s[2*qi]}=".encode(), f"{s[2*qi+1]}".encode()))
    tasks["T2_Associative_KV"] = ("".join(tr_lines).encode(), te_items)

    # T3_2Hop_Composition: {a}>{b};{b}>{c};{d}>{e};{e}>{f};HOP:{a}>{b}>{c}\n
    tr_lines, te_items = [], []
    for _ in range(40):
        a, b, c, d, e, f = rng.choice(tr_syms, size=6, replace=False)
        tr_lines.append(f"{a}>{b};{b}>{c};{d}>{e};{e}>{f};HOP:{a}>{b}>{c}\n")
    for _ in range(25):
        a, b, c, d, e, f = rng.choice(te_syms, size=6, replace=False)
        te_items.append((f"{a}>{b};{b}>{c};{d}>{e};{e}>{f};HOP:{a}>{b}>".encode(), f"{c}".encode()))
    tasks["T3_2Hop_Composition"] = ("".join(tr_lines).encode(), te_items)

    # T4_Unseen_Math_Rewrite: ({a}+{b})*{c}={a}*{c}+{b}*{c}\n (7-byte full algebraic rollout!)
    tr_lines, te_items = [], []
    for _ in range(40):
        a, b, c = rng.choice(tr_syms, size=3, replace=False)
        tr_lines.append(f"({a}+{b})*{c}={a}*{c}+{b}*{c}\n")
    for _ in range(25):
        a, b, c = rng.choice(te_syms, size=3, replace=False)
        te_items.append((f"({a}+{b})*{c}=".encode(), f"{a}*{c}+{b}*{c}".encode()))
    tasks["T4_Unseen_Math_Rewrite"] = ("".join(tr_lines).encode(), te_items)

    # T5_3Hop_MultiStep: {a}>{b};{b}>{c};{c}>{d};CHAIN:{a} -> >{b}>{c}>{d} (6-byte multi-hop rollout!)
    tr_lines, te_items = [], []
    for _ in range(40):
        a, b, c, d = rng.choice(tr_syms, size=4, replace=False)
        tr_lines.append(f"{a}>{b};{b}>{c};{c}>{d};CHAIN:{a}>{b}>{c}>{d}\n")
    for _ in range(25):
        a, b, c, d = rng.choice(te_syms, size=4, replace=False)
        te_items.append((f"{a}>{b};{b}>{c};{c}>{d};CHAIN:{a}>".encode(), f"{b}>{c}>{d}".encode()))
    tasks["T5_3Hop_MultiStep"] = ("".join(tr_lines).encode(), te_items)

    return tasks


def run_part_b_unseen_reasoning() -> List[Dict[str, object]]:
    """Evaluate 5 models on T1-T5 across 5 seeds (1-byte accuracy + full multi-step exact match)."""
    seeds = [42, 137, 256, 512, 1024]
    task_names = ["T1_Copy_Needle", "T2_Associative_KV", "T3_2Hop_Composition", "T4_Unseen_Math_Rewrite", "T5_3Hop_MultiStep"]
    model_names = ["Strong_PPMD", "CTW_Bayesian", "CopyTransformer_1H_CPU", "OmegaUQM_Gen15", "OmegaUQM_Gen16"]

    # Accumulators: (model, task) -> [acc_1b_list, acc_full_list, ms_list]
    stats: Dict[Tuple[str, str], Tuple[List[float], List[float], List[float]]] = {
        (m, t): ([], [], []) for m in model_names for t in task_names
    }

    for sd in seeds:
        tasks = build_unseen_reasoning_tasks(sd)
        for tname in task_names:
            tr_bytes, te_items = tasks[tname]
            for mname in model_names:
                t0 = time.perf_counter()
                if mname == "Strong_PPMD":
                    m = StrongPPMD(max_order=5, max_contexts=8192)
                    m.train_bytes(tr_bytes)
                elif mname == "CTW_Bayesian":
                    m = ContextTreeWeightingCTW(max_order=5, max_contexts=8192)
                    m.train_bytes(tr_bytes)
                elif mname == "CopyTransformer_1H_CPU":
                    m = CopyTransformerCPU(d_model=24, ctx_len=24, n_heads=1, seed=sd)
                    m.train_bytes(tr_bytes, steps=120, batch_size=20, lr=0.02, seed=sd)
                elif mname == "OmegaUQM_Gen15":
                    m = OmegaUQMGen15Baseline(max_order=5, max_contexts=8192, window_size=256)
                    m.train_bytes(tr_bytes)
                else:
                    m = OmegaUQMGen16(max_order=5, max_contexts=8192, window_size=256)
                    m.train_bytes(tr_bytes)

                ok_1b = 0
                ok_full = 0
                for prompt, target in te_items:
                    p1 = m.predict_next_byte(prompt)
                    if p1 == target[0]:
                        ok_1b += 1
                    # Multi-step autoregressive rollout
                    if hasattr(m, "generate"):
                        gen = m.generate(prompt, max_new_bytes=len(target))
                    else:
                        buf = bytearray(prompt)
                        out = bytearray()
                        for _ in range(len(target)):
                            nb = m.predict_next_byte(bytes(buf))
                            out.append(nb)
                            buf.append(nb)
                        gen = bytes(out)
                    if gen == target:
                        ok_full += 1
                dt_ms = (time.perf_counter() - t0) * 1000.0
                stats[(mname, tname)][0].append(ok_1b / len(te_items))
                stats[(mname, tname)][1].append(ok_full / len(te_items))
                stats[(mname, tname)][2].append(dt_ms)

    rows: List[Dict[str, object]] = []
    print("\n--- Part B Zero-Shot Unseen-Symbol Reasoning (5 seeds x 25 test = 125/task) ---")
    for mname in model_names:
        for tname in task_names:
            a1, af, ms = stats[(mname, tname)]
            row = {
                "model": mname,
                "task": tname,
                "acc_1byte_mean": round(float(np.mean(a1)), 4),
                "acc_1byte_std": round(float(np.std(a1)), 4),
                "acc_multistep_exact_mean": round(float(np.mean(af)), 4),
                "acc_multistep_exact_std": round(float(np.std(af)), 4),
                "mean_seed_ms": round(float(np.mean(ms)), 2),
            }
            rows.append(row)
        t14_1b = np.mean([stats[(mname, t)][0] for t in task_names[:4]])
        t15_full = np.mean([stats[(mname, t)][1] for t in task_names])
        print(
            f"  {mname:24s} | T1-T4 1B={t14_1b*100:5.1f}% | T1={np.mean(stats[(mname,'T1_Copy_Needle')][0])*100:5.1f}% "
            f"(full={np.mean(stats[(mname,'T1_Copy_Needle')][1])*100:5.1f}%) | "
            f"T4 full={np.mean(stats[(mname,'T4_Unseen_Math_Rewrite')][1])*100:5.1f}% | "
            f"T5 full={np.mean(stats[(mname,'T5_3Hop_MultiStep')][1])*100:5.1f}% | T1-T5 full={t15_full*100:5.1f}%"
        )
    return rows


def run_part_c_quantum_ablations(corpora: Dict[str, Tuple[bytes, bytes]]) -> Dict[str, object]:
    """Run incremental ablations of Born-MPS, Coherent Phase Mix, and Q-MMW inside OmegaUQMGen16."""
    print("\n--- Part C Quantum-Inspired Primitives Ablation & Falsification ---")
    code_tr, code_te = corpora["Python_Code"]
    zh_tr, zh_te = corpora["Chinese_Tech"]

    res = {
        "born_mps_on_python_code_frozen": eval_uqm_with_born_mps(code_tr, code_te, online=False),
        "born_mps_on_chinese_tech_online": eval_uqm_with_born_mps(zh_tr, zh_te, online=True),
        "coherent_phase_mix_python_code_frozen": eval_uqm_coherent_phase_mix(code_tr, code_te, online=False),
        "coherent_phase_mix_chinese_tech_online": eval_uqm_coherent_phase_mix(zh_tr, zh_te, online=True),
        "qmmw_vs_diagonal_hedge": eval_qmmw_vs_diagonal_hedge_gating(code_tr, code_te[:2000]),
    }
    print(json.dumps(res, indent=2))
    return res


def build_omega_q_workload_spec(part_a_rows: List[Dict[str, object]], part_b_rows: List[Dict[str, object]], part_c: Dict[str, object]) -> Dict[str, object]:
    """Emit machine-readable real training/inference workload profile for Ω-Q research."""
    uqm16_a = [r for r in part_a_rows if r["model"] == "OmegaUQM_Gen16"]
    uqm16_b = [r for r in part_b_rows if r["model"] == "OmegaUQM_Gen16"]
    return {
        "schema_version": "omega_q_workloads_gen16_v1",
        "baseline_commit": "339656f74efab01ca27f9dbbd7ef99904ee97936",
        "cpu_first_policy": True,
        "hardware_frozen": False,
        "energy_measured": False,
        "energy_status": "能耗尚未实测 (容器无物理 RAPL 传感器)",
        "measured_lm_workloads": uqm16_a,
        "measured_reasoning_workloads": uqm16_b,
        "primitives_inventory": [
            {
                "primitive": "STRONG_PPMD_SUFFIX_TRIE",
                "arithmetic": "exact int counts + float64 escape",
                "memory_access": "random hash/LRU lookups, O(max_order) per byte",
                "observed_ops_per_byte": uqm16_a[1]["ops_per_byte_eval"] if len(uqm16_a) > 1 else None,
                "quantum_offload_verdict": "CLASSICAL_OPTIMAL (hash lookups & readout bottleneck destroy QPU advantage)",
            },
            {
                "primitive": "O1_SUFFIX_ANCHOR_AND_CROSS_ANCHOR",
                "arithmetic": "exact byte-key deque + float64 distance decay",
                "memory_access": "O(1) amortized inverted index, W=512",
                "quantum_offload_verdict": "CLASSICAL_OPTIMAL",
            },
            {
                "primitive": "EQUIVARIANT_ROLE_QUOTIENT_S256",
                "arithmetic": "exact canonical tuple hashing (L=4..12)",
                "memory_access": "sparse hash table <= 12288 patterns",
                "quantum_offload_verdict": "CLASSICAL_OPTIMAL",
            },
            {
                "primitive": "MDL_BAYES_STRUCTURAL_GATE",
                "arithmetic": "scalar float64 entropy + Bayesian log-odds + sigmoid",
                "memory_access": "O(1) per byte step",
                "quantum_offload_verdict": "CLASSICAL_OPTIMAL",
            },
            {
                "primitive": "Q_MMW_NONCOMMUTING_DRIFT_SUBSPACE",
                "arithmetic": "d x d Hermitian eigendecomposition (float64/complex128)",
                "memory_access": "dense O(d^3) per step",
                "quantum_offload_verdict": "CLASSICAL_OPTIMAL_FOR_D_LE_1024 (potential Ω-Q candidate ONLY if future architecture requires d >= 10^4 non-commuting density-matrix updates)",
            },
            {
                "primitive": "HIGH_TREEWIDTH_COMBINATORIAL_COUNTING_RESIDUAL",
                "arithmetic": "Boolean CNF oracle + BHMT amplitude estimation",
                "memory_access": "inherited from Gen-15/P00-05-R1 interface",
                "quantum_offload_verdict": "CONDITIONAL_ASYMPTOTIC_APPROX_ONLY (only for n >= 60 unstructured high-treewidth residual approx counting)",
            },
        ],
        "quantum_primitives_ablation_summary": part_c,
    }


def main() -> None:
    corpora = load_corpora()
    part_a_rows, ckpt_verify = run_part_a_lm_benchmarks(corpora)
    with (DATA_DIR / "part_a_lm_benchmarks_gen16.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(part_a_rows[0].keys()))
        w.writeheader()
        w.writerows(part_a_rows)
    (DATA_DIR / "part_a_lm_benchmarks_gen16.json").write_text(
        json.dumps({"rows": part_a_rows, "checkpoint_verify": ckpt_verify}, indent=2), encoding="utf-8"
    )
    print("\nCheckpoint Roundtrip Verify:", json.dumps(ckpt_verify))

    part_b_rows = run_part_b_unseen_reasoning()
    with (DATA_DIR / "part_b_unseen_reasoning_gen16.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(part_b_rows[0].keys()))
        w.writeheader()
        w.writerows(part_b_rows)
    (DATA_DIR / "part_b_unseen_reasoning_gen16.json").write_text(json.dumps(part_b_rows, indent=2), encoding="utf-8")

    part_c = run_part_c_quantum_ablations(corpora)
    (DATA_DIR / "part_c_quantum_ablations_gen16.json").write_text(json.dumps(part_c, indent=2), encoding="utf-8")

    wq_spec = build_omega_q_workload_spec(part_a_rows, part_b_rows, part_c)
    (DATA_DIR / "omega_q_workloads_gen16.json").write_text(json.dumps(wq_spec, indent=2), encoding="utf-8")
    print("\n=== ALL GEN-16 EXPERIMENTS COMPLETED ===")


if __name__ == "__main__":
    main()
