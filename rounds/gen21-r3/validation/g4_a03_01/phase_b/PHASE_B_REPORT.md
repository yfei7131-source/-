# PROJECT Ω — G4-A03-01 / Phase B Independent Verification Report (A03)

> [!CAUTION]
> **G4 REMAINS `FAIL`.** Final gate closure belongs solely to **GPT** and the User.
> `G1–G3 = PARTIAL`, `Ω-LPM-R2 = NOT FROZEN`, `H01 = HOLD`, `RESOURCE_CONTROL (blind) = NOT_EVALUATED_BLIND`.
> No blind suite (`blind_suite_r3.py`, `analyze_r3_results.py`) was accessed or de-blinded. Candidate `v2` protocol diff carries zero official gate authority.

---

## 1. Executive Summary & Separated 5-Dimension Verdicts

A03 completed the three-stage independent verification of A02's `R1a` (`e7d4491`) and `R1b` (`bec65b8`) candidates against locked `BASE` (`b08cccc`) under the frozen Phase A experimental design (`eb83233`), after first fixing and sealing the Phase B-00 version-mapping adapter and live-worker OS observer (`PHASE_B_ADAPTER_COMMIT = dee3a007ae834a9fb16d6f65668d37d94a054e4b`, **0 bytes modified** prior to or during timed execution).

| Verification Dimension | BASE (`b08cccc`) | R1a (`e7d4491`) | R1b (`bec65b8`) | Independent Verdict |
|---|---|---|---|---|
| **1. `OS_ACCOUNTING`** | Runtime live cgroup/PID clock accurate (`0.0 μs` med diff); Ledger `18/37` + `SUPP-01..03` FAIL | Runtime accurate (`0.0 μs` med); `v1.1` `CWD-025` `4/4` FIXED; RT-P01 `34/37` (`3` FAIL) + `SUPP-01..03` FAIL | Identical to `R1a` (`34/37` + `SUPP-01..03` FAIL); `261/261` exact ns conserved, `0` residual cgroups | **`PARTIAL`** (Runtime OS fidelity strong; RT-P01 ledger integrity **NOT closed**) |
| **2. `LIVE_CONTROL`** (Trigger at `headroom=0.0`) | `B2_1` `0/12` trig ≤ `+0.20 ms`; `B3_1` `1/6` trig ≤ `+0.50 ms` wall; `B2_2` `1/8` `ESCAPED_DESCENDANT_PROC` | `B2_1` `0/12` trig ≤ `+0.20 ms`; `B3_1` `4/6` trig ≤ `+0.50 ms` wall; `B2_2` `8/8` killed | `B2_1` **`11/12`** trig ≤ `+0.20 ms` (**1 outlier `4.918 ms` at `polls=1`**); `B3_1` **`6/6`** trig ≤ `+0.50 ms` wall; `SUPP-04` (`100 μs` clamp) & `B_SUPP_DELAYED_BURST` (`trig 6.659 ms`) FAIL | **`PARTIAL`** (`R1b` clearly better than `BASE`/`R1a`, but delayed-burst & `100 μs` floor defects remain) |
| **3. `FINAL_RESOURCE_CONTROL`** (Post-kill vs `+0.20 ms` CPU / `+0.50 ms` wall) | `B2_1` `0/12` (worst `+4.018 ms`); `B2_2` `0/8` (worst `+6.220 ms`); `B3_1` `0/6` wall (worst `+3.742 ms`) | `B2_1` `0/12` (worst `+4.346 ms`); `B2_2` `0/8` (worst `+5.005 ms`); `B3_1` `0/6` wall (worst `+3.396 ms`) | `B2_1` **`0/12`** (med `+1.35–1.50 ms`, worst **`+4.378 ms`**); `B2_2` **`0/8`** (worst **`+5.428 ms`**); `B3_1` **`0/6`** wall (`+1.571..+2.380 ms`) | **`FAIL`** (All 3 arms fail end-to-end containment; `1.18–1.90 ms` post-SIGKILL teardown structurally exceeds `0.20 / 0.50 ms` tol) |
| **4. `PRODUCTION_BUDGET`** (Warm `28/arm` fixed denom `B1_1`; Cold `6/arm` `B1_2`) | Warm **`23/28`** (`5` overruns at `2 ms`, worst `+2.579 ms`); Cold `3/6` (worst `+2.211 ms`) | Warm **`24/28`** (`4` overruns at `2 ms`, worst `+3.056 ms`); Cold `4/6` (worst `+0.528 ms`) | Warm **`28/28`** (`0` overruns, `0` false kills, `burn1ms` max `+0.171 ms`, `mon_cpu -77%`); Cold **`5/6`** (`1` kill at `2 ms`: `+1.423 ms`) | **`PASS_WARM_28_ONLY_FOR_R1b` / `FAIL_COLD_2MS`** (`BASE`/`R1a` fail warm; `R1b` passes warm `28/28` but still fails cold `2 ms`) |
| **5. `FULL_LIFECYCLE_COST`** (`B1_2` cold + `B3_3` mixed 6-ep) | Cold lifecycle `10.25 ms` med (`13.87 ms` max) + `108.2 ms` imports; `B3_3` amort `16.28 ms/ep` | Cold lifecycle `8.11 ms` med (`12.34 ms` max) + `77.3 ms` imports; `B3_3` amort `16.45 ms/ep` | Cold lifecycle `9.29 ms` med (`11.53 ms` max) + `105.2 ms` imports; `B3_3` amort `15.69 ms/ep` (`~8.5×` episode median) | **`MEASURED_HIGH_OVERHEAD_LEDGER_INCOMPLETE`** |

