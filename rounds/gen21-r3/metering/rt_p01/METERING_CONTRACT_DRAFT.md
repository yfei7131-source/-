# PROJECT Ω / Gen-21-R3 — Versioned Metering Interface Contract Draft for A04 & A05 (`METERING_CONTRACT_DRAFT.md`)

- **Draft Contract Version**: `omega_metering_r3_v1.2_draft` (Additive superset of locked `omega_metering_r3_v1.1` and `v1.0`)
- **Status**: **`DRAFT_FOR_A04_A05_A06_REVIEW`** (Does **not** modify locked `v1.1` production source `resource_meter_r3.py`, does **not** alter `G4 FAIL` or `H01 HOLD`)
- **Upstream Contracts Referenced (Read-Only)**:
  - `A02` locked `v1.1` (`3af4d9027465843081bcf205e14ac95c87e32b86`): `rounds/gen21-r3/metering/METERING_INTERFACE.md`
  - `A03` independent audit (`3c967bc13f3d00d35163eed3142502be16b03d48`): `IC01_D_REPORT.md`
  - `A04` semantic contract (`1e887d6`): `hardware/h00-03-r3-v2/oracle01/ENGINE_SEMANTIC_CONTRACT.md` (`[PRE-A02-GUARD]`)
  - `A05` CPU ABI v0 (`b718096`): `hardware/h00-lpm-r2-workload/pre02/include/omega_lpm_r2_cpu_abi_v0.h` (`OmegaLpmMeterRecord`, `OmegaLpmBudgetSpec`)

---

## 1. Non-Negotiable Compatibility & Anti-Fabrication Principles

1. **100% Backward Compatibility with `v1.0` & `v1.1`**:
   - Every `v1.0` and `v1.1` field name, unit (`int` nanoseconds / `int` bytes / derived `float` milliseconds), `OutcomeClass` enum (all 9 mutually exclusive values), frozen Pareto thresholds (`2/4/8/12/20 ms`, `wall = 2*B + 4 ms`, `cpu_tolerance_ms = 0.20 ms`, `wall_tolerance_ms = 0.50 ms`, `rlimit_as_mb = 384 MiB`, `max_output_bytes = 64 B`), and `watchdog_headroom_ms = 0.0` default remain **strictly unchanged**.
2. **Strict No-Zero-Fill Rule for Missing / Unobservable Measurements**:
   - In Python / JSON: any metric not physically observable on an episode (e.g., `child_self_clock_cpu_ns` after `SIGKILL`, `trigger_observed_*` on a normal non-killed episode, `amortized_cpu_ms_per_episode` on an empty batch `N=0`, `energy_uj` when RAPL is unmeasured, or `ipc_roundtrip_ns` on `IN_PROCESS`) **MUST be `None` / `null`**, NEVER silently filled with `0` or `0.0`!
   - In C / C++ ABI (for A04 & A05): every optional/nullable measurement field **MUST** be paired with an explicit `uint64_t valid_fields_mask` validity bitmask (and sentinel `-1` for signed `int64_t` durations when invalid), eliminating the C `struct = {0}` silent zero-fill hazard identified in Gen-18 `OmegaR2RunStats` by A04.
3. **Strict Integer Conservation & Fail-Closed Admission**:
   - Every present counter/duration field is strictly non-negative exact `int` (`bool` rejected in Python; `int64_t >= 0` with valid bit set in C).
   - `measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns` and `combined_cpu_ns == measured_cpu_ns + parent_monitor_cpu_ns` hold with **`0 ns` drift**.
   - Unavailable OS isolation triggers explicit `BLOCKED` / `OMEGA_METER_ERR_ISOLATION_UNAVAILABLE`, NEVER silent fallback to unsandboxed execution.

---

## 2. Additive `v1.2_draft` Episode & Lifecycle Schema (Python / JSON)

All fields in `v1.1` `MeteredEpisodeRecord` remain intact. `v1.2_draft` adds an explicit `runtime_architecture` and decomposed cold/warm/lifecycle telemetry:

