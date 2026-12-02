# PROJECT Ω-Q / P00-05-R2 — STATE.md

- **Track**: Mainline 2 — Novel Computing Hardware R&D serving PROJECT Ω (hardware-agnostic, no assumption on training vs inference, no assumption of quantum advantage)
- **Baseline Inherited**: GitHub `yfei7131-source/-` commit `339656f74efab01ca27f9dbbd7ef99904ee97936` (`quantum/p00-05-r1/`, `rounds/gen15/`)
- **Executor**: Gemini (submitted for independent GPT review; GitHub `main` NOT modified; P00-06 NOT started)
- **Date**: 2026-12-02
- **Environment**: CPU-only (`Intel Xeon Platinum 8481C`, 2 vCPU, no CUDA), Python 3.11.2, NumPy 2.1.3, SciPy 1.15.2
- **Energy Measurement**: **能耗尚未实测** (No physical RAPL / power meter in sandbox container)
- **Hardware Policy**: CPU-first; NO physical hardware design, NO PCB, NO QPU selection or procurement.

## Overall Gate & Blocker Summary

| Item | Status | Summary of Verified Evidence |
| :--- | :--- | :--- |
| **B01** | **INHERITED PASS** | Petz vs task-observable sufficiency separation inherited from P00-05-R1 (not re-researched). |
| **B02** | **INHERITED PASS** | Linear cumulative SVD truncation error bound $\sum \delta_t$ inherited from P00-05-R1 (not re-researched). |
| **B05** | **INHERITED PASS + DKW-PMF FIXED** | Sampling upper/lower bound separation inherited from R1; **fixed R1's DKW CDF-vs-PMF conflation**: true DKW-PMF is $4\times$ larger (`10,596,635` shots vs R1's CDF-only `2,649,159`, looser than Hoeffding+Union `5,421,748` at $V=256$; MC empirically hit `2.000x` PMF/CDF ratio). |
| **B03** | **CLOSED** | Full cumulative multi-step FLOPs model (`C_plan` + encoding + per-step contraction + per-step QR/SVD compression) audited across $n=12..24$ (`data/cost_model_r2.json`). |
| **B04** | **CLOSED** | Corrected BHMT (2002) Theorem 13 (exact, $\Theta(N)$ at $M=N/2$) & Theorem 15 (approx 5%) + Surface-Code QEC ($p_{\text{phys}}=10^{-3}$, $1.5\times$ routing, spacetime volume $V_{ST}$, 1-level 25k / 2-level 180k magic-state factories) evaluated on REAL Gen-15 CNFs (`data/b04_ftqc_qec_r2.csv`). Proved FTQC is **~70,000× slower than CPU** on `Random3SAT_20v_Hard` (`1.74e6 ms` vs `24.86 ms`). |
| **B06** | **CLOSED** | Implemented true OS-level child-process isolation (`src/process_guard.py`) enforcing Linux kernel `RLIMIT_AS`, `RLIMIT_CPU`, and hard `SIGKILL` wall-clock timeout, cleanly separating OS `VmHWM` (`42.41 MB`) from `tracemalloc` (`17.16 MB`). Active fault injections passed: 400 MB NumPy bomb killed (`rc=137`), infinite loop killed (`rc=-9`, `602.0 ms`). |
| **B07** | **PARTIALLY CLOSED (WORKLOADS CLOSED; ENERGY OPEN)** | Directly executed **10 REAL Gen-15 workloads** (`BSQE`, `TensorNet`, `DPLL`, `OmegaUQM`, `Strong_PPMD`) & loaded `rounds/gen15/data/omega_q_workloads.json` inside OS-isolated child processes (NO proxy tasks!). **Open item**: physical RAPL energy remains **能耗尚未实测**. |
| **Quantum-AI Math (Tasks 4–6)** | **COMPLETED WITH FALSIFICATIONS** | (1) Proved & verified Complex Born-MPS ($\chi=2$) is simulated to machine precision (`TVD=2.95e-17`) by Real Born-MPS ($\chi=4$); (2) **Falsified** Real Born-MPS on real Gen-15 `Python_Code` (`4.3019` vs `OmegaUQM 2.6567` BPC); (3) Equal-capacity Q-MMW test **falsified** complex state advantage on real $SO(d)$ drift (`Real_Symmetric_MMW == Q_MMW_Complex = 14.1194`) and showed classical real spectrahedron PGD (`-117.56` static regret) beats static-accumulator Q-MMW on drifting targets; isolated complex advantage strictly to genuine imaginary $SU(d)$ coherence; (4) **Falsified** quantum window interference (`Omega(512)` QRAM load vs `3` classical $O(1)$ hash ops). |
| **Hardware Req & Cost (Task 7)** | **COMPLETED** | Extracted compute, memory, precision, interconnect, and control specs (`HARDWARE_REQUIREMENTS_AND_COST_R2.md`). Verdict: **Classical specialized CPU/SRAM architecture dominates all current Gen-15 workloads; no FTQC co-processor justified below $n \gtrsim 50+$ hard expander cores.** |
| **Automated QA** | **PASS** | 7/7 R2 verification tests PASS; all `SHA256SUMS` verified. |
