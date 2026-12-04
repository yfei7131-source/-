# PROJECT Ω / Gen-21-R1 — RESEARCH (Root Cause, Autonomous Invocation Theory, Experiments & Falsification)

## §1. WP01 Root-Cause Localization (Gen-21 Audit Diagnostics)
Running targeted diagnostics on Gen-21 (`seed=42`, nominal `12.0 ms` CPU cap) isolated four exact root causes behind Gen-21's equal-CPU regression and audit failures:
1. **RC1 (Unseen-Arity Negative Transfer, `B1`: `18/20 -> 16/20`)**: Eager expansion of binary macro `LIB_2` across $16 \times 16 = 256$ pairs at Depth 1 consumed budget before Depth-1 elementary ops on `v2` completed.
2. **RC2 (No-Shared-Structure Degradation, `B6`: `0.83 ms -> 4.56 ms`, `5.5×` CPU inflation)**: Unconditional arithmetic macro expansion ran on pure bitwise `xor`/`max` tasks with zero shared structure.
3. **RC3 (Recursive Macro Execution Overhead)**: Gen-21 evaluated macro bodies via recursive Python `eval_knode_single()` per sample rather than flat compiled signature operations.
4. **RC4 (Internal vs. End-to-End CPU Budget Mismatch)**: Gen-21 started `time.process_time()` inside `synthesize()`, excluding `parse_fewshot_mdl()`, regex parsing, and `SpanProgramInducer` (`~0.25 ms`), causing `max_e2e = 13.10 ms > 12.0 ms` (`39` and `108` overruns in independent audit).
5. **Gen-20 Raw-File Provenance**: The 3 SHA256-locked original Gen-20 files (`126af8c8...`, `a2c96fd1...`, `8547a525...`) cannot be directly downloaded into the offline VM; per WP01, raw-byte Gen-20 historical comparison is marked **`BLOCKED`** rather than rewriting reference models.

## §2. WP02 Autonomous Knowledge Invocation Mechanism (`Model C: VOI-Gated Anytime Metareasoning`)
We formalize library invocation as a **Rational Metareasoning / Value-of-Computation (VOC)** problem (Russell & Wefald 1991) under a strict end-to-end episode CPU budget $B$:

### 2.1 Knowledge Representation & Compiled Execution
Each subroutine $M_\ell \in \mathcal{L}$ learned via Plotkin Anti-Unification stores:
- Structural signature: `(arity a_l, AST body, MDL gain ΔMDL_l, exact primitive op count c_l)`.
- Flat compiled signature evaluator `compile_macro_sig_fn(M_l)` (post-order bytecode over cached signature tuples; eliminates recursive Python call overhead while still accounting exact `c_l * m` primitive ops).
- Empirical Bayes utility posterior $\theta_\ell \sim \text{Beta}(\alpha_\ell, \beta_\ell)$ with mean $\hat{\theta}_\ell = \frac{\alpha_\ell}{\alpha_\ell + \beta_\ell}$, calibrated on a **disjoint 15-task validation split** (`32.94 ms` CPU, included in amortized cost) and updated online via closed-loop feedback.

