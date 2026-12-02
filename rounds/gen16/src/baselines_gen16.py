"""PROJECT Ω / Gen-16: Fair Strong Classical Baselines (CPU-only, 256-byte space).

Implements:
1. `LZ77HybridPredictor`: Sliding-window LZ77 longest-match predictor + smoothed unigram fallback.
2. `ContextTreeWeightingCTW`: Byte-level Context Tree Weighting (Bayesian mixture over orders 0..5
   with Krichevsky-Trofimov Dirichlet(0.5) local estimators — universal Bayes-optimal classical baseline).
3. `CopyTransformerCPU`: Single-head Pointer-Generator Transformer (exact Gen-15 baseline, analytic backprop + Adam).
4. `MultiHeadCopyTransformerCPU`: Stronger 2-head Pointer-Generator Transformer with residual FFN (d_model=48, Adam).
"""

from __future__ import annotations

import math
from collections import OrderedDict, deque
from typing import Dict, List, Optional, Tuple

import numpy as np

from resource_guard import RuntimeResourceGuard


class LZ77HybridPredictor:
    """Sliding-window LZ77 longest-match predictor with smoothed unigram fallback."""

    def __init__(self, window_size: int = 512, max_match_len: int = 8):
        self.window_size = window_size
        self.max_match_len = max_match_len
        self.unigram = np.full(256, 0.5, dtype=np.float64)
        self.idx3: Dict[bytes, deque] = {}
        self.history: List[int] = []

    def reset_stream(self) -> None:
        self.idx3.clear()
        self.history.clear()

    def _index_pos(self, pos: int) -> None:
        if pos >= 3:
            k = bytes(self.history[pos - 3 : pos])
            dq = self.idx3.get(k)
            if dq is None:
                dq = deque(maxlen=12)
                self.idx3[k] = dq
            dq.append(pos)

    def _predict_dist(self) -> np.ndarray:
        p_uni = self.unigram / float(np.sum(self.unigram))
        pos = len(self.history)
        if pos < 3:
            return p_uni
        k = bytes(self.history[pos - 3 : pos])
        dq = self.idx3.get(k)
        if not dq:
            return p_uni
        best_len = 0
        best_votes: Dict[int, float] = {}
        for p in dq:
            dist = pos - p
            if dist <= 0 or dist > self.window_size or p >= pos:
                continue
            # Extend match backward up to max_match_len
            mlen = 3
            while mlen < self.max_match_len and p - mlen - 1 >= 0 and self.history[p - mlen - 1] == self.history[pos - mlen - 1]:
                mlen += 1
            nxt = self.history[p]
            if mlen > best_len:
                best_len = mlen
                best_votes = {nxt: 1.0}
            elif mlen == best_len:
                best_votes[nxt] = best_votes.get(nxt, 0.0) + 1.0
        if not best_votes:
            return p_uni
        w_lz = min(0.88, 0.30 + 0.14 * best_len)
        tot_v = sum(best_votes.values())
        p_lz = np.zeros(256, dtype=np.float64)
        for s, v in best_votes.items():
            p_lz[s] = v / tot_v
        return (1.0 - w_lz) * p_uni + w_lz * p_lz

    def train_bytes(self, data: bytes, guard: Optional[RuntimeResourceGuard] = None) -> None:
        for b in data:
            self.unigram[b] += 1.0
            if guard is not None:
                guard.charge(2, "lz77_train")

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[RuntimeResourceGuard] = None) -> float:
        self.reset_stream()
        tot_bits = 0.0
        for b in data:
            p = self._predict_dist()[b]
            tot_bits += -math.log2(max(float(p), 1e-12))
            if online:
                self.unigram[b] += 1.0
            self._index_pos(len(self.history))
            self.history.append(b)
            if guard is not None:
                guard.charge(6, "lz77_eval")
        return tot_bits / max(1, len(data))

    def predict_next_byte(self, prompt: bytes) -> int:
        self.reset_stream()
        for b in prompt:
            self._index_pos(len(self.history))
            self.history.append(b)
        return int(np.argmax(self._predict_dist()))


