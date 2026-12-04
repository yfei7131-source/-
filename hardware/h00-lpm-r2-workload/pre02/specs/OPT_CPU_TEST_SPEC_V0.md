# PROJECT Ω-H / H00-LPM-R2-PRE02 — Compiled CPU Baseline Acceptance Test Specification (`OPT_CPU_TEST_SPEC_V0`)

- **Scope**: Executable acceptance specification for `WP01`–`WP06` defined in `OPT_CPU_IMPLEMENTATION_MATRIX.csv` and declared in `include/omega_lpm_r2_cpu_abi_v0.h`.
- **Division of Labor**:
  - **`A04`**: Owns formal semantic & correctness parity contract (exact tie-break rules, Regime-A trajectory equivalence, negative-control probe design).
  - **`A05`**: Owns workload coverage, resource-cost accounting, working-set/bloat regression, and server-scale modeling.
  - **`A02` / `A03`**: Own external OS metering (`omega_metering_r3_v1.0` / `IC01-C`) and independent adversarial verification.
- **Execution Gate**: **NOT EXECUTED IN PRE02** (`A03` currently holds exclusive performance experiment resources; `Ω-LPM` architecture is not yet frozen).

---

## 1. Non-Negotiable Pre-Test Locks
1. Verify `rounds/gen21-r2/SHA256SUMS` (`27/27 OK`) before importing the locked Python reference oracle (`omega_lpm_r2.py`). Never rewrite or approximate the Python oracle.
2. Compile C/C++ modules with strict warnings and zero tolerance:
   - Production candidate: `g++ -std=c++20 -O3 -march=native -Wall -Wextra -Werror` (plus scalar control `-O3 -fno-tree-vectorize`).
   - Safety build: `g++ -std=c++20 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -Wall -Wextra -Werror`.
3. **Correctness Gate First**: Zero performance numbers may be reported or compared until **100%** of Sections 2–4 pass.

---

## 2. Unit & Subsystem Parity Tests (`WP01`–`WP03`)

| Test ID | Target WP | Test Cases | Pass Criterion | Negative-Control Probe (Required) |
| :--- | :---: | :--- | :--- | :--- |
| `T_WP01_ARITH` | `WP01` | All 5 ops (`add/sub/mul/max/xor`) + `mod` + `gcd` across `m in {4,5,6,16}`, boundary `±10^8`, `±(10^8+1)`, negative `xor`, `mod <= 1`; `FP64 R^2` on 1,000 signature pairs | 100% exact `int64` + validity bool match; `max |ΔR^2| <= 1e-12` | Relax `10^8` bound to `10^9` or downgrade `R^2` to `FP32` → verifier MUST fail and report exact first mismatch |
| `T_WP02_CANON` | `WP02` | All Depth 0–3 ASTs captured from `P1`–`P7` & `L1`; `canonicalize_comm`, `alpha_canonicalize_params`, `KNode.size()`, deferred post-dedup materialization | 100% identical `pretty()` string, `size()`, and commutative tie-break order vs Python; zero heap leaks under ASan | Swap commutative tie-break order → verifier MUST detect AST mismatch |
| `T_WP03_HASH` | `WP03` | Deterministic replay of all `register_sig` + `check_solution_and_mitm` traces from `P1`–`P7`, `L1`, `L2`; forced hash-collision bucket chains; 50-episode epoch reset | Exact match on `bank_size`, `elem_bank_size`, `mod_banks` size, `canon_pruned`, `mitm_lookups`, and recorded `(cost, AST)` list | Disable `cost < prev - 1e-9` update or omit `mod_banks` → verifier MUST detect mismatch on `P3`/`P4` |

---

## 3. Deterministic Regime-A Synthesis & Learning Parity (`WP04`–`WP05`)

- **Protocol**: Fixed `max_evals = 1800`, `max_cpu_ms = None`, `max_wall_ms = None` (eliminates timer-cutoff sensitivity so C++ and Python execute the exact same discrete search trajectory).
- **Suites**:
  - Locked `A05` 12-prototype matrix (`P1`–`P7`, `L1`, `L2`).
  - Full `R1` 5-seed suite (`seeds=[42,101,202,303,404]`: `600` solvable + `75` `B7` + `120` `N5` separators).
  - Full `R2` blind holdout (`seeds=[505,606,707]`: `198` `H1–H5` + `45` `H6`).
