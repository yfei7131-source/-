/*
 * PROJECT OMEGA-H / H00-03-R1:
 * C++17 Computing Engine v2.1 — Root-Cause Semantic Fixes Targeting Unmodified
 * Original `rounds/gen18/src/omega_uqm_gen18.py` (commit a1ce15fc).
 *
 * Explicit Semantic Fixes Applied vs H00-03 v2.0:
 *   1. BoundedATQ:
 *      - Removed unauthorized `_is_clause_break` (only b == 10 '\n' resets episode).
 *      - Non-sticky `ambig`: when same (sep, src) is re-observed, `ambig = (prev_in_window && prev_dst != tok)`
 *        and `dst = tok` (recovers cleanly if consistent; flags ambiguity on conflict).
 *      - `step_pos` monotonic across episodes (not reset on '\n'); pruning driven by `step()`.
 *   2. CausalSpanMemory (CASM):
 *      - Preserves insertion-order tie-breaking (first inserted wins ties, matching Python `max(dict.items(), key=...)`).
 *   3. FastStrongPPMD & Stabilizer Role Quotient:
 *      - Uses exact byte-string keys (`std::string`) instead of 64-bit hashes (zero hash collision risk).
 *   4. OmegaUQMGen18 Priors & Online State:
 *      - `mech_log_odds["casm_span"] = 1.5` (fixed from H00-03's 1.2).
 *      - `online_mech_odds` initialized empty with fallback to `mech_log_odds`.
 */

#include "omega_engine_abi_v2_r1.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <deque>
#include <fstream>
#include <limits>
#include <list>
#include <string>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;

