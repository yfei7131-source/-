# PROJECT Ω — G4-R2 / A02 Final Research & Engineering Report

**Execution Window**: Google Antigravity A02  
**Branch**: `rd/omega-a02-runtime`  
**Delivery Directory**: `rounds/gen21-r3/metering/g4_r2/` (strictly isolated; zero bytes modified outside `g4_r2/`)  
**Governance Status**: **`G4` remains `FAIL`**; `G1–G3 PARTIAL`; `Ω-LPM-R2 NOT FROZEN`; `H01 HOLD`. No formal policy parameter (`watchdog_headroom_ms = 0.0`, budgets, tolerances) was altered, and A03's 261 timed experiments were inherited without re-execution.

---

## 1. Locked Inputs & Independent Commit Separation

### 1.1 Verified Locked Anchors (Zero Drift Verified)
- **A02 Locked R1b Baseline**: `bec65b8b79b445bbbd04109f073ab7a986960478`
- **A03 Independent Phase B Report & Checks**: `0213ec07bd6630798fe1cce12bcf9d762b8fd75c`
- **Governance & Gate Matrix Anchor**: `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d`
- **Historical Checksums Verified Intact**: `v1.1` (`34/34`), `rt_p01` (`15/15`), `g4_r1` (`18/18`), `gen21-r2` (`27/27`).

### 1.2 Strictly Separated Commits on `rd/omega-a02-runtime`
1. **Commit 1 — R2a (`F01–F06` Deterministic Metering & Ledger Fixes)**: `dbd9a31f0feac2d35a7a469ba1210d6be766d23c`
   - Patch vs locked R1b: `rt_p01_candidate/rt_p01_r2a_f01_f06.patch`
2. **Commit 2 — R2b-T02 (`SUPP-04` Polling Floor + First-Poll / Delayed-Burst Fixes)**: `34b336071ba5ca336eac5fa0be888d32557a2497`
   - Pure incremental patch vs Commit 1 (`R2a`): `rt_p01_candidate/rt_p01_r2b_t02_polling.patch`
3. **Commit 3 — R2b-T01/T03/T04 Research, Prototype, `REPORT.md`, & `SHA256SUMS`**: current HEAD commit (exact 40-char SHA reported in the delivery receipt and verified via `git ls-remote origin`).

---

## 2. R2a: Closure of Six Deterministic Metering Defects (`F01–F06`)

All six remaining deterministic defects proven by A03 Phase B (`0213ec07`) were fixed in `g4_r2/rt_p01_candidate/persistent_worker_runtime.py` and verified differentially by directly invoking A03's frozen `run_phase_b01_correctness.py` (`run_frozen_37_checks_for_arm`) + `SUPP-01..03` without inventing a replacement framework:

