# PROJECT Ω / Gen-21-R3-IC01-C — A02 Directed Remediation Report (`IC01_C_REPORT.md`)

- **Task ID**: `Gen-21-R3-IC01-C` (`A02` Production Resource Metering & Real-Time Control Directed Remediation)
- **Window / Branch / Starting HEAD**: `A02` | `agy/v3-a02-metering` | `eb5bf8b16d286205b0780a2752bdd71b647ca364`
- **Delivery Status**: **`IC01_C_DELIVERED_FOR_INDEPENDENT_REVIEW`** *(with explicit self-check findings below; NOT a self-certified pass)*
- **Revision Quota Status**: User-authorized independent `+1` production source revision quota **CONSUMED (`1 / 1` USED)**; historical `2 / 2` preregistered quota preserved untouched. Post-lock immutability strictly enforced (`0` edits and `0` retries after lock).
- **Governance Gates (Strictly Unchanged)**: **`G1–G3 PARTIAL`**, **`G4 FAIL`**, **`Ω-LPM-R2 NOT FROZEN`**, **`H01 HOLD`**. Self-tests NEVER confer `G4 PASS`; independent verification by `A03` and acceptance by GPT / user remain mandatory.
- **Lock & Single Batch Execution Timestamps (UTC)**:
  - Candidate Lock Sealed (`REPAIR_SCOPE_AND_CANDIDATE_LOCK.md`): `2026-12-04T13:42:31Z`
  - Single Locked Regression Batch (`flock -n /tmp/omega_v3_shared/heavy_bench.lock` on ext4 `/tmp/omega_v3_scratch/A02/ic01_c/work`): `2026-12-04T13:47:36Z` -> `2026-12-04T13:47:39Z`
- **Upstream Read-Only Anchors Verified (9/9)**:
  - `main`: `ce279d2560811275d3dceede29020d95a53fccff`
  - `A03` non-blind R1 evidence: `e7c5d849f6d77ed5b4d90d97c5b0bce599556757` (R1 erratum lock: `7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`)
  - `A06` contracts: `5ee825a8e964ed4b438495e6d2d0f7d9594f63af` (`IC01_INTERFACE_CONTRACT.md`), `7994c5777958af55c405fd904ca4a206ad605a8f` (`IC01_B_CONTRACT_ADDENDUM.md`)
  - Paused read-only anchors: `A01` `a0622302327d5a0b1a807554ff4d9e032c838bdd`, `A04` `e38dfcbe48e7edb36e8de497900fd8751f248ca9`, `A05` `e986c67268ee62e1ea1143fc205fdc3fee3c7051`
- **Blind-Isolation Attestation**: Read ONLY the explicitly listed non-blind artifacts from `e7c5d849...` and `A06` contracts; zero access to any `A03` blind generator, prompts, seeds, or private workspace; zero edits outside `rounds/gen21-r3/metering/`; historical `rounds/gen21-r3/metering/data/*`, `logs/*`, `PREREGISTRATION_METERING_R3.json`, `tests/*`, and `rounds/gen21-r2/*` remain `0`-byte modified.

---

## 1. Executive Self-Check Matrix (Honest PASS / PARTIAL / FAIL Disclosure)

| Audit Item | Target / Scope | Locked Batch Outcome | Honest Self-Check Verdict | Key Quantitative Summary & Unclosed Boundaries |
| :--- | :--- | :--- | :---: | :--- |
| **C01 / P0** | Per-episode cumulative CPU attribution & process lifecycle (`S3b`, `S3c_1`, `S3c_2`) | Delegated cgroup v2 (`SYSTEMD_USER_DBUS_ZERO_FORK`, `0 ns` `RUSAGE_CHILDREN` delta) + `PR_SET_CHILD_SUBREAPER` + per-PID `os.wait4` | **`PASS`** | `S3b c4` combined `-62.6% / -52.5%` (`13.98/10.44 -> 5.23/4.96 ms`); `S3c_2` double-fork `setsid()` switched from `21.25 ms WATCHDOG_WALL_LIMIT` to `5.07/4.90 ms WATCHDOG_CPU_LIMIT` (`-76.1% / -76.8%`); `50/50` zero orphans/leaked cgroups, `0/50` rescue, `max_abs_child_rusage_diff = 2.0 us`. |
| **C02 / P1** | Monitoring/setup overhead reduction & timing-boundary closure | Lazy NumPy detection, zero-fork D-Bus, single-pipe framed IPC, `/proc/self/statm`, `os.pread(cpu.stat)`, exponential backoff, full outer boundary | **`PARTIAL`** | Sleep `pmon` dropped `-67.2%` at `40 ms` (`~5.17 -> 1.64–1.76 ms`) and `-47.9%` at `25 ms` (`3.24 -> 1.69 ms`); outer parent CPU boundary gap closed (`0.40–0.51 ms -> 0.080–0.135 ms`); fast `4 ms` subproc combined dropped `-24.9%` (`2.61 -> 1.95 ms`). **Unclosed floor**: `2 ms` `SUBPROCESS_ISOLATED` zero-work fork+cgroup floor is `1.80–2.88 ms` (`prod_fast_subproc_c2_w8#0/#1 = 2.8776 / 2.3486 ms > 2.20 ms` tol). |
| **C03 / P0** | Real-time `combined_cpu_ns` watchdog, contract compatibility (`watchdog_headroom_ms = 0.0`), additive v1.1 schema | Live watchdog enforces `live_child_tree_cpu_ns + live_parent_cpu_ns >= trigger_threshold_cpu_ms` with `watchdog_headroom_ms = 0.0` preserved | **`PARTIAL`** | Trigger accuracy `+0.019 to +0.141 ms` across 15/16 CPU kills (`+0.934 ms` on 1 preempted trial). **Unclosed physical boundary**: under `watchdog_headroom_ms = 0.0` (locked by `IC01_INTERFACE_CONTRACT.md` L30), post-`cgroup.kill` kernel `do_exit()` + parent reap/rmdir tail consumes `~0.65–1.05 ms` combined CPU (`16/16` killed diagnostic trials exceed `budget + 0.20 ms` combined even while `15/16` finish below `budget` child-only). Also conflicts with unmodified legacy child-only assertions in `tests/test_metering_r3_unit.py`. |
| **C04 / P1** | Full combined amortization & strict integer conservation | `amortized_cpu_ms_per_episode = (Σcombined + learn) / N_all`, explicit `amortized_child_only_cpu_ms_per_episode`, empty-batch `None`, strict non-neg `int` check | **`PASS`** | Mixed `N=6` subproc (`learn=64.8 ms`): `12.9990 ms` combined (`exact_match=True`) vs `12.0557 ms` child-only diag; empty batch `N=0` -> `amortization_valid=False`, `None`; **100% (`0 ns` drift)** integer conservation across all 9 ledgers (`50/50`, `24/24`, `26/26`, `87/87`, `6/6`, `6/6`, `0/0`, `9/9`, `9/9`). |
| **`PRODUCTION_BUDGET` Gate** | `24` formal Pareto trials (`2/8`, `4/12`, `8/20`, `12/28`, `20/44 ms`), zero combined tol CPU/wall/output overrun | `22/24` zero overruns (`2/24` CPU tol overrun strictly on `prod_fast_subproc_c2_w8#0/#1`; `0/24` wall tol; `0/24` output) | **`FAIL` (2ms floor)** | **`22/22` (`100%`) PASS** across all `>= 4 ms` `SUBPROCESS_ISOLATED` and `2 ms` `IN_PROCESS` production trials; **`0/2` PASS** on `2 ms` `SUBPROCESS_ISOLATED` due to physical WSL2 6.18 fork+cgroup floor (`1.80–2.88 ms`). Reported transparently per Section 4 without relaxing `2 ms`. |
| **Original 7 Unit Tests** | `tests/test_metering_r3_unit.py` (unmodified, `SHA256 41c66187...`) | Verbatim `rc=1` (stopped at `test_02` L120); per-func audit `5/7 PASS`, `2/7 FAIL` (`test_04` L224, `test_05` L293) | **`FAIL` (legacy conflict)** | Expected & pre-registered incompatibility: legacy `assert r.strict_cpu_overrun is True` (child-only) fails when C03 combined-CPU watchdog kills at `combined >= 4 ms` (`child_only = 3.39–3.95 ms < 4.0 ms`, `combined_strict_cpu_overrun = True`). Unmodified per Section 4. |
| **Original 87-Ep Regression** | `tests/run_metering_r3_verification.py` (unmodified, `SHA256 d7cb0fdf...`) in isolated ext4 copy | `rc=0`, `87/87` conserved, `51/51` normal solver byte-identical, `D1–D3` reproduced | **`PASS`** | Global `total_combined_cpu_ms`: `207.1182 -> 187.3527 ms` (`-9.5%`), `total_parent_monitor_cpu_ms`: `24.8754 -> 21.6141 ms` (`-13.1%`), child `strict_cpu_overruns`: `9 -> 2`, child `max_cpu_overrun_ms`: `4.143 -> 1.5059 ms` (`-63.7%`). Historical `data/` & `logs/` 0-byte untouched. |

