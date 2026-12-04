/*
 * PROJECT OMEGA-H / H00-LPM-R2-PRE02 (A05)
 * Minimal Compiled CPU Baseline ABI & Data-Structure Skeleton (v0)
 *
 * GOVERNANCE & SCOPE NOTICE:
 * - Pure interface declaration & engineering skeleton only (T03).
 * - NO compiled performance experiments executed in PRE02 (A03 holds exclusive perf lock).
 * - Does NOT modify official `rounds/gen21-r2/src/omega_lpm_r2.py`.
 * - Semantic & correctness contract owned by A04; workload & resource cost owned by A05;
 *   external metering contract aligned with A02 (`3af4d90`, `omega_metering_r3_v1.0`,
 *   pending A03 independent acceptance).
 * - G5 HOLD, H01 HOLD remain unchanged.
 */

#ifndef OMEGA_LPM_R2_CPU_ABI_V0_H
#define OMEGA_LPM_R2_CPU_ABI_V0_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OMEGA_LPM_R2_ABI_VERSION_MAJOR 0u
#define OMEGA_LPM_R2_ABI_VERSION_MINOR 1u

/* Exact R2 arithmetic overflow bound (`abs(v) > 100_000_000` => invalid) */
#define OMEGA_LPM_SIG_ABS_BOUND 100000000LL

/* Stack-fast lane capacity covering locked R2 (m=5..6) and near-term scaled (m<=64) */
#define OMEGA_LPM_MAX_FAST_LANES 64u
#define OMEGA_LPM_MAX_MACRO_INSTRS 32u
#define OMEGA_LPM_MAX_MODULI 8u

/* -------------------------------------------------------------------------
 * WP01: Data Structures & Exact 64-Bit Integer Compute Representation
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
    OMEGA_OP_MOD   = 8, /* requires divisor > 1 */
    OMEGA_OP_MACRO = 9  /* macro_id stored in node.val */
} OmegaLpmPrimOp;

typedef enum OmegaLpmMode {
    OMEGA_MODE_A_MITM_NOLIB            = 0,
    OMEGA_MODE_B_FIXEDLIB_MITM         = 1,
    OMEGA_MODE_C_GEN21_R1_VOI          = 2,
    OMEGA_MODE_D_BAYESMDL_STRAT_VOI    = 3
} OmegaLpmMode;

/* Aligned flat signature vector eliminating Python 5.33x tuple/PyLong bloat */
typedef struct OmegaLpmSig {
    uint32_t len;                           /* active sample lanes m (locked R2: 5..6) */
    uint32_t _pad;
    uint64_t hash64;                        /* precomputed 64-bit canonical signature hash */
    int64_t  lanes[OMEGA_LPM_MAX_FAST_LANES];
} OmegaLpmSig;

/* Exact binary signature evaluation matching `CompositionalSynthesizerR2._eval_binary_on_sigs` */
bool omega_lpm_eval_binary_sig(
    OmegaLpmPrimOp op,
    const OmegaLpmSig *a,
    const OmegaLpmSig *b,
    OmegaLpmSig *out
);

/* Exact FP64 determination R^2 matching `_r2_determination` (abs_err <= 1e-12 vs Python) */
double omega_lpm_r2_determination(
    const OmegaLpmSig *a,
    const OmegaLpmSig *b
);

/* -------------------------------------------------------------------------
 * WP02: Compact AST Arena & Deferred Canonicalization (Eliminates 8.12x Bloat)
 * ------------------------------------------------------------------------- */

/* Compact 16-byte AST node (vs 910B for 7-node Python KNode tree) */
typedef struct OmegaLpmAstNode {
    uint8_t  op;           /* OmegaLpmPrimOp */
    uint8_t  arity;        /* 0, 1, or 2 */
    uint16_t tree_size;    /* O(1) cached KNode.size(), eliminates recursive sort key walks */
    int32_t  val;          /* var index / const int / param index / macro_id */
    uint32_t child0;       /* arena index (UINT32_MAX if unused) */
    uint32_t child1;       /* arena index (UINT32_MAX if unused) */
} OmegaLpmAstNode;

typedef struct OmegaLpmAstArena {
    OmegaLpmAstNode *nodes;
    uint64_t        *canon_hashes; /* parallel structural hash array for O(1) comm ordering */
    uint32_t         capacity;
    uint32_t         count;
} OmegaLpmAstArena;

/*
 * Materialize and canonicalize a node ONLY AFTER signature dedup confirms insertion/improvement.
 * Must preserve exact A04-verified commutative tie-break semantics vs Python `canonicalize_comm`.
 */
uint32_t omega_lpm_ast_materialize_canonical(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    uint32_t child0,
    uint32_t child1,
    int32_t val
);

/* -------------------------------------------------------------------------
 * WP03: Flat Open-Addressing OE Bank, Elem Bank & Modular MITM Tables
 * ------------------------------------------------------------------------- */

typedef struct OmegaLpmBankSlot {
    uint64_t hash64;
    uint32_t epoch;        /* O(1) per-episode table reset without memset of whole payload */
    uint32_t ast_id;       /* index into OmegaLpmAstArena */
    double   cost_bits;    /* FP64 MDL cost */
    uint32_t sig_offset;   /* offset into contiguous int64 signature slab */
    uint32_t _pad;
} OmegaLpmBankSlot;

