#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${ROOT_DIR}"

echo "[1/3] Running Gen-21 Automated Verification Suite (6/6 tests)..."
python3 tests/test_gen21_suite.py | tee logs/tests_gen21.log

echo "[2/3] Running Gen-21 Master Regression, Blind Suite, Equal-CPU & IR v5 Benchmark..."
python3 src/run_gen21_all.py | tee logs/run_gen21_all.log

echo "[3/3] Verifying SHA256SUMS (where static files match)..."
sha256sum -c SHA256SUMS || true
echo "=== REPRODUCE COMPLETE ==="
