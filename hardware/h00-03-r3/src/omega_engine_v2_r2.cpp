/*
 * PROJECT OMEGA-H / H00-03-R2: Exact-Semantics C++17 Compute Engine (ABI V2.2).
 *
 * Strictly aligned with unmodified rounds/gen18/src/omega_uqm_gen18.py:
 *   - FastStrongPPMD: exact Method-D predict_prob (1e-15 cutoff) & predict_dist
 *     (1e-12 cutoff, no artificial entry floor), exact context_entropy_and_count
 *     using un-discounted p = cnt / tot.
 *   - BoundedATQ: exact newline-only reset, monotonic step_pos, non-sticky ambig.
 *   - CausalSpanMemory (CASM): insertion-order tie-breaking, exact span_bind/span_term
 *     LRU semantics, exact sb:<hex> slot keys.
 *   - Stabilizer Role Quotient: exact (12,10,8,6,4) extraction + CPython 3.11
 *     64-bit tuplehash for exact rt:<hex> slot keys.
 *   - Pointer distribution: exact linear proportional normalization (0.97 * v / tot_s),
 *     full 256-symbol support (no 16-symbol truncation, no softmax).
 *   - MDL-Bayes Gate (_compute_alpha) & Bayesian evidence updates: exact Gen-18
 *     formulas, boosts, clamps, and online_mech_odds copy semantics.
 *   - CoherentPhaseMix: exact sparse Bhattacharyya & dense 256-dim formulas.
 *   - Hard budgets (max_ops, max_memory_bytes, max_wall_ms), thread-safe batch eval,
 *     checksummed binary checkpoints, and exact __int128 / BigInt FWHT contraction.
 */

#include "../include/omega_engine_abi_v2_r2.h"

#include <algorithm>
#include <array>
#include <atomic>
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

using SteadyClock = std::chrono::steady_clock;

inline double ms_since(SteadyClock::time_point t0) {
    return std::chrono::duration<double, std::milli>(SteadyClock::now() - t0).count();
}

inline bool is_var_byte(uint8_t b) {
    return (b >= 65 && b <= 90) || (b >= 97 && b <= 122) || (b >= 48 && b <= 57) || (b == 95);
}

inline double quantize_prec(double v, int32_t mode) {
    if (mode == OMEGA_R2_PREC_FP64) return v;
    float f = static_cast<float>(v);
    if (mode == OMEGA_R2_PREC_FP32) return static_cast<double>(f);
    // BF16 round-to-nearest-even simulation
    uint32_t bits = 0;
    std::memcpy(&bits, &f, sizeof(bits));
    uint32_t lsb = (bits >> 16) & 1u;
    bits += 0x7FFFu + lsb;
    bits &= 0xFFFF0000u;
    std::memcpy(&f, &bits, sizeof(bits));
    return static_cast<double>(f);
}

// Exact CPython 3.11 64-bit tuplehash for tuples of small ints in [-256, 32]
inline uint64_t cpython311_tuple_hash(const int16_t *data, int len) {
    constexpr uint64_t P1 = 11400714785074694791ULL;
    constexpr uint64_t P2 = 14029467366897019727ULL;
    constexpr uint64_t P5 = 2870177450012600261ULL;
    uint64_t acc = P5;
    for (int i = 0; i < len; ++i) {
        int64_t v = static_cast<int64_t>(data[i]);
        int64_t h = (v == -1) ? -2LL : v;
        uint64_t lane = static_cast<uint64_t>(h);
        acc += lane * P2;
        acc = (acc << 31) | (acc >> 33);
        acc *= P1;
    }
    acc += static_cast<uint64_t>(len) ^ (P5 ^ 3527539ULL);
    if (acc == ~0ULL) return 1546275796ULL;
    return acc;
}

inline std::string bytes_to_hex(const std::string &s) {
    static const char HEX[] = "0123456789abcdef";
    std::string out;
    out.resize(s.size() * 2);
    for (size_t i = 0; i < s.size(); ++i) {
        uint8_t b = static_cast<uint8_t>(s[i]);
        out[2 * i] = HEX[b >> 4];
        out[2 * i + 1] = HEX[b & 0xF];
    }
    return out;
}

// Generic OrderedDict-like LRU map preserving exact insertion/LRU eviction semantics
template <typename K, typename V, typename Hash = std::hash<K>>
struct ExactLRU {
    struct Node {
        K key;
        V val;
    };
    size_t max_entries = 1024;
    std::list<Node> lru;
    std::unordered_map<K, typename std::list<Node>::iterator, Hash> index;

    ExactLRU() = default;
    explicit ExactLRU(size_t cap) : max_entries(cap) {}

    // Deep-copy constructor (rebuilds index iterators safely for MT snapshots)
    ExactLRU(const ExactLRU &other) : max_entries(other.max_entries), lru(other.lru) {
        index.reserve(lru.size());
        for (auto it = lru.begin(); it != lru.end(); ++it) {
            index.emplace(it->key, it);
        }
    }
    ExactLRU &operator=(const ExactLRU &other) {
        if (this == &other) return *this;
        max_entries = other.max_entries;
        lru = other.lru;
        index.clear();
        index.reserve(lru.size());
        for (auto it = lru.begin(); it != lru.end(); ++it) {
            index.emplace(it->key, it);
        }
        return *this;
    }

    void clear() {
        lru.clear();
        index.clear();
    }

    size_t size() const { return lru.size(); }
    bool empty() const { return lru.empty(); }

    const V *find_const(const K &k) const {
        auto it = index.find(k);
        if (it == index.end()) return nullptr;
        return &it->second->val;
    }

    V *find_mut(const K &k) {
        auto it = index.find(k);
        if (it == index.end()) return nullptr;
        return &it->second->val;
    }

    V &touch_or_insert(const K &k, bool move_on_hit, uint64_t *evictions = nullptr) {
        auto it = index.find(k);
        if (it != index.end()) {
            if (move_on_hit) {
                lru.splice(lru.end(), lru, it->second);
            }
            return it->second->val;
        }
        if (lru.size() >= max_entries && !lru.empty()) {
            index.erase(lru.front().key);
            lru.pop_front();
            if (evictions) (*evictions)++;
        }
        lru.push_back(Node{k, V{}});
        auto nit = std::prev(lru.end());
        index.emplace(nit->key, nit);
        return nit->val;
    }

    void erase(const K &k) {
        auto it = index.find(k);
        if (it != index.end()) {
            lru.erase(it->second);
            index.erase(it);
        }
    }

    void pop_front() {
        if (!lru.empty()) {
            index.erase(lru.front().key);
            lru.pop_front();
        }
    }
};

// Insertion-order count map (matches Python dict insertion-order max() tie-breaking!)
template <typename K>
struct OrderedCounts {
    std::vector<std::pair<K, uint32_t>> items;
    uint64_t total = 0;

    bool add(const K &k, uint32_t delta = 1) {
        for (auto &kv : items) {
            if (kv.first == k) {
                kv.second += delta;
                total += delta;
                return true;
            }
        }
        items.emplace_back(k, delta);
        total += delta;
        return false;
    }
};

struct RolePat {
    static constexpr uint8_t MAX_LEN = 12;
    uint8_t len = 0;
    std::array<int16_t, MAX_LEN> pat{};

    bool operator==(const RolePat &o) const {
        if (len != o.len) return false;
        const uint8_t n = std::min<uint8_t>(len, MAX_LEN);
        for (uint8_t i = 0; i < n; ++i) {
            if (pat[i] != o.pat[i]) return false;
        }
        return true;
    }
};

struct RolePatHash {
    size_t operator()(const RolePat &rp) const noexcept {
        const int n = static_cast<int>(std::min<uint8_t>(rp.len, RolePat::MAX_LEN));
        return static_cast<size_t>(cpython311_tuple_hash(rp.pat.data(), n));
    }
};

struct RoleItem {
    bool valid = false;
    RolePat rp{};
    // rev_var[rid] = byte for rid in 0..11; -1 if unset
    std::array<int16_t, 12> rev_var{};
    uint8_t n_vars = 0;
};

struct ATQKey {
    uint8_t sep = 0;
    std::string src;
    bool operator==(const ATQKey &o) const { return sep == o.sep && src == o.src; }
};

struct ATQKeyHash {
    size_t operator()(const ATQKey &k) const noexcept {
        size_t h = std::hash<std::string>{}(k.src);
        h ^= static_cast<size_t>(k.sep) + 0x9e3779b97f4a7c15ULL + (h << 6) + (h >> 2);
        return h;
    }
};

struct ATQEntry {
    std::string dst;
    int64_t step_pos = 0;
    bool ambig = false;
};

struct BoundedATQState {
    int32_t max_window = 512;
    int32_t max_edges = 256;
    ExactLRU<ATQKey, ATQEntry, ATQKeyHash> edges;
    int64_t step_pos = 0;
    std::string cur_token;
    std::string prev_token;
    bool has_prev_token = false;
    uint8_t prev_sep = 0;
    bool has_prev_sep = false;
    uint64_t edge_caps_hit = 0;

    void init(int32_t mw, int32_t me) {
        max_window = mw;
        max_edges = std::min(me, mw);
        edges.max_entries = static_cast<size_t>(max_edges) + 4;
        reset();
    }

    void reset() {
        edges.clear();
        step_pos = 0;
        cur_token.clear();
        prev_token.clear();
        has_prev_token = false;
        prev_sep = 0;
        has_prev_sep = false;
    }

    void evict_expired(uint64_t *evictions) {
        int64_t cutoff = step_pos - static_cast<int64_t>(max_window);
        while (!edges.empty()) {
            if (edges.lru.front().val.step_pos < cutoff) {
                edges.pop_front();
                if (evictions) (*evictions)++;
            } else {
                break;
            }
        }
        while (static_cast<int32_t>(edges.size()) > max_edges) {
            edges.pop_front();
            edge_caps_hit++;
            if (evictions) (*evictions)++;
        }
    }

    void step(uint8_t b, uint64_t *evictions) {
        step_pos++;
        if (b == 10) {
            edges.clear();
            cur_token.clear();
            prev_token.clear();
            has_prev_token = false;
            has_prev_sep = false;
            return;
        }
        if (is_var_byte(b)) {
            if (cur_token.size() < 32) cur_token.push_back(static_cast<char>(b));
        } else {
            if (!cur_token.empty()) {
                std::string tok = cur_token;
                if (has_prev_token && has_prev_sep) {
                    ATQKey key{prev_sep, prev_token};
                    bool ambig = false;
                    const ATQEntry *pe = edges.find_const(key);
                    if (pe != nullptr) {
                        if (pe->step_pos >= step_pos - static_cast<int64_t>(max_window) && pe->dst != tok) {
                            ambig = true;
                        }
                        edges.erase(key);
                    }
                    ATQEntry &ne = edges.touch_or_insert(key, true, evictions);
                    ne.dst = tok;
                    ne.step_pos = step_pos;
                    ne.ambig = ambig;
                }
                prev_token = std::move(tok);
                has_prev_token = true;
                cur_token.clear();
            } else {
                has_prev_token = false;
            }
            prev_sep = b;
            has_prev_sep = true;
        }
        evict_expired(evictions);
    }