---

## 2. Phase B-00: Adapter Remediation, Cryptographic Provenance & Live-Worker OS Observer

### 2.1 Locked Inputs & Per-Arm Cryptographic Provenance Verification

Frozen Phase A files (`eb83233`) were **not modified** (`PHASE_A_SHA256SUMS`: 6/6 OK). All Phase B-00 adapter code was committed in **`dee3a007ae834a9fb16d6f65668d37d94a054e4b`** before any timed run and verified unchanged (`PHASE_B_ADAPTER_SHA256SUMS`: 6/6 OK) immediately before Phase B-02.

| Arm | Locked Commit | Loaded `v1.1` Module (Rel Path / Git Blob / SHA256) | Loaded `RT-P01` Module (Rel Path / Git Blob / SHA256) | `_compute_poll_timeout_s` |
|---|---|---|---|---|
| **BASE** | `b08cccc315ffdb3f4d157460739ddc38012b980a` | `rounds/gen21-r3/metering/src/resource_meter_r3.py`<br>`blob ddd229156d7f...`<br>`sha256 769624ed000b...` | `rounds/gen21-r3/metering/rt_p01/src/persistent_worker_runtime.py`<br>`blob ddd751c020e0...`<br>`sha256 2c099319d9c6...` | `False` |
| **R1a** | `e7d449116a2aaea987db4247e4f00a4f0220bba4` | `rounds/gen21-r3/metering/g4_r1/v1_1_candidate/resource_meter_r3.py`<br>`blob 6a2639b52590...`<br>`sha256 2dabe6ed1d33...` | `rounds/gen21-r3/metering/g4_r1/rt_p01_candidate/persistent_worker_runtime.py`<br>`blob 3780a4b31566...`<br>`sha256 4d423b53fef2...` | `False` |
| **R1b** | `bec65b8b79b445bbbd04109f073ab7a986960478` | `rounds/gen21-r3/metering/g4_r1/v1_1_candidate/resource_meter_r3.py`<br>`blob 6a2639b52590...`<br>`sha256 2dabe6ed1d33...` | `rounds/gen21-r3/metering/g4_r1/rt_p01_candidate/persistent_worker_runtime.py`<br>`blob 9976797cc26e...`<br>`sha256 c56111f62045...` | `True` |

- **Isolation & Distinctness Verified**: `all_three_arms_verified = True`, `rt_p01_three_way_distinct = True` (3 distinct Git Blobs & SHA256s), `base_vs_r1a_v1_1_distinct = True`, `r1a_vs_r1b_v1_1_equal = True`, `suspicious_dependencies = []`.
- **Execution Environment & Boundary Controls**: `Ubuntu 24.04.5 LTS`, `Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`, Python `3.11.2`, NumPy `2.1.3`, outer harness in `/sys/fs/cgroup/non-systemd`, unauthorized worker invocation refused with `rc = 3`, exclusive `fcntl.flock(LOCK_EX | LOCK_NB)` on `/tmp/omega_v3_shared/heavy_bench.lock` acquired and cleanly released (`HOLDER=IDLE`).

