# PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: Minimal Defect Closure & A03 Independent Validation Admission Report

**Execution Window**: Google Antigravity A02 (Autonomous Runtime R&D)  
**Repository**: `https://github.com/yfei7131-source/-`  
**Branch**: `rd/omega-a02-runtime`  
**Writable Directory**: `rounds/gen21-r3/metering/g4_r3_a02_02/` *(zero modifications to R3 or earlier anchors)*

---

## 1. Executive Summary & Locked Scientific Governance

| Anchor / Artifact | Exact 40-Character SHA / Value |
|---|---|
| Locked Governance Matrix (`main`, read-only) | `b5d817645d6c0417e4e2ddfaed3a811f3c9b775d` |
| Locked R3 Baseline (read-only) | `3410f1a1220833a1966be6d0240b0ed0c17dc147` |
| Locked R3 Pre-Registration (read-only) | `c86df1a99ffcc02f1efe9dd13786da80dd27851c` |
| **Commit 1** (Counterexample repro + T01–T04 fixes + deterministic suite) | `1a9e2f30bd736c74cffa009788d70182b6ec3699` |
| **Commit 2** (Pre-registration + dependency lock + V01–V05 runner/analyzer) | `8bcff7c7fa1d2bafd9bbb0f95622625607e0d5ba` |
| Formal Matrix Execution (`V01–V05`) | Executed **ONCE** after Commit 2 under `/tmp/omega_v3_shared/heavy_bench.lock` (`31 / 42` submissions) |
| **A02 Recommendation** | **`CANDIDATE_FOR_INDEPENDENT_VALIDATION`** (`8/8` Section-8 admission criteria `PASS` in A02 self-verification; awaits independent A03 validation & GPT/User adjudication) |

**Locked Governance States (Strictly Unchanged)**:
- `G1–G3 = PARTIAL`, **`G4 = FAIL`**, `Ω-LPM-R2 = NOT FROZEN`, `M3 LM-EGBS = RESEARCH CANDIDATE`, `Ω-Q = PAUSED`, maturity **`28%`**.
- `PLATFORM_GENERALIZATION = BLOCKED` (WSL2 `Linux 6.18.58.1-microsoft-standard-WSL2`, `cpuset_enforced = false`; no bare-metal native Linux host provisioned).
- No R4 expansion initiated; no R3 or earlier files modified; R3-A `persistent_worker_runtime_r3a.py` SHA256 (`56abcc04dfe73df8f04c415e1a92fdebe807233274c743d7b4bd2b9fe8e92cda`) verified intact.

---

## 2. Audit Closure Matrix (`R3-AUD-01` through `R3-AUD-06`)