    // Returns: 0 = no match, 1 = match (out_sym, out_score), 2 = ambiguous
    int query(uint8_t &out_sym, double &out_score, uint64_t *evictions) {
        evict_expired(evictions);
        if (has_prev_token && has_prev_sep) {
            ATQKey key{prev_sep, prev_token};
            const ATQEntry *e = edges.find_const(key);
            if (e != nullptr) {
                if (e->ambig) return 2;
                if (cur_token.empty()) {
                    if (!e->dst.empty()) {
                        out_sym = static_cast<uint8_t>(e->dst[0]);
                        out_score = 100.0;
                        return 1;
                    }
                } else {
                    if (e->dst.size() > cur_token.size() &&
                        std::memcmp(e->dst.data(), cur_token.data(), cur_token.size()) == 0) {
                        out_sym = static_cast<uint8_t>(e->dst[cur_token.size()]);
                        out_score = 100.0;
                        return 1;
                    }
                    if (e->dst == cur_token) {
                        ATQKey nkey{prev_sep, e->dst};
                        const ATQEntry *ne = edges.find_const(nkey);
                        if (ne != nullptr && !ne->ambig) {
                            out_sym = prev_sep;
                            out_score = 90.0;
                            return 1;
                        }
                    }
                }
            }
        }
        return 0;
    }
};

struct CASMEpisodeState {
    int32_t max_spans = 64;
    std::deque<std::pair<std::string, std::string>> ep_spans;
    std::unordered_map<std::string, std::string> ep_by_anchor;
    std::string cur_anchor;
    bool has_cur_anchor = false;
    std::string cur_span;

    void reset() {
        ep_spans.clear();
        ep_by_anchor.clear();
        cur_anchor.clear();
        has_cur_anchor = false;
        cur_span.clear();
    }
};

struct StreamState {
    ExactLRU<std::string, std::deque<int64_t>> exact_anchor_idx;
    BoundedATQState atq;
    CASMEpisodeState casm_ep;
    std::vector<uint8_t> history;
    double online_mech_odds[7]{};

    StreamState() : exact_anchor_idx(8192) {}
};

struct PtrResult {
    int32_t mech = OMEGA_MECH_NONE;
    std::string slot_key;
    int32_t n_active = 0;
    std::array<uint8_t, 256> active_syms{};
    std::array<double, 256> active_probs{};
    std::array<uint8_t, 256> is_active{};
    double q_bg = 0.0;
    double h_ptr = 8.0;
    bool ambig = false;
};

// Binary serialization helpers with FNV-1a 64-bit checksum
struct BinWriter {
    std::vector<uint8_t> buf;
    template <typename T>
    void pod(const T &v) {
        size_t old = buf.size();
        buf.resize(old + sizeof(T));
        std::memcpy(buf.data() + old, &v, sizeof(T));
    }
    void str(const std::string &s) {
        uint32_t n = static_cast<uint32_t>(s.size());
        pod(n);
        if (n > 0) {
            size_t old = buf.size();
            buf.resize(old + n);
            std::memcpy(buf.data() + old, s.data(), n);
        }
    }
};

struct BinReader {
    const uint8_t *p = nullptr;
    size_t n = 0;
    size_t off = 0;
    bool ok = true;

    template <typename T>
    T pod() {
        T v{};
        if (sizeof(T) > n - off) {
            ok = false;
            return v;
        }
        std::memcpy(&v, p + off, sizeof(T));
        off += sizeof(T);
        return v;
    }
    std::string str(size_t max_len = 64) {
        uint32_t len = pod<uint32_t>();
        if (!ok || static_cast<size_t>(len) > max_len || static_cast<size_t>(len) > n - off) {
            ok = false;
            return {};
        }
        std::string s(reinterpret_cast<const char *>(p + off), len);
        off += len;
        return s;
    }
};

inline uint64_t fnv1a_64(const uint8_t *data, size_t len) {
    uint64_t h = 14695981039346656037ULL;
    for (size_t i = 0; i < len; ++i) {
        h ^= static_cast<uint64_t>(data[i]);
        h *= 1099511628211ULL;
    }
    return h;
}

} // namespace

struct OmegaR2Engine {
    OmegaR2Config cfg{};

    // Persistent learned model parameters
    std::vector<ExactLRU<std::string, OrderedCounts<uint8_t>>> ppmd_tables;
    std::array<uint32_t, 256> unigram{};
    uint64_t unigram_total = 0;

    ExactLRU<std::string, OrderedCounts<std::string>> casm_span_bind;
    ExactLRU<std::string, OrderedCounts<uint8_t>> casm_span_term;

    ExactLRU<RolePat, OrderedCounts<int16_t>, RolePatHash> role_trans;

    double mech_log_odds[7]{};
    std::unordered_map<std::string, double> slot_log_odds;

    // Live stream state
    StreamState stream;

    // Accounting
    uint64_t current_mem_bytes = 0;
    uint64_t peak_mem_bytes = 0;
    uint64_t evictions = 0;

    explicit OmegaR2Engine(const OmegaR2Config &c)
        : cfg(c),
          ppmd_tables(static_cast<size_t>(c.max_order) + 1),
          casm_span_bind(static_cast<size_t>(c.max_casm_bindings)),
          casm_span_term(static_cast<size_t>(c.max_casm_bindings)),
          role_trans(12288) {
        for (int L = 0; L <= c.max_order; ++L) {
            ppmd_tables[L].max_entries = static_cast<size_t>(c.max_contexts);
        }
        mech_log_odds[OMEGA_MECH_NONE] = 0.0;
        mech_log_odds[OMEGA_MECH_CASM_SPAN] = 1.5;
        mech_log_odds[OMEGA_MECH_ATQ_GRAPH] = 1.2;
        mech_log_odds[OMEGA_MECH_EXACT_4] = -0.5;
        mech_log_odds[OMEGA_MECH_EXACT_3] = -1.0;
        mech_log_odds[OMEGA_MECH_EXACT_2] = -2.2;
        mech_log_odds[OMEGA_MECH_ROLE_TRANS] = -0.8;

        stream.atq.init(cfg.atq_max_window, cfg.atq_max_edges);
        stream.casm_ep.max_spans = cfg.max_casm_spans;
        reset_stream(stream);
        recompute_mem();
    }

    void reset_stream(StreamState &st) const {
        st.exact_anchor_idx.clear();
        st.atq.init(cfg.atq_max_window, cfg.atq_max_edges);
        st.casm_ep.max_spans = cfg.max_casm_spans;
        st.casm_ep.reset();
        st.history.clear();
        for (int i = 0; i < 7; ++i) st.online_mech_odds[i] = mech_log_odds[i];
    }

    uint64_t estimate_mem_bytes() const {
        uint64_t m = sizeof(OmegaR2Engine);
        for (int L = 1; L <= cfg.max_order; ++L) {
            m += static_cast<uint64_t>(ppmd_tables[L].size()) * 96ULL;
        }
        m += static_cast<uint64_t>(casm_span_bind.size()) * 96ULL;
        m += static_cast<uint64_t>(casm_span_term.size()) * 64ULL;
        m += static_cast<uint64_t>(role_trans.size()) * 112ULL;
        m += static_cast<uint64_t>(slot_log_odds.size()) * 64ULL;
        m += static_cast<uint64_t>(stream.history.capacity());
        m += static_cast<uint64_t>(stream.exact_anchor_idx.size()) * 96ULL;
        m += static_cast<uint64_t>(stream.atq.edges.size()) * 96ULL;
        return m;
    }

    void recompute_mem() {
        current_mem_bytes = estimate_mem_bytes();
        if (current_mem_bytes > peak_mem_bytes) peak_mem_bytes = current_mem_bytes;
    }

