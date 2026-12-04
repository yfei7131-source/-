# PROJECT Ω / Gen-21-R2 — RESEARCH (Budget Credibility Closure, N3 Root-Cause Isolation, Mathematical Derivation & Falsifications)

## §1. WP01: Audit Defect Analysis & End-to-End Resource Enforcement

### 1.1 Exact Root Causes of Gen-21-R1 Budget Overruns
Independent audit (`audits/2026-12-04-gen21-r1-h00-03-r3/REVIEW.md`) uncovered `31` external overruns (`A=2, B=22, C=7`) at `12.0 ms` and a `17.87 ms` overrun on a `4.0 ms` `5000`-char/segment `|NEXT|` prompt while `run_gen21_r1_experiments.py` reported `overruns = 0`. Direct profiling (`data/wp01_r1_audit_reproduction.csv`, `data/wp01_budget_stress_and_subprocess.csv`) isolated four distinct engineering failures:

1. **Masked Timeout-Abstention Metric (`run_gen21_r1_experiments.py:109`)**:
   `is_over = (budget_ms is not None and e2e_cpu > budget_ms and r["output"] != "<ABSTAIN>")` excluded every episode that exceeded `budget_ms` and subsequently returned `"<ABSTAIN>"`. Removing that filter on unmodified `OmegaLPMR1` (`seeds=[42, 101, 719]`, `12.0 ms`) immediately exposes `R1_Raw_A = 3` (`max +6.043 ms`), `R1_Raw_B = 17` (`max +4.137 ms`), and `R1_Raw_C = 1` (`max +0.208 ms`) strict CPU overruns.
2. **Unchecked Quadratic/Linear Parsing Blind Spot (`parse_fewshot_mdl_r1`)**:
   `OmegaLPMR1` did not pass `clock` into `parse_fewshot_mdl_r1` or `SpanProgramInducerR1`. Pure-Python character-by-character tokenization and repeated full-string re-tokenization across every candidate delimiter caused the `4.0 ms` `5000`-char/segment `|NEXT|` prompt to consume **`17.41 ms`** (`+13.41 ms` overrun) and an `18,000`-char multi-delimiter adversarial prompt (`adversarial_18k_noisy_delims_4ms`) to consume **`1,248.44 ms` (`312×` budget)** before reaching the first `clock.ok()` check.
3. **CPython Cyclic GC Stop-the-World Spikes (`+5.8–6.8 ms`)**:
   Even in `Model A` (`NoLib`), creating thousands of non-slotted `KNode` instances per episode periodically triggered CPython Generation-2 cyclic garbage collection across all live benchmark tuples, injecting a non-cooperative `~6.0 ms` C-level CPU pause mid-episode (`11.5 ms -> 17.6 ms`).
4. **Uncalibrated Unwind Headroom & Missing CPU/Wall Separation**:
   `EndToEndEpisodeClock` tracked only `time.process_time()` (ignoring wall-clock stalls) and reserved only `0.25 ms` safety margin, whereas sorting a `1,500`-entry `bank` in `Model B` via recursive `KNode.size()` plus post-loop cleanup required `0.5–0.9 ms`.

### 1.2 WP01 Architectural & OS Isolation Fixes (`resource_guard_r2.py`, `omega_lpm_r2.py`)
- **Orthogonal Budget Specification (`EpisodeBudgetSpec`) & Unmasked External Auditor (`ExternalEpisodeMeter`)**:
  Separately enforces `max_cpu_ms` (`CLOCK_PROCESS_CPUTIME_ID`), `max_wall_ms` (`CLOCK_MONOTONIC`), and `max_output_bytes` (UTF-8-safe byte truncation). `ExternalEpisodeMeter` wraps `solve_episode()` from outside the model and counts **every** episode exceeding nominal (`strict_*_overruns`) or jitter-adjusted (`tol_*_overruns`, pre-registered `0.20 ms` CPU / `0.50 ms` wall) budgets regardless of whether output is correct, wrong, or `<ABSTAIN>`.
