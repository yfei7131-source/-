"""PROJECT Ω — G4-R3-A02-01 (Work Package R3-A): Deterministic Defect Closure Verification (D01–D04).

Directly reuses locked A03 scripts (`0213ec07` frozen 37 checks & `3d487b17` T01 extended probes)
read-only via `git show` (zero alteration to original assertions) and verifies differential closure of:
  - D01: F06 minimal 4-key dict omitting events & spawn/retire counts (R2 FAIL -> R3-A PASS).
  - D02: High-fd (fd >= 1024) 0.05 ms wait precision via Linux ppoll(2) + live fd>=1024 worker run + fail-closed fallback.
  - D03: Advisory sched_setaffinity widening counterexample (1 -> N vCPUs) & cpuset enforcement separation.
  - D04: Strict parameter type, finiteness, domain, overflow, legal-zero vs illegal-zero validation.
  - Regression: 37/37 frozen checks + SUPP-01..04 + 7/7 F01_F06_EXT + 7/7 unmodified test_rt_p01_functional.py.
  - Historical read-only check: old g4_r2/prototype/bounded_quantum_controller.py byte-identical to 0fefd813.
"""

from __future__ import annotations

import dataclasses
import fcntl
import hashlib
import importlib.util
import json
import os
import select
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

TESTS_DIR = Path(__file__).resolve().parent
R3_DIR = TESTS_DIR.parent
METERING_DIR = R3_DIR.parent
REPO_ROOT = METERING_DIR.parent.parent.parent

A03_PHASEB_COMMIT = "0213ec07bd6630798fe1cce12bcf9d762b8fd75c"
A03_R2_COMMIT = "3d487b17b422a297731e52bd2bf7fa01ab6f4fc0"
R2_COMMIT = "0fefd813cd9fca0100407d62248a29bf7a9e023a"