> **Historical Comparison Disclaimer**: All before/after comparisons against A03 R1 (`e7c5d849...`) and prior A02 (`eb5bf8b1...`) measurements compare **separate historical batches** rather than same-batch A/B runs (per Section 2, the old baseline was not re-run).

---

## 2. Detailed C01–C04 Defect Root Cause, Source Locations & Before/After Evidence

Full source patch diff is archived at `rounds/gen21-r3/metering/ic01_c/ic01_c_incremental.diff` (`1,618` diff lines across `src/resource_meter_r3.py` and `src/__init__.py`).

### 2.1 C01 / P0 — Cumulative Resource Attribution & Process Lifecycle Control (`PASS`)

- **Historical Root Cause (`eb5bf8b1` `src/resource_meter_r3.py` old L1197–1214 & L1250–1337)**:
  - The real-time loop enumerated only currently active PIDs via `/proc/<pid>/task/*/children` and summed `clock_getcpuclockid(pid)` across live PIDs, taking `max(live_sum, prev)`. When short-lived grandchildren ran sequentially and exited (`S3b`, `4×2 ms`), each exited grandchild disappeared from `/proc` before the next was spawned, causing the watchdog to miss cumulative CPU until `10.4–17.2 ms` had elapsed.
  - On double-fork `setsid()` escape (`S3c_2`), the intermediate child exited while the orphaned grandchild had not yet been linked under parent's live `/proc` scan or escaped `killpg(child_pid)`, allowing CPU burn to run unchecked until `WATCHDOG_WALL_LIMIT` (`~21.2 ms`).
- **IC01-C Implementation (`src/resource_meter_r3.py` new L250–582, L1451–2088)**:
  - **Zero-fork pure-Python `AF_UNIX` D-Bus delegation** (`_dbus_start_transient_delegated_scope`, L354–430; `_acquire_delegated_cgroup_v2`, L527–582): connects directly to `/run/user/<uid>/bus`, calls `org.freedesktop.systemd1.Manager.StartTransientUnit` with `Delegate=true` and `PIDs=[os.getpid()]`, moving the runner into `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/omega-a02-<pid>-<nonce>.scope` with **`0` subprocess forks (`delegation_rusage_children_delta_ns = 0 ns`, `boot_wall = 19.3637 ms`, `boot_cpu = 1.556 ms`)**, zero `sudo`, and zero system config changes. Subsequent processes already inside a delegated scope reuse `EXISTING_DELEGATED_PARENT_CGROUP` in `<0.1 ms`.
  - **Fail-closed guarantee**: If delegated cgroup v2 (`cpu.stat` + `cgroup.kill` + `cgroup.events` + `cgroup.procs`) is unavailable, raises `PlatformMeteringBlockedError` (L78) with zero silent fallback to `/proc`-only polling.
  - **Per-episode sub-cgroup join ordering & zero double-counting** (`_run_forked_task`, L1547–2088): Parent creates `ep_<pid>_<seq>_<nonce>` and pre-opens `cgroup.procs`, `cpu.stat`, `cgroup.kill`, `cgroup.events` fds before `os.fork()`. In the child, `pre_cg_cpu_ns = clock_gettime_ns(CLOCK_PROCESS_CPUTIME_ID)` is captured immediately **before** writing `os.getpid()` to `cgroup.procs` and **before** `os.setsid()` or `task_fn()` executes. Thus 100% of descendants inherit `ep`, live cumulative tree CPU is `live_child_tree_cpu_ns = pre_cg_cpu_ns + _read_cgroup_usage_ns(stat_fd)` (`usage_usec * 1000`, capturing running, exited, reparented, and `setsid()`-escaped descendants without double-counting pre-migration CPU).
  - **Atomic termination & zero-orphan reaping**: Watchdog triggers `os.write(kill_fd, b"1")` (`cgroup.kill`) plus fallback `killpg`/`kill`, then reaps direct child and all `PR_SET_CHILD_SUBREAPER` reparented descendants via per-PID `os.wait4(pid, 0)` until both active subreaper children are empty and `_is_cgroup_populated(events_fd)` reads `populated 0`, followed by `os.rmdir(ep_dir)`. Final `measured_cpu_ns = direct_child_cpu_ns + descendants_cpu_ns` comes strictly from per-PID `os.wait4` (`cpu_measurement_source = "OS_WAIT4_RUSAGE_CGROUP_V2_SUBREAPER"`), preserving `<= 2 us` exact OS truth agreement without mixing `cpu.stat` into final `wait4` sums.
