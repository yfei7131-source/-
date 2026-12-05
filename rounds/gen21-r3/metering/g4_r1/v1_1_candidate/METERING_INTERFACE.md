# PROJECT Ω / Gen-21-R3 — Unified Resource Metering Interface Contract (`METERING_INTERFACE.md`)

- **Interface Version**: `omega_metering_r3_v1.0` (Frozen prior to implementation & regression)
- **Owner**: `A02` (`rounds/gen21-r3/metering/`, branch `agy/v3-a02-metering`)
- **Consumers**: `A01` (mechanism candidate E, if any), `A03` (independent adversarial verification & blind evaluation), `A05` (workload profiling), `A06` (integration)
- **Module Path**: `rounds/gen21-r3/metering/src/resource_meter_r3.py`
- **Historical Isolation**: `rounds/gen21-r2/` remains strictly read-only; this module does **not** modify any A/B/C/D solver algorithm.

---

## 1. Frozen Protocol Constants & Non-Negotiable Rules

1. **Original Protocol Thresholds (Unchanged)**:
   - `PARETO_CPU_BUDGETS_MS = (2.0, 4.0, 8.0, 12.0, 20.0)`
   - `DEFAULT_CPU_TOLERANCE_MS = 0.20`
   - `DEFAULT_WALL_TOLERANCE_MS = 0.50`
   - `DEFAULT_MAX_OUTPUT_BYTES = 64`
   - `DEFAULT_RLIMIT_AS_MB = 384`
2. **Two-Tier Overrun Accounting (Every Episode, Zero Masking)**:
   - Every episode — regardless of `CORRECT`, `WRONG`, `ABSTAIN_SOLVABLE`, `UNIDENTIFIABLE_ABSTAIN` (`B7`/`H6`), `UNIDENTIFIABLE_WRONG`, `RUNTIME_EXCEPTION`, `TIMEOUT_KILLED`, `SIGNAL_KILLED`, or `PROBE_COMPLETED` — is evaluated against:
     - `strict_cpu_overrun`: `budget_cpu_ms is not None and measured_cpu_ns > budget_cpu_ns`
     - `tolerance_cpu_overrun`: `budget_cpu_ms is not None and measured_cpu_ns > budget_cpu_ns + cpu_tolerance_ns`
     - `cpu_overrun_ns = max(0, measured_cpu_ns - budget_cpu_ns)` (and `max_cpu_overrun_ms`)
     - Same exact two-tier rules for wall-clock (`strict_wall_overrun`, `tolerance_wall_overrun`, `wall_overrun_ns`) and `output_byte_overrun = (output_bytes_len > budget_output_bytes)`.
3. **Full-Population Conservation Invariant**:
   - Let $G$ be `global_all_episodes` and $\{S_i\}$ be any of the three mutually exclusive exhaustive partitions (`by_category`, `by_outcome_class`, `by_task_domain`). Then with **zero integer error**:
     - $G.\text{total\_episodes} = \sum_i S_i.\text{total\_episodes}$
     - $G.X = \sum_i S_i.X$ for every additive counter/nanosecond/byte field $X \in \{\text{total\_measured\_cpu\_ns}, \text{total\_parent\_monitor\_cpu\_ns}, \text{total\_combined\_cpu\_ns}, \text{total\_wall\_ns}, \text{total\_output\_bytes}, \text{strict\_cpu\_overruns}, \text{tolerance\_cpu\_overruns}, \text{strict\_wall\_overruns}, \text{tolerance\_wall\_overruns}, \text{output\_byte\_overruns}, \text{hard\_kills}, \text{exceptions}\}$
     - $G.M = \max_i S_i.M$ for every maximum field $M \in \{\text{max\_cpu\_overrun\_ns}, \text{max\_wall\_overrun\_ns}, \text{max\_peak\_rss\_bytes}\}$.
   - Accuracy subsets (`solvable_accuracy_view`, `unidentifiable_abstention_view`) are reported **separately as labeled subset views** and NEVER omit unidentifiable, abstained, errored, or killed episodes from `global_all_episodes`.
