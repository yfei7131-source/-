# PROJECT Ω — G4-R2-A03-01 V2.0 Independent Scientific Verification & Falsification Report (A03)

> [!CAUTION]
> **Governance & Gate Status**: **`G4` REMAINS `FAIL`.** `G1–G3 = PARTIAL`, `Ω-LPM-R2 = NOT FROZEN`, `M3 LM-EGBS = RESEARCH CANDIDATE`, `Ω-Q = PAUSED`, `A01 = HOLD`, `A06 = STANDBY`, registered maturity `28%`.
> Final scientific adjudication belongs solely to **GPT** and approval solely to the User. No blind suite (`blind_suite_r3.py`, `analyze_r3_results.py`), `main`, A01/A02 source, or historical evidence (`55dd9ad`, `0213ec0`) was modified or accessed.

---

## 1. Executive Summary & 12-Dimension Independent Verdict Matrix

A03 executed an incremental, pre-registered independent verification (`PREREG_ADAPTER_COMMIT = 2c522600`, `T01_PRE_TIMED_COMMIT = 625dff8c`, `PREREG_ADAPTER_SHA256SUMS` 6/6 unchanged during timed execution) comparing locked **`R1b`** (`bec65b8b`), **`R2a`** (`dbd9a31f`), and final **`R2`** (`0fefd813`, incl. `R2b-T02` `34b33607` and `T03` bounded-quantum prototype). All pass/fail judgments strictly used **raw integer nanoseconds** (`budget_ns + 200,000 ns` CPU / `budget_ns + 500,000 ns` wall; `watchdog_headroom_ms = 0.0`).

