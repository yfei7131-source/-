# PROJECT Ω / Gen-15 — Research Report & Gen-16 Direction

- **Executor**: Gemini (independent clean-room execution; submitted for independent GPT review)
- **Baseline Inherited**: GitHub `yfei7131-source/-` (`main`, `rounds/gen14/`); no prior `rounds/gen15/` existed.
- **Hardware & Energy**: Pure CPU (`Intel Xeon Platinum 8481C`, 2 vCPU, Python 3.11.2, NumPy 2.1.3). **能耗尚未实测**.

## 1. Executive Summary of Verified Findings

1. **P0 — Independent Gen-14 Replication & Engineering Defect Closure**:
   - Independently replicated Gen-14's `#CNF` counting (150 runs, 100% exact agreement), modular synthesis mod 7 (`affine`/`quadratic` 5/5 100%, `outside`/`random_map` 0/5 rejected), and `ByteLM` (`literal` beats `struct`).
   - Closed three Gen-14 open defects: hard byte-budget cache (`ByteBoundedLRU`), hard operation budget (`OpBudget`), and arbitrary-permutation invariance (`wl_canonical_key` with component decomposition + McKay/nauty individualization-refinement, fixing Gen-14's `F=[(1,-2),(2,3)]` counterexample).
2. **P1 — Exact Boundary Elimination & Signed Low-Rank Boundary Falsification**:
   - Verified 230/230 non-refused solver runs against BruteForce / cross-solver ground truth across 7 CNF families (5 seeds each).
   - **Proved & Falsified**: Signed Walsh-Hadamard boundary representation **expands** nonzeros by `1.29×–1.70×` on sparse constrained CNFs (Boolean hypercube uncertainty principle) and suffers catastrophic cancellation in `float64` ($M=2^{55}, Z=17 \implies 16.0$, error=1 vs exact int error=0).
   - **Exact Applicability Boundary Mapped**: `BSQE` wins on repeated/permuted-repeated instances (`4.34–4.36 ms`, ~9× faster than DPLL); `TensorNet` wins on low-treewidth non-isomorphic graphs (`LadderGrid_24v`: `8.56 ms`); dense `Random3SAT_20v_Hard` ($\alpha=4.26$) hits the exponential wall where both refuse cleanly (5/5) and `DPLL` wins (`24.86 ms`).
3. **P2 — Cost-Driven Adaptive Selector Rejected**:
   - On held-out shifted distributions (24 instances × 5 seeds, full lifecycle cost), `Causal_LinUCB` (`74.57 ms`) and `Causal_EXP3` (`165.35 ms`) are **REJECTED** — both lose to `Static_Analytical_Threshold` (`65.29 ms`) AND `Fixed_TensorNet(+fallback)` (`54.01 ms`, `0 ms` external overhead).
   - Identified the **Feature-Extraction Duplication Tax**: external selectors pay `min_fill_order` (`17.09 ms`) twice when the solver already computes width internally for early refusal.
4. **P3/P4 — First-Principles Unified Quotient Machine (`Ω-UQM`)**:
   - Proved and empirically confirmed the **Global Mixture Channel Dominance Collapse Theorem**: `UQM_Global_Mix` scores best on frozen BPC but collapses to **0.4%** on zero-shot unseen-symbol reasoning.
   - Proposed and tested the **Order-Aware Local-Entropy Gate** uniting `Strong_PPMD` literal compression with `O(1)` amortized suffix-anchor & equivariant role pointers:
     - Beats `Strong_PPMD`, `Gen14_Literal`, and `CopyTransformer_CPU` on **all 3 frozen domains** (EN: `3.9218` vs `4.3192`/`4.7799`; Code: `2.9942` vs `3.3162`/`3.7169`; ZH: `4.4567` vs `4.5987`/`5.0836` BPC).
     - Achieves **76.0%** zero-shot unseen-symbol reasoning (`T2=100%`, `T3=100%`, `T4=80%`, `T1=24%`) vs `CopyTransformer_CPU` (`26.0%`), `Strong_PPMD` (`0.0%`), and `UQM_Global_Mix` (`0.4%`).
     - Bit-exact checkpoint round-trip verified (`2.994154 == 2.994154`).
5. **P5 — Unified Architecture Potential & Ω-Q Interface**:
   - **Honest Assessment**: `Ω-UQM` demonstrates genuine small-scale unification of predictive compression and zero-shot symbolic composition without gradient updates or task labels, **but** is NOT yet a general-purpose Transformer replacement (open `T1` seen-delimiter trap, slight online BPC gap vs `Strong_PPMD`, non-conversational raw generation, no large-scale semantic reasoning).
   - Extracted 5 hardware-agnostic IR primitives (`data/omega_q_workloads.json`): only high-treewidth expander counting (`width > 12`) warrants quantum offload investigation.

## 2. Concrete Gen-16 Direction

1. **Resolve the Seen-Delimiter Gate Trap (`T1_Copy_Needle`) & Online BPC Gap**: Replace hard `lit_order <= 1` gating with a continuous **Relative Confidence / Mutual-Information Gate** comparing literal conditional entropy against pointer match specificity, and calibrate online adaptation so `Ω-UQM` beats `Strong_PPMD` on BOTH frozen and online protocols across all domains.
2. **Zero-Duplication In-Solver Adaptive Dispatch**: Eliminate the Feature-Extraction Duplication Tax by embedding component-symmetry check (`O(m)` degree signature) and early-refusal Min-Fill inside a single unified `#SAT` engine rather than an external bandit wrapper.
3. **Physical Energy Benchmarking (Close G6)**: Run standardized P1 + P3 + CopyTransformer workloads on a physical x86/ARM host with hardware RAPL / power meter sensors to obtain first real Joules/byte and Joules/query measurements.
4. **Ω-Q Joint Pilot**: Hand `data/omega_q_workloads.json` (`HIGH_TREEWIDTH_EXPANDER_COUNTING` residual cores) to the Ω-Q quantum track to estimate real logical-qubit & T-gate counts for reversible CNF oracles ($n_{\text{res}} = 20..32$).
