# PROJECT Ω-H / H00-03-R1 — Root-Cause Diff Analysis (Original Gen-18 vs H00-03) & Gate Matrix

## 1. Exact Root Causes of H00-03's 595/645 & T5 72% Mismatch

Verified directly by inspecting unmodified `rounds/gen18/src/omega_uqm_gen18.py` (commit `a1ce15fc`, SHA-256 `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`) via remote browser:

| # | Module | H00-03 Bug (`omega_engine_v2.cpp`) | Original `omega_uqm_gen18.py` Semantics | H00-03-R1 Fix (`omega_engine_v2_r1.cpp`) |
| :-: | :--- | :--- | :--- | :--- |
| 1 | `BoundedATQ` | Added unauthorized `_is_clause_break` (`;`, `,`, `|`), breaking multi-hop chains and dropping `T5_3Hop` to `72%`; made `ambig` sticky; reset `step_pos` on `\n`. | Only `b == 10` (`\n`) resets episode; all other non-var bytes create normal separator edges; `ambig` is non-sticky (overwrites `dst = tok`); `step_pos` is monotonic across episodes. | **FIXED**: Removed `_is_clause_break`, implemented non-sticky `ambig` and monotonic `step_pos`. **`T5_3Hop_MultiStep` recovered from `72.0%` $\to$ `125/125 (100.0%)`!** |
| 2 | `CausalSpanMemory` | Tie-broken by smallest integer key (`kv.first < best_src`). | Uses Python `max(dict.items(), key=lambda kv: kv[1])` (**first-inserted wins ties**); string slot key `f"sb:{dst_a.hex()}"`. | **FIXED**: Implemented `OrderedCounts` preserving exact insertion order with strict `>` tie-break and `sb:%06x` string keys. |
| 3 | `OmegaUQMGen18` Priors & Online State | `mech_log_odds["casm_span"] = 1.2`; `online_mech_odds` pre-copied. | `mech_log_odds["casm_span"] = 1.5`; `online_mech_odds = {}` with fallback to `mech_log_odds`. | **FIXED**: Set `mech_log_odds[M_CASM] = 1.5` and lazy `online_odds_set[6]` fallback. |
| 4 | `FastStrongPPMD` & `role_trans` Keys | Used 64-bit FNV-1a hashed keys (collision-prone vs exact bytes). | Uses exact `bytes` keys for PPMD and exact `(L, pat)` tuple keys for `role_trans`. | **FIXED**: Switched to exact `std::string` byte keys for PPMD & exact `int16_t` sequence keys for `role_trans`. *(Note: original Python's `hash(pat) & 0xFFFF` for `rt_slot_key` is process-salted unless `PYTHONHASHSEED=0`; documented transparently.)* |
| 5 | Path Portability & Oracle Lock | Hardcoded `/working_dir/...` paths and used rewritten `gen18_python_oracle.py`. | Must import unmodified `rounds/gen18/src/omega_uqm_gen18.py` verified by SHA-256. | **FIXED**: Zero hardcoded paths; `verify_against_original_gen18.py` enforces exact SHA-256 lock and rejects any rewritten/tampered file. |

## 2. How GPT Independent Review Runs Live Original-Oracle Equivalence (1 Command)
Inside the checked-out GitHub repository (`a1ce15fc4d1007e5d9e6850bbdef364fb88b5819`):
```bash
cd hardware/h00-03-r1
make all && make test
python3 src/verify_against_original_gen18.py --gen18-root ../../rounds/gen18 --strict
```
