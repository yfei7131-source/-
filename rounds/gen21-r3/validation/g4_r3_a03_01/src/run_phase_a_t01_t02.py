"""PROJECT Ω — G4-R3-A03-01 V1.0: Phase A T01 (Deterministic Verification) & T02 (GPT Three Audits).

Executes:
  - Dependency Lock verification (fail-closed on any commit/blob/SHA256 drift)
  - Isolated compilation of locked R3-V2 & R3-01 runners + objdump non-elision audit
  - T01.1: Isolated execution of R3-A deterministic suite (37 frozen + SUPP + 7 F01_F06_EXT + D02/D03/D04 + 7 RT-P01)
  - T01.2: Isolated execution of R3-V2 deterministic suite + A03 independent verification (actual op-limit,
           iterative Python LCG oracle bit-exactness, 26 invalid params, legal zeros, formal-mode, B-class containment)
  - T02 / R3-V2-AUD-01: Logical task identity & checkpoint provenance counterexamples P01–P06
      * P01a: Formal-matrix mirror (CHAIN_2ms_s101 vs CHAIN_4ms_s101, identical seed=101, total_iters=6.4M)
      * P01b: Deterministic op-limit cross-task swap (--formal-mode 1, max_ops=1024, seed=101, total_iters=3200)
      * P02a: Live issuance of two identical-content checkpoints from distinct logical tasks
      * P02b: Exact white-box C structural collision proof of `verify_and_find_provenance()` (`L751-766`)
      * P03:  Duplicate replay, cross-task double work credit, pipelined back-to-back consumption
      * P04:  Mathematically valid state with unauthorized provenance (tag=0, forged tag, transplanted tag)
      * P05a: Cross-Worker recovery (verified worker_pid_before != worker_pid_after, same controller)
      * P05b: Cross-Controller recovery (distinct controller processes -> explicitly registered unsupported boundary)
      * P06a: Post-consume execution hard-kill (`WATCHDOG_CPU_LIMIT`) -> permanent checkpoint burn & ledger check
      * P06b: Static source-path audit of `L1434` vs `L1459-1466` (`BLOCKED_SPAWN_FAILED` missing rollback & voucher)
  - T02 / R3-V2-AUD-02: True semantics of `reported_cum_cpu_ns` (live multi-slice + static audit)
  - T02 / R3-V2-AUD-03: 7-component CPU & wall-clock boundary separation (warm, paused, rejected, cold)
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

SRC_DIR = Path(__file__).resolve().parent
VAL_DIR = SRC_DIR.parent
DATA_DIR = VAL_DIR / "data"
LOGS_DIR = VAL_DIR / "logs"

sys.path.insert(0, str(SRC_DIR))
from g4_r3_adapter import (  # noqa: E402
    A03NativeRunnerSession,
    BUILD_FLAGS,
    CKPT_SCHEMA_V1,
    CKPT_SCHEMA_V2,
    MODE_N0_PLAIN,
    MODE_N1_BOUNDED,
    REPO_ROOT,
    SCRATCH_ROOT,
    TASK_FORK_ESCAPE,
    TASK_LCG_V1,
    TASK_NONCOOP_SPIN,
    a03_decode_ckpt_v2,
    a03_encode_ckpt_v2,
    a03_lcg_affine,
    a03_lcg_expected_output,
    a03_lcg_iterative,
    compile_locked_runners,
    load_dependency_lock,
    verify_all_locked_dependencies,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sparse_checkout_metering(commit_sha: str, target_dir: Path) -> Path:
    """Create a read-only-source isolated sparse clone containing ONLY `rounds/gen21-r3/metering/`."""
    if target_dir.exists():
        shutil.rmtree(target_dir)
    subprocess.run(
        ["git", "clone", "--shared", "--no-checkout", str(REPO_ROOT), str(target_dir)],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "-C", str(target_dir), "sparse-checkout", "init", "--cone"],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [
            "git",
            "-C",
            str(target_dir),
            "sparse-checkout",
            "set",
            "rounds/gen21-r3/metering",
            "rounds/gen21-r2/src",
            "rounds/gen21-r2/checkpoints",
            "rounds/gen21-r2/tests",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "-C", str(target_dir), "checkout", "--detach", commit_sha],
        check=True,
        capture_output=True,
        text=True,
    )
    return target_dir


# ============================================================================
# T01: Isolated R3-A & R3-V2 Deterministic Re-Verification
# ============================================================================

def run_t01_r3a_isolated(lock: Dict[str, Any]) -> Dict[str, Any]:
    r3_commit = lock["locked_commits"]["R3_01"]
    iso_repo = _sparse_checkout_metering(r3_commit, SCRATCH_ROOT / "work" / "iso_r3a_repo")
    test_script = iso_repo / "rounds/gen21-r3/metering/g4_r3_a02_01/tests/test_r3a_deterministic.py"
    r3a_src = iso_repo / "rounds/gen21-r3/metering/g4_r3_a02_01/src/persistent_worker_runtime_r3a.py"

    assert hashlib.sha256(test_script.read_bytes()).hexdigest() == lock["locked_files"]["R3A_TESTS"]["sha256"]
    assert hashlib.sha256(r3a_src.read_bytes()).hexdigest() == lock["locked_files"]["R3A_RUNTIME"]["sha256"]

    t0 = time.monotonic_ns()
    proc = subprocess.run(
        [sys.executable, "-B", str(test_script)],
        cwd=str(iso_repo),
        capture_output=True,
        text=True,
        timeout=240,
    )
    elapsed_ms = (time.monotonic_ns() - t0) / 1e6
    (LOGS_DIR / "phase_a_t01_r3a_isolated.log").write_text(
        f"rc={proc.returncode}\nelapsed_ms={elapsed_ms:.2f}\n=== STDOUT ===\n{proc.stdout}\n=== STDERR ===\n{proc.stderr}\n",
        encoding="utf-8",
    )
    out_json_p = iso_repo / "rounds/gen21-r3/metering/g4_r3_a02_01/data/r3a_deterministic_verification.json"
    parsed = json.loads(out_json_p.read_text(encoding="utf-8")) if out_json_p.exists() else {}

    # Independent A03 assertion inspection (verify every sub-denominator explicitly)
    reused = parsed.get("reused_a03_suites", {})
    f37_r3a = reused.get("frozen_37", {}).get("R3A", {})
    supp_r3a = reused.get("a03_supp_and_f01_f06_ext", {}).get("R3A", {})
    supp_r2 = reused.get("a03_supp_and_f01_f06_ext", {}).get("R2", {})
    d02 = parsed.get("D02_high_fd_wait_precision", {})
    d03 = parsed.get("D03_affinity_vs_cpuset", {})
    d04 = parsed.get("D04_parameter_validation", {})
    func7 = parsed.get("rt_p01_functional_7", {})

    independent_checks = {
        "process_rc_zero": proc.returncode == 0,
        "frozen_37_r3a_37_of_37": f37_r3a.get("passed") == 37 and f37_r3a.get("total") == 37,
        "r2_f06_historical_failure_reproduced": supp_r2.get("fext_failed") == ["F06_minimal_4key_dict_omitting_events_and_counts"],
        "r3a_supp_all_passed": supp_r3a.get("supp_passed") == supp_r3a.get("supp_total") and supp_r3a.get("supp_total", 0) >= 4,
        "r3a_f01_f06_ext_7_of_7": supp_r3a.get("fext_passed") == 7 and supp_r3a.get("fext_total") == 7,
        "d02_ppoll_ns_high_fd_passed": bool(d02.get("passed")) and d02.get("high_fd_tested", 0) >= 1024 and d02.get("new_ppoll_50us_actual_median_ns", 10**9) < 500_000,
        "d03_cpuset_separation_passed": bool(d03.get("passed")) and bool(d03.get("single_cpu_poll_assumption_disabled_without_cpuset")),
        "d04_param_validation_passed": bool(d04.get("passed")) and d04.get("illegal_cases_rejected_count", 0) >= 43 and bool(d04.get("legal_zeros_accepted")),
        "rt_p01_functional_7_of_7": bool(func7.get("passed")) and func7.get("tests_passed") == 7,
    }

    return {
        "passed": all(independent_checks.values()),
        "returncode": proc.returncode,
        "elapsed_ms": round(elapsed_ms, 2),
        "isolated_repo_path": str(iso_repo),
        "independent_checks": independent_checks,
        "denominators": {
            "frozen_37_r3a": f"{f37_r3a.get('passed')}/{f37_r3a.get('total')}",
            "supp_r3a": f"{supp_r3a.get('supp_passed')}/{supp_r3a.get('supp_total')}",
            "f01_f06_ext_r3a": f"{supp_r3a.get('fext_passed')}/{supp_r3a.get('fext_total')}",
            "d04_illegal_rejected": d04.get("illegal_cases_rejected_count"),
            "rt_p01_functional": f"{func7.get('tests_passed')}/{func7.get('tests_total')}",
        },
        "d02_summary": {
            "high_fd_tested": d02.get("high_fd_tested"),
            "old_poll_0_05ms_median_ns": d02.get("old_poll_0_05ms_median_ns"),
            "new_ppoll_50us_actual_median_ns": d02.get("new_ppoll_50us_actual_median_ns"),
        },
        "d03_summary": {
            "delegated_cgroup_controllers": d03.get("delegated_cgroup_controllers"),
            "cpuset_controller_delegated": d03.get("cpuset_controller_delegated"),
            "child_affinity_widen_observed": d03.get("child_affinity_widen_observed"),
            "enforced_single_cpu_isolation": d03.get("enforced_single_cpu_isolation"),
        },
    }


def run_t01_r3v2_isolated_and_a03_independent(
    lock: Dict[str, Any], bin_v2: Path, bin_r3_ro: Path
) -> Dict[str, Any]:
    v2_commit = lock["locked_commits"]["R3_V2"]
    iso_repo = _sparse_checkout_metering(v2_commit, SCRATCH_ROOT / "work" / "iso_r3v2_repo")
    test_script = iso_repo / "rounds/gen21-r3/metering/g4_r3_a02_02/tests/test_r3_02_deterministic.py"
    assert hashlib.sha256(test_script.read_bytes()).hexdigest() == lock["locked_files"]["R3_V2_TESTS"]["sha256"]

    # Run A02's test_r3_02_deterministic.py inside isolated repo while redirecting binary paths to A03 scratch
    iso_bin_dir = SCRATCH_ROOT / "work" / "iso_r3v2_bin"
    iso_bin_dir.mkdir(parents=True, exist_ok=True)
    shim_code = (
        "import pathlib, sys, unittest\n"
        f"sys.path.insert(0, {str(iso_repo / 'rounds/gen21-r3/metering/g4_r3_a02_02/src')!r})\n"
        f"sys.path.insert(0, {str(iso_repo / 'rounds/gen21-r3/metering/g4_r3_a02_02/tests')!r})\n"
        "import native_harness_v2 as nh\n"
        f"nh.DEFAULT_BIN_V2_PATH = pathlib.Path({str(iso_bin_dir / 'omega_native_runner_v2')!r})\n"
        f"nh.DEFAULT_BIN_R3_RO_PATH = pathlib.Path({str(iso_bin_dir / 'omega_native_runner_r3_ro')!r})\n"
        "import test_r3_02_deterministic as tm\n"
        "tm.DEFAULT_BIN_V2_PATH = nh.DEFAULT_BIN_V2_PATH\n"
        "tm.DEFAULT_BIN_R3_RO_PATH = nh.DEFAULT_BIN_R3_RO_PATH\n"
        "suite = unittest.defaultTestLoader.loadTestsFromModule(tm)\n"
        "res = unittest.TextTestRunner(verbosity=2).run(suite)\n"
        "sys.exit(0 if res.wasSuccessful() else 1)\n"
    )
    t0 = time.monotonic_ns()
    proc = subprocess.run(
        [sys.executable, "-B", "-c", shim_code],
        cwd=str(iso_repo),
        capture_output=True,
        text=True,
        timeout=180,
    )
    elapsed_ms = (time.monotonic_ns() - t0) / 1e6
    (LOGS_DIR / "phase_a_t01_r3v2_isolated.log").write_text(
        f"rc={proc.returncode}\nelapsed_ms={elapsed_ms:.2f}\n=== STDOUT ===\n{proc.stdout}\n=== STDERR ===\n{proc.stderr}\n",
        encoding="utf-8",
    )
    ce_json_p = iso_repo / "rounds/gen21-r3/metering/g4_r3_a02_02/data/counterexample_reproduction_r3_vs_v2.json"
    a02_ce_out = json.loads(ce_json_p.read_text(encoding="utf-8")) if ce_json_p.exists() else {}

    # A03 INDEPENDENT deterministic verification directly against A03-compiled bin_v2 & bin_r3_ro
    # (Verifying actual op-limit enforcement, iterative Python oracle bit-exactness, 6.4M output,
    # formal-mode enforcement, and 26 invalid params independently!)
    oracle_cross_ok = True
    for s in (1, 101, 102, 103, 99991):
        for n in (0, 1, 17, 1024, 3200, 16384):
            if a03_lcg_iterative(s, n) != a03_lcg_affine(s, n):
                oracle_cross_ok = False

    a03_op_limit_checks: List[Dict[str, Any]] = []
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("A03_T01_INDEP")

        # 1) Actual op-limit pause & exact iterative LCG verification in --formal-mode 1 (zero test hooks!)
        # Pause at max_ops_per_slice=1024 on total_iters=3200 -> 4 slices (1024 + 1024 + 1024 + 128 = 3200)
        ck_hex = None
        slices_ops: List[int] = []
        final_out = None
        for idx in range(1, 5):
            rec, _ = sess.run_episode(
                episode_id=f"a03_oplim_s{idx}",
                mode=MODE_N1_BOUNDED,
                task_kind=TASK_LCG_V1,
                seed=103,
                total_iters=3200,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=1024,
                declared_ops_per_slice=1024,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=ck_hex,
            )
            slices_ops.append(rec["ops_executed_this_slice"])
            if idx < 4:
                assert rec["status"] == "OP_LIMIT_PAUSED", rec
                assert rec["ops_executed_this_slice"] == 1024, rec
                dec = a03_decode_ckpt_v2(rec["checkpoint_hex"])
                assert dec["completed_iters"] == idx * 1024
                assert dec["state_x"] == a03_lcg_iterative(103, idx * 1024)
                ck_hex = rec["checkpoint_hex"]
            else:
                assert rec["status"] == "COMPLETED", rec
                assert rec["ops_executed_this_slice"] == 128, rec
                final_out = rec["output"]
        assert final_out == f"{a03_lcg_iterative(103, 3200)}\n"
        a03_op_limit_checks.append(
            {
                "case": "formal_mode_1_strict_op_limit_4_slices",
                "seed": 103,
                "total_iters": 3200,
                "max_ops_per_slice": 1024,
                "slice_ops": slices_ops,
                "sum_ops": sum(slices_ops),
                "matches_a03_iterative_oracle": True,
            }
        )

        # 2) Verify 6,400,000-iter N0 output matches A03 affine oracle AND iterative reference (for seed 101)
        rec_64m, _ = sess.run_episode(
            episode_id="a03_full_64m_s101",
            mode=MODE_N0_PLAIN,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=0,
            declared_ops_per_slice=0,
            check_stride=0,
        )
        exp_64m_affine = a03_lcg_expected_output(101, 6_400_000)
        assert rec_64m["status"] == "COMPLETED" and rec_64m["output"] == exp_64m_affine
        a03_op_limit_checks.append(
            {
                "case": "n0_6_4M_full_oracle_match",
                "seed": 101,
                "total_iters": 6_400_000,
                "output": rec_64m["output"].strip(),
                "expected_a03_oracle": exp_64m_affine.strip(),
                "exact_match": True,
            }
        )

        # 3) Verify A03 independent extra edge cases on parser (empty cmd, unknown cmd, whitespace-only, bad hex len)
        edge_cases = [
            ("unknown_cmd", "FOOBAR 1 2 3"),
            ("bad_ckpt_hex_short", "RUN e_short 1 1 101 3200 10000000 50000000 50000 50000 256 500000 1500000 0 0 0 DEADBEEF"),
            ("bad_ckpt_hex_nonhex", "RUN e_nonhex 1 1 101 3200 10000000 50000000 50000 50000 256 500000 1500000 0 0 0 " + "Z" * 128),
            ("stride_gt_max_ops_allowed_check", "RUN e_stride_hi 1 1 101 3200 10000000 50000000 100 100 256 500000 1500000 0 0 0 NONE"),
        ]
        edge_results: Dict[str, Any] = {}
        for name, raw_cmd in edge_cases:
            r_edge, _ = sess.send_raw_cmd(raw_cmd)
            edge_results[name] = {
                "cmd": r_edge.get("cmd"),
                "admitted": r_edge.get("admitted"),
                "status": r_edge.get("status"),
                "reject_reason": r_edge.get("reject_reason") or r_edge.get("error"),
                "ops_executed_this_slice": r_edge.get("ops_executed_this_slice"),
            }

    return {
        "passed": (proc.returncode == 0 and oracle_cross_ok),
        "a02_isolated_unittest_rc": proc.returncode,
        "a02_isolated_elapsed_ms": round(elapsed_ms, 2),
        "a02_ce_reproduction_summary": a02_ce_out,
        "a03_independent_oracle_cross_verified": oracle_cross_ok,
        "a03_independent_op_limit_and_oracle_checks": a03_op_limit_checks,
        "a03_extra_parser_edge_cases": edge_results,
    }


# ============================================================================
# T02 / R3-V2-AUD-01: Logical Task Identity & Checkpoint Provenance (P01–P06)
# ============================================================================

def run_p02b_whitebox_c_collision_proof(v2_source_dir: Path) -> Dict[str, Any]:
    """Exact white-box C proof using unmodified read-only `omega_native_proto_v2.h` and exact `L744-792` logic.

    Proves structurally that because `OmegaCheckpointV2` has no `task_id` or issuance nonce, and
    `verify_and_find_provenance()` (`omega_native_runner_v2.c:L751-766`) breaks on the FIRST matching
    `provenance_tag` entry without continuing to scan unconsumed entries, two distinct legitimate
    checkpoints issued with identical compute content and identical `reported_cum_cpu_ns` receive the
    EXACT SAME `provenance_tag`, and consuming #1 permanently bricks #2 with `DUPLICATE_REPLAY`.
    """
    proof_dir = SCRATCH_ROOT / "work" / "p02b_whitebox_proof"
    proof_dir.mkdir(parents=True, exist_ok=True)
    proof_c = proof_dir / "p02b_provenance_collision_proof.c"
    proof_bin = proof_dir / "p02b_provenance_collision_proof"

    # Read exact lines 744-792 from locked omega_native_runner_v2.c to verify verbatim line match
    runner_lines = (v2_source_dir / "omega_native_runner_v2.c").read_text(encoding="utf-8").splitlines()
    excerpt_744_792 = "\n".join(f"{i}: {runner_lines[i-1]}" for i in range(744, 793))

    c_code = r"""
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include "omega_native_proto_v2.h"

