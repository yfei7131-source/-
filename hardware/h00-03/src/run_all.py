"""
PROJECT OMEGA-H / H00-03: One-Command Master Build, Parity Verification & Benchmark Runner.
"""

from __future__ import annotations

import os
import subprocess

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    cmds = [
        ["g++", "-O3", "-march=native", "-std=c++17", "-pthread", "-Wall", "-Wextra",
         "-shared", "-fPIC", "-Iinclude", "src/omega_engine_v2.cpp", "-o", "src/libomega_engine_v2.so"],
        ["python3", "-m", "unittest", "tests/test_h00_03_suite.py", "-v"],
        ["python3", "src/h00_03_verify_and_bench.py"],
    ]
    for cmd in cmds:
        print(f"\n>>> Running: {' '.join(cmd)}")
        subprocess.run(cmd, cwd=BASE, check=True)
    print("\n>>> All PROJECT OMEGA-H / H00-03 builds, parity tests, and benchmarks completed successfully.")


if __name__ == "__main__":
    main()
