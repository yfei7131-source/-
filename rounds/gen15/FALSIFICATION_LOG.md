# PROJECT Ω / Gen-15 — Falsification & Failure Log

Every rejected hypothesis, negative result, replication discrepancy, and unresolved defect is preserved verbatim without omission.

1. **FALSIFIED — Signed Walsh-Hadamard Low-Rank Sparsity on Constrained CNFs (P1)**
   - **Hypothesis**: Transforming boundary vectors $T_A \to \hat{T}_A = H_k T_A$ yields a sparser signed low-rank representation for faster contraction.
   - **Outcome**: **REJECTED**. Measured signed-to-primal nonzero ratios were **1.563×** (`LadderGrid_18v`), **1.289×** (`LadderGrid_24v`), and **1.701×** (`Random3SAT_16v_Sparse`) — strictly DENSER than primal support due to the Boolean hypercube uncertainty principle ($|\text{supp}(T)||\text{supp}(\hat{T})| \ge 2^k$).
   - **Action**: Retained exact integer primal/Parseval verification only as an analytical probe; do NOT claim signed FWHT compression on sparse CNFs.

2. **FALSIFIED — Signed Low-Rank Contraction in IEEE-754 Float64 (P1)**
   - **Hypothesis**: Standard `float64` matrix/tensor ops suffice for signed boundary contraction.
   - **Outcome**: **REJECTED**. Counterexample ($M=2^{55}, Z=17$) produced `float64 = 16.0` (exact count corrupted by 1), whereas exact integer arithmetic gave `17` (0 error, 57 bits).

3. **FALSIFIED — BSQE / TensorNet on Dense Random 3-SAT Expanders (P1)**
   - **Hypothesis**: Boundary elimination generalizes to dense random 3-SAT ($\alpha = 4.26$).
   - **Outcome**: **REJECTED (Applicability Boundary Hit)**. Both `BSQE` (5/5) and `TensorNet` (5/5) refused on `Random3SAT_20v_Hard` due to exponential cutwidth/treewidth, while `TreewidthDP` took `6059 ms` (refused 2/5). Plain `DPLL` solved all 5/5 in `24.86 ms`.

4. **FALSIFIED — Online Bandit Cost-Driven Selectors `Causal_LinUCB` & `Causal_EXP3` (P2)**
   - **Hypothesis**: Causal contextual bandits outperform fixed solvers and static analytical thresholds on shifted hidden CNF distributions.
   - **Outcome**: **REJECTED**. On held-out hidden distribution (24 instances × 5 seeds, full lifecycle cost): `Causal_LinUCB` (`74.57 ms`) and `Causal_EXP3` (`165.35 ms`) BOTH lost to `Static_Analytical_Threshold` (`65.29 ms`) AND `Fixed_TensorNet(+fallback)` (`54.01 ms`).
   - **Root Cause**: Exploration regret + **Feature-Extraction Duplication Tax** (`17.09 ms` external `min_fill_order` cost duplicated work that `TensorNet` already performs internally before early refusal).

5. **FALSIFIED — Global Scalar Mixture (`UQM_Global_Mix`) for Unified Compression + Reasoning (P3)**
   - **Hypothesis**: Mixing literal and pointer channels with a single global scalar weight $w$ yields unified generalization.
   - **Outcome**: **REJECTED (Channel Dominance Collapse Theorem)**. Although `UQM_Global_Mix` achieved the best frozen/online BPC on EN/Code/ZH, its unseen-symbol reasoning accuracy collapsed to **0.4%** (`T1=0%, T2=0.8%, T3=0.8%, T4=0%`).

6. **PARTIAL FAILURE / OPEN DEFECT — `T1_Copy_Needle` Seen-Delimiter Trap & Online BPC Gap in `Ω-UQM` (P3)**
   - **Issue A**: On `T1_Copy_Needle`, the 4-byte delimiter `DST:` had high literal match order (`L=4, N=40`), suppressing the pointer gate (`24.0%` vs `100.0%` for `UQM_Pointer_Only`).
   - **Issue B**: On Online BPC, `UQM_Local_Entropy_Gated` (`3.5929 / 2.8117 / 1.8230`) slightly trailed `Strong_PPMD` (`3.4212 / 2.7354 / 1.5604`) due to over-triggering `low_order_blind` on rare UTF-8 bytes during online adaptation.
   - **Issue C**: Raw generation samples (`data/raw_generation_samples.txt`) are local statistical continuations, NOT coherent dialogue.

7. **CLEAN-ROOM REPLICATION DISCREPANCY (P0)**
   - `PROJECT_OMEGA_GEN14.zip` was not attached in chat, and GitHub `main` mirrors selected files only. Clean-room replication of Gen-14 `ByteLM` (`literal`: `4.2400/2.9207 BPC` vs Gen-14 reported `4.1193/2.8735 BPC`; `struct`: `6.6150/6.6107 BPC` vs Gen-14 `4.1846/3.2067 BPC`) reproduced the exact qualitative ranking (`literal` strictly beats `struct`) while differing numerically due to unattached interpolation/backoff details in `model.py`.

8. **UNMEASURED GATE — Physical Energy Consumption (G6)**
   - **能耗尚未实测**: No physical RAPL or external power meter exists in the sandbox container.
