/*
 * PROJECT OMEGA-H / H00-CPU-P01 (A05)
 * WP01: Exact Integer Compute, Overflow-Safe __int128 Arithmetic, Python Euclidean Mod,
 *       Euclidean GCD, Primality & IEEE-754 FP64 Determination R^2.
 *
 * Strictly derived from locked `rounds/gen21-r2/src/omega_lpm_r2.py`
 * (SHA256: 3aee2c725da18ee15fd92df1d23eba7ce5e85aac7b54d8a3778b320b7145e193)
 * and aligned with A04 `ENGINE_SEMANTIC_CONTRACT.md` Sec 3.
 * Must be compiled WITHOUT `-ffast-math` to preserve exact IEEE-754 FP64 behavior.
 */

#include "omega_lpm_r2_cpu_abi_v1.h"

#include <cmath>
#include <cstring>

namespace {

inline __int128 i128_abs(__int128 x) {
    return (x < 0) ? -x : x;
}

inline uint64_t fnv1a64_sig(const int64_t *lanes, uint32_t len) {
    uint64_t h = UINT64_C(14695981039346656037);
    for (uint32_t i = 0; i < len; ++i) {
        uint64_t v = static_cast<uint64_t>(lanes[i]);
        for (int b = 0; b < 8; ++b) {
            h ^= (v & UINT64_C(0xFF));
            h *= UINT64_C(1099511628211);
            v >>= 8;
        }
    }
    return h;
}

} /* namespace */

