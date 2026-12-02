# PROJECT Ω-H / H00-01 — Reproduction Guide

## Environment
- OS: Linux x86_64 (CPU-only, no CUDA)
- Python: `3.11.2`, Compiler: `gcc` (C11, `-O3 -march=native`)
- Dependencies: `requirements.txt` (`numpy==2.1.3`, `scipy==1.15.2`)

## One-Command Full Verification & Reproduction
From `hardware/h00-01/`:
```bash
# 1. Verify cryptographic checksums
sha256sum -c SHA256SUMS

# 2. Reproduce profiling, C-O3 compilation/benchmark, multi-arch model, IR trace & unit tests
python3 src/run_all.py
```
Note: `src/gen16_workload_profiler.py` and `src/opt_cpu_benchmark.py` load the archived Gen-15/16 stdlib corpus/CNF generators via `GEN15_SRC`; if reproducing outside the workspace, point `GEN15_SRC` to the extracted `rounds/gen15/src` directory.
