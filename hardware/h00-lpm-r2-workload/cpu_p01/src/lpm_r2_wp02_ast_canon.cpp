/*
 * PROJECT OMEGA-H / H00-CPU-P01 (A05)
 * WP02: Compact 16-Byte AST Arena, O(1) Size/OpCount, Exact pretty(), Collectors,
 *       Exact canonicalize_comm(), Exact alpha_canonicalize_params() & Elementary eval_ast_single().
 *
 * Strictly derived from locked `rounds/gen21-r2/src/omega_lpm_r2.py` (L296-L512)
 * and aligned with A04 `ENGINE_SEMANTIC_CONTRACT.md`.
 * Zero C++ exceptions may cross the `extern "C"` ABI boundary.
 */

#include "omega_lpm_r2_cpu_abi_v1.h"

#include <cstring>
#include <limits>
#include <new>
#include <string>
#include <unordered_map>
#include <vector>

static_assert(sizeof(OmegaLpmAstNode) == 16u, "OmegaLpmAstNode must remain strictly 16 bytes");

struct OmegaLpmAstArena {
    OmegaLpmLifecycleState state = OMEGA_STATE_UNINITIALIZED;
    uint32_t capacity = 0u;
    uint32_t count = 0u;
    uint64_t allocated_bytes = 0u; /* real backing buffer + header bytes */
    uint64_t peak_live_bytes = 0u; /* high-water active node bytes across resets */
    std::vector<OmegaLpmAstNode> nodes;
    std::vector<uint16_t> op_counts; /* parallel O(1) cache for KNode.op_count() */
};

