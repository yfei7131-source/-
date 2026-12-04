/*
 * PROJECT OMEGA-H / H00-03: Versioned C ABI v2.0 (Gen-18 Full Semantic Parity).
 *
 * Baseline commit: 67519935275943cb5d545302cdbb9c1102ef1044 (rounds/gen18).
 * Supports:
 *   - Exact lossless FastStrongPPMD (arena-pooled sparse buckets, zero silent symbol drop)
 *   - Gen-18 BoundedATQ with ambiguity detection & honest abstention
 *   - Gen-18 CausalSpanMemory (CASM) with autonomous termination byte
 *   - Stabilizer Role Quotient (L=4,6,8,10,12) & Exact Suffix-Anchor (L=2,3,4)
 *   - Exact Gen-18 MDL-Bayes Gate & Sparse CoherentPhaseMix (Bhattacharyya identity)
 *   - Full-model FP64 / FP32 / BF16_SIM precision modes
 *   - Multi-core std::thread frozen batch evaluation
 *   - Bit-exact binary checkpoint v2 save/load
 *   - Overflow-safe exact wide-integer contraction (__int128 + exact BigInt fallback)
 */

#ifndef OMEGA_ENGINE_ABI_V2_H
#define OMEGA_ENGINE_ABI_V2_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OMEGA_ABI_V2_MAJOR 2
#define OMEGA_ABI_V2_MINOR 0

typedef enum {
    OMEGA_V2_OK = 0,
    OMEGA_V2_ERR_NULL_ARG = -1,
    OMEGA_V2_ERR_INVALID_BUDGET = -2,
    OMEGA_V2_ERR_BUDGET_EXCEEDED = -3,
    OMEGA_V2_ERR_IO = -4,
    OMEGA_V2_ERR_CORRUPT_CKPT = -5,
    OMEGA_V2_ERR_OVERFLOW_BUFFER = -6
} OmegaV2Status;

typedef enum {
    OMEGA_V2_PREC_FP64 = 0,
    OMEGA_V2_PREC_FP32 = 1,
    OMEGA_V2_PREC_BF16_SIM = 2
} OmegaV2PrecMode;

typedef struct {
    int32_t max_order;          /* default 5 */
    int32_t max_contexts;       /* default 16384 */
    int32_t window_size;        /* default 512 */
    int32_t max_atq_edges;      /* default 256 (clamped <= window_size) */
    int32_t max_casm_spans;     /* default 64 */
    int32_t max_casm_bindings;  /* default 2048 */
    int64_t max_memory_bytes;   /* hard byte budget (> 0) */
    int64_t max_ops;            /* hard op budget (> 0) */
    int32_t use_atq;            /* 1=enabled */
    int32_t use_casm;           /* 1=enabled */
    int32_t use_coherent_mix;   /* 1=CoherentPhaseMix, 0=Linear */
    int32_t use_sparse_mix;     /* 1=Bhattacharyya sparse mix, 0=dense 256 loop (for ablation) */
} OmegaV2Config;

typedef struct {
    double wall_ms;
    double ppmd_ms;
    double casm_ms;
    double atq_ms;
    double stabilizer_ms;
    double anchor_ms;
    double gate_mix_ms;
    uint64_t bytes_processed;
    uint64_t ops_executed;
    uint64_t current_mem_bytes;
    uint64_t peak_mem_bytes;
    uint64_t evictions;
    uint64_t atq_edge_caps_hit;
    uint64_t atq_ambig_abstentions;
    uint64_t casm_hits;
} OmegaV2RunStats;

typedef struct {
    double bpc;
    double mean_alpha;
    uint64_t tail_underflows;
    OmegaV2RunStats stats;
} OmegaV2EvalResult;

typedef struct OmegaV2Engine OmegaV2Engine;

void omega_v2_abi_version(int32_t *major, int32_t *minor);
void omega_v2_default_config(OmegaV2Config *cfg);

OmegaV2Status omega_v2_create(const OmegaV2Config *cfg, OmegaV2Engine **out_eng);
void omega_v2_destroy(OmegaV2Engine *eng);
void omega_v2_reset_stream(OmegaV2Engine *eng);

OmegaV2Status omega_v2_train(
    OmegaV2Engine *eng,
    const uint8_t *data,
    size_t len,
    OmegaV2RunStats *out_stats
);

OmegaV2Status omega_v2_eval_bpc(
    OmegaV2Engine *eng,
    const uint8_t *data,
    size_t len,
    int32_t online,
    int32_t coherent_mix,
    int32_t sparse_mix,
    int32_t precision_mode,
    double *out_step_probs, /* optional: if non-NULL, writes len per-step P(x_t) for step-by-step audit */
    OmegaV2EvalResult *out_res
);

OmegaV2Status omega_v2_eval_batch_mt(
    const OmegaV2Engine *base_eng,
    const uint8_t *const *streams,
    const size_t *lens,
    size_t batch_size,
    int32_t num_threads,
    int32_t coherent_mix,
    int32_t sparse_mix,
    int32_t precision_mode,
    double *out_bpcs,
    OmegaV2RunStats *out_stats
);

/* Autoregressive rollout with optional autonomous stop byte (stop_byte < 0 disables) */
OmegaV2Status omega_v2_rollout(
    OmegaV2Engine *eng,
    const uint8_t *prompt,
    size_t prompt_len,
    size_t max_rollout_len,
    int32_t coherent_mix,
    int32_t stop_byte,
    uint8_t *out_bytes,
    size_t *out_len,
    int32_t *out_abstained
);

OmegaV2Status omega_v2_save_checkpoint(const OmegaV2Engine *eng, const char *path);
OmegaV2Status omega_v2_load_checkpoint(const char *path, OmegaV2Engine **out_eng);

OmegaV2Status omega_v2_wide_int_fwht_contract(
    const int64_t *A_in,
    const int64_t *B_in,
    int32_t k,
    uint64_t *out_limbs,
    size_t max_limbs,
    size_t *out_n_limbs,
    int32_t *out_sign,
    int32_t *out_used_bigint_fallback
);

#ifdef __cplusplus
}
#endif

#endif /* OMEGA_ENGINE_ABI_V2_H */
