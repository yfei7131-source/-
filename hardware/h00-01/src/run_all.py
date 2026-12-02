"""
PROJECT OMEGA-H / H00-01: One-Command Master Reproduction Runner.
"""

from __future__ import annotations

import os
import subprocess

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    cmds = [
        ["python3", "src/gen16_workload_profiler.py"],
        ["python3", "src/opt_cpu_benchmark.py"],
        ["python3", "src/arch_perf_model.py"],
        ["python3", "-m", "unittest", "tests/test_h00_01_suite.py", "-v"],
    ]
    for cmd in cmds:
        print(f"\n>>> Running: {' '.join(cmd)}")
        subprocess.run(cmd, cwd=BASE, check=True)
    print("\n>>> All PROJECT OMEGA-H / H00-01 benchmarks, models, and tests completed successfully.")


if __name__ == "__main__":
    main()
