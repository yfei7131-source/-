# PROJECT Ω-Q / P00-05-R2 — Hardware Requirements & End-to-End Cost Model

**Scope Policy**: Hardware-agnostic requirements extraction ONLY. Does NOT assume training vs inference; does NOT start physical hardware design, PCB layout, QPU selection, or procurement; does NOT start P00-06. Physical energy is **能耗尚未实测**.

---

## 1. Real Gen-15 Workload Hardware Profile (Measured Under OS Isolation)

From `data/b07_real_gen15_workloads.csv` (real Gen-15 `BSQE`, `TensorNet`, `DPLL`, `OmegaUQM`, `Strong_PPMD` executed under kernel `RLIMIT_AS=512MB`):

| Workload | Dominant Compute Kernel | Precision Requirement | Measured OS `VmHWM` | Measured Wall Time | Hardware Class Verdict |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `BSQE` / `Repeated_18v` | WL graph canonicalization + exact quotient cache | Exact discrete integer + 64–256b exact `int` | `38.32 MB` | `356.0 ms` (incl. spawn) / `4.36 ms` in-proc | **Classical CPU / SRAM-CAM** |
| `TensorNet` / `LadderGrid_24v` | Min-fill exact integer tensor contraction | Arbitrary-precision exact `int` (zero float cancellation) | `37.83 MB` | `324.8 ms` (incl. spawn) / `8.56 ms` in-proc | **Classical Wide-Int SIMD / SRAM** |
| `OmegaUQM` / `Python_Code` | Bounded-byte PPM-D trie + $O(1)$ suffix-anchor hash + scalar entropy gate | Exact byte hash + `FP32` scalar entropy/sigmoid | `72.57 MB` | `2531.7 ms` (incl. spawn + train) | **Classical Low-Latency SRAM + Hash Engine** |
| `Random3SAT_20v_Hard` (`width > 12`) | Irreducible high-treewidth expander `#SAT` | Boolean CNF oracle (classical `BSQE`/`TensorNet` refused) | `37.87 MB` (DPLL) | `24.86 ms` in-proc CPU vs `1.74e6 ms` FTQC | **CPU Wins at $n=20$; FTQC Candidate Only at $n \gtrsim 50+$** |

---

## 2. Extracted Computing Hardware Requirements (Serving PROJECT Ω)

1. **Compute Units**:
   - **Wide-Integer Exact MAC / ALU (64-bit to 256-bit)**: Required by `BSQE`/`TensorNet` to eliminate float64 catastrophic cancellation ($M=2^{55}$ proved error) without Python arbitrary-precision overhead.
   - **Hardware Hash / Trie-Traversal / Associative Lookup Unit**: Required by `OmegaUQM` (`O(1)` suffix-anchor + cross-anchor + PPM-D context trie) and `WL` canonical hashing — currently the #1 CPU bottleneck (pointer/trie lookups dominate 85%+ of `OmegaUQM` runtime).
   - **Lightweight Scalar FP32 Unit**: Sufficient for Order-Aware Local-Entropy Gate and probability normalization (massive dense FP16/FP8 systolic GEMM arrays like GPUs are **underutilized** by sparse quotient architectures).
2. **Memory Hierarchy**:
   - **Tightly-Coupled On-Chip SRAM Scratchpad (`4–16 MB/core`)**: Must hold bounded-byte context tries (`< 1 MB` per active domain), sliding window ring buffers (`W=512..4096`), and low-treewidth contraction tensors (`2^12` entries) with single-cycle/low-cycle random access.
   - **Hardware-Enforced Byte-Budget Counters**: Direct hardware equivalent of `ByteBoundedLRU` eviction tracking to prevent silent RAM bloat.
3. **Interconnect & Control Plane**:
   - **Classical Control Plane**: Branch-heavy, low-latency scalar dispatch (for unit propagation, early width refusal, and local-entropy gating).
   - **Conditional Ω-Q Quantum Co-Processor Interface (Deferred)**: Only justified if future PROJECT Ω workloads encounter irreducible `width > 12` expander sub-problems at $n \ge 50+$ variables where classical DPLL/CDCL exceeds hours AND fault-tolerant hardware achieves $p_{\text{phys}} \le 10^{-4}$ with $>10^3$ parallel magic-state factories.

---

## 3. End-to-End Cost Summary (CPU vs FTQC Surface-Code)

- **At Gen-15 Scale ($n=18..24$)**: Classical CPU beats FTQC by **$4\text{ to }7$ orders of magnitude** in wall-clock time (`4.36–24.86 ms` vs `108,649–106,135,830 ms`) while requiring **0 physical qubits** vs **`0.85M–1.04M` physical qubits** (`d=23..29`, L2 factories).
- **Readout Bottleneck for Quantum Language Models**: Estimating a 256-byte PMF to $\epsilon = 10^{-3}$ ($\delta = 0.01$) requires **`5.42M` shots** (Hoeffding+Union) or **`10.60M` shots** (corrected DKW-PMF) — and at least **`807k` shots** information-theoretically (Le Cam lower bound) **per single byte step**, making quantum-amplitude readout fundamentally non-competitive for autoregressive byte/token generation.
- **Architectural Recommendation**: Prioritize **classical non-GPU hardware co-design** (low-latency SRAM + hardware hash/trie + wide-integer exact units) once PROJECT Ω's AI architecture matures; keep Ω-Q strictly as a conditional theoretical/interface track for high-treewidth combinatorial cores, NOT general language modeling.
