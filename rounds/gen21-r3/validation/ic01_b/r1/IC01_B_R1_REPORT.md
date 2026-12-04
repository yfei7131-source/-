# PROJECT Ω / Gen-21-R3-IC01-B-R1 — Independent Dual-Track Non-Blind Metering Audit Report (A03)

**Task ID**: `Gen-21-R3-IC01-B-R1` (Option C Non-Blind Dual-Track Metering Verification — Post-Erratum Execution)  
**Owner Window**: `A03` (`agy/v3-a03-validation`, unique writable directory `rounds/gen21-r3/validation/`)  
**Governance**: User retains final R&D/product decisions; **GPT** owns independent scientific review & gate adjudication; **Gemini** independently verified the R1 execution prompt; **Antigravity (A03)** executed engineering and stops immediately after `R1_RESULT_COMMIT` + push.  
**Quota Accounting**: A03's single approved erratum quota (`1/1`) is now **EXHAUSTED** (`R1_ERRATUM_COMMIT = 7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`). A02 remains frozen at `eb5bf8b16d286205b0780a2752bdd71b647ca364` (`2/2` repair quota unchanged; `extra_repair_quota_approved = false`).

---

## 1. Mandatory Three-Track Status (Strict Non-Substitution)

| Parallel Status Key | Verdict | Execution & Evidence Summary |
| :--- | :---: | :--- |
| **`ORIGINAL_M1_M10`** | **`FAIL` (`BLOCKED`, `7/10 PASS`)** | 1× full run of frozen `55dd9ad:audit_a02_metering.py::main()` (`exit_code = 1`, `wall = 0.627 s`, `63` sidecar records, adapter overhead `4.6851 ms`). **PASS (7)**: `M1, M2, M6, M7, M8, M9, M10`. **FAIL (3)**: `M3, M4, M5`. Track 2 results NEVER substitute for Track 1 `FAIL`. |
| **`SUPPLEMENT_S1_S4`** | **`FAIL` (`1/4 PASS`)** | 1 batch (`44` new trials + reused Track 1 `15/25 ms` sleeps + reused A02 historical `6 ms` CSV; `exit_code = 1`, `wall = 2.206 s`). **`S1 = FAIL`**, **`S2 = FAIL`**, **`S3 = PASS`** (with critical live-watchdog resource-control findings below), **`S4 = FAIL`**. Exact 0-ns conservation `44/44`, child-tree OS `RUSAGE_CHILDREN` match `40/40` (`<= 0.001 ms`), zero escaped orphans `44/44`. |
| **`RESOURCE_CONTROL`** | **`FAIL` (`NON_BLIND_DIAGNOSTIC_ONLY`)** | On formal `PRODUCTION_BUDGET` rows: **`8/20`** Track 2 trials (`s3b c4_w40 #0–1`, `s3c1 c4_w20 #0–1`, `s3c2 c4_w20 #0–1`, `floor_fast_subproc c2_w8 #0–1`) AND **`2/6`** `S4c` `SUBPROCESS_ISOLATED` (`4ms/12ms`) episodes breached `combined_tolerance_cpu_overrun` or `tolerance_wall_overrun`. **Formal `A/B/C/D` blind NOT executed.** Inherited **`G4 FAIL`**, **`H01 HOLD`**, **`Ω-LPM-R2 NOT FROZEN`** remain strictly unchanged. |

---

## 2. Commit Chain, Immutability & Cryptographic Fingerprints

