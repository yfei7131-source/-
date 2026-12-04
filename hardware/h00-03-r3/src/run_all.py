"""
PROJECT OMEGA-H / H00-03-R3:
One-command portable orchestrator (WP01 strict build + ASan/UBSan + G3 tests + G1/WP02 verifier).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd: list[str], cwd: Path) -> int:
    print(f"$ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=str(cwd)).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run H00-03-R3 WP01 build, ASan/UBSan, G3 tests, and original Gen-18 verifier")
    parser.add_argument("--gen18-root", default=None, help="Path to unmodified rounds/gen18 directory")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if original Gen-18 is missing or fails")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent.parent
    for cmd in [
        ["make", "all"],
        ["make", "asan"],
        [sys.executable, "tests/test_h00_03_r3_suite.py"],
    ]:
        rc = run_cmd(cmd, base_dir)
        if rc != 0:
            return rc

    vcmd = [sys.executable, "src/verify_against_original_gen18.py"]
    if args.gen18_root:
        vcmd += ["--gen18-root", args.gen18_root]
    if args.strict:
        vcmd.append("--strict")
    return run_cmd(vcmd, base_dir)


if __name__ == "__main__":
    sys.exit(main())