| Defect ID | A03 Check / Tag | Root Cause in Locked R1b (`bec65b8`) | R2a Fix Implemented (`dbd9a31`) | Locked R1b | R2a Candidate |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **F01** | `rt_hardkill_zero_fill_rusage` | `validate_record_conservation()` allowed `hard_killed=True` with non-`None` (`0`) `worker_children_rusage_delta_ns` | Strictly rejects `hard_killed=True` whenever `worker_children_rusage_delta_ns is not None` (never zero-fill unknown measurements) | FAIL | **PASS** |
| **F02** | `rt_cold_and_warm_both_true` | No mutual-exclusivity or index/lifecycle check on `is_cold_start` vs `worker_reused` | Enforces exact `bool`, rejects `(True, True)` and worker-attributed `(False, False)`, enforces `worker_episode_index == 0 <-> cold` and `> 0 <-> reused`, forbids `worker_reused and attributed_spawn_cpu_ns > 0`, cross-checks records against spawned workers in `events` | FAIL | **PASS** |
| **F03** | `rt_unretired_worker_not_vacuously_conserved` | `spawns=2, retires=1, all_ok=True` returned `all_conserved=True, worker_lifetime_conserved=True` vacuously | Unretired workers (`spawns > retires` or active FSM workers) force `lifecycle_completeness_status="PARTIAL"`, `worker_lifetime_conserved=False`, `all_conserved=False` while still permitting legitimate partial episode stats | FAIL | **PASS** |
| **F04** | `SUPP-01` (orphan retire) | Only checked duplicate worker IDs; accepted `CLEAN_RETIRE` without preceding spawn and `retires > spawns` | Enforces per-worker FSM (`UNBORN -> ACTIVE -> RETIRED`) across `events` (rejecting `UNBORN -> RETIRED`, `RETIRED -> ACTIVE`, duplicates) plus summary guards (`retires > spawns`, `kills > retires`) | FAIL | **PASS** |
| **F05** | `SUPP-02` (bidirectional conservation) | One-sided check (`rec_sum > lifetime_ep_sum_ns`) silently accepted omitted episodes (`1 ns` submitted vs `1,000,000 ns` in lifecycle) | Enforces **exact bidirectional equality** on identical metering basis (`sum(r.measured_cpu_ns for r on wid) == lifetime_ep_sum_ns` for every retired worker, including total omission `records=[]`), rejecting both over- and under-accounting | FAIL | **PASS** |
| **F06** | `SUPP-03` (incomplete ledger labeled full) | Incomplete (`PARTIAL` unretired or omitted-episode) lifecycles were labeled `FULL_COMBINED_PLUS_LIFECYCLE...` with `full_lifecycle_amortization_valid=True` | Explicit enum `LIFECYCLE_COMPLETENESS_STATES = ("COMPLETE", "PARTIAL", "UNAVAILABLE")`; only `COMPLETE` + `N > 0` emits `full_lifecycle_amortization_valid=True` and full-lifecycle amortized cost; `PARTIAL` and `UNAVAILABLE` return `None` full-lifecycle amortization; `N = 0` preserves `EMPTY_BATCH_NO_VALID_ESTIMATE` | FAIL | **PASS** |

### Metering-Basis Alignment for F05 (`SUPP-02`)
Both sides of the bidirectional equality operate on the **exact same cgroup v2 episode-differential basis**:
- `record.measured_cpu_ns`: per-episode `cpu.stat` (`usage_usec * 1000`) differential (`cg_after - cg_before`) for worker + descendants during that episode (excludes `parent_monitor_cpu_ns`, `lifetime_boot_cg_ns`, and `lifetime_idle_teardown_cg_ns`).
- `retire_event.lifetime_ep_sum_ns`: accumulated sum of `measured_cpu_ns` over all episodes executed by that retired `worker_instance_id` inside its cgroup v2 leaf (`lifetime_boot_cg_ns + lifetime_ep_sum_ns + lifetime_idle_teardown_cg_ns == lifetime_cg_total_ns`).

### R2a Differential Verification Summary (`logs/r2a_a03_37checks_and_supp.log`, `logs/r2a_rt_p01_functional.log`)
- **A03 Frozen 37 Checks (incl. CWD-013 & CWD-025 4/4)**: Locked `R1b` `34/37` -> `R2a` **`37/37 PASS`**.
- **A03 GPT Supplemental `SUPP-01..03`**: Locked `R1b` `0/3` -> `R2a` **`3/3 PASS`**.
- **Additional `F01–F06` FSM, Bidirectional, & Live `PARTIAL -> COMPLETE` Edge Cases**: **PASS**.
- **Unmodified `rt_p01/tests/test_rt_p01_functional.py`**: **`7/7 PASS`** (zero regression, `0` orphans, byte-identical `OmegaLPMR2` output).

---

## 3. R2b: Bounded Compute Control Research (`T01–T04`)

### 3.1 T01 — Resource Boundary Mathematical Model (`docs/RESOURCE_BOUNDARY_MODEL.md`)
- Established strictly disjoint, zero-double-counting **CPU-time** and **wall-clock** models separating: effective algorithmic compute ($W_{\text{eff}}$), monitoring/IPC ($M$), observation/trigger delay ($D_{\text{obs}}$), last uninterruptible quantum ($Q_{\text{last}}$), termination/release cost ($T_{\text{stop}}$), and lifecycle cost ($L_{\text{init}} + L_{\text{spawn}} + L_{\text{retire}}$).
- Derived the exact feasibility inequalities:
  $$H \ge D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} - \epsilon, \qquad B + \epsilon > M_{\text{fixed}} + D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}}$$