| Audit ID | Defect / Gap in R3 | Live R3 Reproduction (`omega_native_runner_r3_ro`) | V2 Closure (`g4_r3_a02_02`) | Verification Result |
|---|---|---|---|---|
| **`R3-AUD-01`** | Checkpoint validated wire FNV-1a only; tampered `state_x` / `completed_iters` with recomputed FNV-1a accepted | **Reproduced live**: tampered `state_x` returned corrupt `847562426` (exp `1502055253`); tampered `completed_iters=3000` skipped to `200` ops & returned `1617667037` | `OmegaCheckpointV2` (`64 B`, `schema_version=2`, rejects v1), 5-layer verify: FNV-1a + $O(\log n)$ mod-$2^{32}$ math check + CSPRNG session provenance registry w/ anti-replay + work-delta check + controller-audited cum CPU | **CLOSED** (`7/7` mandatory CEs + legacy v1 rejected; `4/4` V03 chains exact; `objdump` confirms iterative compute loop) |
| **`R3-AUD-02`** | `8,790,997 ns` (`8.014%`) unattributed gap between `wait4` (`109.70 ms`) and accounted (`100.91 ms`) | Diagnosed from read-only R3 JSONL: `+5,819,177 ns` delivery + ~112 observer `INFO` IPC calls, pre-main startup CPU discarded, non-ep command framing unrecorded | Pre-main startup CPU booked into `runtime_init_cpu_ns`, `DeliveryVoucher` post-`write(STDOUT)` per submission, zero observer `INFO` IPC during episodes, exhaustive `controller_cpu_ledger` | **CLOSED** (`wait4 72,758,000 ns` vs accounted `72,667,990 ns` -> **`+90,010 ns / +0.1237%`**, ~98× tighter than R3!) |
| **`R3-AUD-03`** | Missing post-`pcpu1` JSON serialization & `write(STDOUT)` delivery CPU/wall; observer `INFO` polluted controller | Verified in R3 `native_harness.py` lines 313 & 332 (`self.get_info()` sent before & after every episode) | Every `RUN_RESULT` carries `active_worker_*` (zero observer `INFO` IPC); `DeliveryVoucher` records exact post-delivery CPU (`12.8–77.8 us`) & wall; all tolerances judged on **full production boundary** | **CLOSED** (`31/31` vouchers matched; `0` observer IPC calls; `17/17` warm N1 slices pass full boundary `<= +91.2 us`) |
| **`R3-AUD-04`** | `sscanf("%llu")` silently wrapped negative `-1` to `18446744073709551615`; `force_pause_after_ops` allowed in formal runs | **Reproduced live**: `RUN ... -1 ...` admitted & completed with `budget_cpu_ns = 18446744073709551615` | Zero `sscanf`/`atoi` symbols (`nm -u` verified); strict space-delimited tokenizer + checked u64/u32/bool01 parsers + overflow ceilings + `--formal-mode 1` rejects `force_pause_after_ops != 0` | **CLOSED** (`26/26` invalid cases rejected w/ `0` worker spawns; legal zeros preserved; CLI `--formal-mode -1` exits `2`) |
| **`R3-AUD-05`** | Cold-start & cross-process chain lifecycle costs lacked explicit exclusive vs shared-pool separation & D-Bus boundary | R3 `E08` ratio (`1.059–1.197×`) omitted delivery & explicit cross-process swap lifecycle; `E06` lacked explicit worker-only scope label | Lifecycle events tagged (`SHARED_POOL`, `CHAIN_*`, `COLD_*`) with exact partition; 5 scopes (`A–E`) separated; explicit cross-process swaps on `2 ms` & `4 ms` charged exclusively + pre-registered shared amortization | **CLOSED** (`4/4` chains `1.068–1.357×` exclusive, `1.167–1.632×` amortized, zero double-counting; V05 labeled worker cold-start only) |
| **`R3-AUD-06`** | R3 report misstated all-8 hard-kill min post-trigger CPU as `261,793 ns` instead of `247,802 ns` (`E05_G2_3`) & omitted slice-only scope caveat | Re-audited all 8 read-only R3 hard-kill records via `src/audit_r3_history_t04.py` | Recorded exact 8-record erratum (`247,802–308,495 ns`, med `286,625 ns`, `0/8` pass unchanged) & slice-only chain ratio erratum without editing R3 files | **CLOSED** (`data/t04_r3_historical_erratum.json`, `logs/t04_historical_erratum.log`) |

---

## 3. T01 (`R3-AUD-01`): 5-Layer Checkpoint Semantic Validity & Provenance

### 3.1 Live Counterexample Reproduction on Read-Only R3
Compiled read-only `g4_r3_a02_01/src/omega_native_runner.c` (`sha256 = 0a10b496c015a24c12071c48d8dc4060a91c6e9043d1d2db4620065f654463cd`) to scratch and executed `tests/test_r3_02_deterministic.py::test_01`:
- **`R3-AUD-01a` (tampered `state_x ^ 0xDEADBEEF` + recomputed FNV-1a)**: R3 silently admitted (`status = COMPLETED`) and output **`847562426`** instead of true LCG output **`1502055253`**.
- **`R3-AUD-01b` (tampered `completed_iters: 1024 -> 3000` + recomputed FNV-1a)**: R3 silently admitted, executed only `200` ops (skipping `1,976` iterations), and output **`1617667037`** instead of **`1502055253`**.

### 3.2 Five-Layer V2 Architecture (`OmegaCheckpointV2`, 64 B, `schema_version = 2`)
1. **Wire Integrity (NOT authentication)**: 64-bit FNV-1a checksum over bytes `0..55`; legacy `schema_version = 1` explicitly rejected as `LEGACY_CHECKPOINT_V1_UNSUPPORTED`.
2. **Mathematical State Validity**: Exact $O(\log n)$ mod-$2^{32}$ affine verifier `omega_lcg_fast_forward_verify(seed, completed_iters) == state_x` executed at controller admission and worker pause (`378–1,151 ns` metered per slice; `687–3,699 ns` total per recovery chain).
   - **Compute Non-Elision Audit (`logs/build_and_objdump_audit_v2.log`)**: `gcc -O2 -std=c11 -Wall -Wextra -Werror` (`gcc 13.3.0`, binary `sha256 = afd72427aff426f215408853337c06db2cd81c6010190a7230f8bd89c14bdfff`); `objdump -d --disassemble=omega_lcg_run_chunk` confirms the exact 5-instruction iterative loop (`imul $0x19660d`, `add $0x3c6ef35f`, `add $0x1`, `cmp`, `jne`) with **zero calls** to `omega_lcg_fast_forward_verify`.
