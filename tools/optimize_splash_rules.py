#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Consolidate audited splash-ad request matchers without weakening blocking.

Only exact, source-verified duplicate/overlapping rules are changed. The
canonical matchers remain endpoint-scoped; no host-wide block is introduced.
"""
from __future__ import annotations

import argparse
from pathlib import Path

PDD_MARKER = "# loon-change: canonical Pinduoduo splash endpoint block v1"
PDD_CANONICAL = (
    r"request if ${url} ~= /^https?:\\/\\/api\\.(?:pinduoduo|yangkeduo)\\.com"
    r"\\/api\\/cappuccino\\/splash/i then reject(404)"
)
PDD_LEGACY = (
    r"request if ${url} ~= /^https?:\\/\\/api\\.(pinduoduo|yangkeduo)\\.com"
    r"\\/api\\/cappuccino\\/splash/ then reject(404)",
    r"request if ${url} ~= /^https:\\/\\/api\\.(pinduoduo|yangkeduo)\\.com"
    r"\\/api\\/cappuccino\\/splash/i then reject(404)",
    r"request if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com"
    r"\\/api\\/cappuccino\\/splash/i then reject_dict(200)",
)

QUNAR_MARKER = "# loon-change: canonical Qunar splash endpoint block v1"
QUNAR_CANONICAL = r"^https?:\\/\\/homefront\\.qunar\\.com\\/front\\/splash\\/ad(?:\\?.*)?$ reject-dict"
QUNAR_LEGACY = (
    r"^https?:\\/\\/homefront\\.qunar\\.com\\/front\\/splash\\/ad reject-dict",
    r"^https?:\\/\\/homefront\\.qunar\\.com\\/front\\/splash\\/ad(?:\\?|$) reject",
    'response if ${url} ~= /^https:\\/\\/homefront\\.qunar\\.com\\/front\\/splash\\/ad(?:\\?.*)?$/ then response.body.mock("json", `{"bstatus":{"code":0,"des":"成功"},"data":{"sdkAdSwitch":false,"programmaticAd":false,"shakeSwitch":false,"maxShowTimes":0,"sdkMaxShowTimes":0}}`, 200)',
)


def _rewrite_section(lines: list[str]) -> list[str]:
    section = ""
    pdd_marked = sum(1 for line in lines if line.strip() == PDD_MARKER)
    qunar_marked = sum(1 for line in lines if line.strip() == QUNAR_MARKER)
    pdd_canonical = sum(1 for line in lines if line.strip() == PDD_CANONICAL)
    qunar_canonical = sum(1 for line in lines if line.strip() == QUNAR_CANONICAL)
    pdd_counts = {rule: 0 for rule in PDD_LEGACY}
    qunar_counts = {rule: 0 for rule in QUNAR_LEGACY}

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            continue
        if section == "Rewrite":
            if stripped in pdd_counts:
                pdd_counts[stripped] += 1
            if stripped in qunar_counts:
                qunar_counts[stripped] += 1

    if pdd_marked:
        if pdd_marked != 1 or pdd_canonical != 1 or any(pdd_counts.values()):
            raise ValueError("Pinduoduo splash canonical marker/inventory drift")
    elif pdd_canonical or any(pdd_counts[rule] != 1 for rule in PDD_LEGACY):
        raise ValueError("Pinduoduo splash rule inventory changed; refusing cleanup")

    if qunar_marked:
        if qunar_marked != 1 or qunar_canonical != 1 or any(qunar_counts.values()):
            raise ValueError("Qunar splash canonical marker/inventory drift")
    elif qunar_canonical or any(qunar_counts[rule] != 1 for rule in QUNAR_LEGACY):
        raise ValueError("Qunar splash rule inventory changed; refusing cleanup")

    if pdd_marked and qunar_marked:
        return list(lines)

    output: list[str] = []
    section = ""
    pdd_inserted = pdd_marked == 1
    qunar_inserted = qunar_marked == 1
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            output.append(raw)
            continue
        if section != "Rewrite":
            output.append(raw)
            continue

        if not pdd_inserted and stripped in PDD_LEGACY:
            if stripped == next(rule for rule in PDD_LEGACY if pdd_counts[rule] == 1):
                output.extend((PDD_MARKER, PDD_CANONICAL))
                pdd_inserted = True
            continue
        if not qunar_inserted and stripped in QUNAR_LEGACY:
            if stripped == next(rule for rule in QUNAR_LEGACY if qunar_counts[rule] == 1):
                output.extend((QUNAR_MARKER, QUNAR_CANONICAL))
                qunar_inserted = True
            continue
        output.append(raw)

    if not pdd_inserted or not qunar_inserted:
        raise ValueError("failed to place canonical splash rules")
    return output

def optimize_plugin(plugin: str) -> str:
    lines = plugin.splitlines()
    if sum(1 for line in lines if line.strip() == "[Rewrite]") != 1:
        raise ValueError("expected exactly one [Rewrite] section")
    result = "\n".join(_rewrite_section(lines))
    if plugin.endswith("\n"):
        result += "\n"
    # Re-run to enforce idempotence and fail closed on unexpected drift.
    if "\n".join(_rewrite_section(result.splitlines())) != result.rstrip("\n"):
        raise ValueError("splash rule optimization is not idempotent")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    original = path.read_text(encoding="utf-8-sig")
    optimized = optimize_plugin(original)
    path.write_text(optimized, encoding="utf-8")
    print("Splash rule conflicts consolidated: Pinduoduo and Qunar; endpoint-scoped blocking preserved.")


if __name__ == "__main__":
    main()