extern "C" {

bool omega_lpm_op_is_commutative(OmegaLpmPrimOp op) {
    return op == OMEGA_OP_ADD || op == OMEGA_OP_MUL ||
           op == OMEGA_OP_MAX || op == OMEGA_OP_XOR;
}

const char *omega_lpm_op_name(OmegaLpmPrimOp op) {
    switch (op) {
        case OMEGA_OP_VAR:   return "var";
        case OMEGA_OP_CONST: return "const";
        case OMEGA_OP_PARAM: return "param";
        case OMEGA_OP_ADD:   return "add";
        case OMEGA_OP_MUL:   return "mul";
        case OMEGA_OP_SUB:   return "sub";
        case OMEGA_OP_MAX:   return "max";
        case OMEGA_OP_XOR:   return "xor";
        case OMEGA_OP_MOD:   return "mod";
        case OMEGA_OP_MACRO: return "macro";
        default:             return "unknown";
    }
}

OmegaLpmStatus omega_lpm_sig_init(
    OmegaLpmSig *out_sig,
    const int64_t *values,
    uint32_t len
) {
    if (!out_sig || (len > 0u && !values)) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (len > OMEGA_LPM_MAX_FAST_LANES) {
        return OMEGA_ERR_UNSUPPORTED_RANGE;
    }
    std::memset(out_sig, 0, sizeof(*out_sig));
    out_sig->len = len;
    if (len > 0u) {
        std::memcpy(out_sig->lanes, values, static_cast<size_t>(len) * sizeof(int64_t));
    }
    out_sig->hash64 = fnv1a64_sig(out_sig->lanes, len);
    out_sig->hash_valid = 1u;
    return OMEGA_OK;
}

bool omega_lpm_sig_equal(const OmegaLpmSig *a, const OmegaLpmSig *b) {
    if (!a || !b || a->len != b->len || a->len > OMEGA_LPM_MAX_FAST_LANES) {
        return false;
    }
    if (a->hash_valid && b->hash_valid && a->hash64 != b->hash64) {
        return false;
    }
    if (a->len == 0u) {
        return true;
    }
    return std::memcmp(a->lanes, b->lanes, static_cast<size_t>(a->len) * sizeof(int64_t)) == 0;
}

OmegaLpmStatus omega_lpm_eval_scalar_binary(
    OmegaLpmPrimOp op,
    int64_t a,
    int64_t b,
    int64_t value_abs_bound,
    int64_t *out_res,
    bool *out_valid
) {
    if (!out_res || !out_valid) {
        return OMEGA_ERR_NULL_ARG;
    }
    *out_res = 0;
    *out_valid = false;

    /* A04 C23: Unbounded BigInt (value_abs_bound == 0) is BLOCKED */
    if (value_abs_bound == 0) {
        return OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS;
    }
    if (value_abs_bound < 0) {
        return OMEGA_ERR_INVALID_ARG;
    }

    const __int128 a128 = static_cast<__int128>(a);
    const __int128 b128 = static_cast<__int128>(b);
    const __int128 bound128 = static_cast<__int128>(value_abs_bound);
    __int128 res128 = 0;

    switch (op) {
        case OMEGA_OP_ADD:
            res128 = a128 + b128;
            break;
        case OMEGA_OP_SUB:
            res128 = a128 - b128;
            break;
        case OMEGA_OP_MUL:
            res128 = a128 * b128;
            break;
        case OMEGA_OP_MAX:
            res128 = (a >= b) ? a128 : b128;
            break;
        case OMEGA_OP_XOR:
            /* omega_lpm_r2.py:L500-503, L775-778: negative operands invalid */
            if (a < 0 || b < 0) {
                *out_valid = false;
                return OMEGA_OK;
            }
            res128 = static_cast<__int128>(static_cast<uint64_t>(a) ^ static_cast<uint64_t>(b));
            break;
        case OMEGA_OP_MOD:
            /* omega_lpm_r2.py:L504-507 & A04 Sec 3: Python Euclidean non-negative mod, divisor > 1 */
            if (b <= 1) {
                *out_valid = false;
                return OMEGA_OK;
            }
            res128 = a128 % b128;
            if (res128 < 0) {
                res128 += b128;
            }
            break;
        default:
            return OMEGA_ERR_INVALID_ARG;
    }

    if (i128_abs(res128) > bound128) {
        *out_valid = false;
        return OMEGA_OK;
    }
    *out_res = static_cast<int64_t>(res128);
    *out_valid = true;
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_eval_binary_sig(
    OmegaLpmPrimOp op,
    const OmegaLpmSig *a,
    const OmegaLpmSig *b,
    int64_t value_abs_bound,
    OmegaLpmSig *out_sig,
    bool *out_valid,
    uint64_t *io_prim_ops
) {
    if (!a || !b || !out_sig || !out_valid) {
        return OMEGA_ERR_NULL_ARG;
    }
    *out_valid = false;
    if (a->len != b->len || a->len > OMEGA_LPM_MAX_FAST_LANES) {
        return OMEGA_ERR_INVALID_ARG;
    }
    if (value_abs_bound == 0) {
        return OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS;
    }
    if (value_abs_bound < 0) {
        return OMEGA_ERR_INVALID_ARG;
    }
    if (op != OMEGA_OP_ADD && op != OMEGA_OP_SUB && op != OMEGA_OP_MUL &&
        op != OMEGA_OP_MAX && op != OMEGA_OP_XOR && op != OMEGA_OP_MOD) {
        return OMEGA_ERR_INVALID_ARG;
    }

    /* Matches `omega_lpm_r2.py:L766`: stats.prim_ops += len(sa) unconditionally on entry */
    if (io_prim_ops) {
        *io_prim_ops += static_cast<uint64_t>(a->len);
    }

    int64_t tmp[OMEGA_LPM_MAX_FAST_LANES];
    for (uint32_t i = 0; i < a->len; ++i) {
        int64_t r = 0;
        bool lane_ok = false;
        OmegaLpmStatus st = omega_lpm_eval_scalar_binary(
            op, a->lanes[i], b->lanes[i], value_abs_bound, &r, &lane_ok
        );
        if (st != OMEGA_OK) {
            return st;
        }
        if (!lane_ok) {
            *out_valid = false;
            return OMEGA_OK;
        }
        tmp[i] = r;
    }

    OmegaLpmStatus ist = omega_lpm_sig_init(out_sig, tmp, a->len);
    if (ist != OMEGA_OK) {
        return ist;
    }
    *out_valid = true;
    return OMEGA_OK;
}

uint64_t omega_lpm_gcd_u64(uint64_t a, uint64_t b) {
    while (b != 0u) {
        uint64_t t = a % b;
        a = b;
        b = t;
    }
    return a;
}

OmegaLpmStatus omega_lpm_sig_abs_diff_gcd(
    const OmegaLpmSig *sig,
    const OmegaLpmSig *target,
    uint64_t *out_gcd,
    uint64_t *io_prim_ops
) {
    if (!sig || !target || !out_gcd) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (sig->len != target->len || sig->len > OMEGA_LPM_MAX_FAST_LANES) {
        return OMEGA_ERR_INVALID_ARG;
    }
    /* Matches `omega_lpm_r2.py:L995-L1000`: early break at g==1, stats.prim_ops += n_samples */
    unsigned __int128 g = 0;
    for (uint32_t i = 0; i < sig->len; ++i) {
        __int128 diff = static_cast<__int128>(sig->lanes[i]) - static_cast<__int128>(target->lanes[i]);
        unsigned __int128 ad = static_cast<unsigned __int128>(diff < 0 ? -diff : diff);
        while (ad != 0) {
            unsigned __int128 t = g % ad;
            g = ad;
            ad = t;
        }
        if (g == 1) {
            break;
        }
    }
    if (io_prim_ops) {
        *io_prim_ops += static_cast<uint64_t>(sig->len);
    }
    if (g > static_cast<unsigned __int128>(UINT64_MAX)) {
        return OMEGA_ERR_UNSUPPORTED_RANGE;
    }
    *out_gcd = static_cast<uint64_t>(g);
    return OMEGA_OK;
}

bool omega_lpm_is_prime(int64_t n) {
    /* Exact match to `omega_lpm_r2.py:L942-L948` without float sqrt precision edge cases */
    if (n < 2) {
        return false;
    }
    const uint64_t u = static_cast<uint64_t>(n);
    for (uint64_t d = 2u; d <= u / d; ++d) {
        if ((u % d) == 0u) {
            return false;
        }
    }
    return true;
}

OmegaLpmStatus omega_lpm_r2_determination(
    const OmegaLpmSig *a,
    const OmegaLpmSig *b,
    double *out_r2
) {
    if (!a || !b || !out_r2) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (a->len != b->len || a->len > OMEGA_LPM_MAX_FAST_LANES) {
        return OMEGA_ERR_INVALID_ARG;
    }
    *out_r2 = 0.0;
    const uint32_t n = a->len;
    if (n < 2u) {
        return OMEGA_OK;
    }

    double sum_a = 0.0;
    double sum_b = 0.0;
    for (uint32_t i = 0; i < n; ++i) {
        sum_a += static_cast<double>(a->lanes[i]);
        sum_b += static_cast<double>(b->lanes[i]);
    }
    const double nd = static_cast<double>(n);
    const double ma = sum_a / nd;
    const double mb = sum_b / nd;

    double num = 0.0;
    double da = 0.0;
    double db = 0.0;
    for (uint32_t i = 0; i < n; ++i) {
        const double xa = static_cast<double>(a->lanes[i]) - ma;
        const double yb = static_cast<double>(b->lanes[i]) - mb;
        num += xa * yb;
        da += xa * xa;
        db += yb * yb;
    }
    if (da <= 1e-12 || db <= 1e-12) {
        *out_r2 = 0.0;
        return OMEGA_OK;
    }
    double r2 = (num * num) / (da * db);
    if (!std::isfinite(r2) || r2 < 0.0) {
        r2 = 0.0;
    } else if (r2 > 1.0) {
        r2 = 1.0;
    }
    *out_r2 = r2;
    return OMEGA_OK;
}

} /* extern "C" */
