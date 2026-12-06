"""PROJECT Ω / Gen-21-R3 — RT-P01 Persistent Delegated-Cgroup-v2 Worker Runtime Prototype.

Standalone alternative runtime prototype under `rounds/gen21-r3/metering/rt_p01/src/`.
Does NOT modify locked production `omega_metering_r3_v1.1` (`resource_meter_r3.py`).

Key design properties:
1. Eliminates per-episode `os.fork()`, cgroup `mkdir`/`rmdir`, and `do_exit()`/`mmput()` on
   clean warm episodes via a persistent worker confined inside a dedicated delegated Linux
   cgroup v2 leaf (`cpu.stat` + `cgroup.kill` + `cgroup.events` + `cgroup.procs`).
2. Zero-fork pure-Python `AF_UNIX` D-Bus delegation (`SYSTEMD_USER_DBUS_ZERO_FORK`), with
   strict fail-closed `RuntimeBlockedError` if delegated cgroup v2 is unavailable.
3. Cumulative CPU differential (`cg_after - cg_before` on `cpu.stat`) captures the worker
   plus all running, exited, reparented, and `setsid()`-escaped descendants (`S3b`, `S3c_1`,
   `S3c_2`), while `select.poll()` on a non-blocking `AF_UNIX` socketpair delivers instant
   completion wakeups without busy polling.
4. `WorkerStateGuard` audits 10 cross-episode isolation invariants after every episode and
   immediately recycles dirty, exception-raising, descendant-spawning, or killed workers.
5. Full lifecycle cost transparency: explicitly decomposes and conserves runtime D-Bus init,
   cold worker spawn, dirty/kill respawn, per-episode IPC/monitor/worker CPU, worker teardown,
   and offline learning/calibration, preserving `None` for unobservable metrics (never zero-fill).
"""

from __future__ import annotations

import builtins
import ctypes
import errno
import hashlib
import math
import os
import pickle
import platform
import resource
import select
import shutil
import signal
import socket
import struct
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

INTERFACE_VERSION = "omega_metering_r3_v1.2_draft"
COMPAT_V1_1_VERSION = "omega_metering_r3_v1.1"
RUNTIME_ARCHITECTURE = "PERSISTENT_CGROUP_WORKER_RT_P01"

PARETO_CPU_BUDGETS_MS: Tuple[float, ...] = (2.0, 4.0, 8.0, 12.0, 20.0)
DEFAULT_CPU_TOLERANCE_MS: float = 0.20
DEFAULT_WALL_TOLERANCE_MS: float = 0.50
DEFAULT_MAX_OUTPUT_BYTES: int = 64
DEFAULT_RLIMIT_AS_MB: int = 384

OUTCOME_CLASSES: Tuple[str, ...] = (
    "CORRECT",
    "WRONG",
    "ABSTAIN_SOLVABLE",
    "UNIDENTIFIABLE_ABSTAIN",
    "UNIDENTIFIABLE_WRONG",
    "RUNTIME_EXCEPTION",
    "TIMEOUT_KILLED",
    "SIGNAL_KILLED",
    "PROBE_COMPLETED",
)

# Linux prctl constants
_PR_SET_CHILD_SUBREAPER = 36
_PR_GET_CHILD_SUBREAPER = 37

# IPC framed message types (header: !II -> msg_type, payload_len)
_MSG_READY = 1
_MSG_EXEC_REQ = 2
_MSG_EXEC_RESP = 3
_MSG_SHUTDOWN_REQ = 4
_MSG_SHUTDOWN_ACK = 5

_LIBC: Optional[ctypes.CDLL] = None
_LIBC_INITIALIZED: bool = False
_CGROUP_V2_ROOT = "/sys/fs/cgroup"
_DELEGATED_SCOPE_CACHE: Optional[Tuple[str, str, int, int]] = None


class RuntimeBlockedError(RuntimeError):
    """Fail-closed exception raised when real OS cgroup v2 isolation is unavailable."""


class _PollFD(ctypes.Structure):
    _fields_ = [("fd", ctypes.c_int), ("events", ctypes.c_short), ("revents", ctypes.c_short)]


class _Timespec(ctypes.Structure):
    _fields_ = [("tv_sec", ctypes.c_long), ("tv_nsec", ctypes.c_long)]


_POLLIN_MASK = int(getattr(select, "POLLIN", 0x0001))
_POLLERR_MASK = int(getattr(select, "POLLERR", 0x0008))
_POLLHUP_MASK = int(getattr(select, "POLLHUP", 0x0010))
_MAX_BUDGET_MS = 10_000_000_000.0  # 1e10 ms = 1e16 ns (well below int64 max ~9.22e18 ns)
_MAX_POLL_SLEEP_S = 3600.0
_MAX_OUTPUT_BYTES_LIMIT = 1_073_741_824  # 1 GiB
_MAX_RLIMIT_AS_MB = 1_048_576  # 1 TiB


