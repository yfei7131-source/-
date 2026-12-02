# PROJECT Ω / Gen-16 — Real Workloads, Primitives & Hardware Interface Spec for Ω-Q

Machine-readable specification: `data/omega_q_workloads_gen16.json`  
Policy: **CPU-first, hardware-agnostic IR**. No ASIC/PCB/QPU hardware selection or freeze is authorized by Gen-16. Energy status: **能耗尚未实测**.

## 1. Real Measured `OmegaUQM_Gen16` Training & Inference Workloads (CPU: 2 vCPU, Python 3.11 / NumPy 2.1)

| Workload | Bytes (Train / Test) | Frozen BPC | Online BPC | Train Time (ms) | Eval Time (ms) | ms / Byte (Eval) | Ops / Byte (Eval) | Train Heap Peak (KB) | OS `VmHWM` (MB) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `English_Prose` | 14,000 / 4,000 | 3.4299 | 2.8134 | 5,989.0 | 784.1 | 0.1960 | 12.0 | 23699.06 | 104.16 |
| `Python_Code` | 18,000 / 5,000 | 3.4510 | 2.7236 | 7,951.8 | 1,122.4 | 0.2245 | 12.0 | 25732.7 | 125.45 |
| `Chinese_Tech` | 12,000 / 3,500 | 4.5087 | 1.2405 | 4,982.5 | 668.8 | 0.1911 | 12.0 | 9788.66 | 131.29 |
| `Unseen Reasoning T1–T5` | 40 ex / 25 test × 5 seeds | — | — | 32–46 ms/seed (incl. eval) | — | — | — | < 2,000 | ~65 |

*\

## 2. Computational Primitives & Honest Ω-Q Offload Interface Contract (`omega_q_interface_gen16_v1`)

| Primitive | Arithmetic & Precision | Memory Pattern | Measured Role in `Ω-UQM-Gen16` | Ω-Q Quantum Offload Verdict |
| :--- | :--- | :--- | :--- | :--- |
| `STRONG_PPMD_SUFFIX_TRIE` | Exact `int` counts + `float64` Method-D escape | Random hash/LRU table lookups ($O(D)$ per byte) | Core literal density model | **CLASSICAL_OPTIMAL (DO NOT OFFLOAD)** — QRAM + readout lower bound ($4.02\times 10^5$ Le Cam shots/tok) destroys any QPU gain |
| `O1_SUFFIX_AND_CROSS_ANCHOR` | Exact byte-key `deque` + `float64` decay | $O(1)$ amortized inverted index ($W=512$) | In-context & cross-anchor copy | **CLASSICAL_OPTIMAL (DO NOT OFFLOAD)** |
| `STABILIZER_ROLE_QUOTIENT` | Canonical tuple hash over $S_{\Sigma_{\text{alnum}}}$ ($L=4..12$) | Sparse hash table ($\le 12,288$ orbits) | Zero-shot multi-step compositional rewrite (`97.3%` T1–T5) | **CLASSICAL_OPTIMAL (DO NOT OFFLOAD)** |
| `MDL_BAYES_GATE` + `COHERENT_PHASE_MIX` | Scalar `float64` entropy, log-odds, $O(256)$ Bhattacharyya norm | $O(256)$ vectorizable SIMD op | Channel fusion (`-0.108 BPC` gain on Code) | **CLASSICAL_OPTIMAL (DO NOT OFFLOAD)** |
| `Q_MMW_NONCOMMUTING_DRIFT` | $d \times d$ Hermitian `eigh` (`complex128`) | Dense $O(d^3)$ per step | Non-commuting rotated concept drift (`7.61x` regret win) | **CLASSICAL_OPTIMAL for $d \le 10^3$** (`0.03–3.19 ms/step` on CPU); conditional Ω-Q research candidate ONLY if future AI tasks require $d \ge 10^4$ non-commuting density updates |
| `HIGH_TREEWIDTH_COUNTING_RESIDUAL` | Boolean CNF oracle + BHMT amplitude estimation | Inherited from Gen-15 / P00-05-R1 | Exact/approx `#SAT` residual after CPU WL+BSQE reduction | **CONDITIONAL_ASYMPTOTIC_APPROX_ONLY** ($n \ge 60$ unstructured residual, 1% approx; exact worst-case BHMT is $\Theta(2^n)$ with zero quadratic speedup) |

## 3. Direct Guidance for Ω-Q Research
1. **Do NOT build quantum hardware to accelerate `Ω-UQM-Gen16` byte LM inference or lookup tables**: Every active primitive in `Ω-UQM-Gen16` is memory-bound hash/trie lookup + $O(256)$ SIMD arithmetic where CPU beats fault-tolerant QPU by $10^4\times$–$10^{10}\times$.
2. **Focus Ω-Q Theoretical Research on Genuine Non-Classical Walls**: (a) High-treewidth combinatorial reasoning residuals ($n \ge 60$) where classical `BSQE`/treewidth hits the exponential wall, and (b) Large-scale ($d \ge 10^4$) non-commuting density-matrix / Lindblad learning dynamics where classical $O(d^3)$ diagonalization bottlenecks—still subject to strict end-to-end QEC and readout falsification.
