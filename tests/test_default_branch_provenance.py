#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.add_default_branch_provenance import (
    RSTORE_FILES,
    RSTORE_RUNTIME,
    WOOL_FILES,
    WOOL_RUNTIME,
    git_blob_sha1,
    update_report,
)


class DefaultBranchBuildProvenanceTests(unittest.TestCase):
    @staticmethod
    def make_repo(root: Path, paths: tuple[str, ...]) -> str:
        root.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.name", "CI Test"], check=True)
        subprocess.run(["git", "-C", str(root), "config", "user.email", "ci@example.invalid"], check=True)
        for index, path in enumerate(paths):
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"upstream fixture {index}: {path}\\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(root), "add", "."], check=True)
        subprocess.run(["git", "-C", str(root), "commit", "-qm", "fixture upstream"], check=True)
        return subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()

    def test_records_exact_rstore_and_wool_commits_and_all_runtime_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rstore_repo = root / "r-store"
            wool_repo = root / "wool"
            rstore_commit = self.make_repo(rstore_repo, RSTORE_FILES)
            wool_commit = self.make_repo(wool_repo, WOOL_FILES)

            local_root = root / "local"
            for local_path in (*RSTORE_RUNTIME.values(), *WOOL_RUNTIME.values()):
                target = local_root / local_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(f"optimized runtime: {local_path}\\n", encoding="utf-8")
            report_path = root / "source-report.json"
            report_path.write_text(json.dumps({"existing": {"kept": True}}), encoding="utf-8")

            report = update_report(
                report_path, rstore_repo, rstore_commit,
                wool_repo, wool_commit, local_root,
            )

            self.assertTrue(report["existing"]["kept"])
            rstore = report["R-Store"]
            wool = report["wool_scripts"]
            self.assertEqual(rstore["upstream_commit"], rstore_commit)
            self.assertEqual(wool["upstream_commit"], wool_commit)
            self.assertEqual(rstore["source_file_count"], 14)
            self.assertEqual(rstore["runtime_asset_count"], 12)
            self.assertEqual(wool["source_file_count"], 2)
            self.assertEqual(wool["runtime_asset_count"], 2)

            rstore_rule = next(item for item in rstore["source_files"] if item["upstream_path"] == RSTORE_FILES[0])
            self.assertEqual(
                rstore_rule["upstream_git_blob_sha1"],
                subprocess.run(
                    ["git", "-C", str(rstore_repo), "rev-parse", f"{rstore_commit}:{RSTORE_FILES[0]}"],
                    check=True, capture_output=True, text=True,
                ).stdout.strip(),
            )
            runtime = rstore["runtime_assets"][0]
            local_bytes = (local_root / runtime["local_path"]).read_bytes()
            self.assertEqual(runtime["local_sha256"], __import__("hashlib").sha256(local_bytes).hexdigest())
            self.assertEqual(runtime["local_git_blob_sha1"], git_blob_sha1(local_bytes))
            self.assertEqual(json.loads(report_path.read_text(encoding="utf-8")), report)

    def test_refuses_commit_mismatch_or_missing_optimized_runtime_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rstore_repo = root / "r-store"
            wool_repo = root / "wool"
            rstore_commit = self.make_repo(rstore_repo, RSTORE_FILES)
            wool_commit = self.make_repo(wool_repo, WOOL_FILES)
            local_root = root / "local"
            for local_path in (*RSTORE_RUNTIME.values(), *WOOL_RUNTIME.values()):
                target = local_root / local_path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("optimized", encoding="utf-8")
            report_path = root / "source-report.json"
            report_path.write_text("{}", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "checkout HEAD does not match"):
                update_report(
                    report_path, rstore_repo, "0" * 40,
                    wool_repo, wool_commit, local_root,
                )

            (local_root / RSTORE_RUNTIME["Res/Scripts/AntiAd/zhihu.js"]).unlink()
            with self.assertRaisesRegex(ValueError, "optimized runtime asset missing"):
                update_report(
                    report_path, rstore_repo, rstore_commit,
                    wool_repo, wool_commit, local_root,
                )


if __name__ == "__main__":
    unittest.main()
