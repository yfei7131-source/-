# PROJECT Ω — G4-A02-01 Verification & Remediation Report (`REPORT.md`)

- **Task ID**: `G4-A02-01` (Minimal Incremental Correctness Fixes `R1a` + Independent `sleep_kill` Polling Candidate `R1b`)
- **Execution Window / Branch**: `Antigravity A02` | `rd/omega-a02-runtime`
- **Isolated Delivery Directory**: `rounds/gen21-r3/metering/g4_r1/`
- **Locked Input Anchors Verified**:
  - `A02` locked baseline: `b08cccc315ffdb3f4d157460739ddc38012b980a`
  - `v1.1` original source & doc: `3af4d9027465843081bcf205e14ac95c87e32b86`
  - `A03` independent counterexample evidence (`IC01_D_R1_REPORT.md`): `312ce427e7f751ce5d35d9d324e93b42b00233a6`
  - Governance & defect baseline (`DEFECT_MATRIX.csv`, `FILE_OWNERSHIP.md`, `AGENTS.md`): `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d`
- **Governance & Zero-Drift Status**:
  - Original locked `v1.1` (`rounds/gen21-r3/metering/SHA256SUMS` `34/34 OK`), `RT-P01` (`rounds/gen21-r3/metering/rt_p01/SHA256SUMS` `15/15 OK`), and `Gen-21-R2` (`rounds/gen21-r2/SHA256SUMS` `27/27 OK`) remain **0 bytes modified**.
  - `main`, frozen blind suites, and formal governance gates (`G1–G3 PARTIAL`, `G4 FAIL`, `Ω-LPM-R2 NOT FROZEN`, `H01 HOLD`) remain strictly unchanged.
  - Non-timed functional and safety checks only; formal performance benchmarking is deferred to `A03`.

---

## 1. Independent Commits & Exact File Fingerprints (SHA256)

- **Commit 1 (`R1a` — Correctness Fixes Only)**: `e7d449116a2aaea987db4247e4f00a4f0220bba4` (parent `b08cccc315ffdb3f4d157460739ddc38012b980a`)
- **Commit 2 (`R1b` — Independent `sleep_kill` Polling Candidate + `REPORT.md` + `SHA256SUMS`)**: Committed separately on top of `e7d449116a2aaea987db4247e4f00a4f0220bba4` (never mixed with `R1a`; see commit receipt & `SHA256SUMS`).

| Artifact Path | Role | SHA256 |
| :--- | :--- | :--- |
| `rounds/gen21-r3/metering/src/resource_meter_r3.py` | Locked `v1.1` anchor (0-byte untouched) | `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5` |
| `rounds/gen21-r3/metering/METERING_INTERFACE.md` | Locked `v1.1` doc anchor (0-byte untouched) | `a6fb3034850773c5890b3571f4f6330453d33e5b006a3be6775d50db70a531ec` |
| `rounds/gen21-r3/metering/rt_p01/src/persistent_worker_runtime.py` | Locked `RT-P01` anchor (0-byte untouched) | `2c099319d9c6a44865f2a0dc33756fbdc5c0b93608ecef5628cc758eab89e847` |
| `g4_r1/v1_1_candidate/METERING_INTERFACE.md` | `R1a` CWD-013 fixed doc | `4e9399c8dcc96eccb129b937a79c05014a3ed216937acc27b5f0df7b716ae624` |
| `g4_r1/v1_1_candidate/metering_interface_cwd013.patch` | `R1a` CWD-013 minimal unified diff | `21ae9281694d34ab02d18ae2d24db629f1f4e486ad5513bd060502b79fc96256` |
| `g4_r1/v1_1_candidate/resource_meter_r3.py` | `R1a` CWD-025 fixed `v1.1` source | `2dabe6ed1d33a114244ca00598dd4d882e284221c6b41a0eb9aecdb09f7a1f23` |
| `g4_r1/v1_1_candidate/resource_meter_r3_cwd025.patch` | `R1a` CWD-025 minimal unified diff | `05c0e3465f1fa2be6d1e7fadba25326a2886566608e2a761706c705393f895cf` |
| `g4_r1/rt_p01_candidate/rt_p01_r1a_aggregation.patch` | `R1a` RT-P01 aggregation diff (vs `b08cccc`) | `8f2db65cfb1982f338ed60abedf9b35938259cb682492a5bac449826f92f9973` |
| `g4_r1/rt_p01_candidate/rt_p01_r1b_sleep_kill_polling.patch` | `R1b` `sleep_kill` polling diff (vs `e7d4491`) | `a132734fa928638eb55b1e72787da74f9cba9e39018295196820cb46ecde685e` |
| `g4_r1/rt_p01_candidate/persistent_worker_runtime.py` | `R1a + R1b` RT-P01 candidate source | `c56111f620453d566f0c2db6c3290000bc02777e33d4a04ee87acdd77efb1160` |
| `g4_r1/tests/test_g4_r1a_correctness.py` | `R1a` counterexample & negative-control suite | `642a19b570ed9e821e8868133e9e53956a4b299b866b0ba614836078c35cde5d` |
| `g4_r1/tests/test_g4_r1b_sleep_kill_polling.py` | `R1b` non-timed polling safety suite | `7658c102b33e53f07e8fcb0f3110a745e0f792b3daca6fdf337d7a5e7b414034` |