### 2.1 Dual Two-Commit Audit Trail (Old IC01-B + New IC01-B-R1)
- **Locked `main` Baseline**: `ce279d2560811275d3dceede29020d95a53fccff`
- **Historical Research Archive**: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **A03 Stage-1 Frozen 4-File Anchor**: `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (`0` bytes changed)
- **A06 Contracts (Read-Only, Unmodified)**: IC01 v1.0 `5ee825a8e964ed4b438495e6d2d0f7d9594f63af`; IC01-B Addendum `7994c5777958af55c405fd904ca4a206ad605a8f` (`SHA256: 71de94bc3d76689b870036f823c949c5acacef020630f5a65dab5407fb3f063f`)
- **A02 Locked Production Metering (Read-Only `git archive`, `15/15` `SHA256SUMS` OK)**: `eb5bf8b16d286205b0780a2752bdd71b647ca364` (`resource_meter_r3.py` `SHA256: 3afa4d41dc584d1aeb0eef84cfbc25a4d851f54243af1500d620f1f4fd5d700a`)
- **Prior IC01-B Two-Commit Pair (Preserved Verbatim, Zero Rewrite)**:
  - Old Commit 1 (`A03_IC01B_PREREG_SHA`): `fab9bf61255bd17d5256a405611e44d5f07a29c4` (`PRE_REGISTRATION_SUPPLEMENT.md` `SHA256: a8bf3933d31a30c89f68a6186ac861f8c664eb543297ebd20f8c7ed62034958b`, `0` bytes changed)
  - Old Commit 2 (`A03_IC01B_RESULT_SHA`): `6e4525f48c9ca938a4fccf6e0cf7c106861a0379` (`IC01_B_REPORT.md` `a1b4d955...`, `ic01_b_final_status.json` `e6a30830...`, `ic01_b_smoke.log` `18b44832...`, all `0` bytes changed)
- **New IC01-B-R1 Two-Commit Pair**:
  - **`R1_ERRATUM_COMMIT`** (committed BEFORE any Smoke or timed run): **`7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`** (`4` authorized technical files; `0` bytes changed in `R1_RESULT_COMMIT`)
  - **`R1_RESULT_COMMIT`**: Appends R1 results (`ic01_b/r1/`), `STATE.md`, `REPRODUCE.md`, and `SHA256SUMS` only (recorded in Git history, coord sidecar, and delivery summary).

### 2.2 Locked Historical Source Verification (`5/5` Verified)
| Historical Source | Verified SHA256 |
| --- | --- |
| `rounds/gen18/src/omega_uqm_gen18.py` | `78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639` |
| `rounds/gen18/src/resource_guard_gen18.py` | `6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db` |
| `rounds/gen20/src/omega_lpm_gen20.py` | `126af8c81ae3f50e27a0c8f3dc1a7f069c4621e950cf0ecb77f5d2e3fea306c5` |
| `rounds/gen20/src/preregistered_blind_suite_gen20.py` | `a2c96fd13d185c9113cf26faaf01cf6bcbebf57dabc487a0e0a008ea2f37d419` |
| `rounds/gen20/src/resource_guard_gen20.py` | `8547a5250d437fedaa27e51bc313ae7ae08686b888ce18dfa81b219925874cb2` |

### 2.3 R1 Erratum Patch Diff Summary (`7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`)
Strictly 4 authorized files (all `0` bytes changed between `R1_ERRATUM_COMMIT` and `R1_RESULT_COMMIT`):
1. `ic01_b/src/ic01_b_a02_compat_adapter.py` (`b2aa026dec2f45c2b8b5b66fe4d18450a46f206d140c55890e7a2287a4348717`): `_require_field(..., non_negative=True)`; validates `execution_mode` before conservation; enforces 0-ns `IN_PROCESS` (`direct_child_cpu_ns == 0`, `parent_monitor_cpu_ns == 0`, exact non-negative `int` `child_self_clock_cpu_ns`, `measured_cpu_ns == child_self_clock_cpu_ns + descendants_cpu_ns`) vs `SUBPROCESS_ISOLATED` (`measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns`, permitting `child_self_clock_cpu_ns is None` on kill) and `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns`.
2. `ic01_b/src/run_ic01_b_track2_s1_s4.py` (`dcf87a49874a6946b1319eab9a66efd22a2221ad0a79605eb8e12fd27ba59c70`): (a) accepted review reinforcement on S4b `IN_PROCESS` `chk_in["exact_ns_conserved"]` (L899–916); (b) synchronized S4a mixed-record conservation loop (L1003–1031, correcting prior report's inaccurate L617 citation -> original L991–996) with fail-closed non-negative exact `int` checks; subprocess-only `_check_os_truth_agreement` and all test matrices/thresholds untouched.
3. `ic01_b/src/run_ic01_b_smoke.py` (`75889a0bf62ab0c12c9dabd5c3019cd23a352c63e59962c561f8e5e05d34d9b6`): all 5 original smoke steps & assertions preserved verbatim; added step tracking and fail-closed structured failure JSON on exceptions/assertions (always returning exit code `1` on failure).
4. `ic01_b/PRE_REGISTRATION_SUPPLEMENT_ERRATUM.md` (`a5f40e109b399a99cb93512eb70d626f9c46451defdaee90a9dbaf895abca7a7`): pre-execution erratum documenting source basis, exact formulas, authorization, and unchanged gates.

---

## 3. Execution Record, Commands, Exit Codes & Raw Artifact Hashes

- **Host / Kernel**: WSL2 Ubuntu 24.04 (`Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`), Conda `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`), `PYTHONDONTWRITEBYTECODE=1`, 5 single-thread BLAS variables (`OMP/OPENBLAS/MKL/NUMEXPR/VECLIB=1`).
- **Execution Scratch & Lock**: ext4 `/tmp/omega_v3_scratch/A03/r1/`; non-blocking exclusive `flock -n /tmp/omega_v3_shared/heavy_bench.lock` acquired `2026-12-04T12:45:28Z`, released cleanly on exit (`HOLDER=IDLE`).

| Step | Runs | Exact Command | Exit Code | Verdict | Raw Artifacts & SHA256 |
| --- | :---: | --- | :---: | :---: | --- |
| **R1 Smoke** | `1/1` | `python -B .../run_ic01_b_smoke.py --a02-dir .../eb5bf8b... --a02-commit eb5bf8b... --out-json .../ic01_b_r1_smoke.json` | **`0`** | **`PASS` (`8/8` checks)** | `ic01_b_r1_smoke.json` (`df086d1b...`), `ic01_b_r1_smoke.log` (`a1d000c9...`) |
| **Track 1 (`ORIGINAL_M1_M10`)** | `1/1` | `python -B .../run_ic01_b_track1_m1_m10.py --a02-dir .../eb5bf8b... --a02-commit eb5bf8b... --repo-root /mnt/d/.../OMEGA_A03 --out-json .../ic01_b_r1_track1_m1_m10.json --sidecar-json .../ic01_b_r1_track1_sidecar.json` | **`1`** | **`BLOCKED` (`7/10`)** | `ic01_b_r1_track1_m1_m10.json` (`2ccb0597...`), `ic01_b_r1_track1_sidecar.json` (`955f4fd6...`), `ic01_b_r1_track1_m1_m10.log` (`3f5d199d...`) |
| **Track 2 (`SUPPLEMENT_S1_S4`)** | `1/1` | `python -B .../run_ic01_b_track2_s1_s4.py --a02-dir .../eb5bf8b... --a02-commit eb5bf8b... --track1-sidecar-json .../ic01_b_r1_track1_sidecar.json --out-dir .../track2` | **`1`** | **`FAIL` (`S3` PASS; `S1/S2/S4` FAIL)** | `ic01_b_r1_track2_summary.json` (`fd023958...`), `ic01_b_r1_track2_trials.csv` (`ffe0aa4a...`), `ic01_b_r1_track2_episodes_raw.jsonl` (`b991d8b1...`), `ic01_b_r1_track2_s1_s4.log` (`3161a3d9...`) |

- **R1 Smoke Highlights**: `inproc_exec_once=True`, `subproc_exec_once=True` (`subproc_invocation_count=1`), `inproc_record` exact conservation (`measured_cpu_ns == child_self_clock_cpu_ns == 16455`, `direct_child_cpu_ns == 0`, `parent_monitor_cpu_ns == 0`, `combined_cpu_ns == 16455`), `subproc_record` exact conservation (`measured_cpu_ns == direct_child_cpu_ns == 3781000`, `parent_monitor_cpu_ns == 2050324`, `combined_cpu_ns == 5831324`), `output_no_adapter_truncation=True`, `m1_tuple_and_sidecar=True`, `memory_and_utf8_passthrough=True`, total adapter overhead `0.2221 ms`.

---

## 4. Track 1 (`ORIGINAL_M1_M10`) Probe-by-Probe Results & Five-Class Attribution

| Probe | Status | Observed Real Telemetry (A02 `eb5bf8b` via Lossless Compat Adapter) | Five-Class Attribution |
| :---: | :---: | :--- | :--- |
| **`M1`** | `PASS` | `total_all=5`, B7 delayed rejection included in global ledger (`strict=1`, `tol=1`, `max_overrun=2.51652 ms`, `tot_cpu=3.741406 ms` vs cat sum `3.741 ms`, `conservation_check.all_conserved=True`) | — |
| **`M2`** | `PASS` | `6/6` outcome classes captured (`correct=0.0052 ms`, `wrong=0.0035 ms`, `abstain=3.0260 ms`, `unid=3.2261 ms`, `exception=3.0222 ms [EXCEPTION_RuntimeError]`, `hard_kill=4.1044 ms [wall=4.0524 ms]`) | — |
| **`M3`** | **`FAIL`** | `spin25`: `child=5.478`, `pmon=1.430`, `comb=6.908 ms` (`wall=6.794 ms`, `WATCHDOG_CPU_LIMIT`); `sleep25`: `child=1.134`, `pmon=3.239`, **`comb=4.373 ms > 3.5 ms`** (`wall=25.841 ms`, `WATCHDOG_WALL_LIMIT`); `half25`: `child=5.547`, `comb=7.729 ms` (`wall=17.353 ms`); `spin15->45`: `7.225 -> 7.328 ms`; `noncoop`: `child=4.527`, `pmon=1.529`, `comb=6.056 ms` (`wall=5.955 ms`, `noncoop_ok=False`). | **`VALIDATOR_SEMANTIC_CONFLICT`** (`HC1`: frozen `M3` expects wall-cap spin under `max_cpu_ms=4/5ms`, preempted by live CPU watchdog) + **`PRODUCTION_DEFECT`** (`HC2`: `3.239 ms` parent `/proc` polling CPU pushes `sleep25` combined CPU to `4.373 ms > 3.5 ms` despite low `child=1.134 ms`). |
| **`M4`** | **`FAIL`** | `4a_completed_gc` (`b_cpu=5.0, b_wall=80.0`): `WATCHDOG_CPU_LIMIT`, `child=6.151`, `pmon=1.707`, `comb=7.858 ms` (`wall=7.728 ms`, `ok=False`); `4b_killed_gc` (`b_cpu=6.0, b_wall=30.0`): `WATCHDOG_CPU_LIMIT`, `gc_pid=724`, `orphan_alive=False`, `reaped=2`, `dir=1.656 + desc=5.273 = child=6.929`, `pmon=1.751`, `comb=8.680 ms` (`wall=8.559 ms`, `ok=False`). | **`VALIDATOR_SEMANTIC_CONFLICT`** (`HC1`: frozen `M4a/M4b` expect `>=9 ms` / `>=15 ms` CPU under `max_cpu_ms=5/6 ms`; live CPU watchdog preempts cleanly with zero orphan leak). |
| **`M5`** | **`FAIL`** | `ep1..3=11.65/10.99/10.85 ms`, `ep4=6.72 ms` (`child=5.423`), `ep5=2.04 ms`, `ep6_sleep=2.71 ms` (`child=1.027, pmon=1.685`), `ep7=1.93 ms`, `ep8=6.69 ms` (`child=5.453`); `sum=53.58 ms` vs `OS_total=57.24 ms` (`ratio=0.936`, `conservation_ok=True`, `ep5/6/7_clean=True`). Only `ep4/ep8 < 10.0 ms` failed. | **`VALIDATOR_SEMANTIC_CONFLICT`** (`HC1`: `ep4/ep8` set `max_cpu_ms=5.0, max_wall_ms=20.0` while expecting `10..26 ms` spin; zero `RUSAGE_CHILDREN` double-counting confirmed). |
| **`M6`** | `PASS` | `max_outer_wall=13.39 ms <= 15.5 ms`, `max_report_diff=0.511 ms` (`0.399–0.511 ms` across 6 kills), `respawn_ok=True`. | — (Note: `0.40–0.51 ms` `outer - reported` wall gap provides unwrapped baseline for Track 2 setup/teardown analysis.) |
| **`M7`** | `PASS` | `below=3.0258 ms`, `band=5.1067 ms` (`strict=True, tol=False`), `above=6.0337 ms`, `wall_ortho` (`cpu=0.0838 ms, wall=8.6371 ms`). | — |
| **`M8`** | `PASS` | `utf8_ok=True`, `out_bytes=31 (>16)`, `output_byte_overrun=True`, `output_truncated=False` (zero adapter truncation). | — |
| **`M9`** | `PASS` | `RLIMIT_AS=384 MiB` containment (`contained=True`, `recovered=True`, `rss=34.23 MB`). | — |
| **`M10`** | `PASS` | All 6 historical R2 `4 ms` stress prompts (`100k_char=3.708 ms`, `18k_noisy=3.753 ms`, `unsolvable_cubic=3.737 ms`): `0` tolerance overruns; B7 `seed=42`: `15/15` abstain, `0` tol overruns. | — |

---

## 5. Track 2 (`SUPPLEMENT_S1_S4`) Section-by-Section Empirical Findings, OS Observer Comparison & Five-Class Attribution

### 5.1 Forensic Decomposition of the Independent OS Observer Discrepancy (`pmon_gap` vs `wall_gap`)
Across ALL **40/40** Track 2 `SUBPROCESS_ISOLATED` trials (`S1` 20 + `S2` 6 + `S3` 10 + `S4` 4) and ALL **4/4** `IN_PROCESS` trials:
- **Exact `int ns` Conservation**: **`44 / 44` (`100%`)** exact 0-ns conserved (including strengthened S4b `IN_PROCESS` check).
- **Child-Tree Kernel CPU Accuracy (`measured_cpu_ns` vs independent fresh-host `RUSAGE_CHILDREN`)**: **`40 / 40` (`100%`)** matched (`0.000 ms` diff on `35/40` trials, `0.001 ms` = 1 μs `rusage timeval` step on `5/40` trials).
- **Orphan & Cleanup Safety (`PR_SET_CHILD_SUBREAPER` Outer Observer)**: **`44 / 44` (`100%`)** `zero_orphans = True`, `observer_fallback_cleanup_used = False`, `escaped_orphan_cpu_ms = 0.0`.
- **Why `pmon_matches_os = 0/40` and `wall_matches_os = 0/40` (causing `S1 = FAIL` and `S2 = FAIL`)**:
  - Across all 40 subprocess trials, `pmon_gap = indep_host_self_cpu_ns - parent_monitor_cpu_ns` was `1.680–8.145 ms` (median **`2.038 ms`**), and `wall_gap = indep_window_wall_ns - measured_wall_ns` was `1.620–8.054 ms` (median **`2.082 ms`**), with **`wall_gap - pmon_gap` tightly locked in `[-0.091, +0.094] ms` (median `+0.008 ms`)**!
  - Even on **`IN_PROCESS`** (`floor_fast_inproc`, no subprocesses, no `SubprocessIsolatedRunner()`), `indep_host_self` was `0.796–1.597 ms` and `indep_wall` was `0.791–1.583 ms` while A02 reported `0.013–0.019 ms`!
  - **Exact Two-Factor Root Cause (Verified from Source + Track 1 Unwrapped Baseline)**:
    1. **`ADAPTER_DEFECT` (Track 2 Observer Window Mismatch, `~1.2–1.6 ms` median)**: `run_ic01_b_track2_s1_s4.py:157-168, 434-452` forks a fresh `a02_host` per trial and places post-fork Copy-On-Write first-touch faults + `SubprocessIsolatedRunner()` + `EpisodeBudgetSpec` + `.to_dict()` INSIDE `clk0..clk1 / wall0..wall1`. (Plus one WSL2 scheduling jitter outlier `spin_c5_w25#0` at `8.15 ms` -> **`PLATFORM_LIMIT`**.)
    2. **`PRODUCTION_DEFECT` (A02 Unmetered Per-Episode Setup/Teardown Window Exclusion, `~0.40–0.51 ms/episode` verified unwrapped in Track 1 `M5`/`M6`)**: In `eb5bf8b:resource_meter_r3.py:1030-1060, 1317-1334`, A02 executes `read_proc_self_memory_bytes()` × 2, `sched_getaffinity`/`sched_setaffinity` × 2, `prctl(PR_SET_CHILD_SUBREAPER)` × 2, `_read_direct_children(my_pid)`, `os.pipe()` × 2, and record construction **OUTSIDE** `parent_cpu0_ns..parent_cpu1_ns` and `wall0_ns..t_reaped_ns` (`M5`: `(57.235 - 53.583) / 8 = 0.457 ms/ep`; `M6`: `0.399–0.511 ms/ep`!).

