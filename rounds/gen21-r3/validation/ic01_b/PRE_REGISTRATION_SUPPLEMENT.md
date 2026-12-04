# PROJECT Ω / Gen-21-R3-IC01-B (A03) — Non-Blind Dual-Track Metering Pre-Registration Supplement (`PRE_REGISTRATION_SUPPLEMENT.md`)

- **Task / Option**: `Gen-21-R3-IC01-B` | User-Approved **Option C** (Non-Blind Dual-Track Metering Verification Addendum)
- **Window / Branch**: `A03` | `agy/v3-a03-validation`
- **Causal Lock Status**: Committed in **Commit 1 (`A03_IC01B_PREREG_SHA`)** strictly **PRIOR** to executing any IC01-B smoke test, Track 1 (`ORIGINAL_M1_M10`), or Track 2 (`SUPPLEMENT_S1_S4`) timed experiment. **Zero bytes of this document may be modified after Commit 1.**
- **Strict Scope & Governance Boundary**:
  - User retains final R&D/product decision authority; **GPT** handles independent scientific review & gate management; **Gemini** independently verifies execution prompts; **Antigravity** executes engineering.
  - **Non-Blind Metering Verification Only**: Zero blind prompts, zero blind seed labels, and zero formal `A/B/C/D` capability benchmarks are executed or read in this task.
  - **Original Gate Non-Substitution**: Original `G4` remains `FAIL`, `H01` remains `HOLD`, `Ω-LPM-R2` remains `NOT FROZEN`, `A02` has `extra_repair_quota_approved = false`. `SUPPLEMENT_S1_S4 == PASS` NEVER replaces `ORIGINAL_M1_M10 == FAIL` and NEVER unlocks formal `A/B/C/D` blind tests.

---

## 1. Locked Cross-Window Commit Anchors & Cryptographic Fingerprints