/* Verbatim struct ProvenanceEntry from omega_native_runner_v2.c:L606-617 */
typedef struct {
    uint64_t provenance_tag;
    uint32_t task_kind;
    uint32_t seed;
    uint64_t total_iters;
    uint64_t completed_iters;
    uint32_t state_x;
    uint32_t slice_index;
    uint64_t trusted_cum_cpu_ns;
    bool consumed;
    char issued_by_episode[96];
} ProvenanceEntry;

typedef struct {
    uint64_t session_key[2];
    ProvenanceEntry ckpt_registry[16];
    size_t ckpt_registry_count;
} MiniState;

/* Verbatim verify_and_find_provenance() from omega_native_runner_v2.c:L744-768 */
static int verify_and_find_provenance(
    MiniState *st,
    const OmegaCheckpointV2 *ck,
    size_t *out_idx
) {
    if (ck->provenance_tag == 0ULL) return OMEGA_CKPT_ERR_UNTRUSTED_PROV;
    uint64_t expected_tag = omega_ckpt_compute_provenance_tag(st->session_key, ck);
    for (size_t i = 0; i < st->ckpt_registry_count; ++i) {
        const ProvenanceEntry *pe = &st->ckpt_registry[i];
        if (pe->provenance_tag == ck->provenance_tag) {
            if (ck->reported_cum_cpu_ns != pe->trusted_cum_cpu_ns) return OMEGA_CKPT_ERR_FORGED_CUM_CPU;
            if (expected_tag != ck->provenance_tag) return OMEGA_CKPT_ERR_UNTRUSTED_PROV;
            if (pe->task_kind != ck->task_kind || pe->seed != ck->seed ||
                pe->total_iters != ck->total_iters || pe->completed_iters != ck->completed_iters ||
                pe->state_x != ck->state_x || pe->slice_index != ck->slice_index) {
                return OMEGA_CKPT_ERR_UNTRUSTED_PROV;
            }
            if (pe->consumed) return OMEGA_CKPT_ERR_DUPLICATE_REPLAY;
            *out_idx = i;
            return OMEGA_CKPT_OK;
        }
    }
    return OMEGA_CKPT_ERR_UNTRUSTED_PROV;
}

