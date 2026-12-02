"""
PROJECT OMEGA-H / H00-01 (Part 1):
Real Gen-16 OmegaUQMGen16 + CoherentPhaseMix + Conditional CNF Workload
Execution, Per-Operator Hotspot Profiling, Working-Set & Precision Audit,
and Deterministic Output Oracle Generation.

Epistemic provenance tags:
  - MEASURED: Direct wall-clock, call counts, OS VmHWM, tracemalloc, BPC/accuracy
  - DERIVED:  Computed from exact measured counters (e.g., bytes/op, ns/call)
  - UNMEASURED: Physical power/energy (no RAPL sensor in sandbox)
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import resource
import sys
import time
import tracemalloc
from collections import OrderedDict, defaultdict, deque
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

GEN15_SRC = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/gen15_pkg/rounds/gen15/src"
sys.path.insert(0, GEN15_SRC)

from p0_gen14_replication import CounterSolver, gen_random_3sat, gen_repeated_cnf
from p1_boundary_solvers import BSQESolver, TensorNetworkCounter, gen_ladder_grid_cnf
from p3_unified_quotient import build_unseen_reasoning_tasks, load_corpora

ENERGY_STATUS = "能耗尚未实测 (No physical RAPL/power sensor in sandbox CPU environment)"


def read_vm_hwm_bytes() -> int:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024


# ---------------------------------------------------------------------------
# Exact Gen-16 Primitives (matches rounds/gen16/src/omega_uqm_gen16.py)
# ---------------------------------------------------------------------------

def _is_var_byte(b: int) -> bool:
    return (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or (b == 95)


def canonical_roles_stabilizer(seq: List[int]) -> Tuple[Tuple[int, ...], Dict[int, int]]:
    """Gen-16 S_alnum stabilizer quotient: delimiters fixed as -1-b, alnum mapped to 0,1,2..."""
    mapping: Dict[int, int] = {}
    rev: Dict[int, int] = {}
    out: List[int] = []
    nxt = 0
    for b in seq:
        if not _is_var_byte(b):
            out.append(-1 - b)
        else:
            r = mapping.get(b)
            if r is None:
                r = nxt
                mapping[b] = r
                rev[r] = b
                nxt += 1
            out.append(r)
    return tuple(out), rev


class ProfiledStrongPPMD:
    def __init__(self, max_order: int = 5, max_contexts: int = 16384):
        self.max_order = max_order
        self.max_contexts = max_contexts
        self.tables: List[OrderedDict[bytes, Dict[int, int]]] = [OrderedDict() for _ in range(max_order + 1)]
        self.unigram: Dict[int, int] = defaultdict(int)
        self.total_u = 0

    def update(self, ctx: bytes, sym: int) -> None:
        self.unigram[sym] += 1
        self.total_u += 1
        max_l = min(self.max_order, len(ctx))
        for L in range(max_l, 0, -1):
            sub = ctx[-L:]
            tbl = self.tables[L]
            d = tbl.get(sub)
            if d is None:
                if len(tbl) >= self.max_contexts:
                    tbl.popitem(last=False)
                d = {}
                tbl[sub] = d
            else:
                tbl.move_to_end(sub)
            existed = sym in d
            d[sym] = d.get(sym, 0) + 1
            if existed:
                break

    def context_entropy_and_count(self, ctx: bytes) -> Tuple[float, int, int]:
        max_l = min(self.max_order, len(ctx))
        for L in range(max_l, 0, -1):
            d = self.tables[L].get(ctx[-L:])
            if not d:
                continue
            c_tot = sum(d.values())
            if c_tot == 0:
                continue
            u_cnt = len(d)
            denom = float(c_tot)
            ent = 0.0
            for cnt in d.values():
                ps = max((cnt - 0.5) / denom, 1e-9)
                ent -= ps * math.log2(ps)
            esc_p = max((0.5 * u_cnt) / denom, 1e-9)
            ent += esc_p * math.log2(max(2, 256 - u_cnt))
            return min(8.0, ent), c_tot, L
        return 7.8, 0, 0

    def predict_prob(self, ctx: bytes, target: int) -> float:
        excluded = set()
        esc_weight = 1.0
        prob_target = 0.0
        max_l = min(self.max_order, len(ctx))
        for L in range(max_l, 0, -1):
            d = self.tables[L].get(ctx[-L:])
            if not d:
                continue
            c_tot = 0
            u_cnt = 0
            t_cnt = 0
            for s, cnt in d.items():
                if s not in excluded:
                    c_tot += cnt
                    u_cnt += 1
                    if s == target:
                        t_cnt = cnt
            if c_tot == 0:
                continue
            denom = float(c_tot)
            if t_cnt > 0:
                prob_target += esc_weight * ((t_cnt - 0.5) / denom)
                return max(prob_target, 1e-12)
            excluded.update(d.keys())
            esc_weight *= (0.5 * u_cnt) / denom
            if esc_weight < 1e-12:
                break
        u_tot = sum(cnt for s, cnt in self.unigram.items() if s not in excluded)
        u_dist = sum(1 for s in self.unigram if s not in excluded)
        t_u = self.unigram.get(target, 0) if target not in excluded else 0
        if u_tot > 0:
            if t_u > 0:
                prob_target += esc_weight * ((t_u - 0.5) / u_tot)
                return max(prob_target, 1e-12)
            esc_weight *= (0.5 * u_dist) / u_tot
        rem = max(1, 256 - len(excluded))
        return max(prob_target + esc_weight / rem, 1e-12)

    def predict_full_dist(self, ctx: bytes) -> np.ndarray:
        """Full 256-byte distribution required by CoherentPhaseMix."""
        dist = np.zeros(256, dtype=np.float64)
        excluded = set()
        esc_weight = 1.0
        max_l = min(self.max_order, len(ctx))
        for L in range(max_l, 0, -1):
            d = self.tables[L].get(ctx[-L:])
            if not d:
                continue
            c_tot = 0
            u_cnt = 0
            for s, cnt in d.items():
                if s not in excluded:
                    c_tot += cnt
                    u_cnt += 1
            if c_tot == 0:
                continue
            inv_denom = esc_weight / float(c_tot)
            for s, cnt in d.items():
                if s not in excluded:
                    dist[s] += (cnt - 0.5) * inv_denom
                    excluded.add(s)
            esc_weight *= (0.5 * u_cnt) / float(c_tot)
            if esc_weight < 1e-12:
                break
        u_tot = sum(cnt for s, cnt in self.unigram.items() if s not in excluded)
        u_dist = sum(1 for s in self.unigram if s not in excluded)
        if u_tot > 0:
            inv_u = esc_weight / float(u_tot)
            for s, cnt in self.unigram.items():
                if s not in excluded:
                    dist[s] += (cnt - 0.5) * inv_u
                    excluded.add(s)
            esc_weight *= (0.5 * u_dist) / float(u_tot)
        rem = max(1, 256 - len(excluded))
        bg = esc_weight / rem
        for s in range(256):
            if s not in excluded:
                dist[s] += bg
        s_tot = float(np.sum(dist))
        if s_tot > 0:
            dist /= s_tot
        return dist


class ProfiledOmegaUQMGen16:
    """
    Instrumented Gen-16 OmegaUQM measuring exact per-operator wall-clock time
    and call counts across all 6 hardware-relevant primitives.
    """

    def __init__(self, max_order: int = 5, max_contexts: int = 16384, window_size: int = 512):
        self.max_order = max_order
        self.window_size = window_size
        self.lit = ProfiledStrongPPMD(max_order=max_order, max_contexts=max_contexts)
        self.exact_anchor_idx: Dict[bytes, deque] = defaultdict(lambda: deque(maxlen=6))
        self.cross_anchor: Dict[bytes, Dict[Tuple[bytes, int], int]] = defaultdict(dict)
        self.role_trans: Dict[Tuple[int, ...], Dict[int, int]] = defaultdict(dict)
        self.mech_log_odds: Dict[str, float] = {
            "exact_4": -0.5,
            "exact_3": -1.0,
            "exact_2": -2.2,
            "cross_anchor": -0.5,
            "role_trans": -0.8,
        }
        self.slot_log_odds: Dict[str, float] = {}
        self.online_mech_odds: Dict[str, float] = dict(self.mech_log_odds)
        self.history: List[int] = []

        # Per-operator profiler accumulators (seconds & call counts)
        self.op_time: Dict[str, float] = defaultdict(float)
        self.op_calls: Dict[str, int] = defaultdict(int)

    def reset_profiler(self) -> None:
        self.op_time.clear()
        self.op_calls.clear()

    def reset_stream_window(self) -> None:
        self.history.clear()
        self.exact_anchor_idx.clear()
        self.online_mech_odds = dict(self.mech_log_odds)

    def _pointer_predict(self) -> Tuple[Dict[int, float], str, str, float]:
        h = self.history
        pos = len(h)
        best_scores: Dict[int, float] = defaultdict(float)
        mech = "none"
        slot_key = ""

        # 1. Cross-Anchor
        t0 = time.perf_counter()
        if pos >= 3:
            dst_a = bytes(h[pos - 3:pos])
            src_map = self.cross_anchor.get(dst_a)
            if src_map:
                tot_ca = sum(src_map.values())
                top_srcs = sorted(src_map.items(), key=lambda kv: -kv[1])[:2]
                for (src_a, off), cnt in top_srcs:
                    if cnt / tot_ca < 0.25:
                        continue
                    positions = self.exact_anchor_idx.get(src_a)
                    if positions:
                        for p in reversed(positions):
                            dist = pos - p
                            target_p = p + off
                            if 0 < dist <= 64 and target_p < pos:
                                best_scores[h[target_p]] += 50.0 * (cnt / tot_ca)
                                mech = "cross_anchor"
                                slot_key = f"ca:{dst_a.hex()}"
                                break
        self.op_time["cross_anchor"] += time.perf_counter() - t0
        self.op_calls["cross_anchor"] += 1

        # 2. Stabilizer Quotient Role-Pattern Transition
        t0 = time.perf_counter()
        rt_scores: Dict[int, float] = defaultdict(float)
        rt_slot_key = ""
        rt_len = 0
        for L in (12, 10, 8, 6, 5, 4):
            if pos >= L:
                pat, rev = canonical_roles_stabilizer(h[pos - L:pos])
                d = self.role_trans.get(pat)
                if d:
                    tot = sum(d.values())
                    for rid, cnt in d.items():
                        bval = rev.get(rid)
                        if bval is not None:
                            rt_scores[bval] += (2.5 ** (L - 2)) * (cnt / tot)
                    if rt_scores:
                        rt_slot_key = f"rt:{hash(pat) & 0xFFFF:x}"
                        rt_len = L
                        break
        self.op_time["stabilizer_quotient"] += time.perf_counter() - t0
        self.op_calls["stabilizer_quotient"] += 1

        if not best_scores and rt_scores and rt_len >= 6 and self.slot_log_odds.get(rt_slot_key, 0.0) > 0.8:
            best_scores = rt_scores
            mech = "role_trans"
            slot_key = rt_slot_key

        # 3. Exact Suffix-Anchor
        t0 = time.perf_counter()
        if not best_scores:
            for L in (4, 3, 2):
                if pos >= L:
                    key = bytes(h[pos - L:pos])
                    positions = self.exact_anchor_idx.get(key)
                    if positions:
                        for p in positions:
                            dist = pos - p
                            if 0 < dist <= self.window_size and p < pos:
                                best_scores[h[p]] += (4.0 ** L) / (1.0 + 0.005 * dist)
                        if best_scores:
                            mech = f"exact_{L}"
                            slot_key = f"ex{L}"
                            break
        self.op_time["suffix_anchor"] += time.perf_counter() - t0
        self.op_calls["suffix_anchor"] += 1

        if not best_scores and rt_scores:
            best_scores = rt_scores
            mech = "role_trans"
            slot_key = rt_slot_key

        if not best_scores:
            return {}, "none", "", 8.0

        tot_s = sum(best_scores.values())
        ptr_dist = {b: 0.97 * (v / tot_s) for b, v in best_scores.items()}
        rem_n = max(1, 256 - len(ptr_dist))
        p_bg = 0.03 / rem_n
        h_ptr = -sum(p * math.log2(p) for p in ptr_dist.values() if p > 1e-12) - rem_n * p_bg * math.log2(p_bg)
        return ptr_dist, mech, slot_key, min(8.0, h_ptr)

    def _compute_alpha(self, ctx: bytes, mech: str, slot_key: str, h_ptr: float, online: bool) -> float:
        t0 = time.perf_counter()
        if mech == "none":
            self.op_time["mdl_bayes_gate"] += time.perf_counter() - t0
            self.op_calls["mdl_bayes_gate"] += 1
            return 0.0
        h_lit, lit_cnt, lit_order = self.lit.context_entropy_and_count(ctx)
        base_odds = (self.online_mech_odds if online else self.mech_log_odds).get(mech, -1.0)
        slot_odds = self.slot_log_odds.get(slot_key, 0.0) if slot_key.startswith(("ca:", "rt:")) else 0.0
        delta_h = max(-4.0, min(6.0, h_lit - h_ptr))
        exact_len = int(mech.split("_")[1]) if mech.startswith("exact_") else 0
        longer_exact = (exact_len > lit_order) and (lit_order <= 1) and (h_ptr < 1.5)
        oov_boost = 4.5 if ((lit_cnt == 0 and h_ptr < 2.5) or (longer_exact and not online)) else 0.0
        eff_base = base_odds if oov_boost == 0.0 else max(base_odds, -0.5)
        logit = max(-18.0, min(18.0, eff_base + slot_odds + oov_boost + 0.35 * delta_h))
        alpha = 1.0 / (1.0 + math.exp(-logit))
        self.op_time["mdl_bayes_gate"] += time.perf_counter() - t0
        self.op_calls["mdl_bayes_gate"] += 1
        return alpha

    def step_predict_and_update(self, b: int, update_model: bool, online_ev: bool, coherent: bool = False) -> float:
        ctx = bytes(self.history[-self.max_order:])

        t0 = time.perf_counter()
        if coherent:
            p_lit_full = self.lit.predict_full_dist(ctx)
            p_lit = max(float(p_lit_full[b]), 1e-12)
        else:
            p_lit_full = None
            p_lit = self.lit.predict_prob(ctx, b)
        self.op_time["ppmd_trie"] += time.perf_counter() - t0
        self.op_calls["ppmd_trie"] += 1

        ptr_dist, mech, slot_key, h_ptr = self._pointer_predict()
        if not ptr_dist:
            p_out = p_lit
        else:
            rem_n = max(1, 256 - len(ptr_dist))
            p_bg = 0.03 / rem_n
            p_ptr = ptr_dist.get(b, p_bg)
            alpha = self._compute_alpha(ctx, mech, slot_key, h_ptr, online=online_ev)
            if coherent and alpha > 1e-6 and p_lit_full is not None:
                t0 = time.perf_counter()
                p_p_arr = np.full(256, p_bg, dtype=np.float64)
                for k, v in ptr_dist.items():
                    p_p_arr[k] = v
                psi = math.sqrt(1.0 - alpha) * np.sqrt(p_lit_full) + math.sqrt(alpha) * np.sqrt(p_p_arr)
                sq = psi * psi
                p_out = max(float(sq[b] / np.sum(sq)), 1e-12)
                self.op_time["coherent_phase_mix"] += time.perf_counter() - t0
                self.op_calls["coherent_phase_mix"] += 1
            else:
                p_out = max((1.0 - alpha) * p_lit + alpha * p_ptr, 1e-12)

            # Bayesian evidence update
            if update_model or online_ev:
                ld = max(-4.0, min(4.0, math.log(max(p_ptr, 1e-9)) - math.log(max(p_lit, 1e-9))))
                if online_ev:
                    self.online_mech_odds[mech] = max(-6.0, min(6.0, self.online_mech_odds.get(mech, -1.0) + 0.08 * ld))
                if update_model:
                    self.mech_log_odds[mech] = max(-6.0, min(6.0, self.mech_log_odds.get(mech, -1.0) + 0.04 * ld))
                    if slot_key.startswith(("ca:", "rt:")):
                        self.slot_log_odds[slot_key] = max(-6.0, min(10.0, self.slot_log_odds.get(slot_key, 0.0) + 0.35 * ld))

        # Model & sliding-window updates
        pos = len(self.history)
        if update_model:
            t0 = time.perf_counter()
            self.lit.update(ctx, b)
            self.op_time["ppmd_trie"] += time.perf_counter() - t0

            t0 = time.perf_counter()
            for L in (4, 5, 6, 8, 10, 12):
                if pos >= L:
                    pat, rev = canonical_roles_stabilizer(self.history[pos - L:pos])
                    inv = {v: r for r, v in rev.items()}
                    if b in inv and (len(self.role_trans) < 8192 or pat in self.role_trans):
                        d = self.role_trans[pat]
                        r = inv[b]
                        d[r] = d.get(r, 0) + 1
            self.op_time["stabilizer_quotient"] += time.perf_counter() - t0

            t0 = time.perf_counter()
            if pos >= 6:
                dst_a = bytes(self.history[pos - 3:pos])
                lo = max(3, pos - 32)
                for p in range(pos - 4, lo - 1, -1):
                    if self.history[p] == b:
                        src_a = bytes(self.history[p - 3:p])
                        if src_a != dst_a and (len(self.cross_anchor) < 4096 or dst_a in self.cross_anchor):
                            d = self.cross_anchor[dst_a]
                            d[(src_a, 0)] = d.get((src_a, 0), 0) + 1
                        break
            self.op_time["cross_anchor"] += time.perf_counter() - t0

        t0 = time.perf_counter()
        self.history.append(b)
        for L in (2, 3, 4):
            if pos >= L:
                self.exact_anchor_idx[bytes(self.history[pos - L:pos])].append(pos)
        self.op_time["suffix_anchor"] += time.perf_counter() - t0
        return p_out


def run_gen16_profiling(data_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)
    corpora = load_corpora()
    log_lines = ["=== PROJECT OMEGA-H / H00-01: Real Gen-16 Per-Operator Profiling & Oracle Capture ==="]

    profile_rows = []
    oracles: Dict[str, Any] = {}

    for dom_name, (tr, te) in corpora.items():
        # Use full train & test slice (identical to Gen-16)
        m = ProfiledOmegaUQMGen16()
        tracemalloc.start()
        t0 = time.perf_counter()
        m.reset_stream_window()
        for b in tr:
            m.step_predict_and_update(b, update_model=True, online_ev=False, coherent=False)
        tr_ms = (time.perf_counter() - t0) * 1000.0
        _, tr_heap_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        tr_ops = {k: round(v * 1000.0, 2) for k, v in m.op_time.items()}
        tr_tot_op = sum(tr_ops.values())

        # Frozen evaluation (linear & coherent_phase_mix)
        m.reset_profiler()
        m.reset_stream_window()
        t0 = time.perf_counter()
        bits_lin = 0.0
        for b in te:
            p = m.step_predict_and_update(b, update_model=False, online_ev=False, coherent=False)
            bits_lin -= math.log2(p)
        fr_lin_ms = (time.perf_counter() - t0) * 1000.0
        bpc_lin = bits_lin / len(te)
        fr_lin_ops = {k: round(v * 1000.0, 2) for k, v in m.op_time.items()}

        # CoherentPhaseMix frozen evaluation
        m.reset_profiler()
        m.reset_stream_window()
        t0 = time.perf_counter()
        bits_coh = 0.0
        for b in te:
            p = m.step_predict_and_update(b, update_model=False, online_ev=False, coherent=True)
            bits_coh -= math.log2(p)
        fr_coh_ms = (time.perf_counter() - t0) * 1000.0
        bpc_coh = bits_coh / len(te)
        fr_coh_ops = {k: round(v * 1000.0, 2) for k, v in m.op_time.items()}

        vm_hwm_mb = round(read_vm_hwm_bytes() / 1e6, 2)
        log_lines.append(f"\n--- Domain: {dom_name} (train={len(tr)} B, test={len(te)} B, OS VmHWM={vm_hwm_mb} MB) ---")
        log_lines.append(f"  Train: {tr_ms:.1f} ms (heap peak {tr_heap_peak/1e6:.2f} MB) | Hotspots (ms): {tr_ops}")
        if tr_tot_op > 0:
            pcts = {k: f"{100.0 * v / tr_tot_op:.1f}%" for k, v in sorted(tr_ops.items(), key=lambda kv: -kv[1])}
            log_lines.append(f"  Train Hotspot Shares (MEASURED Python): {pcts}")
        log_lines.append(f"  Frozen Linear  : {bpc_lin:.4f} BPC ({fr_lin_ms:.1f} ms) | Hotspots (ms): {fr_lin_ops}")
        log_lines.append(f"  Frozen Coherent: {bpc_coh:.4f} BPC ({fr_coh_ms:.1f} ms, delta={bpc_coh-bpc_lin:+.4f}) | Hotspots (ms): {fr_coh_ops}")

        for phase, tot_ms, op_d, bpc_val in [
            ("train", tr_ms, tr_ops, -1.0),
            ("frozen_linear", fr_lin_ms, fr_lin_ops, bpc_lin),
            ("frozen_coherent", fr_coh_ms, fr_coh_ops, bpc_coh),
        ]:
            sum_op = max(sum(op_d.values()), 1e-6)
            for op_name in ("ppmd_trie", "stabilizer_quotient", "suffix_anchor", "cross_anchor", "mdl_bayes_gate", "coherent_phase_mix"):
                ms_v = op_d.get(op_name, 0.0)
                profile_rows.append({
                    "domain": dom_name,
                    "phase": phase,
                    "operator": op_name,
                    "op_ms": ms_v,
                    "share_pct": round(100.0 * ms_v / sum_op, 2),
                    "total_phase_ms": round(tot_ms, 2),
                    "bpc": round(bpc_val, 4),
                    "os_vm_hwm_mb": vm_hwm_mb,
                    "provenance": "MEASURED",
                })

        oracles[dom_name] = {
            "train_bytes": len(tr),
            "test_bytes": len(te),
            "frozen_linear_bpc": round(bpc_lin, 6),
            "frozen_coherent_bpc": round(bpc_coh, 6),
            "test_sha256": hashlib.sha256(te).hexdigest(),
        }

    # Conditional CNF Wide-Integer Workload Profiling
    cnf_profiles = []
    for fam, (c, n) in [
        ("Repeated_18v", gen_repeated_cnf(18, 42, 6)),
        ("LadderGrid_24v", gen_ladder_grid_cnf(24, 42)),
        ("Random3SAT_20v_Hard", gen_random_3sat(20, 42, ratio=4.26)),
    ]:
        t0 = time.perf_counter()
        bsqe = BSQESolver(max_cut=9)
        z = bsqe.count(c, n)
        ms_b = (time.perf_counter() - t0) * 1000.0
        t0 = time.perf_counter()
        tn = TensorNetworkCounter(max_rank=13)
        z_tn = tn.count(c, n)
        ms_t = (time.perf_counter() - t0) * 1000.0
        cnf_profiles.append({
            "family": fam,
            "n_vars": n,
            "m_clauses": len(c),
            "bsqe_ms": round(ms_b, 3),
            "bsqe_refused": bsqe.refused,
            "bsqe_count": z,
            "tn_ms": round(ms_t, 3),
            "tn_refused": tn.refused,
            "tn_count": z_tn,
            "max_signed_bits": bsqe.max_signed_bits,
        })
    oracles["conditional_cnf"] = cnf_profiles
    log_lines.append("\n[Conditional CNF Wide-Integer Exact Workloads (MEASURED Python)]")
    for r in cnf_profiles:
        log_lines.append(
            f"  {r['family']:20s}: BSQE={r['bsqe_ms']:6.2f}ms (refused={r['bsqe_refused']}, bits={r['max_signed_bits']}) | "
            f"TensorNet={r['tn_ms']:6.2f}ms (refused={r['tn_refused']})"
        )

    with open(os.path.join(data_dir, "gen16_hotspot_profile.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(profile_rows[0].keys()))
        w.writeheader()
        w.writerows(profile_rows)

    with open(os.path.join(data_dir, "gen16_oracles.json"), "w", encoding="utf-8") as f:
        json.dump(oracles, f, indent=2, ensure_ascii=False)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return {"oracles": oracles, "profile_rows": profile_rows}


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_gen16_profiling(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "gen16_hotspot_profile.log"),
    )
