"""
PROJECT OMEGA-H / H00-03:
Exact Gen-18 Python Reference Oracle (commit 67519935275943cb5d545302cdbb9c1102ef1044).
Replaces H00-02's legacy Gen-16 reference with exact Gen-18 semantics:
  - FastStrongPPMD (order=5, max_contexts=16384, Update Exclusion, Method D)
  - BoundedATQ (max_window=512, max_edges=256, ambiguity detection & honest abstention)
  - CausalSpanMemory / CASM (max_spans=64, max_bindings=2048, >=0.35 bind ratio, autonomous term)
  - OmegaUQMGen18 (#0 CASM -> #1 ATQ -> #2 Stabilizer -> #3 Exact Anchor -> #4 Fallback)
  - Exact Sparse CoherentPhaseMix (Bhattacharyya coefficient identity)
  - Deterministic FNV-1a 64-bit hashing shared identically with C++17 v2.0
"""

from __future__ import annotations

import math
from collections import OrderedDict, deque
from typing import Dict, List, Optional, Tuple

import numpy as np


def _is_var_byte(b: int) -> bool:
    return (65 <= b <= 90) or (97 <= b <= 122) or (48 <= b <= 57) or (b == 95)


def _is_clause_break(b: int) -> bool:
    return b in (59, 44, 10, 124)  # ';', ',', '\n', '|'


def fnv1a_bytes(data: bytes, seed: int = 1469598103934665603) -> int:
    h = seed & 0xFFFFFFFFFFFFFFFF
    for b in data:
        h ^= b
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h if h != 0 else 1


