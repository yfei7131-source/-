/*
 * PROJECT OMEGA-H / H00-CPU-P01 (A05)
 * Versioned C11/C++17/C++20 Compute Engine ABI Candidate Header (v1)
 *
 * REMEDIATION OVER pre02/include/omega_lpm_r2_cpu_abi_v0.h:
 * 1. Fixes outdated `omega_metering_r3_v1.0` reference -> aligns 100% with A02 commit
 *    `3af4d9027465843081bcf205e14ac95c87e32b86` (`INTERFACE_VERSION = "omega_metering_r3_v1.1"`),
 *    mapping ALL v1.0 + v1.1 resource, overrun, cgroup v2, and live-trigger fields.
 * 2. Adds explicit ABI version & capability handshake (`omega_lpm_abi_version`),
 *    default configuration (`omega_lpm_default_config`), field validity bitmasks
 *    (eliminating dead/unpopulated fields per A04 ENGINE_SEMANTIC_CONTRACT.md Sec 1.2),
 *    explicit object lifecycle states (`OmegaLpmLifecycleState`), and structured status
 *    / refusal code separation (`OmegaLpmStatus` aligned with A04 Sec 6.1 + `OmegaLpmRefusalCode`).
 *
 * SCOPE & GOVERNANCE NOTICE:
 * - Implemented in H00-CPU-P01: ABI handshake/config/error helpers, WP01 (exact int64+int128
 *   compute & FP64 R^2), WP02 (16B AST arena, pretty, collect, canonicalize_comm, alpha_canon).
 * - Explicitly DEFERRED (declarations & dependency stubs only, return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED):
 *   WP03 (hash bank/MITM), WP04 (search/VOC/dedup), WP05 (library/Wake-Sleep/calib), WP06 (parse/Span/ATQ/E2E).
 * - Explicitly BLOCKED on undecided semantics (return OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS):
 *   BigInt unbounded AST (A04 C23), R3 dynamic elem_cap/VOC rules (A04 C24), fast non-pretty comm comparator
 *   in hot bank search (A04 Sec 5.2 draft), UCD Unicode regex parity (A04 C25), multi-tenant online_feedback (A04 C26).
 * - G5 HOLD, H01 HOLD remain unchanged. Does NOT modify official `rounds/gen21-r2/`.
 */

#ifndef OMEGA_LPM_R2_CPU_ABI_V1_H
#define OMEGA_LPM_R2_CPU_ABI_V1_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* -------------------------------------------------------------------------
 * 0. ABI Version, Feature Flags & Metering Contract Binding
 * ------------------------------------------------------------------------- */

#define OMEGA_LPM_CPU_ABI_VERSION_MAJOR 1
#define OMEGA_LPM_CPU_ABI_VERSION_MINOR 1
#define OMEGA_LPM_CPU_ABI_VERSION_PATCH 0
#define OMEGA_LPM_METERING_CONTRACT_STR "omega_metering_r3_v1.1"
#define OMEGA_LPM_WORKLOAD_IR_REF_STR   "omega_h_workload_ir_lpm_r2_v6"

/* Default Omega-LPM-R2 arithmetic bound (`omega_lpm_r2.py:L510,587,781`) */
#define OMEGA_LPM_DEFAULT_VALUE_ABS_BOUND 100000000LL

/* Canonical unbounded int64 nanosecond budget sentinel (A04/A06 CWD-001/002; maps 1:1 to Python None) */
#define OMEGA_LPM_BUDGET_UNBOUNDED        (-1LL)
#define OMEGA_LPM_DEFAULT_CPU_TOL_NS      200000LL
#define OMEGA_LPM_DEFAULT_WALL_TOL_NS     500000LL
#define OMEGA_LPM_DEFAULT_RLIMIT_AS_BYTES UINT64_C(402653184) /* 384 MiB */

/* Stack-fast lane capacity covering locked R2 (m=5..6) and near-term scaled (m<=64) */
#define OMEGA_LPM_MAX_FAST_LANES   64u
#define OMEGA_LPM_MAX_MACRO_INSTRS 32u
#define OMEGA_LPM_MAX_MODULI       8u
#define OMEGA_LPM_AST_INVALID_ID   UINT32_MAX