inline double elapsed_ms(Clock::time_point t0) {
    return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

inline bool is_var_byte(uint8_t b) {
    return (b >= 65 && b <= 90) || (b >= 97 && b <= 122) || (b >= 48 && b <= 57) || (b == 95);
}

inline float round_bf16(float x) {
    uint32_t u;
    std::memcpy(&u, &x, sizeof(u));
    u = (u + 0x7FFFU + ((u >> 16) & 1U)) & 0xFFFF0000U;
    float out;
    std::memcpy(&out, &u, sizeof(out));
    return out;
}

/* Exact lossless sparse symbol counts preserving insertion order */
struct ExactCountsR1 {
    std::vector<std::pair<uint8_t, uint32_t>> items;
    uint32_t total = 0;

    inline bool add(uint8_t sym) {
        for (auto &kv : items) {
            if (kv.first == sym) { kv.second++; total++; return true; }
        }
        items.emplace_back(sym, 1U);
        total++;
        return false;
    }
};

/* Insertion-order-preserving count vector (matches Python dict iteration order for max() tie-breaks) */
template <typename KeyT>
struct OrderedCounts {
    std::vector<std::pair<KeyT, uint32_t>> items;
    uint32_t total = 0;

    inline void inc(const KeyT &k) {
        for (auto &kv : items) {
            if (kv.first == k) { kv.second++; total++; return; }
        }
        items.emplace_back(k, 1U);
        total++;
    }

    inline bool argmax_first_tie(KeyT &out_k, uint32_t &out_cnt) const {
        if (items.empty()) return false;
        out_k = items[0].first;
        out_cnt = items[0].second;
        for (size_t i = 1; i < items.size(); ++i) {
            if (items[i].second > out_cnt) { /* strict > preserves first-inserted tie break! */
                out_cnt = items[i].second;
                out_k = items[i].first;
            }
        }
        return true;
    }
};

template <typename KeyT, typename ValT>
struct ExactLRUMapR1 {
    using ListType = std::list<std::pair<KeyT, ValT>>;
    ListType lru_list;
    std::unordered_map<KeyT, typename ListType::iterator> index;
    size_t max_entries = 16384;
    uint64_t evictions = 0;

    void init(size_t cap) {
        lru_list.clear();
        index.clear();
        max_entries = std::max<size_t>(16, cap);
        index.reserve(std::min<size_t>(max_entries, 32768));
        evictions = 0;
    }

    const ValT *find_const(const KeyT &k) const {
        auto it = index.find(k);
        return (it == index.end()) ? nullptr : &it->second->second;
    }

    ValT &get_or_insert(const KeyT &k) {
        auto it = index.find(k);
        if (it != index.end()) {
            lru_list.splice(lru_list.end(), lru_list, it->second);
            return it->second->second;
        }
        if (index.size() >= max_entries && !lru_list.empty()) {
            index.erase(lru_list.front().first);
            lru_list.pop_front();
            ++evictions;
        }
        lru_list.emplace_back(k, ValT{});
        auto lit = std::prev(lru_list.end());
        index[k] = lit;
        return lit->second;
    }

    uint64_t approx_mem_bytes() const {
        return static_cast<uint64_t>(index.size()) * (sizeof(KeyT) + sizeof(ValT) + 48ULL);
    }
};

/* Original Gen-18 BoundedATQ Semantics (ONLY '\n' resets episode; non-sticky ambig) */
struct BoundedATQ_R1 {
    int32_t max_window = 512;
    int32_t max_edges = 256;
    int32_t step_pos = 0;
    uint64_t caps_hit = 0;
    uint64_t ambig_abstentions = 0;

    struct EdgeVal {
        std::string dst;
        int32_t pos = 0;
        bool ambig = false;
    };

    /* Exact byte key: 1-byte sep + src_token bytes (zero hash collision) */
    std::list<std::pair<std::string, EdgeVal>> edge_list;
    std::unordered_map<std::string, std::list<std::pair<std::string, EdgeVal>>::iterator> edge_map;

    std::string cur_tok;
    std::string prev_tok;
    int prev_sep = -1;

    void reset_all() {
        edge_list.clear();
        edge_map.clear();
        cur_tok.clear();
        prev_tok.clear();
        prev_sep = -1;
        step_pos = 0;
    }

    void reset_episode_keep_step() {
        edge_list.clear();
        edge_map.clear();
        cur_tok.clear();
        prev_tok.clear();
        prev_sep = -1;
    }

    static inline std::string make_key(uint8_t sep, const std::string &src) {
        std::string k;
        k.reserve(1 + src.size());
        k.push_back(static_cast<char>(sep));
        k.append(src);
        return k;
    }

    inline void prune() {
        while (!edge_list.empty()) {
            bool expired = (edge_list.front().second.pos < step_pos - max_window);
            bool over_cap = (static_cast<int32_t>(edge_map.size()) > max_edges);
            if (!expired && !over_cap) break;
            if (over_cap) ++caps_hit;
            edge_map.erase(edge_list.front().first);
            edge_list.pop_front();
        }
    }

    inline void step(uint8_t b) {
        ++step_pos;
        if (b == 10) {
            reset_episode_keep_step();
            return;
        }
        if (is_var_byte(b)) {
            if (cur_tok.size() < 32) cur_tok.push_back(static_cast<char>(b));
            return;
        }
        /* Any non-var byte (except '\n') is a normal separator in original Gen-18! */
        if (!cur_tok.empty()) {
            if (!prev_tok.empty() && prev_sep >= 0) {
                std::string k = make_key(static_cast<uint8_t>(prev_sep), prev_tok);
                bool amb = false;
                auto it = edge_map.find(k);
                if (it != edge_map.end()) {
                    const EdgeVal &prev_ev = it->second->second;
                    if (prev_ev.pos >= step_pos - max_window && prev_ev.dst != cur_tok) {
                        amb = true;
                    }
                    it->second->second = EdgeVal{cur_tok, step_pos, amb};
                    edge_list.splice(edge_list.end(), edge_list, it->second);
                } else {
                    edge_list.emplace_back(k, EdgeVal{cur_tok, step_pos, false});
                    edge_map[k] = std::prev(edge_list.end());
                }
                prune();
            }
            prev_tok = cur_tok;
            cur_tok.clear();
        }
        prev_sep = static_cast<int>(b);
    }

    /* Returns: 0 = no match, 1 = confident prediction, -1 = ambiguous abstention */
    inline int query(uint8_t &out_byte, double &out_score) const {
        if (prev_tok.empty() || prev_sep < 0) return 0;
        std::string k = make_key(static_cast<uint8_t>(prev_sep), prev_tok);
        auto it = edge_map.find(k);
        if (it == edge_map.end()) return 0;
        const EdgeVal &ev = it->second->second;
        if (ev.ambig) return -1;
        if (ev.dst.empty()) return 0;

        if (cur_tok.empty()) {
            out_byte = static_cast<uint8_t>(ev.dst[0]);
            out_score = 100.0;
            return 1;
        }
        if (cur_tok.size() < ev.dst.size() && std::memcmp(cur_tok.data(), ev.dst.data(), cur_tok.size()) == 0) {
            out_byte = static_cast<uint8_t>(ev.dst[cur_tok.size()]);
            out_score = 100.0;
            return 1;
        }
        if (cur_tok == ev.dst) {
            std::string nk = make_key(static_cast<uint8_t>(prev_sep), ev.dst);
            auto nit = edge_map.find(nk);
            if (nit != edge_map.end() && !nit->second->second.ambig) {
                out_byte = static_cast<uint8_t>(prev_sep);
                out_score = 90.0;
                return 1;
            }
        }
        return 0;
    }
};

/* Original Gen-18 CausalSpanMemory (insertion-order tie-breaking) */
struct CASMLearnedR1 {
    ExactLRUMapR1<uint32_t, OrderedCounts<uint32_t>> span_bind;
    ExactLRUMapR1<uint32_t, OrderedCounts<uint8_t>> span_term;

    void init(size_t max_bindings) {
        span_bind.init(max_bindings);
        span_term.init(max_bindings);
    }

    static inline uint32_t pack3(const uint8_t *p) {
        return (static_cast<uint32_t>(p[0]) << 16) | (static_cast<uint32_t>(p[1]) << 8) | static_cast<uint32_t>(p[2]);
    }
};

struct CASMEpisodeR1 {
    int32_t max_spans = 64;
    std::deque<std::pair<uint32_t, std::string>> ep_spans;
    std::unordered_map<uint32_t, std::string> ep_by_anchor;
    bool in_span = false;
    uint32_t cur_anchor = 0;
    bool cur_anchor_valid = false;
    std::string cur_span;

    void reset() {
        ep_spans.clear();
        ep_by_anchor.clear();
        in_span = false;
        cur_anchor = 0;
        cur_anchor_valid = false;
        cur_span.clear();
    }

    inline void commit_span(uint8_t term_b, bool learn, CASMLearnedR1 &tbl) {
        if (!in_span || cur_span.empty()) {
            in_span = false;
            cur_span.clear();
            return;
        }
        if (cur_anchor_valid) {
            if (learn && cur_span.size() >= 2) {
                for (auto it = ep_spans.rbegin(); it != ep_spans.rend(); ++it) {
                    if (it->second == cur_span && it->first != cur_anchor) {
                        tbl.span_bind.get_or_insert(cur_anchor).inc(it->first);
                        tbl.span_term.get_or_insert(cur_anchor).inc(term_b);
                        break;
                    }
                }
            }
            if (static_cast<int32_t>(ep_spans.size()) >= max_spans) ep_spans.pop_front();
            ep_spans.emplace_back(cur_anchor, cur_span);
            ep_by_anchor[cur_anchor] = cur_span;
        }
        in_span = false;
        cur_span.clear();
        cur_anchor_valid = false;
    }

    inline void step(uint8_t b, const std::vector<uint8_t> &hist, bool learn, CASMLearnedR1 &tbl) {
        if (b == 10) {
            commit_span(b, learn, tbl);
            reset();
            return;
        }
        if (is_var_byte(b)) {
            if (!in_span) {
                in_span = true;
                cur_span.clear();
                if (hist.size() >= 3) {
                    cur_anchor = CASMLearnedR1::pack3(hist.data() + hist.size() - 3);
                    cur_anchor_valid = true;
                } else {
                    cur_anchor_valid = false;
                }
            }
            if (cur_span.size() < 32) cur_span.push_back(static_cast<char>(b));
        } else {
            commit_span(b, learn, tbl);
        }
    }

    inline bool query(const std::vector<uint8_t> &hist, const CASMLearnedR1 &tbl, uint8_t &out_byte, double &out_score, std::string &out_slot_key) const {
        uint32_t dst_a = 0;
        std::string pref;
        if (in_span && cur_anchor_valid) {
            dst_a = cur_anchor;
            pref = cur_span;
        } else if (!in_span && hist.size() >= 3) {
            dst_a = CASMLearnedR1::pack3(hist.data() + hist.size() - 3);
            pref.clear();
        } else {
            return false;
        }

        const auto *bd = tbl.span_bind.find_const(dst_a);
        if (!bd || bd->total == 0) return false;
        uint32_t best_src = 0, best_cnt = 0;
        if (!bd->argmax_first_tie(best_src, best_cnt)) return false;
        if ((static_cast<double>(best_cnt) / static_cast<double>(bd->total)) < 0.35) return false;

        auto sit = ep_by_anchor.find(best_src);
        if (sit == ep_by_anchor.end() || sit->second.empty()) return false;
        const std::string &src_span = sit->second;

        char buf[16];
        std::snprintf(buf, sizeof(buf), "sb:%06x", dst_a);
        out_slot_key.assign(buf);

        if (pref.size() < src_span.size() && std::memcmp(pref.data(), src_span.data(), pref.size()) == 0) {
            out_byte = static_cast<uint8_t>(src_span[pref.size()]);
            out_score = 100.0;
            return true;
        }
        if (pref == src_span) {
            const auto *td = tbl.span_term.find_const(dst_a);
            uint8_t best_tb = 0;
            uint32_t best_tc = 0;
            if (td && td->argmax_first_tie(best_tb, best_tc)) {
                out_byte = best_tb;
                out_score = 80.0;
                return true;
            }
        }
        return false;
    }
};

struct AnchorRingR1 {
    static constexpr int RING = 8;
    uint32_t pos[RING] = {0};
    uint8_t head = 0;
    uint8_t count = 0;
    inline void push(uint32_t p) {
        pos[head] = p;
        head = static_cast<uint8_t>((head + 1) % RING);
        if (count < RING) count++;
    }
};

enum MechIdR1 { M_CASM = 0, M_ATQ = 1, M_EX4 = 2, M_EX3 = 3, M_EX2 = 4, M_RT = 5, M_NONE = 6 };

struct StreamStateR1 {
    std::vector<uint8_t> history;
    ExactLRUMapR1<std::string, AnchorRingR1> exact_anchor;
    BoundedATQ_R1 atq;
    CASMEpisodeR1 casm;
    bool online_odds_set[6] = {false};
    double online_mech_odds[6] = {0.0};

    void init(const OmegaR1Config &cfg) {
        history.clear();
        history.reserve(8192);
        exact_anchor.init(static_cast<size_t>(std::max(1024, cfg.window_size * 8)));
        atq.max_window = cfg.window_size;
        atq.max_edges = std::min(cfg.max_atq_edges, cfg.window_size);
        atq.reset_all();
        casm.max_spans = cfg.max_casm_spans;
        casm.reset();
        for (int i = 0; i < 6; ++i) { online_odds_set[i] = false; online_mech_odds[i] = 0.0; }
    }
};

/* Overflow-safe BigInt (fixed unsigned __int128 carry promotion) */
struct BigIntR1 {
    int sign = 0;
    std::vector<uint64_t> limbs;

    static BigIntR1 from_i64(int64_t v) {
        BigIntR1 r;
        if (v == 0) return r;
        r.sign = (v > 0) ? 1 : -1;
        uint64_t mag = (v > 0) ? static_cast<uint64_t>(v) : (static_cast<uint64_t>(-(v + 1)) + 1ULL);
        r.limbs.push_back(mag);
        return r;
    }
    void trim() { while (!limbs.empty() && limbs.back() == 0) limbs.pop_back(); if (limbs.empty()) sign = 0; }
    static int cmp_mag(const BigIntR1 &a, const BigIntR1 &b) {
        if (a.limbs.size() != b.limbs.size()) return (a.limbs.size() < b.limbs.size()) ? -1 : 1;
        for (size_t i = a.limbs.size(); i-- > 0;) if (a.limbs[i] != b.limbs[i]) return (a.limbs[i] < b.limbs[i]) ? -1 : 1;
        return 0;
    }
    static std::vector<uint64_t> add_mag(const std::vector<uint64_t> &a, const std::vector<uint64_t> &b) {
        size_t n = std::max(a.size(), b.size());
        std::vector<uint64_t> out(n, 0);
        unsigned __int128 c = 0;
        for (size_t i = 0; i < n; ++i) {
            unsigned __int128 s = static_cast<unsigned __int128>(i < a.size() ? a[i] : 0ULL)
                                + static_cast<unsigned __int128>(i < b.size() ? b[i] : 0ULL) + c;
            out[i] = static_cast<uint64_t>(s);
            c = s >> 64;
        }
        if (c) out.push_back(static_cast<uint64_t>(c));
        return out;
    }
    static std::vector<uint64_t> sub_mag(const std::vector<uint64_t> &a, const std::vector<uint64_t> &b) {
        std::vector<uint64_t> out(a.size(), 0);
        unsigned __int128 br = 0;
        for (size_t i = 0; i < a.size(); ++i) {
            unsigned __int128 av = a[i];
            unsigned __int128 bv = (i < b.size() ? static_cast<unsigned __int128>(b[i]) : 0) + br;
            if (av >= bv) { out[i] = static_cast<uint64_t>(av - bv); br = 0; }
            else { out[i] = static_cast<uint64_t>((static_cast<unsigned __int128>(1) << 64) + av - bv); br = 1; }
        }
        return out;
    }
    static BigIntR1 add(const BigIntR1 &a, const BigIntR1 &b) {
        if (a.sign == 0) return b;
        if (b.sign == 0) return a;
        BigIntR1 r;
        if (a.sign == b.sign) { r.sign = a.sign; r.limbs = add_mag(a.limbs, b.limbs); }
        else {
            int c = cmp_mag(a, b);
            if (c == 0) return r;
            if (c > 0) { r.sign = a.sign; r.limbs = sub_mag(a.limbs, b.limbs); }
            else { r.sign = b.sign; r.limbs = sub_mag(b.limbs, a.limbs); }
        }
        r.trim();
        return r;
    }
    static BigIntR1 sub(const BigIntR1 &a, const BigIntR1 &b) { BigIntR1 nb = b; nb.sign = -nb.sign; return add(a, nb); }
    static BigIntR1 mul(const BigIntR1 &a, const BigIntR1 &b) {
        BigIntR1 r;
        if (a.sign == 0 || b.sign == 0) return r;
        r.sign = a.sign * b.sign;
        r.limbs.assign(a.limbs.size() + b.limbs.size(), 0);
        for (size_t i = 0; i < a.limbs.size(); ++i) {
            unsigned __int128 c = 0;
            for (size_t j = 0; j < b.limbs.size(); ++j) {
                unsigned __int128 cur = static_cast<unsigned __int128>(a.limbs[i]) * b.limbs[j] + r.limbs[i + j] + c;
                r.limbs[i + j] = static_cast<uint64_t>(cur);
                c = cur >> 64;
            }
            r.limbs[i + b.limbs.size()] += static_cast<uint64_t>(c);
        }
        r.trim();
        return r;
    }
    void rshift(int k) {
        if (sign == 0 || k <= 0) return;
        size_t ws = static_cast<size_t>(k / 64);
        int bs = k % 64;
        if (ws >= limbs.size()) { limbs.clear(); sign = 0; return; }
        limbs.erase(limbs.begin(), limbs.begin() + static_cast<std::ptrdiff_t>(ws));
        if (bs > 0) {
            uint64_t carry = 0;
            for (size_t i = limbs.size(); i-- > 0;) {
                uint64_t nxt = limbs[i] << (64 - bs);
                limbs[i] = (limbs[i] >> bs) | carry;
                carry = nxt;
            }
        }
        trim();
    }
};

} /* anonymous namespace */