4. **No Fabricated / Interpolated CPU Accounting**:
   - `cpu_is_estimated` is always `False`.
   - Subprocess CPU is read strictly from per-PID `os.wait4(pid, 0)` `rusage` (`ru_utime + ru_stime`) across the episode's isolated process group + any orphaned/escaped descendants captured via `PR_SET_CHILD_SUBREAPER` + `/proc/<pid>/task/<tid>/children`.
   - Parent cumulative `resource.getrusage(resource.RUSAGE_CHILDREN)` is **strictly forbidden** in subprocess accounting (prevents cross-episode accumulation and `wait4` double-counting).

---

## 2. Kernel Precision & Physical Boundary Disclosure (`PlatformTimingCapabilities`)

Measured empirically on locked environment (`Linux 6.18.58.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC`, `Ubuntu 24.04.5 LTS`, `Python 3.11.2`, `NumPy 2.1.3`) and returned dynamically by `probe_platform_timing_capabilities()`:

| Metric | Empirical WSL2 6.18 Value | Operational Meaning / Physical Boundary |
| :--- | :--- | :--- |
| `CLOCK_PROCESS_CPUTIME_ID` `clock_getres` | `1.0 ns` | Primary in-process CPU clock (`time.clock_gettime_ns`). |
| `CLOCK_MONOTONIC` `clock_getres` | `1.0 ns` | Primary wall-clock (`time.perf_counter_ns`). |
| `os.wait4` `rusage` (`struct timeval`) step | `1 us` observed min step | Microsecond resolution on Linux 6.18 (not 10 ms tick-quantized). |
| `SC_CLK_TCK` | `100` (`10 ms` tick) | Legacy `/proc/<pid>/stat` is too coarse; **not used** for CPU metering. |
| `RLIMIT_CPU` granularity & `cputimer` side-effect | `1 s` (POSIX integer sec) | **Disabled by default (`set_rlimit_cpu_backstop=False`)**: empirically on Linux 6.18, setting finite `RLIMIT_CPU` activates `signal->cputimer.running=1`, degrading child `CLOCK_PROCESS_CPUTIME_ID` from live `1 ns` updates to `~4 ms` tick-cached updates. Parent `clock_getcpuclockid` + `killpg(SIGKILL)` enforces hard CPU cutoffs without freezing child clocks. |
| `clock_getcpuclockid(child_pid)` | Supported (`~0.9 us`/call) | Cross-CPU SMP updates at `CONFIG_HZ=250` (`~4.0 ms` tick); same-CPU affinity (`pin_same_cpu=True`) flushes kernel `update_curr()` on watchdog wakeup (`~0.15–0.20 ms`). |
| `PR_SET_CHILD_SUBREAPER` + `/proc/.../children` | Both supported | Captures & kills all unreaped grandchildren (including `setsid()`-escaped descendants) with zero double-counting. |
| Fork + `do_exit()` kernel teardown CPU | `~0.6–1.7 ms` (NumPy RSS) | Real OS CPU consumed by `PyOS_AfterFork_Child()` + `mmput()` page-table teardown; **never hidden** from `wait4` totals, explicitly decomposed via `child_pre_task_cpu_ns`. |
| User-space `SIGKILL` physical floor | `~0.35–0.90 ms` latency | Linux user-space watchdogs cannot achieve zero-latency sub-ms hard cutoff on non-cooperative loops; real post-trigger CPU & overruns are reported verbatim. |

---

## 3. Data Structures (Frozen Schema)