| # | Adjudication Dimension | Verdict | Locked Source Location | Raw Evidence Path | Independent Calculation & Minimal Counterexample |
|---|---|---|---|---|---|
| 1 | **`DETERMINISTIC_CORRECTNESS`** | **`PARTIAL`** | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L896-950, L2018, L2612-2635`; `g4_r2/prototype/bounded_quantum_controller.py:L54-58` | `data/t01_deterministic_summary.json`, `data/t01_supp_raw.jsonl`, `data/t01_f01_f06_ext_raw.jsonl` | Final `R2` passes **`37/37`** frozen checks (`3 FIXED` vs `R1b`), **`6/6`** `SUPP-01..04` (`1,352/1,352` independent A03 oracle), and **`7/7`** `test_rt_p01_functional.py`; **fails 3 new A03 counterexamples**: (i) `F06_minimal_4key_dict_omitting_events_and_counts` (`teardown=0` still stamped `COMPLETE`), (ii) `select.poll(0.05 ms)` on `fd>=1024` ceil-rounds to **`1,137.9 μs`** (`22.8×`), (iii) `CooperativeQuantumReserve` admits `NaN` -> live worker `ValueError` crash. |
| 2 | **`OS_ACCOUNTING`** | **`PASS`** *(tested WSL2 cgroup v2 scope)* | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L1950-2100` | `data/g4_r2_independent_analysis.json`, `data/t02_{R1b,R2a,R2}_episodes_raw.jsonl`, `data/t03_bounded_quantum_27tasks_raw.jsonl` | `183/183` executed episodes (`159` T02 + `24` T03): `100%` exact integer-ns conservation (`combined == child + monitor`), `0` residual processes/cgroups; live-reused workers (`27 R1b`, `25 R2`, `RUSAGE_CHILDREN == 0` in 100%) matched independent `cpu.stat` (`0 ns` med, `46 μs` max) and `libc.clock_getcpuclockid` (`243–465 ns` med, `46.2 μs` max); post-`close()` `RUSAGE_CHILDREN` reconciled with observer overhead reported separately. |
| 3 | **`LEDGER_COMPLETENESS`** | **`PARTIAL`** | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L2311-2335, L2612-2635, L2754-2840` | `data/t01_f01_f06_ext_raw.jsonl`, `data/t02_R2_summary.json` | Fixes `F03–F06` (`COMPLETE`/`PARTIAL`/`UNAVAILABLE`) and passes live `PARTIAL -> COMPLETE` transition (`T01/F03_F06_live_partial_to_complete_transition: PASS`), **but** minimal 4-key dict omitting `events` & counts (`init=1M, spawn=3.5M, teardown=0, tot=4.5M`) triggers `else: unretired_workers = 0` (`L2619`) and falsely returns `COMPLETE` / `full_lifecycle_amortization_valid=True`. |
| 4 | **`LIVE_CONTROL`** | **`PARTIAL`** | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L1452-1511, L2005-2019` | `data/g4_r2_independent_analysis.json`, `data/t02_{R1b,R2a,R2}_episodes_raw.jsonl` | Real `R2b-T02` improvement on `B2_1`: **`12/12`** CPU triggers `<= +200,000 ns` (`med +59.2 μs`, `max +155.2 μs`, `polls min=4`, vs `R1b 11/12` max `+348.1 μs` & `R2a 11/12` max `+3,011.5 μs`); `B3_1` `6/6` wall trigger `<= +500,000 ns`. **Fails** on `B_SUPP_DELAYED_BURST` (`1/3`, `max +3.8805 ms` due to `+5.4802 ms` EEVDF wakeup starvation on `1.27 ms` requested wait) and `B2_2` (`7/8`). |
| 5 | **`FINAL_RESOURCE_CONTROL`** | **`FAIL`** | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L1952-2090` | `data/g4_r2_independent_analysis.json`, `data/t02_R2_episodes_raw.jsonl`, `data/t03_bounded_quantum_27tasks_raw.jsonl` | Raw integer-ns (`+200,000 ns` CPU / `+500,000 ns` wall, `headroom=0.0`): **`R2` fails 100% of kill blocks**: `B2_1` **`0/12`** (worst `+1.8679 ms`, post-trig tail `1.350–1.811 ms`), `B2_2` **`0/8`** (worst `+3.7506 ms`), `B3_1` **`0/6`** wall (worst `+2.2029 ms`), `B_SUPP_DELAYED_BURST` **`0/3`** (worst **`+5.2962 ms`**), `M-T03-4` **`0/3`** (`+1.714..+2.659 ms`), `R2-AUD-01` **`0/3`** (`+1.293..+1.353 ms`). |
| 6 | **`PRODUCTION_BUDGET`** | **`FAIL`** | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L1487-1495` | `data/t02_R2_episodes_raw.jsonl`, `data/t02_R1b_episodes_raw.jsonl`, `data/t02_R2_cold_*.json` | Fixed `28`-episode warm denom (`B1_1`, raw integer ns): **`R2 24/28`** (`4` `WATCHDOG_CPU_LIMIT` kills at `2.0 ms`, worst **`+2.1166 ms`** on `R2_b11_warm_zero_c2_w8_1`; tighter `250 μs` first-poll raised `polls med` `0 -> 2` and `mon_med` `+37%` `0.218 -> 0.299 ms`), vs `R1b 25/28` (`+1.7954 ms`). Cold `B1_2`: `R2 4/6` (worst `+1.4411 ms`) vs `R1b 5/6` (`+0.3593 ms`). |
| 7 | **`FULL_LIFECYCLE_COST`** | **`PARTIAL`** | `g4_r2/rt_p01_candidate/persistent_worker_runtime.py:L2311-2355`; `prototype/bounded_quantum_controller.py:L268-286` | `data/g4_r2_independent_analysis.json`, `data/t02_R2_summary.json`, `data/t03_summary.json` | `B1_2` cold lifecycle (`init 2.48 + spawn 4.59 + teardown 1.50 = 8.66 ms` med, `12.42 ms` max; outer imports `numpy 47.2 ms + rt 66.7 ms`) & `B3_3` mixed 6-ep (`16.56 ms/ep`, `learn=64.8 ms`, `all_conserved=True`) transparently measured; limited by `F06` 4-key gap and T03 rejection overhead (`47–66.5 μs`) sitting outside `RtP01Ledger`. |
| 8 | **`BOUNDED_QUANTUM_CONTROL`** | **`FAIL`** | `g4_r2/prototype/bounded_quantum_controller.py:L54-58, L121-175, L227-330` | `data/t03_bounded_quantum_27tasks_raw.jsonl`, `data/t01_deterministic_summary.json` | **`H-T03` falsified at `2/12 ms` & `4/20 ms`**: `M-T03-1` **`0/3`** completed (`3/3 OS_HARD_KILLED` via kill-respawn cascade), `M-T03-2-C2` **`0/3`** within budget (`2/3` killed; `1/3` `COOP_EARLY_STOP` still `+1.5401 ms` over at `3.5401 ms`), `M-T03-2-C4` **`0/3`** early stops (`3/3 OS_HARD_KILLED` at `5.30–5.71 ms` even with `1.50 ms` reserve), `R2-AUD-01` **`3/3` falsely admitted** & killed by OS (`5.29–5.35 ms`) + **`16.64×`** silent bound violation under `12 ms` + `NaN` reserve crash. |
| 9 | **`CHECKPOINT_RESUMABILITY`** | **`NOT_IMPLEMENTED`** | `g4_r2/prototype/bounded_quantum_controller.py:L121-196, L258-330` | `data/t01_deterministic_summary.json` (`R2_AUD_06`) | `_WorkerQuantumCallable.__call__()` discards `state`, returning only `<ABSTAIN>` + telemetry string; `BoundedQuantumEpisodeOutcome` has no state field; `run_task()` has no `initial_state`/resume parameter (contradicting docstring `L65` & `CONTROL_MECHANISM_STUDY.md:L51`). |
| 10 | **`USEFUL_WORK_EFFICIENCY`** | **`FAIL`** | `g4_r2/prototype/bounded_quantum_controller.py:L105-175` | `data/t03_bounded_quantum_27tasks_raw.jsonl`, `data/g4_r2_independent_analysis.json` | Matched head-to-head (`27` submitted tasks, identical algorithm/seeds/budgets): `M-T03-1` (`2/12 ms`) **`PLAIN` `3/3` correct (`12` work units, `1.23 ms` med, `2/3 <= 2.20 ms`)** vs **`BQC` `0/3` (`0` work units, `3/3` killed, `3.33 ms` med)**; `M-T03-2` (`2/12` & `4/20 ms`) `BQC` `0/6` completed tasks (`38` unresumable partial quanta on 1 over-budget run) vs `PLAIN 0/6`. Net efficiency of `BQC` at `2–4 ms` is **strictly negative**. |
| 11 | **`THEORETICAL_BOUND_VALIDITY`** | **`PARTIAL`** | `g4_r2/docs/RESOURCE_BOUNDARY_MODEL.md:L75, L94-106, L130-154` | `data/t01_deterministic_summary.json` (`R2_AUD_02`), Section 5 below | Disjoint cost partition & `T_kill > eps` barrier are valid, **but** 6 formal errors audited: `Eq.2` false `<=>`, `Eq.1` sufficient-as-necessary, `L75` unenforced single-CPU pinning (`cpuset` absent; `1->12` vCPU escape proven), unprovable vs proved-unbounded conflation, `L147` `B1_1` budget mislabel, `L152-154` `final_exc` vs `T_kill` conflation. |
| 12 | **`PLATFORM_GENERALIZATION`** | **`BLOCKED`** | `g4_r2/docs/PLATFORM_BOUNDARY_ASSESSMENT.md:L1-51` | `data/t01_deterministic_summary.json` (`R2_AUD_05`) | **`BLOCKED — MISSING_AUTHORIZED_NATIVE_LINUX_HOST`**: verified `systemd-detect-virt = wsl` (`Linux 6.18.58.1-microsoft-standard-WSL2`); zero unauthorized hosts provisioned; `P-PLAT-1..4` unexecuted (`0`). |

