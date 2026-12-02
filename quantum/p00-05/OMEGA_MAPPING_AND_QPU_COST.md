# Formal Mapping to PROJECT Ω Gen-14/15 and End-to-End Quantum Hardware Cost Audit

## 1. Formal Structural Mapping: PROJECT Ω (Classical) $\leftrightarrow$ Ω-Q (Quantum)

| Mathematical Concept | PROJECT Ω Gen-14/15 (Classical) | Ω-Q P00-05 (Quantum) | Shared Structural Law |
|---|---|---|---|
| **Task Sufficiency** | $f = g \circ q \iff (q(x)=q(x') \implies f(x)=f(x'))$ (`INFORMATION_COMPLEXITY.md`) | $U^\dagger O U \in \mathcal{N}^*(\mathcal{L}(\mathcal{H}')) \iff D(\rho\|\sigma)=D(\mathcal{N}(\rho)\|\mathcal{N}(\sigma))$ (Petz recovery) | Sufficiency is necessary for exactness but does **not** guarantee cheap computation ($q=f$ counterexample). |
| **Low-Rank Boundary Elimination** | Gen-15 `BSQE` (Exact Signed Low-Rank Boundary Elimination on `#SAT` variable cuts, rank $\le 2^{|B|}$ over $\mathbb{R}$) | P00-05 `OBD` (Exact Operator/State Schmidt Boundary Decomposition on qubit cuts, rank $\le \chi_0 \prod r_{\text{op}}$ over $\mathbb{C}$) | Both compress redundant boundary states via linear algebra (signed rank reduction / SVD) and beat dense solvers **only** when cut rank $\ll 2^{n/2}$. |
| **Amortized Cost Inequality** | $h S > Q + R + E/T$ (cache hit savings must exceed representation + lookup + recovery + maintenance) | $T_{\text{dense}} > T_{\text{plan}} + T_{\text{convert}} + T_{\text{subcircuits}}(\chi) + T_{\text{recover}}$ | Below crossover scale ($n \le 14$ quantum; small random CNF `#SAT`), overhead dominates $\implies$ dense fallback wins. |
| **Cost-Driven Selector Falsification** | Gen-15 `Causal_Adaptive_Selector` (`24.89 ms`) lost to `Static_Threshold_Heuristic` (`20.09 ms`) | P00-04 `adaptive` (`135.27 ms` repro) lost to fixed `hybrid` (`131.58 ms` repro) | Learned/online selectors incur feature + model overhead that loses to zero-overhead analytical threshold gates on short/medium streams. |
| **Hard Budget Refusal** | Gen-15 `BSQE` refused dense `Random3SAT_24v_Hard` (`0.2897 ms`) | P00-05 `OBD` refused `dense_random_entangled` (`12/12` blind test) | Any exact low-rank method requires an explicit, pre-registered refusal rule on high-treewidth / volume-law inputs. |

## 2. End-to-End Quantum Hardware Resource Audit (`src/qpu_cost_model.py`, `data/qpu_cost_audit.csv`)

Model assumptions (optimistic superconducting surface code: $p_{\text{phys}} = 10^{-3}$, $p_{\text{th}} = 10^{-2}$, cycle time $t_{\text{cycle}} = 1\,\mu\text{s}$, $T$-layer latency $= 10 d\, t_{\text{cycle}}$, $2 d^2$ physical qubits per logical qubit + 20,000 physical qubits for 1 magic-state factory).

### Workload A: PROJECT Ω Gen-15 `#SAT` / `BSQE` (Reversible Clause Oracle + BHMT Quantum Counting)
| Instance | Mode | Logical Qubits | Code Dist $d$ | Est. Physical Qubits | Measured/Est. CPU (ms) | Est. Fault-Tolerant QPU (ms) | Verdict |
|---|---|---:|---:|---:|---:|---:|---|
| `LadderGrid_18v` | Exact BHMT | 85 | 11 | 40,570 | `0.419` (Gen-15 BSQE) | `1.30e+04` (13 s) | **CPU wins ($3.1\times 10^4\times$)** |
| `LadderGrid_24v` | Exact BHMT | 112 | 13 | 57,856 | `0.565` (Gen-15 BSQE) | `1.76e+05` (2.9 min) | **CPU wins ($3.1\times 10^5\times$)** |
| `Random3SAT_24v_Hard` | Exact BHMT | 142 | 13 | 67,996 | `15.0` (CDCL est.) | `2.49e+05` (4.1 min) | **CPU wins ($1.7\times 10^4\times$)** |
| `Random3SAT_36v_Hard` | Exact BHMT | 211 | 17 | 141,958 | `960` (~1 s) | `2.90e+07` (8.1 hrs) | **CPU wins ($3.0\times 10^4\times$)** |
| `Random3SAT_50v_Hard` | Exact BHMT | 292 | 21 | 277,544 | `1.50e+07` (4.2 hrs) | `6.06e+09` (70 days) | **CPU wins ($4.0\times 10^2\times$)** |
| `Random3SAT_60v_Hard` | Approx 1% (optimistic) | 349 | 19 | 271,978 | `1.50e+10` (173 days) | `9.02e+08` (10.4 days) | **Asymptotic QPU crossover only at $n \ge 60$ unstructured** |

**Key Finding**: Because `BSQE` exploits low-treewidth/low-rank boundary structure on `LadderGrid`, classical CPU solves `LadderGrid_24v` in `0.565 ms` while a fault-tolerant QPU running black-box quantum counting requires ~58,000 physical qubits and ~3 minutes. Quantum counting only becomes asymptotically competitive on **unstructured, high-treewidth** formulas at $n \ge 60$ under 1% approximation—and still fails for exact counting at $n=60$.

### Workload B: PROJECT Ω Gen-15 `Ω-LM-0.2` (Byte-Level Sequence Modeling & Pointer-Copy)
- **Input Loading Bottleneck (No Physical QRAM)**: Without hardware QRAM, loading a $W$-byte context window ($W \in \{256, 4096, 65536\}$) per shot requires $O(W)$ gate depth, destroying any $O(\sqrt{W})$ Grover lookup speedup.
- **Measurement Readout Floor**: Reading out a 256-byte next-token probability distribution to $\varepsilon = 10^{-3}$ ($\delta = 0.01$) requires $N_{\text{shots}} \ge \lceil \ln(51200) / (2\cdot 10^{-6}) \rceil = 5,421,745$ shots per token. Even at an impossible 1 $\mu$s/shot (zero state-prep, zero QEC), readout alone takes **5,421.7 ms/token** versus **0.05–0.80 ms/token** on CPU (`> 6,700x` slower before QEC, and `> 10^9x` slower with no-QRAM fault-tolerant loading).

### Workload C: Why Classical `OBD` Speedup $\neq$ QPU Speedup
- On CPU, `OBD` achieved `164.06x` speedup on `n=20 latebridge_1cut` and `78.97x` on `sparse_bridge_2cut` because exact amplitude branching scales as $2^m$.
- On a physical QPU using Piveteau-Sutter quasiprobability circuit knitting, $m$ `CX` cuts incur $9^m$ shot blowup (`81x` at $m=2$, `729x` at $m=3$, `531,441x` at $m=6$, `3.49e9x` at $m=10$).

## 3. Architectural Verdict
**Retain Classical-First for PROJECT Ω.** There is currently **zero end-to-end evidence** that quantum hardware accelerates `Ω-LM-0.2` or structured `BSQE`. Do **not** force unification or initiate physical QPU hardware design. Quantum hardware remains relevant only for **native quantum-data / Hamiltonian simulation / high-$n$ unstructured algebraic problems** with super-polynomial or large-scale asymptotic separation.
