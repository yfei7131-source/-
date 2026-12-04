# PROJECT Ω-H / H00-03-R1 — STATE.md

- **Track**: Mainline 2 — Targeted Correction Round (`hardware/h00-03-r1/GEMINI_TASK.md`; NOT H00-04, NOT H01)
- **Upstream Baseline Commit**: `a1ce15fc4d1007e5d9e6850bbdef364fb88b5819` (`PROJECT_STATUS.md`, `ROADMAP.md`, `rounds/gen18/`, `hardware/h00-03/`)
- **Expected Original Gen-18 Oracle Fingerprints**:
  - `rounds/gen18/src/omega_uqm_gen18.py`: `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`
  - `rounds/gen18/src/resource_guard_gen18.py`: `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`
- **Executor**: Gemini (submitted for independent GPT review; GitHub `main` NOT modified; H01 remains **HOLD**)
- **Date**: 2026-12-03
- **Environment**: Offline CPU-only container (`Intel Xeon Platinum 8481C`, 2 vCPUs, `g++ 12.2.0 -O3 -march=native -std=c++17 -pthread -Wall -Wextra`, Python 3.11.2, NumPy 2.1.3). Outbound internet disabled in container settings; remote browser cannot write files to VM disk.
- **Energy Measurement**: **能耗尚未实测** (No physical RAPL / power meter; `perf` unavailable)

## Honest Gate Audit (G1–G5 & H01 — Zero Fabricated Equivalence Claims)

| Gate | Requirement | Status | Honest Evidence & Root Cause |
| :--- | :--- | :--- | :--- |
| **G1 (Original Gen-18 Oracle Lock)** | Directly import unmodified `rounds/gen18/src/omega_uqm_gen18.py` verified by SHA-256; zero rewritten oracle | **BLOCKED_OFFLINE (HARNESS READY)** | Built strict SHA-256-locked importer (`src/verify_against_original_gen18.py`, tested by `test_sha256_lock_rejects_rewritten_oracle`). Because this offline container lacks `rounds/gen18/src/omega_uqm_gen18.py` on disk and outbound internet is disabled, live runtime execution against original `omega_uqm_gen18.py` is **honestly marked BLOCKED_OFFLINE** (NOT PASS). Ready for 1-command execution by GPT inside repo checkout (`--gen18-root rounds/gen18 --strict`). |
| **G2 (Root-Cause C++ Semantic Fixes)** | Diagnose 595/645 & T5 72% mismatch via original `omega_uqm_gen18.py` and fix C++ (not Python) | **FIXED IN C++ / PENDING LIVE ORIGINAL RUN** | Diagnosed all 4 source discrepancies directly from `rounds/gen18/src/omega_uqm_gen18.py` via remote browser and fixed in `src/omega_engine_v2_r1.cpp` (`v2.1`): (1) removed unauthorized `_is_clause_break` in `BoundedATQ` & fixed non-sticky `ambig` + monotonic `step_pos` -> **`T5_3Hop_MultiStep` jumped from `72.0%` to `125/125 (100.0%)`**, all 5 OOD tasks `625/625 (100.0%)`; (2) fixed `CASM` insertion-order tie-breaking; (3) fixed `mech_log_odds["casm_span"] = 1.5`; (4) replaced 64-bit hashed `PPMD`/role keys with exact byte-string keys. **No equivalence speedup claimed** until live original run passes. |
| **G3 (Portability & Resource/Precision Guards)** | Remove all hardcoded absolute paths; verify budgets, checkpoints, MT, and overflow-safe BigInt | **PASS** | Zero hardcoded `/working_dir/...` paths anywhere in `hardware/h00-03-r1/`. Binary checkpoint `v2.1` (`0.80 MB`) `bit_exact=True`; `FP32` delta `-1.26e-08 BPC`; 5/5 portable tests PASS (`0.025s`). |
| **G4 (End-to-End Equivalence Speedup)** | Report speedup vs original Gen-18 ONLY after live equivalence passes | **DEFERRED / NOT CLAIMED** | Per Task Rule #4, H00-03's `42×–46×` speedup is **NOT carried forward** as an equivalence claim. Standalone C++17 v2.1 metrics (`81.36 ms` train, `18.24 ms` p50 frozen FP32) are explicitly labelled `CPP_STANDALONE_SELF_CHECK_NOT_EQUIVALENCE_PROOF`. |
| **G5 / H01** | Re-evaluate H01 entry gates | **HOLD — DO NOT ENTER H01** | Live original Gen-18 equivalence pending repo-checkout run (`G1`); physical RAPL energy **能耗尚未实测**; no hardware procurement/PCB/RTL/freezing initiated. |
