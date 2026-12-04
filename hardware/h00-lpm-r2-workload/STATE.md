# PROJECT Ω-H / A05 — STATE (`hardware/h00-lpm-r2-workload/`)

- **Window / Role**: `A05` — PROJECT Ω-H `Ω-LPM-R2` Real Workload Profiling & Versioned Workload IR Owner
- **Roadmap / Workflow**: Roadmap `V2.0` (`H00` real software workload mapping) | Multi-Agent Workflow `V3.0`
- **Date**: `2026-12-04`
- **Branch**: `agy/v3-a05-workload`
- **Locked Execution Baseline (`main`)**: `ce279d2560811275d3dceede29020d95a53fccff`
- **Historical Archive Baseline**: `d487f1d1a5e7c9c50b16d22563711aa1fb4defff`
- **Target Architecture Profiled**: Locked `Ω-LPM-R2` (`rounds/gen21-r2/src/omega_lpm_r2.py`, `27/27` `SHA256SUMS` PASS; **NOT FROZEN**; `Gen-21-R3` incremental update deferred until `R3` locks and passes audit)
- **Hardware Gate Verdict**: **`H01 HOLD`** (unchanged; hardware-neutral; **no dedicated hardware justified before optimized compiled C++/SIMD CPU baseline**)

---

## 1. Environment & Integrity Fingerprint (`logs/step0_env_and_sha256.log`)
- **Host / OS**: WSL2 Ubuntu `24.04.5 LTS` (`x86_64`), ext4 scratch `/tmp/omega_v3_scratch/A05/`
- **CPU**: `Intel(R) Core(TM) 5 210H` (`6C / 12T`; L1d `288 KiB` [6×48 KiB], L1i `192 KiB` [6×32 KiB], L2 `7.5 MiB` [6×1.25 MiB], L3 `12 MiB`, AVX2/FMA/AVX-VNNI/BMI2)
- **Memory**: `7.6 GiB` RAM + `2.0 GiB` Swap
- **Software**: Conda `omega-rd`, `Python 3.11.2`, `NumPy 2.1.3`, `gcc 13.3.0`
- **PMU / Energy Sensors**: `perf` not installed (`perf_event_paranoid=2`) → CPU Cache Miss / DRAM BW marked **`UNMEASURED`**; no `/sys/class/powercap` RAPL sensors → physical energy marked **`UNMEASURED`**.
- **Automated Verification**: `tests/test_a05_workload_suite.py` **`6/6 PASS`** (`logs/self_test.log`).

---

## 2. Executive Quantitative Findings (Three-Channel Isolated Profiling)

1. **Zero Overlap with `H00-03-R3` Gen-18 Byte-LM Benchmarks**:
   - Static AST audit (`data/channel_a_static_ast_inventory.json`) proves `omega_lpm_r2.py` does NOT import or execute `FastStrongPPMD`, `CASM`, or `CoherentPhaseMix`, and runs 0% NumPy on its hot path. Treating `H00-03-R3` C++ numbers as `Ω-LPM-R2` performance is invalid.
2. **Channel A — Deterministic Operator/Shape/Byte Profile (ZERO timing, `12/12` bit-exact parity)**:
   - Across 7 representative inference workload classes (`P1`–`P7`, 10 traces) and 2 learning workloads (`L1` Wake-Sleep, `L2` Counterfactual Calibration), even the heaviest single inference task (`P7_B7_UNIDENTIFIABLE_NOISE`, `1,800` evals) performs only **`45,654` scalar `int64` ops**, **`4,400` MITM lookups**, and **`416.8 KB` logical algorithmic data movement** — yet incurs **`123,210` Python call frames** (`92,121` `<genexpr>`, `9,582` `canonicalize_comm`, `9,410` `.pretty()` string builds), with **`33.7%`** of candidates discarded as duplicate signatures *after* AST canonicalization.
   - `P4_N3_NEG_TRANSFER` confirms incremental VOC interception ($\Delta R^2 = -0.546$, `b_cap = 0`) preserving stratified `elem_cap = 32` completeness; `P7` exposes a subtle gate quirk where `any(delta_r2 >= -0.12)` admits binary macros via a unary macro even when $\Delta R^2_{\text{bin}} = -0.170$.
