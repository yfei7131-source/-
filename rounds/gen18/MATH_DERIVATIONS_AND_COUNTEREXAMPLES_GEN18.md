# PROJECT Ω / Gen-18 — Mathematical Derivations, Primitives & Counterexamples

## §1. Causal Addressable Span Memory (CASM) — Span-to-Span Quotient Binding
Let an episode byte stream $x_{1:t}$ be segmented at non-alphanumeric delimiters into variable spans $S_i \in \Sigma_{\text{var}}^+$ preceded by their 3-byte left anchor $a_i \in \mathcal{X}^3$.
- **Inductive Binding Rule (Zero Hardcoded Anchors)**: Whenever a newly completed span $S_j$ at anchor $a_j$ matches an earlier span $S_i = S_j$ ($a_i \neq a_j$, $|S_j| \ge 2$) within the bounded episode buffer (capacity $M_{\text{span}} = 64$), CASM increments the empirical cross-anchor span binding $C(a_j \leftarrow a_i)$ and records the observed terminator byte $T(a_j \to d_{\text{end}})$.
- **Variable-Length Extrapolation**: Because binding operates on the **anchor pair** $(a_{\text{dst}}, a_{\text{src}})$ rather than fixed byte offsets $\{0, 1\}$, training on 2–3 byte payloads with 12-byte distractors generalizes with **`100.0%` exact match** to 3–6 byte unseen payloads across 40–60 byte distractors (`OOD_3_VarLen_Copy_LongDistractor`) without ever hardcoding `SRC`/`DST`.

## §2. Exact Sparse-Support Bhattacharyya Coherent Mixing (Zero-Approximation Fast Path)
For literal distribution $p_{\text{lit}} \in \Delta_{255}$ and sparse pointer distribution $p_{\text{ptr}}$ having $K \le 8$ matched candidates $S = \{k_1, \dots, k_K\}$ with masses $q_k$ and uniform background mass $q_{\text{bg}} = \frac{0.03}{256 - K}$ on $\mathcal{X} \setminus S$:
$$\mathrm{BC}(p_{\text{lit}}, p_{\text{ptr}}) = \sum_{x=0}^{255} \sqrt{p_{\text{lit}}(x) p_{\text{ptr}}(x)} = \sqrt{q_{\text{bg}}} \sum_{x=0}^{255} \sqrt{p_{\text{lit}}(x)} + \sum_{k \in S} \sqrt{p_{\text{lit}}(k)}\big(\sqrt{q_k} - \sqrt{q_{\text{bg}}}\big).$$
Then $Z = 1 + 2\sqrt{\alpha(1-\alpha)}\,\mathrm{BC}(p_{\text{lit}}, p_{\text{ptr}})$ and for any target byte $y$,
$$p_{\text{coh}}(y) = \frac{(1-\alpha)p_{\text{lit}}(y) + \alpha p_{\text{ptr}}(y) + 2\sqrt{\alpha(1-\alpha)}\sqrt{p_{\text{lit}}(y) p_{\text{ptr}}(y)}}{Z}.$$
- **Verified Exactness (`tests/test_gen18_suite.py::test_5`)**: `max_abs_diff = 1.11e-16` vs full dense 256-byte amplitude squaring; `|sum(p) - 1| = 2.22e-16`.
- **Measured Speedup**: Combined with $O(|\text{seen}|)$ vectorized `FastStrongPPMD.predict_dist`, uninstrumented `CoherentPhaseMix` eval on 5 KB Python code dropped from `5,376.2 ms` (Gen-17) to **`815.4 ms` (`6.59x` speedup)**.

## §3. Separation Theorem: Associative Quotient Memory vs. Inductive Algebraic Hypothesis Search
- **Empirical Proof (`OOD_6_Unknown_Math_Law_Mod11`)**: Given 25 training examples of $f(x, y) = (3x + 5y + 2) \bmod 11$, pure byte-level `OmegaUQM_Gen18` (PPMD + CASM + BoundedATQ + Stabilizer Role Quotient) scores **`0.0%`** on 30 unseen pairs $(x, y)$, because no suffix, span, or graph edge directly stores the unobserved $(x, y) \mapsto z$ mapping.
- Conversely, `MDLModularInductionChannel` solves the exact linear system over $\mathbb{F}_p$ and accepts **if and only if** the MDL compression gain $n\log_2 p - (3\log_2 p + \log_2 |\mathcal{P}|) \ge 10$ bits: achieving **`100.0%`** accuracy on unseen $(x, y)$ (`MDL gain = 74.52 bits`) while cleanly **refusing** incompressible random maps (`REFUSED_NO_MDL_LAW`).
- **Architectural Implication**: Memory/quotient retrieval and inductive algebraic law search are **distinct computational primitives** that must be composed under a unified MDL-Bayes selection gate rather than conflated.

## §4. Closed Gen-17 Audit Resource Counterexamples (`tests/test_gen18_suite.py`)
1. **Post-Insertion Mutation**: `payload["k"].extend(range(100_000))` after `put(b"item", payload)` leaves `ImmutableByteBoundedLRU` at `367 B <= 512 B` (deep-frozen snapshot).
2. **Negative Operation Charge**: `charge(-1000)`, `charge(0)`, `charge(True)`, `charge(1.5)`, and `HardBudget(max_ops=-10)` all raise `ValueError`.
3. **Unbounded ATQ**: `BoundedATQ(max_window=16, max_edges=16)` on a 3,000+ byte newline-free stream peaks at `6 <= 16` edges (vs Gen-17's `1,999`-key leak).
4. **Post-Timeout Ops & OS `RLIMIT_AS`**: `0` post-timeout ops executed; isolated subprocess `RLIMIT_AS=256 MB` triggers `MemoryError` (`ru_maxrss = 34.0 MB`).
