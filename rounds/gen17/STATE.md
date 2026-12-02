# PROJECT Ω / Gen-17 — STATE

- **Round**: `Gen-17` (Mainline 1: Post-Transformer AI Architecture — `Ω-UQM-Gen17` / Adaptive Quotient-Graph Machine)
- **Date**: `2026-12-02`
- **Baseline GitHub Commit**: `5bcdf6019b9faf48ac9371310d48f91de174f026` (`yfei7131-source/-`, `main` branch; **unmodified**)
- **Inherited History**: `PROJECT_STATUS.md`, `ROADMAP.md` (V2.0), `rounds/gen16`, `quantum/p00-05-r2` (paused; quantum models not used as hardware justification), and `hardware/h00-01/GEMINI_TASK.md`. Previously passed tests inherited without redundant re-execution (except targeted regression on `T1`/`T4`/`T5`).
- **Execution Environment**: Python `3.11.2`, NumPy `2.1.3`, SciPy `1.15.2`, SymPy `1.13.3`, Pandas `2.2.3`, Matplotlib `3.10.1`, mpmath `1.3.0` on `Linux-6.12.105+-x86_64-with-glibc2.36` (CPU-only offline sandbox; no CUDA; no physical RAPL sensors — **能耗尚未实测**).

## 1. Gen-17 Task-by-Task Execution Summary
1. **Generality, Unknown Grammars & Long-Chain OOD (`src/omega_uqm_gen17.py`, `src/ood_benchmarks_gen17.py`)**:
   - Introduced **Associative Transition Graph Quotient (ATQ)**: an $O(1)$ episode-scoped causal directed graph $u \xrightarrow{\text{sep}} v$ induced dynamically from any recurring non-alphanumeric separator (zero hardcoded delimiters).
   - **Legacy Regression**: Fixed Gen-16's `13.6%` `T5_3Hop_MultiStep` conflict (`86.4%` $\to$ **`100.0%`** full 5-byte rollout across 5 seeds; `NoATQ` ablation stays at `88.0%`).
   - **Independent OOD Suite (`OOD_1`–`OOD_5`, 5 seeds, full multi-step exact match)**: `OmegaUQM_Gen17_Full` achieved **`100.0%`** on `OOD_1` (unseen `@`/`|` delimiters + multi-char keys), **`100.0%`** on `OOD_2` (6-hop shuffled length extrapolation from 2-hop), **`100.0%`** on `OOD_4` (unlabeled multi-task interleaved stream), **`100.0%`** on `OOD_5` (unknown procedural rewrite), and **`0.0%`** on `OOD_3` (variable-length 3–5 byte copy across 32-byte distractors — **honest failure retained**, overall OOD average `80.0%`).
2. **Open Real Text & Strong Fair Baselines (`data/part1_open_real_text_gen17.csv`)**:
   - Eliminated synthetic repeated Chinese templates; benchmarked 3 strictly disjoint real corpora (`Real_English_Prose`, `Real_Python_Code`, `Real_C_Headers`; `Open_Chinese_NL` explicitly marked `BLOCKED_OFFLINE_NO_OPEN_ZH_CORPUS`).
   - Evaluated 8 models including `Untrained_Graph_Template`, `LZ77_Retrieval`, `Strong_PPMD`, `Optimized_CTW`, and `ModernSmallTransformerCPU` (Pre-LN + 2-Head + SiLU FFN + Copy Gate) under **two separate budgets** (`Budget_A_EqualTime` 120 steps vs `Budget_B_Extended` 320 steps).
   - `OmegaUQM_Gen17_CoherentMix` beat all baselines on **6/6** Frozen & Online real-text cells (`Real_English_Prose`: `2.3561 / 1.9932`, `Real_Python_Code`: `4.2343 / 2.6801`, `Real_C_Headers`: `2.7658 / 2.0042`), confirming net BPC gain of `CoherentPhaseMix` (`-0.071` to `-0.162 BPC` frozen; `-0.036` to `-0.046 BPC` online) at a `3.8x–4.6x` Python eval latency trade-off.
   - Checkpoint `checkpoints/omega_uqm_gen17_python_code.json` (`1.38 MB`) verified bit-exact (`abs_diff = 0.0`).
3. **Hard Resource Guard Fixes & Training Optimization (`src/resource_guard_gen17.py`, `tests/test_gen17_suite.py`)**:
   - Closed **Nested-Object Memory Bypass** via cycle-safe recursive `deep_object_bytes()` (`DeepByteBoundedLRU` rejected `365,414 B` nested object that Gen-16 shallow accounting estimated at `212 B`).
   - Closed **Post-Timeout Continued Operations** via zero-stride `time.monotonic_ns()` check + sticky `tripped` latch (`0` post-timeout ops executed).
   - Verified OS-level subprocess `RLIMIT_AS=256 MB` (`ru_maxrss = 30.7 MB`) and achieved **`2.99x`** real training speedup on 18 KB Python code (`7,951.8 ms` Gen-16 $\to$ `2,662.7 ms` Gen-17 uninstrumented `cProfile`).
4. **Versioned Ω-H / H00-01 Workload IR & Profiling (`data/omega_h_workload_ir_gen17_v1.json`, `OMEGA_H_INTERFACE_GEN17.md`)**:
   - Exported measured operator calls, wall-clock, Python heap vs OS `VmHWM`, working set, memory layout, precision, `cProfile` top-12 hotspots, and conditional CNF (`LadderGrid_16v/24v` exact `int` + `Random3SAT_18v`).

## 2. Governance & Honesty Boundaries
- `Ω-UQM-Gen17` remains a **candidate architecture** (not frozen; not a claim of universal originality or superiority over large GPU Transformers).
- No Agent development started; no training/inference hardware frozen; no `main` edits; all failures (`OOD_3 = 0.0%`, `CoherentMix` latency cost, non-conversational raw generation, offline Chinese corpus blocker, unmeasured energy) preserved transparently.
