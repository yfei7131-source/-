# PROJECT Ω / Gen-16 — Mathematical Derivations & First-Principles Laws

## §1. Unified Quotient-Channel Free-Energy Framework (Learning, Memory, Reasoning, Generation)

Let $\mathcal{X} = \{0, \dots, 255\}$ be the byte alphabet and $x_{<t} \in \mathcal{X}^{t-1}$ the causal history. We model memory, knowledge organization, learning, reasoning, and generation under a single mathematical structure:

1. **Memory & Knowledge Organization as Quotient Maps**:
   A memory channel $k \in \{1, \dots, M\}$ is defined by a quotient projection $\mathcal{Q}_k: \mathcal{X}^* \to \mathcal{X}^*/\sim_k$ together with an empirical conditional measure $p_k(\cdot \mid \mathcal{Q}_k(x_{<t}))$:
   - Literal suffix quotient $\mathcal{Q}_{\text{lit}}$ (order-$0..5$ PPMD trie with Method D escape and full exclusion).
   - $O(1)$ in-context Suffix-Anchor & Cross-Anchor quotient $\mathcal{Q}_{\text{ptr}}$ (sliding window $W=512$).
   - **Stabilizer-Subgroup Equivariant Role Quotient** $\mathcal{Q}_{\text{role}}$ (defined in §2 below).
2. **Learning as Causal Variational Free-Energy / KL Mirror Descent**:
   Given channel log-losses $\ell_t(k) = -\ln p_k(x_t \mid x_{<t})$, the posterior channel weight distribution $w_t \in \Delta_{M-1}$ is the unique minimizer of the KL-regularized variational free energy:
   $$w_{t+1} = \arg\min_{w \in \Delta_{M-1}} \Big\{ \eta \langle w, \ell_t \rangle + D_{\text{KL}}(w \| w_t) \Big\} \implies \ln \frac{w_{t+1}(k)}{w_{t+1}(0)} = \ln \frac{w_t(k)}{w_t(0)} + \eta \big(\ln p_k(x_t) - \ln p_0(x_t)\big).$$
   For commuting (diagonal) channels, this reduces identically to **Vovk / Bayesian Log-Odds Evidence Updating** with worst-case cumulative log-loss regret bounded by:
   $$\sum_{t=1}^T \big(-\ln p_{\text{mix}}(x_t)\big) \le \min_{k \in \{1,\dots,M\}} \sum_{t=1}^T \big(-\ln p_k(x_t)\big) + \frac{\ln M}{\eta} \quad (\eta \le 1).$$
   For non-commuting (rotated) subspace drift ($H_t$ non-diagonal), replacing $D_{\text{KL}}$ by Umegaki quantum relative entropy yields **Quantum Matrix Multiplicative Weights (Q-MMW)** $\rho_{t+1} \propto \exp(\ln \rho_t - \eta H_t)$, which achieves $O(\sqrt{T\ln d})$ regret in every rotated basis simultaneously (verified in `data/part_c_quantum_ablations_gen16.json`: `7.61x` lower regret than Diagonal Hedge).

---

## §2. Theorem 1 (Syntax-Blind Quotient Over-Collapse) & Stabilizer-Subgroup Fix

### Theorem 1 (Syntax-Blind Quotient Over-Collapse under Full $S_{256}$)
Let $\mathcal{Q}_{S_{256}}: \mathcal{X}^L \to \mathcal{X}^L / S_{256}$ be the canonical first-appearance role quotient under the full symmetric group $S_{256}$ (used in Gen-15 `OmegaUQM`). Then **every** substring $s \in \mathcal{X}^L$ whose $L$ bytes are pairwise distinct maps to the **single trivial orbit**:
$$\mathcal{Q}_{S_{256}}(s) = (0, 1, 2, \dots, L-1).$$
*Consequence*: On algebraic rewrite tasks (`T4_Unseen_Math_Rewrite`: `({a}+{b})*{c}={a}*{c}+{b}*{c}`), the length-8 prompt `({a}+{b})*{c}=` has 8 pairwise distinct bytes and therefore collapses into the exact same equivalence class as unrelated all-distinct windows such as `+b*c\n(d+`. This injects conflicting transitions (`a` vs `(`) and drives Bayesian slot log-odds to `-6.0`, collapsing accuracy to `0.0%` under evidence gating.