/* Capability / feature bitmask reported by `omega_lpm_abi_version` */
#define OMEGA_FEAT_WP01_INT128_ARITH        (UINT64_C(1) << 0)
#define OMEGA_FEAT_WP01_EUCLIDEAN_MOD       (UINT64_C(1) << 1)
#define OMEGA_FEAT_WP01_FP64_R2             (UINT64_C(1) << 2)
#define OMEGA_FEAT_WP02_AST_ARENA_16B       (UINT64_C(1) << 3)
#define OMEGA_FEAT_WP02_EXACT_PRETTY_CANON  (UINT64_C(1) << 4)
#define OMEGA_FEAT_METERING_V1_1_FIELDS     (UINT64_C(1) << 5)
#define OMEGA_FEAT_WP03_HASH_MITM           (UINT64_C(1) << 6) /* 0 in CPU-P01 (DEFERRED) */
#define OMEGA_FEAT_WP04_SEARCH_SYNTH        (UINT64_C(1) << 7) /* 0 in CPU-P01 (DEFERRED) */
#define OMEGA_FEAT_WP05_LIBRARY_LEARN       (UINT64_C(1) << 8) /* 0 in CPU-P01 (DEFERRED) */
#define OMEGA_FEAT_WP06_E2E_PARSE_ATQ       (UINT64_C(1) << 9) /* 0 in CPU-P01 (DEFERRED) */
#define OMEGA_FEAT_BIGINT_AST               (UINT64_C(1) << 10) /* 0: BLOCKED (A04 C23) */
#define OMEGA_FEAT_FAST_HASH_COMM_ORDER     (UINT64_C(1) << 11) /* 0: BLOCKED (A04 Sec 5.2) */

/* -------------------------------------------------------------------------
 * 1. Lifecycle State, ABI Error Codes & Structured Algorithmic Refusal Codes
 * ------------------------------------------------------------------------- */

typedef enum OmegaLpmLifecycleState {
    OMEGA_STATE_UNINITIALIZED  = 0,
    OMEGA_STATE_READY          = 1,
    OMEGA_STATE_ACTIVE_EPISODE = 2,
    OMEGA_STATE_ERROR          = 3,
    OMEGA_STATE_DESTROYED      = 4
} OmegaLpmLifecycleState;

/*
 * ABI / infrastructure status codes (`< 0` on API/system error, `0` on success).
 * Negative codes -1..-8 align 1-to-1 with A04 `ENGINE_SEMANTIC_CONTRACT.md` Sec 6.1.
 */
typedef enum OmegaLpmStatus {
    OMEGA_OK                              =  0,
    OMEGA_ERR_NULL_ARG                    = -1,
    OMEGA_ERR_INVALID_CONFIG              = -2,
    OMEGA_ERR_MEM_LIMIT                   = -3,
    OMEGA_ERR_IO                          = -4,
    OMEGA_ERR_CORRUPT_CKPT                = -5,
    OMEGA_ERR_OUTPUT_BUF_TOO_SMALL        = -6,
    OMEGA_ERR_INVALID_UTF8                = -7,
    OMEGA_ERR_INTERNAL_CONCURRENCY        = -8,
    /* Extended P01 lifecycle / domain / scope-boundary codes */
    OMEGA_ERR_INVALID_STATE               = -9,
    OMEGA_ERR_INVALID_ARG                 = -10,
    OMEGA_ERR_UNSUPPORTED_RANGE           = -11,
    OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED    = -100, /* WP03-WP06 explicitly deferred */
    OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS = -101  /* Blocked on undecided A04/R3 contract */
} OmegaLpmStatus;

/* Algorithm-level outcome & channel enums (aligned with A04 Sec 2.2 & Sec 6.2) */
typedef enum OmegaLpmOutcomeKind {
    OMEGA_OUTCOME_SOLVED  = 0,
    OMEGA_OUTCOME_ABSTAIN = 1
} OmegaLpmOutcomeKind;

typedef enum OmegaLpmChannelId {
    OMEGA_CH_NONE      = 0,
    OMEGA_CH_SPAN_PROG = 1,
    OMEGA_CH_OE_SYNTH  = 2,
    OMEGA_CH_ATQ_GRAPH = 3
} OmegaLpmChannelId;

