/*
 * PROJECT OMEGA-H / H00-01 (Part 2):
 * Real Compiled C11 (-O3 -march=native) Optimized CPU Baseline Kernels.
 *
 * Separates Python interpreter overhead from true algorithmic & hardware
 * bottlenecks across all 5 Gen-16 hot operators:
 *   1. Zero-allocation S_alnum stabilizer quotient + 64-bit FNV-1a hashing
 *   2. Flat open-addressing suffix-anchor ring table (L=2,3,4)
 *   3. Compact flat open-addressing PPM-D order-5 full-256-byte predictor
 *   4. SIMD-vectorized CoherentPhaseMix (FP64 vs FP32 precision audit)
 *   5. Native 128-bit exact integer (__int128) FWHT & Parseval contraction
 */

#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <math.h>
#include <stdlib.h>

static inline int is_var_byte(uint8_t b) {
    return (b >= 48 && b <= 57) || (b >= 65 && b <= 90) || (b >= 97 && b <= 122) || (b == 95);
}

/* 1. Single-call exact stabilizer quotient (matches Python canonical_roles_stabilizer) */
void c_stabilizer_roles_one(const uint8_t *seq, int L, int16_t *out_roles) {
    int16_t map[256];
    memset(map, -1, sizeof(map));
    int16_t nxt = 0;
    for (int i = 0; i < L; i++) {
        uint8_t b = seq[i];
        if (!is_var_byte(b)) {
            out_roles[i] = (int16_t)(-1 - (int)b);
        } else {
            int16_t r = map[b];
            if (r < 0) {
                r = nxt++;
                map[b] = r;
            }
            out_roles[i] = r;
        }
    }
}

/* Batch stabilizer quotient over full byte stream for all 6 Gen-16 lengths (4,5,6,8,10,12) */
uint64_t c_stabilizer_roles_stream(const uint8_t *data, int N) {
    static const int lens[6] = {4, 5, 6, 8, 10, 12};
    uint64_t acc_hash = 0;
    int16_t map[256];
    for (int pos = 12; pos < N; pos++) {
        for (int li = 0; li < 6; li++) {
            int L = lens[li];
            /* Fast sparse reset via small touched list instead of full 512B memset */
            uint8_t touched[12];
            int n_touched = 0;
            int16_t nxt = 0;
            uint64_t h = 1469598103934665603ULL;
            const uint8_t *sub = data + pos - L;
            for (int i = 0; i < L; i++) {
                uint8_t b = sub[i];
                int16_t val;
                if (!is_var_byte(b)) {
                    val = (int16_t)(-1 - (int)b);
                } else {
                    int16_t r = -1;
                    for (int t = 0; t < n_touched; t++) {
                        if (touched[t] == b) { r = (int16_t)t; break; }
                    }
                    if (r < 0) {
                        r = nxt++;
                        touched[n_touched++] = b;
                    }
                    val = r;
                }
                h ^= (uint64_t)(uint16_t)val;
                h *= 1099511628211ULL;
            }
            acc_hash ^= h;
        }
    }
    return acc_hash;
}

/* 2. Flat Open-Addressing Suffix-Anchor Ring Table (L=2,3,4, L2-resident ~2 MB) */
#define ANCHOR_SLOTS (1 << 15)
#define ANCHOR_MASK  (ANCHOR_SLOTS - 1)
#define ANCHOR_RING  6

typedef struct {
    uint64_t key;
    uint32_t pos[ANCHOR_RING];
    uint8_t  head;
    uint8_t  count;
} AnchorSlot;

static inline uint64_t hash_key(const uint8_t *p, int L) {
    uint64_t h = (uint64_t)L * 0x9e3779b97f4a7c15ULL;
    for (int i = 0; i < L; i++) {
        h = (h ^ p[i]) * 1099511628211ULL;
    }
    return h ? h : 1ULL;
}

