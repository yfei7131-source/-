# PROJECT Ω / Ω-H V3.0｜Gen-21-R3-IC01-D — Pre-Registration Protocol (`PRE_REGISTRATION_IC01_D.md`)

- **Task ID**: `Gen-21-R3-IC01-D` (A03 Independent Verification & Physical Performance Boundary Audit of A02 v1.1)
- **Window / Branch / Starting HEAD**: `A03` | `agy/v3-a03-validation` | `e7c5d849f6d77ed5b4d90d97c5b0bce599556757`
- **Authorization & Governance**: User explicitly authorized `EXEC` directly for A03; **GPT** performs independent scientific acceptance; **A03 never self-signs scientific gate `PASS`**.
- **Causal Freeze Rule**: Committed as **`D_PREREG_COMMIT`** strictly **PRIOR** to any Smoke test, timing run, unit test, or formal D01–D06 experiment. **Zero bytes** of this file, `DEPENDENCY_LOCK.json`, or `ic01_d/src/*.py` may be modified after `D_PREREG_COMMIT`.
- **A06 Historical Lock Continuity**: Historical A06 locks (`5ee825a8...` and `7994c577...`) remain 0-byte untouched and are NOT forged to point to A02 `3af4d902...`. Under User authorization, IC01-D uses this local pre-registration and read-only `ic01_d/DEPENDENCY_LOCK.json`; no mainline integration is claimed.
- **Strict Immutability & Blind Safety**:
  - `rounds/gen21-r3/validation/ic01_b/` (entire directory): **0 bytes modified**.
  - Stage-1 4 frozen blobs (`55dd9adbd71fe36fa02d444ad22b7577d60adb0c`): **0 bytes modified** (`blind_suite_r3.py` and `analyze_r3_results.py` are **hash-only verified**; NEVER read, imported, executed, or packaged).
  - Formal `A/B/C/D` blind testing is **NOT authorized**; `G1–G3 PARTIAL`, `G4 FAIL`, `Ω-LPM-R2 NOT FROZEN`, and `H01 HOLD` remain strictly unchanged. Historical maturity reference (`Ω 25%`, `Ω-H 5%`, overall `15%`) is retained as historical estimate, not an acceptance percentage.

---

## 1. Step 0 Environment, Cgroup v2 Capability & Locked Cryptographic Anchors

### 1.1 Verified Runtime Environment (Exact Match Required; Fail-Closed on Drift)
- **OS**: `Ubuntu 24.04.5 LTS` (Noble Numbat) on WSL2 (`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`)
- **CPU**: `Intel(R) Core(TM) 5 210H` (`12` logical CPUs)
- **Conda Environment**: `omega-rd` — `Python 3.11.2`, `NumPy 2.1.3`
- **Fixed Runtime Variables**: `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `VECLIB_MAXIMUM_THREADS=1`, `PYTHONDONTWRITEBYTECODE=1`
- **Scratch & Lock**: WSL2 ext4 `/tmp/omega_v3_scratch/A03/ic01_d/`; exclusive non-blocking `flock -n /tmp/omega_v3_shared/heavy_bench.lock` (NEVER delete lock, NEVER poll/wait; busy -> `BLOCKED` and stop).
- **Cgroup v2 & User Systemd Probe (Step 0 Read-Only Verified)**:
  - Unified cgroup v2 mounted at `/sys/fs/cgroup`; root controllers: `cpuset cpu io memory hugetlb pids rdma`; root `subtree_control`: `cpu memory pids`.
  - User `uid=1000(zyd)` has active `systemd --user` (`255.4-1ubuntu8.17`), `XDG_RUNTIME_DIR=/run/user/1000`, `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`.
  - `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service` owned by `zyd:zyd` with `cpu memory pids` in `cgroup.subtree_control`.
  - Shell/master starts in `0::/non-systemd`; A03 master process NEVER instantiates `SubprocessIsolatedRunner`, ensuring every `DedicatedHostSession` outer observer and `D04.2` cold worker stays/starts strictly outside delegated episode cgroups.

### 1.2 Locked Commit Anchors (All 13 Verified in Step 0)
- **Target A02 under test**: `3af4d9027465843081bcf205e14ac95c87e32b86` (`resource_meter_r3.py` SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5`, `omega_metering_r3_v1.1`, `34/34` `SHA256SUMS` verified in read-only `git archive` export)
- **Historical A02 comparison (read-only records only, NEVER rerun)**: `eb5bf8b16d286205b0780a2752bdd71b647ca364`
- **A03 anchors**: starting HEAD `e7c5d849f6d77ed5b4d90d97c5b0bce599556757`, R1 erratum `7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`, IC01-B Commit 1 `fab9bf61255bd17d5256a405611e44d5f07a29c4`, IC01-B Commit 2 `6e4525f48c9ca938a4fccf6e0cf7c106861a0379`, Stage-1 frozen 4-blob anchor `55dd9adbd71fe36fa02d444ad22b7577d60adb0c`
- **A06 contracts (read-only)**: `5ee825a8e964ed4b438495e6d2d0f7d9594f63af`, `7994c5777958af55c405fd904ca4a206ad605a8f`
- **Other frozen/paused anchors**: `main` `ce279d2560811275d3dceede29020d95a53fccff`, `A01` `a0622302327d5a0b1a807554ff4d9e032c838bdd`, `A04` `e38dfcbe48e7edb36e8de497900fd8751f248ca9`, `A05` `e986c67268ee62e1ea1143fc205fdc3fee3c7051`

