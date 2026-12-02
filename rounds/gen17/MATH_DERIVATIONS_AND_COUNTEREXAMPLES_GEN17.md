# PROJECT Ω / Gen-17 — Mathematical Derivations & Audit Counterexamples

## §1. Unbounded-Range Associative Transition Graph Quotient (ATQ)

### Motivation (Fixing Gen-16's Finite-Window & Symbol-Collision Limits)
In Gen-16, `OmegaUQM` combined fixed-length suffix anchors ($L \in \{2,3,4\}$) with stabilizer-subgroup role patterns ($L \in \{4..12\}$). Two fundamental mathematical limitations arise:
1. **Finite-Horizon Blindness**: Any $k$-hop relational chain over shuffled edges of total span $> 12$ bytes (e.g., `OOD_2_LengthExtrap_6Hop_Shuffled`, span $\approx 75$ bytes) cannot be captured by a fixed $L \le 12$ local role window.
2. **Prefix-Character Collision (`T5_3Hop` 13.6% failure)**: Byte-level `exact_2` matching (`N>`) cannot distinguish a standalone variable `N` from the trailing byte of a multi-character keyword `CHAIN`.

### Definition (Causal Associative Transition Quotient $\mathcal{Q}_{\text{ATQ}}$)
Partition the causal episode stream $x_{1:t}$ at non-alphanumeric delimiter bytes $d \in \Sigma_{\text{syn}}$ into maximal variable-length alphanumeric spans $u_1, u_2, \dots \in \Sigma_{\text{var}}^+$. Every contiguous triple $(u_i, d_i, u_{i+1})$ induces a typed directed edge in an episode-scoped transition graph:
$$\mathcal{G}_t = \big\{(d_i, u_i) \mapsto u_{i+1}\big\}.$$
At query state $(u_{\text{prev}}, d_{\text{prev}}, p_{\text{cur}})$ (where $p_{\text{cur}} \in \Sigma_{\text{var}}^*$ is the partial prefix currently being emitted):
1. **Target Initiation ($p_{\text{cur}} = \emptyset$)**: Retrieve $v = \mathcal{G}_t(d_{\text{prev}}, u_{\text{prev}})$ and emit $v[0]$.
2. **Multi-Byte Continuation ($p_{\text{cur}} \neq \emptyset, v \text{ starts with } p_{\text{cur}}$)**: Emit $v[|p_{\text{cur}}|]$.
3. **Multi-Hop Chain Continuation ($p_{\text{cur}} = v$ and $(d_{\text{prev}}, v) \in \operatorname{dom}(\mathcal{G}_t)$)**: Emit $d_{\text{prev}}$, advancing the causal cursor to $(v, d_{\text{prev}}, \emptyset)$ for unbounded $k$-hop rollout.

### Proposition 1 (Strict Separation from Untrained Graph Query)
- On pure graph/KV queries (`OOD_1`, `OOD_2`, `T5`), `Untrained_Graph_Template` and `OmegaUQM_Gen17_Full` both achieve `100.0%`.
- On **compositional algebraic/procedural rewrites** (`OOD_5_Procedural_Rewrite`: `(a#b)&c=>b&c#a`, `T4`: `(a+b)*c=a*c+b*c`) and **open real natural language/code**, `Untrained_Graph_Template` scores **`0.0%`** on `OOD_5` and `4.98–5.91 BPC` on open text, whereas `OmegaUQM_Gen17` unifies `ATQ` + `Stabilizer Role Quotient` + `StrongPPMD` under a single MDL-Bayes variational gate to achieve **`100.0%` on `OOD_5`** and **`2.36 / 4.23 / 2.77 BPC`** on open real text.

---

## §2. Verified Audit Counterexamples (Closing Gen-16 Resource Bugs)

### Counterexample 1 (Nested-Object Memory Bypass)
- **Defect in Gen-16 `ByteBoundedLRU`**: `_estimate_size` computed `96 + len(key) + len(val)*48 + 64` (depth-1 only).
- **Constructed Counterexample (`tests/test_gen17_suite.py::test_1`)**: `val = {"inner": list(range(10000))}`.
  - Gen-16 shallow estimate: **`212 bytes`** (passes a `4,096 B` budget!).
  - True recursive size (`deep_object_bytes`): **`365,414 bytes`** (**`1,723x` underestimate!**).
- **Gen-17 Fix**: Cycle-safe recursive `deep_object_bytes()` immediately rejects the insertion (`used_bytes == 0`, verified invariant `verify_true_deep_bytes() <= max_bytes`).

### Counterexample 2 (Post-Timeout Continued Operations)
- **Defect in Gen-16 `RuntimeResourceGuard`**: Wall-clock check ran only when `(self.checks & 63) == 0`, allowing up to 63 unguarded operations after deadline expiry.
- **Constructed Counterexample (`tests/test_gen17_suite.py::test_2`)**: Set `max_wall_ms = 1.0`, sleep `3.0 ms`, attempt 10 consecutive `charge(1)` calls.
- **Gen-17 Fix**: Every `charge()` checks `time.monotonic_ns() >= self.deadline_ns` BEFORE incrementing `self.ops` and latches `self.tripped = True`. Verified **`0` post-timeout operations** executed.

---

## §3. Net-Gain Verification of `CoherentPhaseMix` (Bhattacharyya Superposition)
For $p_{\text{coh}}(x) \propto \big(\sqrt{1-\alpha}\sqrt{p_{\text{lit}}(x)} + \sqrt{\alpha}\sqrt{p_{\text{ptr}}(x)}\big)^2$, across all 3 open real non-template corpora (`data/part1_open_real_text_gen17.csv`):
- `Real_English_Prose`: `-0.0712 BPC` (Frozen), `-0.0363 BPC` (Online)
- `Real_Python_Code`: `-0.1615 BPC` (Frozen), `-0.0433 BPC` (Online)
- `Real_C_Headers`: `-0.1156 BPC` (Frozen), `-0.0463 BPC` (Online)
Net BPC gain is strictly positive on **6/6** real-text cells (retained as an optional high-accuracy mode with explicit `3.8x–4.6x` Python eval latency trade-off documented).