- **Full-Pipeline Cooperative Interruptibility (`< 20 us` Granularity)**:
  - Chunked C-regex tokenization (`_TOKEN_SPAN_RE.finditer` over `1,024`-char slices) checks `clock.ok(force=True)` every slice, reducing `5000`-char/segment `|NEXT|` latency from `17.41 ms` (`ABSTAIN`) to **`1.37 ms` (correctly solving `'ghi\n'`)** and bounding `18k` noisy / `100k` mega prompts to **`3.80 ms` / `3.70 ms` (`<= 4.0 ms`, `0` overruns)**.
  - Cooperative checks cover delimiter candidate evaluation, `SpanProgramInducerR2`, integer extraction, VOC probing, frontier sorting, AST/macro inner loops (`16`-tick strided VDSO check costing `0.022 us` amortized), `CycleSafeBoundedATQR2` (`512`-byte stride), and uniqueness verification.
  - `@dataclass(frozen=True, slots=True)` on `KNode` + suspending CPython cyclic GC during pure-acyclic DAG synthesis (`was_gc` restored in `finally`) eliminates the `6 ms` Gen-2 GC spike without memory leaks (`VmRSS` steady at `57.44 MB`).
- **External Process Isolation for Non-Cooperative Paths (`IsolatedSubprocessExecutor`)**:
  Maintains a persistent forked worker with `RLIMIT_AS = 384 MB` (`~0.031 ms` pipe roundtrip) and parent-side `poll(wall_budget - 2.0 ms)` watchdog. When an adversarial path blocks in a non-cooperative infinite loop (`INFINITE_CPU`) or OS sleep (`SLEEP_STALL`) under a `6.0 ms` wall budget, the parent issues `SIGKILL` + `waitpid`, terminating in **`5.46 ms` and `5.28 ms` (`0.0 ms` over `6.0 ms` budget)**, blocking `512 MB` allocations in **`0.38 ms`** via `RLIMIT_AS`, and lazily respawning a clean worker on the next request.

## §2. WP02: Controlled Isolation of `N3` Negative Transfer Root Causes

To avoid presupposing why `Gen-21-R1` (`Model C`) collapsed on `N3_New_NoSharedStructure_NegControl` (`9/36 = 25.0%` vs `Model A: 23/36 = 63.9%` and `Model B: 16/36 = 44.4%`), we executed single-factor controlled interventions (`data/wp02_n3_root_cause_isolation.csv`, `seeds=[42, 101, 719]`):

| Experimental Condition | Hypothesis Tested | `N3` Correct (`/36`) | `N3` Mean CPU | All Math (`/288`) | Strict Overruns | Causal Verdict |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `0_Ref_A_MITM_NoLib` | Pure elementary baseline (`L = ∅`) | **`23/36` (`63.9%`)** | `2.95 ms` | `216/288` (`75.0%`) | `0` | Baseline reference |
| `1_Base_C_Gen21_R1_12ms` | `Gen-21-R1` 2-stage VOI baseline | `9/36` (`25.0%`) | `8.21 ms` | `219/288` (`76.0%`) | `0` | **`-38.9 pp` negative transfer** |
| `2_Factor_NoHistoricalTransfer` | Freeze `Beta(1.5, 1.5)`, disable online updates | `9/36` (`25.0%`) | `8.25 ms` | `220/288` (`76.4%`) | `0` | **Falsified** (`0.0 pp` effect on `N3`) |
| `3_Factor_RoutingCostCompensated_13ms` | Add `+1.0 ms` (`>25×` `0.038 ms` VOC cost) | `9/36` (`25.0%`) | `8.85 ms` | `219/288` (`76.0%`) | `0` | **Falsified** (`0.0 pp` effect on `N3`) |
| `4_Factor_UnboundedBudget_150ms` | Raise CPU cap `12.5×` (`12 ms -> 150 ms`) | **`9/36` (`25.0%`)** | `41.36 ms` | `220/288` (`76.4%`) | `0` | **Proves permanent structural loss (`!=` mere timeout!)** |
| `5_Model_D_Stratified_VOI_12ms` | Stratified completeness + MDL-valid stop + $\Delta R^2$ gate | **`23/36` (`63.9%`)** | `5.40 ms` | **`229/288` (`79.5%`)** | `0` | **`100%` `N3` recovery (`+38.9 pp`)** |

