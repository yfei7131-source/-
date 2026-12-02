# PROJECT Ω-Q | P00-05: Non-Independent Low-Rank Boundaries, Independent P00-04 Audit, and End-to-End QPU Cost Accounting

**Positioning**: Ω-Q investigates quantum computing as a potential future hardware direction for PROJECT Ω's post-Transformer AI architecture. This round conducts foundational mathematics, algorithm design, exact CPU simulation, falsification, and fault-tolerant resource accounting only. No physical QPU/PCB design is frozen; original PROJECT Ω Gen-14/15 baselines remain untouched.

## Executive Status (Gate Audit)
| Gate | Threshold / Criterion | Result | Verdict |
|---|---|---|---|
| P00-04 SHA256SUMS Integrity | Exact match on fetched `previous.py`, `experiment.py`, `stress.py` | 3/3 `EXACT_MATCH` | **PASS** |
| P00-04 Independent Reproduction | 84 exact cases ($\le 10^{-10}$), 12 stress cases, negative selector result | Max err `8.88e-16`; `adaptive` = `0.973x` vs `hybrid` | **PASS (Negative Result Confirmed)** |
| P00-05 Numerical Exactness | All 96 blind-test + 6 large-$n$ cases $\le 10^{-10}$ vs independent oracle | 102/102 exact; max err `2.22e-16` | **PASS** |
| P00-05 Small-Scale Net Speedup ($n=8..14$) | Wall-clock net speedup $> 1.0\times$ vs `dense_sv` incl. planning | `0.78x` overall (`1237.8 ms` vs `967.7 ms`) | **FAIL (Retained)** |
| P00-05 Large-$n$ Low-Rank Scaling ($n=16..20$) | Exact speedup & peak RAM reduction vs `dense_sv` on 1–2 cuts | `5.04x`–`164.06x` faster; `38.9x`–`314.6x` less RAM | **PASS (Classical Sim Only)** |
| External SOTA Baselines (`qiskit-aer`, `quimb`, `cotengra`) | Install & benchmark external packages | Offline sandbox VM (`pip` disabled) | **BLOCKED (No SOTA Claim Made)** |
| QPU End-to-End Advantage on Ω Workloads | Fault-tolerant QPU beats CPU on Gen-15 `BSQE` / `Ω-LM-0.2` | CPU wins by $10^4\times$–$10^{11}\times$ at practical scales | **FALSIFIED (Classical-First Retained)** |

## Directory Layout
- `STATE.md`: Concise state summary and verified metrics.
- `PROTOCOL.md`: Pre-registered experimental protocol, splits, budgets, and refusal rules.
- `LITERATURE_AND_PRIOR_ART.md`: Known prior art vs candidate hypotheses with primary citations.
- `THEORY_AND_PROOFS.md`: Formal derivations, rank taxonomy, SVD error bound, and counterexamples.
- `OMEGA_MAPPING_AND_QPU_COST.md`: Formal mapping to PROJECT Ω Gen-14/15 and end-to-end QPU cost accounting.
- `FAILURES_AND_FALSIFICATION.md`: Complete archive of negative results, failures, and blockers.
- `NEXT_ROUND.md`: Concrete P00-06 next-step recommendations.
- `p00-04_repro/`: Isolated SHA256-verified copy and reproduction outputs of P00-04.
- `src/`: Executable Python source (`exact_oracle.py`, `baselines.py`, `boundary_decomp.py`, `verify_proofs.py`, `qpu_cost_model.py`, `run_p00_05.py`).
- `data/`: Raw CSV/JSON outputs (`train_results.csv`, `blind_test_results.csv`, `boundary_scaling.csv`, `qpu_cost_audit.csv`, `summary.json`).
- `logs/`: Execution logs (`p00_04_repro_run.log`, `p00_04_repro_stress.log`, `proof_checks.log`, `proof_checks.json`, `qpu_cost_audit.log`, `p00_05_experiment.log`).
- `requirements.lock.txt` & `SHA256SUMS`: Reproducibility lockfile and SHA256 manifest.

## Reproduction Commands
```bash
python3 src/verify_proofs.py
python3 src/qpu_cost_model.py
python3 src/run_p00_05.py
sha256sum -c SHA256SUMS
```
