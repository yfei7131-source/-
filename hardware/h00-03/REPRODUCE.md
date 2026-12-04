# PROJECT Ω-H / H00-03 — Reproduction Guide

## Environment
- OS: Linux x86_64 (CPU-only, no CUDA)
- Compiler: `g++ 12.2.0` (`-O3 -march=native -std=c++17 -pthread -Wall -Wextra`)
- Python: `3.11.2`, Dependencies: `requirements.txt` (`numpy==2.1.3`, `scipy==1.15.2`)

## One-Command Full Build, Parity Audit & Benchmark
From `hardware/h00-03/`:
```bash
# 1. Verify cryptographic checksums
sha256sum -c SHA256SUMS

# 2. Build libomega_engine_v2.so, run 5/5 cross-language parity & BigInt tests, and reproduce all benchmarks
python3 src/run_all.py
```
Or via `make`:
```bash
make all && make test && make bench
```
