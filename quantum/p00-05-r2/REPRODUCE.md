# PROJECT Ω-Q / P00-05-R2 — Reproduction Guide

## Environment
- OS: Linux x86_64 (CPU-only, no CUDA)
- Python: `3.11.2`
- Dependencies: `requirements.txt` (`numpy==2.1.3`, `scipy==1.15.2`)

## One-Command Full Verification & Reproduction
From `quantum/P00-05-R2/`:
```bash
# 1. Verify cryptographic checksums
sha256sum -c SHA256SUMS

# 2. Run all 7 automated verification tests (including OS RLIMIT_AS & SIGKILL fault injection)
python3 -m unittest tests/test_r2_suite.py -v

# 3. Reproduce all R2 benchmarks, cost models, and real Gen-15 workload runs
python3 src/run_all.py
```
Note: `src/real_gen15_workloads.py` and `src/quantum_ai_math_r2.py` reference the upstream `rounds/gen15/` directory; if reproducing outside the workspace, update `GEN15_ROOT` / `GEN15_SRC` to point to the extracted `rounds/gen15/` folder from `PROJECT_OMEGA_GEN15.zip`.