struct OmegaR1Engine {
    OmegaR1Config cfg;
    std::vector<ExactLRUMapR1<std::string, ExactCountsR1>> ppmd_tables; /* exact bytes keys 1..max_order */
    uint32_t unigram[256] = {0};
    uint64_t total_u = 0;

    ExactLRUMapR1<std::string, ExactCountsR1> role_trans; /* exact encoded int16 role tuple key */
    CASMLearnedR1 casm_tbl;
    double mech_log_odds[6];
    std::unordered_map<std::string, double> slot_log_odds;

    StreamStateR1 stream;
    uint64_t peak_mem_bytes = 0;

    uint64_t compute_mem_bytes() const {
        uint64_t m = sizeof(OmegaR1Engine);
        for (const auto &t : ppmd_tables) m += t.approx_mem_bytes();
        m += role_trans.approx_mem_bytes();
        m += casm_tbl.span_bind.approx_mem_bytes() + casm_tbl.span_term.approx_mem_bytes();
        m += stream.exact_anchor.approx_mem_bytes();
        m += stream.history.capacity();
        m += static_cast<uint64_t>(slot_log_odds.size()) * 48ULL;
        return m;
    }

    inline void ppmd_update(const uint8_t *hist, size_t pos, uint8_t sym) {
        unigram[sym]++;
        total_u++;
        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            std::string key(reinterpret_cast<const char *>(hist + pos - L), static_cast<size_t>(L));
            if (ppmd_tables[L].get_or_insert(key).add(sym)) break;
        }
    }

    void ppmd_predict_dist(const uint8_t *hist, size_t pos, double out_dist[256], double &out_ent, int &out_cnt, int &out_order) const {
        std::memset(out_dist, 0, 256 * sizeof(double));
        uint8_t excluded[256] = {0};
        int n_excl = 0;
        double rem_mass = 1.0;
        out_ent = 7.8; out_cnt = 0; out_order = 0;
        bool ent_set = false;

        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            std::string key(reinterpret_cast<const char *>(hist + pos - L), static_cast<size_t>(L));
            const ExactCountsR1 *ec = ppmd_tables[L].find_const(key);
            if (!ec || ec->total == 0) continue;

            uint32_t c_tot = 0;
            int u_cnt = 0;
            for (const auto &kv : ec->items) {
                if (!excluded[kv.first]) { c_tot += kv.second; u_cnt++; }
            }
            if (c_tot == 0) continue;

            if (!ent_set) {
                ent_set = true; out_cnt = static_cast<int>(c_tot); out_order = L;
                double e = 0.0, inv_t = 1.0 / static_cast<double>(c_tot);
                for (const auto &kv : ec->items) {
                    if (!excluded[kv.first]) {
                        double ps = std::max((kv.second - 0.5) * inv_t, 1e-9);
                        e -= ps * std::log2(ps);
                    }
                }
                double esc_p = (0.5 * u_cnt) * inv_t;
                if (u_cnt < 256) e += esc_p * std::log2(std::max(2, 256 - u_cnt)) * 0.25;
                out_ent = std::min(8.0, e);
            }

            double scale = rem_mass / static_cast<double>(c_tot);
            for (const auto &kv : ec->items) {
                if (!excluded[kv.first]) {
                    out_dist[kv.first] += (kv.second - 0.5) * scale;
                    excluded[kv.first] = 1;
                    n_excl++;
                }
            }
            rem_mass *= (0.5 * u_cnt) / static_cast<double>(c_tot);
            if (rem_mass < 1e-12) break;
        }

        uint64_t u_tot = 0; int u_dist = 0;
        for (int s = 0; s < 256; ++s) if (!excluded[s] && unigram[s] > 0) { u_tot += unigram[s]; u_dist++; }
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

    static inline std::string stabilizer_role_key(const uint8_t *sub, int L, uint8_t rev_byte[16], int &n_roles) {
        n_roles = 0;
        int16_t toks[16];
        for (int i = 0; i < L; ++i) {
            uint8_t b = sub[i];
            if (!is_var_byte(b)) {
                toks[i] = static_cast<int16_t>(-1 - static_cast<int>(b));
            } else {
                int r = -1;
                for (int t = 0; t < n_roles; ++t) if (rev_byte[t] == b) { r = t; break; }
                if (r < 0) { r = n_roles; rev_byte[n_roles++] = b; }
                toks[i] = static_cast<int16_t>(r);
            }
        }
        return std::string(reinterpret_cast<const char *>(toks), static_cast<size_t>(L) * sizeof(int16_t));
    }

    struct PtrResult {
        MechIdR1 mech = M_NONE;
        std::string slot_key;
        bool has_slot = false;
        bool ambig_abstain = false;
        uint8_t active_syms[16];
        double active_probs[16];
        int n_active = 0;
        double q_bg = 1.0 / 256.0;
        double h_ptr = 8.0;
    };

    PtrResult pointer_predict(const StreamStateR1 &st, OmegaR1RunStats *prof) const {
        PtrResult res{};
        const size_t pos = st.history.size();
        const uint8_t *h = st.history.data();

        double raw_scores[256];
        uint8_t touched[32];
        int n_touched = 0;
        auto add_score = [&](uint8_t sym, double sc) {
            for (int i = 0; i < n_touched; ++i) {
                if (touched[i] == sym) { raw_scores[sym] += sc; return; }
            }
            if (n_touched < 16) { touched[n_touched++] = sym; raw_scores[sym] = sc; }
        };

        /* #0 CASM */
        if (cfg.use_casm) {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            uint8_t cb = 0; double csc = 0.0; std::string csk;
            bool hit = st.casm.query(st.history, casm_tbl, cb, csc, csk);
            if (prof) prof->casm_ms += elapsed_ms(t0);
            if (hit) {
                if (prof) prof->casm_hits++;
                add_score(cb, csc);
                res.mech = M_CASM;
                res.slot_key = csk;
                res.has_slot = true;
            }
        }

        /* #1 BoundedATQ */
        if (res.mech == M_NONE && cfg.use_atq) {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            uint8_t ab = 0; double asc = 0.0;
            int qrc = st.atq.query(ab, asc);
            if (prof) prof->atq_ms += elapsed_ms(t0);
            if (qrc == -1) {
                res.ambig_abstain = true;
                if (prof) prof->atq_ambig_abstentions++;
                return res;
            }
            if (qrc == 1) {
                add_score(ab, asc);
                res.mech = M_ATQ;
            }
        }

        /* #2 / #4 Stabilizer Role Quotient */
        uint8_t rt_syms[16]; double rt_sc[16]; int rt_n = 0; int rt_len = 0; std::string rt_sk;
        if (res.mech == M_NONE) {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            static constexpr int lens[5] = {12, 10, 8, 6, 4};
            for (int li = 0; li < 5; ++li) {
                int L = lens[li];
                if (pos >= static_cast<size_t>(L)) {
                    uint8_t rev_byte[16]; int n_roles = 0;
                    std::string rk = stabilizer_role_key(h + pos - L, L, rev_byte, n_roles);
                    const ExactCountsR1 *ec = role_trans.find_const(rk);
                    if (ec && ec->total > 0) {
                        double w_base = std::pow(2.5, static_cast<double>(L - 2));
                        for (const auto &kv : ec->items) {
                            if (kv.first < n_roles && rt_n < 16) {
                                rt_syms[rt_n] = rev_byte[kv.first];
                                rt_sc[rt_n] = w_base * (static_cast<double>(kv.second) / static_cast<double>(ec->total));
                                rt_n++;
                            }
                        }
                        if (rt_n > 0) {
                            rt_len = L;
                            rt_sk = "rt:" + rk;
                            break;
                        }
                    }
                }
            }
            if (prof) prof->stabilizer_ms += elapsed_ms(t0);

            if (rt_n > 0 && rt_len >= 6) {
                auto sit = slot_log_odds.find(rt_sk);
                if (sit != slot_log_odds.end() && sit->second > 0.8) {
                    for (int i = 0; i < rt_n; ++i) add_score(rt_syms[i], rt_sc[i]);
                    res.mech = M_RT;
                    res.slot_key = rt_sk;
                    res.has_slot = true;
                }
            }
        }

        /* #3 Exact Suffix-Anchor L=4,3,2 */
        if (res.mech == M_NONE) {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            for (int L = 4; L >= 2; --L) {
                if (pos >= static_cast<size_t>(L)) {
                    std::string k(reinterpret_cast<const char *>(h + pos - L), static_cast<size_t>(L));
                    const AnchorRingR1 *ar = st.exact_anchor.find_const(k);
                    if (ar && ar->count > 0) {
                        double base_w = std::pow(4.0, static_cast<double>(L));
                        for (int r = 0; r < ar->count; ++r) {
                            uint32_t p = ar->pos[r];
                            if (p < pos && (pos - p) <= static_cast<size_t>(cfg.window_size)) {
                                add_score(h[p], base_w / (1.0 + 0.005 * static_cast<double>(pos - p)));
                            }
                        }
                        if (n_touched > 0) {
                            res.mech = (L == 4) ? M_EX4 : ((L == 3) ? M_EX3 : M_EX2);
                            break;
                        }
                    }
                }
            }
            if (prof) prof->anchor_ms += elapsed_ms(t0);
        }

        /* #4 Fallback */
        if (res.mech == M_NONE && rt_n > 0) {
            for (int i = 0; i < rt_n; ++i) add_score(rt_syms[i], rt_sc[i]);
            res.mech = M_RT;
            res.slot_key = rt_sk;
            res.has_slot = true;
        }

        if (n_touched == 0) return res;

        double tot_s = 0.0;
        for (int i = 0; i < n_touched; ++i) tot_s += raw_scores[touched[i]];
        res.n_active = n_touched;
        int rem_n = std::max(1, 256 - n_touched);
        res.q_bg = 0.03 / static_cast<double>(rem_n);
        double ent = -static_cast<double>(rem_n) * res.q_bg * std::log2(res.q_bg);
        for (int i = 0; i < n_touched; ++i) {
            uint8_t s = touched[i];
            double p = 0.97 * (raw_scores[s] / tot_s);
            res.active_syms[i] = s;
            res.active_probs[i] = p;
            if (p > 1e-12) ent -= p * std::log2(p);
        }
        res.h_ptr = std::min(8.0, ent);
        return res;
    }

    double predict_step(
        const StreamStateR1 &st,
        int32_t online,
        int32_t coherent_mix,
        int32_t sparse_mix,
        int32_t precision_mode,
        uint8_t target_byte,
        double *out_full_dist,
        double &out_alpha,
        PtrResult &out_ptr,
        double &out_p_lit_t,
        double &out_p_ptr_t,
        uint64_t &underflows,
        OmegaR1RunStats *prof
    ) const {
        double p_lit[256];
        double h_lit = 7.8; int lit_cnt = 0, lit_order = 0;
        {
            auto t0 = prof ? Clock::now() : Clock::time_point{};
            ppmd_predict_dist(st.history.data(), st.history.size(), p_lit, h_lit, lit_cnt, lit_order);
            if (prof) prof->ppmd_ms += elapsed_ms(t0);
        }

        out_ptr = pointer_predict(st, prof);
        out_p_lit_t = p_lit[target_byte];
        out_p_ptr_t = 1.0 / 256.0;

        if (out_ptr.mech == M_NONE || out_ptr.n_active == 0) {
            out_alpha = 0.0;
            if (out_full_dist) std::memcpy(out_full_dist, p_lit, 256 * sizeof(double));
            return out_p_lit_t;
        }

        auto t0 = prof ? Clock::now() : Clock::time_point{};
        out_p_ptr_t = out_ptr.q_bg;
        for (int i = 0; i < out_ptr.n_active; ++i) {
            if (out_ptr.active_syms[i] == target_byte) { out_p_ptr_t = out_ptr.active_probs[i]; break; }
        }

        double base_odds = (online && st.online_odds_set[out_ptr.mech])
                         ? st.online_mech_odds[out_ptr.mech]
                         : mech_log_odds[out_ptr.mech];
        double slot_odds = 0.0;
        if (out_ptr.has_slot) {
            auto sit = slot_log_odds.find(out_ptr.slot_key);
            if (sit != slot_log_odds.end()) slot_odds = sit->second;
        }
        double delta_h = std::max(-4.0, std::min(6.0, h_lit - out_ptr.h_ptr));
        double logit = 0.0;
        if (out_ptr.mech == M_CASM || out_ptr.mech == M_ATQ) {
            double boost = (lit_cnt == 0 || h_lit > 1.8) ? 4.5 : 0.0;
            logit = std::max(base_odds, 0.2) + slot_odds + boost + 0.40 * delta_h;
        } else {
            int ex_len = (out_ptr.mech == M_EX4) ? 4 : ((out_ptr.mech == M_EX3) ? 3 : ((out_ptr.mech == M_EX2) ? 2 : 0));
            bool longer_ex = (ex_len > lit_order) && (lit_order <= 1) && (out_ptr.h_ptr < 1.5);
            double oov_boost = ((lit_cnt == 0 && out_ptr.h_ptr < 2.5) || (longer_ex && !online)) ? 4.5 : 0.0;
            double eff_base = (oov_boost == 0.0) ? base_odds : std::max(base_odds, -0.5);
            logit = eff_base + slot_odds + oov_boost + 0.35 * delta_h;
        }
        out_alpha = 1.0 / (1.0 + std::exp(-std::max(-18.0, std::min(18.0, logit))));

        double p_out = 0.0;
        if (coherent_mix && out_alpha > 1e-4) {
            if (sparse_mix && !out_full_dist) {
                if (precision_mode == OMEGA_R1_PREC_FP32) {
                    float sum_sl = 0.0f;
                    for (int k = 0; k < 256; ++k) {
                        float pl = static_cast<float>(p_lit[k]);
                        if (pl == 0.0f) underflows++;
                        sum_sl += std::sqrt(pl);
                    }
                    float sq_bg = std::sqrt(static_cast<float>(out_ptr.q_bg));
                    float bc = sq_bg * sum_sl;
                    for (int i = 0; i < out_ptr.n_active; ++i) {
                        uint8_t s = out_ptr.active_syms[i];
                        bc += std::sqrt(static_cast<float>(p_lit[s])) * (std::sqrt(static_cast<float>(out_ptr.active_probs[i])) - sq_bg);
                    }
                    float af = static_cast<float>(out_alpha);
                    float wc = 2.0f * std::sqrt(af * (1.0f - af));
                    float Z = 1.0f + wc * bc;
                    float pl_t = static_cast<float>(out_p_lit_t), pp_t = static_cast<float>(out_p_ptr_t);
                    p_out = std::max(static_cast<double>(((1.0f - af) * pl_t + af * pp_t + wc * std::sqrt(pl_t * pp_t)) / Z), 1e-12);
                } else if (precision_mode == OMEGA_R1_PREC_BF16_SIM) {
                    float sum_sl = 0.0f;
                    for (int k = 0; k < 256; ++k) {
                        float pl = round_bf16(static_cast<float>(p_lit[k]));
                        if (pl == 0.0f) underflows++;
                        sum_sl += std::sqrt(pl);
                    }
                    float sq_bg = std::sqrt(round_bf16(static_cast<float>(out_ptr.q_bg)));
                    float bc = sq_bg * sum_sl;
                    for (int i = 0; i < out_ptr.n_active; ++i) {
                        uint8_t s = out_ptr.active_syms[i];
                        bc += std::sqrt(round_bf16(static_cast<float>(p_lit[s]))) * (std::sqrt(round_bf16(static_cast<float>(out_ptr.active_probs[i]))) - sq_bg);
                    }
                    float af = round_bf16(static_cast<float>(out_alpha));
                    float wc = 2.0f * std::sqrt(af * (1.0f - af));
                    float Z = 1.0f + wc * bc;
                    float pl_t = round_bf16(static_cast<float>(out_p_lit_t)), pp_t = round_bf16(static_cast<float>(out_p_ptr_t));
                    p_out = std::max(static_cast<double>(((1.0f - af) * pl_t + af * pp_t + wc * std::sqrt(pl_t * pp_t)) / Z), 1e-12);
                } else {
                    double sum_sl = 0.0;
                    for (int k = 0; k < 256; ++k) sum_sl += std::sqrt(p_lit[k]);
                    double sq_bg = std::sqrt(out_ptr.q_bg);
                    double bc = sq_bg * sum_sl;
                    for (int i = 0; i < out_ptr.n_active; ++i) {
                        uint8_t s = out_ptr.active_syms[i];
                        bc += std::sqrt(p_lit[s]) * (std::sqrt(out_ptr.active_probs[i]) - sq_bg);
                    }
                    double wc = 2.0 * std::sqrt(out_alpha * (1.0 - out_alpha));
                    double Z = 1.0 + wc * bc;
                    p_out = std::max(((1.0 - out_alpha) * out_p_lit_t + out_alpha * out_p_ptr_t + wc * std::sqrt(out_p_lit_t * out_p_ptr_t)) / Z, 1e-12);
                }
            } else {
                double p_ptr[256];
                for (int k = 0; k < 256; ++k) p_ptr[k] = out_ptr.q_bg;
                for (int i = 0; i < out_ptr.n_active; ++i) p_ptr[out_ptr.active_syms[i]] = out_ptr.active_probs[i];
                double wl = std::sqrt(1.0 - out_alpha), wp = std::sqrt(out_alpha), sum = 0.0;
                double sq[256];
                for (int k = 0; k < 256; ++k) {
                    double psi = wl * std::sqrt(p_lit[k]) + wp * std::sqrt(p_ptr[k]);
                    sq[k] = psi * psi; sum += sq[k];
                }
                double inv_s = 1.0 / (sum > 1e-30 ? sum : 1.0);
                if (out_full_dist) for (int k = 0; k < 256; ++k) out_full_dist[k] = std::max(sq[k] * inv_s, 1e-12);
                p_out = std::max(sq[target_byte] * inv_s, 1e-12);
            }
        } else {
            if (out_full_dist) {
                double om = 1.0 - out_alpha;
                for (int k = 0; k < 256; ++k) out_full_dist[k] = std::max(om * p_lit[k] + out_alpha * out_ptr.q_bg, 1e-12);
                for (int i = 0; i < out_ptr.n_active; ++i) {
                    uint8_t s = out_ptr.active_syms[i];
                    out_full_dist[s] = std::max(om * p_lit[s] + out_alpha * out_ptr.active_probs[i], 1e-12);
                }
            }
            p_out = std::max((1.0 - out_alpha) * out_p_lit_t + out_alpha * out_p_ptr_t, 1e-12);
        }
        if (prof) prof->gate_mix_ms += elapsed_ms(t0);
        return p_out;
    }

    void advance_stream(StreamStateR1 &st, uint8_t b, bool update_model, OmegaR1RunStats *prof) {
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
                    uint8_t rev_byte[16]; int n_roles = 0;
                    std::string rk = stabilizer_role_key(st.history.data() + pos - L, L, rev_byte, n_roles);
                    for (int r = 0; r < n_roles; ++r) {
                        if (rev_byte[r] == b) {
                            role_trans.get_or_insert(rk).add(static_cast<uint8_t>(r));
                            break;
                        }
                    }
                }
            }
            if (prof) prof->stabilizer_ms += elapsed_ms(t0);
        }

        if (cfg.use_casm) {
            auto tc = prof ? Clock::now() : Clock::time_point{};
            st.casm.step(b, st.history, update_model, casm_tbl);
            if (prof) prof->casm_ms += elapsed_ms(tc);
        }

        auto ta = prof ? Clock::now() : Clock::time_point{};
        st.history.push_back(b);
        for (int L = 2; L <= 4; ++L) {
            if (pos >= static_cast<size_t>(L)) {
                std::string k(reinterpret_cast<const char *>(st.history.data() + pos - L), static_cast<size_t>(L));
                st.exact_anchor.get_or_insert(k).push(static_cast<uint32_t>(pos));
            }
        }
        if (prof) prof->anchor_ms += elapsed_ms(ta);

        if (cfg.use_atq) {
            auto tq = prof ? Clock::now() : Clock::time_point{};
            st.atq.step(b);
            if (prof) prof->atq_ms += elapsed_ms(tq);
        }
    }
};

