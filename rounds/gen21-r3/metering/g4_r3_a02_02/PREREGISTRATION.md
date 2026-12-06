# PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: Formal Pre-Registration Protocol

**Status**: LOCKED PRIOR TO FORMAL EXECUTION (`V01–V05`)  
**Execution Window**: Google Antigravity A02 (Autonomous Runtime R&D)  
**Branch**: `rd/omega-a02-runtime`  
**Locked Commit 1 (T01–T04 Fixes & Deterministic Suite)**: `1a9e2f30bd736c74cffa009788d70182b6ec3699`  
**Locked R3 Baseline (Read-Only)**: `3410f1a1220833a1966be6d0240b0ed0c17dc147`  
**Locked R3 Pre-Registration Anchor (Read-Only)**: `c86df1a99ffcc02f1efe9dd13786da80dd27851c`  
**Locked Governance Matrix (`main`, Read-Only)**: `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d`

---

## 1. Governance & Scope Boundaries

- Inherited governance states remain strictly unchanged: `G1–G3 = PARTIAL`, `G4 = FAIL`, `Ω-LPM-R2 = NOT FROZEN`, `M3 LM-EGBS = RESEARCH CANDIDATE`, `Ω-Q = PAUSED`, maturity `28%`.
- Bare-metal native Linux is unavailable in this execution environment (`WSL2 6.18.58.1-microsoft-standard-WSL2`); therefore `PLATFORM_GENERALIZATION` is pre-registered as `BLOCKED`.
- Zero parameter tuning, zero workload recalibration, zero retries after Commit 2.

---

## 2. Locked Inherited Parameters (Verbatim from R3)

| Parameter | Locked Value |
|---|---|
| Workload | Shared iterative LCG (`x_0 = (seed * 2654435761) mod 2^32`; `x_{k+1} = (1664525 * x_k + 1013904223) mod 2^32`), verified via `objdump -d` (`omega_lcg_run_chunk` has zero elision and zero calls to `omega_lcg_fast_forward_verify`) |
| Short / Stress Iterations | `3,200` / `6,400,000` |
| Production Budgets | `2,000,000 ns` CPU / `12,000,000 ns` wall (`2/12 ms`); `4,000,000 ns` CPU / `20,000,000 ns` wall (`4/20 ms`) |
| V04 N0 Reference Cap | `20,000,000 ns` CPU / `100,000,000 ns` wall (diagnostic cap) |
| Production Tolerances | CPU `<= budget + 200,000 ns`; Wall `<= budget + 500,000 ns` (**judged on FULL production boundary**) |
| Cooperative Reserves | `coop_reserve_cpu_ns = 500,000`; `coop_reserve_wall_ns = 1,500,000` |
| Check Stride / Op Cap | `check_stride = 32,768`; `max_ops_per_slice = declared_ops_per_slice = 20,000,000` |
| Watchdog Headroom | `0.0 ms` |
| Memory / Checkpoint Bounds | `RLIMIT_AS = 384 MiB`; `OmegaCheckpointV2 = 64 B` (`schema_version = 2`) |
| Seeds & Runtime Flags | `seeds = (101, 102)`; `--formal-mode 1`; `--pin-cpu 1`; `force_pause_after_ops = 0` |
| Exclusive Lock | `/tmp/omega_v3_shared/heavy_bench.lock` (`LOCK_EX | LOCK_NB`, fail-closed) |

---

## 3. Locked Incremental Verification Matrix (`V01–V05`, Hard Cap `<= 42` Submissions)

| Block | Submissions | Specification |
|---|---|---|
| **V01** | `8` | Warm short (`3,200` iters) at `2/12 ms` and `4/20 ms`, `N0`/`N1` interleaved across seeds `101, 102` |
| **V02** | `8` | Warm stress (`6,400,000` iters) at `2/12 ms` and `4/20 ms`, `N0`/`N1` interleaved across seeds `101, 102` (N1 slices serve as slice 1 of 4 chains) |
| **V03** | `<= 20` | 4 N1 recovery chains (`CHAIN_2ms_s101`, `CHAIN_2ms_s102`, `CHAIN_4ms_s101`, `CHAIN_4ms_s102`), `<= 6` slices per chain incl. V02 slice 1. `CHAIN_2ms_s102` and `CHAIN_4ms_s102` execute explicit cross-OS-process worker swap (`RETIRE_WORKER <chain_id>` + `WARM_START <chain_id>`) before slice 2 |
| **V04** | `2` | Warm N0 full-stress reference (`6,400,000` iters, `20/100 ms` diagnostic cap, seeds `101, 102`) |
| **V05** | `4` | Worker cold-start short (`3,200` iters, `2/12 ms`, N0/N1 interleaved, `force_fresh=1, force_retire_after=1`, after pre-V05 `SHARED_POOL` retire) |
| **Total** | **`<= 42`** | Executed ONCE in a single `--formal-mode 1` controller session |

