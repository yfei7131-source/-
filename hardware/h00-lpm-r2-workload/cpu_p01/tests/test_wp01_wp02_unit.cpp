/*
 * PROJECT OMEGA-H / H00-CPU-P01 (A05)
 * Deterministic C/C++ Unit Tests for ABI v1 (A02 v1.1 Aligned), WP01 & WP02.
 * Pure deterministic correctness/safety tests — ZERO performance/timing loops.
 */

#include "omega_lpm_r2_cpu_abi_v1.h"

#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <limits>
#include <string>

static_assert(sizeof(OmegaLpmAstNode) == 16u, "AST node must be 16 bytes");

#define CHECK(cond)                                                              \
    do {                                                                         \
        if (!(cond)) {                                                           \
            std::fprintf(stderr, "[FAIL] %s:%d: %s\n", __FILE__, __LINE__, #cond); \
            return 1;                                                            \
        }                                                                        \
    } while (0)

static int test_1_abi_version_config_and_meter_v1_1() {
    OmegaLpmAbiVersionInfo info{};
    CHECK(omega_lpm_abi_version(nullptr) == OMEGA_ERR_NULL_ARG);
    CHECK(omega_lpm_abi_version(&info) == OMEGA_OK);
    CHECK(info.major == 1 && info.minor == 1 && info.patch == 0);
    CHECK(std::strcmp(info.metering_contract_version, "omega_metering_r3_v1.1") == 0);
    CHECK(std::strcmp(info.workload_ir_ref, "omega_h_workload_ir_lpm_r2_v6") == 0);
    CHECK(info.struct_size_meter_record == sizeof(OmegaLpmMeterRecordV1_1));

    /* WP01, WP02, METERING_V1_1 enabled; WP03-WP06 & BLOCKED bits strictly 0 */
    CHECK((info.feature_flags & OMEGA_FEAT_WP01_INT128_ARITH) != 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP01_EUCLIDEAN_MOD) != 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP01_FP64_R2) != 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP02_AST_ARENA_16B) != 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP02_EXACT_PRETTY_CANON) != 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_METERING_V1_1_FIELDS) != 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP03_HASH_MITM) == 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP04_SEARCH_SYNTH) == 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP05_LIBRARY_LEARN) == 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_WP06_E2E_PARSE_ATQ) == 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_BIGINT_AST) == 0u);
    CHECK((info.feature_flags & OMEGA_FEAT_FAST_HASH_COMM_ORDER) == 0u);

    /* Status / refusal / lifecycle strings */
    CHECK(std::strcmp(omega_lpm_status_string(OMEGA_OK), "OMEGA_OK") == 0);
    CHECK(std::strcmp(omega_lpm_status_string(OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED), "OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED") == 0);
    CHECK(std::strcmp(omega_lpm_status_string(OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS), "OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS") == 0);
    CHECK(std::strcmp(omega_lpm_refusal_string(OMEGA_REFUSE_ATQ_CYCLE_DETECTED), "ATQ_CYCLE_DETECTED_ABSTAIN") == 0);
    CHECK(std::strcmp(omega_lpm_lifecycle_string(OMEGA_STATE_READY), "READY") == 0);

    /* Default config + strict validation */
    OmegaLpmEngineConfig cfg{};
    CHECK(omega_lpm_default_config(nullptr) == OMEGA_ERR_NULL_ARG);
    CHECK(omega_lpm_default_config(&cfg) == OMEGA_OK);
    CHECK(omega_lpm_validate_config(&cfg) == OMEGA_OK);

    OmegaLpmEngineConfig bad = cfg;
    bad.struct_size = 0u;
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    bad = cfg;
    bad.value_abs_bound = 0; /* A04 C23 BigInt explicitly BLOCKED */
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS);

    bad = cfg;
    bad.value_abs_bound = -5;
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    bad = cfg;
    bad.default_max_cpu_ns = 4000000LL;
    bad.watchdog_headroom_ns = 4000000LL; /* must be strictly < max_cpu_ns */
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    bad = cfg;
    bad.default_max_cpu_ns = 0LL; /* A04/A06 CWD-002: 0 rejected */
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    bad = cfg;
    bad.default_max_wall_ns = -2LL; /* A04/A06 CWD-002: <-1 rejected */
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    bad = cfg;
    bad.cpu_tolerance_ns = -1LL;
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    bad = cfg;
    bad.deterministic_logical_mode = true;
    bad.fixed_depth3_bin_cap = 0u; /* Mode E1 requires {8, 12, 16} */
    CHECK(omega_lpm_validate_config(&bad) == OMEGA_ERR_INVALID_CONFIG);

    /* A02 v1.1 Meter record init: explicit validity_mask == 0, cpu_is_estimated == false */
    OmegaLpmMeterRecordV1_1 mrec{};
    CHECK(omega_lpm_meter_record_init(nullptr) == OMEGA_ERR_NULL_ARG);
    CHECK(omega_lpm_meter_record_init(&mrec) == OMEGA_OK);
    CHECK(mrec.struct_size == sizeof(OmegaLpmMeterRecordV1_1));
    CHECK(mrec.abi_minor_version == 1u);
    CHECK(mrec.validity_mask == 0u);
    CHECK((mrec.validity_mask & OMEGA_METER_VALID_HW_PMU) == 0u);
    CHECK((mrec.validity_mask & OMEGA_METER_VALID_PHYSICAL_ENERGY) == 0u);
    CHECK(mrec.cpu_is_estimated == false);
    CHECK(mrec.live_control_basis == OMEGA_CONTROL_BASIS_COMBINED_CPU_NS);

    std::printf("[PASS] test_1_abi_version_config_and_meter_v1_1\n");
    return 0;
}