---

## 2. Complete Experiment Accounting Table (Planned / Submitted / Executed / Outcomes)

| Batch / Scope | Planned | Submitted | Executed Episodes | Admission Rejected | Completed / Normal | Coop Early Stop | Hard-Killed / Aborted | Runtime Exception | CPU Overrun (Raw ns) | Wall Overrun (Raw ns) | Unexecuted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **T01 Deterministic** (`R1b`/`R2a`/`R2`) | 157 checks + 1,352×3 grid | — | Non-timed | 0 | — | — | — | 0 | — | — | 0 |
| **T02.1 Core Matrix (`126` denom)** (`63 R1b + 63 R2`) | 126 | 126 | 126 | 0 | 61 | 0 | 65 | 0 | 56 | 12 | 0 |
| **T02.2 Lifecycle `B3_3` (`12` denom)** (`6 R1b + 6 R2`) | 12 | 12 | 12 | 0 | 7 | 0 | 3 | 2 | 4 | 0 | 0 |
| **T02.1 `R2a` Attribution (`21` denom, separate)** | 21 | 21 | 21 | 0 | 0 | 0 | 21 | 0 | 15 | 6 | 0 |
| **T03 Bounded-Quantum & Counterexamples (`27`)** | 27 | 27 | 24 | 3 | 3 *(PLAIN)* | 1 *(over budget)* | 20 | 0 | 22 | 0 | 0 |
| **T04 Platform (`P-PLAT-1..4`)** | Cond. | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **BLOCKED** |
| **TIMED TOTAL (Single Exclusive Lock, `21.49 s`, `0` retries)** | **186** | **186** | **183** | **3** | **71** | **1** | **109** | **2** | **97** | **18** | **0** |

*Explicit Uncovered Historical Scope*: `B1_3` (`2 ms` 10-ep ladder) and `B3_2` (dirty-state recycle) were excluded from this incremental matrix per Section 04 and are NOT claimed as re-verified in this round.

---

## 3. T01: Admission, Deterministic Differential & Wait-Interface Audit

### 3.1 Admission & Cryptographic Provenance (`data/t01_admission_provenance.json`)
- **`R2` Delivery Integrity**: **`18/18` `SHA256SUMS` OK**.
- **`v1.1` Lock Enforcement**: All three arms loaded `g4_r1/v1_1_candidate/resource_meter_r3.py` (`blob 6a2639b5...`, `sha256 2dabe6ed...`); original BASE `v1.1` (`769624ed...`) strictly excluded.
- **3-Way Distinct `RT-P01` Provenance**: `R1b` (`9976797c...` / `c56111f6...`) ≠ `R2a` (`6840f3c7...` / `34e55f94...`) ≠ `R2` == `R2b-T02` (`a3b78f3f...` / `3b827f6a...`), `suspicious_dependencies = []`; `bqc` (`489d653b...` / `c21637b1...`).
- Unmodified historical `v1.1` `CWD-018` (`test_02`/`04`/`05`) was NOT re-run (unchanged `v1.1` candidate; reuses `0213ec0` `SUPP-05`).

