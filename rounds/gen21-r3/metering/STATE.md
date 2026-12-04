# PROJECT Ω / Gen-21-R3 — A02 Metering Engineering STATE

- **Window / Role**: `A02` — Full-Population Resource Metering & Strict Budget Control Engineering
- **Round / Workflow**: `Gen-21-R3` (`V2.0` Roadmap, Multi-Agent Workflow `V3.0`)
- **Date**: `2026-12-04`
- **Dedicated Branch**: `agy/v3-a02-metering`
- **Locked Execution Baseline (`main`)**: `ce279d2560811275d3dceede29020d95a53fccff`
- **Historical Research Baseline**: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **Owned Directory**: `rounds/gen21-r3/metering/` (historical `rounds/gen21-r2/` unmodified, `27/27` SHA256 intact)
- **Delivery Status**: **`READY_FOR_A03_INDEPENDENT_VERIFICATION`**
- **G4 Gate Verdict**: **NOT SELF-CERTIFIED (`G4` remains `FAIL` pending independent blind adversarial verification by `A03` and audit approval by Gemini / GPT)**

---

## 1. Execution Environment & Locking Fingerprint

- **OS / Kernel**: `Ubuntu 24.04.5 LTS` on `Linux 6.18.58.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC x86_64`
- **CPU**: `Intel(R) Core(TM) 5 210H` (`6` cores / `12` logical CPUs)
- **Runtime**: Conda env `omega-rd`, `Python 3.11.2`, `NumPy 2.1.3`
- **Timing Discipline**: Executed purely on WSL2 `ext4` scratch (`/tmp/omega_v3_scratch/A02/work/`, zero `/mnt/d` 9P filesystem I/O during timing) under exclusive lock `flock /tmp/omega_v3_shared/heavy_bench.lock` with `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1`.
- **Revision Budget Used**: `2 / 2` preregistered fix-regression rounds (`PREREGISTRATION_METERING_R3.json`).
  - *Round 1* passed `7/7` unit tests & conservation but CSV inspection uncovered a Linux 6.18 kernel interaction where finite `RLIMIT_CPU` sets `signal->cputimer.running=1` and degrades child `CLOCK_PROCESS_CPUTIME_ID` from `1 ns` live reads to `~4 ms` tick-cached reads.
  - *Round 2 (final)* disabled child `RLIMIT_CPU` by default (`set_rlimit_cpu_backstop=False`), added an explicit non-frozen child clock regression assertion and kernel probe, and re-ran the full locked suite.

---

## 2. Deterministic Reproduction of R2 G4 FAIL Defects (`data/defect_reproduction_r2.json`)

| Audited Defect | R2 Reproduction (Read-Only Scratch Copy) | R3 Metering Module Fix (`src/resource_meter_r3.py`) |
| :--- | :--- | :--- |
| **D1: Full-Population Aggregation Leak (`B7`)** | `eval_unified_external` on `1.0 ms` synthetic delayed `B7` abstention: `b7_row.strict_cpu_overruns = 1` (`+2.0029 ms`), `overall.total = 1`, `overall.strict_cpu_overruns = 0`, `overall.max_cpu_overrun_ms = 0.0`. | `FullPopulationLedger` accounts 100% of episodes across all 9 mutually exclusive outcome classes (`CORRECT`, `WRONG`, `ABSTAIN_SOLVABLE`, `UNIDENTIFIABLE_ABSTAIN`, `UNIDENTIFIABLE_WRONG`, `RUNTIME_EXCEPTION`, `TIMEOUT_KILLED`, `SIGNAL_KILLED`, `PROBE_COMPLETED`); on identical counterexample, `global_all_episodes.total_episodes = 2`, `strict_cpu_overruns = 1` (`+2.0043 ms`), `all_conserved = True` (`0 ns` drift across category, outcome, and domain partitions). |
| **D2: Killed Subprocess CPU Estimation Distortion** | R2 `IsolatedSubprocessExecutor` returned hardcoded/fabricated constants: `INFINITE_CPU (6ms) -> 4.0 ms` (`poll_s * 1000`), `SLEEP_STALL -> 0.05 ms`, `MEM_BLOWUP -> 0.1 ms`. | `SubprocessIsolatedRunner` launches per-episode isolated session/process group (`os.setsid()`), captures all descendants via `PR_SET_CHILD_SUBREAPER` + `/proc/<pid>/task/*/children`, reaps every PID individually via `os.wait4(pid, 0)`, and sums exact `ru_utime + ru_stime` (`cpu_is_estimated = False`). Parent cumulative `RUSAGE_CHILDREN` is never used in subprocess accounting. |
| **D3: Non-Cooperative Probe False Negative** | R2 `run_gen21_r2_experiments.py` hardcoded `"strict_cpu_overrun": False, "cpu_overrun_ms": 0.0` and only watched wall budget. | Watchdog monitors live process-tree CPU via `clock_getcpuclockid(pid)` orthogonally from `CLOCK_MONOTONIC` wall-clock; evaluates `strict_cpu_overrun` (`> budget_ms`) and `tolerance_cpu_overrun` (`> budget_ms + 0.20 ms`) on verbatim `wait4` CPU for every non-cooperative probe (`5/5` flagged on `2 ms` & `4 ms` busy loops, `SIGTERM`-ignore, and grandchild probes; `0/5` CPU / `5/5` wall on `SLEEP_STALL`). |

