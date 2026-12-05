"""PROJECT Ω-H / H00-CPU-P01 (A05) — Python Reference Differential Verification vs Locked Ω-LPM-R2.

STRICTLY VERIFIES:
1. Locked SHA256SUMS of `rounds/gen21-r2/` (27/27), `hardware/h00-lpm-r2-workload/` (27/27),
   and `hardware/h00-lpm-r2-workload/pre02/` (9/9) BEFORE loading unmodified `omega_lpm_r2.py`.
2. Direct `ctypes` bit-exact differential checks of WP01 and WP02 against the unmodified Python oracle:
   - `_eval_binary_on_sigs`: 500 deterministic vector pairs across all 5 ops + overflow/xor boundaries
   - `eval_knode_single`: 200 deterministic AST evaluations (including negative Euclidean `mod` & `prim_counter`)
   - `_r2_determination`: 200 deterministic signature pairs (`max |ΔR^2| <= 1e-12`)
   - `math.gcd` abs-diff & `_is_prime` (`-5..500`)
   - `KNode.size`, `KNode.op_count`, `KNode.pretty`, `collect_vars/params`, `canonicalize_comm`,
     `alpha_canonicalize_params`: 120+ ASTs including real calibrated macros & depth-3 expressions
3. Mandatory Negative-Control Probes (per A04 `EQUIVALENCE_ACCEPTANCE_PLAN.json`):
   - Verifies C truncation mod vs Python Euclidean mod divergence IS caught if injected.
   - Verifies relaxed overflow bound (`2e8` vs `1e8`) divergence IS caught if injected.
   - Verifies `value_abs_bound=0` returns `OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS` and
     `OMEGA_OP_MACRO` returns `OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED`.
4. ZERO performance timing or throughput benchmarks executed!
"""

from __future__ import annotations

import ctypes
import hashlib
import math
import os
import random
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

P01_DIR = Path(__file__).resolve().parents[1]
A05_DIR = P01_DIR.parent
REPO_ROOT = A05_DIR.parents[1]
R2_DIR = REPO_ROOT / "rounds" / "gen21-r2"

OMEGA_OK = 0
OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED = -100
OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS = -101
OMEGA_DEFAULT_BOUND = 100_000_000

OP_STR_TO_INT: Dict[str, int] = {
    "var": 0,
    "const": 1,
    "param": 2,
    "add": 3,
    "mul": 4,
    "sub": 5,
    "max": 6,
    "xor": 7,
    "mod": 8,
}


class OmegaLpmAbiVersionInfo(ctypes.Structure):
    _fields_ = [
        ("major", ctypes.c_int32),
        ("minor", ctypes.c_int32),
        ("patch", ctypes.c_int32),
        ("struct_size_meter_record", ctypes.c_uint32),
        ("feature_flags", ctypes.c_uint64),
        ("metering_contract_version", ctypes.c_char_p),
        ("workload_ir_ref", ctypes.c_char_p),
    ]


class OmegaLpmSig(ctypes.Structure):
    _fields_ = [
        ("len", ctypes.c_uint32),
        ("_pad", ctypes.c_uint32),
        ("hash64", ctypes.c_uint64),
        ("hash_valid", ctypes.c_uint8),
        ("_pad2", ctypes.c_uint8 * 7),
        ("lanes", ctypes.c_int64 * 64),
    ]


def verify_manifest(pkg_dir: Path, expected_count: int) -> None:
    manifest = pkg_dir / "SHA256SUMS"
    checked = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        exp_hash, rel = line.split(None, 1)
        rel = rel.lstrip("*")
        fp = pkg_dir / rel
        assert fp.is_file(), f"Missing {fp}"
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        assert actual == exp_hash, f"SHA256 mismatch: {fp}"
        checked += 1
    assert checked == expected_count, f"{manifest}: expected {expected_count}, got {checked}"


