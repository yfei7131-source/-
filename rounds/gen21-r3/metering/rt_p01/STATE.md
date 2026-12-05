# PROJECT Ω / Gen-21-R3 — RT-P01 Alternative Runtime Prototype STATE (`STATE.md`)

- **Task ID**: `RT-P01` (Low-Overhead Cumulative Resource Control Alternative Runtime — Independent Research Prototype)
- **Window / Branch / Starting HEAD**: `A02` | `agy/v3-a02-metering` | `3af4d9027465843081bcf205e14ac95c87e32b86`
- **A03 Independent Verification Anchor (Read-Only Non-Blind)**: `3c967bc13f3d00d35163eed3142502be16b03d48` (`IC01-D`)
- **Delivery Status**: **`RT_P01_PROTOTYPE_DELIVERED_FOR_REVIEW`** *(prototype only — does NOT replace locked production `v1.1`)*
- **Production `v1.1` Zero-Drift Verification**: **`0` bytes modified** across all locked `v1.1` files (`rounds/gen21-r3/metering/SHA256SUMS` `34/34 OK`; `rounds/gen21-r2/SHA256SUMS` `27/27 OK`).
- **Governance Gates (Strictly Unchanged)**: **`G1–G3 PARTIAL`**, **`G4 FAIL`**, **`Ω-LPM-R2 NOT FROZEN`**, **`H01 HOLD`**. No formal blind test executed; no self-certification.

---

## 1. Execution Receipt & Preregistration Discipline

- **Preregistration Sealed (`PREREGISTRATION_RT_P01.json`)**: `2026-12-05T06:56:31Z` (exact SHA256 locks recorded prior to timed execution; `0` post-lock source/threshold edits; `0` retries).
- **Single Minimal Dev Verification Batch**: `2026-12-05T06:58:17Z` -> `2026-12-05T06:58:18Z` (`0.474 s` bench wall) on WSL2 `Linux 6.18.58.1-microsoft-standard-WSL2` (`Ubuntu 24.04`, Conda `omega-rd` `Python 3.11.2`, single-thread BLAS/OMP env, ext4 `/tmp/omega_v3_scratch/A02/rt_p01/work`), executed under non-blocking exclusive `flock -n /tmp/omega_v3_shared/heavy_bench.lock` after A03 IC01-D (`3c967bc`) had completed and released the lock.
- **Preserved Protocol Thresholds**: `2/4/8/12/20 ms` CPU budgets, `wall = 2*B + 4 ms`, `cpu_tolerance_ms = 0.20 ms`, `wall_tolerance_ms = 0.50 ms`, `rlimit_as_mb = 384 MiB`, `max_output_bytes = 64 B`, `watchdog_headroom_ms = 0.0` (zero budget relaxation).

---

## 2. Architecture Selection & Honest Self-Check Matrix

- **Compared Options (`RUNTIME_ARCHITECTURE.md`)**: Option A (Persistent Delegated-Cgroup-v2 Worker Pool), Option B (In-Process Cooperative Interruption — disqualified on non-cooperative/descendant isolation), Option C (Hybrid Isolation — deferred due to trust-tier bypass & Pareto comparability risks).
- **Selected Single Priority Prototype**: **Option A — `PersistentCgroupWorkerRuntime` (`PERSISTENT_CGROUP_WORKER_RT_P01`, `omega_metering_r3_v1.2_draft`)** in `src/persistent_worker_runtime.py`.