*(Full manifest of all files including logs and `REPORT.md` is sealed in `g4_r1/SHA256SUMS`.)*

---

## 2. Actual Changes & Historical Counterexample Comparison

### 2.1 R1a — Correctness Fixes (`e7d449116a2aaea987db4247e4f00a4f0220bba4`)

| Target | Original Locked Anchor Behavior (FAIL Verified) | R1a Candidate Fix & Behavior (PASS Verified) |
| :--- | :--- | :--- |
| **CWD-013** (`METERING_INTERFACE.md:222`) | Documented `"IN_PROCESS_SELF_CPU_NS"`, conflicting with live `resource_meter_r3.py:1302` `"IN_PROCESS_EXTERNAL_CLOCK"`. | Updated `g4_r1/v1_1_candidate/METERING_INTERFACE.md:222` to `"IN_PROCESS_EXTERNAL_CLOCK"` (`+1/-1` line). Runtime semantics 100% unchanged. |
| **CWD-025** (`resource_meter_r3.py:2089-2126, 2224`) | Standalone `aggregate_records([corrupted_rec])` bypassed `validate_record_conservation()` and silently aggregated 4/4 IC01-D-R1 malformed records (`broken_conservation`, `bool_as_int`, `negative_int`, `cpu_is_estimated=True`). `FullPopulationLedger(learn_calib_cpu_ms=True)` silently coerced `bool -> 1.0`. | Added `_validate_learn_calib_cpu_ms()` (rejects `bool`, non-int/float, `NaN`, `Inf`, `< 0.0` with `ValueError`) in both `aggregate_records()` and `FullPopulationLedger.__init__()`; added `for r in records: validate_record_conservation(r)` inside `aggregate_records()`. All 4/4 IC01-D-R1 counterexamples + missing-field + invalid `learn_calib_cpu_ms` rejected fail-closed; valid batches & `N=0` preserved identically. |
| **RT-P01 `aggregate_rt_p01_records()` & `RtP01Ledger`** (`persistent_worker_runtime.py:2253-2368`) | (1) `learn_calib_cpu_ms`: silently turned `-5.0` and `NaN` into `0`, coerced `True -> 1.0 ms`, crashed `OverflowError` on `Inf`; (2) `runtime_lifecycle`: implicit `int()` coerced `bool`/`float`/`str`, accepted negative values, skipped `total == init + spawn + teardown` check, skipped event-vs-summary & duplicate-event/kill-double-count checks; (3) `runtime_lifecycle=None` silently zero-filled lifecycle ns fields to `0` and claimed `FULL_COMBINED_PLUS_LIFECYCLE...`. | Added `_validate_learn_calib_cpu_ms()`, `validate_runtime_lifecycle()`, and duplicate `(worker_instance_id, worker_episode_index)` detection in `aggregate_rt_p01_records()` and `RtP01Ledger.__init__()`. Strictly enforces exact non-negative `int` (no `bool`/implicit `int()`), checks `total == init + spawn + teardown`, checks per-event conservation, `KILL_RETIRE` `parent_cpu_ns == 0` & `worker_pre_cgroup_cpu_ns == 0` (anti-double-count), no duplicate spawn/retire events, summary-vs-events sum/count consistency, and cross-ledger checks against `records` (`sum(attributed_spawn) <= spawn_ns`, `sum(attributed_teardown) <= teardown_ns`, per-worker `sum(measured) <= lifetime_ep_sum_ns`). |

