/*
 * PROJECT OMEGA-H / H00-02:
 * End-to-End High-Performance C++17 Computing Engine for PROJECT OMEGA (Gen-17).
 *
 * Implements full end-to-end:
 *   - Compact flat open-addressing StrongPPMD (order 0..5, Update Exclusion, Method D)
 *   - Single-scan register-only Stabilizer Quotient (L=4,6,8,10,12) + bounded RoleTrans
 *   - Flat open-addressing Exact Suffix-Anchor (L=2,3,4) & Cross-Anchor
 *   - Episode-scoped HARD-BOUNDED ATQ Associative Transition Graph (closes unbounded ATQ bug)
 *   - MDL-Bayes Gate + Online Bayesian Evidence Update
 *   - SIMD-friendly CoherentPhaseMix (FP64 / FP32 / BF16_SIM full-model precision audit)
 *   - Multi-core std::thread frozen batch evaluation (zero lock contention)
 *   - Bit-exact binary checkpoint save/load
 *   - Exact Wide-Integer FWHT & Parseval contraction with __int128 overflow detection
 *     and arbitrary-precision multi-limb BigInt fallback (NEVER silently overflows!)
 */

#include "omega_engine_abi.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <limits>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;

inline double elapsed_ms(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

inline bool is_var_byte(uint8_t b) {
    return (b >= 65 && b <= 90) || (b >= 97 && b <= 122) || (b >= 48 && b <= 57) || (b == 95);
}

inline uint64_t fnv1a_bytes(const uint8_t *p, size_t n, uint64_t seed = 1469598103934665603ULL) {
    uint64_t h = seed;
    for (size_t i = 0; i < n; ++i) {
        h ^= static_cast<uint64_t>(p[i]);
        h *= 1099511628211ULL;
    }
    return h ? h : 1ULL;
}

inline float round_bf16(float x) {
    uint32_t u;
    std::memcpy(&u, &x, sizeof(u));
    u = (u + 0x7FFFU + ((u >> 16) & 1U)) & 0xFFFF0000U;
    float out;
    std::memcpy(&out, &u, sizeof(out));
    return out;
}

/* Compact sparse symbol-count bucket (immutable value type, zero pointer chasing) */
struct CompactCounts {
    static constexpr int MAX_SYMS = 16;
    uint8_t syms[MAX_SYMS];
    uint16_t cnts[MAX_SYMS];
    uint8_t n_syms = 0;
    uint32_t total = 0;

    inline bool add(uint8_t sym) {
        for (int i = 0; i < n_syms; ++i) {
            if (syms[i] == sym) {
                if (cnts[i] < 65000) {
                    cnts[i]++;
                    total++;
                }
                return true; /* existed */
            }
        }
        if (n_syms < MAX_SYMS) {
            syms[n_syms] = sym;
            cnts[n_syms] = 1;
            n_syms++;
            total++;
        } else {
            /* Replace lowest-count slot to keep strict bounded memory */
            int min_i = 0;
            for (int i = 1; i < MAX_SYMS; ++i) {
                if (cnts[i] < cnts[min_i]) min_i = i;
            }
            total = total - cnts[min_i] + 1;
            syms[min_i] = sym;
            cnts[min_i] = 1;
        }
        return false;
    }
};

/* Flat open-addressing hash table with hard capacity & byte accounting */
template <typename ValT>
struct FlatHashMap {
    struct Slot {
        uint64_t key = 0;
        uint32_t last_use = 0;
        ValT val{};
    };
    std::vector<Slot> slots;
    uint32_t mask = 0;
    uint32_t count = 0;
    uint32_t max_entries = 0;
    uint32_t clock_tick = 0;
    uint64_t evictions = 0;

    void init(uint32_t cap_entries) {
        max_entries = std::max<uint32_t>(16, cap_entries);
        uint32_t sz = 32;
        while (sz < max_entries * 2) sz <<= 1;
        slots.assign(sz, Slot{});
        mask = sz - 1;
        count = 0;
        clock_tick = 0;
        evictions = 0;
    }

    uint64_t mem_bytes() const {
        return static_cast<uint64_t>(slots.size()) * sizeof(Slot);
    }

    const ValT *find(uint64_t key) const {
        if (slots.empty() || key == 0) return nullptr;
        uint32_t idx = static_cast<uint32_t>(key) & mask;
        for (uint32_t p = 0; p < 16; ++p) {
            const Slot &s = slots[(idx + p) & mask];
            if (s.key == 0) return nullptr;
            if (s.key == key) return &s.val;
        }
        return nullptr;
    }

    ValT *get_or_insert(uint64_t key) {
        if (slots.empty() || key == 0) return nullptr;
        ++clock_tick;
        uint32_t idx = static_cast<uint32_t>(key) & mask;
        int empty_pos = -1;
        int oldest_pos = static_cast<int>(idx);
        uint32_t oldest_tick = std::numeric_limits<uint32_t>::max();

        for (uint32_t p = 0; p < 16; ++p) {
            uint32_t pos = (idx + p) & mask;
            Slot &s = slots[pos];
            if (s.key == key) {
                s.last_use = clock_tick;
                return &s.val;
            }
            if (s.key == 0) {
                if (empty_pos < 0) empty_pos = static_cast<int>(pos);
                break;
            }
            if (s.last_use < oldest_tick) {
                oldest_tick = s.last_use;
                oldest_pos = static_cast<int>(pos);
            }
        }
        if (empty_pos >= 0 && count < max_entries) {
            Slot &s = slots[empty_pos];
            s.key = key;
            s.last_use = clock_tick;
            s.val = ValT{};
            ++count;
            return &s.val;
        }
        /* Bounded eviction of oldest probed slot */
        Slot &s = slots[oldest_pos];
        s.key = key;
        s.last_use = clock_tick;
        s.val = ValT{};
        ++evictions;
        return &s.val;
    }
};

/* Exact Suffix-Anchor Ring Slot */
struct AnchorRing {
    static constexpr int RING = 6;
    uint32_t pos[RING] = {0};
    uint8_t head = 0;
    uint8_t count = 0;

    inline void push(uint32_t p) {
        pos[head] = p;
        head = static_cast<uint8_t>((head + 1) % RING);
        if (count < RING) count++;
    }
};

/* Learned Cross-Anchor Slot */
struct CrossAnchorVal {
    static constexpr int MAX_SRC = 4;
    uint64_t src_hash[MAX_SRC] = {0};
    uint16_t cnt[MAX_SRC] = {0};
    uint8_t n = 0;
    uint32_t total = 0;

    inline void add(uint64_t sh) {
        for (int i = 0; i < n; ++i) {
            if (src_hash[i] == sh) {
                if (cnt[i] < 65000) { cnt[i]++; total++; }
                return;
            }
        }
        if (n < MAX_SRC) {
            src_hash[n] = sh;
            cnt[n] = 1;
            n++;
            total++;
        }
    }
};

/* Episode-Scoped HARD-BOUNDED ATQ Associative Transition Graph */
struct BoundedATQ {
    int32_t max_edges = 512;
    uint64_t caps_hit = 0;
    std::unordered_map<uint64_t, std::string> edges; /* key = hash(sep, src_tok) -> dst_tok */
    std::string cur_tok;
    std::string prev_tok;
    int prev_sep = -1;
    std::array<int, 256> sep_counts{};
    int active_chain_sep = -1;

    void reset_episode() {
        edges.clear();
        cur_tok.clear();
        prev_tok.clear();
        prev_sep = -1;
        sep_counts.fill(0);
        active_chain_sep = -1;
    }

    static inline uint64_t edge_key(uint8_t sep, const std::string &src) {
        uint64_t h = fnv1a_bytes(reinterpret_cast<const uint8_t *>(src.data()), src.size(), 0x9e3779b97f4a7c15ULL ^ sep);
        return h;
    }

    inline void step(uint8_t b) {
        if (b == 10) {
            reset_episode();
            return;
        }
        if (is_var_byte(b)) {
            if (cur_tok.size() < 32) cur_tok.push_back(static_cast<char>(b));
        } else {
            if (!cur_tok.empty()) {
                if (!prev_tok.empty() && prev_sep >= 0) {
                    uint64_t ek = edge_key(static_cast<uint8_t>(prev_sep), prev_tok);
                    if (edges.find(ek) != edges.end() || static_cast<int32_t>(edges.size()) < max_edges) {
                        edges[ek] = cur_tok;
                    } else {
                        ++caps_hit;
                    }
                }
                prev_tok = cur_tok;
                cur_tok.clear();
            }
            prev_sep = static_cast<int>(b);
            sep_counts[b]++;
            if (sep_counts[b] >= 2 && b != 32 && b != 9) {
                active_chain_sep = static_cast<int>(b);
            }
        }
    }

    inline bool query(uint8_t &out_byte, double &out_conf) const {
        if (prev_tok.empty() || prev_sep < 0) return false;
        uint64_t ek = edge_key(static_cast<uint8_t>(prev_sep), prev_tok);
        auto it = edges.find(ek);
        if (it == edges.end() || it->second.empty()) return false;
        const std::string &dst = it->second;
        if (cur_tok.size() < dst.size()) {
            /* Verify prefix match */
            if (std::memcmp(cur_tok.data(), dst.data(), cur_tok.size()) == 0) {
                out_byte = static_cast<uint8_t>(dst[cur_tok.size()]);
                out_conf = 0.96;
                return true;
            }
        } else if (cur_tok == dst && active_chain_sep >= 0) {
            /* Multi-hop chain continuation separator (e.g. B -> '>' -> C) */
            uint64_t nxt_ek = edge_key(static_cast<uint8_t>(active_chain_sep), dst);
            if (edges.find(nxt_ek) != edges.end()) {
                out_byte = static_cast<uint8_t>(active_chain_sep);
                out_conf = 0.96;
                return true;
            }
        }
        return false;
    }
};

/* Per-stream mutable state (enables lock-free multi-threaded frozen batch eval!) */
struct StreamState {
    std::vector<uint8_t> history;
    FlatHashMap<AnchorRing> exact_anchor;
    BoundedATQ atq;
    double online_mech_odds[6];

    void init(int32_t window_size, int32_t max_atq_edges, const double base_odds[6]) {
        history.clear();
        history.reserve(8192);
        exact_anchor.init(static_cast<uint32_t>(std::max(1024, window_size * 8)));
        atq.max_edges = max_atq_edges;
        atq.reset_episode();
        std::memcpy(online_mech_odds, base_odds, 6 * sizeof(double));
    }
};

/* Mechanism index enum */
enum MechId { MECH_ATQ = 0, MECH_EX4 = 1, MECH_EX3 = 2, MECH_EX2 = 3, MECH_CA = 4, MECH_RT = 5, MECH_NONE = 6 };

} /* anonymous namespace */

