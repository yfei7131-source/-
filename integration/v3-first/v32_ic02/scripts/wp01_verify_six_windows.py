#!/usr/bin/env python3
"""WP01 Six-Window Delivery Integrity & Zero-Drift Audit Script (V3.2-IC02).

Strictly read-only against A01-A05, main, and historical frozen sources.
NEVER reads blind prompt/label file contents (hashes/blobs only).
"""

import csv
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

BASE = Path("/mnt/d/ai新架构及算力硬件开发")
A06_WD = BASE / "OMEGA_A06"
OUT_ROOT = A06_WD / "integration/v3-first/v32_ic02"
DATA_DIR = OUT_ROOT / "data"
LOGS_DIR = OUT_ROOT / "logs"

MAIN_SHA = "ce279d2560811275d3dceede29020d95a53fccff"
HIST_ARCHIVE_SHA = "d487f1d1a5e7c9c50b16d22563711aa1fb4defff"
SPLIT_DECISION_SHA = "56b43e469bd6a90128788da15010128c9bc524a2"
OMEGA_H_REPO_MAIN_SHA = "1e325bfad87facb5623cbe9198aa8f465bf3b8c3"
A03_FROZEN_STAGE1_SHA = "55dd9adbd71fe36fa02d444ad22b7577d60adb0c"

EXPECTED_WINDOWS = {
    "A01": {
        "worktree": "OMEGA_A01",
        "branch": "agy/v3-a01-mechanism",
        "owned_prefix": "rounds/gen21-r3/mechanism/",
        "expected_sha": "7d87fdbf45b62a699da7ef2fefbba1e290d52f9f",
        "prev_v31_sha": "eb46feccbac7dcef551060aa72bdd08a3b2da8d7",
    },
    "A02": {
        "worktree": "OMEGA_A02",
        "branch": "agy/v3-a02-metering",
        "owned_prefix": "rounds/gen21-r3/metering/",
        "expected_sha": "64ddfc6ac5c76053573ad8b34ebca071222f3c40",
        "prev_v31_sha": "3af4d9027465843081bcf205e14ac95c87e32b86",
    },
    "A03": {
        "worktree": "OMEGA_A03",
        "branch": "agy/v3-a03-validation",
        "owned_prefix": "rounds/gen21-r3/validation/",
        "expected_sha": "c2e3aeaa61abd353c0320789f9a4599e7e72d17c",
        "prev_v31_sha": "3c967bc13f3d00d35163eed3142502be16b03d48",
    },
    "A04": {
        "worktree": "OMEGA_A04",
        "branch": "agy/v3-a04-oracle",
        "owned_prefix": "hardware/h00-03-r3-v2/",
        "expected_sha": "9a207cc89ce61ab82d77eed5d0424c7f20958036",
        "prev_v31_sha": "1e887d6067ce15e8c1e779c22e7234fdf363579f",
    },
    "A05": {
        "worktree": "OMEGA_A05",
        "branch": "agy/v3-a05-workload",
        "owned_prefix": "hardware/h00-lpm-r2-workload/",
        "expected_sha": "e6fa285d1791b3968c87aafd30a13d98049502a5",
        "prev_v31_sha": "b7180967b8f5fb022560109bff050d69041d5249",
    },
    "A06": {
        "worktree": "OMEGA_A06",
        "branch": "agy/v3-a06-integration",
        "owned_prefix": "integration/v3-first/",
        "expected_sha": "4e6cda4af0e1e6074045d4b11a3e61d4a0e14da5",
        "prev_v31_sha": "7994c5777958af55c405fd904ca4a206ad605a8f",
    },
}

A03_FROZEN_4_BLOBS = {
    "rounds/gen21-r3/validation/PRE_REGISTRATION.md": "9a118d18c1beb60ded293e1ed62ea169bee83284",
    "rounds/gen21-r3/validation/src/audit_a02_metering.py": "23d88a7105e8879b328e24b1eb27e5e7f800c8b5",
    "rounds/gen21-r3/validation/src/blind_suite_r3.py": "e423787d23d37685110cfd5003c2a25e3cad6609",
    "rounds/gen21-r3/validation/src/analyze_r3_results.py": "4cb23cb9370c681f8d8301a389fc927de4c12bc6",
}