def stabilizer_role_hash_py(sub: List[int], L: int) -> Tuple[int, List[int]]:
    rev_byte: List[int] = []
    h = (L * 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    for b in sub:
        if not _is_var_byte(b):
            tok = (-1 - b) & 0xFFFF
        else:
            if b in rev_byte:
                r = rev_byte.index(b)
            else:
                r = len(rev_byte)
                rev_byte.append(b)
            tok = r & 0xFFFF
        h ^= tok
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return (h if h != 0 else 1), rev_byte


class FastStrongPPMDGen18:
    def __init__(self, max_order: int = 5, max_contexts: int = 16384):
        self.max_order = max_order
        self.max_contexts = max_contexts
        self.tables: List[OrderedDict[int, Dict[int, int]]] = [OrderedDict() for _ in range(max_order + 1)]
        self.unigram = [0] * 256
        self.total_u = 0

    def update(self, hist: List[int], pos: int, sym: int) -> None:
        self.unigram[sym] += 1
        self.total_u += 1
        max_l = min(self.max_order, pos)
        for L in range(max_l, 0, -1):
            key = fnv1a_bytes(bytes(hist[pos - L:pos]))
            tbl = self.tables[L]
            d = tbl.get(key)
            if d is None:
                if len(tbl) >= self.max_contexts:
                    tbl.popitem(last=False)
                d = {}
                tbl[key] = d
            else:
                tbl.move_to_end(key)
            existed = sym in d
            d[sym] = d.get(sym, 0) + 1
            if existed:
                break

    def predict_dist(self, hist: List[int], pos: int) -> Tuple[np.ndarray, float, int, int]:
        dist = np.zeros(256, dtype=np.float64)
        excluded = [False] * 256
        n_excl = 0
        rem_mass = 1.0
        out_ent, out_cnt, out_order = 7.8, 0, 0
        ent_set = False

        max_l = min(self.max_order, pos)
        for L in range(max_l, 0, -1):
            key = fnv1a_bytes(bytes(hist[pos - L:pos]))
            d = self.tables[L].get(key)
            if not d:
                continue
            c_tot = 0
            u_cnt = 0
            for s, cnt in d.items():
                if not excluded[s]:
                    c_tot += cnt
                    u_cnt += 1
            if c_tot == 0:
                continue
            if not ent_set:
                ent_set = True
                out_cnt = c_tot
                out_order = L
                inv_t = 1.0 / c_tot
                e = 0.0
                for s, cnt in d.items():
                    if not excluded[s]:
                        ps = max((cnt - 0.5) * inv_t, 1e-9)
                        e -= ps * math.log2(ps)
                esc_p = (0.5 * u_cnt) * inv_t
                if u_cnt < 256:
                    e += esc_p * math.log2(max(2, 256 - u_cnt)) * 0.25
                out_ent = min(8.0, e)

            scale = rem_mass / c_tot
            for s, cnt in d.items():
                if not excluded[s]:
                    dist[s] += (cnt - 0.5) * scale
                    excluded[s] = True
                    n_excl += 1
            rem_mass *= (0.5 * u_cnt) / c_tot
            if rem_mass < 1e-12:
                break

        u_tot = sum(self.unigram[s] for s in range(256) if not excluded[s] and self.unigram[s] > 0)
        u_dist = sum(1 for s in range(256) if not excluded[s] and self.unigram[s] > 0)
        if u_tot > 0 and rem_mass > 1e-12:
            scale = rem_mass / u_tot
            for s in range(256):
                if not excluded[s] and self.unigram[s] > 0:
                    dist[s] += (self.unigram[s] - 0.5) * scale
                    excluded[s] = True
                    n_excl += 1
            rem_mass *= (0.5 * u_dist) / u_tot

        rem_n = max(1, 256 - n_excl)
        bg = rem_mass / rem_n
        for s in range(256):
            if not excluded[s]:
                dist[s] += bg
            if dist[s] < 1e-12:
                dist[s] = 1e-12
        dist /= float(np.sum(dist))
        return dist, out_ent, out_cnt, out_order


class BoundedATQGen18:
    def __init__(self, max_window: int = 512, max_edges: int = 256):
        self.max_window = max_window
        self.max_edges = min(max_edges, max_window)
        self.edges: OrderedDict[int, Tuple[bytes, int, bool]] = OrderedDict()
        self.step_pos = 0
        self.cur_tok = bytearray()
        self.prev_tok = b""
        self.prev_sep = -1

    def reset_episode(self) -> None:
        self.edges.clear()
        self.step_pos = 0
        self.cur_tok.clear()
        self.prev_tok = b""
        self.prev_sep = -1

    @staticmethod
    def _make_key(sep: int, src: bytes) -> int:
        return fnv1a_bytes(src, 0x9E3779B97F4A7C15 ^ sep)

    def _prune(self) -> None:
        while self.edges:
            k, (_, epos, _) = next(iter(self.edges.items()))
            if epos < self.step_pos - self.max_window or len(self.edges) > self.max_edges:
                self.edges.pop(k)
            else:
                break

    def step(self, b: int) -> None:
        self.step_pos += 1
        if b == 10:
            self.reset_episode()
            return
        if _is_var_byte(b):
            if len(self.cur_tok) < 32:
                self.cur_tok.append(b)
            return
        if self.cur_tok:
            tok = bytes(self.cur_tok)
            if self.prev_tok and self.prev_sep >= 0 and not _is_clause_break(self.prev_sep):
                k = self._make_key(self.prev_sep, self.prev_tok)
                if k in self.edges:
                    old_dst, old_pos, old_amb = self.edges[k]
                    if old_pos >= self.step_pos - self.max_window and old_dst != tok:
                        self.edges[k] = (old_dst, self.step_pos, True)
                    elif not old_amb:
                        self.edges[k] = (tok, self.step_pos, False)
                    else:
                        self.edges[k] = (old_dst, self.step_pos, True)
                    self.edges.move_to_end(k)
                else:
                    self.edges[k] = (tok, self.step_pos, False)
                self._prune()
            if _is_clause_break(b):
                self.prev_tok = b""
                self.prev_sep = -1
            else:
                self.prev_tok = tok
                self.prev_sep = b
            self.cur_tok.clear()
        else:
            if _is_clause_break(b):
                self.prev_tok = b""
                self.prev_sep = -1
            else:
                self.prev_sep = b

    def query(self) -> Tuple[int, Optional[int], float]:
        """Returns (status: 0 none / 1 hit / -1 ambig_abstain, pred_byte, score)."""
        if not self.prev_tok or self.prev_sep < 0 or _is_clause_break(self.prev_sep):
            return 0, None, 0.0
        k = self._make_key(self.prev_sep, self.prev_tok)
        ev = self.edges.get(k)
        if ev is None:
            return 0, None, 0.0
        dst, epos, amb = ev
        if epos < self.step_pos - self.max_window:
            return 0, None, 0.0
        if amb:
            return -1, None, 0.0
        if not dst:
            return 0, None, 0.0
        pref = bytes(self.cur_tok)
        if not pref:
            return 1, dst[0], 100.0
        if len(pref) < len(dst) and dst.startswith(pref):
            return 1, dst[len(pref)], 100.0
        if pref == dst:
            nk = self._make_key(self.prev_sep, dst)
            nev = self.edges.get(nk)
            if nev is not None and not nev[2] and nev[1] >= self.step_pos - self.max_window:
                return 1, self.prev_sep, 90.0
        return 0, None, 0.0


class CausalSpanMemoryGen18:
    def __init__(self, max_spans: int = 64, max_bindings: int = 2048):
        self.max_spans = max_spans
        self.max_bindings = max_bindings
        self.span_bind: OrderedDict[int, Dict[int, int]] = OrderedDict()
        self.span_term: OrderedDict[int, Dict[int, int]] = OrderedDict()
        self.ep_spans: deque = deque(maxlen=max_spans)
        self.ep_by_anchor: Dict[int, bytes] = {}
        self.in_span = False
        self.cur_anchor: Optional[int] = None
        self.cur_span = bytearray()

    @staticmethod
    def _pack3(seq: List[int]) -> int:
        return (seq[0] << 16) | (seq[1] << 8) | seq[2]

    def reset_episode(self) -> None:
        self.ep_spans.clear()
        self.ep_by_anchor.clear()
        self.in_span = False
        self.cur_anchor = None
        self.cur_span.clear()

    def _touch(self, tbl: OrderedDict, key: int) -> Dict[int, int]:
        d = tbl.get(key)
        if d is None:
            if len(tbl) >= self.max_bindings:
                tbl.popitem(last=False)
            d = {}
            tbl[key] = d
        else:
            tbl.move_to_end(key)
        return d

    def _commit(self, term_b: int, learn: bool) -> None:
        if not self.in_span or not self.cur_span:
            self.in_span = False
            self.cur_span.clear()
            return
        if self.cur_anchor is not None:
            sp = bytes(self.cur_span)
            if learn and len(sp) >= 2:
                for prev_a, prev_s in reversed(self.ep_spans):
                    if prev_s == sp and prev_a != self.cur_anchor:
                        bd = self._touch(self.span_bind, self.cur_anchor)
                        bd[prev_a] = bd.get(prev_a, 0) + 1
                        td = self._touch(self.span_term, self.cur_anchor)
                        td[term_b] = td.get(term_b, 0) + 1
                        break
            self.ep_spans.append((self.cur_anchor, sp))
            self.ep_by_anchor[self.cur_anchor] = sp
        self.in_span = False
        self.cur_span.clear()
        self.cur_anchor = None

    def step(self, b: int, hist: List[int], learn: bool) -> None:
        if b == 10:
            self._commit(b, learn)
            self.reset_episode()
            return
        if _is_var_byte(b):
            if not self.in_span:
                self.in_span = True
                self.cur_span.clear()
                self.cur_anchor = self._pack3(hist[-3:]) if len(hist) >= 3 else None
            if len(self.cur_span) < 32:
                self.cur_span.append(b)
        else:
            self._commit(b, learn)

    def query(self, hist: List[int]) -> Optional[Tuple[int, float, int]]:
        if self.in_span and self.cur_anchor is not None:
            dst_a = self.cur_anchor
            pref = bytes(self.cur_span)
        elif not self.in_span and len(hist) >= 3:
            dst_a = self._pack3(hist[-3:])
            pref = b""
        else:
            return None

        bd = self.span_bind.get(dst_a)
        if not bd:
            return None
        tot = sum(bd.values())
        best_src, best_cnt = min(bd.items(), key=lambda kv: (-kv[1], kv[0]))
        if tot == 0 or (best_cnt / tot) < 0.35:
            return None
        src_span = self.ep_by_anchor.get(best_src)
        if not src_span:
            return None
        slot_k = 0x5342000000000000 | dst_a
        if len(pref) < len(src_span) and src_span.startswith(pref):
            return src_span[len(pref)], 100.0, slot_k
        if pref == src_span:
            td = self.span_term.get(dst_a)
            if td:
                best_tb = min(td.items(), key=lambda kv: (-kv[1], kv[0]))[0]
                return best_tb, 80.0, slot_k
        return None


class OmegaUQMGen18Oracle:
    """Exact Gen-18 Python Oracle matching C++17 OmegaV2Engine step-for-step."""

    def __init__(self, max_order: int = 5, max_contexts: int = 16384, window_size: int = 512,
                 use_atq: bool = True, use_casm: bool = True):
        self.max_order = max_order
        self.window_size = window_size
        self.use_atq = use_atq
        self.use_casm = use_casm
        self.lit = FastStrongPPMDGen18(max_order=max_order, max_contexts=max_contexts)
        self.role_trans: OrderedDict[int, Dict[int, int]] = OrderedDict()
        self.casm = CausalSpanMemoryGen18(max_spans=64, max_bindings=2048)
        self.atq = BoundedATQGen18(max_window=window_size, max_edges=256)
        self.exact_anchor: OrderedDict[int, deque] = OrderedDict()
        self.mech_log_odds = {
            "casm_span": 1.2, "atq_graph": 1.2,
            "exact_4": -0.5, "exact_3": -1.0, "exact_2": -2.2, "role_trans": -0.8,
        }
        self.slot_log_odds: Dict[int, float] = {}
        self.online_mech_odds = dict(self.mech_log_odds)
        self.history: List[int] = []

    def reset_stream(self) -> None:
        self.history.clear()
        self.exact_anchor.clear()
        self.atq.reset_episode()
        self.casm.reset_episode()
        self.online_mech_odds = dict(self.mech_log_odds)

    def _pointer_predict(self):
        h = self.history
        pos = len(h)
        scores: Dict[int, float] = {}
        mech = "none"
        slot_key: Optional[int] = None
        ambig_abstain = False

        if self.use_casm:
            cq = self.casm.query(h)
            if cq is not None:
                cb, csc, csk = cq
                scores[cb] = csc
                mech = "casm_span"
                slot_key = csk

        if mech == "none" and self.use_atq:
            st_q, ab, asc = self.atq.query()
            if st_q == -1:
                return {}, "none", None, 8.0, True
            if st_q == 1 and ab is not None:
                scores[ab] = asc
                mech = "atq_graph"

        rt_scores: Dict[int, float] = {}
        rt_len = 0
        rt_sk = 0
        if mech == "none":
            for L in (12, 10, 8, 6, 4):
                if pos >= L:
                    rk, rev = stabilizer_role_hash_py(h[pos - L:pos], L)
                    d = self.role_trans.get(rk)
                    if d:
                        tot = sum(d.values())
                        w_base = 2.5 ** (L - 2)
                        for rid, cnt in d.items():
                            if rid < len(rev):
                                rt_scores[rev[rid]] = w_base * (cnt / tot)
                        if rt_scores:
                            rt_len = L
                            rt_sk = 0x5254000000000000 | (rk & 0xFFFFFFFF)
                            break
            if rt_scores and rt_len >= 6 and self.slot_log_odds.get(rt_sk, 0.0) > 0.8:
                scores = rt_scores
                mech = "role_trans"
                slot_key = rt_sk

        if mech == "none":
            for L in (4, 3, 2):
                if pos >= L:
                    k = fnv1a_bytes(bytes(h[pos - L:pos]))
                    ps = self.exact_anchor.get(k)
                    if ps:
                        base_w = 4.0 ** L
                        for p in ps:
                            if p < pos and (pos - p) <= self.window_size:
                                scores[h[p]] = scores.get(h[p], 0.0) + base_w / (1.0 + 0.005 * (pos - p))
                        if scores:
                            mech = f"exact_{L}"
                            break

        if mech == "none" and rt_scores:
            scores = rt_scores
            mech = "role_trans"
            slot_key = rt_sk

        if not scores:
            return {}, "none", None, 8.0, ambig_abstain

        tot_s = sum(scores.values())
        ptr_dist = {s: 0.97 * (v / tot_s) for s, v in scores.items()}
        rem_n = max(1, 256 - len(ptr_dist))
        q_bg = 0.03 / rem_n
        ent = -rem_n * q_bg * math.log2(q_bg) - sum(p * math.log2(p) for p in ptr_dist.values() if p > 1e-12)
        return ptr_dist, mech, slot_key, min(8.0, ent), ambig_abstain

    def predict_step(self, target_b: int, online: bool = False, coherent: bool = True, need_full: bool = False):
        p_lit, h_lit, lit_cnt, lit_order = self.lit.predict_dist(self.history, len(self.history))
        ptr_dist, mech, slot_key, h_ptr, ambig = self._pointer_predict()
        p_lit_t = float(p_lit[target_b])
        if mech == "none" or not ptr_dist:
            return p_lit_t, 0.0, mech, slot_key, p_lit_t, 1.0 / 256.0, ambig, (p_lit if need_full else None)

        rem_n = max(1, 256 - len(ptr_dist))
        q_bg = 0.03 / rem_n
        p_ptr_t = ptr_dist.get(target_b, q_bg)

        base_odds = (self.online_mech_odds if online else self.mech_log_odds)[mech]
        slot_odds = self.slot_log_odds.get(slot_key, 0.0) if slot_key is not None else 0.0
        delta_h = max(-4.0, min(6.0, h_lit - h_ptr))
        if mech in ("casm_span", "atq_graph"):
            boost = 4.5 if (lit_cnt == 0 or h_lit > 1.8) else 0.0
            logit = max(base_odds, 0.2) + slot_odds + boost + 0.40 * delta_h
        else:
            ex_len = int(mech.split("_")[1]) if mech.startswith("exact_") else 0
            longer_ex = (ex_len > lit_order) and (lit_order <= 1) and (h_ptr < 1.5)
            oov_boost = 4.5 if ((lit_cnt == 0 and h_ptr < 2.5) or (longer_ex and not online)) else 0.0
            eff_base = base_odds if oov_boost == 0.0 else max(base_odds, -0.5)
            logit = eff_base + slot_odds + oov_boost + 0.35 * delta_h
        alpha = 1.0 / (1.0 + math.exp(-max(-18.0, min(18.0, logit))))

        full_out = None
        if coherent and alpha > 1e-4:
            if not need_full:
                # Sparse Bhattacharyya CoherentPhaseMix
                sum_sqrt_l = float(np.sum(np.sqrt(p_lit)))
                sq_bg = math.sqrt(q_bg)
                bc = sq_bg * sum_sqrt_l + sum(
                    math.sqrt(float(p_lit[s])) * (math.sqrt(q) - sq_bg) for s, q in ptr_dist.items()
                )
                wc = 2.0 * math.sqrt(alpha * (1.0 - alpha))
                Z = 1.0 + wc * bc
                p_out = max(((1.0 - alpha) * p_lit_t + alpha * p_ptr_t + wc * math.sqrt(p_lit_t * p_ptr_t)) / Z, 1e-12)
            else:
                p_p = np.full(256, q_bg, dtype=np.float64)
                for s, q in ptr_dist.items():
                    p_p[s] = q
                psi = math.sqrt(1.0 - alpha) * np.sqrt(p_lit) + math.sqrt(alpha) * np.sqrt(p_p)
                sq = psi * psi
                full_out = np.maximum(sq / float(np.sum(sq)), 1e-12)
                p_out = float(full_out[target_b])
        else:
            p_out = max((1.0 - alpha) * p_lit_t + alpha * p_ptr_t, 1e-12)
            if need_full:
                p_p = np.full(256, q_bg, dtype=np.float64)
                for s, q in ptr_dist.items():
                    p_p[s] = q
                full_out = np.maximum((1.0 - alpha) * p_lit + alpha * p_p, 1e-12)

        return p_out, alpha, mech, slot_key, p_lit_t, p_ptr_t, ambig, full_out

    def advance(self, b: int, update_model: bool) -> None:
        pos = len(self.history)
        if update_model:
            self.lit.update(self.history, pos, b)
            for L in (4, 6, 8, 10, 12):
                if pos >= L:
                    rk, rev = stabilizer_role_hash_py(self.history[pos - L:pos], L)
                    if b in rev:
                        r = rev.index(b)
                        d = self.role_trans.get(rk)
                        if d is None:
                            if len(self.role_trans) >= 8192:
                                self.role_trans.popitem(last=False)
                            d = {}
                            self.role_trans[rk] = d
                        else:
                            self.role_trans.move_to_end(rk)
                        d[r] = d.get(r, 0) + 1
        if self.use_casm:
            self.casm.step(b, self.history, update_model)
        self.history.append(b)
        for L in (2, 3, 4):
            if pos >= L:
                k = fnv1a_bytes(bytes(self.history[pos - L:pos]))
                dq = self.exact_anchor.get(k)
                if dq is None:
                    if len(self.exact_anchor) >= max(1024, self.window_size * 8):
                        self.exact_anchor.popitem(last=False)
                    dq = deque(maxlen=8)
                    self.exact_anchor[k] = dq
                else:
                    self.exact_anchor.move_to_end(k)
                dq.append(pos)
        if self.use_atq:
            self.atq.step(b)

    def train_bytes(self, data: bytes) -> None:
        self.reset_stream()
        for b in data:
            _, _, mech, slot_key, pl, pp, _, _ = self.predict_step(b, online=False, coherent=False)
            if mech != "none":
                ld = max(-4.0, min(4.0, math.log(max(pp, 1e-9)) - math.log(max(pl, 1e-9))))
                self.mech_log_odds[mech] = max(-6.0, min(6.0, self.mech_log_odds[mech] + 0.04 * ld))
                if slot_key is not None and (len(self.slot_log_odds) < 8192 or slot_key in self.slot_log_odds):
                    self.slot_log_odds[slot_key] = max(-6.0, min(10.0, self.slot_log_odds.get(slot_key, 0.0) + 0.35 * ld))
            self.advance(b, update_model=True)

    def eval_bpc_with_probs(self, data: bytes, online: bool = False, coherent: bool = True) -> Tuple[float, List[float]]:
        self.reset_stream()
        probs = []
        bits = 0.0
        for b in data:
            p, _, mech, _, pl, pp, _, _ = self.predict_step(b, online=online, coherent=coherent)
            probs.append(p)
            bits -= math.log2(max(p, 1e-12))
            if online and mech != "none":
                ld = max(-4.0, min(4.0, math.log(max(pp, 1e-9)) - math.log(max(pl, 1e-9))))
                self.online_mech_odds[mech] = max(-6.0, min(6.0, self.online_mech_odds[mech] + 0.08 * ld))
            self.advance(b, update_model=online)
        return bits / max(1, len(data)), probs

    def rollout(self, prompt: bytes, max_len: int, coherent: bool = False, stop_byte: int = -1) -> Tuple[bytes, bool]:
        self.reset_stream()
        for b in prompt:
            self.advance(b, update_model=False)
        out = bytearray()
        abstained = False
        for _ in range(max_len):
            _, _, _, _, _, _, amb, full = self.predict_step(0, online=False, coherent=coherent, need_full=True)
            if amb:
                abstained = True
                break
            best_b = int(np.argmax(full))
            if stop_byte >= 0 and best_b == stop_byte:
                break
            out.append(best_b)
            self.advance(best_b, update_model=False)
        return bytes(out), abstained