- **Before vs After Evidence (Historical Non-A/B Comparison)**:

| Case (`budget cpu/wall`) | Historical A03 R1 (`eb5bf8b1`, non-A/B) | IC01-C Locked Batch (`769624ed`) | Combined CPU Δ | Child CPU Δ | Termination & Orphans |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `s3b_4x2ms` (`4/40 ms`) `#0` | `ch=10.864` `pm=3.115` `cb=13.979 ms` (`CPU_LIMIT`, late) | `ch=3.879` `pm=1.350` `cb=5.229 ms` (trig `4.039 ms`) | **`-62.6%`** (`-8.75 ms`) | `-64.3%` | `WATCHDOG_CPU_LIMIT`, `0` orphans |
| `s3b_4x2ms` (`4/40 ms`) `#1` | `ch=8.069` `pm=2.373` `cb=10.442 ms` (`CPU_LIMIT`, late) | `ch=3.785` `pm=1.172` `cb=4.957 ms` (trig `4.141 ms`) | **`-52.5%`** (`-5.48 ms`) | `-53.1%` | `WATCHDOG_CPU_LIMIT`, `0` orphans |
| `s3b_4x2ms` (`5/40 ms`) `#0` | `ch=12.844` `pm=4.353` `cb=17.197 ms` (`CPU_LIMIT`, late) | `ch=4.675` `pm=1.211` `cb=5.886 ms` (trig `5.063 ms`) | **`-65.8%`** (`-11.31 ms`) | `-63.6%` | `WATCHDOG_CPU_LIMIT`, `0` orphans |
| `s3b_4x2ms` (`5/40 ms`) `#1` | `ch=11.650` `pm=2.874` `cb=14.524 ms` (`CPU_LIMIT`, late) | `ch=4.649` `pm=1.209` `cb=5.858 ms` (trig `5.078 ms`) | **`-59.7%`** (`-8.67 ms`) | `-60.1%` | `WATCHDOG_CPU_LIMIT`, `0` orphans |
| `s3c1_setsid` (`4/20 ms`) `#0` | `ch=4.656` `pm=1.588` `cb=6.244 ms` (`CPU_LIMIT`) | `ch=3.946` `pm=1.321` `cb=5.267 ms` (trig `4.125 ms`) | **`-15.7%`** (`-0.98 ms`) | `-15.2%` | `WATCHDOG_CPU_LIMIT`, `0` orphans |
| `s3c1_setsid` (`4/20 ms`) `#1` | `ch=4.602` `pm=1.401` `cb=6.003 ms` (`CPU_LIMIT`) | `ch=3.768` `pm=1.170` `cb=4.938 ms` (trig `4.102 ms`) | **`-17.8%`** (`-1.07 ms`) | `-18.1%` | `WATCHDOG_CPU_LIMIT`, `0` orphans |
| `s3c2_doublefork` (`4/20 ms`) `#0` | `ch=18.728` `pm=2.517` `cb=21.245 ms` (`WALL_LIMIT 21.45ms`) | `ch=3.811` `pm=1.257` `cb=5.068 ms` (`CPU_LIMIT`, `w=6.23ms`) | **`-76.1%`** (`-16.18 ms`) | `-79.7%` | **Fixed (`WALL -> CPU`)**, `0` orphans |
| `s3c2_doublefork` (`4/20 ms`) `#1` | `ch=19.039` `pm=2.079` `cb=21.118 ms` (`WALL_LIMIT 21.14ms`) | `ch=3.691` `pm=1.208` `cb=4.899 ms` (`CPU_LIMIT`, `w=5.53ms`) | **`-76.8%`** (`-16.22 ms`) | `-80.6%` | **Fixed (`WALL -> CPU`)**, `0` orphans |

### 2.2 C02 / P1 — Monitoring & Execution Overhead + Boundary Closure (`PARTIAL`)

- **Historical Root Cause (`eb5bf8b1` `src/resource_meter_r3.py`)**:
  - Top-level unused `import numpy` forced 207 MB OpenBLAS VMA copy-on-write/teardown on every forked subprocess even for pure-Python tasks.
  - Per-poll `/proc/<pid>/task/*/children` BFS + repeated `clock_getcpuclockid()` syscalls with fixed `0.4 ms` coarse sleep caused `pmon` to reach `1.56–2.06 ms` (`6 ms` sleep), `3.24 ms` (`25 ms` sleep), and `4.99–5.35 ms` (`40 ms` sleep).
  - `parent_cpu0_ns..parent_cpu1_ns` and `wall0_ns..t_end_wall_ns` excluded per-episode setup/pipe/subreaper/teardown work, leaving `0.40–0.51 ms` unmetered gap in A03 Track 1 `M5`/`M6`.
- **IC01-C Implementation (`src/resource_meter_r3.py` L110–119, L209–248, L1470–2088)**:
  - Removed unused top-level `import numpy` (lazy version check via `importlib.metadata`, `numpy_eagerly_loaded_by_meter = False`).
  - Replaced dual-pipe + `/proc` BFS with single-pipe framed IPC (`0x01` pre-cgroup frame + `0x02` result frame), 1-line `/proc/self/statm` RSS fast read, `os.pread(stat_fd)` (`~1.36 us/call`), and adaptive exponential backoff (`poll_sleep_coarse_s = 0.008`, `min(coarse, rem_s * 0.45)`, tightening to `poll_sleep_fine_s = 0.0001` within final `0.8 ms` of either combined-CPU or wall trigger).
  - Moved `parent_cpu0_ns..parent_cpu1_ns` and `wall0_ns..t_end_wall_ns` to bracket **100%** of `_run_forked_task()` (cgroup mkdir -> fork -> monitor -> reap -> cgroup rmdir -> cleanup), closing the unmetered boundary gap honestly rather than hiding cost.
- **Before vs After Evidence (Historical Non-A/B Comparison)**:

| Scenario | Historical A03 R1 (`eb5bf8b1`, non-A/B) | IC01-C Locked Batch (`769624ed`, full boundary included) | Change |
| :--- | :--- | :--- | :---: |
| `40 ms` sleep (`c20/w40`) `pmon` | `4.9922 – 5.3452 ms` (S2) | **`1.6369 / 1.7556 ms`** (`diag_sleep_kill_c20_w40#0/#1`) | **`-67.2%`** (mid) |
| `25 ms` sleep (`c5/w25`) `pmon` | `3.2393 ms` (M3) | **`1.6863 / 1.6936 ms`** (`diag_sleep_kill_c5_w25#0/#1`) | **`-47.9%`** |
| `6 ms` sleep (`c20/w6`) `pmon` | `1.5639 – 2.0646 ms` | **`1.2066 / 1.2549 ms`** (`diag_sleep_kill_c20_w6#0/#1`) | **`-22.8% to -39.2%`** |
| Fast zero-work subproc (`c4/w12`) `combined` | `2.6300 / 2.5852 ms` (`floor_fast_subproc_c4_w12`) | **`1.8021 / 2.1023 ms`** (`prod_fast_subproc_c4_w12#0/#1`) | **`-24.9%`** (mean) |
| Fast zero-work subproc (`c2/w8`) `combined` | `2.6390 / 2.7166 ms` (`floor_fast_subproc_c2_w8`) | **`2.8776` (cold 1st fork) / `2.3486 ms`** (`prod_fast_subproc_c2_w8#0/#1`) | **`+9.0%` (cold) / `-13.5%` (warm)** |
| Post-NumPy-loaded fast floor (`c2/w8`, `Part 4`) | N/A | **`2.0964 / 2.0301 ms`** (`c4/w12`: `2.0692 / 1.8284 ms`) | Real platform floor |
| Outer OS parent-CPU boundary gap (subproc) | `~0.40 – 0.51 ms` (A03 Track 1 `M5`/`M6`) | **`0.0801 – 0.1351 ms`** (`42` subproc trials, purely outer harness) | **`-73% to -80%`** |

- **Unclosed Platform / Implementation Floor Disclosure (`2.0 ms` Budget)**:
  - On WSL2 `6.18.58.1` with fresh per-episode `os.fork()` + delegated cgroup v2 `mkdir`/`cgroup.procs`/`cpu.stat`/`rmdir` + `wait4` reaping, the **unavoidable zero-work `SUBPROCESS_ISOLATED` combined CPU floor is `1.80–2.88 ms`** (`0.93–1.37 ms` child fork+exit kernel teardown + `0.84–1.51 ms` parent fork/cgroup/reap overhead, with cold first-fork reaching `2.88 ms`).
  - Even though fast warm forks drop near `1.80–2.10 ms`, **a `2.0 ms` (`+0.20 ms` tolerance) `combined_cpu_ns` budget leaves `<= 0.2 ms` or negative headroom for any actual task work and fails on cold/first-fork episodes (`prod_fast_subproc_c2_w8#0/#1 = 2.8776 / 2.3486 ms`)**. We explicitly disclose this as an empirical WSL2 6.18 fork-per-episode implementation floor without altering the `2 ms` protocol or claiming infeasibility on all platforms/architectures.

### 2.3 C03 / P0 — Real-Time Combined CPU Watchdog & Contract Compatibility (`PARTIAL`)

- **Historical Root Cause (`eb5bf8b1` `src/resource_meter_r3.py`)**:
  - Watchdog compared only `child_cpu_ns` against `trigger_threshold_cpu_ms`, ignoring live `parent_monitor_cpu_ns`. Therefore, when `combined_cpu_ns` was audited as the production acceptance metric, kills occurred `~1.2–4.3 ms` late on `combined_cpu_ns`.
- **IC01-C Implementation (`src/resource_meter_r3.py` L862–967, L1070–1121, L1470–2088)**:
  - Default `live_control_basis = "COMBINED_CPU_NS"`: watchdog computes `live_combined_cpu_ns = live_child_tree_cpu_ns + live_parent_cpu_ns` on every poll and compares directly against `trigger_threshold_cpu_ms` (`budget_cpu_ms - watchdog_headroom_ms`).
  - Strictly preserved **`watchdog_headroom_ms = 0.0`** (per `IC01_INTERFACE_CONTRACT.md` L30 — zero hidden early cutoff, zero silent budget alteration).
  - Preserved 100% of v1.0 public APIs, dataclass fields, units, and two-tier overrun formulas; appended auditable v1.1 fields (`combined_cpu_overrun_ns`, `combined_cpu_overrun_ms`, `live_control_basis`, `cgroup_v2_used`, `cgroup_cpu_stat_usage_ns`, `child_pre_cgroup_cpu_ns`, `cgroup_procs_remaining_after_cleanup`, `trigger_observed_child_cpu_ns`, `trigger_observed_parent_cpu_ns`, `trigger_observed_combined_cpu_ns`, `trigger_observed_wall_ns`).
- **Observed Trigger Precision vs Unclosed Post-Kill Teardown Tail**:
  - Across all `16` CPU-killed diagnostic trials, `trigger_observed_combined_cpu_ns` fired at:
    - `4.0 ms` budget (`10` trials): `4.0372 – 4.1411 ms` on `9/10` trials (`+0.037 to +0.141 ms`), plus `4.9338 ms` on `diag_spin_c4_w60#1` (one WSL2 scheduler preemption).
    - `5.0 ms` budget (`2` trials): `5.0632 / 5.0781 ms` (`+0.063 / +0.078 ms`).
    - `12.0 ms` budget (`2` trials): `12.0193 / 12.0563 ms` (`+0.019 / +0.056 ms`).
    - `20.0 ms` budget (`2` trials): `20.0360 / 20.0381 ms` (`+0.036 / +0.038 ms`).
  - **Physical Teardown Tail Under `watchdog_headroom_ms = 0.0`**: After `cgroup.kill = 1` is written at `budget + 0.02–0.14 ms`, kernel `SIGKILL` delivery + child `do_exit()`/`mmput()` (`~0.25–0.50 ms` child CPU) + parent `wait4`/`cgroup.events`/`rmdir` (`~0.35–0.55 ms` parent CPU) unavoidably add **`~0.65–1.05 ms` combined CPU** (`0.50–1.17 ms` wall termination latency). Consequently, **16/16 CPU-killed diagnostic trials and 6/6 wall-killed diagnostic trials finish above `budget + 0.20 ms` combined CPU (or `budget + 0.50 ms` wall)**, even though `15/16` CPU-killed trials finish **below `budget` on `child_only` CPU**!
  - **Why No Silent Headroom Was Adopted**: Per Section 3, adopting an internal early-kill margin would conflict with `IC01_INTERFACE_CONTRACT.md` L30 (`watchdog_headroom_ms = 0.0`, no early kill before nominal budget). Therefore this physical conflict is reported transparently for GPT / user contract adjudication (either an explicit documented teardown-tail policy for killed non-cooperative episodes, or a contract-approved explicit `watchdog_headroom_ms > 0` strategy).
  - **Side-Effect on Unmodified Historical Unit Tests (`tests/test_metering_r3_unit.py`)**: Because C03 kills when `combined_cpu_ns >= 4.0 ms` (`child_only = 3.39–3.95 ms < 4.0 ms`), historical child-only assertions `assert r.strict_cpu_overrun is True` fail on `test_02` L120 (verbatim run `rc=1`) and `test_04` L224 / `test_05` L293 (per-func audit `5/7 PASS`, `2/7 FAIL`), while `combined_strict_cpu_overrun` is `True` on 100% of those kills. `tests/test_metering_r3_unit.py` was NOT modified.

