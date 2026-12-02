# PROJECT Ω / Gen-16 — Falsifications, Eliminated Mechanisms & Retained Failures

All negative results, eliminated primitives, and honest architectural limitations are preserved without cherry-picking.

## 1. Eliminated / Falsified Quantum-Inspired Mechanisms (`data/part_c_quantum_ablations_gen16.json`)
1. **`BornMPSByteChannel` (Bond Dim $\chi=4$) — ELIMINATED for General Byte LM**:
   - `Python_Code` (Frozen): `3.4510 -> 3.4511 BPC` (`delta = +0.00007`, posterior weight converged to **`0.000000`**), while adding `1,811 ms` overhead.
   - `Chinese_Tech` (Online): `1.2405 -> 1.2406 BPC` (`delta = +0.00008`, posterior weight **`0.000000`**), adding `1,131 ms` overhead.
   - **Verdict**: Low-bond-dim Born-MPS cannot compete with exact suffix-trie PPMD + $O(1)$ Suffix-Anchor on 256-byte natural corpora. **Eliminated** from `OmegaUQM_Gen16` default pipeline.
2. **`QMMWChannelGate` on Stationary Commuting Byte Streams — ELIMINATED for Standard LM Gating**:
   - On `Python_Code` (3 commuting experts: Literal, Pointer, Unigram): `QMMW` BPC = `3.38337` vs `Diagonal Hedge` BPC = `3.38337` (`delta = 0.000000`), while running **`4.21x` slower** (`100.69 ms` vs `23.90 ms`) due to $3\times 3$ Hermitian eigendecomposition per byte.
   - **Verdict**: Retained **only** for genuinely non-commuting rotated-subspace drift (`7.61x` regret reduction: `18.59` vs `141.38`), and remains a pure CPU primitive for $d \le 10^3$.

## 2. Honest Trade-Offs & Remaining Limitations of `OmegaUQM_Gen16`
1. **Training Latency Overhead**:
   - Because `OmegaUQM_Gen16` computes multi-length stabilizer-role patterns (`L=4..12`) and causal Bayesian evidence per byte during training, training time increased to `4.98–7.95 s` (vs `Strong_PPMD` `0.08–0.19 s` and `OmegaUQM_Gen15` `0.72–1.14 s`). Optimizing role-table indexing (rolling hash / Cython / Rust) is required before scaling to MB-scale corpora.
2. **Conservative Frozen BPC vs Gen-15 on EN/Code**:
   - `OmegaUQM_Gen16` beats `Strong_PPMD` on all 6/6 Frozen & Online domain cells, and beats `OmegaUQM_Gen15` on `Chinese_Tech` Frozen (`4.5087` vs `4.7643`) and Online (`1.2405` vs `1.5282`) plus `English_Prose` Online (`2.8134` vs `2.8361`), **but** is more conservative than Gen-15 on Frozen `English_Prose` (`3.4299` vs `3.1799`) and Frozen `Python_Code` (`3.4510` vs `3.1849`) because `mean_alpha_frozen` is lower (`0.018–0.041` vs `0.145–0.186`). Integrating `CoherentPhaseMix` (`-0.108 BPC`) recovers part of this gap without breaking online safety.
3. **`T5_3Hop_MultiStep` Residual 13.6% Failure Rate (`86.4%` Full Match)**:
   - On `T5_3Hop_MultiStep` (`{a}>{b};{b}>{c};{c}>{d};CHAIN:{a}>{b}>{c}>{d}`), `13.6%` of test prompts still fail multi-step rollout when test symbols happen to collide with ASCII letters inside `CHAIN` (`C, H, A, I, N` — wait: `N` IS in `te_syms = N..Z`!), causing `exact_2` on `N>` or `IN` to interfere.
4. **Non-Conversational Raw Generation (`data/raw_generation_samples_gen16.txt`)**:
   - Raw greedy generation produces locally plausible Python syntax fragments (`def mean(data): ...`), **NOT** open-ended semantic reasoning or conversational intelligence.
5. **Small-Scale CPU Transformer Caveat**:
   - `CopyTransformer_1H_CPU` (`d=32`) and `MultiHead_CopyTransformer_2H_CPU` (`d=48`) are small pure-CPU NumPy models trained for 180–220 Adam steps under equal CPU time budgets (`3–5 s`). Beating them proves CPU-budget efficiency on small/medium data, **NOT** superiority over billion-parameter GPU Transformers.
6. **Hardware Energy Unmeasured**:
   - Container lacks physical RAPL sensors (**能耗尚未实测**).
