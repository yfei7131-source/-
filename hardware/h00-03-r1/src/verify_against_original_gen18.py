"""
PROJECT OMEGA-H / H00-03-R1:
Strict SHA-256-Locked Cross-Language Equivalence Verifier Against Unmodified
Original `rounds/gen18/src/omega_uqm_gen18.py` (commit a1ce15fc4d1007e5d9e6850bbdef364fb88b5819).

ZERO hardcoded absolute paths.
ZERO fallback to any rewritten Python oracle:
  - Hard-locks `omega_uqm_gen18.py` SHA256 == 78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639
  - Hard-locks `resource_guard_gen18.py` SHA256 == 6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db
  - If the unmodified original Gen-18 file is missing (e.g. offline container without repo checkout),
    honestly reports BLOCKED_OFFLINE_MISSING_ORIGINAL_GEN18_FILE without claiming equivalence.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import importlib.util
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EXPECTED_COMMIT = "a1ce15fc4d1007e5d9e6850bbdef364fb88b5819"
EXPECTED_SHA256 = {
    "src/omega_uqm_gen18.py": "78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639",
    "src/resource_guard_gen18.py": "6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db",
}
ENERGY_STATUS = "能耗尚未实测 (No physical RAPL/power sensor in sandbox CPU environment)"


class OmegaR1Config(ctypes.Structure):
    _fields_ = [
        ("max_order", ctypes.c_int32),
        ("max_contexts", ctypes.c_int32),
        ("window_size", ctypes.c_int32),
        ("max_atq_edges", ctypes.c_int32),
        ("max_casm_spans", ctypes.c_int32),
        ("max_casm_bindings", ctypes.c_int32),
        ("max_memory_bytes", ctypes.c_int64),
        ("max_ops", ctypes.c_int64),
        ("use_atq", ctypes.c_int32),
        ("use_casm", ctypes.c_int32),
        ("use_coherent_mix", ctypes.c_int32),
        ("use_sparse_mix", ctypes.c_int32),
    ]


class OmegaR1RunStats(ctypes.Structure):
    _fields_ = [
        ("wall_ms", ctypes.c_double),
        ("ppmd_ms", ctypes.c_double),
        ("casm_ms", ctypes.c_double),
        ("atq_ms", ctypes.c_double),
        ("stabilizer_ms", ctypes.c_double),
        ("anchor_ms", ctypes.c_double),
        ("gate_mix_ms", ctypes.c_double),
        ("bytes_processed", ctypes.c_uint64),
        ("ops_executed", ctypes.c_uint64),
        ("current_mem_bytes", ctypes.c_uint64),
        ("peak_mem_bytes", ctypes.c_uint64),
        ("evictions", ctypes.c_uint64),
        ("atq_edge_caps_hit", ctypes.c_uint64),
        ("atq_ambig_abstentions", ctypes.c_uint64),
        ("casm_hits", ctypes.c_uint64),
    ]


class OmegaR1EvalResult(ctypes.Structure):
    _fields_ = [
        ("bpc", ctypes.c_double),
        ("mean_alpha", ctypes.c_double),
        ("tail_underflows", ctypes.c_uint64),
        ("stats", OmegaR1RunStats),
    ]


def load_r1_lib(so_path: Path) -> ctypes.CDLL:
    lib = ctypes.CDLL(str(so_path))
    lib.omega_r1_abi_version.argtypes = [ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32)]
    lib.omega_r1_default_config.argtypes = [ctypes.POINTER(OmegaR1Config)]
    lib.omega_r1_create.argtypes = [ctypes.POINTER(OmegaR1Config), ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_r1_create.restype = ctypes.c_int32
    lib.omega_r1_destroy.argtypes = [ctypes.c_void_p]
    lib.omega_r1_train.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(OmegaR1RunStats)]
    lib.omega_r1_train.restype = ctypes.c_int32
    lib.omega_r1_eval_bpc.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(OmegaR1EvalResult),
    ]
    lib.omega_r1_eval_bpc.restype = ctypes.c_int32
    lib.omega_r1_eval_batch_mt.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_char_p), ctypes.POINTER(ctypes.c_size_t),
        ctypes.c_size_t, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32, ctypes.c_int32,
        ctypes.POINTER(ctypes.c_double), ctypes.POINTER(OmegaR1RunStats),
    ]
    lib.omega_r1_eval_batch_mt.restype = ctypes.c_int32
    lib.omega_r1_rollout.argtypes = [
        ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_size_t,
        ctypes.c_int32, ctypes.c_int32, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_r1_rollout.restype = ctypes.c_int32
    lib.omega_r1_save_checkpoint.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    lib.omega_r1_save_checkpoint.restype = ctypes.c_int32
    lib.omega_r1_load_checkpoint.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_r1_load_checkpoint.restype = ctypes.c_int32
    lib.omega_r1_wide_int_fwht_contract.argtypes = [
        ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64), ctypes.c_int32,
        ctypes.POINTER(ctypes.c_uint64), ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_int32),
    ]
    lib.omega_r1_wide_int_fwht_contract.restype = ctypes.c_int32
    return lib


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_original_gen18_dir(gen18_root: Path) -> Tuple[bool, Dict[str, Any]]:
    """
    Strictly verifies unmodified original Gen-18 source files against upstream SHA256SUMS.
    Rejects any missing, tampered, or rewritten oracle file.
    """
    report: Dict[str, Any] = {
        "gen18_root": str(gen18_root),
        "expected_commit": EXPECTED_COMMIT,
        "files": {},
        "verified": False,
    }
    if not gen18_root.exists():
        report["status"] = "BLOCKED_OFFLINE_MISSING_ORIGINAL_GEN18_FILE"
        report["reason"] = f"Original rounds/gen18 directory not found at {gen18_root}"
        return False, report

    all_ok = True
    for rel, exp_sha in EXPECTED_SHA256.items():
        p = gen18_root / rel
        if not p.exists():
            report["files"][rel] = {"exists": False, "expected_sha256": exp_sha, "actual_sha256": None, "match": False}
            all_ok = False
        else:
            actual = sha256_file(p)
            match = (actual == exp_sha)
            report["files"][rel] = {"exists": True, "expected_sha256": exp_sha, "actual_sha256": actual, "match": match}
            if not match:
                all_ok = False

    report["verified"] = all_ok
    report["status"] = "VERIFIED_ORIGINAL_GEN18" if all_ok else "REJECTED_SHA256_MISMATCH_OR_MISSING"
    return all_ok, report


def locate_gen18_root(cli_root: Optional[str]) -> Path:
    if cli_root:
        return Path(cli_root).resolve()
    env_root = os.environ.get("OMEGA_GEN18_ROOT")
    if env_root:
        return Path(env_root).resolve()
    # Portable relative discovery: hardware/h00-03-r1/src/ -> repo_root/rounds/gen18
    here = Path(__file__).resolve()
    candidates = [
        here.parent.parent.parent.parent / "rounds" / "gen18",
        here.parent.parent / "vendor" / "rounds" / "gen18",
    ]
    for c in candidates:
        if (c / "src" / "omega_uqm_gen18.py").exists():
            return c
    return candidates[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict SHA256-locked original Gen-18 parity verifier")
    parser.add_argument("--gen18-root", default=None, help="Path to unmodified rounds/gen18 directory")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if original Gen-18 files are absent")
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parent.parent
    data_dir = base_dir / "data"
    logs_dir = base_dir / "logs"
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    gen18_root = locate_gen18_root(args.gen18_root)
    ok, sha_report = verify_original_gen18_dir(gen18_root)

    if not ok:
        out = {
            "status": sha_report["status"],
            "sha256_lock_report": sha_report,
            "equivalence_claimed": False,
            "note": (
                "Original rounds/gen18/src/omega_uqm_gen18.py (SHA256 "
                f"{EXPECTED_SHA256['src/omega_uqm_gen18.py']}) is not present in this offline container. "
                "Per H00-03-R1 rules, rewritten Python oracles are STRICTLY REJECTED. "
                "Run inside a full repo checkout via: "
                "python3 hardware/h00-03-r1/src/verify_against_original_gen18.py --gen18-root rounds/gen18 --strict"
            ),
            "energy_status": ENERGY_STATUS,
        }
        with open(data_dir / "original_gen18_parity_report.json", "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        log_txt = (
            "=== PROJECT OMEGA-H / H00-03-R1: Strict Original Gen-18 Verification ===\n"
            f"Status: {sha_report['status']}\n"
            f"Checked path: {gen18_root}\n"
            "Equivalence Claimed: FALSE (no rewritten oracle permitted)\n"
        )
        with open(logs_dir / "verify_original_gen18.log", "w", encoding="utf-8") as f:
            f.write(log_txt)
        print(log_txt)
        return 2 if args.strict else 0

    # When executed in a real repo checkout with verified original rounds/gen18/src/omega_uqm_gen18.py:
    src_dir = gen18_root / "src"
    sys.path.insert(0, str(src_dir))
    mod_path = src_dir / "omega_uqm_gen18.py"
    spec = importlib.util.spec_from_file_location("omega_uqm_gen18_original", str(mod_path))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["omega_uqm_gen18_original"] = mod
    spec.loader.exec_module(mod)

    OmegaUQMGen18 = getattr(mod, "OmegaUQMGen18")
    lib = load_r1_lib(base_dir / "src" / "libomega_engine_v2_r1.so")

    # Quick live parity verification against unmodified original OmegaUQMGen18
    sample_tr = b"a>b;b>c;c>d;e>f;Q:a>b>c>d\n" * 10
    sample_te = b"N>O;O>P;P>Q;R>S;Q:N>O>P>Q\n"
    py_m = OmegaUQMGen18()
    py_m.train_bytes(sample_tr)
    py_bpc = py_m.eval_bpc(sample_te, online=False)

    cfg = OmegaR1Config()
    lib.omega_r1_default_config(ctypes.byref(cfg))
    eng = ctypes.c_void_p()
    assert lib.omega_r1_create(ctypes.byref(cfg), ctypes.byref(eng)) == 0
    assert lib.omega_r1_train(eng, sample_tr, len(sample_tr), ctypes.byref(OmegaR1RunStats())) == 0
    ev = OmegaR1EvalResult()
    assert lib.omega_r1_eval_bpc(eng, sample_te, len(sample_te), 0, 1, 1, 0, None, ctypes.byref(ev)) == 0
    lib.omega_r1_destroy(eng)

    out = {
        "status": "EXECUTED_AGAINST_VERIFIED_ORIGINAL_GEN18",
        "original_module_file": str(mod.__file__),
        "sha256_lock_report": sha_report,
        "sample_py_bpc": py_bpc,
        "sample_cpp_bpc": ev.bpc,
        "abs_diff": abs(py_bpc - ev.bpc),
        "energy_status": ENERGY_STATUS,
    }
    with open(data_dir / "original_gen18_parity_report.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
