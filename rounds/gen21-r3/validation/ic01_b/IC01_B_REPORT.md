# PROJECT Ω / Gen-21-R3-IC01-B (A03) — Dual-Track Metering Execution Report (`IC01_B_REPORT.md`)

- **Task**: `Gen-21-R3-IC01-B` (Option C Non-Blind Dual-Track Metering Verification)
- **Window / Branch**: `A03` | `agy/v3-a03-validation`
- **Commit 1 (`A03_IC01B_PREREG_SHA`)**: `fab9bf61255bd17d5256a405611e44d5f07a29c4` (`PRE_REGISTRATION_SUPPLEMENT.md` SHA256 `a8bf3933d31a30c89f68a6186ac861f8c664eb543297ebd20f8c7ed62034958b`, **0 bytes modified after Commit 1**)
- **Locked Upstream Anchors**:
  - `main`: `ce279d2560811275d3dceede29020d95a53fccff`
  - `A06` IC01 v1.0 contract: `5ee825a8e964ed4b438495e6d2d0f7d9594f63af`
  - `A06` IC01-B addendum: `7994c5777958af55c405fd904ca4a206ad605a8f` (`IC01_B_CONTRACT_ADDENDUM.md` SHA256 `71de94bc3d76689b870036f823c949c5acacef020630f5a65dab5407fb3f063f`)
  - `A02` locked production metering: `eb5bf8b16d286205b0780a2752bdd71b647ca364` (`resource_meter_r3.py` SHA256 `3afa4d41dc584d1aeb0eef84cfbc25a4d851f54243af1500d620f1f4fd5d700a`; 15/15 `SHA256SUMS` verified in read-only `git archive` export)
  - `A03` frozen 4-file anchor: `55dd9adbd71fe36fa02d444ad22b7577d60adb0c` (**0 bytes diff across all 4 frozen files**; blind suite generator & analyzer hash-verified only, never executed)

---

## 1. Mandatory Three-Track Status Summary (Strict Non-Substitution)

| Mandatory Status Key | Verdict | Execution Count / Detail |
| :--- | :---: | :--- |
| **`ORIGINAL_M1_M10`** | **`BLOCKED`** | `0/10` executed — halted at mandatory pre-Track-1 single Smoke gate due to A03 `ADAPTER_DEFECT` (strictly honoring `Gen-21-R3-IC01-B` §2.B.3 no-retry stop rule; `heavy_bench.lock` not consumed) |
| **`SUPPLEMENT_S1_S4`** | **`BLOCKED`** | `0/4` executed — halted at mandatory pre-Track-2 single Smoke gate due to A03 `ADAPTER_DEFECT` (identical unconditioned check also present at `run_ic01_b_track2_s1_s4.py:617`) |
| **`RESOURCE_CONTROL`** | **`NOT_EVALUATED_BLIND`** | Non-blind Track 1 & Track 2 blocked at Smoke gate; formal `A/B/C/D` blind testing not authorized. Inherited **`G4 FAIL`**, **`H01 HOLD`**, **`Ω-LPM-R2 NOT FROZEN`** remain unchanged; `A02 extra_repair_quota_approved = false`. |

---

## 2. Single Non-Blind Smoke Failure Evidence & Five-Class Attribution

Per `Gen-21-R3-IC01-B` §2.B.3 (*"`PREREG_COMMIT` 锁定后，仅执行 1 次最小非盲接口/守恒 Smoke；若 Smoke 失败，完整保存失败证据并立即停止（进入最终提交），严禁反复修改试到通过"*), exactly **1** Smoke run (`ic01_b/logs/ic01_b_smoke.log`) was executed on WSL2 ext4 (`/tmp/omega_v3_scratch/A03/`) against read-only exported `A02` (`eb5bf8b1...`) after locking Commit 1 (`fab9bf61...`).

### Exact Failure Observation (`ic01_b/logs/ic01_b_smoke.log`)
- **Command**: `python -u rounds/gen21-r3/validation/ic01_b/src/run_ic01_b_smoke.py --a02-dir /tmp/omega_v3_scratch/A03/deps/eb5bf8b16d286205b0780a2752bdd71b647ca364 --a02-commit eb5bf8b16d286205b0780a2752bdd71b647ca364 --out-json /tmp/omega_v3_scratch/A03/ic01_b_smoke.json`
- **Exit Code**: `1` (raised uncaught `AdapterSemanticGapError` on Check 1 `SMOKE:INPROC_OK` prior to JSON emission; full traceback archived verbatim in `ic01_b/logs/ic01_b_smoke.log`)
- **Exact Error**:
  `ic01_b_a02_compat_adapter.AdapterSemanticGapError: Child tree ns conservation violated on 'ic01b_inproc_000001': measured=4389 != direct(0) + desc(0)`

