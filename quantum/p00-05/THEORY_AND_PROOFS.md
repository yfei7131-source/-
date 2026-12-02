# Theory, Mathematical Proofs, Rank Taxonomy, and Counterexamples

All theorems and counterexamples below are numerically verified to machine precision ($\le 10^{-12}$) by `src/verify_proofs.py` (log: `logs/proof_checks.log`).

## 1. Rank Taxonomy Across a Quantum Cut $(A, B)$
A common source of confusion in quantum simulation is conflating four distinct ranks across a bipartition $A \sqcup B$ ($|A|=n_A, |B|=n_B$):

| Quantity | Symbol | Definition | Governs | Example (`CX` vs `SWAP` on $|00\rangle$) |
|---|---|---|---|---|
| **State Schmidt Rank** | $\chi_s(|\Psi\rangle)$ | Number of nonzero singular values in $|\Psi\rangle = \sum_{j=1}^{\chi_s} s_j |u_j\rangle_A |v_j\rangle_B$ | Exact memory of bipartite state / 1D MPS bond dim | `SWAP|00> = |00>`: $\chi_s = 1$ |
| **Operator Schmidt Rank** | $r_{\text{op}}(U)$ | Number of nonzero terms in $U = \sum_{\alpha=1}^{r_{\text{op}}} \lambda_\alpha A_\alpha \otimes B_\alpha$ | Worst-case multiplicative branch growth per cross-cut gate | $r_{\text{op}}(\text{CX})=2$, $r_{\text{op}}(\text{SWAP})=4$ |
| **Tensor Network Cut Rank** | $\chi_{\text{TN}}$ | Product of bond dimensions crossing cut $(A, B)$ in a fixed TN contraction tree | Static contraction cost without dynamic rank compression | $2$ for 1 CX edge, $2^m$ for $m$ CX edges |
| **QPD Sampling Overhead** | $\gamma^2$ | Squared 1-norm of local CPTP quasiprobability decomposition of cut channel | **Physical QPU shot count** $N_{\text{shots}} = O(\gamma^{2m}/\varepsilon^2)$ | $\gamma^2(\text{CX}) = 9$, $\gamma^2(\text{SWAP}) = 49$ |

**Strict Inequalities**:
$$1 \le \chi_s(U|\psi_0\rangle) \le \min\!\Big(\chi_s(|\psi_0\rangle)\prod_{g \in \text{cut}} r_{\text{op}}(g),\; 2^{n_A},\; 2^{n_B}\Big), \qquad \prod_{g \in \text{cut}} r_{\text{op}}(g) \ll \prod_{g \in \text{cut}} \gamma(g)^2.$$
For $m$ cross-cut `CX` gates, classical amplitude branching scales at most as $2^m$ (and can compress down to $\chi_s = 1$ under gate cancellation such as $\text{CX}^2 = I$, verified in `Theorem_1_Rank_Distinction`), whereas physical QPU quasiprobability sampling scales as $9^m$ shots!

## 2. Exact Low-Rank Boundary Decomposition (OBD) & Recovery Theorem
**Theorem 1 (Exact Non-Independent Boundary Recovery)**.
Let $|\psi_0\rangle = \sum_{j=1}^{\chi_0} w_j |a_j\rangle_A \otimes |b_j\rangle_B$ be an arbitrary bipartite initial state across $A \sqcup B$, and let $U$ be a circuit consisting of local gates on $A$, local gates on $B$, and $m$ cross-boundary gates $V_1, \dots, V_m$ with exact Operator Schmidt decompositions $V_t = \sum_{\alpha=1}^{r_t} c_{t,\alpha} K_{t,\alpha}^{(A)} \otimes L_{t,\alpha}^{(B)}$. Then:
1. After propagating all local gates independently on each branch and expanding each cross-boundary gate into at most $r_t$ branches (with optional exact QR+SVD compression discarding singular values $\le 0$), the final state has exact representation
   $$|\Psi\rangle = \sum_{k=1}^{\chi_{\text{final}}} \tilde{w}_k |\tilde{a}_k\rangle_A \otimes |\tilde{b}_k\rangle_B, \qquad \chi_{\text{final}} = \chi_s(|\Psi\rangle) \le \min\!\Big(\chi_0 \prod_{t=1}^m r_t,\; 2^{n_A},\; 2^{n_B}\Big).$$
2. For any local or global Hermitian observable $O = \sum_{p=1}^T \alpha_p O_p^{(A)} \otimes O_p^{(B)}$, the exact expectation value is recovered via $\chi_{\text{final}} \times \chi_{\text{final}}$ local Gram matrices $(G_p^{(A)})_{ij} = \langle \tilde{a}_i | O_p^{(A)} | \tilde{a}_j \rangle$ and $(G_p^{(B)})_{ij} = \langle \tilde{b}_i | O_p^{(B)} | \tilde{b}_j \rangle$:
   $$\langle \Psi | O | \Psi \rangle = \sum_{p=1}^T \alpha_p \sum_{i,j=1}^{\chi_{\text{final}}} \tilde{w}_i^* \tilde{w}_j \, (G_p^{(A)})_{ij} (G_p^{(B)})_{ij}.$$
3. **Complexity**: $O\!\big(\chi_{\text{peak}} |G| (2^{n_A} + 2^{n_B}) + T \chi_{\text{final}}^2 (2^{n_A} + 2^{n_B})\big)$ time and $O(\chi_{\text{peak}}(2^{n_A} + 2^{n_B}))$ memory, versus dense statevector $O(|G| 2^{n_A + n_B})$ time and $O(2^{n_A + n_B})$ memory.