### 2.1 Exact Triple Mechanism Behind `N3` Collapse
Condition `4` (`150 ms` cap still stuck at `9/36` after `41.36 ms/ep`!) falsifies `Gen-21-R1`'s unverified assumption that `N3` merely ran out of `12 ms` CPU time. Tracing per-episode `bank` states exposed three interacting mechanisms:
1. **Unstratified Frontier Eviction (`候选搜索顺序改变`)**: At Depth 1, pure-elementary synthesis generates `49` distinct signatures in `elem_bank`, with building blocks such as `add(1, v0)`, `sub(v0, v1)`, and `add(2, v1)` occupying ranks `18–31` (`cost = 6.8–7.3 bits`). In `Model C`, Stage 2 expanded unary (`prior = 1.8`) and `12×12 = 144` binary (`prior = 2.2`) macro calls into the same `bank` *before* Depth-2 elementary synthesis, injecting `>35` macro ASTs with `cost <= 7.2 bits` and **permanently evicting `add(1, v0)` and `add(2, v1)` from `bank[:32]`** — rendering `((x+1)^y)+2` and `(x^(y+2))*2` unreachable at any budget.
2. **Sub-Threshold Premature Early Stopping (`提前停止策略不合理`)**: Search loops terminated via `if solutions: break` the instant *any* expression matched `target_sig`, even when a bloated macro-modulo coincidence had `cost_bits > null_bits - 4.5` and was guaranteed to fail the subsequent `mdl_gain >= 4.5` check (`ABSTAIN_LOW_MDL_GAIN`), aborting before Depth-2 elementary synthesis ran.
3. **Task-Blind Stage-2 Escalation (`知识适用性估计错误` + `基础搜索预算挤压`)**: `Gen-21-R1`'s gate `posterior_utility() >= 0.30` was purely global, ignoring task-specific data alignment `s_l(D)`. Consequently, all `3` learned polynomial macros (`LIB_0`, `LIB_1`, `LIB_2`) were unconditionally expanded across `144` binary pairs on `100%` of Stage-2 tasks (consuming `~4.5 ms` ahead of elementary Depth 2), while at `20 ms` loose budgets the hardcoded `12×12` binary cap prevented reaching `Model B`'s `16×16` solutions.

## §3. Mathematical Derivation of Minimal Candidate `Model D` (`Ω-LPM-R2`)

Let $\mathcal{B}_0$ be the elementary primitive basis, $\mathcal{L} = \{M_1, \dots, M_L\}$ the Wake-Sleep anti-unified subroutine library, and $\mathcal{D} = \{(\mathbf{x}_i, y_i)\}_{i=1}^m$ an unknown few-shot task under end-to-end budget $B$.

### 3.1 Theorem 1 (Stratified Frontier Subset Completeness Invariant)
Let $\mathcal{F}_{\text{elem}}^{(1)} = \text{Top}_{W_0}(\text{elem\_bank})$ denote the lowest-cost pure-elementary expressions of depth $\le 1$ discovered in Stage 1 ($W_0 = 32$ in `Model A`), and let $\mathcal{E}_2(\mathcal{B}_0; W_0)$ be the set of all Depth-2 elementary + MITM programs synthesized from $\mathcal{F}_{\text{elem}}^{(1)} \times \mathcal{F}_{\text{elem}}^{(1)}$.
Define the **Stratified Depth-2 Frontier** as the disjoint union:
$$\mathcal{F}_{\text{strat}}^{(2)}(W_{\text{elem}}, W_{\text{lib}}) = \text{Top}_{W_{\text{elem}}}(\text{elem\_bank}) \;\sqcup\; \text{Top}_{W_{\text{lib}}}\!\left(\text{bank} \setminus \text{Top}_{W_{\text{elem}}}(\text{elem\_bank})\right).$$
Whenever $W_{\text{elem}} \ge W_0 = 32$ and early stopping is restricted to **MDL-admissible solutions** ($\mathcal{S}_{\text{valid}} = \{(c, T) : T(\mathbf{X}) = \mathbf{y} \;\wedge\; L_{\text{null}}(\mathbf{y}) - c \ge \gamma_{\text{MDL}}\}$ with $\gamma_{\text{MDL}} = 4.5\text{ bits}$):
$$\mathcal{F}_{\text{elem}}^{(1)} \subseteq \mathcal{F}_{\text{strat}}^{(2)}(32, W_{\text{lib}}) \implies \mathcal{E}_2(\mathcal{B}_0; 32) \subseteq \mathcal{E}_2(\mathcal{B}_0 \cup \mathcal{L}; \mathcal{F}_{\text{strat}}^{(2)}).$$
*Proof sketch*: Because `elem_bank` admits only `KNode`s with `collect_ops(T) ∩ L = ∅`, macro expansions into `bank` cannot alter `elem_bank` rankings. Restricting loop termination `solved_ok()` to $\min_{(c,T)\in\mathcal{S}} c \le L_{\text{null}}(\mathbf{y}) - \gamma_{\text{MDL}}$ prevents sub-threshold coincidental macro hits from aborting traversal of $\mathcal{F}_{\text{elem}}^{(1)} \times \mathcal{F}_{\text{elem}}^{(1)}$; meanwhile retaining all $(c, T)$ in `solutions` preserves downstream ambiguity rejection (`len(preds) != 1`). $\square$

