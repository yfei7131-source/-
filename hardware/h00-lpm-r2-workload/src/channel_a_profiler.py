"""PROJECT Ω-H / A05 — Channel A: Static AST Inventory & Deterministic Operator/Shape/Byte Profiler.

STRICT THREE-CHANNEL ISOLATION CONTRACT:
- This module NEVER imports `time` and NEVER outputs timing, latency, or duration percentages.
- All measurements are 100% deterministic counts, shapes, dtypes, control-flow branch rates,
  true operator dependency DAGs, parallelism widths, and logical algorithmic data movement bytes.
- Executes the unmodified, SHA256-verified `rounds/gen21-r2/src/omega_lpm_r2.py` bytecode via an
  external `sys.setprofile` observer and asserts 100% bit-exact parity against an unobserved run.
"""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from prototypes import (
    GEN21_R2_STAGED_DIR,
    OUT_ROOT,
    WorkloadPrototype,
    build_frozen_prototype_matrix,
    ensure_staged_gen21_r2,
    save_prototype_matrix,
)

# ---------------------------------------------------------------------------
# 1. Static AST Inventory across the 7 Core Links of Ω-LPM-R2
# ---------------------------------------------------------------------------

LINK_FUNCTION_MAP: Dict[str, List[str]] = {
    "LINK_1_STRATIFIED_DUAL_BANK_FRONTIER": [
        "_sorted_frontier",
        "_stratified_frontier",
        "KNode.size",
    ],
    "LINK_2_INCREMENTAL_R2_VOC_GATE": [
        "_r2_determination",
        "_compute_r2_incremental_voc",
        "_compute_r1_voc",
        "LearnedSubroutine.posterior_utility",
        "calibrate_on_validation_counterfactual",
    ],
    "LINK_3_OBS_SIGNATURE_EVAL_AND_DEDUP": [
        "_eval_binary_on_sigs",
        "compile_macro_sig_fn",
        "_run",
        "register_sig",
        "canonicalize_comm",
        "KNode.pretty",
    ],
    "LINK_4_LIBRARY_LOOKUP_AND_MITM_RETRIEVAL": [
        "check_solution_and_mitm",
        "_is_prime",
        "record_solution",
        "plotkin_anti_unify",
        "match_template",
        "rewrite_ast_with_macro",
        "sleep_compress",
        "_generate_candidate_templates",
        "alpha_canonicalize_params",
    ],
    "LINK_5_COMPOSITIONAL_PROGRAM_SEARCH": [
        "synthesize",
        "_expand_elementary_binary",
        "_expand_macros",
        "eval_knode_single",
        "SpanProgramInducerR2.induce",
        "SpanProgramR2.execute",
        "CycleSafeBoundedATQR2.step",
        "CycleSafeBoundedATQR2.rollout_with_cycle_guard",
        "wake_sleep_train_library",
        "solve_episode",
    ],
    "LINK_6_PARSE_STATE_BUILD_AND_DATA_MOVEMENT": [
        "tokenize_spans_unicode_interruptible",
        "_extract_structural_delimiter_candidates_r2",
        "_skeleton_sig_from_toks",
        "parse_fewshot_mdl_r2",
        "save_library_checkpoint",
        "load_library_checkpoint",
        "KNode.collect_ops",
        "KNode.collect_params",
        "KNode.collect_vars",
    ],
    "LINK_7_RESOURCE_GUARD_AND_ABORT_PRE_A02": [
        "EndToEndBudgetController.__init__",
        "EndToEndBudgetController.ok",
        "EndToEndBudgetController.hard_exceeded",
        "EndToEndBudgetController.remaining_effective_ms",
        "enforce_output_byte_budget",
        "ExternalEpisodeMeter.run_measured",
        "IsolatedSubprocessExecutor.execute_episode",
        "IsolatedSubprocessExecutor._kill_only",
        "HardRuntimeGuard.charge",
    ],
}


def _max_loop_depth(node: ast.AST, cur: int = 0) -> int:
    best = cur
    for child in ast.iter_child_nodes(node):
        nxt = cur + (1 if isinstance(child, (ast.For, ast.While, ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)) else 0)
        best = max(best, _max_loop_depth(child, nxt))
    return best


