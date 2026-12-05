#!/usr/bin/env python3
"""PROJECT OMEGA-H | H00-ORACLE-02 Minimal Deterministic Oracle Adapter.

Non-invasive adapter around unmodified `rounds/gen21-r2/src/omega_lpm_r2.py` and
`rounds/gen21-r2/src/resource_guard_r2.py` enforcing an explicit three-mode boundary:

1. `RAW_ORACLE`
   Unmodified upstream Python Oracle (`OmegaLPMR2`) invoked verbatim.
2. `E1_DETERMINISTIC_ORACLE`
   Fixed logical-budget verification Oracle: disables wall/CPU time cutoffs, fixes
   Depth-3 binary macro width `fixed_depth3_bin_cap in {8, 12, 16}`, optionally
   canonicalizes Sleep `Set[KNode]` template iteration order, and attaches explicit
   `semantic_diff_flags` so E1 deviations are NEVER disguised as unmodified Raw Oracle.
3. `E2_REALTIME_BUDGET_MODE`
   Unmodified `OmegaLPMR2` under active CPU/wall/output budgets with independent
   caller-side nanosecond accounting (never masking `<ABSTAIN>` overruns) and
   behavioral compliance validation.

Governance invariants:
- Strictly read-only toward `rounds/gen21-r2/src/` (hard SHA256 lock; exit code 2 on mismatch).
- Candidate verification tool only; does NOT alter H01 HOLD, G5 HOLD, or UNMEASURED status.
"""

from __future__ import annotations

import argparse
import dataclasses
import gc
import hashlib
import importlib.util
import json
import math
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------------------
# 1. Locked Baseline Anchors (EQ0 Hard Lock)
# ---------------------------------------------------------------------------

ADAPTER_VERSION = "h00_oracle02_adapter_v0.1_candidate"
ABS_VAL_LIMIT = 100_000_000
MDL_SOLVE_THRESHOLD_BITS = 4.5
SPAN_SOLVE_THRESHOLD_BITS = 6.0
BANK_IMPROVE_EPS = 1e-9

LOCKED_BASELINES: Dict[str, Dict[str, str]] = {
    "omega_lpm_r2.py": {
        "relpath": "rounds/gen21-r2/src/omega_lpm_r2.py",
        "sha256": "3aee2c725da18ee15fd92df1d23eba7ce5e85aac7b54d8a3778b320b7145e193",
    },
    "resource_guard_r2.py": {
        "relpath": "rounds/gen21-r2/src/resource_guard_r2.py",
        "sha256": "9c3a2a1ade020cb272034465e5cb9f8ad6e10820aa8dfa68bd37aea72162e304",
    },
    "omega_lpm_r2_calibrated_library.json": {
        "relpath": "rounds/gen21-r2/checkpoints/omega_lpm_r2_calibrated_library.json",
        "sha256": "bc22081413f29614393945c4f59dd8e719391f3c725a4e6499950e17fe58e53f",
    },
}

# Maps fixed_depth3_bin_cap -> synthetic remaining_effective_ms() matching
# omega_lpm_r2.py:L1219-L1220 (`16 if rem_ms >= 5.5 else (12 if rem_ms >= 2.5 else 8)`).
DEPTH3_BCAP_TO_SYNTHETIC_REM_MS: Dict[int, float] = {
    16: float("inf"),
    12: 3.0,
    8: 1.0,
}


class OracleBaselineBlockedError(RuntimeError):
    """Fail-closed error (exit code 2) when locked Oracle sources are missing or altered."""

    exit_code: int = 2


class OracleExecutionMode(str, Enum):
    RAW_ORACLE = "RAW_ORACLE"
    E1_DETERMINISTIC_ORACLE = "E1_DETERMINISTIC_ORACLE"
    E2_REALTIME_BUDGET_MODE = "E2_REALTIME_BUDGET_MODE"


class OmegaOutcomeKind(str, Enum):
    SOLVED = "SOLVED"
    ABSTAIN = "ABSTAIN"
    ERROR = "ERROR"


class OmegaRefusalCode(str, Enum):
    NONE = "NONE"
    ABSTAIN_AMBIGUOUS_SEPARATOR = "ABSTAIN_AMBIGUOUS_SEPARATOR"
    ABSTAIN_NO_MDL_WINNER = "ABSTAIN_NO_MDL_WINNER"
    ABSTAIN_LOW_MDL_GAIN = "ABSTAIN_LOW_MDL_GAIN"
    ABSTAIN_AMBIGUOUS_ASTS = "ABSTAIN_AMBIGUOUS_ASTS"
    ABSTAIN_BUDGET_OR_NO_MATCH = "ABSTAIN_BUDGET_OR_NO_MATCH"
    ABSTAIN_E2E_CPU_BUDGET_EXCEEDED = "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED"
    ABSTAIN_E2E_WALL_BUDGET_EXCEEDED = "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED"
    ATQ_AMBIGUOUS_CONTRADICTION = "ATQ_AMBIGUOUS_CONTRADICTION"
    ATQ_CYCLE_DETECTED_ABSTAIN = "ATQ_CYCLE_DETECTED_ABSTAIN"
    ABSTAIN_UNKNOWN_CHANNEL = "ABSTAIN_UNKNOWN_CHANNEL"


class OmegaTerminationReason(str, Enum):
    """Aligned verbatim with A02 v1.1 (`resource_meter_r3.py`) & A06 IC01."""

    NORMAL = "NORMAL"
    COOPERATIVE_BUDGET_ABSTAIN = "COOPERATIVE_BUDGET_ABSTAIN"
    WATCHDOG_CPU_LIMIT = "WATCHDOG_CPU_LIMIT"
    WATCHDOG_WALL_LIMIT = "WATCHDOG_WALL_LIMIT"
    MEMORY_LIMIT = "MEMORY_LIMIT"
    RUNTIME_EXCEPTION = "RUNTIME_EXCEPTION"
    SIGNAL_TERMINATED = "SIGNAL_TERMINATED"