### 3.1 `EpisodeBudgetSpec`
```python
@dataclass(frozen=True)
class EpisodeBudgetSpec:
    max_cpu_ms: Optional[float] = None
    max_wall_ms: Optional[float] = None
    max_output_bytes: int = 64
    cpu_tolerance_ms: float = 0.20
    wall_tolerance_ms: float = 0.50
    rlimit_as_mb: Optional[int] = 384
    watchdog_headroom_ms: float = 0.0
```
- `trigger_threshold_cpu_ms = max_cpu_ms - watchdog_headroom_ms` (default `watchdog_headroom_ms = 0.0`, i.e., exact nominal budget trigger; never silently alters `max_cpu_ms`).
- `trigger_threshold_wall_ms = max_wall_ms - watchdog_headroom_ms`.

### 3.2 `OutcomeClass` (Mutually Exclusive Exhaustive String Enum)
- `"CORRECT"`
- `"WRONG"`
- `"ABSTAIN_SOLVABLE"`
- `"UNIDENTIFIABLE_ABSTAIN"`
- `"UNIDENTIFIABLE_WRONG"`
- `"RUNTIME_EXCEPTION"`
- `"TIMEOUT_KILLED"`
- `"SIGNAL_KILLED"`
- `"PROBE_COMPLETED"`

### 3.3 `MeteredEpisodeRecord` (Flat JSON/CSV-Serializable Dataclass)
Key fields (all timestamps/durations stored in both exact `int` nanoseconds and derived `float` milliseconds):

| Group | Fields |
| :--- | :--- |
| **Identity** | `episode_id: str`, `category: str`, `seed: Optional[int]`, `execution_mode: str` (`"IN_PROCESS"` \| `"SUBPROCESS_ISOLATED"`), `task_domain: str` (`"SOLVABLE"` \| `"UNIDENTIFIABLE"` \| `"SYNTHETIC_PROBE"`), `is_unidentifiable: bool`, `outcome_class: str`, `output: str`, `channel: str` |
| **Budgets & Triggers** | `budget_cpu_ms: Optional[float]`, `budget_wall_ms: Optional[float]`, `budget_output_bytes: int`, `cpu_tolerance_ms: float`, `wall_tolerance_ms: float`, `trigger_threshold_cpu_ms: Optional[float]`, `trigger_threshold_wall_ms: Optional[float]` |
| **CPU (Orthogonal)** | `measured_cpu_ns: int`, `measured_cpu_ms: float`, `child_utime_ns: int`, `child_stime_ns: int`, `direct_child_cpu_ns: int`, `descendants_cpu_ns: int`, `reaped_process_count: int`, `child_pre_task_cpu_ns: Optional[int]`, `child_self_clock_cpu_ns: Optional[int]`, `parent_monitor_cpu_ns: int`, `parent_monitor_cpu_ms: float`, `combined_cpu_ns: int`, `combined_cpu_ms: float`, `cpu_measurement_source: str`, `cpu_is_estimated: bool` |
| **Wall & Termination** | `measured_wall_ns: int`, `measured_wall_ms: float`, `signal_sent: bool`, `signal_sent_num: Optional[int]`, `termination_latency_ns: int`, `termination_latency_ms: float`, `last_observed_watchdog_cpu_ns: Optional[int]` |
| **Memory (Peak RSS)** | `peak_rss_bytes: int`, `vm_rss_before_bytes: int`, `vm_rss_after_bytes: int`, `vm_hwm_after_bytes: int`, `rlimit_as_bytes: Optional[int]`, `rlimit_as_applied: bool` |
| **Output Bytes** | `output_bytes_len: int`, `raw_output_bytes_len: int`, `output_truncated: bool`, `output_byte_overrun: bool` |
| **Exit & Status** | `exit_code: Optional[int]`, `termination_signal: Optional[int]`, `termination_reason: str`, `exception_type: Optional[str]`, `exception_message: Optional[str]`, `hard_killed: bool` |
| **Two-Tier Overruns** | `strict_cpu_overrun: bool`, `tolerance_cpu_overrun: bool`, `cpu_overrun_ns: int`, `cpu_overrun_ms: float`, `combined_strict_cpu_overrun: bool`, `combined_tolerance_cpu_overrun: bool`, `strict_wall_overrun: bool`, `tolerance_wall_overrun: bool`, `wall_overrun_ns: int`, `wall_overrun_ms: float` |
| **Internal Self-Report** | `internal_reported_cpu_ms: Optional[float]`, `internal_reported_wall_ms: Optional[float]` |