### Definition & Proposition 1 (Stabilizer-Subgroup Equivariant Quotient $S_{\Sigma_{\text{alnum}}} \subset S_{256}$)
Partition the byte alphabet into variable symbols $\Sigma_{\text{var}} = [A\text{-}Z, a\text{-}z, 0\text{-}9]$ and structural syntax delimiters $\Sigma_{\text{syn}} = \mathcal{X} \setminus \Sigma_{\text{var}}$. Restrict the group action to the **stabilizer subgroup**
$$G_{\text{stab}} = \big\{\pi \in S_{256} : \pi(b) = b \ \forall b \in \Sigma_{\text{syn}}\big\} \cong S_{|\Sigma_{\text{var}}|}.$$
Then:
1. **Zero-Shot Unseen-Symbol Equivariance**: For any bijection $\pi$ mapping training variables (`a..m`) to disjoint unseen test variables (`N..Z`), $\mathcal{Q}_{G_{\text{stab}}}(\pi(s)) = \mathcal{Q}_{G_{\text{stab}}}(s)$ identically.
2. **Zero Syntax Over-Collapse**: Distinct syntactic templates (`({a}+{b})*{c}=` $\mapsto$ `('(',0,'+',1,')','*',2,'=')` vs `+b*c\n(d+` $\mapsto$ `('+',0,'*',1,'\n','(',2,'+')`) occupy **strictly disjoint orbits**.
3. **Empirical Verification**: Restored `T4_Unseen_Math_Rewrite` from `0.0%` to **`100.0%` 1-byte AND `100.0%` full 7-byte algebraic rollout**, and raised `T5_3Hop_MultiStep` full 5-byte rollout from `0.0%` to **`86.4%`**.

---

## §3. Theorem 2 (Channel Dominance Collapse Escape Condition)
In a mixture $p(x|c) = (1-\alpha(c)) p_{\text{lit}}(x|c) + \alpha(c) p_{\text{ptr}}(x|c)$, any gate $\alpha$ depending solely on global statistics or literal match order `lit_order` **provably fails** on `T1_Copy_Needle` (`DST:` has `lit_order = 4, lit_cnt = 40`, indistinguishable in order/count from a deterministic seen 4-gram). Escaping collapse **necessarily** requires a context-conditional gate with positive mutual information $I(\alpha; \text{SlotRole} \mid \text{Delimiter}) > 0$. The **MDL-Bayes Structural Gate** achieves this by accumulating causal per-slot Bayesian log-evidence $E_{\text{slot}} \leftarrow E_{\text{slot}} + \eta (\ln p_{\text{ptr}}(x_t) - \ln p_{\text{lit}}(x_t))$ combined with the predictive entropy gap $\Delta H(c) = H(p_{\text{lit}}(\cdot|c)) - H(p_{\text{ptr}}(\cdot|c))$.

---

## §4. Proposition 2 (Bhattacharyya-Sharpened Coherent Phase Mixing on CPU)
Replacing linear mixture $(1-\alpha)p_{\text{lit}} + \alpha p_{\text{ptr}}$ with normalized constructive amplitude superposition ($\phi = 0$) yields:
$$p_{\text{coh}}(x) = \frac{(1-\alpha)p_{\text{lit}}(x) + \alpha p_{\text{ptr}}(x) + 2\sqrt{\alpha(1-\alpha)}\sqrt{p_{\text{lit}}(x)p_{\text{ptr}}(x)}}{1 + 2\sqrt{\alpha(1-\alpha)}\,\mathrm{BC}(p_{\text{lit}}, p_{\text{ptr}})}, \qquad \mathrm{BC}(p, q) = \sum_{x=0}^{255} \sqrt{p(x)q(x)}.$$
- On **overlapping support** (agreement between Literal and Pointer on natural code/text), the cross-term $2\sqrt{\alpha(1-\alpha)}\sqrt{p_{\text{lit}} p_{\text{ptr}}}$ sharpens consensus beyond linear mixing, empirically reducing BPC by **`-0.1082 BPC`** on `Python_Code` frozen (`3.4510 -> 3.3429`) and **`-0.0298 BPC`** on `Chinese_Tech` online (`1.2405 -> 1.2107`).
- On **disjoint support** (unseen symbol where $p_{\text{lit}}(x^*) \approx 0$), $\mathrm{BC} \approx 0$ and $p_{\text{coh}}$ gracefully reduces to the linear mixture without suppressing unseen symbols.
- Computation requires $O(256)$ scalar operations on CPU — zero QPU hardware required.