# ---------------------------------------------------------------------------
# 2. Pure Reference Kernel Primitives (Tier 1 Unconditional Semantics)
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def ref_euclidean_mod(a: int, p: int) -> Optional[int]:
    """Exact Python floor-mod semantics (`0 <= r < p` for `p > 1`), matching `omega_lpm_r2.py:L509`."""
    if p <= 1:
        return None
    r = a % p
    if r < 0:
        r += p
    return r


def ref_eval_binary_int(op: str, a: int, b: int, abs_limit: int = ABS_VAL_LIMIT) -> Optional[int]:
    """Exact Tier-1 scalar binary operator semantics matching `eval_knode_single`
    (`omega_lpm_r2.py:L492-L512`).

    Note: `omega_lpm_r2.py` supports 6 binary ops in `eval_knode_single`
    (`add`, `sub`, `mul`, `max`, `xor`, `mod`), whereas `_eval_binary_on_sigs`
    (`L767-L780`) and `compile_macro_sig_fn` (`L573-L586`) support only the 5 non-`mod`
    ops and return `None` for `mod` (which is synthesized solely via MITM `mod_banks[p]`).
    """
    if op == "add":
        res = a + b
    elif op == "sub":
        res = a - b
    elif op == "mul":
        res = a * b
    elif op == "max":
        res = a if a >= b else b
    elif op == "xor":
        if a < 0 or b < 0:
            return None
        res = a ^ b
    elif op == "mod":
        res_opt = ref_euclidean_mod(a, b)
        if res_opt is None:
            return None
        res = res_opt
    else:
        raise ValueError(f"Unsupported binary op: {op!r}")

    if abs(res) > abs_limit:
        return None
    return res


def ref_enforce_output_byte_budget(
    raw_bytes: bytes,
    max_output_bytes: int,
    eos_byte: Optional[int] = 10,
    utf8_safe: bool = True,
) -> Tuple[bytes, bool, bool]:
    """Independent reference implementation of `resource_guard_r2.py:L66-L97`."""
    if type(max_output_bytes) is not int or max_output_bytes < 0:
        raise ValueError(f"max_output_bytes must be non-negative int, got {max_output_bytes!r}")
    if max_output_bytes == 0 or not raw_bytes:
        return b"", False, (len(raw_bytes) > 0 and max_output_bytes == 0)

    eos_reached = False
    data = raw_bytes
    if eos_byte is not None:
        idx = data.find(bytes([eos_byte]))
        if idx != -1:
            data = data[: idx + 1]
            eos_reached = True

    if len(data) <= max_output_bytes:
        return data, eos_reached, False

    cut = data[:max_output_bytes]
    if utf8_safe:
        while cut:
            try:
                cut.decode("utf-8")
                break
            except UnicodeDecodeError:
                cut = cut[:-1]
    eos_after = (eos_byte is not None and len(cut) > 0 and cut[-1] == eos_byte)
    return cut, eos_after, True


def classify_channel(
    output: str,
    channel: str,
    budget_exceeded: bool,
) -> Tuple[OmegaOutcomeKind, OmegaRefusalCode, OmegaTerminationReason]:
    """Map raw R2 `(output, channel, budget_exceeded)` to structured contract enums."""
    if output != "<ABSTAIN>":
        return OmegaOutcomeKind.SOLVED, OmegaRefusalCode.NONE, OmegaTerminationReason.NORMAL

    refusal_map = {
        "ABSTAIN_AMBIGUOUS_SEPARATOR": OmegaRefusalCode.ABSTAIN_AMBIGUOUS_SEPARATOR,
        "ABSTAIN_NO_MDL_WINNER": OmegaRefusalCode.ABSTAIN_NO_MDL_WINNER,
        "ABSTAIN_LOW_MDL_GAIN": OmegaRefusalCode.ABSTAIN_LOW_MDL_GAIN,
        "ABSTAIN_AMBIGUOUS_ASTS": OmegaRefusalCode.ABSTAIN_AMBIGUOUS_ASTS,
        "ABSTAIN_BUDGET_OR_NO_MATCH": OmegaRefusalCode.ABSTAIN_BUDGET_OR_NO_MATCH,
        "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED": OmegaRefusalCode.ABSTAIN_E2E_CPU_BUDGET_EXCEEDED,
        "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED": OmegaRefusalCode.ABSTAIN_E2E_WALL_BUDGET_EXCEEDED,
        "ATQ_AMBIGUOUS_CONTRADICTION": OmegaRefusalCode.ATQ_AMBIGUOUS_CONTRADICTION,
        "ATQ_CYCLE_DETECTED_ABSTAIN": OmegaRefusalCode.ATQ_CYCLE_DETECTED_ABSTAIN,
    }
    refusal = refusal_map.get(channel, OmegaRefusalCode.ABSTAIN_UNKNOWN_CHANNEL)
    if budget_exceeded or refusal in (
        OmegaRefusalCode.ABSTAIN_E2E_CPU_BUDGET_EXCEEDED,
        OmegaRefusalCode.ABSTAIN_E2E_WALL_BUDGET_EXCEEDED,
    ):
        term = OmegaTerminationReason.COOPERATIVE_BUDGET_ABSTAIN
    else:
        term = OmegaTerminationReason.NORMAL
    return OmegaOutcomeKind.ABSTAIN, refusal, term


# ---------------------------------------------------------------------------
# 3. Deterministic Logical-Budget Clock (E1 Mode Only)
# ---------------------------------------------------------------------------

