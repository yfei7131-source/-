# PROJECT Ω / Gen-21-R2 — STATE

- **Round**: `Gen-21-R2` (End-to-End Budget Credibility Closure & Stratified VOI Negative-Transfer Control)
- **Date**: `2026-12-04`
- **Baseline GitHub Commit**: `965671158ccbd8af0d5b5e1d1c0e7d181b35014b` (`yfei7131-source/-`, `main` unmodified)
- **Independent Audit Referenced**: `audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md`
- **Roadmap / Stage**: `V2.0` / `S01–S03`
- **Candidate Architecture**: `Ω-LPM-R2` (`PARTIAL / HOLD / NOT FROZEN`)
- **Execution Environment**: Python `3.11.2`, NumPy `2.1.3` on offline CPU-only Linux x86_64 sandbox (`CLOCK_PROCESS_CPUTIME_ID` & `CLOCK_MONOTONIC` resolution `1 ns`; no CUDA; no RAPL hardware counters — **物理能耗尚未实测**).

## 1. Gate Verdicts (G1–G4)

| Gate | Verdict | Evidence Summary |
| :--- | :--- | :--- |
| **G1: 基线及证据溯源** | **`PASS`** | Verified `PROJECT_STATUS.md`, `ROADMAP.md`, `REVIEW.md`, all `5/5` locked original Gen-18/Gen-20 source SHA256s (`OMEGA_GEMINI_COMMON_INPUTS.zip`), and all `19/19` `PROJECT_OMEGA_GEN21_R1.zip` SHA256s (`data/g1_locked_sources_verification.json`). Directly executed unmodified `OmegaLPMGen20` on its `125` deep compositional tasks (`NoLib: 3/125` vs `LearnedLib: 48/125`, `3701.99 ms`) with zero rewritten reference code. |
| **G2: 自主知识调用及负迁移控制** | **`PARTIAL`** | Model D (`Stratified VOI Metareasoner`) **eliminates `N3` negative transfer** (`23/36 = 63.89%` on 3-seed audit and `42/60 = 70.00%` on 5-seed, `0.00 pp` gap vs Model A, recovering `+38.89 pp` / `+43.33 pp` over Model C), matches/beats A on `B6` (`86.67%`), `H1` blind non-shared (`77.78%` vs `73.33%`), and `H4` deceptive inapplicable counterexamples (`75.00%` vs B `61.11%`, C `63.89%`), and beats B by `+15.15 pp` on 8-macro corruption (`64.14%` vs `48.99%`). Marked **`PARTIAL`** because reserving `elem_cap=32` trades localized recall on `N1` (`88.89%` vs C `100%`), `B5` (`66.67%` vs C `83.33%`), and 5-arg `H2` (`46.67%` vs C `60.00%`), and `BAD_0..BAD_2` retain `0.3557` posterior (`>= 0.30`) while `BAD_3, BAD_4` drop to `0.219`. |
| **G3: 真实等计算成本及盲测收益** | **`PARTIAL`** | Under strict external timing (`0` overruns on D), Model D beats A, B, and C at **`8.0 ms`** (`79.17%`, `+3.13 pp` vs C, `+7.64 pp` vs B), **`12.0 ms` R1 3-seed** (`79.51%–79.86%`, `+3.47–3.82 pp` vs C, `+6.59–6.94 pp` vs B), **`12.0 ms` R1 5-seed** (`83.83% ± 2.70%`, `3.155 ms/ep` inference / `3.263 ms/ep` amortized — fastest inference CPU of all 4 models, `+4.00 pp` vs C), **`20.0 ms`** (`85.42%`, `4.51 ms/ep`, eliminating R1's loose-budget crossover and beating B `78.82%` / `6.02 ms`), and **`12.0 ms` Frozen Blind Holdout `H1–H5`** (`64.14% ± 7.84%`, `+5.05 pp` vs C, `+6.06 pp` vs B, `+12.62 pp` vs A). Marked **`PARTIAL`** because at ultra-tight `2.0 ms` (`31.94%` vs C `35.76%`) and `4.0 ms` (`60.42%` vs C `63.54%`; Holdout `55.05%` vs C `57.07%`), D trails greedy C by `2.02–3.82 pp`. |
| **G4: 工程可靠性及严格资源约束** | **`PASS`** | Removed `r["output"] != "<ABSTAIN>"` masking; `ExternalEpisodeMeter` audits external CPU, wall-clock, and output-byte budgets across all outcomes. `6/6` automated tests pass (`logs/tests_gen21_r2.log`). Historical `4.0 ms` `5000`-char/seg `|NEXT|` counterexample closed (`17.41 ms -> 1.37 ms`, solved `'ghi\n'`); `18k`-char noisy delimiter bomb closed (`1248.44 ms -> 3.80 ms`). Across all WP03 runs (`>6,000` episodes), Model D achieves **`0` strict CPU overruns (`max_overrun = 0.0000 ms`)**, **`0` wall overruns**, and **`0` output-byte overruns**. `IsolatedSubprocessExecutor` (`RLIMIT_AS=384 MB` + `SIGKILL`) terminates non-cooperative infinite CPU loops (`5.46 ms <= 6.0 ms`) and sleep stalls (`5.28 ms <= 6.0 ms`) and respawns cleanly. |

## 2. Core Quantitative Summary (External Caller Timing, All `<ABSTAIN>` Overruns Counted)

- **WP01 Unmodified Gen-21-R1 Audit Reproduction (`12.0 ms`, seeds `[42, 101, 719]`, `288` eps/model)**:
  - `R1_Raw_A`: `212/288 (73.61%)`, `strict_overruns = 3` (`max +6.043 ms`, caused by CPython Gen-2 cyclic GC sweeps).
  - `R1_Raw_B`: `215/288 (74.65%)`, `strict_overruns = 17` (`max +4.137 ms`, large bank sort + insufficient `0.25 ms` margin).
  - `R1_Raw_C`: `215/288 (74.65%)`, `strict_overruns = 1` (`max +0.208 ms`); `4.0 ms` `5000`-char/seg stress: `17.41 ms` (`+13.41 ms` overrun).
- **WP03 Repaired Unified `12.0 ms` Comparison (5 Primary Seeds `[42, 101, 202, 303, 404]`, `600` Solvable + `75` `B7`)**:
  - `A (MITM_NoLib)`: `472/600 (78.67% ± 3.84%)`, `N3 = 42/60`, `B7 = 100%`, `3.335 ms/ep`, `strict_over = 0`.
  - `B (FixedLib_MITM)`: `471/600 (78.50% ± 1.35%)`, `N3 = 30/60`, `B7 = 100%`, `3.727 ms/ep` (`3.744 ms` amort), `strict_over = 2` (`max +0.0651 ms <= 0.20 ms` jitter tol -> `tol_over = 0`).
  - `C (Gen21_R1_VOI)`: `479/600 (79.83% ± 2.36%)`, `N3 = 16/60`, `B7 = 100%`, `3.166 ms/ep` (`3.231 ms` amort), `strict_over = 0`.
  - **`D (Gen21_R2_StratifiedVOI)`**: **`503/600 (83.83% ± 2.70%)`**, **`N3 = 42/60`**, **`B7 = 100%`**, **`3.155 ms/ep` (`3.263 ms` amort)**, **`strict_over = 0` (`max 0.0000 ms`)**, `VmRSS = 57.44 MB`.
- **WP03 Brand-New Frozen Blind Holdout (`12.0 ms`, Seeds `[505, 606, 707]`, `198` Solvable `H1–H5` + `45` `H6`)**:
  - `A`: `102/198 (51.52% ± 6.52%)` (`5.21 ms/ep`) | `B`: `115/198 (58.08% ± 7.84%)` (`5.54 ms/ep`) | `C`: `117/198 (59.09% ± 9.96%)` (`4.31 ms/ep`) | **`D`: `127/198 (64.14% ± 7.84%)` (`4.77 ms/ep`, `H1 = 35/45`, `H6 = 100%`, `strict_over = 0`)**.

## 3. Remaining Blockers & Governance Boundaries

1. **Ultra-Tight (`<= 4.0 ms`) & High-Arity (`k >= 4`) Frontier Allocation**: Fixed `elem_cap = 32` guarantees Depth-2 elementary completeness on 2-arg tasks (`N3`, `H1`, `H4`) at the cost of `~2–3.8 pp` lower greedy macro reach at `2–4 ms` and on 4/5-arg tasks (`N1`, `H2`); arity- and budget-adaptive `elem_cap(k, B_rem)` remains open for the next round.
2. **CorruptedUnary Single-Win Thresholding**: Exchangeable counterfactual calibration suppresses zero-win macros (`BAD_3, BAD_4 -> 0.219 < 0.30`) and prevents accuracy loss (`64.14%` maintained on Holdout), but 1-win coincidental macros (`BAD_0..BAD_2 -> 0.356`) still clear `0.30`.
3. **Long-Term Unification Boundary**: Byte-level language modeling, SpanProgram, k-ary AST synthesis, and ATQ remain separate modules; **architecture is NOT FROZEN**, **no large-scale training or Agent started**, **Ω-H and Ω-Q untouched**, **`main` unmodified**.
