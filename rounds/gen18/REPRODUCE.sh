#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Verifying SHA256SUMS ==="
sha256sum -c SHA256SUMS

echo "=== 2. Running Gen-18 Automated Tests (4 Audit Resource Counterexamples, Sparse CoherentMix, OOD_3/6/7) ==="
python3 tests/test_gen18_suite.py

echo "=== 3. Running Full Gen-18 Open Language, OOD, Continual Learning & Ω-H IR v2 Suite ==="
python3 src/run_gen18_all.py

echo "=== GEN-18 REPRODUCTION COMPLETE ==="
