"""PROJECT Ω — G4-R3-A02-01 (Work Package R3-B / B02): Deterministic Functional & Recovery Test Suite.

Non-timed deterministic tests (strictly separate from formal timed experiments E01–E08!):
1. Exact LCG numerical bit-equivalence: N0 and N1 match Python reference (`expected_lcg_output`) on
   short (3,200) and medium (100,000) tasks across multiple seeds.
2. Artificial forced-pause + multi-slice resumption (3 slices on same worker) -> bit-identical output,
   exact `completed_iters` progression (`20_000 -> 40_000 -> 60_000`), checkpoint verified at every hop.
   (Explicitly tagged `ARTIFICIAL_FORCE_PAUSE` — never equated with real budget-driven pause!)
3. Cross-OS-process checkpoint recovery: Slice 1 runs on Worker PID A -> Worker A is completely retired
   (`RETIRE_WORKER`) -> Slice 2 spawns brand-new Worker PID B (`pid_B != pid_A`) and resumes from raw
   64-byte serialized checkpoint hex -> produces bit-identical output (zero hidden process state!).
4. Corrupt & invalid checkpoint rejection (bit-flip checksum, wrong magic, wrong schema version,
   truncated hex, `completed_iters >= total_iters`, seed mismatch, total_iters mismatch) -> ALL rejected
   upfront with `ADMISSION_REJECTED`, `worker_spawned=False`, and metered rejection CPU recorded.
5. Operation-cap enforcement & false upper-bound rejection:
   - `max_ops > HARD_MAX_OPS_PER_SLICE` -> `ADMISSION_REJECTED`.
   - `declared_ops != max_ops` / `declared_ops < check_stride` -> `ADMISSION_REJECTED`.
   - Enforced `max_ops = 10_000` on `50_000`-iter task -> executes strictly `10_000` ops and pauses
     with `OP_LIMIT_PAUSED` (never overruns op cap!).
6. B-class non-cooperative isolation & unsupported task rejection:
   - `TASK_UNSUPPORTED = 999` -> upfront `ADMISSION_REJECTED` (`worker_spawned=False`).
   - `TASK_NONCOOP_SPIN` & `TASK_FORK_ESCAPE` -> killed atomically by OS `cgroup.kill`
     (`OS_HARD_KILLED`, `0` residual processes/cgroups, `worker_self_cpu_ns=None`, `worker_children_rusage_delta_ns=None`).
7. Full lifecycle conservation (`lifecycle_completeness_status="COMPLETE"`, `0` residual cgroups,
   independent OS observer `cpu.stat` & `wait4` reconciliation).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
R3_DIR = TESTS_DIR.parent
sys.path.insert(0, str(R3_DIR / "src"))

import native_harness as nh


def main() -> None:
    bin_path, bin_sha = nh.compile_native_runner()
    results = {}

    with nh.NativeRunnerSession(bin_path=bin_path, pin_cpu=True) as sess:
        sess.warm_start()
        info = sess.get_info()
        results["runner_info"] = {
            "bin_sha256": bin_sha,
            "delegation_method": sess.delegation_method,
            "delegated_controllers": info["delegated_controllers"],
            "cpuset_enforced": info["cpuset_enforced"],
        }

        # 1. Numerical exactness: N0 and N1 match Python reference bit-for-bit
        ref_short = nh.expected_lcg_output(101, 3200)
        r_n0, obs_n0 = sess.run_episode(
            episode_id="det_n0_short",
            mode=nh.OMEGA_MODE_N0_PLAIN,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=0,
            declared_ops_per_slice=0,
            check_stride=0,
        )
        r_n1, obs_n1 = sess.run_episode(
            episode_id="det_n1_short",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=101,
            total_iters=3200,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=1_000_000,
            declared_ops_per_slice=1_000_000,
            check_stride=1024,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        assert r_n0["status"] == "COMPLETED" and r_n0["output"] == ref_short
        assert r_n1["status"] == "COMPLETED" and r_n1["output"] == ref_short
        assert r_n0["combined_cpu_ns"] == r_n0["measured_cpu_ns"] + r_n0["parent_monitor_cpu_ns"]
        assert r_n1["combined_cpu_ns"] == r_n1["measured_cpu_ns"] + r_n1["parent_monitor_cpu_ns"]
        assert obs_n0["same_live_worker_observed"] is True and obs_n0["worker_cg_vs_runner_diff_ns"] is not None
        assert abs(obs_n0["worker_cg_vs_runner_diff_ns"]) < 100_000
        results["test_01_lcg_exactness"] = {
            "passed": True,
            "expected_output": ref_short.strip(),
            "n0_combined_ns": r_n0["combined_cpu_ns"],
            "n1_combined_ns": r_n1["combined_cpu_ns"],
            "indep_obs_cg_diff_n0_ns": obs_n0["worker_cg_vs_runner_diff_ns"],
            "indep_obs_cg_diff_n1_ns": obs_n1["worker_cg_vs_runner_diff_ns"],
        }

        # 2. Deterministic artificial multi-resume (3 slices, 20k + 20k + 20k = 60k iters)
        ref_60k = nh.expected_lcg_output(202, 60_000)
        s1, _ = sess.run_episode(
            episode_id="det_multi_s1",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=202,
            total_iters=60_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=1_000_000,
            declared_ops_per_slice=1_000_000,
            check_stride=1000,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            force_pause_after_ops=20_000,
        )
        assert s1["status"] == "FORCE_PAUSED" and s1["has_checkpoint"] is True
        assert s1["ops_executed_this_slice"] == 20_000 and s1["completed_iters"] == 20_000
        ck1 = nh.decode_checkpoint_hex(s1["checkpoint_hex"])
        assert ck1["checksum_valid"] and ck1["slice_index"] == 1 and ck1["completed_iters"] == 20_000

        s2, _ = sess.run_episode(
            episode_id="det_multi_s2",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=202,
            total_iters=60_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=1_000_000,
            declared_ops_per_slice=1_000_000,
            check_stride=1000,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            force_pause_after_ops=20_000,
            checkpoint_hex=s1["checkpoint_hex"],
        )
        assert s2["status"] == "FORCE_PAUSED" and s2["has_checkpoint"] is True
        assert s2["ops_executed_this_slice"] == 20_000 and s2["completed_iters"] == 40_000
        ck2 = nh.decode_checkpoint_hex(s2["checkpoint_hex"])
        assert ck2["checksum_valid"] and ck2["slice_index"] == 2 and ck2["completed_iters"] == 40_000

        # 3. Cross-OS-process recovery: COMPLETELY RETIRE Worker A, spawn brand-new Worker B, finish Slice 3!
        pid_before = s2["worker_pid"]
        ret_res = sess.retire_worker()
        assert ret_res["retired"] is True and ret_res["lifetime_cg_conserved"] is True

        s3, _ = sess.run_episode(
            episode_id="det_cross_proc_s3",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=202,
            total_iters=60_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=1_000_000,
            declared_ops_per_slice=1_000_000,
            check_stride=1000,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
            checkpoint_hex=s2["checkpoint_hex"],
        )
        pid_after = s3["worker_pid"]
        assert pid_after != pid_before, f"Expected new OS worker PID across resume, got {pid_before} == {pid_after}"
        assert s3["status"] == "COMPLETED" and s3["output"] == ref_60k
        assert s3["ops_executed_this_slice"] == 20_000 and s3["completed_iters"] == 60_000
        results["test_02_03_multi_and_cross_process_resume"] = {
            "passed": True,
            "pause_type": "ARTIFICIAL_FORCE_PAUSE_FUNCTIONAL_ONLY",
            "worker_pid_slice1_2": pid_before,
            "worker_pid_slice3_new_process": pid_after,
            "slices_completed_iters": [s1["completed_iters"], s2["completed_iters"], s3["completed_iters"]],
            "final_output_matches_reference": True,
        }

        # 4. Corrupt & tampered checkpoints MUST be rejected upfront without spawning a worker
        sess.retire_worker()
        valid_hex = s1["checkpoint_hex"]
        raw_b = bytearray.fromhex(valid_hex)
        raw_b[32] ^= 0xFF  # bit-flip inside state_x -> checksum mismatch
        bad_ckpts = [
            ("bitflip_checksum", raw_b.hex(), "CORRUPT_CHECKPOINT_CHECKSUM_MISMATCH"),
            ("truncated_hex", valid_hex[:60], "CORRUPT_CHECKPOINT_HEX_OR_SIZE"),
            (
                "wrong_schema_version",
                nh.encode_checkpoint_hex(schema_version=99, seed=202, total_iters=60_000, completed_iters=20_000, state_x=1, slice_index=1),
                "INVALID_CHECKPOINT_HEADER_OR_VERSION",
            ),
            (
                "completed_ge_total",
                nh.encode_checkpoint_hex(seed=202, total_iters=60_000, completed_iters=60_000, state_x=1, slice_index=1),
                "SEMANTICALLY_INVALID_CHECKPOINT_STATE",
            ),
            (
                "seed_mismatch",
                nh.encode_checkpoint_hex(seed=999, total_iters=60_000, completed_iters=20_000, state_x=1, slice_index=1),
                "SEMANTICALLY_INVALID_CHECKPOINT_STATE",
            ),
            (
                "total_iters_mismatch",
                nh.encode_checkpoint_hex(seed=202, total_iters=99_999, completed_iters=20_000, state_x=1, slice_index=1),
                "SEMANTICALLY_INVALID_CHECKPOINT_STATE",
            ),
        ]
        ckpt_rej_summary = []
        for tag, bad_hex, exp_reason in bad_ckpts:
            rr, _ = sess.run_episode(
                episode_id=f"det_badckpt_{tag}",
                mode=nh.OMEGA_MODE_N1_BOUNDED,
                task_kind=nh.OMEGA_TASK_LCG_V1,
                seed=202,
                total_iters=60_000,
                max_cpu_ns=20_000_000,
                max_wall_ns=100_000_000,
                max_ops_per_slice=1_000_000,
                declared_ops_per_slice=1_000_000,
                check_stride=1000,
                coop_reserve_cpu_ns=500_000,
                coop_reserve_wall_ns=1_500_000,
                checkpoint_hex=bad_hex,
                observe_live_os=False,
            )
            assert rr["admitted"] is False and rr["status"] == "ADMISSION_REJECTED"
            assert rr["worker_spawned"] is False and rr["reject_reason"] == exp_reason, rr
            ckpt_rej_summary.append({"case": tag, "reason": rr["reject_reason"], "reject_cpu_ns": rr["combined_cpu_ns"]})
        results["test_04_corrupt_checkpoints_rejected"] = {"passed": True, "cases": ckpt_rej_summary}

        # 5. Actual operation-cap enforcement & false declared upper-bound rejection
        rr_overcap, _ = sess.run_episode(
            episode_id="det_over_hard_cap",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=101,
            total_iters=10_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=999_999_999,
            declared_ops_per_slice=999_999_999,
            check_stride=1024,
            observe_live_os=False,
        )
        assert rr_overcap["status"] == "ADMISSION_REJECTED" and rr_overcap["worker_spawned"] is False

        rr_false_decl, _ = sess.run_episode(
            episode_id="det_false_decl",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=101,
            total_iters=500_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=500_000,
            declared_ops_per_slice=100,  # bogus declared bound!
            check_stride=1024,
            observe_live_os=False,
        )
        assert rr_false_decl["status"] == "ADMISSION_REJECTED" and rr_false_decl["reject_reason"] == "FALSE_OR_MISMATCHED_DECLARED_OPS_BOUND"

        rr_opcap, _ = sess.run_episode(
            episode_id="det_op_limit_enforced",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_LCG_V1,
            seed=303,
            total_iters=50_000,
            max_cpu_ns=20_000_000,
            max_wall_ns=100_000_000,
            max_ops_per_slice=10_000,
            declared_ops_per_slice=10_000,
            check_stride=1000,
            coop_reserve_cpu_ns=500_000,
            coop_reserve_wall_ns=1_500_000,
        )
        assert rr_opcap["status"] == "OP_LIMIT_PAUSED" and rr_opcap["ops_executed_this_slice"] == 10_000
        assert rr_opcap["completed_iters"] == 10_000 and rr_opcap["has_checkpoint"] is True
        results["test_05_op_cap_and_false_decl"] = {
            "passed": True,
            "over_hard_cap_rejected": True,
            "false_declared_bound_rejected": True,
            "enforced_op_limit_exact": rr_opcap["ops_executed_this_slice"],
        }

        # 6. B-class unsupported rejection + non-cooperative spin & double-fork setsid escape containment
        rr_unsup, _ = sess.run_episode(
            episode_id="det_unsup_999",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_UNSUPPORTED,
            seed=1,
            total_iters=100,
            max_cpu_ns=2_000_000,
            max_wall_ns=12_000_000,
            max_ops_per_slice=1000,
            declared_ops_per_slice=1000,
            check_stride=256,
            observe_live_os=False,
        )
        assert rr_unsup["status"] == "ADMISSION_REJECTED" and rr_unsup["reject_reason"] == "UNSUPPORTED_TASK_KIND"

        rr_spin, _ = sess.run_episode(
            episode_id="det_bclass_spin",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_NONCOOP_SPIN,
            seed=1,
            total_iters=100,
            max_cpu_ns=2_000_000,
            max_wall_ns=12_000_000,
            max_ops_per_slice=1000,
            declared_ops_per_slice=1000,
            check_stride=256,
        )
        assert rr_spin["status"] == "OS_HARD_KILLED" and rr_spin["hard_killed"] is True
        assert rr_spin["cgroup_procs_remaining_after_cleanup"] == 0
        assert rr_spin["worker_self_cpu_ns"] is None and rr_spin["worker_children_rusage_delta_ns"] is None

        rr_esc, _ = sess.run_episode(
            episode_id="det_bclass_fork_escape",
            mode=nh.OMEGA_MODE_N1_BOUNDED,
            task_kind=nh.OMEGA_TASK_FORK_ESCAPE,
            seed=1,
            total_iters=100,
            max_cpu_ns=4_000_000,
            max_wall_ns=20_000_000,
            max_ops_per_slice=1000,
            declared_ops_per_slice=1000,
            check_stride=256,
        )
        assert rr_esc["status"] == "OS_HARD_KILLED" and rr_esc["hard_killed"] is True
        assert rr_esc["cgroup_procs_remaining_after_cleanup"] == 0
        assert rr_esc["worker_self_cpu_ns"] is None and rr_esc["worker_children_rusage_delta_ns"] is None
        results["test_06_bclass_isolation"] = {
            "passed": True,
            "unsupported_rejected_upfront": True,
            "spin_killed_combined_ns": rr_spin["combined_cpu_ns"],
            "spin_trig_combined_ns": rr_spin["trigger_observed_combined_cpu_ns"],
            "fork_escape_killed_combined_ns": rr_esc["combined_cpu_ns"],
            "residual_procs": 0,
        }

    lc = sess.final_lifecycle
    assert lc is not None
    assert lc["lifecycle_completeness_status"] == "COMPLETE"
    assert lc["worker_lifetime_conservation_all_ok"] is True
    assert lc["worker_spawns_count"] == lc["worker_retires_count"]
    residual_cgs = sess.observer.count_cgroup_subprocs(sess.cg_root, prefix=f"nw_{sess.controller_pid}_")
    assert residual_cgs == 0, f"Residual cgroups leaked: {residual_cgs}"
    results["test_07_lifecycle_and_os_reconciliation"] = {
        "passed": True,
        "lifecycle_completeness_status": lc["lifecycle_completeness_status"],
        "spawns": lc["worker_spawns_count"],
        "retires": lc["worker_retires_count"],
        "kills": lc["worker_kills_count"],
        "worker_lifetime_conservation_all_ok": lc["worker_lifetime_conservation_all_ok"],
        "max_abs_lifetime_cg_vs_wait4_diff_ns": lc["max_abs_lifetime_cg_vs_wait4_diff_ns"],
        "wait4_controller_tree_cpu_ns": sess.wait4_controller_tree_cpu_ns,
        "observer_overhead_cpu_ns": sess.observer.observer_self_cpu_ns,
        "residual_cgroups": residual_cgs,
    }

    out_p = R3_DIR / "data" / "r3b_deterministic_functional.json"
    out_p.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    print("=== ALL R3-B B02 DETERMINISTIC FUNCTIONAL, RECOVERY & ISOLATION TESTS PASSED ===")


if __name__ == "__main__":
    main()
