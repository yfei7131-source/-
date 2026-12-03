# PROJECT Ω / Gen-18 — Versioned Workload IR v2 & H00-02 Compatibility Contract

Machine-readable IR: `data/omega_h_workload_ir_gen18_v2.json`  
Baseline Commit: `df890e8c5408af71f396b4d31f1e616b7f693772`  
Division of Labor: Gen-18 delivers algorithm semantics, Python oracle, FP64/FP32 error bounds, and versioned IR; H00-02 executes the compiled C++ end-to-end engine port independently (Gen-18 does **not** duplicate full C++ porting or fabricate H00-02 performance). Energy status: **能耗尚未实测**.

## 1. Uninstrumented Python Reference Timings & Speedups (`Real_Python_Code`: 18 KB train / 5 KB eval)
- **Train (18 KB)**: `7,951.8 ms` (Gen-16) $\to$ `2,662.7 ms` (Gen-17) $\to$ **`802.8 ms` (Gen-18)** (`9.90x` vs Gen-16, `3.32x` vs Gen-17).
- **Frozen `CoherentPhaseMix` Eval (5 KB)**: `5,376.2 ms` (Gen-17) $\to$ **`815.4 ms` (Gen-18)** (`6.59x` speedup; exact BPC oracle `4.2502`, bit-identical sparse vs dense `max_diff = 1.11e-16`).
- **FP32 Precision Verification on `CoherentPhaseMix` (500 bytes real Python code)**: `max |p_fp64 - p_fp32| = 1.87e-07` (`< 1e-6`, safe candidate for FP32 SIMD in H00-02 while keeping FP64 as reference oracle; FP16 remains falsified).

## 2. Incremental Operators Added to `omega_h_ir_v1.0` (Backward-Compatible Superset)

| Operator | Precision | Bounded Data Layout | Working Set | H00-02 C ABI / Correctness Oracle Notes |
| :--- | :--- | :--- | :---: | :--- |
| `CASM_SPAN_MEMORY` | Exact bytes + `int32` counts | 64-entry episode ring + 2,048-entry anchor binding LRU | `< 256 KB` | Resets on `\n` (0x0A); commits span on non-alnum boundary; zero hardcoded anchors |
| `BOUNDED_ATQ` | Exact bytes + `bool` ambiguity | Window-evicted `OrderedDict` ($\le \min(\text{max\_edges}, \text{max\_window})$) | `< 64 KB` | Must evict `step_pos - edge_pos > max_window` on every byte (closes Gen-17 1,999-key bug) |
| `SPARSE_COHERENT_MIX` | `float64` oracle (`float32` verified `< 1.9e-7`) | 256-float vector + sparse $K \le 8$ pointer support | `< 8 KB` (L1) | Must preserve `|sum(p) - 1| < 1e-12` (FP64) and `< 1e-5` (FP32) |
| `FAST_STRONG_PPMD` | Exact `int32/64` counts + `float64` Method D | Order 0..5 LRU hash tables ($\le 16,384$ ctx/order) | `2–8 MB` Py (`~0.5–2 MB` C) | Unchanged semantics from Gen-17; $O(|\text{seen}|)$ `predict_dist` |
| `CHECKPOINT_V1` | UTF-8 JSON | `omega_uqm_gen18_v1` (superset of Gen-17 keys; adds `casm`, `atq_max_*`) | `~1.4 MB` | Bit-exact roundtrip verified (`abs_diff = 0.0`) |
