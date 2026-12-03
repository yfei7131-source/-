# PROJECT Ω-H / H00-02 — Falsification, Discrepancy & Failure Log

1. **FALSIFIED — H00-01 Single-Core Micro-Kernel Sum as End-to-End Proxy**
   - H00-01 summed individual C micro-kernels to `1.34 us/byte`. Our **real end-to-end C++17 engine** (including full PPMD 256B distribution, ATQ, cross-anchor, stabilizer, MDL-Bayes gate, CoherentPhaseMix, and FFI) measured **`2.97–3.00 us/byte`** (`FP32`) — **`2.2×` slower than the micro-kernel sum**, directly proving why micro-kernel addition must NEVER substitute for end-to-end measurement.

2. **FALSIFIED — Discrete PCIe GPU, Traditional NPU, and PCIe FPGA vs Optimized 64-Core C++17 CPU**
   - Against our revised 64-core C++17 server CPU baseline (derived from `98.1%` measured 2-core scaling), modelled Discrete GPU (`0.15×–0.95×`), Traditional Systolic NPU (`<1×`), and PCIe FPGA (`0.35×–1.63×`) all fail to clear the `>= 3×` H01 entry threshold across `B = 1..256`.

3. **HONEST DISCREPANCY — C++17 vs Python BPC & Structural Rollout Parity**
   - **BPC**: On `Real_Python_Code` (5000 B), C++17 Frozen Coherent achieved `4.3637 BPC` vs Python reference `4.1309 BPC` (`+0.23 BPC` gap) due to `CompactCounts::MAX_SYMS = 16` hard-capping distinct symbols per PPMD context node (strictly bounded immutable struct vs Python unbounded `dict`). Increasing `MAX_SYMS` to `32` or `64` closes this gap at a direct memory trade-off.
   - **Structural Rollout**: C++17 achieved `OOD_1 = 100.0%`, `OOD_2 = 76.8%`, `T5_3Hop_MultiStep = 53.6%` (vs Gen-17 Python `100%`), because our simplified `BoundedATQ::step()` updates `prev_sep` on `;` clause boundaries between edges; fixing delimiter-class filtering in `BoundedATQ` is tracked for H00-03 without hardcoding task answers.

4. **UNAVAILABLE / UNMEASURED ENVIRONMENT GATES**
   - **Hardware PMU (`perf`)**: `perf` binary is not installed in the container; cache-miss and branch-miss hardware counters could not be read.
   - **Physical Power/Energy**: **能耗尚未实测** (no physical RAPL or external power meter).
   - **2-vCPU Ceiling**: Multi-core scaling was directly measured at `1T vs 2T` (`1.96×`); 64-core numbers are explicitly marked `DERIVED_FROM_MEASURED`.
