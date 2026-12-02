# PROJECT Ω-Q / P00-05-R2 — Mathematical Proofs, Counterexamples & Falsifications

Epistemic labels strictly enforced: **[PROVED]**, **[FALSIFIED]**, **[KNOWN]**, **[EMPIRICAL]**.

---

## 1. Theorem 1: DKW CDF-vs-PMF 4× Sample Complexity Correction [PROVED & VERIFIED]
Let $X_1, \dots, X_N \stackrel{\text{i.i.d.}}{\sim} p$ on discrete alphabet $\{0, \dots, V-1\}$ with CDF $F(k) = \sum_{j \le k} p_j$ and empirical CDF $\hat{F}_N(k)$.
- **DKW Inequality [KNOWN]**: $\Pr\!\left(\sup_k |\hat{F}_N(k) - F(k)| > \epsilon_{\text{CDF}}\right) \le 2 e^{-2 N \epsilon_{\text{CDF}}^2}$, giving $N_{\text{DKW-CDF}} = \lceil \frac{1}{2\epsilon^2} \ln\frac{2}{\delta} \rceil = 2{,}649{,}159$ at $\epsilon=10^{-3}, \delta=0.01$.
- **PMF Reduction [PROVED]**: Since $p_k = F(k) - F(k-1)$, by the triangle inequality:
  $$\max_k |\hat{p}_k - p_k| = \max_k |(\hat{F}_N(k) - F(k)) - (\hat{F}_N(k-1) - F(k-1))| \le 2 \sup_k |\hat{F}_N(k) - F(k)|.$$
  This factor of $2$ is tight whenever adjacent CDF errors have opposite signs (empirically hit `2.000x` in our 4000-trial Monte Carlo check). Therefore, guaranteeing $\max_k |\hat{p}_k - p_k| \le \epsilon$ via DKW requires $\epsilon_{\text{CDF}} = \epsilon / 2$, multiplying required shots by **$4\times$**:
  $$N_{\text{DKW-PMF}}(\epsilon, \delta) = \left\lceil \frac{2}{\epsilon^2}\ln\frac{2}{\delta} \right\rceil = 10{,}596{,}635.$$
- **Consequence [FALSIFIED R1 CLAIM]**: At $V = 256$, true DKW-PMF (`10,596,635`) is **strictly looser** than Hoeffding + Union (`5,421,748`), Bernstein Uniform (`91,613`), and far above the Le Cam minimax lower bound (`807,232` via $\frac{1}{4\epsilon^2}\ln\frac{1}{4\delta(1-\delta)}$).

---

## 2. Theorem 2: Exact vs Approximate BHMT Quantum Counting & Surface-Code QEC Reality [PROVED / KNOWN]
For a Boolean formula $F$ over $N = 2^n$ assignments with $M = \#F$ solutions:
- **Exact Counting (BHMT 2002, Theorem 13) [KNOWN]**: Query complexity is $\Theta(\sqrt{(M+1)(N-M+1)})$. At $M = N/2$, this degenerates to $\Theta(N)$ — **zero quadratic speedup**.
- **Approximate $(1\pm\epsilon)$ Counting (BHMT 2002, Theorem 15) [KNOWN]**: $\Theta(\frac{1}{\epsilon}\sqrt{N/M})$.
- **End-to-End FTQC Surface-Code Cost [EMPIRICAL / MODEL]** (`p_phys = 1e-3`, $t_{\text{cycle}} = 1\,\mu\text{s}$, $1.5\times$ routing, 4 magic-state factories):
  - On real Gen-15 `Random3SAT_20v_Hard` ($n=20, m=85, M=12$): CPU DPLL takes **`24.86 ms`**, whereas FTQC requires `d=25`, 2-level factories (`0.95M` physical qubits), and **`1,741,589.9 ms`** (~29 min, **~70,000× slower than CPU**).
  - On `WorstCase_DenseHalf_20v` ($M=N/2$): Exact BHMT takes `2.87e8 ms` (~3.3 days) while 5%-approx drops to `5,078 ms` (still `204×` slower than CPU).

---