def _load_mod(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _expect_raises(fn: Callable[[], Any], exc_types: Tuple[type, ...], label: str) -> str:
    try:
        res = fn()
    except exc_types as exc:
        return f"{type(exc).__name__}: {exc}"
    raise AssertionError(f"Expected {exc_types} on {label}, got return={res!r}")


def _child_widen_affinity_probe() -> Dict[str, Any]:
    before = len(os.sched_getaffinity(0))
    os.sched_setaffinity(0, set(range(os.cpu_count() or 1)))
    after = len(os.sched_getaffinity(0))
    return {"output": f"{before}->{after}\n", "channel": "AFFINITY_WIDEN_PROBE"}


class _ListSink:
    def __init__(self) -> None:
        self.rows: List[Dict[str, Any]] = []

    def record(self, row: Dict[str, Any]) -> None:
        self.rows.append(row)


def run_reused_a03_suites(r2_rt_path: Path, r3a_rt_path: Path) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="g4_r3a_a03_ro_") as td:
        a03_dir = Path(td)
        blobs = {
            "verify_g4_a03_01_correctness.py": (
                A03_PHASEB_COMMIT,
                "rounds/gen21-r3/validation/g4_a03_01/src/verify_g4_a03_01_correctness.py",
            ),
            "g4_phase_b_adapter.py": (
                A03_PHASEB_COMMIT,
                "rounds/gen21-r3/validation/g4_a03_01/phase_b/src/g4_phase_b_adapter.py",
            ),
            "run_phase_b01_correctness.py": (
                A03_PHASEB_COMMIT,
                "rounds/gen21-r3/validation/g4_a03_01/phase_b/src/run_phase_b01_correctness.py",
            ),
            "g4_r2_adapter.py": (
                A03_R2_COMMIT,
                "rounds/gen21-r3/validation/g4_r2_a03_01/src/g4_r2_adapter.py",
            ),
            "run_t01_deterministic.py": (
                A03_R2_COMMIT,
                "rounds/gen21-r3/validation/g4_r2_a03_01/src/run_t01_deterministic.py",
            ),
        }
        for fname, (csha, rel) in blobs.items():
            raw = subprocess.check_output(["git", "show", f"{csha}:{rel}"], cwd=str(REPO_ROOT))
            (a03_dir / fname).write_bytes(raw)

        sys.path.insert(0, str(a03_dir))
        pb_adapter = _load_mod("g4_phase_b_adapter", a03_dir / "g4_phase_b_adapter.py")
        _load_mod("verify_g4_a03_01_correctness", a03_dir / "verify_g4_a03_01_correctness.py")
        pb_b01 = _load_mod("run_phase_b01_correctness", a03_dir / "run_phase_b01_correctness.py")
        _load_mod("g4_r2_adapter", a03_dir / "g4_r2_adapter.py")
        t01_det = _load_mod("run_t01_deterministic", a03_dir / "run_t01_deterministic.py")

        v11_rel = "rounds/gen21-r3/metering/g4_r1/v1_1_candidate/resource_meter_r3.py"
        doc_rel = "rounds/gen21-r3/metering/g4_r1/v1_1_candidate/METERING_INTERFACE.md"
        r2_rel = str(r2_rt_path.relative_to(REPO_ROOT).as_posix())
        r3a_rel = str(r3a_rt_path.relative_to(REPO_ROOT).as_posix())
        v11_p = REPO_ROOT / v11_rel

        def _pb_arm_lock(csha: str, rt_rel: str) -> Dict[str, Any]:
            rt_p = REPO_ROOT / rt_rel
            return {
                "commit_sha": csha,
                "v1_1_relpath": v11_rel,
                "v1_1_git_blob": pb_adapter.compute_git_blob_sha1(v11_p),
                "v1_1_sha256": pb_adapter.compute_sha256(v11_p),
                "doc_relpath": doc_rel,
                "rt_p01_relpath": rt_rel,
                "rt_p01_git_blob": pb_adapter.compute_git_blob_sha1(rt_p),
                "rt_p01_sha256": pb_adapter.compute_sha256(rt_p),
            }

        pb_lock = {
            "arms": {
                "R2_LOCKED": _pb_arm_lock(R2_COMMIT, r2_rel),
                "R3A_CAND": _pb_arm_lock("WORKING_R3A", r3a_rel),
            }
        }
        res37_r2 = pb_b01.run_frozen_37_checks_for_arm("R2_LOCKED", REPO_ROOT, pb_lock, _ListSink())
        res37_r3a = pb_b01.run_frozen_37_checks_for_arm("R3A_CAND", REPO_ROOT, pb_lock, _ListSink())

        # Also run A03 G4-R2's EXACT SUPP-01..04 + 1352 oracle + 7 F01_F06_EXT checks!
        def _r2_arm_lock(csha: str, rt_rel: str) -> Dict[str, Any]:
            rt_p = REPO_ROOT / rt_rel
            return {
                "commit_sha": csha,
                "v1_1": {
                    "rel_path": v11_rel,
                    "git_blob": pb_adapter.compute_git_blob_sha1(v11_p),
                    "sha256": pb_adapter.compute_sha256(v11_p),
                },
                "rt_p01": {
                    "rel_path": rt_rel,
                    "git_blob": pb_adapter.compute_git_blob_sha1(rt_p),
                    "sha256": pb_adapter.compute_sha256(rt_p),
                },
            }

        r2_style_lock = {
            "forbidden_base_v1_1_sha256": "769624ed000b5d186306278bc4d749488d13c09f2e75eee36c275983b25a3cf5",
            "arms": {
                "R2": _r2_arm_lock(R2_COMMIT, r2_rel),
                "R3A": _r2_arm_lock("WORKING_R3A", r3a_rel),
            },
        }
        supp_sink_r2, fext_sink_r2 = _ListSink(), _ListSink()
        ext_r2 = t01_det.run_supp_and_f01_f06_for_arm("R2", REPO_ROOT, r2_style_lock, supp_sink_r2, fext_sink_r2)
        supp_sink_r3a, fext_sink_r3a = _ListSink(), _ListSink()
        ext_r3a = t01_det.run_supp_and_f01_f06_for_arm("R3A", REPO_ROOT, r2_style_lock, supp_sink_r3a, fext_sink_r3a)

    return {
        "frozen_37": {
            "R2": {"passed": res37_r2["checks_passed"], "total": res37_r2["checks_total"], "failed": res37_r2["failed_check_ids"]},
            "R3A": {"passed": res37_r3a["checks_passed"], "total": res37_r3a["checks_total"], "failed": res37_r3a["failed_check_ids"]},
        },
        "a03_supp_and_f01_f06_ext": {
            "R2": {
                "supp_passed": sum(1 for v in ext_r2["supp"].values() if v["passed"]),
                "supp_total": len(ext_r2["supp"]),
                "fext_passed": sum(1 for v in ext_r2["fext"].values() if v["passed"]),
                "fext_total": len(ext_r2["fext"]),
                "fext_failed": [k for k, v in ext_r2["fext"].items() if not v["passed"]],
            },
            "R3A": {
                "supp_passed": sum(1 for v in ext_r3a["supp"].values() if v["passed"]),
                "supp_total": len(ext_r3a["supp"]),
                "fext_passed": sum(1 for v in ext_r3a["fext"].values() if v["passed"]),
                "fext_total": len(ext_r3a["fext"]),
                "fext_failed": [k for k, v in ext_r3a["fext"].items() if not v["passed"]],
                "d01_min4_detail": ext_r3a["fext"]["F06_minimal_4key_dict_omitting_events_and_counts"],
            },
        },
    }


