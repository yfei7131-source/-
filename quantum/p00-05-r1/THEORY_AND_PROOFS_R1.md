# PROJECT Ω-Q / P00-05-R1 — Mathematical Theorems & Proofs

All numerical claims below are verified in `src/verify_r1_proofs.py` (`data/r1_proof_checks.json`) and `src/first_principles_ai_quantum.py` (`data/first_principles_ai_quantum.json`).

---

## §1. Blocker 1: Exact Characterization of Task-Observable Sufficiency vs. Petz State Sufficiency

### Theorem 1.1 (Task-Observable Sufficiency vs. Petz Recovery)
Let $\mathcal{H}, \mathcal{H}'$ be finite-dimensional Hilbert spaces, $\mathcal{N}: \mathcal{L}(\mathcal{H}) \to \mathcal{L}(\mathcal{H}')$ a CPTP channel with Hilbert-Schmidt adjoint (Heisenberg map) $\mathcal{N}^*: \mathcal{L}(\mathcal{H}') \to \mathcal{L}(\mathcal{H})$, $U \in \mathrm{U}(\mathcal{H})$ a unitary evolution, $\mathcal{S} \subseteq \mathcal{D}(\mathcal{H})$ a state family, and $\mathcal{A}_{\text{task}} \subseteq \mathcal{L}_{\text{sa}}(\mathcal{H})$ a subspace of Hermitian task observables.

1. **Universal Task-Observable Sufficiency**: There exists a linear readout map $\Phi: \mathcal{A}_{\text{task}} \to \mathcal{L}_{\text{sa}}(\mathcal{H}')$ satisfying
   $$\operatorname{Tr}\!\big(\mathcal{N}(\rho)\,\Phi(O)\big) = \operatorname{Tr}\!\big(\rho\, U^\dagger O U\big) \quad \forall \rho \in \mathcal{D}(\mathcal{H}),\ \forall O \in \mathcal{A}_{\text{task}}$$
   **if and only if**
   $$U^\dagger \mathcal{A}_{\text{task}} U \subseteq \operatorname{ran}(\mathcal{N}^*).$$
2. **State-Family-Restricted Sufficiency**: For a restricted state family $\mathcal{S}$, linear readout exactness on $\mathcal{S}$ holds **if and only if**
   $$\ker(\mathcal{N}) \cap \operatorname{span}(\mathcal{S} - \mathcal{S}) \subseteq \big(U^\dagger \mathcal{A}_{\text{task}} U\big)^\perp.$$
3. **Strict Separation from Petz State Sufficiency**: By Petz's Theorem (1986, 1988), $D(\rho\|\sigma) = D(\mathcal{N}(\rho)\|\mathcal{N}(\sigma))$ for all $\rho,\sigma \in \mathcal{S}$ (with $\operatorname{supp}(\rho) \subseteq \operatorname{supp}(\sigma)$) holds **if and only if** there exists a universal CPTP recovery map $\mathcal{R}$ such that $(\mathcal{R} \circ \mathcal{N})(\rho) = \rho$ for all $\rho \in \mathcal{S}$.
   - **Petz Sufficiency $\implies$ Task-Observable Sufficiency** (take $\Phi(O) = \mathcal{R}^*(U^\dagger O U)$).
   - **Converse is FALSE in general**: Task-observable sufficiency does **not** imply $D(\rho\|\sigma) = D(\mathcal{N}(\rho)\|\mathcal{N}(\sigma))$ or existence of Petz recovery. Equivalence holds **only when** $U^\dagger \mathcal{A}_{\text{task}} U$ is tomographically complete on $\operatorname{span}(\mathcal{S})$.

**Proof.**
(1) By duality $\operatorname{Tr}(\mathcal{N}(\rho) X) = \operatorname{Tr}(\rho\,\mathcal{N}^*(X))$ and the fact that $\mathcal{D}(\mathcal{H})$ spans $\mathcal{L}(\mathcal{H})$, $\operatorname{Tr}(\mathcal{N}(\rho)\Phi(O)) = \operatorname{Tr}(\rho U^\dagger O U)$ for all $\rho \in \mathcal{D}(\mathcal{H})$ iff $\mathcal{N}^*(\Phi(O)) = U^\dagger O U$, i.e., $U^\dagger O U \in \operatorname{ran}(\mathcal{N}^*)$.
(2) On $\mathcal{S}$, $\mathcal{N}(\rho) = \mathcal{N}(\rho')$ must imply $\operatorname{Tr}((\rho - \rho') U^\dagger O U) = 0$ for all $O \in \mathcal{A}_{\text{task}}$, which is $\ker(\mathcal{N}) \cap \operatorname{span}(\mathcal{S}-\mathcal{S}) \subseteq (U^\dagger \mathcal{A}_{\text{task}} U)^\perp$; conversely, this condition guarantees the linear functional $\mathcal{N}(\rho) \mapsto \operatorname{Tr}(\rho U^\dagger O U)$ is well-defined on $\mathcal{N}(\operatorname{span}(\mathcal{S}))$ and extends linearly to $\mathcal{L}(\mathcal{H}')$.
(3) If $\mathcal{R}\circ\mathcal{N}|_{\mathcal{S}} = \operatorname{id}_{\mathcal{S}}$, then $\operatorname{Tr}(\mathcal{N}(\rho)\mathcal{R}^*(U^\dagger O U)) = \operatorname{Tr}(\mathcal{R}(\mathcal{N}(\rho)) U^\dagger O U) = \operatorname{Tr}(\rho U^\dagger O U)$ for every $O$. For the strict separation, see Counterexamples 1A ($Z$-dephasing: observable error `0.0`, $\Delta D = \ln(4/3) \approx 0.2877$, Petz trace distance `0.25`) and 1B (partial trace $\operatorname{Tr}_B$: observable error `0.0`, $\Delta D = \ln(8/5) \approx 0.4700$, Petz trace distance `0.375`) in `COUNTEREXAMPLES_AND_FALSIFICATION.md`. $\square$

---

## §2. Blocker 2: Cumulative Multi-Step SVD Truncation Error Bound

### Theorem 2.1 (Exact Linear Cumulative Multi-Step SVD Error Bound)
Let $|\Psi^{(0)}\rangle \in \mathcal{H}_A \otimes \mathcal{H}_B$ be a unit vector ($\||\Psi^{(0)}\rangle\|_2 = 1$). Consider a sequence of $m$ unitary blocks $U_1, \dots, U_m$ interleaved with rank-$k_t$ Schmidt truncations $\Pi_t$ (without intermediate renormalization):
$$|\Psi^{(t)}\rangle = U_t |\Psi^{(t-1)}\rangle, \qquad |\tilde{\Psi}^{(t)}\rangle = \Pi_t U_t |\tilde{\Psi}^{(t-1)}\rangle, \qquad |\tilde{\Psi}^{(0)}\rangle = |\Psi^{(0)}\rangle.$$
Let $\delta_t := \|(I - \Pi_t) U_t |\tilde{\Psi}^{(t-1)}\rangle\|_2 = \sqrt{\sum_{i > k_t} \sigma_{t,i}^2}$ be the $L_2$ norm of the singular values discarded at step $t$, and define $\Delta_{\text{cum}} := \sum_{t=1}^m \delta_t$. Then:

1. **Exact Norm Identity**:
   $$\||\tilde{\Psi}^{(m)}\rangle\|_2^2 = 1 - \sum_{t=1}^m \delta_t^2.$$
2. **State $L_2$ Error Bound (Linear, NOT Quadrature)**:
   $$\||\Psi^{(m)}\rangle - |\tilde{\Psi}^{(m)}\rangle\|_2 \le \sum_{t=1}^m \delta_t = \Delta_{\text{cum}} \le \sqrt{m \sum_{t=1}^m \delta_t^2}.$$
   Moreover, quadrature accumulation $\sqrt{\sum_{t=1}^m \delta_t^2}$ is **FALSE** in general (violated up to a factor $\sqrt{m}$ by coherent truncation alignment; see Counterexample 2A where $m=10$ yields violation factor `3.13x`).
3. **Unnormalized Observable Error Bound**: For any Hermitian observable $O$,
   $$\Big|\langle \Psi^{(m)} | O | \Psi^{(m)} \rangle - \langle \tilde{\Psi}^{(m)} | O | \tilde{\Psi}^{(m)} \rangle\Big| \le \|O\|_\infty \left(1 + \sqrt{1 - \sum_{t=1}^m \delta_t^2}\right) \sum_{t=1}^m \delta_t \le 2 \|O\|_\infty \sum_{t=1}^m \delta_t.$$
4. **Renormalized Observable Error Bound**: If $\Delta_{\text{cum}} < 1$ and $|\hat{\Psi}^{(m)}\rangle := |\tilde{\Psi}^{(m)}\rangle / \||\tilde{\Psi}^{(m)}\rangle\|_2$, then $\||\Psi^{(m)}\rangle - |\hat{\Psi}^{(m)}\rangle\|_2 \le 2 \Delta_{\text{cum}}$ and
   $$\Big|\langle \Psi^{(m)} | O | \Psi^{(m)} \rangle - \langle \hat{\Psi}^{(m)} | O | \hat{\Psi}^{(m)} \rangle\Big| \le 4 \|O\|_\infty \sum_{t=1}^m \delta_t.$$

**Proof.**
(1) Since $U_t$ is unitary and $\Pi_t$ is an orthogonal projection onto the retained Schmidt subspace, $\||\tilde{\Psi}^{(t)}\rangle\|_2^2 = \|U_t |\tilde{\Psi}^{(t-1)}\rangle\|_2^2 - \|(I-\Pi_t) U_t |\tilde{\Psi}^{(t-1)}\rangle\|_2^2 = \||\tilde{\Psi}^{(t-1)}\rangle\|_2^2 - \delta_t^2$. Summing from $t=1$ to $m$ gives (1).
(2) Let $|e^{(t)}\rangle := |\Psi^{(t)}\rangle - |\tilde{\Psi}^{(t)}\rangle$. Then
$$|e^{(t)}\rangle = U_t |\Psi^{(t-1)}\rangle - \Pi_t U_t |\tilde{\Psi}^{(t-1)}\rangle = U_t |e^{(t-1)}\rangle + (I - \Pi_t) U_t |\tilde{\Psi}^{(t-1)}\rangle.$$
Taking $L_2$ norms and using unitarity $\|U_t |e^{(t-1)}\rangle\|_2 = \||e^{(t-1)}\rangle\|_2$ and the triangle inequality:
$$\||e^{(t)}\rangle\|_2 \le \||e^{(t-1)}\rangle\|_2 + \delta_t.$$
Induction from $|e^{(0)}\rangle = 0$ yields $\||e^{(m)}\rangle\|_2 \le \sum_{t=1}^m \delta_t$.
(3) Write $\langle \Psi|O|\Psi\rangle - \langle \tilde{\Psi}|O|\tilde{\Psi}\rangle = \langle e^{(m)}|O|\Psi^{(m)}\rangle + \langle \tilde{\Psi}^{(m)}|O|e^{(m)}\rangle$. Applying Cauchy-Schwarz, $\|O\|_2 = \|O\|_\infty$, $\||\Psi^{(m)}\rangle\|_2 = 1$, and (1)–(2) gives (3).
(4) Since $\||\tilde{\Psi}^{(m)}\rangle\|_2 \le 1$, by triangle inequality:
$$\||\Psi^{(m)}\rangle - |\hat{\Psi}^{(m)}\rangle\|_2 \le \||\Psi^{(m)}\rangle - |\tilde{\Psi}^{(m)}\rangle\|_2 + \||\tilde{\Psi}^{(m)}\rangle - |\hat{\Psi}^{(m)}\rangle\|_2 = \||e^{(m)}\rangle\|_2 + \big(1 - \||\tilde{\Psi}^{(m)}\rangle\|_2\big).$$
Because $1 - \||\tilde{\Psi}^{(m)}\rangle\|_2 = \||\Psi^{(m)}\rangle\|_2 - \||\tilde{\Psi}^{(m)}\rangle\|_2 \le \||\Psi^{(m)}\rangle - |\tilde{\Psi}^{(m)}\rangle\|_2 \le \Delta_{\text{cum}}$, we obtain $\||\Psi^{(m)}\rangle - |\hat{\Psi}^{(m)}\rangle\|_2 \le 2\Delta_{\text{cum}}$, and applying Cauchy-Schwarz with unit vectors $|\Psi^{(m)}\rangle, |\hat{\Psi}^{(m)}\rangle$ gives $|\langle\Psi|O|\Psi\rangle - \langle\hat{\Psi}|O|\hat{\Psi}\rangle| \le 2\|O\|_\infty \cdot 2\Delta_{\text{cum}} = 4\|O\|_\infty \Delta_{\text{cum}}$. $\square$

---

## §3. Blocker 3: Complete End-to-End OBD Complexity Model

### Theorem 3.1 (Complete OBD-R1 Time and Space Complexity)
For an $n$-qubit circuit with $|G|$ gates, bipartition $(A, B)$ with $|A|=n_A, |B|=n_B$, $m$ cross-cut gates, peak pre-compression branch rank $r_{\text{peak}}$, peak compressed rank $\chi_{\text{peak}}$, final rank $\chi_{\text{final}}$, and a $T$-term Pauli observable:
$$T_{\text{OBD}}^{\text{total}} = O\!\Big(\underbrace{n^3 + I_{\text{KL}} n^2 + |G|}_{\text{min-cut planning}} + \underbrace{\mathbf{1}_{\text{dense\_init}} 2^{n + \min(n_A, n_B)}}_{\text{initial dense SVD}} + \underbrace{|G| \chi_{\text{peak}} (2^{n_A} + 2^{n_B})}_{\text{local + branching}} + \underbrace{m \big[(2^{n_A} + 2^{n_B}) r_{\text{peak}}^2 + r_{\text{peak}}^3\big]}_{\text{per-cut QR + SVD}} + \underbrace{T \chi_{\text{final}}^2 (2^{n_A} + 2^{n_B})}_{\text{Gram recovery}}\Big)$$
$$S_{\text{OBD}}^{\text{total}} = O\!\Big(\mathbf{1}_{\text{dense\_init}} 2^n + r_{\text{peak}}(2^{n_A} + 2^{n_B}) + r_{\text{peak}}^2 + n^2\Big).$$
*Implication*: Whenever $r_{\text{peak}}^2 m \gtrsim 2^{\min(n_A, n_B)}$ or $n$ is small ($n \le 14$), QR/SVD compression and planning overhead dominate; and whenever an unstructured $2^n$ dense initial state is passed, the $O(2^{3n/2})$ initial SVD destroys any speedup over $O(|G|2^n)$ statevector simulation.

---

## §4. Blocker 4: Corrected BHMT Quantum Counting Complexity

By Brassard, Høyer, Mosca, and Tapp (2002):
- **Theorem 13 (Exact Quantum Counting)**: Determining the exact integer count $M \in \{0, \dots, N\}$ ($N = 2^n$) with error $< 1/2$ requires
  $$Q_{\text{BHMT, exact}}(N, M) = \Theta\!\left(\sqrt{(M + 1)(N - M + 1)}\right)$$
  oracle queries. In the **worst case** ($M = N/2$), $Q_{\text{BHMT, exact}} = \Theta(N) = \Theta(2^n)$ — **zero quadratic speedup over classical brute force**. Only when $M = O(1)$ (or $N - M = O(1)$) does exact counting achieve $O(\sqrt{N}) = O(2^{n/2})$.
- **Theorem 15 (Approximate Quantum Counting)**: Estimating $M$ to relative error $\varepsilon$ ($|\tilde{M} - M| \le \varepsilon M$) with failure probability $\le \delta$ requires
  $$Q_{\text{BHMT, approx}}(N, M, \varepsilon, \delta) = \Theta\!\left(\frac{1}{\varepsilon}\sqrt{\frac{N}{M}} \log\frac{1}{\delta}\right).$$

---

## §5. Blocker 5: Hoeffding Sufficient Upper Bound vs. Le Cam Minimax Necessary Lower Bound

### Theorem 5.1 (Minimax Sample Complexity of $L_\infty$ Distribution Readout)
For estimating an unknown discrete probability distribution $p \in \Delta_{K-1}$ from $N$ i.i.d. projective measurement shots to accuracy $\mathbb{P}(\|\hat{p} - p\|_\infty > \varepsilon) \le \delta$ ($\varepsilon \in (0, 1/4)$, $\delta \in (0, 1/4)$):

1. **Sufficient Upper Bounds (NOT lower bounds)**:
   - Hoeffding + Union: $N_{\text{Hoeffding}} = \lceil \frac{\ln(2K/\delta)}{2\varepsilon^2} \rceil$ (`5,421,748` for $K=256, \varepsilon=10^{-3}, \delta=0.01$).
   - DKW (CDF): $N_{\text{DKW}} = \lceil \frac{\ln(2/\delta)}{2\varepsilon^2} \rceil$ (`2,649,159`).
   - Uniform Bernstein ($p_i = 1/K$): $N_{\text{Bern}} = \lceil \frac{(2\frac{K-1}{K^2} + \frac{2}{3}\varepsilon)\ln(2K/\delta)}{\varepsilon^2} \rceil$ (`91,613`).
2. **Rigorous Necessary Minimax Lower Bound (Le Cam + Bretagnolle–Huber)**:
   Consider $p^{(0)} = (\frac{1}{2}, \frac{1}{2}, 0, \dots, 0)$ and $p^{(1)} = (\frac{1}{2}+2\varepsilon, \frac{1}{2}-2\varepsilon, 0, \dots, 0)$, which satisfy $\|p^{(0)} - p^{(1)}\|_\infty = 2\varepsilon$ and
   $$D_{\text{KL}}(p^{(0)} \| p^{(1)}) = -\frac{1}{2}\ln(1 - 16\varepsilon^2).$$
   By the Bretagnolle–Huber inequality, any estimator $\hat{p}$ satisfies
   $$\max_{j \in \{0,1\}} \mathbb{P}_{p^{(j)}}(\|\hat{p} - p^{(j)}\|_\infty \ge \varepsilon) \ge \frac{1}{4}\exp\!\big(-N \cdot D_{\text{KL}}(p^{(0)} \| p^{(1)})\big).$$
   Hence achieving error $\le \delta$ **necessarily** requires
   $$N \ge \left\lceil \frac{\ln(1/(4\delta))}{-\frac{1}{2}\ln(1 - 16\varepsilon^2)} \right\rceil \approx \frac{\ln(1/(4\delta))}{8\varepsilon^2}.$$
   For $\varepsilon = 10^{-3}, \delta = 0.01$, this necessary lower bound is **`402,357` shots/token** ($13.47\times$ smaller than Hoeffding's upper bound).

---

## §6. First-Principles AI ↔ Quantum Evolution Laws (Threads A, B, C)

- **Theorem A.1 (Complex vs. Signed Real Boundary Rank)**: Every complex bilinear contraction $Z = \sum_{k=1}^{\chi_{\mathbb{C}}} w_k \langle L_k | R_k \rangle_{\mathbb{C}}$ admits an exact signed real contraction of rank at most $2\chi_{\mathbb{C}}$ via the realification embedding $a + ib \mapsto \begin{pmatrix} a & -b \\ b & a \end{pmatrix}$. Thus complex amplitudes offer **at most a $2\times$ rank advantage** over signed real representations (like PROJECT Ω `BSQE`). The genuine mathematical separation is between **nonnegative models** ($\mathbb{R}_{\ge 0}$, where cyclic interference rank grows unboundedly) and **Born-rule models** ($p(x) = |\psi(x)|^2$, which achieve constant rank $\chi=2$ while automatically guaranteeing $p(x) \ge 0$ without the signed-real sign problem).
- **Theorem C.1 (Unified Variational Free-Energy Law for Online Learning & Imaginary-Time Evolution)**: Both classical Exponentiated Gradient (Hedge / Bayesian update) and Quantum Matrix Multiplicative Weights (Q-MMW / Imaginary-Time Evolution) are exact unique minimizers of the Umegaki quantum relative-entropy variational free energy:
  $$\rho_{t+1} = \arg\min_{\rho \in \mathcal{D}(\mathcal{H})} \Big\{ \eta \operatorname{Tr}(\rho H_t) + D(\rho \| \rho_t) \Big\} = \frac{\exp(\log \rho_t - \eta H_t)}{\operatorname{Tr}(\exp(\log \rho_t - \eta H_t))}.$$
  When $[H_t, \rho_t] = 0$, this reduces identically to classical Hedge; when $[H_t, \rho_t] \neq 0$, Q-MMW achieves $O(\sqrt{T\ln d})$ regret in **any** rotated orthonormal basis simultaneously, whereas diagonal Hedge suffers $\Omega(T)$ linear regret.