| Verification Dimension | Locked Batch Result | Honest Verdict | Quantitative Summary & Disclosed Boundaries |
| :--- | :--- | :---: | :--- |
| **Non-Timed Deterministic Functional Suite (`tests/test_rt_p01_functional.py`)** | `7 / 7 PASS` (`rc=0`) | **`PASS`** | Fail-closed `RuntimeBlockedError` on invalid cgroup; `SYSTEMD_USER_DBUS_ZERO_FORK` (`0 ns` init `RUSAGE_CHILDREN` delta, no eager `numpy`); `8/8` state pollution vectors auto-recycled with zero cross-episode leak; `S3a/S3b/S3c_1/S3c_2/EscapedDaemon` contained (`0` orphans); `v1.1` projection & non-zero-fill `None` semantics; empty & mixed full-lifecycle conservation; `3/3` unmodified `OmegaLPMR2` byte-identical. |
| **Part A: Cold vs Warm Floor & Amortization (`2/8 ms`, `N=50`)** | Warm `0 / 49` overruns; Cold `#0` direct `1.5017 ms` + spawn `3.5878 ms` = `5.0895 ms` | **`PASS` (Warm & N>=10 Amort) / `COLD N=1 > v1.1`** | Warm `#1..#49` median: `child = 0.4370 ms`, `pmon = 0.1151 ms` (`ipc_send = 0.0135 ms`), **`combined = 0.5475 ms`** (`min = 0.3732`, `p95 = 0.8280`, `max = 0.9764 ms`) — **-79.0% (4.8× reduction)** vs historical IC01-D v1.1 warm `2.610 ms` (non-same-batch comparison). Full-lifecycle amortization (including `1.8227 ms` D-Bus init + `3.5878 ms` spawn + `0.9583 ms` teardown = `6.3687 ms`): `N=1 -> 7.8704 ms/ep`, `N=10 -> 1.3854 ms/ep`, **`N=50 -> 0.7114 ms/ep`**. |
| **Part B: Formal Pareto Warm Budgets (`2/4/8/12/20 ms`, `N=24`)** | **`24 / 24` zero overruns** (`strict=0, tol=0, wall=0, out=0`, `conserved=True`) | **`PASS` (Warm)** | Explicit `warm_start` spawn CPU (`3.3840 ms`) booked in lifecycle ledger (`amortized_full_lifecycle = 2.4310 ms/ep` vs `ep_only = 2.2437 ms/ep`). Even **`1.0 ms` real CPU work** fits inside unchanged **`2.0 ms` combined budget** (`prod_warm_burn10_c2_w8`: `[1.9361, 1.9200, 1.9294] ms`, `0/3` strict/tol overruns). `12 ms` normal sleep `pmon = 0.307–0.382 ms` (**-73%** vs v1.1 `1.24–1.31 ms`). |
| **Part C: Adversarial Descendants, Kill Tail, Sleep Kill & Dirty Recycle (`N=16`)** | `14/14` expected kills (`S3b/S3c_1/S3c_2/Spin/Sleep/EscapedDaemon`), `0` orphans, `0` remaining procs, `conserved=True` | **`PARTIAL` (Kill Tail & High-Recycle Cost Disclosed)** | **100% containment**: `S3b`, `S3c_1`, `S3c_2` all hit `WATCHDOG_CPU_LIMIT`; `ESCAPED_BG_DAEMON_RETURN` caught `2/2` immediately as `ESCAPED_DESCENDANT_PROC`; `max_abs_lifetime_cg_vs_wait4_diff = 55.39 us`. **Honest limits**: (1) Post-kill kernel teardown tail under `watchdog_headroom_ms = 0.0` remains `~0.84–2.45 ms` (`S3b/S3c/spin` combined `3.93–7.45 ms`); (2) 100% kill/recycle batch pays `16` worker spawns (`62.80 ms` lifecycle total, `~3.9 ms`/respawn; `POLLUTE_ENV` recycle `11.8–14.7 ms` total); (3) `diag_sleep_kill_c5_w25` had `pmon = 2.64 ms` due to fine `100 us` pre-deadline polling + kill/reap overhead (vs `0.31–0.38 ms` on normal non-killed sleep). |
| **Part D: Mixed Full-Lifecycle Amortization (`N=6`, `learn=64.8 ms`)** | `conserved=True`, `lifetime_cg_vs_w4_diff = 1.074 us` | **`PASS`** | `Σcombined = 19.8705 ms`, `lifecycle = 8.6590 ms`, `learn = 64.8 ms` -> `amortized_full_lifecycle = 15.5549 ms/ep`, `ep_only = 14.1118 ms/ep`, `child_only = 13.4635 ms/ep` (`0 ns` drift across all partitions). |

---

## 3. Disclosed Engineering Boundaries & Open Questions for Next Stage

1. **Reuse-Ratio Trade-Off**: `PersistentCgroupWorkerRuntime` cuts warm steady-state overhead by **~4.8×** (`0.5475 ms` vs `2.610 ms`) and unlocks `2.0 ms` Pareto feasibility for clean warm batches (`N >= 10` amortizes full init+spawn+teardown below `1.4 ms/ep`), **but** single cold episodes (`N = 1`: `7.87 ms`) and 100% kill/dirty-recycle adversarial batches (`Part C`: `~3.9 ms` respawn overhead) cost more than v1.1 fork-per-episode.
2. **Post-Kill Teardown Tail Remains Kernel-Bounded**: Eliminating `fork()`/`do_exit()` fixes **normal warm episodes**, NOT hard-killed runaway episodes under `watchdog_headroom_ms = 0.0` (which still trigger kernel `do_exit()`/`mmput()` on `cgroup.kill = 1`).
3. **Sleep-Kill Pre-Deadline Polling (`diag_sleep_kill_c5_w25` `pmon = 2.64 ms`)**: Unlike normal sleep (`0.31–0.38 ms`), waiting through a wall-timeout kill triggers fine `100 us` pre-deadline polling plus kill/reap overhead; a future authorized iteration can replace fine polling with `timerfd`/coarser pre-wall sleep when live CPU is well below CPU budget.
4. **Covert C-Level State Boundary**: `WorkerStateGuard` audits 10 Python/OS-visible invariants (`env`, `sys.path`, `sys.modules`, `builtins`, FDs, threads, signals, descendants, exceptions, RSS) and fails closed via recycle, but cannot mathematically rule out covert C-extension heap/static persistence across sequential warm episodes without `force_fresh_worker=True` (or A04/A05 C-level `omega_lpm_engine_reset_episode_state()` verification).
5. **A04 / A05 Contract Draft (`METERING_CONTRACT_DRAFT.md`)**: Proposes additive `omega_metering_r3_v1.2_draft` & C struct `OmegaMeterRecordV12` with explicit `uint64_t valid_fields_mask` + `-1` sentinels (`None` in Python/JSON) so unmeasured metrics (e.g., `energy_uj`, post-kill `child_self_clock_cpu_ns`) are never zero-filled.
