# PROJECT Ω-H / H00-01 — Hardware-Agnostic IR Specification (`omega_h_ir_v1.0`)

**Design Principle**: Hardware-agnostic and non-binding to Gen-16 `Ω-UQM`. Supports both archived Gen-16 (`commit 5bcdf60`) and upcoming Gen-17 (`rounds/gen17/GEMINI_TASK.md`) extensions (arbitrary context tries/CTW, multi-hop graph memory, continuous confidence gates, and optional dense small-matrix copy attention).

## 1. Abstract Operator Taxonomy (`data/gen16_ir_trace_v1.json`)

| IR Operator Class | Input / Output Semantics | Memory Access Pattern | Verified Precision Contract | Gen-16 Reference Implementation |
| :--- | :--- | :--- | :--- | :--- |
| `IR_EQUIV_QUOTIENT_OP` | Input: byte window `[0..L-1]`, predicate `is_var(b)` $\to$ Output: canonical role tuple + 64-bit hash | `REGISTER_ONLY_STREAMING` (~1 KB) | Exact `int16` roles + `uint64` hash | `canonical_roles_stabilizer` (`L=4..12`, C-O3: `243.1 ns/B`) |
| `IR_ASSOC_ANCHOR_OP` | Input: suffix/anchor key + sliding window $W$ $\to$ Output: sparse candidate positions & recency scores | `IRREGULAR_OPEN_ADDRESSING_HASH` (1–4 MB) | Exact `uint64` key + `uint32` ring positions | `exact_anchor_idx` + `cross_anchor` (C-O3: `141.4 ns/B`) |
| `IR_CONTEXT_TRIE_OP` | Input: context bytes `[0..k-1]` $\to$ Output: scalar `P(sym)` or full `V=256` probability vector | `IRREGULAR_TRIE_HASH_CHASE` (2–64 MB) | Exact `uint32` counts + `FP32` probs | `StrongPPMD` order-5 (64% of Python frozen coherent time) |
| `IR_ENTROPY_GATE_OP` | Input: `(H_lit, H_ptr, counts, log_odds)` $\to$ Output: scalar gate $\alpha \in (0,1)$ & updated log-odds | `SCALAR_CONTROL_FLOW` (<64 KB) | `FP32` sufficient | `MDL-Bayes Gate` (`_compute_alpha`) |
| `IR_PHASE_MIX_OP` | Input: two dense `V=256` distributions + $\alpha$ $\to$ Output: normalized coherent mixture `V=256` | `DENSE_SIMD_256_L1_RESIDENT` (3–6 KB) | **`FP32` verified** (`KL < 1e-6 bits`); **`FP16` FALSIFIED** (5/256 tail underflows) | `CoherentPhaseMix` (C-O3 FP32: `553.5 ns/B`) |
| `IR_EXACT_WIDE_INT_CONTRACT` | Input: exact integer tensors $T_A, T_B$ over $\{0,1\}^k$ $\to$ Output: exact integer scalar/tensor | `STRUCTURED_STRIDED_TENSOR` (32 KB–4 MB) | **Exact `int128`/`int256`** (zero `float64` cancellation) | `BSQE` / `TensorNet` contraction (C-O3 `__int128`: `19.0 ns/entry`) |

## 2. Oracle & Extensible Trace Interface Contract (Gen-16 $\leftrightarrow$ Gen-17)
- Every trace bundle MUST carry: `ir_schema_version`, `upstream_commit`, `test_sha256`, exact `frozen_linear_bpc` / `frozen_coherent_bpc` oracles (`data/gen16_oracles.json`), and explicit provenance tags (`MEASURED`, `DERIVED`, `MODELLED`, `UNMEASURED`).
- Any C/FPGA/ASIC implementation of an IR operator MUST pass bit-exactness (for integer/quotient ops) or `max_abs_err < 1e-6` & `KL_drift < 1e-5 bits` (for `FP32` probability ops) against the reference oracle.