struct OmegaEngine {
    OmegaConfig cfg;
    std::vector<FlatHashMap<CompactCounts>> ppmd_tables; /* order 1..max_order */
    uint32_t unigram[256] = {0};
    uint64_t total_u = 0;

    FlatHashMap<CompactCounts> role_trans;
    FlatHashMap<CrossAnchorVal> cross_anchor;
    double mech_log_odds[6];

    StreamState stream;
    uint64_t peak_mem_bytes = 0;

    uint64_t compute_mem_bytes() const {
        uint64_t m = sizeof(OmegaEngine);
        for (const auto &t : ppmd_tables) m += t.mem_bytes();
        m += role_trans.mem_bytes();
        m += cross_anchor.mem_bytes();
        m += stream.exact_anchor.mem_bytes();
        m += stream.history.capacity();
        m += static_cast<uint64_t>(stream.atq.edges.size()) * 64ULL;
        return m;
    }

    void ppmd_update(const uint8_t *hist, size_t pos, uint8_t sym) {
        unigram[sym]++;
        total_u++;
        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            uint64_t key = fnv1a_bytes(hist + pos - L, static_cast<size_t>(L));
            CompactCounts *cc = ppmd_tables[L].get_or_insert(key);
            if (cc && cc->add(sym)) break; /* Update exclusion */
        }
    }

    void ppmd_predict_dist(const uint8_t *hist, size_t pos, double out_dist[256], double &out_ent, int &out_cnt, int &out_order) const {
        std::memset(out_dist, 0, 256 * sizeof(double));
        uint8_t excluded[256] = {0};
        int n_excl = 0;
        double rem_mass = 1.0;
        out_ent = 7.8;
        out_cnt = 0;
        out_order = 0;
        bool ent_set = false;

        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            uint64_t key = fnv1a_bytes(hist + pos - L, static_cast<size_t>(L));
            const CompactCounts *cc = ppmd_tables[L].find(key);
            if (!cc || cc->total == 0) continue;

            uint32_t c_tot = 0;
            int u_cnt = 0;
            for (int i = 0; i < cc->n_syms; ++i) {
                if (!excluded[cc->syms[i]]) {
                    c_tot += cc->cnts[i];
                    u_cnt++;
                }
            }
            if (c_tot == 0) continue;

            if (!ent_set) {
                ent_set = true;
                out_cnt = static_cast<int>(c_tot);
                out_order = L;
                double e = 0.0;
                double inv_t = 1.0 / static_cast<double>(c_tot);
                for (int i = 0; i < cc->n_syms; ++i) {
                    if (!excluded[cc->syms[i]]) {
                        double ps = std::max((cc->cnts[i] - 0.5) * inv_t, 1e-9);
                        e -= ps * std::log2(ps);
                    }
                }
                double esc_p = (0.5 * u_cnt) * inv_t;
                if (u_cnt < 256) e += esc_p * std::log2(std::max(2, 256 - u_cnt)) * 0.25;
                out_ent = std::min(8.0, e);
            }

            double scale = rem_mass / static_cast<double>(c_tot);
            for (int i = 0; i < cc->n_syms; ++i) {
                uint8_t s = cc->syms[i];
                if (!excluded[s]) {
                    out_dist[s] += (cc->cnts[i] - 0.5) * scale;
                    excluded[s] = 1;
                    n_excl++;
                }
            }
            rem_mass *= (0.5 * u_cnt) / static_cast<double>(c_tot);
            if (rem_mass < 1e-12) break;
        }

        /* Unigram fallback */
        uint64_t u_tot = 0;
        int u_dist = 0;
        for (int s = 0; s < 256; ++s) {
            if (!excluded[s] && unigram[s] > 0) {
                u_tot += unigram[s];
                u_dist++;
            }
        }
        if (u_tot > 0 && rem_mass > 1e-12) {
            double scale = rem_mass / static_cast<double>(u_tot);
            for (int s = 0; s < 256; ++s) {
                if (!excluded[s] && unigram[s] > 0) {
                    out_dist[s] += (unigram[s] - 0.5) * scale;
                    excluded[s] = 1;
                    n_excl++;
                }
            }
            rem_mass *= (0.5 * u_dist) / static_cast<double>(u_tot);
        }

        int rem_n = std::max(1, 256 - n_excl);
        double bg = rem_mass / static_cast<double>(rem_n);
        double sum = 0.0;
        for (int s = 0; s < 256; ++s) {
            if (!excluded[s]) out_dist[s] += bg;
            if (out_dist[s] < 1e-12) out_dist[s] = 1e-12;
            sum += out_dist[s];
        }
        double inv_s = 1.0 / sum;
        for (int s = 0; s < 256; ++s) out_dist[s] *= inv_s;
    }

    /* Fast single-scan stabilizer role hash + reverse map (zero heap alloc) */
    static inline uint64_t stabilizer_role_hash(const uint8_t *sub, int L, uint8_t rev_byte[16], int &n_roles) {
        n_roles = 0;
        uint64_t h = static_cast<uint64_t>(L) * 0x9e3779b97f4a7c15ULL;
        for (int i = 0; i < L; ++i) {
            uint8_t b = sub[i];
            int16_t tok;
            if (!is_var_byte(b)) {
                tok = static_cast<int16_t>(-1 - static_cast<int>(b));
            } else {
                int r = -1;
                for (int t = 0; t < n_roles; ++t) {
                    if (rev_byte[t] == b) { r = t; break; }
                }
                if (r < 0) {
                    r = n_roles;
                    rev_byte[n_roles++] = b;
                }
                tok = static_cast<int16_t>(r);
            }
            h ^= static_cast<uint64_t>(static_cast<uint16_t>(tok));
            h *= 1099511628211ULL;
        }
        return h ? h : 1ULL;
    }

    /* Full pointer prediction using a supplied StreamState (const-safe for MT!) */
    MechId pointer_predict(
        const StreamState &st,
        double ptr_scores[256],
        int &n_ptr_syms,
        double &h_ptr,
        OmegaRunStats *prof
    ) const {
        n_ptr_syms = 0;
        h_ptr = 8.0;
        const size_t pos = st.history.size();
        const uint8_t *h = st.history.data();

        /* Priority 1: ATQ Associative Transition Graph */
        if (cfg.use_atq) {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            uint8_t atq_b = 0;
            double atq_c = 0.0;
            bool hit = st.atq.query(atq_b, atq_c);
            if (prof) prof->atq_ms += elapsed_ms(t0);
            if (hit) {
                std::memset(ptr_scores, 0, 256 * sizeof(double));
                ptr_scores[atq_b] = 1.0;
                n_ptr_syms = 1;
                h_ptr = 0.25;
                return MECH_ATQ;
            }
        }

        /* Priority 2: Cross-Anchor */
        {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            if (pos >= 3) {
                uint64_t dk = fnv1a_bytes(h + pos - 3, 3);
                const CrossAnchorVal *cv = cross_anchor.find(dk);
                if (cv && cv->total > 0) {
                    std::memset(ptr_scores, 0, 256 * sizeof(double));
                    for (int i = 0; i < cv->n; ++i) {
                        double frac = static_cast<double>(cv->cnt[i]) / static_cast<double>(cv->total);
                        if (frac < 0.25) continue;
                        const AnchorRing *ar = st.exact_anchor.find(cv->src_hash[i]);
                        if (ar && ar->count > 0) {
                            uint32_t latest_p = ar->pos[(ar->head + AnchorRing::RING - 1) % AnchorRing::RING];
                            if (latest_p < pos && (pos - latest_p) <= 64) {
                                uint8_t pred = h[latest_p];
                                if (ptr_scores[pred] == 0.0) n_ptr_syms++;
                                ptr_scores[pred] += 50.0 * frac;
                            }
                        }
                    }
                    if (n_ptr_syms > 0) {
                        if (prof) prof->anchor_ms += elapsed_ms(t0);
                        h_ptr = 0.6;
                        return MECH_CA;
                    }
                }
            }
            if (prof) prof->anchor_ms += elapsed_ms(t0);
        }

        /* Priority 3: Exact Suffix-Anchor L=4,3,2 */
        {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            for (int L = 4; L >= 2; --L) {
                if (pos >= static_cast<size_t>(L)) {
                    uint64_t k = fnv1a_bytes(h + pos - L, static_cast<size_t>(L));
                    const AnchorRing *ar = st.exact_anchor.find(k);
                    if (ar && ar->count > 0) {
                        std::memset(ptr_scores, 0, 256 * sizeof(double));
                        double base_w = std::pow(4.0, static_cast<double>(L));
                        for (int r = 0; r < ar->count; ++r) {
                            uint32_t p = ar->pos[r];
                            if (p < pos && (pos - p) <= static_cast<size_t>(cfg.window_size)) {
                                uint8_t pred = h[p];
                                if (ptr_scores[pred] == 0.0) n_ptr_syms++;
                                ptr_scores[pred] += base_w / (1.0 + 0.005 * static_cast<double>(pos - p));
                            }
                        }
                        if (n_ptr_syms > 0) {
                            if (prof) prof->anchor_ms += elapsed_ms(t0);
                            h_ptr = (n_ptr_syms == 1) ? 0.35 : 1.4;
                            return (L == 4) ? MECH_EX4 : ((L == 3) ? MECH_EX3 : MECH_EX2);
                        }
                    }
                }
            }
            if (prof) prof->anchor_ms += elapsed_ms(t0);
        }

        /* Priority 4: Stabilizer Quotient Role-Pattern Transition L=12,10,8,6,4 */
        {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            static constexpr int lens[5] = {12, 10, 8, 6, 4};
            for (int li = 0; li < 5; ++li) {
                int L = lens[li];
                if (pos >= static_cast<size_t>(L)) {
                    uint8_t rev_byte[16];
                    int n_roles = 0;
                    uint64_t rk = stabilizer_role_hash(h + pos - L, L, rev_byte, n_roles);
                    const CompactCounts *cc = role_trans.find(rk);
                    if (cc && cc->total > 0) {
                        std::memset(ptr_scores, 0, 256 * sizeof(double));
                        for (int i = 0; i < cc->n_syms; ++i) {
                            uint8_t rid = cc->syms[i];
                            if (rid < n_roles) {
                                uint8_t bval = rev_byte[rid];
                                if (ptr_scores[bval] == 0.0) n_ptr_syms++;
                                ptr_scores[bval] += static_cast<double>(cc->cnts[i]);
                            }
                        }
                        if (n_ptr_syms > 0) {
                            if (prof) prof->stabilizer_ms += elapsed_ms(t0);
                            h_ptr = (n_ptr_syms == 1) ? 0.45 : 1.6;
                            return MECH_RT;
                        }
                    }
                }
            }
            if (prof) prof->stabilizer_ms += elapsed_ms(t0);
        }

        return MECH_NONE;
    }

    /* Full single-step probability distribution (supports FP64 / FP32 / BF16_SIM & CoherentPhaseMix) */
    double predict_step_dist(
        const StreamState &st,
        int32_t online,
        int32_t coherent_mix,
        int32_t precision_mode,
        double out_dist[256],
        double &out_alpha,
        MechId &out_mech,
        double &out_p_lit_ref,
        double &out_p_ptr_ref,
        uint8_t target_byte,
        uint64_t &underflows,
        OmegaRunStats *prof
    ) const {
        double p_lit[256];
        double h_lit = 7.8;
        int lit_cnt = 0, lit_order = 0;
        {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            ppmd_predict_dist(st.history.data(), st.history.size(), p_lit, h_lit, lit_cnt, lit_order);
            if (prof) prof->ppmd_ms += elapsed_ms(t0);
        }

        double ptr_scores[256];
        int n_ptr = 0;
        double h_ptr = 8.0;
        out_mech = pointer_predict(st, ptr_scores, n_ptr, h_ptr, prof);
        out_p_lit_ref = p_lit[target_byte];
        out_p_ptr_ref = 1.0 / 256.0;

        if (out_mech == MECH_NONE || n_ptr == 0) {
            out_alpha = 0.0;
            std::memcpy(out_dist, p_lit, 256 * sizeof(double));
            return out_dist[target_byte];
        }

        auto t0 = prof ? Clock::now() : Clock::time_point{};
        double tot_s = 0.0;
        for (int i = 0; i < 256; ++i) tot_s += ptr_scores[i];
        int rem_n = std::max(1, 256 - n_ptr);
        double p_bg = 0.03 / static_cast<double>(rem_n);
        double p_ptr[256];
        for (int i = 0; i < 256; ++i) {
            p_ptr[i] = (ptr_scores[i] > 0.0) ? (0.97 * (ptr_scores[i] / tot_s)) : p_bg;
        }
        out_p_ptr_ref = p_ptr[target_byte];

        /* MDL-Bayes Gate */
        double base_odds = online ? st.online_mech_odds[out_mech] : mech_log_odds[out_mech];
        double delta_h = std::max(-4.0, std::min(6.0, h_lit - h_ptr));
        int ex_len = (out_mech == MECH_EX4) ? 4 : ((out_mech == MECH_EX3) ? 3 : ((out_mech == MECH_EX2) ? 2 : 0));
        bool longer_ex = (ex_len > lit_order) && (lit_order <= 1) && (h_ptr < 1.5);
        double oov_boost = ((lit_cnt == 0 && h_ptr < 2.5) || (longer_ex && !online) || (out_mech == MECH_ATQ)) ? 4.5 : 0.0;
        double eff_base = (oov_boost == 0.0) ? base_odds : std::max(base_odds, -0.5);
        double logit = std::max(-18.0, std::min(18.0, eff_base + oov_boost + 0.35 * delta_h));
        out_alpha = 1.0 / (1.0 + std::exp(-logit));

        if (coherent_mix && out_alpha > 1e-4) {
            if (precision_mode == OMEGA_PREC_FP32) {
                float wl = std::sqrt(static_cast<float>(1.0 - out_alpha));
                float wp = std::sqrt(static_cast<float>(out_alpha));
                float sum = 0.0f;
                float sq[256];
                for (int i = 0; i < 256; ++i) {
                    float pl = static_cast<float>(p_lit[i]);
                    float pp = static_cast<float>(p_ptr[i]);
                    if (pl == 0.0f) underflows++;
                    float psi = wl * std::sqrt(pl) + wp * std::sqrt(pp);
                    sq[i] = psi * psi;
                    sum += sq[i];
                }
                float inv_s = 1.0f / (sum > 1e-20f ? sum : 1.0f);
                for (int i = 0; i < 256; ++i) out_dist[i] = std::max(static_cast<double>(sq[i] * inv_s), 1e-12);
            } else if (precision_mode == OMEGA_PREC_BF16_SIM) {
                float wl = round_bf16(std::sqrt(static_cast<float>(1.0 - out_alpha)));
                float wp = round_bf16(std::sqrt(static_cast<float>(out_alpha)));
                float sum = 0.0f;
                float sq[256];
                for (int i = 0; i < 256; ++i) {
                    float pl = round_bf16(static_cast<float>(p_lit[i]));
                    float pp = round_bf16(static_cast<float>(p_ptr[i]));
                    if (pl == 0.0f) underflows++;
                    float psi = round_bf16(wl * std::sqrt(pl) + wp * std::sqrt(pp));
                    sq[i] = psi * psi;
                    sum += sq[i];
                }
                float inv_s = 1.0f / (sum > 1e-20f ? sum : 1.0f);
                for (int i = 0; i < 256; ++i) out_dist[i] = std::max(static_cast<double>(sq[i] * inv_s), 1e-12);
            } else {
                double wl = std::sqrt(1.0 - out_alpha);
                double wp = std::sqrt(out_alpha);
                double sum = 0.0;
                for (int i = 0; i < 256; ++i) {
                    double psi = wl * std::sqrt(p_lit[i]) + wp * std::sqrt(p_ptr[i]);
                    out_dist[i] = psi * psi;
                    sum += out_dist[i];
                }
                double inv_s = 1.0 / (sum > 1e-30 ? sum : 1.0);
                for (int i = 0; i < 256; ++i) out_dist[i] = std::max(out_dist[i] * inv_s, 1e-12);
            }
        } else {
            double om = 1.0 - out_alpha;
            for (int i = 0; i < 256; ++i) {
                out_dist[i] = std::max(om * p_lit[i] + out_alpha * p_ptr[i], 1e-12);
            }
        }
        if (prof) prof->gate_mix_ms += elapsed_ms(t0);
        return out_dist[target_byte];
    }

    void advance_stream(StreamState &st, uint8_t b, bool update_model, OmegaRunStats *prof) {
        const size_t pos = st.history.size();
        if (update_model) {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            ppmd_update(st.history.data(), pos, b);
            if (prof) prof->ppmd_ms += elapsed_ms(t0);

            t0 = prof ? Clock::now() : Clock::time_point{};
            static constexpr int lens[5] = {4, 6, 8, 10, 12};
            for (int li = 0; li < 5; ++li) {
                int L = lens[li];
                if (pos >= static_cast<size_t>(L)) {
                    uint8_t rev_byte[16];
                    int n_roles = 0;
                    uint64_t rk = stabilizer_role_hash(st.history.data() + pos - L, L, rev_byte, n_roles);
                    for (int r = 0; r < n_roles; ++r) {
                        if (rev_byte[r] == b) {
                            CompactCounts *cc = role_trans.get_or_insert(rk);
                            if (cc) cc->add(static_cast<uint8_t>(r));
                            break;
                        }
                    }
                }
            }
            if (prof) prof->stabilizer_ms += elapsed_ms(t0);

            t0 = prof ? Clock::now() : Clock::time_point{};
            if (pos >= 6) {
                uint64_t dk = fnv1a_bytes(st.history.data() + pos - 3, 3);
                size_t lo = (pos > 32) ? (pos - 32) : 3;
                for (size_t p = pos - 4; p >= lo; --p) {
                    if (st.history[p] == b) {
                        uint64_t sk = fnv1a_bytes(st.history.data() + p - 3, 3);
                        if (sk != dk) {
                            CrossAnchorVal *cv = cross_anchor.get_or_insert(dk);
                            if (cv) cv->add(sk);
                        }
                        break;
                    }
                    if (p == lo) break;
                }
            }
            if (prof) prof->anchor_ms += elapsed_ms(t0);
        }

        auto t0 = prof ? Clock::now() : Clock::time_point{};
        st.history.push_back(b);
        for (int L = 2; L <= 4; ++L) {
            if (pos >= static_cast<size_t>(L)) {
                uint64_t k = fnv1a_bytes(st.history.data() + pos - L, static_cast<size_t>(L));
                AnchorRing *ar = st.exact_anchor.get_or_insert(k);
                if (ar) ar->push(static_cast<uint32_t>(pos));
            }
        }
        if (prof) prof->anchor_ms += elapsed_ms(t0);

        if (cfg.use_atq) {
            auto ta = prof ? Clock::now() : Clock::time_point{};
            st.atq.step(b);
            if (prof) prof->atq_ms += elapsed_ms(ta);
        }
    }
};