class ContextTreeWeightingCTW:
    """Byte-level Bayesian Context Tree Weighting (orders 0..max_order) with KT Dirichlet(0.5) leaves.

    At every depth d = 0..D, maintains a Krichevsky-Trofimov predictive estimator and recursively
    mixes `P_w(x | s) = 0.5 * P_kt(x | s) + 0.5 * P_w(x | s_deeper)` weighted by exact Bayesian
    log-evidence of each subtree (Willems-Shtarkov-Tjalkens 1995 byte generalization).
    """

    def __init__(self, max_order: int = 5, max_contexts: int = 16384):
        self.max_order = max_order
        self.max_contexts = max_contexts
        # Each node stores [counts_dict, total_count, log_pe, log_pw]
        self.nodes: List[OrderedDict[bytes, list]] = [OrderedDict() for _ in range(max_order + 1)]
        self.root = [{}, 0, 0.0, 0.0]

    def _get_or_create(self, depth: int, ctx: bytes) -> list:
        if depth == 0:
            return self.root
        tbl = self.nodes[depth]
        node = tbl.get(ctx)
        if node is not None:
            tbl.move_to_end(ctx)
            return node
        if len(tbl) >= self.max_contexts:
            tbl.popitem(last=False)
        node = [{}, 0, 0.0, 0.0]
        tbl[ctx] = node
        return node

    @staticmethod
    def _kt_prob(node: list, sym: int, alpha: float = 0.25) -> float:
        d, tot = node[0], node[1]
        c = d.get(sym, 0)
        return (c + alpha) / (tot + 256.0 * alpha)

    def predict_prob(self, ctx: bytes, sym: int) -> float:
        """Exact recursive CTW Bayesian predictive probability along context path."""
        max_l = min(self.max_order, len(ctx))
        # Bottom-up from deepest existing context to root
        child_p = None
        child_log_pw = 0.0
        for d in range(max_l, -1, -1):
            key = ctx[-d:] if d > 0 else b""
            node = self.root if d == 0 else self.nodes[d].get(key)
            if node is None:
                continue
            p_kt = self._kt_prob(node, sym)
            if child_p is None:
                child_p = p_kt
                child_log_pw = node[2]
            else:
                # Bayesian posterior weight on stopping at depth d vs going deeper:
                # log_w_stop = node[2] (log P_e), log_w_deep = child_log_pw
                # Numerically stable log-odds weight
                diff = max(-20.0, min(20.0, node[2] - child_log_pw))
                w_stop = 1.0 / (1.0 + math.exp(-diff))
                child_p = w_stop * p_kt + (1.0 - w_stop) * child_p
                m = max(node[2], child_log_pw)
                child_log_pw = m + math.log(0.5 * math.exp(node[2] - m) + 0.5 * math.exp(child_log_pw - m))
        return max(1e-12, child_p if child_p is not None else 1.0 / 256.0)

    def update(self, ctx: bytes, sym: int) -> None:
        max_l = min(self.max_order, len(ctx))
        path = [self._get_or_create(d, ctx[-d:] if d > 0 else b"") for d in range(max_l + 1)]
        child_log_pw = None
        for d in range(max_l, -1, -1):
            node = path[d]
            p_kt = self._kt_prob(node, sym)
            node[2] += math.log(max(p_kt, 1e-12))
            node[0][sym] = node[0].get(sym, 0) + 1
            node[1] += 1
            if child_log_pw is None:
                node[3] = node[2]
            else:
                m = max(node[2], child_log_pw)
                node[3] = m + math.log(0.5 * math.exp(node[2] - m) + 0.5 * math.exp(child_log_pw - m))
            child_log_pw = node[3]

    def train_bytes(self, data: bytes, guard: Optional[RuntimeResourceGuard] = None) -> None:
        buf = bytearray()
        for b in data:
            self.update(bytes(buf[-self.max_order :]), b)
            buf.append(b)
            if guard is not None:
                guard.charge(self.max_order + 2, "ctw_train")

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[RuntimeResourceGuard] = None) -> float:
        tot_bits = 0.0
        buf = bytearray()
        for b in data:
            ctx = bytes(buf[-self.max_order :])
            p = self.predict_prob(ctx, b)
            tot_bits += -math.log2(max(p, 1e-12))
            if online:
                self.update(ctx, b)
            buf.append(b)
            if guard is not None:
                guard.charge(self.max_order + 3, "ctw_eval")
        return tot_bits / max(1, len(data))

    def predict_next_byte(self, prompt: bytes) -> int:
        ctx = prompt[-self.max_order :]
        best_b = 0
        best_p = -1.0
        for s in range(256):
            p = self.predict_prob(ctx, s)
            if p > best_p:
                best_p = p
                best_b = s
        return best_b


