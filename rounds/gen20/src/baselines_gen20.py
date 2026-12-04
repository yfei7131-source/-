"""PROJECT Ω / Gen-18: Fair Strong Classical Baselines (CPU-only, 256-byte space).

Reuses verified Gen-17 strong baselines wired to Gen-18's `HardRuntimeGuard` and `BoundedATQ`:
1. `UntrainedGraphTemplateOracle` (zero-training explicit bounded graph + suffix copy)
2. `LZ77RetrievalBaseline`
3. `OptimizedCTW`
4. `ModernSmallTransformerCPU` (Pre-LN + 2-Head + SiLU FFN + Copy Gate, AdamW, float64)
"""

from __future__ import annotations

import math
from collections import OrderedDict, deque
from typing import Dict, List, Optional, Tuple

import numpy as np

from omega_lpm_gen20 import CycleSafeBoundedATQ as BoundedATQ
from resource_guard_gen20 import HardRuntimeGuard


class UntrainedGraphTemplateOracle:
    def __init__(self, window_size: int = 512):
        self.window_size = window_size
        self.atq = BoundedATQ(max_window=window_size, max_edges=256)
        self.idx: OrderedDict[bytes, deque] = OrderedDict()
        self.history: List[int] = []

    def train_bytes(self, data: bytes, guard: Optional[HardRuntimeGuard] = None) -> None:
        pass

    def _reset(self) -> None:
        self.atq.reset()
        self.idx.clear()
        self.history.clear()

    def _step(self, b: int) -> None:
        pos = len(self.history)
        for L in (4, 3, 2):
            if pos >= L:
                k = bytes(self.history[pos - L : pos])
                dq = self.idx.get(k)
                if dq is None:
                    if len(self.idx) >= 4096:
                        self.idx.popitem(last=False)
                    dq = deque(maxlen=6)
                    self.idx[k] = dq
                dq.append(pos)
        self.atq.step(b)
        self.history.append(b)

    def _predict_dist(self) -> Tuple[np.ndarray, bool]:
        p = np.full(256, 1.0 / 256.0, dtype=np.float64)
        sc, _, ambig = self.atq.query()
        if ambig:
            return p, True
        if sc:
            tot = sum(sc.values())
            p.fill(0.03 / max(1, 256 - len(sc)))
            for k, v in sc.items():
                p[k] = 0.97 * (v / tot)
            return p, False
        pos = len(self.history)
        for L in (4, 3, 2):
            if pos >= L:
                dq = self.idx.get(bytes(self.history[pos - L : pos]))
                if dq:
                    nxt = self.history[dq[-1]]
                    p.fill(0.05 / 255.0)
                    p[nxt] = 0.95
                    return p, False
        return p, False

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[HardRuntimeGuard] = None) -> float:
        self._reset()
        tot_bits = 0.0
        for b in data:
            if guard is not None:
                guard.charge(4, "untrained_eval")
            p, _ = self._predict_dist()
            tot_bits += -math.log2(max(float(p[b]), 1e-12))
            self._step(b)
        return tot_bits / max(1, len(data))

    def predict_next_byte(self, prompt: bytes) -> int:
        self._reset()
        for b in prompt:
            self._step(b)
        p, _ = self._predict_dist()
        return int(np.argmax(p))

    def generate(self, prompt: bytes, max_new_bytes: int = 64, abstain_on_ambig: bool = False) -> bytes:
        self._reset()
        for b in prompt:
            self._step(b)
        out = bytearray()
        for _ in range(max_new_bytes):
            p, ambig = self._predict_dist()
            if abstain_on_ambig and (ambig or float(np.max(p)) < 0.20):
                return b"<ABSTAIN>"
            nxt = int(np.argmax(p))
            out.append(nxt)
            self._step(nxt)
        return bytes(out)