### 3.2 Incremental Variance-Reduction VOC Gate & Budget-Adaptive Scaling
After Stage 1 computes $\mathcal{F}_{\text{elem}}^{(1)}$ at zero extra probe cost, let $R^2_{\text{elem1}}(\mathcal{D}) = \max_{e \in \mathcal{F}_{\text{elem}}^{(1)}} \text{corr}(e(\mathbf{X}), \mathbf{y})^2$. For each subroutine $M_\ell$ with posterior $\hat{\theta}_\ell \ge 0.30$, we evaluate $O(k)$ atomic probes $\mathcal{P}_\ell$ on raw inputs (plus 1-step additive combinations with $v_j$ to capture zero-mean symmetric domains such as $x^2 + 3y$ on $[-12, 12]$) and define incremental explainability:
$$\Delta R^2_\ell(\mathcal{D}) = \begin{cases} +0.05, & \text{if } \mathcal{M}_{\text{mod}}(\mathbf{y}) \neq \emptyset \;\wedge\; R^2_{\text{elem1}}(\mathcal{D}) < 0.55 \quad (\text{modular wrap-around regime}), \\ \max_{u \in \mathcal{P}_\ell^+} \text{corr}(u, \mathbf{y})^2 - R^2_{\text{elem1}}(\mathcal{D}), & \text{otherwise.} \end{cases}$$
On disjoint validation tasks (`seed=9001`), compositional polynomial tasks satisfy $\max_\ell \Delta R^2_\ell \in [-0.019, +0.043]$, whereas non-shared piecewise/bitwise tasks satisfy $\max_\ell \Delta R^2_\ell \in [-0.481, -0.209]$. Accordingly:
- **Depth 2**: When $\mathcal{I}_{\text{app}}(\mathcal{D}) = \mathbb{I}[\text{mod\_regime} \vee \max_{\ell} \Delta R^2_\ell(\mathcal{D}) \ge -0.12] = 1$, `Model D` expands compact $8 \times 8 = 64$ binary pairs (covering all atoms + `LIB_0/LIB_1` seeds in `0.45 ms` vs `144` pairs in `Model C`) + unary compound lifting + $\mathcal{F}_{\text{strat}}^{(2)}(32, 6)$; when $\mathcal{I}_{\text{app}}(\mathcal{D}) = 0$, it skips pre-Depth-2 compound macro expansion (`b_cap = 0`, `lib_cap = 2`), routing budget directly to $\mathcal{F}_{\text{strat}}^{(2)}(32, 2)$.
- **Depth 3 (Anytime Remaining-Budget Scaling)**: If unsolved after Depth 2, binary width scales with remaining effective budget $B_{\text{rem}} = \min(B_{\text{cpu,rem}}, B_{\text{wall,rem}})$: $W_{\text{bin},3} = 16$ if $B_{\text{rem}} \ge 5.5\text{ ms}$, $12$ if $B_{\text{rem}} \ge 2.5\text{ ms}$, else $8$.

