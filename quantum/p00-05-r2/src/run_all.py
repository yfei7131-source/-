"""
PROJECT OMEGA-Q / P00-05-R2: One-Command Master Reproduction Runner.
"""

from __future__ import annotations

import os
import subprocess

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    cmds = [
        ["python3", "-m", "unittest", "tests/test_r2_suite.py", "-v"],
        ["python3", "src/process_guard.py"],
        ["python3", "src/cost_model_r2.py"],
        ["python3", "src/real_gen15_workloads.py"],
        ["python3", "src/quantum_ai_math_r2.py"],
    ]
    for cmd in cmds:
        print(f"\n>>> Running: {' '.join(cmd)}")
        subprocess.run(cmd, cwd=BASE, check=True)
    print("\n>>> All PROJECT OMEGA-Q / P00-05-R2 experiments and tests completed successfully.")


if __name__ == "__main__":
    main()
