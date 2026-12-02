"""
PROJECT OMEGA-Q / P00-05-R2 (Closes B07 Real Workload Integration):
Direct execution of REAL Gen-15 OmegaUQM, BSQE, TensorNet, CDCL, and
omega_q_workloads.json inside OS-isolated process_guard (NO proxy tasks!).
"""

from __future__ import annotations

import csv
import json
import os
import sys
from typing import Any, Dict, List

from process_guard import ENERGY_STATUS, run_in_isolated_process

GEN15_ROOT = "/working_dir/c_5d47c815a0049e82/artifacts/file_generation/ttl=63d/intermediate/gen15_pkg/rounds/gen15"
GEN15_SRC = os.path.join(GEN15_ROOT, "src")
GEN15_WORKLOADS_JSON = os.path.join(GEN15_ROOT, "data", "omega_q_workloads.json")


def _worker_run_gen15_cnf(family: str, solver_name: str, seed: int = 42) -> Dict[str, Any]:
    sys.path.insert(0, GEN15_SRC)
    from p0_gen14_replication import CounterSolver, gen_random_3sat, gen_repeated_cnf
    from p1_boundary_solvers import BSQESolver, CDCLCounter, TensorNetworkCounter, gen_ladder_grid_cnf

    if family == "Repeated_18v":
        clauses, nv = gen_repeated_cnf(18, seed, 6)
    elif family == "LadderGrid_24v":
        clauses, nv = gen_ladder_grid_cnf(24, seed)
    elif family == "Random3SAT_20v_Hard":
        clauses, nv = gen_random_3sat(20, seed, ratio=4.26)
    else:
        raise ValueError(f"Unknown family: {family}")

    refused = False
    if solver_name == "BSQE":
        s = BSQESolver(max_cut=9)
        cnt = s.count(clauses, nv)
        refused = s.refused
    elif solver_name == "TensorNet":
        s = TensorNetworkCounter(max_rank=13)
        cnt = s.count(clauses, nv)
        refused = s.refused
    elif solver_name == "CDCL":
        cnt = CDCLCounter().count(clauses, nv)
    elif solver_name == "DPLL":
        cnt = CounterSolver("dpll").count(clauses, nv)
    else:
        raise ValueError(f"Unknown solver: {solver_name}")

    return {"family": family, "solver": solver_name, "n_vars": nv, "m_clauses": len(clauses), "count": cnt, "refused": refused}


def _worker_run_gen15_uqm(domain: str, mode: str) -> Dict[str, Any]:
    sys.path.insert(0, GEN15_SRC)
    from p3_unified_quotient import OmegaUQM, StrongPPMD, load_corpora

    corpora = load_corpora()
    tr, te = corpora[domain]
    if mode == "Strong_PPMD":
        m = StrongPPMD(max_order=5, max_contexts=16384)
        m.train_bytes(tr)
        bpc = m.eval_bpc(te, online=False)
        alpha = 0.0
    else:
        m = OmegaUQM(mode=mode)
        m.train_bytes(tr)
        bpc, alpha = m.eval_bpc(te, online=False)
    return {
        "domain": domain,
        "mode": mode,
        "train_bytes": len(tr),
        "test_bytes": len(te),
        "frozen_bpc": round(bpc, 4),
        "mean_alpha": round(alpha, 4),
    }