| Field (`v1.2_draft` Additive) | Type | Nullable (`None` when N/A) | Semantic Definition |
| :--- | :--- | :---: | :--- |
| `interface_version` | `str` | No | `"omega_metering_r3_v1.2_draft"` |
| `execution_mode` | `str` | No | `"IN_PROCESS"` \| `"SUBPROCESS_ISOLATED"` \| `"PERSISTENT_CGROUP_WORKER"` |
| `runtime_architecture` | `str` | No | `"FORK_PER_EPISODE_V1_1"` \| `"PERSISTENT_CGROUP_WORKER_RT_P01"` \| `"IN_PROCESS_COOPERATIVE"` |
| `worker_instance_id` | `Optional[str]` | Yes (`None` if in-process) | Unique worker ID (`w_<pid>_<seq>_<nonce>`) enabling per-worker lifetime conservation audit. |
| `worker_episode_index` | `Optional[int]` | Yes (`None` if in-process) | `0`-based index of this episode on `worker_instance_id` (`0` = first/cold episode on a fresh worker; `>= 1` = warm reused episode). |
| `is_cold_start` | `bool` | No | `True` iff a fresh worker was spawned immediately prior to this episode (`worker_episode_index == 0` or fork-per-episode). |
| `worker_reused` | `bool` | No | `True` iff executed on an already-warm persistent worker (`worker_episode_index >= 1`). |
| `cgroup_cpu_stat_delta_ns` | `Optional[int]` | Yes (`None` if no cgroup) | Raw kernel `cpu.stat` differential `cg_after - cg_before` for this episode (exact `int` ns). |
| `worker_children_rusage_delta_ns` | `Optional[int]` | Yes (`None` if killed / no reply) | Raw `RUSAGE_CHILDREN` delta reported by worker on normal return (`None` on hard kill — never zero-filled). |
| `ipc_send_cpu_ns` | `Optional[int]` | Yes (`None` if in-process) | Parent CPU spent serializing & sending the episode IPC request. |
| `ipc_roundtrip_wall_ns` | `Optional[int]` | Yes (`None` if in-process) | Wall duration from IPC request write start to reply receipt (or `None` if hard-killed before reply). |
| `state_audit_passed` | `Optional[bool]` | Yes (`None` if killed / not audited) | Result of `WorkerStateGuard` 10-invariant check post-episode (`None` when worker killed before audit). |
| `state_audit_dirty_reasons` | `List[str]` | No (`[]` when clean) | Explicit list of detected pollution/lifecycle triggers (`ENV_MUTATED`, `SYS_MODULES_MUTATED`, `FD_LEAK`, `SPAWNED_DESCENDANTS`, `ESCAPED_DESCENDANT_PROC`, `RUNTIME_EXCEPTION`, `RSS_GROWTH`, etc.). |
| `worker_recycled_after_episode` | `bool` | No | `True` iff worker was killed or retired immediately following this episode. |
| `attributed_spawn_cpu_ns` | `int` | No (`0` on warm reuse) | Full worker spawn CPU (parent + pre-cgroup + boot cgroup) triggered by this episode (`0` when warm worker reused). |
| `attributed_spawn_wall_ns` | `int` | No (`0` on warm reuse) | Full worker spawn wall-clock triggered by this episode (`0` when warm worker reused). |
| `attributed_teardown_cpu_ns` | `int` | No (`0` if worker kept warm) | Explicit post-episode worker retirement/teardown CPU (if retired cleanly after this episode; kill teardown is already inside `measured_cpu_ns` + `parent_monitor_cpu_ns` so never double-counted!). |
| `attributed_teardown_wall_ns` | `int` | No (`0` if worker kept warm) | Explicit post-episode worker retirement wall-clock. |
| `episode_total_with_lifecycle_cpu_ns` | `int` | No | Exact conserved sum `combined_cpu_ns + attributed_spawn_cpu_ns + attributed_teardown_cpu_ns`. |
| `energy_uj` | `Optional[int]` | Yes (`None` when unmeasured) | Physical energy in microjoules; **MUST remain `None`** until hardware RAPL/power instrumentation is verified (never `0`). |

