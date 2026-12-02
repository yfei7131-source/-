# STATE.md — PROJECT Ω-Q (Round P00-05)

- **Date**: 2026-12-01
- **Environment**: Python `3.11.2`, NumPy `2.1.3`, SciPy `1.15.2`, `Linux-6.12.105+-x86_64-with-glibc2.36`, 2 vCPU (offline sandbox; no outbound internet/pip).
- **Primary Baseline Inherited**: `quantum/p00-04` (SHA256 verified bit-for-bit on `previous.py`, `experiment.py`, `stress.py`) and PROJECT Ω `rounds/gen14` / Gen-15 (`BSQE`, `Ω-LM-0.2`).

## Verified Facts
1. **P00-04 Independent Reproduction**:
   - 84/84 holdout cases passed exactness (`max_err = 8.881784197001252e-16`, identical to upstream).
   - 12/12 analytic stress cases (`n=16..128`) + 3 identity cases + Bell initial state counterexample passed (`max_err = 6.94e-17`).
   - Negative result confirmed: `adaptive` (`135.27 ms`) lost to fixed `hybrid` (`131.58 ms`), `speed_vs_best_fixed = 0.973x` (upstream `0.983x`), `ood = 0.943x` (upstream `0.977x`), `latebridge = 0.943x` (upstream `0.944x`).
   - Absolute runtimes were `1.23x`–`1.43x` slower than upstream due to Python `3.11.2`/NumPy `2.1.3` vs `3.13.5`/`2.3.5`.
2. **P00-05 Non-Independent Boundary Representation (`OBD`)**:
   - Generalizes P00-04 to arbitrary entangled initial states (Schmidt decomposition), cross-partition gates (`CX`, `CZ`, `RZZ`, `SWAP`), dynamic QR+SVD boundary compression, and global multi-term Hamiltonians.
   - All 6 mathematical/counterexample proof checks passed (`verify_proofs.py`, max err `6.94e-18` on entangled init + global Hamiltonian).
   - **Blind Test ($n=8..14$, 96 cases)**: 96/96 exact (`max_err = 2.22e-16`), 12/12 clean refusals on `dense_random_entangled`, 24/24 exact on entangled initial states where `p00_04_hybrid` refused (`0/24`). **Failed net-speedup gate at $n \le 14$** (`0.78x` overall vs `dense_sv`) due to planning and dense-state SVD conversion overhead.
   - **Large-$n$ Scaling ($n=16..20$, 6 cases)**: Exact speedup `5.04x` (`n=16`, 1 cut) to `164.06x` (`n=20`, 1 cut; `78.97x` for 2 cuts) and `38.9x`–`314.6x` peak RAM reduction (`287 KB` vs `90.1 MB` at `n=20`), `max_err = 1.48e-18`.
   - **MPS Baseline (`tn_mps`)**: Exact at `chi_max=64` on low-entanglement circuits; truncated `tn_mps_chi8` failed the `1e-10` exactness gate on `3/3` `dense_random_entangled` cases at `n=10`.
3. **End-to-End QPU vs CPU Verdict**:
   - **No new foundational mathematical primitive** claimed; `OBD` is a structured combination of known Operator Schmidt decomposition, state SVD compression, and budget-gated min-cut partitioning.
   - **Classical-First Retained**: On Gen-15 `BSQE` (`LadderGrid_18v/24v`) and `Ω-LM-0.2`, fault-tolerant QPU is slower than CPU by $10^4\times$–$10^{11}\times$ due to oracle $T$-depth, QEC overhead, QRAM absence, and $O(1/\varepsilon^2)$ measurement readout. CPU `OBD` speedup does **not** translate to QPU speedup (QPD circuit knitting incurs $9^m$ shot blowup for $m$ CX cuts).
4. **Open Blockers**:
   - External SOTA simulators (`qiskit-aer`, `quimb`, `cotengra`, `opt_einsum`) could not be installed in the offline sandbox VM.