#### Three-Way Lifecycle Cost Semantics in RT-P01 R1a (Contract-Aligned)
1. **Explicit Zero Cost**: Provided `dict` with all 4 required exact `int` fields equal to `0` (`runtime_init_cpu_ns`, `total_worker_spawn_cpu_ns`, `total_worker_teardown_cpu_ns`, `total_worker_lifecycle_cpu_ns`) and compatible records -> `lifecycle_cost_status = "MEASURED"`, `total_worker_lifecycle_cpu_ns = 0`, `full_lifecycle_amortization_valid = (N > 0)`.
2. **Unknown / Omitted Cost (`runtime_lifecycle=None`)**: Never zero-filled! Returns `lifecycle_cost_status = "UNKNOWN_OMITTED"`, all 4 lifecycle `ns` fields `= None`, `amortized_full_lifecycle_cpu_ms_per_episode = None`, `amortized_cpu_ms_per_episode = None`, `full_lifecycle_amortization_valid = False`; when `N > 0`, `amortized_episode_combined_only_ms_per_episode` and `amortized_child_only_cpu_ms_per_episode` remain populated with `amortization_basis = "LIFECYCLE_UNKNOWN_EPISODE_ONLY_AVAILABLE"`.
3. **Missing Required Field / Malformed Dict**: Provided `runtime_lifecycle` missing any of the 4 required keys or holding `None`/non-int/`bool`/negative/unconserved values -> fail-closed `ValueError`.
4. **Empty Batch (`N = 0`)**: Under all valid `runtime_lifecycle` inputs (`None`, explicit-zero, or measured), `amortization_valid = False`, `full_lifecycle_amortization_valid = False`, `amortization_basis = "EMPTY_BATCH_NO_VALID_ESTIMATE"`, all mean & amortized fields `= None`.

---

### 2.2 R1b — Independent `sleep_kill` Polling Optimization Candidate (`rt_p01_r1b_sleep_kill_polling.patch`)

- **Root Cause Reused from RT-P01 Diagnosis (`diag_sleep_kill_c5_w25` `pmon = 2.64 ms`)**:
  1. On a `5 ms` CPU / `25 ms` wall sleep, `rem_s = min(rem_cpu, rem_wall)` stayed pinned near `~3.8 ms`, multiplying by `0.45` (`~1.7 ms`) throughout the sleep and dropping into `0.1 ms` pre-wall-deadline polling.
  2. POSIX `select.poll(timeout_ms)` takes an integer millisecond timeout (CPython 3.11 rounds sub-ms `0.1 ms` up to `1 ms`), causing both coarse pre-deadline jitter and redundant wakeups.
- **Minimal Candidate Change (`+77/-19` lines in `g4_r1/rt_p01_candidate/persistent_worker_runtime.py`)**:
  1. Track explicit `self._single_cpu_pinned` (`len(os.sched_getaffinity(0)) == 1`).
  2. Extract deterministic `_compute_poll_timeout_s()`:
     - On `single_cpu_pinned=True` (1 core inherited by worker & all descendants, so combined CPU growth rate `<= 1.0 s/s`), when `delta_child_cpu_ns == 0` over the prior interval (`worker_idle=True`):
       - If wall-bound (`rem_wall_s <= rem_cpu_s`), sleep directly up to `min(poll_sleep_coarse_s, max(poll_sleep_fine_s, rem_wall_s))` (eliminating redundant pre-wall-deadline wakeups because even an immediate 100% CPU burst cannot cross `trig_cpu_ns` before `trig_wall_ns`).
       - If CPU-headroom-bound (`rem_cpu_s < rem_wall_s`), use idle backoff `min(rem_cpu_s * 0.80, rem_cpu_s - 0.3 ms)`.
     - Immediately revert to conservative `0.45 * rem_s` -> `poll_sleep_fine_s` upon ANY CPU activity (`worker_idle=False`) OR whenever `single_cpu_pinned=False` (multi-CPU host).
  3. Use microsecond-precision `select.select([worker.sock], [], [], timeout_s)` when `0 <= fd < 1024` (instant IPC wakeup; falls back cleanly to `poller.poll()` if `fd >= 1024`).
  4. Strictly preserves `watchdog_headroom_ms = 0.0`, all budgets, all tolerances, and all schema fields (adds only runtime-local `last_episode_poll_iterations` diagnostic attribute).

