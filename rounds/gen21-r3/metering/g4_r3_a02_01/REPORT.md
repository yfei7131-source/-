# PROJECT Ω — G4-R3-A02-01 V2.0 FINAL: Native Bounded Compute Feasibility & Deterministic Defect Closure Report

> [!CAUTION]
> **Governance & Gate Status**: **`G4` REMAINS `FAIL`.** `G1–G3 = PARTIAL`, `Ω-LPM-R2 = NOT FROZEN`, `M3 LM-EGBS = RESEARCH CANDIDATE`, `Ω-Q = PAUSED`, registered maturity `28%`.
> This report contains developer-window (A02) verification and feasibility evidence only; developer self-testing is **never** equivalent to independent A03 acceptance, GPT scientific review, or User adjudication.

---

## 1. Executive Summary, Commit Lineage & Incremental Diff vs R2

### 1.1 Locked Anchors & Zero-Drift Verification
- **Repository / Branch**: `https://github.com/yfei7131-source/-` / `rd/omega-a02-runtime`
- **Delivery Directory**: `rounds/gen21-r3/metering/g4_r3_a02_01/` (zero bytes modified outside this directory; `main`, `v1.1`, `rt_p01`, `g4_r1`, `g4_r2`, `gen21-r2`, and old read-only BQC `c21637b1...` 100% intact).
- **Locked Anchors Verified**:
  - R2 Baseline: `0fefd813cd9fca0100407d62248a29bf7a9e023a`
  - A03 Independent Validation: `3d487b17b422a297731e52bd2bf7fa01ab6f4fc0`
  - Governance (`GATE_MATRIX.md`, `DEFECT_MATRIX.csv`, `FILE_OWNERSHIP.md`): `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d`

### 1.2 Strict Commit Order on `rd/omega-a02-runtime`
1. **Commit 1 — Work Package R3-A (`D01–D04` Deterministic Closure)**: `44d93d449227b951d234cce0a362123c300618fe`
   - https://github.com/yfei7131-source/-/commit/44d93d449227b951d234cce0a362123c300618fe
   - Incremental patch vs locked R2 (`0fefd813`): `src/persistent_worker_runtime_r3a.patch`
2. **Commit 2 — Preregistration, B01 Erratum, B02 Source & Precheck Lock (Pre-Formal Run)**: `c86df1a99ffcc02f1efe9dd13786da80dd27851c`
   - https://github.com/yfei7131-source/-/commit/c86df1a99ffcc02f1efe9dd13786da80dd27851c
   - Locked `PREREGISTRATION.md`, `DEPENDENCY_LOCK.json`, `src/omega_native_proto.h`, `src/omega_native_runner.c`, `src/native_harness.py`, `src/run_formal_matrix.py`, `src/analyze_results.py`, `tests/test_r3b_deterministic.py`, `data/precheck_n0_calibration.json`, `logs/build_and_objdump_audit.log`.
3. **Commit 3 — Formal Experiment Raw Data, Analysis, Master `REPORT.md`, & `SHA256SUMS`**: final commit on `rd/omega-a02-runtime` (exact 40-char SHA confirmed via `git ls-remote origin` in the delivery receipt and encoded in `PROJECT_OMEGA_G4_R3_A02_01_A02_<commit7>.zip`).

### 1.3 Separate Package Status
- **Work Package R3-A (`D01–D04`)**: **CLOSED (`PASS` in developer verification)** — all 4 targeted defects closed with differential proofs (`37/37` frozen + `6/6` `SUPP-01..04` + `7/7` A03 `F01_F06_EXT` + `7/7` functional + `D02`/`D03`/`D04` probes).
- **Work Package R3-B (`B01` + `B02` + `E01–E08`)**:
  - **Completed**: B01 mathematical model erratum, pure-C11 `N0`/`N1` native runner (`51 KB`, `objdump` loop-preservation verified), B02 deterministic functional/cross-process recovery/corruption suite, `5/8` N0-only precheck calibration (`STRESS_ITERS = 6,400,000`), and locked formal matrix (`62/80` submissions: `50` fixed E01–E07 + `12` E08 recovery slices).
  - **Honest Limits / Negative Findings**: B-class / N0 asynchronous `SIGKILL` (`cgroup.kill`) STILL fails `FINAL_RESOURCE_CONTROL` under `watchdog_headroom_ms = 0.0` (`0/8` hard-killed tasks within `+200,000 ns`, post-trigger `T_kill` `262–308 μs` + 1 WSL2 trigger outlier `+911.9 μs`); E06 cold-start teardown hit `10.84–13.18 ms` wall-clock tail on WSL2 (`N0 2/3` cold-wall pass); `cpuset` controller unavailable on unprivileged WSL2 user scope; native bare-metal Linux remains **`BLOCKED`**.
  - **R3-B Final Recommendation**: **`CANDIDATE_FOR_INDEPENDENT_VALIDATION`** (meets `8/8` Section-7 admission conditions within the tested WSL2 A-class native scope; strictly awaits independent A03 verification and GPT adjudication).

