# PROJECT Ω / Gen-18 — Falsifications, Honest Limitations & Blockers

1. **Pure Byte-Level `OmegaUQM_Gen18` Fails Latent Modular Arithmetic (`OOD_6 = 0.0%`)**:
   - Without an explicit algebraic hypothesis-search channel (`MDLModularInductionChannel`), byte-level quotient/span/graph memory achieves `0.0%` on unseen `(x, y)` pairs of `(3x + 5y + 2) mod 11`. This confirms that associative memory alone cannot induce latent mathematical laws.
2. **Long-Range Real Python Identifier Copy Trade-Off (`48.4%` vs `LZ77` `100.0%`)**:
   - On 40 real identifiers repeated 50–300 bytes earlier in `zipfile.py`, `OmegaUQM_Gen18_CoherentMix` (`48.4%`) beats `FastStrongPPMD` (`41.9%`) and `ModernSmallTransformerCPU` (`3.2%–6.5%`), **but** trails pure `LZ77_Retrieval` (`100.0%`) and `Untrained_Graph_Template` (`100.0%`) because the MDL-Bayes gate keeps $\alpha$ conservative on frequent seen 3-byte prefixes to protect overall BPC (`4.2502` vs `LZ77` `4.2911` frozen, `2.6711` vs `4.1985` online).
3. **CASM Scope Limitation (Requires Observed Anchor Binding)**:
   - `CausalSpanMemory` achieves `100.0%` on `OOD_3` (`KEY:`/`OUT:` with 40–60B distractors and 3–6B payloads) when `KEY:` $\to$ `OUT:` was seen in training. If **both** anchor names are completely unseen at test time with zero training examples of the binding pair, CASM cannot know which earlier span to copy without an explicit prompt instruction.
4. **Small-Scale CPU Transformer Comparison Scope**:
   - `ModernSmallTransformerCPU` (`d_model=48, d_ff=96, 2-head`, Budget A 120 steps / Budget B 320 steps) is a small pure-NumPy model trained for 3–10 seconds on 14–18 KB corpora. Beating it does **not** imply superiority over large GPU-trained Transformers.
5. **Non-Conversational Raw Generation (`data/raw_generation_samples_gen18.txt`)**:
   - Raw greedy generation remains local syntactic continuation, not open-ended semantic conversation.
6. **Offline Environmental Blockers**:
   - `Open_Chinese_NL`: `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS` (synthetic repeated templates remain banned).
   - External frameworks (`torch`/`jax`) unavailable offline.
   - Physical hardware energy unmeasured (**能耗尚未实测**).