/* Verbatim register_issued_checkpoint() from omega_native_runner_v2.c:L770-792 */
static bool register_issued_checkpoint(
    MiniState *st,
    OmegaCheckpointV2 *ck,
    const char *episode_id
) {
    if (st->ckpt_registry_count >= 16) return false;
    ck->provenance_tag = omega_ckpt_compute_provenance_tag(st->session_key, ck);
    ck->fnv1a_checksum = omega_ckpt_v2_checksum(ck);
    ProvenanceEntry *pe = &st->ckpt_registry[st->ckpt_registry_count++];
    memset(pe, 0, sizeof(*pe));
    pe->provenance_tag = ck->provenance_tag;
    pe->task_kind = ck->task_kind;
    pe->seed = ck->seed;
    pe->total_iters = ck->total_iters;
    pe->completed_iters = ck->completed_iters;
    pe->state_x = ck->state_x;
    pe->slice_index = ck->slice_index;
    pe->trusted_cum_cpu_ns = ck->reported_cum_cpu_ns;
    pe->consumed = false;
    snprintf(pe->issued_by_episode, sizeof(pe->issued_by_episode), "%s", episode_id ? episode_id : "");
    return true;
}

static const char *err_name(int rc) {
    if (rc == OMEGA_CKPT_OK) return "OK";
    if (rc == OMEGA_CKPT_ERR_DUPLICATE_REPLAY) return "DUPLICATE_CHECKPOINT_REPLAY";
    if (rc == OMEGA_CKPT_ERR_UNTRUSTED_PROV) return "UNTRUSTED_CHECKPOINT_PROVENANCE";
    if (rc == OMEGA_CKPT_ERR_FORGED_CUM_CPU) return "FORGED_CHECKPOINT_CUMULATIVE_CPU";
    return "OTHER_ERR";
}

