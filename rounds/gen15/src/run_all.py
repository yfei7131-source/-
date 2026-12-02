"""
PROJECT OMEGA / Gen-15: One-Command Master Runner for Independent Audit.
Reproduces P0, P1, P2, P3/P4, P5, and the full 15-test verification suite.
"""

from __future__ import annotations

import os
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    scripts = [
        ["python3", "-m", "unittest", "tests/test_gen15_suite.py", "-v"],
        ["python3", "src/p0_gen14_replication.py"],
        ["python3", "src/p1_boundary_solvers.py"],
        ["python3", "src/p2_cost_selector.py"],
        ["python3", "src/p3_unified_quotient.py"],
        ["python3", "src/p5_omega_q_ir.py"],
    ]
    for cmd in scripts:
        print(f"\n>>> Running: {' '.join(cmd)}")
        subprocess.run(cmd, cwd=BASE, check=True)
    print("\n>>> All Gen-15 experiments and tests completed successfully.")


if __name__ == "__main__":
    main()