/* ---------------- C ABI Implementation ---------------- */

extern "C" {

void omega_abi_version(int32_t *major, int32_t *minor) {
    if (major) *major = OMEGA_ABI_VERSION_MAJOR;
    if (minor) *minor = OMEGA_ABI_VERSION_MINOR;
}

void omega_default_config(OmegaConfig *cfg) {
    if (!cfg) return;
    cfg->max_order = 5;
    cfg->max_contexts = 16384;
    cfg->window_size = 512;
    cfg->max_atq_edges = 512;
    cfg->max_memory_bytes = 64LL * 1024 * 1024;
    cfg->max_ops = 100000000LL;
    cfg->use_atq = 1;
    cfg->use_coherent_mix = 0;
}

OmegaStatus omega_engine_create(const OmegaConfig *cfg, OmegaEngine **out_eng) {
    if (!cfg || !out_eng) return OMEGA_ERR_NULL_ARG;
    if (cfg->max_order < 1 || cfg->max_order > 8 ||
        cfg->max_contexts < 16 || cfg->window_size < 16 ||
        cfg->max_atq_edges <= 0 || cfg->max_memory_bytes <= 0 || cfg->max_ops <= 0) {
        return OMEGA_ERR_INVALID_BUDGET;
    }
    auto *eng = new OmegaEngine();
    eng->cfg = *cfg;
    eng->ppmd_tables.resize(static_cast<size_t>(cfg->max_order + 1));
    for (int L = 1; L <= cfg->max_order; ++L) {
        eng->ppmd_tables[L].init(static_cast<uint32_t>(cfg->max_contexts));
    }
    eng->role_trans.init(static_cast<uint32_t>(std::min(cfg->max_contexts, 16384)));
    eng->cross_anchor.init(static_cast<uint32_t>(std::min(cfg->max_contexts / 2, 8192)));
    eng->mech_log_odds[MECH_ATQ] = 1.2;
    eng->mech_log_odds[MECH_EX4] = -0.5;
    eng->mech_log_odds[MECH_EX3] = -1.0;
    eng->mech_log_odds[MECH_EX2] = -2.2;
    eng->mech_log_odds[MECH_CA]  = -0.5;
    eng->mech_log_odds[MECH_RT]  = -0.8;
    eng->stream.init(cfg->window_size, cfg->max_atq_edges, eng->mech_log_odds);

    uint64_t m = eng->compute_mem_bytes();
    if (m > static_cast<uint64_t>(cfg->max_memory_bytes)) {
        delete eng;
        return OMEGA_ERR_BUDGET_EXCEEDED;
    }
    eng->peak_mem_bytes = m;
    *out_eng = eng;
    return OMEGA_OK;
}

void omega_engine_destroy(OmegaEngine *eng) {
    delete eng;
}

void omega_engine_reset_stream(OmegaEngine *eng) {
    if (!eng) return;
    eng->stream.init(eng->cfg.window_size, eng->cfg.max_atq_edges, eng->mech_log_odds);
}

OmegaStatus omega_engine_train(
    OmegaEngine *eng,
    const uint8_t *data,
    size_t len,
    OmegaRunStats *out_stats
) {
    if (!eng || (!data && len > 0)) return OMEGA_ERR_NULL_ARG;
    OmegaRunStats st{};
    auto t0 = Clock::now();
    omega_engine_reset_stream(eng);
    double dist[256];
    uint64_t uf = 0;

    for (size_t i = 0; i < len; ++i) {
        if (static_cast<int64_t>(st.ops_executed) >= eng->cfg.max_ops) return OMEGA_ERR_BUDGET_EXCEEDED;
        double alpha = 0.0, pl = 0.0, pp = 0.0;
        MechId mech = MECH_NONE;
        eng->predict_step_dist(eng->stream, 0, 0, OMEGA_PREC_FP64, dist, alpha, mech, pl, pp, data[i], uf, &st);
        if (mech != MECH_NONE) {
            double ld = std::max(-4.0, std::min(4.0, std::log(std::max(pp, 1e-9)) - std::log(std::max(pl, 1e-9))));
            eng->mech_log_odds[mech] = std::max(-6.0, std::min(6.0, eng->mech_log_odds[mech] + 0.04 * ld));
        }
        eng->advance_stream(eng->stream, data[i], true, &st);
        st.ops_executed += 12;
    }

    st.wall_ms = elapsed_ms(t0);
    st.bytes_processed = len;
    st.current_mem_bytes = eng->compute_mem_bytes();
    eng->peak_mem_bytes = std::max(eng->peak_mem_bytes, st.current_mem_bytes);
    st.peak_mem_bytes = eng->peak_mem_bytes;
    st.atq_edge_caps_hit = eng->stream.atq.caps_hit;
    for (const auto &t : eng->ppmd_tables) st.evictions += t.evictions;
    st.evictions += eng->role_trans.evictions + eng->cross_anchor.evictions;
    if (out_stats) *out_stats = st;
    return OMEGA_OK;
}

OmegaStatus omega_engine_eval_bpc(
    OmegaEngine *eng,
    const uint8_t *data,
    size_t len,
    int32_t online,
    int32_t coherent_mix,
    int32_t precision_mode,
    OmegaEvalResult *out_res
) {
    if (!eng || !out_res || (!data && len > 0)) return OMEGA_ERR_NULL_ARG;
    OmegaEvalResult res{};
    auto t0 = Clock::now();
    omega_engine_reset_stream(eng);
    double dist[256];
    double bits = 0.0;
    double alpha_sum = 0.0;

    for (size_t i = 0; i < len; ++i) {
        double alpha = 0.0, pl = 0.0, pp = 0.0;
        MechId mech = MECH_NONE;
        double p = eng->predict_step_dist(
            eng->stream, online, coherent_mix, precision_mode,
            dist, alpha, mech, pl, pp, data[i], res.tail_underflows, &res.stats
        );
        bits -= std::log2(std::max(p, 1e-12));
        alpha_sum += alpha;
        if (online && mech != MECH_NONE) {
            double ld = std::max(-4.0, std::min(4.0, std::log(std::max(pp, 1e-9)) - std::log(std::max(pl, 1e-9))));
            eng->stream.online_mech_odds[mech] = std::max(-6.0, std::min(6.0, eng->stream.online_mech_odds[mech] + 0.08 * ld));
        }
        eng->advance_stream(eng->stream, data[i], online != 0, &res.stats);
        res.stats.ops_executed += 12;
    }

    res.bpc = (len > 0) ? (bits / static_cast<double>(len)) : 0.0;
    res.mean_alpha = (len > 0) ? (alpha_sum / static_cast<double>(len)) : 0.0;
    res.stats.wall_ms = elapsed_ms(t0);
    res.stats.bytes_processed = len;
    res.stats.current_mem_bytes = eng->compute_mem_bytes();
    eng->peak_mem_bytes = std::max(eng->peak_mem_bytes, res.stats.current_mem_bytes);
    res.stats.peak_mem_bytes = eng->peak_mem_bytes;
    res.stats.atq_edge_caps_hit = eng->stream.atq.caps_hit;
    *out_res = res;
    return OMEGA_OK;
}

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
) {
    if (!base_eng || !streams || !lens || !out_bpcs) return OMEGA_ERR_NULL_ARG;
    int32_t nt = std::max<int32_t>(1, std::min<int32_t>(num_threads, static_cast<int32_t>(batch_size)));
    auto t0 = Clock::now();
    uint64_t total_bytes = 0;
    for (size_t i = 0; i < batch_size; ++i) total_bytes += lens[i];

    auto worker = [&](int32_t tid) {
        StreamState local_st;
        double dist[256];
        uint64_t uf = 0;
        for (size_t bi = static_cast<size_t>(tid); bi < batch_size; bi += static_cast<size_t>(nt)) {
            local_st.init(base_eng->cfg.window_size, base_eng->cfg.max_atq_edges, base_eng->mech_log_odds);
            const uint8_t *data = streams[bi];
            size_t len = lens[bi];
            double bits = 0.0;
            for (size_t i = 0; i < len; ++i) {
                double alpha = 0.0, pl = 0.0, pp = 0.0;
                MechId mech = MECH_NONE;
                double p = base_eng->predict_step_dist(
                    local_st, 0, coherent_mix, precision_mode,
                    dist, alpha, mech, pl, pp, data[i], uf, nullptr
                );
                bits -= std::log2(std::max(p, 1e-12));
                /* Const-safe stream-only advance */
                size_t pos = local_st.history.size();
                local_st.history.push_back(data[i]);
                for (int L = 2; L <= 4; ++L) {
                    if (pos >= static_cast<size_t>(L)) {
                        uint64_t k = fnv1a_bytes(local_st.history.data() + pos - L, static_cast<size_t>(L));
                        AnchorRing *ar = local_st.exact_anchor.get_or_insert(k);
                        if (ar) ar->push(static_cast<uint32_t>(pos));
                    }
                }
                if (base_eng->cfg.use_atq) local_st.atq.step(data[i]);
            }
            out_bpcs[bi] = (len > 0) ? (bits / static_cast<double>(len)) : 0.0;
        }
    };

    if (nt == 1) {
        worker(0);
    } else {
        std::vector<std::thread> threads;
        threads.reserve(static_cast<size_t>(nt));
        for (int32_t t = 0; t < nt; ++t) threads.emplace_back(worker, t);
        for (auto &th : threads) th.join();
    }

    if (out_stats) {
        OmegaRunStats st{};
        st.wall_ms = elapsed_ms(t0);
        st.bytes_processed = total_bytes;
        st.current_mem_bytes = base_eng->compute_mem_bytes();
        st.peak_mem_bytes = base_eng->peak_mem_bytes;
        *out_stats = st;
    }
    return OMEGA_OK;
}

