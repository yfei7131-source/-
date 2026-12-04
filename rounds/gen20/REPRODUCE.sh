#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Verifying SHA256SUMS ==="
sha256sum -c SHA256SUMS

echo "=== 2. Running Gen-20 Automated Adversarial & Wake-Sleep Tests ==="
python3 tests/test_gen20_suite.py

echo "=== 3. Running Gen-20 Controlled Equal-Budget Ablation & Open Language Suite ==="
python3 src/run_gen20_all.py

echo "=== GEN-20 REPRODUCTION COMPLETE ==="
