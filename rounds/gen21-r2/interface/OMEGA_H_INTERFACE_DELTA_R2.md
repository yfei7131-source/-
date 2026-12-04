# Ω-H Interface Delta (Gen-21-R2 Software-Side Primitive Update)

- **Base Interface Referenced**: `interface/OMEGA_H_INTERFACE_DELTA_R1.md` and `rounds/gen20/OMEGA_H_INTERFACE_GEN20.md`.
- **Governance Boundary**: Software-side workload/operator update only; **Ω-H hardware codebase strictly unmodified**, **H01 remains HOLD**, **physical energy unmeasured (物理能耗尚未实测)**.

## Real Software-Side Operator Deltas in Gen-21-R2
1. **`STRATIFIED_DUAL_BANK_FRONTIER_SELECT`**: Partitions candidate signature storage into `elem_bank` (pure-elementary Depth-0/1 DAGs) and `bank` (all DAGs), forming $\mathcal{F}_{\text{strat}} = \text{Top}_{W_{\text{elem}}}(\text{elem\_bank}) \sqcup \text{Top}_{W_{\text{lib}}}(\text{bank} \setminus \mathcal{F}_{\text{elem}})$ to enforce subset completeness without altering primitive arithmetic/bitwise opcodes.
2. **`INCREMENTAL_R2_VOC_GATE`**: Replaces raw Pearson alignment floor with incremental variance gain $\Delta R^2_\ell(\mathcal{D}) = R^2_\ell(\mathcal{D}) - R^2_{\text{elem1}}(\mathcal{D})$ over already-computed Stage-1 signatures plus remaining-budget-adaptive binary width $W_{\text{bin}}(B_{\text{rem}}) \in \{0, 8, 12, 16\}$.
3. **`DUAL_CLOCK_AND_SUBPROCESS_WATCHDOG`**: Separates CPU (`CLOCK_PROCESS_CPUTIME_ID`), wall-clock (`CLOCK_MONOTONIC`), and UTF-8 output-byte budgets, paired with optional persistent forked worker isolation (`RLIMIT_AS` + `SIGKILL` watchdog) for non-cooperative host calls.
