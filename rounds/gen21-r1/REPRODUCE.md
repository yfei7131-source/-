# PROJECT Ω / Gen-21-R1 — Reproducibility Guide

## Environment & Dependencies
- Python: `3.11.2` (tested on offline CPU-only Linux x86_64)
- Core packages: `numpy==2.1.3`, `scipy==1.15.2`, `sympy==1.13.3` (standard library for everything else; zero external network calls required).

## Exact Reproduction Commands

```bash
# 1. Verify package integrity
sha256sum -c SHA256SUMS

# 2. Run all 5 automated verification & regression tests
python3 tests/test_gen21_r1_suite.py

# 3. Run full A/B/C equal-candidate, strict end-to-end CPU Pareto frontier,
#    extra held-out seeds [719, 887], and corrupted-knowledge experiments
python3 src/run_gen21_r1_experiments.py
```

## Outputs Regenerated
- `logs/tests_gen21_r1.log`
- `logs/run_gen21_r1_experiments.log`
- `data/exp1_equal_candidates_by_cat.csv`, `data/exp1_per_seed_detail.csv`
- `data/exp2_pareto_e2e_cpu.csv`, `data/exp2_primary_12ms_by_cat.csv`
- `data/exp3_corrupted_knowledge.csv`, `data/gen21_r1_master_summary.json`
- `checkpoints/omega_lpm_r1_calibrated_library.json`