typedef enum OmegaLpmRefusalCode {
    OMEGA_REFUSE_NONE                        = 0,
    /* Budget-termination class (budget_exceeded == 1, MUST count in overruns) */
    OMEGA_REFUSE_CPU_BUDGET_EXCEEDED         = 1,
    OMEGA_REFUSE_WALL_BUDGET_EXCEEDED        = 2,
    OMEGA_REFUSE_EVAL_BUDGET_EXCEEDED        = 3,
    OMEGA_REFUSE_WORKER_MEM_LIMIT            = 4,
    OMEGA_REFUSE_HARD_SUBPROCESS_KILLED      = 5,
    /* Identifiability / logic abstention class (budget_exceeded == 0) */
    OMEGA_REFUSE_NO_PARSE                    = 10,
    OMEGA_REFUSE_AMBIGUOUS_SEPARATOR         = 11,
    OMEGA_REFUSE_FEW_SAMPLES                 = 12,
    OMEGA_REFUSE_ARITY_MISMATCH              = 13,
    OMEGA_REFUSE_NO_MATCH                    = 14,
    OMEGA_REFUSE_LOW_MDL_GAIN                = 15,
    OMEGA_REFUSE_AMBIGUOUS_ASTS              = 16,
    OMEGA_REFUSE_ATQ_AMBIGUOUS_CONTRADICTION = 17,
    OMEGA_REFUSE_ATQ_CYCLE_DETECTED          = 18,
    OMEGA_REFUSE_NO_MDL_WINNER               = 19
} OmegaLpmRefusalCode;

/* A02 `omega_metering_r3_v1.1` mutually exclusive outcome / execution / basis enums */
typedef enum OmegaLpmMeterOutcomeClass {
    OMEGA_METER_OUTCOME_UNKNOWN               = 0,
    OMEGA_METER_OUTCOME_CORRECT               = 1,
    OMEGA_METER_OUTCOME_WRONG                 = 2,
    OMEGA_METER_OUTCOME_ABSTAIN_SOLVABLE      = 3,
    OMEGA_METER_OUTCOME_UNIDENTIFIABLE_ABSTAIN = 4,
    OMEGA_METER_OUTCOME_UNIDENTIFIABLE_WRONG  = 5,
    OMEGA_METER_OUTCOME_RUNTIME_EXCEPTION     = 6,
    OMEGA_METER_OUTCOME_TIMEOUT_KILLED        = 7,
    OMEGA_METER_OUTCOME_SIGNAL_KILLED         = 8,
    OMEGA_METER_OUTCOME_PROBE_COMPLETED       = 9
} OmegaLpmMeterOutcomeClass;

typedef enum OmegaLpmExecutionMode {
    OMEGA_EXEC_IN_PROCESS         = 0,
    OMEGA_EXEC_SUBPROCESS_ISOLATED = 1
} OmegaLpmExecutionMode;

typedef enum OmegaLpmTaskDomain {
    OMEGA_DOMAIN_SOLVABLE        = 0,
    OMEGA_DOMAIN_UNIDENTIFIABLE  = 1,
    OMEGA_DOMAIN_SYNTHETIC_PROBE = 2
} OmegaLpmTaskDomain;

/* A02 `omega_metering_r3_v1.1` live_control_basis (note A06 CWD-013 doc/code string drift on IN_PROCESS) */
typedef enum OmegaLpmLiveControlBasis {
    OMEGA_CONTROL_BASIS_COMBINED_CPU_NS           = 0, /* A02 v1.1 default */
    OMEGA_CONTROL_BASIS_CHILD_TREE_CPU_NS         = 1,
    OMEGA_CONTROL_BASIS_IN_PROCESS_EXTERNAL_CLOCK = 2  /* resource_meter_r3.py:L1302 */
} OmegaLpmLiveControlBasis;

/* Version handshake & human-readable diagnostics (IMPLEMENTED in CPU-P01) */
typedef struct OmegaLpmAbiVersionInfo {
    int32_t  major;
    int32_t  minor;
    int32_t  patch;
    uint32_t struct_size_meter_record;
    uint64_t feature_flags;
    const char *metering_contract_version; /* "omega_metering_r3_v1.1" */
    const char *workload_ir_ref;           /* "omega_h_workload_ir_lpm_r2_v6" */
} OmegaLpmAbiVersionInfo;

OmegaLpmStatus omega_lpm_abi_version(OmegaLpmAbiVersionInfo *out_info);
const char *omega_lpm_status_string(OmegaLpmStatus st);
const char *omega_lpm_refusal_string(OmegaLpmRefusalCode code);
const char *omega_lpm_lifecycle_string(OmegaLpmLifecycleState state);

/* -------------------------------------------------------------------------
 * 2. Configuration & Metering v1.1 Validity Bitmasks + Complete Resource Struct
 * ------------------------------------------------------------------------- */