def _load_libc() -> Optional[ctypes.CDLL]:
    global _LIBC, _LIBC_INITIALIZED
    if _LIBC_INITIALIZED:
        return _LIBC
    _LIBC_INITIALIZED = True
    try:
        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        libc.prctl.argtypes = [
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        libc.prctl.restype = ctypes.c_int
        if hasattr(libc, "ppoll"):
            libc.ppoll.argtypes = [
                ctypes.POINTER(_PollFD),
                ctypes.c_ulong,
                ctypes.POINTER(_Timespec),
                ctypes.c_void_p,
            ]
            libc.ppoll.restype = ctypes.c_int
        _LIBC = libc
    except Exception:
        _LIBC = None
    return _LIBC


def _validate_finite_float_param(
    val: Any,
    name: str,
    *,
    allow_zero: bool,
    max_val: float,
) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{name} must be finite int/float (not bool), got {val!r} ({type(val).__name__})")
    fval = float(val)
    if not math.isfinite(fval):
        raise ValueError(f"{name} must be finite, got {val!r}")
    if allow_zero:
        if fval < 0.0:
            raise ValueError(f"{name} must be >= 0.0, got {val!r}")
    else:
        if fval <= 0.0:
            raise ValueError(f"{name} must be > 0.0 (zero/negative forbidden), got {val!r}")
    if fval > max_val:
        raise ValueError(f"{name}={val!r} exceeds maximum allowed bound {max_val}")
    return fval


def _validate_exact_int_param(
    val: Any,
    name: str,
    *,
    allow_zero: bool,
    max_val: int,
) -> int:
    if type(val) is not int:
        raise ValueError(f"{name} must be exact int (not bool/float/str), got {val!r} ({type(val).__name__})")
    if allow_zero:
        if val < 0:
            raise ValueError(f"{name} must be >= 0, got {val!r}")
    else:
        if val <= 0:
            raise ValueError(f"{name} must be > 0 (zero/negative forbidden), got {val!r}")
    if val > max_val:
        raise ValueError(f"{name}={val!r} exceeds maximum allowed bound {max_val}")
    return val


def _wait_for_fd_readable(fd: int, timeout_s: float) -> Tuple[int, str, int, int]:
    """Sub-millisecond wait supporting arbitrary fd >= 1024 without busy polling (R3-A D02).

    Uses Linux `ppoll(2)` (`struct timespec`, nanosecond API precision, zero FD_SETSIZE=1024 cap).
    Fail-closed if `ppoll(2)` is unavailable and `fd >= 1024` (refuses 1 ms ceil-rounded `poll(2)`).
    Returns `(ready_rc, wait_interface, requested_ns, actual_elapsed_ns)` to explicitly separate
    API requested wait time from actual kernel wakeup elapsed time.
    """
    if type(fd) is not int or fd < 0:
        raise ValueError(f"fd must be non-negative exact int, got {fd!r}")
    t_s = _validate_finite_float_param(timeout_s, "timeout_s", allow_zero=True, max_val=_MAX_POLL_SLEEP_S)
    req_ns = int(round(t_s * 1_000_000_000.0))

    libc = _load_libc()
    if libc is not None and hasattr(libc, "ppoll"):
        pfd = _PollFD(fd=fd, events=_POLLIN_MASK | _POLLHUP_MASK | _POLLERR_MASK, revents=0)
        ts = _Timespec(tv_sec=req_ns // 1_000_000_000, tv_nsec=req_ns % 1_000_000_000)
        t0 = time.perf_counter_ns()
        while True:
            rc = int(libc.ppoll(ctypes.byref(pfd), 1, ctypes.byref(ts), None))
            if rc < 0:
                err = ctypes.get_errno()
                if err == errno.EINTR:
                    # Recompute remaining timeout without extending requested deadline
                    elapsed = time.perf_counter_ns() - t0
                    rem = max(0, req_ns - elapsed)
                    ts = _Timespec(tv_sec=rem // 1_000_000_000, tv_nsec=rem % 1_000_000_000)
                    continue
                raise OSError(err, os.strerror(err))
            actual_ns = max(0, time.perf_counter_ns() - t0)
            return rc, "LINUX_PPOLL_NS", req_ns, actual_ns

    if fd >= 1024:
        raise RuntimeBlockedError(
            f"Unsupported wait mode for fd={fd} >= 1024: Linux ppoll(2) unavailable and "
            f"poll(2) ms-ceil rounding is rejected (D02 fail-closed)"
        )
    t0 = time.perf_counter_ns()
    rlist, _, _ = select.select([fd], [], [], t_s)
    actual_ns = max(0, time.perf_counter_ns() - t0)
    return (1 if rlist else 0), "SELECT_US_FALLBACK", req_ns, actual_ns


def _is_exact_nonneg_int(val: Any) -> bool:
    return type(val) is int and val >= 0


def _ms_to_ns(ms: float) -> int:
    return int(round(ms * 1_000_000.0))


def _ns_to_ms(ns: int, ndigits: int = 4) -> float:
    return round(ns / 1_000_000.0, ndigits)


def _timeval_sec_to_ns(sec: float) -> int:
    return int(round(sec * 1_000_000)) * 1_000


def _rusage_children_ns() -> int:
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    return _timeval_sec_to_ns(ru.ru_utime) + _timeval_sec_to_ns(ru.ru_stime)


def _get_child_subreaper_state() -> Optional[int]:
    libc = _load_libc()
    if libc is None:
        return None
    val = ctypes.c_int(0)
    rc = libc.prctl(_PR_GET_CHILD_SUBREAPER, ctypes.addressof(val), 0, 0, 0)
    return int(val.value) if rc == 0 else None


def _set_child_subreaper_state(enabled: int) -> bool:
    libc = _load_libc()
    if libc is None:
        return False
    return libc.prctl(_PR_SET_CHILD_SUBREAPER, int(enabled), 0, 0, 0) == 0


def _read_proc_self_rss_bytes_fast() -> int:
    try:
        with open("/proc/self/statm", "r", encoding="ascii") as f:
            parts = f.read().split()
        if len(parts) >= 2:
            return int(parts[1]) * os.sysconf("SC_PAGE_SIZE")
    except OSError:
        pass
    return 0


def _read_proc_self_vmhwm_bytes() -> int:
    try:
        with open("/proc/self/status", "r", encoding="ascii", errors="ignore") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return int(parts[1]) * 1024
    except OSError:
        pass
    return _read_proc_self_rss_bytes_fast()


def _read_direct_children(pid: int) -> Set[int]:
    out: Set[int] = set()
    task_dir = f"/proc/{pid}/task"
    try:
        tids = os.listdir(task_dir)
    except OSError:
        return out
    for tid in tids:
        try:
            with open(f"{task_dir}/{tid}/children", "r", encoding="ascii") as f:
                data = f.read().strip()
            if data:
                for tok in data.split():
                    out.add(int(tok))
        except (OSError, ValueError):
            continue
    return out


# ============================================================================
# Zero-Fork Pure-Python AF_UNIX D-Bus Delegated Cgroup v2 Acquisition
# ============================================================================

def _dbus_align(buf: bytearray, align: int) -> None:
    rem = len(buf) % align
    if rem:
        buf.extend(b"\x00" * (align - rem))


def _dbus_append_str(buf: bytearray, s: str) -> None:
    b = s.encode("utf-8")
    _dbus_align(buf, 4)
    buf.extend(struct.pack("<I", len(b)))
    buf.extend(b)
    buf.append(0)


def _dbus_append_sig(buf: bytearray, s: str) -> None:
    b = s.encode("ascii")
    buf.append(len(b))
    buf.extend(b)
    buf.append(0)


def _dbus_append_header_field(fields: bytearray, code: int, sig: str, val: str) -> None:
    _dbus_align(fields, 8)
    fields.append(code)
    _dbus_append_sig(fields, sig)
    if sig == "g":
        _dbus_append_sig(fields, val)
    else:
        _dbus_append_str(fields, val)


def _dbus_build_method_call(
    serial: int,
    dest: str,
    path: str,
    iface: str,
    member: str,
    body_sig: str = "",
    body: bytes = b"",
) -> bytes:
    fields = bytearray()
    _dbus_append_header_field(fields, 1, "o", path)
    _dbus_append_header_field(fields, 2, "s", iface)
    _dbus_append_header_field(fields, 3, "s", member)
    _dbus_append_header_field(fields, 6, "s", dest)
    if body_sig:
        _dbus_append_header_field(fields, 8, "g", body_sig)
    hdr = bytearray(struct.pack("<BBBBIII", ord("l"), 1, 0, 1, len(body), serial, len(fields)))
    hdr.extend(fields)
    _dbus_align(hdr, 8)
    return bytes(hdr) + body


def _dbus_recv_reply(sock: socket.socket, target_serial: int) -> Tuple[int, bytes]:
    buf = bytearray()

    def _ensure(n: int) -> None:
        while len(buf) < n:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("D-Bus socket EOF before reply")
            buf.extend(chunk)

    while True:
        _ensure(16)
        endian, mtype, _flags, _ver, body_len, _serial, flen = struct.unpack("<BBBBIII", buf[:16])
        if endian != ord("l"):
            raise RuntimeError(f"Unsupported D-Bus endian byte: {endian}")
        hdr_total = 16 + flen
        hdr_padded = (hdr_total + 7) & ~7
        total_len = hdr_padded + body_len
        _ensure(total_len)
        msg = bytes(buf[:total_len])
        del buf[:total_len]

        reply_serial: Optional[int] = None
        pos = 16
        end = 16 + flen
        while pos < end:
            pos = (pos + 7) & ~7
            if pos >= end:
                break
            code = msg[pos]
            pos += 1
            sig_len = msg[pos]
            pos += 1
            sig = msg[pos : pos + sig_len].decode("ascii")
            pos += sig_len + 1
            if sig == "u":
                pos = (pos + 3) & ~3
                val = struct.unpack("<I", msg[pos : pos + 4])[0]
                pos += 4
                if code == 5:
                    reply_serial = val
            elif sig in ("s", "o"):
                pos = (pos + 3) & ~3
                slen = struct.unpack("<I", msg[pos : pos + 4])[0]
                pos += 4 + slen + 1
            elif sig == "g":
                slen = msg[pos]
                pos += 1 + slen + 1
            else:
                break
        if mtype in (2, 3) and reply_serial == target_serial:
            return mtype, msg[hdr_padded:total_len]


def _dbus_start_transient_delegated_scope(pid: int) -> str:
    bus_path = f"/run/user/{os.getuid()}/bus"
    if not os.path.exists(bus_path):
        raise RuntimeBlockedError(f"User systemd D-Bus socket not found: {bus_path}")

    unit_name = f"omega-rt-p01-{pid}-{uuid.uuid4().hex[:6]}.scope"
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(5.0)
    try:
        sock.connect(bus_path)
        uid_hex = str(os.getuid()).encode("ascii").hex().encode("ascii")
        sock.sendall(b"\x00AUTH EXTERNAL " + uid_hex + b"\r\n")
        auth_resp = sock.recv(256)
        if not auth_resp.startswith(b"OK "):
            raise RuntimeBlockedError(f"D-Bus EXTERNAL auth failed: {auth_resp!r}")
        sock.sendall(b"BEGIN\r\n")

        hello_msg = _dbus_build_method_call(
            1, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "Hello"
        )
        sock.sendall(hello_msg)
        mtype, body = _dbus_recv_reply(sock, 1)
        if mtype != 2:
            raise RuntimeBlockedError(f"D-Bus Hello error: {body!r}")

        props = bytearray()
        _dbus_align(props, 8)
        _dbus_append_str(props, "PIDs")
        _dbus_append_sig(props, "au")
        _dbus_align(props, 4)
        props.extend(struct.pack("<II", 4, int(pid)))

        _dbus_align(props, 8)
        _dbus_append_str(props, "Delegate")
        _dbus_append_sig(props, "b")
        _dbus_align(props, 4)
        props.extend(struct.pack("<I", 1))

        body_ba = bytearray()
        _dbus_append_str(body_ba, unit_name)
        _dbus_append_str(body_ba, "fail")
        _dbus_align(body_ba, 4)
        body_ba.extend(struct.pack("<I", len(props)))
        _dbus_align(body_ba, 8)
        body_ba.extend(props)
        _dbus_align(body_ba, 4)
        body_ba.extend(struct.pack("<I", 0))

        start_msg = _dbus_build_method_call(
            2,
            "org.freedesktop.systemd1",
            "/org/freedesktop/systemd1",
            "org.freedesktop.systemd1.Manager",
            "StartTransientUnit",
            "ssa(sv)a(sa(sv))",
            bytes(body_ba),
        )
        sock.sendall(start_msg)
        mtype, resp_body = _dbus_recv_reply(sock, 2)
        if mtype != 2:
            raise RuntimeBlockedError(f"StartTransientUnit failed for {unit_name}: {resp_body!r}")
    finally:
        sock.close()

    deadline = time.perf_counter() + 2.0
    while time.perf_counter() < deadline:
        cg = _read_self_cgroup_v2_path()
        if cg is not None and unit_name in cg and os.path.isdir(cg):
            return cg
        time.sleep(0.002)
    raise RuntimeBlockedError(
        f"Timed out waiting for delegated scope {unit_name} (current cgroup={_read_self_cgroup_v2_path()})"
    )


def _read_self_cgroup_v2_path() -> Optional[str]:
    try:
        with open("/proc/self/cgroup", "r", encoding="ascii") as f:
            for line in f:
                if line.startswith("0::"):
                    rel = line[3:].strip()
                    return _CGROUP_V2_ROOT if rel in ("", "/") else os.path.join(_CGROUP_V2_ROOT, rel.lstrip("/"))
    except OSError:
        return None
    return None


def _read_cgroup_usage_ns(stat_fd: int) -> int:
    data = os.pread(stat_fd, 4096, 0)
    idx = data.find(b"usage_usec ")
    if idx < 0:
        raise RuntimeBlockedError(f"cgroup cpu.stat missing usage_usec: {data!r}")
    end = data.find(b"\n", idx)
    val_bytes = data[idx + 11 :] if end < 0 else data[idx + 11 : end]
    return int(val_bytes) * 1_000


def _is_cgroup_populated(events_fd: int) -> bool:
    data = os.pread(events_fd, 256, 0)
    return b"populated 0" not in data


def _count_cgroup_procs(cg_dir: str) -> int:
    try:
        with open(os.path.join(cg_dir, "cgroup.procs"), "r", encoding="ascii") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


def _verify_usable_cgroup_parent(candidate_root: str) -> bool:
    if not candidate_root or not os.path.isdir(candidate_root):
        return False
    probe_dir = os.path.join(candidate_root, f"_rt_p01_probe_{os.getpid()}_{uuid.uuid4().hex[:6]}")
    try:
        os.mkdir(probe_dir)
        for req in ("cgroup.procs", "cpu.stat", "cgroup.kill", "cgroup.events"):
            if not os.path.exists(os.path.join(probe_dir, req)):
                return False
        if not os.access(os.path.join(probe_dir, "cgroup.procs"), os.W_OK):
            return False
        if not os.access(os.path.join(probe_dir, "cgroup.kill"), os.W_OK):
            return False
        return True
    except OSError:
        return False
    finally:
        try:
            os.rmdir(probe_dir)
        except OSError:
            pass


def _prepare_delegated_cgroup_root(cg_dir: str) -> str:
    parent_leaf = os.path.join(cg_dir, "parent")
    if not os.path.isdir(parent_leaf):
        os.mkdir(parent_leaf)
    with open(os.path.join(parent_leaf, "cgroup.procs"), "w", encoding="ascii") as f:
        f.write(f"{os.getpid()}\n")
    with open(os.path.join(cg_dir, "cgroup.subtree_control"), "w", encoding="ascii") as f:
        f.write("+cpu\n")
    for extra in ("+memory", "+pids"):
        try:
            with open(os.path.join(cg_dir, "cgroup.subtree_control"), "w", encoding="ascii") as f:
                f.write(f"{extra}\n")
        except OSError:
            pass
    if not _verify_usable_cgroup_parent(cg_dir):
        raise RuntimeBlockedError(f"Prepared delegated cgroup root failed usability check: {cg_dir}")
    return cg_dir


def _acquire_delegated_cgroup_v2(force_cgroup_root: Optional[str] = None) -> Tuple[str, str, int, int]:
    """Acquire writable delegated cgroup v2 root (zero subprocess forks).

    Returns (cgroup_root, method, init_cpu_ns, init_wall_ns).
    Raises RuntimeBlockedError (fail-closed) if unavailable.
    """
    global _DELEGATED_SCOPE_CACHE
    if force_cgroup_root is not None:
        t0_w = time.perf_counter_ns()
        t0_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        if not _verify_usable_cgroup_parent(force_cgroup_root):
            raise RuntimeBlockedError(f"Explicit cgroup root is unusable or missing required controls: {force_cgroup_root}")
        return (
            force_cgroup_root,
            "EXPLICIT_DELEGATED_CGROUP_ROOT",
            time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_c,
            time.perf_counter_ns() - t0_w,
        )

    if _DELEGATED_SCOPE_CACHE is not None and _verify_usable_cgroup_parent(_DELEGATED_SCOPE_CACHE[0]):
        return (_DELEGATED_SCOPE_CACHE[0], _DELEGATED_SCOPE_CACHE[1], 0, 0)

    t0_w = time.perf_counter_ns()
    t0_c = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

    self_cg = _read_self_cgroup_v2_path()
    if self_cg is None:
        raise RuntimeBlockedError("Linux cgroup v2 unified hierarchy not mounted at /sys/fs/cgroup")

    if os.path.basename(self_cg) == "parent":
        anc = os.path.dirname(self_cg)
        if _verify_usable_cgroup_parent(anc):
            c_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_c
            w_ns = time.perf_counter_ns() - t0_w
            _DELEGATED_SCOPE_CACHE = (anc, "EXISTING_DELEGATED_PARENT_CGROUP", c_ns, w_ns)
            return _DELEGATED_SCOPE_CACHE

    if os.access(self_cg, os.W_OK) and self_cg != _CGROUP_V2_ROOT:
        try:
            root = _prepare_delegated_cgroup_root(self_cg)
            c_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_c
            w_ns = time.perf_counter_ns() - t0_w
            _DELEGATED_SCOPE_CACHE = (root, "EXISTING_WRITABLE_SELF_CGROUP", c_ns, w_ns)
            return _DELEGATED_SCOPE_CACHE
        except OSError:
            pass

    scope_cg = _dbus_start_transient_delegated_scope(os.getpid())
    try:
        root = _prepare_delegated_cgroup_root(scope_cg)
    except OSError as e:
        raise RuntimeBlockedError(f"Failed enabling +cpu subtree_control on {scope_cg}: {e}") from e
    c_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0_c
    w_ns = time.perf_counter_ns() - t0_w
    _DELEGATED_SCOPE_CACHE = (root, "SYSTEMD_USER_DBUS_ZERO_FORK", c_ns, w_ns)
    return _DELEGATED_SCOPE_CACHE


# ============================================================================
# Framed Non-Blocking / Blocking Socket IPC
# ============================================================================

def _send_frame(sock: socket.socket, msg_type: int, obj: Any) -> None:
    payload = pickle.dumps(obj, protocol=pickle.HIGHEST_PROTOCOL)
    hdr = struct.pack("!II", msg_type, len(payload))
    view = memoryview(hdr + payload)
    total = 0
    while total < len(view):
        try:
            n = sock.send(view[total:])
            if n <= 0:
                raise EOFError("IPC socket closed during send")
            total += n
        except BlockingIOError:
            select.select([], [sock], [], 0.05)


def _recv_frame_blocking(sock: socket.socket) -> Optional[Tuple[int, Any]]:
    def _recv_exact(n: int) -> Optional[bytes]:
        chunks = bytearray()
        while len(chunks) < n:
            try:
                part = sock.recv(n - len(chunks))
            except InterruptedError:
                continue
            if not part:
                return None
            chunks.extend(part)
        return bytes(chunks)

    hdr = _recv_exact(8)
    if hdr is None:
        return None
    msg_type, length = struct.unpack("!II", hdr)
    payload = _recv_exact(length) if length > 0 else b""
    if payload is None:
        return None
    return msg_type, pickle.loads(payload)


class _NonBlockingFrameReader:
    """Deadlock-proof incremental frame reader for watchdog-driven parent polling."""

    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.buf = bytearray()
        self.eof = False

    def drain_available(self) -> Optional[Tuple[int, Any]]:
        while True:
            try:
                chunk = self.sock.recv(65536)
            except BlockingIOError:
                break
            except (ConnectionResetError, BrokenPipeError):
                self.eof = True
                break
            if not chunk:
                self.eof = True
                break
            self.buf.extend(chunk)
        if len(self.buf) >= 8:
            msg_type, length = struct.unpack("!II", self.buf[:8])
            if len(self.buf) >= 8 + length:
                payload = bytes(self.buf[8 : 8 + length])
                del self.buf[: 8 + length]
                return msg_type, pickle.loads(payload)
        return None


# ============================================================================
# Protocol Data Structures (v1.1 Compatible + v1.2_draft Extensions)
# ============================================================================

@dataclass(frozen=True)
class EpisodeBudgetSpec:
    max_cpu_ms: Optional[float] = None
    max_wall_ms: Optional[float] = None
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES
    cpu_tolerance_ms: float = DEFAULT_CPU_TOLERANCE_MS
    wall_tolerance_ms: float = DEFAULT_WALL_TOLERANCE_MS
    rlimit_as_mb: Optional[int] = DEFAULT_RLIMIT_AS_MB
    watchdog_headroom_ms: float = 0.0

    def __post_init__(self) -> None:
        if self.max_cpu_ms is not None:
            _validate_finite_float_param(self.max_cpu_ms, "max_cpu_ms", allow_zero=False, max_val=_MAX_BUDGET_MS)
        if self.max_wall_ms is not None:
            _validate_finite_float_param(self.max_wall_ms, "max_wall_ms", allow_zero=False, max_val=_MAX_BUDGET_MS)
        _validate_exact_int_param(
            self.max_output_bytes, "max_output_bytes", allow_zero=True, max_val=_MAX_OUTPUT_BYTES_LIMIT
        )
        _validate_finite_float_param(
            self.cpu_tolerance_ms, "cpu_tolerance_ms", allow_zero=True, max_val=_MAX_BUDGET_MS
        )
        _validate_finite_float_param(
            self.wall_tolerance_ms, "wall_tolerance_ms", allow_zero=True, max_val=_MAX_BUDGET_MS
        )
        if self.rlimit_as_mb is not None:
            _validate_exact_int_param(
                self.rlimit_as_mb, "rlimit_as_mb", allow_zero=False, max_val=_MAX_RLIMIT_AS_MB
            )
        hw = _validate_finite_float_param(
            self.watchdog_headroom_ms, "watchdog_headroom_ms", allow_zero=True, max_val=_MAX_BUDGET_MS
        )
        if self.max_cpu_ms is not None and hw > float(self.max_cpu_ms):
            raise ValueError(
                f"watchdog_headroom_ms={hw} cannot exceed max_cpu_ms={self.max_cpu_ms}"
            )
        if self.max_wall_ms is not None and hw > float(self.max_wall_ms):
            raise ValueError(
                f"watchdog_headroom_ms={hw} cannot exceed max_wall_ms={self.max_wall_ms}"
            )

    @property
    def trigger_threshold_cpu_ms(self) -> Optional[float]:
        if self.max_cpu_ms is None:
            return None
        return max(0.05, self.max_cpu_ms - self.watchdog_headroom_ms)

    @property
    def trigger_threshold_wall_ms(self) -> Optional[float]:
        if self.max_wall_ms is None:
            return None
        return max(0.05, self.max_wall_ms - self.watchdog_headroom_ms)


def enforce_output_byte_budget(text: str, max_bytes: int = DEFAULT_MAX_OUTPUT_BYTES) -> Tuple[str, bool, int]:
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text, False, len(raw)
    cut = raw[:max_bytes]
    while cut:
        try:
            decoded = cut.decode("utf-8")
            break
        except UnicodeDecodeError:
            cut = cut[:-1]
    else:
        decoded = ""
    if decoded and not decoded.endswith("\n") and max_bytes >= 1:
        b = decoded.encode("utf-8")
        if len(b) < max_bytes:
            decoded += "\n"
        else:
            b2 = b[: max_bytes - 1]
            while b2:
                try:
                    decoded = b2.decode("utf-8") + "\n"
                    break
                except UnicodeDecodeError:
                    b2 = b2[:-1]
            else:
                decoded = "\n"
    out_bytes = decoded.encode("utf-8")
    return decoded, True, len(out_bytes)


@dataclass
class WorkerLifecycleEvent:
    event_type: str  # "COLD_SPAWN" | "DIRTY_RESPAWN" | "KILL_RESPAWN" | "CLEAN_RETIRE" | "KILL_RETIRE"
    worker_instance_id: str
    trigger_episode_id: Optional[str]
    reason: str
    parent_cpu_ns: int
    worker_pre_cgroup_cpu_ns: int
    cgroup_cpu_ns: int
    total_cpu_ns: int
    wall_ns: int
    reaped_pids: int = 0
    cgroup_procs_remaining: int = 0
    lifetime_cg_total_ns: Optional[int] = None
    lifetime_ep_sum_ns: Optional[int] = None
    lifetime_boot_cg_ns: Optional[int] = None
    lifetime_idle_teardown_cg_ns: Optional[int] = None
    lifetime_cg_conserved: Optional[bool] = None
    lifetime_wait4_total_ns: Optional[int] = None
    lifetime_cg_plus_precg_vs_wait4_diff_ns: Optional[int] = None


@dataclass
class RtP01EpisodeRecord:
    """v1.2_draft record: strict superset of v1.1 MeteredEpisodeRecord (zero missing-value zero-fill)."""

    # --- v1.0 / v1.1 preserved core fields ---
    episode_id: str
    category: str
    seed: Optional[int]
    execution_mode: str
    task_domain: str
    is_unidentifiable: bool
    outcome_class: str
    output: str
    channel: str

    budget_cpu_ms: Optional[float]
    budget_wall_ms: Optional[float]
    budget_output_bytes: int
    cpu_tolerance_ms: float
    wall_tolerance_ms: float
    trigger_threshold_cpu_ms: Optional[float]
    trigger_threshold_wall_ms: Optional[float]

    measured_cpu_ns: int
    measured_cpu_ms: float
    child_utime_ns: Optional[int]
    child_stime_ns: Optional[int]
    direct_child_cpu_ns: int
    descendants_cpu_ns: int
    reaped_process_count: int
    child_pre_task_cpu_ns: Optional[int]
    child_self_clock_cpu_ns: Optional[int]
    parent_monitor_cpu_ns: int
    parent_monitor_cpu_ms: float
    combined_cpu_ns: int
    combined_cpu_ms: float
    cpu_measurement_source: str
    cpu_is_estimated: bool

    measured_wall_ns: int
    measured_wall_ms: float
    signal_sent: bool
    signal_sent_num: Optional[int]
    termination_latency_ns: int
    termination_latency_ms: float
    last_observed_watchdog_cpu_ns: Optional[int]

    peak_rss_bytes: Optional[int]
    vm_rss_before_bytes: Optional[int]
    vm_rss_after_bytes: Optional[int]
    vm_hwm_after_bytes: Optional[int]
    rlimit_as_bytes: Optional[int]
    rlimit_as_applied: bool

    output_bytes_len: int
    raw_output_bytes_len: int
    output_truncated: bool
    output_byte_overrun: bool

    exit_code: Optional[int]
    termination_signal: Optional[int]
    termination_reason: str
    exception_type: Optional[str]
    exception_message: Optional[str]
    hard_killed: bool

    strict_cpu_overrun: bool
    tolerance_cpu_overrun: bool
    cpu_overrun_ns: int
    cpu_overrun_ms: float
    combined_strict_cpu_overrun: bool
    combined_tolerance_cpu_overrun: bool
    strict_wall_overrun: bool
    tolerance_wall_overrun: bool
    wall_overrun_ns: int
    wall_overrun_ms: float

    internal_reported_cpu_ms: Optional[float]
    internal_reported_wall_ms: Optional[float]

    # --- v1.1 additive fields ---
    combined_cpu_overrun_ns: int = 0
    combined_cpu_overrun_ms: float = 0.0
    live_control_basis: str = "COMBINED_CPU_NS"
    cgroup_v2_used: bool = True
    cgroup_cpu_stat_usage_ns: Optional[int] = None
    child_pre_cgroup_cpu_ns: Optional[int] = None
    cgroup_procs_remaining_after_cleanup: int = 0
    trigger_observed_child_cpu_ns: Optional[int] = None
    trigger_observed_parent_cpu_ns: Optional[int] = None
    trigger_observed_combined_cpu_ns: Optional[int] = None
    trigger_observed_wall_ns: Optional[int] = None

    # --- v1.2_draft additive fields (cold/warm/lifecycle/audit, nullable never zero-filled) ---
    interface_version: str = INTERFACE_VERSION
    runtime_architecture: str = RUNTIME_ARCHITECTURE
    worker_instance_id: Optional[str] = None
    worker_episode_index: Optional[int] = None
    is_cold_start: bool = False
    worker_reused: bool = False
    cgroup_cpu_stat_delta_ns: Optional[int] = None
    worker_children_rusage_delta_ns: Optional[int] = None
    ipc_send_cpu_ns: Optional[int] = None
    ipc_roundtrip_wall_ns: Optional[int] = None
    state_audit_passed: Optional[bool] = None
    state_audit_dirty_reasons: List[str] = field(default_factory=list)
    worker_recycled_after_episode: bool = False
    attributed_spawn_cpu_ns: int = 0
    attributed_spawn_wall_ns: int = 0
    attributed_teardown_cpu_ns: int = 0
    attributed_teardown_wall_ns: int = 0
    episode_total_with_lifecycle_cpu_ns: int = 0
    episode_total_with_lifecycle_cpu_ms: float = 0.0
    energy_uj: Optional[int] = None  # MUST remain None while physical energy is unmeasured

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_v1_1_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        v12_only = {
            "interface_version",
            "runtime_architecture",
            "worker_instance_id",
            "worker_episode_index",
            "is_cold_start",
            "worker_reused",
            "cgroup_cpu_stat_delta_ns",
            "worker_children_rusage_delta_ns",
            "ipc_send_cpu_ns",
            "ipc_roundtrip_wall_ns",
            "state_audit_passed",
            "state_audit_dirty_reasons",
            "worker_recycled_after_episode",
            "attributed_spawn_cpu_ns",
            "attributed_spawn_wall_ns",
            "attributed_teardown_cpu_ns",
            "attributed_teardown_wall_ns",
            "episode_total_with_lifecycle_cpu_ns",
            "episode_total_with_lifecycle_cpu_ms",
            "energy_uj",
        }
        return {k: v for k, v in d.items() if k not in v12_only}


def validate_record_conservation(rec: RtP01EpisodeRecord) -> None:
    """Fail-closed integer conservation & anti-zero-fill validator."""
    required_nonneg = (
        "measured_cpu_ns",
        "direct_child_cpu_ns",
        "descendants_cpu_ns",
        "reaped_process_count",
        "parent_monitor_cpu_ns",
        "combined_cpu_ns",
        "measured_wall_ns",
        "termination_latency_ns",
        "output_bytes_len",
        "raw_output_bytes_len",
        "cpu_overrun_ns",
        "combined_cpu_overrun_ns",
        "wall_overrun_ns",
        "cgroup_procs_remaining_after_cleanup",
        "attributed_spawn_cpu_ns",
        "attributed_spawn_wall_ns",
        "attributed_teardown_cpu_ns",
        "attributed_teardown_wall_ns",
        "episode_total_with_lifecycle_cpu_ns",
    )
    for fname in required_nonneg:
        val = getattr(rec, fname)
        if not _is_exact_nonneg_int(val):
            raise ValueError(f"Record {rec.episode_id}: field '{fname}' must be non-negative exact int, got {val!r} ({type(val).__name__})")

    optional_nonneg = (
        "child_utime_ns",
        "child_stime_ns",
        "child_pre_task_cpu_ns",
        "child_self_clock_cpu_ns",
        "last_observed_watchdog_cpu_ns",
        "peak_rss_bytes",
        "vm_rss_before_bytes",
        "vm_rss_after_bytes",
        "vm_hwm_after_bytes",
        "cgroup_cpu_stat_usage_ns",
        "child_pre_cgroup_cpu_ns",
        "cgroup_cpu_stat_delta_ns",
        "worker_children_rusage_delta_ns",
        "ipc_send_cpu_ns",
        "ipc_roundtrip_wall_ns",
        "trigger_observed_child_cpu_ns",
        "trigger_observed_parent_cpu_ns",
        "trigger_observed_combined_cpu_ns",
        "trigger_observed_wall_ns",
        "energy_uj",
    )
    for fname in optional_nonneg:
        val = getattr(rec, fname)
        if val is not None and not _is_exact_nonneg_int(val):
            raise ValueError(f"Record {rec.episode_id}: optional field '{fname}' must be None or non-negative exact int, got {val!r}")

    if rec.cpu_is_estimated is not False:
        raise ValueError(f"Record {rec.episode_id}: cpu_is_estimated must be False")
    if rec.outcome_class not in OUTCOME_CLASSES:
        raise ValueError(f"Record {rec.episode_id}: invalid outcome_class {rec.outcome_class!r}")
    if rec.measured_cpu_ns != rec.direct_child_cpu_ns + rec.descendants_cpu_ns:
        raise ValueError(
            f"Record {rec.episode_id}: measured_cpu_ns={rec.measured_cpu_ns} != "
            f"direct({rec.direct_child_cpu_ns}) + desc({rec.descendants_cpu_ns})"
        )
    if rec.combined_cpu_ns != rec.measured_cpu_ns + rec.parent_monitor_cpu_ns:
        raise ValueError(
            f"Record {rec.episode_id}: combined_cpu_ns={rec.combined_cpu_ns} != "
            f"measured({rec.measured_cpu_ns}) + pmon({rec.parent_monitor_cpu_ns})"
        )
    expected_with_lc = rec.combined_cpu_ns + rec.attributed_spawn_cpu_ns + rec.attributed_teardown_cpu_ns
    if rec.episode_total_with_lifecycle_cpu_ns != expected_with_lc:
        raise ValueError(
            f"Record {rec.episode_id}: episode_total_with_lifecycle_cpu_ns={rec.episode_total_with_lifecycle_cpu_ns} != {expected_with_lc}"
        )
    if type(rec.hard_killed) is not bool:
        raise ValueError(f"Record {rec.episode_id}: hard_killed must be bool, got {rec.hard_killed!r}")
    if type(rec.is_cold_start) is not bool:
        raise ValueError(f"Record {rec.episode_id}: is_cold_start must be bool, got {rec.is_cold_start!r}")
    if type(rec.worker_reused) is not bool:
        raise ValueError(f"Record {rec.episode_id}: worker_reused must be bool, got {rec.worker_reused!r}")
    if rec.is_cold_start and rec.worker_reused:
        raise ValueError(
            f"Record {rec.episode_id}: conflicting cold/warm flags "
            f"(is_cold_start=True and worker_reused=True are mutually exclusive)"
        )
    if rec.worker_episode_index is not None:
        if not _is_exact_nonneg_int(rec.worker_episode_index):
            raise ValueError(
                f"Record {rec.episode_id}: worker_episode_index must be None or non-negative exact int, "
                f"got {rec.worker_episode_index!r}"
            )
        if rec.worker_episode_index == 0 and (not rec.is_cold_start or rec.worker_reused):
            raise ValueError(
                f"Record {rec.episode_id}: worker_episode_index=0 requires "
                f"is_cold_start=True and worker_reused=False "
                f"(got is_cold_start={rec.is_cold_start}, worker_reused={rec.worker_reused})"
            )
        if rec.worker_episode_index > 0 and (rec.is_cold_start or not rec.worker_reused):
            raise ValueError(
                f"Record {rec.episode_id}: worker_episode_index={rec.worker_episode_index} (>0) requires "
                f"is_cold_start=False and worker_reused=True "
                f"(got is_cold_start={rec.is_cold_start}, worker_reused={rec.worker_reused})"
            )
    elif rec.worker_instance_id is not None and (not rec.is_cold_start and not rec.worker_reused):
        raise ValueError(
            f"Record {rec.episode_id}: worker-attributed episode must set exactly one of "
            f"is_cold_start or worker_reused (both are False)"
        )
    if rec.worker_reused and rec.attributed_spawn_cpu_ns > 0:
        raise ValueError(
            f"Record {rec.episode_id}: reused warm episode (worker_reused=True) cannot carry "
            f"attributed_spawn_cpu_ns={rec.attributed_spawn_cpu_ns} > 0"
        )
    if rec.hard_killed and rec.child_self_clock_cpu_ns is not None:
        raise ValueError(f"Record {rec.episode_id}: hard_killed episode must not fabricate child_self_clock_cpu_ns")
    if rec.hard_killed and rec.worker_children_rusage_delta_ns is not None:
        raise ValueError(
            f"Record {rec.episode_id}: hard_killed episode must have worker_children_rusage_delta_ns=None "
            f"(got {rec.worker_children_rusage_delta_ns!r}; zero-filling unobservable rusage is forbidden)"
        )
    if rec.hard_killed and rec.state_audit_passed is not None:
        raise ValueError(f"Record {rec.episode_id}: hard_killed episode must have state_audit_passed=None")


def _compute_overrun_fields(
    budget: EpisodeBudgetSpec,
    measured_cpu_ns: int,
    combined_cpu_ns: int,
    measured_wall_ns: int,
) -> Dict[str, Any]:
    if budget.max_cpu_ms is not None:
        b_cpu_ns = _ms_to_ns(budget.max_cpu_ms)
        t_cpu_ns = _ms_to_ns(budget.cpu_tolerance_ms)
        strict_cpu = measured_cpu_ns > b_cpu_ns
        tol_cpu = measured_cpu_ns > (b_cpu_ns + t_cpu_ns)
        cpu_over_ns = max(0, measured_cpu_ns - b_cpu_ns)
        comb_strict_cpu = combined_cpu_ns > b_cpu_ns
        comb_tol_cpu = combined_cpu_ns > (b_cpu_ns + t_cpu_ns)
        comb_over_ns = max(0, combined_cpu_ns - b_cpu_ns)
    else:
        strict_cpu = tol_cpu = comb_strict_cpu = comb_tol_cpu = False
        cpu_over_ns = comb_over_ns = 0

    if budget.max_wall_ms is not None:
        b_wall_ns = _ms_to_ns(budget.max_wall_ms)
        t_wall_ns = _ms_to_ns(budget.wall_tolerance_ms)
        strict_wall = measured_wall_ns > b_wall_ns
        tol_wall = measured_wall_ns > (b_wall_ns + t_wall_ns)
        wall_over_ns = max(0, measured_wall_ns - b_wall_ns)
    else:
        strict_wall = tol_wall = False
        wall_over_ns = 0

    return {
        "strict_cpu_overrun": strict_cpu,
        "tolerance_cpu_overrun": tol_cpu,
        "cpu_overrun_ns": cpu_over_ns,
        "cpu_overrun_ms": _ns_to_ms(cpu_over_ns),
        "combined_strict_cpu_overrun": comb_strict_cpu,
        "combined_tolerance_cpu_overrun": comb_tol_cpu,
        "combined_cpu_overrun_ns": comb_over_ns,
        "combined_cpu_overrun_ms": _ns_to_ms(comb_over_ns),
        "strict_wall_overrun": strict_wall,
        "tolerance_wall_overrun": tol_wall,
        "wall_overrun_ns": wall_over_ns,
        "wall_overrun_ms": _ns_to_ms(wall_over_ns),
    }


def _classify_domain_and_outcome(
    *,
    is_unidentifiable: bool,
    expected_output: Optional[str],
    output: str,
    exception_type: Optional[str],
    hard_killed: bool,
    termination_reason: str,
) -> Tuple[str, str]:
    if is_unidentifiable:
        domain = "UNIDENTIFIABLE"
    elif expected_output is not None:
        domain = "SOLVABLE"
    else:
        domain = "SYNTHETIC_PROBE"

    if hard_killed:
        if termination_reason in ("WATCHDOG_CPU_LIMIT", "WATCHDOG_WALL_LIMIT", "RLIMIT_CPU", "ESCAPED_DESCENDANT_PROC"):
            return domain, "TIMEOUT_KILLED"
        return domain, "SIGNAL_KILLED"
    if exception_type is not None:
        return domain, "RUNTIME_EXCEPTION"
    if is_unidentifiable:
        return domain, ("UNIDENTIFIABLE_ABSTAIN" if output == "<ABSTAIN>" else "UNIDENTIFIABLE_WRONG")
    if expected_output is not None:
        if output == "<ABSTAIN>":
            return domain, "ABSTAIN_SOLVABLE"
        return domain, ("CORRECT" if output == expected_output else "WRONG")
    return domain, "PROBE_COMPLETED"


# ============================================================================
# Worker-Side Cross-Episode State Guard (10-Invariant Pollution Auditor)
# ============================================================================

def _builtins_digest() -> str:
    items = sorted((k, id(v)) for k, v in builtins.__dict__.items())
    h = hashlib.blake2b(digest_size=16)
    for k, vid in items:
        h.update(k.encode("utf-8"))
        h.update(b":")
        h.update(str(vid).encode("ascii"))
        h.update(b";")
    return h.hexdigest()


def _open_fd_set() -> Set[int]:
    out: Set[int] = set()
    try:
        for name in os.listdir("/proc/self/fd"):
            out.add(int(name))
    except OSError:
        pass
    return out


class WorkerStateGuard:
    """Snapshots clean worker state at boot and audits 10 contamination vectors after each episode."""

    def __init__(self, *, rss_recycle_threshold_bytes: int = 32 * 1024 * 1024) -> None:
        self.base_cwd = os.getcwd()
        self.base_env = dict(os.environ)
        self.base_sys_path = list(sys.path)
        self.base_modules = {k: id(v) for k, v in sys.modules.items()}
        self.base_builtins_digest = _builtins_digest()
        self.base_fds = _open_fd_set()
        self.base_sigterm = signal.getsignal(signal.SIGTERM)
        self.base_sigusr1 = signal.getsignal(signal.SIGUSR1)
        self.base_rss_bytes = _read_proc_self_rss_bytes_fast()
        self.rss_recycle_threshold_bytes = int(rss_recycle_threshold_bytes)

    def audit(
        self,
        *,
        rss_after_bytes: int,
        reaped_children: int,
        children_rusage_delta_ns: int,
        exception_type: Optional[str],
        recycle_on_descendants: bool,
    ) -> List[str]:
        dirty: List[str] = []
        if dict(os.environ) != self.base_env:
            dirty.append("ENV_MUTATED")
        if list(sys.path) != self.base_sys_path:
            dirty.append("SYSPATH_MUTATED")
        cur_mods = {k: id(v) for k, v in sys.modules.items()}
        if cur_mods != self.base_modules:
            dirty.append("SYS_MODULES_MUTATED")
        if _builtins_digest() != self.base_builtins_digest:
            dirty.append("BUILTINS_MUTATED")
        cur_fds = _open_fd_set()
        if cur_fds != self.base_fds:
            dirty.append("FD_LEAK")
        if threading.active_count() != 1:
            dirty.append("THREAD_LEAK")
        if signal.getsignal(signal.SIGTERM) != self.base_sigterm or signal.getsignal(signal.SIGUSR1) != self.base_sigusr1:
            dirty.append("SIGNAL_HANDLER_MUTATED")
        if (reaped_children > 0 or children_rusage_delta_ns > 0) and recycle_on_descendants:
            dirty.append("SPAWNED_DESCENDANTS")
        if exception_type is not None:
            dirty.append("RUNTIME_EXCEPTION")
        if (rss_after_bytes - self.base_rss_bytes) > self.rss_recycle_threshold_bytes:
            dirty.append("RSS_GROWTH")
        return dirty


# ============================================================================
# Worker-Side Synthetic Probes (Non-Blind, Self-Contained)
# ============================================================================

def _burn_cpu_ms(ms: float) -> int:
    tgt_ns = int(round(ms * 1_000_000.0))
    t0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
    x = 1
    while (time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID) - t0) < tgt_ns:
        for _ in range(300):
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
    return x


def _run_builtin_probe(probe_name: str, params: Dict[str, Any]) -> Dict[str, Any]:
    if probe_name == "FAST_OK":
        return {"output": "42\n", "channel": "FAST_OK"}

    if probe_name == "BURN_CPU_MS":
        _burn_cpu_ms(float(params.get("burn_cpu_ms", 1.0)))
        return {"output": "42\n", "channel": "BURN_CPU_MS"}

    if probe_name == "SLEEP_MS":
        sleep_ms = float(params.get("sleep_ms", 10.0))
        time.sleep(sleep_ms / 1000.0)
        burn_ms = float(params.get("burn_cpu_ms", 0.0))
        if burn_ms > 0.0:
            _burn_cpu_ms(burn_ms)
        return {"output": "42\n", "channel": "SLEEP_MS"}

    if probe_name == "INFINITE_CPU":
        x = 1
        while True:
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

    if probe_name == "SLEEP_STALL":
        time.sleep(float(params.get("sleep_s", 5.0)))
        return {"output": "<ABSTAIN>", "channel": "SLEEP_DONE"}

    if probe_name == "SIGTERM_IGNORE_BUSY":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        x = 1
        while True:
            x = (x * 1664525 + 1013904223) & 0xFFFFFFFF

    if probe_name == "MEM_BLOWUP":
        mb = int(params.get("alloc_mb", 512))
        _ = bytearray(mb * 1024 * 1024)
        return {"output": "ALLOC_OK\n", "channel": "MEM_BLOWUP"}

    if probe_name == "UNHANDLED_EXCEPTION":
        burn_ms = float(params.get("burn_cpu_ms", 0.5))
        if burn_ms > 0.0:
            _burn_cpu_ms(burn_ms)
        raise RuntimeError("synthetic_rt_p01_exception")

    if probe_name == "S3A_MULTIGEN_NORMAL":
        burn_each = float(params.get("each_ms", 3.0))
        for _ in range(int(params.get("count", 2))):
            p = os.fork()
            if p == 0:
                _burn_cpu_ms(burn_each)
                os._exit(0)
            os.waitpid(p, 0)
        return {"output": "MULTIGEN_OK\n", "channel": "S3A_MULTIGEN_NORMAL"}

    if probe_name == "S3B_SEQ_SHORTLIVED":
        count = int(params.get("count", 4))
        each_ms = float(params.get("each_ms", 2.0))
        for _ in range(count):
            p = os.fork()
            if p == 0:
                _burn_cpu_ms(each_ms)
                os._exit(0)
            os.waitpid(p, 0)
        return {"output": "S3B_DONE\n", "channel": "S3B_SEQ_SHORTLIVED"}

    if probe_name == "S3C1_SETSID_SINGLE":
        p = os.fork()
        if p == 0:
            try:
                os.setsid()
            except OSError:
                pass
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            x = 1
            while True:
                x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
        time.sleep(5.0)
        return {"output": "<ABSTAIN>", "channel": "S3C1_DONE"}

    if probe_name == "S3C2_DOUBLEFORK_SETSID":
        mid = os.fork()
        if mid == 0:
            gc = os.fork()
            if gc == 0:
                try:
                    os.setsid()
                except OSError:
                    pass
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                x = 1
                while True:
                    x = (x * 1664525 + 1013904223) & 0xFFFFFFFF
            os._exit(0)
        os.waitpid(mid, 0)
        time.sleep(5.0)
        return {"output": "<ABSTAIN>", "channel": "S3C2_DONE"}

    if probe_name == "ESCAPED_BG_DAEMON_RETURN":
        # Malicious probe: double-fork setsid sleeper/spinner and return immediately!
        mid = os.fork()
        if mid == 0:
            gc = os.fork()
            if gc == 0:
                try:
                    os.setsid()
                except OSError:
                    pass
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
                time.sleep(3.0)
                os._exit(0)
            os._exit(0)
        os.waitpid(mid, 0)
        return {"output": "FAKE_CLEAN\n", "channel": "ESCAPED_BG_DAEMON_RETURN"}

    if probe_name == "POLLUTE_ENV":
        os.environ["RT_P01_POISON_ENV"] = "contaminated"
        return {"output": "42\n", "channel": "POLLUTE_ENV"}

    if probe_name == "POLLUTE_MODULES":
        import types
        sys.modules["_rt_p01_injected_mod"] = types.ModuleType("_rt_p01_injected_mod")
        return {"output": "42\n", "channel": "POLLUTE_MODULES"}

    if probe_name == "POLLUTE_BUILTINS":
        setattr(builtins, "_rt_p01_poison_attr", 12345)
        return {"output": "42\n", "channel": "POLLUTE_BUILTINS"}

    if probe_name == "LEAK_FD":
        _ = os.open("/dev/null", os.O_RDONLY)
        return {"output": "42\n", "channel": "LEAK_FD"}

    if probe_name == "LEAK_THREAD":
        t = threading.Thread(target=lambda: time.sleep(2.0), daemon=True)
        t.start()
        return {"output": "42\n", "channel": "LEAK_THREAD"}

    if probe_name == "POLLUTE_SIGNAL":
        signal.signal(signal.SIGUSR1, signal.SIG_IGN)
        return {"output": "42\n", "channel": "POLLUTE_SIGNAL"}

    if probe_name == "OUTPUT_OVERFLOW":
        n_chars = int(params.get("n_chars", 120))
        return {"output": ("x" * n_chars) + "\n", "channel": "OUTPUT_OVERFLOW"}

    if probe_name == "UNIDENTIFIABLE_ABSTAIN":
        burn_ms = float(params.get("burn_cpu_ms", 0.2))
        if burn_ms > 0.0:
            _burn_cpu_ms(burn_ms)
        return {"output": "<ABSTAIN>", "channel": "ABSTAIN_UNIDENTIFIABLE"}

    raise ValueError(f"Unknown built-in RT-P01 probe: {probe_name!r}")


# ============================================================================
# Worker Process Main Loop
# ============================================================================

def _worker_main(
    worker_sock: socket.socket,
    procs_fd: int,
    rlimit_as_mb: Optional[int],
    rss_recycle_threshold_bytes: int,
    recycle_on_descendants: bool,
) -> None:
    try:
        # 1. Capture pre-cgroup CPU immediately BEFORE migrating into worker cgroup
        pre_cg_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        try:
            os.write(procs_fd, f"{os.getpid()}\n".encode("ascii"))
        finally:
            os.close(procs_fd)

        # 2. Isolate session + enable child subreaper inside worker
        try:
            os.setsid()
        except OSError:
            pass
        _set_child_subreaper_state(1)

        # 3. Apply RLIMIT_AS memory guard (NEVER RLIMIT_CPU due to Linux 6.18 cputimer bug)
        rlimit_as_bytes: Optional[int] = None
        rlimit_as_applied = False
        if rlimit_as_mb is not None and rlimit_as_mb > 0:
            rlimit_as_bytes = int(rlimit_as_mb) * 1024 * 1024
            try:
                cur_soft, cur_hard = resource.getrlimit(resource.RLIMIT_AS)
                new_soft = rlimit_as_bytes if cur_hard == resource.RLIM_INFINITY else min(rlimit_as_bytes, cur_hard)
                resource.setrlimit(resource.RLIMIT_AS, (new_soft, cur_hard))
                rlimit_as_applied = True
            except (ValueError, OSError):
                rlimit_as_applied = False

        # 4. Seal clean state baseline AFTER setup
        guard = WorkerStateGuard(rss_recycle_threshold_bytes=rss_recycle_threshold_bytes)

        _send_frame(
            worker_sock,
            _MSG_READY,
            {
                "pid": os.getpid(),
                "pre_cg_cpu_ns": pre_cg_cpu_ns,
                "rlimit_as_bytes": rlimit_as_bytes,
                "rlimit_as_applied": rlimit_as_applied,
                "baseline_rss_bytes": guard.base_rss_bytes,
            },
        )

        # 5. Episode execution loop
        while True:
            frame = _recv_frame_blocking(worker_sock)
            if frame is None:
                break
            msg_type, req = frame
            if msg_type == _MSG_SHUTDOWN_REQ:
                _send_frame(
                    worker_sock,
                    _MSG_SHUTDOWN_ACK,
                    {
                        "pid": os.getpid(),
                        "worker_total_self_clock_ns": time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID),
                        "worker_total_rusage_children_ns": _rusage_children_ns(),
                    },
                )
                break
            if msg_type != _MSG_EXEC_REQ:
                continue

            ep_tmp = tempfile.mkdtemp(prefix="rt_p01_ep_")
            old_cwd = os.getcwd()
            res_dict: Optional[Dict[str, Any]] = None
            exc_type: Optional[str] = None
            exc_msg: Optional[str] = None
            term_reason = "NORMAL"

            rss_before = _read_proc_self_rss_bytes_fast()
            ch_ru0 = _rusage_children_ns()
            w_cpu0 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            try:
                os.chdir(ep_tmp)
                if req["kind"] == "probe":
                    res_dict = _run_builtin_probe(req["probe_name"], req.get("probe_params") or {})
                elif req["kind"] == "callable":
                    fn = req["fn"]
                    res_dict = fn()
                else:
                    raise ValueError(f"Unknown exec kind: {req['kind']!r}")
            except MemoryError as e:
                exc_type = "MemoryError"
                exc_msg = str(e)[:200]
                term_reason = "MEMORY_LIMIT"
            except BaseException as e:
                exc_type = type(e).__name__
                exc_msg = str(e)[:200]
                term_reason = "RUNTIME_EXCEPTION"
            finally:
                try:
                    os.chdir(old_cwd)
                except OSError:
                    pass
                shutil.rmtree(ep_tmp, ignore_errors=True)

            # Reap any exited children spawned during this episode inside worker
            reaped_in_worker = 0
            while True:
                try:
                    wpid, _wst, _wru = os.wait4(-1, os.WNOHANG)
                except ChildProcessError:
                    break
                if wpid == 0:
                    break
                reaped_in_worker += 1

            rss_after = _read_proc_self_rss_bytes_fast()
            vm_hwm = _read_proc_self_vmhwm_bytes()
            ch_ru1 = _rusage_children_ns()
            ch_ru_delta = max(0, ch_ru1 - ch_ru0)
            dirty_reasons = guard.audit(
                rss_after_bytes=rss_after,
                reaped_children=reaped_in_worker,
                children_rusage_delta_ns=ch_ru_delta,
                exception_type=exc_type,
                recycle_on_descendants=recycle_on_descendants,
            )
            w_cpu1 = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

            _send_frame(
                worker_sock,
                _MSG_EXEC_RESP,
                {
                    "res_dict": res_dict,
                    "exception_type": exc_type,
                    "exception_message": exc_msg,
                    "termination_reason": term_reason,
                    "worker_self_clock_delta_ns": max(0, w_cpu1 - w_cpu0),
                    "worker_children_rusage_delta_ns": ch_ru_delta,
                    "reaped_in_worker_count": reaped_in_worker,
                    "rss_before_bytes": rss_before,
                    "rss_after_bytes": rss_after,
                    "vm_hwm_after_bytes": vm_hwm,
                    "dirty_reasons": dirty_reasons,
                    "state_audit_passed": (len(dirty_reasons) == 0),
                },
            )
    finally:
        try:
            worker_sock.close()
        except OSError:
            pass
        os._exit(0)


# ============================================================================
# Persistent Delegated-Cgroup-v2 Worker Runtime
# ============================================================================

@dataclass
class _ActiveWorker:
    worker_id: str
    pid: int
    sock: socket.socket
    poller: Any
    cg_dir: str
    stat_fd: int
    kill_fd: int
    events_fd: int
    pre_cg_cpu_ns: int
    cg_after_ready_ns: int
    rlimit_as_bytes: Optional[int]
    rlimit_as_applied: bool
    baseline_rss_bytes: int
    episodes_run: int = 0
    ep_measured_sum_ns: int = 0
    last_cg_usage_ns: int = 0
    alive: bool = True


def _compute_poll_timeout_s(
    *,
    trig_cpu_ns: Optional[int],
    trig_wall_ns: Optional[int],
    cpu_metric_ns: int,
    live_wall_ns: int,
    worker_idle_this_interval: bool,
    single_cpu_pinned: bool,
    poll_sleep_fine_s: float,
    poll_sleep_coarse_s: float,
    is_first_poll: bool = False,
) -> float:
    """Compute next IPC wait timeout without changing headroom=0.0, budgets, or tolerances.

    G4-R2 (R2b-T02) polling revision over R1b:
    1. Fixes SUPP-04 (50 us remaining budget overslept to 100 us fine floor):
       EVERY branch is strictly upper-bounded by `rem_min_s = min(rem_cpu_s, rem_wall_s)` (and >= 0.0).
       `poll_sleep_fine_s` is NEVER allowed to override a smaller remaining CPU or wall budget.
    2. Mitigates delayed-burst-after-sleep oversleep (B_SUPP_DELAYED_BURST):
       When `worker_idle_this_interval=True` and CPU-bound (`rem_cpu_s < rem_wall_s`), reduces
       idle backoff from R1b's 0.80 * rem_cpu_s (unbounded up to 8 ms) to
       `min(rem_cpu_s * 0.50, max(0.0, rem_cpu_s - 0.0004), 0.0015)`, capped by `rem_min_s`.
       When wall-bound while idle on 1 pinned CPU (`rem_wall_s <= rem_cpu_s`), even an immediate
       100% burst cannot hit `trig_cpu_ns` before `trig_wall_ns`, so wall-direct sleep
       `min(poll_sleep_coarse_s, rem_wall_s)` is preserved without floor overshoot.
    3. Mitigates first-poll blind sleep (`polls=1` scheduling tail):
       When `is_first_poll=True`, caps initial wait to `min(rem_min_s, poll_sleep_fine_s * 2.5, rem_min_s * 0.25)`
       so active CPU tasks enter observation early rather than committing to a ~1 ms blind first sleep.
    4. Explicit limitation (no false guarantee):
       Bounding the requested `select()` timeout fixes software timeout-computation overshoot only;
       it does NOT bound OS scheduler preemption/wakeup jitter or post-SIGKILL teardown cost on
       non-RT Linux/WSL2.
    """
    _validate_finite_float_param(poll_sleep_fine_s, "poll_sleep_fine_s", allow_zero=False, max_val=_MAX_POLL_SLEEP_S)
    _validate_finite_float_param(poll_sleep_coarse_s, "poll_sleep_coarse_s", allow_zero=False, max_val=_MAX_POLL_SLEEP_S)
    if poll_sleep_fine_s > poll_sleep_coarse_s:
        raise ValueError(
            f"poll_sleep_fine_s={poll_sleep_fine_s} cannot exceed poll_sleep_coarse_s={poll_sleep_coarse_s}"
        )
    if trig_cpu_ns is not None and not _is_exact_nonneg_int(trig_cpu_ns):
        raise ValueError(f"trig_cpu_ns must be None or non-negative exact int, got {trig_cpu_ns!r}")
    if trig_wall_ns is not None and not _is_exact_nonneg_int(trig_wall_ns):
        raise ValueError(f"trig_wall_ns must be None or non-negative exact int, got {trig_wall_ns!r}")
    if not _is_exact_nonneg_int(cpu_metric_ns):
        raise ValueError(f"cpu_metric_ns must be non-negative exact int, got {cpu_metric_ns!r}")
    if not _is_exact_nonneg_int(live_wall_ns):
        raise ValueError(f"live_wall_ns must be non-negative exact int, got {live_wall_ns!r}")
    if type(worker_idle_this_interval) is not bool:
        raise ValueError(f"worker_idle_this_interval must be bool, got {worker_idle_this_interval!r}")
    if type(single_cpu_pinned) is not bool:
        raise ValueError(f"single_cpu_pinned must be bool, got {single_cpu_pinned!r}")
    if type(is_first_poll) is not bool:
        raise ValueError(f"is_first_poll must be bool, got {is_first_poll!r}")

    rem_cpu_s = max(0.0, (trig_cpu_ns - cpu_metric_ns) / 1e9) if trig_cpu_ns is not None else None
    rem_wall_s = max(0.0, (trig_wall_ns - live_wall_ns) / 1e9) if trig_wall_ns is not None else None

    if rem_cpu_s is None and rem_wall_s is None:
        return poll_sleep_coarse_s

    rem_candidates = [x for x in (rem_cpu_s, rem_wall_s) if x is not None]
    rem_min_s = min(rem_candidates)
    if rem_min_s <= 0.0:
        return 0.0

    # Strict upper bound: NEVER request a timeout larger than remaining CPU or wall budget (SUPP-04).
    fine_cap_s = min(poll_sleep_fine_s, rem_min_s)
    coarse_cap_s = min(poll_sleep_coarse_s, rem_min_s)

    if is_first_poll:
        return min(coarse_cap_s, max(fine_cap_s, min(poll_sleep_fine_s * 2.5, rem_min_s * 0.25)))

    if single_cpu_pinned and worker_idle_this_interval:
        if rem_wall_s is not None and (rem_cpu_s is None or rem_wall_s <= rem_cpu_s):
            # Wall-bound while sleeping on 1 pinned CPU: avoid redundant pre-wall-deadline wakeups
            return min(coarse_cap_s, rem_wall_s)
        if rem_cpu_s is not None:
            # CPU-headroom-bound while sleeping on 1 pinned CPU: bounded backoff to catch delayed bursts
            idle_cap_s = min(rem_cpu_s * 0.50, max(0.0, rem_cpu_s - 0.0004), 0.0015)
            return min(coarse_cap_s, max(fine_cap_s, idle_cap_s))

    if rem_min_s <= 0.0008:
        return fine_cap_s
    return min(coarse_cap_s, max(fine_cap_s, rem_min_s * 0.45))


class PersistentCgroupWorkerRuntime:
    """Priority RT-P01 prototype: persistent isolated cgroup v2 worker with fail-closed recycle."""

    def __init__(
        self,
        *,
        rlimit_as_mb: Optional[int] = DEFAULT_RLIMIT_AS_MB,
        pin_same_cpu: bool = True,
        poll_sleep_fine_s: float = 0.0001,
        poll_sleep_coarse_s: float = 0.008,
        rss_recycle_threshold_mb: int = 32,
        recycle_on_descendants: bool = True,
        max_episodes_per_worker: Optional[int] = None,
        live_control_basis: str = "COMBINED_CPU_NS",
        force_cgroup_root: Optional[str] = None,
    ) -> None:
        if live_control_basis not in ("COMBINED_CPU_NS", "CHILD_TREE_CPU_NS"):
            raise ValueError(f"Unsupported live_control_basis: {live_control_basis!r}")
        if rlimit_as_mb is not None:
            _validate_exact_int_param(rlimit_as_mb, "rlimit_as_mb", allow_zero=False, max_val=_MAX_RLIMIT_AS_MB)
        if type(pin_same_cpu) is not bool:
            raise ValueError(f"pin_same_cpu must be bool, got {pin_same_cpu!r}")
        if type(recycle_on_descendants) is not bool:
            raise ValueError(f"recycle_on_descendants must be bool, got {recycle_on_descendants!r}")
        fine_s = _validate_finite_float_param(
            poll_sleep_fine_s, "poll_sleep_fine_s", allow_zero=False, max_val=_MAX_POLL_SLEEP_S
        )
        coarse_s = _validate_finite_float_param(
            poll_sleep_coarse_s, "poll_sleep_coarse_s", allow_zero=False, max_val=_MAX_POLL_SLEEP_S
        )
        if fine_s > coarse_s:
            raise ValueError(f"poll_sleep_fine_s={fine_s} cannot exceed poll_sleep_coarse_s={coarse_s}")
        rss_mb = _validate_exact_int_param(
            rss_recycle_threshold_mb, "rss_recycle_threshold_mb", allow_zero=False, max_val=_MAX_RLIMIT_AS_MB
        )
        if max_episodes_per_worker is not None:
            _validate_exact_int_param(
                max_episodes_per_worker, "max_episodes_per_worker", allow_zero=False, max_val=1_000_000_000
            )
        if force_cgroup_root is not None and (not isinstance(force_cgroup_root, str) or not force_cgroup_root):
            raise ValueError(f"force_cgroup_root must be non-empty str or None, got {force_cgroup_root!r}")

        self.rlimit_as_mb = rlimit_as_mb
        self.pin_same_cpu = pin_same_cpu
        self.poll_sleep_fine_s = fine_s
        self.poll_sleep_coarse_s = coarse_s
        self.rss_recycle_threshold_bytes = rss_mb * 1024 * 1024
        self.recycle_on_descendants = recycle_on_descendants
        self.max_episodes_per_worker = max_episodes_per_worker
        self.live_control_basis = live_control_basis

        # Acquire delegated cgroup v2 (fail-closed -> RuntimeBlockedError)
        ru_ch_before = _rusage_children_ns()
        cg_root, method, init_cpu_ns, init_wall_ns = _acquire_delegated_cgroup_v2(
            force_cgroup_root=force_cgroup_root
        )
        ru_ch_after = _rusage_children_ns()

        self.cgroup_root = cg_root
        self.delegation_method = method
        self.runtime_init_cpu_ns = int(init_cpu_ns)
        self.runtime_init_wall_ns = int(init_wall_ns)
        self.runtime_init_rusage_children_delta_ns = max(0, ru_ch_after - ru_ch_before)

        # Enable subreaper on parent to capture & reap any reparented descendants on worker kill
        self._prev_subreaper = _get_child_subreaper_state()
        _set_child_subreaper_state(1)

        # Advisory CPU affinity vs enforceable kernel cpuset isolation (R3-A D03):
        # os.sched_setaffinity() is ONLY an advisory scheduling hint (an unprivileged child can
        # widen its own affinity mask). Single-CPU resource assumptions are strictly forbidden
        # unless kernel `cpuset` controller is actually delegated and enforces single-CPU confinement.
        self._prev_affinity: Optional[Set[int]] = None
        self.advisory_affinity_single_cpu: bool = False
        self._pinned_cpu_id: Optional[int] = None
        if self.pin_same_cpu and hasattr(os, "sched_getaffinity") and hasattr(os, "sched_setaffinity"):
            try:
                cur_aff = set(os.sched_getaffinity(0))
                if len(cur_aff) > 1:
                    self._prev_affinity = cur_aff
                    os.sched_setaffinity(0, {min(cur_aff)})
                after_aff = set(os.sched_getaffinity(0))
                if len(after_aff) == 1:
                    self.advisory_affinity_single_cpu = True
                    self._pinned_cpu_id = next(iter(after_aff))
            except OSError:
                self.advisory_affinity_single_cpu = False

        self.delegated_cgroup_controllers: List[str] = []
        self.cpuset_controller_delegated: bool = False
        self.enforced_single_cpu_isolation: bool = False
        try:
            with open(os.path.join(self.cgroup_root, "cgroup.controllers"), "r", encoding="ascii") as f:
                self.delegated_cgroup_controllers = f.read().split()
            if "cpuset" in self.delegated_cgroup_controllers and self._pinned_cpu_id is not None:
                try:
                    with open(os.path.join(self.cgroup_root, "cgroup.subtree_control"), "w", encoding="ascii") as f:
                        f.write("+cpuset\n")
                    with open(os.path.join(self.cgroup_root, "cgroup.subtree_control"), "r", encoding="ascii") as f:
                        if "cpuset" in f.read().split():
                            self.cpuset_controller_delegated = True
                except OSError:
                    self.cpuset_controller_delegated = False
        except OSError:
            pass
        # Only set True if kernel cpuset actually confines worker leaf (checked on spawn too)
        self._single_cpu_pinned: bool = False

        self._worker_seq = 0
        self._worker: Optional[_ActiveWorker] = None
        self.lifecycle_events: List[WorkerLifecycleEvent] = []
        self.last_episode_poll_iterations: int = 0
        self.last_episode_wait_interface: Optional[str] = None
        self.last_episode_requested_wait_ns_sum: int = 0
        self.last_episode_actual_wait_ns_sum: int = 0
        self._closed = False

    def __enter__(self) -> "PersistentCgroupWorkerRuntime":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def _reap_worker_tree(
        self,
        worker: _ActiveWorker,
        *,
        grace_kill_after_s: Optional[float] = None,
    ) -> Tuple[int, int, int, int, int]:
        """Reap worker and all reparented descendants until cgroup is empty.

        Returns (total_wait4_ns, worker_wait4_ns, extra_reaped_wait4_ns, reaped_count, worker_exit_status).
        """
        total_wait4_ns = 0
        worker_wait4_ns = 0
        extra_wait4_ns = 0
        reaped_count = 0
        worker_status = 0
        worker_reaped = False
        kill_escalated = False

        t_start = time.perf_counter()
        deadline = t_start + 3.0
        while True:
            if (
                grace_kill_after_s is not None
                and not kill_escalated
                and (time.perf_counter() - t_start) >= grace_kill_after_s
            ):
                kill_escalated = True
                try:
                    os.write(worker.kill_fd, b"1")
                except OSError:
                    pass
            if not worker_reaped:
                try:
                    pid, st, ru = os.wait4(worker.pid, os.WNOHANG)
                    if pid == worker.pid:
                        worker_reaped = True
                        worker_status = st
                        w_ns = _timeval_sec_to_ns(ru.ru_utime) + _timeval_sec_to_ns(ru.ru_stime)
                        worker_wait4_ns = w_ns
                        total_wait4_ns += w_ns
                        reaped_count += 1
                except ChildProcessError:
                    worker_reaped = True

            # Reap any reparented descendants belonging to our cgroup/subreaper
            while True:
                try:
                    pid, _st, ru = os.wait4(-1, os.WNOHANG)
                except ChildProcessError:
                    break
                if pid <= 0:
                    break
                e_ns = _timeval_sec_to_ns(ru.ru_utime) + _timeval_sec_to_ns(ru.ru_stime)
                if pid == worker.pid and not worker_reaped:
                    worker_reaped = True
                    worker_status = _st
                    worker_wait4_ns = e_ns
                else:
                    extra_wait4_ns += e_ns
                total_wait4_ns += e_ns
                reaped_count += 1

            populated = _is_cgroup_populated(worker.events_fd)
            if worker_reaped and not populated:
                break
            if time.perf_counter() >= deadline:
                break
            time.sleep(0.0001)

        return total_wait4_ns, worker_wait4_ns, extra_wait4_ns, reaped_count, worker_status

    def _cleanup_worker_fds_and_dir(self, worker: _ActiveWorker) -> int:
        try:
            worker.sock.close()
        except OSError:
            pass
        for fd in (worker.stat_fd, worker.kill_fd, worker.events_fd):
            try:
                os.close(fd)
            except OSError:
                pass
        rem = _count_cgroup_procs(worker.cg_dir)
        try:
            os.rmdir(worker.cg_dir)
        except OSError:
            pass
        worker.alive = False
        return rem

    def _spawn_worker(self, *, event_type: str, trigger_episode_id: Optional[str], reason: str) -> WorkerLifecycleEvent:
        if self._worker is not None and self._worker.alive:
            raise RuntimeError("Active worker already exists; retire before spawning a replacement")

        w0_wall = time.perf_counter_ns()
        w0_parent_cpu = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

        self._worker_seq += 1
        wid = f"w_{os.getpid()}_{self._worker_seq}_{uuid.uuid4().hex[:6]}"
        cg_dir = os.path.join(self.cgroup_root, wid)
        os.mkdir(cg_dir)
        worker_cpuset_enforced = False
        if self.cpuset_controller_delegated and self._pinned_cpu_id is not None:
            try:
                with open(os.path.join(cg_dir, "cpuset.cpus"), "w", encoding="ascii") as f:
                    f.write(f"{self._pinned_cpu_id}\n")
                with open(os.path.join(cg_dir, "cpuset.cpus.effective"), "r", encoding="ascii") as f:
                    eff = f.read().strip()
                worker_cpuset_enforced = (eff == str(self._pinned_cpu_id))
            except OSError:
                worker_cpuset_enforced = False
        self.enforced_single_cpu_isolation = worker_cpuset_enforced
        self._single_cpu_pinned = worker_cpuset_enforced
        procs_fd = os.open(os.path.join(cg_dir, "cgroup.procs"), os.O_WRONLY)
        stat_fd = os.open(os.path.join(cg_dir, "cpu.stat"), os.O_RDONLY)
        kill_fd = os.open(os.path.join(cg_dir, "cgroup.kill"), os.O_WRONLY)
        events_fd = os.open(os.path.join(cg_dir, "cgroup.events"), os.O_RDONLY)

        parent_sock, child_sock = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)

        pid = os.fork()
        if pid == 0:
            parent_sock.close()
            for fd in (stat_fd, kill_fd, events_fd):
                try:
                    os.close(fd)
                except OSError:
                    pass
            _worker_main(
                child_sock,
                procs_fd,
                self.rlimit_as_mb,
                self.rss_recycle_threshold_bytes,
                self.recycle_on_descendants,
            )
            os._exit(1)

        # Parent
        child_sock.close()
        os.close(procs_fd)

        parent_sock.settimeout(5.0)
        ready_frame = _recv_frame_blocking(parent_sock)
        if ready_frame is None or ready_frame[0] != _MSG_READY:
            try:
                os.write(kill_fd, b"1")
            except OSError:
                pass
            raise RuntimeBlockedError(f"Persistent worker {wid} failed READY handshake: {ready_frame!r}")
        ready = ready_frame[1]

        parent_sock.setblocking(False)
        poller = select.poll()
        poller.register(parent_sock.fileno(), select.POLLIN | select.POLLHUP | select.POLLERR)

        cg_after_ready = _read_cgroup_usage_ns(stat_fd)
        w1_parent_cpu = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        w1_wall = time.perf_counter_ns()

        spawn_parent_cpu_ns = max(0, w1_parent_cpu - w0_parent_cpu)
        pre_cg_ns = int(ready["pre_cg_cpu_ns"])
        total_spawn_cpu_ns = spawn_parent_cpu_ns + pre_cg_ns + cg_after_ready

        self._worker = _ActiveWorker(
            worker_id=wid,
            pid=pid,
            sock=parent_sock,
            poller=poller,
            cg_dir=cg_dir,
            stat_fd=stat_fd,
            kill_fd=kill_fd,
            events_fd=events_fd,
            pre_cg_cpu_ns=pre_cg_ns,
            cg_after_ready_ns=cg_after_ready,
            rlimit_as_bytes=ready["rlimit_as_bytes"],
            rlimit_as_applied=bool(ready["rlimit_as_applied"]),
            baseline_rss_bytes=int(ready["baseline_rss_bytes"]),
            episodes_run=0,
            ep_measured_sum_ns=0,
            last_cg_usage_ns=cg_after_ready,
            alive=True,
        )

        ev = WorkerLifecycleEvent(
            event_type=event_type,
            worker_instance_id=wid,
            trigger_episode_id=trigger_episode_id,
            reason=reason,
            parent_cpu_ns=spawn_parent_cpu_ns,
            worker_pre_cgroup_cpu_ns=pre_cg_ns,
            cgroup_cpu_ns=cg_after_ready,
            total_cpu_ns=total_spawn_cpu_ns,
            wall_ns=max(0, w1_wall - w0_wall),
        )
        self.lifecycle_events.append(ev)
        return ev

    def _retire_worker_clean(self, *, trigger_episode_id: Optional[str], reason: str) -> Optional[WorkerLifecycleEvent]:
        worker = self._worker
        if worker is None or not worker.alive:
            self._worker = None
            return None

        t0_w = time.perf_counter_ns()
        t0_p = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)

        try:
            worker.sock.setblocking(True)
            worker.sock.settimeout(1.0)
            _send_frame(worker.sock, _MSG_SHUTDOWN_REQ, {})
            _ = _recv_frame_blocking(worker.sock)
        except Exception:
            try:
                os.write(worker.kill_fd, b"1")
            except OSError:
                pass

        # Reap cleanly (wait briefly for graceful exit before escalating to atomic cgroup.kill)
        tot_w4, _w_w4, _ex_w4, reaped, _st = self._reap_worker_tree(worker, grace_kill_after_s=0.15)
        cg_final = _read_cgroup_usage_ns(worker.stat_fd)
        rem_procs = self._cleanup_worker_fds_and_dir(worker)
        self._worker = None

        t1_p = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        t1_w = time.perf_counter_ns()

        teardown_parent_ns = max(0, t1_p - t0_p)
        idle_and_teardown_cg_ns = max(0, cg_final - worker.cg_after_ready_ns - worker.ep_measured_sum_ns)
        cg_conserved = (
            worker.cg_after_ready_ns + worker.ep_measured_sum_ns + idle_and_teardown_cg_ns == cg_final
        )
        cg_plus_precg = worker.pre_cg_cpu_ns + cg_final
        diff_vs_wait4 = cg_plus_precg - tot_w4

        ev = WorkerLifecycleEvent(
            event_type="CLEAN_RETIRE",
            worker_instance_id=worker.worker_id,
            trigger_episode_id=trigger_episode_id,
            reason=reason,
            parent_cpu_ns=teardown_parent_ns,
            worker_pre_cgroup_cpu_ns=0,
            cgroup_cpu_ns=idle_and_teardown_cg_ns,
            total_cpu_ns=teardown_parent_ns + idle_and_teardown_cg_ns,
            wall_ns=max(0, t1_w - t0_w),
            reaped_pids=reaped,
            cgroup_procs_remaining=rem_procs,
            lifetime_cg_total_ns=cg_final,
            lifetime_ep_sum_ns=worker.ep_measured_sum_ns,
            lifetime_boot_cg_ns=worker.cg_after_ready_ns,
            lifetime_idle_teardown_cg_ns=idle_and_teardown_cg_ns,
            lifetime_cg_conserved=cg_conserved,
            lifetime_wait4_total_ns=tot_w4,
            lifetime_cg_plus_precg_vs_wait4_diff_ns=diff_vs_wait4,
        )
        self.lifecycle_events.append(ev)
        return ev

    def warm_start(self, *, reason: str = "EXPLICIT_WARM_START") -> WorkerLifecycleEvent:
        """Explicitly pre-spawn a clean worker (full spawn CPU is still recorded in lifecycle ledger)."""
        if self._worker is not None and self._worker.alive:
            return self.lifecycle_events[-1]
        return self._spawn_worker(event_type="COLD_SPAWN", trigger_episode_id=None, reason=reason)

    def run_probe(
        self,
        probe_name: str,
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str = "rt_p01_probe",
        probe_params: Optional[Dict[str, Any]] = None,
        expected_output: Optional[str] = None,
        is_unidentifiable: bool = False,
        seed: Optional[int] = None,
        enforce_output_cap: bool = False,
        force_fresh_worker: bool = False,
        force_recycle_after_episode: bool = False,
    ) -> RtP01EpisodeRecord:
        return self._execute_request(
            {"kind": "probe", "probe_name": probe_name, "probe_params": probe_params or {}},
            budget,
            episode_id=episode_id,
            category=category,
            expected_output=expected_output,
            is_unidentifiable=is_unidentifiable,
            seed=seed,
            enforce_output_cap=enforce_output_cap,
            force_fresh_worker=force_fresh_worker,
            force_recycle_after_episode=force_recycle_after_episode,
        )

    def run_callable(
        self,
        fn: Callable[[], Dict[str, Any]],
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str = "rt_p01_callable",
        expected_output: Optional[str] = None,
        is_unidentifiable: bool = False,
        seed: Optional[int] = None,
        enforce_output_cap: bool = False,
        force_fresh_worker: bool = False,
        force_recycle_after_episode: bool = False,
    ) -> RtP01EpisodeRecord:
        return self._execute_request(
            {"kind": "callable", "fn": fn},
            budget,
            episode_id=episode_id,
            category=category,
            expected_output=expected_output,
            is_unidentifiable=is_unidentifiable,
            seed=seed,
            enforce_output_cap=enforce_output_cap,
            force_fresh_worker=force_fresh_worker,
            force_recycle_after_episode=force_recycle_after_episode,
        )

    def _execute_request(
        self,
        req: Dict[str, Any],
        budget: EpisodeBudgetSpec,
        *,
        episode_id: str,
        category: str,
        expected_output: Optional[str],
        is_unidentifiable: bool,
        seed: Optional[int],
        enforce_output_cap: bool,
        force_fresh_worker: bool,
        force_recycle_after_episode: bool,
    ) -> RtP01EpisodeRecord:
        if self._closed:
            raise RuntimeError("PersistentCgroupWorkerRuntime is already closed")

        # 1. Ensure clean worker (if cold/recycled/forced fresh, spawn & transparently book spawn cost)
        attributed_spawn_cpu_ns = 0
        attributed_spawn_wall_ns = 0
        attributed_teardown_cpu_ns = 0
        attributed_teardown_wall_ns = 0

        if force_fresh_worker and self._worker is not None and self._worker.alive:
            ret_ev = self._retire_worker_clean(trigger_episode_id=episode_id, reason="FORCE_FRESH_PRE_RETIRE")
            if ret_ev is not None:
                attributed_teardown_cpu_ns += ret_ev.total_cpu_ns
                attributed_teardown_wall_ns += ret_ev.wall_ns

        if self._worker is None or not self._worker.alive:
            ev_type = "COLD_SPAWN" if self._worker_seq == 0 else "RESPAWN"
            sp_ev = self._spawn_worker(event_type=ev_type, trigger_episode_id=episode_id, reason="DEMAND_SPAWN")
            attributed_spawn_cpu_ns = sp_ev.total_cpu_ns
            attributed_spawn_wall_ns = sp_ev.wall_ns

        worker = self._worker
        assert worker is not None
        ep_index = worker.episodes_run
        is_cold_start = (ep_index == 0)
        worker_reused = (ep_index > 0)

        # 2. Outer per-episode measurement boundary
        wall0_ns = time.perf_counter_ns()
        parent_cpu0_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        cg_cpu0_ns = _read_cgroup_usage_ns(worker.stat_fd)

        trig_cpu_ns = _ms_to_ns(budget.trigger_threshold_cpu_ms) if budget.trigger_threshold_cpu_ms is not None else None
        trig_wall_ns = _ms_to_ns(budget.trigger_threshold_wall_ms) if budget.trigger_threshold_wall_ms is not None else None

        # Send request frame
        _send_frame(worker.sock, _MSG_EXEC_REQ, req)
        ipc_send_done_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
        ipc_send_cpu_ns = max(0, ipc_send_done_cpu_ns - parent_cpu0_ns)

        reader = _NonBlockingFrameReader(worker.sock)
        resp_payload: Optional[Dict[str, Any]] = None
        hard_killed = False
        signal_sent = False
        signal_sent_num: Optional[int] = None
        termination_reason = "NORMAL"
        trigger_wall_ts_ns: Optional[int] = None
        trig_obs_child: Optional[int] = None
        trig_obs_parent: Optional[int] = None
        trig_obs_comb: Optional[int] = None
        trig_obs_wall: Optional[int] = None
        last_obs_child_ns: Optional[int] = None
        ipc_roundtrip_wall_ns: Optional[int] = None

        # 3. Watchdog + nanosecond ppoll(2) event loop (R3-A D02/D03)
        prev_live_child_ns: Optional[int] = None
        poll_iters = 0
        req_wait_ns_sum = 0
        act_wait_ns_sum = 0
        wait_iface_used: Optional[str] = None
        sock_fd = worker.sock.fileno()
        while True:
            frame = reader.drain_available()
            if frame is not None:
                if frame[0] == _MSG_EXEC_RESP:
                    resp_payload = frame[1]
                    ipc_roundtrip_wall_ns = max(0, time.perf_counter_ns() - wall0_ns)
                    break
            if reader.eof:
                hard_killed = True
                termination_reason = "WORKER_EOF_CRASH"
                break

            now_wall_ns = time.perf_counter_ns()
            now_parent_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            now_cg_ns = _read_cgroup_usage_ns(worker.stat_fd)

            live_child_ns = max(0, now_cg_ns - cg_cpu0_ns)
            live_parent_ns = max(0, now_parent_cpu_ns - parent_cpu0_ns)
            live_comb_ns = live_child_ns + live_parent_ns
            live_wall_ns = max(0, now_wall_ns - wall0_ns)
            last_obs_child_ns = live_child_ns

            cpu_metric_ns = live_comb_ns if self.live_control_basis == "COMBINED_CPU_NS" else live_child_ns

            if trig_cpu_ns is not None and cpu_metric_ns >= trig_cpu_ns:
                hard_killed = True
                termination_reason = "WATCHDOG_CPU_LIMIT"
                trigger_wall_ts_ns = now_wall_ns
                trig_obs_child = live_child_ns
                trig_obs_parent = live_parent_ns
                trig_obs_comb = live_comb_ns
                trig_obs_wall = live_wall_ns
                break

            if trig_wall_ns is not None and live_wall_ns >= trig_wall_ns:
                hard_killed = True
                termination_reason = "WATCHDOG_WALL_LIMIT"
                trigger_wall_ts_ns = now_wall_ns
                trig_obs_child = live_child_ns
                trig_obs_parent = live_parent_ns
                trig_obs_comb = live_comb_ns
                trig_obs_wall = live_wall_ns
                break

            worker_idle = (prev_live_child_ns is not None and live_child_ns == prev_live_child_ns)
            prev_live_child_ns = live_child_ns
            timeout_s = _compute_poll_timeout_s(
                trig_cpu_ns=trig_cpu_ns,
                trig_wall_ns=trig_wall_ns,
                cpu_metric_ns=cpu_metric_ns,
                live_wall_ns=live_wall_ns,
                worker_idle_this_interval=worker_idle,
                # D03: NEVER trust advisory sched_setaffinity; require enforced kernel cpuset isolation!
                single_cpu_pinned=self.enforced_single_cpu_isolation,
                poll_sleep_fine_s=self.poll_sleep_fine_s,
                poll_sleep_coarse_s=self.poll_sleep_coarse_s,
                is_first_poll=(poll_iters == 0),
            )
            poll_iters += 1
            _, wait_iface_used, req_ns, act_ns = _wait_for_fd_readable(sock_fd, timeout_s)
            req_wait_ns_sum += req_ns
            act_wait_ns_sum += act_ns
        self.last_episode_poll_iterations = poll_iters
        self.last_episode_wait_interface = wait_iface_used
        self.last_episode_requested_wait_ns_sum = req_wait_ns_sum
        self.last_episode_actual_wait_ns_sum = act_wait_ns_sum

        # 4. Post-reply escaped-daemon security check (catches background setsid daemons on normal return!)
        escaped_daemon_detected = False
        if not hard_killed and resp_payload is not None:
            if _count_cgroup_procs(worker.cg_dir) > 1:
                escaped_daemon_detected = True
                hard_killed = True
                termination_reason = "ESCAPED_DESCENDANT_PROC"
                now_wall_ns = time.perf_counter_ns()
                now_parent_cpu_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
                now_cg_ns = _read_cgroup_usage_ns(worker.stat_fd)
                trigger_wall_ts_ns = now_wall_ns
                trig_obs_child = max(0, now_cg_ns - cg_cpu0_ns)
                trig_obs_parent = max(0, now_parent_cpu_ns - parent_cpu0_ns)
                trig_obs_comb = trig_obs_child + trig_obs_parent
                trig_obs_wall = max(0, now_wall_ns - wall0_ns)
                resp_payload = None

        # 5. Finalize episode CPU & cleanup (kill path vs clean/dirty return path)
        worker_recycled = False
        dirty_reasons: List[str] = []
        state_audit_passed: Optional[bool] = None
        child_self_clock_ns: Optional[int] = None
        worker_ch_ru_delta_ns: Optional[int] = None
        reaped_count = 0
        exit_code: Optional[int] = None
        term_sig: Optional[int] = None
        termination_latency_ns = 0
        cg_procs_rem = 0
        rss_before: Optional[int] = None
        rss_after: Optional[int] = None
        vm_hwm: Optional[int] = None
        peak_rss: Optional[int] = None
        exc_type: Optional[str] = None
        exc_msg: Optional[str] = None
        raw_out = "<ABSTAIN>"
        channel = f"ABSTAIN_{termination_reason}"
        internal_cpu_ms: Optional[float] = None
        internal_wall_ms: Optional[float] = None
        out_truncated_internal = False

        if hard_killed:
            # Atomic cgroup.kill terminates worker + all escaped setsid/double-fork descendants
            signal_sent = True
            signal_sent_num = int(signal.SIGKILL)
            try:
                os.write(worker.kill_fd, b"1")
            except OSError:
                pass
            tot_w4, _w_w4, extra_w4, reaped_count, w_st = self._reap_worker_tree(worker)
            reap_done_wall_ns = time.perf_counter_ns()
            if trigger_wall_ts_ns is not None:
                termination_latency_ns = max(0, reap_done_wall_ns - trigger_wall_ts_ns)
            if os.WIFSIGNALED(w_st):
                term_sig = int(os.WTERMSIG(w_st))
            elif os.WIFEXITED(w_st):
                exit_code = int(os.WEXITSTATUS(w_st))
            else:
                term_sig = int(signal.SIGKILL)

            cg_final_ns = _read_cgroup_usage_ns(worker.stat_fd)
            cg_delta_ns = max(0, cg_final_ns - cg_cpu0_ns)
            measured_cpu_ns = cg_delta_ns
            descendants_cpu_ns = min(measured_cpu_ns, extra_w4)
            direct_child_cpu_ns = measured_cpu_ns - descendants_cpu_ns

            worker.episodes_run += 1
            worker.ep_measured_sum_ns += measured_cpu_ns
            worker.last_cg_usage_ns = cg_final_ns

            cg_procs_rem = self._cleanup_worker_fds_and_dir(worker)
            self._worker = None
            worker_recycled = True
            if escaped_daemon_detected:
                dirty_reasons = ["ESCAPED_DESCENDANT_PROC"]
            else:
                dirty_reasons = [termination_reason]

            # Record lifetime conservation receipt for killed worker (0 double-count: kill teardown already in episode)
            idle_cg_prior = max(0, cg_final_ns - worker.cg_after_ready_ns - worker.ep_measured_sum_ns)
            cg_conserved = (worker.cg_after_ready_ns + worker.ep_measured_sum_ns + idle_cg_prior == cg_final_ns)
            self.lifecycle_events.append(
                WorkerLifecycleEvent(
                    event_type="KILL_RETIRE",
                    worker_instance_id=worker.worker_id,
                    trigger_episode_id=episode_id,
                    reason=termination_reason,
                    parent_cpu_ns=0,  # Already fully accounted inside this episode's parent_monitor_cpu_ns
                    worker_pre_cgroup_cpu_ns=0,
                    cgroup_cpu_ns=idle_cg_prior,  # Only prior inter-episode idle gap, zero double-count
                    total_cpu_ns=idle_cg_prior,
                    wall_ns=0,
                    reaped_pids=reaped_count,
                    cgroup_procs_remaining=cg_procs_rem,
                    lifetime_cg_total_ns=cg_final_ns,
                    lifetime_ep_sum_ns=worker.ep_measured_sum_ns,
                    lifetime_boot_cg_ns=worker.cg_after_ready_ns,
                    lifetime_idle_teardown_cg_ns=idle_cg_prior,
                    lifetime_cg_conserved=cg_conserved,
                    lifetime_wait4_total_ns=tot_w4,
                    lifetime_cg_plus_precg_vs_wait4_diff_ns=(worker.pre_cg_cpu_ns + cg_final_ns) - tot_w4,
                )
            )
            parent_cpu1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            wall1_ns = time.perf_counter_ns()
            cpu_source = "CGROUP_V2_CPU_STAT_DIFF_KILLED_SUBREAPER"
        else:
            assert resp_payload is not None
            cg_cpu1_ns = _read_cgroup_usage_ns(worker.stat_fd)
            cg_delta_ns = max(0, cg_cpu1_ns - cg_cpu0_ns)
            measured_cpu_ns = cg_delta_ns
            worker_ch_ru_delta_ns = int(resp_payload["worker_children_rusage_delta_ns"])
            descendants_cpu_ns = min(measured_cpu_ns, worker_ch_ru_delta_ns)
            direct_child_cpu_ns = measured_cpu_ns - descendants_cpu_ns
            child_self_clock_ns = int(resp_payload["worker_self_clock_delta_ns"])
            reaped_count = int(resp_payload["reaped_in_worker_count"])
            rss_before = int(resp_payload["rss_before_bytes"])
            rss_after = int(resp_payload["rss_after_bytes"])
            vm_hwm = int(resp_payload["vm_hwm_after_bytes"])
            peak_rss = max(rss_before, rss_after, vm_hwm)
            exc_type = resp_payload["exception_type"]
            exc_msg = resp_payload["exception_message"]
            termination_reason = str(resp_payload["termination_reason"])
            exit_code = 0
            dirty_reasons = list(resp_payload["dirty_reasons"])
            state_audit_passed = bool(resp_payload["state_audit_passed"])

            res_dict = resp_payload["res_dict"]
            if isinstance(res_dict, dict):
                raw_out = str(res_dict.get("output", "<ABSTAIN>"))
                channel = str(res_dict.get("channel", "NORMAL"))
                if res_dict.get("e2e_cpu_ms") is not None:
                    internal_cpu_ms = float(res_dict["e2e_cpu_ms"])
                if res_dict.get("e2e_wall_ms") is not None:
                    internal_wall_ms = float(res_dict["e2e_wall_ms"])
                out_truncated_internal = bool(res_dict.get("truncated", False))
            else:
                raw_out = "<ABSTAIN>"
                channel = f"ABSTAIN_{termination_reason}"

            worker.episodes_run += 1
            worker.ep_measured_sum_ns += measured_cpu_ns
            worker.last_cg_usage_ns = cg_cpu1_ns
            cg_procs_rem = 0  # Worker remains alive & quiescent (verified == 1 proc)

            parent_cpu1_ns = time.clock_gettime_ns(time.CLOCK_PROCESS_CPUTIME_ID)
            wall1_ns = time.perf_counter_ns()
            cpu_source = "CGROUP_V2_CPU_STAT_DIFF_PERSISTENT_WORKER"

            # Decide whether to recycle worker AFTER sealing this episode's execution clocks
            need_recycle = (
                bool(dirty_reasons)
                or force_recycle_after_episode
                or (self.max_episodes_per_worker is not None and worker.episodes_run >= self.max_episodes_per_worker)
            )
            if need_recycle:
                rec_reason = ",".join(dirty_reasons) if dirty_reasons else "POLICY_RECYCLE"
                ret_ev = self._retire_worker_clean(trigger_episode_id=episode_id, reason=rec_reason)
                worker_recycled = True
                if ret_ev is not None:
                    attributed_teardown_cpu_ns += ret_ev.total_cpu_ns
                    attributed_teardown_wall_ns += ret_ev.wall_ns
                    cg_procs_rem = ret_ev.cgroup_procs_remaining

        # 6. Output byte cap & dual-tier overruns
        if raw_out == "<ABSTAIN>":
            final_out = "<ABSTAIN>"
            raw_len = 0
            out_len = 0
            out_trunc = False
            out_over = False
        else:
            raw_len = len(raw_out.encode("utf-8"))
            if enforce_output_cap:
                final_out, out_trunc, out_len = enforce_output_byte_budget(raw_out, budget.max_output_bytes)
            else:
                final_out = raw_out
                out_len = raw_len
                out_trunc = out_truncated_internal
            out_over = out_len > budget.max_output_bytes

        parent_monitor_cpu_ns = max(0, parent_cpu1_ns - parent_cpu0_ns)
        combined_cpu_ns = measured_cpu_ns + parent_monitor_cpu_ns
        measured_wall_ns = max(0, wall1_ns - wall0_ns)
        ep_total_lc_ns = combined_cpu_ns + attributed_spawn_cpu_ns + attributed_teardown_cpu_ns

        over = _compute_overrun_fields(budget, measured_cpu_ns, combined_cpu_ns, measured_wall_ns)
        domain, outcome = _classify_domain_and_outcome(
            is_unidentifiable=is_unidentifiable,
            expected_output=expected_output,
            output=final_out,
            exception_type=exc_type,
            hard_killed=hard_killed,
            termination_reason=termination_reason,
        )

        rec = RtP01EpisodeRecord(
            episode_id=episode_id,
            category=category,
            seed=seed,
            execution_mode="PERSISTENT_CGROUP_WORKER",
            task_domain=domain,
            is_unidentifiable=is_unidentifiable,
            outcome_class=outcome,
            output=final_out,
            channel=channel,
            budget_cpu_ms=budget.max_cpu_ms,
            budget_wall_ms=budget.max_wall_ms,
            budget_output_bytes=budget.max_output_bytes,
            cpu_tolerance_ms=budget.cpu_tolerance_ms,
            wall_tolerance_ms=budget.wall_tolerance_ms,
            trigger_threshold_cpu_ms=budget.trigger_threshold_cpu_ms,
            trigger_threshold_wall_ms=budget.trigger_threshold_wall_ms,
            measured_cpu_ns=measured_cpu_ns,
            measured_cpu_ms=_ns_to_ms(measured_cpu_ns),
            child_utime_ns=None,  # cgroup cpu.stat differential does not split user/sys per-episode -> None (no zero-fill)
            child_stime_ns=None,
            direct_child_cpu_ns=direct_child_cpu_ns,
            descendants_cpu_ns=descendants_cpu_ns,
            reaped_process_count=reaped_count,
            child_pre_task_cpu_ns=None,
            child_self_clock_cpu_ns=child_self_clock_ns,
            parent_monitor_cpu_ns=parent_monitor_cpu_ns,
            parent_monitor_cpu_ms=_ns_to_ms(parent_monitor_cpu_ns),
            combined_cpu_ns=combined_cpu_ns,
            combined_cpu_ms=_ns_to_ms(combined_cpu_ns),
            cpu_measurement_source=cpu_source,
            cpu_is_estimated=False,
            measured_wall_ns=measured_wall_ns,
            measured_wall_ms=_ns_to_ms(measured_wall_ns),
            signal_sent=signal_sent,
            signal_sent_num=signal_sent_num,
            termination_latency_ns=termination_latency_ns,
            termination_latency_ms=_ns_to_ms(termination_latency_ns),
            last_observed_watchdog_cpu_ns=last_obs_child_ns,
            peak_rss_bytes=peak_rss,
            vm_rss_before_bytes=rss_before,
            vm_rss_after_bytes=rss_after,
            vm_hwm_after_bytes=vm_hwm,
            rlimit_as_bytes=worker.rlimit_as_bytes,
            rlimit_as_applied=worker.rlimit_as_applied,
            output_bytes_len=out_len,
            raw_output_bytes_len=raw_len,
            output_truncated=out_trunc,
            output_byte_overrun=out_over,
            exit_code=exit_code,
            termination_signal=term_sig,
            termination_reason=termination_reason,
            exception_type=exc_type,
            exception_message=exc_msg,
            hard_killed=hard_killed,
            strict_cpu_overrun=over["strict_cpu_overrun"],
            tolerance_cpu_overrun=over["tolerance_cpu_overrun"],
            cpu_overrun_ns=over["cpu_overrun_ns"],
            cpu_overrun_ms=over["cpu_overrun_ms"],
            combined_strict_cpu_overrun=over["combined_strict_cpu_overrun"],
            combined_tolerance_cpu_overrun=over["combined_tolerance_cpu_overrun"],
            strict_wall_overrun=over["strict_wall_overrun"],
            tolerance_wall_overrun=over["tolerance_wall_overrun"],
            wall_overrun_ns=over["wall_overrun_ns"],
            wall_overrun_ms=over["wall_overrun_ms"],
            internal_reported_cpu_ms=internal_cpu_ms,
            internal_reported_wall_ms=internal_wall_ms,
            combined_cpu_overrun_ns=over["combined_cpu_overrun_ns"],
            combined_cpu_overrun_ms=over["combined_cpu_overrun_ms"],
            live_control_basis=self.live_control_basis,
            cgroup_v2_used=True,
            cgroup_cpu_stat_usage_ns=worker.last_cg_usage_ns,
            child_pre_cgroup_cpu_ns=worker.pre_cg_cpu_ns if is_cold_start else None,
            cgroup_procs_remaining_after_cleanup=cg_procs_rem,
            trigger_observed_child_cpu_ns=trig_obs_child,
            trigger_observed_parent_cpu_ns=trig_obs_parent,
            trigger_observed_combined_cpu_ns=trig_obs_comb,
            trigger_observed_wall_ns=trig_obs_wall,
            worker_instance_id=worker.worker_id,
            worker_episode_index=ep_index,
            is_cold_start=is_cold_start,
            worker_reused=worker_reused,
            cgroup_cpu_stat_delta_ns=cg_delta_ns,
            worker_children_rusage_delta_ns=worker_ch_ru_delta_ns,
            ipc_send_cpu_ns=ipc_send_cpu_ns,
            ipc_roundtrip_wall_ns=ipc_roundtrip_wall_ns,
            state_audit_passed=state_audit_passed,
            state_audit_dirty_reasons=dirty_reasons,
            worker_recycled_after_episode=worker_recycled,
            attributed_spawn_cpu_ns=attributed_spawn_cpu_ns,
            attributed_spawn_wall_ns=attributed_spawn_wall_ns,
            attributed_teardown_cpu_ns=attributed_teardown_cpu_ns,
            attributed_teardown_wall_ns=attributed_teardown_wall_ns,
            episode_total_with_lifecycle_cpu_ns=ep_total_lc_ns,
            episode_total_with_lifecycle_cpu_ms=_ns_to_ms(ep_total_lc_ns),
            energy_uj=None,
        )
        validate_record_conservation(rec)
        return rec

    def close(self) -> Optional[WorkerLifecycleEvent]:
        if self._closed:
            return None
        ev = self._retire_worker_clean(trigger_episode_id=None, reason="RUNTIME_CLOSE")
        self._closed = True
        if self._prev_affinity is not None:
            try:
                os.sched_setaffinity(0, self._prev_affinity)
            except OSError:
                pass
        if self._prev_subreaper is not None:
            _set_child_subreaper_state(self._prev_subreaper)
        return ev

    def lifecycle_summary(self) -> Dict[str, Any]:
        spawn_events = [e for e in self.lifecycle_events if e.event_type in _VALID_SPAWN_EVENT_TYPES]
        retire_events = [e for e in self.lifecycle_events if e.event_type in _VALID_RETIRE_EVENT_TYPES]
        kill_events = [e for e in self.lifecycle_events if e.event_type == "KILL_RETIRE"]
        tot_spawn_cpu = sum(e.total_cpu_ns for e in spawn_events)
        tot_spawn_wall = sum(e.wall_ns for e in spawn_events)
        tot_teardown_cpu = sum(e.total_cpu_ns for e in retire_events)
        tot_teardown_wall = sum(e.wall_ns for e in retire_events)
        tot_lifecycle_cpu = self.runtime_init_cpu_ns + tot_spawn_cpu + tot_teardown_cpu
        unretired_workers = max(0, len(spawn_events) - len(retire_events))
        completeness = "COMPLETE" if unretired_workers == 0 else "PARTIAL"
        all_conserved = (unretired_workers == 0) and all(e.lifetime_cg_conserved is True for e in retire_events)
        max_abs_w4_diff = max(
            (abs(e.lifetime_cg_plus_precg_vs_wait4_diff_ns) for e in retire_events if e.lifetime_cg_plus_precg_vs_wait4_diff_ns is not None),
            default=None,
        )
        return {
            "delegation_method": self.delegation_method,
            "cgroup_root": self.cgroup_root,
            "lifecycle_completeness_status": completeness,
            "unretired_workers_count": unretired_workers,
            "runtime_init_cpu_ns": self.runtime_init_cpu_ns,
            "runtime_init_cpu_ms": _ns_to_ms(self.runtime_init_cpu_ns),
            "runtime_init_wall_ns": self.runtime_init_wall_ns,
            "runtime_init_wall_ms": _ns_to_ms(self.runtime_init_wall_ns),
            "runtime_init_rusage_children_delta_ns": self.runtime_init_rusage_children_delta_ns,
            "worker_spawns_count": len(spawn_events),
            "worker_retires_count": len(retire_events),
            "worker_kills_count": len(kill_events),
            "total_worker_spawn_cpu_ns": tot_spawn_cpu,
            "total_worker_spawn_cpu_ms": _ns_to_ms(tot_spawn_cpu),
            "total_worker_spawn_wall_ns": tot_spawn_wall,
            "total_worker_teardown_cpu_ns": tot_teardown_cpu,
            "total_worker_teardown_cpu_ms": _ns_to_ms(tot_teardown_cpu),
            "total_worker_teardown_wall_ns": tot_teardown_wall,
            "total_worker_lifecycle_cpu_ns": tot_lifecycle_cpu,
            "total_worker_lifecycle_cpu_ms": _ns_to_ms(tot_lifecycle_cpu),
            "worker_lifetime_conservation_all_ok": all_conserved,
            "max_abs_lifetime_cg_vs_wait4_diff_ns": max_abs_w4_diff,
            "events": [asdict(e) for e in self.lifecycle_events],
        }


