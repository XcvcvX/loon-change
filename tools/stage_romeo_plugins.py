#!/usr/bin/env python3
"""Stage App-plugin feeds after the 2026-12-25 ifflagged/Romeo restructure.

romeo_resource_map.json is the single source of truth. Each plugin entry is
``<kind>:<locator>``:

- ``zmjde:Plugin/<file>``  Kelee plugin from the zmjde/loon-plugins mirror,
  pinned to the zmjde commit passed for this run.
- ``jacob:<block>``        Block extracted from Romeo's Modules/Loon/Jacob.lpx
  at the pinned Romeo commit.
- ``frozen:sources/...``   Local snapshot reconstructed from
  rule-provenance.json for plugins whose upstream disappeared.

Historical merge-slot names are retained only for compatibility.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

MANIFEST_PATH = Path(__file__).resolve().parents[1] / "romeo_resource_map.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

ROMEO_PLUGIN_MAP = MANIFEST["slots"]["aoomee_compat"]["plugins"]
LEGACY_SNAPSHOTS = tuple(MANIFEST["slots"]["aoomee_compat"]["legacy_snapshots"])
ZMJDE_APP_MAP = MANIFEST["slots"]["zmjde_app_compat"]["plugins"]
ZMJDE_GENERAL_MAP = MANIFEST["slots"]["zmjde_general_compat"]["plugins"]
ZMJDE_PLUGIN_MAP = {**ZMJDE_APP_MAP, **ZMJDE_GENERAL_MAP}
ZMJDE_APP_PLUGINS = tuple(ZMJDE_APP_MAP)
ZMJDE_GENERAL_PLUGINS = tuple(ZMJDE_GENERAL_MAP)
RUNTIME_ASSETS = tuple(MANIFEST["runtime_assets"])
EXPECTED_PLUGIN_FILES = len(ROMEO_PLUGIN_MAP) + len(LEGACY_SNAPSHOTS)
EXPECTED_ZMJDE_PLUGIN_FILES = len(ZMJDE_PLUGIN_MAP)

JACOB_PATH = "Modules/Loon/Jacob.lpx"


def _read_git_file(repo: Path, commit: str, source_path: str) -> bytes:
    try:
        data = subprocess.check_output(
            ["git", "-C", str(repo), "show", f"{commit}:{source_path}"],
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", "replace").strip()
        raise RuntimeError(f"Source missing at {commit}:{source_path}: {detail}") from exc
    decoded = data.decode("utf-8-sig", "strict")
    if not decoded.strip() or "<!doctype html" in decoded[:512].lower():
        raise RuntimeError(f"Source is empty or HTML: {source_path}")
    return data


# Backwards-compatible alias (tests and workflow helpers import this name).
def _read_romeo_file(repo: Path, commit: str, source_path: str) -> bytes:
    return _read_git_file(repo, commit, source_path)


def _pinned_asset_url(commit: str, source_path: str) -> str:
    return f"https://raw.githubusercontent.com/ifflagged/Romeo/{commit}/{source_path}"


def _pin_romeo_references(text: str, romeo_repo: Path, commit: str) -> str:
    """Pin every plugin-level Romeo raw script/JQ URL to the build's commit."""
    patterns = (
        re.compile(r"https://github\.com/ifflagged/Romeo/raw/(?:refs/heads/)?main/([^\s\"'),;]+)"),
        re.compile(r"https://raw\.githubusercontent\.com/ifflagged/Romeo/(?:refs/heads/)?main/([^\s\"'),;]+)"),
    )
    for pattern in patterns:
        for match in list(pattern.finditer(text)):
            old_url = match.group(0)
            source_path = match.group(1)
            _read_git_file(romeo_repo, commit, source_path)
            text = text.replace(old_url, _pinned_asset_url(commit, source_path))
    return text


def _pin_zmjde_references(text: str, zmjde_repo: Path, commit: str) -> str:
    """Pin zmjde raw script/JQ URLs to the build's zmjde commit."""
    pattern = re.compile(
        r"https://raw\.githubusercontent\.com/zmjde/loon-plugins/(?:refs/heads/)?main/([^\s\"'),;]+)"
    )
    for match in list(pattern.finditer(text)):
        old_url = match.group(0)
        source_path = match.group(1)
        _read_git_file(zmjde_repo, commit, source_path)
        text = text.replace(
            old_url,
            f"https://raw.githubusercontent.com/zmjde/loon-plugins/{commit}/{source_path}",
        )
    return text


HTTPDNS_XIMALAYA_SHADOW_RULE = r"request if ${url} ~= /^https:\/\/gslbali\.ximalaya\.com\/linkeye-cloud\/httpdns\//i then reject(404)"


def _remove_httpdns_ximalaya_shadow_rule(text: str) -> str:
    """Remove the HTTPDNS matcher already covered by R-Store's broader rule."""
    output = []
    section = ""
    removed = 0
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
        if section == "Rewrite" and stripped == HTTPDNS_XIMALAYA_SHADOW_RULE:
            removed += 1
            continue
        output.append(line)
    if removed != 1:
        raise RuntimeError(
            "Expected exactly one reviewed Ximalaya HTTPDNS shadow rule in "
            f"Block_HTTPDNS.lpx, found {removed}; refusing source cleanup"
        )
    return "\n".join(output) + ("\n" if text.endswith("\n") else "")


