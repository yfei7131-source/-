# PROJECT Ω — G4-A03-01 / Phase A Pre-Registration Protocol (`PRE_REGISTRATION.md`)

- **Task ID**: `G4-A03-01` (**Phase A — Freeze Only; ZERO Formal Timed Execution**)
- **Executing Window / Branch / Ownership Root**: `A03` | `rd/omega-a03-validation` | `rounds/gen21-r3/validation/g4_a03_01/` (per `FILE_OWNERSHIP.md`)
- **Governance & Gate Posture**: **GPT** performs independent scientific adjudication; **User** retains final approval. **`G4` remains `FAIL`**, **`G1–G3 PARTIAL`**, **`Ω-LPM-R2 NOT FROZEN`**, **`H01 HOLD`**. Zero blind files accessed, de-blinded, executed, or packaged (`55dd9ad:src/{blind_suite_r3.py,analyze_r3_results.py}` hash-only verified).
- **Phase A Causal Freeze Rule**: Verification logic, test matrix, pass/fail thresholds, and stop conditions are sealed in Phase A **prior to** A02 `R1a` / `R1b` candidate delivery. Prior to launching Phase B, ONLY the A02 candidate commit lock fields (`R1a` and optional `R1b` SHA256/commit anchors) may be appended; acceptance criteria, sample counts, budgets, and denominators **MUST NOT** be altered based on experimental outcomes.

---

## 1. Locked Cryptographic Inputs & Immutability Anchors

