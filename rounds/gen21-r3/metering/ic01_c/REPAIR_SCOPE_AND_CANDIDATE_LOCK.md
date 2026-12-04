# PROJECT Ω / Gen-21-R3-IC01-C — Repair Scope & Pre-Execution Candidate Lock (`REPAIR_SCOPE_AND_CANDIDATE_LOCK.md`)

- **Task ID**: `Gen-21-R3-IC01-C` (User-authorized `+1` independent production source revision quota for `A02`; historical `2/2` preregistered quota preserved untouched)
- **Candidate Lock Timestamp (UTC)**: `2026-12-04T13:42:31Z` (sealed strictly **prior** to executing the single locked regression batch)
- **Window / Branch / Start HEAD**: `A02` | `agy/v3-a02-metering` | `eb5bf8b16d286205b0780a2752bdd71b647ca364`
- **Upstream Read-Only Anchors Verified**:
  - `main`: `ce279d2560811275d3dceede29020d95a53fccff`
  - `A03` non-blind R1 evidence: `e7c5d849f6d77ed5b4d90d97c5b0bce599556757` (R1 erratum lock: `7f2d09cc0a1e04ed7599be4f5d080d4d613d514c`)
  - `A06` contracts: `5ee825a8e964ed4b438495e6d2d0f7d9594f63af` (`IC01_INTERFACE_CONTRACT.md`), `7994c5777958af55c405fd904ca4a206ad605a8f` (`IC01_B_CONTRACT_ADDENDUM.md`)
  - Paused read-only anchors: `A01` `a0622302327d5a0b1a807554ff4d9e032c838bdd`, `A04` `e38dfcbe48e7edb36e8de497900fd8751f248ca9`, `A05` `e986c67268ee62e1ea1143fc205fdc3fee3c7051`
- **Post-Lock Immutability Rule**: Zero edits to candidate source, test scripts, thresholds, or tolerances after this lock; exactly **1** locked regression batch executed under `flock -n /tmp/omega_v3_shared/heavy_bench.lock` on ext4 `/tmp/omega_v3_scratch/A02/ic01_c/`.

---

## 1. Locked Candidate Source & Test SHA256 Manifest (Pre-Execution)

| File | Role | Locked Pre-Execution SHA256 |
| :--- | :--- | :--- |
| `rounds/gen21-r3/metering/src/resource_meter_r3.py` | Candidate production metering module (`omega_metering_r3_v1.1`, patched from `3afa4d41...`) | `769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5` |
| `rounds/gen21-r3/metering/src/__init__.py` | Package exports (adds `validate_record_conservation`) | `242c109ab76b04d5407ce8ca473607109bc1df51cbe2f83c145f31010674bf3b` |
| `rounds/gen21-r3/metering/tests/test_metering_r3_unit.py` | Original A02 7-test deterministic suite (unmodified) | `41c66187b7c50b61972112fc1e14f338332613130e7a127ad201999072d69b12` |
| `rounds/gen21-r3/metering/tests/run_metering_r3_verification.py` | Original A02 87-episode verification protocol (unmodified) | `d7cb0fdf772401f7677489c5e08585233bed141722c76244065c69b083f30396` |
| `rounds/gen21-r3/metering/ic01_c/run_ic01_c_verification.py` | New IC01-C non-blind directed verification suite | `987ced068231ffc14546aadb0f2629b97ef6e4fdf2a86cb3d4c8ac0cbefba507` |

---

## 2. OS Capability Probe Summary (Pre-Lock, No Sudo, Zero System Config Changes)

- **Host**: `Linux 6.18.58.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC x86_64`, `Ubuntu 24.04.5 LTS`, `uid=1000`, Conda `omega-rd` (`Python 3.11.2`, `NumPy 2.1.3`).
- **Cgroup v2 Unified Hierarchy**: Mounted at `/sys/fs/cgroup` (`cpu`, `memory`, `pids` available).
- **Delegated Non-Root Per-Episode Cgroup v2**: Verified via zero-fork pure-Python `AF_UNIX` D-Bus (`org.freedesktop.systemd1.Manager.StartTransientUnit` with `Delegate=true`, `PIDs=[os.getpid()]`) over `/run/user/1000/bus`, migrating the runner into `/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/omega-a02-*.scope` (`RUSAGE_CHILDREN` delta `= 0 ns`). Child joins its per-episode sub-cgroup `ep_<pid>_<seq>_<nonce>` BEFORE `os.setsid()` / `task_fn()` executes, guaranteeing 100% descendant attribution in `cpu.stat` (`os.pread` `~1.36 us/call`) and atomic subtree termination via `cgroup.kill`.
- **Fail-Closed Policy**: If delegated cgroup v2 (`cpu.stat` + `cgroup.kill` + `cgroup.events` + `cgroup.procs`) is unavailable, `SubprocessIsolatedRunner` raises `PlatformMeteringBlockedError` (`BLOCKED`) with zero silent fallback to `/proc`-only polling.

---

## 3. Repair Scope (C01–C04)