### 2.4 C04 / P1 — Full Combined Amortization & Strict Integer Conservation (`PASS`)

- **Historical Root Cause (`eb5bf8b1` `src/resource_meter_r3.py` old L1537–1610)**:
  - `aggregate_records()` computed `amortized_cpu_ms_per_episode = (total_measured_cpu_ns + learn_calib_cpu_ns) / N_all`, omitting `total_parent_monitor_cpu_ns` (on A03 R1 `S4c` 6 isolated episodes, reporting `12.8758 ms/ep` instead of true combined `14.0751 ms/ep`), returned `0.0` on empty batches (`N_all == 0`), did not verify `combined_max_cpu_overrun_ns` across partitions, and did not reject `bool` or inconsistent integer records at ledger ingestion.
- **IC01-C Implementation (`src/resource_meter_r3.py` L121–123, L969–1034, L2089–2318; `src/__init__.py` L1–42)**:
  - Added exported fail-closed `validate_record_conservation(rec)` enforcing exact non-negative `int` (`not isinstance(v, bool)`) and exact identities: `IN_PROCESS` (`direct_child=0`, `parent_monitor=0`, `measured=self+desc`), `SUBPROCESS_ISOLATED` (`measured=direct_child+desc`), and both (`combined=measured+parent_monitor`). Called automatically in `FullPopulationLedger.record()`.
  - Fixed `aggregate_records()` so **`amortized_cpu_ms_per_episode = (Σcombined_cpu_ns + learn_calib_cpu_ns) / N_all`** (`amortization_basis = "COMBINED_CPU_PLUS_LEARN_OVER_ALL_EPISODES"`), while preserving explicit diagnostic `amortized_child_only_cpu_ms_per_episode` alongside `amortized_combined_cpu_ms_per_episode`, `total_amortized_combined_cpu_ns`, `total_amortized_child_only_cpu_ns`, `learn_calib_cpu_ns`, `combined_max_cpu_overrun_ns`, and `combined_max_cpu_overrun_ms`.
  - Empty batches (`N_all == 0`): explicitly returns `amortization_valid = False`, `amortization_basis = "EMPTY_BATCH_NO_VALID_ESTIMATE"`, `amortized_cpu_ms_per_episode = None`, `mean_measured_cpu_ms = None`, `mean_combined_cpu_ms = None`.
  - `_verify_partition_conservation()` verifies `combined_max_cpu_overrun_ns` and all additive integer sums with `0 ns` / `0 count` tolerance across `by_category`, `by_outcome_class`, and `by_task_domain`.
- **Verification Evidence (`ic01_c/data/ic01_c_directed_summary.json` Part 3)**:
  - **Empty batch (`N=0`)**: `amortization_valid=False`, `amortized_cpu_ms_per_episode=None`, `mean_measured_cpu_ms=None`, `conserved=True`.
  - **Mixed 6-ep `SUBPROCESS_ISOLATED`** (`learn_calib = 64.8 ms`, incl. exception + B7 abstention + normal): `Σchild = 7,534,000 ns`, `Σpmon = 5,660,037 ns`, `Σcombined = 13,194,037 ns` -> `amortized_cpu_ms_per_episode = 12.9990 ms` (`expected = 12.9990 ms`, `exact_combined_match = True`), `amortized_child_only_cpu_ms_per_episode = 12.0557 ms` (`exact_child_diag_match = True`), `conserved = True`.
  - **Mixed 6-ep `IN_PROCESS`** (`learn_calib = 64.8 ms`): `Σpmon = 0 ns`, `amortized_cpu_ms_per_episode = 11.0902 ms` (`exact_combined_match = True`), `conserved = True`.

---

## 3. Complete Locked Directed Matrix Results (`PRODUCTION_BUDGET` vs `DIAGNOSTIC`, `N=2`)

Full raw per-trial data: `ic01_c/data/ic01_c_directed_trials.csv` (`50` rows) and `ic01_c/data/ic01_c_directed_episodes_raw.jsonl` (`50` JSON records).

### 3.1 `PRODUCTION_BUDGET` Group (`12` Configs × `N=2` = `24` Trials — Formal Pareto Thresholds)

Ledger totals: `N=24`, `Σchild = 43.6098 ms`, `Σpmon = 20.2301 ms`, `Σcombined = 63.8398 ms`, `Σwall = 119.3831 ms`, `all_conserved = True` (`0 ns` drift), `zero_orphans = 24/24`, `observer_rescue = 0/24`.

