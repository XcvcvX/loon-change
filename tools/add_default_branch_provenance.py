#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Record the exact R-Store and wool_scripts revisions used by each production build."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


RSTORE_FILES = (
    "Rule/QuanX/Adblock/All/filter/allAdBlock.list",
    "Rule/QuanX/Adblock/All/rewrite/allAdRewrite.conf",
    "Res/Scripts/AntiAd/zhihu.js",
    "Res/Scripts/AntiAd/cntv.js",
    "Res/Scripts/AntiAd/amap.js",
    "Res/Scripts/AntiAd/didi.js",
    "Res/Scripts/AntiAd/jd.js",
    "Res/Scripts/AntiAd/xiaohongshu.js",
    "Res/Scripts/AntiAd/weibo.js",
    "Res/Scripts/AntiAd/smzdm.js",
    "Res/Scripts/AntiAd/rrtv.js",
    "Res/Scripts/AntiAd/soul.js",
    "Res/Scripts/AntiAd/xmly.js",
    "Res/Scripts/AntiAd/dushu365.js",
)
RSTORE_RUNTIME = {
    "Res/Scripts/AntiAd/zhihu.js": "scripts/zhihu/zhihu.js",
    "Res/Scripts/AntiAd/cntv.js": "scripts/cntv/cntv.js",
    "Res/Scripts/AntiAd/amap.js": "scripts/amap/amap.js",
    "Res/Scripts/AntiAd/didi.js": "scripts/didi/didi.js",
    "Res/Scripts/AntiAd/jd.js": "scripts/jingdong/jd.js",
    "Res/Scripts/AntiAd/xiaohongshu.js": "scripts/xiaohongshu/xiaohongshu-rstore.js",
    "Res/Scripts/AntiAd/weibo.js": "scripts/weibo/weibo-rstore.js",
    "Res/Scripts/AntiAd/smzdm.js": "scripts/smzdm/smzdm.js",
    "Res/Scripts/AntiAd/rrtv.js": "scripts/rrtv/rrtv.js",
    "Res/Scripts/AntiAd/soul.js": "scripts/soul/soul.js",
    "Res/Scripts/AntiAd/xmly.js": "scripts/xmly/xmly.js",
    "Res/Scripts/AntiAd/dushu365.js": "scripts/dushu365/dushu365.js",
}
WOOL_FILES = (
    "Scripts/cnftp.js",
    "Scripts/xiaohongshu/xiaohongshu.js",
)
WOOL_RUNTIME = {
    "Scripts/cnftp.js": "scripts/cnftp/cnftp.js",
    "Scripts/xiaohongshu/xiaohongshu.js": "scripts/xiaohongshu/xiaohongshu.js",
}


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def git_blob_sha1(data: bytes) -> str:
    header = ("blob %d\\0" % len(data)).encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def build_source_record(
    repo: Path,
    commit: str,
    repository_url: str,
    tracked_paths: tuple[str, ...],
    runtime_map: dict[str, str],
    local_root: Path,
) -> dict[str, Any]:
    repo = repo.resolve()
    local_root = local_root.resolve()
    if not commit or git(repo, "rev-parse", "HEAD") != commit:
        raise ValueError(f"{repository_url}: checkout HEAD does not match supplied commit")

    inputs = []
    runtime_assets = []
    for upstream_path in tracked_paths:
        upstream_file = repo / upstream_path
        if not upstream_file.is_file():
            raise ValueError(f"{repository_url}@{commit}: tracked upstream file missing: {upstream_path}")
        upstream_bytes = upstream_file.read_bytes()
        input_record = {
            "upstream_path": upstream_path,
            "upstream_git_blob_sha1": git(repo, "rev-parse", f"{commit}:{upstream_path}"),
            "upstream_bytes": len(upstream_bytes),
        }
        local_path = runtime_map.get(upstream_path)
        if local_path:
            local_file = local_root / local_path
            if not local_file.is_file():
                raise ValueError(f"optimized runtime asset missing: {local_path}")
            local_bytes = local_file.read_bytes()
            runtime_assets.append({
                **input_record,
                "local_path": local_path,
                "local_bytes": len(local_bytes),
                "local_sha256": hashlib.sha256(local_bytes).hexdigest(),
                "local_git_blob_sha1": git_blob_sha1(local_bytes),
            })
        else:
            inputs.append(input_record)

    return {
        "upstream_repository": repository_url,
        "upstream_commit": commit,
        "upstream_default_branch": "main",
        "update_policy": "clone current default branch and record exact commit for every production build",
        "source_file_count": len(tracked_paths),
        "source_files": inputs,
        "runtime_asset_count": len(runtime_assets),
        "runtime_assets": runtime_assets,
    }


def update_report(
    report_path: Path,
    rstore_repo: Path,
    rstore_commit: str,
    wool_repo: Path,
    wool_commit: str,
    local_root: Path,
) -> dict[str, Any]:
    report_path = Path(report_path)
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
    if not isinstance(report, dict):
        raise ValueError("source-report.json must be a JSON object")
    report["R-Store"] = build_source_record(
        rstore_repo, rstore_commit, "https://github.com/zirawell/R-Store",
        RSTORE_FILES, RSTORE_RUNTIME, local_root,
    )
    report["wool_scripts"] = build_source_record(
        wool_repo, wool_commit, "https://github.com/fmz200/wool_scripts",
        WOOL_FILES, WOOL_RUNTIME, local_root,
    )
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path("source-report.json"))
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--rstore-repo", type=Path, required=True)
    parser.add_argument("--rstore-commit", required=True)
    parser.add_argument("--wool-repo", type=Path, required=True)
    parser.add_argument("--wool-commit", required=True)
    args = parser.parse_args()
    try:
        report = update_report(
            args.report, args.rstore_repo, args.rstore_commit,
            args.wool_repo, args.wool_commit, args.repo_root,
        )
    except (OSError, ValueError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        parser.exit(2, f"upstream provenance failed: {exc}\\n")
    for name in ("R-Store", "wool_scripts"):
        source = report[name]
        print(f"{name}: {source['upstream_commit']} ({source['source_file_count']} sources, {source['runtime_asset_count']} optimized assets)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