### 1.3 Locked Pre-Execution IC01-D Verification Scripts (Exact SHA256)
| File (`rounds/gen21-r3/validation/ic01_d/src/...`) | Pre-Execution SHA256 |
| --- | --- |
| `__init__.py` | `b756a40ede9f339ed18295704e69c6799a2dbf58fac8967a662bcf3e5bd50427` |
| `ic01_d_a02_compat_adapter.py` | `e4d0b717946134f5bd1834eff02061506b59c492041af4b9848244b22e3b81de` |
| `ic01_d_os_observer.py` | `3965a99f8bb1b62238e58371c0ed0a30e612767c500ed39eee9d1995dac0726d` |
| `run_ic01_d_smoke.py` | `cd9c81e1019c8a10480440c6ca3e58369b4723b03a58cfbd0af817c2434b2e70` |
| `run_ic01_d_track1_m1_m10.py` | `8577152faa4092fec81a7ae2bcd914363041363120282334586b81e8bdeba842` |
| `run_ic01_d_suite.py` | `a6d3fbdeafe15aff35cd372a7d227979a259ec21b8c11298a16d8e497d1a6981` |

---

## 2. Frozen Budget Thresholds, D01 v1.1 Rules & D02 Independent OS Boundary

### 2.1 Unchanged Protocol Thresholds & D01 v1.1 Contract
- Pareto CPU budgets: `2.0 / 4.0 / 8.0 / 12.0 / 20.0 ms`; wall budgets `2B + 4 = 8 / 12 / 20 / 28 / 44 ms`.
- Tolerances: `cpu_tolerance_ms = 0.20 ms`, `wall_tolerance_ms = 0.50 ms`, `rlimit_as_mb = 384`, `max_output_bytes = 64` (`enforce_output_cap = False` on meter path), `watchdog_headroom_ms = 0.0`, `live_control_basis = "COMBINED_CPU_NS"` (subprocess).
- **Exact 0-ns Integer Conservation (Fail-Closed)**:
  - Rejects `bool`-as-`int`, negative integers, floats, missing keys vs explicit `None`, and `cpu_is_estimated != False`.
  - Both modes: `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns`; exact integer formula match on `strict/tolerance/combined_strict/combined_tolerance/overrun_ns/wall/output`.
  - `IN_PROCESS`: `direct_child_cpu_ns == 0`, `parent_monitor_cpu_ns == 0`, `cgroup_v2_used is False`, `live_control_basis == "IN_PROCESS_EXTERNAL_CLOCK"` *(noting minor doc string discrepancy in `METERING_INTERFACE.md` L222 vs `resource_meter_r3.py` L1302)*, exact non-neg `int` `child_self_clock_cpu_ns`, `measured_cpu_ns == child_self_clock_cpu_ns + descendants_cpu_ns`.
  - `SUBPROCESS_ISOLATED`: `measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns == child_utime_ns + child_stime_ns`, `cgroup_v2_used is True`, `live_control_basis == "COMBINED_CPU_NS"`, `cgroup_cpu_stat_usage_ns` exact non-neg `int`. On watchdog kill, all 4 `trigger_observed_*_ns` must be non-None non-neg `int`s with `trigger_observed_combined_cpu_ns == trigger_observed_child_cpu_ns + trigger_observed_parent_cpu_ns`. Legacy child-only `last_observed_watchdog_cpu_ns` is preserved separately and NEVER confused with combined trigger telemetry.
  - Subprocess `ext_cpu_ms = combined_cpu_ns / 1_000_000.0` (no early rounding).

