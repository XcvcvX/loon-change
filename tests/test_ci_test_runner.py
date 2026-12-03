#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regression tests for the centralized GitHub Actions test-suite manifest."""

import unittest
from pathlib import Path

from run_ci_tests import load_manifest, validate_manifest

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

    def test_tools_directory_index_covers_every_python_tool(self):
        tools_root = ROOT.parent / "tools"
        discovered = {
            path.name
            for path in tools_root.glob("*.py")
            if path.name != "__init__.py"
        }
        documented = set(
            __import__("re").findall(
                r"`([A-Za-z0-9_]+\.py)`",
                (tools_root / "README.md").read_text(encoding="utf-8"),
            )
        )
        self.assertEqual(discovered, documented)

    def test_historical_snapshot_exclusions_are_explicit_and_valid(self):
        manifest = load_manifest()
        plugin_suite = manifest["suites"]["plugin-overrides"]
        exclusions = plugin_suite["exclude_test_methods"]
        self.assertEqual(len(exclusions), 21)
        self.assertTrue(all(name.startswith("test_") for name in exclusions))
        self.assertEqual(validate_manifest(manifest), [])


if __name__ == "__main__":
    unittest.main()