- Substituted inherited A03 Phase B empirical data: under formal $H = 0.0$ ($\epsilon_{\text{cpu}} = 0.20\text{ ms}$, $\epsilon_{\text{wall}} = 0.50\text{ ms}$), asynchronous `cgroup.kill` -> `SIGKILL` kernel teardown alone ($T_{\text{kill}}^{\text{cpu}} \approx 1.18\text{--}1.90\text{ ms}$ on `B2_1`, up to $+5.428\text{ ms}$ on `B2_2`; $T_{\text{kill}}^{\text{wall}} \approx 1.57\text{--}2.38\text{ ms}$ on `B3_1`) exceeds $\epsilon$ by $3\times\text{–}9.5\times$. Thus **polling optimization alone cannot close `FINAL_RESOURCE_CONTROL` under `H = 0.0`**.
- Strictly separated empirical maxima, statistical estimates, and provable worst-case bounds, proving that **no provable finite upper bound exists on non-RT WSL2** while explicitly scoping this claim to non-RT WSL2 (not generalizing to `PREEMPT_RT` / bare-metal isolated cores / RTOS).

### 3.2 T02 — Minimal Polling Revision (`34b3360`, `logs/r2b_t02_polling.log`)
- **Fixed `SUPP-04`**: Every path in `_compute_poll_timeout_s()` is now strictly upper-bounded by `rem_min_s = min(rem_cpu_s, rem_wall_s)` (`>= 0.0`); `poll_sleep_fine_s = 100 us` can never override a smaller remaining budget (`50 us` remaining: `R1b` `100.0 us` FAIL -> `T02` **`50.0 us` PASS** across idle, busy, and first-poll; verified across `1,352` grid combinations). Also removed `max(1.0, ...)` ms floor in `poller.poll()` fallback for `fd >= 1024`.
- **Mitigated Delayed-Burst Idle Oversleep**: Tightened CPU-bound idle backoff (`rem_cpu < rem_wall`) from R1b's `0.80 * rem_cpu` (`3040 us` at `3.8 ms` remaining) to `min(0.50 * rem_cpu, max(0, rem_cpu - 400 us), 1500 us)` (`1500 us`), while preserving wall-bound idle efficiency (`rem_wall <= rem_cpu` -> direct sleep `6000 us` when `6 ms` wall remains).
- **Mitigated First-Poll Blind Sleep**: Added backward-compatible `is_first_poll: bool = False` capping initial poll wait (`864 us` -> `250 us` on `2 ms` budget).
- **Regression Re-Verify (`logs/r2b_t02_reverify_r2a.log`)**: `37/37` + `SUPP-01..03` `3/3` + `test_rt_p01_functional.py` `7/7` + non-timed safety (`SLEEP_STALL`, delayed burst, `S3c_2`, `ESCAPED_BG_DAEMON_RETURN`, unpinned fallback) all **PASS** with `watchdog_headroom_ms = 0.0` unchanged.
- **Explicit Boundary**: Bounding `_compute_poll_timeout_s()` fixes software timeout calculation only; it does **not** guarantee OS wakeup latency or final post-`SIGKILL` resource budgets.

### 3.3 T03 — Alternative Compute Control Study & Minimal Prototype (`docs/CONTROL_MECHANISM_STUDY.md`, `prototype/bounded_quantum_controller.py`, `logs/r2b_t03_prototype.log`)
- Compared Options **A–E** and explicitly documented why Linux cgroup v2 `cpu.max` (periodic throttling -> wall overrun, no task termination) and `RLIMIT_CPU` (1-second granularity + Linux 6.18 WSL2 cputimer bug) are **not** standalone microsecond single-task hard budget solutions.
- Implemented a minimal runnable prototype of **Mechanism B + C (+ explicit D admission)**: cooperative bounded compute quanta & checkpoints inside our isolated `g4_r2` cgroup v2 persistent worker (`watchdog_headroom_ms = 0.0` unchanged) with transparent upfront feasibility admission and anti-cheating reporting (effective completed work units + admission rejection rate + non-completion rate + full conserved ledger).
- **Non-Timed Functional & Counterexample Verification (`logs/r2b_t03_prototype.log`)**:
  - `t03_coop_complete`: `COMPLETED`, `work_units = 5`, `hard_killed = False`, `worker_recycled = False`, `combined_cpu_ms = 2.2118`.
  - `t03_coop_early_stop` (`12.0 ms` CPU budget, `coop_reserve = 3.0 ms`): `COOP_EARLY_STOP`, **`work_units = 267`**, **`hard_killed = False`**, **`worker_recycled = False`**, **`combined_cpu_ms = 10.4861 ms`** (zero `SIGKILL` teardown, warm worker preserved!).
  - `t03_infeasible_reject` (CE-2): `ADMISSION_REJECTED`, `admission_rejection_rate = 0.25` transparently logged.
  - `t03_rogue_noncoop_ce1` (CE-1 rogue infinite loop ignoring checkpoints, `4.0 ms` budget): `OS_HARD_KILLED` (`WATCHDOG_CPU_LIMIT`), `hard_killed = True`, `worker_recycled = True`, `combined_cpu_ms = 5.261 ms` (`+1.261 ms` kernel teardown tail), `0` orphans, `worker_children_rusage_delta_ns = None` (F01 intact).
  - **Key Engineering Discovery**: In our first diagnostic test (`4.0 ms` budget, `coop_reserve = 1.0 ms`), checking only worker self CPU (`3.0 ms`) allowed `combined_cpu = worker + parent_monitor + IPC + audit` to exceed `4.0 ms` before worker self CPU reached `3.0 ms` — empirically confirming T01's inequality that `H_coop` MUST include parent monitoring, IPC, and `WorkerStateGuard` overhead (`M_fixed`), which sharply constrains usable cooperative work on `2.0 ms` budgets in CPython.