# ============================================================================
# Full-Population Conserved Runtime Ledger (Cold + Warm + Lifecycle + Learn)
# ============================================================================

LIFECYCLE_COMPLETENESS_STATES: Tuple[str, ...] = ("COMPLETE", "PARTIAL", "UNAVAILABLE")

_VALID_SPAWN_EVENT_TYPES: Tuple[str, ...] = ("COLD_SPAWN", "RESPAWN", "DIRTY_RESPAWN", "KILL_RESPAWN")
_VALID_RETIRE_EVENT_TYPES: Tuple[str, ...] = ("CLEAN_RETIRE", "KILL_RETIRE")
_VALID_LIFECYCLE_EVENT_TYPES: Tuple[str, ...] = _VALID_SPAWN_EVENT_TYPES + _VALID_RETIRE_EVENT_TYPES
_REQUIRED_LIFECYCLE_NS_FIELDS: Tuple[str, ...] = (
    "runtime_init_cpu_ns",
    "total_worker_spawn_cpu_ns",
    "total_worker_teardown_cpu_ns",
    "total_worker_lifecycle_cpu_ns",
)


def _validate_learn_calib_cpu_ms(val: Any) -> float:
    """Strictly validate learn_calib_cpu_ms: reject bool, non-numeric, NaN, Inf, and negative values."""
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(
            f"learn_calib_cpu_ms must be finite non-negative int/float (not bool), got {val!r} ({type(val).__name__})"
        )
    fval = float(val)
    if not math.isfinite(fval) or fval < 0.0:
        raise ValueError(f"learn_calib_cpu_ms must be finite >= 0.0, got {val!r}")
    return fval


