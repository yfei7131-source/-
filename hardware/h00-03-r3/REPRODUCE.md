# PROJECT Ω-H / H00-03-R3 — Reproduction Guide

## 1. Integrity Check
```bash
sha256sum -c SHA256SUMS
```

## 2. WP01 Strict Build, ASan/UBSan Security & G3 Tests (GCC 12 / GCC 14)
```bash
make clean && make all
make asan
python3 tests/test_h00_03_r3_suite.py
```

## 3. Live G1/WP02/G2/G4 Verification (Inside Full GitHub Repo Checkout)
From `hardware/h00-03-r3/` inside the checked-out repository (with unmodified `rounds/gen18/src/omega_uqm_gen18.py` and `resource_guard_gen18.py`):
```bash
python3 src/run_all.py --gen18-root ../../rounds/gen18 --strict
```
Exit code `0` requires: strict build pass, ASan/UBSan 10/10 pass, G3 7/7 pass, SHA-256 lock pass on both original Gen-18 files, step-by-step full-state & probability parity across all 4 modes, 256-dim vector/tail & checkpoint parity, and 625+20+40 case parity.
