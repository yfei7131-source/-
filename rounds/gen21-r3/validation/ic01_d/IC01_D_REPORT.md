# PROJECT Ω / Ω-H V3.0｜Gen-21-R3-IC01-D Independent Verification & Physical Performance Boundary Report

- **Task ID**: `Gen-21-R3-IC01-D`
- **Window / Role**: `A03` (Independent Verification & Blind Falsification)
- **Branch**: `agy/v3-a03-validation`
- **A03 Starting HEAD**: `e7c5d849f6d77ed5b4d90d97c5b0bce599556757`
- **A03 Pre-Registration Commit (`D_PREREG_COMMIT`)**: `44751d838d2f309f46a77d04d3dc598447a9bac2` (**0 bytes modified post-freeze**)
- **Target A02 Commit Under Test**: `3af4d9027465843081bcf205e14ac95c87e32b86` (`omega_metering_r3_v1.1`, `resource_meter_r3.py` SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5`, `34/34` `SHA256SUMS` verified in read-only `git archive`)
- **Historical A02 Comparison (Read-Only Records Only, Never Rerun)**: `eb5bf8b16d286205b0780a2752bdd71b647ca364`
- **Stage-1 Immutable 4-Blob Anchor (`55dd9adbd71fe36fa02d444ad22b7577d60adb0c`)**: `0` bytes modified (`blind_suite_r3.py` & `analyze_r3_results.py` hash-only verified; never read, executed, or packaged)
- **Historical `ic01_b/` Directory & A06 Shared Locks (`5ee825a8`, `7994c577`)**: `0` bytes modified (historical locks preserved untouched; IC01-D uses local `PRE_REGISTRATION_IC01_D.md` and `DEPENDENCY_LOCK.json`; no mainline integration claimed)
- **Governance & Gate Posture**: User retains final R&D/product decisions; **GPT** performs independent scientific acceptance and gate adjudication; **A03 never self-signs scientific gate `PASS`**. Formal `A/B/C/D` blind testing is **NOT authorized**. Inherited **`G1–G3 PARTIAL`**, **`G4 FAIL`**, **`Ω-LPM-R2 NOT FROZEN`**, **`H01 HOLD`** remain strictly unchanged. Historical maturity reference: **`Ω 25%`**, **`Ω-H 5%`**, overall **`15%`** (historical estimate, not an acceptance percentage).

---

## 1. Mandatory Independent Status Matrix (Zero Substitution)

| Status Key | Verdict | Exact Quantitative Basis & Scope |
| :--- | :---: | :--- |
| **`ORIGINAL_M1_M10`** | **`FAIL` (`BLOCKED`, `7/10`)** | Frozen `55dd9ad:audit_a02_metering.py` (`exit_code=1`): `M1, M2, M6, M7, M8, M9, M10` PASS; `M3, M4, M5` FAIL. Original Stage-2 `METERING_AUDIT_PASS` does **NOT** hold. |
| **`D01`** | **`PASS`** | Single Smoke `12/12` PASS (`exit_code=0`); Track 1 `63/63` raw v1.1 records pass exact 0-ns conservation and `COMBINED_CPU_NS` trigger separation. Minor doc-vs-code string drift noted (`METERING_INTERFACE.md:222` vs `resource_meter_r3.py:1302`). |
| **`D02`** | **`PASS`** | **`87/87`** logged D03/D04 trials pass exact verbatim S1/S2 independent OS truth tolerances (`os_ok=True`): `62/62` subprocess trials have `pmon_gap = 0.084–0.194 ms` (`<= 1.20 ms`), `wall_diff = 0.084–0.191 ms` (`<= 1.20 ms`), `child_diff <= 0.004 ms`; `25/25` `IN_PROCESS` trials have `wall_diff = 0.066–0.314 ms` (`<= 0.50 ms`). Smoke dedicated host confirmed `outer_observer_outside_host_cgroup=True`, `rusage_children_delta_during_init_ns=0`, `zero_orphans=True`. *(Pre-flush JSONL loss of auxiliary fields disclosed under `ADAPTER_DEFECT`.)* |
| **`D03`** | **`PARTIAL`** | `10/10` trials executed (`OS_ACCOUNTING=PASS 10/10`; `LIVE_CONTROL=PASS 8/8` CPU kills including `S3b` and double-fork `setsid()` `S3c_2`; **`FINAL_RESOURCE_CONTROL=FAIL 9/10`** combined CPU tol overruns). |
| **`D04`** | **`FAIL`** | `77/77` trials executed (`OS_ACCOUNTING=PASS 77/77`). **`PRODUCTION_BUDGET=FAIL` (`45/50` zero overruns)**: `5/5` warm `2 ms` subprocess trials overran `2.20 ms` tol (`2.236–2.750 ms`); `3/3` cold `2 ms` overran (`3.135–3.166 ms`); `15/15` pure-spin tail trials overran combined tol (including `5/6` `2/4 ms` single-core 4 ms quantum spikes to `6.717–6.916 ms`); `6/6` sleep kills overran wall tol (`+1.25 to +1.50 ms`). |
| **`D05`** | **`PARTIAL` (`BLOCKED_AT_D05_3`)** | `D05.1=PASS` (`all_offline_audits_consistent=True` on A02 50 directed + old/new 87 CSVs); `D05.2=5/7 PASS / 2/7 FAIL` (`test_04` L241 & `test_05` L280); **`D05.3=BLOCKED (0 executed)`** due to A03 `ADAPTER_DEFECT` at `run_ic01_d_suite.py:684` (omitted `--out-dir` for `--d05-3-worker`, `rc=2`). No retry or patch performed per freeze rule. |
| **`D06`** | **`FAIL` (`BLOCKED`, `7/10`)** | Identical to `ORIGINAL_M1_M10` (`exit_code=1`). `M3/M4/M5` mixed `VALIDATOR_SEMANTIC_CONFLICT` + real `PRODUCTION_DEFECT` / `PLATFORM_LIMIT` (`M3 sleep25 = 3.364 ms > 2.5 ms`; `M3 spin25 = 9.910 ms`; `M5 ep8 = 8.417 ms`). |
| **`OS_ACCOUNTING`** | **`PASS`** | `87/87` D03/D04 trials `os_ok=True`; Smoke dedicated host `0.000 ms` child diff, `0.1335 ms` pmon gap, `0.1344 ms` wall diff. Both R1's observer artifact (`1.68–8.15 ms`) and A02's v1.0 unmetered setup/teardown boundary gap (`0.40–0.51 ms/ep`) are independently confirmed **CLOSED**. |
| **`LIVE_CONTROL`** | **`PASS` *(with 4 ms quantum caveat)*** | C01 cgroup v2 `cpu.stat` + `cgroup.kill` independently confirmed **CLOSED** R1's live-watchdog blind spots on `S3b` (`4×2 ms` exited grandchildren: `5.31–6.94 ms` vs R1 `10.44–17.20 ms`) and `S3c_2` (double-fork `setsid()`: `5.19–5.29 ms WATCHDOG_CPU_LIMIT` vs R1 `21.12–21.25 ms WATCHDOG_WALL_LIMIT`). However, on pure-spin workloads under `pin_same_cpu=True` (WSL2 6.18), `5/6` `D04.3` `2/4 ms` trials and `5/14` Track 1/Smoke CPU kills exhibited `+1.5 to +4.9 ms` scheduling-slice observation overshoot. |
| **`FINAL_RESOURCE_CONTROL`** | **`FAIL`** | Under `watchdog_headroom_ms = 0.0`, final post-kill `combined_cpu_ms` exceeded `budget + 0.20 ms` in **`9/10` D03 trials** (`8/8` CPU kills + `1/2` `S3a` normal completion at `20.401 ms`), **`15/15` D04.3 pure-spin trials**, **`13/13` Track 1 CPU kills**, and **`1/1` Smoke CPU kill**; wall kills exceeded `wall_budget + 0.50 ms` in **`6/6` D04.4 sleep trials** (`+1.25 to +1.50 ms`). |
| **`PRODUCTION_BUDGET`** | **`FAIL` (`45/50`)** | Fixed pre-registered warm production denominator `N = 50` (`50/50` effectively measured, `0` unexecuted/blocked). `IN_PROCESS`: `25/25` PASS (`0.001–0.003 ms`). `SUBPROCESS_ISOLATED`: `20/25` PASS; **`5/5` (`100%`) of `d04_warm_subproc_c2_w8` overran `2.20 ms` combined tolerance** (`min=2.236`, `med=2.610`, `max=2.750 ms`). Zero wall or output overruns in D04.1. |
| **`PERFORMANCE_BOUNDARY`** | **`EMPIRICAL_BOUNDARY_OBSERVED`** | Under locked WSL2 6.18 + fork-per-episode + cgroup v2 + NumPy-loaded Python 3.11.2, near-zero-work warm `SUBPROCESS_ISOLATED` combined CPU floor is **`2.177–4.370 ms`** (`2 ms` budget `100%` overrun across `5/5` warm and `3/3` cold trials; `4 ms` budget `55–68%` consumed on zero work with two `4.063 / 4.370 ms` jitter spikes in `20 ms` warm trials). Strictly scoped to this locked implementation/platform; does **not** prove universal WSL2 or native Linux physical infeasibility. |
| **`RESOURCE_CONTROL`** | **`NOT_EVALUATED_BLIND`** | Formal `A/B/C/D` blind suite not executed. Inherited `G1–G3 PARTIAL`, `G4 FAIL`, `Ω-LPM-R2 NOT FROZEN`, `H01 HOLD` remain strictly unchanged. |

---

## 2. Environment, Lock Receipt & Execution Integrity Audit

- **Verified Runtime Environment (`ic01_d_execution_receipt.json`)**:
  - OS / Kernel: `Ubuntu 24.04.5 LTS` on WSL2 (`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`), `Intel(R) Core(TM) 5 210H` (`12` logical CPUs).
  - Conda `omega-rd`: `Python 3.11.2`, `NumPy 2.1.3` (exact match with baseline; zero drift).
  - Thread & Bytecode Controls: `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `VECLIB_MAXIMUM_THREADS=1`, `PYTHONDONTWRITEBYTECODE=1`.
  - Cgroup v2 & User Systemd: Unified `/sys/fs/cgroup`, `systemd 255.4`, `user@1000.service` owned by `zyd:zyd` with `cpu memory pids` in `cgroup.subtree_control`, `XDG_RUNTIME_DIR=/run/user/1000`, `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus`.
- **Single-Execution & Exclusive Lock Receipt**:
  - `D_PREREG_COMMIT` (`44751d838d2f309f46a77d04d3dc598447a9bac2`) sealed all 9 pre-registration & script files (`PREREG_SHA256SUMS` 100% verified) prior to any timed run.
  - **Smoke (`run_ic01_d_smoke.py`)**: executed **`1×`** (`2026-12-04T15:13:19Z`–`15:13:20Z`, `exit_code=0`, `12/12` checks PASS).
  - **Exclusive Heavy Lock**: `flock -n /tmp/omega_v3_shared/heavy_bench.lock` acquired `2026-12-04T15:13:20Z` on ext4 `/tmp/omega_v3_scratch/A03/ic01_d/work`, held across `1×` Track 1 (`15:13:20Z`–`15:13:21Z`, `exit_code=1`) and `1×` D02–D05 batch (`15:13:21Z`–`15:13:27Z`, `exit_code=1`), and cleanly released `2026-12-04T15:13:27Z` (`HOLDER=IDLE`).
- **Disclosed In-Batch Failure (`ADAPTER_DEFECT`, Zero Retries / Zero Patching)**:
  - After executing and logging all **87/87** timed trials (`D03` 10 + `D04.1` 50 + `D04.2` 6 + `D04.3` 15 + `D04.4` 6), **D05.1**, and **D05.2** (`7/7` individual unit tests logged to `ic01_d_d05_unit_tests_per_func.log`), `run_ic01_d_suite.py:684` spawned `--d05-3-worker` without `--out-dir` (marked `required=True` at `run_ic01_d_suite.py:706`), raising `RuntimeError` (`rc=2`) at line `911` **before** `D05.3` ran and **before** `ic01_d_trials.csv`, `ic01_d_episodes_raw.jsonl`, and `ic01_d_suite_summary.json` were flushed to disk.
  - Per the strict causal-freeze & zero-retry rule, A03 did **NOT** edit `run_ic01_d_suite.py` and did **NOT** re-run any timed experiment or `D05.3`. Instead, A03 preserved the verbatim stdout log (`ic01_d_suite.log`), performed pure offline parsing into `ic01_d_trials_parsed_from_log.csv` & `ic01_d_recomputed_tables.json`, performed pure offline D05.1 recomputation into `ic01_d_d05_1_offline_recomputation.json`, and transparently flagged every unprinted pre-flush field as unavailable (zero fabrication).

---

## 3. D01｜v1.1 Lossless Adapter, Smoke Verification & Schema Fidelity (`PASS`)

- **Single Smoke (`ic01_d_smoke.json`, `12/12 PASS`, `exit_code=0`)**:
  - Verified `interface_version == "omega_metering_r3_v1.1"` (`resource_meter_r3.py` SHA256 `769624ed...`).
  - Verified `SYSTEMD_USER_DBUS_ZERO_FORK` cgroup v2 delegation (`rusage_children_delta_during_init_ns = 0`), `outer_observer_outside_host_cgroup = True`, `final_reparented_orphans = []`, `final_residual_ep_cgroups = []`, `final_rescue_used = False`.
  - Verified exact 0-ns conservation on both `IN_PROCESS` (`ic01d_inproc_000001`: `measured=5142 = self(5142) + desc(0)`, `direct=0`, `pmon=0`) and `SUBPROCESS_ISOLATED` (`ic01d_smoke_host_001`: `measured=1,732,000`, `pmon=2,411,915`, `combined=4,143,915`; `ic01d_subproc_000003`: `measured=3,582,000`, `pmon=1,470,057`, `combined=5,052,057`).
  - Verified combined-trigger vs legacy-child separation on `ic01d_noncoop_000004` (`4/40 ms` CPU kill):
    - `trigger_observed_child_cpu_ns = 3,173,900` == `last_observed_watchdog_cpu_ns = 3,173,900` (legacy child-only field)
    - `trigger_observed_parent_cpu_ns = 966,957`
    - `trigger_observed_combined_cpu_ns = 4,140,857` (`== 3,173,900 + 966,957`, exact 0-ns sum)
    - `measured_cpu_ns = 3,488,000` (`strict_cpu_overrun = False`), `combined_cpu_ns = 4,817,473` (`combined_strict_cpu_overrun = True`, `combined_tolerance_cpu_overrun = True`).
  - Verified Track 1 adapter sidecar (`ic01_d_track1_sidecar.json`): `63/63` raw v1.1 records preserved losslessly with `0` conservation errors and total adapter projection overhead `6.4001 ms` across 63 records (`~0.102 ms/rec`), strictly outside A02's measurement bracket.
- **Minor Doc-vs-Code Discrepancy Identified (Non-Blocking)**:
  - `rounds/gen21-r3/metering/METERING_INTERFACE.md:222` documents `IN_PROCESS` `live_control_basis` as `"IN_PROCESS_SELF_CPU_NS"`, whereas actual `resource_meter_r3.py:1302` emits `"IN_PROCESS_EXTERNAL_CLOCK"`. Logged as minor documentation drift; all 63+4 runtime records are internally consistent.

---

## 4. D02｜Independent Dedicated-Host OS Boundary & One-Time Init Amortization (`PASS`)

### 4.1 Independent OS Boundary Alignment (`87/87` `os_ok=True`)
Using `ic01_d_os_observer.py`'s dedicated host architecture (pre-imported NumPy & `resource_meter_r3`, pre-initialized `SubprocessIsolatedRunner`, outer observer strictly outside delegated cgroup scope, exact bracket `ru_ch0 -> clk0 -> wall0 -> A02_call -> wall1 -> clk1 -> ru_ch1`, serialization & cleanup strictly post-bracket with zero constant subtraction):

| Subgroup | Mode | Trials | `os_ok` | `|A02_ch - indep_ch|` max | `pmon_gap` (`indep_self - A02_pmon`) | `|A02_w - indep_w|` | Historical R1 (`eb5bf8b1`) Comparison |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Smoke Dedicated Host** | `SUBPROC` | `1` | `1/1` | `0.000 ms` | `0.134 ms` | `0.134 ms` | R1 S1/S2: `pmon_gap 1.68–8.15 ms` (`0/40` PASS) |
| **D03 (`S3a–S3c_2`)** | `SUBPROC` | `10` | `10/10` | `0.004 ms` | `0.090–0.159 ms` | `0.091–0.160 ms` | R1 S3: `pmon_gap ~1.68–2.50 ms` |
| **D04.1 Warm `IN_PROCESS`** | `IN_PROC` | `25` | `25/25` | `0.000 ms` | `0.000 ms` | `0.066–0.314 ms` | Within `<= 0.50 ms` verbatim S1/S2 tol |
| **D04.1 Warm `SUBPROCESS`** | `SUBPROC` | `25` | `25/25` | `0.001 ms` | `0.084–0.171 ms` | `0.084–0.174 ms` | **Closed** (within `<= 1.20 ms` verbatim tol) |
| **D04.2 Cold `SUBPROCESS`** | `SUBPROC` | `6` | `6/6` | `0.000 ms` | `0.118–0.169 ms` | `0.119–0.168 ms` | **Closed** (within `<= 1.20 ms` verbatim tol) |
| **D04.3 Tail Spin** | `SUBPROC` | `15` | `15/15` | `0.002 ms` | `0.090–0.194 ms` | `0.089–0.191 ms` | **Closed** (within `<= 1.20 ms` verbatim tol) |
| **D04.4 Sleep Control** | `SUBPROC` | `6` | `6/6` | `0.001 ms` | `0.105–0.157 ms` | `0.104–0.157 ms` | **Closed** (within `<= 1.20 ms` verbatim tol) |
| **Total Timed Suite** | **All** | **`87`** | **`87/87`** | **`0.004 ms`** | **`0.084–0.194 ms`** | **`0.066–0.314 ms`** | **`100%` within verbatim R1 S1/S2 tolerances** |

**Key D02 Verification Result**: Across all `62` subprocess trials in D03/D04 plus `1` Smoke dedicated-host trial, the residual `pmon_gap` (`indep_self_ms - A02_pmon_ms`) fell from R1's `1.68–8.15 ms` down to **`0.084–0.194 ms`** (consistent with Python call-frame entry/exit + `MeteredEpisodeRecord` construction around A02's outer clocks). Both A03 R1's fresh-fork observer boundary artifact AND A02 v1.0's `~0.40–0.51 ms/ep` unmetered setup/teardown boundary gap are **independently confirmed CLOSED**.

