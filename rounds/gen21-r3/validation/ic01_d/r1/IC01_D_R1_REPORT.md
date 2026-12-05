# PROJECT Ω / Ω-H V3.0｜Gen-21-R3-IC01-D-R1 Targeted D05.3 Verification Report

- **Task ID**: `Gen-21-R3-IC01-D-R1` (Targeted Completion of Unexecuted `D05.3` Only)
- **Window / Role**: `A03` (Independent Verification & Blind Falsification)
- **Branch**: `agy/v3-a03-validation`
- **Starting HEAD (Frozen IC01-D Result)**: `3c967bc13f3d00d35163eed3142502be16b03d48`
- **R1 Pre-Registration Commit (`D_R1_PREREG_COMMIT`)**: `64b98b790916ed7c66b44490b1eb7cf67cdb7d03` (**0 bytes modified post-freeze**)
- **Target Locked A02 Commit**: `3af4d9027465843081bcf205e14ac95c87e32b86` (`omega_metering_r3_v1.1`, `resource_meter_r3.py` SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5`, `34/34` `SHA256SUMS` verified in read-only `git archive`)
- **Historical Frozen Anchors (All `0` Bytes Modified)**:
  - Original IC01-D Pre-Registration (`44751d838d2f309f46a77d04d3dc598447a9bac2`, including `ic01_d/src/run_ic01_d_suite.py` SHA256 `a6d3fbde...`)
  - Original IC01-D Results (`3c967bc13f3d00d35163eed3142502be16b03d48`: `IC01_D_REPORT.md`, all 87-trial logs/CSVs/recomputations)
  - Historical `ic01_b/` directory & A06 shared locks (`5ee825a8`, `7994c577`)
  - Stage-1 Immutable 4-Blob Anchor (`55dd9adbd71fe36fa02d444ad22b7577d60adb0c`; `blind_suite_r3.py` & `analyze_r3_results.py` hash-only verified, never read/executed/packaged)
- **Governance & Non-Substitution Rule**: This targeted run completes **ONLY `D05.3`**. Zero historical experiments (`D03`, `D04`, `D05.1`, `D05.2`, `D06/M1–M10`, 87 trials) were re-run, and **no historical failure is overwritten**. **GPT** retains independent scientific review & gate adjudication; **`G4` does NOT auto-pass**. Inherited **`G1–G3 PARTIAL`**, **`G4 FAIL`**, **`Ω-LPM-R2 NOT FROZEN`**, **`H01 HOLD`** remain strictly unchanged (historical maturity reference: `Ω 25%` / `Ω-H 5%` / overall `15%`).

---

## 1. Final Adjudication Summary (R1 Targeted `D05.3` + Preserved Historical Verdicts)

| Scope / Key | Verdict | Exact Basis |
| :--- | :---: | :--- |
| **`IC01-D-R1` Startup Smoke (`--smoke`)** | **`PASS` (`8/8`)** | `exit_code=0` (`1.0337 s`). Verified locked anchors, `--out-dir` writability & `fsync`, static CLI contract (positive `--out-dir` + negative missing `--out-dir` rejected `rc=2`), `IncrementalEpisodeSink` crash-survival self-test (`2/2` rows survived simulated crash), isolated worker cgroup v2 delegation (`SYSTEMD_USER_DBUS_ZERO_FORK`, `rusage_children_delta=0 ns`), outer observer outside worker cgroup, `0` residual `ep_*` cgroups. |
| **`D05.3` Core Ledger (`2×6` + Conservation + Amortization)** | **`PASS` (`12/12`)** | `12/12` episodes executed & immediately persisted (`flush()+fsync()`) to raw JSONL & CSV. Exact `0 ns` conservation, `0` schema/partition/API mismatches, `12/12` independent OS truth agreement (`os_ok=True`), exact combined & child-only amortization parity with A02 API, `learn_calib` strictly `0` in all 3 partition views. |
| **`D05.3` Empty Batch (`N=0`)** | **`PASS`** | Both `FullPopulationLedger` and direct `aggregate_records([], learn_calib_cpu_ms=64.8)` report `amortization_valid=False`, `EMPTY_BATCH_NO_VALID_ESTIMATE`, and `None` means/amortized rates (never `0.0`). |
| **`D05.3` Negative Controls (`15` checks)** | **`PARTIAL` (`11/11` Ledger PASS; `0/4` Direct `aggregate_records` FAIL)** | `FullPopulationLedger.record()` & `aggregate_records(learn_calib)` rejected **`11/11`** invalid inputs (`bool`, negative int, broken conservation, `cpu_is_estimated=True`, bad mode, missing fields, negative/bool/NaN/Inf `learn_calib`). However, standalone direct **`aggregate_records([corrupted_rec])`** bypassed record validation on **`4/4`** malformed records (`broken_conservation`, `bool_as_int`, `negative_int`, `cpu_is_estimated=True`) — empirical **`PRODUCTION_DEFECT`** (public API defense-in-depth omission at `resource_meter_r3.py:2089-2126`). |
| **`D05.3` Overall Targeted Verdict** | **`PARTIAL` (`LEDGER_PASS / DIRECT_AGG_UNVALIDATED`)** | Closes the IC01-D `ADAPTER_DEFECT` gap (`0` executed -> `12/12` executed + `N=0` + `15` controls); `FullPopulationLedger` path 100% verified; standalone `aggregate_records()` invariant gap documented honestly. |
| **Preserved Historical `D05.1`** | **`PASS`** *(unchanged)* | From IC01-D (`3c967bc`): A02 50 directed + old/new 87 CSVs 100% consistent. Not re-run. |
| **Preserved Historical `D05.2`** | **`FAIL` (`5/7 PASS`)** *(unchanged)* | From IC01-D (`3c967bc`): `test_04:L241` (`PLATFORM_LIMIT/UNRESOLVED`), `test_05:L280` (`VALIDATOR_SEMANTIC_CONFLICT`). Not re-run. |
| **Preserved Historical `D03` / `D04` / `D06` (`M1–M10`)** | **`PARTIAL` / `FAIL` / `FAIL (7/10)`** *(unchanged)* | From IC01-D (`3c967bc`): `PRODUCTION_BUDGET=FAIL (45/50)`, `FINAL_RESOURCE_CONTROL=FAIL`, `ORIGINAL_M1_M10=FAIL (BLOCKED, 7/10)`. Not re-run. |
| **`RESOURCE_CONTROL` / Scientific Gates** | **`NOT_EVALUATED_BLIND` / `G4 FAIL`** *(unchanged)* | Formal `A/B/C/D` blind NOT executed; `G1–G3 PARTIAL`, `G4 FAIL`, `Ω-LPM-R2 NOT FROZEN`, `H01 HOLD`. |

---

## 2. Validator Fix, Per-Episode Persistence & Execution Receipt

- **Root Cause Fixed Without Touching Frozen Code**:
  - In IC01-D, frozen `ic01_d/src/run_ic01_d_suite.py:684` spawned `--d05-3-worker` without `--out-dir` (marked `required=True` at L706 -> `rc=2` at L911).
  - R1 kept `run_ic01_d_suite.py` **0 bytes modified** (verified SHA256 `a6d3fbde...`) and implemented independent incremental validator [run_ic01_d_r1_d05_3.py](file:///d:/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/ic01_d/r1/src/run_ic01_d_r1_d05_3.py) (with reference diff [d05_3_fix_reference.diff](file:///d:/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/ic01_d/r1/src/d05_3_fix_reference.diff)):
    1. `build_worker_cmd()` always passes `--out-dir` explicitly and enforces `--out-json` inside `--out-dir`.
    2. `run_static_cli_contract_check()` verifies both positive argument parsing AND negative rejection (`rc=2`) when `--out-dir` is omitted.
    3. `IncrementalEpisodeSink` persists EVERY completed episode immediately via `flush() + os.fsync()` to BOTH `ic01_d_r1_d05_3_episodes_raw.jsonl` and `ic01_d_r1_d05_3_episodes.csv`, plus atomic phase checkpoints (`temp + fsync + os.replace`) in `data/checkpoints/`.
- **Execution & Exclusive Lock Receipt (`ic01_d_r1_execution_receipt.json`)**:
  - Environment: `Ubuntu 24.04.5 LTS`, `Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`, Conda `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`), 5 single-thread BLAS env vars + `PYTHONDONTWRITEBYTECODE=1`.
  - Lightweight Smoke (`1×`): `2026-12-05T06:40:19Z`–`06:40:21Z`, `exit_code=0`, `8/8 PASS`.
  - Exclusive Lock (`flock -n /tmp/omega_v3_shared/heavy_bench.lock`, re-initialized cleanly after WSL restart): acquired `2026-12-05T06:41:04Z`, held across single formal D05.3 run (`1×`, `exit_code=0`, `12/12` episodes persisted, `0.8631 s`), cleanly released `2026-12-05T06:41:05Z` (`HOLDER=IDLE`). Zero retries.

---

## 3. Complete Per-Episode Raw Telemetry (`2×6 = 12` Persisted Episodes)

Budget: `4.0 ms` CPU / `12.0 ms` wall / `64 B` output / `0.20 ms` CPU tol / `0.50 ms` wall tol / `384 MiB` `RLIMIT_AS` / `headroom = 0.0`, `seed = 42`, `learn_calib_cpu_ms = 64.8 ms`.

| `#` | Phase / Mode | Tag (`Category`) | Outcome (`Term Reason`) | `ch` (`ms`) | `pm` (`ms`) | `cb` (`ms`) | `w` (`ms`) | `indep_cb` (`ms`) | `gap_cpu` (`ms`) | `c_strict` / `c_tol` | `os_ok` |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `1` | `IN_PROCESS` | `ok` (`D05_Solvable`) | `CORRECT` (`NORMAL`) | `0.0032` | `0.0000` | `0.0032` | `0.0031` | `0.1468` | `+0.1436` | `F / F` | `True` |
| `2` | `IN_PROCESS` | `wrong` (`D05_Solvable`) | `WRONG` (`NORMAL`) | `0.0051` | `0.0000` | `0.0051` | `0.0047` | `0.2320` | `+0.2269` | `F / F` | `True` |
| `3` | `IN_PROCESS` | `abstain` (`D05_Solvable`) | `ABSTAIN_SOLVABLE` (`NORMAL`) | `0.0055` | `0.0000` | `0.0055` | `0.0052` | `0.2566` | `+0.2511` | `F / F` | `True` |
| `4` | `IN_PROCESS` | `crash` (`D05_Solvable`) | `RUNTIME_EXCEPTION` (`RUNTIME_EXCEPTION`) | `0.8374` | `0.0000` | `0.8374` | `0.8372` | `1.1336` | `+0.2961` | `F / F` | `True` |
| `5` | `IN_PROCESS` | `coop_overrun` (`D05_Solvable`) | `ABSTAIN_SOLVABLE` (`COOPERATIVE_BUDGET_ABSTAIN`) | `5.0220` | `0.0000` | **`5.0220`** | `5.0215` | `5.2855` | `+0.2635` | **`T / T`** | `True` |
| `6` | `IN_PROCESS` | `b7_delayed` (`B7_Unidentifiable`) | `UNIDENTIFIABLE_ABSTAIN` (`NORMAL`) | `1.0108` | `0.0000` | `1.0108` | `1.0106` | `1.2379` | `+0.2270` | `F / F` | `True` |
| `7` | `SUBPROCESS` | `ok` (`D05_Solvable`) | `CORRECT` (`NORMAL`) | `1.8700` | `2.1709` | **`4.0409`** | `4.0825` | `4.1633` | `+0.1224` | **`T / F`** | `True` |
| `8` | `SUBPROCESS` | `wrong` (`D05_Solvable`) | `WRONG` (`NORMAL`) | `1.4380` | `2.3315` | `3.7695` | `3.7806` | `3.9412` | `+0.1717` | `F / F` | `True` |
| `9` | `SUBPROCESS` | `abstain` (`D05_Solvable`) | `ABSTAIN_SOLVABLE` (`NORMAL`) | `1.3440` | `1.9812` | `3.3252` | `3.3290` | `3.4400` | `+0.1148` | `F / F` | `True` |
| `10` | `SUBPROCESS` | `crash` (`D05_Solvable`) | `RUNTIME_EXCEPTION` (`RUNTIME_EXCEPTION`) | `2.2730` | `1.8664` | **`4.1394`** | `4.2298` | `4.2521` | `+0.1127` | **`T / F`** | `True` |
| `11` | `SUBPROCESS` | `hardkill` (`D05_Solvable`) | `TIMEOUT_KILLED` (`WATCHDOG_CPU_LIMIT`) | `2.2240` | `2.6624` | **`4.8864`** | `4.8898` | `4.9928` | `+0.1064` | **`T / T`** | `True` |
| `12` | `SUBPROCESS` | `b7_delayed` (`B7_Unidentifiable`) | `UNIDENTIFIABLE_ABSTAIN` (`NORMAL`) | `2.4510` | `1.8199` | **`4.2709`** | `4.2753` | `4.3845` | `+0.1136` | **`T / T`** | `True` |

*Key Secondary Observation on `#7`, `#11`, `#12` (Corroborating IC01-D Boundary Audit)*:
- `#11` (`SUBPROC_HARDKILL`): `trigger_observed_combined_cpu_ns = 4,021,978` (`1,775,839` child + `2,246,139` parent -> `+0.022 ms` obs overshoot), `post_trigger_tail = +0.864 ms`, `termination_latency = 0.6575 ms`, `final = 4.8864 ms` (`combined_tolerance_cpu_overrun = True` under `headroom = 0.0`).
- `#7` (`D05:OK`, near-zero work) hit `4.0409 ms` (strict overrun on first subprocess episode), and `#12` (`D05:B7_DELAYED`, `1.0 ms` actual CPU burn) reached `4.2709 ms` (`combined_tolerance_cpu_overrun = True`) — independently confirming that under WSL2 fork-per-episode + cgroup v2, a `4.0 ms` budget has almost zero usable task headroom once `~2.2–3.3 ms` baseline overhead is paid!
- Notice all 6 `SUBPROCESS_ISOLATED` episodes had `strict_cpu_overrun = False` (child-only `1.344–2.451 ms`) while `combined_strict_cpu_overruns = 4` and `combined_tolerance_cpu_overruns = 2` — confirming why combined accounting is indispensable.

---

## 4. Independent Full-Cost & Amortization Recomputation (Directly From Persisted JSONL)

Recomputed independently from persisted [ic01_d_r1_d05_3_episodes_raw.jsonl](file:///d:/ai新架构及算力硬件开发/OMEGA_A03/rounds/gen21-r3/validation/ic01_d/r1/data/ic01_d_r1_d05_3_episodes_raw.jsonl) (SHA256 verified in `ic01_d_r1_d05_3_cost_recomputation.json`, **0 mismatches** with A02 `FullPopulationLedger.assert_conservation()`):

| Cost Component / Metric | `IN_PROCESS` (`N = 6`) | `SUBPROCESS_ISOLATED` (`N = 6`) | Independent Verification |
| :--- | :---: | :---: | :--- |
| **Learning / Calibration Cost (`learn_calib`)** | `64,800,000 ns` (`64.8000 ms`) | `64,800,000 ns` (`64.8000 ms`) | Exact match; **`0` in all 3 partition breakdowns** (no double-counting) |
| **A02 Metered Child / Task CPU (`Σ measured_cpu_ns`)** | `6,884,084 ns` (`6.8841 ms`) | `11,600,000 ns` (`11.6000 ms`) | `direct=11,600,000`, `desc=0` (subproc); `self=6,884,084`, `direct=0` (inproc) |
| **A02 Parent Monitor CPU (`Σ parent_monitor_cpu_ns`)** | `0 ns` (`0.0000 ms`) | `12,832,313 ns` (`12.8323 ms`) | **52.5%** of subprocess episode combined CPU |
| **A02 Combined Episode CPU (`Σ combined_cpu_ns`)** | `6,884,084 ns` (`6.8841 ms`) | `24,432,313 ns` (`24.4323 ms`) | Exact `0 ns` conservation (`measured + pmon == combined`) |
| **A02 Episode Wall Time (`Σ measured_wall_ns`)** | `6,882,333 ns` (`6.8823 ms`) | `24,586,925 ns` (`24.5869 ms`) | Exact match with `by_category`, `by_outcome_class`, `by_task_domain` |
| **Independent Outer OS Bracket (`Σ indep_combined_ns`)** | `8,292,346 ns` (`8.2923 ms`) | `25,173,846 ns` (`25.1738 ms`) | `indep_child=11,603,000 ns` (`+0.003 ms` diff over 6 eps), `os_ok=12/12` |
| **Outer Invocation Wrapper Overhead (`indep - A02`)** | `+1,408,262 ns` (`+1.4083 ms`, `~0.235 ms/ep`) | `+741,533 ns` (`+0.7415 ms`, `~0.124 ms/ep`) | Strict Python/clock wrapper delta outside A02 bracket |
| **One-Time `runner_init` Cost (Separated)** | `N/A` | `3,628,526 ns` (`3.6285 ms`) CPU / `27.8905 ms` wall | `SYSTEMD_USER_DBUS_ZERO_FORK`, `rusage_children_delta=0 ns`; `N=6/10/50/100/465` CPU amort: `0.6048 / 0.3629 / 0.0726 / 0.0363 / 0.0078 ms/ep` |
| **Total Amortized Combined (`Σ comb + learn`)** | `71,684,084 ns` | `89,232,313 ns` | Exact integer match with A02 API |
| **Primary Amortized Combined (`ms/ep`)** | **`11.9473 ms/ep`** | **`14.8721 ms/ep`** | Exact 4-decimal parity with A02 `amortized_cpu_ms_per_episode` |
| **Diagnostic Amortized Child-Only (`ms/ep`)** | `11.9473 ms/ep` | `12.7333 ms/ep` | Exact 4-decimal parity with A02 `amortized_child_only_cpu_ms_per_episode` |
| **Outer Gross Diagnostic Amortized (`ms/ep`)** | `12.1821 ms/ep` | `14.9956 ms/ep` (`15.4768` incl. `runner_init` at `N=6`) | External gross diagnostic (never replaces A02 API value) |
| **Overruns (`child strict/tol` vs `comb strict/tol`)** | `1 / 1` vs `1 / 1` | `0 / 0` vs `4 / 2` | `0` wall overruns, `0` output byte overruns |

- **Empty Batch (`N = 0`, `learn = 64.8 ms`)**: `total_episodes = 0`, `learn_calib_cpu_ns = 64,800,000`, `amortization_valid = False`, `amortization_basis = "EMPTY_BATCH_NO_VALID_ESTIMATE"`, all means and amortized rates = `None` (both `FullPopulationLedger` and direct `aggregate_records([])` identical).

---

## 5. Negative Controls (`15` Non-Timed Checks) & Five-Class Attribution

### 5.1 Negative Controls Matrix
- **Contract Controls (`11/11` REJECTED — PASS)**:
  - `aggregate_records([], learn_calib_cpu_ms=...)`: rejected `-1.0`, `True`, `NaN`, `Inf` (`ValueError`).
  - `FullPopulationLedger().record(...)`: rejected `bool`-as-`int` (`measured_cpu_ns=True`), negative `int` (`-5`), broken conservation (`3166 != 3165 + 0`), `cpu_is_estimated=True`, invalid `execution_mode="INVALID_MODE"` (`ValueError`), and missing-field object (`AttributeError`).
  - Direct `aggregate_records([_MissingFieldObj()])`: raised `AttributeError`.
- **Direct `aggregate_records()` Record-Invariant Boundary (`0/4` REJECTED — EMPIRICAL GAP)**:
  - Calling public `rm.aggregate_records([corrupted_rec])` directly without passing through `FullPopulationLedger.record()` **did NOT raise** on:
    1. `direct_agg_on_broken_conservation` -> silently returned `total_measured_cpu_ns=3165, total_combined_cpu_ns=3166`
    2. `direct_agg_on_bool_as_int` -> silently summed `True` as `1` (`total_measured_cpu_ns=1`)
    3. `direct_agg_on_negative_int` -> silently summed `-5` (`total_measured_cpu_ns=-5`)
    4. `direct_agg_on_cpu_is_estimated` -> silently returned aggregate dict without rejecting `cpu_is_estimated=True`.

### 5.2 Strict Five-Class Attribution & Open Questions

| Attribution Class | Finding | Record IDs / Checks | Source Lines |
| :--- | :--- | :--- | :--- |
| **`ADAPTER_DEFECT`** *(Closed in R1)* | Original IC01-D `run_ic01_d_suite.py:684` omitted `--out-dir` when spawning `--d05-3-worker` (`rc=2`) and delayed persistence until suite end. Fixed cleanly in independent R1 validator `run_ic01_d_r1_d05_3.py` without altering frozen files. | Historical IC01-D `D05.3` (`BLOCKED` -> R1 `12/12` persisted) | Frozen `ic01_d/src/run_ic01_d_suite.py:684,706`; fixed in `ic01_d/r1/src/run_ic01_d_r1_d05_3.py` |
| **`PRODUCTION_DEFECT`** *(New API Defense-in-Depth Finding)* | Standalone `aggregate_records()` does not invoke `validate_record_conservation()` on input records, silently aggregating broken conservation, `bool`-as-`int`, negative `int`, and `cpu_is_estimated=True` if a caller bypasses `FullPopulationLedger.record()`. | `direct_agg_on_{broken_conservation,bool_as_int,negative_int,cpu_is_estimated}` (`0/4`) | `3af4d902:rounds/gen21-r3/metering/src/resource_meter_r3.py:2089-2126` |
| **`PRODUCTION_DEFECT`** + **`PLATFORM_LIMIT`** *(Corroborating IC01-D)* | Under WSL2 6.18 fork-per-episode + cgroup v2 + `headroom=0.0` at `4.0 ms` budget: `#7` zero-work `ok` hit `4.0409 ms` (strict overrun), `#11` `hardkill` hit `4.8864 ms` (`+0.864 ms` teardown tail), `#12` `b7_delayed` (`1.0 ms` work) hit `4.2709 ms` (`combined_tolerance_cpu_overrun=True`). | `d05_ledger_subproc_s42_D05_Solvable_000_ok`, `..._004_hardkill`, `..._B7_Unidentifiable_And_Adversarial_000_b7_delayed` | `resource_meter_r3.py:1584-1895` |
| **`VALIDATOR_SEMANTIC_CONFLICT`** *(Historical, Unchanged)* | Preserved from IC01-D (`3c967bc`): `M3/M4/M5` and `test_05:L280` legacy child-only / wall-spin assumptions. | Historical `M3/M4/M5`, `test_05` | `audit_a02_metering.py:573-754`, `test_metering_r3_unit.py:280` |
| **`UNRESOLVED`** | (1) Whether next-round A02 revision should add record-level `validate_record_conservation()` inside standalone `aggregate_records()`; (2) All historical IC01-D open questions (`test_04:L241` unprinted `measured_cpu_ms`, `2 ms`/`4 ms` subprocess architecture & native Linux baseline comparison, `METERING_INTERFACE.md:222` doc drift, `G4` gate disposition) remain for **GPT** independent review and user decision. | `direct_agg_*`, historical `test_04`, `D03/D04/D06` | `resource_meter_r3.py:2089`, `test_metering_r3_unit.py:241`, `METERING_INTERFACE.md:222` |

---

**STOPPED FOR GPT INDEPENDENT AUDIT** — `G4` does NOT auto-pass. Zero historical failures overwritten; zero blind execution; zero modifications to A02, original IC01-D frozen files, historical 87-trial evidence, `ic01_b/`, or Stage-1 4 frozen blobs.
