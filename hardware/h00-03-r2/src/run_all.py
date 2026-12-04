"""
PROJECT OMEGA-H / H00-03-R2:
One-command portable orchestrator.
Exits non-zero if build, G3 tests, or (under --strict) original Gen-18 verification fail.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd: list[str], cwd: Path) -> int:
    print(f"$ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=str(cwd))
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run H00-03-R2 build, tests, audit, and original Gen-18 verifier")
    parser.add_argument("--gen18-root", default=None, help="Path to unmodified rounds/gen18 directory")
    parser.add_argument("--strict", action="store_true", help="Require live SHA256-verified original Gen-18 pass")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent.parent

    steps = [
        ["make", "all"],
        [sys.executable, "tests/test_h00_03_r2_suite.py"],
        [sys.executable, "src/r1_vs_r2_divergence_repro.py"],
        [sys.executable, "src/cpp_standalone_audit.py"],
    ]
    for cmd in steps:
        rc = run_cmd(cmd, base_dir)
        if rc != 0:
            print(f"FAILED step {cmd} with exit code {rc}")
            return rc

    vcmd = [sys.executable, "src/verify_against_original_gen18.py"]
    if args.gen18_root:
        vcmd += ["--gen18-root", args.gen18_root]
    if args.strict:
        vcmd.append("--strict")
    return run_cmd(vcmd, base_dir)


if __name__ == "__main__":
    sys.exit(main())
