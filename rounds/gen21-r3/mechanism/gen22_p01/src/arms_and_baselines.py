"""PROJECT Ω / Gen-22-P01 (A01): Preregistered Arm Interfaces & Read-Only R2 Baselines.

Implements the unified callable interface matching `gen22_pre01/NEXT_EXPERIMENT.json` (and revised
`NEXT_EXPERIMENT_P01.json`) for all preregistered arms:
  - `A0_NoLib_R2`: Read-only wrapper around frozen `rounds/gen21-r2/src/omega_lpm_r2.py` Model A
  - `D_Omega_LPM_R2`: Read-only wrapper around frozen `rounds/gen21-r2/src/omega_lpm_r2.py` Model D
  - `A1_Bee_Pi0`: Pure elementary cost-bucketed Bee Search (Track 0 only, lambda=0.0, no library)
  - `M3_RO_Only`: Cost-bucketed Bee Search + Read-Only Partial-Inverse Macro-MITM only (zero macro bank writes)
  - `M3_Full_lam020`: Dual-track LM-EGBS with lambda=0.20 (80% Track 0 / 20% Track L work units)
  - `M3_Full_lam035`: Dual-track LM-EGBS with lambda=0.35 (65% Track 0 / 35% Track L work units)
  - `M3_Full_lam025`: Optional reference lambda=0.25 (matching PRE01 counterexample check)

CRITICAL ISOLATION & METERING NOTICE:
  - `A0_NoLib_R2` and `D_Omega_LPM_R2` are invoked strictly READ-ONLY without modifying R2 source.
  - This module measures DETERMINISTIC OPERATION COUNTS and WORK UNITS ONLY.
  - Operation-count results MUST NOT be presented as real wall/CPU-time performance; real equal-actual-cost
    timing awaits A02 v1.1 passing G4 and new runtime acceptance.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[5]
_R2_SRC = _REPO_ROOT / "rounds" / "gen21-r2" / "src"
_R2_CKPT = _REPO_ROOT / "rounds" / "gen21-r2" / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
if str(_R2_SRC) not in sys.path:
    sys.path.insert(0, str(_R2_SRC))

from omega_lpm_r2 import (  # noqa: E402
    CompositionalSynthesizerR2,
    KNode,
    LearnedSubroutine,
    _INT_RE,
    compile_macro_sig_fn,
    parse_fewshot_mdl_r2,
)
from resource_guard_r2 import EndToEndBudgetController  # noqa: E402

from egraph_sleep import KnowledgeState, sleep_egraph_compress  # noqa: E402
from lm_egbs import EpisodeResult, LMEGBSSolver  # noqa: E402


PREREGISTERED_ARMS = (
    "A0_NoLib_R2",
    "D_Omega_LPM_R2",
    "A1_Bee_Pi0",
    "M3_RO_Only",
    "M3_Full_lam020",
    "M3_Full_lam035",
)


def parse_numeric_prompt(prompt: str) -> Tuple[List[Tuple[Tuple[int, ...], int]], Tuple[int, ...], str]:
    """Parse a standard few-shot numeric prompt into (samples, query_inputs, parse_status)."""
    demos, q_str, _sep, p_stat = parse_fewshot_mdl_r2(prompt)
    if p_stat != "OK" or not demos:
        return [], (), p_stat
    samples: List[Tuple[Tuple[int, ...], int]] = []
    for lhs, rhs in demos:
        xs = tuple(int(v) for v in _INT_RE.findall(lhs))
        ys = _INT_RE.findall(rhs)
        if not xs or not ys:
            return [], (), "PARSE_NON_NUMERIC"
        samples.append((xs, int(ys[0])))
    q_xs = tuple(int(v) for v in _INT_RE.findall(q_str))
    if not q_xs:
        return [], (), "PARSE_NON_NUMERIC"
    return samples, q_xs, "OK"


def _knode_from_dict(d: Dict[str, object]) -> KNode:
    args = tuple(_knode_from_dict(a) for a in d.get("args", ()))  # type: ignore[arg-type]
    return KNode(str(d["op"]), args, d.get("val"))  # type: ignore[arg-type]


def load_frozen_r2_library() -> Tuple[Dict[str, LearnedSubroutine], Dict[str, Callable]]:
    """Read-only loader for frozen Gen-21-R2 calibrated library (`LIB_0`, `LIB_1`, `LIB_2`)."""
    raw = json.loads(_R2_CKPT.read_text(encoding="utf-8"))
    macros: Dict[str, LearnedSubroutine] = {}
    for item in raw["subroutines"]:
        nm = str(item["name"])
        macros[nm] = LearnedSubroutine(
            name=nm,
            arity=int(item["arity"]),
            body=_knode_from_dict(item["body"]),
            prior_bits=float(item["prior_bits"]),
            compression_gain_bits=float(item["gain"]),
            body_prim_ops=int(item["body_prim_ops"]),
            support_count=int(item["support_count"]),
            beta_alpha=float(item["beta_alpha"]),
            beta_beta=float(item["beta_beta"]),
            invocations=int(item["invocations"]),
            wins=int(item["wins"]),
            marginal_val_wins=int(item["marginal_val_wins"]),
        )
    compiled = {nm: compile_macro_sig_fn(mc, macros) for nm, mc in macros.items()}
    return macros, compiled


def learn_wake_knowledge_state(
    wake_tasks: Sequence[Sequence[Tuple[Tuple[int, ...], int]]],
    wake_op_budget: int = 1200,
) -> Tuple[KnowledgeState, List[str]]:
    """Run pure Track 0 (`A1_Bee_Pi0`) on Wake tasks, then run Offline E-Graph Sleep compression."""
    base_solver = LMEGBSSolver(arm_id="A1_Bee_Pi0_Wake", library=None, lam=0.0)
    solved_asts: List[KNode] = []
    solved_pretty: List[str] = []

    for task in wake_tasks:
        demos = list(task[:-1])
        q_inp = task[-1][0]
        res = base_solver.solve(demos, q_inp, op_budget=wake_op_budget)
        if res.status == "SOLVED" and res.ast_pretty is not None:
            # Re-solve via BeeTrack to grab canonical KNode cleanly (fast deterministic lookup)
            from lm_egbs import BeeTrack

            tr = BeeTrack("wake", demos)
            while not tr.exhausted and tr.counters.candidate_evals < wake_op_budget and not tr.solved_ok():
                tr.step()
            if tr.solutions:
                tr.solutions.sort(key=lambda t: (round(t[0], 6), t[2].size(), t[1]))
                solved_asts.append(tr.solutions[0][2])
                solved_pretty.append(tr.solutions[0][2].pretty())

    knowledge = sleep_egraph_compress(solved_asts)
    return knowledge, solved_pretty


def run_frozen_r2_arm(
    arm_id: str,
    samples: Sequence[Tuple[Tuple[int, ...], int]],
    query_inputs: Tuple[int, ...],
    op_budget: int = 1800,
) -> EpisodeResult:
    """Read-only invocation of frozen Ω-LPM-R2 Model A or Model D capped strictly by `max_evals=op_budget`.

    Uses a generous non-binding wall/CPU guard (500 ms) so termination is governed strictly by
    deterministic `op_budget` (NOT CPU timing!).
    """
    if arm_id == "A0_NoLib_R2":
        macros: Dict[str, LearnedSubroutine] = {}
        compiled: Dict[str, Callable] = {}
        mode = "A_NoLib_R2"
    elif arm_id == "D_Omega_LPM_R2":
        macros, compiled = load_frozen_r2_library()
        mode = "D_BayesMDL_Stratified_VOI"
    else:
        raise ValueError(f"Unsupported R2 arm: {arm_id}")

    synth = CompositionalSynthesizerR2(
        macros=macros,
        compiled_macros=compiled,
        max_evals=op_budget,
        use_mitm=True,
        use_gcd_mod=True,
        mode=mode,
        online_feedback=False,
    )
    clock = EndToEndBudgetController(max_cpu_ms=None, max_wall_ms=None)
    pred, ast_nd, mdl_gain, status_raw, st = synth.synthesize(list(samples), query_inputs, clock=clock)
    norm_status = "SOLVED" if status_raw == "SOLVED_R2" else status_raw
    used_macs = tuple(sorted(ast_nd.collect_ops() & set(macros.keys()))) if ast_nd is not None else ()
    # Approximate honest work_units on same formula for transparent op-level comparison
    approx_work = st.prim_ops + 2 * (st.evals + st.mitm_lookups) + 3 * st.bank_size
    return EpisodeResult(
        arm_id=arm_id,
        status=norm_status,
        prediction=pred,
        ast_pretty=ast_nd.pretty() if ast_nd is not None else None,
        mdl_gain_bits=round(mdl_gain, 3),
        winning_track="r2_frozen",
        used_macros=used_macs,
        candidate_evals=st.evals,
        novel_regs=st.bank_size,
        dup_hits=max(0, st.evals - st.bank_size),
        prim_arith_ops=st.prim_ops,
        hash_lookups=st.evals + st.mitm_lookups,
        hash_inserts=st.bank_size,
        mitm_probes=st.mitm_lookups,
        ro_macro_probes=0,
        mod_probes=0,
        sched_ticks=st.evals,
        total_work_units=approx_work,
        track0_work_units=approx_work,
        trackL_work_units=0,
        bank0_size=st.elem_bank_size,
        bankL_size=st.bank_size,
        max_cost_level_track0=0,
        max_cost_level_trackL=0,
    )


def build_arm_solver(arm_id: str, library: Optional[KnowledgeState] = None) -> LMEGBSSolver:
    """Factory for all LM-EGBS & ablation arms (ready for future A02/A03 harness plug-in)."""
    if arm_id == "A1_Bee_Pi0":
        return LMEGBSSolver(arm_id=arm_id, library=None, lam=0.0, ro_only_mode=False)
    if arm_id == "M3_RO_Only":
        return LMEGBSSolver(arm_id=arm_id, library=library, lam=0.0, ro_only_mode=True)
    if arm_id == "M3_Full_lam020":
        return LMEGBSSolver(arm_id=arm_id, library=library, lam=0.20, ro_only_mode=False)
    if arm_id == "M3_Full_lam025":
        return LMEGBSSolver(arm_id=arm_id, library=library, lam=0.25, ro_only_mode=False)
    if arm_id == "M3_Full_lam035":
        return LMEGBSSolver(arm_id=arm_id, library=library, lam=0.35, ro_only_mode=False)
    raise ValueError(f"Unknown LM-EGBS arm_id: {arm_id}")


def run_arm_episode(
    arm_id: str,
    samples: Sequence[Tuple[Tuple[int, ...], int]],
    query_inputs: Tuple[int, ...],
    op_budget: int = 1800,
    work_budget: Optional[int] = None,
    should_stop: Optional[Callable[[], bool]] = None,
    library: Optional[KnowledgeState] = None,
) -> EpisodeResult:
    """Unified single-episode entrypoint for all preregistered arms."""
    if arm_id in ("A0_NoLib_R2", "D_Omega_LPM_R2"):
        return run_frozen_r2_arm(arm_id, samples, query_inputs, op_budget=op_budget)
    solver = build_arm_solver(arm_id, library=library)
    return solver.solve(
        samples=samples,
        query_inputs=query_inputs,
        op_budget=op_budget,
        work_budget=work_budget,
        should_stop=should_stop,
    )
