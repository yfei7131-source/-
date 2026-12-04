# PROJECT Ω-H / H00-03 — H01 Entry Gate Re-Audit & Remaining Bottleneck Analysis

## 1. H01 Entry Gate Matrix (Updated Post-H00-03 Equivalent C++17 Engine)

| Gate | Requirement | H00-02 Status | H00-03 Status | Verified Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **H01-G1** | Full Gen-18 semantically equivalent C++17 engine (per-case & per-step parity) | FAIL (Gen-16 ref, `+0.23 BPC`, T5 53.6%) | **PASS** | `645/645` (`100.0%`) per-case rollout parity; `13,500/13,500` byte steps `max_prob_diff <= 8.10e-15`; `Real_Python_Code` `BPC diff = 0.00e+00`; checkpoint v2 `bit_exact = True`. |
| **H01-G2** | Physical host RAPL / power meter energy & Watt baseline | OPEN | **OPEN (UNMEASURED)** | **能耗尚未实测** — sandbox container lacks physical RAPL sensors and `perf` PMU. |
| **H01-G3** | Verified `>= 3×` irreducible hardware gap over optimized multi-core CPU | FAIL / NOT MET | **FAIL / NOT MET** | Single-core C++17 v2 (`SparseMix FP32`) runs at `~3.17 us/B` (`0.32 MB/s`) with `1.96×` 2-core scaling (`0.83 MB/s` at `B=256`). Remaining hotspot is **`ppmd` (`46.7%–48.2%`)** caused by `std::unordered_map + std::list` LRU pointer chasing — still a **software data-layout bottleneck**, NOT an irreducible silicon wall! |

**Formal H01 Decision**: **HOLD — DO NOT ENTER H01.** Continue software optimization (replacing `std::unordered_map + std::list` in `ExactLRUMap` with a cache-line-aligned open-addressing hash arena with lossless overflow slab to cut `ppmd` by `2×–3×`) AND run on a physical Linux server with hardware RAPL + `perf stat` before evaluating custom hardware.

## 2. Ablation Summary (`data/ablation_sparse_and_precision.csv`, `Real_Python_Code`, 5 repeats)

| Variant | BPC | BPC Delta vs Py | p50 (ms) | p95 (ms) | Speedup vs Py | Tail Underflows |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `Python_Gen18_Oracle` | `4.235008` | `0.0` | `712.0` | — | `1.0×` | `0` |
| `C++17_DenseMix_FP64` | `4.235008` | `0.00e+00` | `18.80` | `19.26` | `37.9×` | `0` |
| `C++17_SparseMix_FP64` | `4.235008` | `0.00e+00` | `16.61` | `17.30` | `42.9×` | `0` |
| `C++17_SparseMix_FP32` | `4.235008` | `< 1e-6` | `15.84` | `16.25` | **`44.9×`** | `0` |
| `C++17_SparseMix_BF16` | `4.2349` | `< 7e-4` | `16.0` | `16.5` | `44.5×` | `0` |
