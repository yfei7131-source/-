"""PROJECT Ω / Gen-21-R3-IC01-D (A03): D06 Launcher (`ORIGINAL_M1_M10` Against A02 v1.1).

Binds ONLY `audit_a02_metering.A02MeteringAdapter = IC01DA02CompatAdapter` at runtime, then invokes
the frozen `55dd9ad:rounds/gen21-r3/validation/src/audit_a02_metering.py::main()` verbatim once.
Zero bytes of `audit_a02_metering.py`, `ic01_b/*`, or `resource_meter_r3.py` are modified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict

_THIS_DIR = Path(__file__).resolve().parent
_VALIDATION_SRC_DIR = _THIS_DIR.parents[1] / "src"
for _d in (str(_THIS_DIR), str(_VALIDATION_SRC_DIR)):
    if _d not in sys.path:
        sys.path.insert(0, _d)

import audit_a02_metering  # Frozen 55dd9ad validator (0 bytes modified)
from ic01_d_a02_compat_adapter import IC01DA02CompatAdapter


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="IC01-D D06: Run frozen M1-M10 via lossless A02 v1.1 compat adapter")
    parser.add_argument("--a02-dir", required=True)
    parser.add_argument("--a02-commit", required=True)
    parser.add_argument("--repo-root", required=True)
    parser.add_argument("--out-json", required=True)
    parser.add_argument("--sidecar-json", required=True)
    args = parser.parse_args()

    audit_a02_metering.A02MeteringAdapter = IC01DA02CompatAdapter

    saved_argv = list(sys.argv)
    sys.argv = [
        str(Path(audit_a02_metering.__file__).resolve()),
        "--a02-dir",
        args.a02_dir,
        "--a02-commit",
        args.a02_commit,
        "--repo-root",
        args.repo_root,
        "--out-json",
        args.out_json,
    ]
    t0 = time.perf_counter()
    try:
        rc = int(audit_a02_metering.main())
    finally:
        sys.argv = saved_argv
    elapsed_s = round(time.perf_counter() - t0, 4)

    adapter_inst = IC01DA02CompatAdapter.last_instance
    validator_path = Path(audit_a02_metering.__file__).resolve()
    adapter_path = (_THIS_DIR / "ic01_d_a02_compat_adapter.py").resolve()
    launcher_path = Path(__file__).resolve()

    sidecar: Dict[str, Any] = {
        "track": "ORIGINAL_M1_M10",
        "ic01_d_launcher_version": "ic01_d_track1_v1",
        "a02_commit": args.a02_commit,
        "a02_interface_version": adapter_inst.interface_version if adapter_inst else None,
        "audit_main_exit_code": rc,
        "launcher_wall_seconds": elapsed_s,
        "mapping_method": "runtime_class_rebind_audit_a02_metering.A02MeteringAdapter_to_IC01DA02CompatAdapter",
        "provenance_sha256": {
            "frozen_audit_a02_metering_py": _sha256_file(validator_path),
            "ic01_d_a02_compat_adapter_py": _sha256_file(adapter_path),
            "run_ic01_d_track1_m1_m10_py": _sha256_file(launcher_path),
            "loaded_resource_meter_r3_py": adapter_inst.resource_meter_sha256 if adapter_inst else None,
        },
        "loaded_resource_meter_file": adapter_inst.resource_meter_file if adapter_inst else None,
        "runner_init_records": adapter_inst.runner_init_records if adapter_inst else [],
        "total_adapter_projection_overhead_ns": (
            adapter_inst.total_adapter_projection_overhead_ns if adapter_inst else None
        ),
        "total_adapter_projection_overhead_ms": (
            (adapter_inst.total_adapter_projection_overhead_ns / 1_000_000.0) if adapter_inst else None
        ),
        "episode_sidecar_count": len(adapter_inst.sidecar_records) if adapter_inst else 0,
        "m1_ledger_sidecars": adapter_inst.m1_ledger_sidecars if adapter_inst else [],
        "episode_sidecar_records": adapter_inst.sidecar_records if adapter_inst else [],
    }
    sc_path = Path(args.sidecar_json)
    sc_path.parent.mkdir(parents=True, exist_ok=True)
    sc_path.write_text(json.dumps(sidecar, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"[IC01-D Track 1 Launcher] audit_a02_metering.main() exit_code={rc} | "
        f"sidecar_records={sidecar['episode_sidecar_count']} | "
        f"adapter_overhead_ms={sidecar['total_adapter_projection_overhead_ms']:.4f}"
    )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