OmegaStatus omega_engine_rollout(
    OmegaEngine *eng,
    const uint8_t *prompt,
    size_t prompt_len,
    size_t rollout_len,
    int32_t coherent_mix,
    uint8_t *out_bytes
) {
    if (!eng || !prompt || !out_bytes) return OMEGA_ERR_NULL_ARG;
    omega_engine_reset_stream(eng);
    for (size_t i = 0; i < prompt_len; ++i) {
        eng->advance_stream(eng->stream, prompt[i], false, nullptr);
    }
    double dist[256];
    uint64_t uf = 0;
    for (size_t step = 0; step < rollout_len; ++step) {
        double alpha = 0.0, pl = 0.0, pp = 0.0;
        MechId mech = MECH_NONE;
        eng->predict_step_dist(eng->stream, 0, coherent_mix, OMEGA_PREC_FP64, dist, alpha, mech, pl, pp, 0, uf, nullptr);
        uint8_t best_b = 0;
        double best_p = -1.0;
        for (int b = 0; b < 256; ++b) {
            if (dist[b] > best_p) {
                best_p = dist[b];
                best_b = static_cast<uint8_t>(b);
            }
        }
        out_bytes[step] = best_b;
        eng->advance_stream(eng->stream, best_b, false, nullptr);
    }
    return OMEGA_OK;
}

} /* extern "C" */