3. **Channel B — Isolated Subprocess Memory & Bloat Profile (ZERO timing)**:
   - Peak `tracemalloc` heap spans **`12.0 KB` (`P6b`) – `793.0 KB` (`P7`)** vs logical resident bank payload **`<= 99.6 KB`** (`ESTIMATED_FROM_LOGICAL_WORKING_SET`: fully L2-resident on a single CPU core).
   - Process `VmHWM` / `ru_maxrss` (`38.5–44.7 MB`) is dominated by ~38 MB CPython + NumPy shared runtime rather than LPM state.
   - Direct data-structure bloat measurements: 6-lane signature tuple **`5.33×`** (`256 B` vs `48 B`), 7-node `KNode` AST **`8.12×`** (`910 B` vs `112 B`), 1,000-entry `bank` **`6.01×`** (`625.3 KB` vs `104.0 KB`); `canonicalize_comm` lines 365 & 369 alone account for **`34.6%`** (`293.1 KB`) of `P7` live in-flight heap across `12,952` small blocks (avg `65.3 B`).
   - Learning library resident memory scales cleanly at **`~1.11 KB/macro`** (`L=3`: `6.23 KB`, `L=8`: `11.55 KB`, `L=32`: `38.36 KB`); 50-episode `online_feedback=True` run shows zero leak (`VmRSS` +76 KB).
4. **Channel C — Locked Zero-Instrumentation Timing & Python vs Intrinsic Decomposition** (`/tmp/omega_v3_shared/heavy_bench.lock`, 1 thread, 5 repeats):
   - Zero strict CPU/wall overruns across all 60 runs (`[PRE-A02-GUARD]` caveats preserved verbatim from `REVIEW.md`).
   - **Coarse stage bottlenecks shift sharply by regime**: `parse_fewshot_mdl_r2` consumes **`72.3%`** of `P1`, **`77.1%`** of `P6b`, **`84.0%`** of `P5c` (15 KB), and **`40.1%`** of `P5a` (`2ms` tight budget!); deep synthesis (`P2`/`P4`/`P6a`/`P7`) spends **`75.2%–93.1%`** in `CompositionalSynthesizerR2`; learning `L1` spends **`77.2%`** in Sleep-phase Plotkin anti-unification & template rewriting.
   - **Python vs Native C-O3 Single-Core Intrinsic Micro-Kernel Floor** (`DERIVED_FROM_MEASURED_C_O3_MICROKERNELS_NOT_FULL_E2E_CPP`): numeric inference & learning prototypes show **`97.6×–830.4×`** amplification (`98.98%–99.88%` Python interpreter/object/string overhead; e.g., `P7`: `11,385.4 us` Python vs `47.37 us` C-O3 floor; `P2`: `8,121.2 us` vs `50.36 us`). Even 15 KB C-regex `P5c` shows `10.4×` (`942.8 us` vs `90.41 us`).
   - **Post-Python Intrinsic Hotspots**: Once CPython overhead is removed, the true intrinsic workload is dominated by **L1/L2 random hash probing (5-probe MITM + `mod_banks`: 66.4% of `P7` C-floor)** and **frontier sort + $O(k^2)$ VOC scan (51.1% of `P2` C-floor)** — NOT integer ALU throughput (`5%–8%`).

---

## 3. Deliverables & Ownership Compliance
100% of changes are strictly confined to `hardware/h00-lpm-r2-workload/`:
- **Governance & Specs**: `STATE.md`, `REPRODUCE.md`, `SHA256SUMS`, `WORKLOAD_IR_LPM_R2_SPEC.md`, `OPT_CPU_BASELINE_PLAN.md`
- **Versioned IR & Raw Datasets (`data/`)**: `omega_h_workload_ir_lpm_r2_v6.json`, `prototype_matrix.json`, `channel_a_static_ast_inventory.json`, `channel_a_deterministic_counts.{csv,json}`, `channel_b_memory_footprint.{csv,json}`, `channel_c_timing_raw.csv`, `channel_c_timing_summary.csv`, `channel_c_python_vs_intrinsic.csv`, `channel_c_timing_full.json`
- **External Profilers & Tests (`src/`, `tests/`)**: `prototypes.py`, `channel_a_profiler.py`, `channel_b_memory.py`, `channel_c_timing.py`, `build_workload_ir.py`, `run_all_channels.sh`, `test_a05_workload_suite.py`
- **Logs (`logs/`)**: `step0_env_and_sha256.log`, `channel_a_run.log`, `channel_b_run.log`, `channel_c_run.log`, `self_test.log`

---

## 4. Stopping Boundary & Sync Status
- **Stopped cleanly** upon completing the frozen 12-prototype three-channel profiling matrix, `omega_h_workload_ir_lpm_r2_v6`, and `OPT_CPU_BASELINE_PLAN.md`. No unbounded experimental expansion, no `H01` hardware design, no `Gen-21-R3` speculative chasing.
- **Git Sync Status**: **`PUSH_PENDING_AUTH`** — locally committed cleanly on `agy/v3-a05-workload` (`main` untouched at `ce279d2560811275d3dceede29020d95a53fccff`, 100% of changes under `hardware/h00-lpm-r2-workload/`). Non-interactive WSL2 push to `origin/agy/v3-a05-workload` failed with `fatal: could not read Username for 'https://github.com': terminal prompts disabled`; ready for authenticated push by user/GPT/A06 without amending history.