static int test_2_wp01_scalar_arith_overflow_and_euclidean_mod() {
    const int64_t B = OMEGA_LPM_DEFAULT_VALUE_ABS_BOUND;
    int64_t res = 0;
    bool valid = false;

    /* Exact bounds +/- 10^8 */
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_ADD, 50000000LL, 50000000LL, B, &res, &valid) == OMEGA_OK);
    CHECK(valid && res == 100000000LL);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_ADD, 50000000LL, 50000001LL, B, &res, &valid) == OMEGA_OK);
    CHECK(!valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_SUB, -50000000LL, 50000000LL, B, &res, &valid) == OMEGA_OK);
    CHECK(valid && res == -100000000LL);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_SUB, -50000000LL, 50000001LL, B, &res, &valid) == OMEGA_OK);
    CHECK(!valid);

    /* Extreme INT64_MAX / INT64_MIN overflow protection (must NOT trigger UBSan!) */
    const int64_t IMAX = std::numeric_limits<int64_t>::max();
    const int64_t IMIN = std::numeric_limits<int64_t>::min();
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_ADD, IMAX, 1, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_SUB, IMIN, 1, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MUL, IMAX, IMAX, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MUL, IMIN, -1, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MAX, IMAX, 5, B, &res, &valid) == OMEGA_OK && !valid);

    /* XOR non-negativity guard */
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_XOR, 6, 3, B, &res, &valid) == OMEGA_OK && valid && res == 5);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_XOR, -1, 3, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_XOR, 3, -1, B, &res, &valid) == OMEGA_OK && !valid);

    /* Python Euclidean non-negative mod (NOT C truncation mod!) */
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, -1, 5, B, &res, &valid) == OMEGA_OK && valid && res == 4);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, -7, 5, B, &res, &valid) == OMEGA_OK && valid && res == 3);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, -10, 5, B, &res, &valid) == OMEGA_OK && valid && res == 0);
    /* (-2^63) % 17 == 8 in Python Euclidean mod (since 2^63 ≡ 9 mod 17 => -2^63 ≡ -9 ≡ 8 mod 17) */
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, IMIN, 17, B, &res, &valid) == OMEGA_OK && valid && res == 8);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, 7, 1, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, 7, 0, B, &res, &valid) == OMEGA_OK && !valid);
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_MOD, 7, -3, B, &res, &valid) == OMEGA_OK && !valid);

    /* BigInt bound == 0 explicitly BLOCKED */
    CHECK(omega_lpm_eval_scalar_binary(OMEGA_OP_ADD, 1, 2, 0, &res, &valid) == OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS);

    std::printf("[PASS] test_2_wp01_scalar_arith_overflow_and_euclidean_mod\n");
    return 0;
}

