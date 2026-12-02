# Pre-Registered Experimental Protocol — Ω-Q P00-05

## 1. Scope & Gates
- **Exactness Gate**: Absolute error $|v_{\text{method}} - v_{\text{oracle}}| \le 10^{-10}$ against an independent tensor-axis oracle (`src/exact_oracle.py`). Any approximate method failing this gate is explicitly logged as a gate failure.
- **Performance Gate**: Net wall-clock speedup $> 1.0\times$ relative to the best applicable baseline under identical precision, identical budget, and **including all planning, conversion, and recovery overhead**.
- **Memory & Branch Budgets (Hard Refusal Rules)**:
  - Max un-compressed operator Schmidt branch product: $R_{\max} = 32$ (equivalent to $\le 5$ cross-cut `CX`/`CZ`/`RZZ` gates from $|0\dots 0\rangle$).
  - Max estimated boundary state memory: `64 MB`.
  - Analytical cost-ratio threshold $\tau$: calibrated strictly on `train` split, then **frozen** before evaluating `blind_test`.
  - When any budget or cost gate fails, `obd_auto` MUST refuse decomposition, log `REFUSED_*`, and fall back to `dense_sv` while counting planning overhead in `total_ms`.

## 2. Splits & Circuit Families
- **Train Calibration Split** (`36` cases): $n \in \{8, 10, 12\}$, seeds `{0, 1, 2}`, families `{blocks_2, latebridge_1cut, sparse_bridge_2cut, dense_random_entangled}`. Used solely to select $\tau \in \{0.1, 0.2, 0.3, 0.4, 0.5, 0.65, 0.8, 1.0, 1.5\}$.
- **Blind Test Split** (`96` cases): $n \in \{8, 10, 12, 14\}$, unseen seeds `{100, 101, 102}`, 8 families including OOD structures:
  1. `latebridge_1cut`: 2 local 3-layer blocks + 1 late cross-partition `CX(0, n-1)`.
  2. `sparse_bridge_2cut`: 2 local blocks + 2 cross-cut gates (`CX` + `RZZ`).
  3. `sparse_bridge_3cut`: 2 local blocks + 3 cross-cut gates (`CX`, `CZ`, `CX`).
  4. `swap_cut`: 2 local blocks + 1 cross-cut `SWAP` ($r_{\text{op}} = 4$).
  5. `entangled_init_bell`: Cross-cut Bell initial state ($\chi_0 = 2$) + local blocks + cross-cut `CZ`.
  6. `entangled_init_ghz`: Global $n$-qubit GHZ initial state ($\chi_0 = 2$) + local blocks.
  7. `global_hamiltonian`: Non-factorizable 4-term global Pauli Hamiltonian + 1 cross-cut `CX`.
  8. `dense_random_entangled`: 4 layers of random permutations + `CX` (volume-law entanglement; expected refusal).
- **Large-$n$ Scaling Split** (`6` cases): $n \in \{16, 18, 20\}$, seed `200+n`, families `{latebridge_1cut, sparse_bridge_2cut}`.

## 3. Baselines & Instrumentation
- `dense_sv`: Vectorized NumPy statevector baseline.
- `p00_04_hybrid`: Inherited P00-04 backward lightcone + connected components + Clifford/dense hybrid (refuses entangled initial states).
- `tn_mps_exact` ($\chi_{\max}=64$) & `tn_mps_chi8` ($\chi_{\max}=8$): Matrix Product State baseline with canonical QR/SVD updates and SWAP routing.
- **External Baselines Blocker**: `qiskit-aer`, `quimb`, `cotengra`, and `opt_einsum` are unavailable in the offline sandbox VM. No SOTA claim against external libraries is permitted.
- **Measurements**: `time.perf_counter_ns()` for `plan_ms`, `convert_ms`, `exec_ms`, `total_ms`; `tracemalloc.get_traced_memory()[1]` for real peak Python/NumPy heap bytes.
