/*
 * PROJECT OMEGA-H / H00-03-R1: Versioned C ABI v2.1.
 *
 * Semantic alignment fixes targeting unmodified original:
 *   rounds/gen18/src/omega_uqm_gen18.py
 *   (commit a1ce15fc4d1007e5d9e6850bbdef364fb88b5819,
 *    SHA256 78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639)
 */

#ifndef OMEGA_ENGINE_ABI_V2_R1_H
#define OMEGA_ENGINE_ABI_V2_R1_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OMEGA_ABI_V2_R1_MAJOR 2
#define OMEGA_ABI_V2_R1_MINOR 1

typedef enum {
    OMEGA_R1_OK = 0,
    OMEGA_R1_ERR_NULL_ARG = -1,
    OMEGA_R1_ERR_INVALID_BUDGET = -2,
    OMEGA_R1_ERR_BUDGET_EXCEEDED = -3,
    OMEGA_R1_ERR_IO = -4,
    OMEGA_R1_ERR_CORRUPT_CKPT = -5,
    OMEGA_R1_ERR_OVERFLOW_BUFFER = -6
} OmegaR1Status;

typedef enum {
    OMEGA_R1_PREC_FP64 = 0,
    OMEGA_R1_PREC_FP32 = 1,
    OMEGA_R1_PREC_BF16_SIM = 2
} OmegaR1PrecMode;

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
    int32_t use_sparse_mix;     /* 1=Bhattacharyya sparse mix, 0=dense 256 */
} OmegaR1Config;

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
} OmegaR1RunStats;

typedef struct {
    double bpc;
    double mean_alpha;
    uint64_t tail_underflows;
    OmegaR1RunStats stats;
} OmegaR1EvalResult;

typedef struct OmegaR1Engine OmegaR1Engine;

void omega_r1_abi_version(int32_t *major, int32_t *minor);
void omega_r1_default_config(OmegaR1Config *cfg);

OmegaR1Status omega_r1_create(const OmegaR1Config *cfg, OmegaR1Engine **out_eng);
void omega_r1_destroy(OmegaR1Engine *eng);
void omega_r1_reset_stream(OmegaR1Engine *eng);

OmegaR1Status omega_r1_train(
    OmegaR1Engine *eng,
    const uint8_t *data,
    size_t len,
    OmegaR1RunStats *out_stats
);

OmegaR1Status omega_r1_eval_bpc(
    OmegaR1Engine *eng,
    const uint8_t *data,
    size_t len,
    int32_t online,
    int32_t coherent_mix,
    int32_t sparse_mix,
    int32_t precision_mode,
    double *out_step_probs,
    OmegaR1EvalResult *out_res
);

OmegaR1Status omega_r1_eval_batch_mt(
    const OmegaR1Engine *base_eng,
    const uint8_t *const *streams,
    const size_t *lens,
    size_t batch_size,
    int32_t num_threads,
    int32_t coherent_mix,
    int32_t sparse_mix,
    int32_t precision_mode,
    double *out_bpcs,
    OmegaR1RunStats *out_stats
);

OmegaR1Status omega_r1_rollout(
    OmegaR1Engine *eng,
    const uint8_t *prompt,
    size_t prompt_len,
    size_t max_rollout_len,
    int32_t coherent_mix,
    int32_t stop_byte,
    uint8_t *out_bytes,
    size_t *out_len,
    int32_t *out_abstained
);

OmegaR1Status omega_r1_save_checkpoint(const OmegaR1Engine *eng, const char *path);
OmegaR1Status omega_r1_load_checkpoint(const char *path, OmegaR1Engine **out_eng);

OmegaR1Status omega_r1_wide_int_fwht_contract(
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

#endif /* OMEGA_ENGINE_ABI_V2_R1_H */
