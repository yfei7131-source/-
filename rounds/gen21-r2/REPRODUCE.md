# PROJECT Ω / Gen-21-R2 — One-Click Reproducibility Guide

## Environment & Dependencies
- **OS / CPU**: Linux x86_64 (offline CPU-only execution; zero network access required)
- **Python**: `3.11.2`
- **Packages**: `numpy==2.1.3` (standard library for all timing, subprocess isolation, parsing, and synthesis)

## One-Click Verification & Reproduction

```bash
# 1. Verify SHA256 integrity of every delivered source, test, data, log, checkpoint, and doc file
sha256sum -c SHA256SUMS

# 2. Run all 6 automated WP01/WP02/regression tests (~1.5s)
python3 tests/test_gen21_r2_suite.py

# 3. Reproduce full G1 provenance check, WP01 R1 overrun reproduction & 4ms/subprocess stress suite,
#    WP02 6-factor N3 root-cause isolation, and WP03 A/B/C/D equal-budget + blind holdout experiments (~65s)
#    (Optional: set OMEGA_COMMON_INPUTS_DIR=/path/to/unpacked/OMEGA_GEMINI_COMMON_INPUTS to also run
#     live SHA256 + 125-episode execution of locked original OmegaLPMGen20; auto-detected if placed in ../inputs/common or repo root)
python3 -u src/run_gen21_r2_experiments.py
```

## Generated Artifacts
- `logs/tests_gen21_r2.log`, `logs/run_gen21_r2_experiments.log`
- `checkpoints/omega_lpm_r2_calibrated_library.json`
- `data/preregistration_r2.json`, `data/g1_locked_sources_verification.json`
- `data/wp01_r1_audit_reproduction.csv`, `data/wp01_budget_stress_and_subprocess.csv`
- `data/wp02_n3_root_cause_isolation.csv`
- `data/wp03_r1_audit_12ms_by_cat.csv`, `data/wp03_r1_5seed_12ms_summary.csv`
- `data/wp03_pareto_frontier_e2e.csv`
- `data/wp03_new_blind_holdout_by_cat.csv`, `data/wp03_new_blind_holdout_summary.csv`
- `data/wp03_corrupted_8macros_stress.csv`, `data/gen21_r2_master_summary.json`
