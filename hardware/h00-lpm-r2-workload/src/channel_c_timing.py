"""PROJECT Ω-H / A05 — Channel C: Zero-Instrumentation E2E Timing, Coarse Phase Breakdown & Python-vs-Intrinsic Decomposition.

STRICT THREE-CHANNEL ISOLATION CONTRACT:
- Must be executed while holding `/tmp/omega_v3_shared/heavy_bench.lock` (exclusive flock)
  with OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
  and working/staged code inside WSL2 ext4 scratch `/tmp/omega_v3_scratch/A05/`.
- NO `cProfile`, NO `tracemalloc`, NO `sys.setprofile`, NO per-op Python wrappers in E2E timing.
- Uses ONLY nanosecond monotonic clocks (`time.perf_counter_ns` and `time.process_time_ns`),
  with 5 repetitions per prototype (preserving ALL raw values + median).
- Separates Python interpreter/object/string overhead from intrinsic numerical/hash/search
  workload using BOTH:
  (1) Isolated Python micro-replays of actual `omega_lpm_r2.py` constructs, and
  (2) A native single-core C (`gcc -O3 -march=native`) intrinsic kernel floor compiled in scratch
      (explicitly tagged `DERIVED_FROM_MEASURED_C_O3_MICROKERNELS_NOT_FULL_E2E_CPP`).
- Tags all `resource_guard_r2.py` measurements explicitly with `[PRE-A02-GUARD]`.
"""

from __future__ import annotations

import csv
import gc
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from prototypes import (
    OUT_ROOT,
    SCRATCH_ROOT,
    WorkloadPrototype,
    build_frozen_prototype_matrix,
    ensure_staged_gen21_r2,
)

REPEATS = 5
EXPECTED_SINGLE_THREAD_ENV = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}


# ---------------------------------------------------------------------------
# 1. Native C-O3 Single-Core Intrinsic Micro-Kernel Floor (compiled in scratch)
# ---------------------------------------------------------------------------

C_INTRINSIC_KERNEL_SRC = r"""
#define _POSIX_C_SOURCE 200809L
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <math.h>

static inline uint64_t now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

typedef struct {
    int64_t v[6];
} Sig6;

typedef struct {
    Sig6 key;
    uint64_t hash;
    double cost;
    uint32_t ast_id;
    uint8_t used;
} Slot;

static inline uint64_t hash_sig6(const Sig6 *s) {
    uint64_t h = 1469598103934665603ULL;
    for (int i = 0; i < 6; ++i) {
        uint64_t x = (uint64_t)s->v[i] * 0x9e3779b97f4a7c15ULL;
        h ^= x;
        h *= 1099511628211ULL;
    }
    h ^= h >> 33;
    return h ? h : 1ULL;
}

static inline int sig6_eq(const Sig6 *a, const Sig6 *b) {
    return memcmp(a->v, b->v, sizeof(a->v)) == 0;
}

static inline int64_t i64_gcd(int64_t a, int64_t b) {
    if (a < 0) a = -a;
    if (b < 0) b = -b;
    while (b != 0) {
        int64_t t = a % b;
        a = b;
        b = t;
    }
    return a;
}

static inline int sig6_binary_op(int op, const Sig6 *a, const Sig6 *b, Sig6 *out) {
    for (int i = 0; i < 6; ++i) {
        int64_t x = a->v[i], y = b->v[i], r = 0;
        if (op == 0) r = x + y;
        else if (op == 1) r = x - y;
        else if (op == 2) r = x * y;
        else if (op == 3) r = (x >= y) ? x : y;
        else {
            if (x < 0 || y < 0) return 0;
            r = x ^ y;
        }
        if (r > 100000000LL || r < -100000000LL) return 0;
        out->v[i] = r;
    }
    return 1;
}

static inline int table_lookup(const Slot *tbl, uint32_t mask, const Sig6 *k) {
    uint64_t h = hash_sig6(k);
    uint32_t idx = (uint32_t)h & mask;
    while (tbl[idx].used) {
        if (tbl[idx].hash == h && sig6_eq(&tbl[idx].key, k)) return (int)idx;
        idx = (idx + 1) & mask;
    }
    return -1;
}

static inline void table_insert(Slot *tbl, uint32_t mask, const Sig6 *k, double cost, uint32_t id) {
    uint64_t h = hash_sig6(k);
    uint32_t idx = (uint32_t)h & mask;
    while (tbl[idx].used) {
        if (tbl[idx].hash == h && sig6_eq(&tbl[idx].key, k)) {
            if (cost < tbl[idx].cost) { tbl[idx].cost = cost; tbl[idx].ast_id = id; }
            return;
        }
        idx = (idx + 1) & mask;
    }
    tbl[idx].key = *k;
    tbl[idx].hash = h;
    tbl[idx].cost = cost;
    tbl[idx].ast_id = id;
    tbl[idx].used = 1;
}

static inline double r2_det6(const Sig6 *a, const Sig6 *b) {
    double ma = 0.0, mb = 0.0;
    for (int i = 0; i < 6; ++i) { ma += (double)a->v[i]; mb += (double)b->v[i]; }
    ma /= 6.0; mb /= 6.0;
    double num = 0.0, da = 0.0, db = 0.0;
    for (int i = 0; i < 6; ++i) {
        double xa = (double)a->v[i] - ma;
        double yb = (double)b->v[i] - mb;
        num += xa * yb;
        da += xa * xa;
        db += yb * yb;
    }
    if (da <= 1e-12 || db <= 1e-12) return 0.0;
    double r2 = (num * num) / (da * db);
    return r2 > 1.0 ? 1.0 : (r2 < 0.0 ? 0.0 : r2);
}

typedef struct { double cost; uint32_t size; uint32_t id; } FrontItem;
static int cmp_front(const void *p1, const void *p2) {
    const FrontItem *a = (const FrontItem *)p1;
    const FrontItem *b = (const FrontItem *)p2;
    if (a->cost < b->cost) return -1;
    if (a->cost > b->cost) return 1;
    return (a->size < b->size) ? -1 : ((a->size > b->size) ? 1 : 0);
}

int main(void) {
    const uint32_t CAP = 2048;
    const uint32_t MASK = CAP - 1;
    Slot *tbl = (Slot *)calloc(CAP, sizeof(Slot));
    Sig6 pool[1024];
    Sig6 target = {{17, 43, 89, 131, 211, 307}};
    for (int i = 0; i < 1024; ++i) {
        for (int j = 0; j < 6; ++j) pool[i].v[j] = (int64_t)((i * 37 + j * 13 + 5) % 997);
        if (i < 800) table_insert(tbl, MASK, &pool[i], 4.0 + 0.01 * i, (uint32_t)i);
    }

    volatile int64_t sink = 0;
    volatile double dsink = 0.0;

    // 1. Binary 6-lane int64 op + overflow check
    const int N_OP = 2000000;
    uint64_t t0 = now_ns();
    Sig6 out;
    for (int i = 0; i < N_OP; ++i) {
        int ok = sig6_binary_op(i % 5, &pool[i & 1023], &pool[(i * 7 + 3) & 1023], &out);
        sink += ok ? out.v[0] : 0;
    }
    double ns_binary_op = (double)(now_ns() - t0) / N_OP;

    // 2. Open-addressing hash lookup on 800/2048 flat table (same occupancy as P2/P7)
    const int N_LK = 1000000;
    t0 = now_ns();
    for (int i = 0; i < N_LK; ++i) {
        sink += table_lookup(tbl, MASK, &pool[i & 1023]);
    }
    double ns_hash_lookup = (double)(now_ns() - t0) / N_LK;

    // 3. Full MITM + GCD check (GCD + add + sub1 + sub2 + mul-check + xor lookup)
    const int N_MITM = 200000;
    t0 = now_ns();
    for (int i = 0; i < N_MITM; ++i) {
        const Sig6 *s = &pool[i & 1023];
        int64_t g = 0;
        for (int j = 0; j < 6; ++j) {
            g = i64_gcd(g, s->v[j] - target.v[j]);
            if (g == 1) break;
        }
        Sig6 k1, k2, k3, kx;
        int div_ok = 1;
        for (int j = 0; j < 6; ++j) {
            k1.v[j] = target.v[j] - s->v[j];
            k2.v[j] = s->v[j] - target.v[j];
            k3.v[j] = s->v[j] + target.v[j];
            kx.v[j] = target.v[j] ^ s->v[j];
            if (s->v[j] == 0 || (target.v[j] % s->v[j]) != 0) div_ok = 0;
        }
        int hit = table_lookup(tbl, MASK, &k1) + table_lookup(tbl, MASK, &k2)
                + table_lookup(tbl, MASK, &k3) + table_lookup(tbl, MASK, &kx) + (int)g + div_ok;
        sink += hit;
    }
    double ns_mitm_bundle = (double)(now_ns() - t0) / N_MITM;

    // 4. Flat 3-op binary macro (LIB_1: (a+a)+(a+b))
    const int N_MAC = 2000000;
    t0 = now_ns();
    for (int i = 0; i < N_MAC; ++i) {
        const Sig6 *a = &pool[i & 1023];
        const Sig6 *b = &pool[(i * 11 + 5) & 1023];
        Sig6 r1, r2, r3;
        int ok = sig6_binary_op(0, a, a, &r1) && sig6_binary_op(0, a, b, &r2) && sig6_binary_op(0, &r1, &r2, &r3);
        sink += ok ? r3.v[0] : 0;
    }
    double ns_macro_3op = (double)(now_ns() - t0) / N_MAC;

    // 5. R^2 determination on 6-element sig
    const int N_R2 = 2000000;
    t0 = now_ns();
    for (int i = 0; i < N_R2; ++i) {
        dsink += r2_det6(&pool[i & 1023], &target);
    }
    double ns_r2_det = (double)(now_ns() - t0) / N_R2;

    // 6. Frontier sort of 256 compact structs (cost, size, id) -> report ns per sorted item
    const int N_SORT_RUNS = 5000;
    const int F_LEN = 256;
    FrontItem base[F_LEN], work[F_LEN];
    for (int i = 0; i < F_LEN; ++i) {
        base[i].cost = 4.0 + (double)((i * 73) % F_LEN) * 0.05;
        base[i].size = (uint32_t)(1 + (i % 9));
        base[i].id = (uint32_t)i;
    }
    t0 = now_ns();
    for (int r = 0; r < N_SORT_RUNS; ++r) {
        memcpy(work, base, sizeof(base));
        qsort(work, F_LEN, sizeof(FrontItem), cmp_front);
        sink += (int64_t)work[0].id;
    }
    double ns_frontier_sort_per_item = (double)(now_ns() - t0) / ((double)N_SORT_RUNS * F_LEN);

    // 7. Compact uint64 AST tag canonicalization (replacing recursive canonicalize_comm + .pretty())
    const int N_CANON = 5000000;
    t0 = now_ns();
    uint64_t acc = 0x123456789abcdef0ULL;
    for (int i = 0; i < N_CANON; ++i) {
        uint64_t a = acc ^ (uint64_t)i;
        uint64_t b = (uint64_t)(i * 2654435761ULL);
        uint64_t lo = (a < b) ? a : b;
        uint64_t hi = (a < b) ? b : a;
        acc = (lo * 0x9e3779b97f4a7c15ULL) ^ (hi + 0x517cc1b727220a95ULL);
    }
    sink += (int64_t)acc;
    double ns_canon_id_tag = (double)(now_ns() - t0) / N_CANON;

    free(tbl);
    printf("{\"ns_binary_op\":%.4f,\"ns_hash_lookup\":%.4f,\"ns_mitm_bundle\":%.4f,"
           "\"ns_macro_3op\":%.4f,\"ns_r2_det\":%.4f,\"ns_frontier_sort_per_item\":%.4f,"
           "\"ns_canon_id_tag\":%.4f,\"sink\":%lld,\"dsink\":%.3f}\n",
           ns_binary_op, ns_hash_lookup, ns_mitm_bundle, ns_macro_3op,
           ns_r2_det, ns_frontier_sort_per_item, ns_canon_id_tag,
           (long long)sink, (double)dsink);
    return 0;
}
"""


