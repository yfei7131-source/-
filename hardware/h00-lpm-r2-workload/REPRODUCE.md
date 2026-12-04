# PROJECT Ω-H / A05 — Reproducibility Guide (`REPRODUCE.md`)

## 1. Environment & Locked Baseline Requirements
- **OS / Runtime**: WSL2 Ubuntu 24.04.5 LTS (`x86_64`), Conda environment `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`), `gcc 13.3.0`.
- **Workspace**: `/mnt/d/ai新架构及算力硬件开发/OMEGA_A05` (branch `agy/v3-a05-workload`, base commit `ce279d2560811275d3dceede29020d95a53fccff`).
- **Scratch & Lock**: ext4 scratch `/tmp/omega_v3_scratch/A05/` (never committed); exclusive Channel-C lock `/tmp/omega_v3_shared/heavy_bench.lock`.
- **Source Immutability**: `rounds/gen21-r2/` is read-only (`27/27` files verified against `rounds/gen21-r2/SHA256SUMS` before each run).

## 2. One-Shot Full Reproduction (WSL2)
```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A05
bash hardware/h00-lpm-r2-workload/src/run_all_channels.sh
```

## 3. Step-by-Step Channel Reproduction (WSL2)
```bash
source ~/miniforge3/etc/profile.d/conda.sh && conda activate omega-rd
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A05
mkdir -p /tmp/omega_v3_scratch/A05 /tmp/omega_v3_shared/coord
touch /tmp/omega_v3_shared/heavy_bench.lock

# Step 0: Verify locked Gen-21-R2 SHA256SUMS
(cd rounds/gen21-r2 && sha256sum -c SHA256SUMS)

# Channel A: Static AST inventory + deterministic operator/shape/byte counts (ZERO timing, no lock)
python hardware/h00-lpm-r2-workload/src/channel_a_profiler.py

# Channel B: Isolated subprocess memory/bloat/library-scaling profiling (ZERO timing, no lock)
python hardware/h00-lpm-r2-workload/src/channel_b_memory.py

# Channel C: Zero-instrumentation locked timing + Python-vs-intrinsic decomposition (exclusive flock, 1 thread, ext4)
(
  cd /tmp/omega_v3_scratch/A05
  flock -x /tmp/omega_v3_shared/heavy_bench.lock env \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 \
    python /mnt/d/ai新架构及算力硬件开发/OMEGA_A05/hardware/h00-lpm-r2-workload/src/channel_c_timing.py
)

# Build versioned Workload IR v6 JSON directly from Channels A/B/C datasets
python hardware/h00-lpm-r2-workload/src/build_workload_ir.py

# Run 6/6 automated integrity & three-channel isolation tests
python hardware/h00-lpm-r2-workload/tests/test_a05_workload_suite.py

# Verify A05 deliverable checksums
(cd hardware/h00-lpm-r2-workload && sha256sum -c SHA256SUMS)
```

## 4. Expected Verification Outputs
- `rounds/gen21-r2/SHA256SUMS`: `27/27 OK`.
- `channel_a_profiler.py`: `12/12` prototypes `bit_exact_parity=True`, zero timing keys.
- `channel_b_memory.py`: `12` isolated subprocess profiles + object bloat table + `L=0..32` library curve + 50-episode stability trace.
- `channel_c_timing.py`: `60` raw timing rows (`12 x 5` repeats), `0` strict overruns, `C-O3` micro-kernel floor compiled & executed inside `/tmp/omega_v3_scratch/A05/`.
- `test_a05_workload_suite.py`: `6/6 PASS`.
- `hardware/h00-lpm-r2-workload/SHA256SUMS`: `100% OK`.
