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
    output: list[str] = []
    section = ""
    pdd_seen = False
    qunar_seen = False
    pdd_marked = PDD_MARKER in lines
    qunar_marked = QUNAR_MARKER in lines

    pdd_count = {rule: 0 for rule in PDD_LEGACY}
    qunar_count = {rule: 0 for rule in QUNAR_LEGACY}
    pdd_canonical_count = 0
    qunar_canonical_count = 0

    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            output.append(raw)
            continue
        if section != "Rewrite":
            output.append(raw)
            continue

        if stripped == PDD_MARKER or stripped == QUNAR_MARKER:
            output.append(raw)
            continue

        if stripped == PDD_CANONICAL:
            pdd_canonical_count += 1
            if not pdd_seen:
                output.extend((PDD_MARKER, PDD_CANONICAL))
                pdd_seen = True
            continue
        if stripped in pdd_count:
            pdd_count[stripped] += 1
            continue

        if stripped == QUNAR_CANONICAL:
            qunar_canonical_count += 1
            if not qunar_seen:
                output.extend((QUNAR_MARKER, QUNAR_CANONICAL))
                qunar_seen = True
            continue
        if stripped in qunar_count:
            qunar_count[stripped] += 1
            continue

        output.append(raw)

    if pdd_marked:
        if (lines.count(PDD_MARKER) != 1 or not pdd_seen
                or any(pdd_count.values()) or pdd_canonical_count != 1):
            raise ValueError("Pinduoduo splash canonical marker/inventory drift")
    else:
        if pdd_canonical_count != 0 or any(pdd_count[rule] != 1 for rule in PDD_LEGACY):
            raise ValueError("Pinduoduo splash rule inventory changed; refusing cleanup")
        # Insert at the position of the first legacy matcher, not at an
        # arbitrary section boundary.
        first = next(i for i, line in enumerate(lines) if line.strip() in PDD_LEGACY)
        section_start = max(i for i in range(first + 1) if lines[i].strip() == "[Rewrite]")
        insertion = sum(1 for line in lines[section_start + 1:first]
                        if line.strip() not in PDD_LEGACY)
        target = next(i for i, line in enumerate(output)
                      if line.strip() == "[Rewrite]") + 1 + insertion
        output[target:target] = [PDD_MARKER, PDD_CANONICAL]

    if qunar_marked:
        if (lines.count(QUNAR_MARKER) != 1 or not qunar_seen
                or any(qunar_count.values()) or qunar_canonical_count != 1):
            raise ValueError("Qunar splash canonical marker/inventory drift")
    else:
        if qunar_canonical_count != 0 or any(qunar_count[rule] != 1 for rule in QUNAR_LEGACY):
            raise ValueError("Qunar splash rule inventory changed; refusing cleanup")
        first = next(i for i, line in enumerate(lines) if line.strip() in QUNAR_LEGACY)
        section_start = max(i for i in range(first + 1) if lines[i].strip() == "[Rewrite]")
        insertion = sum(1 for line in lines[section_start + 1:first]
                        if line.strip() not in QUNAR_LEGACY)
        target = next(i for i, line in enumerate(output)
                      if line.strip() == "[Rewrite]") + 1 + insertion
        output[target:target] = [QUNAR_MARKER, QUNAR_CANONICAL]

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