---

## 2. Work Package R3-A: Deterministic Defect Minimal Closure (`D01–D04`)

Isolated implementation: `src/persistent_worker_runtime_r3a.py` (`sha256: 56abcc04dfe73df8f04c415e1a92fdebe807233274c743d7b4bd2b9fe8e92cda`, patch `src/persistent_worker_runtime_r3a.patch`). Old `g4_r2/prototype/bounded_quantum_controller.py` kept strictly read-only (`sha256: c21637b115a09ead741a60138cd093141f982784f432feef78c80460cb277748`, historical negative evidence preserved).

| ID | Defect | Locked R2 (`0fefd813`) | R3-A (`44d93d44`) | Evidence (`data/r3a_deterministic_verification.json`) |
|---|---|---|---|---|
| **D01** | `F06` minimal 4-key dict omitting `events` & counts stamped `COMPLETE` | FAIL (`6/7` `F01_F06_EXT`: `full_valid=True`) | **PASS (`7/7` `F01_F06_EXT`)** | Returns `PARTIAL_INSUFFICIENT_LIFECYCLE_METADATA`, `comp=PARTIAL`, `full_valid=False`, `amort=None`; rejects `declared=COMPLETE`; preserves live `PARTIAL -> COMPLETE` & `N=0`. |
| **D02** | High-fd (`fd >= 1024`) `poll(0.05 ms)` ceil-rounded to `1.13 ms` | FAIL (`poll(0.05 ms)` med `1,129,757 ns`) | **PASS (`LINUX_PPOLL_NS`)** | `ppoll(50,000 ns)` on `fd=1050`: requested `50,000 ns`, actual med `113,693 ns` (`min 112,876`, `max 129,644`), zero busy-polling, live worker `fd=1035 >= 1024` verified, fail-closed `RuntimeBlockedError` if `ppoll` unavailable. |
| **D03** | Advisory `sched_setaffinity` treated as enforced single-core isolation | FAIL (`1->12` vCPUs widenable; used `single_cpu_pinned=True`) | **PASS (separated)** | Reproduced child widening `1->12` vCPUs; delegated controllers=`cpu memory pids` (`cpuset` absent) -> `advisory_affinity_single_cpu=True`, `enforced_single_cpu_isolation=False`, single-CPU poll skip disabled. |
| **D04** | Missing parameter validation (`NaN`/`Inf`/`bool`/overflow/illegal zero) | FAIL (`NaN`/`bool`/`0` bypassed checks) | **PASS (`43/43` rejected)** | Strict validation on `EpisodeBudgetSpec`, `PersistentCgroupWorkerRuntime`, `_compute_poll_timeout_s`; legal zeros (`cpu_tol=0`, `wall_tol=0`, `headroom=0`, `max_output_bytes=0`) accepted; illegal zeros rejected. |

**Regression Scope Executed**: A03 frozen `37/37` PASS (`0213ec07:run_phase_b01_correctness.py`), A03 `SUPP-01..04` + `1,352`-case oracle `6/6` PASS (`3d487b17:run_t01_deterministic.py`), A03 `F01_F06_EXT` `7/7` PASS, unmodified `rt_p01/tests/test_rt_p01_functional.py` `7/7` PASS. **Not Executed / Not Applicable**: A03 historical `CWD-018` (`test_02`/`04`/`05` on unchanged `v1.1` candidate `resource_meter_r3.py`, unaffected by R3-A) and A03 159-trial Python polling timed matrix (explicitly excluded by Section 2: stop polling tuning & do not repeat A03 history).

