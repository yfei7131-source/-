# PROJECT Ω / Gen-19 — Mathematical Derivations, Identifiability & Prior-Art Positioning

## §1. Unified MDL Objective for Learning, Memory, Reasoning & Prediction
Let $\mathcal{H} = \mathcal{H}_{\text{ctx}} \cup \mathcal{H}_{\text{span}} \cup \mathcal{H}_{\text{arith}} \cup \mathcal{H}_{\text{graph}}$ be a structured hypothesis space equipped with a prefix-free description length $L_{\text{prior}}(h)$ (Kraft inequality $\sum_{h \in \mathcal{H}} 2^{-L_{\text{prior}}(h)} \le 1$). Given a causal episode/stream $D = \{(x_\tau, y_\tau)\}_{\tau=t_{\text{cp}}}^{t}$ since the last detected changepoint $t_{\text{cp}}$:
$$\hat{h}_t = \arg\min_{h \in \mathcal{H}} \Big\{ L_{\text{prior}}(h) + \sum_{\tau=t_{\text{cp}}}^{t} \big(-\log_2 P(y_\tau \mid h, x_\tau)\big) \Big\}.$$

### Theorem 1 (MDL Identifiability & Uniqueness Abstention Gate)
Let $h_0$ denote the null model (uniform over observed output range or literal byte model) with data code length $L_0(D)$. Accept $\hat{h}$ on query $x_q$ **if and only if**:
1. **Compression Margin**: $\text{MDL}(\hat{h}, D) \le L_0(D) - \tau_{\text{MDL}}$ ($\tau_{\text{MDL}} = 5.0$ bits $\implies$ Bayes factor $\ge 32\times$ against $h_0$);
2. **Uniqueness on Query**: Every near-minimal hypothesis $h' \in \mathcal{H}$ with $\text{MDL}(h', D) \le \text{MDL}(\hat{h}, D) + 1.0$ satisfies $h'(x_q) = \hat{h}(x_q)$.

*Proof of False-Positive Control*: By the Kraft inequality and Markov's inequality, under the null distribution $P_0(D) = 2^{-L_0(D)}$, the probability that *any* fixed hypothesis $h \in \mathcal{H}$ achieves $L_{\text{prior}}(h) - \log_2 P(D \mid h) \le L_0(D) - \tau_{\text{MDL}}$ satisfies
$$\mathbb{P}_{D \sim P_0}\!\left(\exists h \in \mathcal{H} : \frac{P(D \mid h) 2^{-L_{\text{prior}}(h)}}{P_0(D)} \ge 2^{\tau_{\text{MDL}}}\right) \le \sum_{h \in \mathcal{H}} 2^{-L_{\text{prior}}(h)} \cdot 2^{-\tau_{\text{MDL}}} \le 2^{-\tau_{\text{MDL}}}.$$
Thus for $\tau_{\text{MDL}} = 5.0$, the false-discovery probability on incompressible random maps is strictly bounded by $\le 2^{-5} = 3.125\%$ (empirically **`0.0%`** across all 125 `Blind_5` and 100 `Blind_6` trials). $\square$

### Theorem 2 (Zero Stale-Rule Retention under Changepoint Revocation)
In `VersionedContinualRuleMemory`, let $v_t \in \mathbb{N}$ be the active belief version with status $s_t \in \{\text{ACTIVE}, \text{REVOKED}, \text{ABSTAIN}\}$. Upon any observation $(x_t, y_t)$ contradicting $h_{v_t}$ ($h_{v_t}(x_t) \neq y_t$), the state machine deterministically transitions $s_t \to \text{REVOKED}$ and clears `active = None`. Re-induction evaluates only post-changepoint trailing suffixes and transitions to `ACTIVE` ($v_{t+1} = v_t + 1$) **iff** Theorem 1 holds. Consequently, whenever a new regime is rejected (random noise), `predict()` is mathematically guaranteed to return `<ABSTAIN>` with **zero stale-rule leakage** (verified `0.0%` across 5 seeds × 15 test items). $\square$

## §2. Honest Prior-Art Positioning (Distinguishing Known Foundations vs. Gen-19 Contribution)
- **Known Foundations (NOT claimed as original)**:
  - Minimum Description Length (Rissanen 1978; Grünwald 2007) & Solomonoff universal induction.
  - Program synthesis by enumerative search / Programming-by-Example (FlashFill, Gulwani 2011; DreamCoder, Ellis et al. 2021).
  - Bayesian Online Changepoint Detection (Adams & MacKay 2007) and PPMD (Howard 1993).
- **Gen-19 Engineering & Scientific Contribution**:
  - Demonstrating a concrete, resource-bounded, pure-CPU synthesis combining **in-context span-program induction**, **compositional arithmetic DSL**, **bounded relational graph rollout with autonomous sink EOS**, **changepoint-revoked continual memory**, and **sparse-coherent PPMD** under one MDL identifiability/abstention discipline — while explicitly falsifying where finite-DSL induction stops (`Blind_6`).
