# PROJECT Ω / Gen-21 — Mathematical Derivations, Complexity Analysis & Prior Art

## §1. Multi-Parameter Plotkin Anti-Unification (LGG) with Variable-Binding Consistency
Let $\mathcal{T}_{\text{wake}} = \{e_1, \dots, e_K\}$ be generalized $k$-ary ASTs over positional variables $\{v_0, \dots, v_{k-1}\}$, elementary constants $\{1, 2, 3\}$, and elementary basis $\mathcal{B}_0 = \{\text{add}, \text{sub}, \text{mul}, \text{max}, \text{xor}, \text{mod}\}$.

For any two non-trivial subtrees $t_1, t_2$, their **Plotkin Least General Generalization** $\text{lgg}(t_1, t_2)$ is defined recursively with a shared binding map $\phi: \text{AST} \times \text{AST} \to \{\$0, \$1, \dots\}$:
$$\text{lgg}(t_1, t_2) = \begin{cases} t_1 & \text{if } t_1 = t_2, \\ f(\text{lgg}(a_1, b_1), \dots, \text{lgg}(a_r, b_r)) & \text{if } t_1 = f(a_1, \dots, a_r),\; t_2 = f(b_1, \dots, b_r), \\ \phi(t_1, t_2) & \text{otherwise (reusing existing } \$i \text{ if } (t_1, t_2) \in \text{dom}(\phi)\text{).} \end{cases}$$
Reusing $\phi(t_1, t_2)$ preserves **variable-binding equality constraints** (e.g., $\text{lgg}(\text{mul}(v_0, v_0), \text{mul}(v_1, v_1)) = \text{mul}(\$0, \$0)$ of arity 1, rather than the over-general binary $\text{mul}(\$0, \$1)$). Applying left-to-right preorder $\alpha$-canonicalization and commutative argument ordering yields a unique canonical template $T(\$0, \dots, \$(a-1))$.

