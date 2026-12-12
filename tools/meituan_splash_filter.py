"""Keep only the three explicitly approved Meituan splash-ad blockers.

This runs after source merging and all local optimizers, so upstream refreshes
cannot silently restore Meituan/waimai non-splash rules or response scripts.
Dianping handlers are intentionally preserved: they belong to a separate app.
"""
from __future__ import annotations

import re


def _normalize(line: str) -> str:
    return re.sub(r"\\+", "", line).strip().lower()


def _is_allowed_splash_rewrite(line: str) -> bool:
    value = _normalize(line)
    if "wmapi.meituan.com" in value:
        return ("/api/v" in value and
                ("openscreen" in value or "startpicture" in value) and
                "loadinfo" not in value)
    if "peisongapi.meituan.com" in value:
        return "/client/getinitiateimage" in value
    if "mall.meituan.com" in value:
        return "/api/c/homepage/splash" in value
    return False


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
            if _is_allowed_splash_rewrite(raw):
                output.append(raw)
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
        if section == "Rewrite" and "meituan." in normalized and not _is_allowed_splash_rewrite(raw):
            residual.append(raw)
        elif section == "Script" and (
            "tag=mt" in normalized or "tag=meituan-" in normalized or
            "scripts/meituan/" in normalized or "zenmofeishi_mt.js" in normalized
        ):
            residual.append(raw)
    if residual:
        raise ValueError("non-splash Meituan rule/script survived filtering: " + residual[0])
    return result + ("\n" if plugin_text.endswith("\n") and not result.endswith("\n") else "")
