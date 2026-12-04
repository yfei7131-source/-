# PROJECT Ω / Gen-21-R3 (A01) — STATE

- **Window / Role**: `A01` — Mathematical Mechanism & Adaptive Budget Allocation Research Lead
- **Roadmap / Workflow**: Route `V2.0` (`S00–S03`) | Multi-Agent Workflow `V3.0` (`Gen-21-R3`)
- **Branch**: `agy/v3-a01-mechanism`
- **Locked Execution Baseline (`main`)**: `ce279d2560811275d3dceede29020d95a53fccff`
- **Historical Research Archive Baseline**: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **Owned Writable Path (100% Exclusive)**: `rounds/gen21-r3/mechanism/`
- **Execution Status**: **`COMPLETE_EARLY_FALSIFICATION_STOP`**
- **Candidate `E` Verdict**: **`WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2` (NO Candidate `E` submitted to `A03`)**
- **Remote Push Status**: `PUSH_PENDING_AUTH` (WSL non-interactive git push blocked by missing remote auth; complete local commit retained on `agy/v3-a01-mechanism`)

---

## 1. Executive Summary of Verified Findings

1. **First-Principles Root-Cause Isolation of `Ω-LPM-R2` (`Model D`)** (`MATH_MECHANISM_AND_FALSIFICATIONS.md`, `data/r2_stage_and_cost_law.json`, `data/theorem4_arity_retention_and_ties.csv`, `data/theorem3_small_sample_r2_null.csv`):
   - **Empirical Cost-Scaling Law**: Novel signature registration scales linearly with modular MITM primes, $\tau_{\text{new}}(M_{\text{mod}}) \approx 3.8 + 1.15\,M_{\text{mod}}\,\mu\text{s}$ (`3.725 -> 8.414 µs`), **`9.6×–21.6×` slower** than canonical duplicates ($\tau_{\text{dup}} = 0.390\,\mu\text{s}$). Consequently, `Model D`'s `W = 38` stratified Depth-2 frontier (`4,256` ops) exceeds `2/4/8/12 ms` budgets.
   - **Defect D1 (Theorem 1 Implementation Bug)**: `rounds/gen21-r2/src/omega_lpm_r2.py:1135` retained `if solutions: break` instead of `if solved_ok(): break`, aborting `1,006–2,421` pairs/episode on `13/36` `N3`, `17/45` `B2`, and `1/45` `H2` episodes whenever a sub-MDL coincidence enters `solutions`.
   - **Defect D2 (Stale Uncompressed Costs & Tail-Appended `f_e + f_m`)**: `_stratified_frontier` inflates macro-backed expressions by `+3.0 to +6.0 bits` and appends `f_m` behind `32` elementary entries (`+41.5%` Depth-2 ops).
   - **Defect D3 (Arity-Blind `b_cap = 8` Starvation)**: Exact unary lifts admitted into `bank[:8]` is $\min(2k, \max(0, 5 - k))$, dropping to `1/8` at $k = 4$ (`N1`, `H2`) and **`0/10` at $k = 5$ (`H2`)**, while monolithic Depth-2 elementary starves Depth 3 (`0` Depth-3 solves in `H2`).
   - **Defect D4 (VOC Cost Spike, Affine Degeneracy, Positional Bias, Depth-0 Blindness, & Depth-3 Leakage)**: Uncentered `elem_bank` scan costs `0.18–0.45 ms` (causing `2 ms` timeouts inside `voc_r2_elem`); `LIB_0($0)=2*$0` causes Pearson affine-invariance false positives (Proposition 1); `checked >= 6` causes $k \ge 4$ positional variable bias (Proposition 2); Depth-0 probing misses composed unary `B5` rules; unconditional Depth-3 `d3_b` + `d3_u` leaks `1.05 ms/ep` mean (up to `2.99 ms/ep`) on `N3`, explaining GPT's independent audit drop (`22/36` vs `23/36` on a slower CPU).
   - **Theorem 3 (Small-Sample $R^2$ Multiple-Testing Ceiling)**: Exact $\text{Beta}(1/2, 2)$ null survival $S(r) = 1 - \frac{3}{2}\sqrt{r} + \frac{1}{2}r^{3/2}$ at $m = 6$ proves `77.3%–91.5%` false-positive rates at $r \ge 0.50$ (`37.1%–53.8%` at $r \ge 0.70$) for $P = 12\text{–}20$ probes (verified within `0.0062` by 20k-trial Monte Carlo).
   - **Theorem 4 (Stage-1 Tie-Breaking Fragility & Arity Collapse of Fixed `elem_cap = 32`)**: Exact bound $N_{<7.3}(k) \le 3k^2 + 3$ leaves $\max(0, 29 - 3k^2)$ slots for tied `(cost=7.3, size=3)` `(var, const)` signatures (`60.7%` at $k=2$, `4.7%` at $k=3$, **`0.0%` for $k \ge 4$**). At $k = 2$, `Model A`/`D`'s `N3`/`S3` survival relies on row-major insertion order placing `add(2, v1)` at rank `27–29`; reordering Stage 1 evicts it to rank `32–33` (`4/4` verified on `S3[1,5,9,13]`).

