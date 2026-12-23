#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for the centralized GitHub Actions test-suite manifest."""

import re
import unittest
from pathlib import Path

from run_ci_tests import load_manifest, shard_test_cases, validate_manifest

ROOT = Path(__file__).resolve().parents[1]


class CiTestSuiteManifestTests(unittest.TestCase):
    def test_manifest_is_valid_and_all_referenced_modules_exist(self):
        manifest = load_manifest()
        self.assertEqual(validate_manifest(manifest), [])

    def test_every_repository_test_module_has_a_ci_owner(self):
        manifest = load_manifest()
        configured = {
            module
            for suite in manifest["suites"].values()
            for module in suite["modules"]
        }
        discovered = {
            f"tests.{path.stem}"
            for path in (ROOT / "tests").glob("test_*.py")
        }
        # Script v2 has its own dedicated workflow and is intentionally not
        # duplicated in the large multi-source sync workflow.
        dedicated = {"tests.test_check_script_v2"}
        self.assertEqual(discovered - dedicated, configured)

    def test_dedicated_script_v2_module_is_owned_by_its_workflow(self):
        workflow_path = ROOT / ".github" / "workflows" / "script-v2-guard.yml"
        self.assertTrue(workflow_path.is_file(), "dedicated Script v2 workflow is missing")
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertIn(
            "python3 -m unittest -v tests.test_check_script_v2",
            workflow,
            "dedicated Script v2 workflow must execute its regression module",
        )
        self.assertIn(
            "'tests/test_check_script_v2.py'",
            workflow,
            "dedicated Script v2 workflow must trigger when its regression module changes",
        )

    def test_pr_only_modules_are_covered_by_sync_specialized_suites(self):
        manifest = load_manifest()
        suites = manifest["suites"]
        pr_modules = set(suites["pr-unit"]["modules"])
        sync_modules = set(suites["sync-unit"]["modules"])
        pr_only_modules = pr_modules - sync_modules

        sync_workflow_path = ROOT / ".github" / "workflows" / "sync.yml"
        self.assertTrue(sync_workflow_path.is_file(), "production sync workflow is missing")
        sync_workflow = sync_workflow_path.read_text(encoding="utf-8")
        self.assertIn("python3 tools/run_ci_tests.py sync-unit", sync_workflow)

        for module in sorted(pr_only_modules):
            specialized_owners = [
                suite_name
                for suite_name, config in suites.items()
                if suite_name not in {"pr-unit", "sync-unit"}
                and module in config["modules"]
                and f"python3 tools/run_ci_tests.py {suite_name}" in sync_workflow
            ]
            self.assertTrue(
                specialized_owners,
                f"{module} is PR-tested but has no specialized suite invoked by production sync",
            )

    def test_plugin_override_suite_only_contains_unique_coverage_and_is_sharded(self):
        manifest = load_manifest()
        suites = manifest["suites"]
        plugin_modules = set(suites["plugin-overrides"]["modules"])
        core_modules = set(suites["pr-unit"]["modules"]) | set(suites["sync-unit"]["modules"])
        self.assertTrue(plugin_modules)
        self.assertFalse(plugin_modules & core_modules)
        self.assertEqual(suites["plugin-overrides"].get("shard_count"), 4)

        workflow = (ROOT / ".github" / "workflows" / "sync.yml").read_text(encoding="utf-8")
        self.assertIn("override-contract-check:", workflow)
        self.assertIn("python3 tools/run_ci_tests.py plugin-overrides --shard-index", workflow)
        self.assertIn(
            "github.event.pull_request.head.repo.full_name != github.repository",
            workflow,
        )

    def test_sharding_is_deterministic_disjoint_exhaustive_and_class_preserving(self):
        class FirstCase(unittest.TestCase):
            def test_one(self):
                pass

            def test_two(self):
                pass

            def test_three(self):
                pass

        class SecondCase(unittest.TestCase):
            def test_one(self):
                pass

            def test_two(self):
                pass

        class ThirdCase(unittest.TestCase):
            def test_one(self):
                pass

        cases = [
            FirstCase("test_one"),
            FirstCase("test_two"),
            FirstCase("test_three"),
            SecondCase("test_one"),
            SecondCase("test_two"),
            ThirdCase("test_one"),
        ]
        shards = [shard_test_cases(cases, index, 3) for index in range(3)]
        repeated = [shard_test_cases(cases, index, 3) for index in range(3)]
        flattened = [case for shard in shards for case in shard]

        self.assertEqual(sorted(case.id() for case in flattened), sorted(case.id() for case in cases))
        self.assertEqual(
            [[case.id() for case in shard] for shard in shards],
            [[case.id() for case in shard] for shard in repeated],
        )
        class_owners = {}
        for index, shard in enumerate(shards):
            for case in shard:
                class_owners.setdefault(type(case), set()).add(index)
        self.assertTrue(all(len(owners) == 1 for owners in class_owners.values()))

    def test_sharding_rejects_invalid_index_or_count(self):
        with self.assertRaisesRegex(ValueError, "shard_count"):
            shard_test_cases([], 0, 0)
        with self.assertRaisesRegex(ValueError, "shard_index"):
            shard_test_cases([], 3, 3)

    def test_tools_directory_index_covers_every_python_tool(self):
        tools_root = ROOT / "tools"
        discovered = {
            path.name
            for path in tools_root.glob("*.py")
            if path.name != "__init__.py"
        }
        documented = set(
            re.findall(
                r"`([A-Za-z0-9_]+\.py)`",
                (tools_root / "README.md").read_text(encoding="utf-8"),
            )
        )
        self.assertEqual(discovered, documented)

    def test_audit_root_index_links_resolve(self):
        audits_root = ROOT / "audits"
        index_path = audits_root / "README.md"
        index = index_path.read_text(encoding="utf-8")
        linked_paths = re.findall(r"\]\(([^)]+\.md)\)", index)
        self.assertTrue(linked_paths, "audits/README.md must contain Markdown links")
        for linked_path in linked_paths:
            target = audits_root / linked_path
            self.assertTrue(target.is_file(), f"broken audit index link: {linked_path}")

    def test_audit_root_index_covers_every_top_level_report_and_phase_index(self):
        audits_root = ROOT / "audits"
        index = (audits_root / "README.md").read_text(encoding="utf-8")
        linked_paths = re.findall(r"\]\(([^)]+\.md)\)", index)
        self.assertEqual(
            len(linked_paths),
            len(set(linked_paths)),
            "audits/README.md must not contain duplicate links",
        )
        expected_paths = {
            path.relative_to(audits_root).as_posix()
            for path in audits_root.glob("*.md")
            if path.name != "README.md"
        }
        expected_paths.update(
            path.relative_to(audits_root).as_posix()
            for path in audits_root.glob("phase*/README.md")
        )
        self.assertEqual(expected_paths, set(linked_paths))

    def test_audit_phase_indexes_cover_every_report_exactly_once(self):
        audits_root = ROOT / "audits"
        for phase_root in sorted(audits_root.glob("phase*")):
            index_path = phase_root / "README.md"
            if not index_path.is_file():
                continue
            report_names = {
                path.name
                for path in phase_root.glob("*.md")
                if path.name != "README.md"
            }
            index = index_path.read_text(encoding="utf-8")
            linked_names = re.findall(r"\]\(([^)]+\.md)\)", index)
            self.assertEqual(
                len(linked_names),
                len(set(linked_names)),
                f"duplicate report links in {index_path}",
            )
            declared_count = re.search(r"归档 (\d+) 份专项审计记录", index)
            self.assertIsNotNone(declared_count, f"{index_path} must declare its report count")
            self.assertEqual(int(declared_count.group(1)), len(report_names), str(index_path))
            self.assertEqual(report_names, set(linked_names), str(index_path))

    def test_historical_snapshot_exclusions_are_explicit_and_valid(self):
        manifest = load_manifest()
        plugin_suite = manifest["suites"]["plugin-overrides"]
        exclusions = plugin_suite["exclude_test_methods"]
        self.assertEqual(len(exclusions), 20)
        self.assertTrue(all(name.startswith("test_") for name in exclusions))
        self.assertEqual(validate_manifest(manifest), [])


if __name__ == "__main__":
    unittest.main()