def _extract_jacob_block(jacob_text: str, block: str, filename: str) -> str:
    """Extract one ``# <block>`` group per section from Jacob.lpx."""
    sections: dict[str, list[str]] = {}
    section = ""
    active = False
    for line in jacob_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            active = False
            continue
        if stripped.startswith("#"):
            active = stripped[1:].strip() == block
            continue
        if active and stripped and section:
            sections.setdefault(section, []).append(line.rstrip())
    if not sections:
        raise RuntimeError(f"Jacob block not found: {block} (for {filename})")
    if block == "Meituan":
        # Jacob Meituan block dropped the impdsp ad host present in the former
        # standalone Meituan plugin; keep the reviewed invariant rule.
        rules = sections.setdefault("Rule", [])
        if "DOMAIN,impdsp.meituan.com,REJECT" not in rules:
            rules.insert(0, "DOMAIN,impdsp.meituan.com,REJECT")
    # MITM hosts: derive from guard hosts in the extracted entries; the merge
    # step also self-heals exact guard hosts.
    hosts: list[str] = []
    for entries in sections.values():
        for line in entries:
            for match in re.finditer(r"https\??:\\/\\/((?:[a-zA-Z0-9*?_-]+\\?\.)+[a-zA-Z]{2,})", line):
                host = match.group(1).replace("\\.", ".")
                host = re.sub(r"^[^a-zA-Z0-9*]+", "", host)
                if "(" in host or "|" in host or ")" in host:
                    continue
                if host not in hosts:
                    hosts.append(host)
    out = [
        f"#!name={filename} (Jacob block {block})",
        "#!desc=Extracted from ifflagged/Romeo Modules/Loon/Jacob.lpx at the pinned commit.",
        "",
    ]
    for name in ("Argument", "Rule", "Rewrite", "Script"):
        if sections.get(name):
            out.append(f"[{name}]")
            out += sections[name]
            out.append("")
    if hosts:
        out.append("[MITM]")
        out.append("hostname = " + ", ".join(hosts))
        out.append("")
    return "\n".join(out)


class _Stager:
    def __init__(self, romeo_repo, romeo_commit, zmjde_repo, zmjde_commit, repo_root):
        self.romeo_repo = romeo_repo
        self.romeo_commit = romeo_commit
        self.zmjde_repo = zmjde_repo
        self.zmjde_commit = zmjde_commit
        self.repo_root = repo_root
        self._jacob_text = None

    def _jacob(self) -> str:
        if self._jacob_text is None:
            self._jacob_text = _read_git_file(
                self.romeo_repo, self.romeo_commit, JACOB_PATH
            ).decode("utf-8-sig", "strict")
        return self._jacob_text

    def plugin_text(self, filename: str, locator: str) -> str:
        kind, _, rest = locator.partition(":")
        if kind == "zmjde":
            if self.zmjde_repo is None or not self.zmjde_commit:
                raise RuntimeError(f"zmjde source required for {filename} but not provided")
            text = _read_git_file(self.zmjde_repo, self.zmjde_commit, rest).decode(
                "utf-8-sig", "strict"
            )
        elif kind == "jacob":
            text = _extract_jacob_block(self._jacob(), rest, filename)
        elif kind == "frozen":
            path = self.repo_root / rest
            if not path.is_file():
                raise RuntimeError(f"Missing frozen snapshot: {path}")
            text = path.read_text(encoding="utf-8-sig")
            text = text.replace("{romeo_commit}", self.romeo_commit)
            if self.zmjde_commit:
                text = text.replace("{zmjde_commit}", self.zmjde_commit)
        else:
            raise RuntimeError(f"Unknown source kind for {filename}: {locator}")
        if filename == "Block_HTTPDNS.lpx":
            text = _remove_httpdns_ximalaya_shadow_rule(text)
        if not text.lstrip().startswith("#!"):
            raise RuntimeError(f"Plugin has no Loon metadata header: {filename} ({locator})")
        # Pin runtime references to this run's commits (fail closed if missing).
        if "ifflagged/Romeo" in text and "/main/" in text:
            text = _pin_romeo_references(text, self.romeo_repo, self.romeo_commit)
        if "zmjde/loon-plugins" in text and "/main/" in text:
            if self.zmjde_repo is None or not self.zmjde_commit:
                raise RuntimeError(f"zmjde pinning required for {filename} but not provided")
            text = _pin_zmjde_references(text, self.zmjde_repo, self.zmjde_commit)
        return text

    def stage_map(self, output: Path, mapping: dict[str, str]) -> list[str]:
        output.mkdir(parents=True, exist_ok=True)
        for old in output.iterdir():
            if old.is_file() and old.suffix.lower() in {".lpx", ".plugin"}:
                old.unlink()
        staged = []
        for filename, locator in mapping.items():
            text = self.plugin_text(filename, locator)
            (output / filename).write_text(text, encoding="utf-8")
            staged.append(filename)
        return sorted(staged)


