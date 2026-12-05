#!/usr/bin/env python3
"""WP02 Targeted Cross-Window Defect Verification & Existing Data Recomputation (V3.2-IC02).

Strictly read-only static inspection and offline recomputation over committed V3.2 artifacts.
ZERO new scientific experiments, ZERO blind file reads, ZERO edits to A01-A05.
"""

import csv
import datetime
import json
import re
import subprocess
from pathlib import Path

BASE = Path("/mnt/d/ai新架构及算力硬件开发")
OUT_ROOT = BASE / "OMEGA_A06/integration/v3-first/v32_ic02"
DATA_DIR = OUT_ROOT / "data"
LOGS_DIR = OUT_ROOT / "logs"

A01_P01 = BASE / "OMEGA_A01/rounds/gen21-r3/mechanism/gen22_p01"
A02_ROOT = BASE / "OMEGA_A02/rounds/gen21-r3/metering"
A02_RTP01 = A02_ROOT / "rt_p01"
A03_R1 = BASE / "OMEGA_A03/rounds/gen21-r3/validation/ic01_d/r1"
A04_O2 = BASE / "OMEGA_A04/hardware/h00-03-r3-v2/oracle02"
A05_P01 = BASE / "OMEGA_A05/hardware/h00-lpm-r2-workload/cpu_p01"


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def grep_lines(path: Path, pattern: str, max_hits: int = 20):
    hits = []
    rx = re.compile(pattern)
    for idx, ln in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if rx.search(ln):
            hits.append({"line": idx, "text": ln.strip()[:220]})
            if len(hits) >= max_hits:
                break
    return hits


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    utc_now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {"audited_utc": utc_now}

    # --- 1. A01 LM-EGBS: FB1 + 1.2580 / 1.5525 quantum/metric discrepancy inspection & recomputation ---
    t08_log = (A01_P01 / "logs/test_lm_egbs_invariants.log").read_text(encoding="utf-8")
    t08_test_src = A01_P01 / "tests/test_lm_egbs_invariants_and_falsification.py"
    lm_egbs_src = A01_P01 / "src/lm_egbs.py"
    dev_summary = json.loads((A01_P01 / "data/p01_dev_summary.json").read_text(encoding="utf-8"))

    # Extract T08 lines from test & log + scheduler lines from lm_egbs.py
    t08_src_lines = []
    src_lines = t08_test_src.read_text(encoding="utf-8").splitlines()
    for i, ln in enumerate(src_lines, 1):
        if "def test_t08" in ln or "1.25" in ln or "work_ratio" in ln or "1.55" in ln or "corrupt" in ln.lower():
            t08_src_lines.append({"line": i, "text": ln.strip()[:200]})

    sched_lines = grep_lines(lm_egbs_src, r"wL\s*\*|work_units|ro_probe_chunk|work_ratio|def _step|def solve", max_hits=30)

    # Recompute exact theoretical ratios & excesses
    lam_020_theory = 1.0 / (1.0 - 0.20)
    lam_035_theory = 1.0 / (1.0 - 0.35)
    emp_020 = 1.2580
    emp_035 = 1.5525

    # Check FB1 from p01_dev_op_budget_curves.csv
    fb1_rows = []
    with (A01_P01 / "data/p01_dev_op_budget_curves.csv").open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row.get("subset") in ("S3", "S3_nonshared", "all", "ALL") or "300" in str(row.values()) or "25000" in str(row.values()):
                fb1_rows.append(row)

    out["a01_lm_egbs_audit"] = {
        "commit": "7d87fdbf45b62a699da7ef2fefbba1e290d52f9f",
        "t08_log_full": t08_log.splitlines(),
        "t08_source_hits": t08_src_lines[:25],
        "scheduler_source_hits": sched_lines[:25],
        "workload_bound_recomputation": {
            "lam_020": {
                "theory_1_over_1_minus_lam": round(lam_020_theory, 6),
                "empirical_reported": emp_020,
                "abs_excess": round(emp_020 - lam_020_theory, 6),
                "rel_excess_pct": round((emp_020 / lam_020_theory - 1.0) * 100.0, 4),
            },
            "lam_035": {
                "theory_1_over_1_minus_lam": round(lam_035_theory, 6),
                "empirical_reported": emp_035,
                "abs_excess": round(emp_035 - lam_035_theory, 6),
                "rel_excess_pct": round((emp_035 / lam_035_theory - 1.0) * 100.0, 4),
            },
        },
        "dev_summary_keys": list(dev_summary.keys()),
        "fb1_curve_sample_count": len(fb1_rows),
        "fb1_curve_samples": fb1_rows[:20],
    }

    # --- 2. A02 RT-P01 & v1.1 doc-vs-code drift recomputation ---
    rt_summary = json.loads((A02_RTP01 / "data/rt_p01_dev_bench_summary.json").read_text(encoding="utf-8"))
    rt_raw_lines = (A02_RTP01 / "data/rt_p01_dev_bench_episodes_raw.jsonl").read_text(encoding="utf-8").splitlines()
    rt_records = [json.loads(ln) for ln in rt_raw_lines if ln.strip()]

    # Verify conservation on all RT-P01 raw records
    rt_conserved_ok = 0
    rt_part_counts = {}
    for rec in rt_records:
        part = rec.get("part") or rec.get("group") or rec.get("category", "unknown")
        rt_part_counts[part] = rt_part_counts.get(part, 0) + 1
        if rec.get("combined_cpu_ns") == rec.get("measured_cpu_ns", 0) + rec.get("parent_monitor_cpu_ns", 0):
            rt_conserved_ok += 1

    # Check A02 v1.1 CWD-013 doc vs code drift still present at 64ddfc6
    a02_doc_hits = grep_lines(A02_ROOT / "METERING_INTERFACE.md", r"IN_PROCESS_SELF_CPU_NS|IN_PROCESS_EXTERNAL_CLOCK")
    a02_code_hits = grep_lines(A02_ROOT / "src/resource_meter_r3.py", r"IN_PROCESS_SELF_CPU_NS|IN_PROCESS_EXTERNAL_CLOCK|def aggregate_records")

    out["a02_rt_p01_and_v1_1_audit"] = {
        "commit": "64ddfc6ac5c76053573ad8b34ebca071222f3c40",
        "v1_1_cwd013_doc_hits": a02_doc_hits,
        "v1_1_cwd013_and_agg_code_hits": a02_code_hits,
        "rt_p01_raw_episode_count": len(rt_records),
        "rt_p01_raw_conserved_exact": f"{rt_conserved_ok}/{len(rt_records)}",
        "rt_p01_summary_top_keys": list(rt_summary.keys()),
        "rt_p01_summary_snapshot": rt_summary,
    }

    # --- 3. A03 IC01-D-R1 D05.3 recomputation & causal commit check ---
    a03_wd = BASE / "OMEGA_A03"
    _, r1_diff, _ = run(
        ["git", "diff", "--name-only", "64b98b790916ed7c66b44490b1eb7cf67cdb7d03..c2e3aeaa61abd353c0320789f9a4599e7e72d17c", "--",
         "rounds/gen21-r3/validation/ic01_d/r1/PRE_REGISTRATION_IC01_D_R1.md",
         "rounds/gen21-r3/validation/ic01_d/r1/DEPENDENCY_LOCK_R1.json",
         "rounds/gen21-r3/validation/ic01_d/r1/PREREG_R1_SHA256SUMS",
         "rounds/gen21-r3/validation/ic01_d/r1/src/run_ic01_d_r1_d05_3.py"],
        a03_wd,
    )
    a03_final = json.loads((A03_R1 / "data/ic01_d_r1_final_status.json").read_text(encoding="utf-8"))
    a03_negctrl = json.loads((A03_R1 / "data/checkpoints/phase_d_negative_controls.json").read_text(encoding="utf-8"))
    a03_recomp = json.loads((A03_R1 / "data/ic01_d_r1_d05_3_cost_recomputation.json").read_text(encoding="utf-8"))
    a03_raw_recs = [json.loads(ln) for ln in (A03_R1 / "data/ic01_d_r1_d05_3_episodes_raw.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]

    # Independent offline recomputation of A03's 12 raw episodes!
    a02_recs = [r["a02_record"] for r in a03_raw_recs]
    inproc_recs = [r for r in a02_recs if r["execution_mode"] == "IN_PROCESS"]
    subproc_recs = [r for r in a02_recs if r["execution_mode"] == "SUBPROCESS_ISOLATED"]
    learn_ns = 64_800_000  # 64.8 ms
    inproc_comb_ns = sum(r["combined_cpu_ns"] for r in inproc_recs)
    subproc_meas_ns = sum(r["measured_cpu_ns"] for r in subproc_recs)
    subproc_pmon_ns = sum(r["parent_monitor_cpu_ns"] for r in subproc_recs)
    subproc_comb_ns = sum(r["combined_cpu_ns"] for r in subproc_recs)

    out["a03_ic01_d_r1_audit"] = {
        "prereg_commit": "64b98b790916ed7c66b44490b1eb7cf67cdb7d03",
        "result_commit": "c2e3aeaa61abd353c0320789f9a4599e7e72d17c",
        "prereg_files_zero_diff_in_result_commit": (r1_diff == ""),
        "raw_episodes_count": len(a03_raw_recs),
        "independent_recomputation": {
            "inproc_n": len(inproc_recs),
            "inproc_combined_ms": round(inproc_comb_ns / 1e6, 6),
            "inproc_amortized_ms_per_ep": round((inproc_comb_ns + learn_ns) / len(inproc_recs) / 1e6, 6) if inproc_recs else None,
            "subproc_n": len(subproc_recs),
            "subproc_measured_ms": round(subproc_meas_ns / 1e6, 6),
            "subproc_pmon_ms": round(subproc_pmon_ns / 1e6, 6),
            "subproc_combined_ms": round(subproc_comb_ns / 1e6, 6),
            "subproc_conservation_exact": (subproc_comb_ns == subproc_meas_ns + subproc_pmon_ns),
            "subproc_amortized_combined_ms_per_ep": round((subproc_comb_ns + learn_ns) / len(subproc_recs) / 1e6, 6) if subproc_recs else None,
            "subproc_amortized_child_only_ms_per_ep": round((subproc_meas_ns + learn_ns) / len(subproc_recs) / 1e6, 6) if subproc_recs else None,
        },
        "a03_final_status_keys": list(a03_final.keys()),
        "phase_d_negative_controls": a03_negctrl,
    }

    # --- 4. A04 oracle02 & A05 cpu_p01 ABI/semantics cross-check ---
    a04_abi_fields = json.loads((A04_O2 / "ABI_SEMANTIC_FIELDS.json").read_text(encoding="utf-8"))
    a04_test_summary = json.loads((A04_O2 / "logs/test_oracle02_summary.json").read_text(encoding="utf-8"))
    a04_pre_guard_hits = grep_lines(A04_O2 / "ENGINE_SEMANTIC_CONTRACT_V2.md", r"PRE-A02-GUARD|3af4d90|omega_metering_r3_v1\.1")

    # Check A05 WP01 _eval_binary_on_sigs handling of OMEGA_OP_MOD vs A04 T02 discovery!
    a05_wp01_mod_hits = grep_lines(A05_P01 / "src/lpm_r2_wp01_int_compute.cpp", r"OMEGA_OP_MOD|eval_binary|mod")
    a05_abi_ver_hits = grep_lines(A05_P01 / "include/omega_lpm_r2_cpu_abi_v1.h", r"OMEGA_LPM_ABI|OMEGA_LPM_FEAT|omega_lpm_abi_version|OMEGA_LPM_METERING|OMEGA_LPM_BUDGET_UNBOUNDED|OMEGA_METER_VALID")

    with (A05_P01 / "IMPLEMENTATION_COVERAGE_MATRIX.csv").open("r", encoding="utf-8") as f:
        a05_cov_rows = list(csv.DictReader(f))

    out["a04_a05_cross_audit"] = {
        "a04_commit": "9a207cc89ce61ab82d77eed5d0424c7f20958036",
        "a05_commit": "e6fa285d1791b3968c87aafd30a13d98049502a5",
        "a04_test_summary": a04_test_summary,
        "a04_v2_metering_ref_hits": a04_pre_guard_hits[:15],
        "a04_abi_fields_top_keys": list(a04_abi_fields.keys()),
        "a05_abi_header_key_hits": a05_abi_ver_hits[:30],
        "a05_wp01_mod_hits": a05_wp01_mod_hits[:20],
        "a05_coverage_row_count": len(a05_cov_rows),
        "a05_coverage_status_counts": {},
    }
    for r in a05_cov_rows:
        st = r.get("impl_status") or r.get("status") or "UNKNOWN"
        out["a04_a05_cross_audit"]["a05_coverage_status_counts"][st] = (
            out["a04_a05_cross_audit"]["a05_coverage_status_counts"].get(st, 0) + 1
        )

    (DATA_DIR / "wp02_recomputation_and_audit.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    log_lines = [
        f"[WP02] UTC={utc_now}",
        f"[WP02] A01 T08 lam=0.20: theory={lam_020_theory:.6f} emp={emp_020:.6f} excess=+{emp_020-lam_020_theory:.6f} (+{(emp_020/lam_020_theory-1)*100:.2f}%)",
        f"[WP02] A01 T08 lam=0.35: theory={lam_035_theory:.6f} emp={emp_035:.6f} excess=+{emp_035-lam_035_theory:.6f} (+{(emp_035/lam_035_theory-1)*100:.2f}%)",
        f"[WP02] A02 RT-P01 raw records={len(rt_records)} conserved={rt_conserved_ok}/{len(rt_records)}",
        f"[WP02] A03 D05.3 prereg_zero_diff={r1_diff == ''} raw={len(a03_raw_recs)} inproc_amort={out['a03_ic01_d_r1_audit']['independent_recomputation']['inproc_amortized_ms_per_ep']} subproc_amort_comb={out['a03_ic01_d_r1_audit']['independent_recomputation']['subproc_amortized_combined_ms_per_ep']}",
        f"[WP02] A04 oracle02 tests={a04_test_summary.get('passed')}/{a04_test_summary.get('total')} A05 coverage_rows={len(a05_cov_rows)}",
    ]
    log_text = "\n".join(log_lines) + "\n"
    (LOGS_DIR / "wp02_verify_defects_and_recompute.log").write_text(log_text, encoding="utf-8")
    print(log_text)


if __name__ == "__main__":
    main()