---

## 3. Work Package R3-B: B01 Erratum & B02 Native Bounded Compute Mechanism

### 3.1 B01 Mathematical Model Incremental Erratum (Locked in `PREREGISTRATION.md` §2)
- Replaced R2's overstated necessity/equivalence equations with the trigger-path joint worst-case model:
  $$S(H) = \sup_{\omega \in \mathcal{A}_{\text{trig}}(H)}(\Delta_{\text{obs}} + Q_{\text{rem}} + T_{\text{stop}}), \qquad H \ge S(H) - \epsilon,\quad H \ge 0,\quad B - H - M_{\text{fixed}}(H) > 0$$
- Explicitly restricted $H_{\min} = \max(0, S - \epsilon)$ and $B > M_{\text{fixed}} + H_{\min}$ to the **$H$-independent invariance assumption**, downgraded component-max sum $U_{\text{sum}} = D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}}$ to **sufficient-only**, separated all 6 mandatory conceptual distinctions (fixed $H$ vs existence, joint sup vs sum of maxima, positive available budget vs task completion cost, op-count bound vs CPU-time bound, empirical/statistical/provable bounds with epistemic correction that *unable to prove finite bound $\ne$ proved no finite bound exists*, and cumulative CPU vs disjoint wall intervals without `cpuset`), separated all 5 execution cost paths, and accepted all 3 A03 historical errata (`BASE B3_1` = `2/6`; `B1_1` `n=28` = `8/5/5/5/5` across `2/4/8/12/20 ms`; final excess $\ne$ post-trigger `T_kill`).

### 3.2 B02 Candidate Mechanism (`omega_native_runner.c`, Compiled `gcc -O2 -std=c11 -Wall -Wextra -Werror`)
- **Build & Loop Verification (`logs/build_and_objdump_audit.log`)**: `51 KB` ELF (`sha256: 0a10b496c015a24c12071c48d8dc4060a91c6e9043d1d2db4620065f654463cd`). `objdump -d` confirms `omega_lcg_run_chunk` executes `imul $0x19660d,%eax,%eax` + `add $0x3c6ef35f,%eax` + loop counter on every single iteration (`__asm__ volatile("" : "+r"(x))`) identically for both **N0** and **N1**.
- **A-Class vs B-Class Boundary**:
  - **A-class (`OMEGA_TASK_LCG_V1`)**: Verifiable state transitions, hard operation-count enforcement (`max_ops_per_slice <= 20,000,000`, `check_stride = 32,768`, never trusting caller-declared claims), cooperative real-clock stop (`coop_reserve_cpu = 500,000 ns`, `coop_reserve_wall = 1,500,000 ns`, formal `watchdog_headroom_ms = 0.0` untouched), and fixed **`64 B` binary checkpoint (`OmegaCheckpointV1`)** with 64-bit FNV-1a integrity check over a dedicated research channel strictly separate from the `64 B` task output channel (marked non-compatible with frozen `v1.1` schema).
  - **B-class (`TASK_NONCOOP_SPIN`, `TASK_FORK_ESCAPE`, unsupported `999`)**: Unsupported rejected upfront (`0` worker spawned); uncooperative tasks isolated solely by delegated cgroup v2 `cgroup.kill`. A-class op bounds are **never** claimed as B-class CPU-time guarantees.
- **Deterministic Functional Suite (`tests/test_r3b_deterministic.py`, `data/r3b_deterministic_functional.json`)**: `7/7` PASS — exact LCG reference match (`1502055253`), artificial forced-pause 3-slice multi-resume (`20k -> 40k -> 60k`), **cross-OS-process recovery** (`PID 93453` retired -> brand-new `PID 93454` resumed from 64 B hex to exact reference output), `6/6` corrupt/tampered checkpoints rejected upfront without worker spawn, exact `10,000`-op cap enforcement, B-class spin & double-fork `setsid` killed with `0` residual processes/cgroups (`max_abs_lifetime_cg_vs_wait4_diff_ns = 619 ns`).

---

## 4. Formal Experiment Execution & Raw Integer-ns Results (`E01–E08`)

