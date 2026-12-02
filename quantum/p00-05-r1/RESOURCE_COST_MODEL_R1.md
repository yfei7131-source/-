# PROJECT Ω-Q / P00-05-R1 — Corrected Fault-Tolerant Quantum vs. CPU Resource Cost Model

Source code: `src/qpu_cost_model_r1.py` | Raw data: `data/qpu_cost_r1.csv` | Run log: `logs/qpu_cost_model_r1.log`

## 1. Corrections Applied Over P00-05 (Closing Blockers 4 & 5)
1. **BHMT Exact Counting Query Complexity**: Replaced P00-05's erroneous Grover search count $\frac{\pi}{4}2^{n/2}$ with BHMT (2002) Theorem 13: $Q_{\text{exact}} = \Theta(\sqrt{(M+1)(N-M+1)})$, evaluated across $M=1$ (best-case $\sim 2\pi \cdot 2^{n/2}$), $M=2^{n/2}$ (mid $\sim 2\pi \cdot 2^{3n/4}$), and $M=N/2$ (worst-case $\sim \pi \cdot 2^n$, **zero quadratic speedup**).
2. **Surface Code QEC Spacetime Volume & Two-Level Magic-State Distillation**:
   - Reversible 3-SAT controlled-Grover oracle (Gidney temporary logical-AND): $2C$ Toffolis (clauses) $+ (C-1)$ Toffolis (AND tree) $+ (n-1)$ Toffolis (controlled diffuser) $= 12C + 4n - 8$ T-gates per call.
   - Lattice-surgery routing overhead: $1.5\times$ logical tiles (`routed_tiles`).
   - Full spacetime volume $V_{\text{ST}} = N_{\text{tiles}} \times N_{\text{cycles}}$ determines minimum odd code distance $d$ ($p_{\text{phys}}=10^{-3}, p_{\text{th}}=10^{-2}, t_{\text{cycle}}=1\,\mu\text{s}$).
   - Automatic selection between 1-level `15-to-1` distillation (`25,000` phys qubits, $p_{T1} = 3.5\times 10^{-8}$) and 2-level `(15-to-1)^2` distillation (`180,000` phys qubits, $p_{T2} \approx 1.5\times 10^{-21}$) whenever $N_T \cdot p_{T1} > 0.005$.
3. **Readout Bound Correction**: Separated Hoeffding sufficient upper bound (`5,421,748` shots) from the rigorous Le Cam / Bretagnolle–Huber minimax necessary lower bound (`402,357` shots), plus coherent QAE (`3,142` single-token / `50,266` full-256 $L_2$) and single-shot sampling (`1` shot, insufficient for BPC/mixture weights).
4. **Provenance Hygiene (Blocker 7)**: Because `rounds/gen15/` is NOT archived on GitHub `main` at commit `b868600643624dc64962a879c36a924829bdb375`, Gen-15 CPU reference figures are explicitly tagged `CONDITIONAL_UNARCHIVED_GEN15`, paired with `LOCAL_PROXY_CLEANROOM` timings measured directly in this run (`Proxy_LadderGrid_18v = 0.2998 ms`, `Proxy_LadderGrid_24v = 0.4017 ms`, `local_proxy_byte_lm = 0.000273 ms/byte`).

## 2. Key Results: `#SAT` (BHMT Exact & 1%-Approx vs. CPU)

| Workload | Mode | $d$ (Distill) | Est. Phys Qubits | CPU Time (ms) | QPU Time (ms) | Verdict |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `LadderGrid_18v` | Exact BHMT Best ($M=1$) | 25 (L2) | 356,250 | 0.4194* (Proxy: 0.300) | $9.72 \times 10^5$ | **CPU WINS ($2.3\times 10^6\times$)** |
| `LadderGrid_18v` | Exact BHMT Worst ($M=N/2$) | 29 (L2) | 417,162 | 0.4194* (Proxy: 0.300) | $2.04 \times 10^8$ | **CPU WINS ($4.9\times 10^8\times$)** |
| `LadderGrid_24v` | Exact BHMT Best ($M=1$) | 27 (L2) | 451,188 | 0.5654* (Proxy: 0.402) | $1.12 \times 10^7$ | **CPU WINS ($2.0\times 10^7\times$)** |
| `LadderGrid_24v` | Exact BHMT Worst ($M=N/2$) | 33 (L2) | 585,108 | 0.5654* (Proxy: 0.402) | $1.99 \times 10^{10}$ | **CPU WINS ($3.5\times 10^{10}\times$)** |
| `Random3SAT_50v` | Exact BHMT Best ($M=1$) | 37 (L2) | 1,483,288 | $1.50 \times 10^7$ (est) | $3.64 \times 10^{11}$ | **CPU WINS ($2.4\times 10^4\times$)** |
| `Random3SAT_60v` | Exact BHMT Best ($M=1$) | 41 (L2) | 2,092,978 | $1.50 \times 10^{10}$ (est) | $1.55 \times 10^{13}$ | **CPU WINS ($1.0\times 10^3\times$)** |
| `Random3SAT_60v` | Approx 1% Optimistic ($M=2^{30}$) | 35 (L2) | 1,574,050 | $1.50 \times 10^{10}$ (est) | $1.42 \times 10^{10}$ | **QPU Asymptotic Crossover Only** |

*\*Tagged `CONDITIONAL_UNARCHIVED_GEN15`; clean-room local proxy timings (`LOCAL_PROXY_CLEANROOM`) are even faster.*

## 3. Key Results: `Ω-LM-0.2` Byte Model ($W=1024, K=256, \varepsilon=10^{-3}, \delta=0.01$)

| Readout / QRAM Regime | Calls / Token | $d$ (Distill) | Est. Phys Qubits | CPU (ms/tok) | QPU (ms/tok) | Verdict |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Le Cam Necessary Lower** + Free QRAM | 402,357 | 27 (L2) | 267,480 | 0.031* | $1.30 \times 10^7$ | **CPU WINS ($4.2\times 10^8\times$)** |
| **Le Cam Necessary Lower** + Circuit QRAM | 402,357 | 35 (L2) | 30,520,800 | 0.031* | $1.38 \times 10^9$ | **CPU WINS ($4.5\times 10^{10}\times$)** |
| Hoeffding Sufficient Upper + Free QRAM | 5,421,748 | 29 (L2) | 280,920 | 0.031* | $1.89 \times 10^8$ | **CPU WINS ($6.1\times 10^9\times$)** |
| Coherent QAE (1 token) + Circuit QRAM | 3,142 | 31 (L2) | 23,982,048 | 0.031* | $1.92 \times 10^7$ | **CPU WINS ($6.2\times 10^8\times$)** |
| Coherent QAE (full 256 $L_2$) + Circuit QRAM | 50,266 | 33 (L2) | 27,152,352 | 0.031* | $3.26 \times 10^8$ | **CPU WINS ($1.1\times 10^{10}\times$)** |
| 1-Shot Sampling Only + Circuit QRAM | 1 | 23 (L1) | 13,127,272 | 0.031* | 1,130 | **CPU WINS ($3.6\times 10^4\times$)** |

**Conclusion**: Even under the **strict Le Cam necessary lower bound** or **1-shot sampling** (which cannot compute BPC or mixture weights), fault-tolerant QPU hardware loses to CPU by $10^4\times$–$10^{10}\times$. Classical-first architecture remains the only scientifically justified route for PROJECT Ω.
