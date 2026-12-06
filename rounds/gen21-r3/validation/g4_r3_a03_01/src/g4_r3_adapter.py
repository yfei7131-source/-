"""PROJECT Ω — G4-R3-A03-01 V1.0: Independent A03 Validation Adapter & OS Observer.

Strictly independent from A02's `native_harness_v2.py`:
- Verifies exact Git blobs and SHA256 digests of every locked file against `DEPENDENCY_LOCK.json`
  directly via `git show` (fails closed on any mismatch).
- Exports locked C source into isolated `/tmp/omega_v3_scratch/A03/g4_r3_a03_01/` directories
  and compiles with locked flags (`gcc -O2 -std=c11 -Wall -Wextra -Werror`).
- Audits compiled binary disassembly via `objdump -d` to prove non-elision of the iterative LCG
  work loops (`run_lcg_task_plain` and `run_lcg_task_bounded`).
- Implements A03's own iterative & affine mod-2^32 LCG oracles, FNV-1a-64, and 64-byte
  `OmegaCheckpointV2` binary encoder/decoder.
- Provides an independent read-only OS observer (`clock_getcpuclockid`, `cpu.stat`, `wait4`) with
  ZERO observer IPC calls during timed episodes, measuring both controller internal boundaries
  and caller end-to-end submission-to-parsed-delivery wall/CPU boundaries.
"""

from __future__ import annotations

import ctypes
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
VAL_DIR = SRC_DIR.parent
REPO_ROOT = VAL_DIR.parent.parent.parent.parent
LOCK_PATH = VAL_DIR / "DEPENDENCY_LOCK.json"
SCRATCH_ROOT = Path("/tmp/omega_v3_scratch/A03/g4_r3_a03_01")
HEAVY_BENCH_LOCK = Path("/tmp/omega_v3_shared/heavy_bench.lock")

BUILD_FLAGS: Tuple[str, ...] = ("-O2", "-std=c11", "-Wall", "-Wextra", "-Werror")

# Protocol constants audited directly from omega_native_proto_v2.h
CKPT_MAGIC = 0x4B474D4F
CKPT_SCHEMA_V1 = 1
CKPT_SCHEMA_V2 = 2
LCG_ALGO_V1 = 1

MODE_N0_PLAIN = 0
MODE_N1_BOUNDED = 1

TASK_LCG_V1 = 1
TASK_NONCOOP_SPIN = 101
TASK_FORK_ESCAPE = 102
TASK_UNSUPPORTED = 999

# Little-endian 64-byte OmegaCheckpointV2 binary layout:
# magic(u32), schema_version(u16), task_kind(u16), algo_version(u32), seed(u32),
# total_iters(u64), completed_iters(u64), state_x(u32), slice_index(u32),
# reported_cum_cpu_ns(u64), provenance_tag(u64), fnv1a_checksum(u64)
CKPT_V2_STRUCT = struct.Struct("<IHHIIQQIIQQQ")
assert CKPT_V2_STRUCT.size == 64


# ============================================================================
# A03 Independent LCG Oracle & Checkpoint Binary Codec
# ============================================================================

def a03_lcg_iterative(seed: int, steps: int) -> int:
    """Direct O(n) iterative reference for LCG(seed, steps) mod 2^32."""
    x = (int(seed) * 2654435761) & 0xFFFFFFFF
    for _ in range(int(steps)):
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return x


def a03_lcg_affine(seed: int, steps: int) -> int:
    """Independent O(log n) affine exponentiation oracle for LCG(seed, steps) mod 2^32."""
    x0 = (int(seed) * 2654435761) & 0xFFFFFFFF
    a, c = 1664525, 1013904223
    ra, rc = 1, 0
    n = int(steps)
    while n > 0:
        if n & 1:
            ra = (a * ra) & 0xFFFFFFFF
            rc = (a * rc + c) & 0xFFFFFFFF
        c = (a * c + c) & 0xFFFFFFFF
        a = (a * a) & 0xFFFFFFFF
        n >>= 1
    return (ra * x0 + rc) & 0xFFFFFFFF