def _require_exact_nonneg_int(mapping: Dict[str, Any], key: str, *, ctx: str) -> int:
    if key not in mapping:
        raise ValueError(f"{ctx}: missing required field '{key}'")
    val = mapping[key]
    if not _is_exact_nonneg_int(val):
        raise ValueError(
            f"{ctx}: field '{key}' must be exact non-negative int (not bool/float/str), "
            f"got {val!r} ({type(val).__name__})"
        )
    return val


def validate_runtime_lifecycle(
    runtime_lifecycle: Optional[Dict[str, Any]],
    *,
    records: Optional[Sequence[RtP01EpisodeRecord]] = None,
) -> Optional[Dict[str, Any]]:
    """Fail-closed validation of RT-P01 runtime_lifecycle summary, per-worker FSM, and bidirectional conservation.

    G4-R2 (R2a) invariants:
    1. Completeness states (F03 / F06 / SUPP-03):
       - `runtime_lifecycle is None` -> returns None (`UNAVAILABLE`; never zero-filled).
       - Valid dict with unretired workers (`spawns > retires` or active workers in `events`) -> `PARTIAL`:
         legitimate partial statistics are allowed, but `worker_lifetime_conserved` is forced False
         (never vacuously conserved) and full-lifecycle amortization is disallowed (`None`).
       - Valid dict with all spawned workers retired (`spawns == retires`) and conserved -> `COMPLETE`.
    2. Per-worker lifecycle finite state machine (F04 / SUPP-01):
       - Strict legal transitions per `worker_instance_id`: `UNBORN -> ACTIVE` (spawn) -> `RETIRED` (retire).
       - Rejects orphan retires (`UNBORN -> RETIRED`), out-of-order events (`RETIRED -> spawn`),
         duplicate spawns/retires, and summary count violations (`retires > spawns`, `kills > retires`).
    3. Bidirectional cost conservation on identical metering basis (F05 / SUPP-02):
       - Metering basis alignment:
         * `record.measured_cpu_ns` = per-episode cgroup v2 `cpu.stat` (`usage_usec * 1000`) differential
           for worker + descendants during that episode (excludes `parent_monitor_cpu_ns`,
           `lifetime_boot_cg_ns`, and `lifetime_idle_teardown_cg_ns`).
         * `retire_event.lifetime_ep_sum_ns` = accumulated sum of `measured_cpu_ns` across all episodes
           executed by that retired `worker_instance_id` inside its cgroup v2 leaf.
       - For every retired worker carrying `lifetime_ep_sum_ns`, verifies exact bidirectional equality:
           `sum(r.measured_cpu_ns for r on wid) == lifetime_ep_sum_ns(wid)`
         rejecting both over-accounting (`>`) and under-accounting / omitted episodes (`<`).
    4. Record-to-lifecycle consistency (F02):
       - When `events` is present, every record with `worker_instance_id` must belong to a spawned worker,
         and cold-start `attributed_spawn_cpu_ns` cannot exceed that worker's spawn event total.
    """
    if runtime_lifecycle is None:
        return None
    if not isinstance(runtime_lifecycle, dict):
        raise ValueError(
            f"runtime_lifecycle must be a dict or None, got {type(runtime_lifecycle).__name__}"
        )

    rt_init_ns = _require_exact_nonneg_int(runtime_lifecycle, "runtime_init_cpu_ns", ctx="runtime_lifecycle")
    spawn_ns = _require_exact_nonneg_int(runtime_lifecycle, "total_worker_spawn_cpu_ns", ctx="runtime_lifecycle")
    teardown_ns = _require_exact_nonneg_int(runtime_lifecycle, "total_worker_teardown_cpu_ns", ctx="runtime_lifecycle")
    lc_cpu_ns = _require_exact_nonneg_int(runtime_lifecycle, "total_worker_lifecycle_cpu_ns", ctx="runtime_lifecycle")

    expected_lc_ns = rt_init_ns + spawn_ns + teardown_ns
    if lc_cpu_ns != expected_lc_ns:
        raise ValueError(
            f"runtime_lifecycle conservation violated: total_worker_lifecycle_cpu_ns={lc_cpu_ns} != "
            f"runtime_init({rt_init_ns}) + spawn({spawn_ns}) + teardown({teardown_ns}) = {expected_lc_ns}"
        )

    # Validate optional strict-int summary fields when present (no implicit coercion)
    for opt_int_key in (
        "runtime_init_wall_ns",
        "runtime_init_rusage_children_delta_ns",
        "worker_spawns_count",
        "worker_retires_count",
        "worker_kills_count",
        "unretired_workers_count",
        "total_worker_spawn_wall_ns",
        "total_worker_teardown_wall_ns",
    ):
        if opt_int_key in runtime_lifecycle:
            _require_exact_nonneg_int(runtime_lifecycle, opt_int_key, ctx="runtime_lifecycle")

    declared_all_ok: Optional[bool] = None
    if "worker_lifetime_conservation_all_ok" in runtime_lifecycle:
        ok_flag = runtime_lifecycle["worker_lifetime_conservation_all_ok"]
        if type(ok_flag) is not bool:
            raise ValueError(
                f"runtime_lifecycle: 'worker_lifetime_conservation_all_ok' must be bool, got {ok_flag!r} ({type(ok_flag).__name__})"
            )
        declared_all_ok = ok_flag

    declared_completeness: Optional[str] = None
    if "lifecycle_completeness_status" in runtime_lifecycle:
        cs = runtime_lifecycle["lifecycle_completeness_status"]
        if not isinstance(cs, str) or cs not in ("COMPLETE", "PARTIAL"):
            raise ValueError(
                f"runtime_lifecycle: 'lifecycle_completeness_status' must be 'COMPLETE' or 'PARTIAL', got {cs!r}"
            )
        declared_completeness = cs

    # Validate summary count ordering even when events list is absent (F04 summary guard)
    has_spawns_cnt = "worker_spawns_count" in runtime_lifecycle
    has_retires_cnt = "worker_retires_count" in runtime_lifecycle
    has_kills_cnt = "worker_kills_count" in runtime_lifecycle
    if has_retires_cnt and runtime_lifecycle["worker_retires_count"] > 0 and not has_spawns_cnt:
        raise ValueError(
            "runtime_lifecycle: worker_retires_count > 0 without worker_spawns_count (orphan retire risk)"
        )
    if has_spawns_cnt and has_retires_cnt:
        if runtime_lifecycle["worker_retires_count"] > runtime_lifecycle["worker_spawns_count"]:
            raise ValueError(
                f"runtime_lifecycle: orphan retire count detected "
                f"(worker_retires_count={runtime_lifecycle['worker_retires_count']} > "
                f"worker_spawns_count={runtime_lifecycle['worker_spawns_count']})"
            )
    if has_kills_cnt and runtime_lifecycle["worker_kills_count"] > 0 and not has_retires_cnt:
        raise ValueError(
            "runtime_lifecycle: worker_kills_count > 0 without worker_retires_count"
        )
    if has_kills_cnt and has_retires_cnt:
        if runtime_lifecycle["worker_kills_count"] > runtime_lifecycle["worker_retires_count"]:
            raise ValueError(
                f"runtime_lifecycle: worker_kills_count={runtime_lifecycle['worker_kills_count']} > "
                f"worker_retires_count={runtime_lifecycle['worker_retires_count']}"
            )

    retired_ep_sum_by_worker: Dict[str, int] = {}
    spawn_total_by_worker: Dict[str, int] = {}
    worker_states: Dict[str, str] = {}
    has_events = "events" in runtime_lifecycle
    ev_spawn_cnt = 0
    ev_retire_cnt = 0

    if has_events:
        events = runtime_lifecycle["events"]
        if not isinstance(events, list):
            raise ValueError(f"runtime_lifecycle: 'events' must be a list, got {type(events).__name__}")

        ev_spawn_sum = 0
        ev_retire_sum = 0
        ev_kill_cnt = 0

        for idx, ev in enumerate(events):
            ctx = f"runtime_lifecycle.events[{idx}]"
            if not isinstance(ev, dict):
                raise ValueError(f"{ctx}: event must be a dict, got {type(ev).__name__}")
            ev_type = ev.get("event_type")
            if not isinstance(ev_type, str) or ev_type not in _VALID_LIFECYCLE_EVENT_TYPES:
                raise ValueError(f"{ctx}: invalid event_type {ev_type!r}")
            wid = ev.get("worker_instance_id")
            if not isinstance(wid, str) or not wid:
                raise ValueError(f"{ctx}: worker_instance_id must be a non-empty str, got {wid!r}")

            p_ns = _require_exact_nonneg_int(ev, "parent_cpu_ns", ctx=ctx)
            pre_ns = _require_exact_nonneg_int(ev, "worker_pre_cgroup_cpu_ns", ctx=ctx)
            cg_ns = _require_exact_nonneg_int(ev, "cgroup_cpu_ns", ctx=ctx)
            tot_ns = _require_exact_nonneg_int(ev, "total_cpu_ns", ctx=ctx)
            _require_exact_nonneg_int(ev, "wall_ns", ctx=ctx)

            if tot_ns != p_ns + pre_ns + cg_ns:
                raise ValueError(
                    f"{ctx}: event total_cpu_ns={tot_ns} != parent({p_ns}) + pre_cg({pre_ns}) + cgroup({cg_ns})"
                )

            cur_state = worker_states.get(wid, "UNBORN")
            if ev_type in _VALID_SPAWN_EVENT_TYPES:
                if cur_state == "ACTIVE":
                    raise ValueError(f"{ctx}: duplicate spawn event for active worker_instance_id={wid!r}")
                if cur_state == "RETIRED":
                    raise ValueError(
                        f"{ctx}: illegal state transition RETIRED -> ACTIVE (spawn after retire) "
                        f"for worker_instance_id={wid!r}"
                    )
                worker_states[wid] = "ACTIVE"
                spawn_total_by_worker[wid] = tot_ns
                ev_spawn_sum += tot_ns
                ev_spawn_cnt += 1
            else:
                if cur_state == "UNBORN":
                    raise ValueError(
                        f"{ctx}: orphan retire event ({ev_type}) without preceding spawn "
                        f"for worker_instance_id={wid!r}"
                    )
                if cur_state == "RETIRED":
                    raise ValueError(f"{ctx}: duplicate retire event for already-retired worker_instance_id={wid!r}")
                worker_states[wid] = "RETIRED"
                if ev_type == "KILL_RETIRE":
                    # Kill parent teardown is already inside the killed episode's parent_monitor_cpu_ns;
                    # non-zero parent_cpu_ns or worker_pre_cgroup_cpu_ns here would double-count!
                    if p_ns != 0 or pre_ns != 0:
                        raise ValueError(
                            f"{ctx}: KILL_RETIRE double-counting risk (parent_cpu_ns={p_ns}, "
                            f"worker_pre_cgroup_cpu_ns={pre_ns} must both be 0)"
                        )
                    ev_kill_cnt += 1
                if "lifetime_cg_conserved" in ev and ev["lifetime_cg_conserved"] is not None:
                    if ev["lifetime_cg_conserved"] is not True:
                        raise ValueError(f"{ctx}: lifetime_cg_conserved must be True, got {ev['lifetime_cg_conserved']!r}")
                lt_keys = (
                    "lifetime_boot_cg_ns",
                    "lifetime_ep_sum_ns",
                    "lifetime_idle_teardown_cg_ns",
                    "lifetime_cg_total_ns",
                )
                if any(k in ev and ev[k] is not None for k in lt_keys):
                    lt_boot = _require_exact_nonneg_int(ev, "lifetime_boot_cg_ns", ctx=ctx)
                    lt_ep = _require_exact_nonneg_int(ev, "lifetime_ep_sum_ns", ctx=ctx)
                    lt_idle = _require_exact_nonneg_int(ev, "lifetime_idle_teardown_cg_ns", ctx=ctx)
                    lt_tot = _require_exact_nonneg_int(ev, "lifetime_cg_total_ns", ctx=ctx)
                    if lt_boot + lt_ep + lt_idle != lt_tot:
                        raise ValueError(
                            f"{ctx}: worker lifetime cgroup conservation violated: "
                            f"{lt_boot} + {lt_ep} + {lt_idle} != {lt_tot}"
                        )
                    retired_ep_sum_by_worker[wid] = lt_ep
                ev_retire_sum += tot_ns
                ev_retire_cnt += 1

        if ev_spawn_sum != spawn_ns:
            raise ValueError(
                f"runtime_lifecycle events mismatch: sum(spawn events)={ev_spawn_sum} != total_worker_spawn_cpu_ns={spawn_ns}"
            )
        if ev_retire_sum != teardown_ns:
            raise ValueError(
                f"runtime_lifecycle events mismatch: sum(retire events)={ev_retire_sum} != total_worker_teardown_cpu_ns={teardown_ns}"
            )
        if has_spawns_cnt and runtime_lifecycle["worker_spawns_count"] != ev_spawn_cnt:
            raise ValueError(
                f"runtime_lifecycle events mismatch: worker_spawns_count={runtime_lifecycle['worker_spawns_count']} != {ev_spawn_cnt}"
            )
        if has_retires_cnt and runtime_lifecycle["worker_retires_count"] != ev_retire_cnt:
            raise ValueError(
                f"runtime_lifecycle events mismatch: worker_retires_count={runtime_lifecycle['worker_retires_count']} != {ev_retire_cnt}"
            )
        if has_kills_cnt and runtime_lifecycle["worker_kills_count"] != ev_kill_cnt:
            raise ValueError(
                f"runtime_lifecycle events mismatch: worker_kills_count={runtime_lifecycle['worker_kills_count']} != {ev_kill_cnt}"
            )

    # Determine unretired worker count & lifecycle completeness status (F03 / F06 / R3-A D01)
    # D01 closure: NEVER stamp COMPLETE / full_lifecycle_amortization_valid=True when `events`
    # and/or spawn/retire counts are absent (e.g., minimal 4-key dict omitting events & counts).
    insufficient_metadata = False
    unretired_workers: Optional[int]
    if has_events:
        unretired_workers = sum(1 for st in worker_states.values() if st == "ACTIVE")
    elif has_spawns_cnt and has_retires_cnt:
        unretired_workers = runtime_lifecycle["worker_spawns_count"] - runtime_lifecycle["worker_retires_count"]
        # Without `events`, only explicit zero-worker lifecycle (spawns=0, retires=0, spawn_ns=0, teardown_ns=0)
        # can be certified COMPLETE; non-zero workers without events cannot verify F04 FSM / F05 conservation.
        if not (
            runtime_lifecycle["worker_spawns_count"] == 0
            and runtime_lifecycle["worker_retires_count"] == 0
            and spawn_ns == 0
            and teardown_ns == 0
        ):
            insufficient_metadata = True
    elif has_spawns_cnt:
        unretired_workers = runtime_lifecycle["worker_spawns_count"]
        insufficient_metadata = True
    else:
        unretired_workers = None
        insufficient_metadata = True

    if "unretired_workers_count" in runtime_lifecycle:
        if unretired_workers is None or runtime_lifecycle["unretired_workers_count"] != unretired_workers:
            raise ValueError(
                f"runtime_lifecycle: unretired_workers_count={runtime_lifecycle['unretired_workers_count']} != "
                f"derived unretired_workers={unretired_workers}"
            )

    if unretired_workers is not None and unretired_workers > 0:
        if declared_completeness == "COMPLETE":
            raise ValueError(
                f"runtime_lifecycle: declared lifecycle_completeness_status='COMPLETE' "
                f"conflicts with {unretired_workers} unretired worker(s)"
            )
        completeness_status = "PARTIAL"
        worker_lifetime_conserved = False  # Never vacuously True while unretired workers exist (F03)
    elif insufficient_metadata:
        if declared_completeness == "COMPLETE":
            raise ValueError(
                "runtime_lifecycle: cannot declare lifecycle_completeness_status='COMPLETE' "
                "when lifecycle events / worker spawn-retire counts are missing (D01)"
            )
        completeness_status = "PARTIAL"
        worker_lifetime_conserved = False
    else:
        completeness_status = "PARTIAL" if declared_completeness == "PARTIAL" else "COMPLETE"
        if completeness_status == "COMPLETE":
            if declared_all_ok is False:
                raise ValueError(
                    "runtime_lifecycle: worker_lifetime_conservation_all_ok is False (unconserved worker lifetime)"
                )
            worker_lifetime_conserved = True
        else:
            worker_lifetime_conserved = False

    # Cross-check against episode records (F02, F04, F05 bidirectional conservation)
    if records is not None:
        rec_attr_spawn = sum(r.attributed_spawn_cpu_ns for r in records)
        rec_attr_teardown = sum(r.attributed_teardown_cpu_ns for r in records)
        if rec_attr_spawn > spawn_ns:
            raise ValueError(
                f"Cross-ledger inconsistency: sum(record.attributed_spawn_cpu_ns)={rec_attr_spawn} > "
                f"runtime_lifecycle.total_worker_spawn_cpu_ns={spawn_ns}"
            )
        if rec_attr_teardown > teardown_ns:
            raise ValueError(
                f"Cross-ledger inconsistency: sum(record.attributed_teardown_cpu_ns)={rec_attr_teardown} > "
                f"runtime_lifecycle.total_worker_teardown_cpu_ns={teardown_ns}"
            )
        if has_events:
            for r in records:
                if r.worker_instance_id is not None and r.worker_instance_id not in worker_states:
                    raise ValueError(
                        f"Cross-ledger inconsistency: record {r.episode_id!r} references unknown/unspawned "
                        f"worker_instance_id={r.worker_instance_id!r}"
                    )
                if (
                    r.is_cold_start
                    and r.worker_instance_id is not None
                    and r.worker_instance_id in spawn_total_by_worker
                    and r.attributed_spawn_cpu_ns > spawn_total_by_worker[r.worker_instance_id]
                ):
                    raise ValueError(
                        f"Cross-ledger inconsistency: record {r.episode_id!r} attributed_spawn_cpu_ns="
                        f"{r.attributed_spawn_cpu_ns} exceeds spawn event total "
                        f"{spawn_total_by_worker[r.worker_instance_id]} for worker {r.worker_instance_id!r}"
                    )
        if retired_ep_sum_by_worker:
            # Bidirectional conservation on identical metering basis (F05 / SUPP-02):
            # sum(r.measured_cpu_ns for r on wid) == retire_event.lifetime_ep_sum_ns
            rec_meas_by_worker: Dict[str, int] = {}
            for r in records:
                if r.worker_instance_id is not None:
                    rec_meas_by_worker[r.worker_instance_id] = (
                        rec_meas_by_worker.get(r.worker_instance_id, 0) + r.measured_cpu_ns
                    )
            for wid, expected_ep_sum in retired_ep_sum_by_worker.items():
                rec_sum = rec_meas_by_worker.get(wid, 0)
                if rec_sum > expected_ep_sum:
                    raise ValueError(
                        f"Cross-ledger over-accounting / duplicate risk for retired worker {wid!r}: "
                        f"sum(records.measured_cpu_ns)={rec_sum} > lifetime_ep_sum_ns={expected_ep_sum}"
                    )
                if rec_sum < expected_ep_sum:
                    raise ValueError(
                        f"Cross-ledger under-accounting / omitted episodes for retired worker {wid!r}: "
                        f"sum(records.measured_cpu_ns)={rec_sum} < lifetime_ep_sum_ns={expected_ep_sum}"
                    )

    return {
        "runtime_init_cpu_ns": rt_init_ns,
        "total_worker_spawn_cpu_ns": spawn_ns,
        "total_worker_teardown_cpu_ns": teardown_ns,
        "total_worker_lifecycle_cpu_ns": lc_cpu_ns,
        "lifecycle_completeness_status": completeness_status,
        "unretired_workers_count": unretired_workers,
        "worker_lifetime_conserved": worker_lifetime_conserved,
        "insufficient_lifecycle_metadata": insufficient_metadata,
    }