/* Bit-exact binary checkpoint serialization */
static constexpr uint32_t CKPT_MAGIC = 0x4F4D4732U; /* "OMG2" */

template <typename ValT>
static void write_flat_map(std::ofstream &os, const FlatHashMap<ValT> &m) {
    uint32_t sz = static_cast<uint32_t>(m.slots.size());
    os.write(reinterpret_cast<const char *>(&sz), sizeof(sz));
    os.write(reinterpret_cast<const char *>(&m.count), sizeof(m.count));
    os.write(reinterpret_cast<const char *>(&m.max_entries), sizeof(m.max_entries));
    os.write(reinterpret_cast<const char *>(m.slots.data()), static_cast<std::streamsize>(sz * sizeof(typename FlatHashMap<ValT>::Slot)));
}

template <typename ValT>
static bool read_flat_map(std::ifstream &is, FlatHashMap<ValT> &m) {
    uint32_t sz = 0;
    is.read(reinterpret_cast<char *>(&sz), sizeof(sz));
    is.read(reinterpret_cast<char *>(&m.count), sizeof(m.count));
    is.read(reinterpret_cast<char *>(&m.max_entries), sizeof(m.max_entries));
    if (!is || sz == 0 || (sz & (sz - 1)) != 0) return false;
    m.slots.resize(sz);
    m.mask = sz - 1;
    is.read(reinterpret_cast<char *>(m.slots.data()), static_cast<std::streamsize>(sz * sizeof(typename FlatHashMap<ValT>::Slot)));
    return static_cast<bool>(is);
}