---

## 3. WSL2 Kernel Timing Calibration & Physical Boundary Disclosure (`data/kernel_timing_calibration_wsl2.json`)

- **Clock Resolutions**: `CLOCK_PROCESS_CPUTIME_ID = 1.0 ns`, `CLOCK_MONOTONIC = 1.0 ns`, `SC_CLK_TCK = 100` (`10 ms`, legacy `/proc/<pid>/stat` not used).
- **`os.wait4` `rusage` Precision (`20` trials × `6` synthetic CPU loads `0.1 / 0.5 / 1.0 / 2.0 / 4.0 / 10.0 ms`)**:
  - Empirical minimum step of `os.wait4` `ru_utime + ru_stime`: **`1 us`** (`struct timeval` theoretical floor; not `10 ms` tick-quantized on Linux 6.18).
  - Pre-exit `getrusage(RUSAGE_SELF)` vs `CLOCK_PROCESS_CPUTIME_ID`: median discrepancy **`-12.8` to `-23.7 us`** (syscall cost).
  - Post-exit `os.wait4` minus pre-exit `CLOCK_PROCESS_CPUTIME_ID`: median **`+480.8` to `+606.3 us`** — authentic kernel `do_exit()` / `mmput()` page-table teardown of the forked Python+NumPy address space, retained verbatim in `wait4` totals and transparently decomposed via `child_pre_task_cpu_ns`.
- **`RLIMIT_CPU` `cputimer.running` Kernel Interaction (`3.0 ms` pure CPU probe)**:
  - Without `RLIMIT_CPU`: **`135` distinct clock reads**, `2.9983 ms` observed advance (`wait4 = 3.864 ms`).
  - With `RLIMIT_CPU = 1 s`: **`2` distinct clock reads**, `0.6742 ms` observed advance (`wait4 = 4.833 ms`) due to Linux `signal->cputimer.running=1` tick caching. Disabled by default in `SubprocessIsolatedRunner`.
- **Cross-CPU SMP vs Same-CPU Affinity Watchdog (`4.0 ms` `INFINITE_CPU`, `5` trials each)**:
  - `cross_cpu_smp` (`pin_same_cpu=False`): `clock_getcpuclockid(child)` updates only at `CONFIG_HZ=250` (`~4.0 ms` ticks) -> median `wait4 = 7.099 ms` (`max 7.451 ms`, `+3.099 ms` overrun), parent monitor `2.275 ms`.
  - `same_cpu_affinity` (`pin_same_cpu=True`, default): watchdog wakeup preempts child on shared core, flushing kernel `update_curr()` every `~0.15–0.20 ms` -> median `wait4 = 4.653 ms` (`max 4.796 ms`, `+0.653 ms` overrun), `termination_latency = 0.745 ms`, parent monitor `1.423 ms`.

---

## 4. Parent-Child Accounting & Step 3 Locked Regression Summary