def a03_lcg_expected_output(seed: int, total_iters: int) -> str:
    return f"{a03_lcg_affine(seed, total_iters)}\n"


def a03_fnv1a64(buf: bytes) -> int:
    h = 0xCBF29CE484222325
    for byte in buf:
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def a03_decode_ckpt_v2(hex_str: str) -> Dict[str, Any]:
    raw = bytes.fromhex(hex_str)
    if len(raw) != 64:
        raise ValueError(f"Expected 64-byte checkpoint, got {len(raw)} bytes")
    vals = CKPT_V2_STRUCT.unpack(raw)
    exp_cs = a03_fnv1a64(raw[:56])
    return {
        "raw_len": len(raw),
        "magic": vals[0],
        "schema_version": vals[1],
        "task_kind": vals[2],
        "algo_version": vals[3],
        "seed": vals[4],
        "total_iters": vals[5],
        "completed_iters": vals[6],
        "state_x": vals[7],
        "slice_index": vals[8],
        "reported_cum_cpu_ns": vals[9],
        "provenance_tag": vals[10],
        "fnv1a_checksum": vals[11],
        "checksum_valid": vals[11] == exp_cs,
        "prefix40_hex": raw[:40].hex(),
        "prefix48_hex": raw[:48].hex(),
    }


def a03_encode_ckpt_v2(
    *,
    magic: int = CKPT_MAGIC,
    schema_version: int = CKPT_SCHEMA_V2,
    task_kind: int = TASK_LCG_V1,
    algo_version: int = LCG_ALGO_V1,
    seed: int,
    total_iters: int,
    completed_iters: int,
    state_x: int,
    slice_index: int,
    reported_cum_cpu_ns: int = 0,
    provenance_tag: int = 0,
    override_checksum: Optional[int] = None,
) -> str:
    body = struct.pack(
        "<IHHIIQQIIQQ",
        magic,
        schema_version,
        task_kind,
        algo_version,
        seed,
        total_iters,
        completed_iters,
        state_x,
        slice_index,
        reported_cum_cpu_ns,
        provenance_tag,
    )
    cs = a03_fnv1a64(body) if override_checksum is None else override_checksum
    return (body + struct.pack("<Q", cs)).hex()


# ============================================================================
# Dependency Lock Verification & Isolated Compilation
# ============================================================================

def load_dependency_lock() -> Dict[str, Any]:
    return json.loads(LOCK_PATH.read_text(encoding="utf-8"))


def git_show_bytes(commit: str, rel_path: str, repo_root: Path = REPO_ROOT) -> bytes:
    return subprocess.check_output(["git", "show", f"{commit}:{rel_path}"], cwd=str(repo_root))


def git_blob_sha1(commit: str, rel_path: str, repo_root: Path = REPO_ROOT) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", f"{commit}:{rel_path}"], cwd=str(repo_root), text=True
    ).strip()