extern "C" {

OmegaStatus omega_engine_save_checkpoint(const OmegaEngine *eng, const char *path) {
    if (!eng || !path) return OMEGA_ERR_NULL_ARG;
    std::ofstream os(path, std::ios::binary);
    if (!os) return OMEGA_ERR_IO;
    uint32_t magic = CKPT_MAGIC;
    os.write(reinterpret_cast<const char *>(&magic), sizeof(magic));
    os.write(reinterpret_cast<const char *>(&eng->cfg), sizeof(eng->cfg));
    os.write(reinterpret_cast<const char *>(eng->unigram), sizeof(eng->unigram));
    os.write(reinterpret_cast<const char *>(&eng->total_u), sizeof(eng->total_u));
    os.write(reinterpret_cast<const char *>(eng->mech_log_odds), sizeof(eng->mech_log_odds));
    for (int L = 1; L <= eng->cfg.max_order; ++L) {
        write_flat_map(os, eng->ppmd_tables[L]);
    }
    write_flat_map(os, eng->role_trans);
    write_flat_map(os, eng->cross_anchor);
    return os ? OMEGA_OK : OMEGA_ERR_IO;
}

OmegaStatus omega_engine_load_checkpoint(const char *path, OmegaEngine **out_eng) {
    if (!path || !out_eng) return OMEGA_ERR_NULL_ARG;
    std::ifstream is(path, std::ios::binary);
    if (!is) return OMEGA_ERR_IO;
    uint32_t magic = 0;
    is.read(reinterpret_cast<char *>(&magic), sizeof(magic));
    if (!is || magic != CKPT_MAGIC) return OMEGA_ERR_CORRUPT_CKPT;

    OmegaConfig cfg{};
    is.read(reinterpret_cast<char *>(&cfg), sizeof(cfg));
    OmegaEngine *eng = nullptr;
    OmegaStatus st = omega_engine_create(&cfg, &eng);
    if (st != OMEGA_OK) return st;

    is.read(reinterpret_cast<char *>(eng->unigram), sizeof(eng->unigram));
    is.read(reinterpret_cast<char *>(&eng->total_u), sizeof(eng->total_u));
    is.read(reinterpret_cast<char *>(eng->mech_log_odds), sizeof(eng->mech_log_odds));
    for (int L = 1; L <= eng->cfg.max_order; ++L) {
        if (!read_flat_map(is, eng->ppmd_tables[L])) { delete eng; return OMEGA_ERR_CORRUPT_CKPT; }
    }
    if (!read_flat_map(is, eng->role_trans) || !read_flat_map(is, eng->cross_anchor)) {
        delete eng;
        return OMEGA_ERR_CORRUPT_CKPT;
    }
    omega_engine_reset_stream(eng);
    *out_eng = eng;
    return OMEGA_OK;
}

} /* extern "C" */