| Case ID (`trial`) | Mode | Budget (`C/W ms`) | Outcome / Term | Child CPU (`ms`) | `pmon` (`ms`) | **Combined CPU (`ms`)** | Wall (`ms`) | Child Tol Over | **Comb Tol Over** | Wall Tol Over | OS Child Diff (`us`) | Outer `pmon` Gap (`ms`) |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `prod_fast_inproc_c2_w8` `#0/#1` | `IN_PROCESS` | `2/8` | `CORRECT/NORMAL` | `0.0017 / 0.0011` | `0.0 / 0.0` | **`0.0017 / 0.0011`** | `0.0016 / 0.0010` | `F/F` | **`F/F`** | `F/F` | `0.0 / 0.0` | `0.1003 / 0.0830` |
| `prod_fast_subproc_c2_w8` `#0/#1` | `SUBPROC` | `2/8` | `CORRECT/NORMAL` | `1.371 / 1.162` | `1.5066 / 1.1866` | **`2.8776 / 2.3486`** | `3.4216 / 2.9132` | `F/F` | **`T/T`** | `F/F` | `0.0 / 1.0` | `0.0985 / 0.0807` |
| `prod_fast_subproc_c4_w12` `#0/#1` | `SUBPROC` | `4/12` | `CORRECT/NORMAL` | `0.928 / 0.976` | `0.8741 / 1.1263` | **`1.8021 / 2.1023`** | `2.0507 / 2.4194` | `F/F` | **`F/F`** | `F/F` | `0.0 / 0.0` | `0.1276 / 0.0907` |
| `prod_burn1_subproc_c4_w12` `#0/#1` | `SUBPROC` | `4/12` | `CORRECT/NORMAL` | `2.176 / 2.153` | `1.1379 / 1.0625` | **`3.3139 / 3.2155`** | `3.9726 / 3.9660` | `F/F` | **`F/F`** | `F/F` | `1.0 / 0.0` | `0.0990 / 0.1009` |
| `prod_burn3_subproc_c8_w20` `#0/#1` | `SUBPROC` | `8/20` | `CORRECT/NORMAL` | `4.144 / 4.318` | `1.0185 / 1.1601` | **`5.1625 / 5.4781`** | `6.2974 / 6.3461` | `F/F` | **`F/F`** | `F/F` | `1.0 / 0.0` | `0.0855 / 0.0997` |
| `prod_burn3_subproc_c12_w28` `#0/#1` | `SUBPROC` | `12/28` | `CORRECT/NORMAL` | `4.171 / 4.108` | `1.0051 / 1.0759` | **`5.1761 / 5.1839`** | `6.3392 / 6.0645` | `F/F` | **`F/F`** | `F/F` | `1.0 / 0.0` | `0.0943 / 0.1000` |
| `prod_sleep10_burn3_c12_w28` `#0/#1` | `SUBPROC` | `12/28` | `CORRECT/NORMAL` | `4.298 / 4.438` | `1.2347 / 1.2446` | **`5.5327 / 5.6826`** | `16.0994 / 16.6659` | `F/F` | **`F/F`** | `F/F` | `1.0 / 0.0` | `0.1011 / 0.0924` |
| `prod_sleep12_normal_c20_w44` `#0/#1` | `SUBPROC` | `20/44` | `CORRECT/NORMAL` | `1.283 / 1.245` | `1.3119 / 1.2376` | **`2.5949 / 2.4826`** | `14.8899 / 14.8473` | `F/F` | **`F/F`** | `F/F` | `0.0 / 1.0` | `0.1044 / 0.1019` |
| `prod_exc_subproc_c8_w20` `#0/#1` | `SUBPROC` | `8/20` | `RUNTIME_EXC` | `2.161 / 2.153` | `1.0857 / 1.0567` | **`3.2467 / 3.2097`** | `3.6288 / 3.7768` | `F/F` | **`F/F`** | `F/F` | `0.0 / 1.0` | `0.0939 / 0.0876` |
| `prod_abstain_b7_inproc_c4_w12` `#0/#1` | `IN_PROCESS` | `4/12` | `UNID_ABSTAIN` | `0.2129 / 0.2133` | `0.0 / 0.0` | **`0.2129 / 0.2133`** | `0.2612 / 0.2573` | `F/F` | **`F/F`** | `F/F` | `0.0 / 0.0` | `0.1020 / 0.0676` |
| `prod_mem_guard_c20_w44` `#0/#1` | `SUBPROC` | `20/44` | `MEMORY_LIMIT` | `1.064 / 1.027` | `1.0040 / 0.9013` | **`2.0680 / 1.9283`** | `2.6344 / 2.5243` | `F/F` | **`F/F`** | `F/F` | `0.0 / 0.0` | `0.0801 / 0.0802` |
| `prod_output_cap_inproc_c4_w12` `#0/#1` | `IN_PROCESS` | `4/12` | `PROBE_COMP (63B)` | `0.0036 / 0.0011` | `0.0 / 0.0` | **`0.0036 / 0.0011`** | `0.0035 / 0.0010` | `F/F` | **`F/F`** | `F/F` | `0.0 / 0.0` | `0.0981 / 0.0976` |

- **`PRODUCTION_BUDGET` Gate Result**: `22/24` zero overruns (`combined_tolerance_cpu_overruns = 2`, strictly `prod_fast_subproc_c2_w8#0/#1`; `tolerance_wall_overruns = 0`; `output_byte_overruns = 0`; **`zero_production_overruns = False`**).

### 3.2 `DIAGNOSTIC` Group (`13` Configs × `N=2` = `26` Trials — Non-Pareto Adversarial & Stress)

Ledger totals: `N=26`, `Σchild = 145.7115 ms`, `Σpmon = 32.9099 ms`, `Σcombined = 178.6214 ms`, `Σwall = 347.5847 ms`, `hard_kills = 22`, `all_conserved = True` (`0 ns` drift), `zero_orphans = 26/26`, `observer_rescue = 0/26`.

