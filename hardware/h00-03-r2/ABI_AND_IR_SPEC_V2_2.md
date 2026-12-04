# PROJECT Ω-H / H00-03-R2 — Versioned C ABI V2.2 & Hardware-Independent IR

## 1. C ABI V2.2 (`include/omega_engine_abi_v2_r2.h`)
- **Version Query**: `omega_r2_abi_version(&major, &minor)` returns `(2, 2)`.
- **Lifecycle**: `omega_r2_default_config`, `omega_r2_create`, `omega_r2_destroy`, `omega_r2_reset_stream`.
- **Hard Resource Limits**: `max_memory_bytes > 0`, `max_ops > 0`, `max_wall_ms > 0.0`. Violations return `OMEGA_R2_ERR_INVALID_BUDGET (-2)`, `OMEGA_R2_ERR_BUDGET_EXCEEDED (-3)`, or `OMEGA_R2_ERR_TIMEOUT (-7)`.
- **Core Execution**:
  - `omega_r2_train`: exact Gen-18 online-update training pass with PPMD, Stabilizer Roles, Exact Suffix-Anchor, BoundedATQ, CASM, and Bayesian log-odds updates.
  - `omega_r2_eval_bpc`: frozen (`online=0`) and online (`online=1`) evaluation supporting linear (`coherent_mix=0`) and Bhattacharyya sparse/dense coherent mixing (`coherent_mix=1`), precision modes (`FP64=0`, `FP32=1`, `BF16_SIM=2`), optional per-step probability buffer, and optional `OmegaR2StepTrace` diagnostic buffer.
  - `omega_r2_predict_dist_after_prompt`: full 256-dim probability vector, `alpha`, and `ambig` flag after prompt ingestion.
  - `omega_r2_eval_batch_mt`: thread-safe parallel frozen evaluation using per-worker `StreamState` over read-only shared model tables.
  - `omega_r2_rollout`: exact autoregressive generation with `stop_byte` (`-1` = none) and `abstain_on_ambig` (`<ABSTAIN>` when `ambig || max(p_mix) < 0.20`).
- **Persistence**: `omega_r2_save_checkpoint` / `omega_r2_load_checkpoint` (binary `OMGR2CKP` v2 with trailing FNV-1a 64-bit checksum; corruption returns `OMEGA_R2_ERR_CORRUPT_CKPT (-5)`).
- **Wide-Integer Kernel**: `omega_r2_wide_int_fwht_contract` (`__int128` fast path + base-$2^{64}$ `BigInt` overflow fallback).

## 2. Hardware-Independent Compute IR Primitives
1. `PPMD_LOOKUP_METHOD_D(ctx, max_order)` — Exact byte-key LRU trie lookup + Howard Method-D exclusion (`O(|seen|)`).
2. `BOUNDED_ATQ_STEP_QUERY(sep, token, max_window, max_edges)` — Sliding-window associative graph lookup with non-sticky ambiguity detection.
3. `CASM_SPAN_BIND_QUERY(anchor_3b, prefix)` — Insertion-order addressable span-to-span binding + learned terminator.
4. `STABILIZER_ROLE_HASH(history, L in {12,10,8,6,4})` — Canonical variable-renaming quotient + deterministic 64-bit tuple hash.
5. `MDL_BAYES_GATE_MIX(p_lit, ptr_sparse, h_lit, h_ptr, alpha, mode)` — Exact two-branch logistic gate + linear or Bhattacharyya coherent phase mix.
6. `WIDE_INT_CONTRACT(A, B, k)` — Exact signed `__int128` / `BigInt` inner-product contraction.