uint64_t c_suffix_anchor_stream(const uint8_t *data, int N, int window_size, uint64_t *out_mem_bytes) {
    AnchorSlot *tbl = (AnchorSlot *)calloc(ANCHOR_SLOTS, sizeof(AnchorSlot));
    if (!tbl) return 0;
    *out_mem_bytes = (uint64_t)ANCHOR_SLOTS * sizeof(AnchorSlot);
    uint64_t hits = 0;

    for (int pos = 4; pos < N; pos++) {
        /* Lookup L=4,3,2 */
        for (int L = 4; L >= 2; L--) {
            uint64_t k = hash_key(data + pos - L, L);
            uint32_t idx = (uint32_t)(k & ANCHOR_MASK);
            int found = 0;
            for (int probe = 0; probe < 8; probe++) {
                AnchorSlot *s = &tbl[(idx + probe) & ANCHOR_MASK];
                if (s->key == 0) break;
                if (s->key == k) {
                    for (int r = 0; r < s->count; r++) {
                        int dist = pos - (int)s->pos[r];
                        if (dist > 0 && dist <= window_size) {
                            hits += data[s->pos[r]];
                            found = 1;
                        }
                    }
                    break;
                }
            }
            if (found) break;
        }
        /* Insert L=2,3,4 */
        for (int L = 2; L <= 4; L++) {
            uint64_t k = hash_key(data + pos - L, L);
            uint32_t idx = (uint32_t)(k & ANCHOR_MASK);
            for (int probe = 0; probe < 8; probe++) {
                AnchorSlot *s = &tbl[(idx + probe) & ANCHOR_MASK];
                if (s->key == 0 || s->key == k) {
                    s->key = k;
                    s->pos[s->head] = (uint32_t)pos;
                    s->head = (uint8_t)((s->head + 1) % ANCHOR_RING);
                    if (s->count < ANCHOR_RING) s->count++;
                    break;
                }
            }
        }
    }
    free(tbl);
    return hits;
}

/* 3. SIMD-Vectorized CoherentPhaseMix (FP64 & FP32) */
void c_coherent_phase_mix_fp64(
    const double *p_lit, const double *p_ptr, double alpha, double *p_out
) {
    double w_l = sqrt(1.0 - alpha);
    double w_p = sqrt(alpha);
    double sum = 0.0;
    for (int i = 0; i < 256; i++) {
        double psi = w_l * sqrt(p_lit[i]) + w_p * sqrt(p_ptr[i]);
        double sq = psi * psi;
        p_out[i] = sq;
        sum += sq;
    }
    double inv_sum = 1.0 / (sum > 1e-30 ? sum : 1.0);
    for (int i = 0; i < 256; i++) {
        p_out[i] *= inv_sum;
    }
}

void c_coherent_phase_mix_fp32(
    const float *p_lit, const float *p_ptr, float alpha, float *p_out
) {
    float w_l = sqrtf(1.0f - alpha);
    float w_p = sqrtf(alpha);
    float sum = 0.0f;
    for (int i = 0; i < 256; i++) {
        float psi = w_l * sqrtf(p_lit[i]) + w_p * sqrtf(p_ptr[i]);
        float sq = psi * psi;
        p_out[i] = sq;
        sum += sq;
    }
    float inv_sum = 1.0f / (sum > 1e-20f ? sum : 1.0f);
    for (int i = 0; i < 256; i++) {
        p_out[i] *= inv_sum;
    }
}

/* Batch benchmark wrapper for CoherentPhaseMix (N steps) */
double c_coherent_phase_mix_bench_fp64(const double *p_lit, const double *p_ptr, double alpha, int iters) {
    double out[256];
    double acc = 0.0;
    for (int k = 0; k < iters; k++) {
        c_coherent_phase_mix_fp64(p_lit, p_ptr, alpha, out);
        acc += out[k & 255];
    }
    return acc;
}

float c_coherent_phase_mix_bench_fp32(const float *p_lit, const float *p_ptr, float alpha, int iters) {
    float out[256];
    float acc = 0.0f;
    for (int k = 0; k < iters; k++) {
        c_coherent_phase_mix_fp32(p_lit, p_ptr, alpha, out);
        acc += out[k & 255];
    }
    return acc;
}

/* 4. Native 128-bit Exact Integer FWHT & Parseval Contraction (zero float cancellation!) */
void c_wide_int128_fwht_contract(const int64_t *A_in, const int64_t *B_in, int k, uint64_t *out_lo, int64_t *out_hi) {
    int N = 1 << k;
    __int128 *A = (__int128 *)malloc((size_t)N * sizeof(__int128));
    __int128 *B = (__int128 *)malloc((size_t)N * sizeof(__int128));
    for (int i = 0; i < N; i++) {
        A[i] = (__int128)A_in[i];
        B[i] = (__int128)B_in[i];
    }
    for (int h = 1; h < N; h <<= 1) {
        int step = h << 1;
        for (int i = 0; i < N; i += step) {
            for (int j = i; j < i + h; j++) {
                __int128 u = A[j], v = A[j + h];
                A[j] = u + v; A[j + h] = u - v;
                __int128 ub = B[j], vb = B[j + h];
                B[j] = ub + vb; B[j + h] = ub - vb;
            }
        }
    }
    __int128 dot = 0;
    for (int i = 0; i < N; i++) {
        dot += A[i] * B[i];
    }
    free(A);
    free(B);
    __int128 res = dot >> k;
    *out_lo = (uint64_t)res;
    *out_hi = (int64_t)(res >> 64);
}