class LogicalBudgetClock:
    """Drop-in deterministic clock for E1 mode (`max_cpu_ms=None, max_wall_ms=None`).

    Implements the exact public interface of `EndToEndBudgetController`
    (`resource_guard_r2.py:L250-L319`) with ZERO wall/CPU-dependent control flow:
    - `ok(...)` ALWAYS returns `True`.
    - `hard_exceeded()` ALWAYS returns `None`.
    - `remaining_effective_ms()` returns a constant determined solely by
      `fixed_depth3_bin_cap in {8, 12, 16}`, making `omega_lpm_r2.py:L1219-L1220`
      completely deterministic and hardware-independent.
    - Diagnostic CPU/wall timing is measured for telemetry only and NEVER read by control logic.
    """

    def __init__(self, fixed_depth3_bin_cap: int = 16) -> None:
        if fixed_depth3_bin_cap not in DEPTH3_BCAP_TO_SYNTHETIC_REM_MS:
            raise ValueError(
                f"fixed_depth3_bin_cap must be one of {sorted(DEPTH3_BCAP_TO_SYNTHETIC_REM_MS)}, "
                f"got {fixed_depth3_bin_cap!r}"
            )
        self.fixed_depth3_bin_cap: int = fixed_depth3_bin_cap
        self._synthetic_rem_ms: float = DEPTH3_BCAP_TO_SYNTHETIC_REM_MS[fixed_depth3_bin_cap]
        self.max_cpu_ms: Optional[float] = None
        self.max_wall_ms: Optional[float] = None
        self.hard_cpu_ns: Optional[int] = None
        self.hard_wall_ns: Optional[int] = None
        self.soft_cpu_ns: Optional[int] = None
        self.soft_wall_ns: Optional[int] = None
        self.t_cpu0_ns: int = time.process_time_ns()
        self.t_wall0_ns: int = time.perf_counter_ns()
        self.exceeded_reason: Optional[str] = None
        self.trip_stage: Optional[str] = None
        self.check_calls: int = 0
        self.remaining_queries: int = 0

    def elapsed_cpu_ns(self) -> int:
        return time.process_time_ns() - self.t_cpu0_ns

    def elapsed_wall_ns(self) -> int:
        return time.perf_counter_ns() - self.t_wall0_ns

    def elapsed_cpu_ms(self) -> float:
        return self.elapsed_cpu_ns() / 1_000_000.0

    def elapsed_wall_ms(self) -> float:
        return self.elapsed_wall_ns() / 1_000_000.0

    def remaining_cpu_ms(self) -> float:
        return self._synthetic_rem_ms

    def remaining_wall_ms(self) -> float:
        return self._synthetic_rem_ms

    def remaining_effective_ms(self) -> float:
        self.remaining_queries += 1
        return self._synthetic_rem_ms

    def ok(self, stage: str = "step", force: bool = False) -> bool:
        self.check_calls += 1
        return True

    def hard_exceeded(self) -> Optional[str]:
        return None


# ---------------------------------------------------------------------------
# 4. Structured Result & First-Divergence Records
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AdapterEpisodeResult:
    """Normalized episode output preserving strict separation between RAW, E1, and E2."""

    oracle_mode: str
    is_raw_oracle_unmodified: bool
    semantic_diff_flags: Tuple[str, ...]
    fixed_depth3_bin_cap: Optional[int]
    max_synth_evals: int
    engine_mode: str
    online_feedback: bool

    # Canonical functional outputs
    output: str
    bytes_len: int
    eos: bool
    truncated: bool
    channel: str
    outcome_kind: str
    refusal_code: str
    termination_reason: str
    confidence: float
    mdl_gain_bits: float
    winning_ast_size: Optional[int]
    used_macros: Tuple[str, ...]
    budget_exceeded: bool
    trip_stage: Optional[str]

    # Deterministic logical counters (from SynthStatsR2)
    synth_evals: int
    synth_prim_ops: int
    synth_dedup_hits: int
    synth_mitm_hits: int
    synth_voc_evals: int
    synth_bank_size: int
    synth_elem_bank_size: int
    synth_stage_solved: int

    # Diagnostic / external timing (integer ns)
    ext_cpu_ns: int
    ext_wall_ns: int
    internal_e2e_cpu_ms: float
    internal_e2e_wall_ms: float

    # E2 budget audit fields (None/False outside E2)
    budget_cpu_ms: Optional[float] = None
    budget_wall_ms: Optional[float] = None
    budget_output_bytes: int = 64
    strict_cpu_overrun: bool = False
    tolerance_cpu_overrun: bool = False
    cpu_overrun_ns: int = 0
    strict_wall_overrun: bool = False
    tolerance_wall_overrun: bool = False
    wall_overrun_ns: int = 0
    output_byte_overrun: bool = False
    e2_behavioral_compliant: Optional[bool] = None
    e2_compliance_notes: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass(frozen=True)
class FirstDivergenceRecord:
    """EQ5 machine-readable first-divergence diagnostic between two episode runs."""

    equivalent: bool
    tier: str
    lhs_mode: str
    rhs_mode: str
    first_divergent_field: Optional[str]
    lhs_value: Any
    rhs_value: Any
    all_divergent_fields: Tuple[str, ...]
    lhs_semantic_diff_flags: Tuple[str, ...]
    rhs_semantic_diff_flags: Tuple[str, ...]
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


def compare_episode_results(
    lhs: AdapterEpisodeResult,
    rhs: AdapterEpisodeResult,
    tier: str = "TIER2_FIXED_LOGICAL_BUDGET_E1",
    check_counters: bool = True,
) -> FirstDivergenceRecord:
    """Compare two episode outputs in canonical priority order, reporting first divergence."""
    fields_to_check: List[str] = [
        "output",
        "bytes_len",
        "eos",
        "truncated",
        "outcome_kind",
        "refusal_code",
        "channel",
        "mdl_gain_bits",
        "confidence",
        "winning_ast_size",
        "used_macros",
        "budget_exceeded",
    ]
    if check_counters:
        fields_to_check.extend([
            "synth_stage_solved",
            "synth_evals",
            "synth_prim_ops",
            "synth_dedup_hits",
            "synth_mitm_hits",
            "synth_voc_evals",
            "synth_bank_size",
            "synth_elem_bank_size",
        ])

    diverged: List[str] = []
    first_field: Optional[str] = None
    first_lhs: Any = None
    first_rhs: Any = None
    for fld in fields_to_check:
        lv = getattr(lhs, fld)
        rv = getattr(rhs, fld)
        if lv != rv:
            diverged.append(fld)
            if first_field is None:
                first_field = fld
                first_lhs = lv
                first_rhs = rv

    return FirstDivergenceRecord(
        equivalent=(len(diverged) == 0),
        tier=tier,
        lhs_mode=lhs.oracle_mode,
        rhs_mode=rhs.oracle_mode,
        first_divergent_field=first_field,
        lhs_value=first_lhs,
        rhs_value=first_rhs,
        all_divergent_fields=tuple(diverged),
        lhs_semantic_diff_flags=lhs.semantic_diff_flags,
        rhs_semantic_diff_flags=rhs.semantic_diff_flags,
    )