class LZ77RetrievalBaseline:
    def __init__(self, window_size: int = 512, max_match_len: int = 12):
        self.window_size = window_size
        self.max_match_len = max_match_len
        self.unigram = np.full(256, 0.5, dtype=np.float64)
        self.idx3: OrderedDict[bytes, deque] = OrderedDict()
        self.history: List[int] = []

    def _reset(self) -> None:
        self.idx3.clear()
        self.history.clear()

    def _index_pos(self, pos: int) -> None:
        if pos >= 3:
            k = bytes(self.history[pos - 3 : pos])
            dq = self.idx3.get(k)
            if dq is None:
                if len(self.idx3) >= 4096:
                    self.idx3.popitem(last=False)
                dq = deque(maxlen=12)
                self.idx3[k] = dq
            dq.append(pos)

    def _predict_dist(self) -> np.ndarray:
        p_uni = self.unigram / float(self.unigram.sum())
        pos = len(self.history)
        if pos < 3:
            return p_uni
        dq = self.idx3.get(bytes(self.history[pos - 3 : pos]))
        if not dq:
            return p_uni
        best_len = 0
        votes: Dict[int, float] = {}
        for p in dq:
            dist = pos - p
            if dist <= 0 or dist > self.window_size or p >= pos:
                continue
            mlen = 3
            while mlen < self.max_match_len and p - mlen - 1 >= 0 and self.history[p - mlen - 1] == self.history[pos - mlen - 1]:
                mlen += 1
            nxt = self.history[p]
            if mlen > best_len:
                best_len = mlen
                votes = {nxt: 1.0}
            elif mlen == best_len:
                votes[nxt] = votes.get(nxt, 0.0) + 1.0
        if not votes:
            return p_uni
        w_lz = min(0.90, 0.30 + 0.14 * best_len)
        tot_v = sum(votes.values())
        p_lz = np.zeros(256, dtype=np.float64)
        for s, v in votes.items():
            p_lz[s] = v / tot_v
        return (1.0 - w_lz) * p_uni + w_lz * p_lz

    def train_bytes(self, data: bytes, guard: Optional[HardRuntimeGuard] = None) -> None:
        for b in data:
            if guard is not None:
                guard.charge(2, "lz77_train")
            self.unigram[b] += 1.0

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[HardRuntimeGuard] = None) -> float:
        self._reset()
        tot_bits = 0.0
        for b in data:
            if guard is not None:
                guard.charge(6, "lz77_eval")
            p = self._predict_dist()[b]
            tot_bits += -math.log2(max(float(p), 1e-12))
            if online:
                self.unigram[b] += 1.0
            self._index_pos(len(self.history))
            self.history.append(b)
        return tot_bits / max(1, len(data))

    def predict_next_byte(self, prompt: bytes) -> int:
        self._reset()
        for b in prompt:
            self._index_pos(len(self.history))
            self.history.append(b)
        return int(np.argmax(self._predict_dist()))

    def generate(self, prompt: bytes, max_new_bytes: int = 64, abstain_on_ambig: bool = False) -> bytes:
        self._reset()
        for b in prompt:
            self._index_pos(len(self.history))
            self.history.append(b)
        out = bytearray()
        for _ in range(max_new_bytes):
            nxt = int(np.argmax(self._predict_dist()))
            out.append(nxt)
            self._index_pos(len(self.history))
            self.history.append(nxt)
        return bytes(out)