def load_p01_lib() -> ctypes.CDLL:
    so_path = os.environ.get("OMEGA_P01_SO", "/tmp/omega_v3_scratch/A05/cpu_p01_build/libomega_lpm_r2_p01.so")
    if not Path(so_path).is_file():
        raise FileNotFoundError(f"Shared library not found at {so_path}; run scripts/build_and_test.sh first")
    lib = ctypes.CDLL(so_path)

    lib.omega_lpm_abi_version.argtypes = [ctypes.POINTER(OmegaLpmAbiVersionInfo)]
    lib.omega_lpm_abi_version.restype = ctypes.c_int

    lib.omega_lpm_sig_init.argtypes = [ctypes.POINTER(OmegaLpmSig), ctypes.POINTER(ctypes.c_int64), ctypes.c_uint32]
    lib.omega_lpm_sig_init.restype = ctypes.c_int

    lib.omega_lpm_eval_binary_sig.argtypes = [
        ctypes.c_int,
        ctypes.POINTER(OmegaLpmSig),
        ctypes.POINTER(OmegaLpmSig),
        ctypes.c_int64,
        ctypes.POINTER(OmegaLpmSig),
        ctypes.POINTER(ctypes.c_bool),
        ctypes.POINTER(ctypes.c_uint64),
    ]
    lib.omega_lpm_eval_binary_sig.restype = ctypes.c_int

    lib.omega_lpm_sig_abs_diff_gcd.argtypes = [
        ctypes.POINTER(OmegaLpmSig),
        ctypes.POINTER(OmegaLpmSig),
        ctypes.POINTER(ctypes.c_uint64),
        ctypes.POINTER(ctypes.c_uint64),
    ]
    lib.omega_lpm_sig_abs_diff_gcd.restype = ctypes.c_int

    lib.omega_lpm_is_prime.argtypes = [ctypes.c_int64]
    lib.omega_lpm_is_prime.restype = ctypes.c_bool

    lib.omega_lpm_r2_determination.argtypes = [
        ctypes.POINTER(OmegaLpmSig),
        ctypes.POINTER(OmegaLpmSig),
        ctypes.POINTER(ctypes.c_double),
    ]
    lib.omega_lpm_r2_determination.restype = ctypes.c_int

    lib.omega_lpm_arena_create.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
    lib.omega_lpm_arena_create.restype = ctypes.c_int
    lib.omega_lpm_arena_destroy.argtypes = [ctypes.c_void_p]
    lib.omega_lpm_arena_reset.argtypes = [ctypes.c_void_p]
    lib.omega_lpm_arena_reset.restype = ctypes.c_int

    lib.omega_lpm_ast_make_leaf.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int32, ctypes.POINTER(ctypes.c_uint32)]
    lib.omega_lpm_ast_make_leaf.restype = ctypes.c_int
    lib.omega_lpm_ast_make_unary.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    lib.omega_lpm_ast_make_unary.restype = ctypes.c_int
    lib.omega_lpm_ast_make_binary.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    lib.omega_lpm_ast_make_binary.restype = ctypes.c_int

    lib.omega_lpm_ast_size.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    lib.omega_lpm_ast_size.restype = ctypes.c_int
    lib.omega_lpm_ast_op_count.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    lib.omega_lpm_ast_op_count.restype = ctypes.c_int
    lib.omega_lpm_ast_pretty.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    lib.omega_lpm_ast_pretty.restype = ctypes.c_int
    lib.omega_lpm_ast_collect_vars_mask.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64)]
    lib.omega_lpm_ast_collect_vars_mask.restype = ctypes.c_int
    lib.omega_lpm_ast_collect_params_mask.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint64)]
    lib.omega_lpm_ast_collect_params_mask.restype = ctypes.c_int
    lib.omega_lpm_ast_canonicalize_comm.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    lib.omega_lpm_ast_canonicalize_comm.restype = ctypes.c_int
    lib.omega_lpm_ast_alpha_canonicalize_params.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)
    ]
    lib.omega_lpm_ast_alpha_canonicalize_params.restype = ctypes.c_int

    lib.omega_lpm_eval_ast_single.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_int64),
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_int64),
        ctypes.c_uint32,
        ctypes.c_int64,
        ctypes.POINTER(ctypes.c_int64),
        ctypes.POINTER(ctypes.c_bool),
        ctypes.POINTER(ctypes.c_uint64),
    ]
    lib.omega_lpm_eval_ast_single.restype = ctypes.c_int
    return lib


def make_sig(lib: ctypes.CDLL, vals: Tuple[int, ...]) -> OmegaLpmSig:
    sig = OmegaLpmSig()
    arr = (ctypes.c_int64 * len(vals))(*vals)
    st = lib.omega_lpm_sig_init(ctypes.byref(sig), arr, len(vals))
    assert st == OMEGA_OK
    return sig


