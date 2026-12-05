# PROJECT Ω / Gen-21-R3 (A03) — Reproducibility Guide (`REPRODUCE.md`)

## 1. Locked Environment & Baseline
- **Branch**: `agy/v3-a03-validation`
- **Locked Execution Baseline (`main`)**: `ce279d2560811275d3dceede29020d95a53fccff`
- **Historical Research Baseline**: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **Immutable Stage-1 Pre-Registration Anchor Commit**: `55dd9adbd71fe36fa02d444ad22b7577d60adb0c`
- **OS / Kernel**: WSL2 Ubuntu 24.04 (`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`)
- **CPU**: `Intel(R) Core(TM) 5 210H` (`6` cores / `12` threads)
- **Runtime**: Conda env `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`)

## 2. Stage-1 Integrity & Pre-Registration Verification (Zero Lock Required)

```bash
source /home/zyd/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A03

# 1. Verify branch ownership (100% of changes under rounds/gen21-r3/validation/)
git diff --name-only ce279d2560811275d3dceede29020d95a53fccff

# 2. Verify SHA256 integrity of all A03 validation deliverables
(cd rounds/gen21-r3/validation && sha256sum -c SHA256SUMS)

# 3. Verify 5/5 locked original Gen-18 / Gen-20 sources
sha256sum \
  rounds/gen18/src/omega_uqm_gen18.py \
  rounds/gen18/src/resource_guard_gen18.py \
  rounds/gen20/src/omega_lpm_gen20.py \
  rounds/gen20/src/preregistered_blind_suite_gen20.py \
  rounds/gen20/src/resource_guard_gen20.py

# 4. Verify deterministic R3 blind suite counts & cryptographic digest (prints NO prompts/labels)
python rounds/gen21-r3/validation/src/blind_suite_r3.py
```

## 3. Stage-2 Command Template (Execute ONLY After A02 Locks Its Metering Commit)

> All timed Stage-2 and Stage-3 runs MUST execute on WSL2 ext4 (`/tmp/omega_v3_scratch/A03/`) while holding `/tmp/omega_v3_shared/heavy_bench.lock` with single-threaded BLAS (`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1`).

```bash
A02_SHA="<locked_a02_commit_sha>"
mkdir -p /tmp/omega_v3_shared/coord "/tmp/omega_v3_scratch/A03/deps/${A02_SHA}"
git -C /mnt/d/ai新架构及算力硬件开发/OMEGA_A03 archive "${A02_SHA}" \
  | tar -x -C "/tmp/omega_v3_scratch/A03/deps/${A02_SHA}"

# Acquire exclusive flock per integration/v3-first/LOCK_PROTOCOL.md, then run:
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
  /home/zyd/miniforge3/envs/omega-rd/bin/python3 \
  /mnt/d/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/src/audit_a02_metering.py \
  --a02-dir "/tmp/omega_v3_scratch/A03/deps/${A02_SHA}" \
  --a02-commit "${A02_SHA}" \
  --repo-root /mnt/d/ai新架构及算力硬件开发/OMEGA_A03 \
  --out-json /mnt/d/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/data/a02_metering_audit.json
```

## 4. Stage-3 Status
- **Status**: `WAIT_FOR_A02` (Stage 2 not started because `agy/v3-a02-metering` remains at baseline `ce279d2560811275d3dceede29020d95a53fccff`). Stage-3 runner commands and raw data paths will be appended upon Stage-2 `METERING_AUDIT_PASS` and `A01` final freeze.

---

## 5. Gen-21-R3-IC01-B Reproduction & Integrity Verification (Option C Dual-Track)

- **Commit 1 (`A03_IC01B_PREREG_SHA`)**: `fab9bf61255bd17d5256a405611e44d5f07a29c4`
- **A06 IC01-B Addendum Anchor**: `7994c5777958af55c405fd904ca4a206ad605a8f`
- **A02 Locked Metering Anchor**: `eb5bf8b16d286205b0780a2752bdd71b647ca364`

