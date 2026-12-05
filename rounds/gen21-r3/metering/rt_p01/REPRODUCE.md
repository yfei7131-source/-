# PROJECT Ω / Gen-21-R3 — RT-P01 Reproducibility Guide (`REPRODUCE.md`)

## 1. Environment & Isolation Requirements
- **Host / OS**: WSL2 `Ubuntu 24.04` (`Linux 6.18.58.1-microsoft-standard-WSL2` x86_64) with user `systemd` D-Bus socket `/run/user/<uid>/bus` (zero `sudo`, zero system config edits)
- **Python Environment**: Conda `omega-rd` (`/home/zyd/miniforge3/envs/omega-rd/bin/python`, `Python 3.11.2`; runtime uses Python stdlib only, zero eager `numpy` import)
- **Git Branch & Protected Baseline**: Branch `agy/v3-a02-metering`, starting from locked v1.1 commit `3af4d9027465843081bcf205e14ac95c87e32b86` (`rounds/gen21-r3/metering/src/resource_meter_r3.py` SHA256 `769624ed...` remains 0-byte untouched)
- **Timing & Lock Rule**: Run timed dev verification strictly on Linux `ext4` (`/tmp/omega_v3_scratch/A02/rt_p01/`) under non-blocking exclusive `flock -n /tmp/omega_v3_shared/heavy_bench.lock` (A03 priority: exit immediately if lock busy, never delete lock) with single-thread BLAS/OMP variables.

## 2. Integrity Verification (RT-P01 + Untouched v1.1 + Untouched Gen-21-R2)

```bash
REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A02"
(cd "$REPO/rounds/gen21-r3/metering/rt_p01" && sha256sum -c SHA256SUMS)
(cd "$REPO/rounds/gen21-r3/metering" && sha256sum -c SHA256SUMS)
(cd "$REPO/rounds/gen21-r2" && sha256sum -c SHA256SUMS)
```

## 3. One-Click Reproduction (ext4 Scratch + Non-Blocking `flock -n`)

```bash
REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A02"
WORK="/tmp/omega_v3_scratch/A02/rt_p01/repro"
PY="/home/zyd/miniforge3/envs/omega-rd/bin/python"

rm -rf "$WORK" && mkdir -p "$WORK/rounds/gen21-r3/metering" /tmp/omega_v3_shared/coord
cp -a "$REPO/rounds/gen21-r2" "$WORK/rounds/gen21-r2"
cp -a "$REPO/rounds/gen21-r3/metering/rt_p01" "$WORK/rounds/gen21-r3/metering/rt_p01"

(
  exec 9>>/tmp/omega_v3_shared/heavy_bench.lock
  flock -n 9 || { echo "LOCK_BUSY (A03 priority) -> BLOCKED"; exit 42; }
  cd "$WORK"
  export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1

  # 1. Non-timed deterministic functional & isolation test suite (7/7 PASS)
  "$PY" -u rounds/gen21-r3/metering/rt_p01/tests/test_rt_p01_functional.py

  # 2. Preregistered minimal dev performance verification (Parts A-D, n=96)
  "$PY" -u rounds/gen21-r3/metering/rt_p01/tests/run_rt_p01_dev_bench.py
)
```

## 4. Delivered Files (`rounds/gen21-r3/metering/rt_p01/`)
- `RUNTIME_ARCHITECTURE.md`: Inherited IC01-C/IC01-D bottleneck diagnosis, 3-option architecture comparison, selected Option A design, state-pollution audit, and cold/warm/amortized conservation equations.
- `METERING_CONTRACT_DRAFT.md`: Additive `omega_metering_r3_v1.2_draft` Python/JSON schema and C ABI `OmegaMeterRecordV12` proposal for `A04` / `A05` integration (explicit `valid_fields_mask` / `None` anti-zero-fill rule).
- `PREREGISTRATION_RT_P01.json`: Pre-execution locked SHA256s, preserved `2/4/8/12/20 ms` + `0.20/0.50 ms` thresholds, and frozen dev bench protocol.
- `STATE.md`: Quantitative self-check results, honest anomalies/boundaries, zero-drift confirmation, and unchanged governance gates (`G4 FAIL`).
- `REPRODUCE.md`: This reproduction guide.
- `src/__init__.py`, `src/persistent_worker_runtime.py`: Standalone `PersistentCgroupWorkerRuntime` prototype (`WorkerStateGuard`, zero-fork D-Bus cgroup v2, `select.poll` non-blocking IPC, lifetime conservation ledger).
- `tests/test_rt_p01_functional.py`: 7-test non-timed deterministic functional & isolation suite.
- `tests/run_rt_p01_dev_bench.py`: Preregistered minimal dev performance verification runner.
- `data/dev_bench_execution_receipt.json`, `data/rt_p01_dev_bench_summary.json`, `data/rt_p01_dev_bench_trials.csv`, `data/rt_p01_dev_bench_episodes_raw.jsonl`: Raw single-batch execution receipts and 96-episode dataset.
- `logs/test_rt_p01_functional.log`, `logs/run_rt_p01_dev_bench.log`: Verbatim execution logs.
- `SHA256SUMS`: Cryptographic digest manifest for all files inside `rt_p01/`.
