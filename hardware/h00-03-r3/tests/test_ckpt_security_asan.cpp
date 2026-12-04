/*
 * PROJECT OMEGA-H / H00-03-R3 (WP01.C):
 * Targeted Malformed-Checkpoint Security & ASan/UBSan Verification Harness.
 *
 * Constructs checkpoints with VALID FNV-1a 64-bit checksums so every malformed
 * field directly exercises the deserialization bounds checks rather than failing
 * early at the checksum layer.
 */

#include "../include/omega_engine_abi_v2_r2.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <limits>
#include <string>
#include <vector>

namespace {

struct Writer {
    std::vector<uint8_t> buf;
    template <typename T>
    void pod(const T &v) {
        size_t o = buf.size();
        buf.resize(o + sizeof(T));
        std::memcpy(buf.data() + o, &v, sizeof(T));
    }
    void str(const std::string &s) {
        uint32_t n = static_cast<uint32_t>(s.size());
        pod(n);
        if (n > 0) {
            size_t o = buf.size();
            buf.resize(o + n);
            std::memcpy(buf.data() + o, s.data(), n);
        }
    }
    void finalize_to_file(const char *path) {
        uint64_t h = 14695981039346656037ULL;
        for (uint8_t b : buf) {
            h ^= static_cast<uint64_t>(b);
            h *= 1099511628211ULL;
        }
        pod(h);
        std::ofstream ofs(path, std::ios::binary | std::ios::trunc);
        ofs.write(reinterpret_cast<const char *>(buf.data()), static_cast<std::streamsize>(buf.size()));
    }
};

void write_header(Writer &w, uint32_t ver, const OmegaR2Config &cfg) {
    const char magic[8] = {'O', 'M', 'G', 'R', '2', 'C', 'K', 'P'};
    for (int i = 0; i < 8; ++i) w.pod(magic[i]);
    w.pod(ver);
    w.pod(cfg);
    uint64_t utot = 0;
    w.pod(utot);
    for (int s = 0; s < 256; ++s) {
        uint32_t z = 0;
        w.pod(z);
    }
}

void write_empty_ppmd_and_casm(Writer &w, int max_order) {
    uint32_t n_orders = static_cast<uint32_t>(max_order + 1);
    w.pod(n_orders);
    for (uint32_t L = 0; L < n_orders; ++L) w.pod(uint32_t{0});
    w.pod(uint32_t{0}); // n_sb
    w.pod(uint32_t{0}); // n_st
}

bool expect_corrupt(const char *name, const char *path) {
    OmegaR2Engine *eng = nullptr;
    OmegaR2Status st = omega_r2_load_checkpoint(path, &eng);
    if (st != OMEGA_R2_ERR_CORRUPT_CKPT || eng != nullptr) {
        std::fprintf(stderr, "[FAIL] %s: expected OMEGA_R2_ERR_CORRUPT_CKPT (-5), got %d\n", name, static_cast<int>(st));
        if (eng) omega_r2_destroy(eng);
        return false;
    }
    std::printf("[PASS] %s -> rejected with OMEGA_R2_ERR_CORRUPT_CKPT (-5)\n", name);
    return true;
}

} // namespace