def test_d02_high_fd_wait_precision(rt: Any) -> Dict[str, Any]:
    s1, s2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
    high_fd = fcntl.fcntl(s1.fileno(), fcntl.F_DUPFD, 1050)
    assert high_fd >= 1024, f"Failed to allocate fd >= 1024: got {high_fd}"

    # 1. Reproduce old poll(2) 1 ms ceil-rounding counterexample on fd >= 1024 @ 0.05 ms
    old_poller = select.poll()
    old_poller.register(high_fd, select.POLLIN)
    old_samples_ns = []
    for _ in range(15):
        t0 = time.perf_counter_ns()
        old_poller.poll(0.05)  # 50 us passed as 0.05 ms -> poll(2) rounds UP to 1 ms!
        old_samples_ns.append(time.perf_counter_ns() - t0)

    # 2. Verify R3-A _wait_for_fd_readable(high_fd, 0.00005) using Linux ppoll(2) ns precision
    new_req_ns = []
    new_act_ns = []
    iface_seen = None
    for _ in range(15):
        rc, iface, req_ns, act_ns = rt._wait_for_fd_readable(high_fd, 0.00005)
        assert rc == 0
        iface_seen = iface
        new_req_ns.append(req_ns)
        new_act_ns.append(act_ns)

    os.close(high_fd)
    s1.close()
    s2.close()

    old_med = int(statistics.median(old_samples_ns))
    new_med = int(statistics.median(new_act_ns))
    assert old_med >= 950_000, f"Expected poll(2) 1 ms ceil rounding, got {old_med} ns"
    assert iface_seen == "LINUX_PPOLL_NS", f"Expected LINUX_PPOLL_NS, got {iface_seen}"
    assert all(r == 50_000 for r in new_req_ns)
    assert new_med < 500_000, f"ppoll(50us) on fd>=1024 unexpectedly hit ms floor: med={new_med} ns"

    # 3. Verify fail-closed rejection when ppoll is unavailable on fd >= 1024
    orig_libc = rt._LIBC
    orig_init = rt._LIBC_INITIALIZED
    try:
        rt._LIBC = None
        rt._LIBC_INITIALIZED = True
        fail_closed_err = _expect_raises(
            lambda: rt._wait_for_fd_readable(1050, 0.00005),
            (rt.RuntimeBlockedError,),
            "D02:fail_closed_without_ppoll_fd_ge_1024",
        )
    finally:
        rt._LIBC = orig_libc
        rt._LIBC_INITIALIZED = orig_init

    # 4. Live PersistentCgroupWorkerRuntime episode with worker.sock.fileno() >= 1024!
    dummy_fds: List[int] = []
    try:
        while True:
            fd = os.open("/dev/null", os.O_RDONLY)
            dummy_fds.append(fd)
            if fd >= 1030:
                break
        with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
            runtime.warm_start(reason="D02_HIGH_FD_WARM")
            worker_fd = runtime._worker.sock.fileno()
            assert worker_fd >= 1024, f"Expected worker sock fd >= 1024, got {worker_fd}"
            r_sleep = runtime.run_probe(
                "SLEEP_STALL",
                rt.EpisodeBudgetSpec(max_cpu_ms=12.0, max_wall_ms=10.0),
                episode_id="d02_high_fd_sleep",
                probe_params={"sleep_s": 1.0},
            )
            assert r_sleep.hard_killed is True and r_sleep.termination_reason == "WATCHDOG_WALL_LIMIT"
            assert runtime.last_episode_wait_interface == "LINUX_PPOLL_NS"
            assert runtime.last_episode_requested_wait_ns_sum > 0
            assert runtime.last_episode_actual_wait_ns_sum > 0
            live_high_fd_res = {
                "worker_sock_fd": worker_fd,
                "wait_interface": runtime.last_episode_wait_interface,
                "poll_iterations": runtime.last_episode_poll_iterations,
                "requested_wait_ns_sum": runtime.last_episode_requested_wait_ns_sum,
                "actual_wait_ns_sum": runtime.last_episode_actual_wait_ns_sum,
            }
    finally:
        for fd in dummy_fds:
            os.close(fd)

    return {
        "passed": True,
        "high_fd_tested": high_fd,
        "old_poll_0_05ms_median_ns": old_med,
        "new_ppoll_50us_requested_ns": 50_000,
        "new_ppoll_50us_actual_min_ns": min(new_act_ns),
        "new_ppoll_50us_actual_median_ns": new_med,
        "new_ppoll_50us_actual_max_ns": max(new_act_ns),
        "fail_closed_no_ppoll_error": fail_closed_err,
        "live_worker_fd_ge_1024": live_high_fd_res,
    }


