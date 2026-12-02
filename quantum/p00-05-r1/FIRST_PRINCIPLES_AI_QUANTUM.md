# First-Principles Exploration: AI Learning, Memory, Inference vs. Quantum Evolution

Code: `src/first_principles_ai_quantum.py` | Data: `data/first_principles_ai_quantum.json` | Log: `logs/first_principles_ai_quantum.log`

## Core Research Question
Does PROJECT Ω's post-Transformer AI architecture (Inference, Memory, Learning) share deep mathematical laws with quantum evolution—and do those laws yield **CPU-native quantum-inspired AI primitives** or justify **physical QPU hardware**?

## 1. Inference (Thread A): Born-Rule Positivity vs. Nonnegative & Signed Boundary Contractions
- **Shared Law**: Exact classical `#SAT` (`BSQE`, over signed reals $\mathbb{R}$) and quantum boundary decomposition (`OBD`, over $\mathbb{C}$) are both bilinear boundary contractions $Z = \sum_{k=1}^\chi w_k \langle L_k | R_k \rangle_{\mathbb{K}}$.
- **Experiment A1 ($M_{ij} = \cos^2(\pi(i-j)/N)$ for $N \in \{4, 8, 12, 16\}$)**:
  - Born-rule / PSD rank $= 2$ achieves exact error `1.11e-16`–`1.64e-16`.
  - Signed real SVD rank $= 3$ (confirming Theorem A.1: complex phase gives $\le 2\times$ rank reduction over signed real, **NOT** exponential!).
  - Nonnegative factorization (NMF) fails even at rank 4 for $N \ge 8$ (`rel_err = 0.0527`–`0.0593`).
- **Experiment A2 (Period-4 Interference Sequence Task)**:
  - CPU-native Born-Rule MPS ($\chi = 2$): `max_abs_err = 1.72e-15`, `0.068 ms` on CPU, **automatically guarantees $p(x) \ge 0$**.
  - Nonnegative HMM ($\chi = 2$): `best_mse = 0.1084` over 2,000 random trials (mathematically impossible to oscillate at period 4).
  - Signed Linear RNN: suffers negative probability (`-0.02`) under 2% perturbation (sign problem).
- **Value for PROJECT Ω**: **CPU-native Born-Rule MPS** is a viable, hardware-free probabilistic sequence primitive that avoids the signed-model sign problem while strictly surpassing nonnegative HMMs of equal state dimension.

## 2. Memory (Thread B): Classical Local-Entropy Gating vs. Quantum Interference Gating
- **Target Problem**: Gen-15 `Ω-LM-0.2` Global Mixture Channel Dominance Collapse on unseen-symbol composition tasks (T1–T4).
- **Results**:
  - `Global_Scalar_Mixture_Gen15`: `0.0%` acc on T1 (`3.6424 bpc`), `3.6424 bpc` on T2/T3.
  - `Classical_LocalEntropy_BayesGate` (commuting Petz/Bayes posterior limit): **`100.0%` acc across T1–T4**, `0.0001–0.0010 bpc`.
  - `Quantum_Interference_KrausGate`: `100.0%` acc, `0.0001–0.0012 bpc` (**0% accuracy gain, slightly worse BPC on T1 & T4**).
- **Verdict**: **Quantum phase interference advantage FALSIFIED** on disjoint-support unseen-symbol memory. PROJECT Ω Gen-16 should implement **Classical Local-Entropy Bayesian Gating** on CPU.

## 3. Learning (Thread C): Variational Free-Energy / Umegaki KL Mirror Descent
- **Shared Law (Theorem C.1)**: Classical Exponentiated Gradient (Hedge) and Quantum Imaginary-Time Evolution (Q-MMW) are exact commuting vs. non-commuting special cases of $\arg\min_\rho \{\eta \operatorname{Tr}(\rho H_t) + D(\rho\|\rho_t)\}$.
- **Results ($d=8, T=300$)**:
  - Commuting basis: Q-MMW regret = `25.3450` == Diagonal Hedge regret = `25.3450` (exact equivalence confirmed!).
  - Rotated non-commuting concept drift: **Q-MMW regret = `25.3492` (`fidelity = 1.0000`)** vs **Diagonal Hedge regret = `191.9513` (`fidelity = 0.2760`)** — a **`7.57x` regret reduction**!
- **Hardware Reality Check**: CPU executes Q-MMW in `0.027 ms/step` ($d=8$), `0.0625 ms/step` ($d=16$), `0.407 ms/step` ($d=32$), `3.19 ms/step` ($d=64$).
- **Verdict**: **Shared mathematical law CONFIRMED** — Q-MMW is a concrete, **CPU-first non-commutative online learning primitive** for PROJECT Ω when concept bases rotate, while **physical QPU necessity is FALSIFIED** for $d \le 10^3$.