---

## 4. Calling Signatures

### 4.1 In-Process External Metering (Zero-Fork Cooperative Solvers A/B/C/D/E)
```python
def meter_in_process(
    solve_fn: Callable[[], Dict[str, Any]],
    budget: EpisodeBudgetSpec,
    *,
    episode_id: str,
    category: str,
    expected_output: Optional[str] = None,
    is_unidentifiable: bool = False,
    seed: Optional[int] = None,
    enforce_output_cap: bool = False,
) -> MeteredEpisodeRecord: ...
```
- Wraps `solve_fn()` with `CLOCK_PROCESS_CPUTIME_ID`, `CLOCK_MONOTONIC`, and `/proc/self/status` RSS snapshots.
- Catches uncaught exceptions (never crashes ledger) and records exact CPU/wall/RSS with `outcome_class="RUNTIME_EXCEPTION"`.
- If `solve_fn()` unexpectedly reaps a child process in-process (`RUSAGE_CHILDREN` delta > 0), that child CPU is added to `measured_cpu_ns` and flagged in `cpu_measurement_source` (preventing hidden subprocess evasion).

### 4.2 Subprocess Process-Group Isolated Metering (Non-Cooperative / Hard-Guarded Paths)
```python
class SubprocessIsolatedRunner:
    def __init__(
        self,
        *,
        pin_same_cpu: bool = True,
        poll_sleep_fine_s: float = 0.0001,
        poll_sleep_coarse_s: float = 0.0004,
        set_rlimit_cpu_backstop: bool = False,
    ) -> None: ...

    def run_callable(
        self,
        task_fn: Callable[[], Dict[str, Any]],
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str,
        expected_output: Optional[str] = None,
        is_unidentifiable: bool = False,
        seed: Optional[int] = None,
        enforce_output_cap: bool = False,
    ) -> MeteredEpisodeRecord: ...

    def run_noncooperative_probe(
        self,
        probe_name: str,
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str = "noncooperative_probe",
        probe_params: Optional[Dict[str, Any]] = None,
    ) -> MeteredEpisodeRecord: ...
```
Supported built-in `probe_name` values:
- `"INFINITE_CPU"`
- `"SLEEP_STALL"` (`probe_params={"sleep_s": 5.0}`)
- `"MEM_BLOWUP"` (`probe_params={"alloc_mb": 512}`)
- `"UNHANDLED_EXCEPTION"` (`probe_params={"burn_cpu_ms": 0.5}`)
- `"SIGTERM_IGNORE_BUSY"`
- `"GRANDCHILD_CPU_BUSY"` (`probe_params={"parent_sleeps": True | False}`)
- `"GRANDCHILD_SETSID_ESCAPE"`
- `"PURE_CPU_BURN_MS"` (`probe_params={"burn_cpu_ms": 1.0}`)

### 4.3 Full-Population Conserved Ledger & Suite Evaluator
```python
class FullPopulationLedger:
    def __init__(self, *, run_label: str = "", learn_calib_cpu_ms: float = 0.0) -> None: ...
    def record(self, rec: MeteredEpisodeRecord) -> None: ...
    def summarize(self) -> Dict[str, Any]: ...
    def assert_conservation(self) -> Dict[str, Any]: ...
    def to_episode_rows(self) -> List[Dict[str, Any]]: ...

def evaluate_suite_full_population(
    model_factory: Callable[[], Any],
    suites_by_seed: Dict[int, Dict[str, List[Tuple[str, str, str]]]],
    seeds: Sequence[int],
    categories: Sequence[str],
    budget: EpisodeBudgetSpec,
    *,
    learn_calib_cpu_ms: float = 0.0,
    unid_cats: Tuple[str, ...] = ("B7_Unidentifiable_And_Adversarial", "H6_Unidentifiable_Abstention"),
    execution_mode: str = "IN_PROCESS",
    runner: Optional[SubprocessIsolatedRunner] = None,
    run_label: str = "",
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], FullPopulationLedger]: ...
```