---

## 3. Test Commands, Raw Results & Compatibility Impact

All tests executed non-timed in WSL2 `Ubuntu 24.04` (`Linux 6.18.58.1-microsoft-standard-WSL2`, Conda `omega-rd` `Python 3.11.2`, `PYTHONDONTWRITEBYTECODE=1`):

```bash
REPO="/mnt/d/ai新架构及算力硬件开发/OMEGA_A02"
G4="$REPO/rounds/gen21-r3/metering/g4_r1"
PY="/home/zyd/miniforge3/envs/omega-rd/bin/python"
export PYTHONDONTWRITEBYTECODE=1

# 1. R1a counterexample & negative-control suite
"$PY" -u "$G4/tests/test_g4_r1a_correctness.py"

# 2. R1b sleep_kill polling safety & behavioral suite
"$PY" -u "$G4/tests/test_g4_r1b_sleep_kill_polling.py"

# 3. Existing unmodified RT-P01 7 functional tests against g4_r1/rt_p01_candidate
"$PY" -u - "$G4/rt_p01_candidate" "$REPO/rounds/gen21-r3/metering/rt_p01/tests/test_rt_p01_functional.py" <<'PYEOF'
import importlib.util, pathlib, sys
cand_dir, test_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, str(pathlib.Path(test_path).parent))
spec = importlib.util.spec_from_file_location("persistent_worker_runtime", f"{cand_dir}/persistent_worker_runtime.py")
mod = importlib.util.module_from_spec(spec); sys.modules["persistent_worker_runtime"] = mod; spec.loader.exec_module(mod)
tspec = importlib.util.spec_from_file_location("test_rt_p01_functional", test_path)
tmod = importlib.util.module_from_spec(tspec); sys.modules["test_rt_p01_functional"] = tmod; tspec.loader.exec_module(tmod)
tmod.main()
PYEOF
```

| Test Suite | Log File | Outcome | Key Evidence |
| :--- | :--- | :---: | :--- |
| `R1a` Counterexample & Negative Controls | `g4_r1/logs/r1a_correctness.log` | **`PASS` (`3/3` groups)** | CWD-013 orig FAIL -> R1a PASS; CWD-025 4/4 orig FAIL -> 4/4 R1a PASS; RT-P01 orig FAIL -> R1a PASS across all invalid `learn_calib_cpu_ms`, `runtime_lifecycle`, events, duplicates, `KILL_RETIRE` double-count, and 3-way zero/unknown/missing & `N=0`. |
| Unmodified `RT-P01` 7 Functional Tests (on `R1a`) | `g4_r1/logs/r1a_rt_p01_regression.log` | **`PASS` (`7/7`)** | `lifetime_cg_vs_w4_diff = 267 ns`, `8/8` pollution vectors, `S3a/S3b/S3c_1/S3c_2/EscapedDaemon`, `3/3` `OmegaLPMR2` invariance, `0 ns` drift. |
| Unmodified `v1.1` Unit Tests Per-Func Audit (on `R1a`) | `g4_r1/logs/r1a_v11_unit_regression.log` | **`4/7 PASS` (no new regression)** | `test_01, 03, 06, 07` PASS; `test_02, 04, 05` fail solely on pre-existing `CWD-018` legacy child-only `assert strict_cpu_overrun is True` under combined-CPU watchdog (identical to locked `3af4d90`). |
| `R1b` `sleep_kill` Polling Safety Suite | `g4_r1/logs/r1b_sleep_kill_polling.log` | **`PASS` (`5/5`)** | Simulated `25 ms` sleep wakeups `13 -> 9`; live `sleep_c5_w25` `polls=9` (`<=12`, non-gating diag `pmon=1.78 ms` vs historical `2.64 ms`), `sleep_c20_w6` `polls=3`, `sleep_c20_w40` `polls=5`; delayed CPU burst after `8 ms` sleep caught as `WATCHDOG_CPU_LIMIT`; `7/7` adversarial/descendant checks & unpinned fallback clean; `0` orphans. |
| Post-`R1b` Re-Verification (`R1a` + `RT-P01` 7 tests) | `g4_r1/logs/r1b_reverify_r1a_correctness.log`, `g4_r1/logs/r1b_rt_p01_regression.log` | **`PASS` (`3/3` + `7/7`)** | Zero regression to `R1a` invariants or `RT-P01` lifecycle conservation (`lifetime_cg_vs_w4_diff = 770 ns`). |

