"""PROJECT Ω — G4-R3-A02-01 (Work Package R3-B): Native Runner Driver & Independent OS Observer.

Wraps the compiled pure-C `omega_native_runner` binary (shared identically by N0 and N1),
manages delegated cgroup v2 acquisition (zero-fork AF_UNIX D-Bus), and runs an independent
read-only OS observer (`cpu.stat` + `clock_getcpuclockid` + post-exit `wait4`) strictly
separate from production metering costs.
"""

from __future__ import annotations

import ctypes
import hashlib
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parent
R3_DIR = SRC_DIR.parent

BUILD_FLAGS: Tuple[str, ...] = ("-O2", "-std=c11", "-Wall", "-Wextra", "-Werror")
DEFAULT_BIN_PATH = Path("/tmp/omega_v3_scratch/A02/g4_r3_bin/omega_native_runner")

# Mirror exact C constants from omega_native_proto.h
OMEGA_CKPT_MAGIC = 0x4B474D4F
OMEGA_CKPT_SCHEMA_VER = 1
OMEGA_LCG_ALGO_VER = 1
OMEGA_MODE_N0_PLAIN = 0
OMEGA_MODE_N1_BOUNDED = 1
OMEGA_TASK_LCG_V1 = 1
OMEGA_TASK_NONCOOP_SPIN = 101
OMEGA_TASK_FORK_ESCAPE = 102
OMEGA_TASK_UNSUPPORTED = 999
OMEGA_CKPT_STRUCT_FMT = "<IHHIIQQIIQQQ"  # 64 bytes exact
assert struct.calcsize(OMEGA_CKPT_STRUCT_FMT) == 64


def expected_lcg_output(seed: int, total_iters: int) -> str:
    """Exact A03 LCG reference implementation (Section 5.2)."""
    x = (seed * 2654435761) & 0xFFFFFFFF
    for _ in range(total_iters):
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return f"{x}\n"


def fnv1a64(data: bytes) -> int:
    h = 14695981039346656037
    for b in data:
        h ^= b
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def decode_checkpoint_hex(ckpt_hex: str) -> Dict[str, Any]:
    raw = bytes.fromhex(ckpt_hex)
    if len(raw) != 64:
        raise ValueError(f"Expected 64 bytes, got {len(raw)}")
    fields = struct.unpack(OMEGA_CKPT_STRUCT_FMT, raw)
    exp_cs = fnv1a64(raw[:56])
    return {
        "magic": fields[0],
        "schema_version": fields[1],
        "task_kind": fields[2],
        "algo_version": fields[3],
        "seed": fields[4],
        "total_iters": fields[5],
        "completed_iters": fields[6],
        "state_x": fields[7],
        "slice_index": fields[8],
        "cumulative_worker_cpu_ns": fields[9],
        "reserved_zero": fields[10],
        "fnv1a_checksum": fields[11],
        "checksum_valid": (fields[11] == exp_cs),
    }


def encode_checkpoint_hex(
    *,
    magic: int = OMEGA_CKPT_MAGIC,
    schema_version: int = OMEGA_CKPT_SCHEMA_VER,
    task_kind: int = OMEGA_TASK_LCG_V1,
    algo_version: int = OMEGA_LCG_ALGO_VER,
    seed: int,
    total_iters: int,
    completed_iters: int,
    state_x: int,
    slice_index: int,
    cumulative_worker_cpu_ns: int = 0,
    reserved_zero: int = 0,
    override_checksum: Optional[int] = None,
) -> str:
    prefix = struct.pack(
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
        cumulative_worker_cpu_ns,
        reserved_zero,
    )
    cs = fnv1a64(prefix) if override_checksum is None else override_checksum
    return (prefix + struct.pack("<Q", cs)).hex()


def compile_native_runner(bin_path: Path = DEFAULT_BIN_PATH) -> Tuple[Path, str]:
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    src_c = SRC_DIR / "omega_native_runner.c"
    cmd = ["gcc", *BUILD_FLAGS, str(src_c), "-o", str(bin_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"gcc failed (rc={proc.returncode}):\n{proc.stderr}")
    return bin_path, hashlib.sha256(bin_path.read_bytes()).hexdigest()


def _load_r3a_module() -> Any:
    mod_name = "g4_r3a_cg_helper"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    p = SRC_DIR / "persistent_worker_runtime_r3a.py"
    spec = importlib.util.spec_from_file_location(mod_name, str(p))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def acquire_delegated_cgroup_root() -> Tuple[str, str, int, int]:
    """Acquire writable delegated cgroup v2 root via R3-A zero-fork D-Bus helper."""
    r3a = _load_r3a_module()
    return r3a._acquire_delegated_cgroup_v2()


class _Timespec(ctypes.Structure):
    _fields_ = [("tv_sec", ctypes.c_long), ("tv_nsec", ctypes.c_long)]


class IndependentOsObserver:
    """Read-only OS observer (strictly separate from production controller metering)."""

    def __init__(self) -> None:
        self.observer_self_cpu_ns: int = 0
        self._libc = ctypes.CDLL("libc.so.6", use_errno=True)
        self._libc.clock_getcpuclockid.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        self._libc.clock_getcpuclockid.restype = ctypes.c_int
        self._libc.clock_gettime.argtypes = [ctypes.c_int, ctypes.POINTER(_Timespec)]
        self._libc.clock_gettime.restype = ctypes.c_int

    def read_pid_cpu_ns(self, pid: int) -> Optional[int]:
        if pid <= 0:
            return None
        t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        try:
            clk_id = ctypes.c_int(0)
            rc = self._libc.clock_getcpuclockid(int(pid), ctypes.byref(clk_id))
            if rc != 0:
                return None
            ts = _Timespec()
            if self._libc.clock_gettime(clk_id.value, ctypes.byref(ts)) != 0:
                return None
            return int(ts.tv_sec) * 1_000_000_000 + int(ts.tv_nsec)
        finally:
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0)

    def read_cgroup_cpu_ns(self, cg_dir: str) -> Optional[int]:
        if not cg_dir:
            return None
        t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        try:
            stat_p = os.path.join(cg_dir, "cpu.stat")
            with open(stat_p, "r", encoding="ascii") as f:
                for line in f:
                    if line.startswith("usage_usec "):
                        return int(line.split()[1]) * 1_000
            return None
        except OSError:
            return None
        finally:
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0)

    def count_cgroup_subprocs(self, cg_root: str, prefix: str = "nw_") -> int:
        t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        try:
            cnt = 0
            for name in os.listdir(cg_root):
                if name.startswith(prefix):
                    full = os.path.join(cg_root, name)
                    if os.path.isdir(full):
                        cnt += 1
            return cnt
        except OSError:
            return -1
        finally:
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0)