class OptimizedCTW:
    def __init__(self, max_order: int = 5, max_contexts: int = 16384, alpha: float = 0.05):
        self.max_order = max_order
        self.max_contexts = max_contexts
        self.alpha = alpha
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

    def _kt_prob(self, node: list, sym: int) -> float:
        return (node[0].get(sym, 0) + self.alpha) / (node[1] + 256.0 * self.alpha)

    def predict_prob(self, ctx: bytes, sym: int) -> float:
        max_l = min(self.max_order, len(ctx))
        child_p = None
        child_log_pw = 0.0
        for d in range(max_l, -1, -1):
            node = self.root if d == 0 else self.nodes[d].get(ctx[-d:])
            if node is None:
                continue
            p_kt = self._kt_prob(node, sym)
            if child_p is None:
                child_p = p_kt
                child_log_pw = node[2]
            else:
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

    def train_bytes(self, data: bytes, guard: Optional[HardRuntimeGuard] = None) -> None:
        buf = bytearray()
        for b in data:
            if guard is not None:
                guard.charge(self.max_order + 2, "ctw_train")
            self.update(bytes(buf[-self.max_order :]), b)
            buf.append(b)

    def eval_bpc(self, data: bytes, online: bool = False, guard: Optional[HardRuntimeGuard] = None) -> float:
        tot_bits = 0.0
        buf = bytearray()
        for b in data:
            if guard is not None:
                guard.charge(self.max_order + 3, "ctw_eval")
            ctx = bytes(buf[-self.max_order :])
            p = self.predict_prob(ctx, b)
            tot_bits += -math.log2(max(p, 1e-12))
            if online:
                self.update(ctx, b)
            buf.append(b)
        return tot_bits / max(1, len(data))


def _ln_fwd(x: np.ndarray, eps: float = 1e-5) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    xc = x - np.mean(x, axis=-1, keepdims=True)
    inv_std = 1.0 / np.sqrt(np.mean(xc * xc, axis=-1, keepdims=True) + eps)
    return xc * inv_std, xc, inv_std


def _ln_bwd(dout: np.ndarray, xc: np.ndarray, inv_std: np.ndarray) -> np.ndarray:
    xh = xc * inv_std
    return inv_std * (dout - np.mean(dout, axis=-1, keepdims=True) - xh * np.mean(dout * xh, axis=-1, keepdims=True))