3. **Runtime Provenance & Single-Use Anti-Replay**: 128-bit per-session OS CSPRNG key (`getrandom(2)`) keys `provenance_tag` inside controller-resident `CheckpointProvenanceRegistry` (supporting cross-OS-process worker recovery while blocking externally crafted math-valid checkpoints and marking each entry `consumed = true` before dispatch to block replay). *Explicit scope boundary*: proves provenance strictly within a single-host controller session trust boundary, not distributed PKI.
4. **Executed Work Consistency**: Controller asserts `ops_executed_this_slice > 0` and `completed_iters == prev_completed + ops_executed_this_slice` before issuing any checkpoint.
5. **Audited Cumulative CPU**: Controller overwrites worker-reported `reported_cum_cpu_ns` with its OS-cgroup + parent-monitored audited cumulative CPU before stamping `provenance_tag`, and verifies exact equality against `trusted_cum_cpu_ns` on resume.

### 3.3 Deterministic Closure Matrix (`tests/test_r3_02_deterministic.py`, 6/6 OK, 0 warnings)
All 7 mandatory checkpoint counterexamples + legacy v1 rejected with `admitted = false`, `worker_spawned = false`, `ops_executed_this_slice = 0`, and metered rejection CPU:
- **CE1** (`state_x` tamper + valid FNV-1a): `CHECKPOINT_MATH_STATE_MISMATCH`
- **CE2** (`completed_iters` tamper + valid FNV-1a): `CHECKPOINT_MATH_STATE_MISMATCH` (`completed_iters=0` -> `SEMANTICALLY_INVALID_CHECKPOINT_PROGRESS`)
- **CE3** (input / schema / task mismatch): `CHECKPOINT_SEED_MISMATCH`, `CHECKPOINT_TOTAL_ITERS_MISMATCH`, `LEGACY_CHECKPOINT_V1_UNSUPPORTED`, `INVALID_CHECKPOINT_SCHEMA_VERSION`, `INVALID_CHECKPOINT_TASK_OR_ALGO`, `CORRUPT_CHECKPOINT_CHECKSUM_MISMATCH`
- **CE4** (abnormal `slice_index` in `{0, 64, 0xFFFFFFFF}`): `INVALID_CHECKPOINT_SLICE_INDEX`
- **CE5** (forged `reported_cum_cpu_ns = 0` / `2^64 - 1`): `FORGED_CHECKPOINT_CUMULATIVE_CPU` / `CHECKPOINT_CUM_CPU_OVERFLOW`
- **CE6** (duplicate replay of real issued checkpoint): First resume succeeds bit-identically; second replay rejected as `DUPLICATE_CHECKPOINT_REPLAY`
- **CE7** (externally crafted math-valid `state_x == LCG(seed, 2048)` + valid FNV-1a): `UNTRUSTED_CHECKPOINT_PROVENANCE`
- **Cross-Process Multi-Resume**: 3-slice deterministic chain across `worker_pid 96555 -> 96556` summed exact `3,200` ops and matched `expected_lcg_output(102, 3200)`.

---

## 4. T03 (`R3-AUD-04`): Strict Native Parameter Validation & `--formal-mode 1`

- **Live R3 Reproduction**: Sending `RUN r3_repro_neg_u64 0 1 101 3200 -1 12000000 0 0 0 0 0 0 0 0 NONE` to read-only R3 was admitted (`status = COMPLETED`) with `budget_cpu_ns = 18446744073709551615`.
- **V2 Implementation**: Completely eliminated `sscanf()` and `atoi()` (`nm -u` confirms `NO_SSCANF_OR_ATOI_FOUND`). Uses strict space-delimited tokenizer (`split_strict_spaces`), overflow-checked `parse_strict_u64`/`parse_strict_u32`/`parse_strict_bool01`, arithmetic ceiling (`OMEGA_MAX_BUDGET_NS = 10^16 ns`), and `--formal-mode 1` (default) rejecting `force_pause_after_ops != 0` with `FORBIDDEN_TEST_HOOK_IN_FORMAL_MODE`.
- **Verification**: All **`26/26`** invalid cases (negative/signed `+`, u64/u32 overflow, trailing garbage `2000000abc`, float `2000.5`, hex `0x1000`, missing/extra fields, double space/tab, invalid mode `2`, task_kind `999`, bool `2`, illegal zeros for budget/iters/N1 ops/stride/decl, overflow ceiling, N0 non-zero N1 params, infeasible coop reserve, and `force_pause_after_ops=1024` in `--formal-mode 1`) rejected with `worker_spawned = false` and metered CPU. Legal zeros (`N0` zeroed N1 fields; `N1` `coop_reserve = 0`) completed normally. Invalid CLI flag `--formal-mode -1` exits `2`.

---

## 5. T04 (`R3-AUD-06`): Historical Statistical Erratum (Read-Only R3 Audit)

Re-audited read-only `g4_r3_a02_01/data/formal_e01_e08_raw.jsonl` (`sha256 = 86029b8dda5de3822ff5f2f602853bc87143cd676edbe8376fd463ba4d6427a6`) via `src/audit_r3_history_t04.py`:

| Experiment | Episode ID | Budget CPU (ns) | Trigger Error (ns) | Post-Trigger CPU (ns) | Final Excess (ns) | Wall Term. Latency (ns) |
|---|---|---:|---:|---:|---:|---:|
| `E03` | `E03_N0_s101` | 2,000,000 | +57,183 | 281,614 | +338,797 | 223,155 |
| `E03` | `E03_N0_s102` | 2,000,000 | +41,311 | 291,636 | +332,947 | 259,479 |
| `E03` | `E03_N0_s103` | 2,000,000 | +911,936 | **308,495** *(max)* | +1,220,431 | 253,330 |
| `E04` | `E04_N0_s101` | 4,000,000 | +55,233 | 269,509 | +324,742 | 210,578 |
| `E04` | `E04_N0_s102` | 4,000,000 | +55,590 | 292,296 | +347,886 | 249,520 |
| `E04` | `E04_N0_s103` | 4,000,000 | +54,892 | 261,793 *(E03/E04 min)* | +316,685 | 208,098 |
| `E05` | `E05_G2_2_noncoop_spin_bclass` | 2,000,000 | +57,445 | 306,128 | +363,573 | 224,772 |
| `E05` | `E05_G2_3_fork_escape_setsid_bclass` | 4,000,000 | +55,115 | **247,802** *(true all-8 min)* | +302,917 | 201,696 |

- **Erratum 1 (Hard-Kill Range)**: R3 prose misstated `261,793 ns` (from the `E03/E04` A-class subset `E04_N0_s103`) as the lower bound; the true all-8 range is **`247,802 .. 308,495 ns`** (median `286,625 ns`, min = `E05_G2_3_fork_escape_setsid_bclass`). Trigger error met `<= +200 us` in `7/8`; final excess met `<= +200 us` in **`0/8`** (`+302,917 .. +1,220,431 ns`). Historical hard-kill conclusion (`FAIL`) is **unchanged**.
- **Erratum 2 (Chain Ratio Scope)**: R3's reported `1.059–1.197×` N1/N0 chain ratio represented **slice-only pre-delivery CPU** (excluding post-delivery JSON/stdout write, cross-process swap lifecycle, and D-Bus init) and must not be quoted as full end-to-end cost.

---

## 6. T02 (`R3-AUD-02/03/05`) & T05 (`V01–V05`): Full Accounting, 5 Cost Scopes, & Incremental Verification

Executed ONCE after Commit 2 under `/tmp/omega_v3_shared/heavy_bench.lock` (`31 / 42` submissions: `V01=8`, `V02=8`, `V03=9`, `V04=2`, `V05=4`; `--formal-mode 1`, `--pin-cpu 1`, `force_pause_after_ops = 0`).

### 6.1 Root-Cause Closure of R3's `8,790,997 ns` Unattributed Gap
In R3, `wait4` (`109,696,000 ns`) exceeded accounted CPU (`100,905,003 ns`) by `8,790,997 ns` (`8.014%`) due to: (1) `+5,819,177 ns` from unattributed `fgets()` + post-`pcpu1` JSON `printf`/`fflush` AND ~112 observer `INFO` IPC commands injected into the controller by R3's harness, (2) discarded pre-`main()` ELF/libc startup CPU, and (3) unrecorded non-episode command framing. In V2, all three are instrumented and observer `INFO` IPC is eliminated (`0` calls during episodes).

### 6.2 Five Strictly Separated Cost Scopes (`A–E`)

#### Scope (A): Warm Single-Task Production Cost (**Full Submission-to-Delivery Boundary**)
Every episode is judged strictly on `full_production_cpu_ns = combined_cpu_ns + post_delivery_write_cpu_ns` and `full_production_wall_ns = measured_wall_ns + post_delivery_write_wall_ns`:
- **Post-delivery JSON serialization + `write(STDOUT)` voucher (`31/31` episodes)**: `min = 12,849 ns`, `median = 25,513 ns`, `max = 77,799 ns`, `sum = 928,232 ns` CPU (`12,770 .. 78,541 ns`, `sum = 1,098,186 ns` wall).
- **`V01` Warm Short (`3,200` iters, `8/8` bit-exact)**:
  - `N0` (`n=4`): full CPU `123,965 .. 185,777 ns` (med `141,456 ns`); full wall `109,974 .. 216,162 ns` (caller external e2e wall `211,171 .. 322,380 ns`).
  - `N1` (`n=4`): full CPU `86,006 .. 163,046 ns` (med `125,902 ns`); full wall `94,899 .. 154,434 ns` (caller external e2e wall `186,111 .. 320,326 ns`).
