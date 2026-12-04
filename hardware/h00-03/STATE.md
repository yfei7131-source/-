# PROJECT Ω-H / H00-03 — STATE.md

- **Track**: Mainline 2 — Novel Classical AI Computing Hardware R&D (`hardware/h00-03/GEMINI_TASK.md`)
- **Upstream Baseline Commit**: `67519935275943cb5d545302cdbb9c1102ef1044` (`ROADMAP.md` V2.0, `PROJECT_STATUS.md`, `rounds/gen18/`, `hardware/h00-02/`)
- **H00-02 Checkpoint Verification**: Local `omega_engine_gen17_python_code.bin` verified SHA-256 `77df371c6728d0cfc08cfea219ddff57e54a01e7d02357954738e9e2bd71f70a` (100% match with `hardware/h00-02/restore_checkpoint.py` expected SHA-256).
- **Executor**: Gemini (submitted for independent GPT review; GitHub `main` NOT modified; H01 remains **HOLD**)
- **Date**: 2026-12-03
- **Environment**: CPU-only (`Intel Xeon Platinum 8481C`, 2 vCPUs, 48 KiB L1d, 2 MiB L2, 105 MiB L3, AVX-512), `g++ 12.2.0` (`-O3 -march=native -std=c++17 -pthread -Wall -Wextra`), Python 3.11.2, NumPy 2.1.3, SciPy 1.15.2
- **Hardware PMU (`perf`)**: Unavailable in container (`perf` not installed)
- **Energy Measurement**: **能耗尚未实测** (No physical RAPL / power meter in sandbox container)
- **Freeze Policy**: NO procurement, NO PCB, NO RTL, NO tape-out, NO freezing of GPU/FPGA/ASIC, NO early start of H01.

## H00-03 Gate & Deliverable Audit

| Gate | Requirement | Status | Verified Evidence |
| :--- | :--- | :--- | :--- |
| **G1 (Gen-18 Oracle Alignment)** | Replace H00-02's legacy Gen-16 reference with exact Gen-18 Python oracle; record SHA256 & commit | **PASS** | `src/gen18_python_oracle.py` (exact `FastStrongPPMD`, `BoundedATQ`, `CASM`, `Sparse CoherentPhaseMix`, `MDL-Bayes Gate`; SHA256 logged in `data/h00_03_summary.json`). Zero Gen-16 reference imports. |
| **G2 (Per-Case & Per-Step Semantic Parity)** | Fix H00-02 `T5` (53.6%) & `OOD_2` (76.8%) gaps; verify per-case rollout & per-step probability parity | **PASS (BIT-EXACT)** | **645/645 (`100.0%`) per-case exact rollout parity** across 6 Gen-18 tasks (`OOD_1=100%`, `OOD_2=100%`, `OOD_3=100%` via CASM + autonomous `!`, `OOD_7=100%` ambiguity abstention, `T5=72%` exact match, `OOD_6_Mod11=0%` honest failure preserved). Across **13,500 real corpus byte steps**, `BPC diff <= 4.44e-16` (`0.00e+00` on `Real_Python_Code`) and `max_step_prob_diff <= 8.10e-15`! |
| **G3 (Full-Engine End-to-End Performance & Ablations)** | Optimize `gate_mix` & `PPMD`; ablate Dense vs Sparse CoherentPhaseMix & FP64/FP32/BF16 at identical correctness (p50/p95) | **PASS (MEASURED)** | At **100% exact semantic parity**: Train **42.3×–45.2×** (`2.20–2.84 s` $\to$ `48.6–65.4 ms`); Frozen Coherent Eval **42.8×–46.1×** (`568–712 ms` $\to$ `12.31–15.84 ms` p50). Sparse Bhattacharyya mix cut `gate_mix` share from **44.5% (H00-02) $\to$ 17.3%–18.3% (H00-03)** with `0.00e+00` BPC diff. Real 2-core batch scaling (`B=256`): **1.96×** (`0.83 MB/s`). |
| **G4 (Resource Guards, Checkpoints & Wide-Int)** | Hard byte/op/ATQ budgets, bit-exact v2 checkpoint, overflow-safe BigInt fallback, MT determinism | **PASS** | Binary checkpoint v2 (`0.65 MB`, 23× smaller than H00-02's 15.2 MB) verified `bit_exact=True` (`4.235008323056 == 4.235008323056`); 5/5 automated tests PASS. |
| **G5 (H01 Entry Gate Re-Audit)** | Re-verify H01 entry gates (equivalent engine + optimized multi-core CPU + physical RAPL + `>=3×` residual gap) | **HOLD — DO NOT ENTER H01** | Equivalent engine **CLOSED**; however physical RAPL energy remains **能耗尚未实测**, `perf` PMU unavailable, and remaining `ppmd` hotspot (`47%–48%`) still has clear CPU software optimization headroom (flat arena + active-set PPMD) before custom silicon is justified. |