# ---------------------------------------------------------------------------
# 5. Read-Only Loader & Hard SHA256 Baseline Lock
# ---------------------------------------------------------------------------

def default_repo_root() -> Path:
    # File resides at <repo>/hardware/h00-03-r3-v2/oracle02/src/deterministic_oracle_adapter.py
    return Path(__file__).resolve().parents[4]


def verify_locked_baselines(
    repo_root: Optional[Path] = None,
    require_calibrated_library: bool = False,
) -> Dict[str, Dict[str, str]]:
    """Verify EQ0 SHA256 lock on unmodified upstream R2 sources. Fails closed (exit code 2)."""
    root = (repo_root or default_repo_root()).resolve()
    verified: Dict[str, Dict[str, str]] = {}
    for key, spec in LOCKED_BASELINES.items():
        if key == "omega_lpm_r2_calibrated_library.json" and not require_calibrated_library:
            p = root / spec["relpath"]
            if not p.exists():
                continue
        p = root / spec["relpath"]
        if not p.is_file():
            raise OracleBaselineBlockedError(
                f"EQ0 BLOCKED: locked baseline file missing: {p}"
            )
        actual = sha256_file(p)
        expected = spec["sha256"]
        if actual != expected:
            raise OracleBaselineBlockedError(
                f"EQ0 BLOCKED: SHA256 mismatch for {spec['relpath']}: "
                f"expected={expected}, actual={actual}"
            )
        verified[key] = {
            "path": str(p),
            "relpath": spec["relpath"],
            "sha256": actual,
            "status": "LOCKED_OK",
        }
    return verified


