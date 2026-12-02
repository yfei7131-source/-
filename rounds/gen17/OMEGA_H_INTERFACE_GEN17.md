# PROJECT Ω / Gen-17 — Versioned Workload IR, Profiling & Hardware Interface for Ω-H (H00-01)

Machine-readable IR & trace: `data/omega_h_workload_ir_gen17_v1.json`  
Detailed `cProfile` hotspots: `data/part3_hotspot_profiling_gen17.json`  
Baseline Commit: `5bcdf6019b9faf48ac9371310d48f91de174f026`  
Policy: **Hardware-agnostic IR; no GPU/FPGA/ASIC freeze; no PCB/RTL; physical energy UNMEASURED (能耗尚未实测).**

## 1. Real Measured Workload Summary (Distinguishing Python Overhead vs. Algorithmic Demand)

| Workload | Input Scale | Oracle / Metric | Wall Time (ms) | `tracemalloc` Heap Peak (KB) | OS `VmHWM` (MB) | Provenance |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| Train (`Real_Python_Code`, uninstrumented) | 18,000 B | Checkpoint `diff = 0.0` | **2,662.7** (`2.99x` vs Gen-16 `7,951.8`) | — | ~116 | **MEASURED (`cProfile`)** |
| Train (`Real_Python_Code`, w/ `tracemalloc`) | 18,000 B | Frozen BPC `4.2343` | 7,319.1 (incl. ~2.7x `tracemalloc` tax) | 25528.65 | 134.3 | **MEASURED** |
| Frozen Eval (`Real_Python_Code`, Linear) | 5,000 B | Frozen BPC `4.3958` | 1,412.9 (`0.283 ms/B`) | — | 116.0 | **MEASURED** |
| Frozen Eval (`Real_Python_Code`, CoherentMix) | 5,000 B | Frozen BPC `4.2343` | 5,376.2 (`1.075 ms/B`) | — | 134.3 | **MEASURED** |
| Structural OOD (`OOD_1..5` + `T1/T4/T5`) | 40 tr / 25 te × 5 seeds | `T5=100%`, `OOD_Avg=80.0%` | 28–55 ms/seed | < 2,000 | ~138 | **MEASURED** |
| Conditional CNF (`LadderGrid_24v`) | 24 vars, 44 clauses | Exact `int` count `66,851` | 0.415 (`176` DP ops) | < 100 | ~138 | **MEASURED** |

*\

## 2. Operator-Level Hardware Interface & Memory Access Characterization

| Operator IR | Observed Calls (18KB tr + 5KB ev) | Precision Requirement | Data Layout & Memory Access Pattern | Working Set | Python Overhead vs. Algorithmic Bottleneck |
| :--- | :---: | :--- | :--- | :--- | :--- |
| `PPMD_SUFFIX_TRIE` | Measured in `op_counters` | Exact `int32/64` counts + `float64` escape | Order 0..5 LRU hash tables ($\le 16,384$ ctx/order); irregular random hash probes & branchy exclusion sets | `2–8 MB` Py heap (`~0.5–2 MB` compact C DERIVED) | Dominated by CPython `dict`/`OrderedDict` hashing (~15–30x interpreter overhead vs C/Rust) |
| `STABILIZER_ROLE_QUOTIENT` | `18,000+` scans | `int16` canonical IDs | 12-byte sequential scan + sparse hash probe ($\le 12,288$ patterns) | `1–4 MB` Py heap | **#1 Python training hotspot** in `cProfile`; trivially vectorizable/packed into 64-bit integers in C/SIMD |
| `ATQ_DIRECTED_GRAPH` | `23,000+` queries | Exact byte-span keys | Episode-scoped hash map `(sep, src) -> dst`; $O(1)$ lookup | `< 0.1 MB` (L1/L2) | Negligible algorithmic cost; pure hash lookup |
| `MDL_BAYES_GATE` + `COHERENT_MIX` | `~5,000` calls | `float64` (**FP32 NOT verified — do not freeze FP32**) | Contiguous 256-element `float64` vectors; unit-stride SIMD `sqrt` + FMA + sum reduction | `< 0.01 MB` (L1) | Algorithmic cost is $O(256)$ flops/byte; Python bottleneck is calling `StrongPPMD.predict_dist` over dicts |
| `CNF_EXACT_INT_BOUNDARY_DP` | `176` ops (`24v`) | Arbitrary-precision exact `int` (`O(n)` bits; `float64` fails cancellation) | Dense $2^w$ table contraction ($w \le 12$) | `< 1 MB` | Wide-integer exact addition; trivial on CPU for $w \le 12$ |

## 3. Explicit Guidance for Ω-H (H00-01)
1. **Do NOT treat CPython timings (`2.66 s` train / `1.41 s` eval) as an algorithmic wall requiring custom silicon**: H00-01 MUST first benchmark a compiled C++/Rust/SIMD CPU baseline (compact open-addressed hash tables + 64-bit packed role keys + AVX2 256-element `CoherentMix`) before claiming any GPU/FPGA/ASIC acceleration necessity.
2. **Do NOT freeze FP32 or fixed SRAM sizes (e.g. 4–16 MB)**: FP32 BPC/cancellation tolerance has not yet been verified, and exact `#SAT` strictly requires arbitrary-precision integer arithmetic.