*Proof*: Follows directly from bilinearity of the tensor product $(K^{(A)} \otimes L^{(B)})(|a\rangle \otimes |b\rangle) = (K^{(A)}|a\rangle) \otimes (L^{(B)}|b\rangle)$, isometry preservation of reduced QR+SVD compression $A^T = Q_A R_A, B^T = Q_B R_B, R_A \operatorname{diag}(w) R_B^T = U \Sigma V^\dagger$, and $\langle a_i \otimes b_i | O^{(A)} \otimes O^{(B)} | a_j \otimes b_j \rangle = \langle a_i | O^{(A)} | a_j \rangle \langle b_i | O^{(B)} | b_j \rangle$. Numerically verified on random $\chi_0=4$ entangled initial state + cross-cut `RZZ`/`CZ` + 3-term global Hamiltonian: error $= 6.94 \times 10^{-18}$. $\square$

## 3. Provable Truncation Error Bound
**Theorem 2 (SVD Boundary Truncation Bound)**.
If the boundary representation $|\Psi\rangle = \sum_{i=1}^{\chi} \sigma_i |u_i\rangle_A |v_i\rangle_B$ ($\sigma_1 \ge \dots \ge \sigma_\chi > 0$, $\sum \sigma_i^2 = 1$) is truncated to rank $k < \chi$ yielding $|\Psi_k\rangle = \sum_{i=1}^k \sigma_i |u_i\rangle_A |v_i\rangle_B$, let $\delta = \||\Psi\rangle - |\Psi_k\rangle\|_2 = \sqrt{\sum_{i>k} \sigma_i^2}$. Then for any Hermitian observable $O$:
$$\big|\langle \Psi | O | \Psi \rangle - \langle \Psi_k | O | \Psi_k \rangle\big| \le 2 \|O\|_\infty \sqrt{\sum_{i > k} \sigma_i^2}.$$
*Proof*: Write $\langle \Psi|O|\Psi\rangle - \langle \Psi_k|O|\Psi_k\rangle = \langle \Psi - \Psi_k | O | \Psi \rangle + \langle \Psi_k | O | \Psi - \Psi_k \rangle$. By Cauchy-Schwarz and $\|\Psi_k\|_2 \le \|\Psi\|_2 = 1$, $|\text{diff}| \le \|O\|_\infty (\|\Psi - \Psi_k\|_2 \|\Psi\|_2 + \|\Psi_k\|_2 \|\Psi - \Psi_k\|_2) \le 2\|O\|_\infty \delta$. Verified across 50 random 6-qubit entangled states with 0 violations (`max(err/bound) = 0.121`). $\square$

## 4. Quantum Task Sufficiency & Closure Conditions
In PROJECT Ω Gen-14 (`INFORMATION_COMPLEXITY.md`), a classical representation $q$ is sufficient for task $f$ iff $q(x) = q(x') \implies f(x) = f(x')$. The exact quantum analogue is **Observable Subspace Closure / Petz Sufficiency**:
- For a target observable algebra $\mathcal{A}_{\text{task}} = \operatorname{span}\{O_1, \dots, O_T\}$ evolved under circuit $U$, a representation map $\mathcal{N}$ (e.g., partial trace, lightcone truncation, or dephasing) is exact iff $U^\dagger \mathcal{A}_{\text{task}} U \subseteq \mathcal{N}^*(\mathcal{L}(\mathcal{H}'))$ (equivalently, relative entropy preservation $D(\rho\|\sigma) = D(\mathcal{N}(\rho)\|\mathcal{N}(\sigma))$ for all distinguishable inputs, guaranteeing exact Petz recovery).
- **Counterexample (`Counterexample_2_Quantum_Sufficiency_Violation`)**: $Z$-dephasing $\mathcal{N}(\rho) = \operatorname{diag}(\rho)$ is sufficient for $\{Z\}$ ($\langle Z \rangle = 0$ for $|+\rangle, |-\rangle$), but **fails** for $\{H^\dagger Z H = X\}$ where $\langle Z \rangle_{H|+\rangle} = +1 \neq -1 = \langle Z \rangle_{H|-\rangle}$.

## 5. Falsifiable Failure Conditions for OBD
OBD is **guaranteed to fail** (no speedup over dense statevector) under any of the following conditions:
1. **Volume-law entanglement**: Cross-cut rank $\prod r_t \ge 2^{\min(n_A, n_B)}$ (`dense_random_entangled`: 12/12 hard refusals triggered in blind test).
2. **Small-$n$ planning/conversion dominance**: When $2^n$ is small ($n \le 14$), min-cut planning + dense initial-state SVD exceeds vectorized NumPy statevector execution (`0.78x` slowdown observed at $n=8..14$).
3. **Dense initial state given as raw $2^n$ vector**: Even when $\chi_0 = 2$ (Bell/GHZ), performing SVD on a raw $2^n$ dense array costs $O(2^{3n/2})$—OBD only avoids this if $|\psi_0\rangle$ is supplied in already-factored Schmidt/MPS form.
4. **Physical QPU execution**: Replacing CPU amplitude branching ($2^m$) with QPU quasiprobability circuit knitting ($9^m$ shots) destroys any speedup for $m \ge 1$.
