/*
 * PROJECT OMEGA-H / H00-02: Versioned C ABI & Hardware-Agnostic Engine Interface.
 *
 * Schema: omega_engine_abi v1.0 (compatible with Gen-17 baseline commit
 * df890e8c5408af71f396b4d31f1e616b7f693772 and extensible for Gen-18).
 */

#ifndef OMEGA_ENGINE_ABI_H
#define OMEGA_ENGINE_ABI_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OMEGA_ABI_VERSION_MAJOR 1
#define OMEGA_ABI_VERSION_MINOR 0

typedef enum {
    OMEGA_OK = 0,
    OMEGA_ERR_NULL_ARG = -1,
    OMEGA_ERR_INVALID_BUDGET = -2,
    OMEGA_ERR_BUDGET_EXCEEDED = -3,
    OMEGA_ERR_IO = -4,
    OMEGA_ERR_CORRUPT_CKPT = -5,
    OMEGA_ERR_OVERFLOW_BUFFER = -6
} OmegaStatus;

typedef enum {
    OMEGA_PREC_FP64 = 0,
    OMEGA_PREC_FP32 = 1,
    OMEGA_PREC_BF16_SIM = 2
} OmegaPrecisionMode;

typedef struct {
    int32_t max_order;          /* default 5 */
    int32_t max_contexts;       /* default 16384 (can scale for 1MB..128MB working-set tests) */
    int32_t window_size;        /* default 512 */
    int32_t max_atq_edges;      /* hard cap on ATQ edges per episode (default 512, closes unbounded ATQ bug) */
    int64_t max_memory_bytes;   /* hard byte budget (must be > 0, closes negative budget bug) */
    int64_t max_ops;            /* hard op budget (must be > 0) */
    int32_t use_atq;            /* 1=enabled, 0=disabled */
    int32_t use_coherent_mix;   /* 1=CoherentPhaseMix, 0=Linear */
} OmegaConfig;

typedef struct {
    double wall_ms;
    double ppmd_ms;
    double stabilizer_ms;
    double anchor_ms;
    double atq_ms;
    double gate_mix_ms;
    uint64_t bytes_processed;
    uint64_t ops_executed;
    uint64_t current_mem_bytes;
    uint64_t peak_mem_bytes;
    uint64_t evictions;
    uint64_t atq_edge_caps_hit;
} OmegaRunStats;

typedef struct {
    double bpc;
    double mean_alpha;
    uint64_t tail_underflows;
    OmegaRunStats stats;
} OmegaEvalResult;

typedef struct OmegaEngine OmegaEngine;

/* ABI version query */
void omega_abi_version(int32_t *major, int32_t *minor);

/* Default config helper */
void omega_default_config(OmegaConfig *cfg);

/* Lifecycle */
OmegaStatus omega_engine_create(const OmegaConfig *cfg, OmegaEngine **out_eng);
void omega_engine_destroy(OmegaEngine *eng);
void omega_engine_reset_stream(OmegaEngine *eng);

/* End-to-end training */
OmegaStatus omega_engine_train(
    OmegaEngine *eng,
    const uint8_t *data,
    size_t len,
    OmegaRunStats *out_stats
);

/* End-to-end frozen or online evaluation (full model, not micro-kernel!) */
OmegaStatus omega_engine_eval_bpc(
    OmegaEngine *eng,
    const uint8_t *data,
    size_t len,
    int32_t online,
    int32_t coherent_mix,
    int32_t precision_mode,
    OmegaEvalResult *out_res
);

/* Multi-core parallel frozen batch evaluation (1..N threads) */
OmegaStatus omega_engine_eval_batch_mt(
    const OmegaEngine *base_eng,
    const uint8_t *const *streams,
    const size_t *lens,
    size_t batch_size,
    int32_t num_threads,
    int32_t coherent_mix,
    int32_t precision_mode,
    double *out_bpcs,
    OmegaRunStats *out_stats
);

/* End-to-end autoregressive rollout for structural / OOD reasoning */
OmegaStatus omega_engine_rollout(
    OmegaEngine *eng,
    const uint8_t *prompt,
    size_t prompt_len,
    size_t rollout_len,
    int32_t coherent_mix,
    uint8_t *out_bytes
);

/* Bit-exact binary checkpoint save/load */
OmegaStatus omega_engine_save_checkpoint(const OmegaEngine *eng, const char *path);
OmegaStatus omega_engine_load_checkpoint(const char *path, OmegaEngine **out_eng);

/* Exact Wide-Integer FWHT & Parseval Contraction with __int128 overflow check + BigInt fallback */
OmegaStatus omega_wide_int_fwht_contract(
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

#endif /* OMEGA_ENGINE_ABI_H */