### 3.2 Deterministic Differential Matrix (`R1b` → `R2a` → `R2`)

| Suite | `R1b` (`bec65b8`) | `R2a` (`dbd9a31`) | Final `R2` (`0fefd81`) | Key Scientific Finding |
|---|---|---|---|---|
| **Frozen 37 Checks** | `34/37` (3 fail: F01/F02/F03) | **`37/37`** (`3 FIXED`, `0 REGR`) | **`37/37`** (`0` diff vs `R2a`) | All 3 remaining Phase B frozen failures cleanly closed in `R2a`. |
| **`SUPP-01..03`** | `0/3` FAIL | **`3/3` PASS** | **`3/3` PASS** | Orphan retire, bidirectional omission (`1 ns < 1,000,000 ns`), and partial-as-full fixed in `R2a`. |
| **`SUPP-04` + 8 Edge + 1,352 Independent Oracle** | `0/3` FAIL (`929/1352` violations, `100 μs` @ `50 μs`) | `0/3` FAIL *(preserved historical failure)* | **`3/3` PASS** (`50.0 μs`, `0/8` edge fails, **`0/1352`** oracle violations) | `R2b-T02` completely fixes software timeout calculation in `_compute_poll_timeout_s()`. |
| **Expanded `F01–F06` (`7` checks)** | `0/7` | **`6/7`** | **`6/7`** | Live `PARTIAL -> COMPLETE` PASS; **NEW A03 DEFECT**: `F06_minimal_4key_dict_omitting_events_and_counts` (`teardown=0`, no `events`/counts) still returns `COMPLETE` / `full_lifecycle_amortization_valid=True` (`L2619`). |
| **Original `7` RT-P01 Functional Tests** | *(historical)* | *(A02 log)* | **`7/7` PASS** (`rc=0`) | Zero regression on locked final `R2` (`3b827f6a...`), `0` orphans, byte-identical `OmegaLPMR2`. |

### 3.3 Wait-Interface Rounding & Wakeup Latency Audit (`data/t01_deterministic_summary.json`)
- **`select.select([], [], [], 50 μs)`** (`fd < 1024` primary path): actual wakeup median **`115.4 μs`** (`2.31×`, Linux `timer_slack_ns` + WSL2 hrtimer floor).
- **`select.poll().poll(0.05 ms)`** (`fd >= 1024` fallback at `persistent_worker_runtime.py:L2018`): actual wakeup median **`1,137.9 μs`** (`min >= 1.1 ms`, **`22.8×` overshoot**, `ms_ceil_rounding_detected = True`)! Removing `max(1.0, ...)` in `R2b-T02` did **not** eliminate the 1 ms floor because CPython/Linux `poll(2)` ceil-rounds any `0 < ms < 1.0` to `1 ms`.

---

## 4. T02: Fixed Timed Matrix (`126` Core + `12` Lifecycle + `21` `R2a` Attribution)

### 4.1 Core Incremental Matrix (`126` Planned / `126` Executed, Raw Integer ns)