| Case ID (`#0/#1`) | Mode | Budget (`C/W ms`) | Term Reason | Reaped | Child CPU (`ms`) | `pmon` (`ms`) | **Combined CPU (`ms`)** | Trigger Comb (`ms`) | Term Lat (`ms`) | Wall (`ms`) | Child / Comb / Wall Tol Over |
| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `diag_s3a_multigen_normal_c20_w80` | `SUBPROC` | `20/80` | `NORMAL` | `1/1` | `15.135 / 15.359` | `1.220 / 1.358` | **`16.355 / 16.717`** | `—` | `0.0 / 0.0` | `19.51 / 19.01` | `F/F \| F/F \| F/F` |
| `diag_s3b_seq_shortlived_4x2ms_c4_w40` | `SUBPROC` | `4/40` | `CPU_LIMIT` | `2/2` | `3.879 / 3.785` | `1.350 / 1.172` | **`5.229 / 4.957`** | `4.039 / 4.141` | `1.171 / 0.813` | `6.07 / 5.99` | `F/F \| T/T \| F/F` |
| `diag_s3b_seq_shortlived_4x2ms_c5_w40` | `SUBPROC` | `5/40` | `CPU_LIMIT` | `2/1` | `4.675 / 4.649` | `1.211 / 1.209` | **`5.886 / 5.858`** | `5.063 / 5.078` | `0.694 / 0.603` | `7.00 / 6.38` | `F/F \| T/T \| F/F` |
| `diag_s3c1_setsid_single_c4_w20` | `SUBPROC` | `4/20` | `CPU_LIMIT` | `2/2` | `3.946 / 3.768` | `1.321 / 1.170` | **`5.267 / 4.938`** | `4.125 / 4.102` | `1.027 / 0.859` | `5.57 / 6.17` | `F/F \| T/T \| F/F` |
| `diag_s3c2_doublefork_setsid_c4_w20` | `SUBPROC` | `4/20` | `CPU_LIMIT` | `2/2` | `3.811 / 3.691` | `1.257 / 1.208` | **`5.068 / 4.899`** | `4.109 / 4.037` | `0.953 / 0.882` | `6.23 / 5.53` | `F/F \| T/T \| F/F` |
| `diag_spin_c4_w60` | `SUBPROC` | `4/60` | `CPU_LIMIT` | `1/1` | `3.578 / 4.625` | `1.088 / 1.102` | **`4.666 / 5.727`** | `4.109 / 4.934` | `0.500 / 0.750` | `5.66 / 6.51` | `F/T \| T/T \| F/F` |
| `diag_spin_c12_w60` | `SUBPROC` | `12/60` | `CPU_LIMIT` | `1/1` | `11.576 / 11.449` | `1.247 / 1.355` | **`12.823 / 12.804`** | `12.019 / 12.056` | `0.661 / 0.594` | `15.01 / 13.88` | `F/F \| T/T \| F/F` |
| `diag_spin_c20_w60` | `SUBPROC` | `20/60` | `CPU_LIMIT` | `1/1` | `19.177 / 19.350` | `1.757 / 1.527` | **`20.934 / 20.877`** | `20.036 / 20.038` | `0.844 / 0.824` | `25.11 / 23.84` | `F/F \| T/T \| F/F` |
| `diag_sleep_kill_c20_w6` | `SUBPROC` | `20/6` | `WALL_LIMIT` | `1/1` | `1.029 / 1.075` | `1.207 / 1.255` | **`2.236 / 2.330`** | `w=6.138 / 6.178` | `0.565 / 0.587` | `6.96 / 6.95` | `F/F \| F/F \| T/T` |
| `diag_sleep_kill_c5_w25` | `SUBPROC` | `5/25` | `WALL_LIMIT` | `1/1` | `1.093 / 1.213` | `1.686 / 1.694` | **`2.779 / 2.907`** | `w=25.167 / 25.034` | `0.919 / 0.655` | `26.38 / 25.93` | `F/F \| F/F \| T/T` |
| `diag_sleep_kill_c20_w40` | `SUBPROC` | `20/40` | `WALL_LIMIT` | `1/1` | `1.052 / 1.142` | `1.637 / 1.756` | **`2.689 / 2.898`** | `w=40.029 / 40.024` | `0.730 / 0.717` | `41.04 / 40.99` | `F/F \| F/F \| T/T` |
| `diag_sigterm_ignore_c4_w20` | `SUBPROC` | `4/20` | `CPU_LIMIT` | `1/1` | `3.324 / 3.322` | `1.640 / 1.485` | **`4.964 / 4.807`** | `4.061 / 4.069` | `0.700 / 0.687` | `16.01 / 5.83` | `F/F \| T/T \| F/F` |
| `diag_output_overrun_detect_c4_w12` | `IN_PROCESS` | `4/12` | `NORMAL (121B)` | `0/0` | `0.0071 / 0.0014` | `0.0 / 0.0` | **`0.0071 / 0.0014`** | `—` | `0.0 / 0.0` | `0.020 / 0.001` | `F/F \| F/F \| F/F (out=T/T)` |

- **Independent Same-Boundary OS Truth (`42` Subprocess Trials)**:
  - `max_abs_child_rusage_diff = 2.0 us` (`0` to `2 us` across all 42 trials, verifying zero double-counting and exact agreement with outer `RUSAGE_CHILDREN` delta).
  - `max_abs_outer_parent_cpu_gap = 0.1351 ms`, `max_abs_outer_wall_gap = 0.1608 ms` (strictly positive outer-harness wrapper instrumentation cost on all trials).

---

## 4. Solver Output Invariance (`OmegaLPMR2`) & Original Unmodified A02 Suites

### 4.1 Unmodified `OmegaLPMR2` Output Invariance & Post-NumPy-Load Floor (`Part 4`)
- `9` episodes (`B1`, `B7`, `N5`, seed `42`, `12/28 ms` budget):
  - `IN_PROCESS`: **`9/9` byte-identical**, `conserved = True`, `combined_tolerance_cpu_overruns = 0`.
  - `SUBPROCESS_ISOLATED`: **`9/9` byte-identical**, `conserved = True`, `mean_combined_cpu_ms = 5.2559 ms`, **`combined_tolerance_cpu_overruns = 1`** (transparently disclosed: when a saturated `12 ms` solver episode consumes nearly its full `12 ms` budget internally in child CPU, adding `~1.0–1.3 ms` parent monitor pushes `combined_cpu_ms` slightly past `12.20 ms`).
- **Post-NumPy-Import Fast Zero-Work Subprocess Floor** (after `OmegaLPMR2` imports `numpy`, ~207 MB VMA):
  - `2/8 ms` budget (`N=2`): `child=1.087/1.081 ms`, `pmon=1.0094/0.9491 ms`, `combined=2.0964/2.0301 ms` (strictly `> 2.0 ms`, within `2.20 ms` tol, leaving zero usable work budget).
  - `4/12 ms` budget (`N=2`): `child=1.027/0.993 ms`, `pmon=1.0422/0.8354 ms`, `combined=2.0692/1.8284 ms` (`0` overruns).

### 4.2 Original A02 7 Unit Tests (`tests/test_metering_r3_unit.py`, Unmodified)
- Verbatim invocation (`ic01_c/logs/original_unit_tests.log`): **`exit_code = 1`**, stopped at `test_02` L120 (`assert r_kill.strict_cpu_overrun is True`).
- Per-function unmodified audit (`ic01_c/data/original_unit_tests_status.json`, `ic01_c/logs/original_unit_tests_per_func.log`): **`5/7 PASS`**, **`2/7 FAIL`**:
  - `PASS`: `test_01`, `test_02` *(passes when child jitter lands `>4.0 ms`; fails when `<4.0 ms` as in verbatim run)*, `test_03`, `test_06`, `test_07`.
  - `FAIL`: `test_04` L224 (`child=3.390 ms`, `pmon=1.5914 ms`, `combined=4.9814 ms`, `combined_strict_cpu_overrun=True`, legacy child-only `strict_cpu_overrun=False`) and `test_05` L293 (`GRANDCHILD_SETSID_ESCAPE`, same legacy child-only `strict_cpu_overrun=False` while `combined_strict_cpu_overrun=True`).
- Per Section 4, `tests/test_metering_r3_unit.py` was **NOT modified**.