### Five-Class Attribution Table
| Item | Status | Attribution Enum | Exact Code Location & Forensic Root Cause |
| :--- | :---: | :--- | :--- |
| Smoke Check 1 (`IN_PROCESS` record validation) | `FAIL` | **`ADAPTER_DEFECT`** *(100% A03 fault; zero fault in A02)* | **`ic01_b/src/ic01_b_a02_compat_adapter.py:114-118`**: `validate_and_project_record()` asserted `rec.measured_cpu_ns == rec.direct_child_cpu_ns + rec.descendants_cpu_ns` unconditionally for BOTH `IN_PROCESS` and `SUBPROCESS_ISOLATED` records. In valid A02 production code (`eb5bf8b:rounds/gen21-r3/metering/src/resource_meter_r3.py:784-795`), `meter_in_process()` sets `direct_child_cpu_ns = 0`, `descendants_cpu_ns = ch_delta_ns` (`0`), `child_self_clock_cpu_ns = self_cpu_ns` (`4389 ns`), and `measured_cpu_ns = self_cpu_ns + ch_delta_ns` (`4389 ns`). |
| Proactive audit of Track 2 `S4a` (not executed) | `BLOCKED` | **`ADAPTER_DEFECT`** *(100% A03 fault)* | **`ic01_b/src/run_ic01_b_track2_s1_s4.py:617`** (and `PRE_REGISTRATION_SUPPLEMENT.md` §4 item 1): contains the identical unconditioned `measured_cpu_ns != direct_child_cpu_ns + descendants_cpu_ns` check across mixed `IN_PROCESS` (`S4b`) + `SUBPROCESS_ISOLATED` records. |
| Track 1 (`M1–M10`) | `BLOCKED` | **`ADAPTER_DEFECT`** *(gated by Smoke)* | Not executed because Smoke failed; historical R2 negative control (`5/10`) and Stage-1 initial load block (`exit 2`, missing `ExternalEpisodeMeter`) preserved unchanged. |
| Track 2 (`S1–S4`) | `BLOCKED` | **`ADAPTER_DEFECT`** *(gated by Smoke)* | Not executed because Smoke failed. |

---

## 3. Minimal Targeted Erratum Proposal (For GPT Review & User Decision Only — NOT Applied)

Zero edits were made to any Commit 1 file after `fab9bf61...`. If **GPT** and the **User** authorize a single targeted erratum revision to resolve this `ADAPTER_DEFECT` before executing Track 1 & Track 2 on unchanged `A02` (`eb5bf8b1...`):
1. In `ic01_b_a02_compat_adapter.py:114-118` and `run_ic01_b_track2_s1_s4.py:617`:
   - For `execution_mode == "SUBPROCESS_ISOLATED"`: assert `measured_cpu_ns == direct_child_cpu_ns + descendants_cpu_ns`.
   - For `execution_mode == "IN_PROCESS"`: assert `direct_child_cpu_ns == 0` and `measured_cpu_ns == child_self_clock_cpu_ns + descendants_cpu_ns`.
2. In `run_ic01_b_smoke.py`: wrap check execution in `try/except` so even a failing smoke run still writes structured JSON alongside the traceback log.
3. Document the mode-scoped sub-identity clarification in a versioned erratum (`PRE_REGISTRATION_SUPPLEMENT_ERRATUM.md` or new Commit 1B) without altering `55dd9ad...` four frozen files or relaxing any `2/4/8/12/20 ms` / `0.20 ms` / `0.50 ms` / `384 MiB` / `64 B` thresholds.

---

## 4. Governance & Stop Declaration
- **A02 production code**: 0 bytes modified; `extra_repair_quota_approved = false`; no `PRODUCTION_DEFECT` claimed from this Smoke failure.
- **Blind safety**: Zero blind prompts, zero blind seeds, and zero blind outputs read, executed, or shared.
- **Gates**: `G1–G3 PARTIAL`, **`G4 FAIL`**, **`H01 HOLD`**, **`Ω-LPM-R2 NOT FROZEN`**. Stopping immediately after Commit 2 for **GPT** independent audit.