/* Binary Checkpoint v2.1 Helpers */
static constexpr uint32_t CKPT_R1_MAGIC = 0x4F4D4734U; /* "OMG4" */

static void write_str(std::ofstream &os, const std::string &s) {
    uint32_t n = static_cast<uint32_t>(s.size());
    os.write(reinterpret_cast<const char *>(&n), sizeof(n));
    if (n > 0) os.write(s.data(), static_cast<std::streamsize>(n));
}
static bool read_str(std::ifstream &is, std::string &s) {
    uint32_t n = 0;
    is.read(reinterpret_cast<char *>(&n), sizeof(n));
    if (!is || n > (1U << 20)) return false;
    s.resize(n);
    if (n > 0) is.read(&s[0], static_cast<std::streamsize>(n));
    return static_cast<bool>(is);
}

static void write_lru_str(std::ofstream &os, const ExactLRUMapR1<std::string, ExactCountsR1> &m) {
    uint32_t n = static_cast<uint32_t>(m.lru_list.size());
    os.write(reinterpret_cast<const char *>(&n), sizeof(n));
    for (const auto &e : m.lru_list) {
        write_str(os, e.first);
        uint32_t ni = static_cast<uint32_t>(e.second.items.size());
        os.write(reinterpret_cast<const char *>(&ni), sizeof(ni));
        os.write(reinterpret_cast<const char *>(&e.second.total), sizeof(e.second.total));
        for (const auto &kv : e.second.items) {
            os.write(reinterpret_cast<const char *>(&kv.first), sizeof(uint8_t));
            os.write(reinterpret_cast<const char *>(&kv.second), sizeof(uint32_t));
        }
    }
}