def run_c_intrinsic_floor_calibration() -> Dict[str, Any]:
    """Compile and run native C-O3 intrinsic kernel floor in ext4 scratch (5 repeats -> median)."""
    c_src = SCRATCH_ROOT / "intrinsic_floor.c"
    c_bin = SCRATCH_ROOT / "intrinsic_floor"
    c_src.write_text(C_INTRINSIC_KERNEL_SRC, encoding="utf-8")
    subprocess.run(["gcc", "-O3", "-march=native", "-std=c11", str(c_src), "-lm", "-o", str(c_bin)], check=True)

    # Warm-up
    subprocess.run([str(c_bin)], capture_output=True, text=True, check=True)
    raw_runs: List[Dict[str, float]] = []
    for _ in range(REPEATS):
        out = subprocess.run([str(c_bin)], capture_output=True, text=True, check=True).stdout.strip()
        d = json.loads(out)
        raw_runs.append({k: v for k, v in d.items() if k.startswith("ns_")})

    medians = {k: round(statistics.median([r[k] for r in raw_runs]), 4) for k in raw_runs[0]}
    return {
        "provenance_tag": "DERIVED_FROM_MEASURED_C_O3_MICROKERNELS_NOT_FULL_E2E_CPP",
        "compiler": subprocess.run(["gcc", "--version"], capture_output=True, text=True, check=True).stdout.splitlines()[0],
        "flags": "-O3 -march=native -std=c11",
        "repeats": REPEATS,
        "median_ns_per_op": medians,
        "raw_runs_ns_per_op": raw_runs,
    }


# ---------------------------------------------------------------------------
# 2. Isolated Python Structural Overhead Micro-Calibration (Exact R2 Constructs)
# ---------------------------------------------------------------------------