### 4.1 Parent-Child Real Accounting (`data/parent_child_accounting_comparison.csv`, `8` Probes × `5` Trials)
| Probe (`CPU / Wall` Budget) | Median `wait4` CPU | Median CPU Overrun | Median Term. Latency | Median Parent Mon. CPU | `strict_cpu` | `strict_wall` | Reaped PIDs |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `INFINITE_CPU` (`4 / 20 ms`) | `4.574 ms` | `+0.574 ms` | `0.767 ms` | `1.440 ms` | `5/5` | `0/5` | `1` |
| `INFINITE_CPU` (`2 / 20 ms`) | `2.604 ms` | `+0.604 ms` | `0.713 ms` | `1.331 ms` | `5/5` | `0/5` | `1` |
| `SLEEP_STALL` (`20 / 6 ms`) | `1.231 ms` | `0.000 ms` | `0.676 ms` | `1.665 ms` | `0/5` | `5/5` | `1` |
| `MEM_BLOWUP` (`20 / 20 ms`, `384 MB`) | `1.277 ms` | `0.000 ms` | `0.000 ms` | `0.804 ms` | `0/5` | `0/5` | `1` (`MemoryError`) |
| `SIGTERM_IGNORE_BUSY` (`4 / 20 ms`) | `4.687 ms` | `+0.687 ms` | `0.764 ms` | `1.410 ms` | `5/5` | `0/5` | `1` |
| `GRANDCHILD_CPU_BUSY` (`4 / 20 ms`) | `5.747 ms` | `+1.747 ms` | `1.468 ms` | `1.563 ms` | `5/5` | `0/5` | `2` (child+grandchild) |
| `GRANDCHILD_SETSID_ESCAPE` (`4 / 20 ms`) | `6.165 ms` | `+2.165 ms` | `1.367 ms` | `1.569 ms` | `5/5` | `0/5` | `2` (child+escaped) |
| `UNHANDLED_EXCEPTION` (`4 / 10 ms`, `1ms` burn) | `2.375 ms` | `0.000 ms` | `0.000 ms` | `1.293 ms` | `0/5` | `0/5` | `1` (`RuntimeError`) |

### 4.2 Targeted Locked Regression (`data/regression_r3_summary.json`, `n = 87` Episodes)
- **Unit & Adversarial Suite (`logs/test_metering_r3_unit.log`)**: **`7/7` PASS** (platform caps, all-9-outcome conservation with `0 ns` drift, two-tier + UTF-8 output bytes, `INFINITE_CPU` vs `SLEEP_STALL` vs `SIGTERM_IGNORE`, grandchild & `setsid()`-escape zero-orphan reaping, `RLIMIT_AS` + anti-`RUSAGE_CHILDREN`-accumulation, unmodified `OmegaLPMR2` invariance).
- **Full-Population Conservation**: `global_all_episodes.total_episodes = 87`, `total_measured_cpu_ns = 182,242,891` (`182.2429 ms`), `strict_cpu_overruns = 9`, `tolerance_cpu_overruns = 9`, `strict_wall_overruns = 1`, `hard_kills = 9`, `exceptions = 2`, **`all_conserved = True`** (`0 ns` / `0 count` mismatch across `by_category`, `by_outcome_class`, and `by_task_domain`).
- **Normal Solver Invariance (`B1`, `N3`, `N5`, seed `42`, `12 ms`)**: **`51/51` (`100%`) byte-identical** outputs vs unmodified `OmegaLPMR2`; `0` strict/tolerance overruns on `B1` (`15`), `B7` real (`15` at `4 ms`, `100%` abstain), `N3` (`12`), `N5` (`24`), and `D_4ms_Stress_InProcess` (`6/6`, including `5000`-char `|NEXT|` -> `'ghi\n'` in `1.2431 ms`).
- **Honest Physical Boundary Disclosures**:
  1. **User-space `SIGKILL` physical floor on tight `2 / 4 ms` non-cooperative loops**: Because Linux/WSL2 user-space watchdog wakeups (`~0.16 ms`), `SIGKILL` delivery + kernel `do_exit()` teardown (`~0.5–0.8 ms`), and multi-process grandchild reaping (`~1.3 ms`) cannot terminate instantaneously in `0 ms`, non-cooperative `2 ms` / `4 ms` loops exceed `budget + 0.20 ms` by `+0.47` to `+2.17 ms` (up to `+4.14 ms` single-trial max on grandchild burst). All real overruns are reported verbatim without smoothing or threshold relaxation.
  2. **Per-episode `fork()` overhead under tight `4 ms` total-process budget (`D_4ms_Stress_Subprocess`)**: Fresh per-episode `fork()` + `do_exit()` consumes `~1.1–1.7 ms` of child CPU before/after solver work, causing the 3 saturated `4 ms` stress cases (`adversarial_18k`, `extreme_100k`, `unsolvable_cubic_mod`) to reach `4.55–4.81 ms` total `wait4` CPU and trigger `WATCHDOG_CPU_LIMIT` (`3/6` killed, `max +0.814 ms`), whereas `D_4ms_Stress_InProcess` runs with `0/6` overruns (`<= 3.897 ms`).
  3. **Out-of-Scope Boundaries**: No A/B/C/D solver algorithms modified; no Candidate E developed; no full capability benchmark sweep executed; physical energy remains unmeasured; `G4` verdict awaits `A03` independent adversarial blind review.
