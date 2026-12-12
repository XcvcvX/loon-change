"""Keep only the three explicitly approved Meituan splash-ad blockers.

This runs after source merging and all local optimizers, so upstream refreshes
cannot silently restore Meituan/waimai non-splash rules or response scripts.
Dianping handlers are intentionally preserved: they belong to a separate app.
"""
from __future__ import annotations

import re


def _normalize(line: str) -> str:
    return re.sub(r"\\+", "", line).strip().lower()


def _narrow_allowed_splash_rewrite(line: str) -> str | None:
    value = _normalize(line)
    if "wmapi.meituan.com" in value:
        if "/api/v" not in value or not ("openscreen" in value or "startpicture" in value):
            return None
        narrowed = re.sub(r"loadInfo\|", "", line, flags=re.IGNORECASE)
        if "loadinfo" in _normalize(narrowed):
            return None
        return narrowed
    if "peisongapi.meituan.com" in value and "/client/getinitiateimage" in value:
        return line
    if "mall.meituan.com" in value and "/api/c/homepage/splash" in value:
        return line
    return None


def keep_only_meituan_splash_rules(plugin_text: str) -> str:
    """Remove Meituan app rules/scripts except the three splash endpoints."""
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
            narrowed = _narrow_allowed_splash_rewrite(raw)
            if narrowed is not None:
                output.append(narrowed)
            else:
                removed["Rewrite"] += 1
            continue

        if section == "Script":
            normalized = _normalize(raw)
            is_dianping = "tag=dianping" in normalized or "tag=dianping-2" in normalized
            is_meituan_runtime = (
                "meituan." in normalized or
                "tag=mt" in normalized or
                "tag=meituan-" in normalized or
                "scripts/meituan/" in normalized or
                "zenmofeishi_mt.js" in normalized
            )
            if is_meituan_runtime and not is_dianping:
                removed["Script"] += 1
                continue

        if section == "MITM" and stripped.lower().startswith("hostname") and "=" in raw:
            key, value = raw.split("=", 1)
            hosts = [host.strip() for host in value.split(",") if host.strip()]
            # These two hosts are shared with the separate Dianping handlers.
            keep_shared_dianping = {"img.meituan.net", "ddplus.meituan.net"}
            kept = []
            for host in hosts:
                lower = host.lower()
                if "meituan." in lower and lower not in keep_shared_dianping:
                    removed["MITM hosts"] += 1
                    continue
                kept.append(host)
            raw = key + "= " + ", ".join(kept)

        output.append(raw)

    result = "\n".join(output)
    # Guard against accidental upstream additions or a typo in the allowlist.
    residual = []
    section = ""
    for raw in result.splitlines():
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            continue
        normalized = _normalize(raw)
        if section == "Rewrite" and "meituan." in normalized and _narrow_allowed_splash_rewrite(raw) != raw:
            residual.append(raw)
        elif section == "Script" and (
            "tag=mt" in normalized or "tag=meituan-" in normalized or
            "scripts/meituan/" in normalized or "zenmofeishi_mt.js" in normalized
        ):
            residual.append(raw)
    if residual:
        raise ValueError("non-splash Meituan rule/script survived filtering: " + residual[0])
    return result + ("\n" if plugin_text.endswith("\n") and not result.endswith("\n") else "")


def main() -> None:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Keep only approved Meituan splash rules in a built Loon plugin.")
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    original = path.read_text(encoding="utf-8-sig")
    filtered = keep_only_meituan_splash_rules(original)
    path.write_text(filtered, encoding="utf-8")
    print("Meituan splash-only filter applied: " + str(path))


if __name__ == "__main__":
    main()