typedef enum OmegaLpmMode {
    OMEGA_MODE_A_MITM_NOLIB         = 0,
    OMEGA_MODE_B_FIXEDLIB_MITM      = 1,
    OMEGA_MODE_C_GEN21_R1_VOI       = 2,
    OMEGA_MODE_D_BAYESMDL_STRAT_VOI = 3
} OmegaLpmMode;

/* Aligned with A04 Sec 2.1 + A02 v1.1 EpisodeBudgetSpec */
typedef struct OmegaLpmEngineConfig {
    uint32_t struct_size;             /* must equal sizeof(OmegaLpmEngineConfig) */
    OmegaLpmMode mode;
    uint64_t max_synth_evals;         /* > 0 (default 1800) */
    int64_t  value_abs_bound;         /* > 0 (default 100_000_000; 0 => BLOCKED BigInt) */
    uint32_t max_output_bytes;        /* >= 0 (default 64) */
    uint32_t atq_max_window;          /* > 0 (default 512) */
    uint32_t atq_max_edges;           /* > 0 (default 256) */
    uint64_t max_memory_bytes;        /* > 0 (default 384 MiB) */
    uint32_t ast_arena_capacity;      /* > 0 (default 65536 nodes) */
    uint32_t fixed_depth3_bin_cap;    /* A04 Mode E1: {8, 12, 16}; 0 => Mode E2 adaptive */
    bool     deterministic_logical_mode; /* 1 => A04 Mode E1, 0 => Mode E2 */
    bool     use_mitm;
    bool     use_gcd_mod;
    bool     online_feedback;
    /* A02 v1.1 + A04/A06 CWD-001/002/003 exact int64 ns budget fields (-1 == OMEGA_LPM_BUDGET_UNBOUNDED) */
    int64_t  default_max_cpu_ns;      /* > 0 or -1 (unbounded); 0 and <-1 rejected */
    int64_t  default_max_wall_ns;     /* > 0 or -1 (unbounded); 0 and <-1 rejected */
    int64_t  cpu_tolerance_ns;        /* default 200000 ns (0.20 ms) */
    int64_t  wall_tolerance_ns;       /* default 500000 ns (0.50 ms) */
    int64_t  watchdog_headroom_ns;    /* default 0 ns (must be >=0 and < bounded max_cpu_ns/max_wall_ns) */
    uint64_t rlimit_as_bytes;         /* default 402653184 (384 MiB); 0 disables RLIMIT_AS */
} OmegaLpmEngineConfig;

OmegaLpmStatus omega_lpm_default_config(OmegaLpmEngineConfig *out_cfg);
OmegaLpmStatus omega_lpm_validate_config(const OmegaLpmEngineConfig *cfg);

/*
 * Explicit validity_mask bits for `OmegaLpmMeterRecordV1_1` optional/mode-dependent fields.
 * Prevents dead/zero-filled fields (A04 Sec 1.2 & A06 IC01-B fail-closed rule #5).
 */
#define OMEGA_METER_VALID_BUDGET_CPU            (UINT64_C(1) << 0)
#define OMEGA_METER_VALID_BUDGET_WALL           (UINT64_C(1) << 1)
#define OMEGA_METER_VALID_TRIGGER_THRESHOLDS    (UINT64_C(1) << 2)
#define OMEGA_METER_VALID_CHILD_CPU_SPLIT       (UINT64_C(1) << 3) /* utime/stime/direct/descendants */
#define OMEGA_METER_VALID_CHILD_PRE_TASK_CPU    (UINT64_C(1) << 4)
#define OMEGA_METER_VALID_CHILD_SELF_CLOCK_CPU  (UINT64_C(1) << 5)
#define OMEGA_METER_VALID_WATCHDOG_LAST_CPU     (UINT64_C(1) << 6)
#define OMEGA_METER_VALID_SIGNAL_SENT_NUM       (UINT64_C(1) << 7)
#define OMEGA_METER_VALID_RLIMIT_AS             (UINT64_C(1) << 8)
#define OMEGA_METER_VALID_EXIT_CODE             (UINT64_C(1) << 9)
#define OMEGA_METER_VALID_TERM_SIGNAL           (UINT64_C(1) << 10)
#define OMEGA_METER_VALID_INTERNAL_SELF_REPORT  (UINT64_C(1) << 11)
#define OMEGA_METER_VALID_CGROUP_CPU_STAT       (UINT64_C(1) << 12) /* v1.1 C01 */
#define OMEGA_METER_VALID_CHILD_PRE_CGROUP_CPU  (UINT64_C(1) << 13) /* v1.1 C01 */
#define OMEGA_METER_VALID_TRIGGER_OBSERVED_NS   (UINT64_C(1) << 14) /* v1.1 C03 */
#define OMEGA_METER_VALID_SEED                  (UINT64_C(1) << 15)
#define OMEGA_METER_VALID_HW_PMU                (UINT64_C(1) << 16) /* 0 => UNMEASURED */
#define OMEGA_METER_VALID_PHYSICAL_ENERGY       (UINT64_C(1) << 17) /* 0 => UNMEASURED (G5 HOLD) */

