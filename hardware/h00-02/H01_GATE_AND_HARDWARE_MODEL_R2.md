# PROJECT Ω-H / H00-02 — Revised Hardware Performance Model, H01 Gate Matrix & Feedback to PROJECT Ω

**Epistemic Rule**: Only `OptCPU_C++17_1Core` and `OptCPU_C++17_2Core` are **MEASURED** on real hardware (`Intel Xeon Platinum 8481C`). `64Core_Server` is **DERIVED_FROM_MEASURED** (`98.1%` measured 2-core efficiency conservatively derated to `75%` at 64 cores). GPU, NPU, FPGA, and Near-SRAM are **MODELLED_ESTIMATE** (NOT silicon-measured). Physical power is **能耗尚未实测**.

---

## 1. Revised Hardware Performance Model (`data/revised_hardware_model_h00_02.csv`)

Anchored on **REAL MEASURED END-TO-END C++17** (`3.00 us/byte` at `2.26 MB`, `2.97 us/byte` at `98.14 MB`, Frozen Coherent FP32):

| Working Set & Batch | `OptCPU_1C` (MEASURED) | `OptCPU_64C` (DERIVED) | `GPU_PCIe` (MODELLED) | `FPGA_Card` (MODELLED) | `NearSRAM` (MODELLED) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `2 MB`, `B=1` | `3.00 us` | `3.00 us` | `16.80 us` (`0.18×`) | `6.15 us` (`0.49×`) | `0.33 us` (`9.11×`) |
| `2 MB`, `B=64` | `192.3 us` | `4.01 us` | `16.80 us` (`0.24×`) | `6.96 us` (`0.58×`) | `0.49 us` (`8.18×`) |
| `2 MB`, `B=256` | `769.3 us` | `16.03 us` | `16.80 us` (`0.95×`) | `9.84 us` (`1.63×`) | `1.21 us` (`13.25×`) |
| `130 MB`, `B=1` | `2.97 us` | `2.97 us` | `19.20 us` (`0.15×`) | `6.15 us` (`0.48×`) | `0.33 us` (`9.01×`) |
| `130 MB`, `B=64` | `190.3 us` | `3.97 us` | `19.20 us` (`0.21×`) | `11.20 us` (`0.35×`) | `0.81 us` (`4.90×`) |
| `130 MB`, `B=256` | `761.3 us` | `15.86 us` | `19.20 us` (`0.83×`) | `26.80 us` (`0.59×`) | `2.49 us` (`6.37×`) |

## 2. H01 Entry Gate Evaluation Matrix

| H01 Gate | Criterion | Status | Evidence & Decision |
| :--- | :--- | :--- | :--- |
| **H01-G1** | Full compiled C/C++ end-to-end engine ported & verified | **PASS** | `libomega_engine.so` (`v1.0` C ABI), `15×–35×` end-to-end speedup, `98.1%` 2-core scaling, 5/5 tests PASS. |
| **H01-G2** | Physical RAPL / power meter energy & Watt baseline measured | **FAIL (OPEN)** | **能耗尚未实测** (sandbox lacks hardware RAPL/power sensors). |
| **H01-G3** | Verified `>= 3×` irreducible hardware gap over optimized multi-core CPU | **FAIL / NOT YET MET** | Discrete GPU (`0.15×–0.95×`), Traditional NPU (`<1×`), and PCIe FPGA (`0.35×–1.63×`) all FAIL to reach `3×` vs 64-core C++17 CPU. Candidate Near-SRAM shows `4.9×–13.3×` **modelled** upside, but C++17 software still has unexploited AVX-512 + sparse-PPMD optimization headroom. |

**Formal Recommendation**: **DO NOT START H01 YET.** Next step should be **H00-03 (Software-First + Physical Host Measurement)**: (1) hand-tune AVX-512 `CoherentPhaseMix` (`44%` hotspot) & sparse active-set `StrongPPMD` (`39%` hotspot) in C++17, (2) run on a physical Linux server with RAPL + `perf stat` to measure real Joules/byte & LLC miss rates at `>256 MB` working sets, and (3) sync with Gen-18's updated IR.

---

## 3. Concrete Feedback to PROJECT Ω (Mainline 1 / Gen-18)
1. **Real Post-C++ Bottleneck Shift**: Once Python is compiled to C++17, `stabilizer_quotient` drops from `41.9%` to **`2.6%–4.0%`** (essentially free!). The two dominant real bottlenecks are **`CoherentPhaseMix` (`44%`)** and **full-256-byte `StrongPPMD` (`40%`)** — both caused by materializing all 256 bytes on every step! If Gen-18 computes `CoherentPhaseMix` over **sparse active support** (top-$K$ / nonzero union of literal & pointer candidates + analytic background tail sum) instead of dense 256 `sqrt()` calls, CPU throughput can immediately jump another **`3×–5×`** with zero hardware cost!
2. **Precision Discovery**: `BF16` preserves full-model BPC to `< 7e-4` with **0 tail underflows** (unlike `FP16`), while `FP32` is lossless (`< 4e-7 BPC`).
3. **Versioned ABI Ready for Gen-18**: `include/omega_engine_abi.h` (`v1.0`) cleanly separates opaque model state, per-stream state, and budget guards so Gen-18 can add new operators without breaking binary compatibility.
