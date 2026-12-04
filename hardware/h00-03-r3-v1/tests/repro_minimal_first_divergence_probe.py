"""
PROJECT OMEGA-H / H00-03-R3-V1:
Minimal First-Divergence Falsification Probe (with Negative-Control Self-Test).

Usage:
  1. Standard FP64 equivalence check (exits 0 when no divergence exists):
     python3 tests/repro_minimal_first_divergence_probe.py \
       --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3
  2. Negative-control self-test (injects C++ FP32 quantization mode=1 to prove the
     probe immediately pinpoints Step 0 precision divergence):
     python3 tests/repro_minimal_first_divergence_probe.py \
       --gen18-root ../../rounds/gen18 --r3-root ../h00-03-r3 --inject-fp32-control
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Optional


def load_mod(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def find_first_divergence(
    gen18_root: Path,
    r3_root: Path,
    precision_mode: int = 0,
) -> Optional[ dict ]:
    sys.path.insert(0, str(gen18_root / "src"))
    sys.path.insert(0, str(r3_root / "src"))
    uqm = load_mod("uqm18_orig", gen18_root / "src" / "omega_uqm_gen18.py")
    ver = load_mod("ver_r3", r3_root / "src" / "verify_against_original_gen18.py")

    ok, rep = ver.verify_original_gen18_dir(gen18_root)
    if not ok:
        raise RuntimeError(f"Gen-18 SHA256 lock failed: {rep}")

    lib = ver.load_r2_lib(r3_root / "src" / "libomega_engine_v2_r2.so")
    train_seq = b"SRC:Alpha99;pad=1;DST:Alpha99\na>b;b>c;Q:a>b>c\ndef f(x,y): return x+y\n" * 4
    eval_seq = b"SRC:Beta77;pad=2;DST:Beta77\nM>N;N>P;Q:M>N>P\ndef g(u,v): return u+v\n"

    for online in (False, True):
        for coh in (False, True):
            py_m = uqm.OmegaUQMGen18(use_coherent_mix=coh)
            py_m.train_bytes(train_seq)
            _, _, py_steps = ver.trace_original_python_steps(py_m, eval_seq, online=online)

            cfg = ver.OmegaR2Config()
            lib.omega_r2_default_config(ctypes.byref(cfg))
            cfg.use_coherent_mix = int(coh)
            eng = ctypes.c_void_p()
            assert lib.omega_r2_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
            assert lib.omega_r2_train(eng, train_seq, len(train_seq), None) == 0
            ev = ver.OmegaR2EvalResult()
            probs = (ctypes.c_double * len(eval_seq))()
            traces = (ver.OmegaR2StepTrace * len(eval_seq))()
            assert lib.omega_r2_eval_bpc(
                eng, eval_seq, len(eval_seq), int(online), int(coh), 1, precision_mode,
                probs, traces, ctypes.byref(ev)
            ) == 0
            lib.omega_r2_destroy(eng)

            for i, ps in enumerate(py_steps):
                ct = traces[i]
                c_mech = ver.MECH_ID_TO_NAME[ct.mech_id]
                c_sk = ct.slot_key.decode("utf-8")
                pd = abs(ps["p_out"] - ct.p_out)
                ad = abs(ps["alpha"] - ct.alpha)
                if (
                    c_mech != ps["mech"]
                    or c_sk != ps["slot_key"]
                    or pd > ver.FP64_TOL["step_prob_abs_tol"]
                    or ad > ver.FP64_TOL["alpha_abs_tol"]
                ):
                    return {
                        "online": online,
                        "coherent_mix": coh,
                        "precision_mode": precision_mode,
                        "step": i,
                        "input_byte": ps["byte"],
                        "py_state": {"mech": ps["mech"], "slot_key": ps["slot_key"], "alpha": ps["alpha"], "p_out": ps["p_out"]},
                        "cpp_state": {"mech": c_mech, "slot_key": c_sk, "alpha": ct.alpha, "p_out": ct.p_out},
                        "abs_prob_diff": pd,
                        "abs_alpha_diff": ad,
                    }
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen18-root", required=True)
    ap.add_argument("--r3-root", required=True)
    ap.add_argument("--inject-fp32-control", action="store_true")
    args = ap.parse_args()

    g18 = Path(args.gen18_root).resolve()
    r3 = Path(args.r3_root).resolve()

    if args.inject_fp32_control:
        div = find_first_divergence(g18, r3, precision_mode=1)
        print(json.dumps({"negative_control_fp32_detected": div is not None, "first_divergence": div}, indent=2))
        return 0 if div is not None else 1

    div = find_first_divergence(g18, r3, precision_mode=0)
    print(json.dumps({"fp64_semantic_equivalence": div is None, "first_divergence": div}, indent=2))
    return 0 if div is None else 1


if __name__ == "__main__":
    sys.exit(main())
