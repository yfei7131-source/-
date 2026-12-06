/* PROJECT OMEGA - G4-R3-A02-02 V1.0 FINAL (T01 / T02 / T03)
 * Native Bounded Compute Protocol Header V2 (`omega_native_proto_v2.h`).
 *
 * Incremental upgrades over read-only R3 (`g4_r3_a02_01/src/omega_native_proto.h`):
 * 1. Explicit versioned 64-byte checkpoint (`OmegaCheckpointV2`, schema_version = 2; legacy v1 rejected).
 * 2. Separates 5 verification layers (T01 / R3-AUD-01):
 *    - Wire data integrity (`fnv1a_checksum` - NOT authentication).
 *    - Mathematical state validity (`omega_lcg_fast_forward(seed, completed_iters) == state_x`
 *      via O(log n) mod-2^32 affine exponentiation; used ONLY for validation/oracle, NEVER compute).
 *    - Runtime provenance authentication (`provenance_tag` keyed with per-session random 128-bit secret
 *      + controller-side `CheckpointProvenanceRegistry` with single-use anti-replay tracking).
 *    - Enforced actual operation execution & bounded `slice_index` (`1..OMEGA_MAX_ALLOWED_SLICES`).
 *    - Untrusted external `reported_cum_cpu_ns` audited against registry & overflow bounds.
 */

#ifndef OMEGA_NATIVE_PROTO_V2_H
#define OMEGA_NATIVE_PROTO_V2_H

#include <stddef.h>
#include <stdint.h>

#define OMEGA_PROTO_MAGIC       0x4F4D4734U /* "OMG4" (V2 protocol) */
#define OMEGA_CKPT_MAGIC        0x4B474D4FU /* "OMGK" */
#define OMEGA_CKPT_SCHEMA_V1    1U          /* Legacy R3 v1: explicitly rejected in V2 */
#define OMEGA_CKPT_SCHEMA_V2    2U          /* V2 authenticated + math-verified checkpoint */
#define OMEGA_LCG_ALGO_VER      1U

/* Execution modes */
#define OMEGA_MODE_N0_PLAIN     0U
#define OMEGA_MODE_N1_BOUNDED   1U

/* Task classes */
#define OMEGA_TASK_LCG_V1       1U    /* A-class validated constrained compute */
#define OMEGA_TASK_NONCOOP_SPIN 101U  /* B-class uncooperative infinite spin */
#define OMEGA_TASK_FORK_ESCAPE  102U  /* B-class double-fork setsid escape */

/* IPC message types */
#define OMEGA_MSG_READY         1U
#define OMEGA_MSG_EXEC_REQ      2U
#define OMEGA_MSG_EXEC_RESP     3U
#define OMEGA_MSG_SHUTDOWN_REQ  4U
#define OMEGA_MSG_SHUTDOWN_ACK  5U

/* Worker response status codes */
#define OMEGA_STAT_COMPLETED          0U
#define OMEGA_STAT_COOP_BUDGET_PAUSED 1U
#define OMEGA_STAT_OP_LIMIT_PAUSED    2U
#define OMEGA_STAT_FORCE_PAUSED       3U /* Deterministic non-formal tests ONLY; rejected in formal mode */
#define OMEGA_STAT_REJECTED_IN_WORKER 4U
#define OMEGA_STAT_RUNTIME_ERROR      5U

/* Pre-registered hard system bounds (inherited from R3 + strict overflow ceilings) */
#define OMEGA_MAX_OUTPUT_BYTES        64U
#define OMEGA_CKPT_MAX_BYTES          64U
#define OMEGA_RLIMIT_AS_MB            384U
#define OMEGA_MIN_CHECK_STRIDE        256ULL
#define OMEGA_MAX_CHECK_STRIDE        1048576ULL
#define OMEGA_HARD_MAX_OPS_PER_SLICE  20000000ULL
#define OMEGA_HARD_MAX_TOTAL_ITERS    200000000ULL
#define OMEGA_MAX_BUDGET_NS           10000000000000000ULL /* 10^7 s: zero int64/uint64 add overflow */
#define OMEGA_MAX_PLAUSIBLE_CPU_NS    1000000000000000ULL  /* 10^6 s: catches forged/overflow cum CPU */
#define OMEGA_MAX_ALLOWED_SLICES      64U                  /* Upper bound on valid checkpoint slice_index */

