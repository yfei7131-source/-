# PROJECT Ω-Q / P00-05-R1 — Counterexamples, Falsifications & Retained Failures

In accordance with PROJECT Ω scientific discipline, **all counterexamples, falsified hypotheses, and failure regimes are preserved transparently**.

## 1. Mathematical Counterexamples Closing Audit Blockers

### Counterexample 1A & 1B (Refuting Blocker 1: Observable Sufficiency $\neq$ Petz Recovery)
- **1A (1-qubit $Z$-dephasing)**: $\mathcal{N}(\rho) = \operatorname{diag}(\rho)$, $U = I$, $O = Z$, $\rho = |+\rangle\langle +|$, $\sigma = \frac{3}{4}|+\rangle\langle +| + \frac{1}{4}|-\rangle\langle -|$.
  - Observable error across 50 random states: `0.0` (exact observable sufficiency).
  - Relative entropy drops from $D(\rho\|\sigma) = \ln(4/3) = 0.287682$ to $D(\mathcal{N}(\rho)\|\mathcal{N}(\sigma)) = 0.0$.
  - Exact Petz recovery map fails with trace distance `0.250000` (analytical `1/4`).
- **1B (2-qubit partial trace $\operatorname{Tr}_B$)**: $\mathcal{N} = \operatorname{Tr}_B$, $O = Z_A \otimes I_B$, $\rho_{AB} = |\Phi^+\rangle\langle\Phi^+|$, $\sigma_{AB} = \frac{1}{2}\rho_{AB} + \frac{1}{8}I_4$.
  - Observable error: `0.0`.
  - Relative entropy drops from $\ln(8/5) = 0.470004$ to `0.0`; Petz recovery trace distance is `0.375000` (analytical `3/8`).

### Counterexample 2A (Refuting Blocker 2: Quadrature SVD Error Accumulation Fails)
- **Setup**: 2-qubit system starting in $|00\rangle$, $m = 10$ repeated entangling rotations $U_{\text{step}}$ ($\varepsilon = 0.05$) interleaved with rank-1 Schmidt truncation.
- **Measured Result (`data/r1_proof_checks.json`)**:
  - True $L_2$ state error: `0.491881`
  - False quadrature bound $\sqrt{\sum \delta_t^2}$: `0.157163` (**violated by `3.13x`**, approaching $\sqrt{10} \approx 3.162\times$!)
  - Proven linear cumulative bound $\sum \delta_t$: `0.496990` (**holds tightly**)
  - Observable error on $O = |00\rangle\langle 11| + |11\rangle\langle 00|$: `0.841471`, violating $2\sqrt{\sum\delta_t^2} = 0.314326$ by **`2.68x`**, while holding under the proven linear bound `0.987804`.
- **Random Circuit Stress Test**: Across 100 random 6-qubit multi-step circuits, **45/100 violated the quadrature bound**, while **0/100 violated the proven linear cumulative bound** (both unnormalized and renormalized).

