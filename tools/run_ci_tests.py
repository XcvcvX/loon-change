#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run centrally configured unittest groups used by GitHub Actions."""

from __future__ import annotations

import argparse
import json
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "tests" / "ci_test_suites.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def flatten(suite: unittest.TestSuite):
    """Yield individual test cases while preserving loader order."""
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def load_manifest(path: Path = MANIFEST_PATH) -> dict[str, Any]:
    """Read and minimally validate the JSON suite manifest."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read CI test manifest {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("CI test manifest must be a JSON object")
    return data


def validate_manifest(data: dict[str, Any], root: Path = ROOT) -> list[str]:
    """Return manifest errors without executing test cases."""
    errors: list[str] = []
    if data.get("schema_version") != 1:
        errors.append("unsupported CI test manifest schema_version")
    suites = data.get("suites")
    if not isinstance(suites, dict) or not suites:
        return errors + ["CI test manifest must contain a non-empty suites object"]

    for suite_name, config in suites.items():
        if not isinstance(suite_name, str) or not suite_name:
            errors.append("suite names must be non-empty strings")
            continue
        if not isinstance(config, dict):
            errors.append(f"{suite_name}: suite definition must be an object")
            continue
        modules = config.get("modules")
        if not isinstance(modules, list) or not modules:
            errors.append(f"{suite_name}: modules must be a non-empty list")
            continue
        if any(not isinstance(module, str) or not module.startswith("tests.test_") for module in modules):
            errors.append(f"{suite_name}: modules must be fully qualified tests.test_* names")
            continue
        if len(modules) != len(set(modules)):
            errors.append(f"{suite_name}: duplicate test modules are not allowed")
        for module in modules:
            module_path = root.joinpath(*module.split(".")).with_suffix(".py")
            if not module_path.is_file():
                errors.append(f"{suite_name}: test module file is missing: {module_path.relative_to(root)}")

        excluded = config.get("exclude_test_methods", [])
        if not isinstance(excluded, list) or any(not isinstance(name, str) or not name for name in excluded):
            errors.append(f"{suite_name}: exclude_test_methods must contain non-empty method names")
            continue
        if len(excluded) != len(set(excluded)):
            errors.append(f"{suite_name}: duplicate excluded test method names are not allowed")
        if excluded and all(root.joinpath(*m.split(".")).with_suffix(".py").is_file() for m in modules):
            try:
                loaded = unittest.defaultTestLoader.loadTestsFromNames(modules)
                available = {case._testMethodName for case in flatten(loaded)}
                unknown = sorted(set(excluded) - available)
                if unknown:
                    errors.append(f"{suite_name}: excluded test methods no longer exist: {', '.join(unknown)}")
            except (ImportError, AttributeError, TypeError) as exc:
                errors.append(f"{suite_name}: could not inspect excluded test methods: {exc}")
    return errors


def build_suite(name: str, manifest: dict[str, Any]) -> tuple[unittest.TestSuite, int, int]:
    """Build a named suite and apply its documented exclusions."""
    config = manifest["suites"].get(name)
    if config is None:
        raise ValueError(f"unknown CI test suite: {name}")
    loaded = unittest.defaultTestLoader.loadTestsFromNames(config["modules"])
    excluded = set(config.get("exclude_test_methods", []))
    cases = list(flatten(loaded))
    selected = [case for case in cases if case._testMethodName not in excluded]
    missing = excluded - {case._testMethodName for case in cases}
    if missing:
        raise ValueError(f"{name}: excluded test methods not found: {', '.join(sorted(missing))}")
    return unittest.TestSuite(selected), len(cases), len(cases) - len(selected)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", nargs="?", help="suite name from tests/ci_test_suites.json")
    parser.add_argument("--list", action="store_true", help="list available suites and module counts")
    args = parser.parse_args(argv)

    try:
        manifest = load_manifest()
        errors = validate_manifest(manifest)
        if errors:
            raise ValueError("invalid CI test manifest:\n- " + "\n- ".join(errors))
        if args.list:
            for name, config in manifest["suites"].items():
                excluded = len(config.get("exclude_test_methods", []))
                print(f"{name}: {len(config['modules'])} modules, {excluded} exclusions")
            return 0
        if not args.suite:
            parser.error("provide a suite name or use --list")
        suite, total, excluded = build_suite(args.suite, manifest)
    except ValueError as exc:
        print(f"CI test suite error: {exc}", file=sys.stderr)
        return 2

    print(f"Running CI suite '{args.suite}': {total - excluded} tests selected; {excluded} excluded by manifest.")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