- **All `17/17` Warm `N1` Slices (`V01`×4 + `V02`×4 + `V03`×9)**:
  - **`17/17` PASS** full CPU `<= budget + 200,000 ns` (**max excess = `+91,197 ns`** on `V02_2ms_N1_s102`: `full_cpu = 2,091,197 ns`, incl. `30,067 ns` post-delivery write).
  - **`17/17` PASS** full wall `<= budget + 500,000 ns` (`max excess = -9,385,291 ns`).
  - **`0/17` hard kills**.
- **`V02` `N0` Stress Hard Kills (`6.4M` iters, `0/4` pass `+200 us` final excess -> re-confirms `FINAL_RESOURCE_CONTROL` hard-kill failure!)**:

| Episode ID | Budget (ns) | Trigger Error (ns) | Post-Trig Pre-Deliv (ns) | Post-Trig Full (ns) | Full Prod CPU (ns) | Full CPU Excess (ns) | Wall Term. Lat. (ns) | Unobservables `null` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `V02_2ms_N0_s101` | 2,000,000 | +3,359,468 | 434,175 | 457,396 | 5,816,864 | **+3,816,864** | 513,262 | Yes (`null`/`null`) |
| `V02_2ms_N0_s102` | 2,000,000 | +18,999 | 327,825 | 352,561 | 2,371,560 | **+371,560** | 287,262 | Yes (`null`/`null`) |
| `V02_4ms_N0_s101` | 4,000,000 | +13,672 | 362,673 | 388,186 | 4,401,858 | **+401,858** | 427,394 | Yes (`null`/`null`) |
| `V02_4ms_N0_s102` | 4,000,000 | +712,914 | 245,539 | 271,134 | 4,984,048 | **+984,048** | 229,895 | Yes (`null`/`null`) |

*Honest anomaly note*: `V02_2ms_N0_s101` suffered a `+3.36 ms` WSL2 scheduler preemption spike before the watchdog `ppoll` fired, demonstrating once again that non-RT WSL2 cannot bound uncooperative `N0` hard-kill CPU tails.
- **`V04` Warm `N0` Reference (`6.4M` iters, `2/2` bit-exact)**: `s101` full CPU `6,264,405 ns` (`6,218,241 ns` pre-deliv); `s102` full CPU `6,943,303 ns` (`6,918,083 ns` pre-deliv).

#### Scope (B): Worker Cold-Start Cost (`V05`, Explicitly **NOT** Whole-System Cold Start)
Each `V05` episode runs after retiring the shared pool worker (`force_fresh=1, force_retire_after=1`, tagged `COLD_V05_*`), covering **worker spawn + execute + delivery + worker retire** (explicitly excluding controller startup `1,061,591 ns` and D-Bus delegation init `2,873,869 ns`):
- `N0` (`n=2`, `2/2` exact): worker cold-start full CPU **`834,630 .. 1,070,709 ns`** (med `952,670 ns`), full wall `1,149,731 .. 1,357,003 ns`.
- `N1` (`n=2`, `2/2` exact): worker cold-start full CPU **`690,686 .. 711,331 ns`** (med `701,008 ns`), full wall `812,198 .. 871,411 ns`.

#### Scope (C): Full Session Cost, Algebraic Conservation, & Independent OS Reconciliation
Actual Linux clock resolutions observed: `CLOCK_MONOTONIC = 1 ns`, `CLOCK_PROCESS_CPUTIME_ID = 1 ns`, `cgroup v2 cpu.stat = 1,000 ns`, `wait4 struct timeval = 1,000 ns`, `SC_CLK_TCK = 100 Hz`.

1. **Algebraic Ledger Conservation (Exact Integer Identities)**:
   - `delivery_vouchers`: `31/31` present, `100%` exact (`full_production_cpu_ns == combined_cpu_ns + post_delivery_write_cpu_ns`).
   - `worker_lifetime_conservation_all_ok = true`, `unretired_workers_count = 0`, `residual_cgroups_after_close = 0`.
   - Exact owner-tag lifecycle partition (`sum = 9,190,327 ns`, **zero double-counting**):
     `SHARED_POOL = 4,689,056 ns` + `CHAIN_2ms_s102 = 946,959 ns` + `CHAIN_4ms_s102 = 789,835 ns` + `COLD_V05_* (4 workers) = 2,764,477 ns` = `9,190,327 ns`.
   - Controller startup: `controller_pre_main_startup_cpu_ns = 749,100 ns` + `controller_init_cpu_ns = 312,491 ns` = `runtime_init_cpu_ns = 1,061,591 ns`.
   - Controller internal timeline: `accounted_sum = 13,603,534 ns` vs `proc_clock_at_summary = 13,689,789 ns` -> **`controller_unattributed_before_summary_print_ns = 86,255 ns`** (`86.3 us` across entire session).
   - **Full Accounted Controller+Worker Tree CPU**: `61,744,384` (all 31 full eps) + `1,061,591` (runtime init) + `9,190,327` (all lifecycle events) + `671,688` (non-ep commands) = **`72,667,990 ns`**.
   - **Whole-Session Cost Including External D-Bus Delegation**: `72,667,990 + 2,873,869 (dbus_init_cpu_ns)` = **`75,541,859 ns`** CPU (`99,936,211 ns` controller lifetime wall; `283,658,083 ns` full external wall incl. `21,514,114 ns` D-Bus wall).