### 3.4 T04 — Platform Boundary Assessment (`docs/PLATFORM_BOUNDARY_ASSESSMENT.md`)
- **Status**: **`BLOCKED`** (`MISSING_AUTHORIZED_NATIVE_LINUX_HOST`). Verified host is WSL2 (`6.18.58.1-microsoft-standard-WSL2`, `systemd-detect-virt = wsl`, `Intel(R) Core(TM) 5 210H`, `12` vCPUs); no native bare-metal Linux host is provisioned.
- Delivered a minimal 4-probe × 2-platform falsification matrix (`P-PLAT-1..4`) separating WSL2 hypervisor preemption jitter (`H-PLAT-B`) from Linux kernel CPython `mmput()` teardown floor (`H-PLAT-A`) for A03 once native Linux is authorized.

---

## 4. Reproducible Verification Commands

```bash
cd /mnt/d/ai新架构及算力硬件开发/OMEGA_A02
PY=/home/zyd/miniforge3/envs/omega-rd/bin/python

# 1. R2a Differential Suite (reuses A03 0213ec07 frozen 37 checks + SUPP-01..03 + F01-F06 edge cases)
$PY -B rounds/gen21-r3/metering/g4_r2/tests/test_g4_r2a_reusing_a03_checks.py

# 2. R2b-T02 Polling Revision Suite (SUPP-04 differential + 1352-case bound sweep + non-timed safety)
$PY -B rounds/gen21-r3/metering/g4_r2/tests/test_g4_r2b_t02_polling.py

# 3. R2b-T03 Bounded Quantum Prototype Functional & Counterexample Suite
$PY -B rounds/gen21-r3/metering/g4_r2/tests/test_g4_r2b_t03_prototype.py

# 4. SHA256 Checksum Integrity (g4_r2 + all locked historical anchors)
(cd rounds/gen21-r3/metering/g4_r2 && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r3/metering && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r3/metering/rt_p01 && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r3/metering/g4_r1 && sha256sum -c SHA256SUMS)
(cd rounds/gen21-r2 && sha256sum -c SHA256SUMS)
```

---

## 5. Unclosed Limits & Recommended Next Steps for Independent Verification (A03)

1. **`G4` Remains `FAIL`**: Closing `F01–F06` and `SUPP-04` completes deterministic metering correctness, **not** hard real-time final resource control under `watchdog_headroom_ms = 0.0` on non-RT WSL2.
2. **A03 Independent Verification Scope**:
   - Re-verify `g4_r2` post-T02 (`34b3360`) against A03's Phase B-01 suite (`37/37` + `SUPP-01..04`).
   - Run timed validation of `T02` (`B2_1`, `B3_1`, `B_SUPP_DELAYED_BURST`) and `T03` validation matrix (`M-T03-1..4` in `docs/CONTROL_MECHANISM_STUDY.md`) under `heavy_bench.lock`.
   - Execute `T04` falsification matrix (`P-PLAT-1..4`) once an authorized bare-metal native Linux host is provisioned.
