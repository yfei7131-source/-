"""
PROJECT Ω — Gen-6 Exact Parameter-Aligned PyTorch Module & Golden Parity Verifier.

Provides reusable PyTorch modules for:
  - ATRATorch (Gen-6A: Algebraic Term-Rewriting & Contraction Algebra)
  - FVDSRTorch (Gen-6B: Future-Value-Gated Dynamic Slot-Graph Rewriting)

Run on any PyTorch >= 2.0 machine to verify exact numerical equivalence (< 1e-6)
against `gen6_parity_golden.npz`:
    python3 ricp_v6_pytorch.py --verify-parity gen6_parity_golden.npz
"""

from __future__ import annotations

import argparse
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def l2_norm_torch(x: torch.Tensor, eps: float = 1e-6) -> torch.Tensor:
    return x / torch.sqrt(torch.sum(x * x, dim=-1, keepdim=True) + eps)


class ATRATorch(nn.Module):
    """Gen-6A: Algebraic Term-Rewriting & Contraction Algebra (1-to-1 with NumPy engine)."""

    def __init__(self, D: int, r: int = 10):
        super().__init__()
        self.D, self.r = D, r
        self.ln1_g = nn.Parameter(torch.ones(D))
        self.ln1_b = nn.Parameter(torch.zeros(D))
        self.Wa = nn.Parameter(torch.empty(D, r))
        self.Wb = nn.Parameter(torch.empty(D, r))
        self.Wq = nn.Parameter(torch.empty(D, r))
        self.Wv = nn.Parameter(torch.empty(D, 1))
        self.bv = nn.Parameter(torch.full((1,), -0.5))
        self.Wd = nn.Parameter(torch.empty(D, 1))
        self.bd = nn.Parameter(torch.full((1,), 2.0))
        self.Weta = nn.Parameter(torch.empty(D, 1))
        self.beta_e = nn.Parameter(torch.zeros(1))
        self.Wo = nn.Parameter(torch.empty(r, D))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, _ = x.shape
        mean = x.mean(dim=-1, keepdim=True)
        var = x.var(dim=-1, unbiased=False, keepdim=True)
        h = (x - mean) / torch.sqrt(var + 1e-5) * self.ln1_g + self.ln1_b

        a = l2_norm_torch(h @ self.Wa)
        b = l2_norm_torch(h @ self.Wb)
        q = l2_norm_torch(h @ self.Wq)
        vg = torch.sigmoid(h @ self.Wv + self.bv)
        dg = torch.sigmoid(h @ self.Wd + self.bd)
        eta = torch.sigmoid(h @ self.Weta + self.beta_e)

        A = torch.zeros(B, self.r, self.r, device=x.device, dtype=x.dtype)
        outs = []
        for t in range(T):
            Ab = torch.einsum("bij,bj->bi", A, b[:, t])
            aA = torch.einsum("bi,bij->bj", a[:, t], A)
            R = torch.einsum("bi,bj->bij", b[:, t], a[:, t])
            comp = torch.einsum("bi,bj->bij", Ab, a[:, t]) + torch.einsum("bi,bj->bij", b[:, t], aA)
            A = torch.tanh(dg[:, t].unsqueeze(-1) * A + vg[:, t].unsqueeze(-1) * (R + eta[:, t].unsqueeze(-1) * comp))
            outs.append(torch.einsum("bij,bj->bi", A, q[:, t]))
        return x + torch.stack(outs, dim=1) @ self.Wo