/*
 * Complete C ABI mapping of A02 `MeteredEpisodeRecord` (`omega_metering_r3_v1.1`, commit 3af4d90).
 * Every optional Python field is guarded by `validity_mask`; integer ns is canonical, ms derived.
 */
typedef struct OmegaLpmMeterRecordV1_1 {
    uint32_t struct_size;             /* must equal sizeof(OmegaLpmMeterRecordV1_1) */
    uint32_t abi_minor_version;       /* 1 for v1.1 */
    uint64_t validity_mask;           /* OMEGA_METER_VALID_* bitmask */

    /* Identity & classification */
    int64_t                   seed;
    OmegaLpmExecutionMode     execution_mode;
    OmegaLpmTaskDomain        task_domain;
    OmegaLpmMeterOutcomeClass outcome_class;
    bool                      is_unidentifiable;

    /* Budgets & explicit trigger thresholds (ms; <0 if invalid bit clear) */
    double   budget_cpu_ms;
    double   budget_wall_ms;
    uint32_t budget_output_bytes;
    uint32_t _pad0;
    double   cpu_tolerance_ms;
    double   wall_tolerance_ms;
    double   trigger_threshold_cpu_ms;
    double   trigger_threshold_wall_ms;

    /* Orthogonal CPU accounting (exact int64 ns + derived double ms) */
    int64_t  measured_cpu_ns;
    double   measured_cpu_ms;
    int64_t  child_utime_ns;
    int64_t  child_stime_ns;
    int64_t  direct_child_cpu_ns;
    int64_t  descendants_cpu_ns;
    uint32_t reaped_process_count;
    bool     cpu_is_estimated;        /* MUST always be false per A02 v1.1 */
    uint8_t  _pad1[3];
    int64_t  child_pre_task_cpu_ns;
    int64_t  child_self_clock_cpu_ns;
    int64_t  parent_monitor_cpu_ns;
    double   parent_monitor_cpu_ms;
    int64_t  combined_cpu_ns;
    double   combined_cpu_ms;

    /* Orthogonal wall-clock & termination latency */
    int64_t  measured_wall_ns;
    double   measured_wall_ms;
    bool     signal_sent;
    uint8_t  _pad2[3];
    int32_t  signal_sent_num;
    int64_t  termination_latency_ns;
    double   termination_latency_ms;
    int64_t  last_observed_watchdog_cpu_ns;

    /* Orthogonal memory accounting (bytes) */
    uint64_t peak_rss_bytes;
    uint64_t vm_rss_before_bytes;
    uint64_t vm_rss_after_bytes;
    uint64_t vm_hwm_after_bytes;
    uint64_t rlimit_as_bytes;
    bool     rlimit_as_applied;
    uint8_t  _pad3[7];

    /* Orthogonal output-byte accounting */
    uint32_t output_bytes_len;
    uint32_t raw_output_bytes_len;
    bool     output_truncated;
    bool     output_byte_overrun;

    /* Exit status / signal / hard kill */
    bool     hard_killed;
    uint8_t  _pad4[1];
    int32_t  exit_code;
    int32_t  termination_signal;
    uint32_t _pad5;

    /* Two-tier overrun metrics (never masked; child + combined orthogonal) */
    bool     strict_cpu_overrun;
    bool     tolerance_cpu_overrun;
    bool     combined_strict_cpu_overrun;
    bool     combined_tolerance_cpu_overrun;
    bool     strict_wall_overrun;
    bool     tolerance_wall_overrun;
    uint8_t  _pad6[2];
    int64_t  cpu_overrun_ns;
    double   cpu_overrun_ms;
    int64_t  wall_overrun_ns;
    double   wall_overrun_ms;

    /* Internal solver self-report (reference only, never trusted over OS clock) */
    double   internal_reported_cpu_ms;
    double   internal_reported_wall_ms;

    /* A02 v1.1 auditable additive fields (IC01-C C01-C04) */
    int64_t                  combined_cpu_overrun_ns;
    double                   combined_cpu_overrun_ms;
    OmegaLpmLiveControlBasis live_control_basis;
    bool                     cgroup_v2_used;
    uint8_t                  _pad7[3];
    int64_t                  cgroup_cpu_stat_usage_ns;
    int64_t                  child_pre_cgroup_cpu_ns;
    uint32_t                 cgroup_procs_remaining_after_cleanup;
    uint32_t                 _pad8;
    int64_t                  trigger_observed_child_cpu_ns;
    int64_t                  trigger_observed_parent_cpu_ns;
    int64_t                  trigger_observed_combined_cpu_ns;
    int64_t                  trigger_observed_wall_ns;
} OmegaLpmMeterRecordV1_1;