def test_d03_affinity_vs_cpuset_isolation(rt: Any) -> Dict[str, Any]:
    with rt.PersistentCgroupWorkerRuntime(pin_same_cpu=True) as runtime:
        r_aff = runtime.run_callable(
            _child_widen_affinity_probe,
            rt.EpisodeBudgetSpec(max_cpu_ms=20.0, max_wall_ms=80.0),
            episode_id="d03_child_widen_affinity",
        )
        child_widen = r_aff.output.strip()
        delegated_ctrls = list(runtime.delegated_cgroup_controllers)
        cpuset_delegated = runtime.cpuset_controller_delegated
        advisory_aff = runtime.advisory_affinity_single_cpu
        enforced_iso = runtime.enforced_single_cpu_isolation
        internal_flag = runtime._single_cpu_pinned

    # On WSL2 unprivileged user scope, cpuset is NOT delegated -> child CAN widen 1 -> N,
    # and runtime MUST set enforced_single_cpu_isolation=False so single-CPU poll skip is disabled!
    if not cpuset_delegated:
        assert enforced_iso is False and internal_flag is False, (
            f"D03 violated: cpuset not delegated yet enforced_single_cpu_isolation={enforced_iso}"
        )
        # Verify _compute_poll_timeout_s with single_cpu_pinned=False does NOT take wall-direct 6000 us skip!
        t_untrusted = rt._compute_poll_timeout_s(
            trig_cpu_ns=12_000_000,
            trig_wall_ns=12_000_000,
            cpu_metric_ns=2_000_000,
            live_wall_ns=6_000_000,
            worker_idle_this_interval=True,
            single_cpu_pinned=enforced_iso,
            poll_sleep_fine_s=0.0001,
            poll_sleep_coarse_s=0.008,
        )
        assert round(t_untrusted * 1e6, 3) == 2700.0, (
            f"Expected conservative 0.45*6ms=2700us without cpuset, got {t_untrusted*1e6:.3f}us"
        )

    return {
        "passed": True,
        "delegated_cgroup_controllers": delegated_ctrls,
        "cpuset_controller_delegated": cpuset_delegated,
        "advisory_affinity_single_cpu": advisory_aff,
        "enforced_single_cpu_isolation": enforced_iso,
        "child_affinity_widen_observed": child_widen,
        "single_cpu_poll_assumption_disabled_without_cpuset": (not cpuset_delegated and not internal_flag),
    }


