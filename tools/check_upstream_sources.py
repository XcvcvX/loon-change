#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Non-destructive upstream revision watcher for loon-change."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
API_ROOT = "https://api.github.com"


class GitHubApiError(RuntimeError):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def github_get_json(url: str) -> dict[str, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "loon-change-upstream-source-watch",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:500]
        raise GitHubApiError(exc.code, detail or str(exc)) from exc
    except urllib.error.URLError as exc:
        raise GitHubApiError(0, str(exc.reason)) from exc
    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GitHubApiError(0, "GitHub API returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise GitHubApiError(0, "GitHub API response is not an object")
    return data


def git_blob_sha1(data: bytes) -> str:
    header = ("blob %d\0" % len(data)).encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def local_file_info(root: Path, path: str) -> dict[str, Any]:
    target = root / path
    if not target.is_file():
        return {"path": path, "exists": False}
    data = target.read_bytes()
    return {
        "path": path,
        "exists": True,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "git_blob_sha1": git_blob_sha1(data),
    }


def _tree_index(tree: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        item["path"]: item
        for item in tree.get("tree", [])
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }


def _romeo_paths(root: Path) -> list[str]:
    data = json.loads((root / "romeo_resource_map.json").read_text(encoding="utf-8"))
    paths: set[str] = set()
    for slot in data.get("slots", {}).values():
        for locator in slot.get("plugins", {}).values():
            kind, _, rest = locator.partition(":")
            if kind == "jacob":
                paths.add("Modules/Loon/Jacob.lpx")
            # zmjde:/frozen: locators are not Romeo paths.
    for asset in data.get("runtime_assets", []):
        if asset.get("source_path") and asset.get("repo", "romeo") == "romeo":
            paths.add(asset["source_path"])
    return sorted(paths)


def _unavailable_result(spec: dict[str, Any], root: Path, exc: GitHubApiError) -> dict[str, Any]:
    local_fallbacks = []
    for item in spec.get("files", []):
        if item.get("local_path"):
            info = local_file_info(root, item["local_path"])
            info["name"] = item.get("name")
            local_fallbacks.append(info)
    for upstream_path, local_path in spec.get("local_files", {}).items():
        info = local_file_info(root, local_path)
        info["upstream_path"] = upstream_path
        local_fallbacks.append(info)
    return {
        "id": spec["id"],
        "name": spec.get("name", spec["id"]),
        "repository": spec["repository"],
        "state": "repository_unavailable" if exc.status == 404 else "api_unavailable",
        "http_status": exc.status or None,
        "detail": exc.message[:300],
        "pinned_commit": spec.get("pinned_commit"),
        "local_fallbacks": local_fallbacks,
        "automatic_update": False,
    }


def watch_source(spec: dict[str, Any], root: Path = ROOT,
                 api_get=github_get_json,
                 repository_cache: dict[tuple[str, str | None], dict[str, Any]] | None = None) -> dict[str, Any]:
    repo = spec["repository"]
    cache_key = (repo, spec.get("branch"))
    cached = repository_cache.get(cache_key) if repository_cache is not None else None
    if cached is not None:
        if "error" in cached:
            return _unavailable_result(spec, root, cached["error"])
        branch = cached["branch"]
        head_sha = cached["head_sha"]
        tree = cached["tree"]
    else:
        try:
            repo_data = api_get(f"{API_ROOT}/repos/{repo}")
            branch = spec.get("branch") or repo_data.get("default_branch") or "main"
            commit_data = api_get(f"{API_ROOT}/repos/{repo}/commits/{branch}")
            head_sha = commit_data.get("sha")
            tree_sha = (commit_data.get("commit") or {}).get("tree", {}).get("sha")
            if not head_sha or not tree_sha:
                raise GitHubApiError(0, "Repository head response lacks commit/tree SHA")
            tree = api_get(f"{API_ROOT}/repos/{repo}/git/trees/{tree_sha}?recursive=1")
        except GitHubApiError as exc:
            if repository_cache is not None:
                repository_cache[cache_key] = {"error": exc}
            return _unavailable_result(spec, root, exc)
        if repository_cache is not None:
            repository_cache[cache_key] = {
                "branch": branch,
                "head_sha": head_sha,
                "tree": tree,
            }

    index = _tree_index(tree)
    result: dict[str, Any] = {
        "id": spec["id"],
        "name": spec.get("name", spec["id"]),
        "repository": repo,
        "default_branch": branch,
        "head_commit": head_sha,
        "head_commit_url": f"https://github.com/{repo}/commit/{head_sha}",
        "tree_truncated": bool(tree.get("truncated", False)),
        "pinned_commit": spec.get("pinned_commit"),
        "policy": spec.get("policy", "review_required"),
        "automatic_update": False,
    }

    mode = spec["mode"]
    if mode == "auto_sync":
        paths = sorted(set(_romeo_paths(root)) | set(spec.get("tracked_paths", []))) if spec.get("paths_from_romeo_resource_map") else spec.get("tracked_paths", [])
        tracked, missing = [], []
        for path in paths:
            item = index.get(path)
            if item:
                tracked.append({"path": path, "git_blob_sha1": item.get("sha"), "bytes": item.get("size")})
            else:
                missing.append(path)
        result.update({"state": "auto_sync_source", "tracked_path_count": len(tracked),
                       "tracked_paths": tracked, "missing_paths": missing})
        if tree.get("truncated"):
            result["state"] = "tree_truncated_review"
        return result

    if mode in {"pinned_files", "candidate_files"}:
        files = []
        for path in spec.get("tracked_paths", []):
            item = index.get(path)
            record: dict[str, Any] = {"path": path, "exists_upstream": bool(item)}
            if item:
                record.update({"git_blob_sha1": item.get("sha"), "bytes": item.get("size")})
            local_path = spec.get("local_files", {}).get(path)
            if local_path:
                local = local_file_info(root, local_path)
                record["local_file"] = local
                if spec.get("local_file_comparable", True) and item and local.get("exists"):
                    record["byte_identical"] = local.get("git_blob_sha1") == item.get("sha")
            files.append(record)
        if mode == "pinned_files":
            result["state"] = "pinned_current" if spec.get("pinned_commit") == head_sha else "upstream_drift_review_required"
        else:
            result["state"] = "candidate_source_tracked"
        result["files"] = files
        if tree.get("truncated"):
            result["state"] = "tree_truncated_review"
        return result

    if mode == "versioned_file":
        pattern = re.compile(spec["version_pattern"])
        candidates = []
        for path, item in index.items():
            match = pattern.fullmatch(path)
            if match:
                candidates.append({"path": path, "version": int(match.group(1)),
                                   "git_blob_sha1": item.get("sha"), "bytes": item.get("size")})
        candidates.sort(key=lambda item: (item["version"], item["path"]))
        pinned_match = pattern.fullmatch(spec.get("pinned_path", ""))
        pinned_version = int(pinned_match.group(1)) if pinned_match else None
        latest = candidates[-1] if candidates else None
        state = "pinned_path_missing" if spec.get("pinned_path") not in index else "pinned_version_current"
        if latest and pinned_version is not None and latest["version"] > pinned_version:
            state = "newer_version_available_review_required"
        result.update({
            "state": state if not tree.get("truncated") else "tree_truncated_review",
            "pinned_path": spec.get("pinned_path"),
            "pinned_version": pinned_version,
            "latest_version": latest["version"] if latest else None,
            "latest_candidate": latest,
            "versioned_candidates": candidates,
            "local_reference": spec.get("local_reference"),
        })
        return result

    if mode == "basename_discovery":
        files = []
        for entry in spec.get("files", []):
            name = entry["name"]
            matches = [item for path, item in index.items()
                       if item.get("type") == "blob" and path.rsplit("/", 1)[-1] == name]
            local = local_file_info(root, entry["local_path"])
            record: dict[str, Any] = {"name": name, "local_file": local, "candidate_count": len(matches)}
            if len(matches) == 1:
                match = matches[0]
                identical = local.get("git_blob_sha1") == match.get("sha") if local.get("exists") else False
                record.update({
                    "upstream_path": match["path"],
                    "upstream_git_blob_sha1": match.get("sha"),
                    "upstream_bytes": match.get("size"),
                    "byte_identical": identical,
                    "state": "unchanged" if identical else "candidate_update_available",
                    "raw_url": f"https://raw.githubusercontent.com/{repo}/{head_sha}/{match['path']}",
                })
            elif len(matches) > 1:
                record.update({"state": "ambiguous_upstream_filename",
                               "candidate_paths": sorted(item["path"] for item in matches)})
            else:
                record["state"] = "upstream_path_not_found"
            files.append(record)
        if tree.get("truncated"):
            state = "tree_truncated_review"
        elif all(item.get("state") == "unchanged" for item in files):
            state = "legacy_snapshots_match_upstream"
        elif any(item.get("state") == "candidate_update_available" for item in files):
            state = "legacy_snapshot_candidates_available"
        elif any(item.get("state") == "ambiguous_upstream_filename" for item in files):
            state = "legacy_candidates_ambiguous"
        else:
            state = "legacy_upstream_paths_missing"
        result.update({"state": state, "files": files})
        return result

    result.update({"state": "unsupported_watch_mode", "detail": mode})
    return result


def load_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("sources"), list):
        raise ValueError("Unsupported upstream_sources.json schema")
    seen = set()
    for item in data["sources"]:
        if not isinstance(item, dict) or not item.get("id") or not item.get("repository") or not item.get("mode"):
            raise ValueError("Every source needs id, repository and mode")
        if item["id"] in seen:
            raise ValueError("Duplicate source id: " + item["id"])
        seen.add(item["id"])
    return data


def build_report(manifest: dict[str, Any], root: Path = ROOT,
                 api_get=github_get_json) -> dict[str, Any]:
    # Several logical sources may share one upstream repository (for example,
    # localized YouTube and Spotify candidates). Reuse one immutable HEAD/tree
    # snapshot per repository and branch for this report run.
    repository_cache: dict[tuple[str, str | None], dict[str, Any]] = {}
    return {
        "schema_version": 1,
        "generated_by": "tools/check_upstream_sources.py",
        "purpose": "Read-only upstream watch report; this report never changes production source files.",
        "sources": [watch_source(spec, root=root, api_get=api_get,
                                 repository_cache=repository_cache)
                    for spec in manifest["sources"]],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(ROOT / "upstream_sources.json"))
    parser.add_argument("--report", default=str(ROOT / "source-watch-report.json"))
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(Path(args.manifest))
        root = Path(args.root)
        report = build_report(manifest, root=root)
        target = Path(args.report)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"upstream watch failed: {exc}", file=sys.stderr)
        return 2
    counts: dict[str, int] = {}
    for item in report["sources"]:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
        print(f"{item['id']}: {item['state']} ({item.get('head_commit', 'no upstream head')})")
    print("source watch states: " + json.dumps(counts, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