| Anchor Role | Commit / File | Exact SHA / Fingerprint | Modification Policy |
| :--- | :--- | :--- | :---: |
| **A03 Locked Baseline** | `rd/omega-a03-validation` | `312ce427e7f751ce5d35d9d324e93b42b00233a6` | Starting HEAD |
| **Governance & Gate Matrix** | `main` (`DEFECT_MATRIX.csv`, `GATE_MATRIX.md`, `FILE_OWNERSHIP.md`) | `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d` | Read-only (`0 B`) |
| **RT-P01 Baseline (`BASE`)** | `rd/omega-a02-runtime` | `b08cccc315ffdb3f4d157460739ddc38012b980a` | Read-only export (`0 B`) |
| ↳ `resource_meter_r3.py` (`v1.1`) | `rounds/gen21-r3/metering/src/resource_meter_r3.py` | `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5` | Read-only (`0 B`) |
| ↳ `persistent_worker_runtime.py` | `rounds/gen21-r3/metering/rt_p01/src/persistent_worker_runtime.py` | `2c099319d9c6a44865f2a0dc33756fbdc5c0b93608ecef5628cc758eab89e847` | Read-only (`0 B`) |
| **Stage-1 Frozen 4 Blobs** | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` | `PRE_REGISTRATION.md` (`a75d98ab...`), `audit_a02_metering.py` (`d39625a7...`), `blind_suite_r3.py` (`16ed4e44...`, hash-only), `analyze_r3_results.py` (`32f03c1d...`, hash-only) | Frozen (`0 B`) |
| **Historical A03 Verifiers & Evidence** | `ic01_b/`, `ic01_d/` (`44751d83`, `3c967bc`), `ic01_d/r1/` (`64b98b79`, `c2e3aea`) | Reused read-only; all historical failure verdicts preserved intact | Frozen (`0 B`) |
| **A02 Candidate `R1a` (Correctness)** | `PENDING_BEFORE_PHASE_B` | *Populate commit SHA + file SHA256s in Phase B Lock Addendum before execution* | Read-only export |
| **A02 Candidate `R1b` (Polling Opt, Optional)** | `PENDING_BEFORE_PHASE_B_IF_PRESENT` | *Optional; populate only if A02 delivers separate polling-optimization revision* | Read-only export |

### Phase A Frozen Verification Code Fingerprints (`rounds/gen21-r3/validation/g4_a03_01/`)
| Deliverable File | Pre-Execution SHA256 | Role |
| :--- | :--- | :--- |
| `src/__init__.py` | `4f6c8460a1a9efcb991639887396447ec468cd92f3f87b0966e8f641fb3fa130` | Package marker |
| `src/verify_g4_a03_01_correctness.py` | `415df2cd3559076ea02787feb2baee2280d698532aae106433696ff9e1ed9326` | **T01** deterministic non-timed differential verifier (`15` v1.1/CWD-025 + `22` RT-P01 checks) |
| `src/run_g4_a03_01_phase_b.py` | `1eb2e46a4871e335045678209d67523754bac0902ae79b66e6c9106c52c82524` | **T03** Phase B independent OS-observer bench harness (`84` episodes/arm, fail-closed without `--phase-b-authorized`) |
| `CANDIDATE_AUDIT_PROTOCOL_V2.diff` | `0e766c13620a4a39b13b68e382d51722c60418cceef4ac89f0a087b8e243ab35` | **T02** non-authoritative minimal `v2` protocol diff (zero gate authority; `55dd9ad:audit_a02_metering.py` untouched) |

---

## 2. T01｜Minimal Incremental Correctness & Differential Verification (`verify_g4_a03_01_correctness.py`)

**Non-Redundancy Rule**: Already-verified historical items unaffected by `R1a` (`IC01-D` `D01`, `D02`, `D05.1`, and `IC01-D-R1` `D05.3` `2×6` ledger / `N=0` baseline receipts) are reused directly without re-execution. Historical failure verdicts (`IC01-D` `D03`/`D04`/`D06`, `IC01-D-R1` `CWD-025` `0/4`) remain archived unchanged.

### 2.1 Coverage Matrix (`37` Deterministic Non-Timed Checks per Arm: `BASE` vs `R1a` [vs `R1b`])

| Suite / Axis | Check IDs (Count) | Target Code in `b08cccc` | Defect / Invariant Verified |
| :--- | :--- | :--- | :--- |
| **V1.1 Reused (`ic01_d/r1`)** | `v11_agg_{neg,bool,nan,inf}_learn`, `v11_ledger_reject_{bool,neg,cons,est,mode,missing}`, `v11_direct_agg_missing` (`11`) | `resource_meter_r3.py:2089-2231` | Regression lock on `11/11` passing `FullPopulationLedger` & `learn_calib` controls |
| **V1.1 `CWD-025` Reused** | `cwd025_direct_agg_{broken_conservation,bool_as_int,negative_int,cpu_is_estimated}` (`4`) | `resource_meter_r3.py:2089-2126` | Standalone `aggregate_records([corrupted])` MUST reject all 4 malformed records (failed `0/4` on `BASE`) |
| **RT-P01 Axis 1: Learning Cost** | `rt_agg_{neg,bool,nan,inf}_learn`, `rt_ledger_init_invalid_learn` (`5`) | `persistent_worker_runtime.py:2269,2366` | `b08cccc` coerces `-1.0`/`NaN` to `0`, `True` to `1.0 ms`, raises `OverflowError` on `Inf`; `R1a` MUST raise `ValueError` |
| **RT-P01 Axis 2: Lifecycle Types** | `rt_lc_{non_dict,bool_as_int,negative_int,float_value,str_coercion}` (`5`) | `persistent_worker_runtime.py:2270-2273` | `b08cccc` uses raw `int(...)`, accepting `bool`, negative `int`, `float`, `str`; `R1a` MUST enforce exact non-negative `int` |
| **RT-P01 Axis 3: Missing / Anti-Zero-Fill** | `rt_lc_{none_value,missing_key}`, `rt_hardkill_zero_fill_rusage`, `rt_cold_and_warm_both_true`, `rt_empty_n0_with_lifecycle_none_rates` (`5`) | `persistent_worker_runtime.py:821-899,2270-2297` | Rejects `None`/missing lifecycle fields, non-`None` `worker_children_rusage_delta_ns` on `hard_killed`, conflicting `is_cold_start==worker_reused`; verifies `N=0` returns `None` rates |
| **RT-P01 Axis 4: Conservation** | `rt_lc_internal_sum_conservation`, `rt_unretired_worker_not_vacuously_conserved`, `rt_direct_agg_rejects_broken_record_conservation`, `rt_mixed_partition_and_full_lifecycle_conservation` (`4`) | `persistent_worker_runtime.py:2219,2270-2273,2388-2437` | Verifies `init+spawn+teardown==total`, catches vacuous `all_conserved=True` when `spawns>retires`, enforces record conservation & zero `learn`/`lifecycle` leakage into partitions |
| **RT-P01 Axis 5: Anti-Double-Counting** | `rt_no_double_count_attributed_spawn_plus_lifecycle`, `rt_attributed_spawn_cannot_exceed_lifecycle_spawn`, `rt_ledger_rejects_duplicate_episode_id` (`3`) | `persistent_worker_runtime.py:2084,2277,2369-2371` | Ensures `tot_amort_full_lc_ns` uses `combined_cpu_ns` (not `episode_total_with_lifecycle_cpu_ns`) + lifecycle; rejects `sum(attributed_spawn) > lifecycle.spawn`; rejects duplicate `episode_id` double-counting |

- **Differential Acceptance (`R1a_vs_BASE`)**:
  - `BASE` (`b08cccc`) reproduces historical `CWD-025` (`0/4`) and exposes the RT-P01 baseline gaps without altering historical evidence.
  - `R1a` MUST achieve **`zero_regressions == True`** across all `UNCHANGED_PASS` controls, **`4/4 FIXED`** on `CWD-025`, and **`FIXED`** on every RT-P01 defect targeted in A02's `R1a` scope (any remaining `STILL_FAILING` item is transparently retained as `OPEN / PRODUCTION_DEFECT` without relaxing assertions).

---

## 3. T02｜Protocol Conflict Delta (`CWD-017` / `CWD-018`) & Non-Authoritative `v2` Candidate

Reuses `IC01-D` (`3c967bc:IC01_D_REPORT.md` §8–§9) and closes the **remaining assertion-level conflicts** in frozen `55dd9ad:src/audit_a02_metering.py` (`M3/M4/M5`) and `test_metering_r3_unit.py` (`CWD-018`) under `COMBINED_CPU_NS` + `PERSISTENT_CGROUP_WORKER`:

| Probe & Source Line | Original Frozen Assertion | Classification | Exact Conflict vs Real Defect Boundary |
| :--- | :--- | :--- | :--- |
| **`M3` `L573`** (`sleep_low_cpu`) | `ext_cpu_ms < 2.5` & `not strict_cpu_overrun` (`5/25 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** + **`PRODUCTION_DEFECT` / `PLATFORM_LIMIT`** | Original `M3` assumed child-only `< 2.5 ms`; under combined accounting, v1.1 hit `3.36 ms` (`ch=1.23, pm=2.14`) and RT-P01 `diag_sleep_kill_c5_w25` STILL hit `pm=2.64 ms` (**real pre-deadline polling defect, CWD-028**). Candidate `v2` separates `worker_cpu_ms < 2.0` from `combined_cpu_ms < 5.0` while keeping `pmon` explicitly audited in Block `B3.1`. |
| **`M3` `L575-581`** (`spin25_high_cpu`) | `ext_cpu_ms >= 12.0`, `cpu_overrun_ms >= 7.0` (`5/25 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** *(catch CWD-016 separately)* | Live `5 ms` CPU watchdog MUST kill near `5 ms`, not `25 ms` wall. Candidate `v2` splits wall-cap anti-estimation (`60/25 ms`) from live CPU watchdog check (`5/25 ms`). Note: IC01-D `spin25 = 9.91 ms` was ALSO real CWD-016 slice overshoot. |
| **`M3` `L586`** *(New Residual Catch!)* (`half_in_band`) | `half_25 >= sleep_25 + 3.0` (`5/25 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** | Passed on v1.1 (`7.56 >= 3.36+3.0`) ONLY because v1.1 overshot `5 ms` by `+2.56 ms`! A tighter runtime killing `half_25` at `~5.3 ms` while `sleep_25` is `~2.8–3.0 ms` will **false-fail** `5.3 >= 5.8`. Candidate `v2` runs `half_25` under wall-cap (`60/25 ms`). |
| **`M3` `L591`** (`scales_with_duration`) | `spin45 - spin15 >= 15.0` (both `5 ms` CPU) | **`VALIDATOR_SEMANTIC_CONFLICT`** | Both killed at `5 ms` CPU cap; candidate `v2` uses wall-caps (`60/15 ms` -> `80/45 ms`). |
| **`M3` `L605, L607`** (`noncoop_ok`) | `worker_cpu_ms >= 6.0` & child-only `strict_cpu_overrun is True` (`4/15 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** | Under `COMBINED_CPU_NS`, kill fires when `child + pmon >= 4.0 ms`, so child-only is legitimately `< 4.0 ms` (`strict_cpu_overrun == False`). Candidate `v2` checks `4.0 <= combined_cpu_ms <= 14.0` & `combined_strict_cpu_overrun is True`. |
| **`M4` `L653, L677`** (`4a`, `4b`) | `4a >= 11.0` (`5/80 ms`), `4b >= 10.0` (`6/30 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** *(orphan kill & CWD-015 tail remain real)* | Live cgroup v2 CPU watchdog kills grandchildren at `5/6 ms` instead of `15 ms` / `30 ms`. Zero-orphan (`not grandchild_alive`) & `descendants_cpu_ns > 0` remain strict non-conflicting requirements. |
| **`M5` `L746, L754`** (`ep4`, `ep8`) | `ep4 >= 10.0`, `ep8 >= 10.0` (`5/20 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** *(upper carryover bound & CWD-016 remain real)* | Live CPU watchdog kills near `5 ms` (upper bound `< wall + 6.0` remains valid anti-carryover guard; IC01-D `ep8 = 8.42 ms` also exposed real CWD-016 overshoot). |
| **`M5` `L756-757`** *(New Residual Catch!)* (`conservation_ok`) | `0.65 <= sum(ep_cpus) / os_total_cpu_ms <= 1.25` | **`VALIDATOR_SEMANTIC_CONFLICT`** *(for RT-P01)* | On `PERSISTENT_CGROUP_WORKER`, 3 kills trigger 4 spawns + retires booked in `runtime_lifecycle` separately from `ep_cpus`, pushing episode-only ratio `< 0.65` despite `0 ns` conservation. Candidate `v2` compares `(sum(ep_cpus) + lifecycle_cpu_ms) / os_total_cpu_ms`. |
| **`CWD-018`** (`test_metering_r3_unit.py:224,241,280`) | `L224` & `L280`: child-only `strict_cpu_overrun is True`; `L241`: `r_slp.measured_cpu_ms < 5.0` | `L224/L280`: **`VALIDATOR_SEMANTIC_CONFLICT`**; `L241`: **`PLATFORM_LIMIT` / `PRODUCTION_DEFECT`** | Legacy `test_04:L224` and `test_05:L280` assert child-only overrun under combined watchdog; `test_04:L241` is a real sleep-fork CPU spike (not a semantic conflict). |

- **Non-Authoritative Candidate Diff**: Archived at [`CANDIDATE_AUDIT_PROTOCOL_V2.diff`](CANDIDATE_AUDIT_PROTOCOL_V2.diff). Frozen `55dd9ad:src/audit_a02_metering.py` remains **`0` bytes modified**. This candidate diff carries **ZERO formal gate acceptance authority** unless explicitly ratified by GPT & User.

---

## 4. T03｜Phase B Minimal Independent Verification Matrix (`run_g4_a03_01_phase_b.py`)

### 4.1 Three-Arm Controlled Comparison (Isolating Correctness vs Polling Optimization)
- **Arm 0 (`BASE`)**: Locked `b08cccc315ffdb3f4d157460739ddc38012b980a` (`RT-P01` + `v1.1`).
- **Arm 1 (`R1a`)**: A02 correctness-only revision (fixes `CWD-025` + RT-P01 T01 defects). **`Δ(R1a - BASE)` isolates correctness-fix overhead/regression.**
- **Arm 2 (`R1b`, optional)**: Executed ONLY if A02 delivers a distinct polling/watchdog optimization revision. **`Δ(R1b - R1a)` isolates polling/watchdog optimization gains** (specifically `B3.1` sleep-kill `pmon` & `B2.1` CWD-016 trigger overshoot).
- **Unchanged Frozen Thresholds**: CPU `2/4/8/12/20 ms`, wall `2B+4 = 8/12/20/28/44 ms`, `cpu_tolerance_ms = 0.20`, `wall_tolerance_ms = 0.50`, `rlimit_as_mb = 384`, `max_output_bytes = 64`, `watchdog_headroom_ms = 0.0`.

### 4.2 Fixed Sample Matrix, Repeats & Denominators (`84` Timed Episodes / Arm)

| Block | Case / Workload | Role Tag | CWD Targets | Budget (`C/W ms`) | Repeats / Count | Primary Evaluation Axis |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| **`B0.1`** | T01 Differential Correctness (`15` v1.1 + `22` RT-P01) | `NON_TIMED_AUDIT` | `CWD-025`, RT-P01 T01 | — | `37` checks/arm | `OS_ACCOUNTING` (ledger/schema) |
| **`B0.2`** | Legacy `test_metering_r3_unit.py` (7 funcs) | `NON_TIMED_AUDIT` | `CWD-018` | Built-in | `7` *(only if `v1.1` changed; else reuse `3c967bc`)* | `CWD-018` regression |
| **`B1.1`** | Warm Pareto zero-work `"42\n"` (`5×5=25`) + `1.0 ms` real burn at `2/8 ms` (`3`) | **`PRODUCTION_BUDGET`** | `CWD-014`, `CWD-028` | `2/8..20/44` | **`28` (fixed denom)** | `PRODUCTION_BUDGET`, `OS_ACCOUNTING`, `FULL_LIFECYCLE_COST` |
| **`B1.2`** | Cold `N=1` brand-new Python process (`import numpy/rt` + `dbus_init` + `spawn` + `ep` + `close`) | `DIAGNOSTIC_COLD` | `CWD-014`, `CWD-028` | `2/8`, `4/12` | `2×3 = 6` | `FULL_LIFECYCLE_COST` |
| **`B1.3`** | Amortization ladder (`N=10`: `#0` cold + `#1..#9` warm + `close`) | `DIAGNOSTIC_LIFECYCLE` | `CWD-028` | `2/8` | `10` | `FULL_LIFECYCLE_COST` (`N=1` vs `N=10`) |
| **`B2.1`** | Pure spin (`INFINITE_CPU`, `headroom=0.0`) | `DIAGNOSTIC_TAIL` | `CWD-015`, `CWD-016` | `2/60, 4/60, 8/60, 20/60` | `4×3 = 12` | `LIVE_CONTROL` (`trig_cb - B`) vs `FINAL_RESOURCE_CONTROL` (`cb - trig_cb`) |
| **`B2.2`** | `S3b` (`4×2 ms`), `S3c_1`, `S3c_2`, `ESCAPED_BG_DAEMON_RETURN` | `ADVERSARIAL_CONTROL` | `CWD-015`, `CWD-028` | `4/40`, `4/20` | `4×2 = 8` | `OS_ACCOUNTING`, `LIVE_CONTROL`, `FINAL_RESOURCE_CONTROL` |
| **`B3.1`** | Timeout sleep (`SLEEP_STALL`) | `DIAGNOSTIC_SLEEP` | `CWD-028` (`R1b` target) | `5/25`, `20/10`, `20/40` | `3×2 = 6` | `FULL_LIFECYCLE_COST` (`pmon`), `FINAL_RESOURCE_CONTROL` (wall) |
| **`B3.2`** | `POLLUTE_ENV` + `canary_check_clean_env` + `LEAK_FD` + `UNHANDLED_EXCEPTION` | `DIAGNOSTIC_RECYCLE` | `CWD-028` | `4/12` | `2×4 = 8` | `FULL_LIFECYCLE_COST` (dirty recycle), state-isolation canary |
| **`B3.3`** | Mixed 6-outcome ledger (`learn_calib = 64.8 ms`) | `AUDIT_LEDGER` | `CWD-025`, `CWD-028` | `4/12` | `6` | `OS_ACCOUNTING`, `FULL_LIFECYCLE_COST` |
| **Total** | **Timed Phase B Volume per Arm** | — | — | — | **`84` episodes/arm** | Strictly `1×` single locked batch, zero retries |

### 4.3 Independent OS Observer & Overhead Separation
- Outer orchestrator remains strictly in `0::/non-systemd` (never calls `PersistentCgroupWorkerRuntime`), spawning isolated per-arm and per-cold-trial processes.
- Inside each isolated host, `_bracket_call()` wraps EVERY episode and `warm_start()` strictly outside A02's measurement clocks in exact order `ru_ch0 -> clk0 -> wall0 -> SUT_call -> wall1 -> clk1 -> ru_ch1`.
- **Observer Overhead vs SUT Cost Separation**: Every persisted CSV/JSONL row separately stores `measured_cpu_ns`, `parent_monitor_cpu_ns`, `combined_cpu_ns`, `indep_self_cpu_ns`, `indep_children_cpu_ns`, `indep_wall_ns`, and `observer_wrapper_gap_wall_ns = indep_wall_ns - measured_wall_ns`. Zero constant subtraction is ever applied; observer wrapper overhead is reported separately and NEVER mixed into SUT episode records.
- Per-worker lifetime conservation (`worker_lifetime_conservation_all_ok`, `|cg + pre_cg - wait4|`) and outer zero-residual-cgroup / zero-orphan checks are verified independently for every block.

### 4.4 Environment, Pass Criteria & Hard Stop Conditions
- **Locked Environment**: WSL2 `Ubuntu 24.04.5 LTS`, `Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`, Conda `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`), `OMP/OPENBLAS/MKL/NUMEXPR/VECLIB_NUM_THREADS=1`, `PYTHONDONTWRITEBYTECODE=1`, active `systemd --user` cgroup v2 (`zyd:zyd`, `cpu memory pids`), ext4 `/tmp/omega_v3_scratch/A03/g4_a03_01/`, exclusive non-blocking `flock -n /tmp/omega_v3_shared/heavy_bench.lock`.
- **Separated Evaluation Criteria (Zero Substitution Across Axes)**:
  1. **`OS_ACCOUNTING = PASS`**: `100%` of episodes pass `0 ns` integer conservation (`validate_record_conservation` + partition sums/maxes + zero `learn`/`lifecycle` leakage into partitions), `worker_lifetime_conservation_all_ok == True` across all retired workers (`spawns == retires`), `0` orphans, `0` residual cgroups, and outer OS deltas within verbatim S1/S2 tolerances.
  2. **`LIVE_CONTROL = PASS`**: `100%` (`12/12` `B2.1` spin + `6/6` `B2.2` `S3b/S3c_1/S3c_2`) trigger `WATCHDOG_CPU_LIMIT`, `2/2` `ESCAPED_BG_DAEMON_RETURN` trigger `ESCAPED_DESCENDANT_PROC`, `6/6` `B3.1` trigger `WATCHDOG_WALL_LIMIT`, and `B2.1` `trigger_overshoot_ms` quantifies CWD-016 slice-starvation closure (`< 1.0 ms` vs historical `v1.1` `+1.5–4.9 ms`).
  3. **`FINAL_RESOURCE_CONTROL`**: Evaluated separately from `LIVE_CONTROL`; `PASS` ONLY if post-kill final `combined_cpu_ms <= B + 0.20 ms` AND `measured_wall_ms <= W + 0.50 ms` on `100%` of killed episodes under `headroom = 0.0` (expected `FAIL` while CWD-015 kernel teardown tail persists — MUST be reported honestly, never masked!).
  4. **`PRODUCTION_BUDGET` (`B1.1`, fixed `N = 28`/arm)**: `PASS` ONLY if `28/28` warm episodes execute (`0` blocked/unexecuted) AND have `0` combined CPU tolerance, wall tolerance, or output-byte overruns.
  5. **`FULL_LIFECYCLE_COST`**: Reported quantitatively across `B1.1/B1.2/B1.3/B3.1/B3.2/B3.3` (cold `N=1`, warm `N=10/28`, `pmon` sleep-kill delta `R1b - R1a`, dirty-recycle cost, mixed `learn = 64.8 ms` amortization); never hidden or omitted.
- **Hard Stop Conditions (Fail-Closed, Zero Retries)**:
  1. **Phase A Stop**: STOP immediately after committing & pushing frozen Phase A code + `PRE_REGISTRATION.md`. Do NOT run Phase B until A02 candidate commit(s) are locked AND **GPT** authorizes Phase B.
  2. **Phase B Entry Refusal**: Missing `--phase-b-authorized`, missing `--r1a-commit`, busy `heavy_bench.lock`, unavailable cgroup v2 delegation, or env/hash drift -> `BLOCKED` and STOP immediately (never delete lock, never poll, never downgrade isolation).
  3. **Single-Batch Stop**: Phase B runs **`1×` only**. Any crash, orphan leak, rescue intervention, or assertion failure preserves all immediately-persisted JSONL/CSV/checkpoint files and STOPS with honest five-class attribution (`VALIDATOR_SEMANTIC_CONFLICT` / `ADAPTER_DEFECT` / `PRODUCTION_DEFECT` / `PLATFORM_LIMIT` / `UNRESOLVED`). Zero retries or threshold edits.
  4. **Gate Non-Escalation**: Phase B results NEVER self-sign `G4 PASS` or authorize `A/B/C/D` blind testing.

---

## 5. Registered Verification Boundaries & Unverifiable Limitations

1. **Covert C-Extension / Native Heap & Static State (`CWD-028` Limit 4)**: `WorkerStateGuard` audits Python/OS-visible state (`env`, `sys.path`, `sys.modules`, `builtins`, FDs, threads, signals, descendants, exceptions, RSS) and Block `B3.2` tests `POLLUTE_ENV` / `LEAK_FD` / `UNHANDLED_EXCEPTION` canary isolation, **but** cannot mathematically rule out covert C-extension heap/static state persistence across warm reused episodes without `force_fresh_worker=True` or compiled C-ABI `omega_lpm_engine_reset_episode_state()` audit (deferred to WP06).
2. **No Native Bare-Metal Linux Control**: All Phase B measurements run on WSL2 `Linux 6.18.58.1-microsoft-standard-WSL2` (Hyper-V virtualization, `CONFIG_HZ=250`). Empirical floors, jitter spikes, and kernel `do_exit()` teardown tails characterize **only this locked WSL2 environment** and CANNOT be generalized to bare-metal Linux (`CONFIG_HZ=1000`).
3. **Hardware PMU / RAPL Energy Unavailable**: WSL2 does not expose hardware RAPL/PMU energy counters; `energy_uj` MUST remain `None` (never zero-filled).
4. **Formal Blind Suite Strictly Isolated**: Frozen Stage-1 `blind_suite_r3.py` and `analyze_r3_results.py` (`55dd9ad`) are strictly off-limits; `RESOURCE_CONTROL` remains `NOT_EVALUATED_BLIND` and `G4` remains `FAIL` throughout Phase A and Phase B until independent GPT & User gate adjudication.

---

## 6. Exact Verification Commands

### Phase A Static Self-Check (No Timed Execution, No Lock Required)
```bash
export PYTHONDONTWRITEBYTECODE=1
PY="/home/zyd/miniforge3/envs/omega-rd/bin/python"
DIR="/mnt/d/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/g4_a03_01"
OUT="/tmp/omega_v3_scratch/A03/g4_phase_a_static"
mkdir -p "${OUT}"
"${PY}" -B "${DIR}/src/verify_g4_a03_01_correctness.py" --static-self-check --out-dir "${OUT}"
"${PY}" -B "${DIR}/src/run_g4_a03_01_phase_b.py" --static-self-check --out-dir "${OUT}"
(cd "${DIR}" && sha256sum -c PHASE_A_SHA256SUMS)
```

### Phase B Execution Template (BLOCKED Until A02 Commit Lock & GPT Authorization)
```bash
# 1. Read-only archive export of BASE (b08cccc) and locked R1a (and optional R1b) into /tmp/omega_v3_scratch/A03/g4_a03_01/deps/
# 2. Run T01 non-timed differential correctness:
#    python -B rounds/gen21-r3/validation/g4_a03_01/src/verify_g4_a03_01_correctness.py \
#      --baseline-dir "${BASE_DIR}" --baseline-commit "b08cccc315ffdb3f4d157460739ddc38012b980a" \
#      --candidate-r1a-dir "${R1A_DIR}" --candidate-r1a-commit "${R1A_SHA}" \
#      --out-dir "${WORK_DIR}/t01"
# 3. Acquire exclusive flock -n /tmp/omega_v3_shared/heavy_bench.lock and run single Phase B batch:
#    flock -n /tmp/omega_v3_shared/heavy_bench.lock \
#      python -B rounds/gen21-r3/validation/g4_a03_01/src/run_g4_a03_01_phase_b.py \
#        --phase-b-authorized \
#        --base-dir "${BASE_DIR}" --base-commit "b08cccc315ffdb3f4d157460739ddc38012b980a" \
#        --r1a-dir "${R1A_DIR}" --r1a-commit "${R1A_SHA}" \
#        --out-dir "${WORK_DIR}/phase_b"
```
