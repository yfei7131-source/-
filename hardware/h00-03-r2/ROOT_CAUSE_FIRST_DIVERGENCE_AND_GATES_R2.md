# PROJECT Ω-H / H00-03-R2 — Root-Cause First-Divergence Audit & Gate Matrix

## 1. Root Causes of the H00-03-R1 BPC Divergence
Historical independent audit observed `Linear Python 4.747124 vs C++ 5.051576 BPC` and `Coherent Python 4.689723 vs C++ 5.002593 BPC`. Auditing `hardware/h00-03-r1/src/omega_engine_v2_r1.cpp` directly against unmodified `rounds/gen18/src/omega_uqm_gen18.py` (commit `58f0dfe49dea5f431e6eb02a8afc6145f29375be`) identified **5 exact root causes**:

| ID | Module | H00-03-R1 Bug (`omega_engine_v2_r1.cpp` / harness) | Original `omega_uqm_gen18.py` Semantics | H00-03-R2 Fix (`omega_engine_v2_r2.cpp` / harness) |
| :--- | :--- | :--- | :--- | :--- |
| **RC-1** | `FastStrongPPMD::context_entropy_and_count` | Discounted counts `(cnt - 0.5) * inv_tot` inside Shannon entropy, distorting `h_lit`. | Un-discounted `p = cnt * inv_tot; ent -= p * log2(p)` + `0.25 * esc * log2(max(2, 256 - u_cnt))`. | Restored exact un-discounted `ppmd_context_entropy_and_count`. |
| **RC-2** | `OmegaUQMGen18::_compute_alpha` | Replaced Gen-18 gate with invented formula using `log1p(ppm_cnt)`, clamp `[-12, 12]`, omitting `slot_odds`, `boost = 4.5`, `oov_boost = 4.5`, `max(base_odds, 0.2/-0.5)`, and `[-4, 6]` `delta_h` clamp. | Two-branch MDL-Bayes gate (`casm_span`/`atq_graph` with `0.40 * clamp(delta_h, -4, 6)` + `boost=4.5`; `exact_L`/`role_trans` with `0.35 * clamp(delta_h, -4, 6)` + `oov_boost=4.5`), logit clamped `[-18, 18]`. | Implemented exact two-branch `compute_alpha` including `slot_log_odds` and exact CPython 3.11 `tuplehash` for `rt:%x` keys. |
| **RC-3** | `OmegaUQMGen18::_pointer_predict` | Applied Softmax to pointer scores and truncated active support to 16 symbols. | Exact linear normalization `ptr_dist[k] = 0.97 * (v / tot_s)` over all active symbols (up to 256), uniform background `0.03 / max(1, 256 - len(ptr_dist))`. | Removed Softmax and 16-symbol cap; restored exact linear proportional normalization over full 256-symbol support. |
| **RC-4** | `FastStrongPPMD::predict_prob` vs `predict_dist` | Used a single `predict_dist` path that clamped all 256 entries to `1e-12` and renormalized, distorting low-probability tails and linear mixing. | `predict_prob` (used for no-pointer and linear mixing) breaks at `1e-15` and returns `max(1e-12, rem_mass/rem_syms)` without renormalizing; `predict_dist` (used for coherent mixing and `generate`) breaks at `1e-12`, fills `bg` without `1e-12` floor, then divides by sum. | Separated exact `ppmd_predict_prob` and `ppmd_predict_dist` matching both cutoffs and normalization semantics. |
| **RC-5** | `verify_against_original_gen18.py` | Treated `py_m.eval_bpc()` as `float` instead of `(bpc, mean_alpha)` tuple, causing `TypeError`. | `OmegaUQMGen18.eval_bpc()` returns `Tuple[float, float]`. | Fixed tuple unpacking and expanded harness to cover step/dist/tail/generate/checkpoint/625+20+40-blind/E2E benchmarks. |

## 2. First-Divergence Diagnostic Trace (`src/r1_vs_r2_divergence_repro.py`)
On fixed short evaluation sequence `def add(x, y):\n    return x + y\nSRC:Beta99; pad=11; DST:Beta99\n`:
- **First divergence step**: `step_index = 5`, `input_byte = 100 ('d')`, `prefix = "def a"`, `mech_id = 6 (role_trans)`, `slot_key = "rt:d3fa"`, `h_lit = 0.249824`, `h_ptr = 0.434222`, `lit_cnt = 4`, `lit_order = 5`.
- **State divergence**: R1 buggy gate produced `alpha = 0.320412` (`p_out = 0.594677`), whereas exact Gen-18 / R2 gate produced `alpha = 0.977055` (`p_out = 0.020192`) due to `slot_log_odds["rt:d3fa"]` and `RC-2`. Full step traces are stored in `data/first_divergence_trace_r2.json`.

## 3. Pre-Registered FP64 Equivalence Tolerances
Tolerance-based equivalence (explicitly NOT claimed as bit-exact across libm implementations):
- `step_prob_abs_tol = 1e-11`
- `bpc_abs_tol = 1e-10`
- `alpha_abs_tol = 1e-11`
- `dist_l1_tol = 1e-10` (over full 256-dim vector)
- `low_tail_rel_tol = 1e-8` (for entries with `p < 1e-4`)

## 4. Original Oracle Fingerprint Lock
- `rounds/gen18/src/omega_uqm_gen18.py`: `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`
- `rounds/gen18/src/resource_guard_gen18.py`: `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`