### 4.4 Solver Integration Contract (For `A01` / `A03`)
Any solver passed to `meter_in_process`, `SubprocessIsolatedRunner.run_callable`, or `evaluate_suite_full_population` must expose:
```python
result: Dict[str, Any] = solver.solve_episode(prompt: str, max_output_bytes: int = 64)
```
returning at minimum `"output": str` (using `"<ABSTAIN>"` for refusal) and optionally `"channel": str`, `"e2e_cpu_ms": float`, `"e2e_wall_ms": float`, `"truncated": bool`, `"budget_exceeded": bool`. Internal `"e2e_cpu_ms"` is recorded strictly as `internal_reported_cpu_ms` and **never overrides** external OS measurements.

---

## 5. Compatibility & Governance Guarantees
- Re-exports `enforce_output_byte_budget` and `EndToEndBudgetController` without altering R2 semantics.
- Does **not** relax any budget threshold (`2 / 4 / 8 / 12 / 20 ms`) or tolerance (`0.20 ms` CPU / `0.50 ms` wall).
- Independent verification by `A03` is mandatory; this contract does **not** self-certify `G4 PASS`.

---

## 6. Interface Version `omega_metering_r3_v1.1` Incremental Addendum (`Gen-21-R3-IC01-C`)

All `omega_metering_r3_v1.0` public APIs, dataclass fields, units, budget thresholds, and two-tier overrun formulas are strictly preserved. Version `omega_metering_r3_v1.1` adds the following auditable extensions:

### 6.1 Per-Episode Delegated Cgroup v2 Isolation & Fail-Closed Error (C01 / C02)
- `SubprocessIsolatedRunner` acquires a non-root delegated cgroup v2 scope via zero-fork `AF_UNIX` D-Bus (`org.freedesktop.systemd1.Manager.StartTransientUnit`, `Delegate=true`, `RUSAGE_CHILDREN` delta `= 0 ns`) or reuses an already-delegated writable parent scope (`EXISTING_DELEGATED_PARENT_CGROUP`).
- Each episode joins its dedicated sub-cgroup `ep_<pid>_<seq>_<nonce>` **before** `os.setsid()` or `task_fn()` runs; live cumulative child-tree CPU is `child_pre_cgroup_cpu_ns + cgroup_cpu_stat_usage_ns` (`os.pread(cpu.stat)`, capturing running, exited, reparented, and `setsid()`-escaped descendants). Watchdog kills atomically via `cgroup.kill = 1` and reaps every descendant via `PR_SET_CHILD_SUBREAPER` + per-PID `os.wait4(pid, 0)` until `cgroup.events` reports `populated 0`.
- **Fail-Closed Policy**: If delegated cgroup v2 (`cpu.stat`, `cgroup.kill`, `cgroup.events`, `cgroup.procs`) is unavailable, `SubprocessIsolatedRunner` raises `PlatformMeteringBlockedError` (`RuntimeError` subclass) with **zero silent fallback** to `/proc`-only polling.
- Final `measured_cpu_ns = direct_child_cpu_ns + descendants_cpu_ns` continues to come strictly from per-PID `os.wait4` (`cpu_measurement_source = "OS_WAIT4_RUSAGE_CGROUP_V2_SUBREAPER"`).
- `parent_monitor_cpu_ns` and `measured_wall_ns` now bracket **100%** of per-episode setup, monitoring, reaping, and teardown inside `_run_forked_task()`. `resource_meter_r3.py` no longer eagerly imports `numpy`.