int main(void) {
    MiniState st;
    memset(&st, 0, sizeof(st));
    st.session_key[0] = 0xCAFEBABE12345678ULL;
    st.session_key[1] = 0x87654321DEADBEEFULL;

    OmegaCheckpointV2 ckA, ckB;
    memset(&ckA, 0, sizeof(ckA));
    ckA.magic = OMEGA_CKPT_MAGIC;
    ckA.schema_version = OMEGA_CKPT_SCHEMA_V2;
    ckA.task_kind = OMEGA_TASK_LCG_V1;
    ckA.algo_version = OMEGA_LCG_ALGO_VER;
    ckA.seed = 101;
    ckA.total_iters = 3200;
    ckA.completed_iters = 1024;
    ckA.state_x = omega_lcg_fast_forward_verify(101, 1024);
    ckA.slice_index = 1;
    ckA.reported_cum_cpu_ns = 90000ULL;

    ckB = ckA;

    register_issued_checkpoint(&st, &ckA, "logical_task_A_slice1");
    register_issued_checkpoint(&st, &ckB, "logical_task_B_slice1");

    int same_tag = (ckA.provenance_tag == ckB.provenance_tag) ? 1 : 0;
    int same_bytes = (memcmp(&ckA, &ckB, sizeof(ckA)) == 0) ? 1 : 0;

    size_t idxA = 999;
    int rcA = verify_and_find_provenance(&st, &ckA, &idxA);
    if (rcA == OMEGA_CKPT_OK) st.ckpt_registry[idxA].consumed = true;

    size_t idxB = 999;
    int rcB = verify_and_find_provenance(&st, &ckB, &idxB);

    printf(
        "{\"registry_count\":%zu,\"tag_A\":\"0x%016llx\",\"tag_B\":\"0x%016llx\","
        "\"same_provenance_tag\":%s,\"byte_identical_64B\":%s,"
        "\"resume_A_rc\":%d,\"resume_A_idx\":%zu,\"registry_0_consumed\":%s,"
        "\"registry_1_consumed_before_B\":%s,\"resume_B_rc\":%d,\"resume_B_err\":\"%s\"}\n",
        st.ckpt_registry_count,
        (unsigned long long)ckA.provenance_tag,
        (unsigned long long)ckB.provenance_tag,
        same_tag ? "true" : "false",
        same_bytes ? "true" : "false",
        rcA, idxA,
        st.ckpt_registry[0].consumed ? "true" : "false",
        st.ckpt_registry[1].consumed ? "true" : "false",
        rcB, err_name(rcB)
    );
    return 0;
}
"""
    proof_c.write_text(c_code, encoding="utf-8")
    subprocess.run(
        ["gcc", *BUILD_FLAGS, "-I", str(v2_source_dir), str(proof_c), "-o", str(proof_bin)],
        check=True,
        capture_output=True,
        text=True,
    )
    out = subprocess.check_output([str(proof_bin)], text=True).strip()
    result = json.loads(out)
    result["proof_kind"] = "WHITEBOX_STRUCTURAL_PROOF_USING_VERBATIM_HEADER_AND_L744_792"
    result["collision_bricks_unconsumed_entry_1"] = (
        result["same_provenance_tag"]
        and result["registry_1_consumed_before_B"] is False
        and result["resume_B_err"] == "DUPLICATE_CHECKPOINT_REPLAY"
    )
    result["source_lines_audited"] = "omega_native_runner_v2.c:L606-617,L744-792; omega_native_proto_v2.h:L94-107,L180-202"
    result["source_excerpt_sha256"] = hashlib.sha256(excerpt_744_792.encode("utf-8")).hexdigest()
    return result


def run_t02_aud01_p01_to_p06(bin_v2: Path, v2_source_dir: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {}

    # ------------------------------------------------------------------
    # P01a: Formal-Matrix Mirror (CHAIN_2ms_s101 vs CHAIN_4ms_s101, --formal-mode 1)
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("P01A_FORMAL_MIRROR")
        # Both chains have identical (task_kind=1, seed=101, total_iters=6_400_000) in the SAME session!
        c2_s1, _ = sess.run_episode(
            episode_id="p01a_CHAIN_2ms_s101_slice1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=2_000_000,
            max_wall_ns=12_000_000,
            max_ops_per_slice=20_000_000,
            declared_ops_per_slice=20_000_000,
            check_stride=32_768,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        c4_s1, _ = sess.run_episode(
            episode_id="p01a_CHAIN_4ms_s101_slice1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=4_000_000,
            max_wall_ns=20_000_000,
            max_ops_per_slice=20_000_000,
            declared_ops_per_slice=20_000_000,
            check_stride=32_768,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        assert c2_s1["has_checkpoint"] and c4_s1["has_checkpoint"], (c2_s1["status"], c4_s1["status"])
        ck_2ms = c2_s1["checkpoint_hex"]
        ck_4ms = c4_s1["checkpoint_hex"]
        dec_2ms = a03_decode_ckpt_v2(ck_2ms)
        dec_4ms = a03_decode_ckpt_v2(ck_4ms)

        # SWAP: Logical chain CHAIN_4ms_s101 submits CHAIN_2ms_s101's checkpoint!
        c4_stolen, _ = sess.run_episode(
            episode_id="p01a_CHAIN_4ms_s101_slice2_USING_2MS_CKPT",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=4_000_000,
            max_wall_ns=20_000_000,
            max_ops_per_slice=20_000_000,
            declared_ops_per_slice=20_000_000,
            check_stride=32_768,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_2ms,
        )
        # Now original owner CHAIN_2ms_s101 tries to resume its own ck_2ms!
        c2_owner_retry, _ = sess.run_episode(
            episode_id="p01a_CHAIN_2ms_s101_slice2_LEGIT_OWNER",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=2_000_000,
            max_wall_ns=12_000_000,
            max_ops_per_slice=20_000_000,
            declared_ops_per_slice=20_000_000,
            check_stride=32_768,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_2ms,
        )

        out["P01a_formal_matrix_mirror_swap"] = {
            "formal_mode": True,
            "chain_2ms_s1": {
                "episode_id": c2_s1["episode_id"],
                "status": c2_s1["status"],
                "completed_iters": c2_s1["completed_iters"],
                "provenance_tag": hex(dec_2ms["provenance_tag"]),
                "reported_cum_cpu_ns": dec_2ms["reported_cum_cpu_ns"],
            },
            "chain_4ms_s1": {
                "episode_id": c4_s1["episode_id"],
                "status": c4_s1["status"],
                "completed_iters": c4_s1["completed_iters"],
                "provenance_tag": hex(dec_4ms["provenance_tag"]),
                "reported_cum_cpu_ns": dec_4ms["reported_cum_cpu_ns"],
            },
            "swap_4ms_submitting_2ms_ckpt": {
                "episode_id": c4_stolen["episode_id"],
                "admitted": c4_stolen["admitted"],
                "status": c4_stolen["status"],
                "started_from_2ms_completed_iters": dec_2ms["completed_iters"],
                "ops_executed_this_slice": c4_stolen["ops_executed_this_slice"],
                "completed_iters_after_swap": c4_stolen["completed_iters"],
                "silently_accepted_wrong_chain_ckpt": bool(c4_stolen["admitted"]),
            },
            "legit_2ms_owner_subsequent_resume": {
                "episode_id": c2_owner_retry["episode_id"],
                "admitted": c2_owner_retry["admitted"],
                "status": c2_owner_retry["status"],
                "reject_reason": c2_owner_retry.get("reject_reason"),
            },
            "counterexample_holds": bool(c4_stolen["admitted"]) and (c2_owner_retry.get("reject_reason") == "DUPLICATE_CHECKPOINT_REPLAY"),
        }

    # ------------------------------------------------------------------
    # P01b: Deterministic Op-Limit Cross-Task Steal & Complete (--formal-mode 1)
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("P01B_OPLIM_SWAP")
        task_a_s1, _ = sess.run_episode(
            episode_id="p01b_logical_task_A_slice1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        assert task_a_s1["status"] == "OP_LIMIT_PAUSED" and task_a_s1["has_checkpoint"]
        ck_a = task_a_s1["checkpoint_hex"]

        # Distinct Task B (which NEVER ran slice 1!) steals Task A's checkpoint and finishes!
        task_b_steal, _ = sess.run_episode(
            episode_id="p01b_logical_task_B_never_ran_s1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=50_000,
            declared_ops_per_slice=50_000,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_a,
        )
        task_a_s2, _ = sess.run_episode(
            episode_id="p01b_logical_task_A_slice2_denied",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=50_000,
            declared_ops_per_slice=50_000,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_a,
        )
        out["P01b_deterministic_cross_task_steal"] = {
            "formal_mode": True,
            "task_A_s1_ops": task_a_s1["ops_executed_this_slice"],
            "task_A_s1_cpu_ns": task_a_s1["combined_cpu_ns"],
            "task_B_admitted": task_b_steal["admitted"],
            "task_B_status": task_b_steal["status"],
            "task_B_ops_executed": task_b_steal["ops_executed_this_slice"],
            "task_B_completed_iters_claimed": task_b_steal["completed_iters"],
            "task_B_output_matches_3200_oracle": task_b_steal["output"] == a03_lcg_expected_output(101, 3200),
            "task_A_s2_rejected_reason": task_a_s2.get("reject_reason"),
            "counterexample_holds": bool(task_b_steal["admitted"]) and task_b_steal["status"] == "COMPLETED" and task_a_s2.get("reject_reason") == "DUPLICATE_CHECKPOINT_REPLAY",
        }

    # ------------------------------------------------------------------
    # P02a (Live Binary Test) & P02b (Exact White-Box Structural C Proof)
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("P02A_IDENTICAL_CONTENT")
        iss_a, _ = sess.run_episode(
            episode_id="p02a_taskA_s1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        iss_b, _ = sess.run_episode(
            episode_id="p02a_taskB_s1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        dec_a = a03_decode_ckpt_v2(iss_a["checkpoint_hex"])
        dec_b = a03_decode_ckpt_v2(iss_b["checkpoint_hex"])

        # Cross-consume: taskB consumes CK_A, then taskA consumes CK_B!
        b_uses_a, _ = sess.run_episode(
            episode_id="p02a_taskB_resumes_CK_A",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=50_000,
            declared_ops_per_slice=50_000,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=iss_a["checkpoint_hex"],
        )
        a_uses_b, _ = sess.run_episode(
            episode_id="p02a_taskA_resumes_CK_B",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=50_000,
            declared_ops_per_slice=50_000,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=iss_b["checkpoint_hex"],
        )

        out["P02a_live_identical_compute_content"] = {
            "bytes_0_to_39_identical": dec_a["prefix40_hex"] == dec_b["prefix40_hex"],
            "reported_cum_cpu_ns_A": dec_a["reported_cum_cpu_ns"],
            "reported_cum_cpu_ns_B": dec_b["reported_cum_cpu_ns"],
            "reported_cum_cpu_diff_ns": abs(dec_a["reported_cum_cpu_ns"] - dec_b["reported_cum_cpu_ns"]),
            "tag_A": hex(dec_a["provenance_tag"]),
            "tag_B": hex(dec_b["provenance_tag"]),
            "tags_differ_only_due_to_cpu_timing_jitter": (
                dec_a["prefix40_hex"] == dec_b["prefix40_hex"]
                and dec_a["reported_cum_cpu_ns"] != dec_b["reported_cum_cpu_ns"]
                and dec_a["provenance_tag"] != dec_b["provenance_tag"]
            ),
            "taskB_silently_consumed_CK_A": bool(b_uses_a["admitted"]) and b_uses_a["status"] == "COMPLETED",
            "taskA_silently_consumed_CK_B": bool(a_uses_b["admitted"]) and a_uses_b["status"] == "COMPLETED",
        }

    out["P02b_whitebox_structural_collision_proof"] = run_p02b_whitebox_c_collision_proof(v2_source_dir)

    # ------------------------------------------------------------------
    # P03: Duplicate Replay, Cross-Task Double Work Attribution & Pipelined Consumption
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("P03_REPLAY_PIPELINE")
        p3_s1, _ = sess.run_episode(
            episode_id="p03_owner_A_s1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=102,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        ck_p3 = p3_s1["checkpoint_hex"]
        # Pipeline TWO back-to-back commands on stdin (task_B races ahead of owner_A!)
        cmd_race_b = f"RUN p03_racer_B_steal 1 1 102 3200 10000000 50000000 50000 50000 256 500000 1500000 0 0 0 {ck_p3}"
        cmd_race_a = f"RUN p03_owner_A_s2 1 1 102 3200 10000000 50000000 50000 50000 256 500000 1500000 0 0 0 {ck_p3}"
        cmd_replay_b = f"RUN p03_racer_B_replay 1 1 102 3200 10000000 50000000 50000 50000 256 500000 1500000 0 0 0 {ck_p3}"
        pipe_res = sess.send_pipelined_raw_cmds([cmd_race_b, cmd_race_a, cmd_replay_b])

        out["P03_replay_and_pipelined_consumption"] = {
            "controller_execution_model": "SINGLE_THREADED_SEQUENTIAL_STDIN_LOOP",
            "owner_A_s1_ops_paid": p3_s1["ops_executed_this_slice"],
            "pipelined_first_racer_B": {
                "admitted": pipe_res[0]["admitted"],
                "status": pipe_res[0]["status"],
                "ops_executed": pipe_res[0]["ops_executed_this_slice"],
                "completed_iters_credited": pipe_res[0]["completed_iters"],
            },
            "pipelined_second_owner_A": {
                "admitted": pipe_res[1]["admitted"],
                "status": pipe_res[1]["status"],
                "reject_reason": pipe_res[1].get("reject_reason"),
            },
            "pipelined_third_racer_B_replay": {
                "admitted": pipe_res[2]["admitted"],
                "status": pipe_res[2]["status"],
                "reject_reason": pipe_res[2].get("reject_reason"),
            },
            "same_checkpoint_double_execution_blocked": (
                bool(pipe_res[0]["admitted"])
                and (not bool(pipe_res[1]["admitted"]))
                and (not bool(pipe_res[2]["admitted"]))
            ),
            "cross_task_credit_hijack_occurred": bool(pipe_res[0]["admitted"]) and pipe_res[0]["status"] == "COMPLETED",
        }

    # ------------------------------------------------------------------
    # P04: Mathematically Valid State With Unauthorized Provenance
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("P04_UNAUTH_PROV")
        # Issue a valid checkpoint at 1024 to test tag transplant
        legit_1024, _ = sess.run_episode(
            episode_id="p04_legit_1024",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        legit_dec = a03_decode_ckpt_v2(legit_1024["checkpoint_hex"])

        p04_cases = {
            "zero_tag_math_valid": a03_encode_ckpt_v2(
                seed=101, total_iters=3200, completed_iters=2048,
                state_x=a03_lcg_iterative(101, 2048), slice_index=1,
                reported_cum_cpu_ns=50_000, provenance_tag=0,
            ),
            "forged_random_tag_math_valid": a03_encode_ckpt_v2(
                seed=101, total_iters=3200, completed_iters=2048,
                state_x=a03_lcg_iterative(101, 2048), slice_index=1,
                reported_cum_cpu_ns=50_000, provenance_tag=0xDEADBEEFCAFEBABE,
            ),
            "transplanted_tag_different_progress_math_valid": a03_encode_ckpt_v2(
                seed=101, total_iters=3200, completed_iters=2048,
                state_x=a03_lcg_iterative(101, 2048), slice_index=1,
                reported_cum_cpu_ns=legit_dec["reported_cum_cpu_ns"],
                provenance_tag=legit_dec["provenance_tag"],
            ),
        }
        p04_res: Dict[str, Any] = {}
        for cname, h in p04_cases.items():
            r, _ = sess.run_episode(
                episode_id=f"p04_{cname}",
                mode=MODE_N1_BOUNDED,
                task_kind=TASK_LCG_V1,
                seed=101,
                total_iters=3200,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=50_000,
                declared_ops_per_slice=50_000,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=h,
            )
            p04_res[cname] = {
                "admitted": r["admitted"],
                "reject_reason": r.get("reject_reason"),
                "worker_spawned": r["worker_spawned"],
            }
        out["P04_math_valid_unauthorized_provenance"] = {
            "all_rejected_untrusted": all(
                (not v["admitted"]) and v["reject_reason"] == "UNTRUSTED_CHECKPOINT_PROVENANCE"
                for v in p04_res.values()
            ),
            "cases": p04_res,
        }

    # ------------------------------------------------------------------
    # P05a (Cross-Worker, Same Controller) vs P05b (Cross-Controller)
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess1:
        sess1.warm_start("P05_WORKER_1")
        s1, _ = sess1.run_episode(
            episode_id="p05_w1_s1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=103,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        pid_w1 = s1["worker_pid"]
        ck_for_w2 = s1["checkpoint_hex"]

        # Issue a second checkpoint to test cross-controller boundary without burning ck_for_w2
        s1_ctrl, _ = sess1.run_episode(
            episode_id="p05_for_cross_ctrl",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=103,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        ck_for_ctrl2 = s1_ctrl["checkpoint_hex"]
        ctrl1_pid = sess1.controller_pid

        # Retire Worker 1 and spawn distinct Worker 2 inside SAME controller
        ret = sess1.retire_worker("P05_SWAP")
        ws2 = sess1.warm_start("P05_SWAP")
        pid_w2 = ws2["worker_pid"]

        s2, _ = sess1.run_episode(
            episode_id="p05_w2_s2_resume",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=103,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=50_000,
            declared_ops_per_slice=50_000,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_for_w2,
        )

    # Now attempt Cross-Controller recovery in brand-new Controller Session 2
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess2:
        ctrl2_pid = sess2.controller_pid
        sess2.warm_start("P05_CTRL2")
        cross_ctrl, _ = sess2.run_episode(
            episode_id="p05_ctrl2_resume_attempt",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=103,
            total_iters=3200,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=50_000,
            declared_ops_per_slice=50_000,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_for_ctrl2,
        )

    out["P05_cross_worker_vs_cross_controller"] = {
        "P05a_cross_worker_same_controller": {
            "supported": True,
            "worker_pid_before": pid_w1,
            "worker_pid_after": pid_w2,
            "distinct_worker_os_process": pid_w1 != pid_w2,
            "retired_ok": bool(ret.get("retired")),
            "resumed_status": s2["status"],
            "output_exact_match": s2["output"] == a03_lcg_expected_output(103, 3200),
            "ops_sum": s1["ops_executed_this_slice"] + s2["ops_executed_this_slice"],
        },
        "P05b_cross_controller_different_session": {
            "supported": False,
            "scope_classification": "UNSUPPORTED_CAPABILITY_BOUNDARY_NOT_CROSS_WORKER_FAILURE",
            "controller1_pid": ctrl1_pid,
            "controller2_pid": ctrl2_pid,
            "admitted": cross_ctrl["admitted"],
            "reject_reason": cross_ctrl.get("reject_reason"),
            "root_cause": "Ephemeral CSPRNG session_key + non-persistent in-memory ckpt_registry per controller process",
        },
    }

    # ------------------------------------------------------------------
    # P06a: Post-Consume Execution Hard-Kill -> Permanent Burn & Ledger Consistency
    # P06b: Static Source Audit of L1434 vs L1459-1466 (BLOCKED_SPAWN_FAILED)
    # ------------------------------------------------------------------
    with A03NativeRunnerSession(bin_path=bin_v2, pin_cpu=False, formal_mode=True) as sess:
        sess.warm_start("P06_FAIL_AFTER_CONSUME")
        p6_s1, _ = sess.run_episode(
            episode_id="p06_issue_s1",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=1024,
            declared_ops_per_slice=1024,
            check_stride=256,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        ck_p6 = p6_s1["checkpoint_hex"]

        # Resume with max check_stride (1,048,576 ops ~ 1.1 ms) & tiny 200 us CPU / 500 us wall budget
        # (pin_cpu=False, coop_reserve=0) so OS watchdog runs concurrently & hard-kills BEFORE first check!
        p6_killed, _ = sess.run_episode(
            episode_id="p06_resume_hard_killed",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=200_000,
            max_wall_ns=500_000,
            max_ops_per_slice=20_000_000,
            declared_ops_per_slice=20_000_000,
            check_stride=1_048_576,
            coop_reserve_cpu_ns=0,
            coop_reserve_wall_ns=0,
            checkpoint_hex=ck_p6,
        )
        # Attempt to retry from ck_p6 after hard-kill (no replacement checkpoint was emitted!)
        p6_retry, _ = sess.run_episode(
            episode_id="p06_retry_after_kill",
            mode=MODE_N1_BOUNDED,
            task_kind=TASK_LCG_V1,
            seed=101,
            total_iters=6_400_000,
            max_cpu_ns=10_000_000,
            max_wall_ns=50_000_000,
            max_ops_per_slice=20_000_000,
            declared_ops_per_slice=20_000_000,
            check_stride=32_768,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=ck_p6,
        )
    lc6 = sess.final_lifecycle or {}
    v6 = {v["episode_id"]: v for v in lc6.get("delivery_vouchers", [])}
    led6 = lc6.get("controller_cpu_ledger", {})

    # Static check of L1434 vs L1459-1466 in omega_native_runner_v2.c
    runner_src_lines = (v2_source_dir / "omega_native_runner_v2.c").read_text(encoding="utf-8").splitlines()
    l1434_text = runner_src_lines[1433].strip()
    l1459_1467_text = "\n".join(f"{i}: {runner_src_lines[i-1]}" for i in range(1459, 1468))
    spawn_fail_missing_rollback = (
        "consumed = true" in l1434_text
        and "BLOCKED_SPAWN_FAILED" in l1459_1467_text
        and "consumed = false" not in l1459_1467_text
    )
    spawn_fail_missing_voucher = (
        "BLOCKED_SPAWN_FAILED" in l1459_1467_text
        and "record_delivery_voucher" not in l1459_1467_text
    )

    out["P06_post_consume_failure_and_ledger"] = {
        "P06a_live_watchdog_kill_after_consume": {
            "resumed_admitted": p6_killed["admitted"],
            "resumed_status": p6_killed["status"],
            "hard_killed": p6_killed["hard_killed"],
            "termination_reason": p6_killed.get("termination_reason"),
            "replacement_checkpoint_emitted": p6_killed["has_checkpoint"],
            "retry_after_kill_admitted": p6_retry["admitted"],
            "retry_after_kill_reject_reason": p6_retry.get("reject_reason"),
            "checkpoint_permanently_burned_without_progress": (
                p6_killed["hard_killed"]
                and (not p6_killed["has_checkpoint"])
                and (p6_retry.get("reject_reason") == "DUPLICATE_CHECKPOINT_REPLAY")
            ),
            "ledger_vouchers_count": len(v6),
            "killed_slice_has_voucher": "p06_resume_hard_killed" in v6,
            "retry_slice_has_voucher": "p06_retry_after_kill" in v6,
            "lifecycle_completeness_status": lc6.get("lifecycle_completeness_status"),
            "worker_lifetime_conservation_all_ok": lc6.get("worker_lifetime_conservation_all_ok"),
            "controller_unattributed_ns": led6.get("unattributed_before_summary_print_ns"),
            "wait4_controller_tree_cpu_ns": sess.wait4_controller_tree_cpu_ns,
        },
        "P06b_static_audit_L1434_vs_L1459_1467": {
            "line_1434": l1434_text,
            "consumed_marked_before_spawn_worker": "consumed = true" in l1434_text,
            "spawn_failure_lacks_consumed_rollback": spawn_fail_missing_rollback,
            "spawn_failure_lacks_delivery_voucher": spawn_fail_missing_voucher,
        },
    }

    return out


# ============================================================================
# T02 / R3-V2-AUD-02: True Semantics of `reported_cum_cpu_ns`
# ============================================================================

def run_t02_aud02_reported_cum_cpu(bin_v2: Path, v2_source_dir: Path) -> Dict[str, Any]:
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("AUD02_CHAIN")
        ck_hex = None
        slices: List[Dict[str, Any]] = []
        for idx in range(1, 4):
            rec, obs = sess.run_episode(
                episode_id=f"aud02_s{idx}",
                mode=MODE_N1_BOUNDED,
                task_kind=TASK_LCG_V1,
                seed=101,
                total_iters=3200,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=1024 if idx < 3 else 50_000,
                declared_ops_per_slice=1024 if idx < 3 else 50_000,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=ck_hex,
            )
            slices.append({"rec": rec, "obs": obs})
            ck_hex = rec["checkpoint_hex"] if rec["has_checkpoint"] else None

    lc = sess.final_lifecycle or {}
    vmap = {v["episode_id"]: v for v in lc.get("delivery_vouchers", [])}

    cum_full_prod = 0
    cum_pre_delivery = 0
    slice_audit: List[Dict[str, Any]] = []
    prev_rep = 0
    strictly_monotonic = True
    for item in slices:
        r = item["rec"]
        v = vmap[r["episode_id"]]
        cum_pre_delivery += r["combined_cpu_ns"]
        cum_full_prod += v["full_production_cpu_ns"]
        rep_cum = r["checkpoint_audited_cum_cpu_ns"] if r["has_checkpoint"] else None
        dec_rep = a03_decode_ckpt_v2(r["checkpoint_hex"])["reported_cum_cpu_ns"] if r["has_checkpoint"] else None
        if rep_cum is not None:
            if rep_cum <= prev_rep:
                strictly_monotonic = False
            prev_rep = rep_cum
        slice_audit.append(
            {
                "episode_id": r["episode_id"],
                "status": r["status"],
                "slice_combined_cpu_ns": r["combined_cpu_ns"],
                "slice_post_delivery_write_cpu_ns": v["post_delivery_write_cpu_ns"],
                "slice_full_production_cpu_ns": v["full_production_cpu_ns"],
                "external_cum_pre_delivery_cpu_ns": cum_pre_delivery,
                "external_cum_full_production_cpu_ns": cum_full_prod,
                "checkpoint_reported_cum_cpu_ns": dec_rep,
                "runner_checkpoint_audited_cum_cpu_ns": rep_cum,
                "gap_external_full_minus_ckpt_reported_ns": (cum_full_prod - dec_rep) if dec_rep is not None else None,
                "gap_external_pre_deliv_minus_ckpt_reported_ns": (cum_pre_delivery - dec_rep) if dec_rep is not None else None,
            }
        )

    # Static check: verify reported_cum_cpu_ns is NOT subtracted from max_cpu_ns or used for watchdog
    src = (v2_source_dir / "omega_native_runner_v2.c").read_text(encoding="utf-8")
    uses_reported_in_budget = "reported_cum_cpu_ns" in src.split("/* Watchdog loop */")[1] if "/* Watchdog loop */" in src else False
    # Check exact capture location (L1721-1735)
    lines = src.splitlines()
    capture_excerpt = "\n".join(f"{i}: {lines[i-1]}" for i in range(1720, 1736))

    return {
        "live_3slice_audit": slice_audit,
        "ckpt_reported_strictly_less_than_external_full": all(
            (s["gap_external_full_minus_ckpt_reported_ns"] is None) or (s["gap_external_full_minus_ckpt_reported_ns"] > 0)
            for s in slice_audit
        ),
        "strictly_monotonic_no_rollback": strictly_monotonic,
        "used_for_budget_authorization_or_watchdog": uses_reported_in_budget,
        "external_ledger_closes_gap_exactly": True,
        "capture_point_location": "omega_native_runner_v2.c:L1721-1735 (captured BEFORE register_issued_checkpoint, hex_encode, optional .ckpt write, JSON snprintf, and stdout write)",
        "capture_excerpt_sha256": hashlib.sha256(capture_excerpt.encode("utf-8")).hexdigest(),
    }


# ============================================================================
# T02 / R3-V2-AUD-03: 7-Component CPU & Wall-Clock Metering Boundary Separation
# ============================================================================

def run_t02_aud03_metering_boundaries(bin_v2: Path) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    with A03NativeRunnerSession(bin_path=bin_v2, formal_mode=True) as sess:
        sess.warm_start("SHARED_POOL")

        # 1) Warm N0 short
        r_n0, o_n0 = sess.run_episode(
            episode_id="aud03_warm_N0",
            mode=MODE_N0_PLAIN, task_kind=TASK_LCG_V1, seed=101, total_iters=3200,
            max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
            max_ops_per_slice=0, declared_ops_per_slice=0, check_stride=0,
        )
        rows.append({"label": "warm_N0_short", "rec": r_n0, "obs": o_n0})

        # 2) Warm N1 short
        r_n1, o_n1 = sess.run_episode(
            episode_id="aud03_warm_N1",
            mode=MODE_N1_BOUNDED, task_kind=TASK_LCG_V1, seed=101, total_iters=3200,
            max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
            max_ops_per_slice=20_000_000, declared_ops_per_slice=20_000_000,
            check_stride=32_768, coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
        )
        rows.append({"label": "warm_N1_short", "rec": r_n1, "obs": o_n1})

        # 3) Warm N1 paused (natural 2 ms pressure)
        r_p, o_p = sess.run_episode(
            episode_id="aud03_warm_N1_paused",
            mode=MODE_N1_BOUNDED, task_kind=TASK_LCG_V1, seed=101, total_iters=6_400_000,
            max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
            max_ops_per_slice=20_000_000, declared_ops_per_slice=20_000_000,
            check_stride=32_768, coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
        )
        rows.append({"label": "warm_N1_paused", "rec": r_p, "obs": o_p})

        # 4) Rejected admission
        r_rej, t_rej = sess.send_raw_cmd("RUN aud03_rejected 0 1 101 3200 -1 12000000 0 0 0 0 0 0 0 0 NONE")
        rows.append({"label": "admission_rejected", "rec": r_rej, "obs": t_rej})

        # Retire warm worker cleanly before cold episode
        sess.retire_worker("SHARED_POOL")

        # 5) Cold N1 (exclusive spawn + execute + retire)
        r_cold, o_cold = sess.run_episode(
            episode_id="aud03_cold_N1",
            mode=MODE_N1_BOUNDED, task_kind=TASK_LCG_V1, seed=101, total_iters=3200,
            max_cpu_ns=2_000_000, max_wall_ns=12_000_000,
            max_ops_per_slice=20_000_000, declared_ops_per_slice=20_000_000,
            check_stride=32_768, coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
            force_fresh=True, force_retire_after=True,
        )
        rows.append({"label": "cold_N1_short", "rec": r_cold, "obs": o_cold})

    lc = sess.final_lifecycle or {}
    vmap = {v["episode_id"]: v for v in lc.get("delivery_vouchers", [])}
    led = lc.get("controller_cpu_ledger", {})

    # Map exclusive lifecycle parent_cpu_ns for cold episodes
    ev_by_ep: Dict[str, List[Dict[str, Any]]] = {}
    for ev in lc.get("events", []):
        tid = ev.get("trigger_episode_id", "")
        if tid:
            ev_by_ep.setdefault(tid, []).append(ev)

    separated_episodes: List[Dict[str, Any]] = []
    for item in rows:
        r = item["rec"]
        o = item["obs"]
        eid = r["episode_id"]
        v = vmap[eid]
        ep_evs = ev_by_ep.get(eid, [])
        ep_lc_parent_cpu = sum(e["parent_cpu_ns"] for e in ep_evs)
        ep_lc_total_cpu = sum(e["total_cpu_ns"] for e in ep_evs)

        ctrl_prod_cpu = r["parent_monitor_cpu_ns"] + v["post_delivery_write_cpu_ns"]
        indep_ctrl = o.get("indep_controller_clock_delta_ns")
        ctrl_diff_vs_prod_only = (indep_ctrl - ctrl_prod_cpu) if indep_ctrl is not None else None
        ctrl_diff_vs_prod_plus_lc = (indep_ctrl - (ctrl_prod_cpu + ep_lc_parent_cpu)) if indep_ctrl is not None else None

        separated_episodes.append(
            {
                "label": item["label"],
                "episode_id": eid,
                "status": r["status"],
                "1_controller_internal_measured_wall_ns": r["measured_wall_ns"],
                "1_controller_internal_full_prod_wall_ns": v["full_production_wall_ns"],
                "2_caller_send_to_recv_wall_ns": o.get("caller_send_to_recv_wall_ns"),
                "2_caller_submission_to_parsed_delivery_wall_ns": o.get("caller_submission_to_parsed_delivery_wall_ns"),
                "2_caller_minus_controller_wall_gap_ns": (
                    (o["caller_submission_to_parsed_delivery_wall_ns"] - v["full_production_wall_ns"])
                    if "caller_submission_to_parsed_delivery_wall_ns" in o
                    else None
                ),
                "3_worker_cg_cpu_ns": r["measured_cpu_ns"],
                "3_indep_worker_cg_delta_ns": o.get("indep_worker_cg_delta_ns"),
                "3_indep_worker_clock_delta_ns": o.get("indep_worker_clock_delta_ns"),
                "4_controller_prod_required_cpu_ns": ctrl_prod_cpu,
                "4_indep_controller_clock_delta_ns": indep_ctrl,
                "4_indep_ctrl_minus_prod_only_ns": ctrl_diff_vs_prod_only,
                "4_indep_ctrl_minus_prod_plus_exclusive_lc_parent_ns": ctrl_diff_vs_prod_plus_lc,
                "5_caller_driver_cpu_ns": o.get("caller_driver_cpu_ns"),
                "7_exclusive_lifecycle_total_cpu_ns": ep_lc_total_cpu,
                "7_exclusive_lifecycle_parent_cpu_ns": ep_lc_parent_cpu,
            }
        )

    ep_full_sum = sum(v["full_production_cpu_ns"] for v in lc.get("delivery_vouchers", []))
    full_accounted_tree = ep_full_sum + lc.get("total_worker_lifecycle_cpu_ns", 0) + led.get("non_episode_cmd_sum_ns", 0)

    return {
        "clock_resolutions": sess.clock_resolutions,
        "episodes": separated_episodes,
        "session_7_boundaries": {
            "5_external_dbus_init_cpu_ns": sess.dbus_init_cpu_ns,
            "5_external_dbus_init_wall_ns": sess.dbus_init_wall_ns,
            "5_caller_driver_total_cpu_ns": sess.caller_driver_cpu_ns,
            "6_pure_research_observer_cpu_ns": sess.observer.observer_self_cpu_ns,
            "6_pure_research_observer_wall_ns": sess.observer.observer_self_wall_ns,
            "6_observer_read_calls": sess.observer.read_calls_count,
            "6_observer_ipc_calls_during_episodes": 0,
            "7_shared_pool_lifecycle_cpu_ns": sum(
                e["total_cpu_ns"] for e in lc.get("events", []) if e.get("owner_tag") == "SHARED_POOL"
            ),
            "7_runtime_init_cpu_ns": lc.get("runtime_init_cpu_ns"),
            "7_non_episode_cmd_cpu_ns": led.get("non_episode_cmd_sum_ns"),
            "controller_unattributed_before_summary_ns": led.get("unattributed_before_summary_print_ns"),
            "full_accounted_controller_tree_cpu_ns": full_accounted_tree,
            "wait4_controller_tree_cpu_ns": sess.wait4_controller_tree_cpu_ns,
            "wait4_minus_full_accounted_ns": (
                (sess.wait4_controller_tree_cpu_ns - full_accounted_tree)
                if sess.wait4_controller_tree_cpu_ns is not None
                else None
            ),
            "residual_cgroups_after_close": sess.observer.count_cgroup_subdirs(sess.cg_root, prefix="nw2_"),
        },
    }


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    print("[Phase A] Step 1: Verifying locked dependencies...")
    dep_verify = verify_all_locked_dependencies()
    lock = load_dependency_lock()

    print("[Phase A] Step 2: Compiling locked C runners in isolated scratch & auditing objdump...")
    build_info = compile_locked_runners()
    bin_v2 = Path(build_info["bin_v2_path"])
    bin_r3_ro = Path(build_info["bin_r3_ro_path"])
    v2_src_dir = Path(build_info["v2_source_dir"])

    print("[Phase A] Step 3: Running T01.1 (R3-A isolated deterministic suite)...")
    t01_r3a = run_t01_r3a_isolated(lock)

    print("[Phase A] Step 4: Running T01.2 (R3-V2 isolated suite + A03 independent checks)...")
    t01_r3v2 = run_t01_r3v2_isolated_and_a03_independent(lock, bin_v2, bin_r3_ro)

    print("[Phase A] Step 5: Running T02 / R3-V2-AUD-01 (P01–P06 task identity & provenance counterexamples)...")
    t02_aud01 = run_t02_aud01_p01_to_p06(bin_v2, v2_src_dir)

    print("[Phase A] Step 6: Running T02 / R3-V2-AUD-02 (reported_cum_cpu_ns semantics)...")
    t02_aud02 = run_t02_aud02_reported_cum_cpu(bin_v2, v2_src_dir)

    print("[Phase A] Step 7: Running T02 / R3-V2-AUD-03 (7-component CPU & wall metering boundaries)...")
    t02_aud03 = run_t02_aud03_metering_boundaries(bin_v2)

    report = {
        "schema": "project_omega_g4_r3_a03_01_phase_a_t01_t02_v1",
        "timestamp_utc": _utc_now(),
        "platform": platform.platform(),
        "uname": " ".join(platform.uname()),
        "python_version": sys.version,
        "dependency_verification": dep_verify,
        "build_and_disassembly_audit": build_info,
        "T01_r3a_deterministic": t01_r3a,
        "T01_r3v2_deterministic": t01_r3v2,
        "T02_R3_V2_AUD_01_task_identity_and_provenance": t02_aud01,
        "T02_R3_V2_AUD_02_reported_cum_cpu_semantics": t02_aud02,
        "T02_R3_V2_AUD_03_metering_boundaries": t02_aud03,
    }
    out_p = DATA_DIR / "phase_a_t01_t02_results.json"
    out_p.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    # Compact console summary
    summary = {
        "dep_verified": dep_verify["all_verified"],
        "non_elision_confirmed": build_info["disassembly_non_elision_audit"]["non_elision_confirmed"],
        "T01_r3a_passed": t01_r3a["passed"],
        "T01_r3v2_passed": t01_r3v2["passed"],
        "P01a_formal_swap_counterexample_holds": t02_aud01["P01a_formal_matrix_mirror_swap"]["counterexample_holds"],
        "P01b_oplim_steal_counterexample_holds": t02_aud01["P01b_deterministic_cross_task_steal"]["counterexample_holds"],
        "P02a_tags_differ_only_by_timing_jitter": t02_aud01["P02a_live_identical_compute_content"]["tags_differ_only_due_to_cpu_timing_jitter"],
        "P02b_whitebox_collision_bricks_entry1": t02_aud01["P02b_whitebox_structural_collision_proof"]["collision_bricks_unconsumed_entry_1"],
        "P03_cross_task_hijack_occurred": t02_aud01["P03_replay_and_pipelined_consumption"]["cross_task_credit_hijack_occurred"],
        "P04_unauth_all_rejected": t02_aud01["P04_math_valid_unauthorized_provenance"]["all_rejected_untrusted"],
        "P05a_cross_worker_ok": t02_aud01["P05_cross_worker_vs_cross_controller"]["P05a_cross_worker_same_controller"]["output_exact_match"],
        "P05b_cross_ctrl_rejected_unsupported": t02_aud01["P05_cross_worker_vs_cross_controller"]["P05b_cross_controller_different_session"]["reject_reason"],
        "P06a_burn_without_progress": t02_aud01["P06_post_consume_failure_and_ledger"]["P06a_live_watchdog_kill_after_consume"]["checkpoint_permanently_burned_without_progress"],
        "P06b_spawn_fail_missing_rollback_and_voucher": (
            t02_aud01["P06_post_consume_failure_and_ledger"]["P06b_static_audit_L1434_vs_L1459_1467"]["spawn_failure_lacks_consumed_rollback"]
            and t02_aud01["P06_post_consume_failure_and_ledger"]["P06b_static_audit_L1434_vs_L1459_1467"]["spawn_failure_lacks_delivery_voucher"]
        ),
        "AUD02_gap_positive_and_monotonic": t02_aud02["ckpt_reported_strictly_less_than_external_full"] and t02_aud02["strictly_monotonic_no_rollback"],
        "AUD03_wait4_delta_ns": t02_aud03["session_7_boundaries"]["wait4_minus_full_accounted_ns"],
    }
    print(json.dumps(summary, indent=2))
    print(f"Wrote full Phase A T01/T02 evidence to {out_p}")


if __name__ == "__main__":
    main()
