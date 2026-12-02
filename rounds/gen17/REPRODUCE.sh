#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Verifying SHA256SUMS ==="
sha256sum -c SHA256SUMS

echo "=== 2. Running Gen-17 Automated Tests (Resource Counterexamples, RLIMIT_AS, Checkpoint, T5/OOD) ==="
python3 tests/test_gen17_suite.py

echo "=== 3. Running Full Gen-17 Experiments & Ω-H Profiling ==="
python3 src/run_gen17_all.py

echo "=== REPRODUCTION COMPLETE ==="