### 6.2 Real-Time Combined-CPU Watchdog & Additive `MeteredEpisodeRecord` Fields (C03)
- `SubprocessIsolatedRunner(..., live_control_basis: str = "COMBINED_CPU_NS", poll_sleep_coarse_s: float = 0.008)`: by default, the real-time CPU watchdog enforces `live_combined_cpu_ns = live_child_tree_cpu_ns + live_parent_cpu_ns >= trigger_threshold_cpu_ms` while strictly preserving **`watchdog_headroom_ms = 0.0`** (`trigger_threshold_cpu_ms == max_cpu_ms`). Post-kill kernel teardown tail (`~0.65–1.05 ms` combined on WSL2 6.18) is disclosed verbatim with zero subtraction or estimation.
- Additive `PlatformTimingCapabilities` fields: `cgroup_v2_mounted: bool`, `cgroup_v2_delegation_available: bool`, `cgroup_v2_self_path: Optional[str]`, `live_control_default_basis: str`.
- Additive `MeteredEpisodeRecord` fields (default-initialized for backward compatibility):
  - `combined_cpu_overrun_ns: int`, `combined_cpu_overrun_ms: float`
  - `live_control_basis: str` (`"COMBINED_CPU_NS"` | `"IN_PROCESS_EXTERNAL_CLOCK"` | `"CHILD_TREE_CPU_NS"`)
  - `cgroup_v2_used: bool`, `cgroup_cpu_stat_usage_ns: Optional[int]`, `child_pre_cgroup_cpu_ns: Optional[int]`, `cgroup_procs_remaining_after_cleanup: int`
  - `trigger_observed_child_cpu_ns: Optional[int]`, `trigger_observed_parent_cpu_ns: Optional[int]`, `trigger_observed_combined_cpu_ns: Optional[int]`, `trigger_observed_wall_ns: Optional[int]`

### 6.3 Combined Full-Population Amortization & Strict Conservation Validation (C04)
- Exported `validate_record_conservation(rec: MeteredEpisodeRecord) -> None` (enforced on every `FullPopulationLedger.record(rec)`): validates exact non-negative `int` types (`bool` rejected) and exact conservation (`IN_PROCESS`: `direct_child=0`, `parent_monitor=0`, `measured=self+desc`; `SUBPROCESS_ISOLATED`: `measured=direct_child+desc`; both: `combined=measured+parent_monitor`).
- `aggregate_records()` / `FullPopulationLedger.summarize()` / `evaluate_suite_full_population()`:
  - **`amortized_cpu_ms_per_episode`** (and alias `amortized_combined_cpu_ms_per_episode`) is defined as **`(Σcombined_cpu_ns + learn_calib_cpu_ns) / N_all`** (`amortization_basis = "COMBINED_CPU_PLUS_LEARN_OVER_ALL_EPISODES"`).
  - Historical child-only amortization is retained explicitly as **`amortized_child_only_cpu_ms_per_episode = (Σmeasured_cpu_ns + learn_calib_cpu_ns) / N_all`**, alongside exact integer `learn_calib_cpu_ns`, `total_amortized_combined_cpu_ns`, and `total_amortized_child_only_cpu_ns`.
  - **Empty batch (`N_all == 0`)**: explicitly returns `amortization_valid = False`, `amortization_basis = "EMPTY_BATCH_NO_VALID_ESTIMATE"`, `amortized_cpu_ms_per_episode = None`, `amortized_combined_cpu_ms_per_episode = None`, `amortized_child_only_cpu_ms_per_episode = None`, `mean_measured_cpu_ms = None`, `mean_combined_cpu_ms = None`, `mean_wall_ms = None`.
  - Partition conservation (`by_category`, `by_outcome_class`, `by_task_domain`) additionally verifies `combined_max_cpu_overrun_ns` (`max`) alongside all additive integer counters and nanosecond totals with `0` error.