def load_unmodified_r2_modules(
    repo_root: Optional[Path] = None,
    require_calibrated_library: bool = False,
) -> Tuple[ModuleType, ModuleType, Dict[str, Dict[str, str]]]:
    """Load unmodified `resource_guard_r2` and `omega_lpm_r2` after EQ0 SHA256 verification."""
    root = (repo_root or default_repo_root()).resolve()
    verified = verify_locked_baselines(root, require_calibrated_library=require_calibrated_library)
    src_dir = str((root / "rounds" / "gen21-r2" / "src").resolve())
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)

    def _import_from_path(mod_name: str, file_path: Path) -> ModuleType:
        if mod_name in sys.modules:
            existing = sys.modules[mod_name]
            existing_file = getattr(existing, "__file__", None)
            if existing_file and Path(existing_file).resolve() == file_path.resolve():
                return existing
        spec = importlib.util.spec_from_file_location(mod_name, str(file_path))
        if spec is None or spec.loader is None:
            raise OracleBaselineBlockedError(f"EQ0 BLOCKED: failed to load spec for {file_path}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
        return mod

    rg_mod = _import_from_path(
        "resource_guard_r2", root / LOCKED_BASELINES["resource_guard_r2.py"]["relpath"]
    )
    r2_mod = _import_from_path(
        "omega_lpm_r2", root / LOCKED_BASELINES["omega_lpm_r2.py"]["relpath"]
    )
    return r2_mod, rg_mod, verified


# ---------------------------------------------------------------------------
# 6. Unified Three-Mode Adapter
# ---------------------------------------------------------------------------

class DeterministicOracleAdapter:
    """Read-only adapter exposing RAW_ORACLE, E1_DETERMINISTIC_ORACLE, and E2_REALTIME_BUDGET_MODE."""

    def __init__(
        self,
        repo_root: Optional[Path] = None,
        require_calibrated_library: bool = False,
    ) -> None:
        self.repo_root = (repo_root or default_repo_root()).resolve()
        self.r2, self.rg, self.verified_baselines = load_unmodified_r2_modules(
            self.repo_root,
            require_calibrated_library=require_calibrated_library,
        )

    def create_engine(
        self,
        *,
        max_synth_evals: int = 1800,
        max_e2e_cpu_ms: Optional[float] = None,
        max_e2e_wall_ms: Optional[float] = None,
        macros: Optional[Dict[str, Any]] = None,
        allow_binary_macros: bool = True,
        use_mitm: bool = True,
        mode: str = "D_BayesMDL_Stratified_VOI",
        online_feedback: bool = False,
    ) -> Any:
        return self.r2.OmegaLPMR2(
            max_synth_evals=max_synth_evals,
            max_e2e_cpu_ms=max_e2e_cpu_ms,
            max_e2e_wall_ms=max_e2e_wall_ms,
            macros=macros,
            allow_binary_macros=allow_binary_macros,
            use_mitm=use_mitm,
            mode=mode,
            online_feedback=online_feedback,
        )

    def load_calibrated_library_engine(
        self,
        checkpoint_path: Optional[Path] = None,
        **kwargs: Any,
    ) -> Any:
        p = checkpoint_path or (
            self.repo_root / LOCKED_BASELINES["omega_lpm_r2_calibrated_library.json"]["relpath"]
        )
        if checkpoint_path is None:
            verify_locked_baselines(self.repo_root, require_calibrated_library=True)
        return self.r2.OmegaLPMR2.load_library_checkpoint(p, **kwargs)

    # ---- Mode 1: Unmodified RAW_ORACLE ------------------------------------

    def solve_raw_oracle(
        self,
        engine: Any,
        full_prompt: str,
        *,
        max_output_bytes: int = 64,
        max_cpu_ms_override: Optional[float] = None,
        max_wall_ms_override: Optional[float] = None,
    ) -> AdapterEpisodeResult:
        """Invoke unmodified `OmegaLPMR2.solve_episode(...)` verbatim."""
        t_cpu0 = time.process_time_ns()
        t_wall0 = time.perf_counter_ns()
        res = engine.solve_episode(
            full_prompt,
            max_output_bytes=max_output_bytes,
            guard=None,
            max_cpu_ms_override=max_cpu_ms_override,
            max_wall_ms_override=max_wall_ms_override,
        )
        ext_cpu_ns = time.process_time_ns() - t_cpu0
        ext_wall_ns = time.perf_counter_ns() - t_wall0
        st = engine.last_synth_stats
        return self._pack_result(
            oracle_mode=OracleExecutionMode.RAW_ORACLE,
            is_raw_unmodified=True,
            semantic_diff_flags=(),
            fixed_depth3_bin_cap=None,
            engine=engine,
            res=res,
            st=st,
            ext_cpu_ns=ext_cpu_ns,
            ext_wall_ns=ext_wall_ns,
            budget_cpu_ms=max_cpu_ms_override if max_cpu_ms_override is not None else engine.max_e2e_cpu_ms,
            budget_wall_ms=max_wall_ms_override if max_wall_ms_override is not None else engine.max_e2e_wall_ms,
            budget_output_bytes=max_output_bytes,
        )

    # ---- Mode 2: E1_DETERMINISTIC_ORACLE ----------------------------------

    def solve_e1_deterministic(
        self,
        engine: Any,
        full_prompt: str,
        *,
        max_output_bytes: int = 64,
        fixed_depth3_bin_cap: int = 16,
        disable_gc_like_raw: bool = False,
    ) -> AdapterEpisodeResult:
        """Execute unmodified R2 subcomponents under deterministic `LogicalBudgetClock`.

        Does NOT modify any upstream Python file. Every deviation from time-bounded
        `RAW_ORACLE` is surfaced explicitly in `semantic_diff_flags`.
        """
        clock = LogicalBudgetClock(fixed_depth3_bin_cap=fixed_depth3_bin_cap)
        diff_flags: List[str] = [
            "E1_TIME_CUTOFF_DISABLED",
            f"E1_FIXED_DEPTH3_BIN_CAP_{fixed_depth3_bin_cap}",
        ]
        if not disable_gc_like_raw:
            diff_flags.append("E1_GC_PRESERVED_NON_SEMANTIC")
        if engine.online_feedback:
            diff_flags.append("STATEFUL_ONLINE_FEEDBACK_ENABLED")

        t_cpu0 = time.process_time_ns()
        t_wall0 = time.perf_counter_ns()
        engine.last_synth_stats = self.r2.SynthStatsR2()

        was_gc = gc.isenabled()
        if disable_gc_like_raw and was_gc:
            gc.disable()
        try:
            res = self._run_unmodified_episode_pipeline_with_clock(
                engine=engine,
                full_prompt=full_prompt,
                max_output_bytes=max_output_bytes,
                clock=clock,
            )
        finally:
            if disable_gc_like_raw and was_gc:
                gc.enable()

        ext_cpu_ns = time.process_time_ns() - t_cpu0
        ext_wall_ns = time.perf_counter_ns() - t_wall0
        if clock.remaining_queries > 0:
            diff_flags.append(f"E1_DEPTH3_BCAP_BRANCH_TAKEN(queries={clock.remaining_queries})")

        return self._pack_result(
            oracle_mode=OracleExecutionMode.E1_DETERMINISTIC_ORACLE,
            is_raw_unmodified=False,
            semantic_diff_flags=tuple(diff_flags),
            fixed_depth3_bin_cap=fixed_depth3_bin_cap,
            engine=engine,
            res=res,
            st=engine.last_synth_stats,
            ext_cpu_ns=ext_cpu_ns,
            ext_wall_ns=ext_wall_ns,
            budget_cpu_ms=None,
            budget_wall_ms=None,
            budget_output_bytes=max_output_bytes,
        )

    def _run_unmodified_episode_pipeline_with_clock(
        self,
        *,
        engine: Any,
        full_prompt: str,
        max_output_bytes: int,
        clock: LogicalBudgetClock,
    ) -> Dict[str, Any]:
        """Exact mirror of `OmegaLPMR2.solve_episode` (`omega_lpm_r2.py:L1739-L1855`)
        using unmodified R2 functions/classes with an injected `LogicalBudgetClock`.
        """
        r2 = self.r2
        rg = self.rg

        demos, query, rec_sep, parse_status = r2.parse_fewshot_mdl_r2(full_prompt, clock=clock)
        if parse_status == "BUDGET_EXCEEDED" or not clock.ok("post_parse", force=True):
            return {
                "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                "channel": clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED",
                "confidence": 0.0, "mdl_gain_bits": 0.0,
                "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4),
                "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
                "budget_exceeded": True,
                "trip_stage": clock.trip_stage or "parse",
            }
        if parse_status == "AMBIGUOUS_SEPARATOR":
            return {
                "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                "channel": "ABSTAIN_AMBIGUOUS_SEPARATOR", "confidence": 0.0, "mdl_gain_bits": 0.0,
                "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4),
                "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
                "budget_exceeded": False,
            }

        candidates: List[Tuple[float, bytes, str, float, int, Tuple[str, ...]]] = []

        if len(demos) >= 2 and clock.ok("pre_span", force=True):
            prog, gain = r2.SpanProgramInducerR2.induce(demos, clock=clock)
            if prog is not None and clock.ok("pre_span_exec", force=True):
                ans = prog.execute(query, clock=clock)
                if ans is not None:
                    candidates.append((
                        gain,
                        (ans + "\n").encode("utf-8"),
                        f"SPAN_PROG(sep={rec_sep!r})",
                        r2._mdl_to_confidence(gain, 6.0),
                        len(prog.ops),
                        (),
                    ))

        numeric_episode = False
        if len(demos) >= 1 and clock.ok("pre_num_extract", force=True):
            parsed_in: List[Tuple[int, ...]] = []
            parsed_out: List[int] = []
            ok_num = True
            for dpr, dans in demos:
                if not clock.ok("num_extract_demo"):
                    ok_num = False
                    break
                if len(dpr) > 512 or len(dans) > 256:
                    ok_num = False
                    break
                in_n = [int(x) for x in r2._INT_RE.findall(dpr)]
                out_n = [int(x) for x in r2._INT_RE.findall(dans)]
                if len(in_n) >= 1 and len(out_n) == 1:
                    parsed_in.append(tuple(in_n))
                    parsed_out.append(out_n[0])
                else:
                    ok_num = False
                    break
            q_n = tuple(int(x) for x in r2._INT_RE.findall(query)) if (ok_num and len(query) <= 512) else ()
            if ok_num and len(parsed_in) == len(demos) and len(q_n) >= 1 and all(len(p) == len(q_n) for p in parsed_in):
                numeric_episode = True
                synth = r2.CompositionalSynthesizerR2(
                    macros=engine.library.macros,
                    compiled_macros=engine.compiled_macros,
                    max_evals=engine.max_synth_evals,
                    use_mitm=engine.use_mitm,
                    mode=engine.mode,
                    online_feedback=engine.online_feedback,
                )
                pred, ast, gain_a, _st, st_obj = synth.synthesize(
                    list(zip(parsed_in, parsed_out)), q_n, clock=clock, guard=None
                )
                engine.last_synth_stats = st_obj
                if pred is not None and ast is not None and clock.hard_exceeded() is None and not st_obj.budget_exceeded:
                    used_macs = tuple(sorted(ast.collect_ops() & set(engine.library.macros.keys())))
                    candidates.append((
                        gain_a,
                        f"{pred}\n".encode("utf-8"),
                        f"OE_R2({ast.pretty()})",
                        r2._mdl_to_confidence(gain_a, 4.5),
                        ast.size(),
                        used_macs,
                    ))

        if not numeric_episode and not candidates and clock.ok("pre_atq", force=True):
            raw_g, g_st = engine.atq.rollout_with_cycle_guard(full_prompt.encode("utf-8"), clock=clock)
            if g_st in ("ATQ_AMBIGUOUS_CONTRADICTION", "ATQ_CYCLE_DETECTED_ABSTAIN"):
                return {
                    "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                    "channel": g_st, "confidence": 0.0, "mdl_gain_bits": 0.0,
                    "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4),
                    "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
                    "budget_exceeded": clock.hard_exceeded() is not None,
                }
            if raw_g is not None:
                candidates.append((12.0, raw_g, g_st, r2._mdl_to_confidence(12.0, 4.5), 1, ()))

        hard_reason = clock.hard_exceeded()
        if hard_reason is not None or engine.last_synth_stats.budget_exceeded or clock.exceeded_reason is not None:
            return {
                "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                "channel": hard_reason or clock.exceeded_reason or "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED",
                "confidence": 0.0, "mdl_gain_bits": 0.0,
                "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4),
                "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
                "budget_exceeded": True,
                "trip_stage": clock.trip_stage or "synth_or_post",
            }

        if not candidates:
            return {
                "output": "<ABSTAIN>", "bytes_len": 0, "eos": False, "truncated": False,
                "channel": "ABSTAIN_NO_MDL_WINNER", "confidence": 0.0, "mdl_gain_bits": 0.0,
                "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4),
                "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
                "budget_exceeded": False,
            }

        candidates.sort(key=lambda t: -t[0])
        best_gain, raw_out, ch_tag, conf, win_sz, used_macs = candidates[0]
        bounded, eos_ok, trunc = rg.enforce_output_byte_budget(
            raw_out, max_output_bytes=max_output_bytes, eos_byte=10
        )
        return {
            "output": bounded.decode("utf-8", errors="replace"),
            "bytes_len": len(bounded),
            "eos": eos_ok,
            "truncated": trunc,
            "channel": ch_tag,
            "confidence": round(conf, 4),
            "mdl_gain_bits": round(best_gain, 3),
            "winning_ast_size": win_sz,
            "used_macros": used_macs,
            "e2e_cpu_ms": round(clock.elapsed_cpu_ms(), 4),
            "e2e_wall_ms": round(clock.elapsed_wall_ms(), 4),
            "budget_exceeded": False,
        }

    def deterministic_sleep_compress(
        self,
        learner: Any,
        solved_asts: Sequence[Any],
        max_macros: int = 4,
    ) -> Tuple[List[Any], Tuple[str, ...]]:
        """Deterministic E1 Sleep-phase compression fixing `omega_lpm_r2.py:L616/L663`
        `Set[KNode]` `PYTHONHASHSEED` tie-break sensitivity.

        Mirrors `MultiParamLibraryLearnerR2.sleep_compress` (`omega_lpm_r2.py:L647-L701`)
        verbatim, with ONE explicit E1 change: sorting `cands` canonically by
        `(tmpl.size(), tmpl.op_count(), tmpl.pretty())` prior to greedy MDL selection.
        """
        r2 = self.r2
        corpus = [r2.canonicalize_comm(a) for a in solved_asts]
        admitted: List[Any] = []
        tie_detected = False

        for _step in range(max_macros):
            if not corpus:
                break
            base_bits = sum(ast.size() * learner.bits_per_node for ast in corpus)
            cands_set = learner._generate_candidate_templates(corpus)
            if not cands_set:
                break
            ordered_cands = sorted(cands_set, key=lambda nd: (nd.size(), nd.op_count(), nd.pretty()))

            best_gain = 0.0
            best_tmpl: Any = None
            best_arity = 1
            best_hits = 0
            best_rewritten: Optional[List[Any]] = None
            tmp_name = f"LIB_{len(learner.macros)}"

            for tmpl in ordered_cands:
                if any(m.body == tmpl for m in learner.macros.values()):
                    continue
                arity = len(tmpl.collect_params())
                if arity < 1 or arity > learner.max_arity:
                    continue
                rewritten: List[Any] = []
                total_hits = 0
                for ast in corpus:
                    r_ast, h = r2.rewrite_ast_with_macro(ast, tmp_name, tmpl, arity)
                    rewritten.append(r_ast)
                    total_hits += h
                if total_hits < 2:
                    continue
                delta_mdl = base_bits - (
                    sum(a.size() * learner.bits_per_node for a in rewritten)
                    + tmpl.size() * learner.bits_per_node
                )
                if delta_mdl > best_gain + 1e-9:
                    best_gain = delta_mdl
                    best_tmpl = tmpl
                    best_arity = arity
                    best_hits = total_hits
                    best_rewritten = rewritten
                elif best_tmpl is not None and abs(delta_mdl - best_gain) <= 1e-9:
                    tie_detected = True

            if best_tmpl is None or best_gain <= 0.0 or best_rewritten is None:
                break

            prim_ops = r2.count_total_prim_ops_in_ast(best_tmpl, learner.macros)
            sub = r2.LearnedSubroutine(
                name=tmp_name,
                arity=best_arity,
                body=best_tmpl,
                prior_bits=1.8 if best_arity == 1 else 2.2,
                compression_gain_bits=round(best_gain, 3),
                body_prim_ops=prim_ops,
                support_count=best_hits,
            )
            learner.macros[tmp_name] = sub
            admitted.append(sub)
            corpus = best_rewritten

        flags = ["E1_SLEEP_CANDIDATE_SORTED"]
        if tie_detected:
            flags.append("E1_SLEEP_EXACT_MDL_TIE_RESOLVED_CANONICALLY")
        return admitted, tuple(flags)

    # ---- Mode 3: E2_REALTIME_BUDGET_MODE ----------------------------------

    def solve_e2_realtime(
        self,
        engine: Any,
        full_prompt: str,
        *,
        max_cpu_ms: float,
        max_wall_ms: Optional[float] = None,
        max_output_bytes: int = 64,
        cpu_tolerance_ms: float = 0.20,
        wall_tolerance_ms: float = 0.50,
    ) -> AdapterEpisodeResult:
        """Invoke unmodified `OmegaLPMR2.solve_episode` under real-time CPU/wall/byte budgets
        with independent caller-side nanosecond accounting (never masking `<ABSTAIN>` overruns).
        """
        if max_cpu_ms <= 0.0:
            raise ValueError(f"max_cpu_ms must be > 0, got {max_cpu_ms!r}")
        if max_wall_ms is not None and max_wall_ms <= 0.0:
            raise ValueError(f"max_wall_ms must be > 0 or None, got {max_wall_ms!r}")

        t_cpu0 = time.process_time_ns()
        t_wall0 = time.perf_counter_ns()
        res = engine.solve_episode(
            full_prompt,
            max_output_bytes=max_output_bytes,
            guard=None,
            max_cpu_ms_override=max_cpu_ms,
            max_wall_ms_override=max_wall_ms,
        )
        ext_cpu_ns = time.process_time_ns() - t_cpu0
        ext_wall_ns = time.perf_counter_ns() - t_wall0

        budget_cpu_ns = int(round(max_cpu_ms * 1_000_000.0))
        tol_cpu_ns = int(round(cpu_tolerance_ms * 1_000_000.0))
        strict_cpu_overrun = ext_cpu_ns > budget_cpu_ns
        tolerance_cpu_overrun = ext_cpu_ns > (budget_cpu_ns + tol_cpu_ns)
        cpu_overrun_ns = max(0, ext_cpu_ns - budget_cpu_ns)

        strict_wall_overrun = False
        tolerance_wall_overrun = False
        wall_overrun_ns = 0
        if max_wall_ms is not None:
            budget_wall_ns = int(round(max_wall_ms * 1_000_000.0))
            tol_wall_ns = int(round(wall_tolerance_ms * 1_000_000.0))
            strict_wall_overrun = ext_wall_ns > budget_wall_ns
            tolerance_wall_overrun = ext_wall_ns > (budget_wall_ns + tol_wall_ns)
            wall_overrun_ns = max(0, ext_wall_ns - budget_wall_ns)

        out_str = str(res["output"])
        actual_out_bytes = 0 if out_str == "<ABSTAIN>" else len(out_str.encode("utf-8"))
        output_byte_overrun = actual_out_bytes > max_output_bytes

        # Tier-3 behavioral compliance checks (independent of exact search trajectory)
        notes: List[str] = []
        compliant = True
        if output_byte_overrun:
            compliant = False
            notes.append(f"FAIL_OUTPUT_BYTE_OVERRUN({actual_out_bytes}>{max_output_bytes})")
        if out_str != "<ABSTAIN>":
            if str(res["channel"]).startswith("OE_R2(") and float(res["mdl_gain_bits"]) < MDL_SOLVE_THRESHOLD_BITS:
                compliant = False
                notes.append(f"FAIL_LOW_MDL_WINNER({res['mdl_gain_bits']}<{MDL_SOLVE_THRESHOLD_BITS})")
            if str(res["channel"]).startswith("SPAN_PROG(") and float(res["mdl_gain_bits"]) < SPAN_SOLVE_THRESHOLD_BITS:
                compliant = False
                notes.append(f"FAIL_LOW_SPAN_MDL({res['mdl_gain_bits']}<{SPAN_SOLVE_THRESHOLD_BITS})")
            if bool(res.get("budget_exceeded", False)):
                compliant = False
                notes.append("FAIL_NON_ABSTAIN_DESPITE_BUDGET_EXCEEDED")
        else:
            if int(res["bytes_len"]) != 0:
                compliant = False
                notes.append(f"FAIL_ABSTAIN_NONZERO_BYTES_LEN({res['bytes_len']})")
        if tolerance_cpu_overrun:
            notes.append(f"OBS_TOLERANCE_CPU_OVERRUN_NS({cpu_overrun_ns})")
        if tolerance_wall_overrun:
            notes.append(f"OBS_TOLERANCE_WALL_OVERRUN_NS({wall_overrun_ns})")
        if not notes:
            notes.append("COMPLIANT_IN_PROCESS_BEHAVIORAL_ENVELOPE")

        return self._pack_result(
            oracle_mode=OracleExecutionMode.E2_REALTIME_BUDGET_MODE,
            is_raw_unmodified=True,
            semantic_diff_flags=("E2_ACTIVE_REALTIME_BUDGET_ENVELOPE",),
            fixed_depth3_bin_cap=None,
            engine=engine,
            res=res,
            st=engine.last_synth_stats,
            ext_cpu_ns=ext_cpu_ns,
            ext_wall_ns=ext_wall_ns,
            budget_cpu_ms=max_cpu_ms,
            budget_wall_ms=max_wall_ms,
            budget_output_bytes=max_output_bytes,
            strict_cpu_overrun=strict_cpu_overrun,
            tolerance_cpu_overrun=tolerance_cpu_overrun,
            cpu_overrun_ns=cpu_overrun_ns,
            strict_wall_overrun=strict_wall_overrun,
            tolerance_wall_overrun=tolerance_wall_overrun,
            wall_overrun_ns=wall_overrun_ns,
            output_byte_overrun=output_byte_overrun,
            e2_behavioral_compliant=compliant,
            e2_compliance_notes=tuple(notes),
        )

    def _pack_result(
        self,
        *,
        oracle_mode: OracleExecutionMode,
        is_raw_unmodified: bool,
        semantic_diff_flags: Tuple[str, ...],
        fixed_depth3_bin_cap: Optional[int],
        engine: Any,
        res: Dict[str, Any],
        st: Any,
        ext_cpu_ns: int,
        ext_wall_ns: int,
        budget_cpu_ms: Optional[float],
        budget_wall_ms: Optional[float],
        budget_output_bytes: int,
        strict_cpu_overrun: bool = False,
        tolerance_cpu_overrun: bool = False,
        cpu_overrun_ns: int = 0,
        strict_wall_overrun: bool = False,
        tolerance_wall_overrun: bool = False,
        wall_overrun_ns: int = 0,
        output_byte_overrun: bool = False,
        e2_behavioral_compliant: Optional[bool] = None,
        e2_compliance_notes: Tuple[str, ...] = (),
    ) -> AdapterEpisodeResult:
        out_str = str(res["output"])
        ch_str = str(res["channel"])
        b_exc = bool(res.get("budget_exceeded", False))
        outcome_kind, refusal_code, term_reason = classify_channel(out_str, ch_str, b_exc)
        used_macs = tuple(str(x) for x in res.get("used_macros", ()))
        win_sz = res.get("winning_ast_size")
        return AdapterEpisodeResult(
            oracle_mode=oracle_mode.value,
            is_raw_oracle_unmodified=is_raw_unmodified,
            semantic_diff_flags=semantic_diff_flags,
            fixed_depth3_bin_cap=fixed_depth3_bin_cap,
            max_synth_evals=int(engine.max_synth_evals),
            engine_mode=str(engine.mode),
            online_feedback=bool(engine.online_feedback),
            output=out_str,
            bytes_len=int(res["bytes_len"]),
            eos=bool(res["eos"]),
            truncated=bool(res["truncated"]),
            channel=ch_str,
            outcome_kind=outcome_kind.value,
            refusal_code=refusal_code.value,
            termination_reason=term_reason.value,
            confidence=float(res["confidence"]),
            mdl_gain_bits=float(res["mdl_gain_bits"]),
            winning_ast_size=(int(win_sz) if win_sz is not None else None),
            used_macros=used_macs,
            budget_exceeded=b_exc,
            trip_stage=(str(res["trip_stage"]) if res.get("trip_stage") is not None else None),
            synth_evals=int(getattr(st, "evals", 0)),
            synth_prim_ops=int(getattr(st, "prim_ops", 0)),
            synth_dedup_hits=int(getattr(st, "dedup_hits", 0)),
            synth_mitm_hits=int(getattr(st, "mitm_hits", 0)),
            synth_voc_evals=int(getattr(st, "voc_evals", 0)),
            synth_bank_size=int(getattr(st, "bank_size", 0)),
            synth_elem_bank_size=int(getattr(st, "elem_bank_size", 0)),
            synth_stage_solved=int(getattr(st, "stage_solved", 0)),
            ext_cpu_ns=int(ext_cpu_ns),
            ext_wall_ns=int(ext_wall_ns),
            internal_e2e_cpu_ms=float(res.get("e2e_cpu_ms", 0.0)),
            internal_e2e_wall_ms=float(res.get("e2e_wall_ms", 0.0)),
            budget_cpu_ms=budget_cpu_ms,
            budget_wall_ms=budget_wall_ms,
            budget_output_bytes=budget_output_bytes,
            strict_cpu_overrun=strict_cpu_overrun,
            tolerance_cpu_overrun=tolerance_cpu_overrun,
            cpu_overrun_ns=cpu_overrun_ns,
            strict_wall_overrun=strict_wall_overrun,
            tolerance_wall_overrun=tolerance_wall_overrun,
            wall_overrun_ns=wall_overrun_ns,
            output_byte_overrun=output_byte_overrun,
            e2_behavioral_compliant=e2_behavioral_compliant,
            e2_compliance_notes=e2_compliance_notes,
        )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="H00-ORACLE-02 Minimal Deterministic Oracle Adapter CLI"
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root containing rounds/gen21-r2/src/",
    )
    parser.add_argument(
        "--self-check",
        action="store_true",
        help="Verify EQ0 SHA256 lock and exit 0 (OK) or 2 (BLOCKED).",
    )
    args = parser.parse_args(argv)
    try:
        verified = verify_locked_baselines(args.repo_root, require_calibrated_library=True)
        print(json.dumps({"adapter_version": ADAPTER_VERSION, "eq0_lock": verified}, indent=2))
        return 0
    except OracleBaselineBlockedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
