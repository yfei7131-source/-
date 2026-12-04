# PROJECT Ω-H / H00-LPM-R2-PRE02 — STATE (`hardware/h00-lpm-r2-workload/pre02/`)

- **Execution Window / Role**: `A05` — Workload Characterization, Compute Requirements Modeling & Compiled CPU Baseline Preparation
- **Task**: `PROJECT Ω-H | H00-LPM-R2-PRE02` (V3.1-PRE Four-Window Parallel R&D)
- **Date**: `2026-12-04`
- **Branch**: `agy/v3-a05-workload`
- **Unique New Write Path**: `hardware/h00-lpm-r2-workload/pre02/` (existing `e986c67` parent files strictly unmodified: `hardware/h00-lpm-r2-workload/SHA256SUMS` remains `27/27 OK`; `rounds/gen21-r2/SHA256SUMS` remains `27/27 OK`)
- **Gate Posture**: **`Ω-H G5 HOLD`** · **`Ω-H H01 HOLD`** (unchanged)

---

## 1. Fixed Input Baselines Verified (Step 0)

| Baseline | Locked Commit SHA | Verification Status | Read-Only Usage in PRE02 |
| :--- | :--- | :---: | :--- |
| **`main`** | `ce279d2560811275d3dceede29020d95a53fccff` | Verified local | V3.0 workflow & governance baseline |
| **`A05`** | `e986c67268ee62e1ea1143fc205fdc3fee3c7051` | Verified local (`27/27 SHA256 OK`) | Sole source of Channel A/B/C raw data, IR v6 & `OPT_CPU_BASELINE_PLAN.md` |
| **`A04`** | `e38dfcbe48e7edb36e8de497900fd8751f248ca9` | Verified local (read-only) | Semantic verification contract boundary & Gen-18 corpus-sensitivity lesson (NOT transferred to LPM-R2) |
| **`A02`** | `3af4d9027465843081bcf205e14ac95c87e32b86` | Verified local (read-only) | `omega_metering_r3_v1.0` / `IC01-C` interface alignment & empirical `1.80-2.88 ms` fork+cgroup floor disclosure |

---

## 2. Hard Execution Constraints Compliance
- **A03 Performance Exclusivity**: **100% respected** — zero re-execution of Channel A/B/C profiling, zero new performance/timing benchmarks, zero multi-threaded stress tests, zero compiled performance runs.
- **Official Source Immutability**: `rounds/gen21-r2/` and all pre-existing `hardware/h00-lpm-r2-workload/` files untouched byte-for-byte.
- **Scientific Honesty Redlines**:
  - Existing C-O3 micro-kernel `97.6x–830.4x` ratio audited across 7 idealized assumptions and explicitly prohibited from being claimed as real end-to-end compiled speedup (`COMPUTE_REQUIREMENTS.json`, `H01_PREREQUISITES.md`).
  - `Gen-18` (`A04` / `H00-03-R3`) performance results strictly excluded from `Ω-LPM-R2`.
  - Logical algorithmic data movement (`0.1–416.8 KB/ep`) strictly separated from `UNKNOWN_UNMEASURED` hardware DRAM bandwidth.
  - All 4 provenance tiers (`MEASURED`, `SOURCE_DERIVED`, `MODEL_ESTIMATED`, `UNKNOWN_UNMEASURED`) explicitly labeled.
  - Zero RTL/FPGA/PCB/ASIC design, zero server component selection/procurement, `H01` not started.

---

## 3. Summary of T01–T04 Deliverables (`hardware/h00-lpm-r2-workload/pre02/`)

| Task | Deliverable | Key Engineering Output |
| :--- | :--- | :--- |
| **T01 & T02** | `COMPUTE_REQUIREMENTS.json` (built by `src/build_pre02_artifacts.py`) | 6-category cost decomposition across all 12 locked prototypes; 7-point audit of C micro-kernel floor assumptions; 12 formal scale parameters; 8-dimension compute/memory/data-movement complexity model; `S0/S1/S2` parametric scaling envelopes with strict 4-tier provenance. |
| **T03** | `OPT_CPU_IMPLEMENTATION_MATRIX.csv`, `include/omega_lpm_r2_cpu_abi_v0.h`, `specs/OPT_CPU_TEST_SPEC_V0.md` | Refines `OPT_CPU_BASELINE_PLAN.md` into 6 minimal executable work packages (`WP01`–`WP06`) mapping exact `omega_lpm_r2.py` + `A02` `resource_meter_r3.py` symbols, `A04` (semantics) vs `A05` (workload/cost) ownership, syntax-verified C/C++ ABI skeleton (`-fsyntax-only -Wall -Wextra -Werror`), and executable parity/safety/post-lock benchmark test spec. |
| **T04** | `SERVER_REQUIREMENTS_TRACEABILITY.csv`, `H01_PREREQUISITES.md` | 13-row end-to-end traceability matrix (8 compute primitives + 5 server subsystems: Memory, Storage, Interconnect, Power, Thermal) linking `workload -> primitive -> bottleneck -> SW opt -> potential HW req`, hardware-neutral applicability across CPU/GPU-NPU/FPGA/custom structures without selecting parts, and the 4 mandatory `H01` unlock prerequisites (`PRE-G1`..`PRE-G4`). |
| **Verification** | `tests/test_pre02_integrity.py`, `SHA256SUMS` | Automated non-benchmark integrity checks (checksums of parent/R2, JSON/CSV schema & arithmetic fidelity, provenance & governance redlines, C ABI syntax-only check) + full `pre02/SHA256SUMS`. |

---

## 4. Verification, Stopping Boundary & Git Sync Status
- **Static Integrity & Syntax Verification**: `tests/test_pre02_integrity.py` **`5/5 PASS`** (`rounds/gen21-r2` `27/27 OK`, parent `hardware/h00-lpm-r2-workload` `27/27 OK`, `607` provenance-tagged metrics verified, `OPT_CPU_IMPLEMENTATION_MATRIX.csv` 6×12 exact, `SERVER_REQUIREMENTS_TRACEABILITY.csv` 13×15 exact, `omega_lpm_r2_cpu_abi_v0.h` C11 & C++20 `-fsyntax-only -Wall -Wextra -Werror` PASS).
- **Stopped cleanly** upon completing `T01`–`T04`, verification, commit, remote push, and delivery ZIP packaging. `G5 HOLD` and `H01 HOLD` remain strictly unchanged.
- **Git Sync Status**: Committed cleanly on `agy/v3-a05-workload` (`main` untouched at `ce279d2560811275d3dceede29020d95a53fccff`; parent `A05` commit `e986c67268ee62e1ea1143fc205fdc3fee3c7051` untouched; 100% of new changes confined strictly to `hardware/h00-lpm-r2-workload/pre02/`).
