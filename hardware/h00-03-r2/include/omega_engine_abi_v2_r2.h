/*
 * PROJECT OMEGA-H / H00-03-R2: Versioned C ABI V2.2.
 *
 * Exact semantic alignment with unmodified original:
 *   rounds/gen18/src/omega_uqm_gen18.py
 *   (commit 58f0dfe49dea5f431e6eb02a8afc6145f29375be,
 *    SHA256 78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639)
 *   rounds/gen18/src/resource_guard_gen18.py
 *   (SHA256 6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db)
 */

#ifndef OMEGA_ENGINE_ABI_V2_R2_H
#define OMEGA_ENGINE_ABI_V2_R2_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OMEGA_ABI_V2_R2_MAJOR 2
#define OMEGA_ABI_V2_R2_MINOR 2

typedef enum {
    OMEGA_R2_OK = 0,
    OMEGA_R2_ERR_NULL_ARG = -1,
    OMEGA_R2_ERR_INVALID_BUDGET = -2,
    OMEGA_R2_ERR_BUDGET_EXCEEDED = -3,
    OMEGA_R2_ERR_IO = -4,
    OMEGA_R2_ERR_CORRUPT_CKPT = -5,
    OMEGA_R2_ERR_OVERFLOW_BUFFER = -6,
    OMEGA_R2_ERR_TIMEOUT = -7
} OmegaR2Status;

typedef enum {
    OMEGA_R2_PREC_FP64 = 0,
    OMEGA_R2_PREC_FP32 = 1,
    OMEGA_R2_PREC_BF16_SIM = 2
} OmegaR2PrecMode;

typedef enum {
    OMEGA_MECH_NONE = 0,
    OMEGA_MECH_CASM_SPAN = 1,
    OMEGA_MECH_ATQ_GRAPH = 2,
    OMEGA_MECH_EXACT_4 = 3,
    OMEGA_MECH_EXACT_3 = 4,
    OMEGA_MECH_EXACT_2 = 5,
    OMEGA_MECH_ROLE_TRANS = 6
} OmegaMechId;

typedef struct {
    int32_t max_order;          /* default 5 */
    int32_t max_contexts;       /* default 16384 */
    int32_t window_size;        /* default 512 */
    int32_t atq_max_window;     /* default 512 */
    int32_t atq_max_edges;      /* default 256 (clamped <= atq_max_window) */
    int32_t max_casm_spans;     /* default 64 */
    int32_t max_casm_bindings;  /* default 2048 */
    int64_t max_memory_bytes;   /* hard byte budget (> 0) */
    int64_t max_ops;            /* hard op budget (> 0) */
    double  max_wall_ms;        /* hard wall-time budget in ms (> 0) */
    int32_t use_atq;            /* 1=enabled */
    int32_t use_casm;           /* 1=enabled */
    int32_t use_coherent_mix;   /* 1=CoherentPhaseMix, 0=Linear */
    int32_t use_sparse_mix;     /* 1=Bhattacharyya sparse mix, 0=dense 256 */
} OmegaR2Config;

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
} OmegaR2RunStats;

typedef struct {
    double bpc;
    double mean_alpha;
    uint64_t tail_underflows;
    OmegaR2RunStats stats;
} OmegaR2EvalResult;

typedef struct {
    double p_out;
    double p_lit;
    double p_ptr;
    double alpha;
    double h_lit;
    double h_ptr;
    int32_t lit_cnt;
    int32_t lit_order;
    int32_t mech_id;
    int32_t ptr_active_count;
    int32_t ambig;
    char slot_key[32];
} OmegaR2StepTrace;

typedef struct OmegaR2Engine OmegaR2Engine;

void omega_r2_abi_version(int32_t *major, int32_t *minor);
void omega_r2_default_config(OmegaR2Config *cfg);

OmegaR2Status omega_r2_create(const OmegaR2Config *cfg, OmegaR2Engine **out_eng);
void omega_r2_destroy(OmegaR2Engine *eng);
void omega_r2_reset_stream(OmegaR2Engine *eng);

OmegaR2Status omega_r2_train(
    OmegaR2Engine *eng,
    const uint8_t *data,
    size_t len,
    OmegaR2RunStats *out_stats
);

OmegaR2Status omega_r2_eval_bpc(
    OmegaR2Engine *eng,
    const uint8_t *data,
    size_t len,
    int32_t online,
    int32_t coherent_mix,
    int32_t sparse_mix,
    int32_t precision_mode,
    double *out_step_probs,
    OmegaR2StepTrace *out_traces,
    OmegaR2EvalResult *out_res
);

OmegaR2Status omega_r2_predict_dist_after_prompt(
    OmegaR2Engine *eng,
    const uint8_t *prompt,
    size_t prompt_len,
    int32_t online,
    int32_t coherent_mix,
    int32_t precision_mode,
    double *out_dist_256,
    double *out_alpha,
    int32_t *out_ambig
);

OmegaR2Status omega_r2_eval_batch_mt(
    const OmegaR2Engine *base_eng,
    const uint8_t *const *streams,
    const size_t *lens,
    size_t batch_size,
    int32_t num_threads,
    int32_t coherent_mix,
    int32_t sparse_mix,
    int32_t precision_mode,
    double *out_bpcs,
    OmegaR2RunStats *out_stats
);

OmegaR2Status omega_r2_rollout(
    OmegaR2Engine *eng,
    const uint8_t *prompt,
    size_t prompt_len,
    size_t max_rollout_len,
    int32_t coherent_mix,
    int32_t stop_byte,
    int32_t abstain_on_ambig,
    uint8_t *out_bytes,
    size_t *out_len,
    int32_t *out_abstained
);

OmegaR2Status omega_r2_save_checkpoint(const OmegaR2Engine *eng, const char *path);
OmegaR2Status omega_r2_load_checkpoint(const char *path, OmegaR2Engine **out_eng);

OmegaR2Status omega_r2_wide_int_fwht_contract(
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

#endif /* OMEGA_ENGINE_ABI_V2_R2_H */