    // ---- FastStrongPPMD (Exact Gen-18 semantics) ----
    void ppmd_update(const uint8_t *hist, size_t pos, uint8_t sym) {
        unigram[sym]++;
        unigram_total++;
        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            std::string key(reinterpret_cast<const char *>(hist + pos - L), static_cast<size_t>(L));
            OrderedCounts<uint8_t> &d = ppmd_tables[L].touch_or_insert(key, true, &evictions);
            bool existed = d.add(sym, 1U);
            if (existed) break;
        }
    }

    double ppmd_predict_prob(const uint8_t *hist, size_t pos, uint8_t sym) const {
        uint8_t excluded[256] = {0};
        int n_excl = 0;
        double rem_mass = 1.0;
        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            std::string key(reinterpret_cast<const char *>(hist + pos - L), static_cast<size_t>(L));
            const OrderedCounts<uint8_t> *d = ppmd_tables[L].find_const(key);
            if (!d || d->items.empty()) continue;
            uint64_t tot = 0;
            int u_cnt = 0;
            uint32_t sym_cnt = 0;
            for (const auto &kv : d->items) {
                if (!excluded[kv.first]) {
                    tot += kv.second;
                    u_cnt++;
                    if (kv.first == sym) sym_cnt = kv.second;
                }
            }
            if (tot == 0) continue;
            if (sym_cnt > 0) {
                return rem_mass * ((static_cast<double>(sym_cnt) - 0.5) / static_cast<double>(tot));
            }
            for (const auto &kv : d->items) {
                if (!excluded[kv.first]) {
                    excluded[kv.first] = 1;
                    n_excl++;
                }
            }
            rem_mass *= (0.5 * static_cast<double>(u_cnt)) / static_cast<double>(tot);
            if (rem_mass < 1e-15) break;
        }
        if (rem_mass > 1e-15) {
            uint64_t u_tot = 0;
            int u_cnt = 0;
            uint32_t sym_cnt = 0;
            for (int s = 0; s < 256; ++s) {
                if (unigram[s] > 0 && !excluded[s]) {
                    u_tot += unigram[s];
                    u_cnt++;
                    if (s == sym) sym_cnt = unigram[s];
                }
            }
            if (u_tot > 0) {
                if (sym_cnt > 0) {
                    return rem_mass * ((static_cast<double>(sym_cnt) - 0.5) / static_cast<double>(u_tot));
                }
                for (int s = 0; s < 256; ++s) {
                    if (unigram[s] > 0 && !excluded[s]) {
                        excluded[s] = 1;
                        n_excl++;
                    }
                }
                rem_mass *= (0.5 * static_cast<double>(u_cnt)) / static_cast<double>(u_tot);
            }
        }
        int rem_syms = std::max(1, 256 - n_excl);
        return std::max(1e-12, rem_mass / static_cast<double>(rem_syms));
    }

    void ppmd_predict_dist(const uint8_t *hist, size_t pos, double out_probs[256]) const {
        uint8_t seen[256] = {0};
        double seen_probs[256];
        int n_seen = 0;
        double rem_mass = 1.0;
        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            std::string key(reinterpret_cast<const char *>(hist + pos - L), static_cast<size_t>(L));
            const OrderedCounts<uint8_t> *d = ppmd_tables[L].find_const(key);
            if (!d || d->items.empty()) continue;
            uint64_t tot = 0;
            int u_cnt = 0;
            for (const auto &kv : d->items) {
                if (!seen[kv.first]) {
                    tot += kv.second;
                    u_cnt++;
                }
            }
            if (tot == 0) continue;
            double inv_tot = rem_mass / static_cast<double>(tot);
            for (const auto &kv : d->items) {
                if (!seen[kv.first]) {
                    seen[kv.first] = 1;
                    seen_probs[kv.first] = (static_cast<double>(kv.second) - 0.5) * inv_tot;
                    n_seen++;
                }
            }
            rem_mass *= (0.5 * static_cast<double>(u_cnt)) / static_cast<double>(tot);
            if (rem_mass < 1e-12) break;
        }
        if (rem_mass > 1e-12) {
            uint64_t u_tot = 0;
            int u_cnt = 0;
            for (int s = 0; s < 256; ++s) {
                if (unigram[s] > 0 && !seen[s]) {
                    u_tot += unigram[s];
                    u_cnt++;
                }
            }
            if (u_tot > 0) {
                double inv_u = rem_mass / static_cast<double>(u_tot);
                for (int s = 0; s < 256; ++s) {
                    if (unigram[s] > 0 && !seen[s]) {
                        seen[s] = 1;
                        seen_probs[s] = (static_cast<double>(unigram[s]) - 0.5) * inv_u;
                        n_seen++;
                    }
                }
                rem_mass *= (0.5 * static_cast<double>(u_cnt)) / static_cast<double>(u_tot);
            }
        }
        int rem_syms = 256 - n_seen;
        double bg = (rem_mass > 0.0 && rem_syms > 0) ? (rem_mass / static_cast<double>(rem_syms)) : 0.0;
        double s_tot = 0.0;
        for (int s = 0; s < 256; ++s) {
            double v = seen[s] ? seen_probs[s] : bg;
            out_probs[s] = v;
            s_tot += v;
        }
        if (s_tot > 0.0) {
            double inv_s = 1.0 / s_tot;
            for (int s = 0; s < 256; ++s) out_probs[s] *= inv_s;
        } else {
            for (int s = 0; s < 256; ++s) out_probs[s] = 1.0 / 256.0;
        }
    }

    // Exact match to FastStrongPPMD.context_entropy_and_count (un-discounted p = cnt / tot!)
    void ppmd_context_entropy_and_count(
        const uint8_t *hist, size_t pos,
        double &out_ent, int32_t &out_cnt, int32_t &out_order
    ) const {
        int max_l = std::min<int>(cfg.max_order, static_cast<int>(pos));
        for (int L = max_l; L >= 1; --L) {
            std::string key(reinterpret_cast<const char *>(hist + pos - L), static_cast<size_t>(L));
            const OrderedCounts<uint8_t> *d = ppmd_tables[L].find_const(key);
            if (d && d->total > 0) {
                double inv_tot = 1.0 / static_cast<double>(d->total);
                double ent = 0.0;
                for (const auto &kv : d->items) {
                    double p = static_cast<double>(kv.second) * inv_tot;
                    ent -= p * std::log2(p);
                }
                int u_cnt = static_cast<int>(d->items.size());
                if (u_cnt < 256) {
                    double esc = 0.5 * static_cast<double>(u_cnt) * inv_tot;
                    ent = std::min(8.0, ent + esc * std::log2(static_cast<double>(std::max(2, 256 - u_cnt))) * 0.25);
                }
                out_ent = std::min(8.0, ent);
                out_cnt = static_cast<int32_t>(d->total);
                out_order = L;
                return;
            }
        }
        out_ent = 7.8;
        out_cnt = 0;
        out_order = 0;
    }

    // ---- CASM (Exact Gen-18 semantics) ----
    void casm_record_binding(const std::string &dst_a, const std::string &src_a, uint8_t term_b) {
        OrderedCounts<std::string> &bd = casm_span_bind.touch_or_insert(dst_a, true, &evictions);
        bd.add(src_a, 1U);
        // Python: span_term does NOT move_to_end on hit
        OrderedCounts<uint8_t> &td = casm_span_term.touch_or_insert(dst_a, false, &evictions);
        td.add(term_b, 1U);
    }

    void casm_commit_span(CASMEpisodeState &ep, const std::string &span, const std::string &anchor, uint8_t term_b, bool learn) {
        if (learn && span.size() >= 2) {
            for (auto it = ep.ep_spans.rbegin(); it != ep.ep_spans.rend(); ++it) {
                if (it->second == span && it->first != anchor) {
                    casm_record_binding(anchor, it->first, term_b);
                    break;
                }
            }
        }
        if (static_cast<int32_t>(ep.ep_spans.size()) >= ep.max_spans && !ep.ep_spans.empty()) {
            ep.ep_spans.pop_front();
        }
        ep.ep_spans.emplace_back(anchor, span);
        ep.ep_by_anchor[anchor] = span;
    }

    void casm_step(CASMEpisodeState &ep, uint8_t b, const std::vector<uint8_t> &hist, bool learn) {
        if (b == 10) {
            if (!ep.cur_span.empty() && ep.has_cur_anchor) {
                casm_commit_span(ep, ep.cur_span, ep.cur_anchor, 10, learn);
            }
            ep.reset();
            return;
        }
        if (is_var_byte(b)) {
            if (ep.cur_span.empty()) {
                size_t pos = hist.size();
                if (pos >= 3) {
                    ep.cur_anchor.assign(reinterpret_cast<const char *>(hist.data() + pos - 3), 3);
                } else {
                    ep.cur_anchor.assign(reinterpret_cast<const char *>(hist.data()), pos);
                }
                ep.has_cur_anchor = true;
            }
            if (ep.cur_span.size() < 32) ep.cur_span.push_back(static_cast<char>(b));
        } else {
            if (!ep.cur_span.empty() && ep.has_cur_anchor) {
                casm_commit_span(ep, ep.cur_span, ep.cur_anchor, b, learn);
            }
            ep.cur_span.clear();
            ep.has_cur_anchor = false;
        }
    }

    bool casm_query(const CASMEpisodeState &ep, const std::vector<uint8_t> &hist, uint8_t &out_sym, double &out_score, std::string &out_sk) const {
        size_t pos = hist.size();
        if (pos < 3) return false;
        std::string dst_a;
        std::string pref;
        if (!ep.cur_span.empty() && ep.has_cur_anchor) {
            dst_a = ep.cur_anchor;
            pref = ep.cur_span;
        } else {
            dst_a.assign(reinterpret_cast<const char *>(hist.data() + pos - 3), 3);
        }
        const OrderedCounts<std::string> *bd = casm_span_bind.find_const(dst_a);
        if (!bd || bd->items.empty()) return false;
        const std::string *best_src = nullptr;
        uint32_t best_cnt = 0;
        for (const auto &kv : bd->items) {
            if (best_src == nullptr || kv.second > best_cnt) {
                best_src = &kv.first;
                best_cnt = kv.second;
            }
        }
        if (static_cast<double>(best_cnt) / static_cast<double>(bd->total) < 0.35) return false;
        auto it = ep.ep_by_anchor.find(*best_src);
        if (it == ep.ep_by_anchor.end() || it->second.empty()) return false;
        const std::string &src_span = it->second;
        if (pref.size() < src_span.size() && std::memcmp(src_span.data(), pref.data(), pref.size()) == 0) {
            out_sym = static_cast<uint8_t>(src_span[pref.size()]);
            out_score = 100.0;
            out_sk = "sb:" + bytes_to_hex(dst_a);
            return true;
        }
        if (pref == src_span) {
            const OrderedCounts<uint8_t> *td = casm_span_term.find_const(dst_a);
            if (td && !td->items.empty()) {
                uint8_t term_b = td->items[0].first;
                uint32_t t_best = td->items[0].second;
                for (size_t i = 1; i < td->items.size(); ++i) {
                    if (td->items[i].second > t_best) {
                        t_best = td->items[i].second;
                        term_b = td->items[i].first;
                    }
                }
                out_sym = term_b;
                out_score = 80.0;
                out_sk = "sb:" + bytes_to_hex(dst_a);
                return true;
            }
        }
        return false;
    }

    // ---- Stabilizer Roles ----
    static void extract_roles(const std::vector<uint8_t> &hist, size_t pos, std::array<RoleItem, 5> &out_roles) {
        static constexpr int LENS[5] = {12, 10, 8, 6, 4};
        for (int idx = 0; idx < 5; ++idx) {
            int L = LENS[idx];
            out_roles[idx].valid = false;
            if (pos < static_cast<size_t>(L)) continue;
            RoleItem &ri = out_roles[idx];
            ri.valid = true;
            ri.rp.len = static_cast<uint8_t>(L);
            ri.n_vars = 0;
            int16_t fwd[256];
            std::fill(std::begin(fwd), std::end(fwd), static_cast<int16_t>(-1));
            ri.rev_var.fill(-1);
            int16_t nxt_id = 0;
            for (int i = 0; i < L; ++i) {
                uint8_t b = hist[pos - L + i];
                if (is_var_byte(b)) {
                    int16_t rid = fwd[b];
                    if (rid < 0) {
                        rid = nxt_id++;
                        fwd[b] = rid;
                        ri.rev_var[rid] = static_cast<int16_t>(b);
                        ri.n_vars = static_cast<uint8_t>(nxt_id);
                    }
                    ri.rp.pat[i] = rid;
                } else {
                    ri.rp.pat[i] = static_cast<int16_t>(-1 - static_cast<int>(b));
                }
            }
        }
    }

    static std::string make_rt_slot_key(const RolePat &rp) {
        uint64_t h = cpython311_tuple_hash(rp.pat.data(), static_cast<int>(rp.len)) & 0xFFFFULL;
        char buf[16];
        std::snprintf(buf, sizeof(buf), "rt:%x", static_cast<unsigned int>(h));
        return std::string(buf);
    }

    void index_stream_pos(StreamState &st, size_t pos) {
        for (int L : {2, 3, 4}) {
            if (pos >= static_cast<size_t>(L)) {
                std::string key(reinterpret_cast<const char *>(st.history.data() + pos - L), static_cast<size_t>(L));
                auto &dq = st.exact_anchor_idx.touch_or_insert(key, true, &evictions);
                if (dq.size() >= 8) dq.pop_front();
                dq.push_back(static_cast<int64_t>(pos));
            }
        }
    }

    // ---- Pointer Predict (Exact Gen-18 linear normalization, up to 256 active symbols!) ----
    void pointer_predict(
        StreamState &st,
        const std::array<RoleItem, 5> *precomp_roles,
        std::array<RoleItem, 5> &out_roles,
        bool &roles_computed,
        PtrResult &out,
        OmegaR2RunStats *stats
    ) const {
        out = PtrResult{};
        const auto &h = st.history;
        size_t pos = h.size();
        double scores[256] = {0.0};
        uint8_t has_score[256] = {0};
        int n_scores = 0;
        auto add_score = [&](uint8_t sym, double val) {
            if (!has_score[sym]) {
                has_score[sym] = 1;
                n_scores++;
            }
            scores[sym] += val;
        };

        bool ambig_abstain = false;

        // 0. CASM
        if (cfg.use_casm) {
            uint8_t c_sym = 0;
            double c_sc = 0.0;
            std::string c_sk;
            if (casm_query(st.casm_ep, h, c_sym, c_sc, c_sk)) {
                add_score(c_sym, c_sc);
                out.mech = OMEGA_MECH_CASM_SPAN;
                out.slot_key = std::move(c_sk);
                if (stats) stats->casm_hits++;
            }
        }

        // 1. ATQ
        if (n_scores == 0 && cfg.use_atq) {
            uint8_t a_sym = 0;
            double a_sc = 0.0;
            int ar = st.atq.query(a_sym, a_sc, nullptr);
            if (ar == 2) {
                ambig_abstain = true;
                if (stats) stats->atq_ambig_abstentions++;
            } else if (ar == 1) {
                add_score(a_sym, a_sc);
                out.mech = OMEGA_MECH_ATQ_GRAPH;
                out.slot_key = "atq";
            }
        }

        // 2. High-confidence Stabilizer Role Quotient
        roles_computed = (precomp_roles != nullptr);
        const std::array<RoleItem, 5> *rmap = precomp_roles;
        if (n_scores == 0 && !ambig_abstain) {
            if (rmap == nullptr) {
                extract_roles(h, pos, out_roles);
                roles_computed = true;
                rmap = &out_roles;
            }
            double rt_scores[256] = {0.0};
            uint8_t rt_has[256] = {0};
            int rt_n = 0;
            std::string rt_sk;
            int rt_len = 0;
            static constexpr int LENS[5] = {12, 10, 8, 6, 4};
            for (int idx = 0; idx < 5; ++idx) {
                const RoleItem &ri = (*rmap)[idx];
                if (!ri.valid) continue;
                const OrderedCounts<int16_t> *rd = role_trans.find_const(ri.rp);
                if (!rd || rd->total == 0) continue;
                double w = std::pow(2.5, static_cast<double>(LENS[idx] - 2));
                double inv_t = 1.0 / static_cast<double>(rd->total);
                for (const auto &kv : rd->items) {
                    int16_t rid = kv.first;
                    int bval = -1;
                    if (rid < 0) {
                        bval = -1 - static_cast<int>(rid);
                    } else if (rid < 12) {
                        bval = static_cast<int>(ri.rev_var[rid]);
                    }
                    if (bval >= 0 && bval < 256) {
                        if (!rt_has[bval]) {
                            rt_has[bval] = 1;
                            rt_n++;
                        }
                        rt_scores[bval] += w * (static_cast<double>(kv.second) * inv_t);
                    }
                }
                if (rt_n > 0) {
                    rt_sk = make_rt_slot_key(ri.rp);
                    rt_len = LENS[idx];
                    break;
                }
            }
            double sl = 0.0;
            if (rt_n > 0 && rt_len >= 6) {
                auto it = slot_log_odds.find(rt_sk);
                if (it != slot_log_odds.end()) sl = it->second;
            }
            if (rt_n > 0 && rt_len >= 6 && sl > 0.8) {
                for (int s = 0; s < 256; ++s) {
                    if (rt_has[s]) add_score(static_cast<uint8_t>(s), rt_scores[s]);
                }
                out.mech = OMEGA_MECH_ROLE_TRANS;
                out.slot_key = std::move(rt_sk);
            }
        }

        // 3. O(1) Exact Suffix-Anchor
        if (n_scores == 0 && !ambig_abstain) {
            for (int L : {4, 3, 2}) {
                if (pos >= static_cast<size_t>(L)) {
                    std::string key(reinterpret_cast<const char *>(h.data() + pos - L), static_cast<size_t>(L));
                    const auto *dq = st.exact_anchor_idx.find_const(key);
                    if (dq && !dq->empty()) {
                        double base_w = std::pow(4.0, static_cast<double>(L));
                        for (int64_t p : *dq) {
                            int64_t dist = static_cast<int64_t>(pos) - p;
                            if (dist > 0 && dist <= static_cast<int64_t>(cfg.window_size) && p < static_cast<int64_t>(pos)) {
                                uint8_t nxt = h[static_cast<size_t>(p)];
                                add_score(nxt, base_w / (1.0 + 0.005 * static_cast<double>(dist)));
                            }
                        }
                    }
                    if (n_scores > 0) {
                        out.mech = (L == 4) ? OMEGA_MECH_EXACT_4 : (L == 3 ? OMEGA_MECH_EXACT_3 : OMEGA_MECH_EXACT_2);
                        out.slot_key = (L == 4) ? "ex4" : (L == 3 ? "ex3" : "ex2");
                        break;
                    }
                }
            }
        }

        // 4. Stabilizer Role fallback
        if (n_scores == 0 && !ambig_abstain && rmap != nullptr) {
            static constexpr int LENS[5] = {12, 10, 8, 6, 4};
            for (int idx = 0; idx < 5; ++idx) {
                const RoleItem &ri = (*rmap)[idx];
                if (!ri.valid) continue;
                const OrderedCounts<int16_t> *rd = role_trans.find_const(ri.rp);
                if (!rd || rd->total == 0) continue;
                double w = std::pow(2.5, static_cast<double>(LENS[idx] - 2));
                double inv_t = 1.0 / static_cast<double>(rd->total);
                for (const auto &kv : rd->items) {
                    int16_t rid = kv.first;
                    int bval = -1;
                    if (rid < 0) {
                        bval = -1 - static_cast<int>(rid);
                    } else if (rid < 12) {
                        bval = static_cast<int>(ri.rev_var[rid]);
                    }
                    if (bval >= 0 && bval < 256) {
                        add_score(static_cast<uint8_t>(bval), w * (static_cast<double>(kv.second) * inv_t));
                    }
                }
                if (n_scores > 0) {
                    out.mech = OMEGA_MECH_ROLE_TRANS;
                    out.slot_key = make_rt_slot_key(ri.rp);
                    break;
                }
            }
        }

        if (n_scores == 0) {
            out.mech = OMEGA_MECH_NONE;
            out.h_ptr = 8.0;
            out.ambig = ambig_abstain;
            return;
        }

        // Exact linear normalization: ptr_dist[k] = 0.97 * (v / tot_s)
        double tot_s = 0.0;
        for (int s = 0; s < 256; ++s) {
            if (has_score[s]) tot_s += scores[s];
        }
        double h_ptr = 0.0;
        int k_idx = 0;
        for (int s = 0; s < 256; ++s) {
            if (has_score[s]) {
                double p = 0.97 * (scores[s] / tot_s);
                out.active_syms[k_idx] = static_cast<uint8_t>(s);
                out.active_probs[k_idx] = p;
                out.is_active[s] = 1;
                k_idx++;
                if (p > 1e-12) h_ptr -= p * std::log2(p);
            }
        }
        out.n_active = k_idx;
        int rem_n = std::max(1, 256 - k_idx);
        out.q_bg = 0.03 / static_cast<double>(rem_n);
        h_ptr -= static_cast<double>(rem_n) * out.q_bg * std::log2(out.q_bg);
        out.h_ptr = std::min(8.0, h_ptr);
        out.ambig = false;
    }

    // ---- Exact _compute_alpha (Gen-18) ----
    double compute_alpha(
        const StreamState &st,
        const uint8_t *hist, size_t pos,
        const PtrResult &ptr,
        bool online,
        double &out_h_lit,
        int32_t &out_lit_cnt,
        int32_t &out_lit_order
    ) const {
        if (ptr.mech == OMEGA_MECH_NONE) {
            out_h_lit = 7.8;
            out_lit_cnt = 0;
            out_lit_order = 0;
            return 0.0;
        }
        ppmd_context_entropy_and_count(hist, pos, out_h_lit, out_lit_cnt, out_lit_order);
        double base_odds = online ? st.online_mech_odds[ptr.mech] : mech_log_odds[ptr.mech];
        double slot_odds = 0.0;
        if (ptr.slot_key.size() >= 3 &&
            ((ptr.slot_key[0] == 's' && ptr.slot_key[1] == 'b' && ptr.slot_key[2] == ':') ||
             (ptr.slot_key[0] == 'r' && ptr.slot_key[1] == 't' && ptr.slot_key[2] == ':'))) {
            auto it = slot_log_odds.find(ptr.slot_key);
            if (it != slot_log_odds.end()) slot_odds = it->second;
        }
        double delta_h = out_h_lit - ptr.h_ptr;

        if (ptr.mech == OMEGA_MECH_CASM_SPAN || ptr.mech == OMEGA_MECH_ATQ_GRAPH) {
            double boost = (out_lit_cnt == 0 || out_h_lit > 1.8) ? 4.5 : 0.0;
            double logit = std::max(base_odds, 0.2) + slot_odds + boost
                         + 0.40 * std::max(-4.0, std::min(6.0, delta_h));
            return 1.0 / (1.0 + std::exp(-std::max(-18.0, std::min(18.0, logit))));
        }

        int exact_len = 0;
        if (ptr.mech == OMEGA_MECH_EXACT_4) exact_len = 4;
        else if (ptr.mech == OMEGA_MECH_EXACT_3) exact_len = 3;
        else if (ptr.mech == OMEGA_MECH_EXACT_2) exact_len = 2;

        bool longer_exact = (exact_len > out_lit_order && out_lit_order <= 1 && ptr.h_ptr < 1.5);
        double oov_boost = ((out_lit_cnt == 0 && ptr.h_ptr < 2.5) || (longer_exact && !online)) ? 4.5 : 0.0;
        double b_adj = (oov_boost == 0.0) ? base_odds : std::max(base_odds, -0.5);
        double logit = b_adj + slot_odds + oov_boost + 0.35 * std::max(-4.0, std::min(6.0, delta_h));
        return 1.0 / (1.0 + std::exp(-std::max(-18.0, std::min(18.0, logit))));
    }

    // ---- Exact _update_bayesian_evidence ----
    void update_bayesian_evidence(
        StreamState &st,
        int32_t mech,
        const std::string &slot_key,
        double p_lit,
        double p_ptr,
        bool online_only
    ) {
        if (mech == OMEGA_MECH_NONE) return;
        double log_diff = std::max(-4.0, std::min(4.0, std::log(std::max(p_ptr, 1e-9)) - std::log(std::max(p_lit, 1e-9))));
        if (online_only) {
            double cur = st.online_mech_odds[mech];
            st.online_mech_odds[mech] = std::max(-6.0, std::min(6.0, cur + 0.08 * log_diff));
        } else {
            double cur = mech_log_odds[mech];
            mech_log_odds[mech] = std::max(-6.0, std::min(6.0, cur + 0.04 * log_diff));
            st.online_mech_odds[mech] = mech_log_odds[mech];
            if (slot_key.size() >= 3 &&
                ((slot_key[0] == 's' && slot_key[1] == 'b' && slot_key[2] == ':') ||
                 (slot_key[0] == 'r' && slot_key[1] == 't' && slot_key[2] == ':'))) {
                auto it = slot_log_odds.find(slot_key);
                if (it != slot_log_odds.end()) {
                    it->second = std::max(-6.0, std::min(10.0, it->second + 0.35 * log_diff));
                } else if (slot_log_odds.size() < 8192) {
                    slot_log_odds.emplace(slot_key, std::max(-6.0, std::min(10.0, 0.35 * log_diff)));
                }
            }
        }
    }

    // ---- Exact _learn_roles ----
    void learn_roles(StreamState &st, uint8_t nxt, const std::array<RoleItem, 5> &roles_map, double p_lit) {
        static constexpr int LENS[5] = {12, 10, 8, 6, 4};
        for (int idx = 0; idx < 5; ++idx) {
            const RoleItem &ri = roles_map[idx];
            if (!ri.valid) continue;
            const OrderedCounts<int16_t> *rd_ex = role_trans.find_const(ri.rp);
            if (rd_ex && rd_ex->total > 0 && LENS[idx] >= 6) {
                double p_rt = 0.03 / 255.0;
                double inv_t = 1.0 / static_cast<double>(rd_ex->total);
                for (const auto &kv : rd_ex->items) {
                    int16_t rid = kv.first;
                    int bval = (rid < 0) ? (-1 - static_cast<int>(rid)) : (rid < 12 ? static_cast<int>(ri.rev_var[rid]) : -1);
                    if (bval == static_cast<int>(nxt)) {
                        p_rt = 0.97 * (static_cast<double>(kv.second) * inv_t);
                        break;
                    }
                }
                update_bayesian_evidence(st, OMEGA_MECH_ROLE_TRANS, make_rt_slot_key(ri.rp), p_lit, p_rt, false);
            }
            // Find r_sym in rev (variables first, then non-var literals)
            bool has_rsym = false;
            int16_t r_sym = 0;
            for (uint8_t rid = 0; rid < ri.n_vars; ++rid) {
                if (ri.rev_var[rid] == static_cast<int16_t>(nxt)) {
                    r_sym = static_cast<int16_t>(rid);
                    has_rsym = true;
                    break;
                }
            }
            if (!has_rsym && !is_var_byte(nxt)) {
                r_sym = static_cast<int16_t>(-1 - static_cast<int>(nxt));
                has_rsym = true;
            }
            if (has_rsym) {
                OrderedCounts<int16_t> &d = role_trans.touch_or_insert(ri.rp, true, &evictions);
                d.add(r_sym, 1U);
            }
        }
    }

    // ---- Exact _sparse_coherent_prob & _coherent_full_dist ----
    static double sparse_coherent_prob(
        const double p_lit_arr[256],
        const PtrResult &ptr,
        double alpha,
        uint8_t sym,
        int32_t prec_mode,
        uint64_t &tail_underflows
    ) {
        double alpha_q = quantize_prec(alpha, prec_mode);
        double q_bg = quantize_prec(ptr.q_bg, prec_mode);
        double sq_bg = std::sqrt(std::max(0.0, q_bg));
        double sum_sqrt_pl = 0.0;
        double sqrt_pl[256];
        for (int s = 0; s < 256; ++s) {
            double ps = quantize_prec(p_lit_arr[s], prec_mode);
            if (prec_mode != OMEGA_R2_PREC_FP64 && p_lit_arr[s] > 0.0 && ps == 0.0) tail_underflows++;
            double sq = std::sqrt(std::max(0.0, ps));
            sqrt_pl[s] = sq;
            sum_sqrt_pl += sq;
        }
        double bc = sq_bg * sum_sqrt_pl;
        double q_sym = q_bg;
        for (int k = 0; k < ptr.n_active; ++k) {
            uint8_t ks = ptr.active_syms[k];
            double qk = quantize_prec(ptr.active_probs[k], prec_mode);
            bc += sqrt_pl[ks] * (std::sqrt(std::max(0.0, qk)) - sq_bg);
            if (ks == sym) q_sym = qk;
        }
        double cross_w = 2.0 * std::sqrt(std::max(0.0, alpha_q * (1.0 - alpha_q)));
        double Z = 1.0 + cross_w * bc;
        double p_sym = quantize_prec(p_lit_arr[sym], prec_mode);
        double num = (1.0 - alpha_q) * p_sym + alpha_q * q_sym + cross_w * std::sqrt(std::max(0.0, p_sym * q_sym));
        return std::max(1e-12, num / std::max(Z, 1e-12));
    }

    static void coherent_full_dist(
        const double p_lit_arr[256],
        const PtrResult &ptr,
        double alpha,
        int32_t prec_mode,
        double out_probs[256],
        uint64_t &tail_underflows
    ) {
        double alpha_q = quantize_prec(alpha, prec_mode);
        double q_bg = quantize_prec(ptr.q_bg, prec_mode);
        double p_ptr[256];
        for (int s = 0; s < 256; ++s) p_ptr[s] = q_bg;
        for (int k = 0; k < ptr.n_active; ++k) {
            p_ptr[ptr.active_syms[k]] = quantize_prec(ptr.active_probs[k], prec_mode);
        }
        double w_l = std::sqrt(std::max(0.0, 1.0 - alpha_q));
        double w_p = std::sqrt(std::max(0.0, alpha_q));
        double s_tot = 0.0;
        for (int s = 0; s < 256; ++s) {
            double ps = quantize_prec(p_lit_arr[s], prec_mode);
            if (prec_mode != OMEGA_R2_PREC_FP64 && p_lit_arr[s] > 0.0 && ps == 0.0) tail_underflows++;
            double amp = w_l * std::sqrt(std::max(0.0, ps)) + w_p * std::sqrt(std::max(0.0, p_ptr[s]));
            double po = amp * amp;
            out_probs[s] = po;
            s_tot += po;
        }
        double inv_s = 1.0 / std::max(s_tot, 1e-30);
        for (int s = 0; s < 256; ++s) out_probs[s] *= inv_s;
    }

    void predict_full_dist(
        StreamState &st,
        bool online,
        bool coherent_mix,
        int32_t prec_mode,
        double out_probs[256],
        double &out_alpha,
        int32_t &out_ambig,
        uint64_t &tail_underflows
    ) const {
        const auto &h = st.history;
        size_t pos = h.size();
        double p_lit_arr[256];
        ppmd_predict_dist(h.data(), pos, p_lit_arr);
        std::array<RoleItem, 5> roles_buf;
        bool roles_comp = false;
        PtrResult ptr;
        pointer_predict(st, nullptr, roles_buf, roles_comp, ptr, nullptr);
        if (ptr.ambig) {
            for (int s = 0; s < 256; ++s) out_probs[s] = 1.0 / 256.0;
            out_alpha = 0.0;
            out_ambig = 1;
            return;
        }
        out_ambig = 0;
        if (ptr.mech == OMEGA_MECH_NONE) {
            std::memcpy(out_probs, p_lit_arr, sizeof(double) * 256);
            out_alpha = 0.0;
            return;
        }
        double h_lit = 0.0;
        int32_t lit_cnt = 0, lit_ord = 0;
        out_alpha = compute_alpha(st, h.data(), pos, ptr, online, h_lit, lit_cnt, lit_ord);
        if (coherent_mix && out_alpha > 1e-4) {
            coherent_full_dist(p_lit_arr, ptr, out_alpha, prec_mode, out_probs, tail_underflows);
            return;
        }
        double p_ptr[256];
        for (int s = 0; s < 256; ++s) p_ptr[s] = ptr.q_bg;
        for (int k = 0; k < ptr.n_active; ++k) p_ptr[ptr.active_syms[k]] = ptr.active_probs[k];
        double s_tot = 0.0;
        for (int s = 0; s < 256; ++s) {
            double v = (1.0 - out_alpha) * p_lit_arr[s] + out_alpha * p_ptr[s];
            out_probs[s] = v;
            s_tot += v;
        }
        double inv_s = 1.0 / std::max(s_tot, 1e-30);
        for (int s = 0; s < 256; ++s) out_probs[s] *= inv_s;
    }

    // Read-only single-stream frozen evaluation (thread-safe for eval_batch_mt!)
    OmegaR2Status eval_frozen_on_stream(
        StreamState &st,
        const uint8_t *data,
        size_t len,
        bool coherent_mix,
        bool sparse_mix,
        int32_t prec_mode,
        double *out_step_probs,
        OmegaR2StepTrace *out_traces,
        OmegaR2EvalResult &res,
        SteadyClock::time_point deadline_t0
    ) const {
        reset_stream(st);
        double tot_bits = 0.0;
        double sum_a = 0.0;
        uint64_t ops = 0;
        for (size_t i = 0; i < len; ++i) {
            if ((i & 63u) == 0 && ms_since(deadline_t0) >= cfg.max_wall_ms) {
                return OMEGA_R2_ERR_TIMEOUT;
            }
            ops += 10;
            if (static_cast<int64_t>(ops) > cfg.max_ops) {
                return OMEGA_R2_ERR_BUDGET_EXCEEDED;
            }
            uint8_t b = data[i];
            size_t pos = st.history.size();
            std::array<RoleItem, 5> roles_buf;
            bool roles_comp = false;
            PtrResult ptr;
            pointer_predict(st, nullptr, roles_buf, roles_comp, ptr, &res.stats);

            double p = 0.0, alpha = 0.0, p_lit = 0.0, p_ptr = 1.0 / 256.0;
            double h_lit = 7.8;
            int32_t lit_cnt = 0, lit_ord = 0;

            if (ptr.mech == OMEGA_MECH_NONE) {
                p = ppmd_predict_prob(st.history.data(), pos, b);
                alpha = 0.0;
                p_lit = p;
                p_ptr = 1.0 / 256.0;
            } else {
                alpha = compute_alpha(st, st.history.data(), pos, ptr, false, h_lit, lit_cnt, lit_ord);
                p_ptr = ptr.q_bg;
                if (ptr.is_active[b]) {
                    for (int k = 0; k < ptr.n_active; ++k) {
                        if (ptr.active_syms[k] == b) {
                            p_ptr = ptr.active_probs[k];
                            break;
                        }
                    }
                }
                if (coherent_mix && alpha > 1e-4) {
                    double p_lit_arr[256];
                    ppmd_predict_dist(st.history.data(), pos, p_lit_arr);
                    p_lit = p_lit_arr[b];
                    if (sparse_mix) {
                        p = sparse_coherent_prob(p_lit_arr, ptr, alpha, b, prec_mode, res.tail_underflows);
                    } else {
                        double p_full[256];
                        coherent_full_dist(p_lit_arr, ptr, alpha, prec_mode, p_full, res.tail_underflows);
                        p = std::max(1e-12, p_full[b]);
                    }
                } else {
                    p_lit = ppmd_predict_prob(st.history.data(), pos, b);
                    double pl_q = quantize_prec(p_lit, prec_mode);
                    double pp_q = quantize_prec(p_ptr, prec_mode);
                    double a_q = quantize_prec(alpha, prec_mode);
                    p = (1.0 - a_q) * pl_q + a_q * pp_q;
                }
            }

            if (out_step_probs) out_step_probs[i] = p;
            if (out_traces) {
                OmegaR2StepTrace &tr = out_traces[i];
                tr.p_out = p;
                tr.p_lit = p_lit;
                tr.p_ptr = p_ptr;
                tr.alpha = alpha;
                tr.h_lit = h_lit;
                tr.h_ptr = ptr.h_ptr;
                tr.lit_cnt = lit_cnt;
                tr.lit_order = lit_ord;
                tr.mech_id = ptr.mech;
                tr.ptr_active_count = ptr.n_active;
                tr.ambig = ptr.ambig ? 1 : 0;
                std::memset(tr.slot_key, 0, sizeof(tr.slot_key));
                std::strncpy(tr.slot_key, ptr.slot_key.c_str(), sizeof(tr.slot_key) - 1);
            }
            tot_bits += -std::log2(std::max(p, 1e-12));
            sum_a += alpha;

            // Exact Gen-18 frozen stream updates (OUTSIDE if online:)
            // _index_stream_pos(pos)
            for (int L : {2, 3, 4}) {
                if (pos >= static_cast<size_t>(L)) {
                    std::string key(reinterpret_cast<const char *>(st.history.data() + pos - L), static_cast<size_t>(L));
                    auto &dq = st.exact_anchor_idx.touch_or_insert(key, true, nullptr);
                    if (dq.size() >= 8) dq.pop_front();
                    dq.push_back(static_cast<int64_t>(pos));
                }
            }
            st.atq.step(b, nullptr);
            // casm.step(b, history, learn=False)
            if (b == 10) {
                if (!st.casm_ep.cur_span.empty() && st.casm_ep.has_cur_anchor) {
                    if (static_cast<int32_t>(st.casm_ep.ep_spans.size()) >= st.casm_ep.max_spans && !st.casm_ep.ep_spans.empty()) {
                        st.casm_ep.ep_spans.pop_front();
                    }
                    st.casm_ep.ep_spans.emplace_back(st.casm_ep.cur_anchor, st.casm_ep.cur_span);
                    st.casm_ep.ep_by_anchor[st.casm_ep.cur_anchor] = st.casm_ep.cur_span;
                }
                st.casm_ep.reset();
            } else if (is_var_byte(b)) {
                if (st.casm_ep.cur_span.empty()) {
                    if (pos >= 3) {
                        st.casm_ep.cur_anchor.assign(reinterpret_cast<const char *>(st.history.data() + pos - 3), 3);
                    } else {
                        st.casm_ep.cur_anchor.assign(reinterpret_cast<const char *>(st.history.data()), pos);
                    }
                    st.casm_ep.has_cur_anchor = true;
                }
                if (st.casm_ep.cur_span.size() < 32) st.casm_ep.cur_span.push_back(static_cast<char>(b));
            } else {
                if (!st.casm_ep.cur_span.empty() && st.casm_ep.has_cur_anchor) {
                    if (static_cast<int32_t>(st.casm_ep.ep_spans.size()) >= st.casm_ep.max_spans && !st.casm_ep.ep_spans.empty()) {
                        st.casm_ep.ep_spans.pop_front();
                    }
                    st.casm_ep.ep_spans.emplace_back(st.casm_ep.cur_anchor, st.casm_ep.cur_span);
                    st.casm_ep.ep_by_anchor[st.casm_ep.cur_anchor] = st.casm_ep.cur_span;
                }
                st.casm_ep.cur_span.clear();
                st.casm_ep.has_cur_anchor = false;
            }
            st.history.push_back(b);
        }
        size_t denom = std::max<size_t>(1, len);
        res.bpc = tot_bits / static_cast<double>(denom);
        res.mean_alpha = sum_a / static_cast<double>(denom);
        res.stats.bytes_processed = len;
        res.stats.ops_executed = ops;
        res.stats.atq_edge_caps_hit = st.atq.edge_caps_hit;
        return OMEGA_R2_OK;
    }
};