---

## 4. Pre-Registered Cost Boundaries, Amortization & Reconciliation Rules

1. **Full Production Single-Task Boundary**:
   - `full_production_cpu_ns = combined_cpu_ns + post_delivery_write_cpu_ns` (covers command receive/parse/admit, checkpoint read/verify, worker cgroup CPU, controller monitor/IPC, in-memory JSON serialization, and `write(STDOUT)` delivery via controller `DeliveryVoucher`).
   - `full_production_wall_ns = measured_wall_ns + post_delivery_write_wall_ns` (caller external submission-to-delivery wall time is also recorded independently).
2. **Five Strictly Separated Cost Scopes**:
   - **(A) Warm single-task production cost** (`V01–V04` full production CPU & wall).
   - **(B) Worker cold-start cost** (`V05`: `attributed_spawn + full_production + attributed_teardown`; explicitly labeled **worker cold start**, never whole-system cold start).
   - **(C) Full session cost** (controller+worker tree accounted CPU vs independent `wait4(controller_pid)`, plus external D-Bus delegation init reported separately and summed into whole-session total).
   - **(D) Cross-checkpoint chain total cost**:
     - `slices_only_full_prod_cpu_ns` = sum of `full_production_cpu_ns` across all chain slices,
     - `exclusive_lifecycle_cpu_ns` = sum of lifecycle events tagged `owner_tag == chain_id`,
     - `full_exclusive_chain_cpu_ns = slices_only_full_prod_cpu_ns + exclusive_lifecycle_cpu_ns`,
     - `shared_pool_overhead_cpu_ns = runtime_init_cpu_ns + dbus_init_cpu_ns + non_episode_cmd_sum_ns + sum(SHARED_POOL lifecycle events)`,
     - `per_shared_episode_amort_cpu_ns = shared_pool_overhead_cpu_ns / count(episodes where block != V05)` (V05 excluded because V05 pays exclusive `COLD_*` lifecycle; zero double-counting!),
     - `full_amortized_chain_cpu_ns = full_exclusive_chain_cpu_ns + slices_count * per_shared_episode_amort_cpu_ns`.
   - **(E) Pure research observer overhead** (`observer_self_cpu_ns`, `observer_self_wall_ns`, `observer_ipc_calls_during_episodes == 0`).
3. **Algebraic Conservation vs OS Consistency**:
   - Evaluated separately; raw integer nanoseconds preserved; `None` unobservables never zero-filled; residuals never smeared onto episodes.

---

## 5. Pre-Registered Section-8 A03 Admission Criteria & Falsification Rules

`CANDIDATE_FOR_INDEPENDENT_VALIDATION` is recommended **ONLY IF** all 8 criteria pass simultaneously:
1. T01: All 7 checkpoint counterexamples + legacy v1 rejected; all 4 chains complete with bit-exact outputs & exact `6,400,000` ops; both `2 ms` and `4 ms` complete verified cross-OS-process recovery (`pid_before != pid_after`).
2. T03: All 26 strict parser/domain counterexamples rejected with zero worker spawns; legal zeros preserved; `--formal-mode 1` active and rejects `force_pause_after_ops != 0`.
3. T02: 100% delivery voucher presence & identity, 100% worker lifetime conservation, `unretired_workers_count == 0`, zero observer IPC contamination, `|controller_unattributed_before_summary_print_ns| <= 200,000 ns`, and `|wait4 - full_accounted| / wait4 <= 5.0%`.
4. Full-boundary N1 compliance: 100% of warm N1 slices (`V01 + V02 + V03`) satisfy `full_production_cpu_ns <= budget_cpu_ns + 200,000 ns`, `full_production_wall_ns <= budget_wall_ns + 500,000 ns`, zero hard kills, and 100% exact outputs in V01.
5. Chain total cost efficiency: All 4 chains satisfy `full_exclusive_chain_cpu_ns / N0_V04_ref_full_cpu_ns <= 4.0` AND `full_amortized_chain_cpu_ns / N0_V04_ref_full_cpu_ns <= 4.0`.
6. Clean teardown & honesty: `residual_cgroups_after_close == 0`, `unretired_workers_count == 0`, and `worker_self_cpu_ns is None` & `worker_children_rusage_delta_ns is None` on all hard kills.
7. T04: Historical 8-record hard-kill erratum (`247,802 ns` min) and slice-only chain ratio erratum formally documented without editing R3 files.
8. Pre-registration discipline: Runner/analyzer/prereg committed before execution (`Commit 2`), total submissions `<= 42`, slices per chain `<= 6`.

If ANY criterion fails under full accounting, the failure is reported verbatim as a new counterexample and the recommendation is downgraded to `PARTIAL_RESEARCH_VALUE` or `FALSIFIED`.