int main() {
    const char *tmp_path = "logs/.tmp_malformed_ckpt.bin";
    OmegaR2Config cfg{};
    omega_r2_default_config(&cfg);
    int passed = 0;
    int total = 0;

    // 1. RolePat.len = 255 (> 12 OOB attack)
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        write_empty_ppmd_and_casm(w, cfg.max_order);
        w.pod(uint32_t{1}); // n_rt = 1
        w.pod(uint8_t{255}); // MALFORMED RolePat.len > 12!
        for (int k = 0; k < 12; ++k) w.pod(int16_t{0});
        w.pod(uint32_t{0}); // n_it
        for (int i = 0; i < 7; ++i) w.pod(double{0.0});
        w.pod(uint32_t{0}); // n_sl
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case1_rolepat_len_255", tmp_path)) passed++;
    }

    // 2. RolePat.len = 13 (off-by-one > 12)
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        write_empty_ppmd_and_casm(w, cfg.max_order);
        w.pod(uint32_t{1});
        w.pod(uint8_t{13});
        for (int k = 0; k < 12; ++k) w.pod(int16_t{1});
        w.pod(uint32_t{0});
        for (int i = 0; i < 7; ++i) w.pod(double{0.0});
        w.pod(uint32_t{0});
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case2_rolepat_len_13", tmp_path)) passed++;
    }

    // 3. Excessive n_rt = 99999999 (> 12288 DoS/OOM)
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        write_empty_ppmd_and_casm(w, cfg.max_order);
        w.pod(uint32_t{99999999U});
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case3_n_rt_dos_overflow", tmp_path)) passed++;
    }

    // 4. Excessive PPMD context count > cfg.max_contexts
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        w.pod(static_cast<uint32_t>(cfg.max_order + 1));
        w.pod(uint32_t{99999999U});
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case4_ppmd_cnt_dos", tmp_path)) passed++;
    }

    // 5. PPMD n_it = 300 (> 256 symbols)
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        w.pod(static_cast<uint32_t>(cfg.max_order + 1));
        w.pod(uint32_t{1}); // cnt=1 in order 0
        w.str("a");
        w.pod(uint32_t{300}); // n_it > 256
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case5_ppmd_n_it_gt_256", tmp_path)) passed++;
    }

    // 6. String length 0xFFFFFFFF (integer wrap-around / OOM)
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        w.pod(static_cast<uint32_t>(cfg.max_order + 1));
        w.pod(uint32_t{1});
        w.pod(uint32_t{0xFFFFFFFFU}); // fake huge string length
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case6_string_len_uint32_max", tmp_path)) passed++;
    }

    // 7. Illegal version = 99
    {
        total++;
        Writer w;
        write_header(w, 99, cfg);
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case7_illegal_version_99", tmp_path)) passed++;
    }

    // 8. Truncated payload with valid checksum
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        w.pod(static_cast<uint32_t>(cfg.max_order + 1));
        // Missing all tables
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case8_truncated_valid_checksum", tmp_path)) passed++;
    }

    // 9. Non-finite NaN in mech_log_odds
    {
        total++;
        Writer w;
        write_header(w, 2, cfg);
        write_empty_ppmd_and_casm(w, cfg.max_order);
        w.pod(uint32_t{0}); // n_rt
        for (int i = 0; i < 7; ++i) {
            w.pod(i == 2 ? std::numeric_limits<double>::quiet_NaN() : 0.0);
        }
        w.pod(uint32_t{0}); // n_sl
        w.finalize_to_file(tmp_path);
        if (expect_corrupt("case9_nan_mech_log_odds", tmp_path)) passed++;
    }

    // 10. Valid train + save + load + eval + rollout + wide-int under ASan/UBSan
    {
        total++;
        OmegaR2Engine *eng = nullptr;
        if (omega_r2_create(&cfg, &eng) != OMEGA_R2_OK) return 1;
        const char *tr = "def f(a, b):\n    return a + b\nSRC:Tok123; p=1; DST:Tok123\na>b;b>c;Q:a>b>c\n";
        const char *te = "def g(x, y):\n    return x + y\nSRC:Tok999; p=2; DST:Tok999\n";
        if (omega_r2_train(eng, reinterpret_cast<const uint8_t *>(tr), std::strlen(tr), nullptr) != OMEGA_R2_OK) return 1;
        if (omega_r2_save_checkpoint(eng, tmp_path) != OMEGA_R2_OK) return 1;
        OmegaR2Engine *eng2 = nullptr;
        if (omega_r2_load_checkpoint(tmp_path, &eng2) != OMEGA_R2_OK) return 1;
        OmegaR2EvalResult r1{}, r2{};
        if (omega_r2_eval_bpc(eng, reinterpret_cast<const uint8_t *>(te), std::strlen(te), 0, 1, 1, 0, nullptr, nullptr, &r1) != OMEGA_R2_OK) return 1;
        if (omega_r2_eval_bpc(eng2, reinterpret_cast<const uint8_t *>(te), std::strlen(te), 0, 1, 1, 0, nullptr, nullptr, &r2) != OMEGA_R2_OK) return 1;
        if (r1.bpc != r2.bpc) {
            std::fprintf(stderr, "[FAIL] case10_valid_roundtrip_asan: BPC mismatch %.12f != %.12f\n", r1.bpc, r2.bpc);
            return 1;
        }
        uint8_t out_buf[32];
        size_t out_len = 0;
        int32_t abstained = 0;
        const char *pr = "N>O;N>X;Q:N>";
        if (omega_r2_rollout(eng2, reinterpret_cast<const uint8_t *>(pr), std::strlen(pr), 16, 0, '\n', 1, out_buf, &out_len, &abstained) != OMEGA_R2_OK || abstained != 1) {
            std::fprintf(stderr, "[FAIL] case10_valid_roundtrip_asan: expected abstain=1\n");
            return 1;
        }
        omega_r2_destroy(eng);
        omega_r2_destroy(eng2);
        std::printf("[PASS] case10_valid_roundtrip_asan -> exact BPC=%.9f, abstained=1, 0 ASan/UBSan errors\n", r1.bpc);
        passed++;
    }

    std::remove(tmp_path);
    std::printf("ASan/UBSan Security Summary: %d/%d PASS\n", passed, total);
    return (passed == total) ? 0 : 1;
}