OmegaLpmStatus omega_lpm_meter_record_init(OmegaLpmMeterRecordV1_1 *out_rec);

/* -------------------------------------------------------------------------
 * 3. WP01: Exact Integer Compute & Basic Data Structures (IMPLEMENTED IN P01)
 * ------------------------------------------------------------------------- */

typedef enum OmegaLpmPrimOp {
    OMEGA_OP_VAR   = 0,
    OMEGA_OP_CONST = 1,
    OMEGA_OP_PARAM = 2,
    OMEGA_OP_ADD   = 3, /* commutative */
    OMEGA_OP_MUL   = 4, /* commutative */
    OMEGA_OP_SUB   = 5,
    OMEGA_OP_MAX   = 6, /* commutative */
    OMEGA_OP_XOR   = 7, /* commutative; requires a>=0 && b>=0 */
    OMEGA_OP_MOD   = 8, /* Python Euclidean non-negative mod; requires divisor > 1 */
    OMEGA_OP_MACRO = 9  /* macro_id in node.val (execution deferred to WP05) */
} OmegaLpmPrimOp;

bool omega_lpm_op_is_commutative(OmegaLpmPrimOp op);
const char *omega_lpm_op_name(OmegaLpmPrimOp op);

/* Flat aligned signature vector (m <= 64 lanes) */
typedef struct OmegaLpmSig {
    uint32_t len;
    uint32_t _pad;
    uint64_t hash64; /* deterministic FNV-1a64 over active lanes (valid when hash_valid==1) */
    uint8_t  hash_valid;
    uint8_t  _pad2[7];
    int64_t  lanes[OMEGA_LPM_MAX_FAST_LANES];
} OmegaLpmSig;

OmegaLpmStatus omega_lpm_sig_init(
    OmegaLpmSig *out_sig,
    const int64_t *values,
    uint32_t len
);

bool omega_lpm_sig_equal(const OmegaLpmSig *a, const OmegaLpmSig *b);

/*
 * Exact scalar binary op using __int128 overflow protection + Python Euclidean mod +
 * xor non-negativity + |res| <= value_abs_bound.
 * Sets *out_valid = false on domain/overflow rejection while returning OMEGA_OK;
 * returns negative OmegaLpmStatus on null pointer / invalid op / invalid bound.
 */
OmegaLpmStatus omega_lpm_eval_scalar_binary(
    OmegaLpmPrimOp op,
    int64_t a,
    int64_t b,
    int64_t value_abs_bound,
    int64_t *out_res,
    bool *out_valid
);

/* Exact vector signature evaluation matching `CompositionalSynthesizerR2._eval_binary_on_sigs` */
OmegaLpmStatus omega_lpm_eval_binary_sig(
    OmegaLpmPrimOp op,
    const OmegaLpmSig *a,
    const OmegaLpmSig *b,
    int64_t value_abs_bound,
    OmegaLpmSig *out_sig,
    bool *out_valid,
    uint64_t *io_prim_ops
);

/* Exact Euclidean GCD (overflow-safe via uint64 / __int128) matching Python `math.gcd` */
uint64_t omega_lpm_gcd_u64(uint64_t a, uint64_t b);

/* Exact signature abs-difference GCD matching `omega_lpm_r2.py:L995-L1000` (early break at g==1) */
OmegaLpmStatus omega_lpm_sig_abs_diff_gcd(
    const OmegaLpmSig *sig,
    const OmegaLpmSig *target,
    uint64_t *out_gcd,
    uint64_t *io_prim_ops
);

/* Exact primality check matching `omega_lpm_r2.py:L942-L948` */
bool omega_lpm_is_prime(int64_t n);

/* Exact IEEE-754 FP64 determination R^2 matching `_r2_determination` (`omega_lpm_r2.py:L724-L736`) */
OmegaLpmStatus omega_lpm_r2_determination(
    const OmegaLpmSig *a,
    const OmegaLpmSig *b,
    double *out_r2
);