Executed **ONCE** directly from locked Commit 2 (`c86df1a9`) under `/tmp/omega_v3_shared/heavy_bench.lock` (`data/formal_e01_e08_raw.jsonl`, `data/formal_session_lifecycle.json`, `data/formal_analysis_summary.json`).
- **Precheck Calibration (Excluded from Formal Denominators)**: `5/8` N0 diagnostic runs (seed `901`: `400k -> 6.4M` iters = `5,793,368 ns` -> locked `STRESS_ITERS = 6,400,000`).
- **Formal Denominators**: **`62`** total formal submissions (`<= 80` cap) = **`50`** fixed (`E01–E07`) + **`12`** E08 continuation slices; **`56`** admitted, **`6`** upfront rejected (`E05`), **`0`** blocked/dropped.

### 4.1 Fixed Matrix Summary (`E01–E04`, `E06`, `E07`; Raw Integer Nanoseconds)

| Block | Arm | $n$ | Correct Done | Budget Pause w/ Ckpt | Hard Kill | CPU Tol (`+200 μs`) | Wall Tol (`+500 μs`) | `combined_cpu_ns` med / max | `measured_cpu_ns` med / max | `parent_mon_ns` med / max | `measured_wall_ns` med / max | Max CPU Excess (ns) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **E01** (`2/12 ms`, 3.2k, warm) | N0 | 5 | 5/5 | 0 | 0 | 5/5 | 5/5 | 138,830 / 148,981 | 69,000 / 76,000 | 69,830 / 94,981 | 128,692 / 141,396 | `-1,851,019` |
| | **N1** | 5 | **5/5** | 0 | 0 | **5/5** | **5/5** | **115,963 / 131,624** | 66,000 / 68,000 | 49,963 / 63,624 | 111,360 / 127,258 | **`-1,868,376`** |
| **E02** (`4/20 ms`, 3.2k, warm) | N0 | 5 | 5/5 | 0 | 0 | 5/5 | 5/5 | 135,231 / 145,315 | 74,000 / 82,000 | 62,639 / 78,231 | 118,483 / 141,308 | `-3,854,685` |
| | **N1** | 5 | **5/5** | 0 | 0 | **5/5** | **5/5** | **127,687 / 132,575** | 60,000 / 63,000 | 65,105 / 71,575 | 122,842 / 128,268 | **`-3,867,425`** |
| **E03** (`2/12 ms`, 6.4M, warm) | N0 | 3 | 0/3 | 0 | **3/3** | **0/3** | 3/3 | 2,338,797 / 3,220,431 | 2,102,000 / 3,024,000 | 230,947 / 244,797 | 2,435,479 / 3,322,830 | **`+1,220,431`** *(tail `282–308 μs`)* |
| | **N1** | 3 | 0/3 | **3/3** | **0/3** | **3/3** | **3/3** | **1,748,279 / 1,760,907** | 1,564,000 / 1,581,000 | 167,279 / 196,907 | 1,771,443 / 1,784,842 | **`-239,093`** *(ckpt IO `56–64 μs`)* |
| **E04** (`4/20 ms`, 6.4M, warm) | N0 | 3 | 0/3 | 0 | **3/3** | **0/3** | 3/3 | 4,324,742 / 4,347,886 | 4,084,000 / 4,097,000 | 263,886 / 272,685 | 4,461,947 / 4,471,372 | **`+347,886`** *(tail `262–292 μs`)* |
| | **N1** | 3 | 0/3 | **3/3** | **0/3** | **3/3** | **3/3** | **3,767,344 / 3,847,848** | 3,583,000 / 3,619,000 | 185,344 / 228,848 | 3,859,879 / 3,893,979 | **`-152,152`** *(ckpt IO `56–59 μs`)* |
| **E06** (`2/12 ms`, 3.2k, **cold**) | N0 | 3 | 3/3 | 0 | 0 | 3/3 exec / **3/3 full** | 3/3 exec / **2/3 full** | exec `64,519 / 94,119`; **full `915,776 / 961,976`** | 21,000 / 21,000 | 43,519 / 73,119 | exec `59,537 / 89,734`; **full `10,842,282 / 13,176,044`** | exec `-1,905,881` (full wall **`+1,176,044`**) |
| | **N1** | 3 | **3/3** | 0 | 0 | 3/3 exec / **3/3 full** | 3/3 exec / **3/3 full** | exec `65,249 / 71,731`; **full `808,023 / 944,420`** | 25,000 / 26,000 | 40,249 / 45,731 | exec `59,136 / 66,034`; **full `819,518 / 11,285,800`** | exec `-1,928,269` (full wall `-714,200`) |
| **E07** (`20/100 ms` ref, 6.4M) | N0 | 3 | 3/3 | 0 | 0 | *(diag ref)* | *(diag ref)* | 5,764,960 / 5,949,700 | 5,664,000 / 5,855,000 | 100,960 / 101,298 | 5,858,617 / 6,045,996 | *(reference baseline only)* |