// ---------------- C ABI Implementation ----------------

extern "C" {

void omega_r2_abi_version(int32_t *major, int32_t *minor) {
    if (major) *major = OMEGA_ABI_V2_R2_MAJOR;
    if (minor) *minor = OMEGA_ABI_V2_R2_MINOR;
}

void omega_r2_default_config(OmegaR2Config *cfg) {
    if (!cfg) return;
    cfg->max_order = 5;
    cfg->max_contexts = 16384;
    cfg->window_size = 512;
    cfg->atq_max_window = 512;
    cfg->atq_max_edges = 256;
    cfg->max_casm_spans = 64;
    cfg->max_casm_bindings = 2048;
    cfg->max_memory_bytes = 256LL * 1024LL * 1024LL;
    cfg->max_ops = 50000000LL;
    cfg->max_wall_ms = 30000.0;
    cfg->use_atq = 1;
    cfg->use_casm = 1;
    cfg->use_coherent_mix = 0;
    cfg->use_sparse_mix = 1;
}

OmegaR2Status omega_r2_create(const OmegaR2Config *cfg, OmegaR2Engine **out_eng) {
    if (!cfg || !out_eng) return OMEGA_R2_ERR_NULL_ARG;
    if (cfg->max_order <= 0 || cfg->max_order > 16 ||
        cfg->max_contexts <= 0 || cfg->max_contexts > 1000000 ||
        cfg->window_size <= 0 || cfg->window_size > 1000000 ||
        cfg->atq_max_window <= 0 || cfg->atq_max_window > 1000000 ||
        cfg->atq_max_edges <= 0 || cfg->atq_max_edges > 1000000 ||
        cfg->max_casm_spans <= 0 || cfg->max_casm_spans > 65536 ||
        cfg->max_casm_bindings <= 0 || cfg->max_casm_bindings > 1000000 ||
        cfg->max_memory_bytes <= 0 || cfg->max_ops <= 0 ||
        !std::isfinite(cfg->max_wall_ms) || cfg->max_wall_ms <= 0.0) {
        return OMEGA_R2_ERR_INVALID_BUDGET;
    }
    *out_eng = new OmegaR2Engine(*cfg);
    return OMEGA_R2_OK;
}

void omega_r2_destroy(OmegaR2Engine *eng) {
    delete eng;
}

void omega_r2_reset_stream(OmegaR2Engine *eng) {
    if (!eng) return;
    eng->reset_stream(eng->stream);
}

OmegaR2Status omega_r2_train(
    OmegaR2Engine *eng,
    const uint8_t *data,
    size_t len,
    OmegaR2RunStats *out_stats
) {
    if (!eng || (len > 0 && !data)) return OMEGA_R2_ERR_NULL_ARG;
    auto t0 = SteadyClock::now();
    OmegaR2RunStats st{};
    eng->reset_stream(eng->stream);
    uint64_t ops = 0;

    for (size_t i = 0; i < len; ++i) {
        if ((i & 63u) == 0) {
            if (ms_since(t0) >= eng->cfg.max_wall_ms) return OMEGA_R2_ERR_TIMEOUT;
            eng->recompute_mem();
            if (static_cast<int64_t>(eng->current_mem_bytes) > eng->cfg.max_memory_bytes) {
                return OMEGA_R2_ERR_BUDGET_EXCEEDED;
            }
        }
        ops += 8;
        if (static_cast<int64_t>(ops) > eng->cfg.max_ops) {
            return OMEGA_R2_ERR_BUDGET_EXCEEDED;
        }
        uint8_t b = data[i];
        size_t pos = eng->stream.history.size();

        std::array<RoleItem, 5> roles_map;
        OmegaR2Engine::extract_roles(eng->stream.history, pos, roles_map);
        double p_lit = eng->ppmd_predict_prob(eng->stream.history.data(), pos, b);

        std::array<RoleItem, 5> dummy_roles;
        bool dummy_comp = true;
        PtrResult ptr;
        eng->pointer_predict(eng->stream, &roles_map, dummy_roles, dummy_comp, ptr, &st);
        if (ptr.mech != OMEGA_MECH_NONE) {
            double p_ptr = ptr.q_bg;
            if (ptr.is_active[b]) {
                for (int k = 0; k < ptr.n_active; ++k) {
                    if (ptr.active_syms[k] == b) {
                        p_ptr = ptr.active_probs[k];
                        break;
                    }
                }
            }
            eng->update_bayesian_evidence(eng->stream, ptr.mech, ptr.slot_key, p_lit, p_ptr, false);
        }

        eng->ppmd_update(eng->stream.history.data(), pos, b);
        eng->learn_roles(eng->stream, b, roles_map, p_lit);
        eng->index_stream_pos(eng->stream, pos);
        eng->stream.atq.step(b, &eng->evictions);
        eng->casm_step(eng->stream.casm_ep, b, eng->stream.history, true);
        eng->stream.history.push_back(b);
    }

    eng->recompute_mem();
    st.wall_ms = ms_since(t0);
    st.bytes_processed = len;
    st.ops_executed = ops;
    st.current_mem_bytes = eng->current_mem_bytes;
    st.peak_mem_bytes = eng->peak_mem_bytes;
    st.evictions = eng->evictions;
    st.atq_edge_caps_hit = eng->stream.atq.edge_caps_hit;
    if (out_stats) *out_stats = st;
    return OMEGA_R2_OK;
}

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
) {
    if (!eng || (len > 0 && !data) || !out_res) return OMEGA_R2_ERR_NULL_ARG;
    auto t0 = SteadyClock::now();
    OmegaR2EvalResult res{};

    if (!online) {
        OmegaR2Status s = eng->eval_frozen_on_stream(
            eng->stream, data, len, coherent_mix != 0, sparse_mix != 0,
            precision_mode, out_step_probs, out_traces, res, t0
        );
        if (s != OMEGA_R2_OK) return s;
        eng->recompute_mem();
        res.stats.wall_ms = ms_since(t0);
        res.stats.current_mem_bytes = eng->current_mem_bytes;
        res.stats.peak_mem_bytes = eng->peak_mem_bytes;
        res.stats.evictions = eng->evictions;
        *out_res = res;
        return OMEGA_R2_OK;
    }

    // Online evaluation
    eng->reset_stream(eng->stream);
    double tot_bits = 0.0;
    double sum_a = 0.0;
    uint64_t ops = 0;
    for (size_t i = 0; i < len; ++i) {
        if ((i & 63u) == 0) {
            if (ms_since(t0) >= eng->cfg.max_wall_ms) return OMEGA_R2_ERR_TIMEOUT;
            eng->recompute_mem();
            if (static_cast<int64_t>(eng->current_mem_bytes) > eng->cfg.max_memory_bytes) {
                return OMEGA_R2_ERR_BUDGET_EXCEEDED;
            }
        }
        ops += 10;
        if (static_cast<int64_t>(ops) > eng->cfg.max_ops) {
            return OMEGA_R2_ERR_BUDGET_EXCEEDED;
        }
        uint8_t b = data[i];
        size_t pos = eng->stream.history.size();
        std::array<RoleItem, 5> roles_buf;
        bool roles_comp = false;
        PtrResult ptr;
        eng->pointer_predict(eng->stream, nullptr, roles_buf, roles_comp, ptr, &res.stats);

        double p = 0.0, alpha = 0.0, p_lit = 0.0, p_ptr = 1.0 / 256.0;
        double h_lit = 7.8;
        int32_t lit_cnt = 0, lit_ord = 0;

        if (ptr.mech == OMEGA_MECH_NONE) {
            p = eng->ppmd_predict_prob(eng->stream.history.data(), pos, b);
            alpha = 0.0;
            p_lit = p;
            p_ptr = 1.0 / 256.0;
        } else {
            alpha = eng->compute_alpha(eng->stream, eng->stream.history.data(), pos, ptr, true, h_lit, lit_cnt, lit_ord);
            p_ptr = ptr.q_bg;
            if (ptr.is_active[b]) {
                for (int k = 0; k < ptr.n_active; ++k) {
                    if (ptr.active_syms[k] == b) {
                        p_ptr = ptr.active_probs[k];
                        break;
                    }
                }
            }
            if (coherent_mix && alpha > 1e-4) {
                double p_lit_arr[256];
                eng->ppmd_predict_dist(eng->stream.history.data(), pos, p_lit_arr);
                p_lit = p_lit_arr[b];
                if (sparse_mix) {
                    p = OmegaR2Engine::sparse_coherent_prob(p_lit_arr, ptr, alpha, b, precision_mode, res.tail_underflows);
                } else {
                    double p_full[256];
                    OmegaR2Engine::coherent_full_dist(p_lit_arr, ptr, alpha, precision_mode, p_full, res.tail_underflows);
                    p = std::max(1e-12, p_full[b]);
                }
            } else {
                p_lit = eng->ppmd_predict_prob(eng->stream.history.data(), pos, b);
                double pl_q = quantize_prec(p_lit, precision_mode);
                double pp_q = quantize_prec(p_ptr, precision_mode);
                double a_q = quantize_prec(alpha, precision_mode);
                p = (1.0 - a_q) * pl_q + a_q * pp_q;
            }
        }

        if (out_step_probs) out_step_probs[i] = p;
        if (out_traces) {
            OmegaR2StepTrace &tr = out_traces[i];
            tr.p_out = p;
            tr.p_lit = p_lit;
            tr.p_ptr = p_ptr;
            tr.alpha = alpha;
            tr.h_lit = h_lit;
            tr.h_ptr = ptr.h_ptr;
            tr.lit_cnt = lit_cnt;
            tr.lit_order = lit_ord;
            tr.mech_id = ptr.mech;
            tr.ptr_active_count = ptr.n_active;
            tr.ambig = ptr.ambig ? 1 : 0;
            std::memset(tr.slot_key, 0, sizeof(tr.slot_key));
            std::strncpy(tr.slot_key, ptr.slot_key.c_str(), sizeof(tr.slot_key) - 1);
        }
        tot_bits += -std::log2(std::max(p, 1e-12));
        sum_a += alpha;

        // Online updates
        eng->update_bayesian_evidence(eng->stream, ptr.mech, ptr.slot_key, p_lit, p_ptr, true);
        eng->ppmd_update(eng->stream.history.data(), pos, b);
        if (!roles_comp) {
            OmegaR2Engine::extract_roles(eng->stream.history, pos, roles_buf);
        }
        eng->learn_roles(eng->stream, b, roles_buf, p_lit);
        eng->index_stream_pos(eng->stream, pos);
        eng->stream.atq.step(b, &eng->evictions);
        eng->casm_step(eng->stream.casm_ep, b, eng->stream.history, true);
        eng->stream.history.push_back(b);
    }

    eng->recompute_mem();
    size_t denom = std::max<size_t>(1, len);
    res.bpc = tot_bits / static_cast<double>(denom);
    res.mean_alpha = sum_a / static_cast<double>(denom);
    res.stats.wall_ms = ms_since(t0);
    res.stats.bytes_processed = len;
    res.stats.ops_executed = ops;
    res.stats.current_mem_bytes = eng->current_mem_bytes;
    res.stats.peak_mem_bytes = eng->peak_mem_bytes;
    res.stats.evictions = eng->evictions;
    res.stats.atq_edge_caps_hit = eng->stream.atq.edge_caps_hit;
    *out_res = res;
    return OMEGA_R2_OK;
}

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
) {
    if (!eng || (prompt_len > 0 && !prompt) || !out_dist_256) return OMEGA_R2_ERR_NULL_ARG;
    eng->reset_stream(eng->stream);
    for (size_t i = 0; i < prompt_len; ++i) {
        size_t pos = eng->stream.history.size();
        eng->index_stream_pos(eng->stream, pos);
        eng->stream.atq.step(prompt[i], &eng->evictions);
        eng->casm_step(eng->stream.casm_ep, prompt[i], eng->stream.history, false);
        eng->stream.history.push_back(prompt[i]);
    }
    double alpha = 0.0;
    int32_t ambig = 0;
    uint64_t uf = 0;
    eng->predict_full_dist(eng->stream, online != 0, coherent_mix != 0, precision_mode, out_dist_256, alpha, ambig, uf);
    if (out_alpha) *out_alpha = alpha;
    if (out_ambig) *out_ambig = ambig;
    return OMEGA_R2_OK;
}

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
) {
    if (!base_eng || (batch_size > 0 && (!streams || !lens || !out_bpcs))) return OMEGA_R2_ERR_NULL_ARG;
    if (num_threads <= 0) num_threads = 1;
    auto t0 = SteadyClock::now();
    std::atomic<size_t> next_idx{0};
    std::atomic<int32_t> first_err{OMEGA_R2_OK};
    std::atomic<uint64_t> tot_bytes{0};
    std::atomic<uint64_t> tot_ops{0};

    int n_workers = std::min<int>(num_threads, static_cast<int>(std::max<size_t>(1, batch_size)));
    std::vector<std::thread> workers;
    workers.reserve(static_cast<size_t>(n_workers));
    for (int w = 0; w < n_workers; ++w) {
        workers.emplace_back([&]() {
            StreamState local_st;
            while (true) {
                if (first_err.load(std::memory_order_relaxed) != OMEGA_R2_OK) break;
                size_t idx = next_idx.fetch_add(1, std::memory_order_relaxed);
                if (idx >= batch_size) break;
                OmegaR2EvalResult r{};
                OmegaR2Status s = base_eng->eval_frozen_on_stream(
                    local_st, streams[idx], lens[idx],
                    coherent_mix != 0, sparse_mix != 0, precision_mode,
                    nullptr, nullptr, r, t0
                );
                if (s != OMEGA_R2_OK) {
                    int32_t expected = OMEGA_R2_OK;
                    first_err.compare_exchange_strong(expected, static_cast<int32_t>(s));
                    break;
                }
                out_bpcs[idx] = r.bpc;
                tot_bytes.fetch_add(r.stats.bytes_processed, std::memory_order_relaxed);
                tot_ops.fetch_add(r.stats.ops_executed, std::memory_order_relaxed);
            }
        });
    }
    for (auto &th : workers) th.join();

    if (out_stats) {
        OmegaR2RunStats st{};
        st.wall_ms = ms_since(t0);
        st.bytes_processed = tot_bytes.load();
        st.ops_executed = tot_ops.load();
        st.current_mem_bytes = base_eng->current_mem_bytes;
        st.peak_mem_bytes = base_eng->peak_mem_bytes;
        *out_stats = st;
    }
    return static_cast<OmegaR2Status>(first_err.load());
}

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
) {
    if (!eng || (prompt_len > 0 && !prompt) || !out_len || (max_rollout_len > 0 && !out_bytes)) {
        return OMEGA_R2_ERR_NULL_ARG;
    }
    auto t0 = SteadyClock::now();
    uint64_t ops = 0;
    eng->reset_stream(eng->stream);
    for (size_t i = 0; i < prompt_len; ++i) {
        ops += 4;
        if (static_cast<int64_t>(ops) > eng->cfg.max_ops) return OMEGA_R2_ERR_BUDGET_EXCEEDED;
        size_t pos = eng->stream.history.size();
        eng->index_stream_pos(eng->stream, pos);
        eng->stream.atq.step(prompt[i], &eng->evictions);
        eng->casm_step(eng->stream.casm_ep, prompt[i], eng->stream.history, false);
        eng->stream.history.push_back(prompt[i]);
    }
    size_t written = 0;
    if (out_abstained) *out_abstained = 0;
    for (size_t step = 0; step < max_rollout_len; ++step) {
        if ((step & 15u) == 0 && ms_since(t0) >= eng->cfg.max_wall_ms) return OMEGA_R2_ERR_TIMEOUT;
        ops += 8;
        if (static_cast<int64_t>(ops) > eng->cfg.max_ops) return OMEGA_R2_ERR_BUDGET_EXCEEDED;
        double dist[256];
        double alpha = 0.0;
        int32_t ambig = 0;
        uint64_t uf = 0;
        eng->predict_full_dist(eng->stream, false, coherent_mix != 0, OMEGA_R2_PREC_FP64, dist, alpha, ambig, uf);
        double max_p = dist[0];
        int best_s = 0;
        for (int s = 1; s < 256; ++s) {
            if (dist[s] > max_p) {
                max_p = dist[s];
                best_s = s;
            }
        }
        if (abstain_on_ambig && (ambig || max_p < 0.20)) {
            if (out_abstained) *out_abstained = 1;
            const char *ab = "<ABSTAIN>";
            size_t alen = std::min<size_t>(9, max_rollout_len);
            std::memcpy(out_bytes, ab, alen);
            *out_len = alen;
            return OMEGA_R2_OK;
        }
        if (stop_byte >= 0 && best_s == stop_byte) break;
        out_bytes[written++] = static_cast<uint8_t>(best_s);
        size_t pos = eng->stream.history.size();
        eng->index_stream_pos(eng->stream, pos);
        eng->stream.atq.step(static_cast<uint8_t>(best_s), &eng->evictions);
        eng->casm_step(eng->stream.casm_ep, static_cast<uint8_t>(best_s), eng->stream.history, false);
        eng->stream.history.push_back(static_cast<uint8_t>(best_s));
    }
    *out_len = written;
    return OMEGA_R2_OK;
}