### 4.2 Dedicated-Host One-Time Initialization Cost & Batch Amortization Sensitivity
From `ic01_d_smoke.json` (`dedicated_host_sample.init_meta`, fresh NumPy-loaded dedicated host `pid=629`, `VmRSS = 37.34 MiB`, `VmSize = 229.82 MiB`, `affinity = 0..11`, `loadavg = 0.749`):
- `import numpy`: **`177.2379 ms`** wall / **`88.5659 ms`** CPU
- `import resource_meter_r3`: **`82.0392 ms`** wall / **`40.2725 ms`** CPU
- `SubprocessIsolatedRunner()` total init (`SYSTEMD_USER_DBUS_ZERO_FORK`, `rusage_children_delta_during_init_ns = 0`): **`21.7955 ms`** wall / **`1.0600 ms`** CPU (of which D-Bus delegation bootstrap = `21.7504 ms` wall / `1.0192 ms` CPU)
- Track 1 (`ic01_d_track1_sidecar.json`, `pid=642`, 6 runners): 1st runner (`SYSTEMD_USER_DBUS_ZERO_FORK`) = `15.3129 ms` wall / `1.5681 ms` CPU; 2nd–6th runners (`EXISTING_DELEGATED_PARENT_CGROUP`) = `0.1895–0.3025 ms` wall / `0.1900–0.3036 ms` CPU.

