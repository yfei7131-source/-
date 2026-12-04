# PROJECT Ω / Gen-21 — STATE

- **Round**: `Gen-21` (Mainline 1: Multi-Parameter Anti-Unification, Compositional Program Abstraction & Equal-Cost Verification — `Ω-LPM-Gen21`)
- **Date**: `2026-12-03`
- **Baseline GitHub Commit**: `58f0dfe49dea5f431e6eb02a8afc6145f29375be` (`yfei7131-source/-`, `main` branch; **unmodified**)
- **Inherited History**: `PROJECT_STATUS.md`, `ROADMAP.md` V2.0, `rounds/gen20` (all original reports & reference code archived under `src/gen20_ref/`), parallel with `H00-03-R2` (no C++ porting duplicated).
- **Execution Environment**: Python `3.11.2`, NumPy `2.1.3`, SciPy `1.15.2`, SymPy `1.13.3`, Matplotlib `3.10.1` on CPU-only offline Linux sandbox (2 vCPU, 7.8 GiB RAM; no CUDA; no PyTorch/JAX; no physical RAPL sensors — **能耗尚未实测**).

## 1. Gen-21 Core Findings & Verified Results (6/6 Automated Tests Passed)

### A. Exact Gen-20 Regression & True Cost Accounting (`data/part1_gen20_regression.csv`)
On locked seeds `[42, 101, 202, 303, 404]` (5 seeds × 25 = 125 `Blind_1_Deep_Compositions` + 100 `Blind_4_OutOfBasis_Cubic_Boundary`), running the **exact original Gen-20 source code** revealed a critical hidden cost in Gen-20:
- `Gen20_NoLibrary_1800`: `3/125 (2.4% ± 4.4%)`, `2` wrong, `120` abstain, `1800.0` evals, **`1,847.9 ms` CPU**, `3,872,242` prim ops.
- `Gen20_RandomLib_1800`: `3/125 (2.4% ± 4.4%)`, `2` wrong, `120` abstain, `1800.0` evals, **`2,496.6 ms` CPU**, `3,896,956` prim ops.
- `Gen20_WakeSleep_1800`: `48/125 (38.4% ± 5.7%)`, `2` wrong, `75` abstain, `1481.0` evals, **`2,187.7 ms` infer CPU + `1,159.2 ms` train CPU = `3,346.9 ms`** (`3,283,264` prim ops). Although Gen-20 reduced candidate evaluations by `17.7%`, recursive AST re-evaluation caused **18.4% HIGHER inference CPU time** than NoLibrary.
- **Gen-21 Trained on the EXACT Same 10 Gen-20 Wake Tasks** (zero modification, zero target formulas) autonomously discovered 3 hierarchical unary + binary subroutines via Plotkin Anti-Unification (`11.13 ms` total Wake-Sleep CPU — **104× faster** than Gen-20):
  - `LIB_0($0) := mul($0, $0)` (`arity=1`, `+5.0` MDL bits)
  - `LIB_1($0) := add($0, $0)` (`arity=1`, `+5.0` MDL bits)
  - `LIB_2($0, $1) := add(LIB_1($0), add($0, $1))` (`arity=2`, hierarchical call to `LIB_1`, `+7.5` MDL bits, computing `3*$0 + $1`)