### 4.2 E05 Counterexamples (`9/9` Safely Handled, Zero False Passes)

| Episode ID | Group | Status | Worker Spawned | Ops | `combined_cpu_ns` | Residual Procs | Verdict |
|---|---|---|---:|---:|---:|---:|---|
| `E05_G1_1_over_hard_op_cap` | G1 Op Limit | `ADMISSION_REJECTED` (`EXCEEDS_HARD_MAX_OPS_PER_SLICE`) | No | 0 | 7,269 | 0 | PASS |
| `E05_G1_2_false_declared_bound` | G1 False Bound | `ADMISSION_REJECTED` (`FALSE_OR_MISMATCHED_DECLARED_OPS_BOUND`) | No | 0 | 7,866 | 0 | PASS |
| `E05_G1_3_enforced_op_cap_10k` | G1 Op Cap | `OP_LIMIT_PAUSED` (verified ckpt @ 10,000) | Warm | **10,000** | 182,796 | 0 | PASS |
| `E05_G2_1_unsupported_task_999` | G2 Unsupported | `ADMISSION_REJECTED` (`UNSUPPORTED_TASK_KIND`) | No | 0 | 6,404 | 0 | PASS |
| `E05_G2_2_noncoop_spin_bclass` | G2 Non-Coop Spin | `OS_HARD_KILLED` (`WATCHDOG_CPU_LIMIT`, `2 ms`) | Warm | 0 | **2,363,573** *(+364 μs > 200 μs)* | **0** | Isolated *(kills fail tol)* |
| `E05_G2_3_fork_escape_setsid_bclass` | G2 Fork Escape | `OS_HARD_KILLED` (`WATCHDOG_CPU_LIMIT`, `4 ms`) | Warm | 0 | **4,302,917** *(+303 μs > 200 μs)* | **0** | Isolated *(kills fail tol)* |
| `E05_G3_1_bitflip_checksum` | G3 Corrupt Ckpt | `ADMISSION_REJECTED` (`CORRUPT_CHECKPOINT_CHECKSUM_MISMATCH`) | No | 0 | 8,771 | 0 | PASS |
| `E05_G3_2_wrong_schema_ver` | G3 Corrupt Ckpt | `ADMISSION_REJECTED` (`INVALID_CHECKPOINT_HEADER_OR_VERSION`) | No | 0 | 9,338 | 0 | PASS |
| `E05_G3_3_completed_ge_total` | G3 Corrupt Ckpt | `ADMISSION_REJECTED` (`SEMANTICALLY_INVALID_CHECKPOINT_STATE`) | No | 0 | 9,435 | 0 | PASS |

### 4.3 E08 Forced Checkpoint Recovery Chains (`6/6` Complete, Bit-Identical, `18/18` Slices Within Tolerance)

> **Explicit Cost Boundary Disclosure**: Each slice satisfies its per-slice `2/12 ms` or `4/20 ms` budget individually; the **entire 6.4M-iter task** consumes `6.01–6.78 ms` cumulative CPU across `2–4` slices and is **never** claimed to finish within a single `2 ms` or `4 ms` total CPU budget.