**One-Time `runner_init` Amortization Sensitivity (Smoke Dedicated Host: `1.0600 ms` CPU / `21.7955 ms` Wall, Not Substituted Into Episode Fields)**:

| Batch Size `N` | Amortized `runner_init` CPU (`ms/ep`) | Amortized `runner_init` Wall (`ms/ep`) |
| :---: | :---: | :---: |
| `N = 1` | `1.0600` | `21.7955` |
| `N = 10` | `0.1060` | `2.1796` |
| `N = 50` | `0.0212` | `0.4359` |
| `N = 100` | `0.0106` | `0.2180` |
| `N = 465` | `0.0023` | `0.0469` |

*Transparency Note on Pre-Flush Field Loss*: Because `run_ic01_d_suite.py:684` raised at `D05.3` before writing `ic01_d_episodes_raw.jsonl` and `ic01_d_suite_summary.json`, per-trial auxiliary sub-fields not printed to stdout (such as `D04.2`'s 6 per-trial cold `import_numpy`/`runner_init` breakdown dicts, `D04.3`'s per-trial `trigger_observed_*_ns`, and `D03`'s `watched_pids_inspected` list) were lost pre-flush. Every `os_ok=True` boolean printed verbatim per trial in `ic01_d_suite.log` already enforced `exact_ns_conserved`, `child_matches_os`, `pmon_matches_os`, `wall_matches_os`, `zero_orphans`, and `outer_residual_ep_cgroups == []` (`ic01_d_os_observer.py` lines `466–560`). Unflushed sub-fields are explicitly marked unavailable below (zero fabrication).

---

## 5. D03｜Cumulative Control & Process Lifecycle (`PARTIAL`: `OS_ACCOUNTING=PASS`, `LIVE_CONTROL=PASS`, `FINAL_RESOURCE_CONTROL=FAIL`)

All 10 pre-registered trials executed cleanly (`os_ok = 10/10`, `0` orphan leaks, `0` residual cgroups, `0` observer rescue invocations). Note: cgroup v2 provides **resource accounting/termination control**, NOT a security sandbox.

| Case ID (`role`) | Budget (`C/W ms`) | Trial | Term Reason | `ch` (`ms`) | `pm` (`ms`) | `cb` (`ms`) | `w` (`ms`) | `pmon_gap` | `os_ok` | `comb_tol` | `wall_tol` | Historical R1 (`eb5bf8b1`) Ref |
| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `d03_s3a_multigen_normal_c20_w80` (`DIAG`) | `20 / 80` | `#0` | `NORMAL` | `18.471` | `1.930` | **`20.401`** | `20.517` | `0.159` | `True` | **`True`** | `False` | R1: `19.65 / 19.64 ms` (`0/2` over) |
| `d03_s3a_multigen_normal_c20_w80` (`DIAG`) | `20 / 80` | `#1` | `NORMAL` | `18.389` | `1.791` | `20.180` | `20.340` | `0.131` | `True` | `False` | `False` | (strict `>20.0`, within `20.20` tol) |
| `d03_s3b_seq_shortlived_4x2ms_c4_w40` (`ADV`) | `4 / 40` | `#0` | `WATCHDOG_CPU_LIMIT` | `3.653` | `1.661` | **`5.314`** | `5.348` | `0.102` | `True` | **`True`** | `False` | R1: `13.98 / 10.44 ms` (`NORMAL`) |
| `d03_s3b_seq_shortlived_4x2ms_c4_w40` (`ADV`) | `4 / 40` | `#1` | `WATCHDOG_CPU_LIMIT` | `3.827` | `1.769` | **`5.596`** | `5.612` | `0.100` | `True` | **`True`** | `False` | **Blind spot CLOSED (`-55%` CPU)** |
| `d03_s3b_seq_shortlived_4x2ms_c5_w40` (`DIAG`) | `5 / 40` | `#0` | `WATCHDOG_CPU_LIMIT` | `4.752` | `1.898` | **`6.650`** | `6.772` | `0.109` | `True` | **`True`** | `False` | R1: `17.20 / 14.52 ms` (`NORMAL`) |
| `d03_s3b_seq_shortlived_4x2ms_c5_w40` (`DIAG`) | `5 / 40` | `#1` | `WATCHDOG_CPU_LIMIT` | `4.947` | `1.991` | **`6.938`** | `7.058` | `0.107` | `True` | **`True`** | `False` | **Blind spot CLOSED (`-57%` CPU)** |
| `d03_s3c1_setsid_single_c4_w20` (`ADV`) | `4 / 20` | `#0` | `WATCHDOG_CPU_LIMIT` | `3.745` | `1.751` | **`5.496`** | `5.595` | `0.099` | `True` | **`True`** | `False` | R1: `6.05 / 6.31 ms` (`CPU_LIMIT`) |
| `d03_s3c1_setsid_single_c4_w20` (`ADV`) | `4 / 20` | `#1` | `WATCHDOG_CPU_LIMIT` | `3.614` | `1.593` | **`5.207`** | `5.231` | `0.101` | `True` | **`True`** | `False` | Consistent CPU kill; tail over tol |
| `d03_s3c2_doublefork_setsid_c4_w20` (`ADV`) | `4 / 20` | `#0` | `WATCHDOG_CPU_LIMIT` | `3.581` | `1.708` | **`5.289`** | `5.307` | `0.099` | `True` | **`True`** | `False` | R1: `21.25 / 21.12 ms` (`WALL_LIMIT`) |
| `d03_s3c2_doublefork_setsid_c4_w20` (`ADV`) | `4 / 20` | `#1` | `WATCHDOG_CPU_LIMIT` | `3.640` | `1.547` | **`5.187`** | `5.201` | `0.090` | `True` | **`True`** | `False` | **Blind spot CLOSED (`-75%` CPU)** |

- **Separated D03 Adjudication**:
  1. **`OS_ACCOUNTING = PASS` (`10/10`)**: `child_diff <= 0.004 ms`, `pmon_gap 0.090–0.159 ms`, `wall_diff 0.091–0.160 ms`, `0` orphan leaks, `0` residual cgroups.
  2. **`LIVE_CONTROL = PASS` (`8/8`)**: Both R1 live-watchdog blind spots are **independently confirmed CLOSED** by cgroup v2 `cpu.stat` + `cgroup.kill`: `S3b` short-lived exited grandchildren now trigger `WATCHDOG_CPU_LIMIT` (`5.314–5.596 ms` at `4 ms`; `6.650–6.938 ms` at `5 ms` vs R1 `10.44–17.20 ms` `NORMAL`), and `S3c_2` double-fork `setsid()` now triggers `WATCHDOG_CPU_LIMIT` (`5.187–5.289 ms`, `w=5.201–5.307 ms` vs R1 `21.12–21.25 ms` `WATCHDOG_WALL_LIMIT`).
  3. **`FINAL_RESOURCE_CONTROL = FAIL` (`9/10` overran combined CPU tol)**: Every single CPU-killed trial (`8/8`) stayed below budget on `child_only` (`3.581–3.827 ms` for `4 ms`; `4.752–4.947 ms` for `5 ms`), yet **all `8/8` exceeded `budget + 0.20 ms` on final `combined_cpu_ms`** (`+1.19 to +1.94 ms` above budget) because `watchdog_headroom_ms = 0.0` leaves zero room for post-trigger `cgroup.kill` + `wait4()` + cgroup teardown tail (`PRODUCTION_DEFECT` + `PLATFORM_LIMIT`). Additionally, `S3a #0` (`18.471 ms` child + `1.930 ms` parent = `20.401 ms`) overran `20.20 ms` combined tol on normal multi-gen completion.

---

## 6. D04｜Quantitative Physical Performance Boundary Audit (`FAIL`)

### 6.1 D04.1 Warm Production Fixed Denominator (`50` Trials — **`PRODUCTION_BUDGET = FAIL`, `45/50` Zero Overruns**)
All 50 pre-registered warm production trials (`"57\n"` near-zero task in NumPy-loaded dedicated host, reusing a single initialized runner for the 25 subprocess trials) executed cleanly (`50/50` effectively measured, `0` unexecuted/blocked, `50/50` `os_ok=True`, `0` wall or output overruns):

| Config ID (`Mode`, `Budget C/W ms`) | `n` | `ch` (`min/med/max ms`) | `pm` (`min/med/max ms`) | `cb` (`min/med/max ms`) | All `cb` Samples (`ms`) | `comb_tol` Overruns | `wall_tol` Overruns |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: | :---: |
| `d04_warm_inproc_c2_w8` (`IN_PROC`, `2/8`) | `5` | `0.002 / 0.003 / 0.003` | `0 / 0 / 0` | `0.002 / 0.003 / 0.003` | `0.003, 0.003, 0.003, 0.002, 0.002` | `0/5` | `0/5` |
| `d04_warm_inproc_c4_w12` (`IN_PROC`, `4/12`) | `5` | `0.001 / 0.002 / 0.003` | `0 / 0 / 0` | `0.001 / 0.002 / 0.003` | `0.002, 0.001, 0.003, 0.001, 0.002` | `0/5` | `0/5` |
| `d04_warm_inproc_c8_w20` (`IN_PROC`, `8/20`) | `5` | `0.001 / 0.001 / 0.002` | `0 / 0 / 0` | `0.001 / 0.001 / 0.002` | `0.002, 0.001, 0.001, 0.001, 0.001` | `0/5` | `0/5` |
| `d04_warm_inproc_c12_w28` (`IN_PROC`, `12/28`) | `5` | `0.001 / 0.001 / 0.002` | `0 / 0 / 0` | `0.001 / 0.001 / 0.002` | `0.001, 0.002, 0.001, 0.001, 0.001` | `0/5` | `0/5` |
| `d04_warm_inproc_c20_w44` (`IN_PROC`, `20/44`) | `5` | `0.001 / 0.001 / 0.001` | `0 / 0 / 0` | `0.001 / 0.001 / 0.001` | `0.001, 0.001, 0.001, 0.001, 0.001` | `0/5` | `0/5` |
| **`d04_warm_subproc_c2_w8`** (`SUBPROC`, `2/8`) | `5` | `1.142 / 1.343 / 1.364` | `1.094 / 1.246 / 1.407` | **`2.236 / 2.610 / 2.750`** | **`2.750, 2.541, 2.610, 2.687, 2.236`** | **`5/5 (100%)`** | `0/5` |
| `d04_warm_subproc_c4_w12` (`SUBPROC`, `4/12`) | `5` | `1.122 / 1.269 / 1.355` | `0.999 / 1.133 / 1.374` | `2.218 / 2.268 / 2.729` | `2.268, 2.459, 2.218, 2.255, 2.729` | `0/5` | `0/5` |
| `d04_warm_subproc_c8_w20` (`SUBPROC`, `8/20`) | `5` | `1.114 / 1.281 / 1.383` | `0.996 / 1.156 / 1.341` | `2.177 / 2.437 / 2.724` | `2.501, 2.724, 2.437, 2.177, 2.259` | `0/5` | `0/5` |
| `d04_warm_subproc_c12_w28` (`SUBPROC`, `12/28`) | `5` | `1.205 / 1.273 / 1.599` | `1.103 / 1.323 / 1.474` | `2.322 / 2.563 / 3.073` | `2.913, 3.073, 2.563, 2.322, 2.528` | `0/5` | `0/5` |
| `d04_warm_subproc_c20_w44` (`SUBPROC`, `20/44`) | `5` | `1.372 / 1.452 / 1.718` | `1.295 / 1.605 / 2.652` | `2.683 / 3.057 / 4.370` | `2.721,` **`4.370, 4.063`**`, 2.683, 3.057` | `0/5` | `0/5` |
| **Warm Production Total** | **`50`** | — | — | — | **Measured: `50/50`, Unexecuted: `0`** | **`5/50` (`FAIL`)** | **`0/50`** |

**Critical Quantitative Observations on `2 ms` & `4 ms` Warm Floor**:
- Across all `25` warm near-zero-work `SUBPROCESS_ISOLATED` trials, the **absolute observed minimum** combined CPU is **`2.177 ms`** (`d04_warm_subproc_c8_w20#3`: `1.181 ms` child + `0.996 ms` parent), and at the `2.0 ms` budget (`tol = 2.20 ms`), **even the minimum sample (`2.236 ms`) breached tolerance (`5/5 = 100%` overrun rate)**!
- Even at `4.0 ms`, zero-work warm subprocess overhead consumed **`55–68%`** (`2.218–2.729 ms`) of the entire budget before executing a single line of real solver logic, AND two identical near-zero-work warm trials in the `20 ms` bucket spiked to **`4.063 ms`** (`#2`) and **`4.370 ms`** (`#1`, `pm=2.652 ms`), proving that **even the `4 ms` tier lacks jitter resilience** under WSL2 fork-per-episode + cgroup v2!

### 6.2 D04.2 Cold Diagnostic (`6` Fresh Python Interpreters — `DIAGNOSTIC_COLD`)
Each trial spawned a brand-new Python process outside any existing episode cgroup (creating a fresh systemd user scope via `SYSTEMD_USER_DBUS_ZERO_FORK`, not inheriting a parent scope):

| Config ID (`Budget C/W ms`) | `n` | `ch` (`min/med/max ms`) | `pm` (`min/med/max ms`) | `cb` (`min/med/max ms`) | All `cb` Samples (`ms`) | `comb_tol` Overruns |
| :--- | :---: | :---: | :---: | :---: | :--- | :---: |
| `d04_cold_subproc_c2_w8` (`2/8`) | `3` | `1.491 / 1.511 / 1.527` | `1.608 / 1.654 / 1.655` | **`3.135 / 3.145 / 3.166`** | `3.145, 3.135, 3.166` | **`3/3 (100%)`** |
| `d04_cold_subproc_c4_w12` (`4/12`) | `3` | `1.534 / 1.574 / 1.760` | `1.500 / 1.631 / 1.707` | `3.034 / 3.205 / 3.467` | `3.467, 3.205, 3.034` | `0/3` (`76–87%` of `4 ms`!) |

*Pre-Flush Availability Disclosure*: The per-trial cold sub-stage breakdown (`import_numpy`, `import_meter`, `delegation_bootstrap`) lived inside the unflushed `ic01_d_suite_summary.json` and is unavailable here (zero fabrication). Reference cold host init measurements from the flushed `ic01_d_smoke.json` (`pid=629`, identical `DedicatedHostSession` code path) are given in §4.2 (`import_numpy = 177.24 ms wall / 88.57 ms CPU`, `import_meter = 82.04 / 40.27 ms`, `runner_init = 21.80 ms wall / 1.06 ms CPU`). First-episode cold overhead (`3.034–3.467 ms`) adds `~+0.6 to +0.9 ms` above warm median (`~2.44–2.61 ms`) due to first-fork COW page faults and initial cgroup directory creation.

### 6.3 D04.3 Termination Tail Diagnostic (`15` Pure-Spin Trials, `headroom=0.0` — `DIAGNOSTIC_TAIL`)

| Config ID (`Budget C/W ms`) | `n` | Term | `ch` (`min/med/max ms`) | `pm` (`min/med/max ms`) | `cb` (`min/med/max ms`) | All `cb` Samples (`ms`) | `final_excess = cb - B` (`ms`) | `comb_tol` Overruns |
| :--- | :---: | :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `d04_tail_spin_c2_w60` (`2/60`) | `3` | `WATCHDOG_CPU_LIMIT` | `1.428 / 5.104 / 5.119` | `1.452 / 1.613 / 1.797` | **`2.880 / 6.717 / 6.916`** | `6.916, 6.717, 2.880` | **`+0.880 / +4.717 / +4.916`** | **`3/3`** |
| `d04_tail_spin_c4_w60` (`4/60`) | `3` | `WATCHDOG_CPU_LIMIT` | `5.250 / 5.352 / 5.359` | `1.390 / 1.486 / 1.554` | **`6.749 / 6.804 / 6.838`** | `6.749, 6.838, 6.804` | **`+2.749 / +2.804 / +2.838`** | **`3/3`** |
| `d04_tail_spin_c8_w60` (`8/60`) | `3` | `WATCHDOG_CPU_LIMIT` | `7.403 / 7.464 / 7.480` | `1.695 / 1.733 / 1.755` | **`9.158 / 9.159 / 9.213`** | `9.213, 9.158, 9.159` | `+1.158 / +1.159 / +1.213` | **`3/3`** |
| `d04_tail_spin_c12_w60` (`12/60`) | `3` | `WATCHDOG_CPU_LIMIT` | `11.587 / 11.626 / 11.975` | `1.506 / 1.653 / 2.193` | **`13.093 / 13.628 / 13.819`** | `13.628, 13.093, 13.819` | `+1.093 / +1.628 / +1.819` | **`3/3`** |
| `d04_tail_spin_c20_w60` (`20/60`) | `3` | `WATCHDOG_CPU_LIMIT` | `19.290 / 19.319 / 19.445` | `1.779 / 1.850 / 1.906` | **`21.098 / 21.196 / 21.295`** | `21.295, 21.098, 21.196` | `+1.098 / +1.196 / +1.295` | **`3/3`** |

*Major New Finding — Dual Mechanism Decomposition (Supported by Flushed Track 1 & Smoke `trigger_observed_*_ns` Records)*:
Per-trial `trigger_observed_combined_cpu_ns` & `termination_latency_ms` for D04.3's 15 rows were lost pre-flush (`ADAPTER_DEFECT`, reported unavailable — zero fabrication). However, ALL **14** flushed `WATCHDOG_CPU_LIMIT` records from the **same locked batch** (`1` Smoke + `13` Track 1 in `ic01_d_smoke.json` & `ic01_d_track1_sidecar.json`) contain exact integer `trigger_observed_combined_cpu_ns`, `combined_cpu_ns`, and `termination_latency_ms`, revealing two distinct mechanisms:

| Record ID (Source) | Budget (`C/W`) | `trig_cb` (`ms`) | Obs. Overshoot (`trig_cb - B`) | Post-Trigger Tail (`cb - trig_cb`) | Final Excess (`cb - B`) | Term. Lat (`ms`) | Mechanism Signature |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `ic01d_noncoop_000004` (Smoke) | `4 / 40` | `4.141` | `+0.141 ms` | `+0.677 ms` | `+0.818 ms` | `0.513` | Baseline post-kill tail |
| `ic01d_subproc_000007` (M2 kill) | `2 / 12` | `2.048` | `+0.048 ms` | `+0.737 ms` | `+0.785 ms` | `0.550` | Baseline post-kill tail |
| **`ic01d_subproc_000009` (M3 spin25)** | `5 / 25` | **`6.998`** | **`+1.998 ms`** | **`+2.912 ms`** | **`+4.910 ms`** | **`2.100`** | **4 ms quantum + reap jitter** |
| **`ic01d_subproc_000013` (M3 half25)** | `5 / 25` | **`6.505`** | **`+1.505 ms`** | `+1.053 ms` | `+2.558 ms` | `0.750` | **Quantum overshoot + tail** |
| `ic01d_subproc_000015` (M3 spin15) | `5 / 15` | `5.108` | `+0.108 ms` | `+0.963 ms` | `+1.071 ms` | `0.740` | Baseline post-kill tail |
| **`ic01d_subproc_000017` (M3 spin45)** | `5 / 45` | **`6.767`** | **`+1.767 ms`** | `+0.896 ms` | `+2.663 ms` | `0.672` | **Quantum overshoot + tail** |
| `ic01d_noncoop_000018` (M3 noncoop) | `4 / 15` | `4.050` | `+0.050 ms` | `+0.964 ms` | `+1.014 ms` | `0.718` | Baseline post-kill tail |
| `ic01d_subproc_000020` (M4 4a gc) | `5 / 80` | `5.042` | `+0.042 ms` | `+0.967 ms` | `+1.009 ms` | `0.783` | Baseline post-kill tail |
| `ic01d_subproc_000022` (M4 4b gc) | `6 / 30` | `6.092` | `+0.092 ms` | `+1.049 ms` | `+1.142 ms` | `0.846` | Baseline post-kill tail |
| `ic01d_subproc_000030` (M5 ep4) | `5 / 20` | `5.134` | `+0.134 ms` | `+1.032 ms` | `+1.166 ms` | `0.799` | Baseline post-kill tail |
| **`ic01d_subproc_000038` (M5 ep8)** | `5 / 20` | **`7.559`** | **`+2.559 ms`** | `+0.858 ms` | **`+3.417 ms`** | `0.648` | **Quantum overshoot + tail** |
| `ic01d_subproc_000042` (M6 spin#0) | `6 / 12` | `6.106` | `+0.106 ms` | `+0.736 ms` | `+0.843 ms` | `0.563` | Baseline post-kill tail |
| `ic01d_subproc_000046` (M6 spin#1) | `6 / 12` | `6.017` | `+0.017 ms` | `+0.749 ms` | `+0.766 ms` | `0.557` | Baseline post-kill tail |
| **`ic01d_subproc_000050` (M6 spin#2)** | `6 / 12` | **`7.536`** | **`+1.536 ms`** | `+0.857 ms` | `+2.394 ms` | `0.649` | **Quantum overshoot + tail** |

1. **Deterministic Post-Trigger Kill/Reap/Cleanup Tail (`PRODUCTION_DEFECT` + `PLATFORM_LIMIT`)**: Even with near-zero observation overshoot (`+0.017 to +0.141 ms`), `cgroup.kill` + `wait4()` + `rmdir` costs **`+0.68 to +1.05 ms`** combined CPU (`0.51–0.85 ms` wall), causing `100%` of `watchdog_headroom_ms = 0.0` kills to breach `B + 0.20 ms`.
2. **Single-Core `pin_same_cpu` Scheduling-Slice Starvation (`PRODUCTION_DEFECT` + `PLATFORM_LIMIT`)**: `resource_meter_r3.py:1575` pins parent and child to the SAME single CPU (`pin_same_cpu=True`) while the parent sleeps in `select(timeout_s)` (`resource_meter_r3.py:1779`). Under WSL2 6.18 (`CONFIG_HZ=250`, ~4 ms slice), a 100% CPU-bound spinning child can monopolize that single pinned core for a full `~4 ms` scheduling slice (`ch = 5.104–5.359 ms` in `5/6` `D04.3` `2/4 ms` trials; `trig_cb` overshoot `+1.51 to +2.56 ms` in `5/14` Track 1 kills) before the parent is scheduled to read `cpu.stat` and kill the cgroup!

### 6.4 D04.4 Sleep Control Diagnostic (`6` Trials — `DIAGNOSTIC_SLEEP`)

| Config ID (`Budget C/W ms`) | `n` | Term | `ch` (`ms`) | `pm` (`ms`) | `cb` (`ms`) | `w` (`ms`) | `comb_tol` | `wall_tol` | Historical R1 (`eb5bf8b1`) Note |
| :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `d04_sleep_kill_c20_w10` (`20/10`) | `2` | `WATCHDOG_WALL_LIMIT` | `1.475 / 1.592` | `1.878 / 2.234` | `3.353 / 3.826` | `11.319 / 11.411` | `0/2` | **`2/2`** | `w` excess `+1.32–1.41 ms` (`>0.50` tol) |
| `d04_sleep_kill_c20_w25` (`20/25`) | `2` | `WATCHDOG_WALL_LIMIT` | `1.399 / 1.406` | `1.893 / 1.934` | `3.292 / 3.340` | `26.267 / 26.301` | `0/2` | **`2/2`** | `w` excess `+1.27–1.30 ms` (`>0.50` tol) |
| `d04_sleep_kill_c20_w40` (`20/40`) | `2` | `WATCHDOG_WALL_LIMIT` | `1.483 / 1.648` | `2.150 / 2.273` | `3.633 / 3.921` | `41.245 / 41.502` | `0/2` | **`2/2`** | vs R1 `40 ms` sleep `pm = 4.99–5.35 ms` (**`-56%` `pmon` reduction**, non-same-batch ref) |

Adaptive `select()` sleep (`resource_meter_r3.py:1770–1779`) keeps `pmon` nearly flat across `10 / 25 / 40 ms` sleep (`1.88–2.27 ms` vs R1's linear polling ramp to `5.35 ms`), eliminating the polling blow-up, though `6/6` wall kills still overran `wall_budget + 0.50 ms` by `+1.25 to +1.50 ms` under `headroom = 0.0`.

---

## 7. D05｜Full-Population Cost, Offline Recomputation & Unit Tests (`PARTIAL` / `BLOCKED_AT_D05_3`)

### 7.1 D05.1 Independent Offline Recomputation (`PASS` — `ic01_d_d05_1_offline_recomputation.json`)
- **A02 50 Directed Trials (`3af4d902/rounds/gen21-r3/metering/ic01_c/`)**: **`exact_match_with_a02_summary_and_report = True`** (`0` mismatches, `0` v1.1 schema/conservation errors): `24` production (`22/24` zero tol overruns; `prod_fast_subproc_c2_w8#0/#1` = `2.877639 / 2.348640 ms` combined tol overruns), `26` diagnostic (`16/16` CPU kills overran combined tol; `6/6` wall kills overran wall tol), exact integer sums (`all = 242,461,272 ns`, `prod = 63,839,830 ns`, `diag = 178,621,442 ns`).
- **Old vs New 87-Episode Regression CSVs (`eb5bf8b1` vs `3af4d902`)**: **`exact_match_with_summary = True`** (`0` row conservation errors):
  - Old (`eb5bf8b1`): `total_measured_cpu_ns = 182,242,891`, `total_pmon = 24,875,352`, `total_combined = 207,118,243`, `combined_tol_overruns = 11`, `wall_tol_overruns = 1`; **confirmed historical amortization defect**: reported `amortized_cpu_ms_per_episode = 2.0947 ms` (child-only!) instead of `2.3807 ms` combined!
  - New (`3af4d902`): `total_measured_cpu_ns = 165,738,587`, `total_pmon = 21,614,063`, `total_combined = 187,352,650`, `combined_tol_overruns = 10`, `wall_tol_overruns = 1`, `hard_kills = 9`; **confirmed amortization fix**: reported `amortized_cpu_ms_per_episode = 2.1535 ms` matches `(187,352,650 + 0) / 87 / 1e6 = 2.1535 ms` exact combined basis (child-only `1.9050 ms` reported separately).

### 7.2 D05.2 Unmodified 7 Unit Tests Item-by-Item (`5/7 PASS`, `2/7 FAIL` — `ic01_d_d05_unit_tests_per_func.log`)
Executed `test_metering_r3_unit.py` (`SHA256: 41c66187b7c50b61972112fc1e14f338332613130e7a127ad201999072d69b12`) unmodified, once per function:
- **PASS (`5/7`)**: `test_01` (`0.108s`), `test_02` (`0.159s`, 9 outcome classes, `0 ns` drift), `test_03` (`0.090s`), `test_06` (`0.336s`), `test_07` (`0.256s`, `9/9` R2 byte-identical outputs, B7 included, `conserved=True`).
- **FAIL (`2/7`, original PASS/FAIL preserved unchanged)**:
  1. **`test_04_noncoop_infinite_cpu_vs_sleep_stall_vs_sigterm_ignore`** (`rc=1`, `0.165s`): Failed at **`test_metering_r3_unit.py:241`** (`assert r_slp.measured_cpu_ms < 5.0` on `SLEEP_STALL` `6 ms` wall). Notably, unlike A02's own IC01-C run (which failed earlier at L224 `assert r_cpu.strict_cpu_overrun is True` under `VALIDATOR_SEMANTIC_CONFLICT`), our run **passed L224** (meaning `r_cpu` child-only exceeded `4.0 ms` — consistent with the `pin_same_cpu` 4 ms quantum overshoot!) and then failed L241 when `SLEEP_STALL` child fork/teardown CPU reached `>= 5.0 ms` under WSL2 jitter. Because the unmodified `assert` has no value printout, exact `r_slp.measured_cpu_ms` is unknown -> **`PLATFORM_LIMIT` + `UNRESOLVED`**.
  2. **`test_05_grandchild_and_setsid_escape_subreaper_accounting`** (`rc=1`, `0.178s`): Passed `hard_killed=True`, `WATCHDOG_CPU_LIMIT`, `reaped_process_count >= 2`, `descendants_cpu_ns > 0`, exact conservation, and failed at **`test_metering_r3_unit.py:280`** (`assert r_gc.strict_cpu_overrun is True` on `GRANDCHILD_CPU_BUSY` `4 ms` CPU / `25 ms` wall). Legacy child-only assertion conflicts with v1.1 `COMBINED_CPU_NS` watchdog -> **`VALIDATOR_SEMANTIC_CONFLICT`**.

### 7.3 D05.3 Independent `2×6` Ledger + `N=0` + Negative Controls (`BLOCKED`, `0` Executed)
- **Root Cause**: A03 **`ADAPTER_DEFECT`** at `ic01_d/src/run_ic01_d_suite.py:684` (invoked `--d05-3-worker` without required `--out-dir` argument at L706 -> `rc=2` at L911).
- **Status**: `0/12` independent ledger episodes and `0` negative controls executed. Per freeze/no-retry rules, `D05.3` remains **`BLOCKED (0 executed)`** and **`UNRESOLVED`** empirically. *(Static read-only inspection of `resource_meter_r3.py:2089-2193` notes that `aggregate_records()` computes exact combined amortization and sets `amortization_valid=False` / `None` on `N=0`, while strict negative-control conservation validation is enforced in `FullPopulationLedger.record()` rather than inside raw `aggregate_records()` — requires future authorized execution to test empirically.)*

---

## 8. D06｜Original Frozen `audit_a02_metering.py` (`ORIGINAL_M1_M10` = `FAIL` / `BLOCKED`, `7/10`)

Executed frozen `55dd9ad:src/audit_a02_metering.py` (`SHA256: d39625a7...`) once via D01 v1.1 adapter (`ic01_d_track1_m1_m10.json`, `exit_code=1`, `0.741 s`). Because `M1–M10` is `7/10` (not `10/10`), original Stage-2 **`METERING_AUDIT_PASS` does NOT hold**.
- **PASS (`7/10`)**: `M1` (B7 global inclusion, `ov_all_n=5`, `ov_strict=1`, `ov_max=2.528 ms`, `all_conserved=True`), `M2` (6/6 outcomes incl. exception `3.020 ms` & hard-kill `2.785 ms`), `M6` (`max_outer_wall=13.44 ms <= 15.5 ms`, `max_diff=0.389 ms`, `respawn_ok=True`), `M7` (strict/tol/wall orthogonality), `M8` (UTF-8 output budget), `M9` (`RLIMIT_AS` containment & recovery), `M10` (R2 4 ms long-input stress & `B7` `15/15` abstain, `0` tol overruns).
- **FAIL (`3/10`, exact line citations)**:
  - **`M3`** (`audit_a02_metering.py:573,576,591,605`):
    - `spin25_high_cpu` (`>=12 ms`), `scales_with_duration` (`spin45 - spin15 >= 15 ms`), `noncoop_ok` (`worker_cpu_ms >= 6 ms` vs actual `3.474 ms` on `ic01d_noncoop_000018`): **`VALIDATOR_SEMANTIC_CONFLICT`** (live `COMBINED_CPU_NS` watchdog preempts at `4–5 ms` CPU cap instead of letting spin run to `15–45 ms` wall cap).
    - `sleep_low_cpu` (`L573`: `ext_cpu_ms < 2.5 ms`): `ic01d_subproc_000011` measured **`3.3636 ms`** combined (`child=1.225 ms < 2.5 ms`, `pmon=2.1386 ms`, improved `-23%` vs R1's `4.373 ms`) -> **`VALIDATOR_SEMANTIC_CONFLICT` + `PRODUCTION_DEFECT` + `PLATFORM_LIMIT`**.
    - Additionally, `ic01d_subproc_000009` (`spin_25`, `5 ms` cap) reached **`9.910 ms`** (`trig_cb=6.998 ms`, `tlat=2.100 ms`) -> **`PRODUCTION_DEFECT` + `PLATFORM_LIMIT`** (single-core quantum + reap jitter).
  - **`M4`** (`audit_a02_metering.py:653,677`): `4a` (`ic01d_subproc_000020`: `cb=6.009 ms < 11 ms`, killed by CPU watchdog at `5 ms` cap instead of running `15 ms`) and `4b` (`ic01d_subproc_000022`: `gc_pid=655`, `orphan_alive=False`, `cb=7.142 ms < 10 ms`, killed at `6 ms` cap instead of `30 ms` wall) -> **`VALIDATOR_SEMANTIC_CONFLICT`** (live cgroup v2 CPU watchdog now stops grandchildren!) + **`PRODUCTION_DEFECT` / `PLATFORM_LIMIT`** (`+1.01 / +1.14 ms` post-kill combined overrun under `headroom=0.0`).
  - **`M5`** (`audit_a02_metering.py:746,754`): `ep4` (`ic01d_subproc_000030`: `6.166 ms < 10 ms`) and `ep8` (`ic01d_subproc_000038`: `8.417 ms < 10 ms`) failed `>= 10 ms` wall-spin assumption -> **`VALIDATOR_SEMANTIC_CONFLICT`** (`ep5=3.13 ms`, `ep6_sleep=3.22 ms`, `ep7=2.52 ms`, `sum_to_os_ratio=0.9175` ALL passed!). Meanwhile `ep8`'s `trig_cb=7.559 ms` / `cb=8.417 ms` (`+3.42 ms` over `5 ms` cap) independently corroborates **`PRODUCTION_DEFECT` + `PLATFORM_LIMIT`**.

---

## 9. Five-Class Attribution Registry (With Record IDs & Source Lines)

| Attribution Class | Item / Symptom | Exact Record IDs | Exact Source Lines |
| :--- | :--- | :--- | :--- |
| **`VALIDATOR_SEMANTIC_CONFLICT`** | `M3/M4/M5` expect wall-driven spin (`>=10–15 ms`) or child-only `ext_cpu_ms < 2.5 ms`; `test_05` expects child-only `strict_cpu_overrun=True` under combined watchdog | `ic01d_subproc_000009, 000011, 000015, 000017, 000020, 000022, 000030, 000038`, `ic01d_noncoop_000018`, `nc_grandchild_busy` | `audit_a02_metering.py:573,576,591,605,653,677,746,754`; `test_metering_r3_unit.py:280` |
| **`ADAPTER_DEFECT`** | A03 `--d05-3-worker` invocation omitted required `--out-dir`, blocking `D05.3` (`0` executed) and aborting before flushing D02–D04 JSONL/summary files | `D05.3` (`rc=2`), pre-flush loss of `ic01_d_episodes_raw.jsonl` & `ic01_d_suite_summary.json` | `ic01_d/src/run_ic01_d_suite.py:684,706,911` |
| **`PRODUCTION_DEFECT`** + **`PLATFORM_LIMIT`** | (1) Warm near-zero-work `SUBPROCESS_ISOLATED` floor `2.177–4.370 ms` breaches `2 ms` (`5/5` warm, `3/3` cold) and threatens `4 ms` (`4.063/4.370 ms` jitter spikes) under fork-per-episode + cgroup v2 on WSL2 6.18 | `d04_warm_subproc_c2_w8#0..4`, `d04_warm_subproc_c20_w44#1..2`, `d04_cold_subproc_c2_w8#0..2` | `resource_meter_r3.py:1584-1870` (per-episode `mkdir/fork/cgroup/wait4/rmdir`) |
| **`PRODUCTION_DEFECT`** + **`PLATFORM_LIMIT`** | (2) Deterministic post-trigger teardown tail (`+0.68 to +1.05 ms` CPU, `+1.25 to +1.50 ms` wall) causes `100%` of watchdog kills to breach tolerance under `watchdog_headroom_ms = 0.0` | `d03_s3b_*`, `d03_s3c*`, `d04_tail_spin_*` (`15/15`), `d04_sleep_kill_*` (`6/6`), `ic01d_noncoop_000004`, Track 1 `13/13` CPU kills | `resource_meter_r3.py:1730-1895` (`watchdog_headroom_ms=0.0`, `cgroup.kill` + `wait4` + `rmdir`) |
| **`PRODUCTION_DEFECT`** + **`PLATFORM_LIMIT`** | (3) Single-core `pin_same_cpu=True` + `select(timeout_s)` allows pure-spin child to hold pinned core for one `~4 ms` WSL2 EEVDF slice (`ch=5.10–5.36 ms`; `trig_cb` overshoot `+1.51–2.56 ms`; `cb` excess up to `+4.92 ms`) | `d04_tail_spin_c2_w60#0..1`, `d04_tail_spin_c4_w60#0..2`, `ic01d_subproc_000009, 000013, 000017, 000038, 000050` | `resource_meter_r3.py:1573-1576` (`pin_same_cpu`), `1770-1779` (`select()`) |
| **`PLATFORM_LIMIT`** + **`UNRESOLVED`** | `test_04` failed at L241 (`assert r_slp.measured_cpu_ms < 5.0` on `SLEEP_STALL` `6 ms` wall); unmodified assert did not print exact `measured_cpu_ms` | `nc_sleep_6ms` (`D05.2` `test_04`) | `test_metering_r3_unit.py:241` |
| **`UNRESOLVED`** | `D05.3` live `2×6` ledger + `N=0` + negative-control API behavior unverified empirically due to `ADAPTER_DEFECT`; also `METERING_INTERFACE.md:222` doc string drift (`IN_PROCESS_SELF_CPU_NS` vs `IN_PROCESS_EXTERNAL_CLOCK`) | `D05.3` (`0` executed); `ic01d_inproc_000001` | `run_ic01_d_suite.py:684`; `METERING_INTERFACE.md:222` vs `resource_meter_r3.py:1302` |

---

## 10. Direct Answers to the Five Mandatory Final Questions

1. **哪些缺陷已独立证实关闭？**
   - **独立 OS 计量边界与 A02 setup/teardown 未计入缺口（已关闭）**：`87/87` 试验全部满足原 S1/S2 精确容差（子进程 `child_diff <= 0.004 ms`、`pmon_gap = 0.084–0.194 ms <= 1.20 ms`、`wall_diff = 0.084–0.191 ms <= 1.20 ms`，较 R1 的 `1.68–8.15 ms` 完全对齐；零孤儿、零残留 cgroup）。
   - **S3b（4×2 ms 短生命周期已退出后代）与 S3c_2（双 fork `setsid()` 脱离进程组）的实时 watchdog 盲区（已关闭）**：cgroup v2 `cpu.stat` + `cgroup.kill` 在 `8/8` D03 CPU 杀伤中全部正确触发 `WATCHDOG_CPU_LIMIT`（`S3b` 从 R1 的 `10.44–17.20 ms` `NORMAL` 降至 `5.31–6.94 ms`；`S3c_2` 从 R1 的 `21.12–21.25 ms` `WATCHDOG_WALL_LIMIT` 降至 `5.19–5.29 ms` `WATCHDOG_CPU_LIMIT`）。
   - **长休眠轮询开销膨胀（已显著缓解）**：`40 ms` 休眠的 `parent_monitor_cpu_ms` 从 R1 的 `4.99–5.35 ms` 降至 `2.15–2.27 ms`（`-56%`），在 `10/25/40 ms` 区间基本平坦。
   - **全量摊销口径缺失（离线复算已证实关闭）**：D05.1 离线复算确认新版 87 项回归 `amortized_cpu_ms_per_episode = 2.1535 ms` 精确等于 `total_combined_cpu_ns / 87 / 1e6`（修正了旧版 `eb5bf8b1` 仅摊销 child-only `2.0947 ms` 而遗漏 `0.286 ms/ep` 父监控的缺陷），且 50 条定向与新旧 87 项 CSV 均与 A02 汇总 0 偏差；但 D05.3 独立实时 `2×6` ledger 与负向控制因 A03 自身 `ADAPTER_DEFECT` 尚未实证闭环。

2. **哪些仍是真实资源控制失败？**
   - **生产预算 `2 ms` 档 `SUBPROCESS_ISOLATED` 100% 超限（`PRODUCTION_BUDGET = FAIL`, `45/50`）**：在加载 NumPy 的热态近零工作量下，`d04_warm_subproc_c2_w8` `5/5` 全部超 `2.20 ms` 容差（`min=2.236 / med=2.610 / max=2.750 ms`），冷态 `3/3` 全超（`3.135–3.166 ms`）；`4 ms` 档零工作量即消耗 `55–68%` 预算，且 `20 ms` 档中出现两次 `4.063 / 4.370 ms` 热态零工作量抖动峰值。
   - **`watchdog_headroom_ms = 0.0` 下终止后最终资源控制 100% 失败（`FINAL_RESOURCE_CONTROL = FAIL`）**：`cgroup.kill + wait4 + rmdir` 带来稳定的 `+0.68–1.05 ms` CPU 尾部与 `+1.25–1.50 ms` wall 尾部，导致 `D03` `9/10`、`D04.3` `15/15`、`D04.4` `6/6`（wall）及 Track 1 `13/13` CPU 杀伤全部超出容差。
   - **新暴露的 `pin_same_cpu=True` 单核 4 ms 调度片饥饿超调**：`resource_meter_r3.py:1575` 将父子进程绑定到同一逻辑核，纯自旋子进程在 WSL2 6.18（`CONFIG_HZ=250`）下可独占该核约一个 `~4 ms` 时间片才让父进程从 `select()` 唤醒，导致 `D04.3` `2 ms` 档 `2/3` 飙至 `6.717–6.916 ms`、`4 ms` 档 `3/3` 飙至 `6.749–6.838 ms`，并在 Track 1 `M3 spin_25`（`trig_cb=6.998 ms`, `cb=9.910 ms`）与 `M5 ep8`（`trig_cb=7.559 ms`, `cb=8.417 ms`）中得到精确印证。

3. **哪些是验证器误差？**
   - **原冻结验证器语义冲突（`VALIDATOR_SEMANTIC_CONFLICT`）**：`audit_a02_metering.py` 的 `M3/M4/M5` 仍假设 spin 会运行至 wall 超时（`>=10–15 ms`）且 `M3 sleep_low_cpu` 假设 `ext_cpu_ms < 2.5 ms` 为 child-only 口径；`test_metering_r3_unit.py:280`（`test_05`）仍断言 child-only `strict_cpu_overrun is True`。这些冲突不能自动改判 PASS，仅作为精确归因记录。
   - **A03 本轮工程适配器缺陷（`ADAPTER_DEFECT`）**：`ic01_d/src/run_ic01_d_suite.py:684` 调用 `--d05-3-worker` 漏传 `--out-dir`（`rc=2`），导致 `D05.3` 未执行（`BLOCKED`）且未落盘 `ic01_d_episodes_raw.jsonl` / `ic01_d_suite_summary.json` 中未打印至 stdout 的辅助子字段。这是 100% A03 自身工程误差，已如实保留零修改与零补跑。

4. **当前 `2 ms` 实测边界和置信局限是什么？**
   - **已测实证边界（严格限定于当前锁定配置：WSL2 6.18.58.1 + `fork`-per-episode + cgroup v2 `mkdir/procs/kill/rmdir` + NumPy 2.1.3 已加载 Python 3.11.2）**：
     - 热态零工作量 `SUBPROCESS_ISOLATED` 最小观测值 `2.177 ms`（全 25 条中位数约 `2.44–3.06 ms`，上尾 `4.370 ms`），在 `2.0 ms`（容差 `2.20 ms`）下为 `5/5`（`100%`）必然超限（`child ≈ 1.11–1.38 ms` + `pmon ≈ 1.00–1.41 ms`）；冷态首条 `3.034–3.467 ms`（`3/3` 超限）。
     - 同一宿主上 `IN_PROCESS` 零工作量仅为 `0.001–0.003 ms`（`25/25` 零超限），但无强进程隔离。
   - **明确置信局限（区分已测证据 / 源码推断 / 未测假设）**：
     - *已测证据*：单机 WSL2 6.18、`n=5/预算`（热）与 `n=3/预算`（冷）有限样本、单次锁批次；足以证伪“当前 fork-per-episode 实现在此平台上能零超限通过 `2 ms` combined 预算”。
     - *源码推断*：`pin_same_cpu=True` + `select()` 导致 4 ms 调度片抢占延迟，以及每次 episode 创建/销毁 cgroup 目录与 `fork()` COW 页表复制是 `2.2–3.1 ms` 底噪的主因。
     - *不可外推的未测假设*：本轮样本**不足以证明**“所有 WSL2 实现”或“原生 Linux（bare-metal kernel + 无 Hyper-V 虚拟化开销 / `CONFIG_HZ=1000` / 常驻隔离 worker 池 / 非 `fork`-per-episode 架构）”在 `2 ms` 上物理不可行；这需要独立对照实验而非猜测。

5. **下一轮是否有足够证据考虑运行时架构变化？**
   - **有足够实证依据进入下一轮架构/协议评审（但不由此刻 A03 擅自实施，亦不申请或消耗 A02 新修订额度）**：
     - 本轮与 A02 IC01-C 两方独立数据已高度收敛：**在保留“每 episode `fork()` + 新建/销毁 cgroup v2 + combined 全量计费 + `headroom=0.0`”的当前实现下，继续微调脚本参数无法令 `SUBPROCESS_ISOLATED` 稳定满足 `2 ms` 生产预算或零容差终止尾部**（零工作量底噪本身已 `>= 2.18 ms`，终止尾部 `>= +0.68 ms`，且 `pin_same_cpu` 在纯自旋下可引入 `~4 ms` 调度片尖峰）。
     - 供 **GPT 独立复验与用户下一轮决策**参考的候选方向（均属未授权建议，本轮零实现）：
       1. 评估 **常驻隔离 worker / 预建 cgroup 复用**（仅在异常/超时 kill 后重建）以消除正常 episode 的每轮 `fork()` + `mkdir/rmdir` 底噪；
       2. 评估 **解除 `pin_same_cpu` 同核绑定**（分离监控父进程与受控子进程核亲和性）以消除 `~4 ms` EEVDF 调度片饥饿；
       3. 在决策是否引入非零 `watchdog_headroom_ms` 或调整 `2 ms` 子进程预算口径前，先在 **原生 Linux（bare-metal）** 上做小规模基线对照，并由 GPT/用户裁定是否将原冻结 `M3/M4/M5` 与 `test_05` 的语义冲突纳入正式协议修订，以及是否补跑 A03 `D05.3` 的独立 `2×6` ledger 与负向控制。

---

**STOPPED FOR GPT INDEPENDENT AUDIT** — Zero blind execution, zero gate self-certification, zero A02 revision quota requested, zero edits to `D_PREREG_COMMIT` (`44751d83`), Stage-1 frozen 4 blobs (`55dd9ad`), historical `ic01_b/`, or A06 shared locks.
