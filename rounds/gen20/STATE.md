# PROJECT Ω / Gen-20 — STATE

- **Round**: `Gen-20` (Mainline 1: Compositional Program Synthesis & Cross-Task Library Learning — `Ω-LPM-Gen20`)
- **Date**: `2026-12-03`
- **Baseline GitHub Commit**: `a1ce15fc4d1007e5d9e6850bbdef364fb88b5819` (`yfei7131-source/-`, `main` branch; **unmodified**)
- **Inherited History**: `PROJECT_STATUS.md`, `ROADMAP.md` V2.0, `rounds/gen19`, `hardware/h00-03/STATE.md` (parallel with `H00-03-R1`; Gen-20 does not duplicate C++ porting).
- **Execution Environment**: Python `3.11.2`, NumPy `2.1.3`, SciPy `1.15.2`, SymPy `1.13.3`, Pandas `2.2.3`, Matplotlib `3.10.1`, mpmath `1.3.0` on `Linux-6.12.105+-x86_64-with-glibc2.36` (CPU-only offline sandbox; no CUDA; no physical RAPL sensors — **能耗尚未实测**).

## 1. Gen-20 Core Achievements (5/5 Automated Tests + Controlled Equal-Budget Ablation Passed)
1. **Wake-Sleep Cross-Task Library Abstraction — Controlled Equal-Budget Proof (`data/part1_library_ablation_gen20.csv`)**:
   - Starting from a minimal elementary basis $\mathcal{B}_0 = \{x, y, 1, 2, 3; +, -, \times, \max, \oplus, \bmod p\}$ with **ZERO target formulas** (not even squaring `x*x`!), Wake-Sleep MDL compression over 10 disjoint simple depth-2 training tasks autonomously discovered **`LIB_0($0) := mul($0, $0)`** (`+17.5 bits` MDL gain) and **`LIB_1($0) := mul($0, 3)`** (`+2.5 bits` MDL gain).
   - **Controlled Equal-Budget Ablation (`max_evals = 1,800`, 5 seeds × 25 = 125 held-out deeper compositions including Gen-19's `B6` `(x^2 + 3*y^2) % 17`)**:
     - `Base_NoLibrary_1800`: coverage `3.2%`, exact EOS **`2.4%`**, mean evals `1800.0`.
     - `Random_Expanded_DSL_1800` (confound control: 2 unlearned macros): coverage `3.2%`, exact EOS **`2.4%`**, mean evals `1800.0` (**falsifies "just larger search space"**!).
     - `WakeSleep_Library_LPM_1800`: coverage **`40.0%`**, conditional accuracy **`98.0%`**, overall exact EOS **`39.2%`** (**`16.3x` transfer gain**), mean evals **`1491.7`** (**`17.1%` lower search cost**)!
     - `Modern_Small_TF_FewShot`: coverage `100.0%`, exact EOS `0.8%` (`99.2%` wrong).
   - On out-of-basis `Blind_4_OutOfBasis_Cubic_Boundary` ($(x^3+y^3+5xy) \bmod 19$): **`100.0%` honest abstention (`0.0%` hallucinations)**, `0.0%` predictive coverage honestly reported.
2. **Closed ALL Gen-19 Audit Vulnerabilities (`tests/test_gen20_suite.py`)**:
   - **Unknown Record Separators**: `parse_fewshot_agnostic()` induces `; `, ` || `, `\t`, `\n` from structural regularity without hardcoded blind syntax (`Blind_2_Separator_Variation_Copy = 100.0%` across 5 seeds vs Gen-19's `0%` on `;`).
   - **Mandatory Output Byte Budget**: `enforce_output_byte_budget()` enforced on EVERY exit path (`max_output_bytes in {0, 1, 2}`, empty output, UTF-8 multibyte safety `"你好世界" -> "你"` within 4B; closes Gen-19's `max_output=2 -> 6B` bug).
   - **Infinite-Loop Graph Cycle Guard**: `CycleSafeBoundedATQ` detects cycles (`A@B;B@A;ASK:A@`) and cleanly abstains (`Blind_3_Refusal_Noise_And_Cycles = 100.0%`).
   - **All Resource Regressions Retained**: NumPy `setflags(write=True)` & `dtype=object` rejection, negative budget rejection, 0 post-timeout ops, OS `RLIMIT_AS=256 MB`.
3. **Open Real Language & Versioned Ω-H IR v4 (`data/part2_open_real_language_gen20.csv`, `data/omega_h_workload_ir_gen20_v4.json`)**:
   - Beats all baselines on 3/3 Online real corpora (`1.9949`, `2.6807`, `2.0019`) and Frozen English (`2.4080`) & C Headers (`2.8527`); uninstrumented Python oracle `169.6 ms` train (18 KB) / `152.4 ms` CoherentMix eval (5 KB); bit-exact checkpoint `484,002 B` (`abs_diff = 0.0`).

## 2. Gate Status & Boundaries
- **Gate Verdict**: **`PARTIAL / HOLD (CANDIDATE NOT FROZEN)`** — Cross-task Wake-Sleep library abstraction proved genuine `16.3x` equal-budget transfer over both no-library and random-expanded-DSL controls, but depth-3+ tasks without matching macros still abstain (`60%` abstention on `Blind_1`, `100%` on `Blind_4` cubic), raw text generation remains non-conversational, open Chinese corpus is blocked offline, and physical energy is unmeasured.
- CPU-first; no Agent development; no hardware freeze; no `main` edits.