## 3. Theorem 3: Real-vs-Complex Born-MPS De-Quantization Bound [PROVED & VERIFIED]
**Theorem**: Let $\psi_{\mathbb{C}}(x) = v_L^\top A^{x_1} \cdots A^{x_L} v_R$ be any complex Matrix Product State with bond dimension $\chi_{\mathbb{C}}$ and Born probability $p(x) = |\psi_{\mathbb{C}}(x)|^2 / Z$. Define the real block embedding $\Phi(M) = \begin{pmatrix} \text{Re}(M) & -\text{Im}(M) \\ \text{Im}(M) & \text{Re}(M) \end{pmatrix} \in \mathbb{R}^{2\chi_{\mathbb{C}} \times 2\chi_{\mathbb{C}}}$. Since $\Phi$ is an exact ring homomorphism ($\Phi(M_1 M_2) = \Phi(M_1)\Phi(M_2)$), the real Born-MPS of bond dimension $\chi_{\mathbb{R}} = 2\chi_{\mathbb{C}}$ computes $\text{Re}(\psi_{\mathbb{C}}(x))$ and $\text{Im}(\psi_{\mathbb{C}}(x))$ exactly, yielding:
$$p_{\mathbb{R}}(x) = \frac{1}{Z}\big(\text{Re}(\psi_{\mathbb{C}}(x))^2 + \text{Im}(\psi_{\mathbb{C}}(x))^2\big) \equiv p(x).$$
- **Verification**: Numerically verified on $L=8$ cyclic phase-interference MPS ($\chi_{\mathbb{C}}=2 \to \chi_{\mathbb{R}}=4$): **$\text{TVD} = 2.951 \times 10^{-17}$** (machine precision), whereas equal-rank Non-Negative NMF (`rank=4`) incurs `TVD = 0.007298`.
- **Falsification on Real Gen-15 Data**: On real Gen-15 `Python_Code` (2000 B test), `RealBornMPS(chi=16)` achieves **`4.3019 BPC`**, strictly worse than `Strong_PPMD` (`2.9799 BPC`) and `Gen15_OmegaUQM` (`2.6567 BPC`). Complex quantum phases provide **zero exponential advantage** over real Born-MPS and **no net gain** on natural code/byte compression.

---

## 4. Theorem 4: Equal-Capacity Q-MMW vs Classical Spectrahedron Learners [PROVED & FALSIFIED]
Comparing `Q_MMW_Complex` (Hermitian $\rho_t \in \mathbb{C}^{d \times d}$) against equal-capacity full-matrix classical baselines (`Real_Symmetric_MMW` and `Classical_PGD_Spectrahedron`, $d=8, T=250$, 5 seeds):
1. **Real Orthogonal Concept Drift ($SO(d)$) [FALSIFIED]**: When all loss matrices $L_t \in \mathbb{R}^{d \times d}$ are real symmetric, $\exp(-\eta \sum_\tau L_\tau)$ stays strictly inside the real symmetric subspace. Hence `Real_Symmetric_MMW` (`regret = 14.1194`, `11.23 ms`) matches `Q_MMW_Complex` (`regret = 14.1194`, `11.56 ms`) identically — **zero quantum/complex incremental value**.
2. **Dynamic Tracking Falsification [FALSIFIED]**: On slowly drifting targets, `Classical_PGD_Spectrahedron` (constant step-size forgetting) achieves **negative static regret** (`-117.5642` on $SO(d)$, `-20.2777` on $SU(d)$), decisively outperforming static-accumulator `Q_MMW_Complex` (`14.12` / `15.44`). R1's Q-MMW win was an artifact of comparing a $d^2$-parameter matrix learner only against a $d$-parameter diagonal Hedge baseline.
3. **Exact Algebraic Boundary for Complex Coherence [PROVED]**: Only when loss observables contain genuine non-commuting imaginary off-diagonal coherence ($SU(d)$ Pauli drift) does `Q_MMW_Complex` (`15.4378`) beat `Real_Symmetric_MMW` (`26.9258`). Real Gen-15 byte/CNF workloads live purely in commuting classical probability / real-integer spaces and do NOT inhabit this regime.

---

## 5. Theorem 5: Streaming QRAM Loading Bottleneck vs Classical $O(1)$ Quotient [FALSIFIED]
For Gen-15 `OmegaUQM` with streaming window $W = 512$, loading or updating the sliding window into amplitude/QRAM memory costs $\Omega(W) = \Omega(512)$ gates per byte step plus $\lceil \frac{\pi}{4}\sqrt{512} \rceil = 18$ Grover oracle iterations, whereas classical `OmegaUQM` performs **3 exact $O(1)$ hash lookups** (`L=4,3,2`). Quantum window interference is **strictly dominated** on streaming AI workloads.