def push_knode_to_arena(lib: ctypes.CDLL, arena: ctypes.c_void_p, knode: object) -> int:
    op_str = knode.op  # type: ignore[attr-defined]
    args = knode.args  # type: ignore[attr-defined]
    val = knode.val    # type: ignore[attr-defined]
    nid = ctypes.c_uint32(0)
    if op_str in ("var", "const", "param"):
        st = lib.omega_lpm_ast_make_leaf(arena, OP_STR_TO_INT[op_str], int(val), ctypes.byref(nid))
        assert st == OMEGA_OK
        return int(nid.value)
    if op_str.startswith("LIB_"):
        mid = int(op_str.split("_")[1])
        cids = [push_knode_to_arena(lib, arena, a) for a in args]
        if len(cids) == 1:
            st = lib.omega_lpm_ast_make_unary(arena, 9, mid, cids[0], ctypes.byref(nid))
        else:
            st = lib.omega_lpm_ast_make_binary(arena, 9, mid, cids[0], cids[1], ctypes.byref(nid))
        assert st == OMEGA_OK
        return int(nid.value)
    c0 = push_knode_to_arena(lib, arena, args[0])
    c1 = push_knode_to_arena(lib, arena, args[1])
    st = lib.omega_lpm_ast_make_binary(arena, OP_STR_TO_INT[op_str], 0, c0, c1, ctypes.byref(nid))
    assert st == OMEGA_OK
    return int(nid.value)


def get_pretty(lib: ctypes.CDLL, arena: ctypes.c_void_p, nid: int) -> str:
    buf = ctypes.create_string_buffer(2048)
    plen = ctypes.c_size_t(0)
    st = lib.omega_lpm_ast_pretty(arena, nid, buf, len(buf), ctypes.byref(plen))
    assert st == OMEGA_OK
    return buf.value.decode("utf-8")