/* Arbitrary-precision signed BigInt for overflow-safe wide-integer fallback */
struct BigInt {
    int sign = 0; /* -1, 0, +1 */
    std::vector<uint64_t> limbs; /* little-endian base 2^64 */

    static BigInt from_i64(int64_t v) {
        BigInt r;
        if (v == 0) return r;
        r.sign = (v > 0) ? 1 : -1;
        uint64_t mag = (v > 0) ? static_cast<uint64_t>(v) : (static_cast<uint64_t>(-(v + 1)) + 1ULL);
        r.limbs.push_back(mag);
        return r;
    }

    void trim() {
        while (!limbs.empty() && limbs.back() == 0) limbs.pop_back();
        if (limbs.empty()) sign = 0;
    }

    static int cmp_mag(const BigInt &a, const BigInt &b) {
        if (a.limbs.size() != b.limbs.size()) return (a.limbs.size() < b.limbs.size()) ? -1 : 1;
        for (size_t i = a.limbs.size(); i-- > 0;) {
            if (a.limbs[i] != b.limbs[i]) return (a.limbs[i] < b.limbs[i]) ? -1 : 1;
        }
        return 0;
    }

    static std::vector<uint64_t> add_mag(const std::vector<uint64_t> &a, const std::vector<uint64_t> &b) {
        size_t n = std::max(a.size(), b.size());
        std::vector<uint64_t> out(n, 0);
        unsigned __int128 carry = 0;
        for (size_t i = 0; i < n; ++i) {
            unsigned __int128 av = (i < a.size()) ? a[i] : 0;
            unsigned __int128 bv = (i < b.size()) ? b[i] : 0;
            unsigned __int128 s = av + bv + carry;
            out[i] = static_cast<uint64_t>(s);
            carry = s >> 64;
        }
        if (carry) out.push_back(static_cast<uint64_t>(carry));
        return out;
    }

    static std::vector<uint64_t> sub_mag(const std::vector<uint64_t> &a, const std::vector<uint64_t> &b) {
        std::vector<uint64_t> out(a.size(), 0);
        unsigned __int128 borrow = 0;
        for (size_t i = 0; i < a.size(); ++i) {
            unsigned __int128 av = a[i];
            unsigned __int128 bv = ((i < b.size()) ? static_cast<unsigned __int128>(b[i]) : 0) + borrow;
            if (av >= bv) { out[i] = static_cast<uint64_t>(av - bv); borrow = 0; }
            else { out[i] = static_cast<uint64_t>((static_cast<unsigned __int128>(1) << 64) + av - bv); borrow = 1; }
        }
        return out;
    }