def stage(
    romeo_repo: Path, commit: str, output: Path, repo_root: Path,
    zmjde_output: Path | None = None,
    zmjde_repo: Path | None = None, zmjde_commit: str | None = None,
) -> dict:
    if not (romeo_repo / ".git").exists():
        raise RuntimeError(f"Not a Romeo git checkout: {romeo_repo}")
    if zmjde_repo is not None and not (zmjde_repo / ".git").exists():
        raise RuntimeError(f"Not a zmjde git checkout: {zmjde_repo}")

    stager = _Stager(romeo_repo, commit, zmjde_repo, zmjde_commit, repo_root)
    stager.stage_map(output, ROMEO_PLUGIN_MAP)

    # Keep the one known nested CDN dependency explicit and fail closed if its
    # reference disappears or silently changes upstream.
    for dependency in MANIFEST["external_runtime_dependencies"]:
        repo = zmjde_repo if dependency.get("referenced_by_repo") == "zmjde" else romeo_repo
        dep_commit = zmjde_commit if dependency.get("referenced_by_repo") == "zmjde" else commit
        if repo is None or not dep_commit:
            raise RuntimeError("External runtime dependency check requires its source repo")
        asset_text = _read_git_file(repo, dep_commit, dependency["referenced_by"]).decode(
            "utf-8-sig", "strict"
        )
        if dependency["url"] not in asset_text:
            raise RuntimeError(
                "Declared external runtime dependency is missing from "
                + dependency["referenced_by"] + ": " + dependency["url"]
            )

    legacy_dir = repo_root / "sources" / "romeo_legacy"
    for filename in LEGACY_SNAPSHOTS:
        source = legacy_dir / filename
        if not source.is_file():
            raise RuntimeError(f"Missing pinned legacy snapshot: {source}")
        data = source.read_bytes()
        text = data.decode("utf-8-sig", "strict")
        if not text.strip() or not text.lstrip().startswith("#!"):
            raise RuntimeError(f"Legacy snapshot is empty or lacks Loon metadata: {source}")
        (output / filename).write_bytes(data)

    staged = sorted(
        p.name for p in output.iterdir()
        if p.is_file() and p.suffix.lower() in {".lpx", ".plugin"}
    )
    if len(staged) != EXPECTED_PLUGIN_FILES:
        raise RuntimeError(
            f"Expected {EXPECTED_PLUGIN_FILES} compatibility plugins, found {len(staged)}"
        )

    zmjde_files: list[str] = []
    if zmjde_output is not None:
        zmjde_files = stager.stage_map(zmjde_output, ZMJDE_PLUGIN_MAP)
        if len(zmjde_files) != EXPECTED_ZMJDE_PLUGIN_FILES:
            raise RuntimeError(
                f"Expected {EXPECTED_ZMJDE_PLUGIN_FILES} zmjde plugins, "
                f"found {len(zmjde_files)}"
            )
        metadata = {
            "upstream_repository": MANIFEST["upstream_repositories"]["zmjde"],
            "upstream_commit": zmjde_commit,
            "romeo_repository": MANIFEST["upstream_repositories"]["romeo"],
            "romeo_commit": commit,
            "source_mode": "zmjde Kelee mirror + Romeo Jacob blocks + frozen snapshots; historical merge slots",
            "app_plugin_paths": list(ZMJDE_APP_MAP.values()),
            "general_plugin_paths": list(ZMJDE_GENERAL_MAP.values()),
            "runtime_assets": list(RUNTIME_ASSETS),
            "external_runtime_dependencies": MANIFEST["external_runtime_dependencies"],
        }
        (zmjde_output / ".romeo-source.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return {
        "romeo_commit": commit,
        "zmjde_commit": zmjde_commit,
        "romeo_plugin_files": len(ROMEO_PLUGIN_MAP),
        "legacy_snapshot_files": list(LEGACY_SNAPSHOTS),
        "staged_plugin_files": staged,
        "former_zmjde_plugin_files": len(zmjde_files),
        "former_zmjde_staged_files": zmjde_files,
        "runtime_assets_pinned": [
            {"plugin": a["plugin"], "kind": a["kind"], "repo": a.get("repo"),
             "source_path": a["source_path"]}
            for a in RUNTIME_ASSETS
        ],
        "external_runtime_dependencies": list(MANIFEST["external_runtime_dependencies"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--romeo-repo", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--zmjde-repo")
    parser.add_argument("--zmjde-commit")
    parser.add_argument("--output", required=True, help="Former AOOMEE compatibility slot output")
    parser.add_argument("--zmjde-output", help="Former zmjde compatibility slot output")
    parser.add_argument("--repo-root", default=".")
    args = parser.parse_args()
    result = stage(
        Path(args.romeo_repo),
        args.commit,
        Path(args.output),
        Path(args.repo_root),
        Path(args.zmjde_output) if args.zmjde_output else None,
        Path(args.zmjde_repo) if args.zmjde_repo else None,
        args.zmjde_commit,
    )
    print("[romeo-stage] " + json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
