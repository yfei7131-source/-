# PROJECT Ω / Ω-H V3.0｜Gen-21-R3-IC01-D-R1 — Targeted D05.3 Pre-Registration Protocol

- **Task ID**: `Gen-21-R3-IC01-D-R1` (Targeted Remediation & Single Formal Execution of Unexecuted `D05.3` Only)
- **Window / Branch / Starting HEAD**: `A03` | `agy/v3-a03-validation` | `3c967bc13f3d00d35163eed3142502be16b03d48`
- **Causal Freeze Rule**: Committed as **`D_R1_PREREG_COMMIT`** strictly **PRIOR** to any lightweight Smoke or formal `D05.3` run. Zero bytes of `PRE_REGISTRATION_IC01_D_R1.md`, `DEPENDENCY_LOCK_R1.json`, `PREREG_R1_SHA256SUMS`, or `ic01_d/r1/src/*` may be modified after `D_R1_PREREG_COMMIT`.
- **Governance & Gate Posture**: **GPT** performs independent scientific adjudication; **A03 never self-signs scientific gate `PASS`**. `G4` does NOT auto-pass. Inherited **`G1–G3 PARTIAL`**, **`G4 FAIL`**, **`Ω-LPM-R2 NOT FROZEN`**, **`H01 HOLD`** remain unchanged; historical maturity estimate **`Ω 25%` / `Ω-H 5%` / overall `15%`** unchanged.

---

## 1. Unique Scope & Strict Immutability Boundaries