/* -------------------------------------------------------------------------
 * 4. WP02: 16-Byte AST Arena & Exact Canonicalization (IMPLEMENTED IN P01)
 * ------------------------------------------------------------------------- */

/* Compact 16-byte POD node (verified via static_assert in C/C++) */
typedef struct OmegaLpmAstNode {
    uint8_t  op;        /* OmegaLpmPrimOp */
    uint8_t  arity;     /* 0, 1, or 2 */
    uint16_t tree_size; /* O(1) cached KNode.size() */
    int32_t  val;       /* var/const/param/macro_id */
    uint32_t child0;    /* arena index or OMEGA_LPM_AST_INVALID_ID */
    uint32_t child1;    /* arena index or OMEGA_LPM_AST_INVALID_ID */
} OmegaLpmAstNode;

typedef struct OmegaLpmAstArena OmegaLpmAstArena;

/* Arena lifecycle (UNINITIALIZED -> READY -> ERROR / DESTROYED) */
OmegaLpmStatus omega_lpm_arena_create(uint32_t capacity_nodes, OmegaLpmAstArena **out_arena);
void           omega_lpm_arena_destroy(OmegaLpmAstArena *arena);
OmegaLpmStatus omega_lpm_arena_reset(OmegaLpmAstArena *arena);
OmegaLpmLifecycleState omega_lpm_arena_state(const OmegaLpmAstArena *arena);
uint32_t       omega_lpm_arena_count(const OmegaLpmAstArena *arena);
uint32_t       omega_lpm_arena_capacity(const OmegaLpmAstArena *arena);
uint64_t       omega_lpm_arena_allocated_bytes(const OmegaLpmAstArena *arena);
uint64_t       omega_lpm_arena_peak_bytes(const OmegaLpmAstArena *arena);

/* Node constructors */
OmegaLpmStatus omega_lpm_ast_make_leaf(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op, /* OMEGA_OP_VAR, OMEGA_OP_CONST, or OMEGA_OP_PARAM */
    int32_t val,
    uint32_t *out_node_id
);

OmegaLpmStatus omega_lpm_ast_make_unary(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    int32_t val,
    uint32_t child0,
    uint32_t *out_node_id
);

OmegaLpmStatus omega_lpm_ast_make_binary(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    int32_t val,
    uint32_t child0,
    uint32_t child1,
    uint32_t *out_node_id
);

/* Node inspection & O(1) cached size / op_count */
OmegaLpmStatus omega_lpm_ast_get_node(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    OmegaLpmAstNode *out_node
);
OmegaLpmStatus omega_lpm_ast_size(const OmegaLpmAstArena *arena, uint32_t node_id, uint32_t *out_size);
OmegaLpmStatus omega_lpm_ast_op_count(const OmegaLpmAstArena *arena, uint32_t node_id, uint32_t *out_op_count);
bool           omega_lpm_ast_struct_equal(const OmegaLpmAstArena *arena, uint32_t a_id, uint32_t b_id);

/* Exact KNode.pretty() emission matching `omega_lpm_r2.py:L310-L317` */
OmegaLpmStatus omega_lpm_ast_pretty(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    char *out_buf,
    size_t out_cap,
    size_t *out_len
);

/* Bitmask collectors (`var/param id in [0..63]`; returns OMEGA_ERR_UNSUPPORTED_RANGE if id>=64) */
OmegaLpmStatus omega_lpm_ast_collect_vars_mask(const OmegaLpmAstArena *arena, uint32_t node_id, uint64_t *out_mask);
OmegaLpmStatus omega_lpm_ast_collect_params_mask(const OmegaLpmAstArena *arena, uint32_t node_id, uint64_t *out_mask);
OmegaLpmStatus omega_lpm_ast_collect_ops_mask(const OmegaLpmAstArena *arena, uint32_t node_id, uint32_t *out_mask);

/*
 * Exact recursive commutative canonicalization matching `omega_lpm_r2.py:L362-L369`
 * (lexicographic `.pretty()` ordering on commutative binary ops).
 * TODO(A04-Sec5.2): Fast non-string structural hash ordering in hot bank search remains
 * BLOCKED pending final non-draft A04 contract sign-off and WP03/WP04 implementation.
 */
OmegaLpmStatus omega_lpm_ast_canonicalize_comm(
    OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint32_t *out_canon_id
);

