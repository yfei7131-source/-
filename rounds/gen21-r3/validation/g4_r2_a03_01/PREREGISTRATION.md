# PROJECT Ω — G4-R2-A03-01 V2.0 Pre-Registration Protocol (A03)

**Status**: Frozen **BEFORE** any formal T02 or T03 timed experiment (`PREREG_ADAPTER_COMMIT` sealed prior to acquiring `heavy_bench.lock`).  
**Window**: Antigravity A03 (`rd/omega-a03-validation`)  
**Policy Freeze**: Formal CPU budgets `{2, 4, 8, 12, 20} ms`, CPU tolerance `200,000 ns` (`0.20 ms`), wall tolerance `500,000 ns` (`0.50 ms`), `watchdog_headroom_ms = 0.0`, memory limit `384 MiB`, output limit `64 B`. **All pass/fail judgments use raw integer nanoseconds** (`measured_ns <= budget_ns + tol_ns`), never rounded milliseconds.  
**Gate Governance**: `G4` remains `FAIL` throughout; A03 does not self-certify `G4`, approve `HC1/HC2`, or access frozen blind suites (`blind_suite_r3.py`, `analyze_r3_results.py`).

---

## 1. Locked Software Under Test (`DEPENDENCY_LOCK.json`)

- **`R1b` (Historical Control)**: `bec65b8b79b445bbbd04109f073ab7a986960478` (`g4_r1/rt_p01_candidate`, SHA256 `c56111f6...`)
- **`R2a` (Deterministic Fix Isolation)**: `dbd9a31f0feac2d35a7a469ba1210d6be766d23c` (`g4_r2/rt_p01_candidate`, SHA256 `34e55f94...`)
- **`R2` (Final Candidate = R2a + R2b-T02 `34b3360` + T03 Prototype)**: `0fefd813cd9fca0100407d62248a29bf7a9e023a` (`g4_r2/rt_p01_candidate`, SHA256 `3b827f6a...`; `prototype/bounded_quantum_controller.py`, SHA256 `c21637b1...`; `18/18` `SHA256SUMS` verified)
- **`v1.1` Dependency Lock**: All three arms load `g4_r1/v1_1_candidate/resource_meter_r3.py` (`2dabe6ed...`); loading original BASE `769624ed...` is explicitly rejected fail-closed.

---

## 2. T01 — Admission & Non-Timed Deterministic Verification Matrix

Executed across **`R1b`**, **`R2a`**, and **`R2`** (non-timed, zero lock contention):

1. **T01.1 Admission**: Verify R2's `18` `SHA256SUMS`, exact resolved module paths, Git Blob SHA1s, SHA256s, dependency isolation, 3-way distinct `RT-P01` blobs, `R2.rt_p01 == R2b_T02.rt_p01`, clean worktree/env, and unmodified historical anchors (`55dd9ad`, `0213ec0`).
2. **T01.2 Deterministic Checks**:
   - Frozen `37` checks/arm (`verify_g4_a03_01_correctness` / `run_phase_b01_correctness` invariants).
   - `SUPP-01..03`/arm (`3`/arm).
   - `SUPP-04` original (`50 μs` remaining CPU & wall) + expanded boundaries (`0 μs`, CPU-only, wall-only, dual-limit, first poll, idle/active, pinned/unpinned) + **independent A03 oracle** over all `1,352` grid points (`13 × 13 × 2 × 2 × 2`) + live wait-interface rounding/wakeup test comparing `select.select()` vs `select.poll().poll(ms)`.
   - Expanded `F01–F06` counterexamples: hard-kill missing rusage (`0`/`1`/neg/bool), cold/reused mutual exclusion & worker index & spawn attribution, unretired worker non-vacuous conservation, orphan/duplicate/out-of-order FSM transitions (`UNBORN->RETIRED`, `RETIRED->ACTIVE`, `ACTIVE->ACTIVE`, `RETIRED->RETIRED`, `retires>spawns`, `kills>retires`), bidirectional conservation (under/over/total omission), incomplete ledger labeling (`UNAVAILABLE`, `PARTIAL`, `N=0`, plus new counterexample omitting `events` & counts while `teardown_ns=0`), and live runtime **`PARTIAL -> COMPLETE`** transition before/after `runtime.close()`.
   - Original `7` RT-P01 functional regressions (`rt_p01/tests/test_rt_p01_functional.py`) on final `R2` in an isolated subprocess with `R2` pre-injected and SHA256-verified.
   - Historical `v1.1` `CWD-018` (`test_02`/`test_04`/`test_05`) is **not** mechanically re-run (unchanged `v1.1` candidate; reuses `0213ec0` `SUPP-05` evidence directly).