/* LCG reference constants (exact A03 specification) */
#define OMEGA_LCG_INIT_MULT           2654435761ULL
#define OMEGA_LCG_A                   1664525U
#define OMEGA_LCG_C                   1013904223U

/* Dirty worker audit flags */
#define OMEGA_DIRTY_NONE              0U
#define OMEGA_DIRTY_SPAWNED_CHILDREN  (1U << 0)
#define OMEGA_DIRTY_FD_LEAK           (1U << 1)
#define OMEGA_DIRTY_RUNTIME_ERROR     (1U << 2)
#define OMEGA_DIRTY_B_CLASS_TASK      (1U << 3)

/* Checkpoint validation error codes */
#define OMEGA_CKPT_OK                      0
#define OMEGA_CKPT_ERR_MAGIC              -1
#define OMEGA_CKPT_ERR_LEGACY_V1          -2
#define OMEGA_CKPT_ERR_SCHEMA_VER         -3
#define OMEGA_CKPT_ERR_TASK_OR_ALGO       -4
#define OMEGA_CKPT_ERR_CHECKSUM           -5
#define OMEGA_CKPT_ERR_SEED_MISMATCH      -6
#define OMEGA_CKPT_ERR_TOTAL_ITERS        -7
#define OMEGA_CKPT_ERR_COMPLETED_RANGE    -8
#define OMEGA_CKPT_ERR_SLICE_INDEX        -9
#define OMEGA_CKPT_ERR_CUM_CPU_OVERFLOW   -10
#define OMEGA_CKPT_ERR_MATH_STATE         -11
#define OMEGA_CKPT_ERR_UNTRUSTED_PROV     -12
#define OMEGA_CKPT_ERR_FORGED_CUM_CPU     -13
#define OMEGA_CKPT_ERR_DUPLICATE_REPLAY   -14

/* Fixed 64-byte versioned checkpoint (same 64 B channel size as R3, schema_version = 2) */
typedef struct {
    uint32_t magic;                  /* OMEGA_CKPT_MAGIC */
    uint16_t schema_version;         /* OMEGA_CKPT_SCHEMA_V2 (2) */
    uint16_t task_kind;              /* OMEGA_TASK_LCG_V1 (1) */
    uint32_t algo_version;           /* OMEGA_LCG_ALGO_VER (1) */
    uint32_t seed;                   /* Immutable input seed */
    uint64_t total_iters;            /* Immutable total target iterations */
    uint64_t completed_iters;        /* Compute position (must satisfy state_x == LCG(seed, completed_iters)) */
    uint32_t state_x;                /* Complete necessary LCG compute state */
    uint32_t slice_index;            /* 1-based slice counter (1 <= slice_index < OMEGA_MAX_ALLOWED_SLICES) */
    uint64_t reported_cum_cpu_ns;    /* Advisory self-reported CPU; NEVER trusted without registry match */
    uint64_t provenance_tag;         /* Session-keyed MAC issued ONLY by controller on real worker pause */
    uint64_t fnv1a_checksum;         /* 64-bit FNV-1a wire integrity check over preceding 56 bytes */
} OmegaCheckpointV2;

_Static_assert(sizeof(OmegaCheckpointV2) == OMEGA_CKPT_MAX_BYTES, "OmegaCheckpointV2 must be exactly 64 bytes");

typedef struct {
    uint32_t msg_type;
    uint32_t payload_len;
} OmegaFrameHdr;