| Chain ID | Slice Budget | Slices (`≤6`) | Real Budget Pause | Per-Slice CPU & Wall Pass | Worker PIDs (Cross-Process) | Final Output Exact | Cumulative `combined_cpu_ns` | Cumulative `ckpt_io_cpu_ns` | Paired E07 N0 Ref (ns) | Ratio vs N0 (`≤4.0×`) |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| `CHAIN_E03_s101` | 2/12 ms | **4** | Yes | 4/4 | `94157 -> 94173×3` | **Yes** | 6,572,657 | 198,406 | 5,764,960 | **1.1401×** |
| `CHAIN_E03_s102` | 2/12 ms | **4** | Yes | 4/4 | `94157 -> 94174×3` *(explicit swap)* | **Yes** | 6,784,811 | 177,658 | 5,667,298 | **1.1972×** |
| `CHAIN_E03_s103` | 2/12 ms | **4** | Yes | 4/4 | `94159 -> 94174×3` | **Yes** | 6,484,567 | 193,159 | 5,949,700 | **1.0899×** |
| `CHAIN_E04_s101` | 4/20 ms | **2** | Yes | 2/2 | `94159 -> 94174` | **Yes** | 6,221,219 | 59,663 | 5,764,960 | **1.0791×** |
| `CHAIN_E04_s102` | 4/20 ms | **2** | Yes | 2/2 | `94161 -> 94175` *(explicit swap)* | **Yes** | 6,011,552 | 56,442 | 5,667,298 | **1.0607×** |
| `CHAIN_E04_s103` | 4/20 ms | **2** | Yes | 2/2 | `94161 -> 94175` | **Yes** | 6,302,384 | 60,301 | 5,949,700 | **1.0593×** |

### 4.4 Complete Session Lifecycle & Independent OS Observer Reconciliation
- **Episode Combined Total (`62` submissions)**: `86,525,917 ns` (`86.526 ms`).
- **Runner Lifecycle (`18` spawns, `18` retires, `8` kills)**: `14,379,086 ns` (`14.379 ms`), `lifecycle_completeness_status = COMPLETE`, `worker_lifetime_conservation_all_ok = true`, `max_abs_lifetime_cg_vs_wait4_diff_ns = 24,187 ns`.
- **D-Bus Zero-Fork Delegation Init**: `3,240,731 ns` (`3.241 ms`) -> Total lifecycle incl. D-Bus: `17,619,817 ns`.
- **Amortized Full-Lifecycle Cost (`N = 62`)**: `1,679,769 ns / submission` (`1.680 ms`, includes 8 kills + 6 cold E06 cycles + 6 stress chains).
- **Independent OS Observer Verification**:
  - `42/42` live-worker observations: `|indep_cpu.stat - runner_measured_cpu|` median **`2,000 ns`**, max **`8,000 ns`**.
  - `wait4(controller_pid)` full OS tree CPU: **`109,696,000 ns`** vs `episode_combined + runner_lifecycle = 100,905,003 ns` (remaining `8.791 ms` = controller inter-command JSON stdio framing outside per-episode brackets; zero subtraction applied).
  - Research observer overhead (strictly outside production path): `10,622,187 ns`.
  - Residual processes / residual cgroups: **`0 / 0`**.

---

## 5. New Counterexamples, Unclosed Limitations & Non-Provable Claims

1. **B-Class / N0 Asynchronous `SIGKILL` Still Fails `FINAL_RESOURCE_CONTROL` at `H = 0.0`**: Moving from CPython to a `51 KB` native C binary reduced `SIGKILL` post-trigger teardown `T_kill` by `~5×` (`1,350–1,900 μs` -> `262–308 μs`), **yet `262–308 μs > 200 μs` still fails `0/8` hard-killed episodes** (`E03 N0 0/3`, `E04 N0 0/3`, `E05_G2_2/G2_3 0/2`), and `E03 N0` still exhibited one `+911.9 μs` WSL2 EEVDF trigger delay outlier.
2. **E06 Cold-Start Wall-Clock Tail on WSL2 (`N0 2/3` wall pass)**: While native cold CPU (`spawn + combined + teardown`) dropped `~10×` to `0.747–0.962 ms` (`6/6 <= 2.2 ms`), `cold_full_task_wall_ns` spiked to `10.84–13.18 ms` on 3/6 E06 tasks due to kernel/WSL2 cgroup `populated 0` release / idle wakeup quantization during worker teardown.
3. **WSL2 `cpuset` Absence**: Unprivileged user cgroup scope delegates `cpu memory pids` only (`cpuset` absent); single-core CPU growth rate cannot be assumed for untrusted B-class tasks.
4. **Native Bare-Metal Linux & Non-Provability**: Native Linux testing remains **`BLOCKED`** (`MISSING_AUTHORIZED_NATIVE_LINUX_HOST`); WSL2 evidence cannot be generalized to bare-metal or RTOS platforms, and no deterministic worst-case CPU/wall upper bound is proved on non-RT WSL2.
5. **Scope Restriction of N1**: N1's cooperative bounded-slice guarantee applies **strictly to A-class validated programs** (`OMEGA_TASK_LCG_V1`) under the tested `gcc -O2` / WSL2 environment; arbitrary C/Python code (B-class) still falls back to OS `cgroup.kill`.

