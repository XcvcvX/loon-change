"""Remove inactive Meituan rules while preserving separate Dianping handlers.

Meituan splash Rewrite entries cannot run while every Meituan host is excluded
from MITM, so they are removed along with Meituan-specific response scripts.
"""
from __future__ import annotations

import re


def _normalize(line: str) -> str:
    return re.sub(r"\\+", "", line).strip().lower()


def _is_dianping(line: str) -> bool:
    normalized = _normalize(line)
    return "tag=dianping" in normalized or "tag=dianping-2" in normalized


def _is_meituan_runtime(line: str) -> bool:
    normalized = _normalize(line)
    return (
        "meituan." in normalized
        or "tag=mt" in normalized
        or "tag=meituan-" in normalized
        or "scripts/meituan/" in normalized
        or "zenmofeishi_mt.js" in normalized
    )


def keep_only_meituan_splash_rules(plugin_text: str) -> str:
    """Remove Meituan rules/scripts and exclude every Meituan host from MITM."""
    output: list[str] = []
    section = ""
    removed = {"Rule": 0, "Rewrite": 0, "Script": 0, "MITM hosts": 0}

    for raw in plugin_text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            output.append(raw)
            continue

        if section == "Rule" and "meituan." in stripped.lower():
            removed["Rule"] += 1
            continue

        if section == "Rewrite" and "meituan." in _normalize(raw):
            # All three splash matchers are dormant without Meituan MITM.
            removed["Rewrite"] += 1
            continue

        if section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            removed["Script"] += 1
            continue

        if section == "MITM" and stripped.lower().startswith("hostname") and "=" in raw:
            key, value = raw.split("=", 1)
            hosts = [host.strip() for host in value.split(",") if host.strip()]
            # Full isolation test: even shared Meituan CDN hosts stay out of MITM.
            # Dianping image handlers remain configured but are dormant until
            # these shared hosts are deliberately re-enabled.
            kept = []
            for host in hosts:
                lower = host.lower()
                if "meituan." in lower:
                    removed["MITM hosts"] += 1
                    continue
                kept.append(host)
            raw = key + "= " + ", ".join(kept)

        output.append(raw)

    result = "\n".join(output)
    residual = []
    section = ""
    for raw in result.splitlines():
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            continue
        normalized = _normalize(raw)
        if section == "Rewrite" and "meituan." in normalized:
            residual.append(raw)
        elif section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            residual.append(raw)
        elif section == "MITM" and "meituan." in normalized:
            residual.append(raw)
    if residual:
        raise ValueError("non-splash Meituan rule/script/host survived filtering: " + residual[0])
    return result + ("\n" if plugin_text.endswith("\n") and not result.endswith("\n") else "")


def main() -> None:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Remove inactive Meituan rules and scripts from the generated plugin.")
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    original = path.read_text(encoding="utf-8-sig")
    filtered = keep_only_meituan_splash_rules(original)
    path.write_text(filtered, encoding="utf-8")
    print("Meituan splash Rewrite-only filter applied: " + str(path))


if __name__ == "__main__":
    main()