static bool read_lru_str(std::ifstream &is, ExactLRUMapR1<std::string, ExactCountsR1> &m) {
    uint32_t n = 0;
    is.read(reinterpret_cast<char *>(&n), sizeof(n));
    if (!is) return false;
    for (uint32_t i = 0; i < n; ++i) {
        std::string k;
        if (!read_str(is, k)) return false;
        uint32_t ni = 0, tot = 0;
        is.read(reinterpret_cast<char *>(&ni), sizeof(ni));
        is.read(reinterpret_cast<char *>(&tot), sizeof(tot));
        if (!is) return false;
        ExactCountsR1 &ec = m.get_or_insert(k);
        ec.total = tot;
        ec.items.resize(ni);
        for (uint32_t j = 0; j < ni; ++j) {
            is.read(reinterpret_cast<char *>(&ec.items[j].first), sizeof(uint8_t));
            is.read(reinterpret_cast<char *>(&ec.items[j].second), sizeof(uint32_t));
        }
        if (!is) return false;
    }
    return true;
}

extern "C" {

void omega_r1_abi_version(int32_t *major, int32_t *minor) {
    if (major) *major = OMEGA_ABI_V2_R1_MAJOR;
    if (minor) *minor = OMEGA_ABI_V2_R1_MINOR;
}

void omega_r1_default_config(OmegaR1Config *cfg) {
    if (!cfg) return;
    cfg->max_order = 5;
    cfg->max_contexts = 16384;
    cfg->window_size = 512;
    cfg->max_atq_edges = 256;
    cfg->max_casm_spans = 64;
    cfg->max_casm_bindings = 2048;
    cfg->max_memory_bytes = 64LL * 1024 * 1024;
    cfg->max_ops = 100000000LL;
    cfg->use_atq = 1;
    cfg->use_casm = 1;
    cfg->use_coherent_mix = 1;
    cfg->use_sparse_mix = 1;
}

OmegaR1Status omega_r1_create(const OmegaR1Config *cfg, OmegaR1Engine **out_eng) {
    if (!cfg || !out_eng) return OMEGA_R1_ERR_NULL_ARG;
    if (cfg->max_order < 1 || cfg->max_order > 8 ||
        cfg->max_contexts < 16 || cfg->window_size < 16 ||
        cfg->max_atq_edges <= 0 || cfg->max_casm_spans <= 0 ||
        cfg->max_casm_bindings <= 0 || cfg->max_memory_bytes <= 0 || cfg->max_ops <= 0) {
        return OMEGA_R1_ERR_INVALID_BUDGET;
    }
    auto *eng = new OmegaR1Engine();
    eng->cfg = *cfg;
    eng->ppmd_tables.resize(static_cast<size_t>(cfg->max_order + 1));
    for (int L = 1; L <= cfg->max_order; ++L) eng->ppmd_tables[L].init(static_cast<size_t>(cfg->max_contexts));
    eng->role_trans.init(static_cast<size_t>(std::min(cfg->max_contexts, 8192)));
    eng->casm_tbl.init(static_cast<size_t>(cfg->max_casm_bindings));
    /* Original Gen-18 exact priors: casm_span = 1.5! */
    eng->mech_log_odds[M_CASM] = 1.5;
    eng->mech_log_odds[M_ATQ]  = 1.2;
    eng->mech_log_odds[M_EX4]  = -0.5;
    eng->mech_log_odds[M_EX3]  = -1.0;
    eng->mech_log_odds[M_EX2]  = -2.2;
    eng->mech_log_odds[M_RT]   = -0.8;
    eng->stream.init(eng->cfg);

    uint64_t m = eng->compute_mem_bytes();
    if (m > static_cast<uint64_t>(cfg->max_memory_bytes)) {
        delete eng;
        return OMEGA_R1_ERR_BUDGET_EXCEEDED;
    }
    eng->peak_mem_bytes = m;
    *out_eng = eng;
    return OMEGA_R1_OK;
}

void omega_r1_destroy(OmegaR1Engine *eng) { delete eng; }

void omega_r1_reset_stream(OmegaR1Engine *eng) {
    if (!eng) return;
    eng->stream.init(eng->cfg);
}

OmegaR1Status omega_r1_train(OmegaR1Engine *eng, const uint8_t *data, size_t len, OmegaR1RunStats *out_stats) {
    if (!eng || (!data && len > 0)) return OMEGA_R1_ERR_NULL_ARG;
    OmegaR1RunStats st{};
    auto t0 = Clock::now();
    omega_r1_reset_stream(eng);
    uint64_t uf = 0;

    for (size_t i = 0; i < len; ++i) {
        if (static_cast<int64_t>(st.ops_executed) >= eng->cfg.max_ops) return OMEGA_R1_ERR_BUDGET_EXCEEDED;
        double alpha = 0.0, pl = 0.0, pp = 0.0;
        OmegaR1Engine::PtrResult ptr{};
        eng->predict_step(eng->stream, 0, 0, 1, OMEGA_R1_PREC_FP64, data[i], nullptr, alpha, ptr, pl, pp, uf, &st);
        if (ptr.mech != M_NONE) {
            double ld = std::max(-4.0, std::min(4.0, std::log(std::max(pp, 1e-9)) - std::log(std::max(pl, 1e-9))));
            eng->mech_log_odds[ptr.mech] = std::max(-6.0, std::min(6.0, eng->mech_log_odds[ptr.mech] + 0.04 * ld));
            if (ptr.has_slot && (eng->slot_log_odds.size() < 8192 || eng->slot_log_odds.count(ptr.slot_key))) {
                double cur = eng->slot_log_odds[ptr.slot_key];
                eng->slot_log_odds[ptr.slot_key] = std::max(-6.0, std::min(10.0, cur + 0.35 * ld));
            }
        }
        eng->advance_stream(eng->stream, data[i], true, &st);
        st.ops_executed += 12;
        if ((i & 255) == 0) {
            uint64_t m = eng->compute_mem_bytes();
            if (m > eng->peak_mem_bytes) eng->peak_mem_bytes = m;
            if (m > static_cast<uint64_t>(eng->cfg.max_memory_bytes)) return OMEGA_R1_ERR_BUDGET_EXCEEDED;
        }
    }

    st.wall_ms = elapsed_ms(t0);
    st.bytes_processed = len;
    st.current_mem_bytes = eng->compute_mem_bytes();
    eng->peak_mem_bytes = std::max(eng->peak_mem_bytes, st.current_mem_bytes);
    st.peak_mem_bytes = eng->peak_mem_bytes;
    st.atq_edge_caps_hit = eng->stream.atq.caps_hit;
    for (const auto &t : eng->ppmd_tables) st.evictions += t.evictions;
    st.evictions += eng->role_trans.evictions;
    if (out_stats) *out_stats = st;
    return OMEGA_R1_OK;
}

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
) {
    if (!eng || !out_res || (!data && len > 0)) return OMEGA_R1_ERR_NULL_ARG;
    OmegaR1EvalResult res{};
    auto t0 = Clock::now();
    omega_r1_reset_stream(eng);
    double bits = 0.0, alpha_sum = 0.0;

    for (size_t i = 0; i < len; ++i) {
        double alpha = 0.0, pl = 0.0, pp = 0.0;
        OmegaR1Engine::PtrResult ptr{};
        double p = eng->predict_step(
            eng->stream, online, coherent_mix, sparse_mix, precision_mode,
            data[i], nullptr, alpha, ptr, pl, pp, res.tail_underflows, &res.stats
        );
        if (out_step_probs) out_step_probs[i] = p;
        bits -= std::log2(std::max(p, 1e-12));
        alpha_sum += alpha;
        if (online && ptr.mech != M_NONE) {
            double ld = std::max(-4.0, std::min(4.0, std::log(std::max(pp, 1e-9)) - std::log(std::max(pl, 1e-9))));
            double cur = eng->stream.online_odds_set[ptr.mech] ? eng->stream.online_mech_odds[ptr.mech] : eng->mech_log_odds[ptr.mech];
            eng->stream.online_mech_odds[ptr.mech] = std::max(-6.0, std::min(6.0, cur + 0.08 * ld));
            eng->stream.online_odds_set[ptr.mech] = true;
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
    return OMEGA_R1_OK;
}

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
) {
    if (!base_eng || !streams || !lens || !out_bpcs) return OMEGA_R1_ERR_NULL_ARG;
    int32_t nt = std::max<int32_t>(1, std::min<int32_t>(num_threads, static_cast<int32_t>(batch_size)));
    auto t0 = Clock::now();
    uint64_t total_bytes = 0;
    for (size_t i = 0; i < batch_size; ++i) total_bytes += lens[i];

    auto worker = [&](int32_t tid) {
        StreamStateR1 local_st;
        CASMLearnedR1 dummy_casm;
        uint64_t uf = 0;
        for (size_t bi = static_cast<size_t>(tid); bi < batch_size; bi += static_cast<size_t>(nt)) {
            local_st.init(base_eng->cfg);
            const uint8_t *data = streams[bi];
            size_t len = lens[bi];
            double bits = 0.0;
            for (size_t i = 0; i < len; ++i) {
                double alpha = 0.0, pl = 0.0, pp = 0.0;
                OmegaR1Engine::PtrResult ptr{};
                double p = base_eng->predict_step(
                    local_st, 0, coherent_mix, sparse_mix, precision_mode,
                    data[i], nullptr, alpha, ptr, pl, pp, uf, nullptr
                );
                bits -= std::log2(std::max(p, 1e-12));
                size_t pos = local_st.history.size();
                if (base_eng->cfg.use_casm) local_st.casm.step(data[i], local_st.history, false, dummy_casm);
                local_st.history.push_back(data[i]);
                for (int L = 2; L <= 4; ++L) {
                    if (pos >= static_cast<size_t>(L)) {
                        std::string k(reinterpret_cast<const char *>(local_st.history.data() + pos - L), static_cast<size_t>(L));
                        local_st.exact_anchor.get_or_insert(k).push(static_cast<uint32_t>(pos));
                    }
                }
                if (base_eng->cfg.use_atq) local_st.atq.step(data[i]);
            }
            out_bpcs[bi] = (len > 0) ? (bits / static_cast<double>(len)) : 0.0;
        }
    };

    if (nt == 1) worker(0);
    else {
        std::vector<std::thread> threads;
        threads.reserve(static_cast<size_t>(nt));
        for (int32_t t = 0; t < nt; ++t) threads.emplace_back(worker, t);
        for (auto &th : threads) th.join();
    }

    if (out_stats) {
        OmegaR1RunStats st{};
        st.wall_ms = elapsed_ms(t0);
        st.bytes_processed = total_bytes;
        st.current_mem_bytes = base_eng->compute_mem_bytes();
        st.peak_mem_bytes = base_eng->peak_mem_bytes;
        *out_stats = st;
    }
    return OMEGA_R1_OK;
}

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
) {
    if (!eng || !prompt || !out_bytes || !out_len) return OMEGA_R1_ERR_NULL_ARG;
    omega_r1_reset_stream(eng);
    for (size_t i = 0; i < prompt_len; ++i) eng->advance_stream(eng->stream, prompt[i], false, nullptr);
    double full_dist[256]; uint64_t uf = 0; size_t generated = 0; int32_t abstained = 0;

    for (size_t step = 0; step < max_rollout_len; ++step) {
        double alpha = 0.0, pl = 0.0, pp = 0.0;
        OmegaR1Engine::PtrResult ptr{};
        eng->predict_step(eng->stream, 0, coherent_mix, 0, OMEGA_R1_PREC_FP64, 0, full_dist, alpha, ptr, pl, pp, uf, nullptr);
        if (ptr.ambig_abstain) { abstained = 1; break; }
        uint8_t best_b = 0; double best_p = -1.0;
        for (int b = 0; b < 256; ++b) {
            if (full_dist[b] > best_p) { best_p = full_dist[b]; best_b = static_cast<uint8_t>(b); }
        }
        if (stop_byte >= 0 && static_cast<int32_t>(best_b) == stop_byte) break;
        out_bytes[generated++] = best_b;
        eng->advance_stream(eng->stream, best_b, false, nullptr);
    }
    *out_len = generated;
    if (out_abstained) *out_abstained = abstained;
    return OMEGA_R1_OK;
}

