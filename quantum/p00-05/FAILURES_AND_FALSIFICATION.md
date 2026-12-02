# Failures, Falsifications, Negative Results, and Blockers Archive (P00-04 + P00-05)

In strict compliance with PROJECT Ω falsification discipline, every failure, negative result, and environmental blocker is preserved verbatim here without softening.

## 1. Inherited & Independently Confirmed P00-04 Negative Results
1. **Learned Selector Lost to Fixed `hybrid` Baseline**:
   - Upstream P00-04: `adaptive` = `108.70 ms` vs `hybrid` = `106.86 ms` (`0.983x`); OOD `0.977x`; `latebridge` `0.944x`.
   - P00-05 Independent Reproduction (`p00-04_repro/run_copy/`): `adaptive` = `135.27 ms` vs `hybrid` = `131.58 ms` (`0.973x`); OOD `0.943x`; `latebridge` `0.943x`; median regret `1.182x`.
2. **Independent-Component Factorization Invalid on Entangled Initial States**:
   - Confirmed on Bell state ($\langle Z_0 Z_1\rangle = 1 \neq \langle Z_0\rangle \langle Z_1\rangle = 0$) and across all 24 `entangled_init_bell` / `entangled_init_ghz` blind-test cases where `p00_04_hybrid` returned `REFUSED_ENTANGLED_INIT` (`0/24` supported).

## 2. P00-05 New Negative Results & Gate Failures
1. **Small-Scale Net Speedup Gate FAILED ($n = 8, 10, 12, 14$)**:
   - Across all 96 blind-test cases, `obd_auto` total time (`1237.79 ms`) was **slower** than `dense_sv` (`967.71 ms`), yielding `0.782x` overall (`0.868x` at $n=14$).
   - Root cause: At $n \le 14$, vectorized NumPy `dense_sv` executes in 1–15 ms, whereas `OBD`'s min-cut planner (`plan_ms`) and dense initial-state SVD (`convert_ms`) add fixed overhead exceeding the savings. Only `global_hamiltonian` (`1.14x`) achieved net speedup in the $n \le 14$ regime.
2. **Dense Initial-State Representation Bottleneck (`entangled_init_bell` / `entangled_init_ghz`)**:
   - Even when the true Schmidt rank is $\chi_0 = 2$, passing $|\psi_0\rangle$ as an unstructured $2^n$ dense array requires an $O(2^{3n/2})$ SVD during `convert_ms`, causing `obd_auto` to run at `0.65x` (`bell`) and `0.44x` (`ghz`) relative to `dense_sv` for $n \le 14$.
3. **Volume-Law Entanglement Refusal (`dense_random_entangled`)**:
   - All `12/12` blind-test cases exceeded the branch budget ($R > 32$) and triggered `REFUSED_BRANCH_BUDGET` or `REFUSED_COST_GATE`, falling back to `dense_sv` with `0.78x` overhead from planning. Exact low-rank boundary methods cannot accelerate volume-law circuits.
4. **Approximate MPS Exactness Gate Failure (`tn_mps_chi8`)**:
   - Truncated MPS ($\chi_{\max}=8$) failed the $10^{-10}$ exactness gate on **3/3** `dense_random_entangled` cases at $n=10$, confirming that low-bond-dimension approximation silently breaks exactness on unstructured entanglement.
5. **QPU Advantage Falsified on Real PROJECT Ω Workloads**:
   - Fault-tolerant QPU is $10^4\times$–$10^5\times$ slower than Gen-15 CPU `BSQE` on `LadderGrid_18v/24v` and $10^9\times$–$10^{11}\times$ slower than CPU on `Ω-LM-0.2` (with even a 1 $\mu$s/shot readout floor taking 5,422 ms/token vs 0.05–0.80 ms/token on CPU).
   - Circuit knitting QPU shot overhead ($9^m$) diverges exponentially from classical `OBD` branching ($2^m$).
6. **No New Foundational Mathematical Primitive Discovered**:
   - `OBD` is a clean, exact engineering synthesis of known Operator Schmidt decomposition, QR+SVD compression, and budget-gated min-cut partitioning—not a new mathematical primitive.

## 3. Environmental & Tooling Blockers
- **External SOTA Baselines Blocked**: `qiskit-aer`, `quimb`, `cotengra`, and `opt_einsum` are not pre-installed in this offline sandbox VM (`pip install` / outbound internet disabled). Consequently, P00-05 makes **zero performance claims** relative to external SOTA tensor-network or stabilizer/statevector libraries.
- **Physical Hardware / Energy Measurement**: Not in scope for P00-05; CPU RAPL energy sensors are absent in the virtualized container (`能耗尚未实测`).