| Block (`n/arm`) | Arm | Final CPU ≤ `+0.20 ms` | Final Wall ≤ `+0.50 ms` | Trigger CPU ≤ `+0.20 ms` | Trigger Wall ≤ `+0.50 ms` | Comb CPU med / max (ms) | Mon CPU med / max (ms) | Post-Trig CPU Tail med / max (ms) | Poll Wakeup Overshoot med / max (ms) | Polls med / max | Worst CPU Excess (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B1_1** Warm Prod (`28` fixed denom) | R1b | **25/28** | 28/28 | 2/2 | 2/2 | 0.974 / 3.795 | 0.218 / 0.913 | 1.597 / 1.663 | 0.068 / 0.134 | 0.0 / 5 | `+1.7954` (`burn1ms_2`) |
| | **R2** | **24/28** | 28/28 | 4/4 | 4/4 | 1.200 / 4.117 | **0.299** / 1.497 | 1.499 / 1.967 | 0.075 / 0.889 | **2.0** / 6 | **`+2.1166`** (`zero_c2_1`) |
| **B1_2** Cold Start (`6`) | R1b | 5/6 | 6/6 | 0/0 | 0/0 | 2.174 / 2.409 | 0.602 / 0.739 | N/A | 0.091 / 0.133 | 2.0 / 4 | `+0.3593` (`cold_c2_2`) |
| | **R2** | 4/6 | 6/6 | 1/1 | 1/1 | 2.270 / 3.441 | 0.665 / 1.045 | 1.350 / 1.350 | 0.126 / 0.413 | 2.0 / 3 | **`+1.4411`** (`cold_c2_0`) |
| **B2_1** CPU Spin (`12`) | R1b | 0/12 | 12/12 | 11/12 | 12/12 | 8.164 / 21.744 | 1.024 / 2.056 | 1.393 / 2.597 | 0.059 / 0.352 | 6.0 / 10 | `+2.9449` (`c4_2`) |
| | **R2** | **0/12** | 12/12 | **12/12** | 12/12 | 7.523 / 21.397 | 1.002 / 1.601 | 1.350 / 1.811 | 0.073 / 0.871 | 8.0 / 10 | **`+1.8679`** (`c8_0`) |
| **B3_1** Sleep-Kill (`6`) | R1b | 6/6 | **0/6** | 6/6 | 6/6 | 3.169 / 4.037 | 1.615 / 2.062 | 1.408 / 1.729 | 0.200 / 0.339 | 5.0 / 9 | wall `+2.0619` |
| | **R2** | 6/6 | **0/6** | 6/6 | 6/6 | 3.329 / 3.884 | 1.650 / 2.113 | 1.304 / 1.724 | 0.107 / 0.857 | **9.0 / 15** | wall **`+2.2029`** |
| **B_SUPP_DELAYED_BURST** (`3`) | R1b | 0/3 | 3/3 | 1/3 | 3/3 | 7.235 / 7.655 | 1.322 / 1.343 | 1.372 / 1.655 | 0.154 / 3.647 | 4 / 9 | `+3.6548` (`trial 1`) |
| | **R2** | **0/3** | 3/3 | **1/3** | 3/3 | 7.280 / 9.296 | 1.550 / 1.854 | 1.416 / 2.161 | 0.101 / **5.480** | 7 / 13 | **`+5.2962`** (`trial 2`) |
| **B2_2** Adversarial (`8`) | R1b | 0/8 | 8/8 | 8/8 | 8/8 | 6.121 / 6.980 | 1.168 / 1.342 | 2.012 / 2.941 | 0.061 / 0.142 | 5.0 / 7 | `+2.9803` (`s3b_0`) |
| | **R2** | **0/8** | 8/8 | **7/8** | 8/8 | 6.786 / 7.751 | 1.329 / 1.647 | 2.707 / 3.682 | 0.076 / 1.084 | 7.0 / 7 | **`+3.7506`** (`s3b_1`) |

### 4.2 Pre-Registered `R2a` Attribution Control (`21` Episodes, Strictly Outside `126` Denom)

| Block | `R1b` (`bec65b8`) | `R2a` (`dbd9a31`, F01–F06 only) | Final `R2` (`0fefd81`, +T02 polling) | Attribution Conclusion |
|---|---|---|---|---|
| **`B2_1` (`12`)** | trig `11/12` (med `+0.115`, max `+0.348 ms`), `polls min=1`, worst final `+2.945 ms` | trig `11/12` (med `+0.093`, **max `+3.012 ms`**, `polls min=0`), worst final **`+4.264 ms`** | trig **`12/12`** (med **`+0.059`**, max **`+0.155 ms`**, `polls min=4`), worst final **`+1.868 ms`** | **Trigger improvement belongs strictly to `R2b-T02`** (`R2a` did not fix the `polls<=1` `+3.0 ms` tail; `R2` eliminated it on `12/12`, though `0/12` passed final tolerance). |
| **`B3_1` (`6`)** | trig wall `6/6`, final wall `0/6` (`+2.062 ms`), `mon med 1.615 ms`, `polls 5/9` | trig wall `6/6`, final wall `0/6` (`+1.822 ms`), `mon med 1.415 ms`, `polls 5/9` | trig wall `6/6`, final wall `0/6` (`+2.203 ms`), `mon med 1.650 ms`, `polls 9/15` | `R2a` added zero runtime cost; `R2`'s `1.5 ms` idle cap increased poll count (`5 -> 9` med) without improving final wall. |
| **`B_SUPP_DELAYED_BURST` (`3`)** | trig `1/3` (max `+1.999 ms`), worst final `+3.655 ms` | trig `0/3` (max `+2.520 ms`), worst final `+4.180 ms` | trig `1/3` (max **`+3.881 ms`**), worst final **`+5.296 ms`** | **Direct EEVDF wakeup-starvation proof**: in `R2_bsupp_2`, poll #7 requested `1,266.6 μs`, yet actual wakeup took **`6,746.8 μs` (`+5.480 ms` overshoot)** while the bursting worker monopolized the single pinned CPU. Software timeout capping cannot prevent delayed-burst overshoots under non-RT EEVDF. |

### 4.3 Mechanistic Cost of `R2b-T02` on `B1_1` (`24/28` vs `R1b 25/28`) & Lifecycle (`B3_3`, `12` Episodes)
- **Why `R2` dropped on `B1_1`**: Capping `is_first_poll` to `250 μs` caused `R2_b11_warm_zero_c2_w8_0` (`worker_episode_index=0`) to wake 6 times (`1.032 ms` monitor CPU -> `WATCHDOG_CPU_LIMIT` kill at `3.574 ms`), forcing `zero_c2_1` onto a fresh cold worker where a `+889 μs` EEVDF wakeup overshoot killed it at `4.117 ms` (`+2.117 ms`).
- **T02.2 Lifecycle `B3_3` (`12` episodes)**: Full conserved amortization (`learn = 64.8 ms`) was `R2 16.5595 ms/ep` vs `R1b 17.2018 ms/ep`. Before `close()`, `R1b` had `spawns=3, retires=2` (1 unretired worker) yet falsely reported `full_lifecycle_amortization_valid=True, all_conserved=True`; on `R2`, episode 5 (`b7_delayed`) triggered `WATCHDOG_CPU_LIMIT`, retiring worker #3 before `close()` (`spawns=3, retires=3 -> COMPLETE`), while T01's `F03_F06_live_partial_to_complete_transition` independently verified live `PARTIAL` (`spawns=1, retires=0, full_valid=False, all_cons=False`) → `COMPLETE` (`retires=1, full_valid=True, all_cons=True`).
- **Cold Lifecycle (`B1_2`) & Independent OS Observer**: `R2` cold lifecycle CPU = `8.66 ms` med (`12.42 ms` max: `init 2.48 + spawn 4.59 + teardown 1.50 ms`) + outer imports (`numpy 47.2 ms + rt 66.7 ms`). Observer overhead was reported separately without arbitrary deduction (`between_ep_harness_self_cpu_ns` logged per block).

---

## 5. T03: Bounded-Quantum Mechanism & Six Scientific Audits (`R2-AUD-01..06`)

### 5.1 Head-to-Head T03 Results (`27` Submitted Tasks = `15` BQC + `9` Plain + `3` R2-AUD-01)

| Group | Mode | Budget | Sub / Adm / Rej | Correct Done | Coop Early Stop | OS Hard Kill | Work Units `[t0, t1, t2]` | End-to-End CPU med / max (ms) | CPU ≤ `+0.20 ms` (Raw ns) |
|---|---|---|---:|---:|---:|---:|---|---:|---:|
| **M-T03-1** | BQC (`res=0.80`) | `2/12 ms` | 3 / 3 / 0 | **0/3** | 0 | **3** | `[0, 0, 0]` | 3.330 / 3.831 | **0/3** |
| **M-T03-1-PLAIN** | Plain | `2/12 ms` | 3 / 3 / 0 | **3/3** | 0 | **0** | **`[4, 4, 4]`** | **1.225** / 2.289 | **2/3** |
| **M-T03-2-C2** | BQC (`res=0.80`) | `2/12 ms` | 3 / 3 / 0 | 0/3 | **1** *(overrun)* | 2 | `[0, 38, 0]` | 3.540 / 4.594 | **0/3** |
| **M-T03-2-C2-PLAIN** | Plain | `2/12 ms` | 3 / 3 / 0 | 0/3 | 0 | 3 | `[0, 0, 0]` | 3.286 / 3.589 | 0/3 |
| **M-T03-2-C4** | BQC (`res=1.50`) | `4/20 ms` | 3 / 3 / 0 | 0/3 | **0** | **3** | `[0, 0, 0]` | 5.357 / 5.707 | **0/3** |
| **M-T03-2-C4-PLAIN** | Plain | `4/20 ms` | 3 / 3 / 0 | 0/3 | 0 | 3 | `[0, 0, 0]` | 5.983 / 7.063 | 0/3 |
| **M-T03-3** | BQC (`Q=1.80`) | `2/12 ms` | 3 / 0 / **3** | 0/3 | 0 | 0 | `[0, 0, 0]` | 0.058 / 0.067 *(ctrl only)* | 3/3 |
| **M-T03-4** | BQC Rogue CE-1 | `4/20 ms` | 3 / 3 / 0 | 0/3 | 0 | 3 | `[0, 0, 0]` | 5.917 / 6.659 | **0/3** |
| **R2-AUD-01** | BQC Finite Overlong | `4/20 ms` | 3 / **3** / 0 | 0/3 | 0 | **3** | `[0, 0, 0]` | 5.329 / 5.353 | **0/3** |

### 5.2 Summary of All Six Audits (`R2-AUD-01..06`)

1. **`R2-AUD-01` (False Declared Quantum Bound & Parameter Boundaries)**:
   - **Timed (`3/3` on `4/20 ms`, finite `150,000` iters `~6 ms` vs declared `0.25 ms`)**: Admission blindly trusted the caller's declaration (`3/3 ADMITTED`), could not interrupt the finite overlong quantum, and fell back to external OS `SIGKILL` (`5.293–5.353 ms`, `+1.293..+1.353 ms`, `work=0`, `3/3` worker recycled). Distinct from infinite rogue `M-T03-4`: even finite tasks break the mechanism when declared bounds are inaccurate.
   - **Non-timed (`12 ms` budget, finite `40,000` iters vs `declared=0.10 ms`)**: Actual quantum took **`1.664 ms` (`16.64×` declared bound)** yet returned `COMPLETED` with **zero violation check or flag**.
   - **Parameter Validation Defect (`bounded_quantum_controller.py:L54-58`)**: `NaN` (`coop_reserve_cpu_ms` & `declared_max_quantum_cpu_ms`), `+Inf`, and `bool` bypass `__post_init__`; `NaN` reserve also bypasses `check_admission()` (`NaN < Q_max` is `False`) and crashes live inside the worker (`ValueError: cannot convert float NaN to integer`).
2. **`R2-AUD-02` (Mathematical Boundary Model & Historical Raw-ns Re-Audit)**:
   - **Independent Derivation of $R_{\text{final}} = B - H + \Delta_{\text{obs}} + Q_{\text{rem}} + T_{\text{stop}}$**:
     - Disjointness holds on the forced-termination path ($R_{\text{obs}} = B - H + \Delta_{\text{obs}}$ encompasses pre-trigger $W_{\text{eff}} + M_{\text{pre}}$; $Q_{\text{rem}}$ + $T_{\text{stop}}$ are post-trigger), **but** fails to cover clean completion before $B - H$ or pre-first-check overhead $M_{\text{init}} > B - H$.
     - **Single-run N&S condition**: $\Delta_{\text{obs}} + Q_{\text{rem}} + T_{\text{stop}} \le H + \epsilon$.
     - **Joint worst-case N&S condition**: $H \ge \sup_{\text{runs}}(\Delta_{\text{obs}} + Q_{\text{rem}} + T_{\text{stop}}) - \epsilon$.
     - **Sum of independent maxima** $D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}} - \epsilon$: **only sufficient**, NOT necessary (`Eq. 1` `L100` overstates necessity; maxima need not coincide).
     - **`Eq. 2` (`L106`) Logical Error**: $W_{\text{eff,avail}} = B - H - M_{\text{fixed}} > 0 \iff B + \epsilon > M_{\text{fixed}} + D_{\text{obs,max}} + Q_{\max} + T_{\text{stop,max}}$ is **FALSE** for an arbitrary fixed $H$ (RHS is only the condition for *existence* of some feasible $H$ satisfying both Eq. 1 and $W_{\text{eff,avail}} > 0$).
     - **Single-CPU Rate (`L75`) Falsified**: `pin_same_cpu=True` uses only `os.sched_setaffinity` (`cgroup.controllers = cpu memory pids`, `cpuset` absent); an unprivileged child widened affinity `1 -> 12` vCPUs (`T01/R2_AUD_02`), invalidating $\Delta C_{\text{child}} + \Delta C_{\text{parent}} \le W_{\text{total}}$ for untrusted code.
     - **Epistemic Precision (`L130-137`)**: Non-RT WSL2 prevents *proving* a finite deterministic upper bound (and empirically falsifies $\le 0.20\text{ ms}$ via $T_{\text{kill}}$), which is logically distinct from *proving no finite upper bound exists* over all executions.
   - **Three Historical `0213ec0` Raw-ns Audits (Erratum Only; Zero Modification to `0213ec0`)**:
     1. **`BASE B3_1` Trigger Wall**: Raw ns confirms **GPT's `2/6`** (`BASE_b31_sleep_kill_c5_w25_1`: `+478,347 ns <= 500,000 ns`; `BASE_b31_sleep_kill_c20_w40_0`: `+218,472 ns <= 500,000 ns`), correcting A03 `0213ec0:PHASE_B_REPORT.md`'s mis-tally of `1/6` (`R1a 4/6` & `R1b 6/6` confirmed exact).
     2. **`RESOURCE_BOUNDARY_MODEL.md:L147` Factual Error**: Labeled `B1_1` (`n=28`) as `"2 ms budget"`; actual `0213ec0` distribution spans 5 budgets: `2/8 (8)`, `4/12 (5)`, `8/20 (5)`, `12/28 (5)`, `20/44 (5)`.
     3. **`L152–154` `final_exc` vs `T_kill` Conflation**: `R1b B2_1` pure `post_trig_cpu` (`final - trig`) was `1.162–1.516 ms` (med `1.350 ms`), NOT `final_exc` (`1.180–4.378 ms`); `B2_2` worst `post_trig_cpu` was `5.152 ms` (vs `final_exc +5.428 ms`); `B3_1` `post_trig_wall` was `1.422–2.176 ms` (`term_lat 1.240–1.903 ms`), NOT `final_exc` (`+1.571..+2.380 ms`).