OmegaR1Status omega_r1_save_checkpoint(const OmegaR1Engine *eng, const char *path) {
    if (!eng || !path) return OMEGA_R1_ERR_NULL_ARG;
    std::ofstream os(path, std::ios::binary);
    if (!os) return OMEGA_R1_ERR_IO;
    uint32_t magic = CKPT_R1_MAGIC;
    os.write(reinterpret_cast<const char *>(&magic), sizeof(magic));
    os.write(reinterpret_cast<const char *>(&eng->cfg), sizeof(eng->cfg));
    os.write(reinterpret_cast<const char *>(eng->unigram), sizeof(eng->unigram));
    os.write(reinterpret_cast<const char *>(&eng->total_u), sizeof(eng->total_u));
    os.write(reinterpret_cast<const char *>(eng->mech_log_odds), sizeof(eng->mech_log_odds));
    uint32_t ns = static_cast<uint32_t>(eng->slot_log_odds.size());
    os.write(reinterpret_cast<const char *>(&ns), sizeof(ns));
    for (const auto &kv : eng->slot_log_odds) {
        write_str(os, kv.first);
        os.write(reinterpret_cast<const char *>(&kv.second), sizeof(double));
    }
    for (int L = 1; L <= eng->cfg.max_order; ++L) write_lru_str(os, eng->ppmd_tables[L]);
    write_lru_str(os, eng->role_trans);

    uint32_t nb = static_cast<uint32_t>(eng->casm_tbl.span_bind.lru_list.size());
    os.write(reinterpret_cast<const char *>(&nb), sizeof(nb));
    for (const auto &e : eng->casm_tbl.span_bind.lru_list) {
        os.write(reinterpret_cast<const char *>(&e.first), sizeof(uint32_t));
        uint32_t ni = static_cast<uint32_t>(e.second.items.size());
        os.write(reinterpret_cast<const char *>(&ni), sizeof(ni));
        for (const auto &kv : e.second.items) {
            os.write(reinterpret_cast<const char *>(&kv.first), sizeof(uint32_t));
            os.write(reinterpret_cast<const char *>(&kv.second), sizeof(uint32_t));
        }
    }
    uint32_t nt = static_cast<uint32_t>(eng->casm_tbl.span_term.lru_list.size());
    os.write(reinterpret_cast<const char *>(&nt), sizeof(nt));
    for (const auto &e : eng->casm_tbl.span_term.lru_list) {
        os.write(reinterpret_cast<const char *>(&e.first), sizeof(uint32_t));
        uint32_t ni = static_cast<uint32_t>(e.second.items.size());
        os.write(reinterpret_cast<const char *>(&ni), sizeof(ni));
        for (const auto &kv : e.second.items) {
            os.write(reinterpret_cast<const char *>(&kv.first), sizeof(uint8_t));
            os.write(reinterpret_cast<const char *>(&kv.second), sizeof(uint32_t));
        }
    }
    return os ? OMEGA_R1_OK : OMEGA_R1_ERR_IO;
}

