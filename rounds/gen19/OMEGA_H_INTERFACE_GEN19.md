# PROJECT Ω / Gen-19 — Versioned Workload IR v3 & Python Oracle for Ω-H

Machine-readable IR: `data/omega_h_workload_ir_gen19_v3.json`  
Baseline Commit: `67519935275943cb5d545302cdbb9c1102ef1044`  
Decoupling Policy: **H00-03 independently targets Gen-18**; Gen-19 does NOT duplicate C++ porting and does NOT fabricate H00-03 numbers. Energy status: **能耗尚未实测**.

## 1. Uninstrumented Python Reference Oracle (`Real_Python_Code`, 18 KB train / 5 KB eval)
- **Train (18 KB)**: **`173.2 ms`** (`4.63x` faster than Gen-18's `802.8 ms`, `45.9x` faster than Gen-16's `7,951.8 ms`).
- **Frozen `CoherentPhaseMix` Eval (5 KB)**: **`162.9 ms`** (`5.01x` faster than Gen-18's `815.4 ms`, `33.0x` faster than Gen-17's `5,376.2 ms`), exact FP64 BPC oracle = **`4.510665`**.
- **Checkpoint (`checkpoints/omega_pqm_gen19_python_code.json`)**: `483,968 B` (`0.48 MB`), bit-exact roundtrip (`abs_diff = 0.0`).

## 2. Versioned Operator Semantics (`omega_h_workload_ir_gen19_v3`)

| Operator | Precision | Bounded Layout & Working Set | Correctness Oracle Notes |
| :--- | :--- | :--- | :--- |
| `SPAN_PROGRAM_INDUCER` | Exact span tokens | Episode demos ($\le 32$ lines), `< 64 KB` | Must emit explicit `\n` EOS; zero hardcoded tags |
| `COMPOSITIONAL_ARITH_DSL` | Exact `int64` + `mod p` | ~220 candidate ASTs, `< 128 KB` | Must enforce `MDL_gain >= 5.0b` AND uniqueness check (abstain on conflict) |
| `VERSIONED_CONTINUAL_BELIEF` | Exact state machine | Post-CP ring ($\le 32$ obs), `< 32 KB` | Contradiction MUST revoke active version; noise MUST return `<ABSTAIN>` (0 stale leaks) |
| `BOUNDED_ATQ_AUTONOMOUS_EOS` | Exact bytes + `bool` ambig | Window-evicted `OrderedDict`, `< 64 KB` | Emits `\n` upon reaching sink node; abstains on contradictory edges |
| `FAST_PPMD_AND_SPARSE_COHERENT` | `float64` oracle (`float32` `< 2e-7`) | Order 0..5 LRU ($\le 16,384$ ctx/order), `2–8 MB` Py | Exact sparse Bhattacharyya norm; `|sum(p)-1| < 1e-12` |