### Counterexample 5A (Refuting Blocker 5: Hoeffding Is NOT a Necessary Lower Bound)
- At $K = 256, \varepsilon = 0.02, \delta = 0.05$, Hoeffding + Union prescribes $N = 11,543$ shots.
- Monte Carlo simulation over 400 trials on uniform(256) at only **10% of Hoeffding** ($N = 1,154$ shots) achieved empirical failure rate **`0.0000` ($\le 0.05$)**, directly refuting Hoeffding as a necessary lower bound.
- At $\Omega$-LM parameters ($K=256, \varepsilon=10^{-3}, \delta=0.01$), the rigorous Le Cam / Bretagnolle–Huber minimax necessary lower bound is `402,357` shots/token (`13.47x` below Hoeffding's `5,421,748`).

---

## 2. Retained OBD-R1 Failure & Non-Optimal Regimes (`data/baselines_r1.csv`)

1. **Clifford Circuits — Crushed by $O(n^2)$ Stabilizer Tableau (`clifford_tableau`)**:
   - `clifford_1cut (n=18)`: `obd_r1 = 23.82 ms` vs `clifford_tableau = 0.198 ms` (**OBD is `120x` SLOWER**).
   - `clifford_volume_cut (n=18)`: `obd_r1 = 48.03 ms` vs `clifford_tableau = 0.275 ms` (**OBD is `175x` SLOWER**).
   - `clifford_volume_cut (n=14)`: `obd_r1` triggered `REFUSED_FULL_COST_GATE` (`7.09 ms`), while `clifford_tableau` solved it exactly in `0.247 ms`.
2. **1D Local Non-Clifford Circuits — Outperformed by 1D MPS (`tn_mps_r1`)**:
   - `nonclifford_1cut (n=14, 16)`: `obd_r1 = 59.09 ms / 85.37 ms` vs `tn_mps_r1 = 0.966 ms / 1.14 ms` (**OBD is `61x–75x` SLOWER** because 1D MPS factorizes every local bond instead of holding $2^{n/2}$ dense subsystem vectors).
   - `obd_r1` is only competitive against `dense_sv` on circuits with **dense internal entanglement inside blocks A & B** and **low cut rank between A & B** at $n \ge 16$ (`n=18 nonclifford_1cut`: `48.58 ms` vs `dense_sv 512.36 ms`, `10.5x` speedup; isolated subprocess `67.46 ms` vs `455.13 ms`, `6.75x`).
3. **Small-$n$ Overhead (`n=10..14`)**:
   - `nonclifford_1cut (n=10)`: `obd_r1 = 25.48 ms` vs `dense_sv = 2.98 ms` (**`8.5x` slower** due to planning/dispatch overhead).
   - `nonclifford_2cut (n=14)`: `obd_r1 = 23.76 ms` vs `dense_sv = 6.43 ms` (**`3.7x` slower**).
4. **High-Entanglement Random Non-Clifford (`dense_random_nonclifford`, `n=12`)**:
   - `obd_r1` refused via `REFUSED_FULL_COST_GATE` (`3.17 ms` planning overhead).

---

## 3. Falsified Hypotheses in First-Principles AI ↔ Quantum Research (`data/first_principles_ai_quantum.json`)

1. **Thread A — Exponential Complex-vs-Signed Advantage FALSIFIED**:
   - While Born-rule ($\chi_{\mathbb{C}} = 2$) beats nonnegative NMF/HMMs, signed real factorization achieves exact rank `3` on $M_{ij} = \cos^2(\pi(i-j)/N)$ for all $N \in \{4, 8, 12, 16\}$ (Theorem A.1 bounds complex advantage over signed real by $\le 2\times$).
2. **Thread B — Quantum Phase Interference Gain on Disjoint Unseen-Symbol Memory FALSIFIED**:
   - On unseen-symbol pointer-copy tasks (T1–T4), Classical Local-Entropy Bayesian Gating already achieves `100%` accuracy and `0.0001–0.0010 bpc`.
   - Adding non-commutative quantum phase interference (`Quantum_Interference_KrausGate`) produces **0% accuracy improvement** and slightly **worse** BPC on T1 (`0.0012` vs `0.0010`) and T4 (`0.0009` vs `0.0007`), because disjoint supports yield negligible cross-term $\sqrt{p_{\text{lit}} p_{\text{ptr}}} \approx 0$.
3. **Thread C — Physical QPU Hardware Necessity for Quantum Mirror Descent (Q-MMW) FALSIFIED**:
   - Although Q-MMW beats Diagonal Hedge by `7.57x` regret (`25.35` vs `191.95`) under rotated non-commuting concept drift, pure CPU NumPy executes Q-MMW in `0.027 ms/step` ($d=8$) to `3.19 ms/step` ($d=64$). Physical QPU execution with QITE + tomography readout would be $> 10^6\times$ slower.
4. **External & Upstream Blockers (Preserved Without Fabrication)**:
   - External third-party libraries (`qiskit-aer`, `quimb`, `cotengra`, `opt_einsum`) are unavailable in the offline sandbox; zero claims are made against them.
   - `rounds/gen15/` is unarchived on GitHub `main` at baseline commit `b868600643624dc64962a879c36a924829bdb375`; Gen-15 original workloads could not be executed.