OmegaR2Status omega_r2_save_checkpoint(const OmegaR2Engine *eng, const char *path) {
    if (!eng || !path) return OMEGA_R2_ERR_NULL_ARG;
    BinWriter w;
    const char magic[8] = {'O', 'M', 'G', 'R', '2', 'C', 'K', 'P'};
    for (int i = 0; i < 8; ++i) w.pod(magic[i]);
    uint32_t ver = 2;
    w.pod(ver);
    w.pod(eng->cfg);
    w.pod(eng->unigram_total);
    for (int s = 0; s < 256; ++s) w.pod(eng->unigram[s]);

    // PPMD tables (LRU order preserved)
    uint32_t n_orders = static_cast<uint32_t>(eng->ppmd_tables.size());
    w.pod(n_orders);
    for (uint32_t L = 0; L < n_orders; ++L) {
        uint32_t sz = static_cast<uint32_t>(eng->ppmd_tables[L].lru.size());
        w.pod(sz);
        for (const auto &node : eng->ppmd_tables[L].lru) {
            w.str(node.key);
            uint32_t n_it = static_cast<uint32_t>(node.val.items.size());
            w.pod(n_it);
            for (const auto &kv : node.val.items) {
                w.pod(kv.first);
                w.pod(kv.second);
            }
        }
    }
    // CASM span_bind & span_term
    uint32_t n_sb = static_cast<uint32_t>(eng->casm_span_bind.lru.size());
    w.pod(n_sb);
    for (const auto &node : eng->casm_span_bind.lru) {
        w.str(node.key);
        uint32_t n_it = static_cast<uint32_t>(node.val.items.size());
        w.pod(n_it);
        for (const auto &kv : node.val.items) {
            w.str(kv.first);
            w.pod(kv.second);
        }
    }
    uint32_t n_st = static_cast<uint32_t>(eng->casm_span_term.lru.size());
    w.pod(n_st);
    for (const auto &node : eng->casm_span_term.lru) {
        w.str(node.key);
        uint32_t n_it = static_cast<uint32_t>(node.val.items.size());
        w.pod(n_it);
        for (const auto &kv : node.val.items) {
            w.pod(kv.first);
            w.pod(kv.second);
        }
    }
    // role_trans
    uint32_t n_rt = static_cast<uint32_t>(eng->role_trans.lru.size());
    w.pod(n_rt);
    for (const auto &node : eng->role_trans.lru) {
        w.pod(node.key.len);
        for (int i = 0; i < 12; ++i) w.pod(node.key.pat[i]);
        uint32_t n_it = static_cast<uint32_t>(node.val.items.size());
        w.pod(n_it);
        for (const auto &kv : node.val.items) {
            w.pod(kv.first);
            w.pod(kv.second);
        }
    }
    // mech_log_odds & slot_log_odds
    for (int i = 0; i < 7; ++i) w.pod(eng->mech_log_odds[i]);
    uint32_t n_sl = static_cast<uint32_t>(eng->slot_log_odds.size());
    w.pod(n_sl);
    for (const auto &kv : eng->slot_log_odds) {
        w.str(kv.first);
        w.pod(kv.second);
    }

    uint64_t cksum = fnv1a_64(w.buf.data(), w.buf.size());
    w.pod(cksum);

    std::ofstream ofs(path, std::ios::binary | std::ios::trunc);
    if (!ofs) return OMEGA_R2_ERR_IO;
    ofs.write(reinterpret_cast<const char *>(w.buf.data()), static_cast<std::streamsize>(w.buf.size()));
    if (!ofs.good()) return OMEGA_R2_ERR_IO;
    return OMEGA_R2_OK;
}