class FVDSRTorch(nn.Module):
    """Gen-6B: Future-Value-Gated Dynamic Slot-Graph Rewriting (1-to-1 with NumPy engine)."""

    def __init__(self, D: int, M: int = 10, dk: int = 10, dv: int = 10):
        super().__init__()
        self.D, self.M, self.dk, self.dv = D, M, dk, dv
        self.ln1_g = nn.Parameter(torch.ones(D))
        self.ln1_b = nn.Parameter(torch.zeros(D))
        self.Wk = nn.Parameter(torch.empty(D, dk))
        self.Wq = nn.Parameter(torch.empty(D, dk))
        self.Wv = nn.Parameter(torch.empty(D, dv))
        self.Wval = nn.Parameter(torch.empty(D, 1))
        self.bval = nn.Parameter(torch.zeros(1))
        self.Wmatch = nn.Parameter(torch.empty(D, 1))
        self.bmatch = nn.Parameter(torch.zeros(1))
        self.Wo = nn.Parameter(torch.empty(dv, D))
        self.K0 = nn.Parameter(torch.empty(M, dk))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, T, _ = x.shape
        mean = x.mean(dim=-1, keepdim=True)
        var = x.var(dim=-1, unbiased=False, keepdim=True)
        h = (x - mean) / torch.sqrt(var + 1e-5) * self.ln1_g + self.ln1_b

        k = l2_norm_torch(h @ self.Wk)
        q = l2_norm_torch(h @ self.Wq)
        v = h @ self.Wv
        v_hat = torch.sigmoid(h @ self.Wval + self.bval)
        cmix = torch.sigmoid(h @ self.Wmatch + self.bmatch)
        tau = 5.0

        K = self.K0.unsqueeze(0).expand(B, -1, -1).clone()
        V = torch.zeros(B, self.M, self.dv, device=x.device, dtype=x.dtype)
        nu = torch.zeros(B, self.M, device=x.device, dtype=x.dtype)
        outs = []
        for t in range(T):
            am = F.softmax(tau * torch.einsum("bmd,bd->bm", K, k[:, t]), dim=-1)
            ae = F.softmax(-tau * nu, dim=-1)
            g_ev = torch.sigmoid(tau * (v_hat[:, t] - nu))
            w = g_ev * (cmix[:, t] * am + (1.0 - cmix[:, t]) * ae)
            w3 = w.unsqueeze(-1)
            K = (1.0 - w3) * K + w3 * k[:, t].unsqueeze(1)
            V = (1.0 - w3) * V + w3 * v[:, t].unsqueeze(1)
            nu = (1.0 - w) * nu + w * v_hat[:, t]
            rq = F.softmax(tau * torch.einsum("bmd,bd->bm", K, q[:, t]), dim=-1)
            outs.append(torch.einsum("bm,bmd->bd", rq, V))
        return x + torch.stack(outs, dim=1) @ self.Wo


class WrapperV6Torch(nn.Module):
    def __init__(self, arch: str, V: int, D: int = 16):
        super().__init__()
        self.emb = nn.Parameter(torch.empty(V, D))
        self.lnf_g = nn.Parameter(torch.ones(D))
        self.lnf_b = nn.Parameter(torch.zeros(D))
        self.Whead = nn.Parameter(torch.empty(D, V))
        self.bhead = nn.Parameter(torch.zeros(V))
        self.b = ATRATorch(D, r=10) if arch == "ATRA" else FVDSRTorch(D, M=10, dk=10, dv=10)

    def forward(self, idx: torch.Tensor) -> torch.Tensor:
        x = self.b(self.emb[idx])
        mean = x.mean(dim=-1, keepdim=True)
        var = x.var(dim=-1, unbiased=False, keepdim=True)
        hf = (x - mean) / torch.sqrt(var + 1e-5) * self.lnf_g + self.lnf_b
        return hf @ self.Whead + self.bhead


def verify_parity(npz_path: str) -> None:
    data = np.load(npz_path)
    x = torch.tensor(data["x"], dtype=torch.long)
    y = torch.tensor(data["y"], dtype=torch.long)
    m = torch.tensor(data["m"], dtype=torch.float64)
    for tag in ("ATRA", "FV_DSR"):
        model = WrapperV6Torch(tag, V=8, D=16).to(torch.float64)
        with torch.no_grad():
            for name, param in model.named_parameters():
                param.copy_(torch.tensor(data[f"{tag}__p__{name}"], dtype=torch.float64))
        logits = model(x)
        loss = (F.cross_entropy(logits.view(-1, 8), y.view(-1), reduction="none").view_as(m) * m).sum() / m.sum()
        loss.backward()
        fwd_diff = (logits - torch.tensor(data[f"{tag}__logits"], dtype=torch.float64)).abs().max().item()
        max_g = max((p.grad - torch.tensor(data[f"{tag}__g__{n}"], dtype=torch.float64)).abs().max().item()
                    for n, p in model.named_parameters())
        assert fwd_diff < 1e-6 and max_g < 1e-6, f"PARITY FAIL {tag}: fwd={fwd_diff}, grad={max_g}"
        print(f"[PARITY PASS] {tag:8s} | max_fwd_diff={fwd_diff:.2e} | max_grad_diff={max_g:.2e}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-parity", type=str, required=True)
    args = ap.parse_args()
    verify_parity(args.verify_parity)