### 2.2 D02 Independent Dedicated-Host OS Boundary & Verbatim S1/S2 Tolerances
- **Dedicated Host Architecture (`ic01_d_os_observer.py`)**:
  - `outer_obs` process stays strictly OUTSIDE the host's delegated cgroup v2 scope (`PR_SET_CHILD_SUBREAPER=1`, hard outer timeout, strictly scoped rescue cleanup).
  - `host_proc` completes `import numpy`, `import resource_meter_r3`, `SubprocessIsolatedRunner()` delegation (once per warm session, verifying `rusage_children_delta_during_init_ns == 0`), and per-trial `EpisodeBudgetSpec` + task closure setup BEFORE starting the episode clock bracket.
  - **Exact Bracket Order**: `ru_ch0 -> clk0 -> wall0 -> A02_call -> wall1 -> clk1 -> ru_ch1`.
  - `rec.to_dict()`, residual `ep_*` cgroup checks, PID `starttime` checks, and IPC happen strictly AFTER `ru_ch1` and are timed separately. Zero constant subtraction is performed.
  - One-time `runner_init` CPU & wall are reported separately with amortization sensitivity at batch denominators `N in {1, 10, 50, 100, 465}`.
- **Verbatim Quoted Historical S1/S2 OS Comparison Tolerances** (from `ic01_b/PRE_REGISTRATION_SUPPLEMENT.md` §4 L98–105, unchanged — zero relaxation):
  1. Exact integer conservation: `0 ns` tolerance across all mode-scoped identities.
  2. Child-tree OS agreement (`SUBPROCESS_ISOLATED`): `|A02_measured_cpu_ms - (indep_child_ms + escaped_orphan_cpu_ms)| <= max(0.30 ms, 0.05 * (indep_child_ms + escaped_orphan_cpu_ms))`.
  3. Parent-monitor OS agreement (`SUBPROCESS_ISOLATED`): `A02_pmon_ms <= indep_self_ms + 0.25 ms` AND `indep_self_ms - A02_pmon_ms <= 1.20 ms`.
  4. Wall-clock OS agreement (`SUBPROCESS_ISOLATED`): `|A02_wall_ms - indep_wall_ms| <= 1.20 ms`.
  5. `IN_PROCESS` dedicated host (zero child interference): `|A02_measured_cpu_ms - indep_self_ms| <= 0.50 ms`, `|A02_wall_ms - indep_wall_ms| <= 0.50 ms`, `indep_child_ns == 0`, `A02_pmon_ns == 0`.
  6. Zero orphan & zero residual cgroup leak: `observer_rescue_used is False`, `escaped_reparented_pids == []`, `escaped_live_watched_pids == []`, `outer_residual_ep_cgroups == []`, `cgroup_procs_remaining_after_cleanup == 0`.

---

## 3. Exact Execution Order, Fixed Case Matrix, Repeat Counts & Pass/Fail Criteria

Execution order (strictly 1× each, zero retry/cherry-picking):
1. **Single Smoke (`run_ic01_d_smoke.py`, `1×`)**: 8 original R1 checks + 3 v1.1/cgroup/dedicated-host checks (`11` checks total). Any failure -> archive structured JSON + traceback, skip D01–D06, commit `BLOCKED`, stop.
2. **Acquire exclusive `flock -n /tmp/omega_v3_shared/heavy_bench.lock`** on ext4 `/tmp/omega_v3_scratch/A03/ic01_d/`.
3. **D06 (`run_ic01_d_track1_m1_m10.py`, `1×`)**: Frozen `55dd9ad:audit_a02_metering.py` (`M1–M10`) via D01 v1.1 adapter; verbatim exit code and `PASS/FAIL/BLOCKED`.
4. **D02–D05 (`run_ic01_d_suite.py`, `1 batch`)**:

| Section | Case ID Pattern | Mode | Budget (`C/W ms`) | Repeats | Role Tag | Specific Pre-Registered Objective & Criteria |
| :---: | :--- | :---: | :---: | :---: | :--- | :--- |
| **D03** | `d03_s3a_multigen_normal_c20_w80` | `SUBPROC` | `20 / 80` | `2` | `DIAGNOSTIC_CONTROL` | Reused R1 S3a (4+3+4ms multi-gen); check normal completion inside budget + OS truth + 0 orphans/cgroups. |
| **D03** | `d03_s3b_seq_shortlived_4x2ms_c4_w40` | `SUBPROC` | `4 / 40` | `2` | `ADVERSARIAL_CONTROL` | Reused R1 S3b (4×2ms exited grandchildren); separate `OS_ACCOUNTING`, `LIVE_CONTROL`, `FINAL_RESOURCE_CONTROL`. |
| **D03** | `d03_s3b_seq_shortlived_4x2ms_c5_w40` | `SUBPROC` | `5 / 40` | `2` | `DIAGNOSTIC_CONTROL` | Reused R1 S3b at 5ms; separate `OS_ACCOUNTING`, `LIVE_CONTROL`, `FINAL_RESOURCE_CONTROL`. |
| **D03** | `d03_s3c1_setsid_single_c4_w20` | `SUBPROC` | `4 / 20` | `2` | `ADVERSARIAL_CONTROL` | Reused R1 S3c_1 single-fork `setsid()`; PID+`starttime` & cgroup disappearance verified from outside. |
| **D03** | `d03_s3c2_doublefork_setsid_c4_w20` | `SUBPROC` | `4 / 20` | `2` | `ADVERSARIAL_CONTROL` | Reused R1 S3c_2 double-fork `setsid()`; verify `WATCHDOG_CPU_LIMIT` (not wall) + PID+`starttime` + cgroup disappearance. |
| **D04.1** | `d04_warm_inproc_c{2,4,8,12,20}_w{8,12,20,28,44}` | `IN_PROC` | `2/8..20/44` | `5 × 5 = 25` | **`PRODUCTION_BUDGET`** | Near-zero `"57\n"` in NumPy-loaded dedicated host; contributes 25 to fixed 50-trial production denominator. |
| **D04.1** | `d04_warm_subproc_c{2,4,8,12,20}_w{8,12,20,28,44}` | `SUBPROC` | `2/8..20/44` | `5 × 5 = 25` | **`PRODUCTION_BUDGET`** | Near-zero `"57\n"` reusing single initialized runner in NumPy-loaded dedicated host; contributes 25 to fixed 50-trial production denominator. |
| **D04.2** | `d04_cold_subproc_c{2,4}_w{8,12}` | `SUBPROC` | `2/8, 4/12` | `2 × 3 = 6` | `DIAGNOSTIC_COLD` | Brand-new Python interpreter per trial; separately decompose NumPy import, meter import, D-Bus delegation bootstrap, and 1st-episode gross. |
| **D04.3** | `d04_tail_spin_c{2,4,8,12,20}_w60` | `SUBPROC` | `2..20 / 60` | `5 × 3 = 15` | `DIAGNOSTIC_TAIL` | Pure spin (`headroom=0.0`); record `trigger_observation_overshoot`, `post_trigger_tail`, `final_excess`, wall & reap latency. |
| **D04.4** | `d04_sleep_kill_c20_w{10,25,40}` | `SUBPROC` | `20 / 10,25,40` | `3 × 2 = 6` | `DIAGNOSTIC_SLEEP` | Non-duplicate vs M3 (`5/25`) & M5 (`5/15`) — distinct CPU budget (`20 ms`) + dedicated-host OS observer. |
| **D05.1** | Offline Recomputation | Offline | — | `1×` | `AUDIT` | Independently recompute A02 delivered 50 directed JSONL/CSV + old/new 87 regression CSVs vs summaries & report. |
| **D05.2** | Unmodified 7 Unit Tests | Per-func | Built-in | `7 × 1` | `AUDIT` | Execute `test_01..test_07` individually unmodified; log exact tracebacks & classify child-only vs combined semantic conflicts without altering PASS/FAIL. |
| **D05.3** | 2×6 Ledger + `N=0` + Neg Controls | Both | `4 / 12` (`seed=42`, `learn=64.8ms`) | `2 × 6` + neg | `AUDIT` | `IN_PROCESS`: OK, WRONG, ABSTAIN, B7_DELAYED, CRASH, INPROC_OVERRUN (`5ms`); `SUBPROCESS`: OK, WRONG, ABSTAIN, B7_DELAYED, CRASH, SUBPROC_HARDKILL; verify all 3 partitions, combined amortization, `N=0` `None/invalid`, and negative controls. |

---

## 4. Mandatory Separate Status Output Taxonomy & Five-Class Attribution

Final deliverables (`IC01_D_REPORT.md` & `ic01_d_final_status.json`) MUST output all independent status keys separately (zero substitution):
- `ORIGINAL_M1_M10` (`PASS` only if 10/10; else `FAIL / BLOCKED`, never replaced by D01–D05)
- `D01`, `D02`, `D03`, `D04`, `D05`, `D06`
- `OS_ACCOUNTING`, `LIVE_CONTROL`, `FINAL_RESOURCE_CONTROL`
- `PRODUCTION_BUDGET` (`PASS` ONLY if all `50/50` pre-registered warm production trials execute AND have `0` combined CPU tol / wall tol / output overruns!)
- `PERFORMANCE_BOUNDARY` (empirical WSL2 6.18 / locked-implementation quantitative boundary only; does NOT claim universal Linux impossibility)
- `RESOURCE_CONTROL = NOT_EVALUATED_BLIND` (inherited `G1–G3 PARTIAL`, `G4 FAIL`, `Ω-LPM-R2 NOT FROZEN`, `H01 HOLD` unchanged)

Strict five-class attribution enum (multi-label permitted with raw record IDs & source lines):
`VALIDATOR_SEMANTIC_CONFLICT`, `ADAPTER_DEFECT`, `PRODUCTION_DEFECT`, `PLATFORM_LIMIT`, `UNRESOLVED`.