- **Unique Authorized Experiment**: Complete ONLY **`D05.3`** (which had `0` episodes executed in IC01-D due to A03's `ADAPTER_DEFECT` at frozen `ic01_d/src/run_ic01_d_suite.py:684` omitting required `--out-dir` when spawning `--d05-3-worker`).
- **Explicitly Prohibited (Zero Execution)**:
  - Do **NOT** re-run the 87 historical D03/D04 trials, `D05.1`, `D05.2`, `D06` (`M1–M10`), or full IC01-D Smoke.
  - Do **NOT** test A01 M3, A02 new runtime, or formal `A/B/C/D` blind suites.
- **Zero-Byte Immutability Anchors**:
  - Locked A02 under test (`3af4d9027465843081bcf205e14ac95c87e32b86`): `resource_meter_r3.py` SHA256 `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5` (`34/34` `SHA256SUMS` verified in read-only `git archive` export).
  - Original IC01-D pre-registration (`44751d838d2f309f46a77d04d3dc598447a9bac2`), including frozen `ic01_d/src/run_ic01_d_suite.py` (`a6d3fbde...`): **0 bytes modified**.
  - Original IC01-D results (`3c967bc13f3d00d35163eed3142502be16b03d48`): **0 bytes modified**; historical verdicts (`D05.1 PASS`, `D05.2 5/7`, `D03 PARTIAL`, `D04 FAIL`, `D06 / ORIGINAL_M1_M10 FAIL 7/10`, `FINAL_RESOURCE_CONTROL FAIL`, `PRODUCTION_BUDGET FAIL 45/50`) are preserved verbatim and NEVER overwritten by this targeted D05.3 supplement.
  - Stage-1 4 frozen blobs (`55dd9adbd71fe36fa02d444ad22b7577d60adb0c`), `ic01_b/`, and A06 shared locks (`5ee825a8`, `7994c577`): **0 bytes modified** (`blind_suite_r3.py` & `analyze_r3_results.py` hash-only verified; never read, executed, or packaged).

---

## 2. Incremental Validator Architecture & Pre-Execution Safeguards

All fixes live strictly inside `rounds/gen21-r3/validation/ic01_d/r1/src/`:

| File (`rounds/gen21-r3/validation/ic01_d/r1/...`) | Pre-Execution SHA256 | Purpose |
| :--- | :--- | :--- |
| `src/__init__.py` | `bc6750fc02b1441afd8b80bab10f79626ed6a4cb0ee80088f51e03d51c249295` | Package marker |
| `src/run_ic01_d_r1_d05_3.py` | `792f7f59a12465f1f908cf5a103a52e1dda7b312c4f5a75c6577781152952ecb` | Independent incremental D05.3 validator, static CLI/dir checker, crash-safe JSONL+CSV sink, lightweight Smoke, and single formal D05.3 executor |
| `src/d05_3_fix_reference.diff` | `375c3f7455af47e0c64cdf6683f567e249f7ea84f6a4d108b0f812af66c26eb1` | Reference unified diff documenting the original `run_ic01_d_suite.py:684` missing `--out-dir` bug |

- **Bug Fix**: `build_worker_cmd()` always explicitly passes `--out-dir` and enforces that `--out-json` resides within `--out-dir`; `run_static_cli_contract_check()` verifies both positive parsing AND negative rejection (`rc=2`) when `--out-dir` is omitted.
- **Per-Episode Real-Time Persistence (`IncrementalEpisodeSink`)**: Every completed episode immediately appends and calls `flush() + os.fsync()` to BOTH `ic01_d_r1_d05_3_episodes_raw.jsonl` and `ic01_d_r1_d05_3_episodes.csv` before starting the next episode, and each phase writes an atomic checkpoint JSON (`temp + fsync + os.replace`).
- **Outer Observer Isolation**: Outer parent process remains in `0::/non-systemd` (never initializes `SubprocessIsolatedRunner`), auditing zero residual `ep_*` cgroups after worker exit.

---

## 3. Exact Pre-Registered D05.3 Scope, Inputs, Repeat Counts & Failure Rules

### 3.1 Verified Runtime Environment
- OS / Kernel: `Ubuntu 24.04.5 LTS`, `Linux 6.18.58.1-microsoft-standard-WSL2 x86_64`
- Runtime: Conda `omega-rd` — `Python 3.11.2`, `NumPy 2.1.3`
- Fixed Env: `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, `NUMEXPR_NUM_THREADS=1`, `VECLIB_MAXIMUM_THREADS=1`, `PYTHONDONTWRITEBYTECODE=1`
- Cgroup v2: Active `systemd --user` delegation (`zyd:zyd`, `cpu memory pids`, `/run/user/1000/bus`)
- Scratch & Lock: ext4 `/tmp/omega_v3_scratch/A03/ic01_d_r1/`; exclusive non-blocking `flock -n /tmp/omega_v3_shared/heavy_bench.lock`

### 3.2 Exact Two-Step Execution Plan (`1×` Smoke -> `1×` Formal D05.3, Zero Retries)
1. **Lightweight Startup Smoke (`--smoke`, `1×`)**:
   - Verifies locked SHA256 anchors, `--out-dir` writability + `fsync`, static CLI contract (positive + negative missing `--out-dir`), `IncrementalEpisodeSink` crash-survival self-test, and isolated worker startup (`A02 v1.1` load, `SYSTEMD_USER_DBUS_ZERO_FORK` with `rusage_children_delta_during_init_ns == 0`, trivial 1-ep `evaluate_suite_full_population` per mode, `0` residual cgroups).
   - **Failure rule**: If Smoke fails (`rc != 0`), archive full JSON + log and **STOP immediately** (no retry, no formal D05.3).
2. **Single Exclusive-Lock Formal `D05.3` (`--formal`, `1×` under `flock -n /tmp/omega_v3_shared/heavy_bench.lock`)**:
   - Budget (unchanged): `max_cpu_ms = 4.0`, `max_wall_ms = 12.0`, `max_output_bytes = 64`, `cpu_tolerance_ms = 0.20`, `wall_tolerance_ms = 0.50`, `rlimit_as_mb = 384`, `watchdog_headroom_ms = 0.0`, `live_control_basis = "COMBINED_CPU_NS"`.
   - Fixed seed & learning cost: `seed = 42`, `learn_calib_cpu_ms = 64.8` (`64,800,000 ns`).
   - **Phase A (`IN_PROCESS`, `6` fixed episodes, `1×` each)** via A02 `FullPopulationLedger` + `meter_in_process`:
     `D05:OK` (`CORRECT`), `D05:WRONG` (`WRONG`), `D05:ABSTAIN` (`ABSTAIN_SOLVABLE`), `D05:CRASH` (`0.8 ms` burn + `RuntimeError` -> `RUNTIME_EXCEPTION`), `D05:INPROC_OVERRUN` (`5.0 ms` burn -> `ABSTAIN_SOLVABLE` + CPU overrun), `D05:B7_DELAYED` (`1.0 ms` burn, `is_unidentifiable=True` -> `UNIDENTIFIABLE_ABSTAIN`).
   - **Phase B (`SUBPROCESS_ISOLATED`, `6` fixed episodes, `1×` each)** via A02 `FullPopulationLedger` + single initialized `SubprocessIsolatedRunner(live_control_basis="COMBINED_CPU_NS")`:
     `D05:OK`, `D05:WRONG`, `D05:ABSTAIN`, `D05:CRASH`, `D05:SUBPROC_HARDKILL` (`_bounded_spin_forever(450_000_000)` -> `TIMEOUT_KILLED` / `WATCHDOG_CPU_LIMIT`), `D05:B7_DELAYED`. One-time `runner_init` CPU & wall measured separately (never conflated into episode records).
   - **Phase C (`Empty Batch N=0`, `learn_calib_cpu_ms = 64.8`)**: Verify `FullPopulationLedger` and `aggregate_records([])` report `amortization_valid = False`, `EMPTY_BATCH_NO_VALID_ESTIMATE`, and `None` means/amortized rates (never `0.0`).
   - **Phase D (`15` Non-Timed Negative Controls)**:
     - `11` contract controls (`agg_{neg,bool,nan,inf}_learn`, `ledger_reject_{bool_as_int,negative_int,broken_conservation,cpu_is_estimated,bad_mode,missing_fields}`, `direct_agg_on_missing_fields`).
     - `4` direct `aggregate_records()` invariant boundary probes (`direct_agg_on_{broken_conservation,bool_as_int,negative_int,cpu_is_estimated}`), audited honestly to document whether raw `aggregate_records()` validates record invariants without `FullPopulationLedger.record()`.
   - **Phase E (`Independent Cost Recomputation` directly from persisted `ic01_d_r1_d05_3_episodes_raw.jsonl`)**: Independently verify learning cost non-double-counting across all 3 partitions (`by_category`, `by_outcome_class`, `by_task_domain`), actual invocation cost vs outer OS bracket (`CLOCK_PROCESS_CPUTIME_ID`, `RUSAGE_CHILDREN`, `perf_counter_ns`), full resource totals, exact `0 ns` conservation, and combined vs child-only amortization formulas.
   - **Failure rule**: Exactly ONE formal execution is permitted. If any check, episode, or worker step fails, preserve all persisted JSONL/CSV/checkpoint/log evidence intact, classify using the five-class taxonomy (`VALIDATOR_SEMANTIC_CONFLICT` / `ADAPTER_DEFECT` / `PRODUCTION_DEFECT` / `PLATFORM_LIMIT` / `UNRESOLVED`), and **DO NOT RETRY**.
