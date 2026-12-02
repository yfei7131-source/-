# PROJECT Ω-H / H00-01 — Falsification & Anti-Illusion Log

1. **FALSIFIED — Treating Python Implementation Overhead as a Hardware Bottleneck**
   - **Claim Tested**: Gen-16 Python training takes `5–10 s` on `18 KB` (`~590 us/byte` train, `~120 us/byte` frozen coherent), suggesting immediate need for custom AI hardware.
   - **Refutation (MEASURED)**: Compiling the exact same Gen-16 hot kernels in `C11 -O3 -march=native` (`src/opt_cpu_kernels.c`) delivered **38.9×** speedup on `stabilizer_quotient`, **10.1×** on `suffix_anchor`, **11.5×** on `coherent_phase_mix (FP32)`, and **67.4×** on `wide_int128_fwht_contract`, reducing a single-core CPU byte step to **`~1.34 us/byte`** (`~0.75 MB/s` per core, L2-resident). Over 95% of Gen-16's raw Python wall-clock time was Python interpreter/dict/object overhead, NOT a silicon bottleneck.

2. **FALSIFIED — Unmeasured "85% Pointer/Trie Lookup" Hotspot Assumption**
   - **Refutation (MEASURED)**: Real per-operator profiling (`data/gen16_hotspot_profile.csv`) showed that in Python training, `stabilizer_quotient` is the #1 hotspot (**41.9%**), followed by `cross_anchor` (**24.4%**), `suffix_anchor` (**21.1%**), `mdl_bayes_gate` (**7.1%**), and `ppmd_trie` (**5.5%**). In Frozen Coherent evaluation, `ppmd_trie` jumps to **64.0%** solely because `CoherentPhaseMix` requires full 256-byte distributions.

3. **FALSIFIED — FP16 Precision for `CoherentPhaseMix`**
   - **Refutation (MEASURED)**: Quantizing 256-byte probabilities to IEEE-754 `FP16` caused **5/256** tail probabilities to underflow to exact `0.0` (risking `log2(0) = -inf` catastrophic BPC failure without log-domain scaling). **`FP32`** passed with `max_abs_err = 9.66e-8` and `KL < 1e-6 bits`.

4. **FALSIFIED — Traditional Dense Systolic NPU (INT8/BF16) for PROJECT Ω Workloads**
   - **Refutation (MODELLED)**: Dense systolic arrays cannot execute irregular open-addressing byte-hash/trie lookups or exact 128-bit integer contraction; ~92% of operations fall back to host scalar CPU plus `12 us` DMA penalty, yielding **`0.10×–1.06×`** vs a single optimized CPU core across `B = 1..4096`.

5. **FALSIFIED — Discrete PCIe GPU or PCIe FPGA for Single-Stream Interactive Latency (`B=1`)**
   - **Refutation (MODELLED vs MEASURED CPU)**: At `B=1`, PCIe launch/DMA latency (`6–15 us`) alone is **4×–11× slower** than executing the entire byte step on 1 C-O3 CPU core (`1.38–1.93 us`), yielding **`0.09×` (GPU)** and **`0.23×` (FPGA)**.

6. **UNMEASURED — Physical Power & Energy Consumption**
   - **能耗尚未实测**: No physical RAPL or external power meter is available in the offline sandbox; no Watt or Joules/byte claims are fabricated.
