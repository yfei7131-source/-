#!/usr/bin/env bash
# PROJECT OMEGA-H / H00-CPU-P01 (A05)
# Lock-Obedient Lightweight Build & Deterministic Verification Script (NO Perf/Stress Benchmarks)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
P01_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${P01_DIR}/../.." && pwd)"
BUILD_DIR="${OMEGA_A05_SCRATCH:-/tmp/omega_v3_scratch/A05}/cpu_p01_build"
LOCK_FILE="/tmp/omega_v3_shared/heavy_bench.lock"
HOLDER_FILE="/tmp/omega_v3_shared/heavy_bench.holder"

mkdir -p "${BUILD_DIR}" /tmp/omega_v3_shared/coord "${P01_DIR}/logs"
[ -e "${LOCK_FILE}" ] || : >> "${LOCK_FILE}"

# Activate conda omega-rd
for p in "$HOME/miniforge3/etc/profile.d/conda.sh" "$HOME/miniconda3/etc/profile.d/conda.sh" "$HOME/anaconda3/etc/profile.d/conda.sh" "/opt/conda/etc/profile.d/conda.sh"; do
  if [ -f "$p" ]; then
    # shellcheck disable=SC1090
    source "$p"
    break
  fi
done
conda activate omega-rd

# Obey A06 LOCK_PROTOCOL.md for lightweight compile and deterministic unit tests
exec 9>>"${LOCK_FILE}"
echo "[A05] Waiting for exclusive lock ${LOCK_FILE} (lightweight compile + unit tests only)..."
flock -x 9

cleanup_holder() {
  local rc=$?
  printf 'IDLE last_agent=A05 pid=%s utc_end=%s exit_code=%s task=cpu_p01_lightweight_build_and_unit_tests\n' \
    "$$" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${rc}" > "${HOLDER_FILE}"
  flock -u 9 || true
}
trap cleanup_holder EXIT

printf 'agent=A05 pid=%s utc_start=%s task=cpu_p01_lightweight_build_and_unit_tests\n' \
  "$$" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "${HOLDER_FILE}"

export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1

INC_DIR="${P01_DIR}/include"
SRC_FILES=(
  "${P01_DIR}/src/lpm_r2_abi_common.cpp"
  "${P01_DIR}/src/lpm_r2_wp01_int_compute.cpp"
  "${P01_DIR}/src/lpm_r2_wp02_ast_canon.cpp"
)

{
  echo "=== H00-CPU-P01 LIGHTWEIGHT STRICT BUILD & C++ UNIT TESTS ==="
  date -u +"%Y-%m-%dT%H:%M:%SZ"
  g++ --version | head -n 1
  gcc --version | head -n 1

  echo "--- [1/4] C11, C++17 & C++20 Header Syntax Check (-Wall -Wextra -Werror) ---"
  gcc -x c -std=c11 -fsyntax-only -Wall -Wextra -Werror -I"${INC_DIR}" "${INC_DIR}/omega_lpm_r2_cpu_abi_v1.h"
  g++ -x c++ -std=c++17 -fsyntax-only -Wall -Wextra -Werror -I"${INC_DIR}" "${INC_DIR}/omega_lpm_r2_cpu_abi_v1.h"
  g++ -x c++ -std=c++20 -fsyntax-only -Wall -Wextra -Werror -I"${INC_DIR}" "${INC_DIR}/omega_lpm_r2_cpu_abi_v1.h"
  echo "HEADER_SYNTAX_OK (C11+C++17+C++20)"

  echo "--- [2/4] Build Shared Library (-std=c++17 primary + -std=c++20 syntax verify, strict -O2 -fno-fast-math -Wall -Wextra -Werror, single-thread) ---"
  g++ -std=c++17 -O2 -fno-fast-math -fPIC -shared -Wall -Wextra -Werror \
    -I"${INC_DIR}" "${SRC_FILES[@]}" \
    -o "${BUILD_DIR}/libomega_lpm_r2_p01.so" -lm
  for f in "${SRC_FILES[@]}"; do
    g++ -std=c++20 -fsyntax-only -Wall -Wextra -Werror -I"${INC_DIR}" "$f"
  done
  echo "BUILT_SO=${BUILD_DIR}/libomega_lpm_r2_p01.so (C++17+C++20_PORTABLE)"

  echo "--- [3/4] Build & Run C++ Deterministic Unit Tests (Standard -std=c++17) ---"
  g++ -std=c++17 -O2 -fno-fast-math -Wall -Wextra -Werror \
    -I"${INC_DIR}" "${SRC_FILES[@]}" "${P01_DIR}/tests/test_wp01_wp02_unit.cpp" \
    -o "${BUILD_DIR}/test_wp01_wp02_unit" -lm
  "${BUILD_DIR}/test_wp01_wp02_unit"

  echo "--- [4/4] Build & Run C++ Unit Tests with ASan + UBSan (-std=c++17) ---"
  g++ -std=c++17 -O1 -g -fno-fast-math -fsanitize=address,undefined -fno-omit-frame-pointer \
    -Wall -Wextra -Werror \
    -I"${INC_DIR}" "${SRC_FILES[@]}" "${P01_DIR}/tests/test_wp01_wp02_unit.cpp" \
    -o "${BUILD_DIR}/test_wp01_wp02_asan" -lm
  ASAN_OPTIONS=detect_leaks=1:halt_on_error=1 UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1 \
    "${BUILD_DIR}/test_wp01_wp02_asan"
} 2>&1 | tee "${P01_DIR}/logs/build_and_cpp_unit.log"

echo "--- [5/5] Run Python Reference Differential Verification vs Locked OmegaLPMR2 ---"
OMEGA_P01_SO="${BUILD_DIR}/libomega_lpm_r2_p01.so" \
  python "${P01_DIR}/tests/verify_wp01_wp02_vs_python.py" 2>&1 | tee "${P01_DIR}/logs/python_diff_verify.log"

echo "=== H00-CPU-P01 BUILD & VERIFICATION COMPLETE (ZERO PERF BENCHMARKS RUN) ==="