### 3.3 Exchangeable Counterfactual Size-Compression Calibration
To prevent order-dependent dropout on the disjoint validation set $\mathcal{V} = \{d_1, \dots, d_M\}$ and suppress non-compressive macros, let $s_{\text{elem}}(d_j)$ be the minimal pure-elementary AST size on $d_j$ ($\infty$ if unsolved). Across all Stage-2 validation episodes $N_\ell$, a subroutine $M_\ell$ accrues a counterfactual win $W_\ell = \sum_{j} \mathbb{I}[\text{ok}(d_j) \wedge M_\ell \in \text{closure}(T^\star_j) \wedge |T^\star_j| < s_{\text{elem}}(d_j)]$, yielding the permutation-invariant posterior:
$$\alpha_\ell = 1.5 + 1.15\, W_\ell, \qquad \beta_\ell = 1.5 + 0.55\,(N_\ell - W_\ell), \qquad \hat{\theta}_\ell = \frac{\alpha_\ell}{\alpha_\ell + \beta_\ell}.$$

## §4. WP03: Unified Equal-Budget Results, Blind Holdout & Honest Falsifications

All splits, seeds (`[42, 101, 719]`, `[42, 101, 202, 303, 404]`, and brand-new blind holdout `[505, 606, 707]`), budgets, tolerances, and thresholds were frozen in `tests/preregistered_suite_r2.py` prior to running WP03 (`revision_rounds_used = 0 / 1`).

### 4.1 Accuracy–Cost Pareto Frontier (`seeds=[42, 101, 719]`, `288` Math Episodes, External Timer)

| CPU Cap | A (`MITM_NoLib`) | B (`FixedLib_MITM`) | C (`Gen21_R1_VOI`) | D (`Gen21_R2_StratifiedVOI`) | Strict Overruns (`A/B/C/D`) | Regime Winner |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `2.0 ms` | `33.33%` (`1.45 ms`) | `29.86%` (`1.47 ms`) | **`35.76%` (`1.43 ms`)** | `31.94%` (`1.47 ms`) | `0 / 0 / 0 / 0` | **C** *(ultra-tight)* |
| `4.0 ms` | `45.83%` (`2.52 ms`) | `58.68%` (`2.54 ms`) | **`63.54%` (`2.27 ms`)** | `60.42%` (`2.44 ms`) | `0 / 0 / 0 / 0` | **C** *(tight)* |
| `8.0 ms` | `64.24%` (`3.48 ms`) | `71.53%` (`3.69 ms`) | `76.04%` (`3.23 ms`) | **`79.17%` (`3.41 ms`)** | `0 / 0 / 0 / 0` | **D (`+3.13 pp` vs C)** |
| `12.0 ms` | `74.65%` (`4.06 ms`) | `72.92%` (`4.56 ms`) | `76.04%` (`3.85 ms`) | **`79.51%` (`4.03 ms`)** | `0 / 0 / 0 / 0` | **D (`+3.47 pp` vs C)** |
| `20.0 ms` | `76.04%` (`4.53 ms`) | `78.82%` (`6.02 ms`) | `76.04%` (`5.17 ms`) | **`85.42%` (`4.51 ms`)** | `0 / 2* / 0 / 0` | **D (`+6.60 pp` vs B, `-25%` CPU)** |

*\*Note*: At `20.0 ms`, `B_FixedLib_MITM` had `2` strict overruns with `max_cpu_overrun_ms = 0.1735 ms <= 0.20 ms` (`tol_cpu_overruns = 0`). `Model D` had `0` strict overruns (`0.0000 ms`) at every budget.

### 4.2 Brand-New Frozen Blind Holdout (`seeds=[505, 606, 707]`, `12.0 ms`, `data/wp03_new_blind_holdout_by_cat.csv`)