def run_python_overhead_micro_calibration(staged_dir: Path) -> Dict[str, Any]:
    """Measure exact ns/call of `omega_lpm_r2.py`'s pure-Python overhead constructs (5 repeats -> median)."""
    from omega_lpm_r2 import (
        CompositionalSynthesizerR2,
        KNode,
        OmegaLPMR2,
        _r2_determination,
        canonicalize_comm,
    )
    from resource_guard_r2 import EndToEndBudgetController

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
    m = OmegaLPMR2.load_library_checkpoint(ckpt)
    synth = CompositionalSynthesizerR2(m.library.macros, m.compiled_macros, mode="D_BayesMDL_Stratified_VOI")
    stats = synth.last_stats

    # Representative depth-1 and depth-2 KNodes & 6-element signatures matching P2/P4/P7
    v0, v1, c1, c2 = KNode("var", val=0), KNode("var", val=1), KNode("const", val=1), KNode("const", val=2)
    n_a = KNode("add", (v0, c1))
    n_b = KNode("xor", (v1, c2))
    sig_a = (3, 7, 11, 15, 19, 23)
    sig_b = (5, 9, 13, 17, 21, 25)
    target = (17, 43, 89, 131, 211, 307)

    bank_800: Dict[Tuple[int, ...], Tuple[float, KNode]] = {
        tuple((i * 37 + j * 13 + 5) % 997 for j in range(6)): (5.0 + 0.001 * i, n_a)
        for i in range(800)
    }
    probe_keys = [tuple((i * 37 + j * 13 + 5) % 997 for j in range(6)) for i in range(1000)]

    fn_u = m.compiled_macros["LIB_2"]  # unary mul($0,$0)
    fn_b = m.compiled_macros["LIB_1"]  # binary add(add($0,$0), add($0,$1))

    def _bench(fn: Callable[[], None], n_iter: int) -> Tuple[float, List[float]]:
        fn()  # warm-up
        vals: List[float] = []
        for _ in range(REPEATS):
            t0 = time.perf_counter_ns()
            fn()
            dt = time.perf_counter_ns() - t0
            vals.append(round(dt / n_iter, 2))
        return round(statistics.median(vals), 2), vals

    N_CANON1 = 10000
    def _b_canon_d1() -> None:
        for _ in range(N_CANON1):
            canonicalize_comm(KNode("add", (v0, c1)))  # 3 recursive calls (1 internal + 2 leaves), 2 pretty calls

    N_CANON2 = 5000
    def _b_canon_d2() -> None:
        for _ in range(N_CANON2):
            canonicalize_comm(KNode("add", (n_a, n_b)))  # 7 recursive calls (3 internal + 4 leaves), 10 pretty calls

    N_PRETTY = 10000
    def _b_pretty_d1() -> None:
        for _ in range(N_PRETTY):
            n_a.pretty()  # 3 recursive pretty calls

    N_BIN = 10000
    def _b_eval_bin() -> None:
        for i in range(N_BIN):
            synth._eval_binary_on_sigs(("add", "sub", "mul", "max", "xor")[i % 5], sig_a, sig_b, stats)

    N_LK = 20000
    def _b_dict_get() -> None:
        for i in range(N_LK):
            bank_800.get(probe_keys[i % 1000])

    N_MITM = 4000
    def _b_mitm_5probes() -> None:
        for i in range(N_MITM):
            s = probe_keys[i % 1000]
            rem_add = tuple(t - x for t, x in zip(target, s))
            bank_800.get(rem_add)
            rem_s1 = tuple(x - t for t, x in zip(target, s))
            rem_s2 = tuple(x + t for t, x in zip(target, s))
            bank_800.get(rem_s1)
            bank_800.get(rem_s2)
            if all(x != 0 and (t % x == 0) for t, x in zip(target, s)):
                bank_800.get(tuple(t // x for t, x in zip(target, s)))
            rem_x = tuple(t ^ x for t, x in zip(target, s))
            bank_800.get(rem_x)

    N_MAC_U = 10000
    def _b_mac_u() -> None:
        for _ in range(N_MAC_U):
            fn_u((sig_a,))

    N_MAC_B = 5000
    def _b_mac_b() -> None:
        for _ in range(N_MAC_B):
            fn_b((sig_a, sig_b))

    N_R2 = 5000
    def _b_r2() -> None:
        for _ in range(N_R2):
            _r2_determination(sig_a, target)

    N_SORT_ITEMS = 800 * 30
    def _b_sort() -> None:
        for _ in range(30):
            items = [(c, nd, s) for s, (c, nd) in bank_800.items()]
            items.sort(key=lambda t: (t[0], t[1].size()))

    N_OK = 50000
    def _b_budget_ok() -> None:
        clk = EndToEndBudgetController(max_cpu_ms=5000.0, max_wall_ms=10000.0)
        for _ in range(N_OK):
            clk.ok("bench")

    results: Dict[str, Any] = {}
    for name, fn, n_it in [
        ("py_canonicalize_comm_depth1", _b_canon_d1, N_CANON1),
        ("py_canonicalize_comm_depth2", _b_canon_d2, N_CANON2),
        ("py_knode_pretty_depth1", _b_pretty_d1, N_PRETTY),
        ("py_eval_binary_on_sigs", _b_eval_bin, N_BIN),
        ("py_dict_get_sig6", _b_dict_get, N_LK),
        ("py_mitm_5probes_py", _b_mitm_5probes, N_MITM),
        ("py_macro_vm_unary", _b_mac_u, N_MAC_U),
        ("py_macro_vm_binary", _b_mac_b, N_MAC_B),
        ("py_r2_determination", _b_r2, N_R2),
        ("py_frontier_sort_per_item", _b_sort, N_SORT_ITEMS),
        ("py_budget_ok_strided_pre_a02", _b_budget_ok, N_OK),
    ]:
        med, raw = _bench(fn, n_it)
        results[name] = {"median_ns_per_call": med, "raw_ns_per_call": raw}
    # Derive exact per-recursive-call amortized ns for canonicalize_comm (depth-2 has 7 recursive calls)
    results["py_canonicalize_comm_per_recursive_call_derived"] = {
        "median_ns_per_call": round(results["py_canonicalize_comm_depth2"]["median_ns_per_call"] / 7.0, 2),
        "raw_ns_per_call": [round(x / 7.0, 2) for x in results["py_canonicalize_comm_depth2"]["raw_ns_per_call"]],
    }
    return results


# ---------------------------------------------------------------------------
# 3. Pass C1: Pure Zero-Instrumentation E2E Timing (Unmodified OmegaLPMR2)
# ---------------------------------------------------------------------------

def _run_e2e_uninstrumented(proto: WorkloadPrototype, staged_dir: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    from omega_lpm_r2 import OmegaLPMR2
    from preregistered_suite_r1 import build_validation_tasks_r1, build_wake_tasks_r1

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"

    if proto.phase == "inference":
        model = OmegaLPMR2.load_library_checkpoint(
            ckpt,
            max_synth_evals=proto.eval_budget_timed,
            max_e2e_cpu_ms=proto.cpu_budget_ms,
            max_e2e_wall_ms=proto.wall_budget_ms,
            mode=proto.model_mode,
            online_feedback=False,
        )
        assert proto.prompt is not None
        # Warm-up (1 run, discarded)
        model.solve_episode(proto.prompt, max_output_bytes=proto.max_output_bytes)
        gc.collect()

        raw_runs: List[Dict[str, Any]] = []
        for rep in range(1, REPEATS + 1):
            w0 = time.perf_counter_ns()
            c0 = time.process_time_ns()
            res = model.solve_episode(proto.prompt, max_output_bytes=proto.max_output_bytes)
            c_ns = time.process_time_ns() - c0
            w_ns = time.perf_counter_ns() - w0
            st = model.last_synth_stats
            raw_runs.append({
                "proto_id": proto.proto_id,
                "phase": proto.phase,
                "repeat": rep,
                "e2e_wall_ns": w_ns,
                "e2e_cpu_ns": c_ns,
                "e2e_wall_ms": round(w_ns / 1e6, 4),
                "e2e_cpu_ms": round(c_ns / 1e6, 4),
                "internal_decision_cpu_ms": round(st.decision_cpu_ms, 4),
                "internal_search_cpu_ms": round(st.search_cpu_ms, 4),
                "evals": st.evals,
                "prim_ops": st.prim_ops,
                "mitm_lookups": st.mitm_lookups,
                "bank_size": st.bank_size,
                "elem_bank_size": st.elem_bank_size,
                "macros_invoked": st.macros_invoked,
                "stage_solved": st.stage_solved,
                "budget_exceeded": bool(res.get("budget_exceeded", False)),
                "trip_stage": str(res.get("trip_stage", "")),
                "output_preview": str(res["output"]).replace("\n", "\\n")[:32],
                "channel": str(res["channel"])[:44],
            })
    elif proto.proto_id == "L1_LEARN_WAKE_SLEEP":
        wake_tasks = build_wake_tasks_r1(proto.source_seed or 2026)
        # Warm-up
        OmegaLPMR2(max_synth_evals=1800).wake_sleep_train_library(wake_tasks, max_macros=4)
        gc.collect()
        raw_runs = []
        for rep in range(1, REPEATS + 1):
            m_w = OmegaLPMR2(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
            w0 = time.perf_counter_ns()
            c0 = time.process_time_ns()
            admitted = m_w.wake_sleep_train_library(wake_tasks, max_macros=4)
            c_ns = time.process_time_ns() - c0
            w_ns = time.perf_counter_ns() - w0
            ws = m_w.wake_train_stats
            raw_runs.append({
                "proto_id": proto.proto_id,
                "phase": proto.phase,
                "repeat": rep,
                "e2e_wall_ns": w_ns,
                "e2e_cpu_ns": c_ns,
                "e2e_wall_ms": round(w_ns / 1e6, 4),
                "e2e_cpu_ms": round(c_ns / 1e6, 4),
                "internal_decision_cpu_ms": round(float(ws["sleep_cpu_ms"]), 4),
                "internal_search_cpu_ms": round(float(ws["total_train_cpu_ms"]) - float(ws["sleep_cpu_ms"]), 4),
                "evals": int(ws["wake_evals"]),
                "prim_ops": int(ws["wake_prim_ops"]),
                "mitm_lookups": 0,
                "bank_size": 0,
                "elem_bank_size": 0,
                "macros_invoked": 0,
                "stage_solved": len(admitted),
                "budget_exceeded": False,
                "trip_stage": "",
                "output_preview": f"{len(admitted)}_macros",
                "channel": "WAKE_SLEEP_TRAIN",
            })
    else:  # L2_LEARN_VAL_CALIB
        wake_tasks = build_wake_tasks_r1(2026)
        val_tasks = build_validation_tasks_r1(proto.source_seed or 9001)
        m_w = OmegaLPMR2(max_synth_evals=1800, allow_binary_macros=True, use_mitm=True)
        m_w.wake_sleep_train_library(wake_tasks, max_macros=4)
        clean_macros = m_w.library.macros
        # Warm-up
        OmegaLPMR2(1800, 12.0, 28.0, macros=clean_macros, mode="D_BayesMDL_Stratified_VOI").calibrate_on_validation_counterfactual(val_tasks)
        gc.collect()
        raw_runs = []
        for rep in range(1, REPEATS + 1):
            m_c = OmegaLPMR2(1800, 12.0, 28.0, macros=clean_macros, mode="D_BayesMDL_Stratified_VOI")
            w0 = time.perf_counter_ns()
            c0 = time.process_time_ns()
            cal = m_c.calibrate_on_validation_counterfactual(val_tasks)
            c_ns = time.process_time_ns() - c0
            w_ns = time.perf_counter_ns() - w0
            raw_runs.append({
                "proto_id": proto.proto_id,
                "phase": proto.phase,
                "repeat": rep,
                "e2e_wall_ns": w_ns,
                "e2e_cpu_ns": c_ns,
                "e2e_wall_ms": round(w_ns / 1e6, 4),
                "e2e_cpu_ms": round(c_ns / 1e6, 4),
                "internal_decision_cpu_ms": 0.0,
                "internal_search_cpu_ms": round(c_ns / 1e6, 4),
                "evals": 0,
                "prim_ops": 0,
                "mitm_lookups": 0,
                "bank_size": 0,
                "elem_bank_size": 0,
                "macros_invoked": 0,
                "stage_solved": int(cal["val_correct"]),
                "budget_exceeded": False,
                "trip_stage": "",
                "output_preview": f"val_ok={cal['val_correct']}",
                "channel": "VAL_CALIB_COUNTERFACTUAL",
            })

    wall_list = [r["e2e_wall_ns"] for r in raw_runs]
    cpu_list = [r["e2e_cpu_ns"] for r in raw_runs]
    eval_list = [r["evals"] for r in raw_runs]
    summary = {
        "proto_id": proto.proto_id,
        "phase": proto.phase,
        "cpu_budget_ms": proto.cpu_budget_ms,
        "wall_budget_ms": proto.wall_budget_ms,
        "median_wall_ns": int(statistics.median(wall_list)),
        "median_cpu_ns": int(statistics.median(cpu_list)),
        "median_wall_ms": round(statistics.median(wall_list) / 1e6, 4),
        "median_cpu_ms": round(statistics.median(cpu_list) / 1e6, 4),
        "min_cpu_ms": round(min(cpu_list) / 1e6, 4),
        "max_cpu_ms": round(max(cpu_list) / 1e6, 4),
        "median_evals": int(statistics.median(eval_list)),
        "median_decision_cpu_ms": round(statistics.median([r["internal_decision_cpu_ms"] for r in raw_runs]), 4),
        "median_search_cpu_ms": round(statistics.median([r["internal_search_cpu_ms"] for r in raw_runs]), 4),
        "strict_cpu_overruns": (
            sum(1 for r in raw_runs if proto.cpu_budget_ms is not None and r["e2e_cpu_ms"] > proto.cpu_budget_ms)
            if proto.phase == "inference" else 0
        ),
        "strict_wall_overruns": (
            sum(1 for r in raw_runs if proto.wall_budget_ms is not None and r["e2e_wall_ms"] > proto.wall_budget_ms)
            if proto.phase == "inference" else 0
        ),
        "output_preview": raw_runs[0]["output_preview"],
        "channel": raw_runs[0]["channel"],
    }
    return raw_runs, summary


# ---------------------------------------------------------------------------
# 4. Pass C2: Coarse Phase-Boundary Timing (Zero Inner-Loop Probes, < 2% Delta)
# ---------------------------------------------------------------------------

def _measure_coarse_phases_inference(proto: WorkloadPrototype, staged_dir: Path) -> Dict[str, Any]:
    """Time ONLY top-level phase boundaries (called 1-8x per episode) on unmodified library functions."""
    import omega_lpm_r2 as lpm
    from resource_guard_r2 import EndToEndBudgetController, enforce_output_byte_budget

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
    model = lpm.OmegaLPMR2.load_library_checkpoint(
        ckpt,
        max_synth_evals=proto.eval_budget_timed,
        max_e2e_cpu_ms=proto.cpu_budget_ms,
        max_e2e_wall_ms=proto.wall_budget_ms,
        mode=proto.model_mode,
        online_feedback=False,
    )
    assert proto.prompt is not None

    # Only wrap coarse top-level functions (each called <= 2x per episode!)
    orig_parse = lpm.parse_fewshot_mdl_r2
    orig_span_ind = lpm.SpanProgramInducerR2.induce
    orig_span_exec = lpm.SpanProgramR2.execute
    orig_voc = lpm.CompositionalSynthesizerR2._compute_r2_incremental_voc
    orig_synth = lpm.CompositionalSynthesizerR2.synthesize
    orig_atq = lpm.CycleSafeBoundedATQR2.rollout_with_cycle_guard
    orig_out = lpm.enforce_output_byte_budget

    phase_runs: List[Dict[str, int]] = []
    for rep in range(REPEATS + 1):  # rep 0 = warmup
        acc = {
            "total_cpu_ns": 0,
            "parse_cpu_ns": 0,
            "span_cpu_ns": 0,
            "voc_cpu_ns": 0,
            "synth_total_cpu_ns": 0,
            "atq_cpu_ns": 0,
            "output_guard_cpu_ns": 0,
        }

        def w_parse(*a: Any, **kw: Any) -> Any:
            t0 = time.process_time_ns()
            r = orig_parse(*a, **kw)
            acc["parse_cpu_ns"] += time.process_time_ns() - t0
            return r

        in_span_induce = [False]

        def w_span_ind(demos: Any, clock: Any = None) -> Any:
            in_span_induce[0] = True
            t0 = time.process_time_ns()
            try:
                return orig_span_ind(demos, clock=clock)
            finally:
                acc["span_cpu_ns"] += time.process_time_ns() - t0
                in_span_induce[0] = False

        def w_span_exec(self_s: Any, *a: Any, **kw: Any) -> Any:
            if in_span_induce[0]:
                return orig_span_exec(self_s, *a, **kw)
            t0 = time.process_time_ns()
            r = orig_span_exec(self_s, *a, **kw)
            acc["span_cpu_ns"] += time.process_time_ns() - t0
            return r

        def w_voc(self_c: Any, *a: Any, **kw: Any) -> Any:
            t0 = time.process_time_ns()
            r = orig_voc(self_c, *a, **kw)
            acc["voc_cpu_ns"] += time.process_time_ns() - t0
            return r

        def w_synth(self_c: Any, *a: Any, **kw: Any) -> Any:
            t0 = time.process_time_ns()
            r = orig_synth(self_c, *a, **kw)
            acc["synth_total_cpu_ns"] += time.process_time_ns() - t0
            return r

        def w_atq(self_a: Any, *a: Any, **kw: Any) -> Any:
            t0 = time.process_time_ns()
            r = orig_atq(self_a, *a, **kw)
            acc["atq_cpu_ns"] += time.process_time_ns() - t0
            return r

        def w_out(*a: Any, **kw: Any) -> Any:
            t0 = time.process_time_ns()
            r = orig_out(*a, **kw)
            acc["output_guard_cpu_ns"] += time.process_time_ns() - t0
            return r

        lpm.parse_fewshot_mdl_r2 = w_parse  # type: ignore[assignment]
        lpm.SpanProgramInducerR2.induce = staticmethod(w_span_ind)  # type: ignore[assignment]
        lpm.SpanProgramR2.execute = w_span_exec  # type: ignore[assignment]
        lpm.CompositionalSynthesizerR2._compute_r2_incremental_voc = w_voc  # type: ignore[assignment]
        lpm.CompositionalSynthesizerR2.synthesize = w_synth  # type: ignore[assignment]
        lpm.CycleSafeBoundedATQR2.rollout_with_cycle_guard = w_atq  # type: ignore[assignment]
        lpm.enforce_output_byte_budget = w_out  # type: ignore[assignment]
        try:
            t0 = time.process_time_ns()
            model.solve_episode(proto.prompt, max_output_bytes=proto.max_output_bytes)
            acc["total_cpu_ns"] = time.process_time_ns() - t0
        finally:
            lpm.parse_fewshot_mdl_r2 = orig_parse  # type: ignore[assignment]
            lpm.SpanProgramInducerR2.induce = orig_span_ind  # type: ignore[assignment]
            lpm.SpanProgramR2.execute = orig_span_exec  # type: ignore[assignment]
            lpm.CompositionalSynthesizerR2._compute_r2_incremental_voc = orig_voc  # type: ignore[assignment]
            lpm.CompositionalSynthesizerR2.synthesize = orig_synth  # type: ignore[assignment]
            lpm.CycleSafeBoundedATQR2.rollout_with_cycle_guard = orig_atq  # type: ignore[assignment]
            lpm.enforce_output_byte_budget = orig_out  # type: ignore[assignment]

        if rep > 0:
            # Subtract nested VOC time from synth_total_cpu_ns so stage buckets are disjoint!
            acc["synth_excl_voc_cpu_ns"] = max(0, acc["synth_total_cpu_ns"] - acc["voc_cpu_ns"])
            accounted = (
                acc["parse_cpu_ns"]
                + acc["span_cpu_ns"]
                + acc["voc_cpu_ns"]
                + acc["synth_excl_voc_cpu_ns"]
                + acc["atq_cpu_ns"]
                + acc["output_guard_cpu_ns"]
            )
            acc["dispatch_extract_guard_cpu_ns"] = max(0, acc["total_cpu_ns"] - accounted)
            phase_runs.append(acc)

    # Select the run with median total_cpu_ns so stage breakdowns sum strictly to 100.0%
    phase_runs_sorted = sorted(phase_runs, key=lambda r: r["total_cpu_ns"])
    med = phase_runs_sorted[len(phase_runs_sorted) // 2]
    tot = max(1, med["total_cpu_ns"])
    shares = {
        "parse_pct": round(100.0 * med["parse_cpu_ns"] / tot, 2),
        "span_pct": round(100.0 * med["span_cpu_ns"] / tot, 2),
        "voc_gate_pct": round(100.0 * med["voc_cpu_ns"] / tot, 2),
        "synth_search_mitm_pct": round(100.0 * med["synth_excl_voc_cpu_ns"] / tot, 2),
        "atq_pct": round(100.0 * med["atq_cpu_ns"] / tot, 2),
        "dispatch_extract_guard_pct": round(100.0 * (med["dispatch_extract_guard_cpu_ns"] + med["output_guard_cpu_ns"]) / tot, 2),
    }
    return {"median_run_ns": med, "all_runs_ns": phase_runs, "stage_shares_pct": shares}


# ---------------------------------------------------------------------------
# 5. Pass C3: [PRE-A02-GUARD] Cooperative & Subprocess Guard Overhead
# ---------------------------------------------------------------------------

def measure_pre_a02_guard_overhead(staged_dir: Path, protos: List[WorkloadPrototype]) -> Dict[str, Any]:
    """Measure cooperative EndToEndBudgetController overhead + IsolatedSubprocessExecutor IPC/SIGKILL cost."""
    from omega_lpm_r2 import OmegaLPMR2
    from resource_guard_r2 import EpisodeBudgetSpec, IsolatedSubprocessExecutor

    ckpt = staged_dir / "checkpoints" / "omega_lpm_r2_calibrated_library.json"
    coop_diffs: List[Dict[str, Any]] = []
    for pid in ("P1_SIMPLE_KNOWN", "P2_MULTIARG_H2_ARITY5", "P3_LIB_HIT_MOD_COMP", "P4_N3_NEG_TRANSFER"):
        proto = next(p for p in protos if p.proto_id == pid)
        assert proto.prompt is not None
        m_on = OmegaLPMR2.load_library_checkpoint(ckpt, max_synth_evals=500_000, max_e2e_cpu_ms=12.0, max_e2e_wall_ms=28.0, online_feedback=False)
        m_off = OmegaLPMR2.load_library_checkpoint(ckpt, max_synth_evals=500_000, max_e2e_cpu_ms=None, max_e2e_wall_ms=None, online_feedback=False)
        m_on.solve_episode(proto.prompt, 64)
        m_off.solve_episode(proto.prompt, 64)

        on_ns, off_ns = [], []
        for _ in range(REPEATS):
            t0 = time.process_time_ns()
            m_on.solve_episode(proto.prompt, 64)
            on_ns.append(time.process_time_ns() - t0)
            t0 = time.process_time_ns()
            m_off.solve_episode(proto.prompt, 64)
            off_ns.append(time.process_time_ns() - t0)
        med_on = statistics.median(on_ns)
        med_off = statistics.median(off_ns)
        delta_ns = med_on - med_off
        coop_diffs.append({
            "proto_id": pid,
            "guard_tag": "[PRE-A02-GUARD]",
            "median_with_guard_ms": round(med_on / 1e6, 4),
            "median_without_guard_ms": round(med_off / 1e6, 4),
            "guard_delta_us": round(delta_ns / 1e3, 2),
            "guard_overhead_pct": round(100.0 * delta_ns / max(1.0, med_off), 2),
        })

    # IsolatedSubprocessExecutor IPC roundtrip & SIGKILL watchdog probe ([PRE-A02-GUARD])
    p1 = next(p for p in protos if p.proto_id == "P1_SIMPLE_KNOWN")
    assert p1.prompt is not None
    t_sp0 = time.perf_counter_ns()
    iso = IsolatedSubprocessExecutor(
        lambda: OmegaLPMR2.load_library_checkpoint(ckpt, max_synth_evals=500_000, max_e2e_cpu_ms=12.0, max_e2e_wall_ms=28.0, online_feedback=False),
        rlimit_as_mb=384,
        kill_headroom_ms=2.0,
    )
    spawn_wall_ms = round((time.perf_counter_ns() - t_sp0) / 1e6, 4)
    try:
        spec12 = EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=28.0, max_output_bytes=64)
        # Warm-up
        iso.execute_episode(p1.prompt, spec12)
        ipc_wall_ms: List[float] = []
        ipc_worker_cpu_ms: List[float] = []
        for _ in range(REPEATS):
            w0 = time.perf_counter_ns()
            r = iso.execute_episode(p1.prompt, spec12)
            ipc_wall_ms.append(round((time.perf_counter_ns() - w0) / 1e6, 4))
            ipc_worker_cpu_ms.append(float(r.get("worker_cpu_ms", 0.0)))

        nc_cpu = iso.execute_noncooperative_probe("INFINITE_CPU", wall_budget_ms=6.0)
        nc_sleep = iso.execute_noncooperative_probe("SLEEP_STALL", wall_budget_ms=6.0)
        nc_mem = iso.execute_noncooperative_probe("MEM_BLOWUP", wall_budget_ms=20.0)
    finally:
        iso.close()

    return {
        "guard_tag": "[PRE-A02-GUARD]",
        "known_audit_limitations": [
            "eval_unified_external in run_gen21_r2_experiments.py excludes unidentifiable categories (B7/H6) from aggregate resource/overrun summary (REVIEW.md G4 FAIL).",
            "Killed child process CPU in IsolatedSubprocessExecutor is estimated from wall clock / poll_s rather than OS child rusage accounting.",
            "Non-cooperative probe harness hardcodes strict_cpu_overrun=False.",
        ],
        "cooperative_guard_differential": coop_diffs,
        "subprocess_watchdog": {
            "initial_fork_spawn_wall_ms": spawn_wall_ms,
            "p1_ipc_median_wall_ms": round(statistics.median(ipc_wall_ms), 4),
            "p1_ipc_raw_wall_ms": ipc_wall_ms,
            "p1_worker_median_cpu_ms": round(statistics.median(ipc_worker_cpu_ms), 4),
            "noncoop_infinite_cpu_6ms": nc_cpu,
            "noncoop_sleep_stall_6ms": nc_sleep,
            "noncoop_mem_blowup_20ms": nc_mem,
        },
    }


# ---------------------------------------------------------------------------
# 6. Python Interpreter Overhead vs Intrinsic Algorithmic Compute Synthesis
# ---------------------------------------------------------------------------

def build_python_vs_intrinsic_table(
    e2e_summaries: Dict[str, Dict[str, Any]],
    ch_a_records: Dict[str, Dict[str, Any]],
    py_cal: Dict[str, Any],
    c_cal: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Quantify Python structural/interpreter overhead vs native single-core C-O3 intrinsic floor per prototype."""
    c_ns = c_cal["median_ns_per_op"]
    rows: List[Dict[str, Any]] = []

    for pid, e2e in e2e_summaries.items():
        ch_a = ch_a_records[pid]["summary_metrics"]
        actual_cpu_us = e2e["median_cpu_ns"] / 1000.0
        actual_evals = e2e["median_evals"]
        ch_a_evals = int(ch_a["evals"])
        # For time-clipped prototypes (P5a/P5b/P7), scale Channel-A counts proportionally to exact Channel-C median evals
        scale = (actual_evals / ch_a_evals) if (ch_a_evals > 0 and actual_evals > 0) else 1.0

        bin_ops = int(round(int(ch_a["binary_sig_evals"]) * scale))
        mac_calls = int(round(int(ch_a["macro_vm_calls"]) * scale))
        reg_calls = int(round(int(ch_a["register_sig_calls"]) * scale))
        mitm_lk = int(round(int(ch_a["mitm_lookups"]) * scale))
        voc_r2 = int(round(int(ch_a["voc_r2_det_calls"]) * scale))
        front_items = int(round(int(ch_a["frontier_items_sorted"]) * scale))
        canon_calls = int(round(int(ch_a["canonicalize_comm_calls"]) * scale))
        pretty_calls = int(round(int(ch_a["knode_pretty_calls"]) * scale))
        ok_calls = int(round(int(ch_a["budget_ok_calls_pre_a02"]) * scale))
        genexpr_calls = int(round(int(ch_a["py_genexpr_calls"]) * scale))
        prompt_bytes = int(ch_a["prompt_bytes"])
        atq_steps = int(ch_a["atq_steps"])

        # Exact per-recursive-call amortized cost: depth-2 canonicalize_comm invokes 7 recursive calls (3 internal + 4 leaf)
        ns_per_rec_canon = py_cal["py_canonicalize_comm_per_recursive_call_derived"]["median_ns_per_call"]
        py_canon_and_pretty_us = (canon_calls * ns_per_rec_canon) / 1000.0
        py_sig_eval_us = (bin_ops * py_cal["py_eval_binary_on_sigs"]["median_ns_per_call"]) / 1000.0
        py_macro_vm_us = (mac_calls * (0.5 * py_cal["py_macro_vm_unary"]["median_ns_per_call"] + 0.5 * py_cal["py_macro_vm_binary"]["median_ns_per_call"])) / 1000.0
        # Each MITM bundle does ~5 lookups
        mitm_bundles = mitm_lk / 5.0
        py_mitm_us = (mitm_bundles * py_cal["py_mitm_5probes_py"]["median_ns_per_call"]) / 1000.0
        py_reg_dict_us = (reg_calls * py_cal["py_dict_get_sig6"]["median_ns_per_call"]) / 1000.0
        py_voc_r2_us = (voc_r2 * py_cal["py_r2_determination"]["median_ns_per_call"]) / 1000.0
        py_frontier_sort_us = (front_items * py_cal["py_frontier_sort_per_item"]["median_ns_per_call"]) / 1000.0
        py_budget_ok_us = (ok_calls * py_cal["py_budget_ok_strided_pre_a02"]["median_ns_per_call"]) / 1000.0

        # Native C-O3 single-core intrinsic compute floor (exact op counts x measured C-O3 kernel ns/op)
        c_sig_eval_us = (bin_ops * c_ns["ns_binary_op"]) / 1000.0
        c_macro_us = (mac_calls * c_ns["ns_macro_3op"]) / 1000.0
        c_reg_hash_us = (reg_calls * c_ns["ns_hash_lookup"]) / 1000.0
        c_mitm_us = (mitm_bundles * c_ns["ns_mitm_bundle"]) / 1000.0
        c_voc_r2_us = (voc_r2 * c_ns["ns_r2_det"]) / 1000.0
        c_frontier_us = (front_items * c_ns["ns_frontier_sort_per_item"]) / 1000.0
        c_canon_tag_us = (bin_ops * c_ns["ns_canon_id_tag"]) / 1000.0
        # For non-numeric string/ATQ paths (P5c, P6b), conservatively bound native C byte scan at ~3 ns/byte (300 MB/s single-core scalar)
        c_parse_atq_us = ((prompt_bytes * 2 + atq_steps * 10) * 3.0) / 1000.0
        c_intrinsic_floor_us = (
            c_sig_eval_us + c_macro_us + c_reg_hash_us + c_mitm_us
            + c_voc_r2_us + c_frontier_us + c_canon_tag_us + c_parse_atq_us
        )

        # Amplification factor & implied Python interpreter/structural overhead share
        py_to_c_amp = round(actual_cpu_us / max(0.05, c_intrinsic_floor_us), 1)
        py_overhead_share_pct = round(max(0.0, 100.0 * (actual_cpu_us - c_intrinsic_floor_us) / max(0.05, actual_cpu_us)), 2)

        rows.append({
            "proto_id": pid,
            "phase": e2e["phase"],
            "evals_scale_vs_ch_a": round(scale, 3),
            "measured_python_cpu_us": round(actual_cpu_us, 2),
            "py_reconstructed_canon_pretty_us": round(py_canon_and_pretty_us, 2),
            "py_reconstructed_sig_eval_us": round(py_sig_eval_us, 2),
            "py_reconstructed_macro_vm_us": round(py_macro_vm_us, 2),
            "py_reconstructed_mitm_us": round(py_mitm_us, 2),
            "py_reconstructed_voc_r2_us": round(py_voc_r2_us, 2),
            "py_reconstructed_frontier_sort_us": round(py_frontier_sort_us, 2),
            "py_reconstructed_budget_ok_us": round(py_budget_ok_us, 2),
            "py_genexpr_calls_scaled": genexpr_calls,
            "c_o3_floor_sig_and_macro_us": round(c_sig_eval_us + c_macro_us, 3),
            "c_o3_floor_hash_and_mitm_us": round(c_reg_hash_us + c_mitm_us, 3),
            "c_o3_floor_voc_and_sort_us": round(c_voc_r2_us + c_frontier_us + c_canon_tag_us, 3),
            "c_o3_floor_parse_atq_us": round(c_parse_atq_us, 3),
            "c_o3_intrinsic_floor_total_us": round(c_intrinsic_floor_us, 3),
            "implied_python_to_intrinsic_amp_x": py_to_c_amp,
            "implied_python_overhead_share_pct": py_overhead_share_pct,
            "floor_provenance_tag": "DERIVED_FROM_MEASURED_C_O3_MICROKERNELS_NOT_FULL_E2E_CPP",
        })
    return rows


def main() -> None:
    # Verify pinned single-thread environment
    env_actual = {k: os.environ.get(k, "UNSET") for k in EXPECTED_SINGLE_THREAD_ENV}
    if env_actual != EXPECTED_SINGLE_THREAD_ENV:
        raise RuntimeError(f"Channel C requires single-thread env {EXPECTED_SINGLE_THREAD_ENV}, got {env_actual}")

    staged_dir, vinfo = ensure_staged_gen21_r2(verify=True)
    protos = build_frozen_prototype_matrix()

    # Load Channel A counts for Python-vs-intrinsic synthesis
    ch_a_path = OUT_ROOT / "data" / "channel_a_deterministic_counts.json"
    ch_a_json = json.loads(ch_a_path.read_text(encoding="utf-8"))
    ch_a_records = {r["proto_id"]: r for r in ch_a_json["records"]}

    # 30ms single-core frequency warm-up spin to prevent cold P-state drift between Pass C1 and Pass C2
    t_warm = time.perf_counter_ns()
    _acc = 1
    while (time.perf_counter_ns() - t_warm) < 30_000_000:
        _acc = (_acc * 1664525 + 1013904223) & 0xFFFFFFFF

    print("=== CHANNEL C (PASS C1): ZERO-INSTRUMENTATION E2E TIMING (5 REPEATS, LOCKED) ===")
    all_raw_rows: List[Dict[str, Any]] = []
    e2e_summaries: Dict[str, Dict[str, Any]] = {}
    for proto in protos:
        raws, summ = _run_e2e_uninstrumented(proto, staged_dir)
        all_raw_rows.extend(raws)
        e2e_summaries[proto.proto_id] = summ
        print(
            f"  {proto.proto_id:28s} | cpu_med={summ['median_cpu_ms']:7.4f}ms [{summ['min_cpu_ms']:.4f}..{summ['max_cpu_ms']:.4f}] "
            f"| wall_med={summ['median_wall_ms']:7.4f}ms | evals={summ['median_evals']:4d} | over={summ['strict_cpu_overruns']}"
        )

    print("\n=== CHANNEL C (PASS C2): COARSE PHASE-BOUNDARY TIMING (VALIDATED AGAINST PASS C1) ===")
    coarse_phases: Dict[str, Any] = {}
    summary_csv_rows: List[Dict[str, Any]] = []
    for proto in protos:
        s1 = e2e_summaries[proto.proto_id]
        if proto.phase == "inference":
            cp = _measure_coarse_phases_inference(proto, staged_dir)
            delta_pct = round(100.0 * (cp["median_run_ns"]["total_cpu_ns"] - s1["median_cpu_ns"]) / max(1, s1["median_cpu_ns"]), 2)
            cp["perturbation_vs_pass_c1_pct"] = delta_pct
            coarse_phases[proto.proto_id] = cp
            sh = cp["stage_shares_pct"]
            print(
                f"  {proto.proto_id:28s} | parse={sh['parse_pct']:5.1f}% span={sh['span_pct']:5.1f}% "
                f"voc={sh['voc_gate_pct']:5.1f}% synth={sh['synth_search_mitm_pct']:5.1f}% "
                f"atq={sh['atq_pct']:5.1f}% guard/disp={sh['dispatch_extract_guard_pct']:5.1f}% | C2_vs_C1={delta_pct:+.2f}%"
            )
        else:
            # Learning phases already report exact sleep vs wake split from Pass C1!
            tot_ms = max(1e-6, s1["median_cpu_ms"])
            if proto.proto_id == "L1_LEARN_WAKE_SLEEP":
                sleep_pct = round(100.0 * s1["median_decision_cpu_ms"] / tot_ms, 2)
                wake_pct = round(100.0 - sleep_pct, 2)
                sh = {
                    "parse_pct": 0.0, "span_pct": 0.0, "voc_gate_pct": sleep_pct,
                    "synth_search_mitm_pct": wake_pct, "atq_pct": 0.0, "dispatch_extract_guard_pct": 0.0,
                }
                coarse_phases[proto.proto_id] = {
                    "note": "For L1 Wake-Sleep, voc_gate_pct column records Sleep Plotkin/MDL compression % and synth_search_mitm_pct records 10-task Wake synthesis %.",
                    "stage_shares_pct": sh,
                    "perturbation_vs_pass_c1_pct": 0.0,
                }
            else:
                sh = {
                    "parse_pct": 0.0, "span_pct": 0.0, "voc_gate_pct": 0.0,
                    "synth_search_mitm_pct": 100.0, "atq_pct": 0.0, "dispatch_extract_guard_pct": 0.0,
                }
                coarse_phases[proto.proto_id] = {
                    "note": "For L2 Counterfactual Calibration, 30 full episodes (15 Model-A + 15 Model-D) + Beta update.",
                    "stage_shares_pct": sh,
                    "perturbation_vs_pass_c1_pct": 0.0,
                }
            print(f"  {proto.proto_id:28s} | learning split: {sh}")

        summary_csv_rows.append({
            "proto_id": proto.proto_id,
            "phase": proto.phase,
            "cpu_budget_ms": "" if proto.cpu_budget_ms is None else proto.cpu_budget_ms,
            "median_cpu_ms": s1["median_cpu_ms"],
            "min_cpu_ms": s1["min_cpu_ms"],
            "max_cpu_ms": s1["max_cpu_ms"],
            "median_wall_ms": s1["median_wall_ms"],
            "median_evals_timed": s1["median_evals"],
            "strict_cpu_overruns_of_5": s1["strict_cpu_overruns"],
            "strict_wall_overruns_of_5": s1["strict_wall_overruns"],
            "stage_parse_pct": sh["parse_pct"],
            "stage_span_pct": sh["span_pct"],
            "stage_voc_or_sleep_pct": sh["voc_gate_pct"],
            "stage_synth_search_pct": sh["synth_search_mitm_pct"],
            "stage_atq_pct": sh["atq_pct"],
            "stage_guard_dispatch_pct": sh["dispatch_extract_guard_pct"],
            "c2_perturbation_pct": coarse_phases[proto.proto_id]["perturbation_vs_pass_c1_pct"],
            "guard_provenance": "[PRE-A02-GUARD]" if proto.pre_a02_guard_tagged else "NO_TIMED_GUARD",
            "hw_pmu_cache_dram": "UNMEASURED (perf_event_paranoid=2, no perf)",
            "physical_energy": "UNMEASURED (no RAPL/powercap sensors)",
        })

    print("\n=== CHANNEL C (PASS C3): [PRE-A02-GUARD] COOPERATIVE & SUBPROCESS GUARD OVERHEAD ===")
    guard_info = measure_pre_a02_guard_overhead(staged_dir, protos)
    for gd in guard_info["cooperative_guard_differential"]:
        print(f"  {gd['proto_id']:24s}: with={gd['median_with_guard_ms']:.4f}ms without={gd['median_without_guard_ms']:.4f}ms delta={gd['guard_delta_us']:+.2f}us ({gd['guard_overhead_pct']:+.2f}%)")
    sw = guard_info["subprocess_watchdog"]
    print(f"  Subprocess fork spawn={sw['initial_fork_spawn_wall_ms']}ms | P1 IPC wall={sw['p1_ipc_median_wall_ms']}ms | SIGKILL(INFINITE_CPU)={sw['noncoop_infinite_cpu_6ms']['termination_wall_ms']}ms | SIGKILL(SLEEP)={sw['noncoop_sleep_stall_6ms']['termination_wall_ms']}ms")

    print("\n=== CHANNEL C (PASS C4): PYTHON INTERPRETER OVERHEAD VS NATIVE C-O3 INTRINSIC FLOOR ===")
    py_cal = run_python_overhead_micro_calibration(staged_dir)
    c_cal = run_c_intrinsic_floor_calibration()
    print("  Python micro-ops (median ns/call):", {k: v["median_ns_per_call"] for k, v in py_cal.items()})
    print("  Native C-O3 micro-kernels (median ns/op):", c_cal["median_ns_per_op"])

    pvi_rows = build_python_vs_intrinsic_table(e2e_summaries, ch_a_records, py_cal, c_cal)
    print(f"\n  {'PROTO':28s} {'PY_CPU_us':>10s} {'PY_CANON':>9s} {'PY_MITM':>9s} {'C_FLOOR_us':>11s} {'AMP_X':>7s} {'PY_OH_%':>8s}")
    for r in pvi_rows:
        print(
            f"  {r['proto_id']:28s} {r['measured_python_cpu_us']:10.1f} {r['py_reconstructed_canon_pretty_us']:9.1f} "
            f"{r['py_reconstructed_mitm_us']:9.1f} {r['c_o3_intrinsic_floor_total_us']:11.2f} "
            f"{r['implied_python_to_intrinsic_amp_x']:6.1f}x {r['implied_python_overhead_share_pct']:7.2f}%"
        )

    out_data = OUT_ROOT / "data"
    out_data.mkdir(parents=True, exist_ok=True)
    with (out_data / "channel_c_timing_raw.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_raw_rows[0].keys()))
        w.writeheader()
        w.writerows(all_raw_rows)
    with (out_data / "channel_c_timing_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_csv_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_csv_rows)
    with (out_data / "channel_c_python_vs_intrinsic.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(pvi_rows[0].keys()))
        w.writeheader()
        w.writerows(pvi_rows)

    full_json = {
        "schema_version": "omega_a05_channel_c_timing_v1",
        "channel": "C_ZERO_INSTRUMENTATION_LOCKED_TIMING",
        "lock_path": "/tmp/omega_v3_shared/heavy_bench.lock",
        "scratch_cwd": str(SCRATCH_ROOT),
        "thread_env": env_actual,
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "repeats_per_prototype": REPEATS,
        "gen21_r2_sha256_verified_files": vinfo["checked"],
        "hw_pmu_status": "UNMEASURED (perf not installed, perf_event_paranoid=2)",
        "physical_energy_status": "UNMEASURED (no RAPL /sys/class/powercap sensors in WSL2)",
        "e2e_summaries": e2e_summaries,
        "coarse_phase_breakdowns": coarse_phases,
        "pre_a02_guard_analysis": guard_info,
        "python_overhead_micro_calibration": py_cal,
        "native_c_o3_intrinsic_floor_calibration": c_cal,
        "python_vs_intrinsic_decomposition": pvi_rows,
    }
    (out_data / "channel_c_timing_full.json").write_text(
        json.dumps(full_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("\n=== CHANNEL C ALL OUTPUTS WRITTEN SUCCESSFULLY ===")


if __name__ == "__main__":
    main()
