# PROJECT Ω-H / H00-01 — STATE.md

- **Track**: Mainline 2 — Novel Classical AI Computing Hardware R&D serving PROJECT Ω (`hardware/h00-01/GEMINI_TASK.md`)
- **Upstream Baseline Commit**: `5bcdf6019b9faf48ac9371310d48f91de174f026` (`ROADMAP.md` V2.0, `PROJECT_STATUS.md`, `rounds/gen16/`, `rounds/gen15/`, `quantum/p00-05-r2/`, `rounds/gen17/GEMINI_TASK.md`)
- **Executor**: Gemini (submitted for independent GPT review; GitHub `main` NOT modified; H01 NOT started)
- **Date**: 2026-12-02
- **Environment**: CPU-only (`Intel Xeon Platinum 8481C`, 2 vCPU, no CUDA), Python 3.11.2, `gcc` (`-O3 -march=native`), NumPy 2.1.3, SciPy 1.15.2
- **Energy Measurement**: **能耗尚未实测** (No physical RAPL / power meter in sandbox container)
- **Hardware Freeze Policy**: NO procurement, NO PCB, NO RTL, NO tape-out, NO freezing of GPU/FPGA/ASIC or training/inference product form. Ω-Q quantum research paused; R2 unclosed quantum cost projections are NOT used as hardware justification.

## H00-01 Deliverable & Gate Audit

| Gate | Requirement | Status | Verified Evidence & Provenance |
| :--- | :--- | :--- | :--- |
| **G1 (Real Gen-16 Profile)** | Run real Gen-16 `OmegaUQMGen16`, `CoherentPhaseMix`, & conditional CNF workloads; capture oracles & per-operator hotspots | **PASS (MEASURED)** | Executed on real `English_Prose` (14K/4K B), `Python_Code` (18K/5K B), `Chinese_Tech` (12K/3.5K B) & 3 CNF families (`data/gen16_hotspot_profile.csv`, `data/gen16_oracles.json`). Real Python training hotspots: `stabilizer_quotient` **41.9%**, `cross_anchor` **24.4%**, `suffix_anchor` **21.1%**, `mdl_bayes_gate` **7.1%**, `ppmd_trie` **5.5%**. Frozen Coherent shifts hotspot to `ppmd_trie` (**64.0%**) due to full-256B distribution requirement (`-0.1133 BPC` gain verified). |
| **G2 (Optimized CPU Baseline)** | Compile real C-O3 optimized CPU kernels to separate Python overhead from real hardware bottlenecks; precision audit | **PASS (MEASURED)** | Compiled `src/opt_cpu_kernels.c` (`gcc -O3 -march=native`). **Measured Python $\to$ C-O3 speedups**: `stabilizer_quotient` **38.9×** (`243 ns/B`), `suffix_anchor` **10.1×** (`141 ns/B`), `coherent_phase_mix` **11.5×** FP32 (`554 ns/B`, `KL < 1e-6 bits`), `wide_int128_fwht` **67.4×** (`19 ns/entry`, 128-bit bit-exact). **Falsified FP16** (`5/256` tail underflows to `0.0`). |
| **G3 (Multi-Arch Model & Falsification)** | Compare Optimized CPU vs GPU, NPU, FPGA, and Candidate Near-SRAM Accelerator with executable model | **PASS (MODELLED + MEASURED CPU)** | `src/arch_perf_model.py` (`data/arch_perf_model_h00_01.csv`). **Falsified** Traditional Systolic NPU across all batch sizes (`0.10×–1.06×`). **Falsified** Discrete PCIe GPU (`0.09×`) and FPGA (`0.23×`) at `B=1` single-stream due to `6–15 us` host dispatch vs `1.38 us` C-O3 CPU. Dedicated FPGA / Coherent Near-SRAM shows modelled value ONLY at high concurrency (`B >= 64–256`) or large working sets (`>16–64 MB`). |
| **G4 (Versioned IR & Trace)** | Define hardware-agnostic IR (`omega_h_ir_v1.0`) compatible with Gen-16 & Gen-17 without locking into Ω-UQM | **PASS** | `OMEGA_H_IR_SPEC_V1.md` & `data/gen16_ir_trace_v1.json` (6 abstract operator classes, access patterns, precision contracts, oracle hooks). |
| **G5 (Feasibility & Next Gates)** | Phased product feasibility, cost/resource ranges, H01 entry gates; recommend software-first when hardware unneeded | **PASS** | `HARDWARE_FEASIBILITY_AND_GATES.md`. Recommends **Phase 0 C/C++/Rust software optimization FIRST** (`10×–67×` free speedup) before committing to FPGA/ASIC hardware. |
| **G6 (QA & Integrity)** | Automated oracle/precision/IR unit tests & `SHA256SUMS` | **PASS** | 4/4 automated tests PASS (`0.179s`); all package files verified via `sha256sum -c SHA256SUMS`. |
| **G7 (Physical Power)** | Physical machine energy / wattage measurement | **OPEN (UNMEASURED)** | **能耗尚未实测** — requires physical x86/ARM host with RAPL / hardware power meter in H01. |