    static BigInt add(const BigInt &a, const BigInt &b) {
        if (a.sign == 0) return b;
        if (b.sign == 0) return a;
        BigInt r;
        if (a.sign == b.sign) {
            r.sign = a.sign;
            r.limbs = add_mag(a.limbs, b.limbs);
        } else {
            int c = cmp_mag(a, b);
            if (c == 0) return r;
            if (c > 0) { r.sign = a.sign; r.limbs = sub_mag(a.limbs, b.limbs); }
            else { r.sign = b.sign; r.limbs = sub_mag(b.limbs, a.limbs); }
        }
        r.trim();
        return r;
    }

    static BigInt sub(const BigInt &a, const BigInt &b) {
        BigInt nb = b;
        nb.sign = -nb.sign;
        return add(a, nb);
    }

    static BigInt mul(const BigInt &a, const BigInt &b) {
        BigInt r;
        if (a.sign == 0 || b.sign == 0) return r;
        r.sign = a.sign * b.sign;
        r.limbs.assign(a.limbs.size() + b.limbs.size(), 0);
        for (size_t i = 0; i < a.limbs.size(); ++i) {
            unsigned __int128 carry = 0;
            for (size_t j = 0; j < b.limbs.size(); ++j) {
                unsigned __int128 cur = static_cast<unsigned __int128>(a.limbs[i]) * b.limbs[j] + r.limbs[i + j] + carry;
                r.limbs[i + j] = static_cast<uint64_t>(cur);
                carry = cur >> 64;
            }
            r.limbs[i + b.limbs.size()] += static_cast<uint64_t>(carry);
        }
        r.trim();
        return r;
    }

    void rshift(int k) {
        if (sign == 0 || k <= 0) return;
        size_t word_shift = static_cast<size_t>(k / 64);
        int bit_shift = k % 64;
        if (word_shift >= limbs.size()) { limbs.clear(); sign = 0; return; }
        limbs.erase(limbs.begin(), limbs.begin() + static_cast<std::ptrdiff_t>(word_shift));
        if (bit_shift > 0) {
            uint64_t carry = 0;
            for (size_t i = limbs.size(); i-- > 0;) {
                uint64_t nxt = limbs[i] << (64 - bit_shift);
                limbs[i] = (limbs[i] >> bit_shift) | carry;
                carry = nxt;
            }
        }
        trim();
    }
};

extern "C" {

OmegaStatus omega_wide_int_fwht_contract(
    const int64_t *A_in,
    const int64_t *B_in,
    int32_t k,
    uint64_t *out_limbs,
    size_t max_limbs,
    size_t *out_n_limbs,
    int32_t *out_sign,
    int32_t *out_used_bigint_fallback
) {
    if (!A_in || !B_in || !out_limbs || !out_n_limbs || !out_sign || !out_used_bigint_fallback || k < 0 || k > 20) {
        return OMEGA_ERR_NULL_ARG;
    }
    const size_t N = static_cast<size_t>(1) << k;
    /* Conservative overflow check for __int128:
     * After FWHT, |hat_A| <= N * max(|A|), |hat_B| <= N * max(|B|),
     * sum |hat_A * hat_B| <= N^3 * max(|A|) * max(|B|).
     * Safe in signed __int128 if 3*k + bits(maxA) + bits(maxB) < 126. */
    uint64_t maxA = 0, maxB = 0;
    for (size_t i = 0; i < N; ++i) {
        uint64_t aa = (A_in[i] >= 0) ? static_cast<uint64_t>(A_in[i]) : (static_cast<uint64_t>(-(A_in[i] + 1)) + 1ULL);
        uint64_t bb = (B_in[i] >= 0) ? static_cast<uint64_t>(B_in[i]) : (static_cast<uint64_t>(-(B_in[i] + 1)) + 1ULL);
        if (aa > maxA) maxA = aa;
        if (bb > maxB) maxB = bb;
    }
    int bitsA = (maxA == 0) ? 0 : (64 - __builtin_clzll(maxA));
    int bitsB = (maxB == 0) ? 0 : (64 - __builtin_clzll(maxB));
    bool safe_i128 = (3 * k + bitsA + bitsB) < 125;

    if (safe_i128) {
        *out_used_bigint_fallback = 0;
        std::vector<__int128> A(N), B(N);
        for (size_t i = 0; i < N; ++i) { A[i] = A_in[i]; B[i] = B_in[i]; }
        for (size_t h = 1; h < N; h <<= 1) {
            for (size_t i = 0; i < N; i += (h << 1)) {
                for (size_t j = i; j < i + h; ++j) {
                    __int128 u = A[j], v = A[j + h]; A[j] = u + v; A[j + h] = u - v;
                    __int128 ub = B[j], vb = B[j + h]; B[j] = ub + vb; B[j + h] = ub - vb;
                }
            }
        }
        __int128 dot = 0;
        for (size_t i = 0; i < N; ++i) dot += A[i] * B[i];
        __int128 res = dot >> k;
        if (res == 0) { *out_sign = 0; *out_n_limbs = 0; return OMEGA_OK; }
        *out_sign = (res > 0) ? 1 : -1;
        unsigned __int128 mag = (res > 0) ? static_cast<unsigned __int128>(res) : static_cast<unsigned __int128>(-res);
        uint64_t lo = static_cast<uint64_t>(mag);
        uint64_t hi = static_cast<uint64_t>(mag >> 64);
        size_t nl = (hi > 0) ? 2 : 1;
        if (nl > max_limbs) return OMEGA_ERR_OVERFLOW_BUFFER;
        out_limbs[0] = lo;
        if (hi > 0) out_limbs[1] = hi;
        *out_n_limbs = nl;
        return OMEGA_OK;
    } else {
        /* Exact arbitrary-precision BigInt fallback (ZERO silent overflow!) */
        *out_used_bigint_fallback = 1;
        std::vector<BigInt> A(N), B(N);
        for (size_t i = 0; i < N; ++i) { A[i] = BigInt::from_i64(A_in[i]); B[i] = BigInt::from_i64(B_in[i]); }
        for (size_t h = 1; h < N; h <<= 1) {
            for (size_t i = 0; i < N; i += (h << 1)) {
                for (size_t j = i; j < i + h; ++j) {
                    BigInt u = A[j], v = A[j + h]; A[j] = BigInt::add(u, v); A[j + h] = BigInt::sub(u, v);
                    BigInt ub = B[j], vb = B[j + h]; B[j] = BigInt::add(ub, vb); B[j + h] = BigInt::sub(ub, vb);
                }
            }
        }
        BigInt dot;
        for (size_t i = 0; i < N; ++i) dot = BigInt::add(dot, BigInt::mul(A[i], B[i]));
        dot.rshift(k);
        *out_sign = dot.sign;
        if (dot.limbs.size() > max_limbs) return OMEGA_ERR_OVERFLOW_BUFFER;
        for (size_t i = 0; i < dot.limbs.size(); ++i) out_limbs[i] = dot.limbs[i];
        *out_n_limbs = dot.limbs.size();
        return OMEGA_OK;
    }
}

} /* extern "C" */