typedef struct {
    int32_t  pid;
    uint32_t rlimit_as_applied;
    uint64_t pre_cg_cpu_ns;
    uint64_t rlimit_as_bytes;
    uint64_t baseline_rss_bytes;
} OmegaReadyMsg;

typedef struct {
    uint32_t magic;
    uint32_t mode;
    uint32_t task_kind;
    uint32_t seed;
    uint64_t total_iters;
    uint64_t max_ops_per_slice;
    uint64_t declared_ops_per_slice;
    uint64_t check_stride;
    uint64_t coop_stop_cpu_ns;
    uint64_t coop_stop_wall_ns;
    uint64_t force_pause_after_ops;
    uint32_t has_checkpoint;
    uint32_t reserved_pad;
    OmegaCheckpointV2 checkpoint;
} OmegaExecReq;

typedef struct {
    uint32_t status;
    uint32_t output_len;
    char     output[OMEGA_MAX_OUTPUT_BYTES];
    uint32_t has_checkpoint;
    uint32_t dirty_flags;
    uint64_t ops_executed_this_slice;
    uint64_t worker_self_cpu_ns;
    uint64_t worker_wall_ns;
    uint64_t worker_ckpt_ser_cpu_ns;
    uint64_t worker_children_rusage_delta_ns;
    uint32_t reaped_in_worker;
    uint32_t pause_trigger_kind;
    uint64_t rss_after_bytes;
    OmegaCheckpointV2 checkpoint;
} OmegaExecResp;

typedef struct {
    int32_t  pid;
    uint32_t reserved;
    uint64_t worker_total_self_cpu_ns;
    uint64_t worker_total_rusage_children_ns;
} OmegaShutdownAck;

static inline uint64_t omega_fnv1a64(const uint8_t *data, size_t len) {
    uint64_t h = 14695981039346656037ULL;
    for (size_t i = 0; i < len; ++i) {
        h ^= (uint64_t)data[i];
        h *= 1099511628211ULL;
    }
    return h;
}

static inline uint64_t omega_ckpt_v2_checksum(const OmegaCheckpointV2 *ck) {
    return omega_fnv1a64((const uint8_t *)ck, offsetof(OmegaCheckpointV2, fnv1a_checksum));
}

/* Session-keyed provenance tag (2-pass keyed FNV/mix with 128-bit secret session key from OS CSPRNG).
 * Scoped strictly to single-host controller session trust boundary (not a distributed PKI). */
static inline uint64_t omega_ckpt_compute_provenance_tag(
    const uint64_t session_key[2],
    const OmegaCheckpointV2 *ck
) {
    uint64_t h = 14695981039346656037ULL ^ session_key[0];
    const uint8_t *k0 = (const uint8_t *)&session_key[0];
    for (size_t i = 0; i < 8; ++i) { h ^= k0[i]; h *= 1099511628211ULL; }
    const uint8_t *body = (const uint8_t *)ck;
    /* Hash all immutable header + state + reported_cum_cpu fields (bytes 0..47) */
    for (size_t i = 0; i < offsetof(OmegaCheckpointV2, provenance_tag); ++i) {
        h ^= body[i];
        h *= 1099511628211ULL;
    }
    const uint8_t *k1 = (const uint8_t *)&session_key[1];
    for (size_t i = 0; i < 8; ++i) { h ^= k1[i]; h *= 1099511628211ULL; }
    /* Finalizer avalanche (SplitMix64) */
    h ^= h >> 30;
    h *= 0xBF58476D1CE4E5B9ULL;
    h ^= h >> 27;
    h *= 0x94D049BB133111EBULL;
    h ^= h >> 31;
    return h ? h : 1ULL; /* Non-zero sentinel */
}

/* Independent mathematical verifier: exact O(log n) affine exponentiation mod 2^32.
 * Computes LCG(seed, steps) where x_0 = (seed * 2654435761) mod 2^32 and
 * x_{k+1} = (1664525 * x_k + 1013904223) mod 2^32.
 * STRICT GOVERNANCE RULE: Used ONLY for checkpoint validation & correctness oracle,
 * NEVER to replace iterative LCG computation in omega_lcg_run_chunk()! */