| Blind Category | A (`MITM_NoLib`) | B (`FixedLib`) | C (`Gen21_R1`) | D (`Gen21_R2`) | Key Finding |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `H1_New_NoSharedStructure_Depth2_3` (`45`) | `73.33%` (`2.77 ms`) | `73.33%` (`5.60 ms`) | `75.56%` (`3.34 ms`) | **`77.78%` (`3.54 ms`)** | Zero negative transfer (`+4.45 pp` vs A) |
| `H2_New_UnseenArity5_And_3_4_Comp` (`45`) | `42.22%` (`10.54 ms`) | `40.00%` (`8.64 ms`) | **`60.00%` (`6.06 ms`)** | `46.67%` (`7.81 ms`) | Honest high-arity trade-off (`elem_cap=32` cost) |
| `H3_Applicable_Knowledge_Counterexamples` (`36`) | `36.11%` (`2.29 ms`) | `41.67%` (`1.85 ms`) | `41.67%` (`2.44 ms`) | **`47.22%` (`3.42 ms`)** | Best positive subroutine transfer (`+11.11 pp` vs A) |
| `H4_Inapplicable_Deceptive_Counterexamples` (`36`) | **`75.00%` (`3.54 ms`)** | `61.11%` (`6.27 ms`) | `63.89%` (`4.87 ms`) | **`75.00%` (`4.04 ms`)** | Eliminates `-13.9 pp` / `-11.1 pp` deceptive transfer! |
| `H5_Deep_Composition_Guard_And_Boundary` (`36`) | `27.78%` (`6.18 ms`) | **`75.00%` (`4.55 ms`)** | `50.00%` (`4.67 ms`) | **`75.00%` (`4.60 ms`)** | `27/27` solvable deep rules (`+25.0 pp` vs C); `9/9` quartic abstained |
| `H6_Unidentifiable_Abstention` (`45`) | **`100.0%`** (`0` wr) | **`100.0%`** (`0` wr) | **`100.0%`** (`0` wr) | **`100.0%`** (`0` wr) | `100%` refusal on noise, 1-shot, contradiction & 3-cycles |
| **Total Solvable (`198` eps)** | `51.52% ± 6.52%` | `58.08% ± 7.84%` | `59.09% ± 9.96%` | **`64.14% ± 7.84%`** | **`+5.05 pp` vs C, `+6.06 pp` vs B, `+12.62 pp` vs A (`0` overruns)** |

### 4.3 Adversarial 8-Macro Corrupted Library & Honest Falsifications
1. **8-Macro Corrupted Library (`3` Learned + `5` Wrong at `12.0 ms`, `data/wp03_corrupted_8macros_stress.csv`)**:
   On `R2_Blind_Holdout`, `B_Corrupted8` degrades to `48.99%` (`8` wrong, `7.62 ms/ep`, worse than `NoLib`), `C_Corrupted8` reaches `58.08%`, and **`D_Corrupted8` preserves full `64.14%` (`127/198`, `4.90 ms/ep`, `0` overruns, `+15.15 pp` over B)**. On `R1_Audit_288`, `D_Corrupted8` achieves `78.82%` (`0` wrong, `4.13 ms/ep`) vs `B_Corrupted8`'s `72.92%` (`2` wrong, `6.05 ms/ep`).
2. **Documented Counterexamples / Remaining Failure Modes**:
   - **Sub-4ms Greedy Crossover**: At `2.0 ms` and `4.0 ms`, `Model D`'s `elem_cap = 32` completeness reserve plus strict `solved_ok()` MDL threshold costs `~0.2–0.3 ms`, trailing `Model C` by `2.02–3.82 pp`.
   - **High-Arity (`k=4, 5`) Elementary Inflation**: On `H2` (`arity=5`) and `N1` (`arity=4`), `elem_bank` grows to `O(k^2)` entries so fixed `elem_cap = 32` spends more Depth-2 budget on elementary pairs before Stage-3 `16×16` binary macros run (`H2: 46.67%` vs `C: 60.00%`). Making `elem_cap(k, B_rem)` inversely proportional to `k^2 * tau_eval / B_rem` is the principled next mathematical step.
   - **Out-of-Horizon Quartic Modulo (`(x^4 + y^3 + 7xy) % 23` in `H5`)**: `0/9` solved across `A–D` (`9/9` cleanly `<ABSTAIN>`, `0` wrong), confirming honest horizon boundaries without hallucination.