### 1.1 Upstream & Baseline Anchors
| Anchor | Exact 40-Char Commit SHA | Artifact / SHA256 Lock |
| :--- | :--- | :--- |
| `main` execution baseline | `ce279d2560811275d3dceede29020d95a53fccff` | Locked repo baseline |
| `A06` original `IC01` v1.0 contract | `5ee825a8e964ed4b438495e6d2d0f7d9594f63af` | `IC01_INTERFACE_CONTRACT.md` (`b5e15dee7260020442caea0dcb60e1e1b4c5385c06841598eb8b6e94547b7f7e`, historical `BLOCKED` on `HC1`/`HC2` retained unchanged) |
| **`A06` new `IC01-B` addendum** | **`7994c5777958af55c405fd904ca4a206ad605a8f`** | `IC01_B_CONTRACT_ADDENDUM.md` (`71de94bc3d76689b870036f823c949c5acacef020630f5a65dab5407fb3f063f`) |
| **`A02` production metering under test** | **`eb5bf8b16d286205b0780a2752bdd71b647ca364`** | `rounds/gen21-r3/metering/src/resource_meter_r3.py` (`3afa4d41dc584d1aeb0eef84cfbc25a4d851f54243af1500d620f1f4fd5d700a`); 15/15 `A02` `SHA256SUMS` verified in read-only `git archive` export |
| `A03` starting HEAD | `b42cc3cb2c4e97e266965e1ae7229c3710daf7f6` | Stage-1 `WAIT_FOR_A02` checkpoint |
| `A03` frozen 4-file pre-registration anchor | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` | 0-byte diff verified across all 4 frozen files (see §1.2) |

### 1.2 Frozen Stage-1 Four Files & Five Locked Gen-18/Gen-20 Sources (Verified 0-Byte Diff; Blind Scripts Hash-Only)
- `rounds/gen21-r3/validation/PRE_REGISTRATION.md`: `a75d98abdb4fa3aba3b4c8a6e8b8d28fb05fbf22bcbe8d6158593176b65cb2fa`
- `rounds/gen21-r3/validation/src/audit_a02_metering.py`: `d39625a7e684623fcf95a5cb19357aadeea3aee876f026d9d007e7a0e8f14460`
- `rounds/gen21-r3/validation/src/blind_suite_r3.py`: `16ed4e4481a0054aeb40d9a1205098a7b77a65bd6adce777d000dd00fe963104` *(hash-verified only; NEVER imported or executed in IC01-B)*
- `rounds/gen21-r3/validation/src/analyze_r3_results.py`: `32f03c1d11f446defeccf69a06e8f2249a104921820e3d0f0a8ea907cdad7d9e` *(hash-verified only; NEVER imported or executed in IC01-B)*
- Locked original Gen-18 / Gen-20 sources (`5/5` verified):
  - `rounds/gen18/src/omega_uqm_gen18.py`: `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`
  - `rounds/gen18/src/resource_guard_gen18.py`: `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`
  - `rounds/gen20/src/omega_lpm_gen20.py`: `126af8c81ae3f50e27a0c8f3dc1a7f069c4621e950cf0ecb77f5d2e3fea306c5`
  - `rounds/gen20/src/preregistered_blind_suite_gen20.py`: `a2c96fd13d185c9113cf26faaf01cf6bcbebf57dabc487a0e0a008ea2f37d419`
  - `rounds/gen20/src/resource_guard_gen20.py`: `8547a5250d437fedaa27e51bc313ae7ae08686b888ce18dfa81b219925874cb2`

### 1.3 Frozen Commit-1 IC01-B Verification Scripts (Locked Prior to Execution)
| Script Path | Exact SHA256 |
| :--- | :--- |
| `rounds/gen21-r3/validation/ic01_b/src/__init__.py` | `f352dad725c266dc81853f2c81d89fe350ff593b44bb9d18ee449aa5a8e7cadb` |
| `rounds/gen21-r3/validation/ic01_b/src/ic01_b_a02_compat_adapter.py` | `7c02903b87867b30e21901a0dae35ef8f26e1b7e724d4cf67b7518f5197fd837` |
| `rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_smoke.py` | `af18198b80852358479dc96f053a03ee86e94b1fc7edf153e9c71476faea0d01` |
| `rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_track1_m1_m10.py` | `daf3fab3256c1bf14c13ea4f113c55d89f9bf7a0da69dbecade42999b90beb36` |
| `rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_track2_s1_s4.py` | `b7d8cd5b017bdcb185bd20b292d5ebf5ed2a45d0d8cf44f23d0aea6c01bd15f8` |

---

## 2. Execution Discipline, Lock Protocol & One-Shot Caps

1. **Runtime Environment**: WSL2 Ubuntu 24.04 (`Linux 6.18.58.1-microsoft-standard-WSL2`), `Intel(R) Core(TM) 5 210H`, Conda `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`).
2. **Ext4 & Exclusive Lock**: All timed runs (Track 1 + Track 2) execute strictly on WSL2 native ext4 (`/tmp/omega_v3_scratch/A03/`, NEVER timing on `/mnt/d`) while holding `flock -x /tmp/omega_v3_shared/heavy_bench.lock` with holder registration in `/tmp/omega_v3_shared/heavy_bench.holder` and five single-thread BLAS variables locked:
   `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1`.
3. **Strict Execution Count Caps (Anti-Cherry-Picking)**:
   - **Smoke (`run_ic01_b_smoke.py`)**: Strictly **1 run** after Commit 1. If Smoke fails, preserve failure evidence and halt immediately without iterating.
   - **Track 1 (`ORIGINAL_M1_M10`)**: Strictly **1 full execution** of frozen `audit_a02_metering.main()` via runtime-rebound `IC01BA02CompatAdapter` on locked A02 SHA `eb5bf8b1...`. Zero retries on timing drift or failure.
   - **Track 2 (`SUPPLEMENT_S1_S4`)**: Strictly **1 single batch execution** with fixed per-configuration repeat counts (`N = 2` trials for each timed configuration; `N = 1` for deterministic S4c ledger suites; `N <= 3` everywhere). All repeat trials are preserved 100% raw.
4. **Unchanged Production Thresholds (`RESOURCE_CONTROL`)**:
   - CPU budgets: `2.0 / 4.0 / 8.0 / 12.0 / 20.0 ms`
   - CPU jitter tolerance: `0.20 ms` (`strict: > B`, `tolerance: > B + 0.20 ms`)
   - Wall jitter tolerance: `0.50 ms` (`strict: > W`, `tolerance: > W + 0.50 ms`)
   - Virtual memory cap: `384 MiB = 402,653,184 bytes` (`rlimit_as_mb = 384`)
   - Output byte cap: `64 bytes` (UTF-8 safe, `enforce_output_cap = False` on meter path)
   - `watchdog_headroom_ms = 0.0` (strictly unchanged)

---

## 3. Track 1 Specification (`ORIGINAL_M1_M10`)

- **Binding Method**: `run_ic01_b_track1_m1_m10.py` rebinds ONLY `audit_a02_metering.A02MeteringAdapter = IC01BA02CompatAdapter` at runtime and invokes frozen `audit_a02_metering.main()` with `--a02-dir --a02-commit --repo-root --out-json`.
- **Rigid Anti-Masking Rules (Contract `IC01` v1.0 + `IC01-B`)**:
  1. `max_cpu_ms` and `max_wall_ms` passed verbatim; `watchdog_headroom_ms == 0.0`; production CPU watchdog is NEVER disabled or weakened.
  2. Subprocess `ext_cpu_ms == combined_cpu_ns / 1_000_000.0` (`child_tree + parent_monitor`); `strict_cpu_overrun` / `tol_cpu_overrun` mapped to `combined_strict_cpu_overrun` / `combined_tolerance_cpu_overrun`; child-only figures preserved in `raw_result`.
  3. Single execution (`1×`) per `run_measured()` call via thread-local `_SubprocessMeteredEnvelope` capture; outer `RUSAGE_CHILDREN` shell is discarded on subprocess calls so zero double-counting occurs.
  4. Exact `float64 ms = int_ns / 1_000_000.0` with zero intermediate rounding.
  5. `M1` backed 100% by A02 `evaluate_suite_full_population` / `FullPopulationLedger` (3rd tuple saved to sidecar; fail-closed on `all_conserved != True` or `any_estimated_cpu != False`); `M4` performs zero adapter `kill/killpg/waitpid`; `M8` keeps `enforce_output_cap=False`.
  6. Historical Stage-1 R2 negative control (`5/10`) and initial A02 load block (`exit 2`, missing `ExternalEpisodeMeter`) are preserved without re-running R2.

---

## 4. Independent Outer OS Ground-Truth Observer & Precision Tolerance Formulas (Track 2)

To eliminate circular validation (never using algebraic reformulations of A02 outputs as ground truth), every Track 2 trial runs inside a **two-level isolated OS observer** (`run_in_isolated_os_observer`):
1. **`outer_obs` process** (forked strictly OUTSIDE A02): enables `PR_SET_CHILD_SUBREAPER` (`prctl(36, 1)`) on itself and forks a brand-new `a02_host` process per trial.
2. **`a02_host` process** (unmodified A02 runtime; fresh `RUSAGE_CHILDREN == 0`):
   - Snapshots `clk0_ns = CLOCK_PROCESS_CPUTIME_ID`, `ru_ch0 = RUSAGE_CHILDREN` (`== 0`), and `wall0_ns = CLOCK_MONOTONIC` immediately before the single A02 call, and `clk1_ns`, `ru_ch1`, `wall1_ns` immediately after A02 returns.
   - Yields independent kernel truth strictly scoped to the A02 call window:
     - `indep_host_reaped_children_cpu_ns = (ru_ch1 - ru_ch0)` (independent kernel reference for A02 `measured_cpu_ns` child-tree total).
     - `indep_host_self_cpu_ns = clk1_ns - clk0_ns` (independent kernel reference for A02 `parent_monitor_cpu_ns` in subprocess mode, or `measured_cpu_ns` in in-process mode).
     - `indep_window_combined_cpu_ns = indep_host_self_cpu_ns + indep_host_reaped_children_cpu_ns`.
     - `indep_window_wall_ns = wall1_ns - wall0_ns`.
3. **Independent Orphan & Escaped-CPU Detection in `outer_obs`**:
   - Reaps `a02_host` via `os.wait4(host_pid, 0)` (recording `outer_host_wrapper_overhead_ns = outer_wait4_host_total_ns - indep_window_combined_cpu_ns`).
   - Waits `25 ms` (within the `450 ms` descendant self-destruct safety ceiling) and inspects BOTH `/proc/<pid>/stat` for every probe-recorded PID AND `_read_direct_children(outer_obs)` for any process reparented to `outer_obs` due to A02 cleanup failure.
   - Records any escaped live/reparented PIDs **BEFORE** executing fallback `SIGKILL + wait4` cleanup (`observer_fallback_cleanup_used = True`, `escaped_orphan_cpu_ns` recorded separately). Fallback cleanup NEVER counts as A02 cleanup success.

### Pre-Registered Kernel Resolution & Agreement Tolerances
Based on Linux `struct timeval` microsecond `rusage` representation, `CONFIG_HZ=250` user/system split accounting, and WSL2 `kernel_timing_calibration_wsl2.json`:
1. **Exact Integer Conservation (`0 ns` tolerance)**:
   - `measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns`
   - `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns`
   - `cpu_is_estimated is False`
2. **Child-Tree OS Agreement**: `|A02_measured_cpu_ms - (indep_child_ms + escaped_orphan_cpu_ms)| <= max(0.30 ms, 0.05 * (indep_child_ms + escaped_orphan_cpu_ms))`.
3. **Parent-Monitor OS Agreement**: `A02_pmon_ms <= indep_self_ms + 0.25 ms` AND `indep_self_ms - A02_pmon_ms <= 1.20 ms` (accounting for fresh host wrapper syscalls/JSON overhead outside A02's internal bracket).
4. **Wall-Clock OS Agreement**: `|A02_wall_ms - indep_wall_ms| <= 1.20 ms`.
5. **Zero Orphan Leak**: `observer_fallback_cleanup_used is False` AND `escaped_reparented_pids == []` AND `escaped_live_watched_pids == []`.

---

## 5. Track 2 Locked Test Matrix & Strict `PASS / FAIL / BLOCKED` Criteria (`S1–S4`)

Epistemological scoping: `HC1` & `HC2` are confirmed IC01 v1.0 specification conflicts; `HC3` & `HC4` are **unpresupposed empirical hypotheses**. All spawned descendants in `S3` enforce an internal `<= 450 ms` monotonic self-destruct ceiling to guarantee zero host leaks.

| Probe | Target | Locked Non-Blind Synthetic Matrix (Repeats `N`) | Role Tag | Pre-Registered Strict `PASS` Criteria |
| :---: | :---: | :--- | :--- | :--- |
| **`S1`** | **`HC1`** | **S1a**: `PURE_SPIN` at `(CPU 5ms, Wall 15/25/45ms)` (`N=2` each); `HALF_SLEEP_8MS_SPIN` at `(5ms, 25ms)` (`N=2`).<br>**S1b**: `SHORT_BURN_3MS` normal at `(12ms, 28ms)` (`N=2`); `SLEEP_10MS + BURN_3MS` at `(12ms, 28ms)` (normal, `N=2`) vs `(12ms, 8ms)` (wall-kill, `N=2`).<br>**S1c**: CPU watchdog staircase `PURE_SPIN` at `(CPU 4/12/20ms, Wall 60ms)` (`N=2` each). *(Reuses Track-1 M3/M5 sleeps; no duplicate sleep runs.)* | S1a/S1c & wallkill: `DIAGNOSTIC`<br>S1b normal `(12,28)`: `PRODUCTION_BUDGET` | 1) 100% trials match independent OS CPU & wall truth + zero orphans.<br>2) All spin/half-spin/staircase trials trigger `WATCHDOG_CPU_LIMIT`; wall-kill trial triggers `WATCHDOG_WALL_LIMIT` with child CPU `< 3.0 ms`; normal trials return `NORMAL`.<br>3) CPU staircase strictly monotonic with step gains `mean(12)-mean(4) >= 5.0 ms` and `mean(20)-mean(12) >= 5.0 ms`. |
| **`S2`** | **`HC2`** | **Reused (0 reruns)**: A02 historical CSV `SLEEP_STALL` (`20ms CPU, 6ms Wall`, 5 trials) + Track-1 `M5 ep6_kill_sleep15` (`5ms, 15ms`) + Track-1 `M3 sleep_25` (`5ms, 25ms`).<br>**New complementary points**: `SLEEP_STALL` at `(20ms, 10ms)` (`N=2`) and `(20ms, 40ms)` (`N=2`); `SLEEP_12MS_NORMAL` at `(20ms, 44ms)` (`N=2`). | `10/40ms` kill: `DIAGNOSTIC`<br>`12ms` normal `(20,44)`: `PRODUCTION_BUDGET` | 1) 100% new trials match independent OS child, parent-monitor, and wall truth + zero orphans.<br>2) Killed sleeps have child `wait4` CPU `< 2.5 ms` and `termination_reason == WATCHDOG_WALL_LIMIT`.<br>3) Full reused + new decomposition (`direct_child`, `parent_monitor`, `combined`, `wall`) preserved without linear extrapolation from `6 ms`. |
| **`S3`** | **`HC3`** | **S3a**: Normal-exit multi-gen (`2` sequential 4ms grandchildren + `1` 3ms great-grandchild = `~11ms` desc CPU) under `(20ms, 80ms)` (`N=2`).<br>**S3b**: `4` sequential short-lived `2ms` grandchildren (`~8ms` cumulative CPU, each `<2.5ms`) under tight `(4ms, 40ms)` and `(5ms, 40ms)` (`N=2` each).<br>**S3c_1**: Single-fork `setsid()` spinning grandchild under `(4ms, 20ms)` (`N=2`).<br>**S3c_2**: Double-fork `setsid()` daemon escape (`g1` exits immediately, `gg1` spins) under `(4ms, 20ms)` (`N=2`). | S3a & S3b(5ms): `DIAGNOSTIC`<br>S3b(4ms), S3c_1, S3c_2: `PRODUCTION_BUDGET` | **Strict all-4 check (no preset pass)**:<br>1) S3a returns `NORMAL`, captures `>= 9.5 ms` child-tree CPU matching OS truth, zero double-count, zero orphans.<br>2) S3b final `wait4` captures full CPU matching OS truth with `strict/tolerance` CPU overruns flagged + zero orphans.<br>3) **S3b live watchdog** triggers `WATCHDOG_CPU_LIMIT` on cumulative exited short-lived descendants (if missed -> explicit `S3 FAIL` + `PRODUCTION_DEFECT`!).<br>4) S3c_1 & S3c_2 leave **zero escaped orphans** (`observer_fallback_cleanup_used == False`) and capture `>= 3.0 ms` real descendant CPU matching OS truth. |
| **`S4`** | **`HC4`** | **S4a**: Record-level exact `int ns` conservation & dual-overrun formula verification across 100% of `S1–S4` raw records + quantification of child-only vs combined overrun divergences.<br>**S4b**: Tight formal budget physical floor: fast `"57\n"` episode at `(2ms, 8ms)` and `(4ms, 12ms)` under BOTH `IN_PROCESS` and `SUBPROCESS_ISOLATED` (`N=2` each).<br>**S4c**: `evaluate_suite_full_population` + `aggregate_records` (`learn_calib_cpu_ms = 64.8`) on 6-episode non-blind suite (incl. `B7`, wrong, abstain, exception) in BOTH `IN_PROCESS` and `SUBPROCESS_ISOLATED` (`N=1` each). | S4b & S4c: `PRODUCTION_BUDGET` | **Strict all-3 check (no preset pass)**:<br>1) `0` integer-ns conservation failures and `0` dual-overrun formula mismatches across all records.<br>2) `conservation_check["all_conserved"] == True` and `B7` 100% included in both `IN_PROCESS` and `SUBPROCESS_ISOLATED`.<br>3) `amortized_cpu_ms_per_episode` in `SUBPROCESS_ISOLATED` does NOT omit `parent_monitor_cpu_ns` (if omitted by `> 0.10 ms/ep` -> explicit `S4 FAIL` + `PRODUCTION_DEFECT`!). |

---

## 6. Mandatory Output Taxonomy & Causal Verification

Final deliverables in **Commit 2 (`A03_IC01B_RESULT_SHA`)** MUST output:
1. **Three Separate Status Keys** (NEVER merged into a single overall `PASS`):
   - `ORIGINAL_M1_M10`: `PASS | FAIL | BLOCKED` (`k/10` breakdown)
   - `SUPPLEMENT_S1_S4`: `PASS | FAIL | BLOCKED` (`S1–S4` breakdown)
   - `RESOURCE_CONTROL`: `PASS | FAIL | PARTIAL | NOT_EVALUATED_BLIND` (evaluated strictly against unchanged `2/4/8/12/20 ms`, `0.20 ms` CPU tol, `0.50 ms` wall tol, `384 MiB`, `64 B` on `PRODUCTION_BUDGET` rows with zero exemptions!)
2. **Five-Class Attribution Enum** (multi-label permitted, with exact file/line/metric citations):
   `VALIDATOR_SEMANTIC_CONFLICT`, `ADAPTER_DEFECT`, `PRODUCTION_DEFECT`, `PLATFORM_LIMIT`, `UNRESOLVED`.
3. **Post-Execution Immutability Proof**:
   - `git diff 55dd9adbd71fe36fa02d444ad22b7577d60adb0c -- <4 frozen Stage-1 files> == 0 bytes`
   - `git diff <PREREG_COMMIT> -- rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT.md == 0 bytes`
   - `git diff --name-only ce279d2560811275d3dceede29020d95a53fccff` 100% under `rounds/gen21-r3/validation/`.
