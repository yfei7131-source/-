# PROJECT Ω-H / H00-03 — Falsification, Discrepancy & Failure Log

1. **UNPORTED / SEPARATE PATH (HONESTLY RECORDED)**
   - Gen-18's independent `MDLModularInductionChannel` (modular arithmetic rule search) is intentionally NOT merged into pure-byte `OmegaV2Engine`. On `OOD_6_Mod11_PureByte_KnownFail` (held-out `x in {7,8,9,10}`), BOTH Python Gen-18 Oracle and C++17 v2.0 score **`0.0%`** (`20/20` exact parity), preserving Gen-18's honest limitation without fabricating unified induction.

2. **T5_3Hop_MultiStep 72.0% Parity Note**
   - On our clean-room `T5_3Hop_MultiStep` generator (`25` training lines, `125` test cases), BOTH Python Gen-18 Oracle and C++17 v2.0 scored **`72.0%`** (`125/125 = 100.0%` exact cross-language parity). The 28% misses occur identically in both languages when training `slot_log_odds` on `Q:a>` occasionally promotes a competing stabilizer/anchor rule over `ATQ` on short 1-character tokens — NOT a C++ porting bug.

3. **REMAINING SOFTWARE BOTTLENECK (`ppmd` 47%–48%)**
   - Removing H00-02's lossy `MAX_SYMS=16` cap by switching to `std::unordered_map + std::list` achieved `0.00e+00` BPC error vs Python, but shifted `46.7%–48.2%` of runtime into `ppmd` LRU pointer chasing. This is a software memory-layout optimization opportunity (contiguous open-addressing + overflow slab), NOT yet proof of custom ASIC necessity.

4. **UNAVAILABLE / UNMEASURED ENVIRONMENT GATES**
   - `perf` PMU binary is not installed in the sandbox container.
   - Physical power/energy: **能耗尚未实测** (no physical RAPL / wattmeter).
   - Multi-core scaling was directly measured only on 2 vCPUs (`1.96×` at `B=256`).