### 2.2 Autonomous Decision Rule (Zero Blind-Test Labels, Zero Target Formulas)
1. **Stage 1 (Zero-Macro Elementary Fast-Path, Depth 1)**: Execute Depth-1 elementary binary ops $\mathcal{B}_0$ + MITM (`< 0.5 ms`, zero macro bank pollution). Solves simple and Depth-1 non-shared tasks immediately.
2. **Stage 2 (Autonomous VOC-Gated Escalation, ONLY if Stage 1 fails)**:
   - Compute $O(k \cdot |\mathcal{L}|)$ observable data-signature alignment $s_\ell(\mathcal{D}) = \max_{\mathbf{a}} |\text{corr}(M_\ell(\mathbf{a}), \mathbf{y})|$ on raw input variables.
   - Compute cost-normalized Value of Computation:
     $$\text{VOC}(M_\ell \mid \mathcal{D}) = \frac{\hat{\theta}_\ell \cdot (0.35 + 0.65\, s_\ell(\mathcal{D})) \cdot \max(1, \Delta\text{MDL}_\ell)}{\max(1, c_\ell) \cdot (1 + 4 \cdot \mathbb{I}[a_\ell = 2])}.$$
   - **Suppression Gate**: Macros with $\hat{\theta}_\ell < 0.30$ (consistently useless/corrupted) are autonomously suppressed (`0` invocations).
   - Remaining eligible macros are invoked in descending VOC order, with binary macros bounded to top-12 operands (`144` pairs vs B's `256`).
3. **Closed-Loop Feedback**: If an invoked macro $M_\ell$ appears in the winning verified AST, $\alpha_\ell \leftarrow \alpha_\ell + 1.0$; if invoked without contributing to a verified solution, $\beta_\ell \leftarrow \beta_\ell + 0.60$ (or `+0.65` on abstention).

## §3. WP03 Unified Experimental Results, Pareto Frontier & Falsifications
All splits, 5 primary seeds `[42, 101, 202, 303, 404]` + 2 extra seeds `[719, 887]`, budgets, and thresholds (`T1–T6`) were frozen in `tests/preregistered_suite_r1.py` before final evaluation. One evidence-backed revision (`Revision 1 / 1`, fixing duplicated Stage-1/Stage-2 depth passes and symmetric Beta decay) was executed within the preregistered limit.

### 3.1 Strict End-to-End CPU Pareto Frontier (`480` Math Episodes, 5 Seeds, `0` Overruns)
| E2E CPU Cap | Model A (`MITM_NoLib`) | Model B (`FixedLib_MITM`) | Model C (`VOI_Anytime_Gated`) | Pareto Winner |
| :--- | :--- | :--- | :--- | :--- |
| `2.0 ms` | `33.1% ± 1.7%` (`1.44 ms/ep`) | `38.8% ± 1.1%` (`1.50 ms/ep`) | `37.5% ± 2.0%` (`1.56 ms/ep`) | B |
| `4.0 ms` | `45.0% ± 3.5%` (`2.51 ms/ep`) | `59.0% ± 1.7%` (`2.54 ms/ep`) | **`61.9% ± 2.7%` (`2.35 ms/ep`)** | **C (dominates A & B)** |
| `8.0 ms` | `63.5% ± 4.2%` (`3.55 ms/ep`) | `69.0% ± 1.4%` (`3.78 ms/ep`) | **`74.6% ± 2.5%` (`3.35 ms/ep`)** | **C (dominates A & B)** |
| `12.0 ms` | `72.1% ± 5.3%` (`4.18 ms/ep`) | `74.0% ± 2.0%` (`4.83 ms/ep`) | **`74.6% ± 2.5%` (`4.02 ms/ep`)** | **C (dominates A & B)** |
| `20.0 ms` | `74.4% ± 5.2%` (`4.68 ms/ep`) | **`77.3% ± 2.5%` (`6.20 ms/ep`)** | `74.6% ± 2.5%` (`5.36 ms/ep`) | B (loose budget) |

*Note*: Amortized `ms/ep` includes Wake-Sleep training (`19.02 ms`), disjoint validation calibration (`32.94 ms` for C), per-episode autonomous VOC decision overhead (`17.4 ms` total = `0.036 ms/ep`), parsing, search, execution, and verification.

### 3.2 Per-Category Breakdown at Primary `12.0 ms` E2E CPU Budget (`data/exp2_primary_12ms_by_cat.csv`)
| Category | A (`MITM_NoLib`) | B (`FixedLib_MITM`) | C (`VOI_Anytime_Gated`) | Scientific Verdict |
| :--- | :--- | :--- | :--- | :--- |
| `B1_Unseen_Arity_1_And_3` | `89.3%` (`4.19 ms`) | `80.0%` (`4.07 ms`) | **`100.0%` (`2.55 ms`)** | **Negative transfer eliminated!** |
| `B2_Unseen_Subroutine_Composition` | `41.3%` (`6.55 ms`) | `60.0%` (`5.86 ms`) | `58.7%` (`3.69 ms`) | `+17.4 pp` vs A, `37%` faster than B |
| `B5_Distribution_Shift` | `71.7%` (`3.42 ms`) | `73.3%` (`2.85 ms`) | **`75.0%` (`1.24 ms`)** | Best accuracy & `2.8×` faster than A |
| `B6_NoSharedStructure_NegControl` | **`85.3%` (`1.44 ms`)** | `81.3%` (`4.17 ms`) | `81.3%` (`2.62 ms`) | `-4.0 pp` vs A; `37%` faster than B |
| `N1_New_Arity4_And_1` *(NEW)* | `91.7%` (`4.30 ms`) | `100.0%` (`3.50 ms`) | **`100.0%` (`3.15 ms`)** | Zero-shot 4-arg transfer |
| `N2_New_Compositions_And_Depth` *(NEW)* | `58.7%` (`6.04 ms`) | `74.7%` (`4.54 ms`) | **`76.0%` (`5.79 ms`)** | `+17.3 pp` vs A (hard cubic mod-19 = `0%`) |
| `N3_New_NoSharedStructure` *(NEW)* | **`70.0%` (`2.92 ms`)** | `48.3%` (`8.67 ms`) | **`26.7%` (`8.60 ms`)** | **HONEST FALSIFICATION (`T2` FAIL)** |

### 3.3 Additional Controls & Honest Falsifications
- **Equal Candidate Budget (`1,800 evals`, `data/exp1_equal_candidates_by_cat.csv`)**: B (`81.8%`, `3,114.9 ms`) > C (`79.7%`, `2,796.0 ms`) = A (`79.7%`, `2,274.7 ms`).
- **Extra Held-Out Seeds `[719, 887]` at `12.0 ms`**: A (`72.4%`, `4.01 ms/ep`), B (`72.4%`, `4.78 ms/ep`), C (`72.4%`, `4.24 ms/ep`), `0` overruns.
- **Corrupted Knowledge Stress Test (`N4`, 3 learned + 3 wrong macros at `12.0 ms`)**: C (`77.1% ± 3.0%`, `4.12 ms/ep`) outperforms B (`71.9% ± 1.8%`, `5.74 ms/ep`) by `+5.2 pp` and `-28.2%` CPU (suppressing `BAD_1` to `0.278 < 0.30`), though `BAD_2` was not suppressed because it accidentally matched a `xor` validation task (`+5.2 pp < T4's +10.0 pp`).
- **Root Cause of `N3` Falsification**: Depth-2 `xor`/`max` tasks (`((x+1)^y)+2`, `max(x-y,y)^3`) are not solved at Depth 1, so Stage 2 escalates arithmetic macros (`LIB_0..LIB_2`) before Depth-2 elementary `xor`/`max`, pushing `N3` past the `12 ms` cap.

## §4. WP04 Targeted Structural Separator Fix & Related Work
- **Zero-Whitelist 1-to-3-Token Structural Mining (`parse_fewshot_mdl_r1`)**: Automatically mines recurring whitespace-bounded word delimiters (`RECORD`) and 3-token composite delimiters (`|NEXT|`, `<SEP>`, `【分隔】`) alongside symbol runs (`~`, `###`, `@@@`, `◇◇`, `"  "`, `◆`, `｜`, `——`), adding an RHS-delimiter contamination penalty and ambiguity abstention. Closes `100%` of `REVIEW.md` separator defects (`12/12` explicit + `120/120` `N5`, `0` high-confidence errors).
- **Prior Art Boundary**: Rational metareasoning / Value of Computation (Russell & Wefald 1991), Beta-Bernoulli multi-armed bandits / Thompson-style utility tracking (Thompson 1933; Lattimore & Szepesvári 2020), anytime algorithm portfolios (Zilberstein 1996). Gen-21-R1's concrete contribution is empirical verification and falsification of VOC-gated anytime library invocation under strict end-to-end CPU budgets in compositional program synthesis.
