# PROJECT Ω / Gen-20 — Falsifications, Honest Failures & Boundaries

1. **Remaining `60.0%` Abstention on `Blind_1_Deep_Compositions` Under `max_evals = 1,800`**:
   - While Wake-Sleep library abstraction lifted equal-budget exact EOS **`16.3x`** (`2.4% -> 39.2%`, `98.0%` conditional accuracy), 3 of the 5 deeper blind rules (e.g., `(x^2 + y^2) + 2*x`, `max(x^2, 3*y) + 1`) still exhausted the `1,800`-eval budget and abstained (`60.0%` abstention, `0.8%` wrong rate). Solving deeper depth-3/4 compositions requires binary/higher-order abstractions (not just unary `$0` macros) or neural/probabilistic search guidance.
2. **Out-of-Basis Cubic Modular Laws (`Blind_4_OutOfBasis_Cubic_Boundary = 0.0%` Predictive Coverage)**:
   - On `(x^3 + y^3 + 5*x*y) % 19`, all OE synthesizers achieved **`100.0%` honest abstention (`0.0%` hallucinations)** vs `Modern_Small_TF`'s `94.0%` hallucinations, **but `0.0%` predictive coverage** (prime `19` and cubic depth exceed the elementary basis/budget).
3. **Frozen `Real_Python_Code` BPC vs. `LZ77` (`4.5107` vs `4.2911`)**:
   - `OmegaLPM_Gen20_LM_Coherent` beats all baselines on 3/3 Online real domains (`1.9949`, `2.6807`, `2.0019`) and Frozen English (`2.4080`) & C Headers (`2.8527`), but still trails `LZ77` on Frozen `Real_Python_Code` (`4.5107` vs `4.2911`).
4. **Non-Conversational Raw Text Generation (`data/raw_generation_samples_gen20.txt`)**:
   - Raw byte-LM generation remains local syntactic continuation, not semantic dialogue.
5. **Offline Environmental Blockers**:
   - `Open_Chinese_NL`: `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS`.
   - External frameworks (`torch`/`jax`) unavailable offline; physical hardware energy unmeasured (**能耗尚未实测**).