```bash
source /home/zyd/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A03

# 1. Verify 0-byte immutability of Stage-1 4 frozen files & Commit-1 PRE_REGISTRATION_SUPPLEMENT.md
git diff 55dd9adbd71fe36fa02d444ad22b7577d60adb0c -- \
  rounds/gen21-r3/validation/PRE_REGISTRATION.md \
  rounds/gen21-r3/validation/src/audit_a02_metering.py \
  rounds/gen21-r3/validation/src/blind_suite_r3.py \
  rounds/gen21-r3/validation/src/analyze_r3_results.py
git diff fab9bf61255bd17d5256a405611e44d5f07a29c4 -- \
  rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT.md

# 2. Verify 100% ownership & SHA256SUMS
git diff --name-only ce279d2560811275d3dceede29020d95a53fccff
(cd rounds/gen21-r3/validation && sha256sum -c SHA256SUMS)

# 3. Reproduce the exact single non-blind Smoke ADAPTER_DEFECT against read-only exported A02
mkdir -p /tmp/omega_v3_scratch/A03/deps/eb5bf8b16d286205b0780a2752bdd71b647ca364
git archive eb5bf8b16d286205b0780a2752bdd71b647ca364 \
  | tar -x -C /tmp/omega_v3_scratch/A03/deps/eb5bf8b16d286205b0780a2752bdd71b647ca364
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 \
  python -u rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_smoke.py \
  --a02-dir /tmp/omega_v3_scratch/A03/deps/eb5bf8b16d286205b0780a2752bdd71b647ca364 \
  --a02-commit eb5bf8b16d286205b0780a2752bdd71b647ca364 \
  --out-json /tmp/omega_v3_scratch/A03/ic01_b_smoke.json
```

*(Track 1 `run_ic01_b_track1_m1_m10.py` and Track 2 `run_ic01_b_track2_s1_s4.py` were NOT executed because Smoke failed and `Gen-21-R3-IC01-B` §2.B.3 mandates immediate stop without retry.)*


---

## 6. Gen-21-R3-IC01-B-R1 Reproduction & Integrity Verification (Post-Erratum Dual-Track Run)

- **`R1_ERRATUM_COMMIT`**: `7f2d09cc0a1e04ed7599be4f5d080d4d613d514c` (committed BEFORE any Smoke or timed experiment)
- **Prior IC01-B Anchors (Preserved `0` Bytes Changed)**: `fab9bf61255bd17d5256a405611e44d5f07a29c4` -> `6e4525f48c9ca938a4fccf6e0cf7c106861a0379`
- **A02 Locked Metering Anchor**: `eb5bf8b16d286205b0780a2752bdd71b647ca364` (`15/15` `SHA256SUMS` verified in read-only `git archive`)