static inline uint32_t omega_lcg_fast_forward_verify(uint32_t seed, uint64_t steps) {
    uint32_t x0 = (uint32_t)((uint64_t)seed * OMEGA_LCG_INIT_MULT);
    uint32_t cur_a = OMEGA_LCG_A;
    uint32_t cur_c = OMEGA_LCG_C;
    uint32_t acc_a = 1U;
    uint32_t acc_c = 0U;
    uint64_t n = steps;
    while (n > 0ULL) {
        if (n & 1ULL) {
            /* Compose (acc_a, acc_c) followed by (cur_a, cur_c): cur_a*(acc_a*x + acc_c) + cur_c */
            acc_a = (uint32_t)(cur_a * acc_a);
            acc_c = (uint32_t)(cur_a * acc_c + cur_c);
        }
        /* Square (cur_a, cur_c): cur_a*(cur_a*x + cur_c) + cur_c */
        cur_c = (uint32_t)(cur_a * cur_c + cur_c);
        cur_a = (uint32_t)(cur_a * cur_a);
        n >>= 1;
    }
    return (uint32_t)(acc_a * x0 + acc_c);
}

/* Structural + wire integrity + domain + mathematical state validation (layers 1 & 2).
 * Does NOT verify runtime provenance or replay (layer 3 is checked by controller registry!). */
static inline int omega_ckpt_validate_structure_and_math(
    const OmegaCheckpointV2 *ck,
    uint32_t expected_task_kind,
    uint32_t expected_seed,
    uint64_t expected_total_iters
) {
    if (ck->magic != OMEGA_CKPT_MAGIC) return OMEGA_CKPT_ERR_MAGIC;
    if (ck->schema_version == OMEGA_CKPT_SCHEMA_V1) return OMEGA_CKPT_ERR_LEGACY_V1;
    if (ck->schema_version != OMEGA_CKPT_SCHEMA_V2) return OMEGA_CKPT_ERR_SCHEMA_VER;
    if (ck->task_kind != expected_task_kind || ck->task_kind != OMEGA_TASK_LCG_V1) {
        return OMEGA_CKPT_ERR_TASK_OR_ALGO;
    }
    if (ck->algo_version != OMEGA_LCG_ALGO_VER) return OMEGA_CKPT_ERR_TASK_OR_ALGO;
    if (omega_ckpt_v2_checksum(ck) != ck->fnv1a_checksum) return OMEGA_CKPT_ERR_CHECKSUM;
    if (ck->seed != expected_seed) return OMEGA_CKPT_ERR_SEED_MISMATCH;
    if (ck->total_iters != expected_total_iters ||
        ck->total_iters == 0ULL ||
        ck->total_iters > OMEGA_HARD_MAX_TOTAL_ITERS) {
        return OMEGA_CKPT_ERR_TOTAL_ITERS;
    }
    if (ck->completed_iters == 0ULL || ck->completed_iters >= ck->total_iters) {
        return OMEGA_CKPT_ERR_COMPLETED_RANGE;
    }
    if (ck->slice_index == 0U || ck->slice_index >= OMEGA_MAX_ALLOWED_SLICES) {
        return OMEGA_CKPT_ERR_SLICE_INDEX;
    }
    if (ck->reported_cum_cpu_ns > OMEGA_MAX_PLAUSIBLE_CPU_NS) {
        return OMEGA_CKPT_ERR_CUM_CPU_OVERFLOW;
    }
    /* Independent mathematical verification: state_x MUST equal LCG(seed, completed_iters) */
    uint32_t expected_x = omega_lcg_fast_forward_verify(ck->seed, ck->completed_iters);
    if (ck->state_x != expected_x) {
        return OMEGA_CKPT_ERR_MATH_STATE;
    }
    return OMEGA_CKPT_OK;
}

#endif /* OMEGA_NATIVE_PROTO_V2_H */
