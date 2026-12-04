"""PROJECT Ω-H / A05 — Channel B: Isolated Memory Allocation, Peak Footprint & Object-Bloat Profiler.

STRICT THREE-CHANNEL ISOLATION CONTRACT:
- Runs ONLY memory instrumentation (`tracemalloc`, `/proc/self/status` VmPeak/VmHWM/VmRSS, `ru_maxrss`).
- NEVER mixed with timing benchmarks and NEVER outputs timing/latency conclusions.
- Spawns a fresh isolated child process per prototype so OS high-water marks (`VmPeak`, `VmHWM`, `ru_maxrss`)
  reflect each workload independently without cross-prototype contamination.
- Also measures exact Python object-header bloat vs logical algorithmic payload ratios and the
  resident memory growth curve of `OmegaLPMR2`'s subroutine library (L = 0, 1, 2, 3, 8, 16, 32) plus
  50-episode memory stability under `online_feedback=True`.
"""

from __future__ import annotations

import argparse
import csv
import gc
import json
import os
import resource
import subprocess
import sys
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List, Tuple

from prototypes import (
    OUT_ROOT,
    WorkloadPrototype,
    build_frozen_prototype_matrix,
    ensure_staged_gen21_r2,
)


def read_proc_status_memory() -> Dict[str, int]:
    """Read exact process-level VmPeak, VmSize, VmHWM, VmRSS, VmData (bytes) plus ru_maxrss."""
    fields = {"VmPeak": 0, "VmSize": 0, "VmHWM": 0, "VmRSS": 0, "VmData": 0}
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                for key in fields:
                    if line.startswith(f"{key}:"):
                        fields[key] = int(line.split()[1]) * 1024
    except OSError:
        pass
    ru_self = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
    return {
        "vm_peak_bytes": fields["VmPeak"],
        "vm_size_bytes": fields["VmSize"],
        "vm_hwm_bytes": fields["VmHWM"],
        "vm_rss_bytes": fields["VmRSS"],
        "vm_data_bytes": fields["VmData"],
        "ru_maxrss_bytes": ru_self,
    }


def _deep_size(obj: Any, seen: set[int] | None = None) -> int:
    if seen is None:
        seen = set()
    oid = id(obj)
    if oid in seen:
        return 0
    seen.add(oid)
    sz = sys.getsizeof(obj)
    if isinstance(obj, dict):
        for k, v in obj.items():
            sz += _deep_size(k, seen) + _deep_size(v, seen)
    elif isinstance(obj, (list, tuple, set, frozenset)):
        for it in obj:
            sz += _deep_size(it, seen)
    elif hasattr(obj, "__slots__"):
        for sl in obj.__slots__:
            if hasattr(obj, sl):
                sz += _deep_size(getattr(obj, sl), seen)
    elif hasattr(obj, "__dict__"):
        sz += _deep_size(obj.__dict__, seen)
    return sz