def verify_all_locked_dependencies(repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    """Verify every locked commit, blob SHA1, byte length, and SHA256; fail closed on any drift."""
    lock = load_dependency_lock()
    verified_commits: Dict[str, str] = {}
    for cname, csha in lock["locked_commits"].items():
        actual = subprocess.check_output(
            ["git", "rev-parse", "--verify", f"{csha}^{{commit}}"], cwd=str(repo_root), text=True
        ).strip()
        if actual != csha:
            raise RuntimeError(f"Locked commit mismatch for {cname}: expected {csha}, got {actual}")
        verified_commits[cname] = actual

    verified_files: Dict[str, Dict[str, Any]] = {}
    for key, spec in lock["locked_files"].items():
        csha = spec["commit"]
        rel = spec["rel_path"]
        blob = git_blob_sha1(csha, rel, repo_root)
        raw = git_show_bytes(csha, rel, repo_root)
        sha = hashlib.sha256(raw).hexdigest()
        if blob != spec["git_blob"] or sha != spec["sha256"] or len(raw) != spec["bytes"]:
            raise RuntimeError(
                f"Locked file drift on {key} ({csha}:{rel}): "
                f"blob={blob} (exp {spec['git_blob']}), sha={sha} (exp {spec['sha256']}), "
                f"bytes={len(raw)} (exp {spec['bytes']})"
            )
        verified_files[key] = {
            "commit": csha,
            "rel_path": rel,
            "git_blob": blob,
            "sha256": sha,
            "bytes": len(raw),
            "verified": True,
        }

    return {
        "all_verified": True,
        "commits_verified": len(verified_commits),
        "files_verified": len(verified_files),
        "commits": verified_commits,
        "files": verified_files,
    }


def compile_locked_runners(repo_root: Path = REPO_ROOT) -> Dict[str, Any]:
    """Export verified C sources from git blobs into isolated scratch and compile cleanly."""
    lock = load_dependency_lock()
    build_dir = SCRATCH_ROOT / "isolated_build"
    if build_dir.exists():
        shutil.rmtree(build_dir)
    build_dir.mkdir(parents=True, exist_ok=True)

    # Export R3-V2 C + header
    v2_src_dir = build_dir / "v2"
    v2_src_dir.mkdir()
    for key, fname in (("R3_V2_PROTO_H", "omega_native_proto_v2.h"), ("R3_V2_RUNNER_C", "omega_native_runner_v2.c")):
        spec = lock["locked_files"][key]
        raw = git_show_bytes(spec["commit"], spec["rel_path"], repo_root)
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise RuntimeError(f"SHA256 verification failed on export for {key}")
        (v2_src_dir / fname).write_bytes(raw)

    bin_v2 = build_dir / "omega_native_runner_v2_a03"
    gcc_v2 = subprocess.run(
        ["gcc", *BUILD_FLAGS, str(v2_src_dir / "omega_native_runner_v2.c"), "-o", str(bin_v2)],
        capture_output=True,
        text=True,
        check=False,
    )
    if gcc_v2.returncode != 0:
        raise RuntimeError(f"gcc V2 failed (rc={gcc_v2.returncode}):\n{gcc_v2.stderr}")
    bin_v2_sha = hashlib.sha256(bin_v2.read_bytes()).hexdigest()

    # Export read-only R3-01 runner C + proto header for differential counterexample reproduction
    r3_src_dir = build_dir / "r3_01"
    r3_src_dir.mkdir()
    r3_c_spec = lock["locked_files"]["R3_01_RUNNER_C"]
    r3_c_raw = git_show_bytes(r3_c_spec["commit"], r3_c_spec["rel_path"], repo_root)
    if hashlib.sha256(r3_c_raw).hexdigest() != r3_c_spec["sha256"]:
        raise RuntimeError("SHA256 verification failed on export for R3_01_RUNNER_C")
    (r3_src_dir / "omega_native_runner.c").write_bytes(r3_c_raw)
    r3_h_raw = git_show_bytes(
        r3_c_spec["commit"],
        "rounds/gen21-r3/metering/g4_r3_a02_01/src/omega_native_proto.h",
        repo_root,
    )
    (r3_src_dir / "omega_native_proto.h").write_bytes(r3_h_raw)

    bin_r3 = build_dir / "omega_native_runner_r3_ro_a03"
    gcc_r3 = subprocess.run(
        ["gcc", *BUILD_FLAGS, str(r3_src_dir / "omega_native_runner.c"), "-o", str(bin_r3)],
        capture_output=True,
        text=True,
        check=False,
    )
    if gcc_r3.returncode != 0:
        raise RuntimeError(f"gcc R3-01 failed (rc={gcc_r3.returncode}):\n{gcc_r3.stderr}")
    bin_r3_sha = hashlib.sha256(bin_r3.read_bytes()).hexdigest()

    gcc_ver = subprocess.check_output(["gcc", "--version"], text=True).splitlines()[0].strip()

    # Audit disassembly of V2 binary for LCG iterative loop non-elision
    disasm_audit = audit_v2_disassembly(bin_v2)

    return {
        "gcc_version": gcc_ver,
        "build_flags": list(BUILD_FLAGS),
        "v2_source_dir": str(v2_src_dir),
        "bin_v2_path": str(bin_v2),
        "bin_v2_sha256": bin_v2_sha,
        "bin_r3_ro_path": str(bin_r3),
        "bin_r3_ro_sha256": bin_r3_sha,
        "disassembly_non_elision_audit": disasm_audit,
    }


def audit_v2_disassembly(bin_path: Path) -> Dict[str, Any]:
    """Verify via objdump that the LCG loops are compiled as actual iterative loops (not closed-form/elided)."""
    out = subprocess.check_output(["objdump", "-d", str(bin_path)], text=True)
    # Search for LCG multiplier 0x19660d (1664525) and increment 0x3c6ef35f (1013904223) inside functions
    func_blocks: Dict[str, str] = {}
    cur_name: Optional[str] = None
    cur_lines: List[str] = []
    hdr_re = re.compile(r"^[0-9a-f]+\s+<([^>]+)>:")
    for ln in out.splitlines():
        m = hdr_re.match(ln)
        if m:
            if cur_name is not None:
                func_blocks[cur_name] = "\n".join(cur_lines)
            cur_name = m.group(1)
            cur_lines = [ln]
        elif cur_name is not None:
            cur_lines.append(ln)
    if cur_name is not None:
        func_blocks[cur_name] = "\n".join(cur_lines)

    matches: Dict[str, Dict[str, Any]] = {}
    for fname, body in func_blocks.items():
        has_mul_const = "19660d" in body.lower()
        has_add_const = "3c6ef35f" in body.lower()
        has_imul = "imul" in body.lower()
        if has_mul_const or has_add_const or "lcg" in fname.lower() or "worker" in fname.lower():
            if has_mul_const and has_add_const and has_imul:
                # Check backward branch (loop) by counting jumps / loop instructions
                jmp_lines = [l for l in body.splitlines() if re.search(r"\b(jne|jb|jae|jl|jle|jg|jge|jmp)\b", l)]
                matches[fname] = {
                    "has_lcg_multiplier_0x19660d": has_mul_const,
                    "has_lcg_increment_0x3c6ef35f": has_add_const,
                    "has_imul_instruction": has_imul,
                    "branch_instruction_count": len(jmp_lines),
                    "instruction_lines": len(body.splitlines()),
                }

    return {
        "objdump_verified": len(matches) > 0,
        "lcg_functions_found": matches,
        "non_elision_confirmed": any(
            v["has_lcg_multiplier_0x19660d"] and v["has_lcg_increment_0x3c6ef35f"] and v["branch_instruction_count"] > 0
            for v in matches.values()
        ),
    }


# ============================================================================
# Delegated Cgroup v2 Root Acquisition (Zero-Fork D-Bus via Verified R3-A Blob)
# ============================================================================

_R3A_HELPER_CACHE: Optional[Any] = None


def acquire_delegated_cgroup_root(repo_root: Path = REPO_ROOT) -> Tuple[str, str, int, int]:
    """Acquire delegated cgroup v2 scope root using verified isolated export of R3-A zero-fork D-Bus helper."""
    global _R3A_HELPER_CACHE
    if _R3A_HELPER_CACHE is None:
        lock = load_dependency_lock()
        spec = lock["locked_files"]["R3A_RUNTIME"]
        raw = git_show_bytes(spec["commit"], spec["rel_path"], repo_root)
        if hashlib.sha256(raw).hexdigest() != spec["sha256"]:
            raise RuntimeError("R3A_RUNTIME SHA256 mismatch during D-Bus helper export")
        helper_dir = SCRATCH_ROOT / "r3a_dbus_helper"
        helper_dir.mkdir(parents=True, exist_ok=True)
        helper_p = helper_dir / "persistent_worker_runtime_r3a_ro.py"
        helper_p.write_bytes(raw)
        sp = importlib.util.spec_from_file_location("a03_r3a_dbus_helper_ro", str(helper_p))
        assert sp is not None and sp.loader is not None
        mod = importlib.util.module_from_spec(sp)
        sys.modules["a03_r3a_dbus_helper_ro"] = mod
        sp.loader.exec_module(mod)
        _R3A_HELPER_CACHE = mod
    return _R3A_HELPER_CACHE._acquire_delegated_cgroup_v2()


def get_os_clock_resolutions() -> Dict[str, Any]:
    return {
        "CLOCK_MONOTONIC_res_ns": int(round(time.clock_getres(time.CLOCK_MONOTONIC) * 1_000_000_000)),
        "CLOCK_PROCESS_CPUTIME_ID_res_ns": int(round(time.clock_getres(time.CLOCK_PROCESS_CPUTIME_ID) * 1_000_000_000)),
        "cgroup_v2_cpu_stat_unit_ns": 1_000,
        "wait4_rusage_timeval_unit_ns": 1_000,
        "sc_clk_tck_hz": int(os.sysconf("SC_CLK_TCK")),
    }


@contextmanager
def exclusive_heavy_bench_lock(owner_label: str = "A03_G4_R3_A03_01") -> Iterator[None]:
    """Acquire `/tmp/omega_v3_shared/heavy_bench.lock` exclusively and update holder status cleanly."""
    HEAVY_BENCH_LOCK.parent.mkdir(parents=True, exist_ok=True)
    holder_p = HEAVY_BENCH_LOCK.parent / "heavy_bench.holder"
    fd = os.open(str(HEAVY_BENCH_LOCK), os.O_CREAT | os.O_RDWR, 0o666)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        holder_p.write_text(f"{owner_label} pid={os.getpid()} ts={time.time():.3f}\n", encoding="utf-8")
        yield
    finally:
        try:
            holder_p.write_text("IDLE\n", encoding="utf-8")
        except OSError:
            pass
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


# ============================================================================
# Independent Read-Only OS Observer & Native Runner V2 Session Driver
# ============================================================================

class _CTimespec(ctypes.Structure):
    _fields_ = [("tv_sec", ctypes.c_long), ("tv_nsec", ctypes.c_long)]


class A03IndependentOsObserver:
    """Strictly read-only external OS observer with zero controller IPC during timed episodes."""

    def __init__(self) -> None:
        self.observer_self_cpu_ns: int = 0
        self.observer_self_wall_ns: int = 0
        self.read_calls_count: int = 0
        self._libc = ctypes.CDLL("libc.so.6", use_errno=True)
        self._libc.clock_getcpuclockid.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        self._libc.clock_getcpuclockid.restype = ctypes.c_int
        self._libc.clock_gettime.argtypes = [ctypes.c_int, ctypes.POINTER(_CTimespec)]
        self._libc.clock_gettime.restype = ctypes.c_int

    def read_pid_cpu_ns(self, pid: int) -> Optional[int]:
        if pid <= 0:
            return None
        c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        w0 = time.monotonic_ns()
        try:
            self.read_calls_count += 1
            clk_id = ctypes.c_int(0)
            if self._libc.clock_getcpuclockid(int(pid), ctypes.byref(clk_id)) != 0:
                return None
            ts = _CTimespec()
            if self._libc.clock_gettime(clk_id.value, ctypes.byref(ts)) != 0:
                return None
            return int(ts.tv_sec) * 1_000_000_000 + int(ts.tv_nsec)
        finally:
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - c0)
            self.observer_self_wall_ns += max(0, time.monotonic_ns() - w0)

    def read_cgroup_cpu_ns(self, cg_dir: str) -> Optional[int]:
        if not cg_dir:
            return None
        c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        w0 = time.monotonic_ns()
        try:
            self.read_calls_count += 1
            with open(os.path.join(cg_dir, "cpu.stat"), "r", encoding="ascii") as fh:
                for line in fh:
                    if line.startswith("usage_usec "):
                        return int(line.split()[1]) * 1_000
            return None
        except OSError:
            return None
        finally:
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - c0)
            self.observer_self_wall_ns += max(0, time.monotonic_ns() - w0)

    def count_cgroup_subdirs(self, cg_root: str, prefix: str = "nw2_") -> int:
        c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        w0 = time.monotonic_ns()
        try:
            self.read_calls_count += 1
            return sum(
                1
                for name in os.listdir(cg_root)
                if name.startswith(prefix) and os.path.isdir(os.path.join(cg_root, name))
            )
        except OSError:
            return -1
        finally:
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - c0)
            self.observer_self_wall_ns += max(0, time.monotonic_ns() - w0)