### 4.3 Original A02 87-Episode Regression Protocol (`tests/run_metering_r3_verification.py`, Unmodified, Isolated ext4 Copy)
- Verbatim log: `ic01_c/logs/original_r3_regression.log` (`exit_code = 0`, `1.33 s`); artifacts archived separately under `ic01_c/original_r3_regression/` (historical `rounds/gen21-r3/metering/data/` & `logs/` 0-byte untouched).
- Summary (non-A/B historical `eb5bf8b1` vs IC01-C `769624ed`):
  - `total_episodes = 87`, `all_conserved = True` (`0 ns` drift), `normal solver invariance = 51/51 byte-identical`.
  - `total_measured_cpu_ms`: `182.2429 -> 165.7386 ms` (`-9.1%`); `total_parent_monitor_cpu_ms`: `24.8754 -> 21.6141 ms` (`-13.1%`); `total_combined_cpu_ms`: `207.1182 -> 187.3527 ms` (`-9.5%`).
  - Child-only `strict_cpu_overruns`: `9 -> 2` (`max_cpu_overrun_ms`: `4.1430 -> 1.5059 ms`, `-63.7%`); `combined_tolerance_cpu_overruns`: `11 -> 10` (`combined_max_cpu_overrun_ms = 1.6726 ms`).
  - `amortized_cpu_ms_per_episode` now reflects true combined mean `2.1535 ms` (`amortized_child_only_cpu_ms_per_episode = 1.9050 ms`).
  - Subprocess adversarial probes (`adv_busy_loop_2ms`: `8.043 -> 2.932 ms`, `-63.5%`; `adv_busy_loop_4ms`: `7.816 -> 5.217 ms`, `-33.3%`; `adv_grandchild_setsid`: `6.854 -> 5.373 ms`, `-21.6%`; `adv_sleep_stall_6ms` `pmon`: `2.538 -> 1.575 ms`, `-37.9%`).

---

## 5. Residual Risks & Contract Decisions Requiring GPT / User Adjudication

1. **`2.0 ms` (`+0.20 ms`) `SUBPROCESS_ISOLATED` Platform/Implementation Floor**: Fork-per-episode + delegated cgroup v2 on WSL2 6.18 has an unavoidable `1.80–2.88 ms` zero-work combined floor (`2/24` `PRODUCTION_BUDGET` trials failed strictly on `prod_fast_subproc_c2_w8#0/#1`). Either (a) `2.0 ms` formal Pareto evaluation runs in `IN_PROCESS` cooperative mode with `SUBPROCESS_ISOLATED` starting at `>= 4.0 ms`, (b) a future round authorizes a persistent pre-forked/reusable isolated worker architecture with transparent amortized setup accounting, or (c) `2 ms` isolated subprocess remains explicitly marked platform-floor-infeasible on WSL2 6.18.
2. **Post-Kill Teardown Tail (`~0.65–1.05 ms`) Under `watchdog_headroom_ms = 0.0`**: Because `IC01_INTERFACE_CONTRACT.md` L30 forbids silent early cutoffs (`watchdog_headroom_ms = 0.0`), triggering `cgroup.kill` at `combined >= budget` guarantees `~0.65–1.05 ms` post-kill kernel teardown tail exceeding `+0.20 ms` tolerance on every hard-killed non-cooperative episode. GPT / user should adjudicate whether (a) killed non-cooperative episodes are evaluated on trigger-point timeliness (`trigger_observed_combined_cpu_ns <= budget + 0.20 ms`, achieved on `15/16` trials) + bounded teardown tail, or (b) an explicit contract-approved `watchdog_headroom_ms > 0` policy is adopted in a future contract addendum.
3. **Legacy `test_metering_r3_unit.py` Child-Only Assertions**: Unmodified `test_02/04/05` assert legacy child-only `strict_cpu_overrun is True` on `4 ms` hard kills, which directly conflicts with C03 combined-CPU live control (`combined_strict_cpu_overrun is True`). A future authorized test update (or A03 verifier contract) should align those assertions to `combined_strict_cpu_overrun`.
4. **WSL2 Hypervisor Preemption Tail**: On 1 of 16 CPU-killed diagnostic trials (`diag_spin_c4_w60#1`), a brief WSL2 host preemption delayed watchdog wakeup by `~0.93 ms` (`trigger_observed_combined = 4.934 ms`). Non-real-time Linux/WSL2 cannot provide deterministic hard-RT guarantees; all jitter is exposed verbatim.
5. **Pre-Cgroup Micro-Window & D-Bus Session Dependency**: Sub-millisecond child execution prior to `cgroup.procs` write (~`0.42–0.69 ms`) is measured directly by `CLOCK_PROCESS_CPUTIME_ID` before `task_fn()` runs; no task code runs outside the cgroup. Delegation requires an active non-root `systemd --user` D-Bus socket (`/run/user/<uid>/bus`) or an already-delegated writable cgroup v2 ancestor; otherwise `SubprocessIsolatedRunner` fails closed (`PlatformMeteringBlockedError`).

---

## 6. Reproducible One-Click Verification Commands

```bash
# Inside WSL2 Ubuntu 24.04 (conda env omega-rd, Python 3.11.2, single-thread BLAS/OMP, ext4 scratch, non-blocking flock)
REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A02"
WORK="/tmp/omega_v3_scratch/A02/ic01_c/repro"
PY="/home/zyd/miniforge3/envs/omega-rd/bin/python"

# 1. Verify SHA256 integrity of A02 metering & untouched Gen-21-R2
(cd "$REPO/rounds/gen21-r3/metering" && sha256sum -c SHA256SUMS)
(cd "$REPO/rounds/gen21-r2" && sha256sum -c SHA256SUMS)

# 2. Stage clean ext4 copy and run all three suites under non-blocking flock
rm -rf "$WORK" && mkdir -p "$WORK/rounds/gen21-r3" /tmp/omega_v3_shared/coord
cp -a "$REPO/rounds/gen21-r2" "$WORK/rounds/gen21-r2"
cp -a "$REPO/rounds/gen21-r3/metering" "$WORK/rounds/gen21-r3/metering"
(
  exec 9>>/tmp/omega_v3_shared/heavy_bench.lock
  flock -n 9 || { echo "LOCK_BUSY"; exit 42; }
  cd "$WORK"
  export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
  "$PY" -u rounds/gen21-r3/metering/tests/test_metering_r3_unit.py || true
  "$PY" -u rounds/gen21-r3/metering/tests/run_metering_r3_verification.py
  "$PY" -u rounds/gen21-r3/metering/ic01_c/run_ic01_c_verification.py
)
```