2. **Honest Candidate `E` Early Falsification Stop (`2 / 2` Dev Revisions Used)**:
   - Evaluated `E_init` (0 revisions, $L_\infty$ shell), `E_rev1` (Rev 1/2, $L_1$ sum-of-costs), and `E_rev2` (Rev 2/2, Phased Two-Track $L_1$) strictly on `val_seed=9001` (`15` eps) and synthetic `S1–S5` (`64` eps; `data/candidate_e_falsification_dev_results.csv`, zero blind-test tuning).
   - Although `E_rev2` lifted `S1` (`k=4,5`) from `8/12 (7.84 ms)` to `12/12 (4.34 ms)` and `S2` at `4 ms` from `6/12` to `9/12`, it **failed non-degradation on `S3` (`5/16` vs `A/D 8/16` even at `20 ms`, `2/16` vs `A 6/16` at `4 ms`), `val @ 2 ms` (`11/15` vs `D 12/15`), and `S4 @ 4 ms` (`6/12` vs `D 11/12`)**, directly exposing Theorem 4.
   - Reaching the pre-registered `2 / 2` dev revision limit without a non-degrading net gain, **`A01` withdraws Candidate `E`** and preserves all 3 falsified prototypes (`src/candidate_e_falsified_prototypes.py`), deterministic verification tests (`6/6 PASS`, `logs/test_mechanism_counterexamples.log`), and raw dev data.

---

## 2. Cross-Window Handoff Contract (`A02`, `A03`, `A06`)

| Peer Agent | Observed Local Branch Head (Read-Only Check) | Interface & Handoff Status with `A01` |
| :--- | :--- | :--- |
| **`A02` (Metering)** | `agy/v3-a02-metering` @ `eb5bf8b16d286205b0780a2752bdd71b647ca364` | Because `A01` terminates via Phase-1 early falsification stop (`NO Candidate E`), `A01` does **not** consume `A02` for Phase-2 budget self-check and holds **zero** `heavy_bench.lock` slot. No formal budget timing claims are made by `A01`. |
| **`A03` (Validation)** | `agy/v3-a03-validation` @ `b42cc3cb2c4e97e266965e1ae7229c3710daf7f6` (`WAIT_FOR_A02`) | **Handoff Directive**: `CANDIDATE_E_AVAILABLE = false` (`WITHDRAWN_FALSIFIED_IN_DEV_2_OF_2`). After `A03` completes Phase-2 independent acceptance of `A02`, `A03` executes its frozen Phase-3 blind comparison over **`A / B / C / D` only** (per `.agents/tasks/03-validation.md`: *"没有E就仅A–D"*). `A01` never read or touched `A03` blind labels. |
| **`A06` (Integration)** | `agy/v3-a06-integration` @ `ced982d99aa706cdbc30cd511463a32e2c222bfe` (`STAGE_1`) | `A01` is ready for ownership audit and RC1 integration once reviewed: 100% of changed files lie under `rounds/gen21-r3/mechanism/`, all `SHA256SUMS` pass, `6/6` deterministic unit tests pass. |

---

## 3. Gate Recommendation & Governance Boundaries (Advisory Only)

- **Inherited Verdicts Preserved Unchanged**:
  - `Ω-LPM-R2`: **`NOT FROZEN`** (`G1 PARTIAL`, `G2 PARTIAL`, `G3 PARTIAL`, `G4 FAIL` pending `A02`+`A03` independent metering closure).
  - `Ω-H`: **`H01 HOLD`** (`G1/G2/G4 PARTIAL`, `G3 PASS scoped`, `G5 HOLD`).
  - `Ω-Q`: **Paused**; no `Gen-22`, Product Agent, RTL, FPGA, PCB, or ASIC initiated.
- **Advisory Recommendation from `A01`**:
  - Keep `G2` and `G3` at **`PARTIAL`** in `Gen-21-R3` (no new algorithm `E` submitted); prioritize closing `G4` via `A02` + `A03`.
  - Only if central review (Gemini / User) authorizes a subsequent algorithmic round after `G4` closure, apply the four proven prerequisites in `MATH_MECHANISM_AND_FALSIFICATIONS.md` §4 (P1–P4) without reordering Stage-1 ties under fixed `elem_cap=32`.
