# PROJECT Ω-Q / P00-05-R1 — STATE

- **Round**: `P00-05-R1` (Revision 1 closing independent audit blockers from `P00-05`)
- **Date**: `2026-12-02`
- **Baseline GitHub Commit**: `b868600643624dc64962a879c36a924829bdb375` (`yfei7131-source/-`, `main` branch; **unmodified**)
- **Audit Reference**: `quantum/audits/p00-05/README.md`
- **Execution Environment**: Python `3.11.2`, NumPy `2.1.3`, SciPy `1.15.2`, SymPy `1.13.3`, Pandas `2.2.3`, Matplotlib `3.10.1`, mpmath `1.3.0` on `Linux-6.12.105+-x86_64-with-glibc2.36` (CPU-only offline sandbox; outbound internet and `pip install` disabled; no physical RAPL sensors — 能耗尚未实测).

## 1. Inherited Passed Results (Not Repeated)
Per `quantum/audits/p00-05/README.md` and P00-05-R1 scope, the following previously verified items at baseline commit `b868600643624dc64962a879c36a924829bdb375` are inherited without redundant re-execution:
1. P00-04 independent reproduction (84/84 holdout exactness, 12/12 analytical stress, Bell counterexample, and confirmed negative result that learned `adaptive` loses to fixed `hybrid`).
2. P00-05 original 6/6 basic rank-distinction/single-step tests and 96/96 blind-test exactness (while rejecting P00-05's flawed Petz equivalence, quadrature SVD error accumulation, incomplete complexity formula, BHMT/QEC errors, Hoeffding-as-lower-bound misuse, and soft-only budget checks).

## 2. Seven-Blocker Status Summary
| # | Blocker | R1 Status | Key Artifact / Evidence |
| :--- | :--- | :--- | :--- |
| 1 | 任务观测量充分性与 Petz 恢复错误等价 | **CLOSED** | `THEORY_AND_PROOFS_R1.md` §1, `src/verify_r1_proofs.py`, `data/r1_proof_checks.json` |
| 2 | 累计 SVD 截断误差上界未严格证明 | **CLOSED** | `THEORY_AND_PROOFS_R1.md` §2, `src/verify_r1_proofs.py`, `src/obd_r1.py` |
| 3 | 漏计 QR/SVD、规划、初态转换复杂度 | **CLOSED** | `THEORY_AND_PROOFS_R1.md` §3, `src/obd_r1.py`, `data/baselines_r1.csv` |
| 4 | BHMT 精确计数复杂度与纠错资源错误 | **CLOSED** | `RESOURCE_COST_MODEL_R1.md`, `src/qpu_cost_model_r1.py`, `data/qpu_cost_r1.csv` |
| 5 | Hoeffding 充分采样量被误用为必要下界 | **CLOSED** | `THEORY_AND_PROOFS_R1.md` §5, `src/verify_r1_proofs.py`, `src/qpu_cost_model_r1.py` |
| 6 | 缺少真实运行时硬预算限制与整机峰值内存区分 | **CLOSED** | `src/obd_r1.py`, `src/run_benchmarks_r1.py`, `data/blocker6_budget_guards.json` |
| 7 | 外部强基线与 Gen-15 原始工作负载验证 | **PARTIALLY CLOSED (DOCUMENTED BLOCKER)** | 补齐 4 类强化内部基线（含 $O(n^2)$ 稳定子表）与本地洁净室代理负载；明确记录外部库离线阻塞及 `rounds/gen15/` 尚未在 `main` 归档，零伪造数据 |

## 3. First-Principles AI ↔ Quantum Evolution Findings (Service to PROJECT Ω)
Executed in `src/first_principles_ai_quantum.py` (`data/first_principles_ai_quantum.json`):
- **Inference (Thread A — Born-Rule vs Nonnegative vs Signed)**: Confirmed strict rank separation between Born-rule ($\chi_{\mathbb{C}}=2$) and nonnegative models (NMF rank 2–4 fails on $N\ge 8$ cyclic interference; 2-state nonnegative HMM fails period-4 oscillation), and verified Born squaring eliminates the signed-real sign problem. **Falsified** exponential complex-vs-signed gap (complex phase gives at most $2\times$ rank factor over signed real BSQE).
- **Memory (Thread B — Local-Entropy Gating vs Quantum Interference)**: Reproduced Gen-15 global mixture channel collapse (`0%` acc on T1, `3.6424 bpc` on T1–T3). Classical Local-Entropy Bayesian Gating (commuting Petz/Bayes limit) restores `100%` accuracy and `0.0001–0.0010 bpc` across T1–T4. **Falsified** non-commutative quantum phase interference advantage on disjoint-support unseen-symbol retrieval.
- **Learning (Thread C — Variational Free-Energy / Umegaki KL Mirror Descent)**: Confirmed exact mathematical unification between Classical Hedge and Quantum Matrix Multiplicative Weights (Q-MMW / Imaginary-Time Evolution) — identical regret (`25.3450`) when commuting, while Q-MMW achieves `25.3492` regret and `1.0000` concept fidelity vs Diagonal Hedge's `191.9513` regret and `0.2760` fidelity under rotated non-commuting concept drift. **Falsified** QPU hardware necessity: CPU runs Q-MMW in `0.027–3.19 ms/step` for $d=8..64$.

## 4. Governance & Next-Step Boundaries
- **CPU-First Retained**: Zero evidence supports physical QPU acceleration for PROJECT Ω (`BSQE`, `Ω-LM-0.2`, or CPU-native Born-MPS / Q-MMW).
- **Scope Guardrails Respected**: No pivot to quantum chemistry; no hardware procurement; no PCB/QPU design; P00-06 not started; GitHub `main` untouched; all negative/failure results preserved for independent GPT audit and clean-room reproduction.