class ModernSmallTransformerCPU:
    """Modern Small Pointer-Generator Transformer (Pre-LN + 2-Head + SiLU FFN + Copy Gate, AdamW)."""

    def __init__(self, vocab_size: int = 256, d_model: int = 48, d_ff: int = 96, ctx_len: int = 32, n_heads: int = 2, seed: int = 42):
        self.V = vocab_size
        self.d = d_model
        self.d_ff = d_ff
        self.ctx_len = ctx_len
        self.n_heads = n_heads
        self.d_head = d_model // n_heads
        rng = np.random.default_rng(seed)
        sc = 0.10
        self.params: Dict[str, np.ndarray] = {
            "E": rng.normal(0.0, sc, size=(vocab_size, d_model)),
            "P": rng.normal(0.0, sc, size=(ctx_len, d_model)),
            "Wq": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wk": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wv": rng.normal(0.0, sc, size=(d_model, d_model)),
            "Wproj": rng.normal(0.0, sc, size=(d_model, d_model)),
            "W1": rng.normal(0.0, sc, size=(d_model, d_ff)),
            "b1": np.zeros(d_ff, dtype=np.float64),
            "W2": rng.normal(0.0, sc, size=(d_ff, d_model)),
            "b2": np.zeros(d_model, dtype=np.float64),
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
        X = P["E"][seq] + P["P"][self.ctx_len - L :]
        Xn, Xc, Xinv = _ln_fwd(X)
        q_last = Xn[-1] @ P["Wq"]
        K = Xn @ P["Wk"]
        V = Xn @ P["Wv"]

        head_outs, attn_heads = [], []
        scale = 1.0 / math.sqrt(self.d_head)
        for h in range(self.n_heads):
            sl = slice(h * self.d_head, (h + 1) * self.d_head)
            logits = (K[:, sl] @ q_last[sl]) * scale
            logits -= np.max(logits)
            ex = np.exp(logits)
            att = ex / np.sum(ex)
            attn_heads.append(att)
            head_outs.append(att @ V[:, sl])

        ctx_vec = np.concatenate(head_outs)
        h1 = X[-1] + ctx_vec @ P["Wproj"]
        h1n, h1c, h1inv = _ln_fwd(h1)
        z1 = h1n @ P["W1"] + P["b1"]
        sig_z = 1.0 / (1.0 + np.exp(-np.clip(z1, -20.0, 20.0)))
        a1 = z1 * sig_z
        h2 = h1 + a1 @ P["W2"] + P["b2"]

        lv = h2 @ P["Wo"] + P["bo"]
        lv -= np.max(lv)
        ev = np.exp(lv)
        p_vocab = ev / np.sum(ev)

        g_logit = float((h2 @ P["Wg"] + P["bg"])[0])
        p_gen = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, g_logit))))

        attn_avg = np.mean(attn_heads, axis=0)
        p_copy = np.zeros(self.V, dtype=np.float64)
        np.add.at(p_copy, seq, attn_avg)

        p_final = np.maximum(p_gen * p_vocab + (1.0 - p_gen) * p_copy, 1e-12)
        p_final /= float(p_final.sum())
        return p_final, {
            "seq": seq, "X": X, "Xn": Xn, "Xc": Xc, "Xinv": Xinv, "q_last": q_last, "K": K, "V": V,
            "attn_heads": attn_heads, "ctx_vec": ctx_vec, "h1n": h1n, "h1c": h1c, "h1inv": h1inv,
            "z1": z1, "sig_z": sig_z, "a1": a1, "h2": h2, "p_vocab": p_vocab, "p_gen": p_gen, "p_copy": p_copy,
        }

    def _train_batch(self, batch: List[Tuple[np.ndarray, int]], lr: float = 0.012, wd: float = 1e-4) -> None:
        P = self.params
        grads = {k: np.zeros_like(v) for k, v in P.items()}
        scale = 1.0 / math.sqrt(self.d_head)
        for seq, target in batch:
            p_final, c = self._forward_single(seq)
            inv_pt = -1.0 / max(float(p_final[target]), 1e-9)
            p_gen, p_vocab, p_copy, h2 = float(c["p_gen"]), c["p_vocab"], c["p_copy"], c["h2"]
            L = len(seq)

            d_pv = inv_pt * p_gen
            d_lv = p_vocab * (-d_pv * p_vocab[target])
            d_lv[target] += d_pv * p_vocab[target]
            grads["Wo"] += np.outer(h2, d_lv)
            grads["bo"] += d_lv
            d_h2 = P["Wo"] @ d_lv

            d_gl = inv_pt * (p_vocab[target] - p_copy[target]) * p_gen * (1.0 - p_gen)
            grads["Wg"] += h2[:, None] * d_gl
            grads["bg"][0] += d_gl
            d_h2 += P["Wg"][:, 0] * d_gl

            d_h1 = d_h2.copy()
            grads["W2"] += np.outer(c["a1"], d_h2)
            grads["b2"] += d_h2
            d_a1 = P["W2"] @ d_h2
            sig_z = c["sig_z"]
            d_z1 = d_a1 * (sig_z * (1.0 + c["z1"] * (1.0 - sig_z)))
            grads["W1"] += np.outer(c["h1n"], d_z1)
            grads["b1"] += d_z1
            d_h1 += _ln_bwd(P["W1"] @ d_z1, c["h1c"], c["h1inv"])

            d_X = np.zeros_like(c["X"])
            d_X[-1] += d_h1
            grads["Wproj"] += np.outer(c["ctx_vec"], d_h1)
            d_ctx = P["Wproj"] @ d_h1

            d_attn_copy = np.zeros(L, dtype=np.float64)
            mask_t = (seq == target)
            if np.any(mask_t):
                d_attn_copy[mask_t] = inv_pt * (1.0 - p_gen) / self.n_heads

            d_q = np.zeros(self.d, dtype=np.float64)
            d_K = np.zeros_like(c["K"])
            d_V = np.zeros_like(c["V"])
            for h in range(self.n_heads):
                sl = slice(h * self.d_head, (h + 1) * self.d_head)
                att = c["attn_heads"][h]
                d_ho = d_ctx[sl]
                d_V[:, sl] += np.outer(att, d_ho)
                d_att = (c["V"][:, sl] @ d_ho) + d_attn_copy
                d_log = att * (d_att - float(np.dot(d_att, att))) * scale
                d_K[:, sl] += np.outer(d_log, c["q_last"][sl])
                d_q[sl] += c["K"][:, sl].T @ d_log

            d_Xn = np.zeros_like(c["Xn"])
            grads["Wq"] += np.outer(c["Xn"][-1], d_q)
            d_Xn[-1] += P["Wq"] @ d_q
            grads["Wk"] += c["Xn"].T @ d_K
            d_Xn += d_K @ P["Wk"].T
            grads["Wv"] += c["Xn"].T @ d_V
            d_Xn += d_V @ P["Wv"].T
            d_X += _ln_bwd(d_Xn, c["Xc"], c["Xinv"])
            np.add.at(grads["E"], seq, d_X)
            grads["P"][self.ctx_len - L :] += d_X

        bsz = max(1, len(batch))
        self.step_t += 1
        b1, b2, eps = 0.9, 0.999, 1e-8
        for k in P:
            g = np.clip(grads[k] / bsz, -2.0, 2.0)
            self.m[k] = b1 * self.m[k] + (1.0 - b1) * g
            self.v[k] = b2 * self.v[k] + (1.0 - b2) * (g * g)
            mh = self.m[k] / (1.0 - b1**self.step_t)
            vh = self.v[k] / (1.0 - b2**self.step_t)
            if P[k].ndim == 2:
                P[k] *= (1.0 - lr * wd)
            P[k] -= lr * mh / (np.sqrt(vh) + eps)

    def train_bytes(self, data: bytes, steps: int = 120, batch_size: int = 16, lr: float = 0.012, seed: int = 42, guard: Optional[HardRuntimeGuard] = None) -> None:
        arr = np.frombuffer(data, dtype=np.uint8)
        n = len(arr)
        if n < 2:
            return
        rng = np.random.default_rng(seed)
        for _ in range(steps):
            if guard is not None:
                guard.charge(batch_size * self.d * 12, "tf_train")
            idxs = rng.integers(1, n, size=batch_size)
            batch = [(arr[max(0, int(i) - self.ctx_len) : int(i)], int(arr[int(i)])) for i in idxs]
            self._train_batch(batch, lr=lr)

    def eval_bpc(self, data: bytes, online: bool = False, lr: float = 0.004, guard: Optional[HardRuntimeGuard] = None) -> float:
        arr = np.frombuffer(data, dtype=np.uint8)
        tot_bits = 0.0
        for i in range(len(arr)):
            if guard is not None:
                guard.charge(self.d * 10, "tf_eval")
            if i == 0:
                tot_bits += 8.0
                continue
            seq = arr[max(0, i - self.ctx_len) : i]
            p, _ = self._forward_single(seq)
            tot_bits += -math.log2(max(float(p[int(arr[i])]), 1e-12))
            if online and (i % 12 == 0):
                self._train_batch([(seq, int(arr[i]))], lr=lr)
        return tot_bits / max(1, len(arr))

    def predict_next_byte(self, prompt: bytes) -> int:
        arr = np.frombuffer(prompt[-self.ctx_len :], dtype=np.uint8)
        if len(arr) == 0:
            return 0
        p, _ = self._forward_single(arr)
        return int(np.argmax(p))

    def generate(self, prompt: bytes, max_new_bytes: int = 64, abstain_on_ambig: bool = False) -> bytes:
        buf = bytearray(prompt)
        out = bytearray()
        for _ in range(max_new_bytes):
            arr = np.frombuffer(bytes(buf[-self.ctx_len :]), dtype=np.uint8)
            p, _ = self._forward_single(arr)
            if abstain_on_ambig and float(np.max(p)) < 0.20:
                return b"<ABSTAIN>"
            nxt = int(np.argmax(p))
            out.append(nxt)
            buf.append(nxt)
        return bytes(out)