### Ledger-Level Lifecycle & Amortization Extensions (`aggregate_runtime_ledger`)
In addition to all `v1.1` `global_all_episodes` fields (`amortized_cpu_ms_per_episode`, `amortized_child_only_cpu_ms_per_episode`, `amortization_valid`, etc.), `v1.2_draft` exposes:
- `runtime_init_cpu_ns`, `runtime_init_wall_ns` (one-time D-Bus cgroup delegation cost — never dropped!)
- `total_worker_spawn_cpu_ns`, `total_worker_teardown_cpu_ns`, `total_worker_lifecycle_cpu_ns = runtime_init_cpu_ns + total_worker_spawn_cpu_ns + total_worker_teardown_cpu_ns`
- `cold_episodes_count`, `warm_episodes_count`, `worker_spawns_count`, `worker_recycles_count`, `worker_kills_count`
- `amortized_episode_combined_only_ms_per_episode` = `(Σcombined_cpu_ns + learn_calib_cpu_ns) / N_all` (or `None` when `N_all == 0`)
- **`amortized_full_lifecycle_cpu_ms_per_episode`** = `(Σcombined_cpu_ns + total_worker_lifecycle_cpu_ns + learn_calib_cpu_ns) / N_all` (or `None` when `N_all == 0`)
- `worker_lifetime_conservation_all_ok: bool` (exact `0 ns` check across every retired worker: `boot_cg + Σep_measured + idle_teardown_cg == final_cg_usage_ns`, plus independent `lifetime_cg_vs_wait4_diff_ns` report).

---

## 3. Concrete Integration Mapping for A04 (`ENGINE_SEMANTIC_CONTRACT`) & A05 (`omega_lpm_r2_cpu_abi_v0.h`)

### 3.1 Proposed C ABI v1.2 Extension Struct (Bridging A05 `OmegaLpmMeterRecord` & A04 `[PRE-A02-GUARD]`)

Current A05 `omega_lpm_r2_cpu_abi_v0.h` (`OmegaLpmMeterRecord`, L214–227) mirrors `v1.0` and lacks `parent_monitor_cpu_ns`, `combined_cpu_ns`, lifecycle costs, and nullable field bitmasks. Below is the recommended additive C ABI v1.2 struct (zero breaking changes to existing `OmegaLpmEngine` / `omega_lpm_engine_solve_episode` signatures):

```c
#define OMEGA_METER_ABI_VERSION_MAJOR 1u
#define OMEGA_METER_ABI_VERSION_MINOR 2u

/* Explicit validity bitmask — prevents silent C zero-fill of unavailable metrics */
enum OmegaMeterValidBits : uint64_t {
    OMEGA_MV_MEASURED_CPU_NS        = (1ULL << 0),
    OMEGA_MV_PARENT_MONITOR_CPU_NS  = (1ULL << 1),
    OMEGA_MV_COMBINED_CPU_NS        = (1ULL << 2),
    OMEGA_MV_MEASURED_WALL_NS       = (1ULL << 3),
    OMEGA_MV_CHILD_SELF_CLOCK_NS    = (1ULL << 4), /* unset on SIGKILL */
    OMEGA_MV_CGROUP_DELTA_NS        = (1ULL << 5),
    OMEGA_MV_TRIGGER_TELEMETRY      = (1ULL << 6), /* set ONLY when watchdog triggered */
    OMEGA_MV_LIFECYCLE_COSTS        = (1ULL << 7),
    OMEGA_MV_PEAK_RSS_BYTES         = (1ULL << 8),
    OMEGA_MV_ENERGY_UJ              = (1ULL << 9)  /* UNSET while physical energy unmeasured */
};

typedef enum OmegaMeterExecMode {
    OMEGA_EXEC_IN_PROCESS               = 0, /* A04 Mode E1 deterministic / cooperative */
    OMEGA_EXEC_SUBPROCESS_FORK_V1_1     = 1, /* Locked v1.1 fresh fork per episode */
    OMEGA_EXEC_PERSISTENT_CGROUP_WORKER = 2  /* RT-P01 persistent cgroup v2 worker */
} OmegaMeterExecMode;

typedef struct OmegaMeterRecordV12 {
    uint32_t abi_major;                    /* = 1 */
    uint32_t abi_minor;                    /* = 2 */
    uint64_t valid_fields_mask;            /* bitmask of OmegaMeterValidBits */
    uint32_t exec_mode;                    /* OmegaMeterExecMode */
    uint32_t outcome_class;                /* 9-value OutcomeClass enum */

    /* Core OS-authoritative counters (-1 when corresponding valid bit is 0) */
    int64_t  direct_child_cpu_ns;
    int64_t  descendants_cpu_ns;
    int64_t  measured_cpu_ns;              /* == direct_child_cpu_ns + descendants_cpu_ns */
    int64_t  parent_monitor_cpu_ns;        /* == 0 in IN_PROCESS; >= 0 in isolated modes */
    int64_t  combined_cpu_ns;              /* == measured_cpu_ns + parent_monitor_cpu_ns */
    int64_t  measured_wall_ns;
    int64_t  child_self_clock_cpu_ns;      /* -1 when SIGKILL prevented reply */
    int64_t  cgroup_cpu_stat_delta_ns;     /* -1 when no cgroup */

    /* Lifecycle & Cold/Warm Attribution */
    int64_t  attributed_spawn_cpu_ns;
    int64_t  attributed_teardown_cpu_ns;
    int64_t  energy_uj;                    /* -1 while OMEGA_MV_ENERGY_UJ == 0 */
    uint64_t peak_rss_bytes;

    /* Trigger Telemetry (valid iff OMEGA_MV_TRIGGER_TELEMETRY bit set) */
    int64_t  trigger_observed_combined_cpu_ns;
    int64_t  trigger_observed_wall_ns;
    int64_t  termination_latency_ns;

    /* Dual-Tier Overruns & Output */
    int64_t  cpu_overrun_ns;               /* child-only overrun */
    int64_t  combined_cpu_overrun_ns;      /* production combined overrun */
    int64_t  wall_overrun_ns;
    uint32_t output_bytes_len;
    uint8_t  strict_cpu_overrun;
    uint8_t  tolerance_cpu_overrun;
    uint8_t  combined_strict_cpu_overrun;
    uint8_t  combined_tolerance_cpu_overrun;
    uint8_t  strict_wall_overrun;
    uint8_t  tolerance_wall_overrun;
    uint8_t  output_byte_overrun;
    uint8_t  hard_killed;
    uint8_t  cpu_is_estimated;             /* MUST always be 0 (false) */
    uint8_t  is_cold_start;
    uint8_t  worker_reused;
    uint8_t  worker_recycled_after_episode;
} OmegaMeterRecordV12;
```

