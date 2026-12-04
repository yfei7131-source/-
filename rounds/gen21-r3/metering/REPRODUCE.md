# PROJECT Ω / Gen-21-R3 — A02 Metering Reproducibility Guide (`REPRODUCE.md`)

## 1. Environment Requirements
- **Host / OS**: WSL2 `Ubuntu 24.04` (`Linux 6.18.58.1-microsoft-standard-WSL2` x86_64)
- **Conda Environment**: `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`; zero extra packages required)
- **Git Baseline**: Branch `agy/v3-a02-metering` branched from `ce279d2560811275d3dceede29020d95a53fccff`
- **Filesystem Rule**: Execute all millisecond/microsecond timing runs on Linux `ext4` (`/tmp/omega_v3_scratch/A02/`), never directly on `/mnt/d` 9P, under exclusive `flock /tmp/omega_v3_shared/heavy_bench.lock` and single-thread BLAS/OMP variables.

## 2. Integrity Verification

```bash
# Inside WSL2 Ubuntu 24.04:
cd "/mnt/d/ai新架构及算力硬件开发/OMEGA_A02/rounds/gen21-r3/metering"
sha256sum -c SHA256SUMS

# Verify historical Gen-21-R2 directory remains byte-identical:
cd "/mnt/d/ai新架构及算力硬件开发/OMEGA_A02/rounds/gen21-r2"
sha256sum -c SHA256SUMS
```

## 3. One-Click Reproduction (Pure ext4 Scratch + Exclusive Lock)

```bash
source ~/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd

REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A02"
SCRATCH="/tmp/omega_v3_scratch/A02/repro"
mkdir -p /tmp/omega_v3_shared/coord
rm -rf "$SCRATCH"
mkdir -p "$SCRATCH/rounds/gen21-r3"
cp -a "$REPO/rounds/gen21-r2" "$SCRATCH/rounds/gen21-r2"
cp -a "$REPO/rounds/gen21-r3/metering" "$SCRATCH/rounds/gen21-r3/metering"

flock /tmp/omega_v3_shared/heavy_bench.lock bash -c "
  set -euo pipefail
  echo \"A02_REPRO \$\$ \$(date -Is)\" > /tmp/omega_v3_shared/heavy_bench.holder
  trap 'rm -f /tmp/omega_v3_shared/heavy_bench.holder' EXIT
  cd \"$SCRATCH\"
  export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
  export PYTHONDONTWRITEBYTECODE=1

  # 1. Run all 7 unit, conservation, adversarial subprocess, and R2 invariance tests (~0.3s)
  python3 -u rounds/gen21-r3/metering/tests/test_metering_r3_unit.py

  # 2. Run R2 defect reproduction, WSL2 kernel calibration, parent-child comparison, and locked regression (~1.5s)
  python3 -u rounds/gen21-r3/metering/tests/run_metering_r3_verification.py
"
```

## 4. Delivered Files (`rounds/gen21-r3/metering/`)
- `STATE.md`: Quantitative status, physical boundary disclosures, governance verdict (`READY_FOR_A03_INDEPENDENT_VERIFICATION`, no self-declared `G4 PASS`).
- `REPRODUCE.md`: This reproduction protocol.
- `METERING_INTERFACE.md`: Frozen `omega_metering_r3_v1.0` interface contract for `A01`/`A03`/`A05`/`A06`.
- `PREREGISTRATION_METERING_R3.json`: Locked test matrix, preserved `2/4/8/12/20 ms` + `0.20 ms` thresholds, and `2 / 2` revision log.
- `src/__init__.py`, `src/resource_meter_r3.py`: Standalone metering & OS-isolated subprocess guard module.
- `tests/test_metering_r3_unit.py`: 7-test automated conservation, adversarial probe, and output-invariance suite.
- `tests/run_metering_r3_verification.py`: Reproducible runner for defect reproduction, kernel calibration, and Step 3 regression.
- `data/defect_reproduction_r2.json`: Deterministic reproduction of R2 G4 Defects 1, 2, 3.
- `data/kernel_timing_calibration_wsl2.json`: Raw & summarized WSL2 6.18 timing precision, quantization, `RLIMIT_CPU` `cputimer` probe, and cross-CPU vs same-CPU calibration.
- `data/parent_child_accounting_comparison.csv`: 40-trial (`8` probes × `5` trials) real `os.wait4` + termination latency + parent monitor accounting log.
- `data/regression_r3_episodes.csv`, `data/regression_r3_summary.json`: Raw 87-episode regression records and exact integer-conserved summary.
- `logs/test_metering_r3_unit.log`, `logs/run_metering_r3_verification.log`: Verbatim execution logs.
- `SHA256SUMS`: Cryptographic digest manifest for all files above.