### 2.2 Independent Live-Worker OS Observer Verification

Phase B-00 resolved the `RUSAGE_CHILDREN == 0` blind spot on still-alive persistent workers using three independent OS channels (`phase_b/data/phase_b00_live_observer_sanity.json`, `phase_b/data/phase_b_independent_stats.json`):
1. **Per-episode live worker (`same_live_worker = True`)**: Across **100%** of live-reused episodes (`BASE: 34/34`, `R1a: 35/35`, `R1b: 39/39`), `RUSAGE_CHILDREN` delta was **`0 ns`** (confirming unreaped children are invisible to `RUSAGE_CHILDREN`), while our independent POSIX `libc.clock_getcpuclockid(worker.pid)` + `clock_gettime_ns()` (1-ns kernel clock) AND independent read-only open of `cpu.stat` matched A02's `measured_cpu_ns` to **`0.0 μs` median** (`max 21–35 μs` on `cpu.stat`, `0.23–0.57 μs` median / `21.1–35.3 μs` max on live PID clock).
2. **Block-level post-`close()` reconciliation & observer-overhead separation**: After `runtime.close()` reaps all workers, independent `RUSAGE_CHILDREN` + `CLOCK_PROCESS_CPUTIME_ID` captures 100% of kernel CPU. Separating A03's own between-episode JSONL/CSV/`fsync` observer loop (`B1_1`: `37.80–53.55 ms` across 28 fsyncs = `~1.35–1.91 ms/ep`) from the runtime leaves A02 accounting for **`83.8%–91.8%`** on single-episode isolated cold subprocesses (`B1_2`, gap `1.0–3.1 ms` = independent observer + wrapper) and **`86.2%–91.2%`** on heavy compute blocks (`B2_1`, `B2_2`).

---

## 3. Phase B-01: Independent Differential Correctness (Non-Timed)

### 3.1 Frozen 37-Check Differential (`BASE` → `R1a` → `R1b`)

Source evidence: `phase_b/data/phase_b01_37checks_raw.jsonl`, `phase_b/data/phase_b01_37checks.csv`, `phase_b/data/phase_b01_correctness_summary.json`.

- **`BASE`**: **`18/37` PASS**, `19/37` FAIL.
- **`R1a`**: **`34/37` PASS**, `3/37` FAIL — **`16 FIXED`**, **`0 NEW_REGRESSION`**, **`3 STILL_FAILING`**, `18 UNCHANGED_PASS`.
- **`R1b`**: **`34/37` PASS**, `3/37` FAIL — identical to `R1a` (`0` diff).

**16 `FIXED` checks (in both `R1a` and `R1b`)**:
- `v1.1` `CWD-025` (4/4 `FIXED`): `cwd025_direct_agg_broken_conservation`, `cwd025_direct_agg_bool_as_int`, `cwd025_direct_agg_negative_int`, `cwd025_direct_agg_cpu_is_estimated`.
- `RT-P01` aggregation & lifecycle type/conservation/dedup (12/15 `FIXED`): `rt_agg_neg_learn`, `rt_agg_bool_learn`, `rt_agg_nan_learn`, `rt_agg_inf_learn`, `rt_ledger_init_invalid_learn`, `rt_lc_bool_as_int`, `rt_lc_negative_int`, `rt_lc_float_value`, `rt_lc_str_coercion`, `rt_lc_internal_sum_conservation`, `rt_attributed_spawn_cannot_exceed_lifecycle_spawn`, `rt_ledger_rejects_duplicate_episode_id`.

**3 `STILL_FAILING` checks (in both `R1a` and `R1b`)**:
1. `rt_hardkill_zero_fill_rusage` — **`STILL_FAILING`**: Hard-kill path still silently zero-fills `0` instead of rejecting or flagging missing `rusage`.
2. `rt_cold_and_warm_both_true` — **`STILL_FAILING`**: Mutually exclusive flags `is_cold_start=True` and `worker_reused=True` are silently accepted without raising `ValueError`.
3. `rt_unretired_worker_not_vacuously_conserved` — **`STILL_FAILING`**: A ledger with `worker_spawns_count=1, worker_retires_count=0` (unretired live worker) still passes conservation vacuously and reports `all_conserved=True`.