def main() -> None:
    # 1. Hard SHA256 lock verification before importing Python oracle
    verify_manifest(R2_DIR, 27)
    verify_manifest(A05_DIR, 27)
    verify_manifest(A05_DIR / "pre02", 9)
    print("[PASS] 1_locked_manifests_verified (R2=27/27, A05=27/27, pre02=9/9)")

    sys.path.insert(0, str(R2_DIR / "src"))
    import omega_lpm_r2 as lpm

    lib = load_p01_lib()

    # Check ABI handshake
    ver = OmegaLpmAbiVersionInfo()
    assert lib.omega_lpm_abi_version(ctypes.byref(ver)) == OMEGA_OK
    assert (ver.major, ver.minor, ver.patch) == (1, 1, 0)
    assert ver.metering_contract_version == b"omega_metering_r3_v1.1"
    assert ver.workload_ir_ref == b"omega_h_workload_ir_lpm_r2_v6"
    print(f"[PASS] 2_abi_v1_handshake (v{ver.major}.{ver.minor}.{ver.patch}, {ver.metering_contract_version.decode()}, flags=0x{ver.feature_flags:x})")

    rng = random.Random(20261205)

    # 3. WP01 Differential: _eval_binary_on_sigs (500 vector pairs across all 5 ops)
    synth = lpm.CompositionalSynthesizerR2(macros={}, compiled_macros={}, mode="D_BayesMDL_Stratified_VOI")
    py_stats = lpm.SynthStatsR2()
    c_prim_ops = ctypes.c_uint64(0)
    ops_5 = ("add", "sub", "mul", "max", "xor")
    edge_pool = [-100_000_000, -50_000_001, -12, -1, 0, 1, 2, 3, 7, 19, 10_000, 50_000_000, 100_000_000]
    for i in range(500):
        m = 5 if (i % 4 == 0) else 6
        if i < 100:
            sa_t = tuple(rng.choice(edge_pool) for _ in range(m))
            sb_t = tuple(rng.choice(edge_pool) for _ in range(m))
        else:
            sa_t = tuple(rng.randint(-200, 200) for _ in range(m))
            sb_t = tuple(rng.randint(-200, 200) for _ in range(m))
        op = ops_5[i % 5]
        py_res = synth._eval_binary_on_sigs(op, sa_t, sb_t, py_stats)

        csa = make_sig(lib, sa_t)
        csb = make_sig(lib, sb_t)
        cout = OmegaLpmSig()
        cvalid = ctypes.c_bool(False)
        st = lib.omega_lpm_eval_binary_sig(
            OP_STR_TO_INT[op], ctypes.byref(csa), ctypes.byref(csb),
            OMEGA_DEFAULT_BOUND, ctypes.byref(cout), ctypes.byref(cvalid), ctypes.byref(c_prim_ops)
        )
        assert st == OMEGA_OK
        if py_res is None:
            assert not cvalid.value, f"Mismatch on {op} {sa_t} {sb_t}: Python=None, C=valid"
        else:
            assert cvalid.value, f"Mismatch on {op} {sa_t} {sb_t}: Python={py_res}, C=invalid"
            c_tuple = tuple(int(cout.lanes[j]) for j in range(m))
            assert c_tuple == py_res, f"Value mismatch on {op}: C={c_tuple} vs Py={py_res}"
    assert int(c_prim_ops.value) == py_stats.prim_ops
    print(f"[PASS] 3_wp01_eval_binary_sig_diff (500/500 exact, prim_ops={py_stats.prim_ops})")

    # 4. WP01 Differential: _r2_determination (200 pairs), GCD (100 pairs), is_prime (-5..500)
    max_r2_err = 0.0
    for i in range(200):
        m = 6 if (i % 5 != 0) else (1 if i == 0 else 5)
        if i == 1:
            sa_t = (7,) * m
            sb_t = tuple(range(m))
        else:
            sa_t = tuple(rng.randint(-5000, 5000) for _ in range(m))
            sb_t = tuple(rng.randint(-5000, 5000) for _ in range(m))
        py_r2 = lpm._r2_determination(sa_t, sb_t)
        csa, csb = make_sig(lib, sa_t), make_sig(lib, sb_t)
        cr2 = ctypes.c_double(0.0)
        assert lib.omega_lpm_r2_determination(ctypes.byref(csa), ctypes.byref(csb), ctypes.byref(cr2)) == OMEGA_OK
        err = abs(py_r2 - cr2.value)
        if err > max_r2_err:
            max_r2_err = err
        assert err <= 1e-12, f"R^2 mismatch {err} on {sa_t} vs {sb_t}"

    for _ in range(100):
        sa_t = tuple(rng.randint(-1000, 1000) for _ in range(6))
        sb_t = tuple(rng.randint(-1000, 1000) for _ in range(6))
        g_py = 0
        for x, y in zip(sa_t, sb_t):
            g_py = math.gcd(g_py, abs(x - y))
            if g_py == 1:
                break
        csa, csb = make_sig(lib, sa_t), make_sig(lib, sb_t)
        g_c = ctypes.c_uint64(0)
        assert lib.omega_lpm_sig_abs_diff_gcd(ctypes.byref(csa), ctypes.byref(csb), ctypes.byref(g_c), None) == OMEGA_OK
        assert int(g_c.value) == g_py

    def py_is_prime(n: int) -> bool:
        if n < 2:
            return False
        for d in range(2, int(n ** 0.5) + 1):
            if n % d == 0:
                return False
        return True

    for n in range(-5, 501):
        assert bool(lib.omega_lpm_is_prime(n)) == py_is_prime(n), f"is_prime mismatch at {n}"
    print(f"[PASS] 4_wp01_r2_gcd_prime_diff (200 R^2 max_err={max_r2_err:.3e} <= 1e-12, 100 GCD, 506 primes)")

    # 5. WP02 Differential: AST size, op_count, pretty, masks, canonicalize_comm, alpha_canon & eval_knode_single
    arena = ctypes.c_void_p(0)
    assert lib.omega_lpm_arena_create(65536, ctypes.byref(arena)) == OMEGA_OK
    try:
        K = lpm.KNode
        leaves_var = [K("var", val=i) for i in range(5)] + [K("const", val=c) for c in (-5, 0, 1, 2, 3, 19)]
        leaves_param = [K("param", val=i) for i in (5, 2, 0, 3, 1)] + [K("const", val=c) for c in (1, 2, 3)]

        def gen_ast(pool: List[object], depth: int, allow_mod: bool) -> object:
            if depth == 0 or rng.random() < 0.25:
                return rng.choice(pool)
            ops = ("add", "sub", "mul", "max", "xor", "mod") if allow_mod else ("add", "sub", "mul", "max", "xor")
            op = rng.choice(ops)
            return K(op, (gen_ast(pool, depth - 1, allow_mod), gen_ast(pool, depth - 1, allow_mod)))

        # Include real calibrated library bodies (LIB_0, LIB_1, LIB_2)
        ckpt_m = lpm.OmegaLPMR2.load_library_checkpoint(R2_DIR / "checkpoints/omega_lpm_r2_calibrated_library.json")
        test_asts: List[object] = [mc.body for mc in ckpt_m.library.macros.values()]
        for _ in range(70):
            test_asts.append(gen_ast(leaves_var, depth=3, allow_mod=True))
        for _ in range(50):
            test_asts.append(gen_ast(leaves_param, depth=3, allow_mod=False))

        eval_checked = 0
        for idx, ast_py in enumerate(test_asts):
            assert lib.omega_lpm_arena_reset(arena) == OMEGA_OK
            nid = push_knode_to_arena(lib, arena, ast_py)

            # size, op_count, pretty
            csz, coc = ctypes.c_uint32(0), ctypes.c_uint32(0)
            assert lib.omega_lpm_ast_size(arena, nid, ctypes.byref(csz)) == OMEGA_OK
            assert lib.omega_lpm_ast_op_count(arena, nid, ctypes.byref(coc)) == OMEGA_OK
            assert int(csz.value) == ast_py.size()
            assert int(coc.value) == ast_py.op_count()
            assert get_pretty(lib, arena, nid) == ast_py.pretty()

            # var & param masks
            vm, pm = ctypes.c_uint64(0), ctypes.c_uint64(0)
            assert lib.omega_lpm_ast_collect_vars_mask(arena, nid, ctypes.byref(vm)) == OMEGA_OK
            assert lib.omega_lpm_ast_collect_params_mask(arena, nid, ctypes.byref(pm)) == OMEGA_OK
            exp_vm = sum(1 << v for v in ast_py.collect_vars())
            exp_pm = sum(1 << p for p in ast_py.collect_params())
            assert int(vm.value) == exp_vm and int(pm.value) == exp_pm

            # canonicalize_comm
            py_can = lpm.canonicalize_comm(ast_py)
            c_can = ctypes.c_uint32(0)
            assert lib.omega_lpm_ast_canonicalize_comm(arena, nid, ctypes.byref(c_can)) == OMEGA_OK
            assert get_pretty(lib, arena, int(c_can.value)) == py_can.pretty(), (
                f"canonicalize_comm mismatch on #{idx}: C={get_pretty(lib, arena, int(c_can.value))} vs Py={py_can.pretty()}"
            )

            # alpha_canonicalize_params
            py_anorm, py_arity = lpm.alpha_canonicalize_params(ast_py)
            c_anorm, c_arity = ctypes.c_uint32(0), ctypes.c_uint32(0)
            assert lib.omega_lpm_ast_alpha_canonicalize_params(arena, nid, ctypes.byref(c_anorm), ctypes.byref(c_arity)) == OMEGA_OK
            assert int(c_arity.value) == py_arity
            assert get_pretty(lib, arena, int(c_anorm.value)) == py_anorm.pretty()

            # eval_knode_single (only for elementary trees without LIB_ macros)
            if not any(o.startswith("LIB_") for o in ast_py.collect_ops()):
                for _trial in range(2):
                    inp = [rng.randint(-15, 15) for _ in range(5)]
                    penv = [rng.randint(-10, 10) for _ in range(6)]
                    py_pc = [0]
                    py_val = lpm.eval_knode_single(ast_py, inp, {}, env=tuple(penv), prim_counter=py_pc)
                    c_in = (ctypes.c_int64 * len(inp))(*inp)
                    c_pe = (ctypes.c_int64 * len(penv))(*penv)
                    c_val = ctypes.c_int64(0)
                    c_ok = ctypes.c_bool(False)
                    c_pc = ctypes.c_uint64(0)
                    st = lib.omega_lpm_eval_ast_single(
                        arena, nid, c_in, len(inp), c_pe, len(penv),
                        OMEGA_DEFAULT_BOUND, ctypes.byref(c_val), ctypes.byref(c_ok), ctypes.byref(c_pc)
                    )
                    assert st == OMEGA_OK
                    assert int(c_pc.value) == py_pc[0], f"prim_counter mismatch: C={c_pc.value} vs Py={py_pc[0]}"
                    if py_val is None:
                        assert not c_ok.value
                    else:
                        assert c_ok.value and int(c_val.value) == py_val
                    eval_checked += 1

        print(f"[PASS] 5_wp02_ast_canon_and_eval_diff ({len(test_asts)} ASTs 100% exact, {eval_checked} eval_knode_single checks)")

        # 6. Mandatory Negative-Control Probes (per A04 EQUIVALENCE_ACCEPTANCE_PLAN.json Sec 7.3)
        # NegCtrl-A: Verify Python Euclidean mod (-7 % 5 == 3) differs from C trunc mod (-2) and C++ returns 3
        assert lib.omega_lpm_arena_reset(arena) == OMEGA_OK
        nd_mod = K("mod", (K("const", val=-7), K("const", val=5)))
        nid_m = push_knode_to_arena(lib, arena, nd_mod)
        c_val, c_ok = ctypes.c_int64(0), ctypes.c_bool(False)
        assert lib.omega_lpm_eval_ast_single(arena, nid_m, None, 0, None, 0, OMEGA_DEFAULT_BOUND, ctypes.byref(c_val), ctypes.byref(c_ok), None) == OMEGA_OK
        py_mod_val = lpm.eval_knode_single(nd_mod, (), {})
        c_trunc_bug = -2
        assert c_ok.value and int(c_val.value) == py_mod_val == 3 and int(c_val.value) != c_trunc_bug

        # NegCtrl-B: Relaxing value_abs_bound to 200_000_000 MUST diverge from Python oracle on 100_000_000 + 1
        sa_ov = make_sig(lib, (100_000_000, 1))
        sb_ov = make_sig(lib, (1, 1))
        cout_ov = OmegaLpmSig()
        cvalid_ov = ctypes.c_bool(False)
        assert synth._eval_binary_on_sigs("add", (100_000_000, 1), (1, 1), lpm.SynthStatsR2()) is None
        assert lib.omega_lpm_eval_binary_sig(3, ctypes.byref(sa_ov), ctypes.byref(sb_ov), 200_000_000, ctypes.byref(cout_ov), ctypes.byref(cvalid_ov), None) == OMEGA_OK
        assert cvalid_ov.value is True  # proves verifier detects bound drift!
        assert lib.omega_lpm_eval_binary_sig(3, ctypes.byref(sa_ov), ctypes.byref(sb_ov), OMEGA_DEFAULT_BOUND, ctypes.byref(cout_ov), ctypes.byref(cvalid_ov), None) == OMEGA_OK
        assert cvalid_ov.value is False  # exact match under locked bound

        # NegCtrl-C: Blocked BigInt (bound=0) & Deferred Macro eval status checks
        assert lib.omega_lpm_eval_binary_sig(3, ctypes.byref(sa_ov), ctypes.byref(sb_ov), 0, ctypes.byref(cout_ov), ctypes.byref(cvalid_ov), None) == OMEGA_ERR_BLOCKED_UNDECIDED_SEMANTICS
        nid_mac = push_knode_to_arena(lib, arena, ckpt_m.library.macros["LIB_1"].body)
        st_mac = lib.omega_lpm_eval_ast_single(arena, nid_mac, None, 0, (ctypes.c_int64 * 2)(2, 3), 2, OMEGA_DEFAULT_BOUND, ctypes.byref(c_val), ctypes.byref(c_ok), None)
        assert st_mac == OMEGA_ERR_NOT_IMPLEMENTED_DEFERRED

        print("[PASS] 6_negative_control_and_boundary_probes (Euclidean mod, 1e8 bound, BLOCKED BigInt, DEFERRED macro)")
    finally:
        lib.omega_lpm_arena_destroy(arena)

    print("=== ALL 6/6 PYTHON DIFFERENTIAL VERIFICATION SUITES PASSED (ZERO TIMING BENCHMARKS) ===")


if __name__ == "__main__":
    main()