FROZEN_KEY_SOURCES = [
    "rounds/gen21-r2/src/omega_lpm_r2.py",
    "rounds/gen21-r2/src/resource_guard_r2.py",
    "rounds/gen18/src/omega_uqm_gen18.py",
    "rounds/gen18/src/resource_guard_gen18.py",
]

FROZEN_DIRS = [
    "rounds/gen21-r2",
    "rounds/gen20",
    "rounds/gen18",
    "hardware/h00-03-r3",
    "hardware/h00-03-r3-v1",
]


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def run_bytes(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True)
    return r.returncode, r.stdout


def ls_tree_map(cwd, ref, subpath):
    rc, out, _ = run(["git", "ls-tree", "-r", ref, subpath], cwd)
    if rc != 0 or not out:
        return {}
    res = {}
    for ln in out.splitlines():
        meta, path = ln.split("\t", 1)
        _, _, blob = meta.split()
        res[path] = blob
    return res


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    utc_now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = {
        "schema_version": "omega_v32_ic02_wp01_audit_v1",
        "audited_utc": utc_now,
        "baselines": {
            "main": MAIN_SHA,
            "historical_archive": HIST_ARCHIVE_SHA,
            "split_decision_commit": SPLIT_DECISION_SHA,
            "omega_h_repo_main": OMEGA_H_REPO_MAIN_SHA,
        },
        "windows": {},
        "a03_frozen_4_check": {},
        "frozen_sources_cross_window": {},
        "extra_coord_and_delivery_inventory": {},
        "totals": {},
    }

    integrity_rows = []
    total_files_checked = 0
    total_blob_matched = 0
    total_sha_entries_ok = 0
    total_sha_entries_all = 0
    all_windows_match_expected = True
    all_oob_zero = True
    all_frozen_zero_drift = True

    for win_id, cfg in EXPECTED_WINDOWS.items():
        wd = BASE / cfg["worktree"]
        branch = cfg["branch"]
        remote_ref = f"origin/{branch}"
        owned = cfg["owned_prefix"]
        exp_sha = cfg["expected_sha"]

        _, actual_branch, _ = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], wd)
        _, local_head, _ = run(["git", "rev-parse", "HEAD"], wd)
        rc_rem, remote_head, _ = run(["git", "rev-parse", remote_ref], wd)
        _, porcelain, _ = run(["git", "status", "--porcelain", "-uall"], wd)
        rc_anc_main, _, _ = run(["git", "merge-base", "--is-ancestor", MAIN_SHA, local_head], wd)
        rc_anc_prev, _, _ = run(["git", "merge-base", "--is-ancestor", cfg["prev_v31_sha"], local_head], wd)

        # For A06 itself, porcelain may contain v32_ic02/ being built right now; separate that cleanly
        dirty_lines = [ln for ln in porcelain.splitlines() if ln.strip()]
        if win_id == "A06":
            non_ic02_dirty = [ln for ln in dirty_lines if "integration/v3-first/v32_ic02/" not in ln]
        else:
            non_ic02_dirty = dirty_lines

        # Commit chain from main
        _, log_raw, _ = run(["git", "log", "--format=%H|%P|%ai|%an|%s", f"{MAIN_SHA}..{exp_sha}"], wd)
        chain = [
            dict(zip(["sha", "parents", "date", "author", "subject"], ln.split("|", 4)))
            for ln in log_raw.splitlines() if ln
        ]

        # Diff vs main and vs prev_v31
        _, diff_main_raw, _ = run(["git", "diff", "--name-only", f"{MAIN_SHA}..{exp_sha}"], wd)
        diff_main = [p for p in diff_main_raw.splitlines() if p.strip()]
        oob = [p for p in diff_main if not p.startswith(owned)]
        if oob:
            all_oob_zero = False

        _, diff_v31_raw, _ = run(["git", "diff", "--name-status", f"{cfg['prev_v31_sha']}..{exp_sha}"], wd)
        diff_v31 = [p for p in diff_v31_raw.splitlines() if p.strip()]

        # Compare every changed file (vs main) between local commit, remote commit, and disk
        local_blobs = ls_tree_map(wd, exp_sha, owned.rstrip("/"))
        remote_blobs = ls_tree_map(wd, remote_ref, owned.rstrip("/")) if rc_rem == 0 else {}

        # Verify every file in diff_main
        win_blob_ok = 0
        win_disk_ok = 0
        manifests_found = []
        v32_new_files = []

        v31_changed_paths = set()
        for ln in diff_v31:
            parts = ln.split("\t")
            if len(parts) >= 2:
                v31_changed_paths.add(parts[-1])

        for rel in sorted(diff_main):
            total_files_checked += 1
            lb = local_blobs.get(rel, "")
            rb = remote_blobs.get(rel, "")
            blob_match = (lb != "" and lb == rb)
            if blob_match:
                win_blob_ok += 1
                total_blob_matched += 1

            # Hash from committed remote blob (safe, never reads blind text into stdout)
            rc_cb, cbytes = run_bytes(["git", "cat-file", "blob", lb], wd)
            blob_sha256 = hashlib.sha256(cbytes).hexdigest() if rc_cb == 0 else ""

            disk_path = wd / rel
            disk_match = False
            disk_bytes_len = 0
            if disk_path.exists():
                dbytes = disk_path.read_bytes()
                disk_bytes_len = len(dbytes)
                disk_match = (hashlib.sha256(dbytes).hexdigest() == blob_sha256)
                if disk_match:
                    win_disk_ok += 1

            is_v32_delta = rel in v31_changed_paths
            if is_v32_delta:
                v32_new_files.append(rel)

            is_blind_protected = rel.endswith("blind_suite_r3.py") or rel.endswith("analyze_r3_results.py")
            if Path(rel).name.endswith("SHA256SUMS"):
                manifests_found.append(rel)

            integrity_rows.append({
                "window": win_id,
                "branch": branch,
                "commit_sha": exp_sha,
                "artifact_class": "OFFICIAL_ENGINEERING_FILE",
                "v32_delta": "true" if is_v32_delta else "false",
                "rel_path": rel,
                "bytes": disk_bytes_len,
                "sha256": blob_sha256,
                "local_git_blob": lb,
                "remote_git_blob": rb,
                "blob_match": "MATCH" if blob_match else "MISMATCH",
                "disk_match": "MATCH" if disk_match else "MISMATCH",
                "blind_hash_only": "true" if is_blind_protected else "false",
            })

        # Verify all SHA256SUMS / PREREG_SHA256SUMS manifests under owned_prefix
        manifest_checks = []
        for mrel in sorted(manifests_found):
            mp = wd / mrel
            rc_m, out_m, err_m = run(["sha256sum", "-c", mp.name], mp.parent)
            lines = [ln for ln in out_m.splitlines() if ln.strip()]
            ok_cnt = sum(1 for ln in lines if ln.endswith(": OK"))
            total_sha_entries_ok += ok_cnt
            total_sha_entries_all += len(lines)
            manifest_checks.append({
                "manifest": mrel,
                "exit_code": rc_m,
                "ok": ok_cnt,
                "total": len(lines),
                "stderr": err_m,
            })

        # Historical frozen dirs zero drift check on this branch
        _, frozen_diff_raw, _ = run(["git", "diff", "--name-only", f"{MAIN_SHA}..{exp_sha}", "--"] + FROZEN_DIRS, wd)
        frozen_diff = [p for p in frozen_diff_raw.splitlines() if p.strip()]
        if frozen_diff:
            all_frozen_zero_drift = False

        head_match = (local_head == exp_sha and remote_head == exp_sha and actual_branch == branch)
        if not head_match:
            all_windows_match_expected = False

        report["windows"][win_id] = {
            "branch": branch,
            "actual_branch": actual_branch,
            "expected_sha": exp_sha,
            "local_head": local_head,
            "remote_head": remote_head,
            "head_and_remote_match": head_match,
            "prev_v31_sha": cfg["prev_v31_sha"],
            "descends_from_main": rc_anc_main == 0,
            "descends_from_prev_v31": rc_anc_prev == 0,
            "commits_ahead_of_main": len(chain),
            "commit_chain": chain,
            "non_ic02_dirty_count": len(non_ic02_dirty),
            "non_ic02_dirty_sample": non_ic02_dirty[:10],
            "diff_since_main_count": len(diff_main),
            "v32_delta_file_count": len(v32_new_files),
            "v32_delta_files": v32_new_files,
            "oob_files": oob,
            "blob_match_count": win_blob_ok,
            "disk_match_count": win_disk_ok,
            "manifest_checks": manifest_checks,
            "frozen_dirs_diff_vs_main": frozen_diff,
        }

    # Check A03 Stage-1 frozen 4 blobs against A03 HEAD c2e3aeaa
    a03_wd = BASE / "OMEGA_A03"
    a03_sha = EXPECTED_WINDOWS["A03"]["expected_sha"]
    a03_frozen_res = {}
    for rel, exp_blob in A03_FROZEN_4_BLOBS.items():
        _, cur_blob, _ = run(["git", "rev-parse", f"{a03_sha}:{rel}"], a03_wd)
        _, st1_blob, _ = run(["git", "rev-parse", f"{A03_FROZEN_STAGE1_SHA}:{rel}"], a03_wd)
        a03_frozen_res[rel] = {
            "expected_blob": exp_blob,
            "stage1_55dd9ad_blob": st1_blob,
            "current_c2e3aeaa_blob": cur_blob,
            "match": (cur_blob == exp_blob and st1_blob == exp_blob),
            "blind_content_unread": True,
        }
    report["a03_frozen_4_check"] = a03_frozen_res

    # Cross-window frozen key source verification (exact main commit blob & SHA256 across all 6 branches)
    for rel in FROZEN_KEY_SOURCES:
        _, main_blob, _ = run(["git", "rev-parse", f"{MAIN_SHA}:{rel}"], A06_WD)
        _, main_bytes = run_bytes(["git", "cat-file", "blob", main_blob], A06_WD)
        main_sha = hashlib.sha256(main_bytes).hexdigest()
        per_win = {}
        all_ok = True
        for win_id, cfg in EXPECTED_WINDOWS.items():
            wd = BASE / cfg["worktree"]
            _, wb, _ = run(["git", "rev-parse", f"{cfg['expected_sha']}:{rel}"], wd)
            disk_sha = hashlib.sha256((wd / rel).read_bytes()).hexdigest()
            ok = (wb == main_blob and disk_sha == main_sha)
            per_win[win_id] = ok
            if not ok:
                all_ok = False
        report["frozen_sources_cross_window"][rel] = {
            "main_sha256": main_sha,
            "main_git_blob": main_blob,
            "all_6_branches_and_disks_match_main": all_ok,
            "per_window": per_win,
        }
        if not all_ok:
            all_frozen_zero_drift = False

    # Also verify rounds/gen21-r2/SHA256SUMS (27/27) on A06
    rc_r2, out_r2, _ = run(["sha256sum", "-c", "SHA256SUMS"], A06_WD / "rounds/gen21-r2")
    r2_ok = sum(1 for ln in out_r2.splitlines() if ln.endswith(": OK"))
    report["gen21_r2_manifest_check"] = {"exit_code": rc_r2, "ok": r2_ok, "total": len(out_r2.splitlines())}

    # Inventory extra coordination files & local delivery metadata (outside worktrees)
    coord_d = BASE / "_omega_v3_coord"
    coord_files = sorted(str(p.relative_to(BASE).as_posix()) for p in coord_d.rglob("*") if p.is_file()) if coord_d.exists() else []
    delivery_dir = BASE / "DELIVERY"
    delivery_files = sorted(str(p.relative_to(BASE).as_posix()) for p in delivery_dir.rglob("*") if p.is_file()) if delivery_dir.exists() else []
    root_zips = sorted(p.name for p in BASE.glob("*.zip"))
    report["extra_coord_and_delivery_inventory"] = {
        "coord_mirror_files_count": len(coord_files),
        "coord_mirror_files": coord_files,
        "delivery_dir_files_count": len(delivery_files),
        "delivery_dir_files": delivery_files,
        "root_historical_zips": root_zips,
    }

    # Verify split decision commit & file
    rc_sd, sd_blob, _ = run(["git", "rev-parse", f"{SPLIT_DECISION_SHA}:management/PROJECT_SPLIT_DECISION_2026-12-05.md"], A06_WD)
    _, sd_bytes = run_bytes(["git", "cat-file", "blob", sd_blob], A06_WD) if rc_sd == 0 else (1, b"")
    report["split_decision_doc"] = {
        "commit": SPLIT_DECISION_SHA,
        "path": "management/PROJECT_SPLIT_DECISION_2026-12-05.md",
        "exists": rc_sd == 0,
        "git_blob": sd_blob,
        "bytes": len(sd_bytes),
        "sha256": hashlib.sha256(sd_bytes).hexdigest() if rc_sd == 0 else "",
    }

    report["totals"] = {
        "all_6_windows_head_and_remote_match": all_windows_match_expected,
        "all_6_windows_zero_oob": all_oob_zero,
        "all_frozen_sources_zero_drift": all_frozen_zero_drift,
        "total_official_files_checked_across_6_branches": total_files_checked,
        "total_remote_blob_matched": total_blob_matched,
        "total_sha256sums_entries_ok": total_sha_entries_ok,
        "total_sha256sums_entries_all": total_sha_entries_all,
        "wp01_delivery_integrity_verdict": (
            "PASS"
            if (
                all_windows_match_expected
                and all_oob_zero
                and all_frozen_zero_drift
                and total_blob_matched == total_files_checked
                and total_sha_entries_ok == total_sha_entries_all
                and all(v["match"] for v in a03_frozen_res.values())
            )
            else "FAIL_OR_PARTIAL"
        ),
    }

    # Write structured outputs
    (DATA_DIR / "wp01_audit_results.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    csv_fields = [
        "window", "branch", "commit_sha", "artifact_class", "v32_delta", "rel_path",
        "bytes", "sha256", "local_git_blob", "remote_git_blob", "blob_match", "disk_match", "blind_hash_only",
    ]
    with (OUT_ROOT / "DELIVERY_INTEGRITY_MATRIX.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=csv_fields)
        w.writeheader()
        w.writerows(integrity_rows)
        # Append explicit classification rows for extra coord & local delivery metadata
        for rel in coord_files:
            p = BASE / rel
            b = p.read_bytes()
            w.writerow({
                "window": "SHARED_COORD",
                "branch": "NON_GIT_COORD_MIRROR",
                "commit_sha": "N/A",
                "artifact_class": "EXTRA_COORD_FILE",
                "v32_delta": "false",
                "rel_path": rel,
                "bytes": len(b),
                "sha256": hashlib.sha256(b).hexdigest(),
                "local_git_blob": "N/A",
                "remote_git_blob": "N/A",
                "blob_match": "N/A_NON_GIT",
                "disk_match": "PRESENT",
                "blind_hash_only": "false",
            })
        for rel in delivery_files:
            p = BASE / rel
            b = p.read_bytes()
            w.writerow({
                "window": "LOCAL_DELIVERY",
                "branch": "NON_GIT_DELIVERY_DIR",
                "commit_sha": "N/A",
                "artifact_class": "LOCAL_DELIVERY_METADATA",
                "v32_delta": "true",
                "rel_path": rel,
                "bytes": len(b),
                "sha256": hashlib.sha256(b).hexdigest(),
                "local_git_blob": "N/A",
                "remote_git_blob": "N/A",
                "blob_match": "N/A_NON_GIT",
                "disk_match": "PRESENT",
                "blind_hash_only": "false",
            })

    summary_lines = [
        f"[WP01] UTC={utc_now}",
        f"[WP01] VERDICT={report['totals']['wp01_delivery_integrity_verdict']}",
        f"[WP01] 6_WINDOWS_MATCH={all_windows_match_expected} ZERO_OOB={all_oob_zero} FROZEN_ZERO_DRIFT={all_frozen_zero_drift}",
        f"[WP01] OFFICIAL_FILES={total_blob_matched}/{total_files_checked} REMOTE_BLOB_MATCH",
        f"[WP01] SHA256SUMS_MANIFESTS={total_sha_entries_ok}/{total_sha_entries_all} OK",
        f"[WP01] GEN21_R2_FROZEN={r2_ok}/{len(out_r2.splitlines())} OK",
        f"[WP01] COORD_FILES={len(coord_files)} DELIVERY_FILES={len(delivery_files)}",
    ]
    for wid, winfo in report["windows"].items():
        summary_lines.append(
            f"  - {wid} ({winfo['branch']}): HEAD={winfo['local_head'][:7]} REMOTE={winfo['remote_head'][:7]} "
            f"match={winfo['head_and_remote_match']} commits={winfo['commits_ahead_of_main']} "
            f"files={winfo['blob_match_count']}/{winfo['diff_since_main_count']} v32_delta={winfo['v32_delta_file_count']} "
            f"oob={len(winfo['oob_files'])} dirty={winfo['non_ic02_dirty_count']} "
            f"manifests={[(m['manifest'], m['ok'], m['total']) for m in winfo['manifest_checks']]}"
        )
    log_text = "\n".join(summary_lines) + "\n"
    (LOGS_DIR / "wp01_verify_six_windows.log").write_text(log_text, encoding="utf-8")
    print(log_text)


if __name__ == "__main__":
    main()
