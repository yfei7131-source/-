#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Verifying SHA256SUMS ==="
sha256sum -c SHA256SUMS

echo "=== 2. Running Gen-19 Adversarial Resource & Blind-Test Automated Suite ==="
python3 tests/test_gen19_suite.py

echo "=== 3. Running Full Gen-19 Preregistered Blind, Continual & Open Language Benchmarks ==="
python3 src/run_gen19_all.py

echo "=== GEN-19 REPRODUCTION COMPLETE ==="