OmegaR1Status omega_r1_load_checkpoint(const char *path, OmegaR1Engine **out_eng) {
    if (!path || !out_eng) return OMEGA_R1_ERR_NULL_ARG;
    std::ifstream is(path, std::ios::binary);
    if (!is) return OMEGA_R1_ERR_IO;
    uint32_t magic = 0;
    is.read(reinterpret_cast<char *>(&magic), sizeof(magic));
    if (!is || magic != CKPT_R1_MAGIC) return OMEGA_R1_ERR_CORRUPT_CKPT;

    OmegaR1Config cfg{};
    is.read(reinterpret_cast<char *>(&cfg), sizeof(cfg));
    OmegaR1Engine *eng = nullptr;
    OmegaR1Status st = omega_r1_create(&cfg, &eng);
    if (st != OMEGA_R1_OK) return st;

    is.read(reinterpret_cast<char *>(eng->unigram), sizeof(eng->unigram));
    is.read(reinterpret_cast<char *>(&eng->total_u), sizeof(eng->total_u));
    is.read(reinterpret_cast<char *>(eng->mech_log_odds), sizeof(eng->mech_log_odds));
    uint32_t ns = 0;
    is.read(reinterpret_cast<char *>(&ns), sizeof(ns));
    for (uint32_t i = 0; i < ns; ++i) {
        std::string k; double v = 0.0;
        if (!read_str(is, k)) { delete eng; return OMEGA_R1_ERR_CORRUPT_CKPT; }
        is.read(reinterpret_cast<char *>(&v), sizeof(double));
        eng->slot_log_odds[k] = v;
    }
    for (int L = 1; L <= eng->cfg.max_order; ++L) {
        if (!read_lru_str(is, eng->ppmd_tables[L])) { delete eng; return OMEGA_R1_ERR_CORRUPT_CKPT; }
    }
    if (!read_lru_str(is, eng->role_trans)) { delete eng; return OMEGA_R1_ERR_CORRUPT_CKPT; }

    uint32_t nb = 0;
    is.read(reinterpret_cast<char *>(&nb), sizeof(nb));
    for (uint32_t i = 0; i < nb; ++i) {
        uint32_t k = 0, ni = 0;
        is.read(reinterpret_cast<char *>(&k), sizeof(uint32_t));
        is.read(reinterpret_cast<char *>(&ni), sizeof(uint32_t));
        auto &oc = eng->casm_tbl.span_bind.get_or_insert(k);
        for (uint32_t j = 0; j < ni; ++j) {
            uint32_t sk = 0, sc = 0;
            is.read(reinterpret_cast<char *>(&sk), sizeof(uint32_t));
            is.read(reinterpret_cast<char *>(&sc), sizeof(uint32_t));
            oc.items.emplace_back(sk, sc);
            oc.total += sc;
        }
    }
    uint32_t nt = 0;
    is.read(reinterpret_cast<char *>(&nt), sizeof(nt));
    for (uint32_t i = 0; i < nt; ++i) {
        uint32_t k = 0, ni = 0;
        is.read(reinterpret_cast<char *>(&k), sizeof(uint32_t));
        is.read(reinterpret_cast<char *>(&ni), sizeof(uint32_t));
        auto &oc = eng->casm_tbl.span_term.get_or_insert(k);
        for (uint32_t j = 0; j < ni; ++j) {
            uint8_t tb = 0; uint32_t tc = 0;
            is.read(reinterpret_cast<char *>(&tb), sizeof(uint8_t));
            is.read(reinterpret_cast<char *>(&tc), sizeof(uint32_t));
            oc.items.emplace_back(tb, tc);
            oc.total += tc;
        }
    }
    if (!is) { delete eng; return OMEGA_R1_ERR_CORRUPT_CKPT; }
    omega_r1_reset_stream(eng);
    *out_eng = eng;
    return OMEGA_R1_OK;
}

