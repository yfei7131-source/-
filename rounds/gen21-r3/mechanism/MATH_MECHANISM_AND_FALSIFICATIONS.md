# PROJECT Ω / Gen-21-R3 (A01) — First-Principles Mathematical Mechanism, Cost-Expansion Bounds & Candidate E Falsifications

- **Agent / Role**: `A01` — Mathematical Mechanism & Adaptive Budget Allocation Research Lead
- **Roadmap / Workflow**: Route `V2.0` (`S00–S03`) | Multi-Agent Workflow `V3.0` (`Gen-21-R3`)
- **Locked Execution Baseline**: `ce279d2560811275d3dceede29020d95a53fccff` (Historical Research Archive: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`)
- **Predecessor Verified**: `rounds/gen21-r2/` (`27/27` `SHA256SUMS` verified OK; strictly read-only)
- **Candidate E Verdict**: **`WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2`** (early falsification stop at pre-registered `2/2` dev revision limit; **no Candidate `E` submitted to `A03`**; `A03` evaluates `A/B/C/D` on `A02`'s repaired metering)

---

## §1. Minimal Mathematical Definitions, Assumptions & Cost Model

### 1.1 Formal Setup & Explicit Assumptions
Let an episodic numeric induction task present $m \ge 4$ input-output samples $\mathcal{D} = \{(\mathbf{x}_i, y_i)\}_{i=1}^m$ with input arity $k = |\mathbf{x}_i| \ge 1$, target vector $\mathbf{y} \in \mathbb{Z}^m$, primitive constant set $\mathcal{C}_0 = \{1, 2, 3\}$ ($c_0 = 3$), and binary operator basis $\mathcal{O} = \{\text{add}, \text{mul}, \text{sub}, \text{max}, \text{xor}\}$ ($4$ commutative + $1$ non-commutative). Let $\mathcal{L} = \mathcal{L}_1 \sqcup \mathcal{L}_2$ denote eligible Wake-Sleep subroutines ($\hat{\theta}_\ell \ge 0.30$) with $L_1 = |\mathcal{L}_1|$ unary and $L_2 = |\mathcal{L}_2|$ binary macros (in R2's calibrated library: `LIB_0($0)=2*$0`, `LIB_2($0)=$0^2`, `LIB_1($0,$1)=3*$0+$1`, so $L_1 = 2, L_2 = 1$). Let $\mathcal{M}_{\text{mod}}(\mathbf{y}) = \{p \text{ prime} : \max(3, y_{\max}+1) \le p < \min(32, y_{\max}+10)\}$ if $\mathbf{y} \ge 0$ and $2 \le y_{\max} \le 30$, else $\emptyset$, with $M_{\text{mod}} = |\mathcal{M}_{\text{mod}}|$.

**Explicit Assumptions**:
- **A1 (Legal Runtime Observables Only)**: Any search allocation rule may read only $(k, m, \mathbf{X}, \mathbf{y})$, library metadata $(a_\ell, \hat{\theta}_\ell, c_\ell, \Delta\text{MDL}_\ell)$, current frontier/bank state `(elem_bank, bank)`, Stage-1 measured compute time $T_1$ and count $N_1$, and remaining effective budget $B_{\text{rem}} = \min(B_{\text{cpu,rem}}, B_{\text{wall,rem}})$. Ground-truth formulas, test labels, and task identifiers are strictly forbidden.
- **A2 (No Formal Budget Claims in Phase 1)**: Per `GATE_MATRIX.md` and `TASK_MATRIX.md`, `A02` + `A03` own formal budget/overrun metering; internal microsecond profiling below (`data/r2_stage_and_cost_law.json`) characterizes relative algorithmic scaling on WSL2 ext4 (`Intel Core 5 210H`, single-threaded) and makes zero formal compliance claims.

### 1.2 Exact Operation Counts & Time/Space Complexity
1. **Depth-0 Atoms**: $A_0(k) = k + c_0 = k + 3$.
2. **Elementary Binary Expansion over Frontier $\mathcal{F}$ of Width $W$** (with commutativity, self-op `sub/xor/max`, and `mul-by-1` pruning):
   $$N_{\text{elem}}(W) \le \frac{W(W+1)}{2} + \frac{3 W(W-1)}{2} + W(W-1) = 3 W^2 - 2 W = \Theta(W^2).$$
   In Stage 1 (`depth=1`), $N_1(k) \le 3(k+3)^2 - 2(k+3) \in \{40, 65, 96, 133, 176\}$ for $k \in \{1..5\}$, producing $|\mathcal{E}_1(k)| = \Theta(k^2)$ unique signatures in `elem_bank` (measured: `26, 49, 79, 107, 154` for $k = 1..5$; `data/theorem4_arity_retention_and_ties.csv`).
3. **Library Expansions**:
   - Unary lift over width $W_u$: $N_{\text{unary}}(L_1, W_u) = L_1 W_u = O(L_1 W_u)$ (linear).
   - Binary lift over width $W_b$: $N_{\text{binary}}(L_2, W_b) = L_2 W_b^2 = O(L_2 W_b^2)$ (quadratic).
4. **Empirical Per-Evaluation CPU Cost Law (`data/r2_stage_and_cost_law.json`)**:
   Each candidate entering `register_sig` is either a canonical duplicate (probability $1 - \rho_{\text{new}}$) or a novel/MDL-improved signature invoking `check_solution_and_mitm` (probability $\rho_{\text{new}}$):
   $$\bar{\tau}(m, M_{\text{mod}}) = \tau_{\text{op}}(m) + \rho_{\text{new}}\,\tau_{\text{new}}(m, M_{\text{mod}}) + (1 - \rho_{\text{new}})\,\tau_{\text{dup}}(m), \qquad \tau_{\text{new}}(m, M_{\text{mod}}) \approx \tau_0(m) + \tau_{\text{mod}}(m)\,M_{\text{mod}}.$$
   Measured across `182` profiled R2 episodes ($m = 6$, ext4 single-thread):
   - $\tau_{\text{dup}}$: median `0.390 µs` (mean `0.420 µs`, $n=164$).
   - $\tau_{\text{new}}(M_{\text{mod}})$: `3.725 µs` ($M_{\text{mod}}=0, n=136$), `5.400 µs` ($M_{\text{mod}}=1, n=3$), `6.287 µs` ($M_{\text{mod}}=2, n=17$), `7.103 µs` ($M_{\text{mod}}=3, n=24$), `8.414 µs` ($M_{\text{mod}}=4, n=2$) — linear slope `~1.15 µs/prime`, **`9.6×–21.6×` slower than duplicates**.
   - **Stage-1 Hardware-Agnostic Latency Estimator**: $\hat{\tau}_1 = T_1 / \max(1, N_1)$ estimates episode- and CPU-specific per-eval latency at zero extra cost, giving remaining capacity $\hat{E}_{\text{rem}} = B_{\text{rem}} / \hat{\tau}_1$.
5. **Space Complexity**: `bank` stores $O(E_{\text{new}})$ unique $m$-tuples + slotted `KNode`s; `mod_banks` adds $O(M_{\text{mod}} E_{\text{new}})$ pointers; `elem_bank` stores $O(k^2)$ Depth-0/1 signatures.

---

## §2. Exact Root Causes of `Ω-LPM-R2` (`Model D`) Degradation on `N1`, `B5`, `H2`, `2/4 ms`, and `N3`

Static code proof and runtime-observable trajectory profiling (`data/r2_stage_and_cost_law.json`, `data/theorem4_arity_retention_and_ties.csv`, `data/theorem3_small_sample_r2_null.csv`) isolate **five interacting defects** and **two fundamental statistical/combinatorial ceilings**:

### 2.1 Defect D1 — Implementation Violation of R2 Theorem 1 (`omega_lpm_r2.py:1135`)
R2 `RESEARCH.md` §3.1 proved Theorem 1 assuming loops stop only when `solved_ok()` holds ($\min_{(c,T)\in\mathcal{S}} c \le L_{\text{null}}(\mathbf{y}) - 4.5$). However, line `1135` inside `_expand_elementary_binary` retained `if solutions: break` instead of `if solved_ok(): break`. Whenever any bloated coincidental solution (`cost > L_null - 4.5`) enters `solutions`, the outer loops continue while **every remaining `(i, j)` pair immediately breaks out of `for op in BINARY_OPS` on iteration 0**, skipping `1,006–2,421` pairs/episode.
- **Measured incidence (`data/r2_stage_and_cost_law.json`)**: `13/36` episodes in `N3` (`1,113–2,421` skips), `17/45` episodes in `B2` (`16–2,293` skips), and `1/45` in `H2` (`801` skips), directly causing avoidable `ABSTAIN_LOW_MDL_GAIN` failures (verified by `test_1`).

### 2.2 Defect D2 — Stale Uncompressed `elem_bank` Costs & Tail-Appended `f_e + f_m` Bloat
`_stratified_frontier(elem_cap=32, lib_cap=6)` draws `f_e` from `elem_bank` without upgrading shared signatures (e.g. `x^2`, `2x`) to their compressed `bank[s]` representatives (`LIB_2(v0)`, `LIB_0(v0)`, `3.8` vs `6.8` bits), inflating composed AST costs by `+3.0 to +6.0 bits`. Furthermore, returning `f_e + f_m` places all `32` elementary entries ahead of all `6` macro entries (`W = 38 \implies N_{\text{elem}}(38) = 4,256` ops, **`+41.5%`** over `W = 32`), deferring `(macro, macro)` compositions to row `i >= 32` (`> 3,500` ops, unreachable under `2–12 ms`).

### 2.3 Defect D3 — Arity-Blind `b_cap = 8` Starvation (`N1`, 5-arg `H2`) & Depth-3 Starvation
In cost-sorted `bank`, Depth-0 atoms occupy slots `0 .. k+2` ($A_0 = k+3$) and unary variable lifts occupy the next $L_1 k = 2k$ slots (`cost = 3.8`). Thus fixed `b_cap = 8` admits exactly:
$$U_{\text{admitted}}(k) = \min\!\bigl(2k,\; \max(0, 8 - (k + 3))\bigr) = \min\!\bigl(2k,\; \max(0, 5 - k)\bigr)$$
unary lifts into Depth-2 binary macro arguments: `2/2` ($k=1$), `3/4` ($k=2$), `2/6` ($k=3$), **`1/8` ($k=4$, `N1`/`H2`)**, and **`0/10` ($k=5$, `H2`)** (verified by `test_2`). After `b_cap=8` misses high-arity compositions, monolithic `38 × 38` Depth-2 elementary (`mean 5.07 ms`, up to `11.3 ms` on unsolved `H2`) exhausts the `12 ms` budget before Depth 3 (`b_cap=16`) ever executes (`0` Depth-3 solves in `H2`; `d3_b = 0.016 ms`).

### 2.4 Defect D4 — VOC Cost Spike (`2 ms`), Affine Degeneracy, Positional Bias, Depth-0 Blindness (`B5`), & Depth-3 Leakage (`N3`)
1. **$O(|\mathcal{E}_1| \cdot m)$ Uncentered Scan Cost**: Scanning all `49–158` `elem_bank` signatures costs `0.18–0.45 ms` (`H2 mean = 0.412 ms`; `B1 @ 2 ms = 0.29–0.32 ms`, consuming `~50%` of remaining `2 ms` Stage-2 budget and tripping timeouts inside `voc_r2_elem`).
2. **Proposition 1 (Affine-Invariance Degeneracy)**: Because Pearson $R^2(\alpha u + \beta, y) \equiv R^2(u, y)$ ($\alpha \neq 0$), linear scaling macro `LIB_0($0) = 2*$0` guarantees $\Delta R^2(\text{LIB\_0}) \ge 0 \ge -0.12$ whenever $\arg\max_{e \in \mathcal{E}_1} R^2(e, y) \in \mathcal{E}_0$, contributing to `15/36` (`41.7%`) `lib_app=True` false positives on `N3` (`test_3`).
3. **Proposition 2 (Positional Variable Bias)**: Truncating nested `(vi, vj)` binary probes at `checked >= 6` tests only `vi in {0, 1}` for $k \ge 4$, violating variable-permutation equivariance and ignoring $v_2, v_3, v_4$ as first arguments (`test_3`).
4. **Depth-0 Blindness on Composed Unary Targets (`B5`)**: Probing $M_u(v_i)$ only on raw variables cannot detect $M_u(e)$ for $e \in \mathcal{E}_1 \setminus \mathcal{E}_0$ (e.g. $(x-y)^2$ on shifted domains), yielding $\Delta R^2 \in [-0.63, -0.37]$ and skipping the cheap `0.20 ms` linear `d2_u` pass (`B5` `lib_app=False` on `19/30` episodes).
5. **Unconditional Depth-3 Leakage on `N3`**: Even when `lib_app=False`, `Model D` unconditionally executes Depth-3 `d3_u` + `d3_b` (`16×16` binary macros), adding `mean 0.895 ms` (`d3_b`) + `0.158 ms` (`d3_u`) = **`1.053 ms/ep`** (up to `2.99 ms/ep`!) on `N3`. Combined with `15/36` Depth-2 false positives (`d2_b = 0.278 ms`, `d2_u = 0.146 ms`) and `voc = 0.128 ms`, `Model D` spends **`~1.83×–1.96×` more CPU on `N3` than `Model A`**, directly explaining why GPT's independent audit on a slower CPU observed `22/36` vs `A`'s `23/36` (`-2.78 pp > 2.5 pp`).

### 2.5 Theorem 3 — Small-Sample $R^2$ Multiple-Testing Ceiling ($m = 6$)
For $m$ samples ($df = m - 2$), a single independent null probe $U \perp \mathbf{y}$ has $R^2(U, \mathbf{y}) \sim \text{Beta}\!\left(\frac{1}{2}, \frac{m-2}{2}\right)$. At $m = 6$, the exact closed-form survival function is:
$$S(r) = \mathbb{P}(R^2 \ge r) = 1 - \frac{3}{2}\sqrt{r} + \frac{1}{2}r^{3/2}.$$
Under $P$ independent probes, $\mathbb{P}(\max_{1 \le p \le P} R^2_p \ge r) = 1 - (1 - S(r))^P$. Verified against `20,000`-trial Monte Carlo (`data/theorem3_small_sample_r2_null.csv`, max error `0.0062`; `test_4`):

| Probes $P$ | $r \ge 0.50$ (Theory / MC) | $r \ge 0.70$ (Theory / MC) | $r \ge 0.80$ (Theory / MC) |
| :---: | :---: | :---: | :---: |
| `1` | `11.61%` / `11.63%` | `3.78%` / `3.78%` | `1.61%` / `1.57%` |
| `12` | `77.26%` / `77.12%` | `37.05%` / `36.87%` | `17.73%` / `17.83%` |
| `20` | **`91.53%` / `91.41%`** | **`53.77%` / `53.15%`** | `27.76%` / `27.82%` |

**Implication**: Any correlation-based VOC gate maximizing over $P \ge 12$ probes at $m = 6$ faces an unavoidable statistical false-positive wall (`>77%` at $R^2 \ge 0.50$, `>37%` at $R^2 \ge 0.70$), proving why binary VOC thresholding alone cannot cleanly separate `N3` from `B2`/`B5`/`H2`.

### 2.6 Theorem 4 — Stage-1 Tie-Breaking Fragility & Arity Collapse of Fixed `elem_cap = 32`
At arity $k$, Stage 1 generates $A_0 = k+3$ atoms (`cost <= 2.5`) and up to $3k^2 - k$ `(var, var)` binary ops (`cost = 6.8`), totaling:
$$N_{<7.3}(k) \le (k + 3) + (3k^2 - k) = 3k^2 + 3.$$
Consequently, the maximum `(var, const)` Depth-1 signatures (`cost = 7.3, size = 3`, all identically tied!) surviving into `elem_bank[:32]` is $\max(0, 29 - 3k^2)$ (`data/theorem4_arity_retention_and_ties.csv`; `test_5`):

| Arity $k$ | $|\mathcal{E}_1(k)|$ | `Top_32` Retention | $N_{<7.3}$ | Tied `(7.3, 3)` | `(var, const)` in `Top_32` | `b_cap=8` Unary Slots |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `1` | `26` | `100.0%` | `6` | `14` | `14/14` (`100.0%`) | `2/2` |
| `2` | `49` | `65.3%` | `15` | `28` | `17/28` (`60.7%`) | `3/4` |
| `3` | `79` | `40.5%` | `30` | `43` | `2/43` (`4.7%`) | `2/6` |
| `4` | `107` | `29.9%` | `50` | `51` | **`0/51` (`0.0%`)** | `1/8` |
| `5` | `154` | `20.8%` | `78` | `70` | **`0/70` (`0.0%`)** | **`0/10`** |

**Critical Discovery**: Even at $k = 2$, `26–28` `(var, const)` expressions tie identically at `(cost = 7.3, size = 3)` for only `17` remaining slots. Because Python's `list.sort` is stable, `Model A` and `Model D`'s `N3`/`S3` survival depends on row-major Stage-1 insertion order placing `add(2, v1)` at rank `27–29` (`< 32`); changing Stage-1 pair order (inserting `sub(const, var)` early) shifts `add(2, v1)` to rank `32–33` (**permanently evicting it from `elem_bank[:32]`**, verified 4/4 on `S3[1,5,9,13]`).

---

## §3. Knowledge-Applicability & Two-Stage Marginal-Utility Boundary Conditions

Under Russell & Wefald (1991) rational metareasoning, allocating budget $\Delta E$ to operator tier $a$ ahead of elementary completeness track $\mathcal{E}$ improves anytime solve probability within remaining capacity $\hat{E}_{\text{rem}} = B_{\text{rem}} / \hat{\tau}_1$ iff its marginal hazard rate satisfies $\Delta P(a \mid \mathcal{D}) / \Delta E(a) > \Delta P(\mathcal{E} \mid \mathcal{D}) / \Delta E(\mathcal{E})$, yielding exact operational boundaries:
1. **Linear Unary Tiers (`u0`: $L_1 A_0$, `u1`: $L_1 W_u$)**: Negligible inflation $\eta_{\text{u0}} = L_1(k+3)/\hat{E}_{\text{rem}} < 0.02$ at `12 ms`; should be budget-capped as $W_u \le \lfloor \alpha_u \hat{E}_{\text{rem}} / L_1 \rfloor$ at `2–4 ms` rather than gated behind Depth-0 $R^2$.
2. **Quadratic Binary Macros (`b2`: $L_2 W_b^2$)**: Require arity-complete operand floor $W_b^{\text{arity}}(k) = \min(16, A_0 + \min(L_1, 2)k)$ to avoid $k \ge 4$ starvation, upper-bounded by $\lfloor \sqrt{\alpha_b \hat{E}_{\text{rem}} / L_2} \rfloor$, and suppressed ($W_b = 0$) at both Depth 2 and Depth 3 when non-degenerate $\Delta R^2_{\text{bin}} < \tau_-$ outside `mod_regime`.
3. **Depth-2 Elementary vs. Depth-3 Escalation**: Monolithic `W × W` completes iff $3 W^2 \le \hat{E}_{\text{rem}} \iff W \le \sqrt{\hat{E}_{\text{rem}}/3}$. For $W = 32$ (`3,008` ops) and $\bar{\tau} \in [4.5, 8.0]\,\mu\text{s}$, full completion requires `13.5–24.0 ms`, exceeding `2/4/8/12 ms`. Thus asymmetric low-cost `(Var, elem_bank[:32])` pairs ($O(k W_e)$) MUST be protected ahead of `(Depth-1, Depth-1)` tails (`13.6+` bits), while **preserving Stage-1 canonical tie-order** (Theorem 4).

---

## §4. Falsifiable Predictions & Complete Candidate `E` Falsification Record (`2 / 2` Dev Revisions Exhausted)

We evaluated a single Candidate `E` architecture across its initial implementation (`E_init`) and the maximum allowed `2 / 2` light dev revisions (`E_rev1`, `E_rev2`) strictly on the disjoint validation split (`val_seed=9001`, `15` eps) and an independently generated synthetic dev suite (`seed=202612`, `64` eps: `S1` high-arity $k=4,5$, `S2` shifted composed-unary, `S3` non-shared bitwise/max small-output, `S4` deep mod sub-MDL risk, `S5` tight-budget mix; `data/candidate_e_falsification_dev_results.csv`):

| Split / Regime (Budget) | `A` (`NoLib`) | `C` (`R1_VOI`) | `D` (`R2_Strat`) | `E_init` ($L_\infty$) | `E_rev1` ($L_1$) | `E_rev2` (2-Track $L_1$) | Falsification Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `val_seed=9001` (`2 ms`) | `11/15` | `12/15` | **`12/15`** | `11/15` | `11/15` | `11/15` | **Falsified (`-1` vs C/D)** |
| `val_seed=9001` (`12 ms`) | `12/15` | `12/15` | **`13/15` (`1.58ms`)** | `13/15` (`3.38ms`) | `13/15` (`3.56ms`) | `13/15` (`2.60ms`) | Ties acc, slower CPU |
| `S1_HighArity_4_5` (`12 ms`) | `4/12` | **`12/12` (`3.42ms`)** | `8/12` (`7.84ms`) | `12/12` (`4.97ms`) | `12/12` (`4.81ms`) | **`12/12` (`4.34ms`)** | **Confirmed gain (`+4/12` vs D)** |
| `S2_ShiftedUnary` (`4 ms`) | `0/12` | `8/12` (`2.05ms`) | `6/12` (`2.49ms`) | **`9/12` (`1.79ms`)** | **`9/12` (`1.79ms`)** | **`9/12` (`1.84ms`)** | **Confirmed gain (`+3/12` vs D)** |
| `S2_ShiftedUnary` (`12 ms`) | `8/12` | **`12/12` (`3.09ms`)** | **`12/12` (`4.44ms`)** | `9/12` (`3.74ms`) | `9/12` (`3.73ms`) | `9/12` (`3.79ms`) | **Falsified (`-3/12` vs D)** |
| `S3_NonShared` (`6 ms`) | **`8/16` (`2.89ms`)** | `0/16` | **`8/16` (`4.47ms`)** | `0/16` (`5.81ms`) | `0/16` (`5.73ms`) | `2/16` (`5.44ms`) | **FALSIFIED (`-6/16` vs A/D)** |
| `S3_NonShared` (`12 ms`) | **`8/16` (`3.60ms`)** | `0/16` | **`8/16` (`5.86ms`)** | `0/16` (`11.49ms`) | `5/16` (`10.10ms`) | `5/16` (`9.41ms`) | **FALSIFIED (`-3/16` vs A/D)** |
| `S3_NonShared` (`20 ms`) | **`8/16` (`4.07ms`)** | `0/16` | **`8/16` (`6.35ms`)** | `4/16` (`17.89ms`) | `5/16` (`15.83ms`) | `5/16` (`15.16ms`) | **FALSIFIED (Thm. 4 eviction!)** |
| `S4_DeepMod` (`4 ms`) | `0/12` | `4/12` | **`11/12` (`2.15ms`)** | `8/12` (`2.88ms`) | `3/12` (`3.96ms`) | `6/12` (`2.77ms`) | **Falsified (`-5/12` vs D)** |

### Preserved Root Causes of Candidate `E` Falsification
1. **`E_init` ($L_\infty$ Shell Falsification)**: Bimodal frontier costs (`Atom=2.0` vs `Depth-1=7.3`) caused $L_\infty$ minimax shell (`max(s, r)`) to evaluate symmetric `(Depth-1, Depth-1)` pairs (`13.6` bits) ahead of asymmetric `(Atom, Depth-1)` pairs (`9.3` bits), collapsing `S3` to `0/16` at `12 ms`.
2. **`E_rev1` (Multiple-Testing + Ordering Falsification)**: Switching to exact $L_1$ (`c_i + c_j`) rescued `S1` (`12/12`), but including `top_q_elem` in `u_delta` triggered Theorem 3 multiple-testing false positives (`S3[5,9]` entered `STRONG_LIB`, inflating evals `213 -> 874+`).
3. **`E_rev2` (Theorem 4 Discovery & Hard Stop)**: Even after capping probes and protecting `E-Fast` (`Var × elem_bank[:32]`), `E_rev2` still scored `5/16` on `S3` at `20 ms`, `9/12` on `S2` at `12 ms`, and `6/12` on `S4` at `4 ms`. Post-mortem proved **Theorem 4**: switching Stage 1 from row-major to $L_1$ evicted `add(2, v1)` from `elem_bank[:32]` on `S3[1,5,13]` (`rank 28–29 -> 32–33`), while `S2`/`S4` degradation stemmed from Stage-1 tie shifts and extra `L1` pair sorting overhead at `2–4 ms`.

**Hard Stop Decision**: Having reached `2 / 2` dev tuning revisions without a non-degrading net gain, **`A01` formally withdraws Candidate `E` (`WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2`)** rather than exceeding the preregistered tuning cap or risking blind-set regression.

### Actionable Falsifiable Predictions for Future Approved Rounds (Post-R3)
Any future adaptive allocator targeting `Ω-LPM-R2` must jointly satisfy four verifiable prerequisites:
1. **P1 (Keep Stage-1 Canonical Tie Order or Eliminate Fixed `elem_cap=32` Truncation)**: Never reorder Stage-1 pair insertion while retaining a fixed `elem_cap = 32` tie-cutoff; instead stratify `elem_bank` by cost class (`Atoms`, `(var, var)`, `(var, const)`).
2. **P2 (Fix Line-1135 `if solutions:` -> `if solved_ok():`)**: Eliminates `1,006–2,421` skipped pairs/episode on `13/36` `N3` and `17/45` `B2` episodes without altering Stage-1 tie order.
3. **P3 (Suppress Depth-3 `d3_b` Under `lib_app=False` + Fast Pre-Centered VOC)**: Directly cuts `N3` CPU overhead by `~1.05 ms/ep` (`d3_b + d3_u`) and `2 ms` VOC timeout risk (`0.32 -> 0.04 ms`).
4. **P4 (Arity-Scaled `b_cap(k) = min(16, k+3+2k)` Only When Budget Allows)**: Eliminates `k=4, 5` unary-lift starvation (`0/10` at $k=5$) while keeping `W_e` unbloated.

---

## §5. Prior-Art Attribution & Governance Boundaries

- **Classical Foundations (No Novel Breakthrough Claimed)**:
  - Rational metareasoning & Value of Computation: Horvitz (1987, 2001); Russell & Wefald (1991).
  - Anytime algorithm monitoring & budget allocation: Zilberstein (1996); Hansen & Zilberstein (2001).
  - Bottom-up observational-equivalence & cost-ordered program synthesis: Udupa et al. (2013, *TRANSIT*); Albarghouthi et al. (2013, *Escher*); Barke et al. (2020, *Probe*).
  - Algorithm portfolios & interleaved dovetailing: Luby et al. (1993); Gomes & Selman (2001).
  - Exact null distribution of sample $R^2$ & multiple-testing inflation: Fisher (1924).
- **Non-Claim Boundary**: This study makes **zero** claim of a new universal intelligence mechanism, mathematical breakthrough, or superiority over Transformers. `Ω-LPM-R2` remains **`NOT FROZEN`** (`G1–G3 PARTIAL`, `G4 FAIL` pending `A02`+`A03`; `Ω-H H01 HOLD`; `Ω-Q` paused; no `Gen-22` / Product Agent / RTL / FPGA / ASIC started).
