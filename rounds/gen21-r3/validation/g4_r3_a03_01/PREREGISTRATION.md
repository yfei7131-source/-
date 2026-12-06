# PROJECT Ω — G4-R3-A03-01 V1.0 Pre-Registration Protocol

- **Task**: `G4-R3-A03-01 V1.0` — Staged Independent Scientific Validation & Falsification of Native Bounded-Compute Mechanism (`R3-V2`)
- **Executing Window**: Antigravity A03 (Independent Validation)
- **Repository & Branch**: `https://github.com/yfei7131-source/-` · `rd/omega-a03-validation`
- **Deliverable Root**: `rounds/gen21-r3/validation/g4_r3_a03_01/`
- **Governance Invariants (Unchanged)**: `GEN-22`, Maturity `28%`, `G1–G3 = PARTIAL`, `G4 = FAIL`, `Ω-LPM-R2 = NOT FROZEN`, `M3 LM-EGBS = RESEARCH CANDIDATE`, `Ω-Q = PAUSED`, `HC1/HC2 = OPEN`, `PLATFORM_GENERALIZATION = BLOCKED`, zero blind-suite access.

---

## 1. Locked Inputs & Provenance Discipline

All upstream commits, Git blobs, and SHA256 digests are cryptographically frozen in `DEPENDENCY_LOCK.json`:
- `A03_HIST_BASE`: `3d487b17b422a297731e52bd2bf7fa01ab6f4fc0`
- `R3-A`: `44d93d449227b951d234cce0a362123c300618fe`
- `R3-01`: `3410f1a1220833a1966be6d0240b0ed0c17dc147`
- `R3-V2 Prereg`: `8bcff7c7fa1d2bafd9bbb0f95622625607e0d5ba`
- `R3-V2 Final Candidate`: `30b3e18bbba7f28bb69686c2bce71bb715dbb093`
- `GATE_MATRIX`: `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d`
- `Stage-1 Anchor`: `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (zero blind reads)

The A03 adapter (`src/g4_r3_adapter.py`) verifies every locked file's exact `git_blob` and `sha256` from `git show` before execution. Any mismatch triggers fail-closed abort. Locked A02 source and historical data directories are strictly read-only; any execution of A02 test scripts runs exclusively inside isolated temporary copies under `/tmp/omega_v3_scratch/A03/g4_r3_a03_01/`.

---

## 2. Unique Scientific Question

> **Can `R3-V2`, under real OS metering, full lifecycle cost accounting, and trusted compute-state constraints, provide verifiable tight-budget execution and resumability for constrained compute tasks?**

No outcome is presupposed. Historical A02 claims (`31` runs, `18/18` outputs, `9/9` checkpoints, `17/17` warm N1 slices, `1.167–1.632x` chain ratio, `90,010 ns` delta, `0/4` N0 final control) are treated strictly as hypotheses to independently audit and stress-test.

---

## 3. Phase A — Deterministic Verification & Independent Falsification

### 3.1 T01: Isolated R3-A & R3-V2 Deterministic Re-Verification
1. **R3-A (`44d93d44` / `3410f1a1`)**: Execute isolated copy of `test_r3a_deterministic.py` (output redirected to temp dir) and independently verify:
   - `37/37` frozen checks (`R2` vs `R3-A`),
   - `SUPP-01..04` + `F01–F06` extended counterexamples (`R2` F06 failure -> `R3-A` closure),
   - `D02` high-fd (`fd >= 1024`) `ppoll(2)` ns precision vs `poll(2)` 1 ms floor + fail-closed without libc,
   - `D03` child affinity widening (`1 -> N` vCPUs) & `enforced_single_cpu_isolation = False` without `cpuset`,
   - `D04` illegal parameter rejection + legal zeros preservation,
   - `7/7` unmodified `test_rt_p01_functional.py` regression checks.
2. **R3-V2 (`30b3e18b`)**: Compile `omega_native_runner_v2.c` (and read-only `R3-01` `omega_native_runner.c`) cleanly with `gcc -O2 -std=c11 -Wall -Wextra -Werror`; run isolated copy of `test_r3_02_deterministic.py` AND independent A03 verification of:
   - Assembly non-elision (`objdump -d`) of `run_lcg_task_plain` and `run_lcg_task_bounded`,
   - Live R3-RO vs R3-V2 differential counterexample closure (`R3-AUD-01a/b`, `R3-AUD-04`),
   - Checkpoint semantic verification, provenance, replay, legacy v1 rejection,
   - 26 illegal parameter counterexamples + legal zeros + CLI `--formal-mode -1` + `--formal-mode 1` forbidding `force_pause_after_ops != 0`,
   - Actual operation count enforcement (`max_ops_per_slice`) and bit-exact LCG output verified against A03's independent iterative Python LCG oracle,
   - B-class (`NONCOOP_SPIN`, `FORK_ESCAPE`) containment, `null` unobservables, `0` remaining procs, `0` residual cgroups.

### 3.2 T02: GPT Three Independent Audits & Falsification Counterexamples

#### `R3-V2-AUD-01` — Logical Task Identity & Checkpoint Provenance
Target symbols: `verify_and_find_provenance()`, `register_issued_checkpoint()`, `handle_run_cmd()`, `issued_by_episode`, `provenance_tag`, `consumed`.

Pre-registered counterexample matrix:
- **P01 (Cross-Task Checkpoint Swap)**:
  - `P01a (Formal-Matrix Mirror, --formal-mode 1)`: Two distinct logical chains (`CHAIN_2ms_s101` and `CHAIN_4ms_s101`) with identical `(task_kind=1, seed=101, total_iters=6,400,000)` naturally pause in the same controller session. Attempt to submit `CHAIN_2ms_s101`'s checkpoint under `CHAIN_4ms_s101`'s continuation episode (`4 ms` budget), then attempt to resume `CHAIN_2ms_s101` with its own checkpoint.
  - `P01b (Deterministic Op-Limit Cross-Task Swap, --formal-mode 1)`: `Task_A` pauses at `max_ops_per_slice=1024` (`seed=101, total_iters=3200`). Independent `Task_B` (same `seed=101, total_iters=3200`, never ran slice 1) submits `Task_A`'s checkpoint and attempts to complete to `3200`.
- **P02 (Two Distinct Legitimate Checkpoints With Identical Content)**:
  - `P02a (Live Binary Test)`: Two distinct logical tasks (`taskA`, `taskB`) with identical `(seed=101, total_iters=3200, max_ops_per_slice=1024, check_stride=256)` produce two checkpoints with byte-identical compute state (`bytes 0..39`). Inspect whether issuance uniqueness relies on a designed nonce/task-ID or purely incidental nanosecond timing jitter in `reported_cum_cpu_ns`, and whether `taskA`/`taskB` can still swap checkpoints.
  - `P02b (Exact White-Box Structural Proof)`: Standalone A03 C proof harness `#include`ing read-only `omega_native_proto_v2.h` and replicating unmodified `register_issued_checkpoint()` / `verify_and_find_provenance()` (`L744-792`) to test exact collision when two distinct issuances share `reported_cum_cpu_ns`.