3. **`R2-AUD-03` (Full Combined Cost & Hidden Reserve Cost)**: `_WorkerQuantumCallable` checks only worker self-CPU after unpickling, blind to `parent_monitor` (`0.65–1.38 ms`) + IPC/unpickle/`WorkerStateGuard` (`~0.8–1.5 ms`), totaling `~1.8–2.8 ms`. Thus `2.0 ms` leaves no safe cooperative headroom, and `4.0 ms` with A02's `1.50 ms` reserve (`37.5%` of budget) still hard-killed `3/3` times before reaching cooperative exit. Internal reserve is NOT free and does not change formal `watchdog_headroom_ms = 0.0`.
4. **`R2-AUD-04` (Fairness & Real Task Completion)**: Across all `18` BQC tasks (`M-T03-1..4` + `R2-AUD-01`), correct completion rate was **`0/18` (`0%`)**, admission rejection `3/18` (`16.7%`, control cost `47.0–66.5 μs` outside `RtP01Ledger`), hard kills `14/18` (`77.8%`), and 1 over-budget unresumable partial stop (`38` quanta, `3.540 ms`). On `M-T03-1`, plain execution completed `3/3` correctly (`1.225 ms` med) while `BQC` suffered `3/3` cascading kill-respawns (`0/3` done). *(Note: in `t03_summary.json`, `bqc_os_reconciliation.indep_block_self_cpu_ns = 230.6 ms` and `plain = 151.1 ms` include parent-side precomputation of `expected_hash_output` outside per-episode brackets; zero constant was subtracted.)*
5. **`R2-AUD-05` (Platform Boundary)**: **`BLOCKED — MISSING_AUTHORIZED_NATIVE_LINUX_HOST`**.
6. **`R2-AUD-06` (Checkpoint Resumability)**: **`NOT_IMPLEMENTED`** (`bounded_quantum_controller.py:L121-196, L258-330`).

