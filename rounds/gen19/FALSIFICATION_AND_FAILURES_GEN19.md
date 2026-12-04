# PROJECT Ω / Gen-19 — Falsifications, Honest Failures & Boundaries

1. **Out-of-DSL Mathematical Laws (`Blind_6_OutOfDSL_Quadratic = 0.0%` Predictive Coverage)**:
   - On $f(x, y) = (x^2 + 3y^2) \bmod 17$, `OmegaPQM_Gen19_Full` achieved **`100.0%` honest abstention (`0.0%` hallucinations)**, vs `87%–95%` wrong guesses by baselines — **but `0.0%` predictive accuracy**, proving that our depth-2 arithmetic DSL is **NOT** universal rule induction. Extending to general polynomial/recursive programs requires compositional library learning (e.g., DreamCoder-style wake-sleep abstraction) without blowing up search time.
2. **Narrow-Range Sample Under-Identification in `Blind_2` (`13.6%` Conservative Abstention)**:
   - On `Blind_2_Unknown_Compositional_Arith`, `OmegaPQM_Gen19_Full` achieved **`86.4%` exact EOS** and **`0.0%` wrong guesses**; the remaining `13.6%` abstained because 6 random draws of `(2x + y + 1) % 11` occasionally fell in a narrow output span where `null_bits - prior_bits < 5.0` bits.
3. **Frozen `Real_Python_Code` BPC Regression vs. `LZ77` (`4.5107` vs `4.2911`)**:
   - Removing heavy per-byte role/cross-anchor tables from the raw byte-LM path yielded a **`4.6x–5.0x` speedup** (`173.2 ms` train / `162.9 ms` eval) and beat all baselines on **3/3 Online domains** (`1.9949`, `2.6807`, `2.0019`), **but** conceded `0.22 BPC` to `LZ77` on Frozen `Real_Python_Code` (`4.5107` vs `4.2911`).
4. **Non-Conversational Raw Text Generation (`data/raw_generation_samples_gen19.txt`)**:
   - Byte-LM greedy generation remains local syntactic continuation, not semantic comprehension or dialogue.
5. **Small-Scale CPU Transformer Scope**:
   - `ModernSmallTransformerCPU` (`d_model=48`, 120/320 steps on 14–18 KB corpora) is a small CPU-budget baseline; beating it does **not** prove superiority over large GPU Transformers.
6. **Offline Environmental Blockers**:
   - `Open_Chinese_NL`: `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS`.
   - External frameworks (`torch`/`jax`) unavailable offline.
   - Physical hardware energy unmeasured (**能耗尚未实测**).