def _analyze_python_file_ast(path: Path) -> Dict[str, Any]:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    imports: List[str] = []
    for nd in ast.walk(tree):
        if isinstance(nd, ast.Import):
            imports.extend(a.name for a in nd.names)
        elif isinstance(nd, ast.ImportFrom):
            imports.append(nd.module or "")

    funcs: List[Dict[str, Any]] = []

    def _visit(node: ast.AST, prefix: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                _visit(child, f"{prefix}{child.name}.")
            elif isinstance(child, ast.FunctionDef):
                qname = f"{prefix}{child.name}"
                n_loops = sum(1 for x in ast.walk(child) if isinstance(x, (ast.For, ast.While)))
                n_comps = sum(1 for x in ast.walk(child) if isinstance(x, (ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)))
                n_branches = sum(1 for x in ast.walk(child) if isinstance(x, (ast.If, ast.IfExp)))
                n_calls = sum(1 for x in ast.walk(child) if isinstance(x, ast.Call))
                funcs.append({
                    "qualname": qname,
                    "name": child.name,
                    "lineno": child.lineno,
                    "end_lineno": getattr(child, "end_lineno", child.lineno),
                    "loc": getattr(child, "end_lineno", child.lineno) - child.lineno + 1,
                    "loops": n_loops,
                    "comprehensions": n_comps,
                    "max_loop_depth": _max_loop_depth(child),
                    "branches": n_branches,
                    "calls": n_calls,
                })
                _visit(child, f"{qname}.")

    _visit(tree)
    return {
        "file": path.name,
        "sha256": hashlib.sha256(src.encode("utf-8")).hexdigest(),
        "total_lines": len(src.splitlines()),
        "imports": sorted(set(imports)),
        "uses_numpy": "numpy" in set(imports),
        "function_count": len(funcs),
        "functions": funcs,
    }


def build_static_ast_inventory(staged_dir: Path) -> Dict[str, Any]:
    lpm_info = _analyze_python_file_ast(staged_dir / "src" / "omega_lpm_r2.py")
    guard_info = _analyze_python_file_ast(staged_dir / "src" / "resource_guard_r2.py")

    fn_index: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for finfo in (lpm_info, guard_info):
        for fn in finfo["functions"]:
            fn_index[fn["name"]].append({"file": finfo["file"], **fn})
            fn_index[fn["qualname"]].append({"file": finfo["file"], **fn})

    links_mapped: Dict[str, Any] = {}
    for link_id, names in LINK_FUNCTION_MAP.items():
        matched = []
        for nm in names:
            hits = fn_index.get(nm, [])
            if hits:
                h = hits[0]
                matched.append({
                    "symbol": nm,
                    "file": h["file"],
                    "lines": f"L{h['lineno']}-L{h['end_lineno']}",
                    "loc": h["loc"],
                    "max_loop_depth": h["max_loop_depth"],
                    "branches": h["branches"],
                    "comprehensions": h["comprehensions"],
                })
        links_mapped[link_id] = {
            "pre_a02_guard": link_id == "LINK_7_RESOURCE_GUARD_AND_ABORT_PRE_A02",
            "functions": matched,
        }

    return {
        "schema_version": "omega_a05_channel_a_static_ast_v1",
        "target_software": "OmegaLPMR2 (rounds/gen21-r2)",
        "gen18_cpp_engine_overlap_note": (
            "omega_lpm_r2.py does NOT import or execute FastStrongPPMD, CASM, or CoherentPhaseMix "
            "(the Gen-18 byte-LM kernels ported in hardware/h00-03-r3). Only CycleSafeBoundedATQR2 "
            "conceptually overlaps with Gen-18 ATQ on non-numeric graph prompts."
        ),
        "hot_path_numpy_usage": {
            "omega_lpm_r2_uses_numpy": lpm_info["uses_numpy"],
            "resource_guard_r2_uses_numpy": guard_info["uses_numpy"],
            "note": "Entire OmegaLPMR2 hot inference path runs 100% in pure CPython stdlib scalars, tuples, dicts, regex, and dataclasses.",
        },
        "files": {
            "omega_lpm_r2.py": {k: v for k, v in lpm_info.items() if k != "functions"},
            "resource_guard_r2.py": {k: v for k, v in guard_info.items() if k != "functions"},
        },
        "seven_core_links": links_mapped,
    }


# ---------------------------------------------------------------------------
# 2. Non-Invasive External `sys.setprofile` Deterministic Observer (ZERO Timing)
# ---------------------------------------------------------------------------

class DeterministicProfileObserver:
    """Observes unmodified `omega_lpm_r2.py` + `resource_guard_r2.py` calls without any timing calls."""

    def __init__(self, target_files: Set[str]):
        self.target_files = target_files
        self.call_counts: Counter[str] = Counter()
        self.binary_op_counts: Counter[str] = Counter()
        self.binary_op_none_count: int = 0
        self.macro_vm_calls: int = 0
        self.macro_vm_none_count: int = 0
        self.macro_vm_by_arity: Counter[int] = Counter()
        self.frontier_bank_sorts: int = 0
        self.frontier_elem_sorts: int = 0
        self.frontier_stratified_calls: int = 0
        self.frontier_items_sorted_total: int = 0
        self.frontier_caps_seen: List[Tuple[str, int, int]] = []  # (bank_kind, src_len, cap)
        self.stratified_merges: List[Dict[str, int]] = []
        self.voc_calls: int = 0
        self.voc_r2_elem1_vals: List[float] = []
        self.voc_delta_r2_maps: List[Dict[str, float]] = []
        self.voc_mod_regimes: List[bool] = []
        self.voc_lib_applicable_flags: List[bool] = []
        self.voc_r2_det_calls: int = 0
        self.macro_expand_calls: List[Dict[str, Any]] = []
        self.elem_expand_waves: List[Dict[str, Any]] = []
        self.register_sig_calls: int = 0
        self.register_bank_insert_or_improve: int = 0
        self.register_bank_dedup_pruned: int = 0
        self.register_elem_insert_or_improve: int = 0
        self.check_mitm_calls: int = 0
        self.solutions_recorded: int = 0
        self.solutions_from_exact: int = 0
        self.solutions_from_gcd: int = 0
        self.solutions_from_mitm: int = 0
        self.mitm_moduli_observed: List[List[int]] = []
        self.mod_banks_entries_final: int = 0
        self.tokenize_chunks: int = 0
        self.delim_candidates_evaluated: int = 0
        self.pretty_chars_generated: int = 0
        self.atq_steps: int = 0
        self.stage_sequence: List[str] = []
        self.n_samples_observed: List[int] = []
        self.arity_observed: List[int] = []
        self.last_synth_stats: Optional[Any] = None
        self.all_synth_stats: List[Dict[str, Any]] = []

        # Frame-local entry snapshots keyed by id(frame)
        self._reg_stack: Dict[int, Tuple[Any, int, int, int]] = {}
        self._mitm_stack: Dict[int, Tuple[Any, int]] = {}
        self._synth_locals: Dict[int, Dict[str, Any]] = {}
        self._elem_bank_ids: Set[int] = set()

    def _record_stage(self, tag: str) -> None:
        if not self.stage_sequence or self.stage_sequence[-1] != tag:
            self.stage_sequence.append(tag)

    def profiler(self, frame: Any, event: str, arg: Any) -> None:
        if event not in ("call", "return"):
            return
        co = frame.f_code
        fname = co.co_filename
        if fname not in self.target_files:
            return
        name = co.co_name

        if event == "call":
            self.call_counts[name] += 1
            loc = frame.f_locals

            if name == "parse_fewshot_mdl_r2":
                self._record_stage("PARSE_MDL")
            elif name == "induce":
                self._record_stage("SPAN_INDUCE")
            elif name == "execute":
                self._record_stage("SPAN_EXEC")
            elif name == "rollout_with_cycle_guard":
                self._record_stage("ATQ_ROLLOUT")
            elif name == "step":
                self.atq_steps += 1
            elif name == "synthesize":
                self._record_stage("SYNTH_INIT")
                samps = loc.get("samples")
                if samps:
                    self.n_samples_observed.append(len(samps))
                    self.arity_observed.append(len(samps[0][0]))
            elif name == "_eval_binary_on_sigs":
                op = loc.get("op")
                if op is not None:
                    self.binary_op_counts[str(op)] += 1
            elif name == "_run":
                self.macro_vm_calls += 1
                arg_sigs = loc.get("arg_sigs")
                if arg_sigs is not None:
                    self.macro_vm_by_arity[len(arg_sigs)] += 1
            elif name == "_compute_r2_incremental_voc":
                self.voc_calls += 1
                self._record_stage("VOC_GATE")
            elif name == "_r2_determination":
                self.voc_r2_det_calls += 1
            elif name == "_stratified_frontier":
                self.frontier_stratified_calls += 1
                self._record_stage("STRATIFIED_FRONTIER")
            elif name == "_sorted_frontier":
                src = loc.get("src")
                cap = int(loc.get("cap", 0))
                if isinstance(src, dict):
                    self.frontier_items_sorted_total += len(src)
                    # Check closure cell `elem_bank` in parent frame or tracked ids
                    is_elem = id(src) in self._elem_bank_ids
                    if is_elem:
                        self.frontier_elem_sorts += 1
                        self.frontier_caps_seen.append(("elem_bank", len(src), cap))
                    else:
                        self.frontier_bank_sorts += 1
                        self.frontier_caps_seen.append(("bank", len(src), cap))
            elif name == "_expand_elementary_binary":
                depth = int(loc.get("depth", 0))
                fr = loc.get("frontier") or []
                f_len = len(fr)
                self._record_stage(f"ELEM_EXPAND_D{depth}")
                # Independent candidate pairs in this wave: 3 commutative (f*(f+1)/2) + 2 non-comm (f*f)
                max_wave_cands = 3 * (f_len * (f_len + 1) // 2) + 2 * (f_len * f_len)
                self.elem_expand_waves.append({
                    "depth": depth,
                    "frontier_len": f_len,
                    "theoretical_wave_candidates": max_wave_cands,
                    "mark_elem_core": bool(loc.get("mark_elem_core", False)),
                })
            elif name == "_expand_macros":
                mlist = loc.get("macro_list") or []
                fr = loc.get("frontier") or []
                bcap = int(loc.get("bin_cap", 16))
                self._record_stage("MACRO_EXPAND")
                n_u = sum(1 for m in mlist if m.arity == 1)
                n_b = sum(1 for m in mlist if m.arity == 2)
                bf_len = min(len(fr), bcap)
                wave_cands = n_u * len(fr) + n_b * (bf_len * bf_len)
                self.macro_expand_calls.append({
                    "macro_names": [m.name for m in mlist],
                    "n_unary": n_u,
                    "n_binary": n_b,
                    "frontier_len": len(fr),
                    "bin_cap": bcap,
                    "theoretical_wave_candidates": wave_cands,
                })
            elif name == "register_sig":
                self.register_sig_calls += 1
                # Grab parent synthesize locals on first register_sig call to track elem_bank id
                pf = frame.f_back
                while pf is not None and pf.f_code.co_name != "synthesize":
                    pf = pf.f_back
                if pf is not None:
                    eb = pf.f_locals.get("elem_bank")
                    bk = pf.f_locals.get("bank")
                    st = pf.f_locals.get("stats")
                    if eb is not None:
                        self._elem_bank_ids.add(id(eb))
                    if st is not None and bk is not None and eb is not None:
                        self._reg_stack[id(frame)] = (st, st.canon_pruned, len(bk), len(eb))
            elif name == "check_solution_and_mitm":
                self.check_mitm_calls += 1
                pf = frame.f_back
                while pf is not None and pf.f_code.co_name != "synthesize":
                    pf = pf.f_back
                if pf is not None:
                    sols = pf.f_locals.get("solutions")
                    if sols is not None:
                        self._mitm_stack[id(frame)] = (sols, len(sols))
            elif name == "record_solution":
                self.solutions_recorded += 1
            elif name == "eval_knode_single":
                self._record_stage("VERIFY_TOP")
            elif name == "enforce_output_byte_budget":
                self._record_stage("OUTPUT_GUARD")
            elif name == "sleep_compress":
                self._record_stage("SLEEP_COMPRESS")
            elif name == "plotkin_anti_unify":
                self._record_stage("PLOTKIN_ANTI_UNIFY")

        elif event == "return":
            loc = frame.f_locals
            if name == "_eval_binary_on_sigs" and arg is None:
                self.binary_op_none_count += 1
            elif name == "_run" and arg is None:
                self.macro_vm_none_count += 1
            elif name == "pretty" and isinstance(arg, str):
                self.pretty_chars_generated += len(arg)
            elif name == "tokenize_spans_unicode_interruptible":
                s = loc.get("s")
                cc = int(loc.get("chunk_chars", 1024))
                if isinstance(s, str) and len(s) > 0:
                    self.tokenize_chunks += (len(s) + cc - 1) // cc
            elif name == "parse_fewshot_mdl_r2":
                cands = loc.get("candidates")
                if isinstance(cands, list):
                    self.delim_candidates_evaluated += len(cands)
            elif name == "_stratified_frontier":
                f_e = loc.get("f_e") or []
                f_m = loc.get("f_m") or []
                self.stratified_merges.append({
                    "elem_cap": int(loc.get("elem_cap", 0)),
                    "lib_cap": int(loc.get("lib_cap", 0)),
                    "elem_selected": len(f_e),
                    "lib_selected": len(f_m),
                    "total_selected": len(f_e) + len(f_m),
                })
            elif name == "_compute_r2_incremental_voc":
                if isinstance(arg, tuple) and len(arg) == 3:
                    _voc_map, delta_r2_map, mod_regime = arg
                    self.voc_r2_elem1_vals.append(round(float(loc.get("r2_elem1", 0.0)), 6))
                    self.voc_delta_r2_maps.append({k: round(float(v), 6) for k, v in delta_r2_map.items()})
                    self.voc_mod_regimes.append(bool(mod_regime))
                    lib_app = bool(mod_regime) or any(v >= -0.12 for v in delta_r2_map.values())
                    self.voc_lib_applicable_flags.append(lib_app)
            elif name == "register_sig":
                snap = self._reg_stack.pop(id(frame), None)
                if snap is not None and arg is True:
                    st, prev_pruned, prev_bk_len, prev_eb_len = snap
                    if st.canon_pruned > prev_pruned:
                        self.register_bank_dedup_pruned += 1
                    else:
                        self.register_bank_insert_or_improve += 1
                    pf = frame.f_back
                    while pf is not None and pf.f_code.co_name != "synthesize":
                        pf = pf.f_back
                    if pf is not None and len(pf.f_locals.get("elem_bank", ())) > prev_eb_len:
                        self.register_elem_insert_or_improve += 1
            elif name == "check_solution_and_mitm":
                snap = self._mitm_stack.pop(id(frame), None)
                if snap is not None:
                    sols, prev_n = snap
                    added = sols[prev_n:]
                    sig = loc.get("sig")
                    pf = frame.f_back
                    while pf is not None and pf.f_code.co_name != "synthesize":
                        pf = pf.f_back
                    t_sig = pf.f_locals.get("target_sig") if pf is not None else None
                    for _c, nd in added:
                        if sig == t_sig and nd == loc.get("node"):
                            self.solutions_from_exact += 1
                        elif nd.op == "mod" and nd.args and nd.args[0] == loc.get("node"):
                            self.solutions_from_gcd += 1
                        else:
                            self.solutions_from_mitm += 1
            elif name == "synthesize":
                st = loc.get("stats")
                mm = loc.get("mitm_moduli") or []
                mb = loc.get("mod_banks") or {}
                self.mitm_moduli_observed.append(list(mm))
                self.mod_banks_entries_final += sum(len(d) for d in mb.values())
                if st is not None:
                    self.last_synth_stats = st
                    self.all_synth_stats.append({
                        "evals": st.evals,
                        "prim_ops": st.prim_ops,
                        "mitm_lookups": st.mitm_lookups,
                        "canon_pruned": st.canon_pruned,
                        "bank_size": st.bank_size,
                        "elem_bank_size": st.elem_bank_size,
                        "macros_invoked": st.macros_invoked,
                        "stage_solved": st.stage_solved,
                        "delta_r2_bin": st.delta_r2_bin,
                        "budget_exceeded": st.budget_exceeded,
                    })


def _run_prototype_once(
    proto: WorkloadPrototype,
    staged_dir: Path,
    observer: Optional[DeterministicProfileObserver] = None,
) -> Dict[str, Any]:
    from omega_lpm_r2 import OmegaLPMR2
    from preregistered_suite_r1 import build_validation_tasks_r1, build_wake_tasks_r1

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"

    try:
        if proto.phase == "inference":
            model = OmegaLPMR2.load_library_checkpoint(
                ckpt,
                max_synth_evals=proto.eval_budget_channel_a,
                max_e2e_cpu_ms=None,
                max_e2e_wall_ms=None,
                mode=proto.model_mode,
                online_feedback=False,
            )
            assert proto.prompt is not None
            if observer is not None:
                sys.setprofile(observer.profiler)
            res = model.solve_episode(proto.prompt, max_output_bytes=proto.max_output_bytes)
            st = model.last_synth_stats
            return {
                "output": res["output"],
                "channel": res["channel"],
                "bytes_len": res["bytes_len"],
                "winning_ast_size": res.get("winning_ast_size", 0),
                "used_macros": list(res.get("used_macros", ())),
                "evals": st.evals,
                "prim_ops": st.prim_ops,
                "mitm_lookups": st.mitm_lookups,
                "canon_pruned": st.canon_pruned,
                "bank_size": st.bank_size,
                "elem_bank_size": st.elem_bank_size,
                "macros_invoked": st.macros_invoked,
                "stage_solved": st.stage_solved,
                "delta_r2_bin": st.delta_r2_bin,
            }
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
            if observer is not None:
                sys.setprofile(observer.profiler)
            admitted = model.wake_sleep_train_library(wake_tasks, max_macros=4)
            ws = model.wake_train_stats
            return {
                "output": f"{len(admitted)}_macros:" + ",".join(m.name for m in admitted),
                "channel": "WAKE_SLEEP_TRAIN",
                "bytes_len": 0,
                "winning_ast_size": sum(m.body.size() for m in admitted),
                "used_macros": [f"{m.name}={m.body.pretty()}" for m in admitted],
                "evals": int(ws["wake_evals"]),
                "prim_ops": int(ws["wake_prim_ops"]),
                "mitm_lookups": 0,
                "canon_pruned": 0,
                "bank_size": 0,
                "elem_bank_size": 0,
                "macros_invoked": 0,
                "stage_solved": int(ws["wake_solved"]),
                "delta_r2_bin": 0.0,
            }
        elif proto.proto_id == "L2_LEARN_VAL_CALIB":
            wake_tasks = build_wake_tasks_r1(2026)
            val_tasks = build_validation_tasks_r1(proto.source_seed or 9001)
            m_wake = OmegaLPMR2(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
            m_wake.wake_sleep_train_library(wake_tasks, max_macros=4)
            clean_macros = m_wake.library.macros
            model = OmegaLPMR2(
                max_synth_evals=proto.eval_budget_channel_a,
                max_e2e_cpu_ms=None,
                max_e2e_wall_ms=None,
                macros=clean_macros,
                mode="D_BayesMDL_Stratified_VOI",
                online_feedback=True,
            )
            if observer is not None:
                sys.setprofile(observer.profiler)
            cal = model.calibrate_on_validation_counterfactual(val_tasks)
            return {
                "output": "calibrated_posteriors_3_macros",
                "channel": "VAL_CALIB_COUNTERFACTUAL",
                "bytes_len": 0,
                "winning_ast_size": 0,
                "used_macros": [f"{k}:{v}" for k, v in cal["macro_posteriors"].items()],
                "evals": 0,
                "prim_ops": 0,
                "mitm_lookups": 0,
                "canon_pruned": 0,
                "bank_size": 0,
                "elem_bank_size": 0,
                "macros_invoked": 0,
                "stage_solved": int(cal["val_correct"]),
                "delta_r2_bin": 0.0,
            }
        else:
            raise ValueError(f"Unknown prototype: {proto.proto_id}")
    finally:
        if observer is not None:
            sys.setprofile(None)


def profile_channel_a_all() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    staged_dir, vinfo = ensure_staged_gen21_r2(verify=True)
    save_prototype_matrix()
    prototypes = build_frozen_prototype_matrix()

    static_inv = build_static_ast_inventory(staged_dir)
    target_files = {
        str((staged_dir / "src" / "omega_lpm_r2.py").resolve()),
        str((staged_dir / "src" / "resource_guard_r2.py").resolve()),
    }

    csv_rows: List[Dict[str, Any]] = []
    full_records: List[Dict[str, Any]] = []

    for proto in prototypes:
        ref = _run_prototype_once(proto, staged_dir, observer=None)
        obs = DeterministicProfileObserver(target_files)
        got = _run_prototype_once(proto, staged_dir, observer=obs)

        # Bit-exact parity assertion between unobserved and Channel-A observed runs
        parity_keys = ["output", "channel", "bytes_len", "evals", "prim_ops", "mitm_lookups", "canon_pruned", "bank_size", "elem_bank_size", "macros_invoked", "stage_solved"]
        parity_ok = all(ref[k] == got[k] for k in parity_keys)
        if not parity_ok:
            diffs = {k: (ref[k], got[k]) for k in parity_keys if ref[k] != got[k]}
            raise AssertionError(f"Channel A parity mismatch on {proto.proto_id}: {diffs}")

        # Aggregate synth stats across single or multi-episode (L1/L2) runs
        tot_evals = sum(s["evals"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["evals"]
        tot_prim_ops = sum(s["prim_ops"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["prim_ops"]
        tot_mitm = sum(s["mitm_lookups"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["mitm_lookups"]
        tot_canon = sum(s["canon_pruned"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["canon_pruned"]
        max_bank = max((s["bank_size"] for s in obs.all_synth_stats), default=got["bank_size"])
        max_elem_bank = max((s["elem_bank_size"] for s in obs.all_synth_stats), default=got["elem_bank_size"])
        sum_bank = sum(s["bank_size"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["bank_size"]
        sum_elem_bank = sum(s["elem_bank_size"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["elem_bank_size"]
        tot_macros = sum(s["macros_invoked"] for s in obs.all_synth_stats) if obs.all_synth_stats else got["macros_invoked"]

        m_samples = obs.n_samples_observed[0] if obs.n_samples_observed else 0
        k_arity = obs.arity_observed[0] if obs.arity_observed else 0
        m_eff = m_samples if m_samples > 0 else 6

        bin_evals_total = sum(obs.binary_op_counts.values())
        algebraic_pruned = max(0, tot_canon - obs.register_bank_dedup_pruned)
        dedup_collision_rate = round(obs.register_bank_dedup_pruned / obs.register_sig_calls, 4) if obs.register_sig_calls > 0 else 0.0
        overflow_rate = round((obs.binary_op_none_count + obs.macro_vm_none_count) / max(1, bin_evals_total + obs.macro_vm_calls), 4) if (bin_evals_total + obs.macro_vm_calls) > 0 else 0.0
        mitm_hit_rate = round(obs.solutions_from_mitm / tot_mitm, 6) if tot_mitm > 0 else 0.0
        voc_admit_rate = round(sum(1 for f in obs.voc_lib_applicable_flags if f) / len(obs.voc_lib_applicable_flags), 4) if obs.voc_lib_applicable_flags else None
        dual_bank_switches = obs.frontier_elem_sorts + obs.frontier_stratified_calls

        # Parallelism analysis
        wave_cands = [w["theoretical_wave_candidates"] for w in obs.elem_expand_waves] + [
            w["theoretical_wave_candidates"] for w in obs.macro_expand_calls if w["theoretical_wave_candidates"] > 0
        ]
        max_cand_par = max(wave_cands, default=0)
        mean_cand_par = round(sum(wave_cands) / len(wave_cands), 2) if wave_cands else 0.0
        serial_depth = len(obs.stage_sequence)

        # Logical algorithmic data movement bytes (strictly payload, int64=8B, fp64=8B, AST descriptor=24B)
        prompt_bytes = len(proto.prompt.encode("utf-8")) if proto.prompt is not None else 0
        output_bytes = int(got["bytes_len"])
        sig_vec_bytes = m_eff * 8
        logical_sig_gen_bytes = (bin_evals_total + obs.macro_vm_calls + obs.voc_r2_det_calls) * sig_vec_bytes
        logical_mitm_key_bytes = tot_mitm * sig_vec_bytes
        logical_bank_payload_bytes = (sum_bank + sum_elem_bank + obs.mod_banks_entries_final) * (sig_vec_bytes + 8 + 24)
        logical_frontier_read_bytes = obs.frontier_items_sorted_total * (sig_vec_bytes + 16)
        logical_parse_scan_bytes = prompt_bytes * max(1, 1 + obs.delim_candidates_evaluated) if prompt_bytes > 0 else 0
        logical_total_bytes = (
            prompt_bytes
            + output_bytes
            + logical_sig_gen_bytes
            + logical_mitm_key_bytes
            + logical_bank_payload_bytes
            + logical_frontier_read_bytes
            + logical_parse_scan_bytes
        )

        # DAG edges from observed stage sequence
        dag_edges = [[obs.stage_sequence[i], obs.stage_sequence[i + 1]] for i in range(len(obs.stage_sequence) - 1)]

        row = {
            "proto_id": proto.proto_id,
            "phase": proto.phase,
            "channel_a_eval_cap": proto.eval_budget_channel_a,
            "bit_exact_parity": parity_ok,
            "output_preview": str(got["output"]).replace("\n", "\\n")[:32],
            "channel_tag": str(got["channel"])[:44],
            "prompt_bytes": prompt_bytes,
            "n_samples_m": m_samples,
            "input_arity_k": k_arity,
            "sig_dtype": "int64_bounded_1e8" if m_samples > 0 else "utf8_bytes",
            "evals": tot_evals,
            "prim_ops": tot_prim_ops,
            "binary_sig_evals": bin_evals_total,
            "macro_vm_calls": obs.macro_vm_calls,
            "macros_invoked_stat": tot_macros,
            "register_sig_calls": obs.register_sig_calls,
            "bank_size_max": max_bank,
            "elem_bank_size_max": max_elem_bank,
            "mod_banks_entries": obs.mod_banks_entries_final,
            "mitm_lookups": tot_mitm,
            "mitm_hits": obs.solutions_from_mitm,
            "gcd_hits": obs.solutions_from_gcd,
            "exact_hits": obs.solutions_from_exact,
            "mitm_hit_rate": mitm_hit_rate,
            "bank_dedup_pruned": obs.register_bank_dedup_pruned,
            "algebraic_pruned": algebraic_pruned,
            "sig_dedup_collision_rate": dedup_collision_rate,
            "sig_overflow_invalid_rate": overflow_rate,
            "voc_calls": obs.voc_calls,
            "voc_r2_det_calls": obs.voc_r2_det_calls,
            "voc_lib_admit_rate": "" if voc_admit_rate is None else voc_admit_rate,
            "delta_r2_bin": got["delta_r2_bin"],
            "frontier_bank_sorts": obs.frontier_bank_sorts,
            "frontier_elem_sorts": obs.frontier_elem_sorts,
            "stratified_merges": obs.frontier_stratified_calls,
            "dual_bank_switches": dual_bank_switches,
            "frontier_items_sorted": obs.frontier_items_sorted_total,
            "canonicalize_comm_calls": obs.call_counts["canonicalize_comm"],
            "knode_pretty_calls": obs.call_counts["pretty"],
            "knode_size_calls": obs.call_counts["size"],
            "py_genexpr_calls": obs.call_counts["<genexpr>"],
            "py_total_frame_calls": sum(obs.call_counts.values()),
            "pretty_chars_generated": obs.pretty_chars_generated,
            "budget_ok_calls_pre_a02": obs.call_counts["ok"],
            "tokenize_chunks": obs.tokenize_chunks,
            "atq_steps": obs.atq_steps,
            "plotkin_anti_unify_calls": obs.call_counts["plotkin_anti_unify"],
            "match_template_calls": obs.call_counts["match_template"],
            "serial_dag_depth": serial_depth,
            "data_lane_parallelism": m_samples if m_samples > 0 else 1,
            "max_wave_cand_parallelism": max_cand_par,
            "mean_wave_cand_parallelism": mean_cand_par,
            "logical_sig_gen_bytes": logical_sig_gen_bytes,
            "logical_mitm_key_bytes": logical_mitm_key_bytes,
            "logical_bank_payload_bytes": logical_bank_payload_bytes,
            "logical_frontier_read_bytes": logical_frontier_read_bytes,
            "logical_total_algo_bytes": logical_total_bytes,
        }
        csv_rows.append(row)

        full_records.append({
            "proto_id": proto.proto_id,
            "title": proto.title,
            "phase": proto.phase,
            "pre_a02_guard_tagged": proto.pre_a02_guard_tagged,
            "summary_metrics": row,
            "binary_op_breakdown": dict(obs.binary_op_counts),
            "macro_vm_by_arity": {str(k): v for k, v in obs.macro_vm_by_arity.items()},
            "voc_trace": {
                "r2_elem1": obs.voc_r2_elem1_vals,
                "delta_r2_maps": obs.voc_delta_r2_maps,
                "mod_regimes": obs.voc_mod_regimes,
                "lib_applicable": obs.voc_lib_applicable_flags,
            },
            "mitm_moduli_observed": obs.mitm_moduli_observed,
            "frontier_caps_trace": obs.frontier_caps_seen[:30],
            "stratified_merges_trace": obs.stratified_merges[:16],
            "elem_expand_waves": obs.elem_expand_waves[:20],
            "macro_expand_waves": obs.macro_expand_calls[:20],
            "operator_dag": {
                "stage_sequence": obs.stage_sequence,
                "edges": dag_edges,
            },
            "top_function_call_counts": dict(obs.call_counts.most_common(35)),
            "used_macros": got["used_macros"],
        })

    out_data = OUT_ROOT / "data"
    out_data.mkdir(parents=True, exist_ok=True)
    (out_data / "channel_a_static_ast_inventory.json").write_text(
        json.dumps(static_inv, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with (out_data / "channel_a_deterministic_counts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)

    full_payload = {
        "schema_version": "omega_a05_channel_a_counts_v1",
        "channel": "A_STATIC_AND_DETERMINISTIC_COUNTS_ONLY",
        "timing_prohibited": True,
        "gen21_r2_sha256_verified_files": vinfo["checked"],
        "prototypes_profiled": len(full_records),
        "records": full_records,
    }
    (out_data / "channel_a_deterministic_counts.json").write_text(
        json.dumps(full_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return full_payload, csv_rows


def main() -> None:
    payload, rows = profile_channel_a_all()
    print(f"=== CHANNEL A COMPLETE ({payload['prototypes_profiled']} prototypes, 100% bit-exact parity, ZERO timing) ===")
    print(f"{'PROTO':28s} {'EVALS':>6s} {'PRIM':>7s} {'MITM':>6s} {'BANK':>9s} {'DEDUP':>6s} {'CANON_C':>8s} {'PRETTY':>8s} {'K_SIZE':>8s} {'ALGO_KB':>8s}")
    for r in rows:
        bk = f"{r['bank_size_max']}/{r['elem_bank_size_max']}"
        print(
            f"{r['proto_id']:28s} {r['evals']:6d} {r['prim_ops']:7d} {r['mitm_lookups']:6d} {bk:>9s} "
            f"{r['sig_dedup_collision_rate']:6.3f} {r['canonicalize_comm_calls']:8d} {r['knode_pretty_calls']:8d} "
            f"{r['knode_size_calls']:8d} {r['logical_total_algo_bytes']/1024.0:8.1f}"
        )


if __name__ == "__main__":
    main()