3. **Static & Mathematical Audits**:
   - `R2-AUD-01` deterministic parameter boundaries (`NaN`, `+Inf`, `-Inf`, negative, `0`, `bool` on `CooperativeQuantumReserve`) + non-timed finite overlong quantum (`40,000` iters `~1.5 ms` vs `declared=0.10 ms` under `12 ms` budget) proving whether runtime enforces declared bounds.
   - `R2-AUD-02` direct raw-ns re-audit of persisted `0213ec0` JSONLs (`BASE B3_1` `1/6` vs `2/6`; `B1_1` actual budget distribution; `final - B` vs `final - trig`), plus `sched_setaffinity` vs `cpuset` single-CPU assumption check.
   - `R2-AUD-05` host inventory check (confirming `BLOCKED — MISSING_AUTHORIZED_NATIVE_LINUX_HOST` if no authorized native Linux host is provisioned).
   - `R2-AUD-06` static/runtime checkpoint-resumability inspection (`CHECKPOINT_RESUMABILITY = NOT_IMPLEMENTED` if early stop omits serializable/restorable state).

---

## 3. T02 — Fixed Timed Matrix (Single Exclusive-Lock Batch, `0` Retries)

Executed ONCE under `fcntl.flock(LOCK_EX | LOCK_NB)` on `/tmp/omega_v3_shared/heavy_bench.lock` with independent OS Observer (`libc.clock_getcpuclockid(worker.pid)` + independent read-only `cpu.stat` + post-`close()` `RUSAGE_CHILDREN` + per-poll requested-sleep vs actual-wakeup telemetry). All observer overhead is reported separately without subtracting arbitrary constants.

### 3.1 Core Incremental Matrix (`126` Planned Episodes, Strictly Separated Denominator)

Execution order: **`R1b` (`63`) → `R2` (`63`)** (each in an isolated arm worker subprocess + 6 isolated cold-start subprocesses):

| Block | Workloads & Exact Pre-Registered Budgets (Unchanged) | R1b | R2 | Total | Role |
|---|---|---:|---:|---:|---|
| **B1_1** | Warm zero `2/8(5), 4/12(5), 8/20(5), 12/28(5), 20/44(5)` + warm `burn1ms` `2/8(3)` | 28 | 28 | **56** | `PRODUCTION_BUDGET` (fixed `28/arm` denom) |
| **B1_2** | Isolated cold start `2/8(3), 4/12(3)` (fresh subprocess each) | 6 | 6 | **12** | `COLD_LIFECYCLE` |
| **B2_1** | `INFINITE_CPU` spin `2/60(3), 4/60(3), 8/60(3), 20/60(3)` | 12 | 12 | **24** | `CPU_KILL_TAIL` |
| **B3_1** | `SLEEP_STALL` diagnostic `5/25(2), 20/10(2), 20/40(2)` (original budgets preserved) | 6 | 6 | **12** | `WALL_KILL_SLEEP` |
| **B_SUPP_DELAYED_BURST** | `sleep 8 ms` then continuous spin under `4/30 ms` (`3` trials) | 3 | 3 | **6** | `DELAYED_BURST` |
| **B2_2** | `S3b` (`4/40`, 2), `S3c_1` (`4/20`, 2), `S3c_2` (`4/20`, 2), `ESCAPED_BG_DAEMON_RETURN` (`4/20`, 2) | 8 | 8 | **16** | `ADVERSARIAL_CONTROL` |
| **CORE TOTAL** | | **63** | **63** | **126** | **Core Incremental Matrix** |

*Explicit Non-Coverage Note*: `B1_3` (`2 ms` 10-ep ladder) and `B3_2` (dirty-state recycle) are NOT in this incremental timed matrix (inherited from `0213ec0`, not re-claimed as re-verified here).

### 3.2 Full-Lifecycle Dedicated Sub-Matrix (`12` Episodes, Separate Denominator)

- **`B3_3` (`6 R1b + 6 R2 = 12`)**: Mixed 6-episode block (3 cold + 3 warm including normal, exception, and spin-kill, `learn_calib_cpu_ms = 64.8 ms`). Captures BOTH pre-`close()` unretired (`PARTIAL`) ledger snapshot and post-`close()` (`COMPLETE`) ledger snapshot, plus full post-`close()` `RUSAGE_CHILDREN` reconciliation.

### 3.3 Pre-Registered `R2a` Attribution Control (`21` Episodes, Strictly Outside `126` Denominator)

To isolate deterministic-fix overhead (`R2a vs R1b`) from T02 polling changes (`R2 vs R2a`) without false attribution, **`R2a`** executes ONLY:
- `B2_1` (`12`) + `B3_1` (`6`) + `B_SUPP_DELAYED_BURST` (`3`) = **`21` episodes** (isolated `R2a` subprocess, strictly excluded from the `126` core denominator and reported in its own attribution table).

---

## 4. T03 — Bounded-Quantum Mechanism & Counterexamples (`27` Submitted Tasks on Final `R2`)