> **Methodological Transparency Note**: In Phase A's synthetic fixture `_make_valid_lifecycle_dict()`, `"events": []` accompanied non-zero `spawn_ns = 3_500_000`. Because `R1a` validates `sum(events) == spawn_ns` whenever `"events"` is present, Phase B-01 aligned positive conservation fixtures with matching spawn+retire events (`3_500_000` / `900_000` / `lifetime_ep_sum_ns=2_200_000`) and omitted `"events"` on negative type-check fixtures so each of the 37 checks tests its exact intended invariant without spurious fixture mismatch.

### 3.2 Five GPT Supplemental Counterexamples (Strictly Outside the 37-Check Denominator)

Source evidence: `phase_b/data/phase_b01_gpt_supp5_raw.jsonl`, `phase_b/data/phase_b01_gpt_supp5.csv`.

| ID | Supplemental Counterexample | BASE | R1a | R1b | Classification & Empirical Evidence |
|---|---|---|---|---|---|
| **SUPP-01** | Lifecycle ledger contains `CLEAN_RETIRE` for `w_orphan` with **no matching spawn event** | FAIL (`SILENT_RETURN`) | FAIL (`SILENT_RETURN`) | FAIL (`SILENT_RETURN`) | **`STILL_FAILING`** — `R1a`/`R1b` check duplicate spawns and duplicate retires separately, never verifying `seen_retire_workers <= seen_spawn_workers`. |
| **SUPP-02** | Worker `lifetime_ep_sum_ns = 1,000,000 ns`, but submitted records sum to only **`1 ns`** (99.9999% episodes omitted) | FAIL (`SILENT_RETURN`) | FAIL (`SILENT_RETURN`) | FAIL (`SILENT_RETURN`) | **`STILL_FAILING`** — `R1a`/`R1b` only reject `rec_sum > retired_ep_sum_by_worker[wid]` (over-accounting), never `<` (episode omission/under-accounting). |
| **SUPP-03** | Incomplete lifecycle ledger falsely labeled as full-lifecycle statistics | FAIL (`none=True, omit=True, unret=True`) | FAIL (`none=False, omit=True, unret=True`) | FAIL (`none=False, omit=True, unret=True`) | **`STILL_FAILING`** — `R1a`/`R1b` fixed `runtime_lifecycle=None`, **but** still stamp omitted-episode and unretired-worker dicts as `lifecycle_cost_status="MEASURED"`, `full_lifecycle_amortization_valid=True`, `FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES`. |
| **SUPP-04** | `R1b` with `rem_cpu = 50 μs` and `rem_wall = 50 μs`: does `_compute_poll_timeout_s()` still wait `100 μs`? | `N/A` | `N/A` | FAIL (`100.0 μs` / `100.0 μs`) | **`STILL_FAILING`** — Both `worker_idle=True` and `worker_idle=False` clamp to `poll_sleep_fine_s = 100.0 μs` (`2×` remaining budget). |
| **SUPP-05** | Same-environment 3-arm control of `test_metering_r3_unit.py::test_02` (failed in A02's `r1a_v11_unit_regression.log`) | FAIL (`L120`, `comb=5.505 ms`, `child=3.272 ms`) | FAIL (`L120`, `comb=5.244 ms`, `child=3.248 ms`) | FAIL (`L120`, `comb=4.996 ms`, `child=2.959 ms`) | **`VALIDATOR_SEMANTIC_CONFLICT`** (**NOT `NEW_REGRESSION`**) — Identical failure across all 3 arms at `L120: assert r_kill.strict_cpu_overrun is True` while `combined_strict_cpu_overrun=True` & `WATCHDOG_CPU_LIMIT` (= historical `CWD-018`). |

---

## 4. Phase B-02: Single Exclusive-Lock Timed Verification (`252` Frozen + `9` Supplemental)

Execution receipt: `phase_b/data/phase_b02_master.json`, `phase_b/logs/phase_b02_timed.log`, `phase_b/data/phase_b_independent_stats.json`.
- **Actual Executed Counts**: `252 / 252` frozen planned episodes (`84/arm`: `B1_1=28, B1_2=6, B1_3=10, B2_1=12, B2_2=8, B3_1=6, B3_2=8, B3_3=6`) + `9 / 9` separately tracked `B_SUPP_DELAYED_BURST` (`3/arm`, excluded from `252` and `28` denominators) = **`261` total episodes**, `0` unexecuted, `0` retries, `36.81 s` total wall time, `0` residual worker cgroups.

### 4.1 Block-by-Block 3-Arm Comparison (`min / median / p95 / max` & Worst-Case Preserved)

| Block (`n/arm`) | Arm | CPU ≤ `+0.20 ms` | Wall ≤ `+0.50 ms` | Combined CPU med / max (ms) | Monitor CPU med / max (ms) | Wall med / max (ms) | Polls med / max | Worst CPU Excess (ms) | Worst Wall Excess (ms) | Termination Reasons |
|---|---|---|---|---|---|---|---|---|---|---|
| **B1_1** Warm Prod (`28`, fixed denom) | BASE | **23/28** | 28/28 | 1.052 / 4.579 | 0.275 / 1.345 | 1.480 / 5.869 | N/A | **+2.579** (`zero_c2_1`) | -2.131 | `NORMAL:24, CPU_LIM:4` |
| | R1a | **24/28** | 28/28 | 1.795 / 5.056 | 0.365 / 1.443 | 2.017 / 5.588 | N/A | **+3.056** (`burn1ms_c2_1`) | -2.412 | `NORMAL:25, CPU_LIM:3` |
| | **R1b** | **28/28** | **28/28** | **1.071 / 2.171** | **0.285 / 0.578** | **1.366 / 2.506** | 1.0 / 5.0 | **+0.171** (`burn1ms_c2`) | -5.494 | **`NORMAL:28`** |
| **B1_2** Cold Start (`6`, `2 & 4 ms`) | BASE | 3/6 | 6/6 | 2.381 / 4.211 | 0.699 / 1.264 | 2.870 / 5.136 | N/A | **+2.211** (`cold_c2_0`) | -2.864 | `NORMAL:4, CPU_LIM:2` |
| | R1a | 4/6 | 6/6 | 2.259 / 2.528 | 0.502 / 0.784 | 2.581 / 2.852 | N/A | **+0.528** (`cold_c2_1`) | -5.148 | `NORMAL:6` |
| | R1b | **5/6** | 6/6 | 2.090 / 3.423 | 0.632 / 1.124 | 2.512 / 4.360 | N/A | **+1.423** (`cold_c2_2`) | -3.640 | `NORMAL:5, CPU_LIM:1` |
| **B1_3** `2 ms` Ladder (`10`) | BASE | 10/10 | 10/10 | 1.300 / 2.180 | 0.307 / 0.604 | 1.810 / 2.690 | N/A | +0.180 | -5.310 | `NORMAL:10` |
| | R1a | **7/10** | 10/10 | 1.692 / 4.530 | 0.402 / 1.152 | 2.122 / 5.441 | N/A | **+2.530** | -2.559 | `NORMAL:9, CPU_LIM:1` |
| | R1b | 10/10 | 10/10 | 1.076 / 1.962 | 0.229 / 0.544 | 1.260 / 2.389 | 1.0 / 3.0 | -0.038 | -5.611 | `NORMAL:10` |
| **B2_1** Spin Tail (`12`, `2/4/8/20 ms`) | BASE | **0/12** | 12/12 | 8.860 / 22.694 | 1.469 / 1.719 | 9.689 / 26.105 | N/A | **+4.018** (`c2_2`) | -33.895 | `CPU_LIM:12` |
| | R1a | **0/12** | 12/12 | 9.064 / 23.385 | 1.537 / 1.943 | 10.315 / 26.186 | N/A | **+4.346** (`c2_1`) | -33.814 | `CPU_LIM:12` |
| | R1b | **0/12** | 12/12 | 7.779 / 21.556 | 0.888 / 1.370 | 8.729 / 24.109 | 8.5 / 11.0 | **+4.378** (`c2_0`, `polls=1`) | -35.891 | `CPU_LIM:12` |
| **B2_2** Adversarial (`8`, `4 ms`) | BASE | **0/8** | 8/8 | 6.338 / 10.220 | 1.003 / 1.539 | 7.531 / 11.047 | N/A | **+6.220** (`escaped_1`) | -8.953 | `CPU_LIM:7, ESCAPED:1` |
| | R1a | **0/8** | 8/8 | 6.836 / 9.005 | 1.216 / 1.923 | 8.193 / 10.775 | N/A | **+5.005** (`escaped_1`) | -9.225 | `CPU_LIM:8` |
| | R1b | **0/8** | 8/8 | 5.933 / 9.428 | 1.138 / 2.714 | 6.946 / 11.539 | 6.5 / 7.0 | **+5.428** (`seq_short_0`) | -12.190 | `CPU_LIM:8` |
| **B3_1** Sleep-Kill (`6`, `10/25/40 ms` wall) | BASE | 6/6 | **0/6** | 3.582 / 4.870 | 1.561 / 2.584 | 27.600 / 42.642 | N/A | -0.130 | **+3.742** (`w10_0`) | `WALL_LIM:6` |
| | R1a | 6/6 | **0/6** | 4.025 / 4.405 | 1.891 / 2.485 | 27.123 / 43.143 | N/A | -0.734 | **+3.396** (`w10_0`) | `WALL_LIM:6` |
| | R1b | 6/6 | **0/6** | 3.205 / 3.863 | 1.510 / 1.725 | 26.658 / 42.380 | 5.0 / 9.0 | -1.643 | **+2.380** (`w40_1`) | `WALL_LIM:6` |
| **B3_2** State Audit (`8`) | ALL 3 | 8/8 | 8/8 | 1.809–2.435 med | 0.432–0.477 med | 2.042–2.711 med | R1b: 1–2 | < 0 | < 0 | `6/6` dirty recycled, `2/2` canary clean |
| **B3_3** Lifecycle Ledger (`6`) | ALL 3 | 5/6* | 6/6 | 1.843–2.401 med | 0.378–0.456 med | 2.206–2.856 med | R1b: 1.5–6 | +1.436..+2.539* | < 0 | `NORMAL:4, EXC:1, CPU_LIM:1` |
| **B_SUPP_DELAYED_BURST** (`3`, *outside 252*) | BASE | **0/3** | 3/3 | 6.286 / 6.605 | 1.447 / 1.451 | 14.720 / 14.867 | N/A | **+2.605** | -15.133 | `CPU_LIM:3` |
| | R1a | **0/3** | 3/3 | 7.698 / 11.103 | 1.686 / 1.872 | 15.540 / 18.942 | N/A | **+7.103** | -11.058 | `CPU_LIM:3` |
| | R1b | **0/3** | 3/3 | 6.714 / 7.904 | 1.251 / 1.456 | 15.198 / 16.102 | 5.0 / 9.0 | **+3.904** (`trial 0`, `trig 6.659 ms`) | -13.898 | `CPU_LIM:3` |

*\*Note: `B3_3` includes 1 intentional spin-kill episode (`4 ms` budget) to verify kill-path lifecycle accounting.*

### 4.2 Isolating `R1a vs BASE` (Correctness Fix) vs `R1b vs R1a` (Adaptive Polling Optimization)

1. **`R1a vs BASE` (Correctness-only patch)**:
   - **Correctness**: Fixed `16/19` frozen checks (`18/37 -> 34/37`, `0` regressions), including all 4 `v1.1` `CWD-025` bypasses.
   - **Timing**: No improvement in resource control — `R1a` showed slightly higher monitor CPU (`B1_1` med `0.365` vs `0.275 ms`, `B3_1` `1.891` vs `1.561 ms`) and still failed `4/28` warm production episodes at `2 ms` (all 3 `burn1ms_c2` episodes killed at `4.67–5.06 ms`), `3/10` on `B1_3`, and `0/12` on `B2_1`.
2. **`R1b vs R1a` (Adaptive sleep-kill / polling optimization)**:
   - **Real, verified improvements**:
     - Warm production `28/28` (`100%`, up from `R1a 24/28`, `BASE 23/28`): `burn1ms` at `2 ms` dropped from `4.784/5.056 ms` (`WATCHDOG_CPU_LIMIT`) to **`2.132/2.171 ms` (`NORMAL`, `monitor_cpu` `-77%`: `1.343 -> 0.314 ms`)**.
     - `B3_1` sleep-kill (`c5_w25`): monitor CPU dropped `-29%` (`2.361 -> 1.673 ms`), combined CPU dropped `-23%` (`4.192 -> 3.221 ms`), and trigger wall precision reached **`6/6`** within `+0.50 ms` (`+0.149..+0.376 ms`).
     - `B2_1` spin-kill trigger precision jumped from **`0/12`** (`BASE`, `R1a`) to **`11/12`** within `+0.20 ms` (`+0.018..+0.175 ms`), cutting median `B2_1` final excess at `4/8/20 ms` from `+2.40–3.09 ms` down to `+1.35–1.50 ms`.
   - **Real, preserved failure modes & counterexamples**:
     - **Worst-case `B2_1` outlier**: `R1b_b21_tail_spin_c2_w60_0` triggered at **`4.9179 ms` (`polls = 1`)** and finished at **`6.3775 ms` (`+4.3775 ms`)** — worse than `BASE` (`+4.018 ms`) and `R1a` (`+4.346 ms`).
     - **Cold `2 ms` overrun**: `R1b_cold_c2_2` still triggered `WATCHDOG_CPU_LIMIT` at `3.4228 ms` (`+1.4228 ms`).
     - **End-to-end post-kill tail wall (`0/12` `B2_1`, `0/8` `B2_2`, `0/6` `B3_1`)**: Even with accurate triggering, post-SIGKILL cgroup drain + `wait4` reaping (`termination_latency_ms = 1.18–1.90 ms`, up to `6.30 ms` on `B2_2 s3b_seq_shortlived`) structurally breaches `+0.20 ms` CPU and `+0.50 ms` wall tolerances at `headroom=0.0`.
     - **Delayed-burst late trigger (`B_SUPP_DELAYED_BURST`)**: `R1b` trial 0 triggered at `6.6586 ms` (`polls = 5`, final **`7.9041 ms` = `+3.9041 ms`**) and trial 2 at `4.7762 ms` (final `6.7145 ms` = `+2.7145 ms`), worse than `BASE`'s `+2.009..+2.605 ms`!

### 4.3 Full Lifecycle Cost Decomposition (`B1_2` & `B3_3`)

- **Cold-start single episode (`B1_2`, `6/arm`)**:
  - `runtime_init` CPU: `BASE 4.27 ms` / `R1a 3.00 ms` / `R1b 3.18 ms` median (`wall ~20 ms`).
  - `worker_spawn` CPU: `BASE 4.63 ms` / `R1a 3.91 ms` / `R1b 4.52 ms` median.
  - `worker_teardown` CPU: `BASE 1.78 ms` / `R1a 1.34 ms` / `R1b 1.47 ms` median.
  - **Total runtime lifecycle CPU (excl. episode)**: `BASE 10.25 ms` (max `13.87`) / `R1a 8.11 ms` (max `12.34`) / `R1b 9.29 ms` (max `11.53`).
  - **Outer Python process imports (measured independently before runtime init)**: `numpy` `44.2–62.2 ms` CPU + runtime module `33.1–45.9 ms` CPU (`~77–108 ms` total one-time cold import).
- **Mixed 6-episode block (`B3_3`, `3 cold + 3 warm`)**:
  - Full amortized CPU (`combined + lifecycle + learn_calib` over 6 episodes): `BASE 16.2845 ms/ep`, `R1a 16.4504 ms/ep`, `R1b 15.6862 ms/ep` (`max_abs_lifetime_cg_vs_wait4_diff_ns = 35.3–47.4 μs`, `all_conserved = True`).

---

## 5. Per-Defect Adjudication Matrix

| Defect ID | Status After Phase B | Summary Evidence |
|---|---|---|
| **CWD-025** | **`FIXED` in `v1.1` candidate; `STILL_FAILING` in `RT-P01` ledger** | `4/4` `v1.1` direct-aggregation counterexamples fixed (`R1a`/`R1b`); `RT-P01` still fails `3/37` frozen checks + `SUPP-01`, `SUPP-02`, `SUPP-03`. |
| **CWD-014** | **`PARTIAL` (`R1b` warm `28/28` PASS; `R1b` cold `2 ms` & `R1a` `STILL_FAILING`)** | `R1b` eliminates warm `2 ms` false kills (`mon_cpu -77%`), but `R1b_cold_c2_2` still kills at `3.423 ms` (`+1.423 ms`) and `R1a` fails `4/28` warm. |
| **CWD-015** | **`STILL_FAILING`** | `0/12` `B2_1`, `0/8` `B2_2`, `0/3` `B_SUPP_DELAYED_BURST` within `+0.20 ms` across all 3 arms; worst `R1b` excesses `+4.378 ms` (`B2_1`), `+5.428 ms` (`B2_2`), `+3.904 ms` (`B_SUPP`). |
| **CWD-016** | **`PARTIAL` / `STILL_FAILING_FINAL_WALL`** | `R1b` cuts `B3_1` `c5_w25` monitor CPU `-29%` (`polls=3–9`) and hits `6/6` trigger wall ≤ `+0.50 ms`, but final wall is `0/6` (`+1.571..+2.380 ms`) and `SUPP-04` (`100 μs` clamp) fails. |
| **CWD-018** | **`VALIDATOR_SEMANTIC_CONFLICT`** | `SUPP-05` confirms `test_02:L120` fails identically in `BASE`, `R1a`, and `R1b` (`strict_cpu_overrun=False` while `combined_strict_cpu_overrun=True`); not a new regression. |
| **CWD-028** | **`PARTIAL` (Runtime verified; Ledger `STILL_FAILING`)** | `B3_2` dirty-state audit & recycle `6/6` + `2/2` canary clean in all 3 arms; cold lifecycle `8.1–10.2 ms` transparently measured; ledger still fails `SUPP-01..03` & unretired-worker conservation. |

---

## 6. Known Limitations & Unverified Boundaries

1. **WSL2 vs Native Linux**: All runs executed on `Linux 6.18.58.1-microsoft-standard-WSL2`. Post-`SIGKILL` teardown latency (`1.18–1.90 ms`) and occasional scheduler bursts (`R1b_b21_tail_spin_c2_w60_0`, `R1a_bsupp_2`) reflect WSL2 hypervisor/vCPU scheduling; native Linux tail bounds remain unverified (`PLATFORM_LIMIT`).
2. **C-Extension Hidden State**: `B3_2` verifies Python `os.environ`, FD leaks, and runtime exceptions (`6/6`), but opaque native C/C++ static/global state inside third-party C extensions remains outside Python-level state-audit observability.
3. **Energy / RAPL**: `energy_uj = null` on WSL2 (no host RAPL MSR exposure).
4. **Blind Gate**: Official blind evaluation (`blind_suite_r3.py`) was strictly untouched (`RESOURCE_CONTROL = NOT_EVALUATED_BLIND`).

---

## 7. Actionable Recommendations for Next Iteration (For GPT Gate Review)

1. **Keep `G4 = FAIL`** until both ledger integrity and containment semantics are resolved.
2. **Fix the 6 remaining deterministic correctness gaps in `rt_p01_candidate`** (`rt_hardkill_zero_fill_rusage`, `rt_cold_and_warm_both_true`, `rt_unretired_worker_not_vacuously_conserved`, `SUPP-01` spawn-retire matching, `SUPP-02` bidirectional `rec_sum == retired_ep_sum`, `SUPP-03` strict full-lifecycle labeling).
3. **Fix `R1b` polling edge cases**: cap poll timeout strictly by `min(rem_cpu_s, rem_wall_s)` (eliminating `SUPP-04`'s `100 μs` floor override when remaining budget `< 100 μs`), and bound idle-backoff sleep to prevent delayed-burst (`+3.90 ms`) & first-poll (`polls=1`, `+4.38 ms`) overshoots.
4. **GPT Protocol Decision Required on `CWD-015` / `CWD-016` & `CWD-018`**: Because post-SIGKILL teardown latency (`1.2–1.9 ms`) physically exceeds `+0.20 ms` CPU / `+0.50 ms` wall at `headroom=0.0` on WSL2, GPT must decide whether to (a) require kernel-enforced `cpu.max` / `RLIMIT_CPU` / non-zero watchdog headroom for hard final containment, or (b) formally separate `LIVE_CONTROL` trigger precision from `FINAL_RESOURCE_CONTROL` kernel teardown tail in an approved protocol revision, alongside resolving `CWD-018` (`test_02`/`test_04`/`test_05`) in the unit validator.