def test_d04_parameter_validation(rt: Any) -> Dict[str, Any]:
    rejected_cases: List[Tuple[str, str]] = []

    # 1. EpisodeBudgetSpec illegal parameters (bool, NaN, Inf, neg, illegal zero, overflow, headroom > budget)
    bad_budgets = [
        ("max_cpu_nan", dict(max_cpu_ms=float("nan"))),
        ("max_cpu_inf", dict(max_cpu_ms=float("inf"))),
        ("max_cpu_neg_inf", dict(max_cpu_ms=float("-inf"))),
        ("max_cpu_bool", dict(max_cpu_ms=True)),
        ("max_cpu_zero_illegal", dict(max_cpu_ms=0.0)),
        ("max_cpu_neg", dict(max_cpu_ms=-1.0)),
        ("max_cpu_overflow", dict(max_cpu_ms=1e308)),
        ("max_cpu_str", dict(max_cpu_ms="2.0")),
        ("max_wall_nan", dict(max_wall_ms=float("nan"))),
        ("max_wall_zero_illegal", dict(max_wall_ms=0.0)),
        ("max_wall_bool", dict(max_wall_ms=True)),
        ("cpu_tol_nan", dict(cpu_tolerance_ms=float("nan"))),
        ("cpu_tol_inf", dict(cpu_tolerance_ms=float("inf"))),
        ("cpu_tol_bool", dict(cpu_tolerance_ms=False)),
        ("wall_tol_neg", dict(wall_tolerance_ms=-0.1)),
        ("headroom_nan", dict(max_cpu_ms=2.0, watchdog_headroom_ms=float("nan"))),
        ("headroom_inf", dict(max_cpu_ms=2.0, watchdog_headroom_ms=float("inf"))),
        ("headroom_bool", dict(max_cpu_ms=2.0, watchdog_headroom_ms=True)),
        ("headroom_gt_cpu", dict(max_cpu_ms=2.0, watchdog_headroom_ms=2.5)),
        ("headroom_gt_wall", dict(max_wall_ms=12.0, watchdog_headroom_ms=13.0)),
        ("out_bytes_bool", dict(max_output_bytes=True)),
        ("out_bytes_float", dict(max_output_bytes=64.0)),
        ("out_bytes_neg", dict(max_output_bytes=-1)),
        ("rlimit_zero_illegal", dict(rlimit_as_mb=0)),
        ("rlimit_neg", dict(rlimit_as_mb=-64)),
        ("rlimit_bool", dict(rlimit_as_mb=True)),
        ("rlimit_float", dict(rlimit_as_mb=384.0)),
    ]
    for name, kw in bad_budgets:
        err = _expect_raises(lambda k=kw: rt.EpisodeBudgetSpec(**k), (ValueError,), f"D04:budget:{name}")
        rejected_cases.append((f"EpisodeBudgetSpec:{name}", err))

    # Legal zeros MUST be accepted!
    b_legal_zeros = rt.EpisodeBudgetSpec(
        max_cpu_ms=2.0,
        max_wall_ms=12.0,
        max_output_bytes=0,
        cpu_tolerance_ms=0.0,
        wall_tolerance_ms=0.0,
        watchdog_headroom_ms=0.0,
        rlimit_as_mb=None,
    )
    assert b_legal_zeros.max_output_bytes == 0 and b_legal_zeros.cpu_tolerance_ms == 0.0

    # 2. PersistentCgroupWorkerRuntime illegal init params
    bad_rt_inits = [
        ("poll_fine_zero", dict(poll_sleep_fine_s=0.0)),
        ("poll_fine_nan", dict(poll_sleep_fine_s=float("nan"))),
        ("poll_fine_bool", dict(poll_sleep_fine_s=True)),
        ("poll_coarse_zero", dict(poll_sleep_coarse_s=0.0)),
        ("poll_fine_gt_coarse", dict(poll_sleep_fine_s=0.01, poll_sleep_coarse_s=0.005)),
        ("rss_zero_illegal", dict(rss_recycle_threshold_mb=0)),
        ("rss_bool", dict(rss_recycle_threshold_mb=True)),
        ("max_ep_zero_illegal", dict(max_episodes_per_worker=0)),
        ("max_ep_bool", dict(max_episodes_per_worker=True)),
        ("rlimit_zero_illegal", dict(rlimit_as_mb=0)),
        ("pin_non_bool", dict(pin_same_cpu=1)),
    ]
    for name, kw in bad_rt_inits:
        err = _expect_raises(
            lambda k=kw: rt.PersistentCgroupWorkerRuntime(**k), (ValueError,), f"D04:rt_init:{name}"
        )
        rejected_cases.append((f"RuntimeInit:{name}", err))

    # 3. _compute_poll_timeout_s illegal params
    bad_poll_calls = [
        ("fine_nan", dict(poll_sleep_fine_s=float("nan"), poll_sleep_coarse_s=0.008)),
        ("fine_zero", dict(poll_sleep_fine_s=0.0, poll_sleep_coarse_s=0.008)),
        ("fine_gt_coarse", dict(poll_sleep_fine_s=0.01, poll_sleep_coarse_s=0.008)),
        ("bool_cpu_metric", dict(cpu_metric_ns=True)),
        ("neg_wall", dict(live_wall_ns=-1)),
    ]
    base_poll = dict(
        trig_cpu_ns=4_000_000,
        trig_wall_ns=12_000_000,
        cpu_metric_ns=1_000_000,
        live_wall_ns=1_000_000,
        worker_idle_this_interval=False,
        single_cpu_pinned=False,
        poll_sleep_fine_s=0.0001,
        poll_sleep_coarse_s=0.008,
    )
    for name, ov in bad_poll_calls:
        kw = {**base_poll, **ov}
        err = _expect_raises(lambda k=kw: rt._compute_poll_timeout_s(**k), (ValueError,), f"D04:poll:{name}")
        rejected_cases.append((f"PollTimeout:{name}", err))

    # 4. Verify old g4_r2 BQC file remains 100% READ-ONLY (historical negative evidence untouched)
    old_bqc_path = METERING_DIR / "g4_r2" / "prototype" / "bounded_quantum_controller.py"
    old_bqc_sha = hashlib.sha256(old_bqc_path.read_bytes()).hexdigest()
    expected_old_bqc_sha = "c21637b1793f0a0678e8d718c6976c47e4f8c5048a7a78e66fb5bd5fb4678bd3"
    git_bqc_sha = hashlib.sha256(
        subprocess.check_output(
            ["git", "show", f"{R2_COMMIT}:rounds/gen21-r3/metering/g4_r2/prototype/bounded_quantum_controller.py"],
            cwd=str(REPO_ROOT),
        )
    ).hexdigest()
    assert old_bqc_sha == git_bqc_sha, f"Old BQC drifted! {old_bqc_sha} != {git_bqc_sha}"

    return {
        "passed": True,
        "illegal_cases_rejected_count": len(rejected_cases),
        "legal_zeros_accepted": True,
        "old_bqc_readonly_sha256": old_bqc_sha,
        "old_bqc_matches_r2_anchor": (old_bqc_sha == git_bqc_sha),
    }