- **Gen-21 on Gen-20's 125 Deep Tasks (`max_evals = 1,800`)**:
  - `Gen21_NoLib_NoMITM_1800`: `3/125 (2.4% ± 4.4%)`, `1,326.8 ms` CPU.
  - `Gen21_MultiParamLib_NoMITM_1800`: **`53/125 (42.4% ± 4.4%)`**, `2` wrong, `70` abstain, **`1,189.0 ms` CPU + `11.1 ms` train** (beats Gen-20's `38.4%` at **2.8× lower total CPU**).
  - `Gen21_NoLib_MITM_1800`: **`54/125 (43.2% ± 4.2%)`**, `4` wrong, `67` abstain, **`593.3 ms` CPU**.
  - **`Gen21_Full_OmegaLPM_1800`**: **`103/125 (82.4% ± 4.4%)`**, `2` wrong, `20` abstain (`84.0%` coverage, `98.1%` conditional accuracy), **`573.8` mean evals**, **`889.1 ms` infer CPU + `11.1 ms` train = `900.2 ms`** (**2.15× accuracy** and **3.72× lower total CPU** than Gen-20!).
  - On Gen-20 `Blind_4_OutOfBasis_Cubic_Boundary` (`(x^3 + y^3 + 5xy) % 19`): **`0/100` predictive coverage, `0/100` wrong, `100/100` honest abstention** (remains an honest out-of-budget boundary).

### B. Frozen Preregistered Gen-21 Blind Suite (8 Categories × 5 Seeds = 780 Episodes/Model)
1. **Regime A — Equal Candidate Budget (`max_evals = 1,800`, `data/part2_blind_equal_candidates.csv`)**:
   - Across all 680 solvable blind episodes (`B1–B6, B8`):
     - `Gen20_Orig_WakeSleep`: `106/680 (15.6%)`, `1` wrong, `8,754.5 ms` + `1,159.2 ms` train.
     - `Gen21_GenericMDL_SizeOrder` / `Gen21_NoLib_NoMITM`: `280/680 (41.2%)`, `2` wrong, `4,945.3 ms`.
     - `Gen21_RandomLib_EqualCap` (2 unary + 1 binary unlearned macros): `143/680 (21.0%)`, `3` wrong, `6,934.1 ms` (**falsifies "larger DSL" confound**).
     - `Gen21_UnaryLib_Only`: `276/680 (40.6%)`, `2` wrong, `5,121.0 ms` + `39.8 ms` train.
     - `Gen21_MultiParamLib_Only`: **`336/680 (49.4%)`**, `2` wrong, `6,303.5 ms` + `11.1 ms` train (`B2` jumps `0.0% -> 59.0%`, `B1` unseen arity jumps `20.0% -> 40.0%`).
     - `Gen21_MITM_Only`: **`567/680 (83.4%)`**, `4` wrong, `2,293.4 ms`, `ECE = 0.0059`.
     - **`Gen21_Full_OmegaLPM`**: **`594/680 (87.4%)`**, `3` wrong, `3,770.0 ms` + `11.1 ms` train, `ECE = 0.0130`, `Brier = 0.0088`. Specifically: `B1=80.0%`, `B2=79.0%` (vs `42.0%` MITM-only!), `B3=80.0%` (solves cubics `v0^3+v1^2` and `v0^3+3v1` at 100%, abstains 100% on hard cubic mod-19), `B4=93.8%`, `B5=100.0%`, `B6=80.0%`, `B8=100.0%`.
   - On `B7_Unidentifiable_And_Adversarial` (100 episodes): **`100.0%` proper abstention (`0` wrong)** across all models.
2. **Regime B — Equal Real CPU Time Budget (`max_cpu_ms = 12.0 ms/ep`, `max_evals = 500,000`, `data/part3_equal_cpu_budget.csv`)**:
   - Without MITM: `Gen21_MultiParamLib_Only` (`38.4% ± 0.8%`, `8.66 ms/ep` amortized) strictly beats `Gen21_NoLib_NoMITM` (`32.0% ± 0.5%`, `9.64 ms/ep`), `Gen21_UnaryLib_Only` (`27.9% ± 0.9%`, `9.86 ms/ep`), and `Gen21_RandomLib_EqualCap` (`4.1% ± 0.6%`, `11.84 ms/ep`) in **both accuracy AND real CPU speed**.
   - **Critical Honest Falsification WITH MITM**: Under `12.0 ms/ep` CPU cap across mixed `B1–B6` (which includes 3-arg tasks and no-shared-structure negative controls), `Gen21_MITM_Only` (`78.9% ± 1.3%`, `3.13 ms/ep`) slightly outperforms `Gen21_Full_OmegaLPM` (`77.3% ± 1.7%`, `4.53 ms/ep`, `-1.6 pp`), because unconditional binary-macro expansion burns CPU time on `B6` (negative transfer) and `B1` (3-arg) when no adaptive library gating is present.

### C. Unknown Separator Counterexample Closed & Unification Boundary
- **Closed `~` and `###` Audit Counterexamples**: `parse_fewshot_mdl()` uses **zero hardcoded separator candidates**, inducing delimiters purely via 2-part MDL template + RHS residual compression. Passes `13/13` explicit delimiters (`~`, `###`, `:::`, `<SEP>`, multi-byte UTF-8 `◆`, `｜`, `§`, `——`, `【分隔】`, `; `, ` || `, `\t`, `\n`) and `120/120 (100.0%)` on `B8_HeldOut_Unknown_Separators`.
- **All Safety Regressions Retained**: `max_output_bytes in {0, 1, 2}`, UTF-8 `"你好世界" -> "你"` (4B), infinite-loop cycle detection, NumPy immutable LRU, `RLIMIT_AS=256 MB`, zero post-timeout ops.
- **Unification Verdict (`NOT YET UNIFIED`)**: All episodic channels (`SpanProgramGen21`, `k-ary OE/MITM ArithAST`, `CycleSafeBoundedATQ`) share `UnifiedHypothesis` MDL scoring and calibrated confidence, **but the open-text byte LM (`FastStrongPPMD + CoherentPhaseMix`) still operates on a separate suffix-trie state space**.

### D. Traceable Isolated Language Benchmark & Ω-H IR v5 (`data/part4_language_benchmark.csv`, `data/omega_h_workload_ir_gen21_v5.json`)
- Isolated Python 3.11 stdlib (`18 KB` train `json/decoder.py+encoder.py+csv.py` -> `5 KB` test `difflib.py`): `OmegaLPM_Gen21_CoherentMix` achieves **Online BPC `2.8852`** (beats `LZ77` `3.4352`), **Frozen BPC `3.5694`** (trails `LZ77` `3.1168`), bit-exact checkpoint roundtrip **`abs_diff = 0.0`**.
- `Open_Chinese_NL`: `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS`; `Modern_Small_Transformer`: `BLOCKED_OFFLINE_NO_TORCH_FRAMEWORK`.

## 2. Gate Status
- **Gate Verdict**: **`PARTIAL / HOLD (CANDIDATE NOT FROZEN)`** — Multi-parameter anti-unification + memoized OE + Euclidean GCD + MITM achieved a verified `2.15×` accuracy & `3.72×` CPU improvement on Gen-20's 125 deep tasks (`38.4% -> 82.4%`) and closed `~`/`###`/UTF-8 unknown separators (`100%`), **but** unconditional binary-macro expansion still exhibits negative transfer on no-shared-structure tasks (`B6`) and a `-1.6 pp` equal-CPU-time regression vs `MITM_Only` on mixed `B1–B6`, byte-LM remains un-unified, and physical energy is unmeasured.
- CPU-first; no Agent development; no hardware freeze; no `main` edits.
