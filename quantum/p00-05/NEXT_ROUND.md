# Next Round Recommendations — Ω-Q P00-06

1. **Unblock External SOTA Baselines (Mandatory Before Any Performance Claim)**:
   - Run the exact `quantum/p00-05/src/` benchmark suite in an environment with `qiskit-aer`, `quimb`, `cotengra`, and `opt_einsum` installed so `OBD` is directly audited against state-of-the-art C++/Rust/hypergraph tensor-network contraction engines at $n = 16..28$.
2. **Eliminate Dense-Vector Initial-State Bottleneck**:
   - Accept initial states natively in factored/MPS/stabilizer form (rather than raw $2^n$ dense arrays) and benchmark `OBD` + `Clifford` hybrid fusion (applying P00-04 Clifford table evaluation inside Clifford-only partitions while running `OBD` across non-Clifford/entangled bridges).
3. **Shift Quantum Hardware Focus Away from Classical-AI Emulation Toward Native Quantum-Advantage Domains**:
   - Because P00-05 falsified QPU speedups for `Ω-LM-0.2` and structured `BSQE`, do **not** pursue quantum hardware for byte-level language modeling or low-treewidth `#SAT`.
   - Instead, evaluate whether PROJECT Ω's first-principles low-rank/structural principles apply to **native quantum problems** (e.g., clustered molecular Hamiltonians, quantum chemistry active-space partitioning, or sparse linear-algebra/PDE block-encodings) where exponential Hilbert-space separation actually exists, while keeping PROJECT Ω Gen-16 AI development strictly **CPU-first**.
4. **Hardware / QPU Design Remains Unfrozen**:
   - Do not enter PCB, QPU, or physical qubit hardware design until a workload demonstrates verified end-to-end fault-tolerant quantum advantage over strong classical baselines.