class A03NativeRunnerSession:
    """Independent A03 session driver for `omega_native_runner_v2` (and read-only `R3-01`)."""

    def __init__(
        self,
        *,
        bin_path: Path,
        pin_cpu: bool = True,
        formal_mode: bool = True,
        ckpt_dir: Optional[Path] = None,
        is_legacy_r3_ro: bool = False,
        repo_root: Path = REPO_ROOT,
    ) -> None:
        self.bin_path = Path(bin_path)
        self.pin_cpu = bool(pin_cpu)
        self.formal_mode = bool(formal_mode)
        self.is_legacy_r3_ro = bool(is_legacy_r3_ro)
        self.observer = A03IndependentOsObserver()
        self.clock_resolutions = get_os_clock_resolutions()
        self.caller_driver_cpu_ns: int = 0

        self.session_outer_wall_t0_ns = time.monotonic_ns()
        self.cg_root, self.delegation_method, self.dbus_init_cpu_ns, self.dbus_init_wall_ns = (
            acquire_delegated_cgroup_root(repo_root)
        )
        self._owned_ckpt_tmp: Optional[Path] = None
        if ckpt_dir is None:
            self._owned_ckpt_tmp = Path(tempfile.mkdtemp(prefix="a03_nat_v2_ckpt_"))
            self.ckpt_dir = self._owned_ckpt_tmp
        else:
            ckpt_dir.mkdir(parents=True, exist_ok=True)
            self.ckpt_dir = ckpt_dir

        cmd = [
            str(self.bin_path),
            "--cgroup-root",
            self.cg_root,
            "--ckpt-dir",
            str(self.ckpt_dir),
            "--pin-cpu",
            "1" if self.pin_cpu else "0",
        ]
        if not self.is_legacy_r3_ro:
            cmd.extend(["--formal-mode", "1" if self.formal_mode else "0"])

        self.controller_spawn_wall_t0_ns = time.monotonic_ns()
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.info, _ = self._cmd_timed("INFO")
        self.controller_pid = int(self.info["controller_pid"])

        self._active_worker_alive: bool = bool(self.info.get("worker_alive", False))
        self._active_worker_pid: int = int(self.info.get("worker_pid", -1))
        self._active_worker_cg_dir: str = str(self.info.get("worker_cg_dir", ""))

        self.final_lifecycle: Optional[Dict[str, Any]] = None
        self.wait4_controller_tree_cpu_ns: Optional[int] = None
        self.session_controller_lifetime_wall_ns: Optional[int] = None
        self.session_full_external_wall_ns: Optional[int] = None
        self._closed = False

    def __enter__(self) -> "A03NativeRunnerSession":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _cmd_timed(self, line: str) -> Tuple[Dict[str, Any], Dict[str, int]]:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        w0 = time.monotonic_ns()
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        resp_line = self.proc.stdout.readline()
        w_recv = time.monotonic_ns()
        if not resp_line:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"runner EOF on cmd={line!r}; stderr={err!r}")
        parsed = json.loads(resp_line)
        w_done = time.monotonic_ns()
        c1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        drv_cpu = max(0, c1 - c0)
        self.caller_driver_cpu_ns += drv_cpu
        return parsed, {
            "caller_send_to_recv_wall_ns": max(0, w_recv - w0),
            "caller_json_parse_wall_ns": max(0, w_done - w_recv),
            "caller_submission_to_parsed_delivery_wall_ns": max(0, w_done - w0),
            "caller_driver_cpu_ns": drv_cpu,
        }

    def _sync_worker_mirror(self, rec: Dict[str, Any]) -> None:
        cmd = rec.get("cmd")
        if cmd == "RUN_RESULT" and "active_worker_alive" in rec:
            self._active_worker_alive = bool(rec["active_worker_alive"])
            self._active_worker_pid = int(rec.get("active_worker_pid", -1))
            self._active_worker_cg_dir = str(rec.get("active_worker_cg_dir", ""))
        elif cmd == "WARM_START" and rec.get("ok"):
            self._active_worker_alive = True
            self._active_worker_pid = int(rec.get("worker_pid", -1))
            self._active_worker_cg_dir = str(rec.get("worker_cg_dir", ""))
        elif cmd == "RETIRE_WORKER":
            self._active_worker_alive = False
            self._active_worker_pid = -1
            self._active_worker_cg_dir = ""

    def send_raw_cmd(self, raw_line: str) -> Tuple[Dict[str, Any], Dict[str, int]]:
        rec, timing = self._cmd_timed(raw_line)
        self._sync_worker_mirror(rec)
        return rec, timing

    def send_pipelined_raw_cmds(self, raw_lines: List[str]) -> List[Dict[str, Any]]:
        """Write multiple commands back-to-back before reading responses to test pipelined serialization."""
        assert self.proc.stdin is not None and self.proc.stdout is not None
        for ln in raw_lines:
            self.proc.stdin.write(ln + "\n")
        self.proc.stdin.flush()
        results: List[Dict[str, Any]] = []
        for ln in raw_lines:
            resp_line = self.proc.stdout.readline()
            if not resp_line:
                err = self.proc.stderr.read() if self.proc.stderr else ""
                raise RuntimeError(f"runner EOF during pipeline on cmd={ln!r}; stderr={err!r}")
            rec = json.loads(resp_line)
            self._sync_worker_mirror(rec)
            results.append(rec)
        return results

    def warm_start(self, owner_tag: str = "SHARED_POOL") -> Dict[str, Any]:
        cmd = "WARM_START" if self.is_legacy_r3_ro else f"WARM_START {owner_tag}"
        res, _ = self._cmd_timed(cmd)
        if self.is_legacy_r3_ro:
            self.info, _ = self._cmd_timed("INFO")
            self._active_worker_alive = bool(self.info.get("worker_alive", False))
            self._active_worker_pid = int(self.info.get("worker_pid", -1))
            self._active_worker_cg_dir = str(self.info.get("worker_cg_dir", ""))
        else:
            self._sync_worker_mirror(res)
        return res

    def retire_worker(self, owner_tag: str = "SHARED_POOL") -> Dict[str, Any]:
        cmd = "RETIRE_WORKER" if self.is_legacy_r3_ro else f"RETIRE_WORKER {owner_tag}"
        res, _ = self._cmd_timed(cmd)
        self._sync_worker_mirror(res)
        return res

    def run_episode(
        self,
        *,
        episode_id: str,
        mode: int,
        task_kind: int,
        seed: int,
        total_iters: int,
        max_cpu_ns: int,
        max_wall_ns: int,
        max_ops_per_slice: int,
        declared_ops_per_slice: int,
        check_stride: int,
        coop_reserve_cpu_ns: int = 0,
        coop_reserve_wall_ns: int = 0,
        force_pause_after_ops: int = 0,
        force_fresh: bool = False,
        force_retire_after: bool = False,
        checkpoint_hex: Optional[str] = None,
        observe_live_os: bool = True,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        w_alive_pre = self._active_worker_alive
        w_pid_pre = self._active_worker_pid
        w_cg_pre = self._active_worker_cg_dir

        ctrl_cpu0 = self.observer.read_pid_cpu_ns(self.controller_pid) if observe_live_os else None
        w_cg0 = self.observer.read_cgroup_cpu_ns(w_cg_pre) if (observe_live_os and w_alive_pre) else None
        w_clk0 = self.observer.read_pid_cpu_ns(w_pid_pre) if (observe_live_os and w_alive_pre) else None

        ck_arg = checkpoint_hex if checkpoint_hex is not None else "NONE"
        cmd = (
            f"RUN {episode_id} {int(mode)} {int(task_kind)} {int(seed)} {int(total_iters)} "
            f"{int(max_cpu_ns)} {int(max_wall_ns)} {int(max_ops_per_slice)} {int(declared_ops_per_slice)} "
            f"{int(check_stride)} {int(coop_reserve_cpu_ns)} {int(coop_reserve_wall_ns)} "
            f"{int(force_pause_after_ops)} {1 if force_fresh else 0} {1 if force_retire_after else 0} {ck_arg}"
        )

        rec, timing = self._cmd_timed(cmd)
        self._sync_worker_mirror(rec)

        obs: Dict[str, Any] = dict(timing)
        obs["observer_ipc_calls_during_episode"] = 0
        if observe_live_os:
            ctrl_cpu1 = self.observer.read_pid_cpu_ns(self.controller_pid)
            w_alive_post = self._active_worker_alive
            w_pid_post = self._active_worker_pid
            w_cg_post = self._active_worker_cg_dir

            same_live_worker = (
                w_alive_pre
                and w_alive_post
                and (w_pid_pre == w_pid_post)
                and (w_cg_pre == w_cg_post)
                and (not bool(rec.get("worker_spawned", False)))
                and (not bool(rec.get("worker_recycled_after_episode", False)))
            )
            indep_cg_delta = None
            indep_wclk_delta = None
            if same_live_worker:
                w_cg1 = self.observer.read_cgroup_cpu_ns(w_cg_post)
                w_clk1 = self.observer.read_pid_cpu_ns(w_pid_post)
                if w_cg0 is not None and w_cg1 is not None:
                    indep_cg_delta = max(0, w_cg1 - w_cg0)
                if w_clk0 is not None and w_clk1 is not None:
                    indep_wclk_delta = max(0, w_clk1 - w_clk0)

            indep_ctrl_delta = (
                max(0, ctrl_cpu1 - ctrl_cpu0) if (ctrl_cpu0 is not None and ctrl_cpu1 is not None) else None
            )
            obs.update(
                {
                    "same_live_worker_observed": same_live_worker,
                    "indep_worker_cg_delta_ns": indep_cg_delta,
                    "indep_worker_clock_delta_ns": indep_wclk_delta,
                    "indep_controller_clock_delta_ns": indep_ctrl_delta,
                    "worker_cg_vs_runner_diff_ns": (
                        (indep_cg_delta - rec["measured_cpu_ns"])
                        if (indep_cg_delta is not None and rec.get("admitted"))
                        else None
                    ),
                }
            )
        return rec, obs

    def close(self) -> Dict[str, Any]:
        if self._closed:
            return self.final_lifecycle or {}
        self._closed = True
        try:
            self.final_lifecycle, _ = self._cmd_timed("QUIT")
        except Exception:
            self.final_lifecycle = {}
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            _wpid, _wst, ru = os.wait4(self.proc.pid, 0)
            self.wait4_controller_tree_cpu_ns = (
                int(round(ru.ru_utime * 1_000_000)) * 1_000 + int(round(ru.ru_stime * 1_000_000)) * 1_000
            )
            self.proc.returncode = os.waitstatus_to_exitcode(_wst)
        except ChildProcessError:
            self.proc.wait(timeout=5)
        for stream in (self.proc.stdout, self.proc.stderr):
            try:
                if stream:
                    stream.close()
            except OSError:
                pass
        t_end = time.monotonic_ns()
        self.session_controller_lifetime_wall_ns = max(0, t_end - self.controller_spawn_wall_t0_ns)
        self.session_full_external_wall_ns = max(0, t_end - self.session_outer_wall_t0_ns)
        if self._owned_ckpt_tmp is not None:
            shutil.rmtree(self._owned_ckpt_tmp, ignore_errors=True)
        return self.final_lifecycle or {}