```bash
source /home/zyd/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A03

# 1. Verify 0-byte immutability of Stage-1 4 frozen files, old IC01-B protocol/failure evidence, and R1_ERRATUM_COMMIT technical files
git diff 55dd9adbd71fe36fa02d444ad22b7577d60adb0c -- \
  rounds/gen21-r3/validation/PRE_REGISTRATION.md \
  rounds/gen21-r3/validation/src/audit_a02_metering.py \
  rounds/gen21-r3/validation/src/blind_suite_r3.py \
  rounds/gen21-r3/validation/src/analyze_r3_results.py
git diff fab9bf61255bd17d5256a405611e44d5f07a29c4 -- \
  rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT.md
git diff 6e4525f48c9ca938a4fccf6e0cf7c106861a0379 -- \
  rounds/gen21-r3/validation/ic01_b/IC01_B_REPORT.md \
  rounds/gen21-r3/validation/ic01_b/data/ic01_b_final_status.json \
  rounds/gen21-r3/validation/ic01_b/logs/ic01_b_smoke.log
git diff 7f2d09cc0a1e04ed7599be4f5d080d4d613d514c -- \
  rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT_ERRATUM.md \
  rounds/gen21-r3/validation/ic01_b/src/

# 2. Verify SHA256 integrity of all A03 validation deliverables
(cd rounds/gen21-r3/validation && sha256sum -c SHA256SUMS)

# 3. Exact R1 commands executed (ext4 scratch, 5 single-thread BLAS env vars, exclusive flock for Track 1 + Track 2):
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
A02_SHA="eb5bf8b16d286205b0780a2752bdd71b647ca364"
A02_DIR="/tmp/omega_v3_scratch/A03/deps/${A02_SHA}"
SCRATCH="/tmp/omega_v3_scratch/A03/r1"
mkdir -p "${A02_DIR}" "${SCRATCH}/track2"
git archive "${A02_SHA}" rounds/gen21-r3/metering | tar -x -C "${A02_DIR}"
(cd "${A02_DIR}/rounds/gen21-r3/metering" && sha256sum -c SHA256SUMS)

# 3a. Single R1 Smoke (exit_code=0, PASS 8/8)
python -B rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_smoke.py \
  --a02-dir "${A02_DIR}" --a02-commit "${A02_SHA}" \
  --out-json "${SCRATCH}/ic01_b_r1_smoke.json"

# 3b. Hold exclusive non-blocking flock /tmp/omega_v3_shared/heavy_bench.lock, then run Track 1 (exit_code=1, 7/10) + Track 2 (exit_code=1, S3 PASS / S1,S2,S4 FAIL)
python -B rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_track1_m1_m10.py \
  --a02-dir "${A02_DIR}" --a02-commit "${A02_SHA}" \
  --repo-root /mnt/d/ai新架构及算力硬件开发/OMEGA_A03 \
  --out-json "${SCRATCH}/ic01_b_r1_track1_m1_m10.json" \
  --sidecar-json "${SCRATCH}/ic01_b_r1_track1_sidecar.json"

python -B rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_track2_s1_s4.py \
  --a02-dir "${A02_DIR}" --a02-commit "${A02_SHA}" \
  --track1-sidecar-json "${SCRATCH}/ic01_b_r1_track1_sidecar.json" \
  --out-dir "${SCRATCH}/track2"
```


---

## 7. Gen-21-R3-IC01-D Independent Verification of A02 v1.1 (`3af4d902`)

Reproduce the locked IC01-D non-blind verification batch (`D_PREREG_COMMIT`: `44751d838d2f309f46a77d04d3dc598447a9bac2`) inside WSL2 Ubuntu 24.04.5 (`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`, Conda `omega-rd` Python 3.11.2 / NumPy 2.1.3) with active `systemd --user` cgroup v2 delegation (`XDG_RUNTIME_DIR=/run/user/1000`, `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`):

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1

REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A03"
A02_SHA="3af4d9027465843081bcf205e14ac95c87e32b86"
SCRATCH="/tmp/omega_v3_scratch/A03/ic01_d"
A02_DIR="${SCRATCH}/deps/${A02_SHA}"
mkdir -p "${A02_DIR}" "${SCRATCH}/work"

# 1. Read-only archive export of target A02 v1.1 commit & SHA256 verification
git -C "${REPO}" archive "${A02_SHA}" rounds/gen21-r3/metering rounds/gen21-r2 | tar -x -C "${A02_DIR}"
(cd "${A02_DIR}/rounds/gen21-r3/metering" && sha256sum -c SHA256SUMS)

# 2. Verify Stage-1 4 frozen blobs (55dd9ad), ic01_b/ immutability, and PREREG_SHA256SUMS
cd "${REPO}"
git diff --exit-code 55dd9adbd71fe36fa02d444ad22b7577d60adb0c -- \
  rounds/gen21-r3/validation/PRE_REGISTRATION.md \
  rounds/gen21-r3/validation/src/audit_a02_metering.py \
  rounds/gen21-r3/validation/src/blind_suite_r3.py \
  rounds/gen21-r3/validation/src/analyze_r3_results.py
(cd rounds/gen21-r3/validation/ic01_d && sha256sum -c PREREG_SHA256SUMS)

# 3. Single pre-batch Smoke gate (12/12 PASS, exit_code=0)
python -B rounds/gen21-r3/validation/ic01_d/src/run_ic01_d_smoke.py \
  --a02-dir "${A02_DIR}" --a02-commit "${A02_SHA}" \
  --out-json "${SCRATCH}/work/ic01_d_smoke.json"

