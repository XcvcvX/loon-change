#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from check_upstream_sources import GitHubApiError, build_report, git_blob_sha1, load_manifest, watch_source

ROOT = Path(__file__).resolve().parents[1]


class UpstreamSourceWatchTests(unittest.TestCase):
    def test_manifest_covers_all_seven_legacy_snapshots(self):
        manifest = load_manifest(ROOT / "upstream_sources.json")
        mapping = json.loads((ROOT / "romeo_resource_map.json").read_text(encoding="utf-8"))
        expected = set(mapping["slots"]["aoomee_compat"]["legacy_snapshots"])
        source = next(item for item in manifest["sources"] if item["id"] == "aoomee-legacy")
        actual = {item["name"] for item in source["files"]}
        self.assertEqual(actual, expected)
        for item in source["files"]:
            self.assertTrue((ROOT / item["local_path"]).is_file(), item["local_path"])

    def test_romeo_dynamic_path_map_includes_plugin_and_runtime_assets(self):
        manifest = load_manifest(ROOT / "upstream_sources.json")
        source = next(item for item in manifest["sources"] if item["id"] == "romeo")
        self.assertTrue(source["paths_from_romeo_resource_map"])

    def test_git_blob_sha1_matches_github_blob_identity(self):
        self.assertEqual(git_blob_sha1(b"[Rewrite]\nreject\n"), "efa6f12070ad974464fee01a4d0eea5d530813cb")

    def test_jdpure_detects_newer_version_without_changing_the_pin(self):
        spec = {"id":"jdpure","repository":"Hey-sayiwanna/Surge-Modules","mode":"versioned_file",
                "policy":"review_required","pinned_commit":"v18-commit","pinned_path":"JD/JDPure.v18.js",
                "version_pattern":r"^JD/JDPure\.v([0-9]+)\.js$"}
        responses = {
            "https://api.github.com/repos/Hey-sayiwanna/Surge-Modules":{"default_branch":"main"},
            "https://api.github.com/repos/Hey-sayiwanna/Surge-Modules/commits/main":{"sha":"new-head","commit":{"tree":{"sha":"tree-sha"}}},
            "https://api.github.com/repos/Hey-sayiwanna/Surge-Modules/git/trees/tree-sha?recursive=1":{"truncated":False,"tree":[
                {"path":"JD/JDPure.v18.js","type":"blob","sha":"blob18","size":100},
                {"path":"JD/JDPure.v19.js","type":"blob","sha":"blob19","size":110},
                {"path":"JD/JDPure.v20.js","type":"blob","sha":"blob20","size":120}]}
        }
        result = watch_source(spec, root=ROOT, api_get=lambda url: responses[url])
        self.assertEqual(result["state"], "newer_version_available_review_required")
        self.assertEqual(result["pinned_version"], 18)
        self.assertEqual(result["latest_version"], 20)
        self.assertEqual(result["latest_candidate"]["git_blob_sha1"], "blob20")
        self.assertEqual(spec["pinned_path"], "JD/JDPure.v18.js")

    def test_aoomee_404_keeps_local_fallback_and_records_hashes(self):
        spec = {"id":"aoomee-legacy","repository":"aoomee/Loon-Adblock-Plugins","mode":"basename_discovery",
                "files":[{"name":"example.plugin","local_path":"legacy/example.plugin"}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "legacy" / "example.plugin"
            local.parent.mkdir()
            local.write_text("keep local snapshot", encoding="utf-8")
            def missing(url):
                raise GitHubApiError(404, "Not Found")
            result = watch_source(spec, root=root, api_get=missing)
            self.assertEqual(result["state"], "repository_unavailable")
            self.assertEqual(result["local_fallbacks"][0]["sha256"], hashlib.sha256(b"keep local snapshot").hexdigest())
            self.assertEqual(local.read_text(encoding="utf-8"), "keep local snapshot")

    def test_basename_discovery_reports_unique_changed_candidate(self):
        content = b"new upstream file"
        spec = {"id":"legacy","repository":"owner/repo","mode":"basename_discovery",
                "files":[{"name":"demo.plugin","local_path":"demo.plugin"}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo.plugin").write_bytes(b"old local file")
            responses = {
                "https://api.github.com/repos/owner/repo":{"default_branch":"main"},
                "https://api.github.com/repos/owner/repo/commits/main":{"sha":"head","commit":{"tree":{"sha":"tree"}}},
                "https://api.github.com/repos/owner/repo/git/trees/tree?recursive=1":{"tree":[
                    {"path":"Plugins/demo.plugin","type":"blob","sha":git_blob_sha1(content),"size":len(content)}]}
            }
            result = watch_source(spec, root=root, api_get=lambda url: responses[url])
            item = result["files"][0]
            self.assertEqual(result["state"], "legacy_snapshot_candidates_available")
            self.assertEqual(item["state"], "candidate_update_available")
            self.assertEqual(item["upstream_path"], "Plugins/demo.plugin")
            self.assertFalse(item["byte_identical"])

    def test_duplicate_upstream_basenames_are_not_guessed(self):
        content = b"upstream"
        spec = {"id":"legacy","repository":"owner/repo","mode":"basename_discovery",
                "files":[{"name":"demo.plugin","local_path":"demo.plugin"}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "demo.plugin").write_bytes(b"local")
            responses = {
                "https://api.github.com/repos/owner/repo":{"default_branch":"main"},
                "https://api.github.com/repos/owner/repo/commits/main":{"sha":"head","commit":{"tree":{"sha":"tree"}}},
                "https://api.github.com/repos/owner/repo/git/trees/tree?recursive=1":{"tree":[
                    {"path":"one/demo.plugin","type":"blob","sha":git_blob_sha1(content),"size":len(content)},
                    {"path":"two/demo.plugin","type":"blob","sha":git_blob_sha1(content),"size":len(content)}]}
            }
            result = watch_source(spec, root=root, api_get=lambda url: responses[url])
            self.assertEqual(result["files"][0]["state"], "ambiguous_upstream_filename")
            self.assertIn("candidate_paths", result["files"][0])

    def test_candidate_plugin_drift_never_auto_updates_local_file(self):
        spec = {"id":"candidate","repository":"owner/repo","mode":"candidate_files","policy":"review_required",
                "tracked_paths":["Plugins/example.plugin"],"local_files":{"Plugins/example.plugin":"example.plugin"},
                "local_file_comparable":False}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / "example.plugin"
            local.write_text("local translation", encoding="utf-8")
            responses = {
                "https://api.github.com/repos/owner/repo":{"default_branch":"main"},
                "https://api.github.com/repos/owner/repo/commits/main":{"sha":"head","commit":{"tree":{"sha":"tree"}}},
                "https://api.github.com/repos/owner/repo/git/trees/tree?recursive=1":{"tree":[
                    {"path":"Plugins/example.plugin","type":"blob","sha":"upstream-sha","size":42}]}
            }
            result = watch_source(spec, root=root, api_get=lambda url: responses[url])
            self.assertEqual(result["state"], "candidate_source_tracked")
            self.assertNotIn("byte_identical", result["files"][0])
            self.assertEqual(local.read_text(encoding="utf-8"), "local translation")

    def test_build_report_keeps_each_source_when_one_is_unavailable(self):
        manifest = {"schema_version":1,"sources":[
            {"id":"bad","repository":"owner/missing","mode":"auto_sync"},
            {"id":"good","repository":"owner/good","mode":"auto_sync","tracked_paths":[]}]}
        def api_get(url):
            if "owner/missing" in url:
                raise GitHubApiError(404, "Not Found")
            if url.endswith("/repos/owner/good"):
                return {"default_branch":"main"}
            if url.endswith("/commits/main"):
                return {"sha":"good-head","commit":{"tree":{"sha":"good-tree"}}}
            return {"tree":[],"truncated":False}
        report = build_report(manifest, root=ROOT, api_get=api_get)
        self.assertEqual([item["id"] for item in report["sources"]], ["bad","good"])
        self.assertEqual(report["sources"][0]["state"], "repository_unavailable")
        self.assertEqual(report["sources"][1]["state"], "auto_sync_source")


    def test_build_report_reuses_repository_head_and_tree_for_shared_sources(self):
        manifest = {
            "schema_version": 1,
            "sources": [
                {"id": "youtube-candidate", "repository": "owner/plugins", "mode": "candidate_files",
                 "tracked_paths": ["Plugins/YouTube.lpx"]},
                {"id": "spotify-candidate", "repository": "owner/plugins", "mode": "candidate_files",
                 "tracked_paths": ["Plugins/Spotify.lpx"]},
            ],
        }
        responses = {
            "https://api.github.com/repos/owner/plugins": {"default_branch": "main"},
            "https://api.github.com/repos/owner/plugins/commits/main": {
                "sha": "shared-head", "commit": {"tree": {"sha": "shared-tree"}}
            },
            "https://api.github.com/repos/owner/plugins/git/trees/shared-tree?recursive=1": {
                "truncated": False,
                "tree": [
                    {"path": "Plugins/YouTube.lpx", "type": "blob", "sha": "youtube-blob", "size": 100},
                    {"path": "Plugins/Spotify.lpx", "type": "blob", "sha": "spotify-blob", "size": 200},
                ],
            },
        }
        calls = []

        def api_get(url):
            calls.append(url)
            return responses[url]

        report = build_report(manifest, root=ROOT, api_get=api_get)

        self.assertEqual(len(calls), 3)
        self.assertEqual(calls, list(responses))
        self.assertEqual(
            [source["head_commit"] for source in report["sources"]],
            ["shared-head", "shared-head"],
        )
        self.assertEqual(
            [source["files"][0]["git_blob_sha1"] for source in report["sources"]],
            ["youtube-blob", "spotify-blob"],
        )

    def test_build_report_caches_repository_failures_without_losing_each_fallback(self):
        manifest = {
            "schema_version": 1,
            "sources": [
                {"id": "legacy-a", "repository": "owner/missing", "mode": "candidate_files",
                 "tracked_paths": ["A.plugin"]},
                {"id": "legacy-b", "repository": "owner/missing", "mode": "candidate_files",
                 "tracked_paths": ["B.plugin"]},
            ],
        }
        calls = []

        def api_get(url):
            calls.append(url)
            raise GitHubApiError(404, "Not Found")

        report = build_report(manifest, root=ROOT, api_get=api_get)

        self.assertEqual(len(calls), 1)
        self.assertEqual(
            [source["state"] for source in report["sources"]],
            ["repository_unavailable", "repository_unavailable"],
        )

if __name__ == "__main__":
    unittest.main()
