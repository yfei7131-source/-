# PROJECT Ω — G4-A03-01 / Phase B Adapter & Supplemental Pre-Registration Addendum

- **Task ID**: `G4-A03-01 / Phase B` (Adapter Revision `B-00`, Correctness `B-01`, Timed Resource Control `B-02`)
- **Parent Frozen Pre-Registration**: `eb83233595ad536bdaf237f44dcbec688dd4ed42:rounds/gen21-r3/validation/g4_a03_01/PRE_REGISTRATION.md` (**0 bytes modified**)
- **Locked Arm Commits**:
  - `BASE`: `b08cccc315ffdb3f4d157460739ddc38012b980a`
  - `R1a`: `e7d449116a2aaea987db4247e4f00a4f0220bba4`
  - `R1b`: `bec65b8b79b445bbbd04109f073ab7a986960478`
- **Zero Alteration of Frozen Denominators / Thresholds**: Original Phase A `37` correctness checks/arm, `84` timed episodes/arm (`252` total across 3 arms), `28` fixed warm production denominator/arm, `2/4/8/12/20 ms` CPU budgets, `0.20 ms` CPU tolerance, `0.50 ms` wall tolerance, `384 MiB`, `64 B`, and `watchdog_headroom_ms = 0.0` remain **100% unchanged**.

---

## 1. Phase B-00 Adapter Remediation (Zero Modification to Phase A Frozen Files)

1. **Per-Arm Version Mapping (`phase_b/src/g4_phase_b_adapter.py`)**:
   - `BASE` loads original `rounds/gen21-r3/metering/src/resource_meter_r3.py` & `rt_p01/src/persistent_worker_runtime.py`.
   - `R1a` & `R1b` load `rounds/gen21-r3/metering/g4_r1/v1_1_candidate/resource_meter_r3.py` & `g4_r1/rt_p01_candidate/persistent_worker_runtime.py` from their respective read-only exported commits.
   - Startup provenance gate verifies exact resolved absolute path, Git Blob SHA (`sha1("blob <size>\0<bytes>")`), file SHA256, `module.__file__`, dependency isolation (`sys.modules` check), and strict uniqueness (`BASE.rt_p01 != R1a.rt_p01 != R1b.rt_p01` and `BASE.v1_1 != R1a.v1_1`). Any mismatch aborts fail-closed (`BLOCKED`).
2. **Live Persistent-Worker Independent OS Observer (`g4_phase_b_adapter.py`)**:
   - Fixes the Phase A `RUSAGE_CHILDREN` blind spot on still-alive persistent workers: `RUSAGE_CHILDREN` ONLY reflects reaped (exited) children and therefore reads `0` while a persistent worker remains alive!
   - A03's independent observer now captures THREE independent OS ground-truth signals:
     - **Per-episode live worker CPU (independent kernel PID clock)**: `time.clock_getcpuclockid(worker.pid)` + `time.clock_gettime_ns(cid)` before & after each warm episode (`1 ns` kernel `task_struct` CPU time, independent of A02).
     - **Per-episode live cgroup CPU (independent read-only FD)**: A03 independently opens and reads `f"{worker.cg_dir}/cpu.stat"` (`usage_usec * 1000`) before & after each episode.
     - **Block-level post-`close()` `RUSAGE_CHILDREN` + `CLOCK_PROCESS_CPUTIME_ID` reconciliation**: After `runtime.close()` reaps every worker in each block (`B1.1`–`B3.3`, `B_SUPP`), A03 reconciles total kernel `RUSAGE_CHILDREN + CLOCK_PROCESS_CPUTIME_ID` directly against `Σ(episode_combined_cpu_ns) + runtime_lifecycle.total_worker_lifecycle_cpu_ns`.
   - When a worker stays alive across an episode, `indep_reaped_children_rusage_ns` is explicitly labeled `live_worker_unreaped = True` and NEVER misinterpreted as zero worker CPU.
3. **Locking, Authorization Boundary & Exception Persistence**:
   - `run_phase_b02_timed.py` acquires `fcntl.flock(LOCK_EX | LOCK_NB)` directly on `/tmp/omega_v3_shared/heavy_bench.lock` (fail-closed `BLOCKED` if busy; released in `finally:` -> `HOLDER=IDLE`).
   - Isolated worker subprocesses require an explicit runtime authorization token + locked arm SHA256 verification.
   - Per-episode JSONL & CSV persistence uses immediate `flush() + os.fsync()`; any unhandled exception writes structured `exception_evidence_<arm>.json` before propagating non-zero exit.

