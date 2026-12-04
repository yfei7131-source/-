# PROJECT Ω-H / H00-03-R2 — Reproduction Guide

## 1. Verify Package Integrity
```bash
sha256sum -c SHA256SUMS
```

## 2. Offline / Standalone Build, G3 Tests & Diagnostic Audit
```bash
make all
make test
python3 src/r1_vs_r2_divergence_repro.py
python3 src/cpp_standalone_audit.py
```

## 3. Live Strict Original Gen-18 Verification (Inside Full GitHub Repo Checkout)
From `hardware/h00-03-r2/` inside the checked-out repository (`commit 58f0dfe49dea5f431e6eb02a8afc6145f29375be`):
```bash
make all && make test
python3 src/verify_against_original_gen18.py --gen18-root ../../rounds/gen18 --strict
```
Or via the one-command orchestrator:
```bash
python3 src/run_all.py --gen18-root ../../rounds/gen18 --strict
```
This strictly locks `rounds/gen18/src/omega_uqm_gen18.py` (`78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`) and `rounds/gen18/src/resource_guard_gen18.py` (`6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`), verifies all 4 probability modes, full 256-dim probability vectors & low-probability tails, checkpoint restart, `625 + 20 + 40` cases, and (only if semantic equivalence passes) runs end-to-end Python vs C++ benchmarks.