### 3.2 Responsibilities Split Across A02, A04, and A05

| Layer | Owner | Exact Contract Boundary |
| :--- | :---: | :--- |
| **External OS Metering, Cgroup Isolation, Watchdog, Conservation Ledger** | **A02** | Owns `OmegaMeterRecordV12` filling, `combined_cpu_ns` watchdog, `cgroup.kill`, `WorkerStateGuard` pollution audit, cold/warm/amortized ledger, and `valid_fields_mask` verification. Engine self-reported `e2e_cpu_ns` / `decision_cpu_ms` / `search_cpu_ms` is recorded strictly as diagnostic `internal_reported_*` and **never overrides** A02 OS fields. |
| **Deterministic Engine Semantics, Arena Reset & Offline Learning API** | **A04** | Exposes `omega_lpm_engine_reset_episode_state(engine)` (called inside the persistent worker between episodes), separates ABI errors (`OmegaStatus < 0` -> A02 `RUNTIME_EXCEPTION`) from algorithmic `ABSTAIN` (`budget_exceeded == 0` vs `1`), and exposes offline `wake_sleep_compress` / `calibrate_counterfactual` so A02 wraps and meters them into `learn_calib_cpu_ns` without double-counting. Supports Mode E1 (`max_cpu_ns = UNBOUNDED`, logical `max_evals`) and Mode E2 (A02-guarded real-time budgets). |
| **Workload IR V6+ Profiling, Micro-Kernel Cost Model & Opt-CPU Baseline** | **A05** | Consumes A02 `v1.2_draft` JSONL/CSV ledgers with explicit separation of `is_cold_start`, `worker_reused`, `measured_cpu_ns`, `parent_monitor_cpu_ns`, `attributed_spawn_cpu_ns`, and `amortized_full_lifecycle_cpu_ms_per_episode`, preventing persistent-worker spawn/teardown or IPC overhead from being misattributed to `OP_L1–OP_L7` compute kernels. |

### 3.3 Version Negotiation & Evolution Rule
- Callers negotiate capability via `interface_version` (`"omega_metering_r3_v1.1"` vs `"omega_metering_r3_v1.2_draft"`) or C `abi_major`/`abi_minor` + `valid_fields_mask`.
- Any consumer expecting `v1.1` can read all `v1.2_draft` records via `record.to_v1_1_dict()` (strict subset of identical field names/units) with zero schema breakage.
- Unmeasured hardware telemetry (e.g., RAPL `energy_uj`, hardware PMU cycles) MUST stay `None` / valid-bit `0` until explicitly implemented and verified in a future authorized round (`H01` remains `HOLD`).
