# PROJECT Ω / Gen-21 — Falsifications, Honest Failures & Boundaries

1. **Equal-CPU-Time Regression of Unconditional Binary Macros on Mixed Tasks with MITM (`data/part3_equal_cpu_budget.csv`)**:
   - Under `Regime B` (`max_cpu_ms = 12.0 ms/ep`, `max_evals = 500,000`) across `B1–B6` (560 math episodes), `Gen21_Full_OmegaLPM` achieved **`77.3% ± 1.7%` (`433/560`, `4.53 ms/ep`)**, slightly **trailing** `Gen21_MITM_Only` at **`78.9% ± 1.3%` (`442/560`, `3.13 ms/ep`)** (`-1.6 pp`, `+1.40 ms/ep`).
   - **Root Cause**: Unconditionally applying binary macro `LIB_2` across $16 \times 16 = 256$ frontier pairs at every depth burns CPU time on tasks that do not use `LIB_2` (`B1` 3-arg and `B6` negative control), offsetting its massive `+37.0 pp` advantage on `B2_Unseen_Subroutine_Composition` (`79.0%` vs `42.0%`).
   - **Implication**: Architecture MUST remain **HOLD / NOT FROZEN** until adaptive per-episode library gating (or neural/statistical macro-relevance scoring) eliminates negative transfer under real CPU budgets.

2. **Negative Transfer on No-Shared-Structure Negative Control (`B6_NoSharedStructure_NegControl`)**:
   - Without MITM (`Regime A`, `1,800` evals): `Gen21_NoLib_NoMITM` solves **`81.0%`**, whereas `Gen21_MultiParamLib_Only` drops to **`21.0%`** (`-60.0 pp` negative transfer!) and `Gen21_UnaryLib_Only` drops to `60.0%` (`-21.0 pp`).
   - With MITM: negative transfer shrinks sharply (`86.0% -> 80.0%`, `-6.0 pp`), but is still non-zero.
   - `Gen21_RandomLib_EqualCap` collapses to `23.0%` (Regime A) and `4.1%` (Regime B), confirming that unaligned macros actively harm search efficiency.

3. **Out-of-Basis Hard Cubic Modular Boundary Remains `0.0%` Predictive Coverage**:
   - On Gen-20's `Blind_4_OutOfBasis_Cubic_Boundary` and Gen-21's 5th rule in `B3_Depth_Extrapolation` (`(x^3 + y^3 + 5xy) % 19`), `Gen21_Full_OmegaLPM` solves the other 4 depth-4/5 rules (`v0^3 + v1^2`, `v0^3 + 3*v1`, etc.) at `100%`, **but achieves `0.0%` predictive coverage (`100.0%` honest abstention, `0.0%` wrong)** on `(x^3 + y^3 + 5xy) % 19`. Abstention is NOT counted as success.

4. **Remaining Non-Zero Wrong Predictions (`3/680 = 0.44%` in Regime A; `2/125 = 1.6%` on Gen-20 Deep125)**:
   - Even with MDL gain threshold `>= 4.5 bits` and minimal-cost uniqueness check, 2–3 episodes across 680 solvable tasks admitted a low-cost spurious modular/arithmetic coincidence on 6 demo points that disagreed on the 7th query point (`ECE = 0.0130`, `Brier = 0.0088`).

5. **Byte-Level Language Model Still NOT Unified & Trails `LZ77` in Frozen Python Code**:
   - `FastStrongPPMD + CoherentPhaseMix` beats `LZ77` on Online isolated Python stdlib (`2.8852` vs `3.4352` BPC), **but still trails `LZ77` in Frozen mode (`3.5694` vs `3.1168` BPC)**.
   - Byte-LM state space remains structurally separate from episodic AST/Span/ATQ induction (`NOT YET UNIFIED`).

6. **Offline Environmental & Hardware Blockers**:
   - `Open_Chinese_NL`: `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS`.
   - `Modern_Small_Transformer_Baseline`: `BLOCKED_OFFLINE_NO_TORCH_FRAMEWORK`.
   - Physical energy / power consumption: **能耗尚未实测** (no RAPL/power sensors in offline CPU sandbox).