2. **Independent OS Reconciliation (Separate Verdict)**:
   - **Whole-session `wait4(controller_pid)`**: **`72,758,000 ns`** vs full accounted **`72,667,990 ns`** -> **`wait4 - full_accounted = +90,010 ns (+0.1237%)`** (primarily the `86.3 us` inter-command loop + `QUIT` JSON `printf` & exit after `proc_clock_at_summary`, plus `1 us` `wait4` quantization; **~98× smaller** than R3's `8,790,997 ns`!).
   - **Per-worker lifetime `(pre_cg + cg_final) - wait4_worker_tree`**: max abs diff **`1,149 ns`** across all 11 workers (at the `1 us` `cpu.stat`/`wait4` unit resolution!).
   - **Per-episode live worker `cpu.stat` (`n=23`)**: max abs diff **`7,000 ns`**.
   - **Per-episode live controller `clock_getcpuclockid(controller_pid)` (`n=31`, `0` observer IPC)**:
     - On `27/27` warm episodes (`V01–V04`): `indep_ctrl - (parent_mon + post_delivery)` = **`-3,076 .. +24,364 ns`** (median **`+1,381 ns`**).
     - On `4/4` `V05` cold episodes: raw `indep_ctrl - (parent_mon + post_delivery)` is `373,425 .. 475,408 ns` strictly because `spawn_worker` and `retire_worker_clean` execute inside `handle_run_cmd()` and book their parent CPU into `sum_lc_parent_cpu_ns` (avoiding double-counting); adding those exact `V05` lifecycle `parent_cpu_ns` reduces the diff to **`+1,990 .. +3,513 ns`**!

#### Scope (D): Cross-Checkpoint Chain Full Total Cost (`4/4` Complete, Bit-Exact, `<= 4.0×` Full Exclusive & Amortized)
Pre-registered shared-pool amortization (zero double-counting): `shared_pool_overhead = 1,061,591 (runtime_init) + 2,873,869 (dbus_init) + 671,688 (non_ep_cmd) + 4,689,056 (SHARED_POOL events) = 9,296,204 ns` divided across `27` shared-pool episodes (`V01–V04`, excluding `V05` cold episodes which pay exclusive `COLD_*` lifecycle) = **`344,303.85 ns / slice`**.

| Chain ID | Swap Mode (Worker PIDs) | Slices (`<=6`) | All Slices Full Tol | Exact `6.4M` Ops & Out | Slices-Only Full CPU (ns) | Exclusive Swap LC CPU (ns) | **Full Exclusive CPU (ns)** | **Full Amortized CPU (ns)** | V04 N0 Ref Full (ns) | Ratio Excl / Amort (`<=4.0×`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `CHAIN_2ms_s101` | Shared re-warm (`97334 -> 97337`) | 5 | 5/5 | Yes | 8,501,492 | 0 | **8,501,492** | **10,223,011** | 6,264,405 | **1.3571× / 1.6319×** |
| `CHAIN_2ms_s102` | **Forced Cross-PID (`97334 -> 97338`)** | 4 | 4/4 | Yes | 7,180,070 | 946,959 | **8,127,029** | **9,504,244** | 6,943,303 | **1.1705× / 1.3688×** |
| `CHAIN_4ms_s101` | Shared worker (`97336 -> 97338`) | 2 | 2/2 | Yes | 7,018,270 | 0 | **7,018,270** | **7,706,878** | 6,264,405 | **1.1203× / 1.2303×** |
| `CHAIN_4ms_s102` | **Forced Cross-PID (`97336 -> 97339`)** | 2 | 2/2 | Yes | 6,626,126 | 789,835 | **7,415,961** | **8,104,569** | 6,943,303 | **1.0681× / 1.1672×** |

*Honest variance note*: `CHAIN_4ms_s102` slices-only full CPU (`6.626 ms`) ran `0.954×` of `V04_N0_ref_s102` (`6.943 ms`) due to normal WSL2 host CPU frequency/turbo jitter across sequential runs; once its exclusive cross-process swap (`789,835 ns`) and shared-pool amortization (`688,608 ns`) are included, full exclusive is **`1.0681×`** and full amortized is **`1.1672×`**.

#### Scope (E): Pure Research Observer Overhead (Strictly Separate from Production Path)
- `observer_self_cpu_ns = 4,319,870 ns`, `observer_self_wall_ns = 4,500,426 ns`, `observer_read_calls = 163`, **`observer_ipc_calls_during_episodes = 0`**.

---

## 7. Section-8 A03 Independent Validation Admission Criteria (`8/8 PASS`)

| # | Admission Criterion | Verdict | Raw Evidence |
|---|---|---|---|
| 1 | T01 checkpoint semantic/provenance closure & cross-process recovery on `2 ms` and `4 ms` | **PASS** | `7/7` CEs + legacy v1 rejected; `4/4` V03 chains bit-exact (`6.4M` ops); forced cross-PID swaps `97334->97338` & `97336->97339` |
| 2 | T03 strict native parser & `--formal-mode 1` enforcement | **PASS** | `0` `sscanf`/`atoi` symbols; `26/26` invalid cases rejected (`0` worker spawns); legal zeros preserved; `--formal-mode 1` active |
| 3 | T02 complete ledger & independent OS reconciliation | **PASS** | `31/31` vouchers, `100%` worker conservation, `0` observer IPC, `86,255 ns` controller unattributed, `wait4` diff `+90,010 ns (+0.1237%)` |
| 4 | N1 full-production budget compliance (`+200 us` CPU / `+500 us` wall) | **PASS** | `17/17` warm N1 slices pass full boundary (`max excess = +91,197 ns`), `0` hard kills, `4/4` V01 exact |
| 5 | All 4 recovery chains within `<= 4.0×` N0 ref (full exclusive & amortized) | **PASS** | Full exclusive `1.0681–1.3571×`; full amortized `1.1672–1.6319×`; `2–5 <= 6` slices |
| 6 | Zero residual processes/cgroups & zero-fill prohibition | **PASS** | `residual_cgroups = 0`, `unretired_workers = 0`, `4/4` V02 N0 + `2/2` B-class hard kills report `null` unobservables |
| 7 | T04 historical erratum recorded without modifying R3 files | **PASS** | `t04_r3_historical_erratum.json` records `247,802 ns` min & slice-only caveat; R3 `SHA256SUMS` `25/25 OK` |
| 8 | Pre-registration locked before execution & `<= 42` submissions | **PASS** | Commit 2 (`8bcff7c`) locked before single V01–V05 run; `31/42` submissions; `<= 5/6` slices/chain |

---

## 8. Section-10 Mandatory 13-Dimension Scientific Adjudication Table

| # | Mandatory Dimension | Verdict | Denominator & Raw Evidence | Scope & Applicability Limit |
|---|---|---|---|---|
| 1 | **`CHECKPOINT_SEMANTIC_VALIDITY`** | **`PASS`** *(dev-verified)* | `7/7` mandatory CEs + legacy v1 rejected (`CHECKPOINT_MATH_STATE_MISMATCH`, etc.); $O(\log n)$ affine verifier metered at `378–1,151 ns`; `objdump` confirms iterative `omega_lcg_run_chunk` | Scoped to `OMEGA_TASK_LCG_V1` (`OmegaCheckpointV2`, `64 B`); awaits A03 verification |
| 2 | **`CHECKPOINT_PROVENANCE`** | **`PASS`** *(single-host session)* | 128-bit `getrandom` session key + controller `CheckpointProvenanceRegistry` rejects external math-valid forge (`UNTRUSTED_CHECKPOINT_PROVENANCE`), forged cum CPU, and duplicate replay (`DUPLICATE_CHECKPOINT_REPLAY`) | Strictly scoped to single-host controller session trust boundary, NOT distributed PKI |
| 3 | **`CHECKPOINT_RESUMABILITY`** | **`PASS`** *(research channel)* | `4/4` V03 chains (`13` slices total) bit-exact with `6,400,000` ops; forced cross-PID swaps verified on both `2 ms` (`97334->97338`) and `4 ms` (`97336->97339`) + det 3-slice (`96555->96556`) | Uses dedicated `64 B` research channel (`schema_version=2`), not frozen `v1.1` output field |
| 4 | **`NATIVE_PARAMETER_VALIDITY`** | **`PASS`** *(dev-verified)* | Zero `sscanf`/`atoi` symbols; `26/26` invalid syntax/overflow/domain/formal-mode cases rejected (`0` worker spawns, metered CPU); legal zeros preserved; CLI validated | Covers `omega_native_runner_v2` stdin protocol & CLI flags; awaits A03 audit |
| 5 | **`OS_ACCOUNTING`** | **`PASS`** *(WSL2 cgroup v2)* | `wait4` (`72,758,000 ns`) vs accounted (`72,667,990 ns`) = **`+90,010 ns (+0.1237%)`**; worker lifetime max diff `1,149 ns`; live worker `cg` max diff `7,000 ns`; warm ctrl clock diff med `+1,381 ns`; `0` observer IPC; `null` on hard kills | WSL2 `6.18.58.1` delegated cgroup v2 (`cpu memory pids`, `cpuset` absent) |
| 6 | **`LEDGER_COMPLETENESS`** | **`PASS`** *(dev-verified)* | `31/31` delivery vouchers (`928,232 ns` total); `749,100 ns` pre-main startup CPU captured; `100%` worker lifetime conservation (`0` unretired); `86,255 ns` controller unattributed before summary print | Closes R3's `8.791 ms` gap (~98× reduction); awaits A03 verification |
| 7 | **`FULL_LIFECYCLE_COST`** | **`PASS_REPORTED`** *(5 scopes A–E)* | Scope A warm N1 med `125.9 us`; Scope B **worker cold-start** N1 `690.7–711.3 us` / N0 `834.6–1,070.7 us` (NOT whole-system); Scope C full controller tree `72.668 ms` + D-Bus `2.874 ms` = `75.542 ms`; Scope E observer `4.320 ms` | Transparent reporting across all 5 separated scopes; zero double-counting |
| 8 | **`CHAIN_TOTAL_COST`** | **`PASS`** *(full excl & amort)* | `4/4` chains: full exclusive `1.0681–1.3571×` (`7.018–8.501 ms`), full amortized `1.1672–1.6319×` (`7.707–10.223 ms`) vs V04 N0 full ref (`6.264–6.943 ms`); all `<= 4.0×` | Tested on `6.4M` LCG benchmark under `2/4 ms` caps on WSL2 |
| 9 | **`BOUNDED_OPERATION_ENFORCEMENT`** | **`PASS`** *(A-class only)* | Hard `max_ops_per_slice`, `declared_ops_per_slice`, `check_stride`, cooperative reserves enforced; `objdump -d` verifies pure iterative compute loop | Applies strictly to A-class validated programs, NOT untrusted B-class code |
| 10 | **`PRODUCTION_BUDGET`** | **`PARTIAL`** *(WSL2 N1 A-class full boundary)* | `17/17` warm N1 slices + `2/2` V05 N1 execution slices pass full boundary (`max excess = +91,197 ns`, `0` hard kills); however N0 hard kills fail (`0/4`), LCG is synthetic, `cpuset` absent, bare-metal untested | Cannot claim general production readiness or `G4` pass |
| 11 | **`FINAL_RESOURCE_CONTROL`** | **`PARTIAL`** *(N1 `17/17`; N0 kill `0/4`)* | Cooperative N1 A-class `17/17` within `+200 us` full CPU & `+500 us` wall; asynchronous N0 hard kills in V02 (`+371.6 us .. +3,816.9 us`) fail **`0/4`** (and historical R3 `0/8` unchanged) | Formal `G4` requires non-cooperative `FINAL_RESOURCE_CONTROL` -> **`G4` remains `FAIL`** |
| 12 | **`USEFUL_WORK_EFFICIENCY`** | **`PASS`** *(A-class screen)* | `4/4` V01 N1, `2/2` V05 N1, and `4/4` V03 chains complete bit-exact at `1.068–1.357×` exclusive / `1.167–1.632×` amortized CPU vs N0 `0/4` resumable progress under `2/4 ms` caps | Feasibility screen (`<= 4.0×`) only, not universal workload efficiency proof |
| 13 | **`PLATFORM_GENERALIZATION`** | **`BLOCKED`** | Executed exclusively on WSL2 (`Linux 6.18.58.1-microsoft-standard-WSL2`, `cpuset_enforced = false`); zero bare-metal Linux host provisioned | Zero bare-metal or RTOS generalization claimed |

---

## 9. Final Recommendation & Remaining Open Boundaries

- **Final Recommendation**: **`CANDIDATE_FOR_INDEPENDENT_VALIDATION`** — All six R3 audit items (`R3-AUD-01..06`) are closed with live counterexample reproduction + V2 fixes, all `8/8` Section-8 admission criteria pass under full submission-to-delivery accounting (`+0.1237%` `wait4` reconciliation), and the package is ready for independent A03 verification and GPT/User adjudication.
- **Unclosed Scientific Boundaries (Explicitly Preserved)**:
  1. `FINAL_RESOURCE_CONTROL` on non-cooperative/plain N0 or B-class hard kills remains **`FAIL`** (`0/4` in V02, `0/8` in R3) -> **`G4` stays `FAIL`**, maturity stays **`28%`**.
  2. `PLATFORM_GENERALIZATION` remains **`BLOCKED`** until tested on an authorized bare-metal native Linux host with `cpuset` delegation.
  3. Developer self-verification is **not** independent acceptance; final admission awaits A03 independent execution.