OmegaR2Status omega_r2_load_checkpoint(const char *path, OmegaR2Engine **out_eng) {
    if (!path || !out_eng) return OMEGA_R2_ERR_NULL_ARG;
    std::ifstream ifs(path, std::ios::binary | std::ios::ate);
    if (!ifs) return OMEGA_R2_ERR_IO;
    std::streamsize sz = ifs.tellg();
    if (sz < 24) return OMEGA_R2_ERR_CORRUPT_CKPT;
    ifs.seekg(0, std::ios::beg);
    std::vector<uint8_t> raw(static_cast<size_t>(sz));
    if (!ifs.read(reinterpret_cast<char *>(raw.data()), sz)) return OMEGA_R2_ERR_IO;

    // Verify FNV-1a checksum
    uint64_t stored_ck = 0;
    std::memcpy(&stored_ck, raw.data() + raw.size() - sizeof(uint64_t), sizeof(uint64_t));
    uint64_t calc_ck = fnv1a_64(raw.data(), raw.size() - sizeof(uint64_t));
    if (stored_ck != calc_ck) return OMEGA_R2_ERR_CORRUPT_CKPT;

    BinReader r{raw.data(), raw.size() - sizeof(uint64_t), 0, true};
    char magic[8];
    for (int i = 0; i < 8; ++i) magic[i] = r.pod<char>();
    if (!r.ok || std::memcmp(magic, "OMGR2CKP", 8) != 0) return OMEGA_R2_ERR_CORRUPT_CKPT;
    uint32_t ver = r.pod<uint32_t>();
    if (!r.ok || ver != 2) return OMEGA_R2_ERR_CORRUPT_CKPT;
    OmegaR2Config cfg = r.pod<OmegaR2Config>();
    if (!r.ok) return OMEGA_R2_ERR_CORRUPT_CKPT;

    OmegaR2Engine *eng = nullptr;
    OmegaR2Status cs = omega_r2_create(&cfg, &eng);
    if (cs != OMEGA_R2_OK) return OMEGA_R2_ERR_CORRUPT_CKPT;

    eng->unigram_total = r.pod<uint64_t>();
    for (int s = 0; s < 256; ++s) eng->unigram[s] = r.pod<uint32_t>();

    uint32_t n_orders = r.pod<uint32_t>();
    if (!r.ok || n_orders != eng->ppmd_tables.size()) {
        delete eng;
        return OMEGA_R2_ERR_CORRUPT_CKPT;
    }
    for (uint32_t L = 0; L < n_orders && r.ok; ++L) {
        uint32_t cnt = r.pod<uint32_t>();
        if (!r.ok || cnt > static_cast<uint32_t>(cfg.max_contexts)) { r.ok = false; break; }
        for (uint32_t i = 0; i < cnt && r.ok; ++i) {
            std::string k = r.str(static_cast<size_t>(cfg.max_order));
            uint32_t n_it = r.pod<uint32_t>();
            if (!r.ok || n_it > 256U) { r.ok = false; break; }
            auto &d = eng->ppmd_tables[L].touch_or_insert(k, true);
            for (uint32_t j = 0; j < n_it && r.ok; ++j) {
                uint8_t sym = r.pod<uint8_t>();
                uint32_t c = r.pod<uint32_t>();
                if (r.ok) d.add(sym, c);
            }
        }
    }
    uint32_t n_sb = r.pod<uint32_t>();
    if (r.ok && n_sb > static_cast<uint32_t>(cfg.max_casm_bindings)) r.ok = false;
    for (uint32_t i = 0; i < n_sb && r.ok; ++i) {
        std::string k = r.str(32);
        uint32_t n_it = r.pod<uint32_t>();
        if (!r.ok || n_it > static_cast<uint32_t>(cfg.max_casm_bindings)) { r.ok = false; break; }
        auto &d = eng->casm_span_bind.touch_or_insert(k, true);
        for (uint32_t j = 0; j < n_it && r.ok; ++j) {
            std::string sk = r.str(32);
            uint32_t c = r.pod<uint32_t>();
            if (r.ok) d.add(sk, c);
        }
    }
    uint32_t n_st = r.pod<uint32_t>();
    if (r.ok && n_st > static_cast<uint32_t>(cfg.max_casm_bindings)) r.ok = false;
    for (uint32_t i = 0; i < n_st && r.ok; ++i) {
        std::string k = r.str(32);
        uint32_t n_it = r.pod<uint32_t>();
        if (!r.ok || n_it > 256U) { r.ok = false; break; }
        auto &d = eng->casm_span_term.touch_or_insert(k, false);
        for (uint32_t j = 0; j < n_it && r.ok; ++j) {
            uint8_t tb = r.pod<uint8_t>();
            uint32_t c = r.pod<uint32_t>();
            if (r.ok) d.add(tb, c);
        }
    }
    uint32_t n_rt = r.pod<uint32_t>();
    if (r.ok && n_rt > 12288U) r.ok = false;
    for (uint32_t i = 0; i < n_rt && r.ok; ++i) {
        RolePat rp{};
        rp.len = r.pod<uint8_t>();
        if (!r.ok || rp.len > RolePat::MAX_LEN) { r.ok = false; break; }
        for (int k = 0; k < static_cast<int>(RolePat::MAX_LEN); ++k) rp.pat[k] = r.pod<int16_t>();
        uint32_t n_it = r.pod<uint32_t>();
        if (!r.ok || n_it > 268U) { r.ok = false; break; }
        auto &d = eng->role_trans.touch_or_insert(rp, true);
        for (uint32_t j = 0; j < n_it && r.ok; ++j) {
            int16_t rk = r.pod<int16_t>();
            uint32_t c = r.pod<uint32_t>();
            if (r.ok) d.add(rk, c);
        }
    }
    for (int i = 0; i < 7 && r.ok; ++i) {
        eng->mech_log_odds[i] = r.pod<double>();
        if (!r.ok || !std::isfinite(eng->mech_log_odds[i])) r.ok = false;
    }
    uint32_t n_sl = r.pod<uint32_t>();
    if (r.ok && n_sl > 8192U) r.ok = false;
    for (uint32_t i = 0; i < n_sl && r.ok; ++i) {
        std::string k = r.str(64);
        double v = r.pod<double>();
        if (!r.ok || !std::isfinite(v)) { r.ok = false; break; }
        eng->slot_log_odds.emplace(std::move(k), v);
    }

    if (!r.ok || r.off != r.n) {
        delete eng;
        return OMEGA_R2_ERR_CORRUPT_CKPT;
    }
    eng->reset_stream(eng->stream);
    eng->recompute_mem();
    *out_eng = eng;
    return OMEGA_R2_OK;
}

