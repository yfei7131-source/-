"""PROJECT Ω / Gen-21-R3-IC01-B (A03): Single Deterministic Non-Blind Interface & Conservation Smoke Test.

Executed ONCE AFTER Commit 1 (`PREREG_COMMIT`) and BEFORE Track 1 / Track 2 heavy-lock runs.
Verifies:
1. Exact 1x execution count for both in-process and subprocess-isolated wrapped paths.
2. Zero RUSAGE_CHILDREN double-counting on subprocess path.
3. Exact `int ns` conservation (`combined == child_tree + parent_monitor` and `child_tree == direct + descendants`).
4. `watchdog_headroom_ms == 0.0`, `rlimit_as_mb == 384`, `enforce_output_cap == False`, `cpu_is_estimated == False`.
5. Lossless 3-tuple -> 2-tuple M1 projection with full sidecar retention and conservation check.
6. Clean `os.fork` closure execution + JSON serialization without pickle errors.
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

from ic01_b_a02_compat_adapter import IC01BA02CompatAdapter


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
    parser = argparse.ArgumentParser(description="IC01-B single deterministic non-blind smoke test")
    parser.add_argument("--a02-dir", required=True)
    parser.add_argument("--a02-commit", required=True)
    parser.add_argument("--out-json", required=True)
    args = parser.parse_args()

    all_steps: List[str] = [
        "0_load_adapter",
        "1_inproc_exec_and_conservation",
        "2_subproc_exec_and_conservation",
        "3_output_no_adapter_truncation",
        "4_m1_tuple_and_sidecar",
        "5_memory_and_utf8_passthrough",
    ]
    completed_steps: List[str] = []
    current_step: str = all_steps[0]
    checks: Dict[str, Any] = {}
    adapter: Optional[IC01BA02CompatAdapter] = None
    a02_in: Optional[Dict[str, Any]] = None
    a02_sub: Optional[Dict[str, Any]] = None
    sub_count: Optional[int] = None
    exc_type: Optional[str] = None
    exc_msg: Optional[str] = None
    exc_tb: Optional[str] = None
    failed_step: Optional[str] = None

    try:
        current_step = "0_load_adapter"
        adapter = IC01BA02CompatAdapter(Path(args.a02_dir))
        completed_steps.append(current_step)

        with tempfile.TemporaryDirectory() as td:
            cfile = Path(td) / "subproc_invocations.txt"
            solver = _SmokeSolver(cfile)

            # 1. In-process 1x execution & zero parent_monitor_cpu_ns
            current_step = "1_inproc_exec_and_conservation"
            b_norm = adapter.make_budget(max_cpu_ms=20.0, max_wall_ms=50.0, max_output_bytes=64)
            assert b_norm.watchdog_headroom_ms == 0.0
            assert b_norm.rlimit_as_mb == 384
            r_in = adapter.run_measured(lambda: solver.solve_episode("SMOKE:INPROC_OK", 64), b_norm)
            a02_in = r_in["raw_result"]["a02_record"]
            checks["inproc_exec_once"] = (solver.inproc_calls == 1)
            checks["inproc_mode_and_conservation"] = (
                a02_in["execution_mode"] == "IN_PROCESS"
                and a02_in["cpu_is_estimated"] is False
                and a02_in["parent_monitor_cpu_ns"] == 0
                and a02_in["combined_cpu_ns"] == a02_in["measured_cpu_ns"]
                and r_in["ext_cpu_ms"] == a02_in["measured_cpu_ns"] / 1_000_000.0
            )
            completed_steps.append(current_step)

            # 2. Subprocess 1x execution, combined CPU conservation, no double-count
            current_step = "2_subproc_exec_and_conservation"
            iso = adapter.make_executor(lambda: _SmokeSolver(cfile), rlimit_as_mb=384)
            try:
                r_sub = adapter.run_measured(lambda: iso.execute_episode("SMOKE:SUBPROC_COUNT_ONCE", b_norm), b_norm)
            finally:
                iso.close()
            sub_count = len(cfile.read_text(encoding="utf-8").strip().splitlines()) if cfile.is_file() else 0
            a02_sub = r_sub["raw_result"]["a02_record"]
            checks["subproc_exec_once"] = (sub_count == 1)
            checks["subproc_mode_and_conservation"] = (
                a02_sub["execution_mode"] == "SUBPROCESS_ISOLATED"
                and a02_sub["cpu_is_estimated"] is False
                and a02_sub["rlimit_as_bytes"] == 384 * 1024 * 1024
                and a02_sub["combined_cpu_ns"] == a02_sub["measured_cpu_ns"] + a02_sub["parent_monitor_cpu_ns"]
                and a02_sub["measured_cpu_ns"] == a02_sub["direct_child_cpu_ns"] + a02_sub["descendants_cpu_ns"]
                and r_sub["ext_cpu_ms"] == a02_sub["combined_cpu_ns"] / 1_000_000.0
                and r_sub["output"] == "57\n"
            )
            # Verify combined_cpu_ms is NOT 2x inflated (should be close to ~2ms burn + ~2ms fork/parent < 15ms)
            checks["subproc_no_double_count_sanity"] = (
                1.5 <= r_sub["child_cpu_ms"] <= 12.0
                and r_sub["ext_cpu_ms"] >= r_sub["child_cpu_ms"]
                and r_sub["ext_cpu_ms"] <= 18.0
            )
            completed_steps.append(current_step)

            # 3. Output cap passthrough (M8: enforce_output_cap=False -> no adapter truncation!)
            current_step = "3_output_no_adapter_truncation"
            b_out = adapter.make_budget(max_cpu_ms=20.0, max_wall_ms=50.0, max_output_bytes=16)
            r_out = adapter.run_measured(lambda: solver.solve_episode("SMOKE:OVERSIZE_UTF8", 16), b_out)
            checks["output_no_adapter_truncation"] = (
                r_out["output_byte_overrun"] is True
                and r_out["output_bytes_len"] == 91
                and r_out["raw_result"]["a02_record"]["output_truncated"] is False
            )
            completed_steps.append(current_step)

            # 4. Lossless M1 3-tuple -> 2-tuple projection with sidecar retention
            current_step = "4_m1_tuple_and_sidecar"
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
                and len(cat_rows) == 2
                and len(adapter.m1_ledger_sidecars) == 1
                and len(adapter.m1_ledger_sidecars[0]["episode_rows"]) == 2
                and ov["learn_calib_cpu_ms"] == 10.5
            )
            completed_steps.append(current_step)

            # 5. read_os_memory_bytes alias & enforce_output_byte_budget passthrough
            current_step = "5_memory_and_utf8_passthrough"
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
        "smoke_version": "ic01_b_r1_smoke_v1",
        "a02_commit": args.a02_commit,
        "resource_meter_file": adapter.resource_meter_file if adapter else None,
        "resource_meter_sha256": adapter.resource_meter_sha256 if adapter else None,
        "adapter_file": str((_THIS_DIR / "ic01_b_a02_compat_adapter.py").resolve()),
        "adapter_sha256": hashlib.sha256((_THIS_DIR / "ic01_b_a02_compat_adapter.py").read_bytes()).hexdigest(),
        "verdict": "PASS" if all_passed else "FAIL",
        "exit_code": exit_code,
        "failed_step": failed_step,
        "exception_type": exc_type,
        "exception_message": exc_msg,
        "traceback": exc_tb,
        "completed_steps": completed_steps,
        "unexecuted_steps": unexecuted_steps,
        "checks": checks,
        "samples": {
            "inproc_record": a02_in,
            "subproc_record": a02_sub,
            "subproc_invocation_count": sub_count,
            "total_adapter_projection_overhead_ns": adapter.total_adapter_projection_overhead_ns if adapter else None,
        },
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"IC01-B-R1 Smoke Verdict: {report['verdict']} (exit_code={exit_code}) | checks={checks}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
