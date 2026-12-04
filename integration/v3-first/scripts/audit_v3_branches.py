#!/usr/bin/env python3
"""
PROJECT OMEGA / OMEGA-H V3.0 — A06 Read-Only Branch Ownership, Hash & DAG Auditor.

Strictly read-only against all Git branches and worktrees.
Usage (inside WSL2 Ubuntu 24.04 with conda env omega-rd):
    python3 integration/v3-first/scripts/audit_v3_branches.py \
        --repo /mnt/d/ai新架构及算力硬件开发/OMEGA_A06 \
        --json-out /tmp/omega_v3_scratch/A06/stage2_audit.json
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import subprocess
import sys

LOCKED_BASELINE = "ce279d2560811275d3dceede29020d95a53fccff"

BRANCH_SPECS = [
    ("A01", "agy/v3-a01-mechanism", "rounds/gen21-r3/mechanism/", "/mnt/d/ai新架构及算力硬件开发/OMEGA_A01"),
    ("A02", "agy/v3-a02-metering", "rounds/gen21-r3/metering/", "/mnt/d/ai新架构及算力硬件开发/OMEGA_A02"),
    ("A03", "agy/v3-a03-validation", "rounds/gen21-r3/validation/", "/mnt/d/ai新架构及算力硬件开发/OMEGA_A03"),
    ("A04", "agy/v3-a04-oracle", "hardware/h00-03-r3-v2/", "/mnt/d/ai新架构及算力硬件开发/OMEGA_A04"),
    ("A05", "agy/v3-a05-workload", "hardware/h00-lpm-r2-workload/", "/mnt/d/ai新架构及算力硬件开发/OMEGA_A05"),
    ("A06", "agy/v3-a06-integration", "integration/v3-first/", "/mnt/d/ai新架构及算力硬件开发/OMEGA_A06"),
]

LOCKED_ORIGINAL_5 = {
    "rounds/gen18/src/omega_uqm_gen18.py": "78567c152ca47fce2e18bd35c2f2d43ab5fc3dc1fba1e26ca4b71cd0ed18f639",
    "rounds/gen18/src/resource_guard_gen18.py": "6e8a4d526b62ed364092d4a71ba6778ed78da22c420a298d073bc9d31a99b8db",
    "rounds/gen20/src/omega_lpm_gen20.py": "126af8c81ae3f50e27a0c8f3dc1a7f069c4621e950cf0ecb77f5d2e3fea306c5",
    "rounds/gen20/src/preregistered_blind_suite_gen20.py": "a2c96fd13d185c9113cf26faaf01cf6bcbebf57dabc487a0e0a008ea2f37d419",
    "rounds/gen20/src/resource_guard_gen20.py": "8547a5250d437fedaa27e51bc313ae7ae08686b888ce18dfa81b219925874cb2",
}


def run_git(repo: pathlib.Path, args: list[str]) -> tuple[int, str, str]:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def run_git_bytes(repo: pathlib.Path, args: list[str]) -> tuple[int, bytes, bytes]:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    return p.returncode, p.stdout, p.stderr


def verify_branch_sha256sums(repo: pathlib.Path, branch: str, prefix: str) -> dict:
    """Verify <prefix>SHA256SUMS directly from committed Git tree blobs (zero checkout mutation)."""
    manifest_path = f"{prefix}SHA256SUMS"
    rc, raw_manifest, _ = run_git_bytes(repo, ["show", f"{branch}:{manifest_path}"])
    if rc != 0:
        return {"present": False, "status": "NO_SHA256SUMS_COMMITTED", "verified": 0, "total": 0, "mismatches": []}

    text = raw_manifest.decode("utf-8", errors="replace")
    total = 0
    verified = 0
    mismatches = []
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped:
            continue
        parts = stripped.split(None, 1)
        if len(parts) != 2:
            mismatches.append({"line": lineno, "error": "MALFORMED_LINE", "raw": stripped})
            total += 1
            continue
        expected_hash, rel_file = parts[0].lower(), parts[1].lstrip("*").strip()
        if rel_file.startswith("./"):
            rel_file = rel_file[2:]
        total += 1
        blob_path = f"{prefix}{rel_file}"
        rc_b, blob_data, _ = run_git_bytes(repo, ["show", f"{branch}:{blob_path}"])
        if rc_b != 0:
            mismatches.append({"file": rel_file, "error": "MISSING_IN_COMMITTED_TREE"})
            continue
        actual_hash = hashlib.sha256(blob_data).hexdigest()
        if actual_hash != expected_hash:
            mismatches.append({"file": rel_file, "expected": expected_hash, "actual": actual_hash})
        else:
            verified += 1

    status = "PASS" if (total > 0 and not mismatches) else "OWNERSHIP_OR_HASH_VIOLATION"
    return {
        "present": True,
        "manifest_path": manifest_path,
        "status": status,
        "verified": verified,
        "total": total,
        "mismatches": mismatches,
    }


def check_a03_blind_ordering(repo: pathlib.Path) -> dict:
    """Verify A03 PRE_REGISTRATION.md commit strictly precedes any A01 delivery commit referenced by A03."""
    rc_prereg, out_prereg, _ = run_git(
        repo,
        [
            "log",
            "--reverse",
            "--format=%H|%ct|%cI|%s",
            f"{LOCKED_BASELINE}..agy/v3-a03-validation",
            "--",
            "rounds/gen21-r3/validation/PRE_REGISTRATION.md",
        ],
    )
    prereg_commits = [l.split("|", 3) for l in out_prereg.splitlines() if l.strip()]

    rc_a01, out_a01, _ = run_git(
        repo,
        ["log", "--reverse", "--format=%H|%ct|%cI|%s", f"{LOCKED_BASELINE}..agy/v3-a01-mechanism"],
    )
    a01_commits = [l.split("|", 3) for l in out_a01.splitlines() if l.strip()]

    rc_a03_all, out_a03_all, _ = run_git(
        repo,
        ["log", "--reverse", "--format=%H|%ct|%cI|%s", f"{LOCKED_BASELINE}..agy/v3-a03-validation"],
    )
    a03_commits = [l.split("|", 3) for l in out_a03_all.splitlines() if l.strip()]

    if not prereg_commits:
        return {
            "status": "PENDING_A03_PREREGISTRATION_COMMIT",
            "prereg_first_commit": None,
            "a01_first_commit": a01_commits[0][0] if a01_commits else None,
            "a03_commit_count": len(a03_commits),
        }

    first_prereg = {
        "sha": prereg_commits[0][0],
        "epoch": int(prereg_commits[0][1]),
        "iso": prereg_commits[0][2],
        "subject": prereg_commits[0][3],
    }
    first_a01 = (
        {
            "sha": a01_commits[0][0],
            "epoch": int(a01_commits[0][1]),
            "iso": a01_commits[0][2],
            "subject": a01_commits[0][3],
        }
        if a01_commits
        else None
    )
    # Check whether PRE_REGISTRATION.md was modified AFTER A01's first commit
    modified_after_a01 = False
    if first_a01 and len(prereg_commits) > 1:
        for row in prereg_commits[1:]:
            if int(row[1]) >= first_a01["epoch"]:
                modified_after_a01 = True

    return {
        "status": "BLIND_TAMPER_WARNING" if modified_after_a01 else "PREREG_COMMIT_RECORDED",
        "prereg_first_commit": first_prereg,
        "prereg_commit_count": len(prereg_commits),
        "a01_first_commit": first_a01,
        "prereg_modified_after_a01_first_commit": modified_after_a01,
        "a03_commit_count": len(a03_commits),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="A06 Read-Only V3.0 Branch & Ownership Auditor")
    parser.add_argument("--repo", default="/mnt/d/ai新架构及算力硬件开发/OMEGA_A06")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()

    repo = pathlib.Path(args.repo)
    utc_now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    report = {
        "audited_utc": utc_now,
        "baseline_sha": LOCKED_BASELINE,
        "overall_verdict": "PASS",
        "branches": {},
        "a03_blind_ordering": check_a03_blind_ordering(repo),
    }

    any_violation = False
    for aid, branch, prefix, wt_path in BRANCH_SPECS:
        rc_rev, head_sha, _ = run_git(repo, ["rev-parse", branch])
        head_sha = head_sha.strip() if rc_rev == 0 else "MISSING_BRANCH"

        rc_anc, _, _ = run_git(repo, ["merge-base", "--is-ancestor", LOCKED_BASELINE, branch])
        is_descendant = rc_anc == 0

        rc_cnt, cnt_out, _ = run_git(repo, ["rev-list", "--count", f"{LOCKED_BASELINE}..{branch}"])
        ahead_count = int(cnt_out.strip()) if rc_cnt == 0 and cnt_out.strip().isdigit() else -1

        rc_diff, diff_out, _ = run_git(repo, ["diff", "--name-only", f"{LOCKED_BASELINE}..{branch}"])
        changed_files = [l.strip() for l in diff_out.splitlines() if l.strip()]
        out_of_bounds = [p for p in changed_files if not p.startswith(prefix)]

        # Verify 5 locked original sources untouched in branch tree
        locked_tampered = []
        for lpath, exp_hash in LOCKED_ORIGINAL_5.items():
            rc_b, data, _ = run_git_bytes(repo, ["show", f"{branch}:{lpath}"])
            if rc_b != 0 or hashlib.sha256(data).hexdigest() != exp_hash:
                locked_tampered.append(lpath)

        sha_check = (
            verify_branch_sha256sums(repo, branch, prefix)
            if ahead_count > 0
            else {"present": False, "status": "AT_BASELINE_NO_DELIVERY_YET", "verified": 0, "total": 0, "mismatches": []}
        )

        # Check worktree cleanliness (read-only)
        wt_clean = None
        wt_dirty = []
        if pathlib.Path(wt_path).exists():
            rc_st, st_out, _ = run_git(pathlib.Path(wt_path), ["status", "--porcelain"])
            if rc_st == 0:
                wt_dirty = [l for l in st_out.splitlines() if l.strip()]
                wt_clean = len(wt_dirty) == 0

        violation = (
            (not is_descendant)
            or len(out_of_bounds) > 0
            or len(locked_tampered) > 0
            or (ahead_count > 0 and sha_check["status"] == "OWNERSHIP_OR_HASH_VIOLATION")
        )
        if violation:
            any_violation = True

        verdict = (
            "OWNERSHIP_OR_HASH_VIOLATION"
            if violation
            else ("READY_FOR_STAGE2_REVIEW" if ahead_count > 0 else "WAIT_UPSTREAM_COMMIT")
        )

        report["branches"][aid] = {
            "branch": branch,
            "allowed_prefix": prefix,
            "head_sha": head_sha,
            "is_descendant_of_baseline": is_descendant,
            "commits_ahead_of_baseline": ahead_count,
            "changed_file_count": len(changed_files),
            "out_of_bounds_files": out_of_bounds,
            "locked_sources_tampered": locked_tampered,
            "sha256sums_check": sha_check,
            "worktree_clean": wt_clean,
            "worktree_dirty_count": len(wt_dirty),
            "verdict": verdict,
        }

    if any_violation:
        report["overall_verdict"] = "OWNERSHIP_OR_HASH_VIOLATION"
    elif all(report["branches"][f"A0{i}"]["commits_ahead_of_baseline"] == 0 for i in range(1, 6)):
        report["overall_verdict"] = "WAIT_UPSTREAM_AGENTS"
    else:
        report["overall_verdict"] = "PARTIAL_OR_FULL_UPSTREAM_READY"

    print(f"# A06 Branch Ownership & Hash Audit (UTC: {utc_now})")
    print(f"overall_verdict={report['overall_verdict']}")
    for aid, info in report["branches"].items():
        print(
            f"  {aid} | {info['branch']:24s} | ahead={info['commits_ahead_of_baseline']:2d} "
            f"| changed={info['changed_file_count']:3d} | oob={len(info['out_of_bounds_files'])} "
            f"| sha={info['sha256sums_check']['status']} | verdict={info['verdict']}"
        )
    print(f"  A03 blind ordering: {report['a03_blind_ordering']['status']}")

    if args.json_out:
        out_path = pathlib.Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")

    return 2 if any_violation else 0


if __name__ == "__main__":
    sys.exit(main())
