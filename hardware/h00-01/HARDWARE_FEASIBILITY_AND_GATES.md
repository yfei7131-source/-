# PROJECT Ω-H / H00-01 — Phased Product Feasibility, Resource Budget & H01 Entry Gates

**Strict Scope**: No device procurement, no PCB, no RTL, no tape-out, no premature freezing of GPU/FPGA/ASIC or training/inference product form. All non-CPU numbers below are **MODELLED** planning ranges (NOT silicon measurements); physical power is **能耗尚未实测**.

---

## 1. Architecture Comparison Summary (`data/arch_perf_model_h00_01.csv`)

| Candidate Architecture | Provenance | `B=1` Latency (2 MB / 64 MB) | `B=256` Speedup vs 1-Core C-O3 CPU | Fit Verdict for PROJECT Ω |
| :--- | :--- | :--- | :--- | :--- |
| `Python_Gen16_1Core` | MEASURED | `120.5 us` | `0.01×` | Baseline research prototype only |
| `Optimized_CPU_C_O3_1Core` | MEASURED (L2) / DERIVED (64 MB) | **`1.38 us` / `1.93 us`** | `1.00×` (64-core server $\approx 50\text{–}64\times$) | **#1 Best Near-Term Platform** (`$0` hardware NRE) |
| `Traditional_NPU_Systolic` | MODELLED | `13.27 us` / `13.77 us` | `1.05×` / `1.06×` | **REJECTED** (host scalar fallback on irregular hash/trie) |
| `Discrete_GPU_PCIe` | MODELLED | `15.56 us` / `16.96 us` | `22.7×` / `29.1×` | **POOR at low batch**; moderate only at large batch `B>=256` |
| `FPGA_BRAM_Hash_Pipeline` | MODELLED | `6.08 us` / `6.08 us` | `47.5×` (2 MB BRAM) / `28.9×` (64 MB) | **Conditional Prototype Candidate** when `B>=64` & BRAM-resident |
| `Candidate_OmegaH_NearSRAM` | MODELLED | **`0.29 us`** (CXL/on-die) | `619×` / `609×` (vs 1 CPU core) | **Long-Term Candidate ONLY** if Gen-17/18 proves scale & working set `>16–64 MB` |

---

## 2. Phased Product Feasibility & Engineering Cost Ranges (Informational Only — Not Approved)

| Phase | Target Form Factor | Prerequisite Gate | Estimated Engineering Cost Range (Order-of-Magnitude Basis) | Recommendation Today |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 0 (Immediate)** | **Compiled C++/Rust + AVX-512/NEON Software Engine on Commodity Multi-Core CPU** | None (validated today: `10×–67×` measured speedup) | `$0` hardware NRE; pure software engineering | **EXECUTE IMMEDIATELY** (absorbs 95%+ of current Gen-16 bottleneck) |
| **Phase 1 (Conditional)** | **CXL / PCIe FPGA Acceleration Card** (BRAM/URAM parallel hash-trie + 128-bit ALU + FP32 phase-mix) | Gen-17/18 confirms sustained working set `>= 16 MB`, `B >= 64` concurrent streams, AND C-O3 multi-core CPU hits DRAM pointer-chasing wall (`> 70%` LLC miss) | `$2K–$15K` dev board (e.g. mid/high-end FPGA class) + 3–6 mo RTL/HLS NRE (defer until gate passes) | **HOLD — DO NOT START** |
| **Phase 2 (Far-Term)** | **Custom Near-SRAM / CXL Coherent AI Accelerator Chiplet / Card** | Phase 1 FPGA proves `>= 5×` end-to-end Perf/Watt over optimized multi-core CPU with physical RAPL/wattmeter data AND mature Gen-18+ AI architecture | `$5M–$30M+` (12nm–5nm mask/EDA/MPW/bring-up, industry standard range) | **DEFER — NOT JUSTIFIED TODAY** |

---

## 3. Concrete Entry Gates for H01 (Do Not Start H01 Until Met)
1. **Complete Full C/C++ Port of Gen-17 Engine**: Measure full end-to-end C-O3 multi-core CPU throughput, real LLC/DRAM cache-miss rate (`perf stat`), and real working-set growth (`1 MB $\to$ 64 MB+`) on Gen-17's generalized workloads.
2. **Close Physical Power Measurement (G7)**: Run the compiled C-O3 Gen-17 baseline on a physical Linux host with RAPL / external power meter to establish real Joules/byte and Watts baselines.
3. **Verify Real Hardware Gap**: Proceed to H01 hardware mapping / FPGA prototype **ONLY IF** the optimized multi-core C-O3 CPU hits an irreducible DRAM pointer-chasing or wide-integer throughput wall (`>= 3×` demonstrated headroom after host-dispatch overhead). Otherwise, **continue software optimization**.