### 5.2 Section-by-Section Summary (`S1–S4`) & Empirical Evaluation of `HC1–HC4`

| Section / Hypothesis | Pre-Registered Status | Key Empirical Numbers | Five-Class Attribution |
| :---: | :---: | :--- | :--- |
| **`S1` (`HC1`)** | **`FAIL`** | Functional checks ALL PASS (`spin_cpu_watchdog_triggers_ok=True`, `wall_timeout_trigger_ok=True`, `normal_completion_ok=True`, CPU staircase monotonic `4 -> 4.5315 ms`, `12 -> 12.6545 ms`, `20 -> 20.6370 ms`, `child_diff_ms == 0.000 ms` on `20/20`, `zero_orphans=20/20`). Failed ONLY on `all_os_truth_matched=False` (`pmon_gap` `1.72–8.15 ms`, `wall_diff` `1.72–8.05 ms` vs `<= 1.20 ms`). Note: diagnostic spin overshoot `+0.48 to +1.13 ms` is NOT auto-labeled `PRODUCTION_DEFECT`. | **`ADAPTER_DEFECT`** (Track 2 observer window) + **`PRODUCTION_DEFECT`** (`~0.4–0.5 ms/ep` A02 setup/teardown outside timers) + **`PLATFORM_LIMIT`** (`8.1 ms` WSL2 jitter spike). |
| **`S2` (`HC2`)** | **`FAIL`** | Full wall-sleep scaling curve (zero duplicate runs): `6 ms` reused CSV (`child=1.11–1.27`, `pmon=1.56–2.06`, `comb=2.78–3.32 ms`); `10 ms` S2 (`child=1.16–1.25`, `pmon=2.25–2.46`, `comb=3.50–3.62 ms`); `15 ms` reused M5 (`child=1.03`, `pmon=1.68`, `comb=2.71 ms`); `25 ms` reused M3 (`child=1.13`, `pmon=3.24`, `comb=4.37 ms`); `40 ms` S2 (`child=1.17–1.26`, **`pmon=4.99–5.35 ms`**, `comb=6.25–6.51 ms`); `12 ms` normal sleep (`child=1.44–1.51`, `pmon=2.41–2.49`, `comb=3.85–4.00 ms`). `child_matches_os=6/6` (`0.000 ms`), `sleep_kill_child_cpu_low=True`, failed ONLY on `pmon_gap`/`wall_diff` (`1.62–2.20 ms`). | **`ADAPTER_DEFECT`** (Track 2 observer window) + **`PRODUCTION_DEFECT`** (unmetered A02 setup/teardown + linear `/proc` polling parent overhead scaling to `5.35 ms` at `40 ms` wall). |
| **`S3` (`HC3`)** | **`PASS`** *(critical live-watchdog `PRODUCTION_DEFECT` exposed in raw telemetry & `RESOURCE_CONTROL`!)* | **`S3a`** (3-gen normal): `child=16.946 / 16.540 ms` (`diff=0.000 ms`), `comb=20.303 / 19.495 ms` (`#0` combined breaches `20.0 ms`).<br>**`S3b`** (4×2ms sequential exited grandchildren): `wait4` exact (`diff <= 0.001 ms`), `zero_orphans=True`, **YET** `c4_w40` burned **`child=10.864 / 8.069 ms` (`comb=13.979 / 10.442 ms`)** while `wd_last=4.109 / 4.051 ms`, and `c5_w40` burned **`child=12.844 / 11.650 ms` (`comb=17.197 / 14.524 ms`)** while `wd_last=5.075 / 5.201 ms`!<br>**`S3c_1`** (single-fork `setsid()`): `WATCHDOG_CPU_LIMIT` at `child=4.656 / 4.602 ms` (`dir=1.29/1.10 + desc=3.37/3.51`), `reaped=2`, `diff=0.000 ms`, `watched_pids=DEAD`, `fallback=False`.<br>**`S3c_2`** (double-fork `setsid()`): `zero_orphans=True`, `watched_pids=DEAD`, `fallback=False`, `wait4` exact (`diff=0.001 ms`), **YET terminated by `WATCHDOG_WALL_LIMIT` (`21.45 / 21.14 ms`) instead of CPU limit**, burning **`child=18.728 / 19.039 ms` (`4.7×` the `4.0 ms` CPU budget!!)** while `wd_last` stayed stuck at **`2.019 / 2.120 ms`**! | **`PRODUCTION_DEFECT`** (two live-watchdog blind spots in `resource_meter_r3.py:1210`: (1) `clock_getcpuclockid(pid)` misses CPU of already-exited/reaped short-lived grandchildren in `S3b`; (2) live poll scans only `[c_pid] + _collect_descendant_pids(c_pid)` and fails to scan reparented subreaper children under `my_pid`, allowing `S3c_2` double-fork `setsid()` to bypass CPU limit until wall timeout). Post-mortem cleanup & `wait4` accounting succeeded (`0` orphans). |
| **`S4` (`HC4`)** | **`FAIL`** | **`S4a`**: `all_records_exact_ns_conserved=True` (`44/44`), `all_dual_overrun_formulas_exact=True` (`44/44`); `3` child-vs-combined overrun divergences (`s3a#0`, `floor_fast_subproc_c2_w8#0..1`).<br>**`S4b`** (zero-work floor): `IN_PROCESS` = `0.013–0.019 ms` (`0` overruns, `exact_ns_conserved=4/4`); `SUBPROCESS_ISOLATED` `2ms/8ms` = `child 1.369/1.469 + pmon 1.270/1.248 = combined 2.639/2.717 ms` (**100% `2/2` breach `2.0 ms` formal budget!**); `4ms/12ms` = `combined 2.630/2.585 ms` (`~65%` of budget consumed before inference).<br>**`S4c`** (`evaluate_suite_full_population`, `learn_calib=64.8 ms`, `N=6`): `IN_PROCESS` exact (`11.4732 == 11.4732 ms/ep`); **`SUBPROCESS_ISOLATED`** reported **`amortized_cpu_ms_per_episode = 12.8758 ms/ep`** (child-only) vs **`expected_combined = 14.0751 ms/ep`** — **omitting `1.1993 ms/ep` (`7.196 ms / 6 ep`) of `parent_monitor_cpu_ns`** while `combined_tolerance_cpu_overruns = 2` vs `tolerance_cpu_overruns_child = 0`! | **`PRODUCTION_DEFECT`** (`resource_meter_r3.py:1550` omits `parent_monitor_cpu_ns` from `amortized_cpu_ms_per_episode` in `SUBPROCESS_ISOLATED`, directly failing `S4`; plus `~1.2 ms` parent monitor floor) + **`PLATFORM_LIMIT`** (`~1.37–1.47 ms` Linux/WSL2 `os.fork` + IPC child floor makes `2.0 ms` subprocess budget physically infeasible). |