typedef struct OmegaLpmBankTable {
    OmegaLpmBankSlot *slots;
    int64_t          *sig_slab;
    uint32_t          capacity_pow2; /* e.g., 4096 at locked R2 scale */
    uint32_t          mask;
    uint32_t          current_epoch;
    uint32_t          size;
    uint32_t          lane_len;
    uint32_t          slab_capacity_entries;
} OmegaLpmBankTable;

bool omega_lpm_bank_lookup(
    const OmegaLpmBankTable *tbl,
    const OmegaLpmSig *sig,
    uint32_t *out_ast_id,
    double *out_cost_bits
);

/* Returns true iff newly inserted or strictly improved (`cost < prev - 1e-9`). */
bool omega_lpm_bank_upsert_if_better(
    OmegaLpmBankTable *tbl,
    const OmegaLpmSig *sig,
    double cost_bits,
    uint32_t ast_id
);

/* -------------------------------------------------------------------------
 * WP04 & WP05: Compiled Flat Macro Bytecode, VOC Gate & Synthesizer Stats
 * ------------------------------------------------------------------------- */

typedef struct OmegaLpmMacroInstr {
    uint8_t op;    /* OmegaLpmPrimOp */
    int8_t  src0;  /* <0 => input arg slot (-src0-1), >=0 => temp reg */
    int8_t  src1;
    uint8_t _pad;
    int32_t imm;   /* constant value when op == OMEGA_OP_CONST */
} OmegaLpmMacroInstr;

typedef struct OmegaLpmMacroCode {
    uint32_t macro_id;
    uint8_t  arity;          /* 1 or 2 */
    uint8_t  n_instrs;
    int8_t   out_slot;
    uint8_t  _pad;
    uint32_t body_prim_ops;
    uint32_t support_count;
    double   prior_bits;
    double   compression_gain_bits;
    double   beta_alpha;
    double   beta_beta;
    OmegaLpmMacroInstr code[OMEGA_LPM_MAX_MACRO_INSTRS];
} OmegaLpmMacroCode;

typedef struct OmegaLpmSynthStats {
    uint64_t evals;
    uint64_t prim_ops;
    uint64_t mitm_lookups;
    uint64_t canon_pruned;
    uint32_t bank_size;
    uint32_t elem_bank_size;
    uint32_t macros_invoked;
    uint32_t stage_solved;
    bool     budget_exceeded;
    double   delta_r2_bin;
    double   decision_cpu_ms;
    double   search_cpu_ms;
} OmegaLpmSynthStats;

/* -------------------------------------------------------------------------
 * WP06: End-to-End Episode Interface & A02-Aligned Full-Population Metering
 * ------------------------------------------------------------------------- */

typedef struct OmegaLpmBudgetSpec {
    double   max_cpu_ms;          /* <= 0.0 means unbounded (Regime A) */
    double   max_wall_ms;         /* <= 0.0 means unbounded */
    uint64_t max_evals;           /* 1800 (Regime A) or 500000 (Regime B) */
    uint32_t max_output_bytes;    /* default 64 */
    double   cpu_tolerance_ms;    /* frozen 0.20 ms */
    double   wall_tolerance_ms;   /* frozen 0.50 ms */
} OmegaLpmBudgetSpec;

/* Mirrors A02 `MeteredEpisodeRecord` (`omega_metering_r3_v1.0`) core accounting fields */
typedef struct OmegaLpmMeterRecord {
    int64_t  measured_cpu_ns;
    int64_t  measured_wall_ns;
    uint64_t peak_rss_bytes;
    uint32_t output_bytes_len;
    bool     strict_cpu_overrun;
    bool     tolerance_cpu_overrun;
    bool     strict_wall_overrun;
    bool     tolerance_wall_overrun;
    bool     output_byte_overrun;
    bool     cpu_is_estimated;    /* MUST always be false per A02 contract */
    bool     budget_exceeded;
    bool     hard_killed;
} OmegaLpmMeterRecord;

typedef struct OmegaLpmEngine OmegaLpmEngine;

/* Lifecycle: persistent engine owning reusable pre-allocated per-worker arenas */
OmegaLpmEngine *omega_lpm_engine_create(
    OmegaLpmMode mode,
    const OmegaLpmMacroCode *macros,
    uint32_t n_macros,
    bool use_mitm,
    bool use_gcd_mod,
    bool online_feedback
);

void omega_lpm_engine_destroy(OmegaLpmEngine *engine);

/* Reset per-episode arenas in O(1) without leaking state across multi-tenant requests */
void omega_lpm_engine_reset_episode_state(OmegaLpmEngine *engine);

/* Single episode solve (caller-side A02 external metering wraps this entry point) */
int omega_lpm_engine_solve_episode(
    OmegaLpmEngine *engine,
    const char *prompt_utf8,
    size_t prompt_bytes,
    const OmegaLpmBudgetSpec *budget,
    char *out_buf,
    size_t out_buf_cap,
    size_t *out_bytes_written,
    char *channel_buf,
    size_t channel_buf_cap,
    OmegaLpmSynthStats *out_stats
);

#ifdef __cplusplus
}
#endif

#endif /* OMEGA_LPM_R2_CPU_ABI_V0_H */