static int test_3_wp01_sig_gcd_prime_and_r2() {
    const int64_t va[6] = {1, 2, 3, 4, 5, 6};
    const int64_t vb[6] = {10, 20, 30, 40, 50, 60};
    const int64_t vc[6] = {5, 5, 5, 5, 5, 5};
    OmegaLpmSig sa{}, sb{}, sc{}, out{};
    CHECK(omega_lpm_sig_init(&sa, va, 6) == OMEGA_OK);
    CHECK(omega_lpm_sig_init(&sb, vb, 6) == OMEGA_OK);
    CHECK(omega_lpm_sig_init(&sc, vc, 6) == OMEGA_OK);
    CHECK(omega_lpm_sig_equal(&sa, &sa));
    CHECK(!omega_lpm_sig_equal(&sa, &sb));

    uint64_t prims = 0;
    bool valid = false;
    CHECK(omega_lpm_eval_binary_sig(OMEGA_OP_ADD, &sa, &sb, OMEGA_LPM_DEFAULT_VALUE_ABS_BOUND, &out, &valid, &prims) == OMEGA_OK);
    CHECK(valid && prims == 6u);
    CHECK(out.lanes[0] == 11 && out.lanes[5] == 66);

    /* Overflow-safe abs-diff GCD including INT64_MIN vs INT64_MAX */
    const int64_t v_g1[4] = {14, 28, 42, 70};
    const int64_t v_g2[4] = {0, 0, 0, 0};
    OmegaLpmSig sg1{}, sg2{};
    CHECK(omega_lpm_sig_init(&sg1, v_g1, 4) == OMEGA_OK);
    CHECK(omega_lpm_sig_init(&sg2, v_g2, 4) == OMEGA_OK);
    uint64_t g = 0;
    uint64_t g_prims = 0;
    CHECK(omega_lpm_sig_abs_diff_gcd(&sg1, &sg2, &g, &g_prims) == OMEGA_OK);
    CHECK(g == 14u && g_prims == 4u);

    const int64_t v_ext1[2] = {std::numeric_limits<int64_t>::min(), 0};
    const int64_t v_ext2[2] = {std::numeric_limits<int64_t>::max(), 0};
    OmegaLpmSig sext1{}, sext2{};
    CHECK(omega_lpm_sig_init(&sext1, v_ext1, 2) == OMEGA_OK);
    CHECK(omega_lpm_sig_init(&sext2, v_ext2, 2) == OMEGA_OK);
    CHECK(omega_lpm_sig_abs_diff_gcd(&sext1, &sext2, &g, nullptr) == OMEGA_OK);
    CHECK(g == std::numeric_limits<uint64_t>::max()); /* |-2^63 - (2^63-1)| = 2^64-1 */

    /* Primality */
    CHECK(!omega_lpm_is_prime(-7) && !omega_lpm_is_prime(0) && !omega_lpm_is_prime(1));
    CHECK(omega_lpm_is_prime(2) && omega_lpm_is_prime(3) && omega_lpm_is_prime(19) && omega_lpm_is_prime(23));
    CHECK(!omega_lpm_is_prime(4) && !omega_lpm_is_prime(9) && !omega_lpm_is_prime(25) && !omega_lpm_is_prime(221));

    /* FP64 R^2 determination */
    double r2 = -1.0;
    CHECK(omega_lpm_r2_determination(&sa, &sb, &r2) == OMEGA_OK);
    CHECK(std::fabs(r2 - 1.0) <= 1e-12);
    CHECK(omega_lpm_r2_determination(&sa, &sc, &r2) == OMEGA_OK);
    CHECK(r2 == 0.0);

    std::printf("[PASS] test_3_wp01_sig_gcd_prime_and_r2\n");
    return 0;
}