def aggregate_rt_p01_records(
    records: Sequence[RtP01EpisodeRecord],
    *,
    runtime_lifecycle: Optional[Dict[str, Any]] = None,
    learn_calib_cpu_ms: float = 0.0,
) -> Dict[str, Any]:
    learn_calib_cpu_ms = _validate_learn_calib_cpu_ms(learn_calib_cpu_ms)
    seen_worker_ep_keys: Set[Tuple[str, int]] = set()
    seen_episode_ids: Set[str] = set()
    for r in records:
        validate_record_conservation(r)
        if r.episode_id in seen_episode_ids:
            raise ValueError(
                f"Duplicate episode_id detected in records: {r.episode_id!r} (double-counting risk)"
            )
        seen_episode_ids.add(r.episode_id)
        if r.worker_instance_id is not None and r.worker_episode_index is not None:
            key = (r.worker_instance_id, r.worker_episode_index)
            if key in seen_worker_ep_keys:
                raise ValueError(
                    f"Duplicate episode detected in records for (worker_instance_id={key[0]!r}, "
                    f"worker_episode_index={key[1]}): double-counting risk"
                )
            seen_worker_ep_keys.add(key)
    lc_validated = validate_runtime_lifecycle(runtime_lifecycle, records=records)

    n = len(records)
    tot_cpu_ns = sum(r.measured_cpu_ns for r in records)
    tot_pmon_ns = sum(r.parent_monitor_cpu_ns for r in records)
    tot_comb_ns = sum(r.combined_cpu_ns for r in records)
    tot_wall_ns = sum(r.measured_wall_ns for r in records)
    tot_out_bytes = sum(r.output_bytes_len for r in records)

    learn_ns = _ms_to_ns(learn_calib_cpu_ms) if learn_calib_cpu_ms > 0.0 else 0
    tot_amort_ep_only_ns = tot_comb_ns + learn_ns
    tot_amort_child_only_ns = tot_cpu_ns + learn_ns

    if lc_validated is not None:
        completeness_status: str = lc_validated["lifecycle_completeness_status"]
        unretired_workers_count: Optional[int] = lc_validated["unretired_workers_count"]
        worker_lc_conserved: Optional[bool] = lc_validated["worker_lifetime_conserved"]
        rt_init_ns: Optional[int] = lc_validated["runtime_init_cpu_ns"]
        spawn_ns: Optional[int] = lc_validated["total_worker_spawn_cpu_ns"]
        teardown_ns: Optional[int] = lc_validated["total_worker_teardown_cpu_ns"]
        lc_cpu_ns: Optional[int] = lc_validated["total_worker_lifecycle_cpu_ns"]
        lc_cpu_ms: Optional[float] = _ns_to_ms(lc_cpu_ns)
        if completeness_status == "COMPLETE":
            lc_status = "MEASURED"
            tot_amort_full_lc_ns: Optional[int] = tot_comb_ns + lc_cpu_ns + learn_ns
        else:
            # PARTIAL lifecycle: expose partial totals honestly, NEVER emit full-lifecycle amortization (F03 / F06 / D01)
            lc_status = (
                "PARTIAL_INSUFFICIENT_LIFECYCLE_METADATA"
                if lc_validated.get("insufficient_lifecycle_metadata")
                else "PARTIAL_UNRETIRED_WORKERS"
            )
            tot_amort_full_lc_ns = None
    else:
        completeness_status = "UNAVAILABLE"
        unretired_workers_count = None
        worker_lc_conserved = None
        lc_status = "UNKNOWN_OMITTED"
        rt_init_ns = None
        spawn_ns = None
        teardown_ns = None
        lc_cpu_ns = None
        lc_cpu_ms = None
        tot_amort_full_lc_ns = None

    if n > 0:
        mean_meas_ms: Optional[float] = _ns_to_ms(tot_cpu_ns // n)
        mean_comb_ms: Optional[float] = _ns_to_ms(tot_comb_ns // n)
        mean_wall_ms: Optional[float] = _ns_to_ms(tot_wall_ns // n)
        amort_ep_only_ms: Optional[float] = round(tot_amort_ep_only_ns / (n * 1_000_000.0), 4)
        amort_child_ms: Optional[float] = round(tot_amort_child_only_ns / (n * 1_000_000.0), 4)
        if completeness_status == "COMPLETE" and tot_amort_full_lc_ns is not None:
            amort_valid = True
            full_lc_amort_valid = True
            amort_basis = "FULL_COMBINED_PLUS_LIFECYCLE_PLUS_LEARN_OVER_ALL_EPISODES"
            amort_full_lc_ms: Optional[float] = round(tot_amort_full_lc_ns / (n * 1_000_000.0), 4)
        elif completeness_status == "PARTIAL":
            amort_valid = False
            full_lc_amort_valid = False
            amort_basis = "PARTIAL_LIFECYCLE_EPISODE_ONLY_AVAILABLE"
            amort_full_lc_ms = None
        else:
            amort_valid = False
            full_lc_amort_valid = False
            amort_basis = "LIFECYCLE_UNKNOWN_EPISODE_ONLY_AVAILABLE"
            amort_full_lc_ms = None
    else:
        amort_valid = False
        full_lc_amort_valid = False
        amort_basis = "EMPTY_BATCH_NO_VALID_ESTIMATE"
        mean_meas_ms = None
        mean_comb_ms = None
        mean_wall_ms = None
        amort_ep_only_ms = None
        amort_child_ms = None
        amort_full_lc_ms = None

    peak_vals = [r.peak_rss_bytes for r in records if r.peak_rss_bytes is not None]
    max_peak_rss: Optional[int] = max(peak_vals) if peak_vals else None

    outcome_counts = {oc: 0 for oc in OUTCOME_CLASSES}
    for r in records:
        outcome_counts[r.outcome_class] += 1

    return {
        "interface_version": INTERFACE_VERSION,
        "runtime_architecture": RUNTIME_ARCHITECTURE,
        "total_episodes": n,
        "cold_episodes_count": sum(1 for r in records if r.is_cold_start),
        "warm_episodes_count": sum(1 for r in records if r.worker_reused),
        "total_measured_cpu_ns": tot_cpu_ns,
        "total_measured_cpu_ms": _ns_to_ms(tot_cpu_ns),
        "mean_measured_cpu_ms": mean_meas_ms,
        "total_parent_monitor_cpu_ns": tot_pmon_ns,
        "total_parent_monitor_cpu_ms": _ns_to_ms(tot_pmon_ns),
        "total_combined_cpu_ns": tot_comb_ns,
        "total_combined_cpu_ms": _ns_to_ms(tot_comb_ns),
        "mean_combined_cpu_ms": mean_comb_ms,
        "lifecycle_cost_status": lc_status,
        "lifecycle_completeness_status": completeness_status,
        "unretired_workers_count": unretired_workers_count,
        "worker_lifetime_conserved": worker_lc_conserved,
        "runtime_init_cpu_ns": rt_init_ns,
        "total_worker_spawn_cpu_ns": spawn_ns,
        "total_worker_teardown_cpu_ns": teardown_ns,
        "total_worker_lifecycle_cpu_ns": lc_cpu_ns,
        "total_worker_lifecycle_cpu_ms": lc_cpu_ms,
        "learn_calib_cpu_ns": learn_ns,
        "learn_calib_cpu_ms": _ns_to_ms(learn_ns),
        "amortization_valid": amort_valid,
        "full_lifecycle_amortization_valid": full_lc_amort_valid,
        "amortization_basis": amort_basis,
        "amortized_cpu_ms_per_episode": amort_full_lc_ms,
        "amortized_full_lifecycle_cpu_ms_per_episode": amort_full_lc_ms,
        "amortized_episode_combined_only_ms_per_episode": amort_ep_only_ms,
        "amortized_child_only_cpu_ms_per_episode": amort_child_ms,
        "total_wall_ns": tot_wall_ns,
        "total_wall_ms": _ns_to_ms(tot_wall_ns),
        "mean_wall_ms": mean_wall_ms,
        "total_output_bytes": tot_out_bytes,
        "strict_cpu_overruns": sum(1 for r in records if r.strict_cpu_overrun),
        "tolerance_cpu_overruns": sum(1 for r in records if r.tolerance_cpu_overrun),
        "combined_strict_cpu_overruns": sum(1 for r in records if r.combined_strict_cpu_overrun),
        "combined_tolerance_cpu_overruns": sum(1 for r in records if r.combined_tolerance_cpu_overrun),
        "max_cpu_overrun_ns": max((r.cpu_overrun_ns for r in records), default=0),
        "max_cpu_overrun_ms": _ns_to_ms(max((r.cpu_overrun_ns for r in records), default=0)),
        "combined_max_cpu_overrun_ns": max((r.combined_cpu_overrun_ns for r in records), default=0),
        "combined_max_cpu_overrun_ms": _ns_to_ms(max((r.combined_cpu_overrun_ns for r in records), default=0)),
        "strict_wall_overruns": sum(1 for r in records if r.strict_wall_overrun),
        "tolerance_wall_overruns": sum(1 for r in records if r.tolerance_wall_overrun),
        "max_wall_overrun_ns": max((r.wall_overrun_ns for r in records), default=0),
        "max_wall_overrun_ms": _ns_to_ms(max((r.wall_overrun_ns for r in records), default=0)),
        "output_byte_overruns": sum(1 for r in records if r.output_byte_overrun),
        "hard_kills": sum(1 for r in records if r.hard_killed),
        "exceptions": sum(1 for r in records if r.exception_type is not None),
        "worker_recycles_on_episodes": sum(1 for r in records if r.worker_recycled_after_episode),
        "max_termination_latency_ns": max((r.termination_latency_ns for r in records), default=0),
        "max_termination_latency_ms": _ns_to_ms(max((r.termination_latency_ns for r in records), default=0)),
        "max_peak_rss_bytes": max_peak_rss,
        "any_estimated_cpu": any(r.cpu_is_estimated for r in records),
        "energy_uj": None,
        "outcome_counts": outcome_counts,
    }


class RtP01Ledger:
    """Full-population strictly conserved ledger for RT-P01 episodes + lifecycle."""

    def __init__(self, *, run_label: str = "", learn_calib_cpu_ms: float = 0.0) -> None:
        self.run_label = run_label
        self.learn_calib_cpu_ms = _validate_learn_calib_cpu_ms(learn_calib_cpu_ms)
        self.records: List[RtP01EpisodeRecord] = []
        self._seen_episode_ids: Set[str] = set()

    def record(self, rec: RtP01EpisodeRecord) -> None:
        validate_record_conservation(rec)
        if rec.episode_id in self._seen_episode_ids:
            raise ValueError(f"Duplicate episode_id recorded in RtP01Ledger: {rec.episode_id!r}")
        self._seen_episode_ids.add(rec.episode_id)
        self.records.append(rec)

    def summarize(self, *, runtime_lifecycle: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        g = aggregate_rt_p01_records(
            self.records,
            runtime_lifecycle=runtime_lifecycle,
            learn_calib_cpu_ms=self.learn_calib_cpu_ms,
        )
        by_cat: Dict[str, List[RtP01EpisodeRecord]] = {}
        by_oc: Dict[str, List[RtP01EpisodeRecord]] = {}
        by_dom: Dict[str, List[RtP01EpisodeRecord]] = {}
        for r in self.records:
            by_cat.setdefault(r.category, []).append(r)
            by_oc.setdefault(r.outcome_class, []).append(r)
            by_dom.setdefault(r.task_domain, []).append(r)

        def _check_part(name: str, groups: Dict[str, List[RtP01EpisodeRecord]]) -> Dict[str, Any]:
            subs = [aggregate_rt_p01_records(v) for v in groups.values()]
            mismatches: List[str] = []
            sum_fields = (
                "total_episodes",
                "cold_episodes_count",
                "warm_episodes_count",
                "total_measured_cpu_ns",
                "total_parent_monitor_cpu_ns",
                "total_combined_cpu_ns",
                "total_wall_ns",
                "total_output_bytes",
                "strict_cpu_overruns",
                "tolerance_cpu_overruns",
                "combined_strict_cpu_overruns",
                "combined_tolerance_cpu_overruns",
                "strict_wall_overruns",
                "tolerance_wall_overruns",
                "output_byte_overruns",
                "hard_kills",
                "exceptions",
            )
            for f in sum_fields:
                sv = sum(s[f] for s in subs)
                if sv != g[f]:
                    mismatches.append(f"{f}: sum={sv} != global={g[f]}")
            max_fields = ("max_cpu_overrun_ns", "combined_max_cpu_overrun_ns", "max_wall_overrun_ns")
            for f in max_fields:
                mv = max((s[f] for s in subs), default=0)
                if mv != g[f]:
                    mismatches.append(f"{f}: max={mv} != global={g[f]}")
            return {"partition": name, "subset_count": len(subs), "conserved": len(mismatches) == 0, "mismatches": mismatches}

        parts = [
            _check_part("by_category", by_cat),
            _check_part("by_outcome_class", by_oc),
            _check_part("by_task_domain", by_dom),
        ]
        lc_completeness = g["lifecycle_completeness_status"]
        if lc_completeness == "COMPLETE":
            lc_ok = True
        elif lc_completeness == "PARTIAL":
            lc_ok = False
        else:
            # UNAVAILABLE (runtime_lifecycle=None): episode & partition conservation still checked,
            # while full_lifecycle_conserved explicitly reports False.
            lc_ok = True
        global_comb_ok = g["total_combined_cpu_ns"] == g["total_measured_cpu_ns"] + g["total_parent_monitor_cpu_ns"]
        return {
            "run_label": self.run_label,
            "interface_version": INTERFACE_VERSION,
            "global_all_episodes": g,
            "runtime_lifecycle": runtime_lifecycle,
            "conservation_check": {
                "all_conserved": all(p["conserved"] for p in parts) and global_comb_ok and lc_ok,
                "global_combined_conserved": global_comb_ok,
                "worker_lifetime_conserved": lc_ok if lc_completeness != "UNAVAILABLE" else False,
                "full_lifecycle_conserved": lc_completeness == "COMPLETE",
                "lifecycle_completeness_status": lc_completeness,
                "partitions": parts,
            },
        }