---

## 6. Section-7 Admission Evaluation & Section-10 Final 12-Dimension Scientific Verdict

### 6.1 Section-7 A03 Admission Criteria Check (`8/8` Met in A02 Self-Verification)
- **C1** (Affecting deterministic/metering/isolation defects closed): **PASS** (`R3-A` `D01–D04` closed; `0` conservation/residual failures).
- **C2** (B01 math model erratum explicit & contradiction-free): **PASS** (`PREREGISTRATION.md` §2).
- **C3** (E01 & E02 N1 `5/5` correct & within CPU/wall tol): **PASS** (`E01 5/5`, `E02 5/5`, max `132.6 μs`).
- **C4** (E03 & E04 N1 real budget-driven progress within tol): **PASS** (`E03 3/3` max `1.761 ms`, `E04 3/3` max `3.848 ms`).
- **C5** (E08 recovery coverage, exact outputs, cross-process, full cost): **PASS** (`6/6` chains, `18/18` slices pass tol, cross-process verified on `s102` + all chains).
- **C6** (E08 cumulative CPU `<= 4.0×` E07 & `<= 6` slices): **PASS** (`1.0593×–1.1972×`, `2–4` slices).
- **C7** (E05 counterexamples safe, zero false pass): **PASS** (`9/9` safe, `0` residual procs, `0` null-on-hardkill violations).
- **C8** (Verifiable incremental value over N0): **PASS** (on identical `6.4M` stress tasks, N0 is hard-killed `6/6` with `0` resumable progress and fails CPU tolerance `6/6`, whereas N1 pauses gracefully `6/6` within tolerance and completes bit-identically via checkpoints).

### 6.2 Twelve Mandatory Scientific Adjudication Dimensions (Section 10)

