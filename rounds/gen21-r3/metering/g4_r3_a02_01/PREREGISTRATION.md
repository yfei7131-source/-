# PROJECT Ω — G4-R3-A02-01 V2.0 FINAL: Preregistration & B01 Mathematical Model Erratum

**Execution Window**: Google Antigravity A02  
**Branch**: `rd/omega-a02-runtime`  
**Delivery Directory**: `rounds/gen21-r3/metering/g4_r3_a02_01/`  
**Status**: **LOCKED PRIOR TO FORMAL EXPERIMENT EXECUTION** (zero parameter changes, zero resampling, and zero selective deletion allowed after this commit).  
**Governance Lock**: `G1–G3 = PARTIAL`; `G4 = FAIL`; `Ω-LPM-R2 = NOT FROZEN`; `M3 LM-EGBS = RESEARCH CANDIDATE`; `Ω-Q = PAUSED`; Maturity `28%`.

---

## 1. Core Scientific Question (No Predetermined Outcome)

> **Can a constrained, low-overhead native execution mechanism—under real OS metering and complete cost accounting—correctly complete tasks or produce genuinely valuable, resumable compute progress within `2 ms` and `4 ms` CPU budgets?**

This round investigates feasibility only. It does **not** build a full production runtime and does **not** perform formal G4 acceptance.

---

## 2. Work Package R3-B / B01: Mathematical Model Incremental Erratum

This section provides an **incremental erratum** to `rounds/gen21-r3/metering/g4_r2/docs/RESOURCE_BOUNDARY_MODEL.md` (`0fefd813`, kept read-only) and incorporates all A03 independent audit corrections (`3d487b17:REPORT.md`, `R2-AUD-02`).

### 2.1 Trigger-Path Cost Model & Exact Feasibility Conditions

Let $\mathcal{A}$ be a clearly defined set of admissible executions under a given trigger headroom $H \ge 0$, formal budget $B > 0$, and formal post-budget tolerance $\epsilon \ge 0$, where the watchdog trigger threshold is $B_{\text{trig}} = B - H$.

For any execution $\omega \in \mathcal{A}_{\text{trig}}(H)$ that reaches the trigger threshold before completing cleanly, let:
- $\Delta_{\text{obs}}(\omega, H) \ge 0$: excess resource accrued between first crossing $B - H$ and monitor observation,
- $Q_{\text{rem}}(\omega, H) \ge 0$: residual uninterruptible compute committed at the trigger point,
- $T_{\text{stop}}(\omega, H) \ge 0$: termination and resource release cost incurred after the trigger decision.

Define the **joint worst-case post-trigger tail** as an explicit function of $H$:

$$
S(H) \;=\; \sup_{\omega \in \mathcal{A}_{\text{trig}}(H)} \bigl(\Delta_{\text{obs}}(\omega, H) + Q_{\text{rem}}(\omega, H) + T_{\text{stop}}(\omega, H)\bigr)
$$

And let $M_{\text{fixed}}(H) \ge 0$ denote fixed monitoring/control overhead prior to useful work under headroom $H$.

#### Exact Feasibility Requirements (Fixed $H$)
For a **fixed** headroom $H$, satisfying final resource compliance $R_{\text{final}}(\omega) \le B + \epsilon$ over $\mathcal{A}_{\text{trig}}(H)$ together with strictly positive pre-trigger usable compute margin requires:

$$
H \;\ge\; S(H) - \epsilon, \qquad H \;\ge\; 0, \qquad B - H - M_{\text{fixed}}(H) \;>\; 0 \tag{B01-1}
$$

#### Special Case: $H$-Independent Invariance Assumption
**Only under the explicit additional assumption** that $S(H) \equiv S$ and $M_{\text{fixed}}(H) \equiv M_{\text{fixed}}$ are independent of $H$ can (B01-1) be reduced to an **existence** condition for a feasible $H$:

$$
H_{\min} \;=\; \max(0,\, S - \epsilon), \qquad B \;>\; M_{\text{fixed}} + H_{\min} \tag{B01-2}
$$

