# PROJECT Ω / Gen-15 — Reproduction Guide

## Environment
- OS: Linux x86_64 (CPU-only, no CUDA)
- Python: `3.11.2`
- Required packages: see `requirements.txt` (`numpy==2.1.3`, `scipy==1.15.2`)

## One-Command Full Verification & Reproduction
From `rounds/gen15/`:
```bash
# 1. Verify package file checksums
sha256sum -c SHA256SUMS

# 2. Run all 15 automated unit & regression tests
python3 -m unittest tests/test_gen15_suite.py -v

# 3. Reproduce all P0, P1, P2, P3/P4, and P5 experiments & logs
python3 src/run_all.py
```

## Directory Layout
- `STATE.md`: Gate status table & unclosed items
- `REPORT.md`: Concise research summary & Gen-16 direction
- `MATH_DERIVATIONS.md`: Formal proofs, counterexamples & originality audit
- `FALSIFICATION_LOG.md`: All rejected hypotheses & failure boundaries
- `OMEGA_Q_INTERFACE.md`: Extracted IR primitives & Ω-Q quantum offload contract
- `src/`: Source code (`resource_meter.py`, `p0_gen14_replication.py`, `p1_boundary_solvers.py`, `p2_cost_selector.py`, `p3_unified_quotient.py`, `p5_omega_q_ir.py`, `run_all.py`)
- `tests/`: Automated unit & regression tests (`test_gen15_suite.py`)
- `data/`: Raw experimental CSVs, `omega_q_workloads.json`, `raw_generation_samples.txt`
- `checkpoints/`: Saved `OmegaUQM` model checkpoint (`omega_uqm_python_code.json`)
- `logs/`: Raw execution logs for tests and P0–P5 benchmarks
- `SHA256SUMS`: Cryptographic checksums of all package files
