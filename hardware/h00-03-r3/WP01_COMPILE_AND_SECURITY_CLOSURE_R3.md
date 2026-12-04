# PROJECT Ω-H / H00-03-R3 — WP01 Compile & Checkpoint Security Closure

## 1. WP01.A: Original Oracle Hard Gate
- Required files:
  - `rounds/gen18/src/omega_uqm_gen18.py` (`78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639`)
  - `rounds/gen18/src/resource_guard_gen18.py` (`6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db`)
- **Offline Sandbox Status**: Exact binary `omega_uqm_gen18.py` is unavailable in this offline container (outbound network disabled; not uploaded by user). Per WP01.A rules, **G1 is marked `BLOCKED`**, **WP02 is stopped**, and **zero simulated/rewritten oracle or offline performance experiment is included**.

## 2. WP01.B: Minimal GCC 14.2.0 Strict Compile Fix (`omega_engine_v2_r2.cpp:213`)
- **Root Cause**: In H00-03-R2, `RolePat::len` was an unbounded `uint8_t` (`0..255`) indexing `std::array<int16_t, 12> pat` inside `RolePat::operator==` (line 213) and `RolePatHash`. Under GCC 14.2.0 `-O3 -Wall -Wextra -Werror`, interprocedural value-range analysis proved `len` from checkpoint deserialization could exceed `12`, triggering `-Werror=array-bounds` / `-Werror=maybe-uninitialized`.
- **Minimal Fix** (`diffs/wp01_compile_and_security_fix.patch`):
  - Added `static constexpr uint8_t MAX_LEN = 12;` to `RolePat`.
  - Bounded `RolePat::operator==` loop with `const uint8_t n = std::min<uint8_t>(len, MAX_LEN);`.
  - Bounded `RolePatHash` length with `std::min<uint8_t>(rp.len, RolePat::MAX_LEN)`.
  - Enforced `rp.len <= RolePat::MAX_LEN` at deserialization time in `omega_r2_load_checkpoint`.
- **Verification Status**:
  - **GCC 12.2.0** (`-O3 -march=native -std=c++17 -Wall -Wextra -Werror -fPIC -shared -pthread`): **PASS (0 warnings, exit 0)** (`logs/build_gcc12_strict.log`).
  - **GCC 14.2.0**: **NOT_INSTALLED_IN_SANDBOX (UNVERIFIED)** — must be verified by GPT in GCC 14 environment via `make all && make asan`.

## 3. WP01.C: Checkpoint Deserialization Security Audit & ASan/UBSan Closure
Audited every fixed-capacity array and deserialization entry point in `omega_r2_load_checkpoint` and `omega_r2_create`:
- `BinReader::pod` & `BinReader::str(max_len)`: replaced `off + len > n` with overflow-safe `len > n - off` and explicit `max_len` cap before `std::string` allocation.
- `omega_r2_create`: bounded `max_contexts`, `window_size`, `atq_max_window`, `atq_max_edges`, `max_casm_bindings` (`<= 1,000,000`), `max_casm_spans` (`<= 65,536`), and enforced `std::isfinite(max_wall_ms)`.
- `omega_r2_load_checkpoint`: enforced strict upper bounds on `ppmd` table `cnt <= cfg.max_contexts`, key len `<= cfg.max_order`, `n_it <= 256`; `casm` `n_sb/n_st <= cfg.max_casm_bindings`, key len `<= 32`, `n_it <= 256`; `role_trans` `n_rt <= 12288`, `rp.len <= 12`, `n_it <= 268`; `slot_log_odds` `n_sl <= 8192`, key len `<= 64`; and `std::isfinite()` on all deserialized `double` values.
- **ASan + UBSan Dynamic Verification** (`tests/test_ckpt_security_asan.cpp`, `logs/asan_ubsan_security.log`):
  - All 9 valid-checksum malformed checkpoints (`RolePat.len=255`, `RolePat.len=13`, `n_rt=99999999`, `ppmd cnt=99999999`, `ppmd n_it=300`, `string len=0xFFFFFFFF`, `ver=99`, truncated payload, `NaN mech_log_odds`) rejected cleanly with `OMEGA_R2_ERR_CORRUPT_CKPT (-5)` and **0 ASan/UBSan errors**.
  - Valid checkpoint round-trip + rollout/abstain passed with **0 leaks / 0 UB** (`10/10 PASS`).