class NativeRunnerSession:
    """Manages one persistent `omega_native_runner` process with independent OS observation."""

    def __init__(
        self,
        *,
        bin_path: Path = DEFAULT_BIN_PATH,
        pin_cpu: bool = True,
        ckpt_dir: Optional[Path] = None,
    ) -> None:
        self.bin_path = Path(bin_path)
        self.pin_cpu = bool(pin_cpu)
        self.observer = IndependentOsObserver()
        self.cg_root, self.delegation_method, self.dbus_init_cpu_ns, self.dbus_init_wall_ns = (
            acquire_delegated_cgroup_root()
        )
        self._owned_ckpt_tmp: Optional[Path] = None
        if ckpt_dir is None:
            self._owned_ckpt_tmp = Path(tempfile.mkdtemp(prefix="omega_nat_ckpt_"))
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
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.info = self._cmd("INFO")
        self.controller_pid = int(self.info["controller_pid"])
        self.final_lifecycle: Optional[Dict[str, Any]] = None
        self.wait4_controller_tree_cpu_ns: Optional[int] = None
        self._closed = False

    def __enter__(self) -> "NativeRunnerSession":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _cmd(self, line: str) -> Dict[str, Any]:
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        resp_line = self.proc.stdout.readline()
        if not resp_line:
            err = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"omega_native_runner EOF on cmd={line!r}; stderr={err!r}")
        return json.loads(resp_line)

    def get_info(self) -> Dict[str, Any]:
        self.info = self._cmd("INFO")
        return self.info

    def warm_start(self) -> Dict[str, Any]:
        res = self._cmd("WARM_START")
        self.info = self._cmd("INFO")
        return res

    def retire_worker(self) -> Dict[str, Any]:
        res = self._cmd("RETIRE_WORKER")
        self.info = self._cmd("INFO")
        return res

    def lifecycle_summary(self) -> Dict[str, Any]:
        return self._cmd("LIFECYCLE_SUMMARY")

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
        """Execute one submission and return `(runner_record, independent_os_observation)`."""
        obs: Dict[str, Any] = {}
        pre_info = self.get_info() if observe_live_os else self.info
        w_alive_pre = bool(pre_info.get("worker_alive"))
        w_pid_pre = int(pre_info.get("worker_pid", -1))
        w_cg_pre = str(pre_info.get("worker_cg_dir", ""))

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
        rec = self._cmd(cmd)

        if observe_live_os:
            post_info = self.get_info()
            ctrl_cpu1 = self.observer.read_pid_cpu_ns(self.controller_pid)
            w_alive_post = bool(post_info.get("worker_alive"))
            w_pid_post = int(post_info.get("worker_pid", -1))
            w_cg_post = str(post_info.get("worker_cg_dir", ""))

            same_live_worker = w_alive_pre and w_alive_post and (w_pid_pre == w_pid_post) and (w_cg_pre == w_cg_post)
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
            obs = {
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
        return rec, obs

    def close(self) -> Dict[str, Any]:
        if self._closed:
            return self.final_lifecycle or {}
        self._closed = True
        try:
            self.final_lifecycle = self._cmd("QUIT")
        except Exception:
            self.final_lifecycle = {}
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
        # Reap controller process via wait4 to get exact OS kernel RUSAGE for entire controller+worker tree!
        try:
            _wpid, _wst, ru = os.wait4(self.proc.pid, 0)
            self.wait4_controller_tree_cpu_ns = (
                int(round(ru.ru_utime * 1_000_000)) * 1_000 + int(round(ru.ru_stime * 1_000_000)) * 1_000
            )
            self.proc.returncode = os.waitstatus_to_exitcode(_wst)
        except ChildProcessError:
            self.proc.wait(timeout=5)
        if self._owned_ckpt_tmp is not None:
            shutil.rmtree(self._owned_ckpt_tmp, ignore_errors=True)
        return self.final_lifecycle or {}