# 4. Exclusive non-blocking heavy lock batch (1x Track 1 M1-M10 + 1x D02-D05 suite)
flock -n /tmp/omega_v3_shared/heavy_bench.lock bash -lc "
  python -B '${REPO}/rounds/gen21-r3/validation/ic01_d/src/run_ic01_d_track1_m1_m10.py' \
    --a02-dir '${A02_DIR}' --a02-commit '${A02_SHA}' \
    --out-json '${SCRATCH}/work/ic01_d_track1_m1_m10.json' \
    --sidecar-json '${SCRATCH}/work/ic01_d_track1_sidecar.json' || true
  python -B '${REPO}/rounds/gen21-r3/validation/ic01_d/src/run_ic01_d_suite.py' \
    --a02-dir '${A02_DIR}' --a02-commit '${A02_SHA}' \
    --out-dir '${SCRATCH}/work/suite' || true
"
```

Note: In the locked IC01-D batch (`44751d83`), `run_ic01_d_suite.py:684` exited `rc=2` at `D05.3` (omitted `--out-dir` for `--d05-3-worker`) after logging all 87 D03/D04 trials, D05.1, and D05.2 (`5/7 PASS`). Per the causal-freeze rule, zero code edits or retries were performed; verbatim logs and pure offline parsed tables are archived under `rounds/gen21-r3/validation/ic01_d/{data,logs}/`.


---

## 8. Gen-21-R3-IC01-D-R1 Targeted D05.3 Reproduction (`64b98b79`)

Reproduce the targeted D05.3 remediation run (`D_R1_PREREG_COMMIT`: `64b98b790916ed7c66b44490b1eb7cf67cdb7d03`, zero re-execution of historical 87 trials / D05.1 / D05.2 / D06) inside WSL2 Ubuntu 24.04.5 (`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`, Conda `omega-rd` Python 3.11.2 / NumPy 2.1.3):

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1

REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A03"
A02_SHA="3af4d9027465843081bcf205e14ac95c87e32b86"
SCRATCH="/tmp/omega_v3_scratch/A03/ic01_d_r1"
A02_DIR="${SCRATCH}/deps/${A02_SHA}"
mkdir -p "${A02_DIR}" "${SCRATCH}/work/smoke" "${SCRATCH}/work/formal"

# 1. Read-only archive export of locked A02 3af4d902 & integrity check
git -C "${REPO}" archive "${A02_SHA}" rounds/gen21-r3/metering rounds/gen21-r2 | tar -x -C "${A02_DIR}"
(cd "${A02_DIR}/rounds/gen21-r3/metering" && sha256sum -c SHA256SUMS)
(cd "${REPO}/rounds/gen21-r3/validation/ic01_d/r1" && sha256sum -c PREREG_R1_SHA256SUMS)

# 2. Lightweight static CLI/dir + persistence + worker startup Smoke (8/8 PASS)
python -B "${REPO}/rounds/gen21-r3/validation/ic01_d/r1/src/run_ic01_d_r1_d05_3.py" \
  --a02-dir "${A02_DIR}" --out-dir "${SCRATCH}/work/smoke" --smoke

# 3. Single exclusive-lock formal D05.3 run (2x6 ledger + N=0 + 15 negative controls + independent recomputation)
flock -n /tmp/omega_v3_shared/heavy_bench.lock \
  python -B "${REPO}/rounds/gen21-r3/validation/ic01_d/r1/src/run_ic01_d_r1_d05_3.py" \
    --a02-dir "${A02_DIR}" --out-dir "${SCRATCH}/work/formal" --formal
```


---

## 9. G4-A03-01 / Phase A Static Verification (Zero Timed Execution)

Verify frozen Phase A deliverables under `rounds/gen21-r3/validation/g4_a03_01/` without acquiring `heavy_bench.lock` or launching timed experiments:

```bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
PY="/home/zyd/miniforge3/envs/omega-rd/bin/python"
DIR="/mnt/d/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/g4_a03_01"
OUT="/tmp/omega_v3_scratch/A03/g4_phase_a_static"
mkdir -p "${OUT}"

"${PY}" -B "${DIR}/src/verify_g4_a03_01_correctness.py" --static-self-check --out-dir "${OUT}"
"${PY}" -B "${DIR}/src/run_g4_a03_01_phase_b.py" --static-self-check --out-dir "${OUT}"
(cd "${DIR}" && sha256sum -c PHASE_A_SHA256SUMS)
```