### Exact Iterative 2-Part MDL Compression Gain
Unlike Gen-20's approximate frequency formula, Gen-21 computes the **exact** 2-part MDL bit delta by bottom-up folding every non-overlapping match of $T$ across $\mathcal{T}_{\text{wake}} \to \mathcal{T}'_{\text{wake}}$:
$$\Delta\text{MDL}(T) = b_{\text{node}} \cdot \left(\sum_{e \in \mathcal{T}_{\text{wake}}} |e| - |T| - \sum_{e' \in \mathcal{T}'_{\text{wake}}} |e'|\right).$$
Iterating greedy admission + corpus rewriting enables **hierarchical multi-parameter subroutines**: on Gen-20's exact 10 Wake tasks, Round 1 admits `LIB_0($0) := mul($0, $0)` (`+5.0` bits), Round 2 admits `LIB_1($0) := add($0, $0)` (`+5.0` bits), and Round 3 anti-unifies the rewritten corpus into the **binary hierarchical subroutine** `LIB_2($0, $1) := add(LIB_1($0), add($0, $1))` (`+7.5` bits, computing $3 \cdot \$0 + \$1$).

## §2. Search Complexity: Memoized OE, Euclidean Congruence & Group-Inverse MITM
1. **O(1)-Per-Node Signature Memoization**:
   Gen-20 recursively re-evaluated full ASTs of size $|e|$ across $m$ samples per candidate, costing $O(|e| \cdot m)$ primitive ops per registration (making Gen-20's Wake-Sleep library `18.4%` slower in real CPU time than NoLibrary despite `17.7%` fewer candidate evaluations). By caching the exact signature vector $S(e) = (e(\mathbf{x}_1), \dots, e(\mathbf{x}_m)) \in \mathbb{Z}^m$ in the OE bank, combining $(e_1, e_2)$ via any binary primitive executes strictly $m$ primitive ops ($O(m)$ independent of AST depth), cutting Wake-Sleep training CPU by **104×** (`1,159.2 ms -> 11.1 ms`).
2. **Euclidean Congruence Discovery (Zero Hardcoded Primes)**:
   For any candidate signature $S = (s_1, \dots, s_m)$ and non-negative target $T = (t_1, \dots, t_m)$, a modular law $e(\mathbf{x}_i) \equiv t_i \pmod p$ holds if and only if $p \mid (s_i - t_i)$ for all $i$, i.e.:
   $$p \mid g := \gcd_{i=1}^{m} |s_i - t_i| \quad \text{with } p > \max_i t_i.$$
   Computing $g$ via Euclid's algorithm discovers arbitrary unseen moduli (`19`, `23`, etc.) in $O(m \log \max|s_i|)$ with **zero hardcoded prime list**.
3. **Group-Inverse Meet-in-the-Middle (MITM)**:
   Let $\mathcal{B}_d$ be the OE bank of distinct signatures reachable up to depth $d$. Naive bottom-up synthesis requires $O(|\mathcal{B}_d|^2)$ binary combinations to reach depth $2d$. For any invertible/group operator $\odot \in \{+, -, \times, \oplus\}$ (and additive group $\mathbb{Z}_p$), checking whether $\exists e_2 \in \mathcal{B}_d$ such that $S(e_1) \odot S(e_2) = T$ reduces to an $O(1)$ hash lookup of $T \odot^{-1} S(e_1)$ in $\mathcal{B}_d$:
   $$\text{Complexity}(2d) : O(|\mathcal{B}_d|^2) \longrightarrow O(|\mathcal{B}_d|).$$
   This square-root reduction doubles reachable AST depth at the same candidate budget, explaining the superadditive jump on Gen-20's 125 deep tasks (`42.4%` MultiParamLib-only, `43.2%` MITM-only $\to$ `82.4%` combined).

## §3. Branching-Factor & Negative-Transfer Trade-Off (Formal Failure Condition)
Let $|\mathcal{L}_1|, |\mathcal{L}_2|$ be the number of unary and binary learned subroutines, and $F$ be the active frontier width. Unconditional expansion adds $|\mathcal{L}_1| F + |\mathcal{L}_2| F^2$ candidates per depth, each executing $c_{\text{body}} \cdot m$ primitive ops (where $c_{\text{body}} \ge 1$). On tasks sharing structure with $\mathcal{L}$ (e.g., `B2`, `Deep125`), depth collapse $d \to d - \Delta d$ exponentially outweighs the $O(|\mathcal{L}_2| F^2)$ overhead. On **no-shared-structure tasks** (`B6_NoSharedStructure_NegControl`) or **under tight CPU budgets with MITM** (`Regime B`), unconditional binary-macro expansion incurs a measurable CPU and accuracy tax (`B6`: `81.0% -> 21.0%` without MITM; `Regime B` mixed `B1–B6`: `78.9% -> 77.3%` with MITM). Thus, **identifiability of library relevance** (adaptive per-episode macro gating) is a necessary condition for uniform equal-CPU net gain.

## §4. Zero-Preset 2-Part MDL Record-Boundary Induction
Given an arbitrary UTF-8 prompt $s$, candidate record delimiters $d$ are mined directly from recurring non-word spans and bracketed tags in $s$ (zero preset list). A valid partition $(d, q_{\text{sep}}) \mapsto \{(L_i, R_i)\}_{i=1}^{n}, Q$ is scored by 2-part MDL:
$$\text{Score}(d) = \underbrace{3 n \cdot |T_{\text{shared}}|}_{\text{template compression}} + \underbrace{\text{Align}(L_{1..n}, Q)}_{\text{skeleton uniformity}} - \underbrace{(2 + 0.5|d|)}_{\text{delimiter code}} - \underbrace{1.5 \sum_{i=1}^{n} |R_i|}_{\text{RHS residual}}.$$
Factoring trailing delimiter tokens (such as `<SEP>` or `【分隔】`) out of $n$ demo RHS strings into $d$ strictly lowers total description length by $(1.5n - 0.5)|d|$ bits. Near-ties between structurally conflicting partitions trigger `AMBIGUOUS_SEPARATOR` abstention.

## §5. Unification Hypothesis vs. Modular Routing (Honest Assessment)
- **Episodic Symbolic Channels (`SpanProgramGen21`, `k-ary OE/MITM ArithAST`, `CycleSafeBoundedATQ`)** share a common `UnifiedHypothesis` IR, 2-part MDL Bayes-factor scoring ($\Delta\text{MDL}$ bits), calibrated posterior confidence $p = \sigma(0.5(\Delta\text{MDL} - \tau))$, and a single `enforce_output_byte_budget()` exit gate.
- **Byte-Level Open-Text LM (`FastStrongPPMD + CoherentPhaseMix`)** still operates on an independent suffix-trie state space and is **NOT YET UNIFIED** with episodic program induction.

## §6. Honest Prior-Art Attribution
- **Established Foundations**: Plotkin anti-unification / LGG (Plotkin 1970), Observational-Equivalence bottom-up synthesis (Udupa et al. 2013; Albarghouthi et al. 2013), Wake-Sleep library learning / DreamCoder & Stitch (Ellis et al. 2021; Bowers et al. 2023), Meet-in-the-Middle / Bidirectional synthesis (Alur et al. 2013; Lee et al. 2018), 2-part MDL (Rissanen 1978), PPMD (Howard 1993).
- **Gen-21 Concrete Engineering & Scientific Contributions**: (1) Uncovering Gen-20's hidden CPU-cost inversion via primitive-op instrumentation; (2) Combining multi-parameter Plotkin anti-unification, signature-memoized $k$-ary OE, zero-prime Euclidean GCD congruence, and group-inverse MITM inside a resource-hardened CPU-only runtime; (3) Zero-preset 2-part MDL unknown separator induction closing `~`/`###`/UTF-8; (4) Controlled equal-candidate AND equal-CPU-time ablations exposing the exact negative-transfer boundary of unconditional binary-macro expansion.