static int test_4_wp02_ast_arena_canon_and_eval() {
    OmegaLpmAstArena *arena = nullptr;
    CHECK(omega_lpm_arena_create(0u, &arena) == OMEGA_ERR_INVALID_CONFIG);
    CHECK(omega_lpm_arena_create(32u, &arena) == OMEGA_OK);
    CHECK(omega_lpm_arena_state(arena) == OMEGA_STATE_READY);
    CHECK(omega_lpm_arena_capacity(arena) == 32u && omega_lpm_arena_count(arena) == 0u);
    const uint64_t alloc_b = omega_lpm_arena_allocated_bytes(arena);
    const uint64_t init_peak_b = omega_lpm_arena_peak_bytes(arena);
    CHECK(alloc_b >= 32u * 18u);
    CHECK(init_peak_b > 0u && init_peak_b < alloc_b);

    uint32_t v0 = 0, v1 = 0, c1 = 0, c2 = 0;
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_VAR, 0, &v0) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_VAR, 1, &v1) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_CONST, 1, &c1) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_CONST, 2, &c2) == OMEGA_OK);

    /* Build add(v1, add(v0, 1)) -> canonicalize_comm => add(add(1, v0), v1) */
    uint32_t inner = 0, outer = 0, canon = 0;
    CHECK(omega_lpm_ast_make_binary(arena, OMEGA_OP_ADD, 0, v0, c1, &inner) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_binary(arena, OMEGA_OP_ADD, 0, v1, inner, &outer) == OMEGA_OK);

    uint32_t sz = 0, oc = 0;
    CHECK(omega_lpm_ast_size(arena, outer, &sz) == OMEGA_OK && sz == 5u);
    CHECK(omega_lpm_ast_op_count(arena, outer, &oc) == OMEGA_OK && oc == 2u);

    CHECK(omega_lpm_ast_canonicalize_comm(arena, outer, &canon) == OMEGA_OK);
    char buf[128];
    size_t plen = 0;
    CHECK(omega_lpm_ast_pretty(arena, canon, buf, 4u, &plen) == OMEGA_ERR_OUTPUT_BUF_TOO_SMALL);
    CHECK(plen == std::strlen("add(add(1, v0), v1)"));
    CHECK(omega_lpm_ast_pretty(arena, canon, buf, sizeof(buf), &plen) == OMEGA_OK);
    CHECK(std::strcmp(buf, "add(add(1, v0), v1)") == 0);

    uint64_t vmask = 0, pmask = 0;
    uint32_t omask = 0;
    CHECK(omega_lpm_ast_collect_vars_mask(arena, canon, &vmask) == OMEGA_OK && vmask == 0x3u);
    CHECK(omega_lpm_ast_collect_params_mask(arena, canon, &pmask) == OMEGA_OK && pmask == 0x0u);
    CHECK(omega_lpm_ast_collect_ops_mask(arena, canon, &omask) == OMEGA_OK);
    CHECK((omask & (1u << OMEGA_OP_ADD)) != 0u && (omask & (1u << OMEGA_OP_VAR)) != 0u && (omask & (1u << OMEGA_OP_CONST)) != 0u);

    /* Alpha canonicalize params: sub($5, add($5, $2)) -> sub($0, add($0, $1)) */
    uint32_t p5 = 0, p2 = 0, a_p = 0, s_p = 0, norm = 0, arity = 0;
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_PARAM, 5, &p5) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_PARAM, 2, &p2) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_binary(arena, OMEGA_OP_ADD, 0, p2, p5, &a_p) == OMEGA_OK);
    CHECK(omega_lpm_ast_make_binary(arena, OMEGA_OP_SUB, 0, p5, a_p, &s_p) == OMEGA_OK);
    CHECK(omega_lpm_ast_alpha_canonicalize_params(arena, s_p, &norm, &arity) == OMEGA_OK);
    CHECK(arity == 2u);
    CHECK(omega_lpm_ast_pretty(arena, norm, buf, sizeof(buf), &plen) == OMEGA_OK);
    CHECK(std::strcmp(buf, "sub($0, add($0, $1))") == 0);

    /* Evaluate AST single: add(add(1, v0), v1) at (3, 7) => 11, prim_ops == 2 */
    const int64_t in_vals[2] = {3, 7};
    int64_t eval_res = 0;
    bool eval_ok = false;
    uint64_t prims = 0;
    CHECK(omega_lpm_eval_ast_single(arena, canon, in_vals, 2, nullptr, 0, OMEGA_LPM_DEFAULT_VALUE_ABS_BOUND, &eval_res, &eval_ok, &prims) == OMEGA_OK);
    CHECK(eval_ok && eval_res == 11 && prims == 2u);

    /* Macro node evaluation MUST return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED */
    uint32_t mac_nd = 0;
    CHECK(omega_lpm_ast_make_unary(arena, OMEGA_OP_MACRO, 0, v0, &mac_nd) == OMEGA_OK);
    CHECK(omega_lpm_arena_peak_bytes(arena) > init_peak_b);
    CHECK(omega_lpm_arena_peak_bytes(arena) <= alloc_b);
    CHECK(omega_lpm_eval_ast_single(arena, mac_nd, in_vals, 2, nullptr, 0, OMEGA_LPM_DEFAULT_VALUE_ABS_BOUND, &eval_res, &eval_ok, &prims) == OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED);

    /* Arena O(1) reset & memory limit enforcement */
    CHECK(omega_lpm_arena_reset(arena) == OMEGA_OK && omega_lpm_arena_count(arena) == 0u);
    for (uint32_t i = 0; i < 32u; ++i) {
        uint32_t tmp = 0;
        CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_CONST, static_cast<int32_t>(i), &tmp) == OMEGA_OK);
    }
    uint32_t overflow_id = 0;
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_CONST, 99, &overflow_id) == OMEGA_ERR_MEM_LIMIT);

    /* Unsupported range (>=64) check on var mask */
    CHECK(omega_lpm_arena_reset(arena) == OMEGA_OK);
    uint32_t v64 = 0;
    CHECK(omega_lpm_ast_make_leaf(arena, OMEGA_OP_VAR, 64, &v64) == OMEGA_OK);
    CHECK(omega_lpm_ast_collect_vars_mask(arena, v64, &vmask) == OMEGA_ERR_UNSUPPORTED_RANGE);

    omega_lpm_arena_destroy(arena);
    std::printf("[PASS] test_4_wp02_ast_arena_canon_and_eval\n");
    return 0;
}

