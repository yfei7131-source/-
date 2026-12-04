# PROJECT Ω-H / H00-03-R1 — Portable Reproduction Guide

## Environment
- OS: Linux x86_64 (CPU-only, no CUDA)
- Compiler: `g++ 12.2.0` (`-O3 -march=native -std=c++17 -pthread -Wall -Wextra`)
- Python: `3.11.2`, Dependencies: `requirements.txt` (`numpy==2.1.3`, `scipy==1.15.2`)

## Reproduction (Zero Hardcoded Paths)
From `hardware/h00-03-r1/`:
```bash
# 1. Verify package checksums
sha256sum -c SHA256SUMS

# 2. Build C++17 v2.1 engine & run 5/5 portable unit + SHA256-lock negative tests
make all && make test

# 3. Run strict SHA256-locked verification against unmodified rounds/gen18/src/omega_uqm_gen18.py
python3 src/verify_against_original_gen18.py --gen18-root ../../rounds/gen18 --strict
```
