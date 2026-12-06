/* PROJECT OMEGA - G4-R3-A02-01 (Work Package R3-B / B02)
 * Native Bounded Compute Protocol Header (shared identically by N0 and N1).
 *
 * Strictly separates:
 * - A-class constrained programs (OMEGA_TASK_LCG_V1) with verifiable state transitions,
 *   actual operation-count enforcement, and fixed 64-byte serializable checkpoints.
 * - B-class non-cooperative / adversarial tasks (OMEGA_TASK_NONCOOP_SPIN, OMEGA_TASK_FORK_ESCAPE)
 *   isolated solely by OS delegated cgroup v2 (`cpu.stat` + `cgroup.kill`, watchdog_headroom_ms = 0.0).
 */

#ifndef OMEGA_NATIVE_PROTO_H
#define OMEGA_NATIVE_PROTO_H

#include <stddef.h>
#include <stdint.h>

#define OMEGA_PROTO_MAGIC       0x4F4D4733U /* "OMG3" */
#define OMEGA_CKPT_MAGIC        0x4B474D4FU /* "OMGK" */
#define OMEGA_CKPT_SCHEMA_VER   1U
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
#define OMEGA_STAT_FORCE_PAUSED       3U /* Deterministic functional tests ONLY; never used in formal timed runs */
#define OMEGA_STAT_REJECTED_IN_WORKER 4U
#define OMEGA_STAT_RUNTIME_ERROR      5U

/* Pre-registered hard system bounds */
#define OMEGA_MAX_OUTPUT_BYTES        64U
#define OMEGA_CKPT_MAX_BYTES          64U
#define OMEGA_RLIMIT_AS_MB            384U
#define OMEGA_MIN_CHECK_STRIDE        256ULL
#define OMEGA_MAX_CHECK_STRIDE        1048576ULL
#define OMEGA_HARD_MAX_OPS_PER_SLICE  20000000ULL
#define OMEGA_HARD_MAX_TOTAL_ITERS    200000000ULL

/* Dirty worker audit flags */
#define OMEGA_DIRTY_NONE              0U
#define OMEGA_DIRTY_SPAWNED_CHILDREN  (1U << 0)
#define OMEGA_DIRTY_FD_LEAK           (1U << 1)
#define OMEGA_DIRTY_RUNTIME_ERROR     (1U << 2)
#define OMEGA_DIRTY_B_CLASS_TASK      (1U << 3)

/* Fixed 64-byte serializable, cross-process resumable checkpoint (separate from 64 B output channel) */
typedef struct {
    uint32_t magic;                      /* OMEGA_CKPT_MAGIC */
    uint16_t schema_version;             /* OMEGA_CKPT_SCHEMA_VER */
    uint16_t task_kind;                  /* OMEGA_TASK_LCG_V1 */
    uint32_t algo_version;               /* OMEGA_LCG_ALGO_VER */
    uint32_t seed;                       /* Immutable input seed */
    uint64_t total_iters;                /* Immutable total target iterations */
    uint64_t completed_iters;            /* Compute position & cumulative effective work */
    uint32_t state_x;                    /* Complete necessary LCG compute state */
    uint32_t slice_index;                /* 1-based slice counter */
    uint64_t cumulative_worker_cpu_ns;   /* Worker self CPU accumulated across slices */
    uint64_t reserved_zero;              /* Must be 0 */
    uint64_t fnv1a_checksum;             /* 64-bit FNV-1a over preceding 56 bytes */
} OmegaCheckpointV1;

_Static_assert(sizeof(OmegaCheckpointV1) == OMEGA_CKPT_MAX_BYTES, "OmegaCheckpointV1 must be exactly 64 bytes");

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
    uint32_t mode;                  /* OMEGA_MODE_N0_PLAIN or OMEGA_MODE_N1_BOUNDED */
    uint32_t task_kind;             /* OMEGA_TASK_* */
    uint32_t seed;
    uint64_t total_iters;
    uint64_t max_ops_per_slice;     /* Enforced actual operation cap (N1) */
    uint64_t declared_ops_per_slice;/* Caller-declared op bound (validated against cap) */
    uint64_t check_stride;          /* Check interval in operations (N1) */
    uint64_t coop_stop_cpu_ns;      /* Internal cooperative CPU stop threshold (N1 only; 0 = disabled) */
    uint64_t coop_stop_wall_ns;     /* Internal cooperative wall stop threshold (N1 only; 0 = disabled) */
    uint64_t force_pause_after_ops; /* Deterministic test hook ONLY; strictly 0 in formal runs */
    uint32_t has_checkpoint;
    uint32_t reserved_pad;
    OmegaCheckpointV1 checkpoint;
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
    uint32_t pause_trigger_kind;    /* 0=none, 1=cpu_reserve, 2=wall_reserve, 3=op_limit, 4=force_pause */
    uint64_t rss_after_bytes;
    OmegaCheckpointV1 checkpoint;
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

static inline uint64_t omega_ckpt_compute_checksum(const OmegaCheckpointV1 *ck) {
    return omega_fnv1a64((const uint8_t *)ck, offsetof(OmegaCheckpointV1, fnv1a_checksum));
}

/* Returns 0 if valid, or negative error code if corrupt/invalid. */
static inline int omega_ckpt_validate(
    const OmegaCheckpointV1 *ck,
    uint32_t expected_task_kind,
    uint32_t expected_seed,
    uint64_t expected_total_iters
) {
    if (ck->magic != OMEGA_CKPT_MAGIC) return -1;
    if (ck->schema_version != OMEGA_CKPT_SCHEMA_VER) return -2;
    if (ck->task_kind != expected_task_kind || ck->task_kind != OMEGA_TASK_LCG_V1) return -3;
    if (ck->algo_version != OMEGA_LCG_ALGO_VER) return -4;
    if (ck->reserved_zero != 0ULL) return -5;
    if (omega_ckpt_compute_checksum(ck) != ck->fnv1a_checksum) return -6;
    if (ck->seed != expected_seed) return -7;
    if (ck->total_iters != expected_total_iters) return -8;
    if (ck->total_iters == 0ULL || ck->total_iters > OMEGA_HARD_MAX_TOTAL_ITERS) return -9;
    if (ck->completed_iters == 0ULL || ck->completed_iters >= ck->total_iters) return -10;
    if (ck->slice_index == 0U) return -11;
    return 0;
}

#endif /* OMEGA_NATIVE_PROTO_H */
