# PROJECT Ω / Gen-20 — Versioned Workload IR v4 & Python Oracle for Ω-H

Machine-readable IR: `data/omega_h_workload_ir_gen20_v4.json`  
Baseline Commit: `a1ce15fc4d1007e5d9e6850bbdef364fb88b5819`  
Decoupling Policy: Parallel with `H00-03-R1`; Gen-20 does NOT duplicate C++ porting or fabricate hardware-side numbers. Energy status: **能耗尚未实测**.

## 1. Uninstrumented Python Reference Oracle (`Real_Python_Code`, 18 KB train / 5 KB eval)
- **Train (18 KB)**: **`169.6 ms`**; **Frozen `CoherentPhaseMix` Eval (5 KB)**: **`152.4 ms`**, exact FP64 BPC oracle = **`4.510665`**.
- **Checkpoint (`checkpoints/omega_lpm_gen20_python_code.json`)**: `484,002 B` (`0.48 MB`), bit-exact roundtrip (`abs_diff = 0.0`), backward-compatible with Gen-19 keys (`lit`, `mech_log_odds`, `use_coherent_mix`, plus `learned_macros`).

## 2. Versioned Operator Semantics (`omega_h_workload_ir_gen20_v4`)

| Operator | Precision | Bounded Layout & Working Set | Correctness Oracle Notes |
| :--- | :--- | :--- | :--- |
| `OE_BOTTOM_UP_SYNTHESIZER` | Exact `int64` + `mod p` | OE signature hash map, `max_evals = 1800`, `< 512 KB` | Commutative symmetry pruning + MDL uniqueness check |
| `WAKE_SLEEP_LIBRARY_COMPRESSOR` | Exact AST hash + `float64` MDL | Unary macro bank ($\le 4$ macros), `< 256 KB` | Admits macro iff `delta_MDL > 0` |
| `UNIFIED_OUTPUT_BYTE_GUARD` | Exact byte counter + UTF-8 check | `< 4 KB` | Mandatory on ALL exits; guarantees `len(out) <= max_output_bytes` (incl. `0, 1, 2`) |
| `CYCLE_SAFE_BOUNDED_ATQ` | Exact bytes + `visited` set + `bool` | Window-evicted `OrderedDict`, `< 64 KB` | Detects cycles -> `<ABSTAIN>` (`ATQ_CYCLE_DETECTED_ABSTAIN`) |
| `FAST_PPMD_AND_SPARSE_COHERENT` | `float64` oracle (`float32` `< 2e-7`) | Order 0..5 LRU ($\le 16,384$ ctx/order), `2–8 MB` Py | Exact sparse Bhattacharyya norm; `|sum(p)-1| < 1e-12` |