static int test_5_deferred_wp03_wp06_stubs() {
    OmegaLpmBankTable *tbl = nullptr;
    CHECK(omega_lpm_bank_create_deferred(1024u, 6u, &tbl) == OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED);
    CHECK(tbl == nullptr);
    omega_lpm_bank_destroy_deferred(nullptr);

    OmegaLpmEngineConfig cfg{};
    CHECK(omega_lpm_default_config(&cfg) == OMEGA_OK);
    OmegaLpmEngine *eng = nullptr;
    CHECK(omega_lpm_engine_create_deferred(&cfg, &eng) == OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED);
    CHECK(eng == nullptr);

    OmegaLpmEpisodeResultV1 res{};
    OmegaLpmSynthStatsV1 st{};
    size_t out_len = 0;
    uint8_t out_buf[64];
    const uint8_t prompt[] = "F(1,2)=3\nF(2,3)=";
    CHECK(omega_lpm_engine_solve_episode_deferred(
              nullptr, prompt, sizeof(prompt) - 1u, out_buf, sizeof(out_buf), &out_len, &res, &st) ==
          OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED);
    omega_lpm_engine_destroy_deferred(nullptr);

    std::printf("[PASS] test_5_deferred_wp03_wp06_stubs\n");
    return 0;
}

int main() {
    if (test_1_abi_version_config_and_meter_v1_1() != 0) return 1;
    if (test_2_wp01_scalar_arith_overflow_and_euclidean_mod() != 0) return 1;
    if (test_3_wp01_sig_gcd_prime_and_r2() != 0) return 1;
    if (test_4_wp02_ast_arena_canon_and_eval() != 0) return 1;
    if (test_5_deferred_wp03_wp06_stubs() != 0) return 1;
    std::printf("=== ALL 5/5 H00-CPU-P01 C++ UNIT TESTS PASSED ===\n");
    return 0;
}
