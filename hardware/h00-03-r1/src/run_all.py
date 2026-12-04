"""
PROJECT OMEGA-H / H00-03-R1: Portable One-Command Build, Test & Audit Runner.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def main() -> None:
    cmds = [
        ["g++", "-O3", "-march=native", "-std=c++17", "-pthread", "-Wall", "-Wextra",
         "-shared", "-fPIC", "-Iinclude", "src/omega_engine_v2_r1.cpp", "-o", "src/libomega_engine_v2_r1.so"],
        ["python3", "-m", "unittest", "tests/test_h00_03_r1_suite.py", "-v"],
        ["python3", "src/verify_against_original_gen18.py"],
        ["python3", "src/cpp_standalone_audit.py"],
    ]
    for cmd in cmds:
        print(f"\n>>> Running: {' '.join(cmd)}")
        subprocess.run(cmd, cwd=str(BASE), check=True)
    print("\n>>> H00-03-R1 build, portable tests, and audit completed.")


if __name__ == "__main__":
    main()
