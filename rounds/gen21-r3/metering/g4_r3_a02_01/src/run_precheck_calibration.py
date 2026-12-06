"""PROJECT Ω — G4-R3-A02-01 (Section 5.3): Bounded N0-Only Precheck Workload Calibration.

Rules (strictly enforced):
- Maximum 8 N0 warm diagnostic timed runs (NEVER runs or tunes N1).
- Independent calibration seed = 901 (formal experiments use seeds 101-105).
- Starts at 400,000 iterations; uses deterministic doubling/halving (and bisection if bracketed)
  to find a stress workload whose N0 warm full combined CPU is in [5.0 ms, 8.0 ms].
- Runs exclusively under `/tmp/omega_v3_shared/heavy_bench.lock`.
- Precheck results are strictly excluded from formal experimental statistics.
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

SRC_DIR = Path(__file__).resolve().parent
R3_DIR = SRC_DIR.parent
sys.path.insert(0, str(SRC_DIR))

import native_harness as nh

LOCK_PATH = Path("/tmp/omega_v3_shared/heavy_bench.lock")
HOLDER_PATH = Path("/tmp/omega_v3_shared/heavy_bench.holder")

CALIB_SEED = 901
START_ITERS = 400_000
TARGET_MIN_NS = 5_000_000
TARGET_MAX_NS = 8_000_000
MAX_DIAG_RUNS = 8
DIAG_CPU_CAP_NS = 50_000_000
DIAG_WALL_CAP_NS = 200_000_000


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def main() -> None:
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    bin_path, bin_sha = nh.compile_native_runner()

    with open(LOCK_PATH, "w", encoding="utf-8") as lock_f:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
        HOLDER_PATH.write_text(
            f"BUSY agent=A02 pid={os.getpid()} utc_start={_utc_now()} task=g4_r3_a02_01_precheck\n",
            encoding="utf-8",
        )
        exit_code = 0
        try:
            runs: List[Dict[str, Any]] = []
            iters = START_ITERS
            low_b: Optional[int] = None
            high_b: Optional[int] = None
            selected_iters: Optional[int] = None

            with nh.NativeRunnerSession(bin_path=bin_path, pin_cpu=True) as sess:
                sess.warm_start()
                for idx in range(1, MAX_DIAG_RUNS + 1):
                    rec, obs = sess.run_episode(
                        episode_id=f"precheck_n0_{idx}_{iters}",
                        mode=nh.OMEGA_MODE_N0_PLAIN,
                        task_kind=nh.OMEGA_TASK_LCG_V1,
                        seed=CALIB_SEED,
                        total_iters=iters,
                        max_cpu_ns=DIAG_CPU_CAP_NS,
                        max_wall_ns=DIAG_WALL_CAP_NS,
                        max_ops_per_slice=0,
                        declared_ops_per_slice=0,
                        check_stride=0,
                    )
                    comb = int(rec["combined_cpu_ns"])
                    runs.append({
                        "diag_idx": idx,
                        "seed": CALIB_SEED,
                        "total_iters": iters,
                        "status": rec["status"],
                        "measured_cpu_ns": rec["measured_cpu_ns"],
                        "parent_monitor_cpu_ns": rec["parent_monitor_cpu_ns"],
                        "combined_cpu_ns": comb,
                        "measured_wall_ns": rec["measured_wall_ns"],
                        "indep_obs": obs,
                    })
                    if rec["status"] == "COMPLETED" and TARGET_MIN_NS <= comb <= TARGET_MAX_NS:
                        selected_iters = iters
                        break
                    if comb < TARGET_MIN_NS:
                        low_b = iters
                        if high_b is not None:
                            iters = max(1000, ((low_b + high_b) // 2 // 1000) * 1000)
                        else:
                            iters = iters * 2
                    else:
                        high_b = iters
                        if low_b is not None:
                            iters = max(1000, ((low_b + high_b) // 2 // 1000) * 1000)
                        else:
                            iters = max(1000, iters // 2)

            out: Dict[str, Any] = {
                "timestamp_utc": _utc_now(),
                "bin_sha256": bin_sha,
                "calib_seed": CALIB_SEED,
                "start_iters": START_ITERS,
                "target_window_ns": [TARGET_MIN_NS, TARGET_MAX_NS],
                "max_diag_runs": MAX_DIAG_RUNS,
                "actual_diag_runs": len(runs),
                "status": "CALIBRATED" if selected_iters is not None else "STRESS_COVERAGE_BLOCKED",
                "selected_stress_iters": selected_iters,
                "runs": runs,
                "lifecycle_completeness_status": sess.final_lifecycle.get("lifecycle_completeness_status") if sess.final_lifecycle else None,
            }
            out_p = R3_DIR / "data" / "precheck_n0_calibration.json"
            out_p.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(out, indent=2))
        except Exception:
            exit_code = 1
            raise
        finally:
            HOLDER_PATH.write_text(
                f"IDLE last_agent=A02 pid={os.getpid()} utc_end={_utc_now()} exit_code={exit_code} task=g4_r3_a02_01_precheck\n",
                encoding="utf-8",
            )
            fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)


if __name__ == "__main__":
    main()