namespace {

inline bool arena_is_ready(const OmegaLpmAstArena *arena) {
    return arena != nullptr && arena->state == OMEGA_STATE_READY;
}

inline bool node_id_valid(const OmegaLpmAstArena *arena, uint32_t id) {
    return arena_is_ready(arena) && id < arena->count;
}

std::string build_pretty_str(const OmegaLpmAstArena *arena, uint32_t id) {
    const OmegaLpmAstNode &nd = arena->nodes[id];
    const auto op = static_cast<OmegaLpmPrimOp>(nd.op);
    if (op == OMEGA_OP_VAR) {
        return "v" + std::to_string(nd.val);
    }
    if (op == OMEGA_OP_CONST) {
        return std::to_string(nd.val);
    }
    if (op == OMEGA_OP_PARAM) {
        return "$" + std::to_string(nd.val);
    }
    std::string head = (op == OMEGA_OP_MACRO)
        ? ("LIB_" + std::to_string(nd.val))
        : std::string(omega_lpm_op_name(op));
    head.push_back('(');
    if (nd.arity >= 1u && nd.child0 != OMEGA_LPM_AST_INVALID_ID) {
        head += build_pretty_str(arena, nd.child0);
    }
    if (nd.arity >= 2u && nd.child1 != OMEGA_LPM_AST_INVALID_ID) {
        head += ", ";
        head += build_pretty_str(arena, nd.child1);
    }
    head.push_back(')');
    return head;
}

OmegaLpmStatus alloc_node_internal(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    uint8_t arity,
    int32_t val,
    uint32_t child0,
    uint32_t child1,
    uint32_t *out_node_id
) {
    if (!arena || !out_node_id) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (arena->state != OMEGA_STATE_READY) {
        return OMEGA_ERR_INVALID_STATE;
    }
    if (arena->count >= arena->capacity) {
        return OMEGA_ERR_MEM_LIMIT;
    }

    uint32_t sz = 1u;
    uint32_t oc = (op == OMEGA_OP_VAR || op == OMEGA_OP_CONST || op == OMEGA_OP_PARAM) ? 0u : 1u;
    if (arity >= 1u) {
        if (child0 >= arena->count) {
            return OMEGA_ERR_INVALID_ARG;
        }
        sz += arena->nodes[child0].tree_size;
        oc += arena->op_counts[child0];
    }
    if (arity >= 2u) {
        if (child1 >= arena->count) {
            return OMEGA_ERR_INVALID_ARG;
        }
        sz += arena->nodes[child1].tree_size;
        oc += arena->op_counts[child1];
    }
    if (sz > UINT16_MAX || oc > UINT16_MAX) {
        return OMEGA_ERR_UNSUPPORTED_RANGE;
    }

    const uint32_t id = arena->count;
    OmegaLpmAstNode &slot = arena->nodes[id];
    slot.op = static_cast<uint8_t>(op);
    slot.arity = arity;
    slot.tree_size = static_cast<uint16_t>(sz);
    slot.val = val;
    slot.child0 = (arity >= 1u) ? child0 : OMEGA_LPM_AST_INVALID_ID;
    slot.child1 = (arity >= 2u) ? child1 : OMEGA_LPM_AST_INVALID_ID;
    arena->op_counts[id] = static_cast<uint16_t>(oc);
    arena->count = id + 1u;
    const uint64_t live_bytes =
        static_cast<uint64_t>(sizeof(OmegaLpmAstArena)) +
        static_cast<uint64_t>(arena->count) * (sizeof(OmegaLpmAstNode) + sizeof(uint16_t));
    if (live_bytes > arena->peak_live_bytes) {
        arena->peak_live_bytes = live_bytes;
    }
    *out_node_id = id;
    return OMEGA_OK;
}

OmegaLpmStatus collect_vars_rec(const OmegaLpmAstArena *arena, uint32_t id, uint64_t *mask) {
    const OmegaLpmAstNode &nd = arena->nodes[id];
    if (nd.op == static_cast<uint8_t>(OMEGA_OP_VAR)) {
        if (nd.val < 0 || nd.val >= 64) {
            return OMEGA_ERR_UNSUPPORTED_RANGE;
        }
        *mask |= (UINT64_C(1) << static_cast<uint32_t>(nd.val));
        return OMEGA_OK;
    }
    if (nd.arity >= 1u) {
        OmegaLpmStatus st = collect_vars_rec(arena, nd.child0, mask);
        if (st != OMEGA_OK) return st;
    }
    if (nd.arity >= 2u) {
        OmegaLpmStatus st = collect_vars_rec(arena, nd.child1, mask);
        if (st != OMEGA_OK) return st;
    }
    return OMEGA_OK;
}

OmegaLpmStatus collect_params_rec(const OmegaLpmAstArena *arena, uint32_t id, uint64_t *mask) {
    const OmegaLpmAstNode &nd = arena->nodes[id];
    if (nd.op == static_cast<uint8_t>(OMEGA_OP_PARAM)) {
        if (nd.val < 0 || nd.val >= 64) {
            return OMEGA_ERR_UNSUPPORTED_RANGE;
        }
        *mask |= (UINT64_C(1) << static_cast<uint32_t>(nd.val));
        return OMEGA_OK;
    }
    if (nd.arity >= 1u) {
        OmegaLpmStatus st = collect_params_rec(arena, nd.child0, mask);
        if (st != OMEGA_OK) return st;
    }
    if (nd.arity >= 2u) {
        OmegaLpmStatus st = collect_params_rec(arena, nd.child1, mask);
        if (st != OMEGA_OK) return st;
    }
    return OMEGA_OK;
}

void collect_ops_rec(const OmegaLpmAstArena *arena, uint32_t id, uint32_t *mask) {
    const OmegaLpmAstNode &nd = arena->nodes[id];
    if (nd.op < 32u) {
        *mask |= (UINT32_C(1) << nd.op);
    }
    if (nd.arity >= 1u) {
        collect_ops_rec(arena, nd.child0, mask);
    }
    if (nd.arity >= 2u) {
        collect_ops_rec(arena, nd.child1, mask);
    }
}

bool struct_equal_rec(const OmegaLpmAstArena *arena, uint32_t a_id, uint32_t b_id) {
    if (a_id == b_id) {
        return true;
    }
    const OmegaLpmAstNode &a = arena->nodes[a_id];
    const OmegaLpmAstNode &b = arena->nodes[b_id];
    if (a.op != b.op || a.arity != b.arity || a.val != b.val || a.tree_size != b.tree_size) {
        return false;
    }
    if (a.arity >= 1u && !struct_equal_rec(arena, a.child0, b.child0)) {
        return false;
    }
    if (a.arity >= 2u && !struct_equal_rec(arena, a.child1, b.child1)) {
        return false;
    }
    return true;
}

OmegaLpmStatus canonicalize_comm_rec(OmegaLpmAstArena *arena, uint32_t id, uint32_t *out_id) {
    const OmegaLpmAstNode orig = arena->nodes[id]; /* copy by value since arena only writes up to capacity */
    if (orig.arity == 0u) {
        *out_id = id;
        return OMEGA_OK;
    }
    uint32_t c0 = OMEGA_LPM_AST_INVALID_ID;
    uint32_t c1 = OMEGA_LPM_AST_INVALID_ID;
    if (orig.arity >= 1u) {
        OmegaLpmStatus st = canonicalize_comm_rec(arena, orig.child0, &c0);
        if (st != OMEGA_OK) return st;
    }
    if (orig.arity >= 2u) {
        OmegaLpmStatus st = canonicalize_comm_rec(arena, orig.child1, &c1);
        if (st != OMEGA_OK) return st;
    }
    const auto op = static_cast<OmegaLpmPrimOp>(orig.op);
    if (omega_lpm_op_is_commutative(op) && orig.arity == 2u) {
        /* Exact match to `omega_lpm_r2.py:L366-L368`: swap iff c_args[1].pretty() < c_args[0].pretty() */
        const std::string p0 = build_pretty_str(arena, c0);
        const std::string p1 = build_pretty_str(arena, c1);
        if (p1 < p0) {
            const uint32_t tmp = c0;
            c0 = c1;
            c1 = tmp;
        }
    }
    return alloc_node_internal(arena, op, orig.arity, orig.val, c0, c1, out_id);
}

OmegaLpmStatus alpha_walk_rec(
    OmegaLpmAstArena *arena,
    uint32_t id,
    std::unordered_map<int32_t, int32_t> &mapping,
    uint32_t *out_id
) {
    const OmegaLpmAstNode orig = arena->nodes[id];
    const auto op = static_cast<OmegaLpmPrimOp>(orig.op);
    if (op == OMEGA_OP_PARAM) {
        auto it = mapping.find(orig.val);
        int32_t mapped = 0;
        if (it == mapping.end()) {
            mapped = static_cast<int32_t>(mapping.size());
            mapping.emplace(orig.val, mapped);
        } else {
            mapped = it->second;
        }
        return alloc_node_internal(arena, OMEGA_OP_PARAM, 0u, mapped, OMEGA_LPM_AST_INVALID_ID, OMEGA_LPM_AST_INVALID_ID, out_id);
    }
    if (orig.arity == 0u) {
        *out_id = id;
        return OMEGA_OK;
    }
    uint32_t c0 = OMEGA_LPM_AST_INVALID_ID;
    uint32_t c1 = OMEGA_LPM_AST_INVALID_ID;
    if (orig.arity >= 1u) {
        OmegaLpmStatus st = alpha_walk_rec(arena, orig.child0, mapping, &c0);
        if (st != OMEGA_OK) return st;
    }
    if (orig.arity >= 2u) {
        OmegaLpmStatus st = alpha_walk_rec(arena, orig.child1, mapping, &c1);
        if (st != OMEGA_OK) return st;
    }
    return alloc_node_internal(arena, op, orig.arity, orig.val, c0, c1, out_id);
}

OmegaLpmStatus eval_ast_rec(
    const OmegaLpmAstArena *arena,
    uint32_t id,
    const int64_t *inputs,
    uint32_t n_inputs,
    const int64_t *param_env,
    uint32_t n_params,
    int64_t value_abs_bound,
    int64_t *out_val,
    bool *out_valid,
    uint64_t *io_prim_ops
) {
    const OmegaLpmAstNode &nd = arena->nodes[id];
    const auto op = static_cast<OmegaLpmPrimOp>(nd.op);

    if (op == OMEGA_OP_VAR) {
        if (nd.val >= 0 && static_cast<uint32_t>(nd.val) < n_inputs && inputs != nullptr) {
            *out_val = inputs[nd.val];
            *out_valid = true;
        } else {
            *out_valid = false;
        }
        return OMEGA_OK;
    }
    if (op == OMEGA_OP_CONST) {
        *out_val = static_cast<int64_t>(nd.val);
        *out_valid = true;
        return OMEGA_OK;
    }
    if (op == OMEGA_OP_PARAM) {
        if (nd.val >= 0 && static_cast<uint32_t>(nd.val) < n_params && param_env != nullptr) {
            *out_val = param_env[nd.val];
            *out_valid = true;
        } else {
            *out_valid = false;
        }
        return OMEGA_OK;
    }
    if (op == OMEGA_OP_MACRO) {
        /* TODO(WP05): Macro invocation deferred to WP05 library module. */
        *out_valid = false;
        return OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED;
    }

    int64_t v0 = 0;
    int64_t v1 = 0;
    if (nd.arity >= 1u) {
        bool ok0 = false;
        OmegaLpmStatus st = eval_ast_rec(
            arena, nd.child0, inputs, n_inputs, param_env, n_params, value_abs_bound, &v0, &ok0, io_prim_ops
        );
        if (st != OMEGA_OK) return st;
        if (!ok0) {
            *out_valid = false;
            return OMEGA_OK;
        }
    }
    if (nd.arity >= 2u) {
        bool ok1 = false;
        OmegaLpmStatus st = eval_ast_rec(
            arena, nd.child1, inputs, n_inputs, param_env, n_params, value_abs_bound, &v1, &ok1, io_prim_ops
        );
        if (st != OMEGA_OK) return st;
        if (!ok1) {
            *out_valid = false;
            return OMEGA_OK;
        }
    }

    /* Matches `omega_lpm_r2.py:L487-L488`: increment prim_counter after evaluating children */
    if (io_prim_ops) {
        *io_prim_ops += 1u;
    }
    return omega_lpm_eval_scalar_binary(op, v0, v1, value_abs_bound, out_val, out_valid);
}

} /* namespace */

