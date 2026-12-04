#!/usr/bin/env bash
# PROJECT Ω-H / A05 — Reproducible Three-Channel Workload Profiling Runner (WSL2 Ubuntu 24.04 + conda omega-rd)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PKG_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${PKG_DIR}/../.." && pwd)"
SCRATCH_DIR="${OMEGA_A05_SCRATCH:-/tmp/omega_v3_scratch/A05}"
LOCK_FILE="/tmp/omega_v3_shared/heavy_bench.lock"

mkdir -p "${SCRATCH_DIR}" /tmp/omega_v3_shared/coord "${PKG_DIR}/logs" "${PKG_DIR}/data"
touch "${LOCK_FILE}"

# Activate conda omega-rd
for p in "$HOME/miniforge3/etc/profile.d/conda.sh" "$HOME/miniconda3/etc/profile.d/conda.sh" "$HOME/anaconda3/etc/profile.d/conda.sh" "/opt/conda/etc/profile.d/conda.sh"; do
  if [ -f "$p" ]; then
    # shellcheck disable=SC1090
    source "$p"
    break
  fi
done
conda activate omega-rd

echo "=== STEP 0: ENVIRONMENT, GIT & LOCKED GEN21-R2 SHA256 VERIFICATION ===" | tee "${PKG_DIR}/logs/step0_env_and_sha256.log"
{
  date -u +"%Y-%m-%dT%H:%M:%SZ"
  grep -E '^(NAME|VERSION)=' /etc/os-release
  (cd "${REPO_ROOT}" && pwd && git branch --show-current && git rev-parse HEAD && git status --porcelain)
  lscpu | grep -E 'Model name|CPU\(s\):|Thread|Core|Socket|L1d|L1i|L2|L3'
  free -h
  which python && python --version
  python -c "import numpy as np; print('numpy:', np.__version__)"
  gcc --version | head -n 1
  echo "perf_event_paranoid=$(cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null || echo N/A)"
  (cd "${REPO_ROOT}/rounds/gen21-r2" && sha256sum -c SHA256SUMS)
} 2>&1 | tee -a "${PKG_DIR}/logs/step0_env_and_sha256.log"

echo "=== CHANNEL A: STATIC AST & DETERMINISTIC COUNTS (ZERO TIMING, NO LOCK) ==="
python "${SCRIPT_DIR}/channel_a_profiler.py" 2>&1 | tee "${PKG_DIR}/logs/channel_a_run.log"

echo "=== CHANNEL B: ISOLATED SUBPROCESS MEMORY PROFILING (ZERO TIMING, NO LOCK) ==="
python "${SCRIPT_DIR}/channel_b_memory.py" 2>&1 | tee "${PKG_DIR}/logs/channel_b_run.log"

echo "=== CHANNEL C: ZERO-INSTRUMENTATION LOCKED TIMING (HEAVY_BENCH.LOCK, 1 THREAD) ==="
(
  cd "${SCRATCH_DIR}"
  flock -x "${LOCK_FILE}" env \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
    python "${SCRIPT_DIR}/channel_c_timing.py"
) 2>&1 | tee "${PKG_DIR}/logs/channel_c_run.log"

echo "=== BUILD VERSIONED WORKLOAD IR V6 ==="
python "${SCRIPT_DIR}/build_workload_ir.py"

echo "=== RUN AUTOMATED INTEGRITY TESTS ==="
python "${PKG_DIR}/tests/test_a05_workload_suite.py" 2>&1 | tee "${PKG_DIR}/logs/self_test.log"

echo "=== A05 ALL CHANNELS & TESTS COMPLETE ==="
