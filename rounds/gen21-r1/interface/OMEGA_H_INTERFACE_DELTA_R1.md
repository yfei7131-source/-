# Ω-H Interface Delta (Gen-21-R1 Incremental Update)

- **Base Interface Referenced**: `rounds/gen20/OMEGA_H_INTERFACE_GEN20.md` and Gen-21 Workload IR v5 (`omega_h_workload_ir_gen21_v5.json`).
- **Status**: Incremental software-side primitive update only; **no Ω-H hardware changes**, **H01 remains HOLD**, **physical energy unmeasured (能耗尚未实测)**.

## Incremental Operator Deltas in Gen-21-R1
1. **`COMPILED_FLAT_MACRO_EVAL`**: Replaces recursive Python AST traversal in macro invocation with post-order flat bytecode over cached `int64` signature tuples, eliminating ~3–5× Python call-frame overhead while keeping identical mathematical semantics and exact primitive-op counts.
2. **`VOI_ANYTIME_METAREASONER_GATE`**: Adds $O(k \cdot |\mathcal{L}|)$ Pearson data-alignment probe (`~0.036 ms/ep` CPU, `< 4 KB` state) + Beta-Bernoulli utility posterior `(alpha, beta)` per subroutine, gating Stage-2 macro invocation.
3. **`STRICT_E2E_EPISODE_CPU_CLOCK`**: Enforces hard end-to-end episode CPU termination from `solve_episode()` entry (`0` overruns verified across `2.0–20.0 ms` budgets).
4. **`ZERO_WHITELIST_NGRAM_MDL_SEPARATOR`**: Extends `parse_fewshot_mdl` to 1-to-3-token recurring boundary n-grams (`< 64 KB`), closing `|NEXT|`, `RECORD`, and multi-byte UTF-8 without changing downstream LM/ATQ operators.
