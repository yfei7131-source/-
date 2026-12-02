# PROJECT Ω / Gen-17 — Falsifications, Failures & Honest Boundaries

All failures, negative regressions, and environmental blockers are preserved verbatim.

## 1. Genuine Reasoning Failure: `OOD_3_VarLen_Copy_LongDistractor` (`0.0%` Full Match)
- **Task**: Train on 2–3 byte payloads with 12-byte noise (`SRC:{pay}|NOISE:{12B}|DST:{pay}`); test on **3–5 byte unseen payloads** with **32-byte distractor noise** (`SRC:{pay}|NOISE:{32B}|DST:`).
- **Observed Result (`data/part2_ood_and_regression_gen17.csv`)**: **ALL 6 models scored `0.0%`** full match (`OmegaUQM_Gen17_Full = 0.0%`, `Untrained_Graph_Template = 0.0%`, `LZ77 = 0.0%`, `Strong_PPMD = 0.0%`, `Modern_Small_TF_CPU = 0.0%`).
- **Root Cause**:
  1. `cross_anchor` backward search window during training (`pos - 40`) was shorter than the test distractor distance (`~48 bytes`), AND `cross_anchor` only learned fixed offsets `0, 1` (insufficient for 3–5 byte unseen payloads after byte 2).
  2. `ATQ` did not trigger because `SRC:` and `DST:` are *different* prefixes (`SRC` $\neq$ `DST`), so `DST:` had no direct edge `(b':', b'DST')` in the episode graph.
- **Implication for Gen-18**: Solving arbitrary-length, long-distance cross-anchor copy requires **variable-length span-to-span cross-anchor binding** (binding `DST:` $\to$ `SRC:` at the span level rather than fixed byte offsets `0, 1`).

## 2. `CoherentPhaseMix` Latency Trade-Off (`3.8x–4.6x` Slower Eval in Python)
- While `OmegaUQM_Gen17_CoherentMix` strictly beat `OmegaUQM_Gen17_Linear` on **6/6** open real-text BPC cells (`-0.036` to `-0.162 BPC`), computing the full 256-byte `predict_dist` for Bhattacharyya normalization increased frozen eval time from `1.07–1.41 s` (`Linear`) to `4.72–5.38 s` (`CoherentMix`).
- **Engineering Note**: This is partly a Python loop overhead in `StrongPPMD.predict_dist` (which iterates over dicts per byte); a compiled C/SIMD implementation or sparse-support Bhattacharyya approximation is needed before enabling `CoherentMix` in low-latency paths.

## 3. `ModernSmallTransformerCPU` Budget A vs. Budget B Honesty
- Even under extended CPU training (`Budget_B_Extended`: 320 AdamW steps, `8.0–10.3 s` training), our pure-NumPy 2-head small Transformer (`d_model=48, d_ff=96`) achieved `4.77–5.68 BPC` (Frozen) and `5.22–6.62 BPC` (Online) — worse than `Strong_PPMD` (`2.54–5.04 BPC`) and `OmegaUQM_Gen17` (`2.36–4.23 BPC`).
- **Strict Scope Caveat**: This demonstrates CPU-efficiency of `Ω-UQM-Gen17` on small 14–18 KB corpora under 10-second CPU budgets; it does **NOT** demonstrate superiority over large GPU-trained Transformers on web-scale corpora.

## 4. Non-Conversational Raw Generation (`data/raw_generation_samples_gen17.txt`)
- Greedy generation on `Real_Python_Code` produces syntactically local Python fragments, **NOT** coherent semantic reasoning or conversational ability.

## 5. Offline Environmental & Instrumentation Blockers
1. **Open Chinese Natural Language Corpus**: `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS` — no genuine non-template Chinese corpus exists in the offline sandbox, and synthetic repeated Chinese templates are strictly banned in Gen-17.
2. **External Deep-Learning Frameworks**: `torch`/`jax` are not installed in the offline sandbox; `ModernSmallTransformerCPU` is implemented cleanly in pure NumPy `float64`.
3. **Physical Energy Measurement**: Container lacks RAPL hardware energy sensors (**能耗尚未实测**).
4. **Measurement Instrumentation Tax**: Enabling `tracemalloc` in `Part 1` inflated `OmegaUQM_Gen17` training wall-time (`~7.3 s`) relative to uninstrumented `cProfile` (`2.66 s`, `2.99x` faster than Gen-16's `7.95 s`). Both numbers are reported transparently.
