# PROJECT Ω / Gen-21-R3 (A01) — One-Click Reproducibility Guide

## 1. Exact Verified Environment & Provenance

| Field | Exact Value |
| :--- | :--- |
| **OS / Kernel** | Ubuntu 24.04.5 LTS on WSL2 (`Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.39`) |
| **CPU / Threads** | `Intel(R) Core(TM) 5 210H` (`6` physical cores / `12` logical threads); executed single-threaded (`OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1`) |
| **RAM** | `7.6 GiB` WSL2 memory |
| **Conda Env / Python** | `omega-rd` (`/home/zyd/miniforge3/envs/omega-rd/bin/python3`), `Python 3.11.2` |
| **Packages** | `numpy==2.1.3` (Python standard library for all synthesis, timing, and analysis) |
| **Git Branch / Locked Base** | `agy/v3-a01-mechanism` from `ce279d2560811275d3dceede29020d95a53fccff` |
| **Upstream R2 Verification** | `rounds/gen21-r2/SHA256SUMS`: `27/27 OK` (strictly read-only) |
| **A02 Dependency** | **None consumed** (Phase-1 early falsification stop: `CANDIDATE_E_STATUS = WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2`; observed `agy/v3-a02-metering` local head `eb5bf8b16d286205b0780a2752bdd71b647ca364`, `A03` Phase-2 acceptance pending) |

## 2. One-Click Reproduction Commands (WSL2 ext4 Scratch, Zero Mutation of Historical Paths)

```bash
#!/usr/bin/env bash
set -euo pipefail

# Activate locked Conda environment
source /home/zyd/miniforge3/etc/profile.d/conda.sh
conda activate omega-rd

REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A01"
SCRATCH="/tmp/omega_v3_scratch/A01/repro"

# 1. Verify read-only Gen-21-R2 baseline integrity (27/27) and A01 deliverable checksums
(cd "$REPO/rounds/gen21-r2" && sha256sum -c SHA256SUMS)
(cd "$REPO/rounds/gen21-r3/mechanism" && sha256sum -c SHA256SUMS)

# 2. Stage read-only copies to WSL2 native ext4 scratch (avoids /mnt/d 9P I/O jitter)
rm -rf "$SCRATCH"
mkdir -p "$SCRATCH/rounds/gen21-r2" "$SCRATCH/rounds/gen21-r3/mechanism"
cp -r "$REPO/rounds/gen21-r2/src" "$REPO/rounds/gen21-r2/tests" "$SCRATCH/rounds/gen21-r2/"
cp -r "$REPO/rounds/gen21-r3/mechanism/src" "$REPO/rounds/gen21-r3/mechanism/tests" "$SCRATCH/rounds/gen21-r3/mechanism/"

export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
cd "$SCRATCH"

# 3. Run all 6 deterministic mechanism & counterexample unit tests (~0.5s, exit 0)
python3 -u rounds/gen21-r3/mechanism/tests/test_mechanism_counterexamples.py

# 4. Re-generate all 4 raw Phase-1 evidence files (Theorem 3, Theorem 4, R2 cost law & Defect D1,
#    and preserved Candidate E dev falsification CSV; ~9s on ext4, exit 0)
python3 -u rounds/gen21-r3/mechanism/src/mechanism_analysis.py --out-dir "$SCRATCH/out_data"
```

## 3. Delivered Files Under `rounds/gen21-r3/mechanism/`

- `STATE.md` — Final Phase-1 status, Candidate `E` withdrawal verdict, `A02`/`A03`/`A06` handoff contract, gate advisory.
- `MATH_MECHANISM_AND_FALSIFICATIONS.md` — First-principles mathematical bounds, cost law, Defects D1–D4, Propositions 1–2, Theorems 3–4, Candidate `E` falsification record, and prior-art attribution.
- `REPRODUCE.md` — This reproduction guide.
- `SHA256SUMS` — SHA-256 manifest for all delivered files in this directory.
- `src/mechanism_analysis.py` — Standalone evidence generator (`data/`).
- `src/candidate_e_falsified_prototypes.py` — Archived falsified Candidate `E` dev prototypes (`E_init`, `E_rev1`, `E_rev2`) and synthetic dev suite (`seed=202612`).
- `tests/test_mechanism_counterexamples.py` — `6` deterministic unit tests mechanically verifying Defects D1/D3, Propositions 1–2, Theorems 3–4, and `E` falsification.
- `data/theorem3_small_sample_r2_null.csv` — Closed-form `Beta(1/2, 2)` vs 20k Monte Carlo null FP table.
- `data/theorem4_arity_retention_and_ties.csv` — Exact Stage-1 retention, `(var, const)` extinction for $k \ge 4$, and `S3` tie-eviction ranks.
- `data/r2_stage_and_cost_law.json` — Empirical $\tau_{\text{new}}(M_{\text{mod}})$, $\tau_{\text{dup}}$, and Defect D1 (`line 1135`) counts.
- `data/candidate_e_falsification_dev_results.csv` — Full Phase-1 dev falsification table (`val_seed=9001` + `S1–S5`, `A/C/D` vs `E_init/E_rev1/E_rev2`).
- `logs/test_mechanism_counterexamples.log`, `logs/mechanism_analysis.log` — Captured raw execution logs.