---

## 6. Genuine New Scientific Value vs Remaining Blockers & Recommended Next Minimal Task

### Genuine Verified Scientific Gains in A02 G4-R2
1. **Deterministic metering closure (`R2a`)**: Closed all 3 frozen Phase B failures (`34/37 -> 37/37`) and `SUPP-01..03` (`0/3 -> 3/3`), adding clean `COMPLETE`/`PARTIAL`/`UNAVAILABLE` lifecycle semantics and `7/7` RT-P01 functional pass.
2. **Software polling bound (`R2b-T02`)**: Closed `SUPP-04` (`1,352/1,352` independent oracle) and improved `B2_1` spin-kill trigger precision to **`12/12`** (`<= +0.155 ms`, removing `polls<=1` outliers).
3. **Diagnostic clarity**: Confirmed mathematically and empirically that asynchronous `SIGKILL` teardown (`1.30–3.68 ms`) makes `FINAL_RESOURCE_CONTROL` under `headroom = 0.0` unachievable via polling tweaks alone.

### Remaining Unclosed Defects & Blockers (Why `G4` Stays `FAIL`)
1. **`FINAL_RESOURCE_CONTROL = FAIL`** (`0/12 B2_1`, `0/8 B2_2`, `0/6 B3_1`, `0/3 B_SUPP`) & **`PRODUCTION_BUDGET = FAIL`** (`R2 B1_1 24/28`, `B1_2 4/6` — tighter `250 μs` first-poll worsened `2 ms` warm/cold monitor overhead & false kills).
2. **`BOUNDED_QUANTUM_CONTROL = FAIL` & `USEFUL_WORK_EFFICIENCY = FAIL`**: Fails `M-T03-1` (`0/3` vs `PLAIN 3/3`) and `M-T03-2` (`0/6` within budget), trusts false declared bounds (`R2-AUD-01`, `16.6×` silent overrun), crashes on `NaN` reserve, and has **`CHECKPOINT_RESUMABILITY = NOT_IMPLEMENTED`**.
3. **Three residual deterministic/runtime bugs**: `F06` minimal 4-key dict (`L2619`), `select.poll()` 1 ms ceiling (`L2018`, `fd>=1024`), and `sched_setaffinity` escape without `cpuset` (`1->12` vCPUs).
4. **Formal math & platform gaps**: 6 corrections needed in `RESOURCE_BOUNDARY_MODEL.md`; `PLATFORM_GENERALIZATION = BLOCKED` without an authorized bare-metal Linux host.

### Recommended Next Minimal R&D Task (For GPT Gate Decision)
1. **GPT Governance Decision First**: Formally adjudicate whether `G4` should (a) adopt a separated `LIVE_CONTROL` vs `FINAL_RESOURCE_CONTROL` gate / native compiled worker architecture (Option E) / revised `(B, eps, H)` policy, OR (b) authorize bare-metal Linux provisioning for `P-PLAT-1..4` to separate WSL2 EEVDF jitter from CPython `mmput()` teardown.
2. **Minimal A02 Hygiene Patch (Only After GPT Scope Approval)**: Close the 4 small deterministic defects found in this audit (`F06` 4-key completeness guard, `NaN`/`Inf`/`bool` validation + runtime quantum-bound enforcement in `BQC`, `poll(2)` `fd>=1024` fallback using `epoll_pwait2`/sub-ms timer or explicit `fd<1024` guard, and `RESOURCE_BOUNDARY_MODEL.md` mathematical corrections), and either implement real serializable checkpoint resumption or explicitly remove resumability claims from `BQC`.
