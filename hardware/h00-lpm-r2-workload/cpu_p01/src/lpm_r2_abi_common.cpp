/*
 * PROJECT OMEGA-H / H00-CPU-P01 (A05)
 * ABI Version Handshake, Config Validation, Metering v1.1 Init & Deferred WP03-WP06 Stubs
 */

#include "omega_lpm_r2_cpu_abi_v1.h"

#include <cmath>
#include <cstring>

extern "C" {

OmegaLpmStatus omega_lpm_abi_version(OmegaLpmAbiVersionInfo *out_info) {
    if (!out_info) {
        return OMEGA_ERR_NULL_ARG;
    }
    out_info->major = OMEGA_LPM_CPU_ABI_VERSION_MAJOR;
    out_info->minor = OMEGA_LPM_CPU_ABI_VERSION_MINOR;
    out_info->patch = OMEGA_LPM_CPU_ABI_VERSION_PATCH;
    out_info->struct_size_meter_record = static_cast<uint32_t>(sizeof(OmegaLpmMeterRecordV1_1));
    out_info->feature_flags =
        OMEGA_FEAT_WP01_INT128_ARITH |
        OMEGA_FEAT_WP01_EUCLIDEAN_MOD |
        OMEGA_FEAT_WP01_FP64_R2 |
        OMEGA_FEAT_WP02_AST_ARENA_16B |
        OMEGA_FEAT_WP02_EXACT_PRETTY_CANON |
        OMEGA_FEAT_METERING_V1_1_FIELDS;
    out_info->metering_contract_version = OMEGA_LPM_METERING_CONTRACT_STR;
    out_info->workload_ir_ref = OMEGA_LPM_WORKLOAD_IR_REF_STR;
    return OMEGA_OK;
}

const char *omega_lpm_status_string(OmegaLpmStatus st) {
    switch (st) {
        case OMEGA_OK:                              return "OMEGA_OK";
        case OMEGA_ERR_NULL_ARG:                    return "OMEGA_ERR_NULL_ARG";
        case OMEGA_ERR_INVALID_CONFIG:              return "OMEGA_ERR_INVALID_CONFIG";
        case OMEGA_ERR_MEM_LIMIT:                   return "OMEGA_ERR_MEM_LIMIT";
        case OMEGA_ERR_IO:                          return "OMEGA_ERR_IO";
        case OMEGA_ERR_CORRUPT_CKPT:                return "OMEGA_ERR_CORRUPT_CKPT";
        case OMEGA_ERR_OUTPUT_BUF_TOO_SMALL:        return "OMEGA_ERR_OUTPUT_BUF_TOO_SMALL";
        case OMEGA_ERR_INVALID_UTF8:                return "OMEGA_ERR_INVALID_UTF8";
        case OMEGA_ERR_INTERNAL_CONCURRENCY:        return "OMEGA_ERR_INTERNAL_CONCURRENCY";
        case OMEGA_ERR_INVALID_STATE:               return "OMEGA_ERR_INVALID_STATE";
        case OMEGA_ERR_INVALID_ARG:                 return "OMEGA_ERR_INVALID_ARG";
        case OMEGA_ERR_UNSUPPORTED_RANGE:           return "OMEGA_ERR_UNSUPPORTED_RANGE";
        case OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED:    return "OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED";
        case OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS: return "OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS";
        default:                                    return "OMEGA_ERR_UNKNOWN";
    }
}

const char *omega_lpm_refusal_string(OmegaLpmRefusalCode code) {
    switch (code) {
        case OMEGA_REFUSE_NONE:                        return "NONE";
        case OMEGA_REFUSE_CPU_BUDGET_EXCEEDED:         return "ABSTAIN_E2E_CPU_BUDGET_EXCEEDED";
        case OMEGA_REFUSE_WALL_BUDGET_EXCEEDED:        return "ABSTAIN_E2E_WALL_BUDGET_EXCEEDED";
        case OMEGA_REFUSE_EVAL_BUDGET_EXCEEDED:        return "ABSTAIN_BUDGET_OR_NO_MATCH";
        case OMEGA_REFUSE_WORKER_MEM_LIMIT:            return "ABSTAIN_WORKER_MEMORY_LIMIT";
        case OMEGA_REFUSE_HARD_SUBPROCESS_KILLED:      return "ABSTAIN_HARD_SUBPROCESS_KILLED";
        case OMEGA_REFUSE_NO_PARSE:                    return "NO_PARSE";
        case OMEGA_REFUSE_AMBIGUOUS_SEPARATOR:         return "ABSTAIN_AMBIGUOUS_SEPARATOR";
        case OMEGA_REFUSE_FEW_SAMPLES:                 return "ABSTAIN_FEW_SAMPLES";
        case OMEGA_REFUSE_ARITY_MISMATCH:              return "ABSTAIN_ARITY_MISMATCH";
        case OMEGA_REFUSE_NO_MATCH:                    return "ABSTAIN_NO_MATCH";
        case OMEGA_REFUSE_LOW_MDL_GAIN:                return "ABSTAIN_LOW_MDL_GAIN";
        case OMEGA_REFUSE_AMBIGUOUS_ASTS:              return "ABSTAIN_AMBIGUOUS_ASTS";
        case OMEGA_REFUSE_ATQ_AMBIGUOUS_CONTRADICTION: return "ATQ_AMBIGUOUS_CONTRADICTION";
        case OMEGA_REFUSE_ATQ_CYCLE_DETECTED:          return "ATQ_CYCLE_DETECTED_ABSTAIN";
        case OMEGA_REFUSE_NO_MDL_WINNER:               return "ABSTAIN_NO_MDL_WINNER";
        default:                                       return "REFUSE_UNKNOWN";
    }
}

const char *omega_lpm_lifecycle_string(OmegaLpmLifecycleState state) {
    switch (state) {
        case OMEGA_STATE_UNINITIALIZED:  return "UNINITIALIZED";
        case OMEGA_STATE_READY:          return "READY";
        case OMEGA_STATE_ACTIVE_EPISODE: return "ACTIVE_EPISODE";
        case OMEGA_STATE_ERROR:          return "ERROR";
        case OMEGA_STATE_DESTROYED:      return "DESTROYED";
        default:                         return "STATE_UNKNOWN";
    }
}

OmegaLpmStatus omega_lpm_default_config(OmegaLpmEngineConfig *out_cfg) {
    if (!out_cfg) {
        return OMEGA_ERR_NULL_ARG;
    }
    std::memset(out_cfg, 0, sizeof(*out_cfg));
    out_cfg->struct_size = static_cast<uint32_t>(sizeof(OmegaLpmEngineConfig));
    out_cfg->mode = OMEGA_MODE_D_BAYESMDL_STRAT_VOI;
    out_cfg->max_synth_evals = 1800u;
    out_cfg->value_abs_bound = OMEGA_LPM_DEFAULT_VALUE_ABS_BOUND;
    out_cfg->max_output_bytes = 64u;
    out_cfg->atq_max_window = 512u;
    out_cfg->atq_max_edges = 256u;
    out_cfg->max_memory_bytes = UINT64_C(384) * 1024u * 1024u;
    out_cfg->ast_arena_capacity = 65536u;
    out_cfg->fixed_depth3_bin_cap = 16u; /* A04 Mode E1 default */
    out_cfg->deterministic_logical_mode = true;
    out_cfg->use_mitm = true;
    out_cfg->use_gcd_mod = true;
    out_cfg->online_feedback = false;
    out_cfg->default_max_cpu_ns = OMEGA_LPM_BUDGET_UNBOUNDED;  /* -1 == unbounded in Mode E1 */
    out_cfg->default_max_wall_ns = OMEGA_LPM_BUDGET_UNBOUNDED; /* -1 == unbounded in Mode E1 */
    out_cfg->cpu_tolerance_ns = OMEGA_LPM_DEFAULT_CPU_TOL_NS;
    out_cfg->wall_tolerance_ns = OMEGA_LPM_DEFAULT_WALL_TOL_NS;
    out_cfg->watchdog_headroom_ns = 0;
    out_cfg->rlimit_as_bytes = OMEGA_LPM_DEFAULT_RLIMIT_AS_BYTES;
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_validate_config(const OmegaLpmEngineConfig *cfg) {
    if (!cfg) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (cfg->struct_size != static_cast<uint32_t>(sizeof(OmegaLpmEngineConfig))) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->mode < OMEGA_MODE_A_MITM_NOLIB || cfg->mode > OMEGA_MODE_D_BAYESMDL_STRAT_VOI) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->max_synth_evals == 0u || cfg->atq_max_window == 0u || cfg->atq_max_edges == 0u ||
        cfg->max_memory_bytes == 0u || cfg->ast_arena_capacity == 0u) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    /* A04 C23: value_abs_bound == 0 (unbounded BigInt) is explicitly BLOCKED */
    if (cfg->value_abs_bound == 0) {
        return OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS;
    }
    if (cfg->value_abs_bound < 0) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->deterministic_logical_mode) {
        if (cfg->fixed_depth3_bin_cap != 8u && cfg->fixed_depth3_bin_cap != 12u && cfg->fixed_depth3_bin_cap != 16u) {
            return OMEGA_ERR_INVALID_CONFIG;
        }
    } else if (cfg->fixed_depth3_bin_cap != 0u && cfg->fixed_depth3_bin_cap != 8u &&
               cfg->fixed_depth3_bin_cap != 12u && cfg->fixed_depth3_bin_cap != 16u) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->cpu_tolerance_ns < 0 || cfg->wall_tolerance_ns < 0 || cfg->watchdog_headroom_ns < 0) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    /* Canonical int64 sentinel (A04/A06 CWD-002): -1 = unbounded, >0 = bounded; 0 and <-1 rejected */
    if (cfg->default_max_cpu_ns == 0 || cfg->default_max_cpu_ns < OMEGA_LPM_BUDGET_UNBOUNDED) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->default_max_wall_ns == 0 || cfg->default_max_wall_ns < OMEGA_LPM_BUDGET_UNBOUNDED) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->default_max_cpu_ns > 0 && cfg->watchdog_headroom_ns >= cfg->default_max_cpu_ns) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    if (cfg->default_max_wall_ns > 0 && cfg->watchdog_headroom_ns >= cfg->default_max_wall_ns) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_meter_record_init(OmegaLpmMeterRecordV1_1 *out_rec) {
    if (!out_rec) {
        return OMEGA_ERR_NULL_ARG;
    }
    std::memset(out_rec, 0, sizeof(*out_rec));
    out_rec->struct_size = static_cast<uint32_t>(sizeof(OmegaLpmMeterRecordV1_1));
    out_rec->abi_minor_version = 1u; /* v1.1 */
    out_rec->validity_mask = 0u;     /* Explicit: optional/PMU/energy bits cleared by default */
    out_rec->execution_mode = OMEGA_EXEC_IN_PROCESS;
    out_rec->task_domain = OMEGA_DOMAIN_SOLVABLE;
    out_rec->outcome_class = OMEGA_METER_OUTCOME_UNKNOWN;
    out_rec->budget_cpu_ms = -1.0;
    out_rec->budget_wall_ms = -1.0;
    out_rec->trigger_threshold_cpu_ms = -1.0;
    out_rec->trigger_threshold_wall_ms = -1.0;
    out_rec->cpu_is_estimated = false; /* A02 fail-closed invariant */
    out_rec->live_control_basis = OMEGA_CONTROL_BASIS_COMBINED_CPU_NS;
    return OMEGA_OK;
}

