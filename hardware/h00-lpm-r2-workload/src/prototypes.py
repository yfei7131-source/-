"""PROJECT Ω-H / A05: Deterministic Frozen Prototype Matrix for Ω-LPM-R2 Workload Characterization.

Sources 100% from locked `rounds/gen21-r2/` suites and calibrated checkpoint without modifying any historical file.
Stages a read-only copy of `rounds/gen21-r2/` inside WSL2 ext4 scratch (`/tmp/omega_v3_scratch/A05/gen21_r2_ro`)
and verifies its SHA256SUMS before importing.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[3]
GEN21_R2_REPO_DIR = REPO_ROOT / "rounds" / "gen21-r2"
SCRATCH_ROOT = Path(os.environ.get("OMEGA_A05_SCRATCH", "/tmp/omega_v3_scratch/A05"))
GEN21_R2_STAGED_DIR = SCRATCH_ROOT / "gen21_r2_ro"
OUT_ROOT = Path(__file__).resolve().parents[1]


def verify_sha256sums(pkg_dir: Path) -> Dict[str, Any]:
    """Verify every entry in `pkg_dir/SHA256SUMS`."""
    manifest = pkg_dir / "SHA256SUMS"
    if not manifest.is_file():
        raise FileNotFoundError(f"Missing SHA256SUMS at {manifest}")
    checked = 0
    mismatches: List[str] = []
    hashes: Dict[str, str] = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        exp_hash, rel_path = line.split(None, 1)
        rel_path = rel_path.lstrip("*")
        fp = pkg_dir / rel_path
        if not fp.is_file():
            mismatches.append(f"MISSING:{rel_path}")
            continue
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        hashes[rel_path] = actual
        checked += 1
        if actual != exp_hash:
            mismatches.append(f"MISMATCH:{rel_path}")
    if mismatches:
        raise RuntimeError(f"SHA256SUMS verification failed ({len(mismatches)} errors): {mismatches[:5]}")
    return {"checked": checked, "mismatches": 0, "hashes": hashes}


def ensure_staged_gen21_r2(verify: bool = True) -> Tuple[Path, Dict[str, Any]]:
    """Stage read-only copy of `rounds/gen21-r2` to ext4 scratch and add `src`/`tests` to `sys.path`."""
    SCRATCH_ROOT.mkdir(parents=True, exist_ok=True)
    if not (GEN21_R2_STAGED_DIR / "src" / "omega_lpm_r2.py").is_file():
        if GEN21_R2_STAGED_DIR.exists():
            shutil.rmtree(GEN21_R2_STAGED_DIR)
        shutil.copytree(GEN21_R2_REPO_DIR, GEN21_R2_STAGED_DIR)
    vinfo = verify_sha256sums(GEN21_R2_STAGED_DIR) if verify else {"checked": 0, "mismatches": 0, "hashes": {}}
    src_str = str(GEN21_R2_STAGED_DIR / "src")
    tests_str = str(GEN21_R2_STAGED_DIR / "tests")
    if src_str not in sys.path:
        sys.path.insert(0, src_str)
    if tests_str not in sys.path:
        sys.path.insert(0, tests_str)
    return GEN21_R2_STAGED_DIR, vinfo


@dataclass(frozen=True)
class WorkloadPrototype:
    proto_id: str
    group: str
    phase: str  # "inference" or "learning"
    title: str
    source_suite: str
    source_seed: Optional[int]
    source_category: str
    source_index: Optional[int]
    rule_tag: str
    model_mode: str
    max_output_bytes: int
    # Runtime budget used in Channel B & Channel C (real timed regime)
    cpu_budget_ms: Optional[float]
    wall_budget_ms: Optional[float]
    eval_budget_timed: int
    # Deterministic eval budget used in Channel A (zero clock dependency)
    eval_budget_channel_a: int
    is_budget_clipped: bool
    pre_a02_guard_tagged: bool
    expected_output: str
    prompt: Optional[str] = None
    notes: str = ""


def build_frozen_prototype_matrix() -> List[WorkloadPrototype]:
    """Construct the exact frozen 7-class inference (10 traces) + 2 learning prototype matrix."""
    ensure_staged_gen21_r2(verify=False)
    from preregistered_suite_r1 import build_blind_suite_r1
    from preregistered_suite_r2 import build_new_blind_suite_r2, build_wp01_input_stress_cases

    r1_s42 = build_blind_suite_r1(42)
    r2_s505 = build_new_blind_suite_r2(505)
    wp01 = build_wp01_input_stress_cases()

    p1_name, p1_prompt, _p1c, _p1w, _p1e = wp01[0]  # normal_math_4ms: F(x,y) = x^2 + y
    p2_prompt, p2_target, p2_tag = r2_s505["H2_New_UnseenArity5_And_3_4_Comp"][6]
    p3_prompt, p3_target, p3_tag = r1_s42["B2_Unseen_Subroutine_Composition"][4]
    p4_prompt, p4_target, p4_tag = r1_s42["N3_New_NoSharedStructure_NegControl"][5]
    p5c_name, p5c_prompt, p5c_cpu, p5c_wall, _p5ce = wp01[1]  # historical_5000char_pad_4ms
    p6a_prompt, p6a_target, p6a_tag = r2_s505["H3_Applicable_Knowledge_Counterexamples"][1]
    p6b_prompt, p6b_target, p6b_tag = r1_s42["B7_Unidentifiable_And_Adversarial"][3]
    p7_prompt, p7_target, p7_tag = r1_s42["B7_Unidentifiable_And_Adversarial"][0]

    prototypes: List[WorkloadPrototype] = [
        WorkloadPrototype(
            proto_id="P1_SIMPLE_KNOWN",
            group="1_Simple_Known",
            phase="inference",
            title="Simple Known 2-Arg Arithmetic (Stage-1 Fast-Path)",
            source_suite="preregistered_suite_r2.build_wp01_input_stress_cases",
            source_seed=None,
            source_category="WP01_NormalMath",
            source_index=0,
            rule_tag=p1_name,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output="57\n",
            prompt=p1_prompt,
            notes="Converges in Stage 1 (7 evals, MITM hit, zero VOC, zero Stage-2 escalation).",
        ),
        WorkloadPrototype(
            proto_id="P2_MULTIARG_H2_ARITY5",
            group="2_MultiArg_H2_Arity5",
            phase="inference",
            title="5-Parameter Complex Compositional Task (H2 Arity-5)",
            source_suite="preregistered_suite_r2.build_new_blind_suite_r2",
            source_seed=505,
            source_category="H2_New_UnseenArity5_And_3_4_Comp",
            source_index=6,
            rule_tag=p2_tag,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output=p2_target,
            prompt=p2_prompt,
            notes="5-arg O(k^2) Depth-1 elem_bank inflation (143 entries), VOC admit (+0.112), LIB_1 hit, converges in 978 evals.",
        ),
        WorkloadPrototype(
            proto_id="P3_LIB_HIT_MOD_COMP",
            group="3_Library_Hit",
            phase="inference",
            title="Knowledge Library Hit + Modular MITM Composition (B2)",
            source_suite="preregistered_suite_r1.build_blind_suite_r1",
            source_seed=42,
            source_category="B2_Unseen_Subroutine_Composition",
            source_index=4,
            rule_tag=p3_tag,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output=p3_target,
            prompt=p3_prompt,
            notes="Exercises mod_regime VOC admit, unary LIB_2 + binary LIB_1 composition, Euclidean GCD & mod_banks MITM.",
        ),
        WorkloadPrototype(
            proto_id="P4_N3_NEG_TRANSFER",
            group="4_N3_NegTransfer",
            phase="inference",
            title="N3 Negative-Transfer Sensitive Task (VOC Gate Intercept)",
            source_suite="preregistered_suite_r1.build_blind_suite_r1",
            source_seed=42,
            source_category="N3_New_NoSharedStructure_NegControl",
            source_index=5,
            rule_tag=p4_tag,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output=p4_target,
            prompt=p4_prompt,
            notes="Canonical N3 counterexample ((x+1)^y)+2: incremental VOC intercepts binary macros (delta_r2=-0.546, b_cap=0); stratified elem_cap=32 solves.",
        ),
        WorkloadPrototype(
            proto_id="P5a_TIGHT_2MS_MATH",
            group="5_Tight_Budget_2_4ms",
            phase="inference",
            title="Tight 2.0ms CPU Budget Cooperative Cutoff (H2 Arity-5)",
            source_suite="preregistered_suite_r2.build_new_blind_suite_r2",
            source_seed=505,
            source_category="H2_New_UnseenArity5_And_3_4_Comp",
            source_index=6,
            rule_tag=f"{p2_tag}@2ms",
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=2.0,
            wall_budget_ms=8.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=120,
            is_budget_clipped=True,
            pre_a02_guard_tagged=True,
            expected_output="<ABSTAIN>",
            prompt=p2_prompt,
            notes="[PRE-A02-GUARD] Trips 2.0ms cooperative budget guard mid-search; Channel A uses fixed deterministic cap=120 evals (no clock).",
        ),
        WorkloadPrototype(
            proto_id="P5b_TIGHT_4MS_MATH",
            group="5_Tight_Budget_2_4ms",
            phase="inference",
            title="Tight 4.0ms CPU Budget Cooperative Cutoff (H2 Arity-5)",
            source_suite="preregistered_suite_r2.build_new_blind_suite_r2",
            source_seed=505,
            source_category="H2_New_UnseenArity5_And_3_4_Comp",
            source_index=6,
            rule_tag=f"{p2_tag}@4ms",
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=4.0,
            wall_budget_ms=8.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=360,
            is_budget_clipped=True,
            pre_a02_guard_tagged=True,
            expected_output="<ABSTAIN>",
            prompt=p2_prompt,
            notes="[PRE-A02-GUARD] Trips 4.0ms cooperative budget guard mid-search; Channel A uses fixed deterministic cap=360 evals (no clock).",
        ),
        WorkloadPrototype(
            proto_id="P5c_TIGHT_4MS_SPAN_5K",
            group="5_Tight_Budget_2_4ms",
            phase="inference",
            title="Tight 4.0ms Budget 15KB Delimiter/SpanProgram Stress",
            source_suite="preregistered_suite_r2.build_wp01_input_stress_cases",
            source_seed=None,
            source_category="WP01_InputStress",
            source_index=1,
            rule_tag=p5c_name,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=p5c_cpu,
            wall_budget_ms=p5c_wall,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output="ghi\n",
            prompt=p5c_prompt,
            notes="15,043-char |NEXT| prompt exercising 1024-char chunked C-regex tokenizer, delimiter mining, and SpanProgram induction.",
        ),
        WorkloadPrototype(
            proto_id="P6a_ACTIVE_REFUSAL_LOW_MDL",
            group="6_Active_Refusal",
            phase="inference",
            title="Active Refusal via Low-MDL Gain Gate (Non-Timeout)",
            source_suite="preregistered_suite_r2.build_new_blind_suite_r2",
            source_seed=505,
            source_category="H3_Applicable_Knowledge_Counterexamples",
            source_index=1,
            rule_tag=p6a_tag,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output="<ABSTAIN>",
            prompt=p6a_prompt,
            notes="Completes all 3 search depths (487 evals, 418 macro calls) and actively abstains via ABSTAIN_LOW_MDL_GAIN (3.252 < 4.5 bits).",
        ),
        WorkloadPrototype(
            proto_id="P6b_ACTIVE_REFUSAL_ATQ_CYCLE",
            group="6_Active_Refusal",
            phase="inference",
            title="Active Refusal via CycleSafeBoundedATQ Graph Cycle",
            source_suite="preregistered_suite_r1.build_blind_suite_r1",
            source_seed=42,
            source_category="B7_Unidentifiable_And_Adversarial",
            source_index=3,
            rule_tag=p6b_tag,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=500_000,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output=p6b_target,
            prompt=p6b_prompt,
            notes="Non-numeric graph cycle path exercising CycleSafeBoundedATQR2 edge ingestion and ATQ_CYCLE_DETECTED_ABSTAIN.",
        ),
        WorkloadPrototype(
            proto_id="P7_B7_UNIDENTIFIABLE_NOISE",
            group="7_B7_Unidentifiable",
            phase="inference",
            title="B7 Unidentifiable Random Noise (Worst-Case Full Horizon)",
            source_suite="preregistered_suite_r1.build_blind_suite_r1",
            source_seed=42,
            source_category="B7_Unidentifiable_And_Adversarial",
            source_index=0,
            rule_tag=p7_tag,
            model_mode="D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=500_000,
            eval_budget_channel_a=1800,
            is_budget_clipped=True,
            pre_a02_guard_tagged=True,
            expected_output=p7_target,
            prompt=p7_prompt,
            notes="[PRE-A02-GUARD] Excluded from R2 summary agg in audit; VOC intercepts binary macros (dr2=-0.170), runs exhaustive search to cap; Channel A uses Regime-A cap=1800 evals.",
        ),
        WorkloadPrototype(
            proto_id="L1_LEARN_WAKE_SLEEP",
            group="8_Learning_Phase",
            phase="learning",
            title="Wake-Sleep Library Training (10 Tasks + Plotkin Anti-Unify)",
            source_suite="preregistered_suite_r1.build_wake_tasks_r1",
            source_seed=2026,
            source_category="Wake_Training_10Tasks",
            source_index=None,
            rule_tag="wake_sleep_max4",
            model_mode="A_MITM_NoLib -> Sleep_Compress",
            max_output_bytes=64,
            cpu_budget_ms=None,
            wall_budget_ms=None,
            eval_budget_timed=1800,
            eval_budget_channel_a=1800,
            is_budget_clipped=False,
            pre_a02_guard_tagged=False,
            expected_output="3_macros:LIB_0,LIB_1,LIB_2",
            prompt=None,
            notes="10 pure-elementary Wake syntheses + iterative Plotkin anti-unification + greedy MDL rewriting + bytecode compile.",
        ),
        WorkloadPrototype(
            proto_id="L2_LEARN_VAL_CALIB",
            group="8_Learning_Phase",
            phase="learning",
            title="Counterfactual Validation Calibration (15 Val Eps x2)",
            source_suite="preregistered_suite_r1.build_validation_tasks_r1",
            source_seed=9001,
            source_category="Validation_Calibration_15Eps",
            source_index=None,
            rule_tag="counterfactual_calib_15",
            model_mode="A_MITM_NoLib + D_BayesMDL_Stratified_VOI",
            max_output_bytes=64,
            cpu_budget_ms=12.0,
            wall_budget_ms=28.0,
            eval_budget_timed=1800,
            eval_budget_channel_a=1800,
            is_budget_clipped=False,
            pre_a02_guard_tagged=True,
            expected_output="calibrated_posteriors_3_macros",
            prompt=None,
            notes="Runs 15 Model-A baselines + 15 Model-D episodes + exchangeable Empirical Bayes Beta-Bernoulli posterior update.",
        ),
    ]
    return prototypes


def save_prototype_matrix(out_path: Optional[Path] = None) -> Path:
    """Serialize frozen prototype matrix metadata (with SHA256 of prompts) to JSON."""
    protos = build_frozen_prototype_matrix()
    target = out_path or (OUT_ROOT / "data" / "prototype_matrix.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    for p in protos:
        d = asdict(p)
        if p.prompt is not None:
            raw = p.prompt.encode("utf-8")
            d["prompt_bytes"] = len(raw)
            d["prompt_chars"] = len(p.prompt)
            d["prompt_sha256"] = hashlib.sha256(raw).hexdigest()
            d["prompt_preview"] = p.prompt[:160] + ("..." if len(p.prompt) > 160 else "")
        else:
            d["prompt_bytes"] = 0
            d["prompt_chars"] = 0
            d["prompt_sha256"] = None
            d["prompt_preview"] = None
        del d["prompt"]
        rows.append(d)
    payload = {
        "schema_version": "omega_a05_prototype_matrix_v1",
        "locked_baseline_commit": "ce279d2560811275d3dceede29020d95a53fccff",
        "target_architecture": "OmegaLPMR2 (rounds/gen21-r2/src/omega_lpm_r2.py)",
        "calibrated_checkpoint": "rounds/gen21-r2/checkpoints/omega_lpm_r2_calibrated_library.json",
        "total_prototypes": len(rows),
        "inference_prototypes": sum(1 for r in rows if r["phase"] == "inference"),
        "learning_prototypes": sum(1 for r in rows if r["phase"] == "learning"),
        "prototypes": rows,
    }
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    staged, vinfo = ensure_staged_gen21_r2(verify=True)
    out = save_prototype_matrix()
    print(f"Verified {vinfo['checked']} files in {staged}; saved prototype matrix to {out}")
