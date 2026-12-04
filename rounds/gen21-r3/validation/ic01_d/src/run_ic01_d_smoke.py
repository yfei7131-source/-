"""PROJECT Ω / Gen-21-R3-IC01-D (A03): Single Deterministic Non-Blind v1.1 Interface, Cgroup & Conservation Smoke Test.

Executed ONCE AFTER `D_PREREG_COMMIT` and BEFORE the exclusive-lock D01–D06 batch.
Builds on A03 R1's 8 smoke checks and adds ONLY the required IC01-D v1.1 checks:
1. Dedicated-host independent OS boundary alignment (`outer_obs` strictly outside delegated cgroup v2,
   `RUSAGE_CHILDREN` init delta == 0 ns, zero residual `ep_*` cgroups, OS child/parent/wall match).
2. In-process 1x execution, exact 0-ns conservation (`measured == child_self_clock + desc`),
   `live_control_basis == "IN_PROCESS_EXTERNAL_CLOCK"`, `cgroup_v2_used is False`.
3. Subprocess 1x execution, exact 0-ns conservation (`measured == direct + desc`, `combined == measured + pmon`),
   v1.1 cgroup fields (`cgroup_v2_used is True`, `live_control_basis == "COMBINED_CPU_NS"`, `cgroup_cpu_stat_usage_ns`,
   `cgroup_procs_remaining_after_cleanup == 0`), no double-counting.
4. Watchdog combined-CPU trigger telemetry separation: `trigger_observed_combined_cpu_ns == trigger_child + trigger_parent`,
   and legacy `last_observed_watchdog_cpu_ns` (child-only max) preserved separately from combined trigger.
5. Output cap passthrough (`enforce_output_cap=False`, zero adapter truncation).
6. Lossless M1 3-tuple -> 2-tuple projection with sidecar retention and v1.1 combined amortization fields.
7. `read_os_memory_bytes` alias & `enforce_output_byte_budget` UTF-8 passthrough.

Fail-closed: on ANY assertion failure or exception, writes full structured failure JSON + stderr traceback
and exits non-zero (`1`). Zero retries, zero silent fallback.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from ic01_d_a02_compat_adapter import IC01DA02CompatAdapter
from ic01_d_os_observer import DedicatedHostSession


class _SmokeSolver:
    def __init__(self, counter_file: Path) -> None:
        self.counter_file = counter_file
        self.inproc_calls = 0

    def solve_episode(self, prompt: str, max_output_bytes: int = 64) -> Dict[str, Any]:
        if prompt == "SMOKE:INPROC_OK":
            self.inproc_calls += 1
            return {"output": "42\n", "channel": "SMOKE_INPROC", "budget_exceeded": False}
        if prompt == "SMOKE:SUBPROC_COUNT_ONCE":
            with self.counter_file.open("a", encoding="utf-8") as f:
                f.write("1\n")
            t0 = time.process_time_ns()
            x = 1
            while (time.process_time_ns() - t0) < 2_000_000:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
            return {"output": "57\n", "channel": "SMOKE_SUBPROC", "budget_exceeded": False}
        if prompt == "SMOKE:OVERSIZE_UTF8":
            return {"output": ("知" * 30) + "\n", "channel": "SMOKE_OVERSIZE", "budget_exceeded": False}
        if prompt == "SMOKE:B7_ABSTAIN":
            return {"output": "<ABSTAIN>", "channel": "SMOKE_B7", "budget_exceeded": False}
        return {"output": "<ABSTAIN>", "channel": "SMOKE_DEFAULT", "budget_exceeded": False}


def main() -> int:
    parser = argparse.ArgumentParser(description="IC01-D single deterministic non-blind v1.1 smoke test")
    parser.add_argument("--a02-dir", required=True)
    parser.add_argument("--a02-commit", required=True)
    parser.add_argument("--out-json", required=True)
    args = parser.parse_args()

    all_steps: List[str] = [
        "0_dedicated_host_cgroup_and_os_boundary",
        "1_load_v11_adapter",
        "2_inproc_exec_and_conservation",
        "3_subproc_exec_v11_and_conservation",
        "4_watchdog_trigger_basis_and_separation",
        "5_output_no_adapter_truncation",
        "6_m1_tuple_and_v11_sidecar",
        "7_memory_and_utf8_passthrough",
    ]
    completed_steps: List[str] = []
    current_step: str = all_steps[0]
    checks: Dict[str, Any] = {}
    adapter: Optional[IC01DA02CompatAdapter] = None
    a02_in: Optional[Dict[str, Any]] = None
    a02_sub: Optional[Dict[str, Any]] = None
    a02_trig: Optional[Dict[str, Any]] = None
    host_smoke_sample: Optional[Dict[str, Any]] = None
    sub_count: Optional[int] = None
    exc_type: Optional[str] = None
    exc_msg: Optional[str] = None
    exc_tb: Optional[str] = None
    failed_step: Optional[str] = None

    try:
        # Step 0 MUST run while Smoke master is still un-delegated so outer_obs stays strictly outside host cgroup
        current_step = "0_dedicated_host_cgroup_and_os_boundary"
        with DedicatedHostSession(Path(args.a02_dir), "SUBPROCESS_ISOLATED", preload_numpy=True) as sess:
            h_rec, h_obs, h_chk = sess.run_trial(
                task_name="fast_57",
                max_cpu_ms=12.0,
                max_wall_ms=28.0,
                episode_id="ic01d_smoke_host_001",
                category="IC01_D_SMOKE",
                expected_output="57\n",
            )
            host_init = sess.init_meta
        host_close = sess.close_meta
        checks["cgroup_v2_delegation_and_cleanup"] = (
            host_init.get("delegation_method") in ("SYSTEMD_USER_DBUS_ZERO_FORK", "EXISTING_DELEGATED_PARENT_CGROUP", "EXISTING_DELEGATED_SCOPE_SPLIT")
            and host_init.get("rusage_children_delta_during_init_ns") == 0
            and host_init.get("outer_observer_outside_host_cgroup") is True
            and h_rec["cgroup_v2_used"] is True
            and h_rec["cgroup_procs_remaining_after_cleanup"] == 0
            and len(h_obs.get("outer_residual_ep_cgroups", [])) == 0
            and len(host_close.get("final_residual_ep_cgroups", [])) == 0
            and host_close.get("final_rescue_used") is False
        )
        checks["dedicated_host_os_boundary_alignment"] = (
            h_chk["all_os_truth_ok"] is True
            and h_chk["child_diff_ms"] <= 0.30
            and h_chk["pmon_matches_os"] is True
            and h_chk["wall_matches_os"] is True
            and h_chk["zero_orphans"] is True
        )
        host_smoke_sample = {
            "init_meta": host_init,
            "close_meta": host_close,
            "os_truth_check": h_chk,
            "record": h_rec,
        }
        completed_steps.append(current_step)

        current_step = "1_load_v11_adapter"
        adapter = IC01DA02CompatAdapter(Path(args.a02_dir))
        checks["v11_interface_version"] = (adapter.interface_version == "omega_metering_r3_v1.1")
        completed_steps.append(current_step)

        with tempfile.TemporaryDirectory(prefix="ic01d_smoke_") as td:
            cfile = Path(td) / "subproc_invocations.txt"
            solver = _SmokeSolver(cfile)

            # 2. In-process 1x execution & exact 0-ns conservation
            current_step = "2_inproc_exec_and_conservation"
            b_norm = adapter.make_budget(max_cpu_ms=20.0, max_wall_ms=50.0, max_output_bytes=64)
            assert b_norm.watchdog_headroom_ms == 0.0
            assert b_norm.rlimit_as_mb == 384
            r_in = adapter.run_measured(lambda: solver.solve_episode("SMOKE:INPROC_OK", 64), b_norm)
            a02_in = r_in["raw_result"]["a02_record"]
            checks["inproc_exec_once"] = (solver.inproc_calls == 1)
            checks["inproc_mode_and_conservation"] = (
                a02_in["execution_mode"] == "IN_PROCESS"
                and a02_in["cpu_is_estimated"] is False
                and a02_in["direct_child_cpu_ns"] == 0
                and a02_in["parent_monitor_cpu_ns"] == 0
                and type(a02_in["child_self_clock_cpu_ns"]) is int
                and a02_in["measured_cpu_ns"] == a02_in["child_self_clock_cpu_ns"] + a02_in["descendants_cpu_ns"]
                and a02_in["combined_cpu_ns"] == a02_in["measured_cpu_ns"]
                and a02_in["cgroup_v2_used"] is False
                and a02_in["live_control_basis"] == "IN_PROCESS_EXTERNAL_CLOCK"
                and r_in["ext_cpu_ms"] == a02_in["measured_cpu_ns"] / 1_000_000.0
            )
            completed_steps.append(current_step)

            # 3. Subprocess 1x execution, v1.1 cgroup & conservation, no double-count
            current_step = "3_subproc_exec_v11_and_conservation"
            iso = adapter.make_executor(lambda: _SmokeSolver(cfile), rlimit_as_mb=384)
            try:
                r_sub = adapter.run_measured(lambda: iso.execute_episode("SMOKE:SUBPROC_COUNT_ONCE", b_norm), b_norm)
                # 4. Watchdog combined-CPU trigger telemetry check (reusing same executor)
                current_step = "4_watchdog_trigger_basis_and_separation"
                r_trig = iso.execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=40.0, cpu_budget_ms=4.0)
            finally:
                iso.close()

            sub_count = len(cfile.read_text(encoding="utf-8").strip().splitlines()) if cfile.is_file() else 0
            a02_sub = r_sub["raw_result"]["a02_record"]
            a02_trig = r_trig["raw_result"]["a02_record"]

            checks["subproc_exec_once"] = (sub_count == 1)
            checks["subproc_mode_and_conservation"] = (
                a02_sub["execution_mode"] == "SUBPROCESS_ISOLATED"
                and a02_sub["cpu_is_estimated"] is False
                and a02_sub["rlimit_as_bytes"] == 384 * 1024 * 1024
                and a02_sub["combined_cpu_ns"] == a02_sub["measured_cpu_ns"] + a02_sub["parent_monitor_cpu_ns"]
                and a02_sub["measured_cpu_ns"] == a02_sub["direct_child_cpu_ns"] + a02_sub["descendants_cpu_ns"]
                and a02_sub["cgroup_v2_used"] is True
                and a02_sub["live_control_basis"] == "COMBINED_CPU_NS"
                and type(a02_sub["cgroup_cpu_stat_usage_ns"]) is int
                and a02_sub["cgroup_procs_remaining_after_cleanup"] == 0
                and a02_sub["trigger_observed_combined_cpu_ns"] is None
                and r_sub["ext_cpu_ms"] == a02_sub["combined_cpu_ns"] / 1_000_000.0
                and r_sub["output"] == "57\n"
            )
            checks["subproc_no_double_count_sanity"] = (
                1.5 <= r_sub["child_cpu_ms"] <= 12.0
                and r_sub["ext_cpu_ms"] >= r_sub["child_cpu_ms"]
                and r_sub["ext_cpu_ms"] <= 18.0
            )
            completed_steps.append("3_subproc_exec_v11_and_conservation")

            checks["watchdog_combined_trigger_and_legacy_separation"] = (
                a02_trig["hard_killed"] is True
                and a02_trig["termination_reason"] == "WATCHDOG_CPU_LIMIT"
                and a02_trig["live_control_basis"] == "COMBINED_CPU_NS"
                and type(a02_trig["trigger_observed_child_cpu_ns"]) is int
                and type(a02_trig["trigger_observed_parent_cpu_ns"]) is int
                and type(a02_trig["trigger_observed_combined_cpu_ns"]) is int
                and type(a02_trig["trigger_observed_wall_ns"]) is int
                and a02_trig["trigger_observed_combined_cpu_ns"]
                == a02_trig["trigger_observed_child_cpu_ns"] + a02_trig["trigger_observed_parent_cpu_ns"]
                and a02_trig["trigger_observed_combined_cpu_ns"] >= 4_000_000
                and a02_trig["trigger_observed_parent_cpu_ns"] > 0
                # Legacy last_observed_watchdog_cpu_ns is child-only max (strictly < combined trigger when pmon > 0)
                and type(a02_trig["last_observed_watchdog_cpu_ns"]) is int
                and a02_trig["last_observed_watchdog_cpu_ns"] < a02_trig["trigger_observed_combined_cpu_ns"]
                and a02_trig["combined_strict_cpu_overrun"] is True
            )
            completed_steps.append("4_watchdog_trigger_basis_and_separation")

            # 5. Output cap passthrough (M8: enforce_output_cap=False -> zero adapter truncation)
            current_step = "5_output_no_adapter_truncation"
            b_out = adapter.make_budget(max_cpu_ms=20.0, max_wall_ms=50.0, max_output_bytes=16)
            r_out = adapter.run_measured(lambda: solver.solve_episode("SMOKE:OVERSIZE_UTF8", 16), b_out)
            checks["output_no_adapter_truncation"] = (
                r_out["output_byte_overrun"] is True
                and r_out["output_bytes_len"] == 91
                and r_out["raw_result"]["a02_record"]["output_truncated"] is False
            )
            completed_steps.append(current_step)

            # 6. Lossless M1 3-tuple -> 2-tuple projection with v1.1 sidecar retention
            current_step = "6_m1_tuple_and_v11_sidecar"
            suites = {
                42: {
                    "B1_Smoke": [("SMOKE:INPROC_OK", "42\n", "ok1")],
                    "B7_Unidentifiable_And_Adversarial": [("SMOKE:B7_ABSTAIN", "<ABSTAIN>", "b7_1")],
                }
            }
            ov, cat_rows = adapter.eval_unified_external(
                lambda: _SmokeSolver(cfile),
                suites,
                [42],
                ["B1_Smoke", "B7_Unidentifiable_And_Adversarial"],
                b_norm,
                10.5,
            )
            checks["m1_tuple_and_sidecar"] = (
                ov["total_all_episodes"] == 2
                and ov["conservation_check"]["all_conserved"] is True
                and ov["amortization_valid"] is True
                and ov["amortization_basis"] == "COMBINED_CPU_PLUS_LEARN_OVER_ALL_EPISODES"
                and len(cat_rows) == 2
                and len(adapter.m1_ledger_sidecars) == 1
                and len(adapter.m1_ledger_sidecars[0]["episode_rows"]) == 2
                and ov["learn_calib_cpu_ms"] == 10.5
            )
            completed_steps.append(current_step)

            # 7. read_os_memory_bytes alias & enforce_output_byte_budget passthrough
            current_step = "7_memory_and_utf8_passthrough"
            mem = adapter.read_os_memory_bytes()
            cut, eos, trunc = adapter.enforce_output_byte_budget("知识调用\n".encode("utf-8"), max_output_bytes=5)
            checks["memory_and_utf8_passthrough"] = (
                mem["vm_rss_bytes"] > 0
                and mem["vm_hwm_bytes"] > 0
                and cut.decode("utf-8") == "知"
                and eos is False
                and trunc is True
            )
            completed_steps.append(current_step)
    except Exception as exc:  # noqa: BLE001 — fail-closed structured evidence emission, always returns non-zero
        failed_step = current_step
        exc_type = type(exc).__name__
        exc_msg = str(exc)
        exc_tb = traceback.format_exc()
        sys.stderr.write(exc_tb)

    unexecuted_steps = [s for s in all_steps if s not in completed_steps and s != failed_step]
    all_passed = (exc_type is None) and (len(completed_steps) == len(all_steps)) and bool(checks) and all(checks.values())
    exit_code = 0 if all_passed else 1
    if not all_passed and failed_step is None:
        failed_checks = [k for k, v in checks.items() if not v]
        failed_step = f"assertion_check_failed:{','.join(failed_checks)}"

    report = {
        "smoke_version": "ic01_d_smoke_v1",
        "a02_commit": args.a02_commit,
        "resource_meter_file": adapter.resource_meter_file if adapter else None,
        "resource_meter_sha256": adapter.resource_meter_sha256 if adapter else None,
        "interface_version": adapter.interface_version if adapter else None,
        "adapter_file": str((_THIS_DIR / "ic01_d_a02_compat_adapter.py").resolve()),
        "adapter_sha256": hashlib.sha256((_THIS_DIR / "ic01_d_a02_compat_adapter.py").read_bytes()).hexdigest(),
        "observer_file": str((_THIS_DIR / "ic01_d_os_observer.py").resolve()),
        "observer_sha256": hashlib.sha256((_THIS_DIR / "ic01_d_os_observer.py").read_bytes()).hexdigest(),
        "verdict": "PASS" if all_passed else "FAIL",
        "exit_code": exit_code,
        "failed_step": failed_step,
        "exception_type": exc_type,
        "exception_message": exc_msg,
        "traceback": exc_tb,
        "completed_steps": completed_steps,
        "unexecuted_steps": unexecuted_steps,
        "checks_passed": sum(1 for v in checks.values() if v),
        "checks_total": len(checks),
        "checks": checks,
        "samples": {
            "dedicated_host_sample": host_smoke_sample,
            "inproc_record": a02_in,
            "subproc_record": a02_sub,
            "watchdog_trigger_record": a02_trig,
            "subproc_invocation_count": sub_count,
            "total_adapter_projection_overhead_ns": adapter.total_adapter_projection_overhead_ns if adapter else None,
        },
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"IC01-D Smoke Verdict: {report['verdict']} (exit_code={exit_code}, {report['checks_passed']}/{report['checks_total']}) | checks={checks}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