def _measure_data_structure_bloat(staged_dir: Path) -> Dict[str, Any]:
    """Direct empirical measurement of Python object overhead vs compact algorithmic payload."""
    from omega_lpm_r2 import KNode, OmegaLPMR2

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
    m = OmegaLPMR2.load_library_checkpoint(ckpt)

    # 1. Single 6-element int64 signature tuple (non-small ints so CPython does not reuse [-5..256] cache)
    sig6 = tuple(1000 + i * 37 for i in range(6))
    sig6_py_bytes = _deep_size(sig6)
    sig6_logical_bytes = 6 * 8  # int64[6]

    # 2. Single depth-2 KNode AST (7 nodes: e.g. add(mul(v0, v0), add(v1, 2)))
    sample_ast = KNode(
        "add",
        (
            KNode("mul", (KNode("var", val=0), KNode("var", val=0))),
            KNode("add", (KNode("var", val=1), KNode("const", val=2))),
        ),
    )
    ast_py_bytes = _deep_size(sample_ast)
    # Compact C struct KNode: 7 nodes * 16 bytes (uint8 op, uint8 flags, int16 arity, int32 val/child0, int32 child1, int32 pad)
    ast_logical_bytes = sample_ast.size() * 16

    # 3. 1,000-entry OE bank dict[Tuple[int,...], Tuple[float, KNode]]
    bank_1k: Dict[Tuple[int, ...], Tuple[float, KNode]] = {}
    for idx in range(1000):
        s = tuple(10000 + idx * 7 + lane for lane in range(6))
        nd = KNode("add", (KNode("var", val=idx % 5), KNode("const", val=1000 + idx)))
        bank_1k[s] = (6.8 + idx * 0.001, nd)
    bank_1k_py_bytes = _deep_size(bank_1k)
    # Compact C flat open-addressing hash table @ 0.65 load factor: 1538 slots * (48B sig + 8B cost + 48B 3-node AST + 8B hash/meta)
    bank_1k_logical_payload = 1000 * (48 + 8 + 3 * 16)

    # 4. Calibrated 3-macro library (macros dict + compiled bytecode closures)
    lib_macros_py_bytes = _deep_size(m.library.macros)
    lib_compiled_py_bytes = _deep_size(m.compiled_macros)
    ckpt_json_bytes = ckpt.stat().st_size

    return {
        "sig6_tuple": {
            "python_heap_bytes": sig6_py_bytes,
            "logical_payload_bytes": sig6_logical_bytes,
            "bloat_ratio_x": round(sig6_py_bytes / sig6_logical_bytes, 2),
            "detail": "PyTupleObject(88B) + 6 x boxed PyLongObject(28B each) vs raw int64[6](48B)",
        },
        "knode_7node_ast": {
            "python_heap_bytes": ast_py_bytes,
            "logical_payload_bytes": ast_logical_bytes,
            "bloat_ratio_x": round(ast_py_bytes / ast_logical_bytes, 2),
            "detail": "Slotted frozen KNode objects + args tuples + string/int refs vs 7 x 16B compact C AST nodes",
        },
        "oe_bank_1000_entries": {
            "python_heap_bytes": bank_1k_py_bytes,
            "logical_payload_bytes": bank_1k_logical_payload,
            "bloat_ratio_x": round(bank_1k_py_bytes / bank_1k_logical_payload, 2),
            "bytes_per_entry_python": round(bank_1k_py_bytes / 1000.0, 1),
            "bytes_per_entry_logical": round(bank_1k_logical_payload / 1000.0, 1),
        },
        "calibrated_3macro_library": {
            "macros_dict_python_bytes": lib_macros_py_bytes,
            "compiled_closures_python_bytes": lib_compiled_py_bytes,
            "checkpoint_json_disk_bytes": ckpt_json_bytes,
        },
    }