/* -------------------------------------------------------------------------
 * WP03-WP06 Explicit DEFERRED Stubs (Out of scope in H00-CPU-P01)
 * ------------------------------------------------------------------------- */

OmegaLpmStatus omega_lpm_bank_create_deferred(
    uint32_t capacity_pow2,
    uint32_t lane_len,
    OmegaLpmBankTable **out_tbl
) {
    (void)capacity_pow2;
    (void)lane_len;
    if (out_tbl) {
        *out_tbl = nullptr;
    }
    /* TODO(WP03): Implement open-addressing bank/elem_bank/mod_banks once P01 closes & A04/A06 lock. */
    return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED;
}

void omega_lpm_bank_destroy_deferred(OmegaLpmBankTable *tbl) {
    (void)tbl;
}

OmegaLpmStatus omega_lpm_engine_create_deferred(
    const OmegaLpmEngineConfig *cfg,
    OmegaLpmEngine **out_engine
) {
    if (out_engine) {
        *out_engine = nullptr;
    }
    if (!cfg || !out_engine) {
        return OMEGA_ERR_NULL_ARG;
    }
    OmegaLpmStatus vst = omega_lpm_validate_config(cfg);
    if (vst != OMEGA_OK) {
        return vst;
    }
    /* TODO(WP04-WP06): Full engine deferred until WP03-WP06 authorization and architecture freeze. */
    return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED;
}

void omega_lpm_engine_destroy_deferred(OmegaLpmEngine *engine) {
    (void)engine;
}

OmegaLpmStatus omega_lpm_engine_solve_episode_deferred(
    OmegaLpmEngine *engine,
    const uint8_t *prompt_utf8,
    size_t prompt_len,
    uint8_t *out_buf,
    size_t out_cap,
    size_t *out_len,
    OmegaLpmEpisodeResultV1 *out_res,
    OmegaLpmSynthStatsV1 *out_stats
) {
    (void)engine;
    (void)prompt_utf8;
    (void)prompt_len;
    (void)out_buf;
    (void)out_cap;
    (void)out_len;
    (void)out_res;
    (void)out_stats;
    /* TODO(WP06): Full E2E solve_episode deferred until WP03-WP06 & A03 metering acceptance. */
    return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED;
}

} /* extern "C" */
