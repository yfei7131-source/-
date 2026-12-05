# PROJECT Ω / Gen-21-R3 — RT-P01 Low-Overhead Cumulative Resource Control Alternative Runtime Architecture (`RUNTIME_ARCHITECTURE.md`)

- **Task ID**: `RT-P01` (Independent Alternative Runtime R&D — Prototype Only)
- **Window / Branch / Starting HEAD**: `A02` | `agy/v3-a02-metering` | `3af4d9027465843081bcf205e14ac95c87e32b86`
- **A03 Independent Verification Anchor (Read-Only Non-Blind)**: `3c967bc13f3d00d35163eed3142502be16b03d48` (`Gen-21-R3-IC01-D`)
- **Production Baseline Protection**: Locked `omega_metering_r3_v1.1` (`rounds/gen21-r3/metering/src/resource_meter_r3.py`, SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5`) remains **0-byte unmodified**. This prototype lives exclusively in `rounds/gen21-r3/metering/rt_p01/` and does **not** replace production v1.1 or alter `G4 FAIL`.

---

## 1. Inherited Raw Evidence Baseline (IC01-C & IC01-D — Not Re-Run)

We inherit the verified empirical measurements from `IC01-C` (`3af4d90`) and `IC01-D` (`3c967bc`) without repeating the 87 historical resource-control experiments:

| Physical Overhead / Control Dimension | IC01-C (`3af4d90`, A02) | IC01-D (`3c967bc`, A03 Independent) | Root Physical Cause in Fork-Per-Episode v1.1 |
| :--- | :--- | :--- | :--- |
| **OS Accounting Truth (`child` vs `RUSAGE_CHILDREN`)** | `<= 2.0 us` (`42/42`) | `<= 4.0 us` (`62/62`, `D02 PASS`) | Per-PID `os.wait4` + delegated cgroup v2 (`SYSTEMD_USER_DBUS_ZERO_FORK`, `0 ns` init child delta) is exact. |
| **Cumulative Descendant Live Control (`S3b`, `S3c_1`, `S3c_2`)** | `8/8` `WATCHDOG_CPU_LIMIT`, `0` orphans | `8/8` `WATCHDOG_CPU_LIMIT`, `0` rescues (`D03 LIVE_CONTROL PASS`) | Cgroup v2 `cpu.stat` + `cgroup.kill` solves cumulative attribution & escape containment. |
| **Warm `2 ms` (`c2/w8`) Subprocess Combined Floor** | `2.349 – 2.878 ms` (`2/2` overrun vs `2.20 ms` tol) | `2.236 – 2.750 ms` (median `2.610 ms`, `5/5` overrun, `D04_1 FAIL`) | Every episode repeats `mkdir ep` + `os.fork()` + `PyOS_AfterFork_Child()` + `cgroup.procs` + `do_exit()`/`mmput()` (`~0.95–1.37 ms` child) + parent fork/reap/`rmdir` (`~0.85–1.51 ms` parent). |
| **Cold-Start `2 ms` / `4 ms` Subprocess Combined** | `2.878 ms` (first fork) | `3.135–3.166 ms` (`c2/w8`), `3.034–3.467 ms` (`c4/w12`); host `runner_init_cpu = 1.06 ms` (`D04_2`) | Cold page-table COW + first cgroup setup + host D-Bus scope creation (`21.8 ms` wall, `1.06 ms` CPU). |
| **Sleep Monitoring `pmon` (`6–40 ms` sleeps)** | `1.207 – 1.756 ms` | `1.878 – 2.273 ms` (`D04_4`), `M3` `pmon = 2.139 ms` (`combined = 3.364 ms`) | Majority (`~0.9–1.4 ms`) of `pmon` is per-episode `fork`/cgroup/pipe/`wait4` boilerplate, plus polling ticks. |
| **Post-Kill Teardown Tail (`watchdog_headroom_ms = 0.0`)** | `+0.67 to +1.73 ms` over budget | `c2: 2.88–6.92 ms`, `c4: 6.75–6.84 ms`, `c8: 9.16–9.21 ms`, `c12: 13.09–13.82 ms`, `c20: 21.10–21.30 ms` (`D04_3`) | After `cgroup.kill = 1` triggers at `budget`, kernel `do_exit()`/`mmput()` + parent reap/`rmdir` add unavoidable `~0.65–1.05 ms` (higher under WSL2 hypervisor preemption). |

**Core Diagnosis**: Fork-per-episode v1.1 already achieves exact OS accounting and real-time cumulative descendant containment, **but** paying `fork() + cgroup mkdir/rmdir + do_exit()/mmput()` on *every normal episode* creates a `~1.8–2.8 ms` fixed floor that physically swallows the entire `2.0 ms` Pareto combined budget before any solver work begins.

---

## 2. Systematic Comparison of Three Alternative Architectures

| Criterion | Option A: Persistent Isolated Worker Pool (常驻隔离工作池) | Option B: In-Process Cooperative Interruption (进程内协作中断) | Option C: Hybrid Isolation (混合隔离：协作快路径 + 隔离池/派生升级) |
| :--- | :--- | :--- | :--- |
| **Execution & Isolation Model** | Pre-spawned (or lazily spawned) persistent OS worker process(es), each confined to its own delegated cgroup v2 leaf (`cpu.stat` + `cgroup.kill` + `cgroup.events`) + `os.setsid()` + `PR_SET_CHILD_SUBREAPER` + `RLIMIT_AS`, communicating over pre-opened `AF_UNIX` framed socketpair with `select.poll()` instant wakeup. | Runs directly inside caller process using `CLOCK_PROCESS_CPUTIME_ID` / `timer_create(CLOCK_THREAD_CPUTIME_ID)` / `SIGALRM` + `sys.settrace` or explicit cooperative `budget.ok()` polls. | Routes "trusted/cooperative" episodes to Option B in-process fast-path and "untrusted/non-cooperative" episodes (or escalated retries) to Option A / fresh-fork cgroup isolation. |
| **Warm Zero-Work Combined CPU Cost (Target)** | **`~0.10 – 0.35 ms`** (`~10×` below v1.1's `2.2–2.8 ms`): zero `fork()`, zero `mkdir/rmdir`, zero `do_exit()` on clean episodes; `select.poll()` eliminates polling wakeups on fast episodes & long sleeps. Leaves `~1.65–1.90 ms` usable compute inside a `2.0 ms` combined budget. | **`~0.005 – 0.05 ms`** (lowest possible; zero IPC, zero process boundary). | `~0.01 ms` on fast-path; `~0.15–2.8 ms` on isolated path; **double cost** (`fast-path burn + escalation`) on misrouted episodes. |
| **Cold Start & Lifecycle Cost Transparency** | Cold worker spawn (`~1.5–3.0 ms`) & dirty/kill respawn (`~2.0–3.5 ms`) remain **real OS CPU**; explicitly booked in `RuntimeLifecycleLedger` and included in `amortized_cpu_ms_per_episode` (never hidden). Amortizes over batch size `N` (`~0.03–0.05 ms/ep` at `N=50`). | Near-zero (`0 ms` worker spawn). | Split cost accounting across heterogeneous paths complicates equal-budget Pareto comparisons across solvers. |
| **Cumulative Descendant Control (`S3b`, `S3c_1`, `S3c_2`)** | **Full OS-level kernel enforcement**: every descendant inherits the worker's cgroup v2 leaf; differential `cpu.stat` captures exited short-lived grandchildren (`S3b`) and double-fork `setsid()` escapes (`S3c_2`); `cgroup.kill = 1` kills the entire tree atomically; post-reply `cgroup.procs` check catches escaped background daemons. | **FAIL / NONE**: cannot observe or kill spawned grandchildren or `setsid()` escapes; user code can catch `BaseException`, mask signals, or spin in C extensions without GIL yield. | Only holds on the isolated tier; any misclassification into the fast-path creates a total containment bypass. |
| **Cross-Episode State Isolation & Pollution Boundary** | **Audited & Fail-Closed Recycle**: pre/post `WorkerStateGuard` audits `cwd`, `os.environ`, `sys.path`, `sys.modules`, `builtins` digest, open FDs (`/proc/self/fd`), threads, signal handlers, spawned descendants, exceptions, and RSS delta. Any anomaly immediately retires & recycles the worker. **Explicit residual boundary**: cannot mathematically prove absence of covert C-extension static/heap state left by an adversary that avoids Python-visible mutations; untrusted adversarial probes require `recycle_after_episode=True` (fresh worker). | **NONE**: total address-space, heap, global, module, FD, and signal sharing with evaluator process; a segfault or OOM kills the harness itself. | Fast-path inherits Option B's full host contamination & crash risk; isolated path inherits Option A's boundary. |
| **Real-Time Hard Kill & Teardown Tail (`headroom=0.0`)** | Live combined-CPU trigger accuracy `~0.02–0.15 ms` via `pread(cpu.stat)` + same-CPU affinity. Killing a runaway worker via `cgroup.kill` **still incurs** `~0.5–1.0 ms` kernel `do_exit()`/`mmput()` teardown tail (inherent Linux physics under `watchdog_headroom_ms = 0.0`). | **Cannot hard-kill** non-cooperative C loops or `except BaseException:` traps. | Same physical kill tail on isolated tier; no hard kill on fast-path. |
| **A04 / A05 Alignment (`OmegaLpmEngine`)** | **Direct 1:1 structural match**: A04 `ENGINE_SEMANTIC_CONTRACT` and A05 `omega_lpm_r2_cpu_abi_v0.h` explicitly define a persistent engine (`omega_lpm_engine_create`) with O(1) `omega_lpm_engine_reset_episode_state()` per episode and immutable frozen library. | Matches A04 Mode E1 (deterministic logical budget only), fails isolated E2 production guard. | Requires dual contract/routing rules that are not yet authorized by A04/A05/A06. |

---

## 3. Selected Priority Alternative Architecture

**Selected Single Priority Prototype**: **Option A — Persistent Delegated-Cgroup-v2 Isolated Worker Pool (`PersistentCgroupWorkerRuntime`)** (`rounds/gen21-r3/metering/rt_p01/src/persistent_worker_runtime.py`).

### Why Option A (and NOT Option B or Option C)
1. **Option B is disqualified** as an isolation runtime because it cannot enforce cumulative descendant control (`S3b`/`S3c_2`), `RLIMIT_AS`, or non-cooperative C/Python hard termination.
2. **Option C is deferred** because trust-based routing introduces a security-bypass classification boundary and breaks uniform equal-budget comparison across candidate solvers.
3. **Option A** attacks the exact physical bottleneck revealed by IC01-C/IC01-D (eliminating per-episode `fork()` + cgroup `mkdir/rmdir` + `do_exit()` on clean episodes, and replacing polling sleep loops with `select.poll()` on the IPC socket) while preserving **100% genuine Linux cgroup v2 cumulative attribution, atomic `cgroup.kill`, fail-closed non-availability error (`RuntimeBlockedError`), and uniform OS-isolated semantics**.

---

## 4. Key Engineering Mechanisms in `PersistentCgroupWorkerRuntime`

### 4.1 Exact Cumulative CPU Differential & Lifetime Conservation
For each worker instance $W$ confined to delegated cgroup leaf `w_<pid>_<wid>_<nonce>`:
- **Birth**: Worker records `worker_pre_cgroup_cpu_ns` via `CLOCK_PROCESS_CPUTIME_ID` immediately *before* joining `cgroup.procs`, then sends its `READY` handshake. Parent reads `cg_after_ready_ns = pread(cpu.stat)`. Total spawn CPU is:
  $$\text{spawn\_cpu\_ns}(W) = \text{spawn\_parent\_cpu\_ns} + \text{worker\_pre\_cgroup\_cpu\_ns} + \text{cg\_after\_ready\_ns}$$
- **Per-Episode Differential (Normal Return)**:
  - Before writing the IPC request, parent captures `cg_0 = pread(cpu.stat)`, `parent_cpu_0`, `wall_0`.
  - During execution, parent waits on `poller.poll(adaptive_timeout_ms)` on the `AF_UNIX` IPC socket and polls `live_combined_ns = (pread(cpu.stat) - cg_0) + (parent_cpu_now - parent_cpu_0)` against `trigger_threshold_cpu_ns` (`watchdog_headroom_ms = 0.0` preserved).
  - After receiving the framed reply, parent immediately verifies `_count_cgroup_procs(worker.cg_dir) == 1`. If `> 1` (escaped background daemon attempt), parent immediately triggers `cgroup.kill = 1` so **no background descendant can ever survive an episode**.
  - When quiescent (`procs == 1`), parent reads `cg_1 = pread(cpu.stat)` and computes exact cumulative episode tree CPU:
    $$\text{measured\_cpu\_ns} = \text{cg}_1 - \text{cg}_0$$
  - Direct vs descendant split uses worker's `RUSAGE_CHILDREN` delta (clamped to `[0, measured_cpu_ns]`): `descendants_cpu_ns = min(measured_cpu_ns, worker_children_rusage_delta_ns)`, `direct_child_cpu_ns = measured_cpu_ns - descendants_cpu_ns` (preserving exact integer conservation `measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns`), while preserving raw `worker_self_clock_cpu_ns`, `worker_children_rusage_delta_ns`, and `cgroup_cpu_stat_delta_ns` verbatim.
- **Per-Episode Differential (Hard Kill / Timeout / Escaped Daemon)**:
  - Parent writes `"1"` to `cgroup.kill`, reaps worker + all reparented descendants via `PR_SET_CHILD_SUBREAPER` + per-PID `os.wait4(pid, 0)` until `cgroup.events` reads `populated 0`, then reads `cg_final = pread(cpu.stat)`.
  - Episode tree CPU is strictly **`measured_cpu_ns = cg_final - cg_0`** — NEVER `wait4(worker_pid)` (which would erroneously include all previous episodes' lifetime CPU!).
  - Missing worker self-clock on kill is stored explicitly as **`None`** (never filled with `0`).
- **Worker Retirement Lifetime Conservation Proof**:
  - Upon worker shutdown or kill (`populated 0`), exact cgroup lifetime identity holds with **0 ns drift**:
    $$\text{cg\_after\_ready\_ns} + \sum_{k \in W} \text{ep}_k.\text{measured\_cpu\_ns} + \text{worker\_idle\_and\_teardown\_cg\_ns} \equiv \text{cg\_final\_ns}$$
  - Independently, total lifetime `os.wait4` (`worker_wait4_ns + reparented_desc_wait4_ns + worker_internal_reaped_desc_wait4_ns`) is recorded alongside `worker_pre_cgroup_cpu_ns + cg_final_ns` as an independent kernel cross-check (`lifetime_cg_vs_wait4_diff_ns`).

### 4.2 Cross-Episode State Pollution Defense (`WorkerStateGuard`)
At worker boot, a clean baseline snapshot is sealed (`os.environ`, `sys.path`, `sys.modules` keys + module object IDs, `builtins.__dict__` key/ID digest, `/proc/self/fd` set, `SIGTERM`/`SIGUSR1` handlers, baseline `VmRSS`). Each episode runs inside a fresh per-episode scratch directory `ep_tmp` (restored and deleted post-episode) with deterministic `random` seed reset if requested. After every episode, `WorkerStateGuard` audits all 10 invariants:
1. `ENV_MUTATED` (`os.environ` altered)
2. `SYSPATH_MUTATED` (`sys.path` altered)
3. `SYS_MODULES_MUTATED` (modules imported, deleted, or rebound)
4. `BUILTINS_MUTATED` (`builtins` monkey-patched)
5. `FD_LEAK` (extra open file descriptors in `/proc/self/fd`)
6. `THREAD_LEAK` (`threading.active_count() != 1`)
7. `SIGNAL_HANDLER_MUTATED` (`SIGTERM` or `SIGUSR1` handler altered)
8. `SPAWNED_DESCENDANTS` (any child process spawned & reaped inside episode — triggers clean recycle by default)
9. `RUNTIME_EXCEPTION` (unhandled exception may leave partial state corruption)
10. `RSS_GROWTH` (`rss_after - rss_baseline > rss_recycle_threshold_bytes`)

Additionally, `escaped_descendants` (`cgroup.procs > 1` post-reply), `TIMEOUT_KILLED`, `SIGNAL_KILLED`, `MEMORY_LIMIT`, `max_episodes_per_worker`, or explicit `force_recycle_after_episode=True` trigger immediate fail-closed worker retirement & clean teardown, with 100% of retirement + respawn CPU booked in the lifecycle ledger.

### 4.3 Cold vs Warm vs Amortized Cost Separation (Zero Hidden Cost)
Every `RT-P01` batch ledger reports **four distinct, strictly conserved cost views** (never removing initialization, spawn, IPC, teardown, or learning/calibration from statistical boundaries):
1. **Per-Episode Warm Execution Cost (`combined_cpu_ns`)**: `measured_cpu_ns + parent_monitor_cpu_ns` (includes IPC send/recv + monitoring + post-episode state audit).
2. **Per-Episode Cold/Lifecycle-Attributed Cost (`episode_total_with_lifecycle_cpu_ns`)**: `combined_cpu_ns + attributed_spawn_cpu_ns + attributed_teardown_cpu_ns` (when an episode triggers a cold spawn or immediate dirty/kill retirement, that full cost is explicitly visible on the episode record as well as in the lifecycle ledger).
3. **Runtime & Pool Lifecycle Overhead Breakdown**: `runtime_init_cpu_ns` (D-Bus cgroup delegation), `total_worker_spawn_cpu_ns` (cold + respawn), `total_worker_teardown_cpu_ns` (idle + graceful shutdown + parent cleanup), `learn_calib_cpu_ns`.
4. **Full-Population Amortized Cost (`amortized_cpu_ms_per_episode`)**:
   $$\text{amortized\_cpu\_ms\_per\_episode} = \frac{\sum_{i=1}^{N_{\text{all}}} \text{combined\_cpu\_ns}_i + \text{runtime\_init\_cpu\_ns} + \text{total\_worker\_lifecycle\_cpu\_ns} + \text{learn\_calib\_cpu\_ns}}{N_{\text{all}} \cdot 10^6}$$
   When $N_{\text{all}} = 0$, returns `None` and `amortization_valid = False` (never `0.0`).