- **Pass Criteria**:
  1. **100% discrete output byte-for-byte identity** across all `1,038` episodes (`0` mismatches, including exact preservation of abstention channels and `B7`/`H6` `100%` abstention).
  2. **100% counter parity** on `evals`, `prim_ops`, `mitm_lookups`, `canon_pruned`, `bank_size`, `elem_bank_size`, `macros_invoked`, `stage_solved`, and `|Δdelta_r2_bin| <= 1e-9`.
  3. **Learning parity (`WP05`)**: `L1` Wake-Sleep admits exact `LIB_0`, `LIB_1`, `LIB_2` with `|Δgain_bits| < 1e-12`; `L2` counterfactual calibration produces `|Δposterior| < 1e-12`; JSON checkpoint reload yields `0.0` drift; 8-macro corrupted library test matches Python output 100%.

---

## 4. End-to-End Safety, Parsing & `A02` Full-Population Metering (`WP06`)

1. **Parsing & Boundary Stress**:
   - All `N5_WP04_Adversarial_Separators` (`|NEXT|`, `RECORD`, `【分隔】`, `◆`, `——`, double-space).
   - All `WP01` stress prompts (`5000`-char/seg `|NEXT|`, `18k` noisy delimiters, `100k` mega prompt, malformed NUL/control bytes).
   - `max_output_bytes in {0, 1, 2, 3, 64}` UTF-8 multi-byte boundary truncation.
   - `CycleSafeBoundedATQR2` 2-cycles, 3-cycles, contradictions, and >512-byte sliding-window eviction.
2. **Memory Safety (`ASan + UBSan`)**: 0 leaks, 0 out-of-bounds reads/writes, 0 signed integer overflows across all suites + fuzz inputs.
3. **`A02` Full-Population Conservation (`omega_metering_r3_v1.0`)**:
   - Every C++ episode run MUST be externally wrapped by `A03`-accepted `A02` metering (`meter_in_process` and `SubprocessIsolatedRunner` / persistent-worker isolation variant).
   - Assert exact integer conservation: `global_all_episodes == sum(by_category) == sum(by_outcome_class) == sum(by_task_domain)` across all additive fields (zero omission of `B7`/`H6`, abstentions, kills, or exceptions), `cpu_is_estimated == False`.

---

## 5. Post-Correctness Equal-Work & Equal-Budget Performance Acceptance (Deferred Until Lock Release)

Executed **ONLY AFTER** Sections 1–4 pass 100%, `A03` releases exclusive perf resources, and `Ω` architecture freezes:
1. **Equal-Work (Regime A, `max_evals = 1800`)**: Single-thread pinned (`taskset`, `OMP/OPENBLAS/MKL/NUMEXPR_NUM_THREADS=1`, exclusive `heavy_bench.lock`), 5+ repetitions (all raw runs + median + P95 + range) comparing:
   - Unmodified Python `OmegaLPMR2` (baseline);
   - Optimized Python control (deferred post-dedup AST construction only);
   - Compiled C++ Scalar (`-O3 -fno-tree-vectorize`);
   - Compiled C++ AVX2 (`-O3 -march=native`);
   - Multi-core wave-parallel C++ (`2/4/6` threads, reporting speculative wasted work %).
2. **Equal-Budget Pareto (`2 / 4 / 8 / 12 / 20 ms`)**: External `A02` metering on full population (`B7`/`H6` included), explicitly separating:
   - In-process cooperative execution;
   - Persistent isolated worker pool (amortized spawn);
   - Per-episode forked `SubprocessIsolatedRunner` (measuring real impact of `A02`'s `1.80–2.88 ms` fork floor).
3. **Mandatory Hardware/Energy Disclosure**: Report bare-metal `perf` PMU (L1/L2/L3 miss, branch miss, IMC DRAM BW) and RAPL/power-meter `mJ/episode` if available; otherwise permanently tag `UNMEASURED` and retain `G5 HOLD` / `H01 HOLD`.