/* Exact alpha parameter canonicalization matching `omega_lpm_r2.py:L372-L385` */
OmegaLpmStatus omega_lpm_ast_alpha_canonicalize_params(
    OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint32_t *out_norm_id,
    uint32_t *out_arity
);

/*
 * Elementary single-point AST evaluation matching `omega_lpm_r2.py:L452-L512`
 * for var/const/param/add/sub/mul/max/xor/mod nodes.
 * Returns OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED if node contains OMEGA_OP_MACRO (WP05 deferred).
 */
OmegaLpmStatus omega_lpm_eval_ast_single(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    const int64_t *inputs,
    uint32_t n_inputs,
    const int64_t *param_env,
    uint32_t n_params,
    int64_t value_abs_bound,
    int64_t *out_val,
    bool *out_valid,
    uint64_t *io_prim_ops
);

/* -------------------------------------------------------------------------
 * 5. WP03-WP06: DEFERRED INTERFACES (Declarations & Stubs ONLY — NOT IMPLEMENTED IN P01)
 * ------------------------------------------------------------------------- */

/* Opaque handles for deferred modules */
typedef struct OmegaLpmBankTable OmegaLpmBankTable; /* WP03 */
typedef struct OmegaLpmEngine    OmegaLpmEngine;    /* WP04-WP06 */

/* Synth stats with explicit validity_mask (zero dead fields per A04 Sec 1.2 & A06 CWD-005) */
#define OMEGA_STATS_VALID_COUNTERS     (UINT64_C(1) << 0)
#define OMEGA_STATS_VALID_DELTA_R2_BIN (UINT64_C(1) << 1)
#define OMEGA_STATS_VALID_SUB_TIMING_NS (UINT64_C(1) << 2)
#define OMEGA_STATS_VALID_E2E_TIMING_NS (UINT64_C(1) << 3)
#define OMEGA_STATS_VALID_ARENA_BYTES   (UINT64_C(1) << 4)

typedef struct OmegaLpmSynthStatsV1 {
    uint32_t struct_size;
    uint32_t _pad;
    uint64_t validity_mask;
    uint64_t evals;
    uint64_t prim_ops;
    uint64_t mitm_lookups;
    uint64_t canon_pruned;
    uint32_t bank_size;
    uint32_t elem_bank_size;
    uint32_t macros_invoked;
    uint32_t stage_solved;
    bool     budget_exceeded;
    uint8_t  _pad2[7];
    double   delta_r2_bin;
    int64_t  e2e_cpu_ns;
    int64_t  e2e_wall_ns;
    int64_t  decision_cpu_ns;
    int64_t  search_cpu_ns;
    uint64_t arena_allocated_bytes;
    uint64_t arena_peak_bytes;
} OmegaLpmSynthStatsV1;

typedef struct OmegaLpmEpisodeResultV1 {
    uint32_t             struct_size;
    uint32_t             trip_stage_id;
    OmegaLpmOutcomeKind  outcome;
    OmegaLpmChannelId    channel;
    OmegaLpmRefusalCode  refusal_code;
    uint32_t             winning_ast_size;
    double               mdl_gain_bits;
    double               confidence;
    bool                 eos_reached;
    bool                 output_truncated;
    bool                 budget_exceeded;
    uint8_t              _pad[5];
} OmegaLpmEpisodeResultV1;

/* WP03 DEFERRED stubs (return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED in CPU-P01) */
OmegaLpmStatus omega_lpm_bank_create_deferred(
    uint32_t capacity_pow2,
    uint32_t lane_len,
    OmegaLpmBankTable **out_tbl
);
void omega_lpm_bank_destroy_deferred(OmegaLpmBankTable *tbl);

/* WP04-WP06 DEFERRED engine lifecycle stubs (return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED in CPU-P01) */
OmegaLpmStatus omega_lpm_engine_create_deferred(
    const OmegaLpmEngineConfig *cfg,
    OmegaLpmEngine **out_engine
);
void omega_lpm_engine_destroy_deferred(OmegaLpmEngine *engine);
OmegaLpmStatus omega_lpm_engine_solve_episode_deferred(
    OmegaLpmEngine *engine,
    const uint8_t *prompt_utf8,
    size_t prompt_len,
    uint8_t *out_buf,
    size_t out_cap,
    size_t *out_len,
    OmegaLpmEpisodeResultV1 *out_res,
    OmegaLpmSynthStatsV1 *out_stats
);

#ifdef __cplusplus
}
#endif

#endif /* OMEGA_LPM_R2_CPU_ABI_V1_H */