extern "C" {

OmegaLpmStatus omega_lpm_arena_create(uint32_t capacity_nodes, OmegaLpmAstArena **out_arena) {
    if (!out_arena) {
        return OMEGA_ERR_NULL_ARG;
    }
    *out_arena = nullptr;
    if (capacity_nodes == 0u || capacity_nodes > (UINT32_C(1) << 24)) {
        return OMEGA_ERR_INVALID_CONFIG;
    }
    try {
        auto *a = new OmegaLpmAstArena();
        a->nodes.resize(capacity_nodes);
        a->op_counts.resize(capacity_nodes);
        a->capacity = capacity_nodes;
        a->count = 0u;
        a->allocated_bytes =
            static_cast<uint64_t>(sizeof(OmegaLpmAstArena)) +
            static_cast<uint64_t>(a->nodes.capacity()) * sizeof(OmegaLpmAstNode) +
            static_cast<uint64_t>(a->op_counts.capacity()) * sizeof(uint16_t);
        a->peak_live_bytes = static_cast<uint64_t>(sizeof(OmegaLpmAstArena));
        a->state = OMEGA_STATE_READY;
        *out_arena = a;
        return OMEGA_OK;
    } catch (const std::bad_alloc &) {
        return OMEGA_ERR_MEM_LIMIT;
    } catch (...) {
        return OMEGA_ERR_INVALID_STATE;
    }
}

void omega_lpm_arena_destroy(OmegaLpmAstArena *arena) {
    if (!arena) {
        return;
    }
    arena->state = OMEGA_STATE_DESTROYED;
    arena->count = 0u;
    delete arena;
}

OmegaLpmStatus omega_lpm_arena_reset(OmegaLpmAstArena *arena) {
    if (!arena) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (arena->state == OMEGA_STATE_DESTROYED || arena->state == OMEGA_STATE_UNINITIALIZED) {
        return OMEGA_ERR_INVALID_STATE;
    }
    arena->count = 0u;
    arena->state = OMEGA_STATE_READY;
    return OMEGA_OK;
}

OmegaLpmLifecycleState omega_lpm_arena_state(const OmegaLpmAstArena *arena) {
    if (!arena) {
        return OMEGA_STATE_UNINITIALIZED;
    }
    return arena->state;
}

uint32_t omega_lpm_arena_count(const OmegaLpmAstArena *arena) {
    return arena_is_ready(arena) ? arena->count : 0u;
}

uint32_t omega_lpm_arena_capacity(const OmegaLpmAstArena *arena) {
    return arena_is_ready(arena) ? arena->capacity : 0u;
}

uint64_t omega_lpm_arena_allocated_bytes(const OmegaLpmAstArena *arena) {
    return arena_is_ready(arena) ? arena->allocated_bytes : 0u;
}

uint64_t omega_lpm_arena_peak_bytes(const OmegaLpmAstArena *arena) {
    return arena_is_ready(arena) ? arena->peak_live_bytes : 0u;
}

OmegaLpmStatus omega_lpm_ast_make_leaf(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    int32_t val,
    uint32_t *out_node_id
) {
    if (op != OMEGA_OP_VAR && op != OMEGA_OP_CONST && op != OMEGA_OP_PARAM) {
        return OMEGA_ERR_INVALID_ARG;
    }
    if ((op == OMEGA_OP_VAR || op == OMEGA_OP_PARAM) && val < 0) {
        return OMEGA_ERR_INVALID_ARG;
    }
    return alloc_node_internal(arena, op, 0u, val, OMEGA_LPM_AST_INVALID_ID, OMEGA_LPM_AST_INVALID_ID, out_node_id);
}

OmegaLpmStatus omega_lpm_ast_make_unary(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    int32_t val,
    uint32_t child0,
    uint32_t *out_node_id
) {
    if (op != OMEGA_OP_MACRO) {
        return OMEGA_ERR_INVALID_ARG;
    }
    return alloc_node_internal(arena, op, 1u, val, child0, OMEGA_LPM_AST_INVALID_ID, out_node_id);
}

OmegaLpmStatus omega_lpm_ast_make_binary(
    OmegaLpmAstArena *arena,
    OmegaLpmPrimOp op,
    int32_t val,
    uint32_t child0,
    uint32_t child1,
    uint32_t *out_node_id
) {
    if (op != OMEGA_OP_ADD && op != OMEGA_OP_SUB && op != OMEGA_OP_MUL &&
        op != OMEGA_OP_MAX && op != OMEGA_OP_XOR && op != OMEGA_OP_MOD &&
        op != OMEGA_OP_MACRO) {
        return OMEGA_ERR_INVALID_ARG;
    }
    return alloc_node_internal(arena, op, 2u, val, child0, child1, out_node_id);
}

OmegaLpmStatus omega_lpm_ast_get_node(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    OmegaLpmAstNode *out_node
) {
    if (!arena || !out_node) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    *out_node = arena->nodes[node_id];
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_ast_size(const OmegaLpmAstArena *arena, uint32_t node_id, uint32_t *out_size) {
    if (!arena || !out_size) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    *out_size = arena->nodes[node_id].tree_size;
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_ast_op_count(const OmegaLpmAstArena *arena, uint32_t node_id, uint32_t *out_op_count) {
    if (!arena || !out_op_count) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    *out_op_count = arena->op_counts[node_id];
    return OMEGA_OK;
}

bool omega_lpm_ast_struct_equal(const OmegaLpmAstArena *arena, uint32_t a_id, uint32_t b_id) {
    if (!node_id_valid(arena, a_id) || !node_id_valid(arena, b_id)) {
        return false;
    }
    return struct_equal_rec(arena, a_id, b_id);
}

OmegaLpmStatus omega_lpm_ast_pretty(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    char *out_buf,
    size_t out_cap,
    size_t *out_len
) {
    if (!arena || !out_len) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    try {
        const std::string s = build_pretty_str(arena, node_id);
        *out_len = s.size();
        if (!out_buf || out_cap < s.size() + 1u) {
            if (out_buf && out_cap > 0u) {
                const size_t copy_n = out_cap - 1u;
                std::memcpy(out_buf, s.data(), copy_n);
                out_buf[copy_n] = '\0';
            }
            return OMEGA_ERR_OUTPUT_BUF_TOO_SMALL;
        }
        std::memcpy(out_buf, s.data(), s.size() + 1u);
        return OMEGA_OK;
    } catch (const std::bad_alloc &) {
        return OMEGA_ERR_MEM_LIMIT;
    } catch (...) {
        return OMEGA_ERR_INVALID_STATE;
    }
}

OmegaLpmStatus omega_lpm_ast_collect_vars_mask(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint64_t *out_mask
) {
    if (!arena || !out_mask) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    uint64_t m = 0u;
    OmegaLpmStatus st = collect_vars_rec(arena, node_id, &m);
    if (st != OMEGA_OK) {
        return st;
    }
    *out_mask = m;
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_ast_collect_params_mask(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint64_t *out_mask
) {
    if (!arena || !out_mask) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    uint64_t m = 0u;
    OmegaLpmStatus st = collect_params_rec(arena, node_id, &m);
    if (st != OMEGA_OK) {
        return st;
    }
    *out_mask = m;
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_ast_collect_ops_mask(
    const OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint32_t *out_mask
) {
    if (!arena || !out_mask) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    uint32_t m = 0u;
    collect_ops_rec(arena, node_id, &m);
    *out_mask = m;
    return OMEGA_OK;
}

OmegaLpmStatus omega_lpm_ast_canonicalize_comm(
    OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint32_t *out_canon_id
) {
    if (!arena || !out_canon_id) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    try {
        return canonicalize_comm_rec(arena, node_id, out_canon_id);
    } catch (const std::bad_alloc &) {
        return OMEGA_ERR_MEM_LIMIT;
    } catch (...) {
        return OMEGA_ERR_INVALID_STATE;
    }
}

OmegaLpmStatus omega_lpm_ast_alpha_canonicalize_params(
    OmegaLpmAstArena *arena,
    uint32_t node_id,
    uint32_t *out_norm_id,
    uint32_t *out_arity
) {
    if (!arena || !out_norm_id || !out_arity) {
        return OMEGA_ERR_NULL_ARG;
    }
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    try {
        std::unordered_map<int32_t, int32_t> mapping;
        uint32_t walked_id = OMEGA_LPM_AST_INVALID_ID;
        OmegaLpmStatus st = alpha_walk_rec(arena, node_id, mapping, &walked_id);
        if (st != OMEGA_OK) {
            return st;
        }
        uint32_t canon_id = OMEGA_LPM_AST_INVALID_ID;
        st = canonicalize_comm_rec(arena, walked_id, &canon_id);
        if (st != OMEGA_OK) {
            return st;
        }
        *out_norm_id = canon_id;
        *out_arity = static_cast<uint32_t>(mapping.size());
        return OMEGA_OK;
    } catch (const std::bad_alloc &) {
        return OMEGA_ERR_MEM_LIMIT;
    } catch (...) {
        return OMEGA_ERR_INVALID_STATE;
    }
}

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
) {
    if (!arena || !out_val || !out_valid) {
        return OMEGA_ERR_NULL_ARG;
    }
    *out_val = 0;
    *out_valid = false;
    if (!node_id_valid(arena, node_id)) {
        return OMEGA_ERR_INVALID_ARG;
    }
    if (value_abs_bound == 0) {
        return OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS;
    }
    if (value_abs_bound < 0) {
        return OMEGA_ERR_INVALID_ARG;
    }
    return eval_ast_rec(
        arena, node_id, inputs, n_inputs, param_env, n_params, value_abs_bound, out_val, out_valid, io_prim_ops
    );
}

} /* extern "C" */