def run_real_gen15_workloads_isolated(data_dir: str, log_path: str) -> Dict[str, Any]:
    os.makedirs(data_dir, exist_ok=True)
    with open(GEN15_WORKLOADS_JSON, "r", encoding="utf-8") as f:
        gen15_ir = json.load(f)

    this_file = os.path.abspath(__file__)
    log_lines = [
        "=== PROJECT OMEGA-Q / P00-05-R2 (B07): Real Gen-15 Workload Audit (OS-Isolated, No Proxies) ===",
        f"Loaded upstream Gen-15 IR schema: {gen15_ir['schema_version']} ({len(gen15_ir['primitives'])} primitives)",
    ]

    cnf_jobs = [
        ("Repeated_18v", "BSQE"),
        ("Repeated_18v", "DPLL"),
        ("LadderGrid_24v", "TensorNet"),
        ("LadderGrid_24v", "BSQE"),
        ("Random3SAT_20v_Hard", "BSQE"),
        ("Random3SAT_20v_Hard", "DPLL"),
    ]
    rows = []
    log_lines.append("\n[Real Gen-15 CNF Workloads under OS RLIMIT_AS=512MB, timeout=10s]")
    for fam, sname in cnf_jobs:
        res = run_in_isolated_process(
            this_file,
            "_worker_run_gen15_cnf",
            {"family": fam, "solver_name": sname, "seed": 42},
            mem_limit_mb=512,
            timeout_s=10.0,
        )
        p = res.payload or {}
        rows.append({
            "workload_type": "CNF",
            "name": fam,
            "model_or_solver": sname,
            "status": res.status,
            "refused": p.get("refused", False),
            "metric": f"count={p.get('count')}",
            "wall_ms": res.wall_ms,
            "os_vm_hwm_mb": round(res.child_vm_hwm_bytes / 1e6, 2),
            "tracemalloc_mb": round(res.child_tracemalloc_peak_bytes / 1e6, 2),
            "energy_status": ENERGY_STATUS,
        })
        log_lines.append(
            f"  {fam:20s} | {sname:10s} | status={res.status:4s} | refused={str(p.get('refused')):5s} | "
            f"wall={res.wall_ms:7.1f}ms | OS_VmHWM={res.child_vm_hwm_bytes/1e6:5.2f}MB | tm={res.child_tracemalloc_peak_bytes/1e6:5.2f}MB"
        )

    uqm_jobs = [
        ("English_Prose", "local_gated"),
        ("Python_Code", "local_gated"),
        ("Python_Code", "Strong_PPMD"),
        ("Chinese_Tech", "local_gated"),
    ]
    log_lines.append("\n[Real Gen-15 Omega-UQM Workloads under OS RLIMIT_AS=512MB, timeout=15s]")
    for dom, mode in uqm_jobs:
        res = run_in_isolated_process(
            this_file,
            "_worker_run_gen15_uqm",
            {"domain": dom, "mode": mode},
            mem_limit_mb=512,
            timeout_s=15.0,
        )
        p = res.payload or {}
        rows.append({
            "workload_type": "OmegaUQM",
            "name": dom,
            "model_or_solver": mode,
            "status": res.status,
            "refused": False,
            "metric": f"frozen_bpc={p.get('frozen_bpc')}",
            "wall_ms": res.wall_ms,
            "os_vm_hwm_mb": round(res.child_vm_hwm_bytes / 1e6, 2),
            "tracemalloc_mb": round(res.child_tracemalloc_peak_bytes / 1e6, 2),
            "energy_status": ENERGY_STATUS,
        })
        log_lines.append(
            f"  {dom:20s} | {mode:12s} | status={res.status:4s} | bpc={p.get('frozen_bpc')} | "
            f"wall={res.wall_ms:7.1f}ms | OS_VmHWM={res.child_vm_hwm_bytes/1e6:5.2f}MB | tm={res.child_tracemalloc_peak_bytes/1e6:5.2f}MB"
        )

    csv_path = os.path.join(data_dir, "b07_real_gen15_workloads.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary = {
        "upstream_gen15_ir_schema": gen15_ir["schema_version"],
        "upstream_gen15_primitives": len(gen15_ir["primitives"]),
        "workloads_executed": len(rows),
        "all_os_isolated_ok": all(r["status"] == "OK" for r in rows),
        "rows": rows,
        "energy_status": ENERGY_STATUS,
    }
    with open(os.path.join(data_dir, "b07_real_gen15_workloads.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(log_lines) + "\n")
    print("\n".join(log_lines))
    return summary


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    run_real_gen15_workloads_isolated(
        os.path.join(base, "data"),
        os.path.join(base, "logs", "b07_real_gen15_workloads.log"),
    )