// Wide-integer FWHT contraction: exact __int128 fast path + arbitrary-precision BigInt fallback
OmegaR2Status omega_r2_wide_int_fwht_contract(
    const int64_t *A_in,
    const int64_t *B_in,
    int32_t k,
    uint64_t *out_limbs,
    size_t max_limbs,
    size_t *out_n_limbs,
    int32_t *out_sign,
    int32_t *out_used_bigint_fallback
) {
    if (!A_in || !B_in || !out_limbs || !out_n_limbs || !out_sign || !out_used_bigint_fallback) {
        return OMEGA_R2_ERR_NULL_ARG;
    }
    if (k < 0 || k > 20 || max_limbs < 2) return OMEGA_R2_ERR_INVALID_BUDGET;
    size_t n = 1ULL << static_cast<uint32_t>(k);

    // Exact signed arbitrary-precision accumulator (base 2^64)
    auto abs_u128 = [](__int128 v) -> unsigned __int128 {
        return (v < 0) ? (static_cast<unsigned __int128>(-(v + 1)) + 1U) : static_cast<unsigned __int128>(v);
    };

    // First try __int128 accumulation with overflow detection
    __int128 acc = 0;
    bool overflowed = false;
    constexpr __int128 MAX128 = static_cast<__int128>((~static_cast<unsigned __int128>(0)) >> 1);
    constexpr __int128 MIN128 = -MAX128 - 1;

    for (size_t i = 0; i < n; ++i) {
        __int128 prod = static_cast<__int128>(A_in[i]) * static_cast<__int128>(B_in[i]);
        if ((prod > 0 && acc > MAX128 - prod) || (prod < 0 && acc < MIN128 - prod)) {
            overflowed = true;
            break;
        }
        acc += prod;
    }

    if (!overflowed) {
        *out_used_bigint_fallback = 0;
        if (acc == 0) {
            *out_sign = 0;
            *out_n_limbs = 1;
            out_limbs[0] = 0;
            return OMEGA_R2_OK;
        }
        *out_sign = (acc < 0) ? -1 : 1;
        unsigned __int128 mag = abs_u128(acc);
        out_limbs[0] = static_cast<uint64_t>(mag & 0xFFFFFFFFFFFFFFFFULL);
        uint64_t hi = static_cast<uint64_t>(mag >> 64);
        if (hi != 0) {
            out_limbs[1] = hi;
            *out_n_limbs = 2;
        } else {
            *out_n_limbs = 1;
        }
        return OMEGA_R2_OK;
    }

    // Arbitrary-precision BigInt fallback: maintain separate positive & negative unsigned sums
    *out_used_bigint_fallback = 1;
    std::vector<uint64_t> pos_limbs(4, 0), neg_limbs(4, 0);
    auto add_u128 = [](std::vector<uint64_t> &limbs, unsigned __int128 v) {
        uint64_t lo = static_cast<uint64_t>(v & 0xFFFFFFFFFFFFFFFFULL);
        uint64_t hi = static_cast<uint64_t>(v >> 64);
        unsigned __int128 carry = lo;
        size_t idx = 0;
        while (carry != 0 || (idx == 0 && hi != 0)) {
            if (idx >= limbs.size()) limbs.push_back(0);
            unsigned __int128 s = static_cast<unsigned __int128>(limbs[idx]) + (carry & 0xFFFFFFFFFFFFFFFFULL);
            limbs[idx] = static_cast<uint64_t>(s & 0xFFFFFFFFFFFFFFFFULL);
            carry = (carry >> 64) + (s >> 64);
            if (idx == 0) carry += hi;
            idx++;
        }
    };

    for (size_t i = 0; i < n; ++i) {
        __int128 prod = static_cast<__int128>(A_in[i]) * static_cast<__int128>(B_in[i]);
        if (prod > 0) add_u128(pos_limbs, abs_u128(prod));
        else if (prod < 0) add_u128(neg_limbs, abs_u128(prod));
    }

    auto trim = [](std::vector<uint64_t> &v) {
        while (v.size() > 1 && v.back() == 0) v.pop_back();
    };
    trim(pos_limbs);
    trim(neg_limbs);

    auto cmp = [](const std::vector<uint64_t> &a, const std::vector<uint64_t> &b) -> int {
        if (a.size() != b.size()) return (a.size() < b.size()) ? -1 : 1;
        for (size_t i = a.size(); i-- > 0;) {
            if (a[i] != b[i]) return (a[i] < b[i]) ? -1 : 1;
        }
        return 0;
    };
    auto sub = [](const std::vector<uint64_t> &a, const std::vector<uint64_t> &b) -> std::vector<uint64_t> {
        std::vector<uint64_t> out(a.size(), 0);
        uint64_t borrow = 0;
        for (size_t i = 0; i < a.size(); ++i) {
            uint64_t bv = (i < b.size()) ? b[i] : 0;
            unsigned __int128 av = a[i];
            unsigned __int128 sub_v = static_cast<unsigned __int128>(bv) + borrow;
            if (av >= sub_v) {
                out[i] = static_cast<uint64_t>(av - sub_v);
                borrow = 0;
            } else {
                out[i] = static_cast<uint64_t>((static_cast<unsigned __int128>(1) << 64) + av - sub_v);
                borrow = 1;
            }
        }
        while (out.size() > 1 && out.back() == 0) out.pop_back();
        return out;
    };

    int c = cmp(pos_limbs, neg_limbs);
    std::vector<uint64_t> diff;
    if (c == 0) {
        *out_sign = 0;
        *out_n_limbs = 1;
        out_limbs[0] = 0;
        return OMEGA_R2_OK;
    } else if (c > 0) {
        *out_sign = 1;
        diff = sub(pos_limbs, neg_limbs);
    } else {
        *out_sign = -1;
        diff = sub(neg_limbs, pos_limbs);
    }

    if (diff.size() > max_limbs) return OMEGA_R2_ERR_OVERFLOW_BUFFER;
    for (size_t i = 0; i < diff.size(); ++i) out_limbs[i] = diff[i];
    *out_n_limbs = diff.size();
    return OMEGA_R2_OK;
}

} // extern "C"