def run_rt_p01_functional_7(r3a_rt_path: Path) -> Dict[str, Any]:
    test_p = METERING_DIR / "rt_p01" / "tests" / "test_rt_p01_functional.py"
    code = (
        "import importlib.util, sys\n"
        f"rt_p = {str(r3a_rt_path)!r}\n"
        f"t_p = {str(test_p)!r}\n"
        "sp = importlib.util.spec_from_file_location('persistent_worker_runtime', rt_p)\n"
        "rt = importlib.util.module_from_spec(sp)\n"
        "sys.modules['persistent_worker_runtime'] = rt\n"
        "sp.loader.exec_module(rt)\n"
        "tsp = importlib.util.spec_from_file_location('test_rt_p01_functional', t_p)\n"
        "tm = importlib.util.module_from_spec(tsp)\n"
        "sys.modules['test_rt_p01_functional'] = tm\n"
        "tsp.loader.exec_module(tm)\n"
        "assert tm.rt.__file__ == rt_p\n"
        "tm.main()\n"
    )
    proc = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=120)
    pass_cnt = sum(1 for ln in proc.stdout.splitlines() if ln.strip().startswith("[PASS]"))
    assert proc.returncode == 0 and pass_cnt == 7, f"test_rt_p01_functional failed:\n{proc.stdout}\n{proc.stderr}"
    return {"passed": True, "tests_passed": pass_cnt, "tests_total": 7, "stdout": proc.stdout.strip()}


