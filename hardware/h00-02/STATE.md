# PROJECT Ω-H / H00-02 — STATE.md

- **Track**: Mainline 2 — Novel Classical AI Computing Hardware R&D (`hardware/h00-02/GEMINI_TASK.md`)
- **Upstream Baseline Commit**: `df890e8c5408af71f396b4d31f1e616b7f693772` (`ROADMAP.md` V2.0, `PROJECT_STATUS.md`, `rounds/gen17/`, `hardware/h00-01/`)
- **Executor**: Gemini (submitted for independent GPT review; GitHub `main` NOT modified; H01 NOT started)
- **Date**: 2026-12-02
- **Build & Host**: `g++ 12.2.0` (`-O3 -march=native -std=c++17 -pthread -Wall -Wextra`), Intel Xeon Platinum 8481C (2 vCPUs, 48 KiB L1d, 2 MiB L2, 105 MiB L3, AVX-512F/DQ/BW/VL/BF16/FP16), Python 3.11.2, NumPy 2.1.3, SciPy 1.15.2
- **Hardware PMU (`perf`)**: Unavailable (`perf binary not installed in container`)
- **Energy Measurement**: **能耗尚未实测** (No physical RAPL / power meter in sandbox container)
- **Freeze Policy**: NO procurement, NO PCB, NO RTL, NO tape-out, NO freezing of GPU/FPGA/ASIC, NO early start of H01.

## H00-02 Gate & Deliverable Audit

| Gate | Requirement | Status | Verified Evidence |
| :--- | :--- | :--- | :--- |
| **G1 (End-to-End C++17 Port)** | Full C++17 port of Gen-17 engine (train, frozen/online linear & coherent, ATQ, stabilizer, suffix/cross-anchor, MDL-Bayes gate, rollout, binary checkpoint, overflow-safe wide-int) | **PASS** | `src/omega_engine.cpp` + `include/omega_engine_abi.h` (`v1.0`). Zero-warning build (`libomega_engine.so`). End-to-end measured speedups (incl. FFI & init) on 3 real Gen-17 corpora: Train **15.1×–15.7×** (`49–64 ms` vs `747–983 ms` Py), Frozen Coherent **33.3×–34.8×** (`13.5–17.4 ms` vs `471–591 ms` Py). Binary checkpoint round-trip bit-exact (`abs_diff = 0.0`). |
| **G2 (Bounded Memory & Resource Counterexamples)** | Close negative budget, mutable-object bypass, unbounded ATQ, and silent 128-bit overflow | **PASS** | Flat immutable value-type open-addressing hash arenas (no mutable-object bypass), `omega_engine_create` rejects negative/zero/insufficient budgets (`-2`/`-3`), `BoundedATQ` hard-caps edges (`atq_edge_caps_hit > 0`), `omega_wide_int_fwht_contract` detects `__int128` overflow and falls back to exact arbitrary-precision `BigInt` (`129-bit` exact match verified). 5/5 automated tests PASS (`0.030s`). |
| **G3 (Full-Model Precision & Multi-Core Scaling)** | Full-model FP64/FP32/BF16 audit; real 1T vs 2T multi-core & `2 MB..98 MB` working-set scaling | **PASS (MEASURED)** | Full-model `FP32` drift `< 4e-7 BPC` (lossless); `BF16_SIM` drift `< 7e-4 BPC` with **0 tail underflows** (superior to `FP16`). Real 2-core scaling reaches **1.96×** (`98.1%` parallel efficiency) at `B=256`. Working set `2.26 MB → 98.14 MB` stays flat at `2.97–3.00 us/B` inside Xeon's 105 MiB L3. |
| **G4 (Remaining Hotspots & Revised Model)** | Measure real remaining C++17 hotspots; revise H00-01 model anchored on optimized multi-core CPU | **PASS** | Remaining C++17 frozen coherent hotspots inverted completely vs Python: `gate_mix` **43.7%–45.0%**, `ppmd` **39.2%–41.1%**, `anchor` **9.1%–10.0%**, `stabilizer` **2.6%–4.0%** (down from 41.9% in Python!), `atq` **2.8%–3.1%**. Against 64-core optimized C++17 CPU, modelled GPU (`0.15×–0.95×`), NPU (`<1×`), and PCIe FPGA (`0.35×–1.63×`) all fail to reach `>= 3×`. |
| **G5 (Structural OOD Parity)** | End-to-end C++17 rollout on Gen-17 structural/OOD tasks | **PARTIAL** | `OOD_1_UnseenDelim_MultiCharKV` = **100.0%**, `OOD_2_LengthExtrap_6Hop_Shuffled` = **76.8%**, `T5_3Hop_MultiStep` = **53.6%** (honestly reported; separator-overwrite edge case in `BoundedATQ` documented in `FALSIFICATION_AND_FAILURE_LOG.md`). |
| **G6 (H01 Entry Gate Decision)** | Evaluate H01 entry criteria (full port + physical RAPL + verified `>= 3×` residual gap) | **HOLD — DO NOT ENTER H01** | Physical power is **能耗尚未实测**; GPU/FPGA/NPU fail `>= 3×` vs optimized multi-core CPU; C++17 engine still has large software headroom (explicit AVX-512 intrinsics for `gate_mix` 44% + sparse active-set PPMD for `ppmd` 39%). **Continue software optimization & physical RAPL benchmarking first.** |