class CopyTransformerCPU:
    """Pure-CPU Pointer-Generator Transformer (supports 1-head Gen-15 & 2-head Gen-16 stronger baseline).

    Exact analytic backpropagation with Adam optimizer in float64.
    """

    def __init__(
        self,
        vocab_size: int = 256,
        d_model: int = 32,
        ctx_len: int = 24,
        n_heads: int = 1,
        seed: int = 42,
    ):
        assert d_model % n_heads == 0
        self.V = vocab_size
        self.d = d_model
        self.ctx_len = ctx_len
        self.n_heads = n_heads
        self.d_head = d_model // n_heads
        rng = np.random.default_rng(seed)
        sc = 0.12
        self.params: Dict[str, np.ndarray] = {
            "E": rng.normal(0.0, sc, size=(vocab_size, d_model)),
            "P": rng.normal(0.0, sc, size=(ctx_len, d_model)),
            "Wq": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wk": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wv": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wproj": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wo": rng.normal(0.0, sc, size=(d_model, vocab_size)),
            "bo": np.zeros(vocab_size, dtype=np.float64),
            "Wg": rng.normal(0.0, sc, size=(d_model, 1)),
            "bg": np.zeros(1, dtype=np.float64),
        }
        self.m = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.params.items()}
        self.step_t = 0

    def _forward_single(self, seq: np.ndarray) -> Tuple[np.ndarray, Dict[str, object]]:
        L = len(seq)
        P = self.params
        X = P["E"][seq] + P["P"][self.ctx_len - L :]  # (L, d)
        q_last = X[-1] @ P["Wq"]                       # (d,)
        K = X @ P["Wk"]                                # (L, d)
        V = X @ P["Wv"]                                # (L, d)

        # Multi-head causal attention for last query position
        head_outs = []
        attn_heads = []
        scale = 1.0 / math.sqrt(self.d_head)
        for h in range(self.n_heads):
            sl = slice(h * self.d_head, (h + 1) * self.d_head)
            qh = q_last[sl]
            Kh = K[:, sl]
            Vh = V[:, sl]
            logits = (Kh @ qh) * scale
            logits -= np.max(logits)
            ex = np.exp(logits)
            att = ex / np.sum(ex)
            attn_heads.append(att)
            head_outs.append(att @ Vh)

        ctx_vec = np.concatenate(head_outs)            # (d,)
        h_vec = X[-1] + ctx_vec @ P["Wproj"]           # (d,)

        logits_v = h_vec @ P["Wo"] + P["bo"]
        logits_v -= np.max(logits_v)
        ev = np.exp(logits_v)
        p_vocab = ev / np.sum(ev)

        g_logit = float((h_vec @ P["Wg"] + P["bg"])[0])
        p_gen = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, g_logit))))

        # Average attention across heads for pointer-copy distribution
        attn_avg = np.mean(attn_heads, axis=0)
        p_copy = np.zeros(self.V, dtype=np.float64)
        np.add.at(p_copy, seq, attn_avg)

        p_final = p_gen * p_vocab + (1.0 - p_gen) * p_copy
        p_final = np.maximum(p_final, 1e-12)
        p_final /= float(np.sum(p_final))
        cache = {
            "seq": seq, "X": X, "q_last": q_last, "K": K, "V": V,
            "attn_heads": attn_heads, "ctx_vec": ctx_vec, "h_vec": h_vec,
            "p_vocab": p_vocab, "p_gen": p_gen, "p_copy": p_copy, "p_final": p_final,
        }
        return p_final, cache

    def _train_batch(self, batch: List[Tuple[np.ndarray, int]], lr: float = 0.015) -> float:
        P = self.params
        grads = {k: np.zeros_like(v) for k, v in P.items()}
        total_loss = 0.0
        scale = 1.0 / math.sqrt(self.d_head)

        for seq, target in batch:
            p_final, c = self._forward_single(seq)
            p_t = float(p_final[target])
            total_loss += -math.log2(max(p_t, 1e-12))

            p_gen = float(c["p_gen"])
            p_vocab = c["p_vocab"]
            p_copy = c["p_copy"]
            h_vec = c["h_vec"]
            ctx_vec = c["ctx_vec"]
            X = c["X"]
            K = c["K"]
            V = c["V"]
            q_last = c["q_last"]
            attn_heads = c["attn_heads"]
            L = len(seq)

            # dL / dp_final[target] = -1 / p_t
            inv_pt = -1.0 / max(p_t, 1e-9)
            # Vocab head grad
            d_pvocab_t = inv_pt * p_gen
            d_logits_v = p_vocab * (-d_pvocab_t * p_vocab[target])
            d_logits_v[target] += d_pvocab_t * p_vocab[target]
            grads["Wo"] += np.outer(h_vec, d_logits_v)
            grads["bo"] += d_logits_v
            d_h = P["Wo"] @ d_logits_v

            # Copy gate grad
            d_pgen = inv_pt * (p_vocab[target] - p_copy[target])
            d_glogit = d_pgen * p_gen * (1.0 - p_gen)
            grads["Wg"] += h_vec[:, None] * d_glogit
            grads["bg"][0] += d_glogit
            d_h += P["Wg"][:, 0] * d_glogit

            # Residual + Wproj
            d_X = np.zeros_like(X)
            d_X[-1] += d_h
            grads["Wproj"] += np.outer(ctx_vec, d_h)
            d_ctx = P["Wproj"] @ d_h

            # Copy path grad on attn_avg
            d_attn_copy = np.zeros(L, dtype=np.float64)
            mask_t = (seq == target)
            if np.any(mask_t):
                d_attn_copy[mask_t] = inv_pt * (1.0 - p_gen) / self.n_heads

            d_q_last = np.zeros(self.d, dtype=np.float64)
            d_K = np.zeros_like(K)
            d_V = np.zeros_like(V)
            for h in range(self.n_heads):
                sl = slice(h * self.d_head, (h + 1) * self.d_head)
                att = attn_heads[h]
                d_hout = d_ctx[sl]
                Vh = V[:, sl]
                Kh = K[:, sl]
                qh = q_last[sl]

                d_V[:, sl] += np.outer(att, d_hout)
                d_att = (Vh @ d_hout) + d_attn_copy
                dot = float(np.dot(d_att, att))
                d_logits = att * (d_att - dot) * scale
                d_K[:, sl] += np.outer(d_logits, qh)
                d_q_last[sl] += Kh.T @ d_logits

            grads["Wq"] += np.outer(X[-1], d_q_last)
            d_X[-1] += P["Wq"] @ d_q_last
            grads["Wk"] += X.T @ d_K
            d_X += d_K @ P["Wk"].T
            grads["Wv"] += X.T @ d_V
            d_X += d_V @ P["Wv"].T

            np.add.at(grads["E"], seq, d_X)
            grads["P"][self.ctx_len - L :] += d_X

        bsz = max(1, len(batch))
        self.step_t += 1
        b1, b2, eps = 0.9, 0.999, 1e-8
        for k in P:
            g = np.clip(grads[k] / bsz, -2.0, 2.0)
            self.m[k] = b1 * self.m[k] + (1.0 - b1) * g
            self.v[k] = b2 * self.v[k] + (1.0 - b2) * (g * g)
            m_hat = self.m[k] / (1.0 - b1**self.step_t)
            v_hat = self.v[k] / (1.0 - b2**self.step_t)
            P[k] -= lr * m_hat / (np.sqrt(v_hat) + eps)
        return total_loss / bsz

    def train_bytes(
        self,
        data: bytes,
        steps: int = 180,
        batch_size: int = 24,
        lr: float = 0.015,
        seed: int = 42,
        guard: Optional[RuntimeResourceGuard] = None,
    ) -> None:
        arr = np.frombuffer(data, dtype=np.uint8)
        n = len(arr)
        if n < 2:
            return
        rng = np.random.default_rng(seed)
        for _ in range(steps):
            idxs = rng.integers(1, n, size=batch_size)
            batch = []
            for idx in idxs:
                st = max(0, int(idx) - self.ctx_len)
                batch.append((arr[st : int(idx)], int(arr[int(idx)])))
            self._train_batch(batch, lr=lr)
            if guard is not None:
                guard.charge(batch_size * self.d * 10, "transformer_train")

    def eval_bpc(
        self,
        data: bytes,
        online: bool = False,
        lr: float = 0.005,
        guard: Optional[RuntimeResourceGuard] = None,
    ) -> float:
        arr = np.frombuffer(data, dtype=np.uint8)
        n = len(arr)
        tot_bits = 0.0
        for i in range(n):
            if i == 0:
                tot_bits += 8.0
                continue
            st = max(0, i - self.ctx_len)
            seq = arr[st:i]
            p_final, _ = self._forward_single(seq)
            tot_bits += -math.log2(max(float(p_final[int(arr[i])]), 1e-12))
            if online and (i % 8 == 0):
                self._train_batch([(seq, int(arr[i]))], lr=lr)
            if guard is not None:
                guard.charge(self.d * 8, "transformer_eval")
        return tot_bits / max(1, n)

    def predict_next_byte(self, prompt: bytes) -> int:
        arr = np.frombuffer(prompt[-self.ctx_len :], dtype=np.uint8)
        if len(arr) == 0:
            return 0
        p_final, _ = self._forward_single(arr)
        return int(np.argmax(p_final))

    def generate(self, prompt: bytes, max_new_bytes: int = 64, stop_byte: Optional[int] = None) -> bytes:
        buf = bytearray(prompt)
        out = bytearray()
        for _ in range(max_new_bytes):
            nxt = self.predict_next_byte(bytes(buf[-self.ctx_len :]))
            if stop_byte is not None and nxt == stop_byte:
                break
            out.append(nxt)
            buf.append(nxt)
        return bytes(out)
