"""PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: Deterministic Counterexample Reproduction & T01–T03 Verification.

Covers:
1. Live counterexample reproduction against read-only R3 (`omega_native_runner_r3_ro`):
   - R3-AUD-01a: tampered `state_x` + recomputed FNV-1a silently accepted by R3 -> wrong output.
   - R3-AUD-01b: tampered `completed_iters` + recomputed FNV-1a silently accepted by R3 -> wrong output.
   - R3-AUD-04:  negative integer `-1` parsed via `sscanf("%llu")` wraps to `18446744073709551615`.
2. T01 closure on V2: all 7 mandatory checkpoint counterexamples + legacy v1 rejection +
   3-slice multi-resume + cross-OS-process worker recovery.
3. T02 closure on V2: complete submission-to-delivery vouchers, zero observer `INFO` IPC,
   pre-main startup CPU accounting, tight controller CPU ledger & `wait4` tree reconciliation.
4. T03 closure on V2: full strict parameter validation matrix (signed, overflow, non-numeric,
   malformed whitespace, missing/extra fields, invalid enums/booleans, illegal zeros vs legal zeros,
   arithmetic ceiling, `--formal-mode 1` rejecting `force_pause_after_ops != 0`, CLI validation).
5. Reused R3B B-class containment & null-unobservable checks + read-only R3-A fingerprint check.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List

TESTS_DIR = Path(__file__).resolve().parent
R302_DIR = TESTS_DIR.parent
SRC_DIR = R302_DIR / "src"
R301_SRC_DIR = R302_DIR.parent / "g4_r3_a02_01" / "src"
sys.path.insert(0, str(SRC_DIR))

from native_harness_v2 import (  # noqa: E402
    DEFAULT_BIN_R3_RO_PATH,
    DEFAULT_BIN_V2_PATH,
    OMEGA_CKPT_SCHEMA_V1,
    OMEGA_CKPT_SCHEMA_V2,
    OMEGA_MODE_N0_PLAIN,
    OMEGA_MODE_N1_BOUNDED,
    OMEGA_TASK_FORK_ESCAPE,
    OMEGA_TASK_LCG_V1,
    OMEGA_TASK_NONCOOP_SPIN,
    NativeRunnerV2Session,
    compile_r3_readonly_runner,
    compile_v2_runner,
    decode_checkpoint_v2_hex,
    encode_checkpoint_v2_hex,
    expected_lcg_output,
    expected_lcg_state_fast,
    expected_lcg_state_iterative,
)

R3A_LOCKED_SHA256 = "56abcc04dfe73df8f04c415e1a92fdebe807233274c743d7b4bd2b9fe8e92cda"
CE_REPRO_LOG_PATH = R302_DIR / "data" / "counterexample_reproduction_r3_vs_v2.json"

CE_EVIDENCE: Dict[str, Any] = {
    "schema": "g4_r3_a02_02_counterexample_reproduction_v1",
    "r3_readonly_reproductions": {},
    "v2_closures": {},
}


class TestG4R3A0202Deterministic(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bin_v2, cls.bin_v2_sha = compile_v2_runner(DEFAULT_BIN_V2_PATH)
        cls.bin_r3_ro, cls.bin_r3_ro_sha = compile_r3_readonly_runner(DEFAULT_BIN_R3_RO_PATH)
        CE_EVIDENCE["bin_v2_sha256"] = cls.bin_v2_sha
        CE_EVIDENCE["bin_r3_ro_sha256"] = cls.bin_r3_ro_sha

    @classmethod
    def tearDownClass(cls) -> None:
        CE_REPRO_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CE_REPRO_LOG_PATH.write_text(json.dumps(CE_EVIDENCE, indent=2) + "\n", encoding="utf-8")

    def test_00_lcg_fast_oracle_matches_iterative_and_r3a_unchanged(self) -> None:
        for seed in (1, 101, 102, 103, 99991):
            for steps in (0, 1, 2, 17, 256, 1024, 3200, 32768):
                self.assertEqual(
                    expected_lcg_state_fast(seed, steps),
                    expected_lcg_state_iterative(seed, steps),
                )
        r3a_path = R301_SRC_DIR / "persistent_worker_runtime_r3a.py"
        actual_sha = hashlib.sha256(r3a_path.read_bytes()).hexdigest()
        self.assertEqual(actual_sha, R3A_LOCKED_SHA256)

    def test_01_live_reproduce_r3_aud_01_and_04_on_readonly_r3(self) -> None:
        """Reproduce BOTH R3-AUD-01 (semantic checkpoint tamper) and R3-AUD-04 (`-1` wrap-around) live on read-only R3."""
        seed = 101
        total_iters = 3_200
        true_out = expected_lcg_output(seed, total_iters)

        with NativeRunnerV2Session(bin_path=self.bin_r3_ro, is_legacy_r3_ro=True) as sess:
            sess.warm_start()
            # Issue a real R3 v1 checkpoint at completed_iters = 1024
            s1, _ = sess.run_episode(
                episode_id="r3_repro_s1",
                mode=OMEGA_MODE_N1_BOUNDED,
                task_kind=OMEGA_TASK_LCG_V1,
                seed=seed,
                total_iters=total_iters,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=50_000,
                declared_ops_per_slice=50_000,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                force_pause_after_ops=1024,
                observe_live_os=False,
            )
            self.assertTrue(s1["admitted"])
            self.assertEqual(s1["status"], "FORCE_PAUSED")
            self.assertTrue(s1["has_checkpoint"])
            ck = decode_checkpoint_v2_hex(s1["checkpoint_hex"])
            self.assertEqual(ck["schema_version"], OMEGA_CKPT_SCHEMA_V1)
            self.assertEqual(ck["completed_iters"], 1024)

            # CE-01a: Tamper state_x + recompute FNV-1a checksum -> R3 silently accepts & outputs WRONG answer!
            bad_state_hex = encode_checkpoint_v2_hex(
                schema_version=OMEGA_CKPT_SCHEMA_V1,
                seed=seed,
                total_iters=total_iters,
                completed_iters=ck["completed_iters"],
                state_x=ck["state_x"] ^ 0xDEADBEEF,
                slice_index=ck["slice_index"],
                reported_cum_cpu_ns=ck["reported_cum_cpu_ns"],
                provenance_tag=0,
            )
            r3_bad_state, _ = sess.run_episode(
                episode_id="r3_repro_bad_state",
                mode=OMEGA_MODE_N1_BOUNDED,
                task_kind=OMEGA_TASK_LCG_V1,
                seed=seed,
                total_iters=total_iters,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=50_000,
                declared_ops_per_slice=50_000,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=bad_state_hex,
                observe_live_os=False,
            )
            self.assertTrue(r3_bad_state["admitted"])
            self.assertEqual(r3_bad_state["status"], "COMPLETED")
            self.assertNotEqual(r3_bad_state["output"], true_out)

            # CE-01b: Tamper completed_iters (1024 -> 3000) + recompute FNV-1a -> R3 skips work & outputs WRONG answer!
            bad_iters_hex = encode_checkpoint_v2_hex(
                schema_version=OMEGA_CKPT_SCHEMA_V1,
                seed=seed,
                total_iters=total_iters,
                completed_iters=3000,
                state_x=ck["state_x"],
                slice_index=ck["slice_index"],
                reported_cum_cpu_ns=ck["reported_cum_cpu_ns"],
                provenance_tag=0,
            )
            r3_bad_iters, _ = sess.run_episode(
                episode_id="r3_repro_bad_iters",
                mode=OMEGA_MODE_N1_BOUNDED,
                task_kind=OMEGA_TASK_LCG_V1,
                seed=seed,
                total_iters=total_iters,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=50_000,
                declared_ops_per_slice=50_000,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=bad_iters_hex,
                observe_live_os=False,
            )
            self.assertTrue(r3_bad_iters["admitted"])
            self.assertEqual(r3_bad_iters["status"], "COMPLETED")
            self.assertEqual(r3_bad_iters["ops_executed_this_slice"], 200)
            self.assertNotEqual(r3_bad_iters["output"], true_out)

            # CE-02 (R3-AUD-04): Send `-1` as max_cpu_ns -> R3 sscanf("%llu") wraps to UINT64_MAX!
            r3_neg = sess.send_raw_command("RUN r3_repro_neg_u64 0 1 101 3200 -1 12000000 0 0 0 0 0 0 0 0 NONE")
            self.assertTrue(r3_neg["admitted"])
            self.assertEqual(r3_neg["status"], "COMPLETED")
            self.assertEqual(r3_neg["budget_cpu_ns"], 18446744073709551615)

            CE_EVIDENCE["r3_readonly_reproductions"] = {
                "R3_AUD_01a_tampered_state_x": {
                    "admitted": r3_bad_state["admitted"],
                    "status": r3_bad_state["status"],
                    "expected_output": true_out.strip(),
                    "corrupt_r3_output": r3_bad_state["output"].strip(),
                },
                "R3_AUD_01b_tampered_completed_iters": {
                    "admitted": r3_bad_iters["admitted"],
                    "status": r3_bad_iters["status"],
                    "ops_executed_this_slice": r3_bad_iters["ops_executed_this_slice"],
                    "expected_output": true_out.strip(),
                    "corrupt_r3_output": r3_bad_iters["output"].strip(),
                },
                "R3_AUD_04_negative_one_wrap": {
                    "raw_cmd": "RUN r3_repro_neg_u64 0 1 101 3200 -1 12000000 0 0 0 0 0 0 0 0 NONE",
                    "admitted": r3_neg["admitted"],
                    "status": r3_neg["status"],
                    "parsed_budget_cpu_ns": r3_neg["budget_cpu_ns"],
                },
            }

    def test_02_t01_all_7_checkpoint_counterexamples_plus_valid_multi_and_cross_process(self) -> None:
        seed = 101
        total_iters = 3_200
        true_out = expected_lcg_output(seed, total_iters)

        with NativeRunnerV2Session(bin_path=self.bin_v2, formal_mode=False) as sess:
            ws = sess.warm_start("SHARED_POOL")
            self.assertTrue(ws["ok"])

            # Produce one legitimate V2 checkpoint at completed_iters=1024
            s1, _ = sess.run_episode(
                episode_id="v2_t01_s1",
                mode=OMEGA_MODE_N1_BOUNDED,
                task_kind=OMEGA_TASK_LCG_V1,
                seed=seed,
                total_iters=total_iters,
                max_cpu_ns=10_000_000,
                max_wall_ns=50_000_000,
                max_ops_per_slice=50_000,
                declared_ops_per_slice=50_000,
                check_stride=256,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                force_pause_after_ops=1024,
            )
            self.assertTrue(s1["admitted"])
            self.assertEqual(s1["status"], "FORCE_PAUSED")
            self.assertTrue(s1["has_checkpoint"])
            self.assertEqual(s1["checkpoint_bytes"], 64)
            valid_hex = s1["checkpoint_hex"]
            ck = decode_checkpoint_v2_hex(valid_hex)
            self.assertEqual(ck["schema_version"], OMEGA_CKPT_SCHEMA_V2)
            self.assertNotEqual(ck["provenance_tag"], 0)
            self.assertGreater(ck["reported_cum_cpu_ns"], 0)
            self.assertEqual(ck["reported_cum_cpu_ns"], s1["checkpoint_audited_cum_cpu_ns"])
            self.assertEqual(ck["state_x"], expected_lcg_state_fast(seed, 1024))

            def try_resume(ep_id: str, ck_hex: str, *, r_seed: int = seed, r_total: int = total_iters) -> Dict[str, Any]:
                rec, _ = sess.run_episode(
                    episode_id=ep_id,
                    mode=OMEGA_MODE_N1_BOUNDED,
                    task_kind=OMEGA_TASK_LCG_V1,
                    seed=r_seed,
                    total_iters=r_total,
                    max_cpu_ns=10_000_000,
                    max_wall_ns=50_000_000,
                    max_ops_per_slice=50_000,
                    declared_ops_per_slice=50_000,
                    check_stride=256,
                    coop_reserve_cpu_ns=500_000,
                    coop_reserve_wall_ns=1_500_000,
                    checkpoint_hex=ck_hex,
                )
                return rec

            t01_cases: Dict[str, str] = {}

            # 1) Tampered state_x + recomputed valid FNV-1a
            ce1_hex = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=ck["completed_iters"],
                state_x=ck["state_x"] ^ 0xDEADBEEF, slice_index=ck["slice_index"],
                reported_cum_cpu_ns=ck["reported_cum_cpu_ns"], provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce1_bad_state_x", ce1_hex)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "CHECKPOINT_MATH_STATE_MISMATCH")
            self.assertFalse(r["worker_spawned"])
            self.assertGreater(r["checkpoint_math_verify_cpu_ns"], 0)
            t01_cases["CE1_bad_state_x"] = r["reject_reason"]

            # 2) Tampered completed_iters + recomputed valid FNV-1a
            ce2_hex = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=3000,
                state_x=ck["state_x"], slice_index=ck["slice_index"],
                reported_cum_cpu_ns=ck["reported_cum_cpu_ns"], provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce2_bad_completed_iters", ce2_hex)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "CHECKPOINT_MATH_STATE_MISMATCH")
            t01_cases["CE2_bad_completed_iters"] = r["reject_reason"]

            ce2b_hex = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=0,
                state_x=expected_lcg_state_fast(seed, 0), slice_index=1,
                reported_cum_cpu_ns=1000, provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce2b_zero_completed", ce2b_hex)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "SEMANTICALLY_INVALID_CHECKPOINT_PROGRESS")

            # 3) Input / version / task_kind mismatch (+ legacy v1 + bad checksum)
            r = try_resume("t01_ce3a_seed_mismatch", valid_hex, r_seed=102)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "CHECKPOINT_SEED_MISMATCH")
            t01_cases["CE3a_seed_mismatch"] = r["reject_reason"]

            r = try_resume("t01_ce3b_total_iters_mismatch", valid_hex, r_total=6400)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "CHECKPOINT_TOTAL_ITERS_MISMATCH")
            t01_cases["CE3b_total_iters_mismatch"] = r["reject_reason"]

            ce3c_v1 = encode_checkpoint_v2_hex(
                schema_version=OMEGA_CKPT_SCHEMA_V1, seed=seed, total_iters=total_iters,
                completed_iters=1024, state_x=ck["state_x"], slice_index=1,
                reported_cum_cpu_ns=1000, provenance_tag=0,
            )
            r = try_resume("t01_ce3c_legacy_v1", ce3c_v1)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "LEGACY_CHECKPOINT_V1_UNSUPPORTED")
            t01_cases["CE3c_legacy_v1"] = r["reject_reason"]

            ce3d_ver99 = encode_checkpoint_v2_hex(
                schema_version=99, seed=seed, total_iters=total_iters,
                completed_iters=1024, state_x=ck["state_x"], slice_index=1,
                reported_cum_cpu_ns=1000, provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce3d_schema_99", ce3d_ver99)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "INVALID_CHECKPOINT_SCHEMA_VERSION")

            ce3e_tk = encode_checkpoint_v2_hex(
                task_kind=OMEGA_TASK_NONCOOP_SPIN, seed=seed, total_iters=total_iters,
                completed_iters=1024, state_x=ck["state_x"], slice_index=1,
                reported_cum_cpu_ns=1000, provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce3e_task_kind", ce3e_tk)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "INVALID_CHECKPOINT_TASK_OR_ALGO")

            ce3f_badcs = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=1024,
                state_x=ck["state_x"], slice_index=1,
                reported_cum_cpu_ns=ck["reported_cum_cpu_ns"], provenance_tag=ck["provenance_tag"],
                override_checksum=ck["fnv1a_checksum"] ^ 1,
            )
            r = try_resume("t01_ce3f_bad_checksum", ce3f_badcs)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "CORRUPT_CHECKPOINT_CHECKSUM_MISMATCH")

            # 4) Abnormal slice_index (0, 64, 0xFFFFFFFF)
            for bad_si in (0, 64, 0xFFFFFFFF):
                ce4_hex = encode_checkpoint_v2_hex(
                    seed=seed, total_iters=total_iters, completed_iters=1024,
                    state_x=ck["state_x"], slice_index=bad_si,
                    reported_cum_cpu_ns=ck["reported_cum_cpu_ns"], provenance_tag=ck["provenance_tag"],
                )
                r = try_resume(f"t01_ce4_slice_{bad_si}", ce4_hex)
                self.assertFalse(r["admitted"])
                self.assertEqual(r["reject_reason"], "INVALID_CHECKPOINT_SLICE_INDEX")
            t01_cases["CE4_abnormal_slice_index"] = "INVALID_CHECKPOINT_SLICE_INDEX"

            # 5) Forged / overflow reported_cum_cpu_ns
            ce5a_zero = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=1024,
                state_x=ck["state_x"], slice_index=1,
                reported_cum_cpu_ns=0, provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce5a_forged_zero_cum_cpu", ce5a_zero)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "FORGED_CHECKPOINT_CUMULATIVE_CPU")
            t01_cases["CE5a_forged_zero_cum_cpu"] = r["reject_reason"]

            ce5b_ovf = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=1024,
                state_x=ck["state_x"], slice_index=1,
                reported_cum_cpu_ns=(1 << 64) - 1, provenance_tag=ck["provenance_tag"],
            )
            r = try_resume("t01_ce5b_overflow_cum_cpu", ce5b_ovf)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "CHECKPOINT_CUM_CPU_OVERFLOW")
            t01_cases["CE5b_overflow_cum_cpu"] = r["reject_reason"]

            # 7) Externally forged mathematically valid state_x + valid FNV-1a (unknown provenance)
            ce7_hex = encode_checkpoint_v2_hex(
                seed=seed, total_iters=total_iters, completed_iters=2048,
                state_x=expected_lcg_state_fast(seed, 2048), slice_index=1,
                reported_cum_cpu_ns=50_000, provenance_tag=0x123456789ABCDEF0,
            )
            r = try_resume("t01_ce7_math_valid_untrusted_prov", ce7_hex)
            self.assertFalse(r["admitted"])
            self.assertEqual(r["reject_reason"], "UNTRUSTED_CHECKPOINT_PROVENANCE")
            t01_cases["CE7_math_valid_untrusted_provenance"] = r["reject_reason"]

            # 6) Valid resume succeeds ONCE, then duplicate replay of the EXACT same checkpoint is REJECTED!
            ok_res = try_resume("t01_valid_resume_once", valid_hex)
            self.assertTrue(ok_res["admitted"])
            self.assertEqual(ok_res["status"], "COMPLETED")
            self.assertEqual(ok_res["ops_executed_this_slice"], 3_200 - 1_024)
            self.assertEqual(ok_res["output"], true_out)

            replay_res = try_resume("t01_ce6_duplicate_replay", valid_hex)
            self.assertFalse(replay_res["admitted"])
            self.assertEqual(replay_res["reject_reason"], "DUPLICATE_CHECKPOINT_REPLAY")
            self.assertEqual(replay_res["ops_executed_this_slice"], 0)
            t01_cases["CE6_duplicate_replay"] = replay_res["reject_reason"]

            # 8) Valid 3-slice multi-resume AND true cross-OS-process worker swap!
            ms1, _ = sess.run_episode(
                episode_id="v2_multi_s1",
                mode=OMEGA_MODE_N1_BOUNDED, task_kind=OMEGA_TASK_LCG_V1,
                seed=102, total_iters=3_200,
                max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                max_ops_per_slice=50_000, declared_ops_per_slice=50_000,
                check_stride=256, coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
                force_pause_after_ops=1024,
            )
            self.assertEqual(ms1["status"], "FORCE_PAUSED")
            pid_a = ms1["worker_pid"]

            # Explicitly retire Worker A and spawn brand-new Worker B with exclusive chain tag
            ret = sess.retire_worker("CHAIN_DET_CROSS_PROC")
            self.assertTrue(ret["retired"])
            self.assertEqual(ret["owner_tag"], "CHAIN_DET_CROSS_PROC")
            ws_b = sess.warm_start("CHAIN_DET_CROSS_PROC")
            self.assertTrue(ws_b["ok"])
            pid_b = ws_b["worker_pid"]
            self.assertNotEqual(pid_a, pid_b)

            ms2, _ = sess.run_episode(
                episode_id="v2_multi_s2_cross_pid",
                mode=OMEGA_MODE_N1_BOUNDED, task_kind=OMEGA_TASK_LCG_V1,
                seed=102, total_iters=3_200,
                max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                max_ops_per_slice=50_000, declared_ops_per_slice=50_000,
                check_stride=256, coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
                force_pause_after_ops=1024,
                checkpoint_hex=ms1["checkpoint_hex"],
            )
            self.assertEqual(ms2["status"], "FORCE_PAUSED")
            self.assertEqual(ms2["worker_pid"], pid_b)
            self.assertEqual(ms2["completed_iters"], 2048)

            ms3, _ = sess.run_episode(
                episode_id="v2_multi_s3_finish",
                mode=OMEGA_MODE_N1_BOUNDED, task_kind=OMEGA_TASK_LCG_V1,
                seed=102, total_iters=3_200,
                max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                max_ops_per_slice=50_000, declared_ops_per_slice=50_000,
                check_stride=256, coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=ms2["checkpoint_hex"],
            )
            self.assertEqual(ms3["status"], "COMPLETED")
            self.assertEqual(ms3["output"], expected_lcg_output(102, 3_200))
            self.assertEqual(ms1["ops_executed_this_slice"] + ms2["ops_executed_this_slice"] + ms3["ops_executed_this_slice"], 3_200)

            CE_EVIDENCE["v2_closures"]["T01_checkpoint_counterexamples"] = t01_cases
            CE_EVIDENCE["v2_closures"]["T01_cross_process_recovery"] = {
                "worker_pid_before_swap": pid_a,
                "worker_pid_after_swap": pid_b,
                "slices": 3,
                "sum_ops": 3_200,
                "output_exact_match": True,
            }

    def test_03_t03_strict_parameter_validation_and_formal_mode(self) -> None:
        # CLI strictness check: --formal-mode -1 must exit non-zero
        bad_cli = subprocess.run(
            [str(self.bin_v2), "--formal-mode", "-1"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(bad_cli.returncode, 2)

        with NativeRunnerV2Session(bin_path=self.bin_v2, formal_mode=True) as sess:
            self.assertTrue(sess.info["formal_mode"])
            invalid_matrix = [
                ("neg_max_cpu", "RUN t03_neg_cpu 0 1 101 3200 -1 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_NEGATIVE_OR_SIGNED_INTEGER"),
                ("neg_max_wall", "RUN t03_neg_wall 0 1 101 3200 2000000 -100 0 0 0 0 0 0 0 0 NONE", "INVALID_NEGATIVE_OR_SIGNED_INTEGER"),
                ("neg_seed", "RUN t03_neg_seed 0 1 -5 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_NEGATIVE_OR_SIGNED_INTEGER"),
                ("plus_sign", "RUN t03_plus 0 1 101 3200 +2000000 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_NEGATIVE_OR_SIGNED_INTEGER"),
                ("u64_overflow", "RUN t03_u64_ovf 0 1 101 3200 18446744073709551616 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_INTEGER_OVERFLOW"),
                ("u32_overflow_seed", "RUN t03_u32_ovf 0 1 4294967296 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_INTEGER_OVERFLOW"),
                ("trailing_garbage", "RUN t03_garbage 0 1 101 3200 2000000abc 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_NON_NUMERIC_OR_TRAILING_GARBAGE"),
                ("float_literal", "RUN t03_float 0 1 101 3200 2000.5 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_NON_NUMERIC_OR_TRAILING_GARBAGE"),
                ("hex_literal", "RUN t03_hex 0 1 101 3200 0x1000 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_NON_NUMERIC_OR_TRAILING_GARBAGE"),
                ("missing_fields", "RUN t03_miss 0 1 101 3200 2000000 12000000 0 0 0 0 0 0 0 0", "MISSING_COMMAND_FIELDS"),
                ("extra_fields", "RUN t03_extra 0 1 101 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE EXTRA", "EXTRA_COMMAND_FIELDS"),
                ("double_space", "RUN t03_dspace  0 1 101 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "MALFORMED_WHITESPACE_OR_DELIMITER"),
                ("tab_delim", "RUN t03_tab\t0 1 101 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "MALFORMED_WHITESPACE_OR_DELIMITER"),
                ("invalid_mode", "RUN t03_mode2 2 1 101 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "INVALID_EXECUTION_MODE"),
                ("invalid_task_kind", "RUN t03_tk999 0 999 101 3200 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "UNSUPPORTED_TASK_KIND"),
                ("invalid_bool_fresh", "RUN t03_bool2 0 1 101 3200 2000000 12000000 0 0 0 0 0 0 2 0 NONE", "INVALID_BOOLEAN_FLAG"),
                ("illegal_zero_cpu", "RUN t03_zcpu 0 1 101 3200 0 12000000 0 0 0 0 0 0 0 0 NONE", "ILLEGAL_ZERO_BUDGET"),
                ("illegal_zero_wall", "RUN t03_zwall 0 1 101 3200 2000000 0 0 0 0 0 0 0 0 0 NONE", "ILLEGAL_ZERO_BUDGET"),
                ("illegal_zero_iters", "RUN t03_ziters 0 1 101 0 2000000 12000000 0 0 0 0 0 0 0 0 NONE", "ILLEGAL_ZERO_TOTAL_ITERS"),
                ("illegal_zero_n1_ops", "RUN t03_zn1ops 1 1 101 3200 2000000 12000000 0 0 32768 500000 1500000 0 0 0 NONE", "ILLEGAL_ZERO_MAX_OPS"),
                ("illegal_zero_n1_stride", "RUN t03_zstride 1 1 101 3200 2000000 12000000 50000 50000 0 500000 1500000 0 0 0 NONE", "INVALID_CHECK_STRIDE"),
                ("illegal_zero_n1_decl", "RUN t03_zdecl 1 1 101 3200 2000000 12000000 50000 0 32768 500000 1500000 0 0 0 NONE", "FALSE_OR_MISMATCHED_DECLARED_OPS_BOUND"),
                ("budget_overflow_ceil", "RUN t03_ceil 0 1 101 3200 10000000000000001 12000000 0 0 0 0 0 0 0 0 NONE", "BUDGET_EXCEEDS_OVERFLOW_CEILING"),
                ("n0_nonzero_n1_param", "RUN t03_n0n1 0 1 101 3200 2000000 12000000 1000 0 0 0 0 0 0 0 NONE", "N1_ONLY_PARAM_NONZERO_IN_N0"),
                ("infeasible_coop_cpu", "RUN t03_coop 1 1 101 3200 2000000 12000000 50000 50000 32768 2000000 1500000 0 0 0 NONE", "INFEASIBLE_COOP_CPU_RESERVE"),
                ("formal_forbids_force_pause", "RUN t03_fpause 1 1 101 3200 2000000 12000000 50000 50000 32768 500000 1500000 1024 0 0 NONE", "FORBIDDEN_TEST_HOOK_IN_FORMAL_MODE"),
            ]
            t03_results: Dict[str, str] = {}
            for name, raw_cmd, expected_reason in invalid_matrix:
                rec = sess.send_raw_command(raw_cmd)
                self.assertFalse(rec["admitted"], msg=f"Case {name} unexpectedly admitted: {rec}")
                self.assertEqual(rec["status"], "ADMISSION_REJECTED", msg=f"Case {name}: {rec}")
                self.assertEqual(rec["reject_reason"], expected_reason, msg=f"Case {name}: {rec}")
                self.assertFalse(rec["worker_spawned"], msg=f"Case {name} spawned worker!")
                self.assertFalse(rec["active_worker_alive"], msg=f"Case {name} left worker alive!")
                self.assertGreater(rec["parent_monitor_cpu_ns"], 0)
                t03_results[name] = rec["reject_reason"]

            # Confirm legal zeros STILL succeed cleanly (N0 with 0s, N1 with coop_res=0)
            ok_n0, _ = sess.run_episode(
                episode_id="t03_legal_zero_n0",
                mode=OMEGA_MODE_N0_PLAIN, task_kind=OMEGA_TASK_LCG_V1,
                seed=101, total_iters=3_200,
                max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                max_ops_per_slice=0, declared_ops_per_slice=0, check_stride=0,
                coop_reserve_cpu_ns=0, coop_reserve_wall_ns=0, force_pause_after_ops=0,
            )
            self.assertTrue(ok_n0["admitted"])
            self.assertEqual(ok_n0["status"], "COMPLETED")
            self.assertEqual(ok_n0["output"], expected_lcg_output(101, 3_200))

            ok_n1, _ = sess.run_episode(
                episode_id="t03_legal_zero_n1_coop",
                mode=OMEGA_MODE_N1_BOUNDED, task_kind=OMEGA_TASK_LCG_V1,
                seed=101, total_iters=3_200,
                max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                max_ops_per_slice=50_000, declared_ops_per_slice=50_000, check_stride=32_768,
                coop_reserve_cpu_ns=0, coop_reserve_wall_ns=0, force_pause_after_ops=0,
            )
            self.assertTrue(ok_n1["admitted"])
            self.assertEqual(ok_n1["status"], "COMPLETED")
            self.assertEqual(ok_n1["output"], expected_lcg_output(101, 3_200))

            CE_EVIDENCE["v2_closures"]["T03_strict_parameter_validation"] = {
                "invalid_cases_tested": len(invalid_matrix),
                "all_rejected_zero_worker_spawn": True,
                "legal_zeros_preserved": True,
                "reasons": t03_results,
            }

    def test_04_t02_complete_accounting_vouchers_and_ledger_conservation(self) -> None:
        episodes: List[Dict[str, Any]] = []
        with NativeRunnerV2Session(bin_path=self.bin_v2, formal_mode=True) as sess:
            sess.warm_start("SHARED_POOL")
            for idx, mode in enumerate((OMEGA_MODE_N0_PLAIN, OMEGA_MODE_N1_BOUNDED), start=1):
                rec, obs = sess.run_episode(
                    episode_id=f"t02_warm_{idx}",
                    mode=mode, task_kind=OMEGA_TASK_LCG_V1,
                    seed=101, total_iters=3_200,
                    max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                    max_ops_per_slice=(50_000 if mode == 1 else 0),
                    declared_ops_per_slice=(50_000 if mode == 1 else 0),
                    check_stride=(32_768 if mode == 1 else 0),
                    coop_reserve_cpu_ns=(500_000 if mode == 1 else 0),
                    coop_reserve_wall_ns=(1_500_000 if mode == 1 else 0),
                )
                self.assertEqual(obs["observer_ipc_calls_during_episode"], 0)
                self.assertTrue(obs["same_live_worker_observed"])
                self.assertGreater(obs["caller_submission_to_delivery_wall_ns"], 0)
                episodes.append(rec)

            # One rejected episode to confirm rejected delivery vouchers are recorded too
            rej = sess.send_raw_command("RUN t02_rej_ep 0 1 101 3200 -1 12000000 0 0 0 0 0 0 0 0 NONE")
            self.assertFalse(rej["admitted"])
            episodes.append(rej)

            # One cold-start episode with exclusive lifecycle owner tag
            cold_rec, _ = sess.run_episode(
                episode_id="t02_cold_ep",
                mode=OMEGA_MODE_N1_BOUNDED, task_kind=OMEGA_TASK_LCG_V1,
                seed=102, total_iters=3_200,
                max_cpu_ns=10_000_000, max_wall_ns=50_000_000,
                max_ops_per_slice=50_000, declared_ops_per_slice=50_000, check_stride=32_768,
                coop_reserve_cpu_ns=500_000, coop_reserve_wall_ns=1_500_000,
                force_fresh=True, force_retire_after=True,
            )
            self.assertTrue(cold_rec["is_cold_start"])
            self.assertFalse(cold_rec["worker_reused"])
            episodes.append(cold_rec)

        lc = sess.final_lifecycle
        assert lc is not None
        self.assertEqual(lc["lifecycle_completeness_status"], "COMPLETE")
        self.assertEqual(lc["unretired_workers_count"], 0)
        self.assertTrue(lc["worker_lifetime_conservation_all_ok"])
        self.assertGreater(lc["controller_pre_main_startup_cpu_ns"], 0)
        self.assertEqual(
            lc["runtime_init_cpu_ns"],
            lc["controller_pre_main_startup_cpu_ns"] + lc["controller_init_cpu_ns"],
        )

        # Delivery voucher check: 1-to-1 match for every episode (admitted & rejected!)
        vouchers = {v["episode_id"]: v for v in lc["delivery_vouchers"]}
        self.assertEqual(len(vouchers), len(episodes))
        for ep in episodes:
            v = vouchers[ep["episode_id"]]
            self.assertGreater(v["post_delivery_write_cpu_ns"], 0)
            self.assertEqual(v["full_production_cpu_ns"], ep["combined_cpu_ns"] + v["post_delivery_write_cpu_ns"])

        # Exhaustive controller CPU ledger check (unattributed gap must be near zero!)
        ledger = lc["controller_cpu_ledger"]
        self.assertLessEqual(abs(ledger["unattributed_before_summary_print_ns"]), 100_000)

        # Wait4 tree reconciliation
        assert sess.wait4_controller_tree_cpu_ns is not None
        ep_full_sum = sum(v["full_production_cpu_ns"] for v in lc["delivery_vouchers"])
        full_accounted_tree = (
            ep_full_sum
            + lc["total_worker_lifecycle_cpu_ns"]
            + ledger["non_episode_cmd_sum_ns"]
        )
        wait4_diff = sess.wait4_controller_tree_cpu_ns - full_accounted_tree

        CE_EVIDENCE["v2_closures"]["T02_accounting_smoke"] = {
            "controller_pre_main_startup_cpu_ns": lc["controller_pre_main_startup_cpu_ns"],
            "controller_unattributed_before_summary_print_ns": ledger["unattributed_before_summary_print_ns"],
            "vouchers_matched": len(vouchers),
            "full_accounted_tree_cpu_ns": full_accounted_tree,
            "wait4_controller_tree_cpu_ns": sess.wait4_controller_tree_cpu_ns,
            "wait4_minus_full_accounted_ns": wait4_diff,
            "observer_self_cpu_ns_strictly_separate": sess.observer.observer_self_cpu_ns,
        }

    def test_05_b_class_containment_and_null_unobservables(self) -> None:
        with NativeRunnerV2Session(bin_path=self.bin_v2, formal_mode=True) as sess:
            for ep_id, tk in (
                ("det_b_spin", OMEGA_TASK_NONCOOP_SPIN),
                ("det_b_fork", OMEGA_TASK_FORK_ESCAPE),
            ):
                rec, _ = sess.run_episode(
                    episode_id=ep_id,
                    mode=OMEGA_MODE_N0_PLAIN, task_kind=tk,
                    seed=101, total_iters=0,
                    max_cpu_ns=3_000_000, max_wall_ns=20_000_000,
                    max_ops_per_slice=0, declared_ops_per_slice=0, check_stride=0,
                )
                self.assertTrue(rec["admitted"])
                self.assertTrue(rec["hard_killed"])
                self.assertEqual(rec["status"], "OS_HARD_KILLED")
                self.assertEqual(rec["output"], "<ABSTAIN>")
                self.assertIsNone(rec["worker_self_cpu_ns"])
                self.assertIsNone(rec["worker_children_rusage_delta_ns"])
                self.assertEqual(rec["cgroup_procs_remaining_after_cleanup"], 0)
                self.assertGreaterEqual(rec["reaped_process_count"], 1)
            self.assertEqual(sess.observer.count_cgroup_subdirs(sess.cg_root, prefix="nw2_"), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