def _measure_library_scaling_curve(staged_dir: Path) -> Dict[str, Any]:
    """Measure resident library memory growth for L = 0, 1, 2, 3, 8, 16, 32 macros and 50-episode stability."""
    from omega_lpm_r2 import KNode, LearnedSubroutine, OmegaLPMR2
    from preregistered_suite_r1 import build_blind_suite_r1
    from run_gen21_r2_experiments import make_corrupted_8macros

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
    base_m = OmegaLPMR2.load_library_checkpoint(ckpt)
    clean3 = list(base_m.library.macros.values())
    corr8 = list(make_corrupted_8macros(base_m.library.macros).values())

    # Synthesize extra valid unary/binary templates for L=16 and L=32 scaling points only
    extra_pool: List[LearnedSubroutine] = list(corr8)
    ops = ("add", "sub", "mul", "max", "xor")
    for idx in range(len(extra_pool), 32):
        op1 = ops[idx % len(ops)]
        op2 = ops[(idx // len(ops)) % len(ops)]
        if idx % 2 == 0:
            body = KNode(op1, (KNode(op2, (KNode("param", val=0), KNode("const", val=(idx % 7) + 1))), KNode("param", val=0)))
            arity, pops = 1, 2
        else:
            body = KNode(op1, (KNode(op2, (KNode("param", val=0), KNode("const", val=(idx % 5) + 1))), KNode("param", val=1)))
            arity, pops = 2, 2
        extra_pool.append(
            LearnedSubroutine(
                name=f"SCALE_{idx}",
                arity=arity,
                body=body,
                prior_bits=1.8 if arity == 1 else 2.2,
                compression_gain_bits=4.0,
                body_prim_ops=pops,
            )
        )

    curve: List[Dict[str, Any]] = []
    for target_l in (0, 1, 2, 3, 8, 16, 32):
        if target_l <= 3:
            sub_dict = {mc.name: mc for mc in clean3[:target_l]}
            src_tag = "locked_clean_r2"
        elif target_l == 8:
            sub_dict = {mc.name: mc for mc in corr8}
            src_tag = "locked_corrupted_8macros_r2"
        else:
            sub_dict = {mc.name: mc for mc in extra_pool[:target_l]}
            src_tag = "synthetic_scaling_extrapolation"

        gc.collect()
        tracemalloc.start()
        snap_before = tracemalloc.take_snapshot()
        m_l = OmegaLPMR2(macros=sub_dict if target_l > 0 else None)
        cur_b, peak_b = tracemalloc.get_traced_memory()
        snap_after = tracemalloc.take_snapshot()
        tracemalloc.stop()

        delta_stats = snap_after.compare_to(snap_before, "lineno")
        net_delta_bytes = sum(st.size_diff for st in delta_stats)
        macros_deep = _deep_size(m_l.library.macros)
        # Estimate bytecode closures memory via tracemalloc net delta minus macros_deep
        curve.append({
            "library_size_L": target_l,
            "source_tag": src_tag,
            "tracemalloc_current_bytes": cur_b,
            "tracemalloc_peak_bytes": peak_b,
            "tracemalloc_net_delta_bytes": net_delta_bytes,
            "macros_struct_deep_bytes": macros_deep,
            "bytes_per_macro_incremental": round(cur_b / target_l, 1) if target_l > 0 else 0.0,
        })

    # 50-episode multi-episode memory stability check (online_feedback=True, gc suspend/restore)
    r1 = build_blind_suite_r1(42)
    ep_prompts = [
        pr
        for cat in ("B1_Unseen_Arity_1_And_3", "B2_Unseen_Subroutine_Composition", "N3_New_NoSharedStructure_NegControl", "B7_Unidentifiable_And_Adversarial")
        for pr, _tg, _tag in r1[cat]
    ][:50]

    m_stab = OmegaLPMR2.load_library_checkpoint(
        ckpt, max_synth_evals=1800, max_e2e_cpu_ms=None, max_e2e_wall_ms=None, mode="D_BayesMDL_Stratified_VOI", online_feedback=True
    )
    gc.collect()
    tracemalloc.start()
    stability_points: List[Dict[str, Any]] = []
    for i, pr in enumerate(ep_prompts, start=1):
        m_stab.solve_episode(pr, max_output_bytes=64)
        if i in (1, 10, 25, 40, 50):
            gc.collect()
            c_b, p_b = tracemalloc.get_traced_memory()
            os_m = read_proc_status_memory()
            stability_points.append({
                "episode_idx": i,
                "tracemalloc_current_bytes": c_b,
                "tracemalloc_peak_bytes": p_b,
                "vm_rss_bytes": os_m["vm_rss_bytes"],
                "vm_hwm_bytes": os_m["vm_hwm_bytes"],
            })
    tracemalloc.stop()

    return {
        "library_growth_curve": curve,
        "multi_episode_50ep_stability": stability_points,
    }


def _worker_measure_single(proto_id: str) -> Dict[str, Any]:
    """Execute inside a fresh isolated subprocess for one prototype."""
    staged_dir, _ = ensure_staged_gen21_r2(verify=False)
    protos = {p.proto_id: p for p in build_frozen_prototype_matrix()}
    proto = protos[proto_id]

    from omega_lpm_r2 import OmegaLPMR2
    from preregistered_suite_r1 import build_validation_tasks_r1, build_wake_tasks_r1

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"

    # Prepare model BEFORE tracemalloc for pure inference prototypes
    if proto.phase == "inference":
        # Use Channel-A deterministic eval cap (no clock cutoff) so tracemalloc slowdown
        # does not prematurely truncate the allocation workload!
        model = OmegaLPMR2.load_library_checkpoint(
            ckpt,
            max_synth_evals=proto.eval_budget_channel_a,
            max_e2e_cpu_ms=None,
            max_e2e_wall_ms=None,
            mode=proto.model_mode,
            online_feedback=False,
        )
    elif proto.proto_id == "L1_LEARN_WAKE_SLEEP":
        wake_tasks = build_wake_tasks_r1(proto.source_seed or 2026)
        model = OmegaLPMR2(
            max_synth_evals=proto.eval_budget_channel_a,
            max_e2e_cpu_ms=None,
            max_e2e_wall_ms=None,
            allow_binary_macros=True,
            use_mitm=True,
            mode="D_BayesMDL_Stratified_VOI",
            online_feedback=False,
        )
    elif proto.proto_id == "L2_LEARN_VAL_CALIB":
        wake_tasks = build_wake_tasks_r1(2026)
        val_tasks = build_validation_tasks_r1(proto.source_seed or 9001)
        m_wake = OmegaLPMR2(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
        m_wake.wake_sleep_train_library(wake_tasks, max_macros=4)
        model = OmegaLPMR2(
            max_synth_evals=proto.eval_budget_channel_a,
            max_e2e_cpu_ms=None,
            max_e2e_wall_ms=None,
            macros=m_wake.library.macros,
            mode="D_BayesMDL_Stratified_VOI",
            online_feedback=True,
        )
    else:
        raise ValueError(f"Unknown proto_id: {proto_id}")

    gc.collect()
    os_before = read_proc_status_memory()

    tracemalloc.start(1)
    tracemalloc.reset_peak()
    snap_start = tracemalloc.take_snapshot()

    if proto.phase == "inference":
        assert proto.prompt is not None
        res = model.solve_episode(proto.prompt, max_output_bytes=proto.max_output_bytes)
        st = model.last_synth_stats
        evals_done = st.evals
        bank_max = st.bank_size
        elem_bank_max = st.elem_bank_size
        out_preview = str(res["output"]).replace("\n", "\\n")[:32]
    elif proto.proto_id == "L1_LEARN_WAKE_SLEEP":
        admitted = model.wake_sleep_train_library(wake_tasks, max_macros=4)
        evals_done = int(model.wake_train_stats["wake_evals"])
        bank_max = 0
        elem_bank_max = 0
        out_preview = f"{len(admitted)}_macros"
    else:
        cal = model.calibrate_on_validation_counterfactual(val_tasks)
        evals_done = 0
        bank_max = 0
        elem_bank_max = 0
        out_preview = f"val_ok={cal['val_correct']}"

    cur_bytes, peak_bytes = tracemalloc.get_traced_memory()
    snap_end = tracemalloc.take_snapshot()
    tracemalloc.stop()

    os_after = read_proc_status_memory()

    # Extract top-10 allocation sites at snapshot end + total live blocks
    stats_diff = snap_end.compare_to(snap_start, "lineno")
    total_live_blocks = sum(max(0, s.count_diff) for s in stats_diff)
    top_sites: List[Dict[str, Any]] = []
    for st_entry in snap_end.statistics("lineno")[:12]:
        tb = st_entry.traceback[0]
        top_sites.append({
            "file": Path(tb.filename).name,
            "lineno": tb.lineno,
            "size_bytes": st_entry.size,
            "count_blocks": st_entry.count,
            "avg_block_bytes": round(st_entry.size / max(1, st_entry.count), 1),
        })

    # Re-run once cleanly under tracemalloc with snapshot inside synthesize? Even cleaner:
    # We also measure peak allocation blocks using a custom snapshot before return on a second
    # clean capture? No, peak_bytes from tracemalloc.get_traced_memory() ALREADY captures the exact
    # global high-water mark inside solve_episode() BEFORE local bank/elem_bank/mod_banks go out of scope!
    # Wait: snap_end is taken AFTER solve_episode() returns, when local `bank` has been freed!
    # Let's ALSO capture a mid-episode peak-allocation trace via a single lightweight snapshot?
    # Better: capture `tracemalloc` cumulative allocation sites by keeping `gc.disable()`? No —
    # in CPython, refcounting frees `bank` at function exit, NOT cyclic GC!
    # So we can inspect `tracemalloc` top peak allocation sites cleanly by grabbing `snap_peak`
    # right on `synthesize` return via `sys.setprofile` ONLY on `return` of `synthesize`!
    # Wait: let's do that cleanly in a second pass INSIDE this same isolated worker (after measuring
    # exact un-profiled peak_bytes and OS VmPeak/VmHWM above!) so peak_bytes & OS HWM are 100% pure,
    # AND we ALSO get the exact in-flight allocation hotspot breakdown BEFORE local `bank` frees!
    inflight_hotspots: List[Dict[str, Any]] = []
    inflight_total_bytes = 0
    inflight_total_blocks = 0
    if proto.phase == "inference" and bank_max > 0:
        gc.collect()
        tracemalloc.start(1)
        captured_snap: List[Any] = []
        target_file = str((staged_dir / "src" / "omega_lpm_r2.py").resolve())

        def _cap_at_synth_exit(frame: Any, event: str, arg: Any) -> None:
            if event == "return" and frame.f_code.co_name == "synthesize" and frame.f_code.co_filename == target_file:
                if not captured_snap:
                    captured_snap.append(tracemalloc.take_snapshot())

        sys.setprofile(_cap_at_synth_exit)
        try:
            assert proto.prompt is not None
            model.solve_episode(proto.prompt, max_output_bytes=proto.max_output_bytes)
        finally:
            sys.setprofile(None)
        tracemalloc.stop()

        if captured_snap:
            sn = captured_snap[0]
            all_st = sn.statistics("lineno")
            inflight_total_bytes = sum(s.size for s in all_st)
            inflight_total_blocks = sum(s.count for s in all_st)
            for s in all_st[:10]:
                tb = s.traceback[0]
                inflight_hotspots.append({
                    "file": Path(tb.filename).name,
                    "lineno": tb.lineno,
                    "size_bytes": s.size,
                    "count_blocks": s.count,
                    "avg_block_bytes": round(s.size / max(1, s.count), 1),
                })

    return {
        "proto_id": proto.proto_id,
        "phase": proto.phase,
        "eval_cap_used": proto.eval_budget_channel_a,
        "evals_executed": evals_done,
        "bank_size_max": bank_max,
        "elem_bank_size_max": elem_bank_max,
        "output_preview": out_preview,
        "tracemalloc_peak_bytes": peak_bytes,
        "tracemalloc_post_return_bytes": cur_bytes,
        "tracemalloc_post_live_blocks": total_live_blocks,
        "inflight_synth_exit_bytes": inflight_total_bytes,
        "inflight_synth_exit_blocks": inflight_total_blocks,
        "inflight_avg_block_bytes": round(inflight_total_bytes / max(1, inflight_total_blocks), 1) if inflight_total_blocks else 0.0,
        "vm_peak_bytes": os_after["vm_peak_bytes"],
        "vm_hwm_bytes": os_after["vm_hwm_bytes"],
        "vm_rss_before_bytes": os_before["vm_rss_bytes"],
        "vm_rss_after_bytes": os_after["vm_rss_bytes"],
        "vm_rss_delta_bytes": max(0, os_after["vm_rss_bytes"] - os_before["vm_rss_bytes"]),
        "ru_maxrss_bytes": os_after["ru_maxrss_bytes"],
        "inflight_top_hotspots": inflight_hotspots,
        "post_return_top_sites": top_sites,
    }


def run_channel_b_orchestrator() -> None:
    staged_dir, vinfo = ensure_staged_gen21_r2(verify=True)
    protos = build_frozen_prototype_matrix()

    # Load Channel A logical payload sizes to compute exact Python-heap-to-logical-payload ratios
    ch_a_path = OUT_ROOT / "data" / "channel_a_deterministic_counts.json"
    ch_a_logical_bank: Dict[str, int] = {}
    ch_a_logical_total: Dict[str, int] = {}
    if ch_a_path.is_file():
        ch_a = json.loads(ch_a_path.read_text(encoding="utf-8"))
        for rec in ch_a["records"]:
            sm = rec["summary_metrics"]
            ch_a_logical_bank[rec["proto_id"]] = int(sm["logical_bank_payload_bytes"])
            ch_a_logical_total[rec["proto_id"]] = int(sm["logical_total_algo_bytes"])

    records: List[Dict[str, Any]] = []
    csv_rows: List[Dict[str, Any]] = []
    this_script = str(Path(__file__).resolve())

    for proto in protos:
        proc = subprocess.run(
            [sys.executable, this_script, "--worker", proto.proto_id],
            capture_output=True,
            text=True,
            check=True,
        )
        rec = json.loads(proc.stdout.strip())
        log_bank = ch_a_logical_bank.get(proto.proto_id, 0)
        log_tot = ch_a_logical_total.get(proto.proto_id, 0)
        peak_b = int(rec["tracemalloc_peak_bytes"])
        inflight_b = int(rec["inflight_synth_exit_bytes"])
        # Compute peak heap / logical resident bank payload ratio when bank > 0
        peak_vs_bank_ratio = round(peak_b / log_bank, 2) if log_bank > 0 else 0.0
        inflight_vs_bank_ratio = round(inflight_b / log_bank, 2) if (log_bank > 0 and inflight_b > 0) else 0.0

        rec["channel_a_logical_bank_bytes"] = log_bank
        rec["channel_a_logical_total_algo_bytes"] = log_tot
        rec["peak_heap_to_logical_bank_ratio"] = peak_vs_bank_ratio
        rec["inflight_heap_to_logical_bank_ratio"] = inflight_vs_bank_ratio
        records.append(rec)

        csv_rows.append({
            "proto_id": rec["proto_id"],
            "phase": rec["phase"],
            "evals_executed": rec["evals_executed"],
            "bank_size_max": rec["bank_size_max"],
            "elem_bank_size_max": rec["elem_bank_size_max"],
            "tracemalloc_peak_kb": round(peak_b / 1024.0, 2),
            "tracemalloc_post_return_kb": round(rec["tracemalloc_post_return_bytes"] / 1024.0, 2),
            "inflight_synth_exit_kb": round(inflight_b / 1024.0, 2),
            "inflight_synth_exit_blocks": rec["inflight_synth_exit_blocks"],
            "inflight_avg_block_bytes": rec["inflight_avg_block_bytes"],
            "logical_bank_payload_kb": round(log_bank / 1024.0, 2),
            "peak_heap_to_logical_bank_ratio": peak_vs_bank_ratio,
            "inflight_heap_to_logical_bank_ratio": inflight_vs_bank_ratio,
            "vm_peak_mb": round(rec["vm_peak_bytes"] / (1024 * 1024), 2),
            "vm_hwm_mb": round(rec["vm_hwm_bytes"] / (1024 * 1024), 2),
            "vm_rss_before_mb": round(rec["vm_rss_before_bytes"] / (1024 * 1024), 2),
            "vm_rss_after_mb": round(rec["vm_rss_after_bytes"] / (1024 * 1024), 2),
            "vm_rss_delta_kb": round(rec["vm_rss_delta_bytes"] / 1024.0, 2),
            "ru_maxrss_mb": round(rec["ru_maxrss_bytes"] / (1024 * 1024), 2),
        })

    bloat_info = _measure_data_structure_bloat(staged_dir)
    lib_scaling = _measure_library_scaling_curve(staged_dir)

    out_data = OUT_ROOT / "data"
    out_data.mkdir(parents=True, exist_ok=True)
    with (out_data / "channel_b_memory_footprint.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)

    payload = {
        "schema_version": "omega_a05_channel_b_memory_v1",
        "channel": "B_ISOLATED_MEMORY_FOOTPRINT_ONLY",
        "timing_prohibited": True,
        "isolation_method": "fresh_child_subprocess_per_prototype + tracemalloc + /proc/self/status + ru_maxrss",
        "gen21_r2_sha256_verified_files": vinfo["checked"],
        "data_structure_object_bloat": bloat_info,
        "library_resident_memory_scaling": lib_scaling,
        "prototype_records": records,
    }
    (out_data / "channel_b_memory_footprint.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    print(f"=== CHANNEL B COMPLETE ({len(records)} isolated subprocesses, ZERO timing) ===")
    print(f"{'PROTO':28s} {'PEAK_KB':>9s} {'INFL_KB':>9s} {'BLKS':>7s} {'AVG_B':>6s} {'LOG_KB':>7s} {'BLOAT':>6s} {'VmHWM_MB':>9s} {'ruRSS_MB':>9s}")
    for r in csv_rows:
        print(
            f"{r['proto_id']:28s} {r['tracemalloc_peak_kb']:9.1f} {r['inflight_synth_exit_kb']:9.1f} "
            f"{r['inflight_synth_exit_blocks']:7d} {r['inflight_avg_block_bytes']:6.1f} {r['logical_bank_payload_kb']:7.1f} "
            f"{r['peak_heap_to_logical_bank_ratio']:5.2f}x {r['vm_hwm_mb']:9.2f} {r['ru_maxrss_mb']:9.2f}"
        )
    print("\n=== OBJECT HEADER BLOAT VS LOGICAL PAYLOAD ===")
    for k, v in bloat_info.items():
        if "bloat_ratio_x" in v:
            print(f"  {k:24s}: Py={v['python_heap_bytes']}B vs Logical={v['logical_payload_bytes']}B => {v['bloat_ratio_x']}x")
    print("\n=== LIBRARY MEMORY GROWTH CURVE (L = 0..32) ===")
    for pt in lib_scaling["library_growth_curve"]:
        print(
            f"  L={pt['library_size_L']:2d} ({pt['source_tag']:31s}): cur={pt['tracemalloc_current_bytes']/1024:6.2f}KB "
            f"peak={pt['tracemalloc_peak_bytes']/1024:6.2f}KB macros_deep={pt['macros_struct_deep_bytes']/1024:5.2f}KB"
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", type=str, default=None)
    args = ap.parse_args()
    if args.worker is not None:
        res = _worker_measure_single(args.worker)
        print(json.dumps(res, ensure_ascii=False))
    else:
        run_channel_b_orchestrator()


if __name__ == "__main__":
    main()