- **P03 (Duplicate Replay, Cross-Task Double Accounting & Sequential/Pipelined Consumption)**:
  - Verify single-checkpoint replay rejection, cross-task work-credit transfer (Task B claims `3200` completed ops while paying CPU for only `2176` ops), and pipelined back-to-back consumption ordering.
- **P04 (Mathematically Valid State With Unauthorized Provenance)**:
  - Exact valid `state_x = LCG(seed, completed_iters)` + valid FNV-1a with `provenance_tag=0`, forged random tag, and tag transplanted from another valid checkpoint.
- **P05 (Cross-Worker vs Cross-Controller Recovery Boundary)**:
  - `P05a`: Cross-Worker recovery (`RETIRE_WORKER` + `WARM_START`, verified `worker_pid_before != worker_pid_after`) inside one controller session.
  - `P05b`: Cross-Controller recovery (passing Controller 1's valid checkpoint to Controller 2) — explicitly registered as unsupported scope boundary, never conflated with cross-worker failure.
- **P06 (Consumed Checkpoint Followed By Execution Failure / Hard Kill)**:
  - `P06a`: Consume a valid checkpoint on a slice that gets `OS_HARD_KILLED` (`WATCHDOG_CPU_LIMIT`, no replacement checkpoint). Verify retry rejection (`DUPLICATE_CHECKPOINT_REPLAY`), non-rollback semantics, and ledger/voucher conservation.
  - `P06b`: Static code-path audit of `L1434` (`consumed = true`) vs `L1459-1466` (`BLOCKED_SPAWN_FAILED` missing rollback and missing `DeliveryVoucher`).

Six required sub-reports for `R3-V2-AUD-01`:
1. Mathematical state validity
2. Provenance registry effectiveness
3. Independent logical task-identity binding
4. Issuance instance uniqueness
5. Anti-replay capability
6. Post-failure recovery semantics

#### `R3-V2-AUD-02` — True Semantics of `reported_cum_cpu_ns`
- Empirically measure across both live multi-slice chains and all 9 historical checkpoints in `formal_v01_v05_raw.jsonl`:
  - Gap `sum(full_production_cpu_ns up to slice k) - checkpoint_audited_cum_cpu_ns`,
  - Confirm `reported_cum_cpu_ns` excludes final registration/hex/file-write, JSON serialization, stdout delivery, and external worker lifecycle costs,
  - Verify statically and dynamically whether runtime ever misuses `reported_cum_cpu_ns` for budget authorization (`max_cpu_ns`), watchdog triggering, or effective work accounting,
  - Verify strict monotonicity (zero rollback) and exact external-ledger closure without double-counting or omission.

#### `R3-V2-AUD-03` — CPU & Wall-Clock Metering Boundaries
- Measure and separate across warm N0, warm N1, paused N1, rejected, and cold N0/N1 episodes:
  1. Controller internal wall (`measured_wall_ns`, `full_production_wall_ns`),
  2. Independent caller end-to-end wall (`send -> recv -> json_parsed`),
  3. Worker CPU (`measured_cpu_ns` vs external `cpu.stat` and `clock_getcpuclockid`),
  4. Controller production-required CPU (`parent_monitor_cpu_ns + post_delivery_write_cpu_ns` vs external controller `clock_getcpuclockid`),
  5. External production control cost (D-Bus scope acquisition + caller driver CPU),
  6. Pure research observer overhead (`observer_self_cpu_ns`, `observer_self_wall_ns`, `0` IPC calls during episodes),
  7. Exclusive (`COLD_*`, `CHAIN_*`) vs shared (`SHARED_POOL`, `runtime_init`, `non_episode_cmd`) lifecycle costs.

### 3.3 T03: Independent Data Recomputation & Theoretical Model Audit
Using an A03-authored Python oracle and recomputer (zero reuse of A02's `analyze_v01_v05.py` or `audit_r3_history_t04.py`):
- Independently recompute all `31` formal records in `formal_v01_v05_raw.jsonl`,
- Independently verify all `18` completed outputs (bit-exact against A03 iterative/affine LCG oracle),
- Independently decode and verify all `9` 64-byte checkpoints + `AUD-02` cumulative gap,
- Independently reconcile all `11` worker lifecycles in `formal_v01_v05_session_lifecycle.json`,
- Independently recompute all `4` recovery chains under BOTH A02's asymmetric amortized ratio (`chain_amort / N0_unamort`) AND fair same-boundary comparison (`chain_amort / (N0_full + 1 * shared_pool_per_ep)` and `chain_exclusive / N0_full`),
- Independently verify the `90,010 ns` session unassigned delta and per-task live OS clock differences (including why `live_controller_clock_diff` reached `475,408 ns`),
- Independently re-audit `R3-01`'s 62-record `formal_e01_e08_raw.jsonl` against `t04_r3_historical_erratum.json`,
- Rigorously audit the resource-control inequalities `H >= S(H) - eps`, `H >= 0`, `B - H - M_fixed(H) > 0` and formalize empirical vs hard real-time boundaries.

---

## 4. Phase A Admission Gate (Strict Pre-Registered Stop Rule)

Phase B is authorized **ONLY IF ALL SIX criteria pass simultaneously**:
1. Deterministic tests affecting candidate correctness and metering validity pass.
2. Zero counterexamples exist where an invalid compute state is accepted and credited as valid output.
3. Zero erroneous task-identity authorizations, duplicate accountings, or provenance confusions affect the tested tasks.
4. Full CPU and wall-clock metering have credible, auditable boundaries.
5. Independent OS observation tools have adequate resolution and zero production-metering pollution.
6. Tested execution scope and unsupported capabilities are explicitly locked.

**Mandatory Hard Stop Rule**:
- If GPT's task-identity counterexample (`R3-V2-AUD-01`, e.g., `P01`/`P02`) holds and impacts state attribution or security correctness within the formal matrix:
  - **STOP Phase B immediately**,
  - Emit verdict **`BLOCKED_BY_DETERMINISTIC_DEFECT`**,
  - Provide minimal remediation requirements,
  - Deliver complete Phase A independent evidence and final 17-dimension adjudication without running the 61-submission timed matrix.
- Never patch A02 source, never weaken state-trust criteria, and never alter experiment scope to mask a counterexample.

---

## 5. Conditional Phase B — Pre-Registered Timed Matrix (Executed ONLY If Phase A = ADMITTED)

### 5.1 Locked Parameters
- Budgets: `2 ms CPU / 12 ms wall` and `4 ms CPU / 20 ms wall`
- Tolerances: CPU `200,000 ns`, wall `500,000 ns`, `watchdog_headroom_ms = 0.0`
- Workloads: short `3,200` LCG iters; pressure `6,400,000` LCG iters
- N1 parameters: `coop_reserve_cpu_ns = 500,000`, `coop_reserve_wall_ns = 1,500,000`, `check_stride = 32,768`, `max_ops_per_slice = declared_ops_per_slice = 20,000,000`, `--formal-mode 1`, `force_pause_after_ops = 0`
- Seeds: `101, 102, 103` (I01–I04); `101, 102` (I05 cold start)
- Exclusive lock: `/tmp/omega_v3_shared/heavy_bench.lock`

### 5.2 Submission Cap Matrix (61 Max)
| ID | Description | Cap |
|---|---|---:|
| I01 | 2/4 ms short tasks, paired interleaved N0/N1 (ABBA/BAAB), 3 seeds | 12 |
| I02 | 2/4 ms pressure tasks, paired interleaved N0/N1, 3 seeds | 12 |
| I03 | Additional resume slices for 6 I02 N1 chains (<= 6 total slices/chain; cross-OS-process worker swap on seed 102 for both 2 ms and 4 ms) | 30 |
| I04 | N0 full pressure reference (diagnostic cap 20 ms CPU / 100 ms wall, excluded from 2/4 ms pass count), 3 seeds | 3 |
| I05 | 2 ms Worker cold-start (spawn + run + retire), paired interleaved N0/N1, 2 seeds (101, 102) | 4 |
| **Total** | | **61** |

### 5.3 Pre-Registered Single-Task Uncertainty & Error Adjudication Rule
- OS clock resolutions recorded via `clock_getres`: `CLOCK_MONOTONIC = 1 ns`, `CLOCK_PROCESS_CPUTIME_ID = 1 ns`, `cgroup cpu.stat = 1,000 ns`, `wait4 rusage = 1,000 ns`.
- Single-task CPU compliance is adjudicated independently from session-level `wait4` conservation (session delta < 5% NEVER proves per-task budget accuracy).
- For any warm N1 slice where `same_live_worker_observed == True`, compute:
  - `runner_full_cpu = combined_cpu_ns + post_delivery_write_cpu_ns`
  - `indep_obs_cpu = indep_worker_cg_delta_ns + indep_controller_clock_delta_ns`
  - `upper_cpu_bound = max(runner_full_cpu, indep_obs_cpu) + 2,000 ns` (two `cpu.stat` 1 us quantization steps)
- If `runner_full_cpu <= budget_cpu_ns + 200,000` AND `upper_cpu_bound > budget_cpu_ns + 200,000`, mark that slice **`INCONCLUSIVE`** (never `PASS`).
- For wall clock, report BOTH controller `full_production_wall_ns` and independent `caller_submission_to_delivery_wall_ns`; any exceedance of `budget_wall_ns + 500,000` on either boundary is explicitly flagged.

---

## 6. Required 17 Independent Adjudication Dimensions & Allowed Final Tags

All 17 dimensions must be adjudicated individually with evidence, exact denominator, status (`PASS` / `PARTIAL` / `FAIL` / `BLOCKED` / `NOT_RUN` / `INCONCLUSIVE`), and scope boundary:
`DETERMINISTIC_CORRECTNESS`, `NATIVE_PARAMETER_VALIDITY`, `CHECKPOINT_SEMANTIC_VALIDITY`, `CHECKPOINT_TASK_ISOLATION`, `CHECKPOINT_PROVENANCE`, `CHECKPOINT_RESUMABILITY`, `OS_ACCOUNTING`, `LEDGER_COMPLETENESS`, `FULL_LIFECYCLE_COST`, `CHAIN_TOTAL_COST`, `BOUNDED_OPERATION_ENFORCEMENT`, `LIVE_CONTROL`, `FINAL_RESOURCE_CONTROL`, `PRODUCTION_BUDGET`, `USEFUL_WORK_EFFICIENCY`, `THEORETICAL_BOUND_VALIDITY`, `PLATFORM_GENERALIZATION`.

Allowed final recommendation tags (strictly one of):
`RESEARCH_CANDIDATE_VALIDATED_WITHIN_SCOPE`, `PARTIAL_RESEARCH_VALUE`, `BLOCKED_BY_DETERMINISTIC_DEFECT`, `FALSIFIED`, `BLOCKED`.
