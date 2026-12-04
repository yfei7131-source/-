# PROJECT Ω / Gen-21-R3-IC01-B-R1 — Pre-Registration Supplement Erratum (A03 Targeted Adapter Fix)

**Document Status**: `LOCKED_PRE_EXECUTION_ERRATUM` (Committed as `R1_ERRATUM_COMMIT` BEFORE any R1 Smoke or timed experiment)  
**Owner Window**: `A03` (`agy/v3-a03-validation`, unique writable root `rounds/gen21-r3/validation/`)  
**Authorized Task**: `Gen-21-R3-IC01-B-R1` (User explicitly lifted `REVIEW ONLY` and approved **1× targeted A03 erratum quota**, including the independent review reinforcement on S4b `IN_PROCESS` conservation)  
**A02 Production Authorization**: **NONE** (`eb5bf8b16d286205b0780a2752bdd71b647ca364` remains frozen; `2/2` repair quota unchanged; `extra_repair_quota_approved = false`)  
**A06 Contract Continuity**: Reuses locked `IC01_INTERFACE_CONTRACT.md` (`5ee825a8e964ed4b438495e6d2d0f7d9594f63af`) and `IC01_B_CONTRACT_ADDENDUM.md` (`7994c5777958af55c405fd904ca4a206ad605a8f`, Option C) with zero modifications to A06 files.

---

## 1. Immutable Historical Anchors (Zero-Byte Change Guarantee)

The following pre-registered protocols, validators, and IC01-B failure records remain **0 bytes modified** across all R1 commits:

| Artifact | Locked Commit Anchor | Verified SHA256 |
| --- | --- | --- |
| `rounds/gen21-r3/validation/PRE_REGISTRATION.md` | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` | `a75d98abdb4fa3aba3b4c8a6e8b8d28fb05fbf22bcbe8d6158593176b65cb2fa` |
| `rounds/gen21-r3/validation/src/audit_a02_metering.py` | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` | `d39625a7e684623fcf95a5cb19357aadeea3aee876f026d9d007e7a0e8f14460` |
| `rounds/gen21-r3/validation/src/blind_suite_r3.py` (hash-only) | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` | `16ed4e4481a0054aeb40d9a1205098a7b77a65bd6adce777d000dd00fe963104` |
| `rounds/gen21-r3/validation/src/analyze_r3_results.py` (hash-only) | `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` | `32f03c1d11f446defeccf69a06e8f2249a104921820e3d0f0a8ea907cdad7d9e` |
| `rounds/gen21-r3/validation/ic01_b/PRE_REGISTRATION_SUPPLEMENT.md` | `fab9bf61255bd17d5256a405611e44d5f07a29c4` | `a8bf3933d31a30c89f68a6186ac861f8c664eb543297ebd20f8c7ed62034958b` |
| `rounds/gen21-r3/validation/ic01_b/IC01_B_REPORT.md` | `6e4525f48c9ca938a4fccf6e0cf7c106861a0379` | Preserved verbatim (`0` bytes changed) |
| `rounds/gen21-r3/validation/ic01_b/data/ic01_b_final_status.json` | `6e4525f48c9ca938a4fccf6e0cf7c106861a0379` | Preserved verbatim (`0` bytes changed) |
| `rounds/gen21-r3/validation/ic01_b/logs/ic01_b_smoke.log` | `6e4525f48c9ca938a4fccf6e0cf7c106861a0379` | Preserved verbatim (`0` bytes changed) |
| `rounds/gen21-r3/metering/src/resource_meter_r3.py` (A02 read-only) | `eb5bf8b16d286205b0780a2752bdd71b647ca364` | `3afa4d41dc584d1aeb0eef84cfbc25a4d851f54243af1500d620f1f4fd5d700a` |

Historical Commit 1 (`fab9bf61255bd17d5256a405611e44d5f07a29c4`) and Commit 2 (`6e4525f48c9ca938a4fccf6e0cf7c106861a0379`) are NOT rewritten, squashed, or amended.

---

## 2. Original IC01-B Smoke Failure & A02 Source-Code Basis

### 2.1 Confirmed Failure Evidence (`6e4525f4`)
During the single IC01-B non-blind Smoke execution (`ic01_b/logs/ic01_b_smoke.log`), Step 1 (`SMOKE:INPROC_OK`) terminated with exit code `1`:
```text
ic01_b_a02_compat_adapter.AdapterSemanticGapError:
Child tree ns conservation violated on 'ic01b_inproc_000001': measured=4389 != direct(0) + desc(0)
```
Because the unhandled exception aborted before writing JSON, `ic01_b_smoke.json` was not emitted; per §2.B.3 fail-closed rules, Track 1 (`ORIGINAL_M1_M10`) and Track 2 (`SUPPLEMENT_S1_S4`) were skipped (`BLOCKED / 0 executed`), and the failure was attributed to `ADAPTER_DEFECT`.

### 2.2 Locked A02 Source-Code Basis (`eb5bf8b:resource_meter_r3.py`)
Static inspection of `eb5bf8b16d286205b0780a2752bdd71b647ca364:rounds/gen21-r3/metering/src/resource_meter_r3.py` confirms two distinct per-mode CPU accounting layouts:
- **`IN_PROCESS` (`meter_in_process`, lines 725–737, 784–795)**:
  - Host process CPU delta (`CLOCK_PROCESS_CPUTIME_ID`) is stored in `child_self_clock_cpu_ns`.
  - Reaped children delta (`RUSAGE_CHILDREN`) is stored in `descendants_cpu_ns`.
  - `direct_child_cpu_ns = 0` and `parent_monitor_cpu_ns = 0`.
  - `measured_cpu_ns = self_cpu_ns + ch_delta_ns` (`== child_self_clock_cpu_ns + descendants_cpu_ns`).
  - `combined_cpu_ns = measured_cpu_ns` (`== measured_cpu_ns + parent_monitor_cpu_ns`).
- **`SUBPROCESS_ISOLATED` (`SubprocessIsolatedRunner`, lines 1267–1450)**:
  - Direct child `wait4` rusage is stored in `direct_child_cpu_ns`; descendant/subreaper CPU is stored in `descendants_cpu_ns`.
  - `measured_cpu_ns = direct_child_cpu_ns + descendants_cpu_ns`.
  - `combined_cpu_ns = measured_cpu_ns + parent_monitor_cpu_ns`.
  - `child_self_clock_cpu_ns` is child self-reported `CLOCK_PROCESS_CPUTIME_ID` and may legitimately be `None` when the child is hard-killed or terminated by signal before returning a payload.

**Non-Presupposition Statement**: Fixing A03's misapplied subprocess formula on `IN_PROCESS` records resolves ONLY A03's `ADAPTER_DEFECT`. It does **not** certify A02 production correctness and leaves all empirical hypotheses (`HC1–HC4`), Track 1 `M1–M10`, and Track 2 `S1–S4` strictly open to measurement.

---

## 3. Exact Mode-Scoped Conservation Formulas (0 ns Tolerance, Fail-Closed)

All conservation checks enforce exact Python `int` (`type(v) is int`, rejecting `bool`, `float`, `None`, missing keys, negative integers, or default substitution) and `cpu_is_estimated is False`:

1. **Pre-Branch Mode Validation (Both Modes)**:
   - `execution_mode` MUST be validated before mode-scoped checks and MUST be in `{"IN_PROCESS", "SUBPROCESS_ISOLATED"}`; any other value fails closed.
   - `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns` (exact 0 ns).
   - `cpu_is_estimated is False` (exact `bool`).
2. **`IN_PROCESS` Mode**:
   - `direct_child_cpu_ns == 0`
   - `parent_monitor_cpu_ns == 0`
   - `child_self_clock_cpu_ns` MUST exist and be an exact non-negative `int` (`type(v) is int and v >= 0`, rejecting `bool` / `None` / default `0`).
   - `descendants_cpu_ns` MUST be an exact non-negative `int`.
   - `measured_cpu_ns == child_self_clock_cpu_ns + descendants_cpu_ns` (exact 0 ns).
3. **`SUBPROCESS_ISOLATED` Mode**:
   - `measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns` (exact 0 ns; `child_self_clock_cpu_ns` is NOT added to `direct_child_cpu_ns`).
   - `child_self_clock_cpu_ns` is permitted to be `None` when the subprocess is killed/signaled; if present and non-`None`, it MUST be an exact non-negative `int` (never fabricated).
   - Projection to frozen Track 1 `ext_cpu_ms` continues to use `combined_cpu_ns / 1_000_000.0` (honest combined CPU including `parent_monitor_cpu_ns`, zero intermediate rounding).

---

## 4. Authorized 4-Item Technical Patch Scope & Pre-Execution SHA256 Fingerprints

This `R1_ERRATUM_COMMIT` exhausts A03's single approved erratum quota and modifies/adds **strictly** the 4 files below (static diff and `py_compile` verified prior to commit; zero metering execution beforehand):

| # | File Path (under `rounds/gen21-r3/validation/`) | Scope of Authorized Change | Pre-Commit SHA256 |
| --- | --- | --- | --- |
| 1 | `ic01_b/src/ic01_b_a02_compat_adapter.py` | Lines 83–163: `_require_field(..., non_negative=True)`; validate `execution_mode` prior to conservation; enforce exact mode-scoped 0-ns conservation for `IN_PROCESS` vs `SUBPROCESS_ISOLATED` and `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns`; reject `bool`/`None`/negative ints/unknown modes. | `b2aa026dec2f45c2b8b5b66fe4d18450a46f206d140c55890e7a2287a4348717` |
| 2 | `ic01_b/src/run_ic01_b_track2_s1_s4.py` | (a) S4b `IN_PROCESS` `chk_in["exact_ns_conserved"]` (lines 899–916, accepted independent review reinforcement): enforce `execution_mode == "IN_PROCESS"`, `direct_child_cpu_ns == 0`, `parent_monitor_cpu_ns == 0`, `descendants_cpu_ns >= 0`, exact non-negative `int` `child_self_clock_cpu_ns`, `measured_cpu_ns == child_self_clock_cpu_ns + descendants_cpu_ns`, `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns`, `cpu_is_estimated is False`.<br>(b) S4a mixed-record conservation audit (actual lines 1003–1031; correcting prior report's inaccurate citation of L617 -> original L991–996): synchronize identical mode-scoped fail-closed conservation and non-negative exact `int` checks.<br>(c) Subprocess-only `_check_os_truth_agreement` (lines 300–359) and all S1–S4 matrices/repeats/thresholds remain 100% unchanged. | `dcf87a49874a6946b1319eab9a66efd22a2221ad0a79605eb8e12fd27ba59c70` |
| 3 | `ic01_b/src/run_ic01_b_smoke.py` | Preserve all 5 original smoke steps and assertions verbatim; add step tracking (`completed_steps`, `unexecuted_steps`, `failed_step`) and fail-closed `try/except Exception` emitting structured failure JSON (`verdict`, `exit_code`, `failed_step`, `exception_type`, `exception_message`, `traceback`, `completed_steps`, `unexecuted_steps`, `a02_commit`, `checks`) while printing full traceback to stderr and returning non-zero exit code `1` on any failure. | `75889a0bf62ab0c12c9dabd5c3019cd23a352c63e59962c561f8e5e05d34d9b6` |
| 4 | `ic01_b/PRE_REGISTRATION_SUPPLEMENT_ERRATUM.md` | This pre-execution erratum document (recorded SHA256 logged in `R1_RESULT_COMMIT` and `SHA256SUMS`). | Recorded post-write |

`ic01_b/src/run_ic01_b_track1_m1_m10.py` (`daf3fab3256c1bf14c13ea4f113c55d89f9bf7a0da69dbecade42999b90beb36`) is untouched (`0` bytes changed).

---

## 5. Unchanged Scientific Rules, Thresholds & Execution Discipline

All original thresholds, protocols, anti-masking invariants, and governance gates remain strictly unchanged:
- **Budgets & Tolerances**: `2 / 4 / 8 / 12 / 20 ms` budgets, `0.20 ms` CPU tolerance, `0.50 ms` wall tolerance, `384 MiB` `RLIMIT_AS`, `64 B` output cap (`enforce_output_cap = False` on `M8`), `watchdog_headroom_ms == 0.0`.
- **Anti-Masking Invariants**: Zero hiding of `parent_monitor_cpu_ns`, zero disabling/weakening of A02 CPU watchdog, zero `RUSAGE_CHILDREN` double-counting, zero adapter-side `os.kill`/`os.killpg`/`waitpid` (`M4`), zero adapter-side truncation (`M8`), zero manual `M1` re-aggregation, zero duplicate runs.
- **Independent OS Reference**: Subprocess `PR_SET_CHILD_SUBREAPER` + fresh-host `RUSAGE_CHILDREN` / `CLOCK_PROCESS_CPUTIME_ID` / `CLOCK_MONOTONIC_RAW` observer in Track 2 (`S1–S4`) remains unchanged; any escaped orphan lifecycle and production cleanup failure MUST be preserved verbatim, with observer fallback cleanup marked separately and NEVER counted as production pass.
- **Single-Shot Execution Budget**:
  1. Commit `R1_ERRATUM_COMMIT` first (no amend).
  2. Run **1×** R1 non-blind Smoke (`ic01_b/r1/` outputs). Any assertion failure, exception, or missing JSON -> immediately archive evidence, skip Track 1 and Track 2 (`BLOCKED / 0 executed`), commit `R1_RESULT_COMMIT`, push, and stop (zero retries, zero additional patches).
  3. Only if R1 Smoke is 100% `PASS`: hold exclusive `flock /tmp/omega_v3_shared/heavy_bench.lock` on WSL2 ext4 scratch with fixed single-thread BLAS env (`OMP/OPENBLAS/MKL/NUMEXPR/VECLIB=1`), execute **1×** Track 1 (`ORIGINAL_M1_M10`) and **1 batch** Track 2 (`SUPPLEMENT_S1_S4`), reusing Track 1 `M3/M5` sleep data and A02 historical `6 ms` CSV without duplicate measurement.
  4. Release lock, archive outputs under `ic01_b/r1/`, append updates to `STATE.md`, `REPRODUCE.md`, and `SHA256SUMS`, commit `R1_RESULT_COMMIT` (0 bytes changed on `R1_ERRATUM_COMMIT` technical files), push `agy/v3-a03-validation`, sync non-blind coord sidecar, and stop for GPT audit.
- **Gate Integrity & Non-Substitution**:
  - Output **3 separate top-level statuses**: `ORIGINAL_M1_M10`, `SUPPLEMENT_S1_S4`, `RESOURCE_CONTROL`. Track 2 `PASS` NEVER substitutes for Track 1 `FAIL`.
  - Five-class attribution enum: `VALIDATOR_SEMANTIC_CONFLICT`, `ADAPTER_DEFECT`, `PRODUCTION_DEFECT`, `PLATFORM_LIMIT`, `UNRESOLVED` (multi-label permitted; diagnostic overruns NEVER auto-labeled `PRODUCTION_DEFECT`).
  - `G4 FAIL`, `H01 HOLD`, `Ω-LPM-R2 NOT FROZEN`, and formal blind `NOT_EXECUTED` remain strictly unchanged. Formal `A/B/C/D` blind testing, Gen-22, H01, Product Agent, Ω-Q, and hardware manufacturing/procurement remain strictly prohibited.