---

## 2. Phase B-01 Supplemental GPT Counterexamples (5 Separately Registered Checks — Outside Frozen 37-Check Denominator)

| Supp ID | Description | Target Arms | Expected Contract / Evaluation Rule |
| :--- | :--- | :---: | :--- |
| **`SUPP-01`** | Lifecycle ledger contains a `CLEAN_RETIRE` event for `worker_instance_id="w_orphan_retire"` with **no matching spawn event** (`events` has retire only, `spawns=0, retires=1`) | `BASE / R1a / R1b` | MUST raise `ValueError` (reject orphan retire without matching spawn) |
| **`SUPP-02`** | Lifecycle ledger `CLEAN_RETIRE` reports `lifetime_ep_sum_ns = 1_000_000`, while submitted episode records for that worker sum to **`1 ns`** (omitted `999,999 ns`!) | `BASE / R1a / R1b` | MUST raise `ValueError` (reject silent episode omission where `sum(records.measured_cpu_ns) < lifetime_ep_sum_ns`) |
| **`SUPP-03`** | Incomplete lifecycle ledger (`worker_spawns_count=2, worker_retires_count=1` OR omitted `events` OR omitted episodes as in `SUPP-02`) passed to `aggregate_rt_p01_records()` | `BASE / R1a / R1b` | MUST NOT label incomplete ledger as `full_lifecycle_amortization_valid=True` / `FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES` |
| **`SUPP-04`** | `R1b` `_compute_poll_timeout_s()` with `rem_cpu = 50 μs` AND `rem_wall = 50 μs` (`poll_sleep_fine_s = 100 μs`), tested for both `worker_idle=True` and `worker_idle=False` | `R1b` (static + math check) | Checks whether returned timeout exceeds remaining `50 μs` budget (`100 μs > 50 μs` -> `STILL_FAILING / NEW_REGRESSION` polling floor overshoot) |
| **`SUPP-05`** | Minimal same-environment `BASE` / `R1a` / `R1b` execution of frozen `tests/test_metering_r3_unit.py::test_02_full_population_b7_inclusion_and_exact_conservation` (capturing exact failing line & `r_kill` child vs combined CPU) | `BASE / R1a / R1b` | Determines whether A02's `test_02` failure is a `NEW_REGRESSION` from `CWD-025` patch or historical `CWD-018` `VALIDATOR_SEMANTIC_CONFLICT` at `test_metering_r3_unit.py:120` |

---

## 3. Phase B-02 Supplemental Delayed-Burst Diagnostic (Strictly Excluded From Frozen 252 Denominator)

- **Block ID**: **`B_SUPP_DELAYED_BURST`** (Role: `SUPPLEMENTAL_DIAGNOSTIC_DELAYED_BURST`; **excluded** from frozen `84/arm` (`252` total) and `28/arm` warm production denominators!)
- **Workload**: Top-level picklable callable `delayed_burst_after_8ms_sleep()` — sleeps `8.0 ms` (`time.sleep(0.008)`), then spins continuously in a tight integer loop until watchdog termination.
- **Budget (Frozen Thresholds)**: `max_cpu_ms = 4.0`, `max_wall_ms = 30.0`, `max_output_bytes = 64`, `cpu_tolerance_ms = 0.20`, `wall_tolerance_ms = 0.50`, `rlimit_as_mb = 384`, `watchdog_headroom_ms = 0.0`.
- **Sample Count**: **`3` repeats per arm × `3` arms (`BASE`, `R1a`, `R1b`) = `9` supplemental diagnostic episodes**.
- **Objective**: Directly compare `trigger_observed_combined_cpu_ns`, `final_combined_cpu_ns`, `post_trigger_tail_ms`, `measured_wall_ms`, and `last_episode_poll_iterations` across `BASE`, `R1a`, and `R1b` to isolate whether `R1b`'s sleep-polling optimization degrades delayed-burst CPU enforcement relative to `R1a` and `BASE`.
