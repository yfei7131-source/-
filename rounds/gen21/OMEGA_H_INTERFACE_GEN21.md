# PROJECT Ω / Gen-21 — Versioned Workload IR v5 & Python Oracle for Ω-H

- **Machine-readable IR**: `data/omega_h_workload_ir_gen21_v5.json`
- **Baseline Commit**: `58f0dfe49dea5f431e6eb02a8afc6145f29375be` (`main` unmodified)
- **Decoupling Policy**: Parallel with `H00-03-R2`; Gen-21 does NOT duplicate C++ porting or fabricate hardware projections.
- **Physical Energy Status**: **能耗尚未实测** (offline CPU-only sandbox).
- **Architecture Status**: **NOT FROZEN (`PARTIAL / HOLD`)**.

## 1. Uninstrumented Python Reference Oracle (`Real_Python_Stdlib_Isolated`, 18 KB train -> 5 KB test)
- **Traceable Disjoint Sources**:
  - Train (`18,000 B`, `sha256[:16] = see ir_v5 JSON`): `/usr/lib/python3.11/json/decoder.py`, `json/encoder.py`, `csv.py`
  - Test (`5,000 B`): `/usr/lib/python3.11/difflib.py`
- **Oracle BPC (`float64`)**: Frozen = **`3.5694`**, Online = **`2.8852`** (vs `LZ77` Frozen `3.1168` / Online `3.4352`).
- **Bit-Exact Checkpoint**: `checkpoints/omega_lpm_gen21_python_code.json` (includes both byte-LM tables AND learned multi-parameter subroutines; roundtrip `abs_diff = 0.0`).

## 2. Versioned Operator Semantics (`omega_h_workload_ir_gen21_v5`)

| Operator | Precision | Working Set & Measured Cost | Correctness Oracle Notes |
| :--- | :--- | :--- | :--- |
| `PLOTKIN_ANTI_UNIFICATION_SLEEP_COMPRESSOR` | Exact AST hash + `float64` MDL | `< 512 KB`, `11.13 ms` total Wake-Sleep CPU | Iterative greedy folding; admits unary & binary hierarchical subroutines iff `delta_MDL > 0` |
| `MEMOIZED_KARY_OE_SYNTH_WITH_MITM_AND_GCD` | Exact `int64` sigs + hash + `math.gcd` | `< 2 MB`/ep; `0.89 s` (125 deep tasks) / `3.77 s` (780 blind eps) | Commutative/identity pruning + Euclidean GCD congruence + group-inverse MITM + uniqueness & MDL gate |
| `ZERO_PRESET_MDL_SEPARATOR_INDUCER` | UTF-8 tokenization + `float64` MDL | `< 64 KB` | Zero hardcoded delimiter list; passes `~`, `###`, `:::`, `<SEP>`, multi-byte UTF-8, detects ambiguity |
| `UNIFIED_OUTPUT_BYTE_GUARD` | Exact byte counter + UTF-8 check | `< 4 KB` | Mandatory on ALL exits; guarantees `len(out) <= max_output_bytes` (incl. `0, 1, 2`) |
| `CYCLE_SAFE_BOUNDED_ATQ` | Exact bytes + `visited` set + `bool` | `< 64 KB` (`window=512`, `edges=256`) | Detects cycles and contradictions -> `<ABSTAIN>` |
| `FAST_PPMD_AND_SPARSE_COHERENT_LM` | `float64` oracle | `2–8 MB` Python (Order 0..5 LRU) | Separate suffix-trie state space (NOT YET UNIFIED); bit-exact checkpoint roundtrip |

## 3. Hardware Hotspot Feedback for Ω-H (`H00`/`H01`)
- The primary CPU hotspot in Gen-21 is no longer recursive AST traversal (eliminated by signature memoization), but **dense signature-vector hashing & group-inverse MITM dictionary probes** (`~2.05M` primitive ops across 125 deep tasks) and **unconditional binary-macro frontier expansion**.
- Per `ROADMAP.md` V2.0, **software optimization (adaptive macro gating + compiled C++/Rust kernel)** must precede any dedicated hardware claim; `H01` remains `HOLD`.
