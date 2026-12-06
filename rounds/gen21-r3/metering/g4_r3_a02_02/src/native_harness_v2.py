"""PROJECT Ω — G4-R3-A02-02 V1.0 FINAL: Native Runner V2 Driver & Independent OS Observer.

Incremental upgrades over read-only R3 `g4_r3_a02_01/src/native_harness.py`:
- Zero observer `INFO` IPC calls during timed episodes (tracks `active_worker_*` from
  production responses directly, eliminating observer pollution of controller `wait4`).
- Supports `--formal-mode 0|1`, tagged `WARM_START <owner_tag>` / `RETIRE_WORKER <owner_tag>`,
  and `send_raw_command()` for T03 raw-parser boundary & counterexample testing.
- Exposes exact OS clock resolutions (`clock_getres`), caller submission-to-delivery wall time,
  independent OS `cpu.stat` + `clock_getcpuclockid` + post-exit `wait4`, and delivery voucher
  reconciliation from `LIFECYCLE_SUMMARY`.
- Reads delegated cgroup v2 helper directly from read-only R3-A without copying historical files.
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
R302_DIR = SRC_DIR.parent
METERING_DIR = R302_DIR.parent
R301_SRC_DIR = METERING_DIR / "g4_r3_a02_01" / "src"

BUILD_FLAGS: Tuple[str, ...] = ("-O2", "-std=c11", "-Wall", "-Wextra", "-Werror")
DEFAULT_BIN_V2_PATH = Path("/tmp/omega_v3_scratch/A02/g4_r3_02_bin/omega_native_runner_v2")
DEFAULT_BIN_R3_RO_PATH = Path("/tmp/omega_v3_scratch/A02/g4_r3_02_bin/omega_native_runner_r3_ro")

# Mirror exact C constants from omega_native_proto_v2.h
OMEGA_CKPT_MAGIC = 0x4B474D4F
OMEGA_CKPT_SCHEMA_V1 = 1
OMEGA_CKPT_SCHEMA_V2 = 2
OMEGA_LCG_ALGO_VER = 1
OMEGA_MODE_N0_PLAIN = 0
OMEGA_MODE_N1_BOUNDED = 1
OMEGA_TASK_LCG_V1 = 1
OMEGA_TASK_NONCOOP_SPIN = 101
OMEGA_TASK_FORK_ESCAPE = 102
OMEGA_TASK_UNSUPPORTED = 999

# OmegaCheckpointV2 (64 bytes exact):
# magic(I), schema_version(H), task_kind(H), algo_version(I), seed(I),
# total_iters(Q), completed_iters(Q), state_x(I), slice_index(I),
# reported_cum_cpu_ns(Q), provenance_tag(Q), fnv1a_checksum(Q)
OMEGA_CKPT_V2_FMT = "<IHHIIQQIIQQQ"
assert struct.calcsize(OMEGA_CKPT_V2_FMT) == 64


def expected_lcg_state_fast(seed: int, steps: int) -> int:
    """Exact O(log n) mod-2^32 affine oracle for LCG(seed, steps) (validation/oracle ONLY)."""
    x0 = (seed * 2654435761) & 0xFFFFFFFF
    cur_a = 1664525
    cur_c = 1013904223
    acc_a = 1
    acc_c = 0
    n = int(steps)
    while n > 0:
        if n & 1:
            acc_a = (cur_a * acc_a) & 0xFFFFFFFF
            acc_c = (cur_a * acc_c + cur_c) & 0xFFFFFFFF
        cur_c = (cur_a * cur_c + cur_c) & 0xFFFFFFFF
        cur_a = (cur_a * cur_a) & 0xFFFFFFFF
        n >>= 1
    return (acc_a * x0 + acc_c) & 0xFFFFFFFF


def expected_lcg_state_iterative(seed: int, steps: int) -> int:
    """Exact A03 iterative LCG reference (used to cross-check fast oracle in tests)."""
    x = (seed * 2654435761) & 0xFFFFFFFF
    for _ in range(int(steps)):
        x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return x


def expected_lcg_output(seed: int, total_iters: int) -> str:
    return f"{expected_lcg_state_fast(seed, total_iters)}\n"


def fnv1a64(data: bytes) -> int:
    h = 14695981039346656037
    for b in data:
        h ^= b
        h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def decode_checkpoint_v2_hex(ckpt_hex: str) -> Dict[str, Any]:
    raw = bytes.fromhex(ckpt_hex)
    if len(raw) != 64:
        raise ValueError(f"Expected 64 bytes, got {len(raw)}")
    fields = struct.unpack(OMEGA_CKPT_V2_FMT, raw)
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
        "reported_cum_cpu_ns": fields[9],
        "provenance_tag": fields[10],
        "fnv1a_checksum": fields[11],
        "checksum_valid": (fields[11] == exp_cs),
    }


def encode_checkpoint_v2_hex(
    *,
    magic: int = OMEGA_CKPT_MAGIC,
    schema_version: int = OMEGA_CKPT_SCHEMA_V2,
    task_kind: int = OMEGA_TASK_LCG_V1,
    algo_version: int = OMEGA_LCG_ALGO_VER,
    seed: int,
    total_iters: int,
    completed_iters: int,
    state_x: int,
    slice_index: int,
    reported_cum_cpu_ns: int = 0,
    provenance_tag: int = 0,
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
        reported_cum_cpu_ns,
        provenance_tag,
    )
    cs = fnv1a64(prefix) if override_checksum is None else override_checksum
    return (prefix + struct.pack("<Q", cs)).hex()


def compile_v2_runner(bin_path: Path = DEFAULT_BIN_V2_PATH) -> Tuple[Path, str]:
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    src_c = SRC_DIR / "omega_native_runner_v2.c"
    cmd = ["gcc", *BUILD_FLAGS, str(src_c), "-o", str(bin_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"gcc failed (rc={proc.returncode}):\n{proc.stderr}")
    return bin_path, hashlib.sha256(bin_path.read_bytes()).hexdigest()


def compile_r3_readonly_runner(bin_path: Path = DEFAULT_BIN_R3_RO_PATH) -> Tuple[Path, str]:
    """Compile read-only R3 `omega_native_runner.c` strictly for live counterexample reproduction."""
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    src_c = R301_SRC_DIR / "omega_native_runner.c"
    cmd = ["gcc", *BUILD_FLAGS, str(src_c), "-o", str(bin_path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"gcc R3-RO failed (rc={proc.returncode}):\n{proc.stderr}")
    return bin_path, hashlib.sha256(bin_path.read_bytes()).hexdigest()


def _load_r3a_module() -> Any:
    mod_name = "g4_r3a_cg_helper_ro"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    p = R301_SRC_DIR / "persistent_worker_runtime_r3a.py"
    spec = importlib.util.spec_from_file_location(mod_name, str(p))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def acquire_delegated_cgroup_root() -> Tuple[str, str, int, int]:
    """Acquire writable delegated cgroup v2 root via read-only R3-A zero-fork D-Bus helper."""
    r3a = _load_r3a_module()
    return r3a._acquire_delegated_cgroup_v2()


def get_os_clock_resolutions() -> Dict[str, Any]:
    """Report actual Linux clock resolutions (never hardcode guesses)."""
    return {
        "CLOCK_MONOTONIC_res_ns": int(round(time.clock_getres(time.CLOCK_MONOTONIC) * 1_000_000_000)),
        "CLOCK_PROCESS_CPUTIME_ID_res_ns": int(round(time.clock_getres(time.CLOCK_PROCESS_CPUTIME_ID) * 1_000_000_000)),
        "cgroup_v2_cpu_stat_unit_ns": 1_000,
        "wait4_rusage_timeval_unit_ns": 1_000,
        "sc_clk_tck_hz": int(os.sysconf("SC_CLK_TCK")),
    }


class _Timespec(ctypes.Structure):
    _fields_ = [("tv_sec", ctypes.c_long), ("tv_nsec", ctypes.c_long)]


class IndependentOsObserverV2:
    """Read-only external OS observer; strictly never sends IPC to the controller during timed runs."""

    def __init__(self) -> None:
        self.observer_self_cpu_ns: int = 0
        self.observer_self_wall_ns: int = 0
        self.read_calls_count: int = 0
        self._libc = ctypes.CDLL("libc.so.6", use_errno=True)
        self._libc.clock_getcpuclockid.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_int)]
        self._libc.clock_getcpuclockid.restype = ctypes.c_int
        self._libc.clock_gettime.argtypes = [ctypes.c_int, ctypes.POINTER(_Timespec)]
        self._libc.clock_gettime.restype = ctypes.c_int

    def read_pid_cpu_ns(self, pid: int) -> Optional[int]:
        if pid <= 0:
            return None
        c0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        w0 = time.monotonic_ns()
        try:
            self.read_calls_count += 1
            clk_id = ctypes.c_int(0)
            rc = self._libc.clock_getcpuclockid(int(pid), ctypes.byref(clk_id))
            if rc != 0:
                return None
            ts = _Timespec()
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
            stat_p = os.path.join(cg_dir, "cpu.stat")
            with open(stat_p, "r", encoding="ascii") as f:
                for line in f:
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
            self.observer_self_cpu_ns += max(0, time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - c0)
            self.observer_self_wall_ns += max(0, time.monotonic_ns() - w0)


class NativeRunnerV2Session:
    """Manages one `omega_native_runner_v2` session with zero observer IPC contamination."""

    def __init__(
        self,
        *,
        bin_path: Path = DEFAULT_BIN_V2_PATH,
        pin_cpu: bool = True,
        formal_mode: bool = True,
        ckpt_dir: Optional[Path] = None,
        is_legacy_r3_ro: bool = False,
    ) -> None:
        self.bin_path = Path(bin_path)
        self.pin_cpu = bool(pin_cpu)
        self.formal_mode = bool(formal_mode)
        self.is_legacy_r3_ro = bool(is_legacy_r3_ro)
        self.observer = IndependentOsObserverV2()
        self.clock_resolutions = get_os_clock_resolutions()

        self.session_outer_wall_start_ns = time.monotonic_ns()
        self.cg_root, self.delegation_method, self.dbus_init_cpu_ns, self.dbus_init_wall_ns = (
            acquire_delegated_cgroup_root()
        )
        self._owned_ckpt_tmp: Optional[Path] = None
        if ckpt_dir is None:
            self._owned_ckpt_tmp = Path(tempfile.mkdtemp(prefix="omega_nat_v2_ckpt_"))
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

        self.controller_spawn_wall_ns = time.monotonic_ns()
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

        # Local mirror of active worker state (updated from responses -> ZERO extra INFO calls!)
        self._active_worker_alive: bool = bool(self.info.get("worker_alive", False))
        self._active_worker_pid: int = int(self.info.get("worker_pid", -1))
        self._active_worker_cg_dir: str = str(self.info.get("worker_cg_dir", ""))

        self.final_lifecycle: Optional[Dict[str, Any]] = None
        self.wait4_controller_tree_cpu_ns: Optional[int] = None
        self.session_controller_lifetime_wall_ns: Optional[int] = None
        self.session_full_external_wall_ns: Optional[int] = None
        self._closed = False

    def __enter__(self) -> "NativeRunnerV2Session":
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
            raise RuntimeError(f"runner EOF on cmd={line!r}; stderr={err!r}")
        return json.loads(resp_line)

    def send_raw_command(self, raw_line: str) -> Dict[str, Any]:
        """Send an exact raw command line (used by T03 parser boundary/counterexample tests)."""
        rec = self._cmd(raw_line)
        self._update_active_worker_mirror(rec)
        return rec

    def _update_active_worker_mirror(self, rec: Dict[str, Any]) -> None:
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

    def warm_start(self, owner_tag: str = "SHARED_POOL") -> Dict[str, Any]:
        cmd = "WARM_START" if self.is_legacy_r3_ro else f"WARM_START {owner_tag}"
        res = self._cmd(cmd)
        if self.is_legacy_r3_ro:
            self.info = self._cmd("INFO")
            self._active_worker_alive = bool(self.info.get("worker_alive", False))
            self._active_worker_pid = int(self.info.get("worker_pid", -1))
            self._active_worker_cg_dir = str(self.info.get("worker_cg_dir", ""))
        else:
            self._update_active_worker_mirror(res)
        return res

    def retire_worker(self, owner_tag: str = "SHARED_POOL") -> Dict[str, Any]:
        cmd = "RETIRE_WORKER" if self.is_legacy_r3_ro else f"RETIRE_WORKER {owner_tag}"
        res = self._cmd(cmd)
        self._update_active_worker_mirror(res)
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
        """Execute one submission with ZERO observer IPC calls to the controller."""
        obs: Dict[str, Any] = {}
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

        caller_t0 = time.monotonic_ns()
        rec = self._cmd(cmd)
        caller_t1 = time.monotonic_ns()
        caller_e2e_wall_ns = max(0, caller_t1 - caller_t0)

        self._update_active_worker_mirror(rec)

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
            obs = {
                "observer_ipc_calls_during_episode": 0,
                "caller_submission_to_delivery_wall_ns": caller_e2e_wall_ns,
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
        self.session_controller_lifetime_wall_ns = max(0, t_end - self.controller_spawn_wall_ns)
        self.session_full_external_wall_ns = max(0, t_end - self.session_outer_wall_start_ns)
        if self._owned_ckpt_tmp is not None:
            shutil.rmtree(self._owned_ckpt_tmp, ignore_errors=True)
        return self.final_lifecycle or {}