OmegaR1Status omega_r1_wide_int_fwht_contract(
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
        return OMEGA_R1_ERR_NULL_ARG;
    }
    const size_t N = static_cast<size_t>(1) << k;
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
        if (res == 0) { *out_sign = 0; *out_n_limbs = 0; return OMEGA_R1_OK; }
        *out_sign = (res > 0) ? 1 : -1;
        unsigned __int128 mag = (res > 0) ? static_cast<unsigned __int128>(res) : static_cast<unsigned __int128>(-res);
        uint64_t lo = static_cast<uint64_t>(mag), hi = static_cast<uint64_t>(mag >> 64);
        size_t nl = (hi > 0) ? 2 : 1;
        if (nl > max_limbs) return OMEGA_R1_ERR_OVERFLOW_BUFFER;
        out_limbs[0] = lo;
        if (hi > 0) out_limbs[1] = hi;
        *out_n_limbs = nl;
        return OMEGA_R1_OK;
    } else {
        *out_used_bigint_fallback = 1;
        std::vector<BigIntR1> A(N), B(N);
        for (size_t i = 0; i < N; ++i) { A[i] = BigIntR1::from_i64(A_in[i]); B[i] = BigIntR1::from_i64(B_in[i]); }
        for (size_t h = 1; h < N; h <<= 1) {
            for (size_t i = 0; i < N; i += (h << 1)) {
                for (size_t j = i; j < i + h; ++j) {
                    BigIntR1 u = A[j], v = A[j + h]; A[j] = BigIntR1::add(u, v); A[j + h] = BigIntR1::sub(u, v);
                    BigIntR1 ub = B[j], vb = B[j + h]; B[j] = BigIntR1::add(ub, vb); B[j + h] = BigIntR1::sub(ub, vb);
                }
            }
        }
        BigIntR1 dot;
        for (size_t i = 0; i < N; ++i) dot = BigIntR1::add(dot, BigIntR1::mul(A[i], B[i]));
        dot.rshift(k);
        *out_sign = dot.sign;
        if (dot.limbs.size() > max_limbs) return OMEGA_R1_ERR_OVERFLOW_BUFFER;
        for (size_t i = 0; i < dot.limbs.size(); ++i) out_limbs[i] = dot.limbs[i];
        *out_n_limbs = dot.limbs.size();
        return OMEGA_R1_OK;
    }
}

} /* extern "C" */