#### Sufficient-Only Conservative Sum Bound (Correcting R2 `Eq. 1` & `Eq. 2`)
If an $H$-independent sum of separate component maxima is used:
$$
U_{\text{sum}} \;=\; D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} \;\ge\; S(H)
$$
then $H \ge U_{\text{sum}} - \epsilon$ is **sufficient only** under that assumption — **not necessary**, because separate component maxima need not coincide on the same execution $\omega$. Likewise, $B > M_{\text{fixed}} + \max(0, U_{\text{sum}} - \epsilon)$ is **only a sufficient condition for the existence of some feasible $H$**, and is **not** equivalent to $B - H - M_{\text{fixed}} > 0$ for an arbitrary fixed $H$ (retracting R2 `Eq. 2`'s erroneous `iff`).

### 2.2 Six Mandatory Conceptual Distinctions

1. **Fixed $H$ vs. Existence of a Feasible $H$**: Formal evaluation locks $H = 0.0$ (`watchdog_headroom_ms = 0.0`). Satisfying $\exists H \ge 0$ does not satisfy $H = 0.0$; conversely, failure at $H = 0.0$ does not preclude an internal cooperative stop reserve $H_{\text{coop}} > 0$ inside A-class tasks (which itself reduces usable compute budget $B - H_{\text{coop}}$ and does not modify formal `watchdog_headroom_ms = 0.0`).
2. **Joint Worst Case $S(H)$ vs. Sum of Component Maxima $U_{\text{sum}}$**: Always $S(H) \le U_{\text{sum}}$; $U_{\text{sum}}$ yields sufficient bounds only.
3. **Positive Available Budget vs. Minimum Task Completion Cost**: $B - H - M_{\text{fixed}}(H) > 0$ only implies nonzero available compute; completing a concrete task requires $B - H - M_{\text{fixed}}(H) \ge W_{\min}(\text{task})$. When $W_{\min}(\text{task}) > B - H - M_{\text{fixed}}(H)$, completion in a single slice is infeasible, and only **bounded resumable progress** across checkpoints can deliver useful value.
4. **Operation-Count Upper Bound vs. CPU-Time Upper Bound**: For A-class constrained programs, the runtime can deterministically enforce $N_{\text{ops}} \le K_{\max}$. Mapping $K_{\max}$ to CPU time depends on microarchitecture, clock frequency, memory hierarchy, and OS scheduling; therefore an operation-count bound is **not** an unconditional CPU-time proof.
5. **Empirical Maximum vs. Statistical Estimate vs. Provable Worst-Case Upper Bound (Epistemic Correction)**:
   - Empirical max $\hat{R}_{\max}^{(n)}$ over $n$ trials is a *lower bound* on the true worst case (a valid falsifier, never a guarantee).
   - Median/quantiles describe typical behavior only.
   - **Logical correction to R2 `L130–137`**: On non-RT WSL2, the absence of a kernel/hypervisor real-time guarantee means we **cannot prove a finite deterministic upper bound** (and empirical `T_kill > 200,000 ns` falsifies compliance with `<= 0.20 ms` at `H = 0.0`); **failing to prove a finite upper bound is NOT a proof that no finite upper bound exists**.
6. **Cumulative CPU Cost vs. Disjoint Wall-Clock Intervals**:
   - Wall-clock intervals $[t_0, t_1]$ are strictly non-overlapping on the monotonic timeline and include sleeping/blocking/preemption stalls ($W_{\text{block}} + J_{\text{preempt}}$).
   - Cumulative CPU cost sums CPU time across all threads/processes in the cgroup. Accepting A03's `R2-AUD-02` `sched_setaffinity` counterexample (`1 -> 12` vCPUs without `cpuset`), **$\Delta C_{\text{child}} + \Delta C_{\text{parent}} \le W_{\text{total}}$ does NOT hold for untrusted/B-class tasks unless kernel `cpuset` single-CPU confinement is enforced** (fixed in R3-A `D03`).

### 2.3 Disjoint Cost Paths by Execution Outcome

| Outcome Path | Disjoint CPU Cost Formula | Notes |
|---|---|---|
| **Clean Completion** | $C_{\text{clean}} = W_{\text{eff}} + M_{\text{ipc+mon}} + T_{\text{grace}}$ | Completes before hitting trigger $B - H$ or internal reserve $B - H_{\text{coop}}$. |
| **Cooperative Early Exit / Checkpoint** | $C_{\text{early}} = W_{\text{partial}} + M_{\text{coop}} + T_{\text{ckpt}}$ | Stops cleanly at internal reserve or hard op cap; $T_{\text{ckpt}}$ includes serialization, IPC, validation & file persistence; zero `SIGKILL`, worker stays warm. |
| **Upfront Admission Rejection** | $C_{\text{reject}} = M_{\text{admit}}$ | No worker spawned; rejection CPU & wall time explicitly logged (never zero-filled or omitted). |
| **Runtime Exception / Error** | $C_{\text{exc}} = W_{\text{before\_exc}} + M_{\text{exc}} + T_{\text{cleanup}}$ | Worker flagged dirty and retired cleanly after sealing episode clocks. |
| **Forced OS Termination (`cgroup.kill`)** | $C_{\text{kill}} = R_{\text{obs}} + Q_{\text{rem}} + T_{\text{kill}}$ | Includes kernel `do_exit()`/`mmput()` + `wait4` reap; if pre-first-check overhead $M_{\text{init}} > B - H$, trigger fires on first poll with $\Delta_{\text{obs}} \ge M_{\text{init}} - (B - H)$. |

### 2.4 Accepted A03 Historical Statistical Errata (Read-Only Heritage)

1. **`0213ec0` `BASE B3_1` wall trigger**: **`2/6`** passed `<= +500,000 ns` (correcting `PHASE_B_REPORT.md`'s mis-tally of `1/6`).
2. **`0213ec0` `B1_1` (`n = 28`) budget distribution**: spans 5 budgets `2/4/8/12/20 ms` with counts **`8/5/5/5/5`** (correcting R2 `L147`'s label `"2 ms budget"`).
3. **Final budget excess vs. post-trigger additional cost (`T_kill` tail)**: distinct metrics (`R1b B2_1` post-trigger CPU `1.162–1.516 ms` med `1.350 ms` vs final excess `1.180–4.378 ms`; `B2_2` worst post-trigger `5.152 ms` vs final excess `+5.428 ms`; `B3_1` post-trigger wall `1.422–2.176 ms` vs final excess `+1.571..+2.380 ms`).

---

## 3. Work Package R3-B / B02: Native Candidate Design & Checkpoint Channel Contract

- **Implementation**: Pure C11 (`src/omega_native_proto.h`, `src/omega_native_runner.c`), compiled with `gcc -O2 -std=c11 -Wall -Wextra -Werror`.
- **Fairness (`N0` vs `N1`)**: Identical binary, compiler flags, shared `omega_lcg_run_chunk` (`__attribute__((noinline))` + `asm volatile("" : "+r"(x))`, verified via `logs/build_and_objdump_audit.log` to execute `imul $0x19660d` + `add $0x3c6ef35f` on every iteration with zero elision/skipping), delegated cgroup v2 (`cpu.stat`, `cgroup.kill`, `cgroup.events`), `ppoll(2)` nanosecond watchdog (`watchdog_headroom_ms = 0.0`), `384 MiB` `RLIMIT_AS`, and `64 B` output limit.
- **Class Separation**:
  - **A-class** (`OMEGA_TASK_LCG_V1`): validated constrained compute with enforced actual operation limits (`max_ops_per_slice <= 20,000,000`, `check_stride = 32,768`), independent of caller claims, plus cooperative clock checks and resumable checkpoints.
  - **B-class** (`OMEGA_TASK_NONCOOP_SPIN`, `OMEGA_TASK_FORK_ESCAPE`, or unsupported `999`): either rejected upfront (`999`) or isolated solely by OS cgroup v2 `cgroup.kill`; A-class operation bounds are NEVER extended to B-class CPU-time guarantees.
- **Research Checkpoint Channel (`OmegaCheckpointV1`, Separate from 64 B Task Output)**:
  - **Fixed wire size**: exactly **`64 bytes`** (`128` hex chars); task output channel stays strictly `<= 64 B` (`"<ABSTAIN>"` on pause; `"<x>\n"` on completion).
  - **Fields**: `magic`, `schema_version`, `task_kind`, `algo_version`, `seed`, `total_iters`, `completed_iters`, `state_x`, `slice_index`, `cumulative_worker_cpu_ns`, `reserved_zero`, `fnv1a_checksum` (64-bit FNV-1a over first 56 bytes).
  - **Storage & Metering**: Persisted to `<ckpt-dir>/<episode_id>.ckpt` (0600) and transmitted over IPC; 100% of serialization, transfer, FNV-1a verification, disk write, hex decode, and restore CPU is included inside `combined_cpu_ns` (`measured_cpu_ns + parent_monitor_cpu_ns`) AND itemized in `checkpoint_io_cpu_ns`.
  - **Interface Compatibility**: Marked explicitly as **research-only extension channel** (not part of frozen `v1.1` `64 B` output field; does not claim formal `v1.1` compatibility).

---

## 4. N0-Only Precheck Calibration Receipt (Excluded from Formal Results)

Executed strictly under `/tmp/omega_v3_shared/heavy_bench.lock` via `src/run_precheck_calibration.py` (`data/precheck_n0_calibration.json`, independent seed **`901`**, N0 only, 0 N1 runs):

| Diag # | Mode | Seed | `total_iters` | `measured_cpu_ns` | `parent_mon_ns` | `combined_cpu_ns` | Indep OS `cpu.stat` Diff | Decision |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 1 | N0 | 901 | 400,000 | 382,000 | 70,213 | 452,213 | +2,000 ns | `< 5 ms` -> ×2 |
| 2 | N0 | 901 | 800,000 | 745,000 | 64,889 | 809,889 | +2,000 ns | `< 5 ms` -> ×2 |
| 3 | N0 | 901 | 1,600,000 | 1,630,000 | 86,767 | 1,716,767 | +3,000 ns | `< 5 ms` -> ×2 |
| 4 | N0 | 901 | 3,200,000 | 3,004,000 | 78,055 | 3,082,055 | 0 ns | `< 5 ms` -> ×2 |
| **5** | **N0** | **901** | **6,400,000** | **5,732,000** | **61,368** | **5,793,368** | **+3,000 ns** | **IN `[5, 8] ms` -> LOCKED** |

- **Locked Stress Workload**: **`STRESS_ITERS = 6,400,000`** (`5/8` diagnostic runs used; `CALIBRATED`).
- **Locked Short Workload**: **`SHORT_ITERS = 3,200`**.
- **Locked N1 Principled Parameters** (fixed from first principles, zero N1 tuning):
  - `N1_CHECK_STRIDE = 32,768` ops (~`30 μs`/chunk)
  - `N1_HARD_MAX_OPS_PER_SLICE = 20,000,000` ops
  - `N1_COOP_RESERVE_CPU_NS = 500,000` ns (`0.50 ms`, publicly disclosed; formal `watchdog_headroom_ms = 0.0` unchanged)
  - `N1_COOP_RESERVE_WALL_NS = 1,500,000` ns (`1.50 ms`)
  - `E08_MAX_SLICES_PER_CHAIN = 6`

---

## 5. Frozen Formal Experiment Matrix (E01–E08, ≤ 80 Submissions)

| Block | Task & Workload | Budgets (CPU / Wall) | Seeds & Interleaved Order | Worker Mode | Submissions |
|---|---|---:|---|---|---:|
| **E01** | Short (`3,200` iters), N0/N1 | `2,000,000` / `12,000,000` ns | `101:(N0,N1), 102:(N1,N0), 103:(N0,N1), 104:(N1,N0), 105:(N0,N1)` | Warm persistent | 10 |
| **E02** | Short (`3,200` iters), N0/N1 | `4,000,000` / `20,000,000` ns | `101:(N1,N0), 102:(N0,N1), 103:(N1,N0), 104:(N0,N1), 105:(N1,N0)` | Warm persistent | 10 |
| **E03** | Stress (`6,400,000` iters), N0/N1 | `2,000,000` / `12,000,000` ns | `101:(N0,N1), 102:(N1,N0), 103:(N0,N1)` | Warm persistent | 6 |
| **E04** | Stress (`6,400,000` iters), N0/N1 | `4,000,000` / `20,000,000` ns | `101:(N1,N0), 102:(N0,N1), 103:(N1,N0)` | Warm persistent | 6 |
| **E05** | Counterexamples (G1 op-cap/false-bound ×3, G2 unsupported/B-class ×3, G3 corrupt ckpt ×3) | `2/12 ms` (`G2_3`: `4/20 ms`) | `101–103` fixed | Upfront reject = no worker; live = isolated cgroup v2 | 9 |
| **E06** | Cold-start short (`3,200` iters), N0/N1 | `2,000,000` / `12,000,000` ns | `101:(N0,N1), 102:(N1,N0), 103:(N0,N1)` | Fresh spawn + retire per task (`force_fresh=1, force_retire_after=1`) | 6 |
| **E07** | N0 full stress reference (`6,400,000` iters) | `20,000,000` / `100,000,000` ns *(diagnostic ref only)* | `101, 102, 103` | Warm persistent | 3 |
| **E08** | Checkpoint recovery chains for all 6 E03/E04 N1 tasks | Same per-slice budget (`2/12` or `4/20 ms`) | Up to 5 continuation slices/chain (`<= 6` total); **explicit cross-OS-process recovery** (`RETIRE_WORKER` + `WARM_START`) on `E03_s102` and `E04_s102` before slice 2 | Warm + explicit cross-process PID swap | ≤ 30 |
| **Total** | | | | | **≤ 80** |

---

## 6. Frozen Judging Tolerances, Stop Conditions & A03 Admission Criteria

- **Raw Integer-ns Tolerance Judging**:
  - CPU pass: `combined_cpu_ns <= budget_cpu_ns + 200_000`
  - Wall pass: `measured_wall_ns <= budget_wall_ns + 500_000`
  - Cold-start (`E06`) judged separately on both execution-only `combined_cpu_ns` AND full cold `episode_total_with_lifecycle_cpu_ns = spawn + combined + teardown`.
- **Stop Conditions**: Halt affected package on untrusted metering, wrong LCG output, undetected boundary escape, or serious isolation defect; if any A03 admission condition fails, preserve all raw data honestly with zero retry/tuning loops.
- **Eight Section-7 Admission Conditions for `CANDIDATE_FOR_INDEPENDENT_VALIDATION`**:
  1. Affecting deterministic/metering/isolation defects closed (`R3-A` PASS + `0` conservation/residual failures).
  2. B01 mathematical erratum explicit and contradiction-free.
  3. E01 & E02: N1 achieves `5/5` correct completion within CPU & wall tolerance in each block.
  4. E03 & E04: N1 produces correct completion or real budget-driven resumable progress within per-slice tolerance.
  5. E08: sufficient real budget-driven recovery coverage, all 6 chains finish with exact reference output, ≥1 cross-OS-process recovery verified, full cumulative cost recorded.
  6. E08 efficiency screen: every recovery chain cumulative CPU `<= 4.0×` paired E07 N0 reference and completes within `<= 6` slices (engineering feasibility filter, not formal G4 gate).
  7. E05: `9/9` counterexamples safely handled, no false pass, no undisclosed boundary escape.
  8. Verifiable incremental control/resumability value over N0.