def main() -> None:
    r2_rt_path = METERING_DIR / "g4_r2" / "rt_p01_candidate" / "persistent_worker_runtime.py"
    r3a_rt_path = R3_DIR / "src" / "persistent_worker_runtime_r3a.py"
    r3a_mod = _load_mod("persistent_worker_runtime_r3a", r3a_rt_path)

    a03_suites = run_reused_a03_suites(r2_rt_path, r3a_rt_path)
    assert a03_suites["frozen_37"]["R3A"]["passed"] == 37
    assert a03_suites["a03_supp_and_f01_f06_ext"]["R2"]["fext_failed"] == [
        "F06_minimal_4key_dict_omitting_events_and_counts"
    ]
    assert a03_suites["a03_supp_and_f01_f06_ext"]["R3A"]["supp_passed"] == a03_suites["a03_supp_and_f01_f06_ext"]["R3A"]["supp_total"]
    assert a03_suites["a03_supp_and_f01_f06_ext"]["R3A"]["fext_passed"] == 7

    d02 = test_d02_high_fd_wait_precision(r3a_mod)
    d03 = test_d03_affinity_vs_cpuset_isolation(r3a_mod)
    d04 = test_d04_parameter_validation(r3a_mod)
    func7 = run_rt_p01_functional_7(r3a_rt_path)

    report = {
        "work_package": "R3-A",
        "r3a_source": str(r3a_rt_path.relative_to(REPO_ROOT).as_posix()),
        "r3a_sha256": hashlib.sha256(r3a_rt_path.read_bytes()).hexdigest(),
        "reused_a03_suites": a03_suites,
        "D02_high_fd_wait_precision": d02,
        "D03_affinity_vs_cpuset": d03,
        "D04_parameter_validation": d04,
        "rt_p01_functional_7": {k: v for k, v in func7.items() if k != "stdout"},
        "all_r3a_passed": True,
    }
    out_json = R3_DIR / "data" / "r3a_deterministic_verification.json"
    out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("=== ALL R3-A (D01-D04 + 37 FROZEN + SUPP-01..04 + 7 F01_F06_EXT + 7 FUNCTIONAL) PASSED ===")


if __name__ == "__main__":
    main()