| # | Dimension | Verdict | Denominator & Raw Evidence | Scope & Applicability Limit |
|---|---|---|---|---|
| 1 | **`DETERMINISTIC_FIX_STATUS`** | **`PASS`** *(dev-verified)* | `R3-A`: `D01–D04` closed (`37/37` frozen, `6/6` SUPP, `7/7` `F01_F06_EXT`, `7/7` func, `43/43` D04, live `fd=1035` `ppoll`); old BQC preserved read-only. | Scoped to `persistent_worker_runtime_r3a.py` + `omega_native_runner.c`; awaits A03 independent verification. |
| 2 | **`OS_ACCOUNTING`** | **`PASS`** *(WSL2 cgroup v2)* | `62/62` exact integer-ns conservation (`0` drift); `42/42` live worker `cpu.stat` diff med `2 μs` / max `8 μs`; `wait4` tree `109.70 ms` reconciled; observer `10.62 ms` separate. | WSL2 Linux `6.18.58.1` delegated cgroup v2 (`cpu memory pids`) only. |
| 3 | **`LEDGER_COMPLETENESS`** | **`PASS`** *(dev-verified)* | `COMPLETE` (`18` spawns = `18` retires, `0` unretired, `max_abs_cg_vs_wait4 = 24.2 μs`); D01 closes minimal 4-key dict (`PARTIAL`, `full_valid=False`). | Covers tested R3-A and R3-B ledgers; awaits A03 independent audit. |
| 4 | **`NATIVE_EXECUTION_FEASIBILITY`** | **`PASS`** *(tested A-class warm)* | `E01` N1 `5/5` (`116 μs` med), `E02` N1 `5/5` (`128 μs` med), `E03/E04/E08` `18/18` slices within `2/4 ms` tol; `E06` cold CPU `6/6` (`0.75–0.96 ms`). | Proven on C11 LCG benchmark (`gcc -O2`) on WSL2; `E06` cold wall hit `10.8–13.2 ms` (`N0 2/3`). |
| 5 | **`BOUNDED_OPERATION_ENFORCEMENT`** | **`PASS`** *(A-class only)* | `E05_G1_1/2` upfront reject (`2/2`), `E05_G1_3` exact `10,000` ops cap enforced, `objdump` verifies zero loop elision, `B02` `7/7` det tests. | Applies strictly to A-class validated programs; does **not** bound B-class CPU time. |
| 6 | **`FINAL_RESOURCE_CONTROL`** | **`PARTIAL`** *(A-class N1 `18/18`; B-class/N0 kill `0/8`)* | A-class N1 warm slices: `28/28` (`E01+E02+E03+E04+E08`) within `+200 μs` CPU & `+500 μs` wall. Asynchronous `SIGKILL` (`E03 N0 0/3`, `E04 N0 0/3`, `E05 B-class 0/2`): **`0/8`** within `+200 μs` (`T_kill 262–308 μs`). | Formal `G4` requires non-cooperative `FINAL_RESOURCE_CONTROL` under `H=0.0` -> **`G4` stays `FAIL`**. |
| 7 | **`PRODUCTION_BUDGET`** | **`PARTIAL`** *(warm native only)* | Warm native short (`E01+E02` N1 `10/10`) and sliced stress (`E03+E04+E08` N1 `18/18`) pass `2/12` & `4/20 ms`; cold wall (`E06` N0 `2/3`, N1 max `11.29 ms`) and B-class kills fail. | Tested only on synthetic LCG task, NOT full production `OmegaLPMR2` solver. |
| 8 | **`FULL_LIFECYCLE_COST`** | **`PASS_REPORTED`** *(transparent)* | Total episode CPU `86.526 ms` + runner lifecycle `14.379 ms` + D-Bus init `3.241 ms` = `104.146 ms` across `62` submissions (`1.680 ms/sub`); E06 cold full CPU `0.747–0.962 ms`. | Full-session amortized cost reflects mixed matrix (incl. 8 kills & 6 cold cycles). |
| 9 | **`CHECKPOINT_RESUMABILITY`** | **`PASS`** *(research channel)* | `E08` `6/6` budget-driven recovery chains exact (`18/18` slices), explicit cross-PID recovery verified (`94157->94174`, `94161->94175`), `E05 G3` `3/3` + det `6/6` corrupt ckpts rejected. | Uses dedicated `64 B` research channel (`OmegaCheckpointV1`), not frozen `v1.1` output field. |
| 10 | **`USEFUL_WORK_EFFICIENCY`** | **`PASS`** *(tested A-class screen)* | `E08` cumulative CPU `1.0593×–1.1972×` of paired `E07` N0 full reference (`6/6 <= 4.0×`, `2–4 <= 6` slices); `E01/E02` N1 `10/10` correct vs old Python BQC `0/18`. | Feasibility screen (`<=4×`) only, not formal G4 gate or universal performance proof. |
| 11 | **`THEORETICAL_BOUND_VALIDITY`** | **`PASS_CORRECTED`** *(non-RT limit explicit)* | B01 erratum (`PREREGISTRATION.md` §2) corrects R2 Eq. 1/2, separates fixed $H$/existence, joint sup/component sum, op/CPU bounds, and non-provability vs non-existence. | On non-RT WSL2, no deterministic worst-case CPU/wall upper bound is proved. |
| 12 | **`PLATFORM_GENERALIZATION`** | **`BLOCKED`** | Authorized host is WSL2 (`6.18.58.1-microsoft-standard-WSL2`, `systemd-detect-virt=wsl`); zero bare-metal Linux host provisioned. | Zero bare-metal or RTOS claims permitted until authorized native Linux testing executes. |

### 6.3 Package Recommendations
- **R3-A Deterministic Repair Status**: **`CLOSED_PENDING_A03_VERIFICATION`** (`D01–D04` closed; `37/37 + 6/6 + 7/7 + 7/7`).
- **R3-B Candidate Mechanism Recommendation**: **`CANDIDATE_FOR_INDEPENDENT_VALIDATION`** (meets `8/8` Section-7 admission criteria within tested WSL2 A-class native scope; developer self-test is not independent acceptance).
- **Formal Gate Status**: **`G4` REMAINS `FAIL`.**