- **C01 (Cumulative Attribution & Lifecycle Control)**: Per-episode delegated cgroup v2 (`cpu.stat` cumulative `usage_usec` + atomic `cgroup.kill` + `cgroup.events` `populated 0`) paired with `PR_SET_CHILD_SUBREAPER` and per-PID `os.wait4(pid, 0)`. Live child-tree CPU = `child_pre_cgroup_cpu_ns + cgroup_cpu_stat_usage_ns`, capturing exited/reaped short-lived grandchildren (`S3b`) and single/double-fork `setsid()` escapes (`S3c_1`, `S3c_2`).
- **C02 (Overhead Reduction & Full-Boundary Window)**: Removed unused eager `import numpy` from `resource_meter_r3.py`; zero-fork D-Bus bootstrap; single-pipe framed IPC; 1-line `/proc/self/statm` RSS; `1.36 us` `os.pread(cpu.stat)` replacing `/proc` BFS polling; adaptive exponential backoff (`poll_sleep_coarse_s=0.008`, `poll_sleep_fine_s=0.0001`); moved `parent_cpu0_ns..parent_cpu1_ns` and `wall0_ns..t_end_wall_ns` to bracket 100% of per-episode setup and teardown.
- **C03 (Same-Definition Real-Time Combined CPU Control & Contract Compatibility)**: Live watchdog controls `live_combined_cpu_ns = live_child_tree_cpu_ns + live_parent_cpu_ns` against `trigger_threshold_cpu_ms` while preserving `watchdog_headroom_ms = 0.0` (consistent with `IC01_INTERFACE_CONTRACT.md` L30 — no hidden early cutoff adopted; post-kill kernel teardown tail reported verbatim). All v1.0 public APIs, fields, units, and dual-tier overrun formulas preserved; additive auditable v1.1 fields appended.
- **C04 (Full Combined Amortization & Fail-Closed Conservation)**: Fixed `amortized_cpu_ms_per_episode` to `(Σcombined_cpu_ns + learn_calib_cpu_ns) / N_all`, preserved explicit `amortized_child_only_cpu_ms_per_episode`, handled empty batches (`N_all == 0`) with `amortization_valid = False` and `None` per-episode estimates, added `combined_max_cpu_overrun_ns` to partition conservation, and enforced strict non-negative exact `int` conservation in `validate_record_conservation()` and `FullPopulationLedger.record()`.

---

## 4. Frozen Execution Matrix, Statistical口径 & Expectations

- **Environment**: `OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1`, ext4 `/tmp/omega_v3_scratch/A02/ic01_c/`, non-blocking `flock -n /tmp/omega_v3_shared/heavy_bench.lock`.
- **Preserved Protocol Thresholds**: Formal Pareto CPU `{2.0, 4.0, 8.0, 12.0, 20.0} ms`, `wall = 2*B + 4 ms`, `cpu_tolerance_ms = 0.20 ms`, `wall_tolerance_ms = 0.50 ms`, `rlimit_as_mb = 384 MiB`, `max_output_bytes = 64 B`.
- **Single Batch Execution Plan**:
  1. **Original A02 7 Unit Tests (`tests/test_metering_r3_unit.py`, unmodified)**: Executed verbatim once (+ individual per-test read-only status summary without modifying assertions). *Pre-registered expectation*: under C03 combined-CPU live control (`watchdog_headroom_ms = 0.0`), killed `4 ms` probes terminate when `combined >= 4 ms` (so `child_only` may finish `< 4.0 ms`), which can conflict with legacy child-only `assert r_cpu.strict_cpu_overrun is True` in `test_02/test_04/test_05`; any such conflict is reported honestly as historical assertion incompatibility without modifying `test_metering_r3_unit.py`.
  2. **Original A02 87-Episode Verification (`tests/run_metering_r3_verification.py`, unmodified)**: Executed once in isolated scratch copy so historical `rounds/gen21-r3/metering/data/` & `logs/` remain 0-byte changed; outputs saved under `ic01_c/original_r3_regression/`.
  3. **New IC01-C Non-Blind Directed Suite (`ic01_c/run_ic01_c_verification.py`)**:
     - `PRODUCTION_BUDGET` (`12` configs × `N=2` = `24` trials on formal Pareto `2/8`, `4/12`, `8/20`, `12/28`, `20/44 ms`): tests zero combined tolerance CPU/wall/output overruns, `0 ns` integer conservation, zero orphans/leaked cgroups, and same-boundary OS truth agreement.
     - `DIAGNOSTIC` (`13` configs × `N=2` = `26` trials on non-Pareto adversarial configs `20/80`, `4/40`, `5/40`, `4/20`, `4/60`, `12/60`, `20/60`, `20/6`, `5/25`, `20/40`, `4/12` output overrun): tests C01 real-time CPU termination on `S3b` (`4×2ms` exited grandchildren) & `S3c_2` (double-fork `setsid()`), C02 low `parent_monitor_cpu_ms` on `6/25/40 ms` sleeps, and verbatim post-kill teardown tail disclosure.
     - `C04` amortization audit (`empty_batch N=0` + `mixed N=6` in `IN_PROCESS` and `SUBPROCESS_ISOLATED`, `learn_calib=64.8 ms`).
     - Unmodified `OmegaLPMR2` output invariance (`9` episodes across `B1`/`B7`/`N5` seed 42 in `IN_PROCESS` + `SUBPROCESS_ISOLATED`) + explicit post-NumPy-import `2 ms` / `4 ms` fast floor measurement (`N=2` each).
- **Governance Gate Reminder**: Self-tests NEVER confer `G4 PASS`. `G1–G3 PARTIAL`, `G4 FAIL`, `Ω-LPM-R2 NOT FROZEN`, and `H01 HOLD` remain strictly unchanged pending GPT independent audit and A03 verification.