- **Compatibility Impact**:
  - `v1.1` callers passing valid `MeteredEpisodeRecord` and valid non-negative finite `learn_calib_cpu_ms` see **zero behavior change**; callers previously passing corrupted records directly to `aggregate_records()` or `bool` to `FullPopulationLedger()` now fail closed with `ValueError`.
  - `RT-P01` callers passing `runtime_lifecycle=None` with `N > 0` now receive `None` for lifecycle ns fields and `amortized_full_lifecycle_cpu_ms_per_episode`/`amortized_cpu_ms_per_episode` (instead of silently zero-filled `0`), while `amortized_episode_combined_only_ms_per_episode` and `amortized_child_only_cpu_ms_per_episode` remain available. Callers passing complete valid `runtime_lifecycle` dicts (including `runtime.lifecycle_summary()`) see 100% compatible outputs.

---

## 4. Unclosed Defects & Reproducible Limitations

1. **Formal Performance Verification Deferred to `A03`**: Per task boundary, no formal timed performance benchmark sweep was run here; whether `R1b` meets formal `sleep_kill` monitoring thresholds must be independently measured by `A03` under exclusive lock.
2. **WSL2 Non-RT Wakeup Jitter on Idle Backoff (`test_03` Observation)**: In `r1b_sleep_kill_polling.log`, when the worker slept `8 ms` and then immediately spun infinitely on a `4 ms` CPU budget, R1b cleanly fired `WATCHDOG_CPU_LIMIT` (`polls = 5`), with non-gating `trig_comb = 6.230 ms` (`final_comb = 7.090 ms`) due to WSL2 timer wakeup latency on a `~2.2 ms` idle sleep interval. Tuning the idle backoff factor (`0.80` vs `0.60–0.70`) trades fewer sleep wakeups against worst-case delayed-burst trigger latency on non-RT Linux/WSL2 and should be adjudicated with `A03` empirical data.
3. **Remaining Open Defects Outside `G4-A02-01` Scope (Unchanged)**:
   - `CWD-014` (`v1.1` `2 ms` / `4 ms` fork-per-episode production floor), `CWD-015` (post-kill kernel `do_exit()`/`mmput()` teardown tail under locked `watchdog_headroom_ms = 0.0`), `CWD-016` (WSL2 scheduler slice starvation spikes), `CWD-017` (`M3/M4/M5` frozen validator semantic conflict), `CWD-018` (`test_metering_r3_unit.py` legacy child-only assertions).
   - Remaining `CWD-028` prototype limits beyond `sleep_kill` polling: cold `N=1` full-lifecycle cost (`7.87 ms/ep`), post-kill teardown tail (`~0.84–2.45 ms` under `headroom = 0.0`), high-recycle respawn cost (`~3.9 ms/respawn`), covert C-extension heap/static state isolation boundary without fresh worker / C arena reset, and lack of independent `A03` verification.
4. **Governance**: `G4` remains **`FAIL`**, `Ω-LPM-R2` remains **`NOT FROZEN`**, and `H01` remains **`HOLD`** pending independent acceptance by `A03`, `GPT`, and the user.
