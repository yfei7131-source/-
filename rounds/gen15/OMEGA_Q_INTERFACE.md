# PROJECT Ω / Gen-15 — Hardware-Agnostic IR & Ω-Q Quantum Interface Specification

**Policy**: CPU-first, hardware-agnostic IR only. No ASIC/hardware design is started. Machine-readable workload trace is saved at `data/omega_q_workloads.json`.

## 1. Extracted Compute Primitives & Classical-vs-Quantum Verdict

| IR Primitive | Domain | Arithmetic / Precision | Observed Workload | Quantum Offload Verdict |
| :--- | :--- | :--- | :--- | :--- |
| `WL_CANONICAL_QUOTIENT_HASH` | P1 Exact Counting | Discrete graph refinement / exact tuple hash | `Repeated_18v` (8.93 ms) | **CLASSICAL_OPTIMAL** (Do NOT offload) |
| `BOUNDARY_CONTRACT_EXACT_INT` | P1 Exact Counting | Arbitrary-precision exact `int` ($O(n)$ bits) | `LadderGrid_24v` (`max_entries=16`, 15.75 ms) | **CLASSICAL_OPTIMAL** (Do NOT offload) |
| `HIGH_TREEWIDTH_EXPANDER_COUNTING` | P1 Exponential Wall | Boolean CNF oracle + amplitude/phase estimation | `Random3SAT_20v_Hard` (`width=15`, BSQE refused) | **QUANTUM_CANDIDATE_APPROX_COUNTING** |
| `O1_SUFFIX_ANCHOR_AND_ROLE_LOOKUP` | P3 Unified `Ω-UQM` | Exact hash table (`W=512`, `V=256`) | `Python_Code` (2000 steps, 634 ms w/ train) | **CLASSICAL_OPTIMAL** (Do NOT offload) |
| `ORDER_AWARE_LOCAL_ENTROPY_GATE` | P3 Unified `Ω-UQM` | Scalar `float64` entropy + sigmoid | 1 scalar op / byte step | **CLASSICAL_OPTIMAL** (Do NOT offload) |

## 2. Ω-Q Co-Processor Interface Contract (`omega_q_interface_v0.2`)

1. **Classical Pre-Processing (Always on CPU)**:
   - Unit propagation & tautology elimination.
   - Connected component decomposition & WL canonical quotient deduplication (solves repeated blocks once).
   - Min-Fill exact integer tensor contraction for all components with induced treewidth $w \le 12$.
2. **Quantum Offload Trigger Condition**:
   - Trigger ONLY when a residual irreducible component satisfies `min_fill_width > 12` AND `rep_ratio < 0.30` (where classical `BSQE` and `TensorNet` hit the exponential boundary wall and refuse).
3. **Input / Output Interface**:
   - **Input**: Reduced DIMACS-like integer clause list `[(l1, l2, l3), ...]` over $n_{\text{res}} \le 64$ logical variables, compiled into a reversible Boolean phase/bit-flip oracle $U_F$.
   - **Output**: Approximate model count $\hat{Z}$ with confidence interval $[Z_{\text{lo}}, Z_{\text{hi}}]$ via Quantum Amplitude Estimation / Quantum Counting ($O(\sqrt{2^{n_{\text{res}}}/Z})$ oracle queries), or a satisfying witness assignment when $Z > 0$.
   - **Honest Caveat**: Exact `#SAT` remains `#P`-complete even for quantum computers (no known polynomial-time quantum algorithm); quantum offload targets quadratic speedup on approximate counting / witness search for high-treewidth residual cores, NOT low-treewidth contraction or sequential byte-level language modeling.