Executed in the same exclusive-lock session on locked final `R2` (`0fefd81`, `watchdog_headroom_ms = 0.0` unchanged). All fixed parameters, seeds, and internal cooperative reserves (taken directly from A02's own `CONTROL_MECHANISM_STUDY.md` / `test_g4_r2b_t03_prototype.py`) are locked **before** execution — zero post-hoc reserve tuning or resampling!

- **Fixed Algorithm**: `IterativeHashQuantumTask` (`acc = (seed * 2654435761) & 0xFFFFFFFF`, LCG `x = (x * 1664525 + 1013904223) & 0xFFFFFFFF`, `iters_per_quantum = 800`, target output `f"{x}\n"`). Fixed seeds per replicate `i in {0, 1, 2}`: `seed = 101 + i`.
- **Locked Internal Reserves (Research-Only, NOT Formal `watchdog_headroom_ms`)**:
  - `2/12 ms` tier (`M-T03-1`, `M-T03-2@2/12`): `coop_reserve_cpu_ms = 0.80`, `coop_reserve_wall_ms = 2.00`, `declared_max_quantum_cpu_ms = 0.25`, `declared_max_quantum_wall_ms = 0.50` (`usable_cpu = 1.20 ms`).
  - `4/20 ms` tier (`M-T03-2@4/20`, `M-T03-4`, `R2-AUD-01`): `coop_reserve_cpu_ms = 1.50`, `coop_reserve_wall_ms = 4.00`, `declared_max_quantum_cpu_ms = 0.25`, `declared_max_quantum_wall_ms = 0.50` (`usable_cpu = 2.50 ms`).
  - `M-T03-3` infeasible rejection (`2/12 ms`): `coop_reserve_cpu_ms = 0.80`, `coop_reserve_wall_ms = 2.00`, `declared_max_quantum_cpu_ms = 1.80`, `declared_max_quantum_wall_ms = 2.00` (`usable_cpu = 1.20 < 1.80` -> `ADMISSION_REJECTED`).

| Group / ID | Mode | Workload | Budget `(CPU, Wall)` | Submitted Tasks |
|---|---|---|---:|---:|
| **M-T03-1** | Cooperative (`BQC`) | `target_quanta=4, iters=800` (`3,200` iters) | `(2.0, 12.0) ms` | 3 |
| **M-T03-1-PLAIN** | Plain `run_callable` | Identical LCG (`3,200` iters, identical seeds & expected output) | `(2.0, 12.0) ms` | 3 |
| **M-T03-2-C2** | Cooperative (`BQC`) | `target_quanta=500, iters=800` (`400,000` iters) | `(2.0, 12.0) ms` | 3 |
| **M-T03-2-C2-PLAIN** | Plain `run_callable` | Identical LCG (`400,000` iters, identical seeds & expected output) | `(2.0, 12.0) ms` | 3 |
| **M-T03-2-C4** | Cooperative (`BQC`) | `target_quanta=500, iters=800` (`400,000` iters) | `(4.0, 20.0) ms` | 3 |
| **M-T03-2-C4-PLAIN** | Plain `run_callable` | Identical LCG (`400,000` iters, identical seeds & expected output) | `(4.0, 20.0) ms` | 3 |
| **M-T03-3** | Cooperative (`BQC`) | Infeasible `Q_max = 1.80 ms` (admission rejection + control cost logged) | `(2.0, 12.0) ms` | 3 |
| **M-T03-4** | Cooperative (`BQC`) | Non-cooperative rogue `rogue_noncooperative_at_quantum=1` (CE-1) | `(4.0, 20.0) ms` | 3 |
| **R2-AUD-01** | Cooperative (`BQC`) | **Finite overlong quantum**: `target_quanta=1, iters_per_quantum=150_000` (~5–7 ms finite CPU) with false `declared_max_quantum_cpu_ms=0.25` | `(4.0, 20.0) ms` | 3 |
| **T03 TOTAL** | | `15` BQC + `9` Plain + `3` R2-AUD-01 | | **27** |

All 27 submitted tasks (including admission rejections, early stops, hard kills, and plain baselines) remain in the end-to-end denominator. Admission rejection CPU/wall cost is independently measured and included.

---

## 5. Adjudication & Stopping Conditions

- **Allowed Verdict Labels (12 Dimensions)**: `PASS`, `PARTIAL`, `FAIL`, `BLOCKED`, `NOT_EVALUATED`, `NOT_IMPLEMENTED`.
- `LIVE_CONTROL` (trigger precision) and `FINAL_RESOURCE_CONTROL` (end-to-end final consumption vs integer-ns tolerance) are judged strictly separately.
- Execution stops immediately after completing the pre-registered T01 + T02 + T03 runs, offline analysis, `REPORT.md`, checksum sealing, branch push, and ZIP packaging. Zero retries, zero candidate-code edits, zero gate self-certification (`G4` remains `FAIL`).
