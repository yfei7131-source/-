# PROJECT Ω / Gen-21-R1 — STATE

- **Round**: `Gen-21-R1` (Autonomous Knowledge Invocation, End-to-End Equal-Cost Verification & WP04 Fixes)
- **Date**: `2026-12-03`
- **Baseline GitHub Commit**: `a6b6a05ce21036cdc5abbfcab28ec6f772b92a5b` (`yfei7131-source/-`, `main` unmodified)
- **Independent Audit Referenced**: `audits/2026-12-04-gen21-h00-03-r2/REVIEW.md`
- **Candidate Architecture**: `Ω-LPM-R1` (`PARTIAL / HOLD / NOT FROZEN`)
- **Execution Environment**: Python `3.11.2`, NumPy `2.1.3`, SciPy `1.15.2`, SymPy `1.13.3` on offline CPU-only Linux sandbox (2 vCPU, 7.8 GiB RAM; no CUDA; no physical RAPL sensors — **能耗尚未实测**).

## 1. Gate Verdicts (G1–G4)

| Gate | Verdict | Evidence Summary |
| :--- | :--- | :--- |
| **G1: 科研基线及证据溯源** | **`PARTIAL`** | Verified `main` (`a6b6a05ce...`), `PROJECT_STATUS.md`, `REVIEW.md`. Original Gen-20 3-file raw bytes (`126af8c8...`, `a2c96fd1...`, `8547a525...`) unavailable for direct download in offline VM -> raw-byte Gen-20 historical comparison explicitly marked **`BLOCKED`** per WP01 (zero rewritten Gen-20 reference copies). Internal A/B/C study executed cleanly. |
| **G2: 自主知识调用与负迁移控制** | **`PARTIAL`** | Model C (`VOI-Gated Anytime Metareasoning`) eliminated unseen-arity negative transfer (`B1`: `80.0% -> 100.0%`, beating A's `89.3%`; `N1`: `100.0%`) and improved corrupted-knowledge resilience (`+5.2 pp`, `-28.2%` CPU vs B), **but failed pre-registered threshold `T2`** on depth-2 no-shared-structure negative control (`N3`: `70.0% -> 26.7%`) because Stage 2 escalates arithmetic macros without a pre-escalation operator-relevance gate. |
| **G3: 真实等计算成本及盲测净收益** | **`PARTIAL`** | Under strict end-to-end CPU budgets (`overruns = 0`), Model C **strictly Pareto-dominates both A and B** at `4.0 ms` (`61.9%`, `2.35 ms/ep`), `8.0 ms` (`74.6%`, `3.35 ms/ep`; `+5.6 pp` over B, `+11.1 pp` over A), and `12.0 ms` (`74.6%`, `4.02 ms/ep` vs B `74.0%`/`4.83 ms/ep` and A `72.1%`/`4.18 ms/ep`), **but** at `12.0 ms` the accuracy margin over B (`+0.6 pp`) is below frozen threshold `T3 (+1.0 pp)`, at `20.0 ms` B overtakes C (`77.3%` vs `74.6%`), and extra held-out seeds `[719, 887]` tie at `72.4%`. |
| **G4: 工程可靠性、资源约束及可复现性** | **`PASS`** | `5/5` automated tests pass; **`0` end-to-end CPU budget overruns** across all budgets and seeds; WP04 separator defects (`|NEXT|`, `RECORD`, `@@@`, `◇◇`, `"  "`, UTF-8) closed at `100%` (`12/12` + `120/120` `N5`); output byte budget `0/1/2/UTF-8`, cycle guard, immutable LRU, `RLIMIT_AS=256 MB`, and library checkpoint roundtrip verified. |

## 2. Core Quantitative Summary (5 Primary Seeds, Strict End-to-End CPU, `0` Overruns)
- **Pareto Frontier (`data/exp2_pareto_e2e_cpu.csv`, 480 math episodes across `B1, B2, B5, B6, N1, N2, N3`)**:
  - `4.0 ms`: A `45.0% (2.51 ms/ep)` | B `59.0% (2.54 ms/ep)` | **C `61.9% (2.35 ms/ep)`** *(C Pareto-dominates A & B)*
  - `8.0 ms`: A `63.5% (3.55 ms/ep)` | B `69.0% (3.78 ms/ep)` | **C `74.6% (3.35 ms/ep)`** *(C Pareto-dominates A & B)*
  - `12.0 ms`: A `72.1% (4.18 ms/ep)` | B `74.0% (4.83 ms/ep)` | **C `74.6% (4.02 ms/ep)`** *(C Pareto-dominates A & B)*
  - `20.0 ms`: A `74.4% (4.68 ms/ep)` | **B `77.3% (6.20 ms/ep)`** | C `74.6% (5.36 ms/ep)` *(B wins at loose budget)*
- **Corrupted Knowledge (`data/exp3_corrupted_knowledge.csv`, 3 learned + 3 random macros at `12.0 ms`)**:
  - A `72.1% (4.21 ms/ep)` | B `71.9% (5.74 ms/ep)` | **C `77.1% (4.12 ms/ep)`** (`+5.2 pp`, `-28.2%` CPU vs B).
- **Unidentifiable Abstention (`B7`)**: `100.0%` (`0` wrong) across A, B, and C.
- **Unification Status**: **Not Yet Unified** — byte-level LM remains separate from episodic AST/Span/ATQ synthesis.

## 3. Honest Failures & Next Step
- **Remaining Failure**: Depth-2 no-shared-structure negative transfer (`N3`: `26.7%` vs A's `70.0%`) and loose-budget (`20 ms`) crossover where C's `12×12` binary cap trails B's `16×16`.
- **Next Step (Gen-22)**: Add a **pre-escalation domain/operator-family applicability test** (e.g., testing whether `xor`/bitwise/non-smooth residuals explain variance better than polynomial macros before escalating Stage 2) and adaptive Stage-2 frontier scaling with remaining CPU budget. Do NOT freeze architecture, scale training, start Agent, modify `main`, or touch Ω-Q/Ω-H.