---

## 6. File Change Statistics & Scope Audit

- **R1 Erratum Commit (`7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`)**: `4` technical files changed/added (`3` modified under `ic01_b/src/`, `1` added `ic01_b/PRE_REGISTRATION_SUPPLEMENT_ERRATUM.md`).
- **R1 Result Commit (`R1_RESULT_COMMIT`)**: `12` new files added under `ic01_b/r1/` (`8` data files + `3` log files + `1` report `IC01_B_R1_REPORT.md`) + `3` existing delivery indices updated append-only/regenerated (`STATE.md`, `REPRODUCE.md`, `SHA256SUMS`) = **`15` files touched in `R1_RESULT_COMMIT`** (`19` distinct files across R1 two-commit pair; `0` bytes changed on `R1_ERRATUM_COMMIT` technical files, `0` bytes changed on `55dd9ad` 4 frozen files, `0` bytes changed on `fab9bf6` original supplement, `0` bytes changed on `6e4525f` original failure files).
- **Total Files under `rounds/gen21-r3/validation/`**: `29` total files (`28` entries verified in `SHA256SUMS` + `SHA256SUMS` itself).
- **Branch Ownership**: `100%` of files modified since `ce279d2560811275d3dceede29020d95a53fccff` lie strictly inside `rounds/gen21-r3/validation/`.

---

## 7. Governance Stop & Handoff to GPT Independent Scientific Review

- **All R1 executions are complete (`1×` Smoke, `1×` Track 1, `1 batch` Track 2) and halted cleanly.**
- **No A02 repair executed; no formal `A/B/C/D` blind testing started; no Gen-22, H01, Product Agent, Ω-Q, or manufacturing activity started.**
- **Unchanged Scientific Gates**: `G4 FAIL`, `H01 HOLD`, `Ω-LPM-R2 NOT FROZEN`, `A02 extra_repair_quota_approved = false`, `A03 R1 erratum quota = 1/1 (exhausted)`.
- Ready for **GPT** independent scientific audit and user decision.