Phase B formal execution commands remain locked in `rounds/gen21-r3/validation/g4_a03_01/PRE_REGISTRATION.md` §6 and are refused fail-closed until A02 candidate commit lock & GPT Phase B authorization are supplied.


---

## 10. G4-A03-01 / Phase B Reproduction (`BASE` / `R1a` / `R1b` 3-Arm Independent Verification)

Reproduce the Phase B-00 preflight, Phase B-01 differential correctness, Phase B-02 single exclusive-lock timed batch, and pure offline statistical analysis (`PHASE_B_ADAPTER_COMMIT`: `dee3a007ae834a9fb16d6f65668d37d94a054e4b`):

```bash
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1

REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A03"
PY="/home/zyd/miniforge3/envs/omega-rd/bin/python"
PB="${REPO}/rounds/gen21-r3/validation/g4_a03_01/phase_b"
LOCK="${PB}/PHASE_B_DEPENDENCY_LOCK.json"
DEPS="/tmp/omega_v3_scratch/A03/g4_a03_01/deps"
WORK="/tmp/omega_v3_scratch/A03/g4_a03_01/repro"
mkdir -p "${DEPS}/BASE" "${DEPS}/R1a" "${DEPS}/R1b" "${WORK}/b01" "${WORK}/b02"

# 1. Export read-only snapshots of locked BASE / R1a / R1b commits
git -C "${REPO}" archive b08cccc315ffdb3f4d157460739ddc38012b980a rounds/gen21-r3/metering | tar -x -C "${DEPS}/BASE"
git -C "${REPO}" archive e7d449116a2aaea987db4247e4f00a4f0220bba4 rounds/gen21-r3/metering | tar -x -C "${DEPS}/R1a"
git -C "${REPO}" archive bec65b8b79b445bbbd04109f073ab7a986960478 rounds/gen21-r3/metering | tar -x -C "${DEPS}/R1b"

# 2. Verify frozen Phase A & Phase B-00 adapter checksums
(cd "${REPO}/rounds/gen21-r3/validation/g4_a03_01" && sha256sum -c PHASE_A_SHA256SUMS)
(cd "${PB}" && sha256sum -c PHASE_B_ADAPTER_SHA256SUMS)

# 3. Phase B-00 non-timed preflight (provenance + live-worker OS observer + unauth refusal)
"${PY}" -B "${PB}/src/run_phase_b01_correctness.py" \
  --lock-json "${LOCK}" --base-dir "${DEPS}/BASE" --r1a-dir "${DEPS}/R1a" --r1b-dir "${DEPS}/R1b" \
  --out-dir "${WORK}/pre_b01" --preflight-only
"${PY}" -B "${PB}/src/run_phase_b02_timed.py" \
  --lock-json "${LOCK}" --base-dir "${DEPS}/BASE" --r1a-dir "${DEPS}/R1a" --r1b-dir "${DEPS}/R1b" \
  --out-dir "${WORK}/pre_b02" --preflight-nontimed

# 4. Phase B-01 non-timed differential correctness (37 frozen checks + 5 GPT supplemental checks)
"${PY}" -B "${PB}/src/run_phase_b01_correctness.py" \
  --lock-json "${LOCK}" --base-dir "${DEPS}/BASE" --r1a-dir "${DEPS}/R1a" --r1b-dir "${DEPS}/R1b" \
  --out-dir "${WORK}/b01"

# 5. Phase B-02 single exclusive-lock formal timed batch (acquires heavy_bench.lock internally via flock LOCK_EX|LOCK_NB)
"${PY}" -B "${PB}/src/run_phase_b02_timed.py" \
  --lock-json "${LOCK}" --base-dir "${DEPS}/BASE" --r1a-dir "${DEPS}/R1a" --r1b-dir "${DEPS}/R1b" \
  --out-dir "${WORK}/b02" --phase-b-authorized

# 6. Pure offline statistical recomputation (reads persisted phase_b/data/ only)
"${PY}" -B "${PB}/src/analyze_phase_b_results.py"
```
