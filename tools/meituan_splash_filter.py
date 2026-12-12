"""Keep only explicitly approved Meituan splash-ad blockers and one splash script.

This runs after source merging and all local optimizers, so upstream refreshes
cannot silently restore Meituan/waimai non-splash rules or response scripts.
Dianping handlers are separate-app handlers and are intentionally preserved.
"""
from __future__ import annotations

import re


MEITUAN_SPLASH_SCRIPT_TRIGGER = (
    "http-response ^https?:\\/\\/mop\\.meituan\\.com\\/api\\/entryModule"
    "\\/startupPicture(?:\\?|$) script-path=https://raw.githubusercontent.com/"
    "XcvcvX/loon-change/main/scripts/meituan/splash.js,tag=MEITUAN-SPLASH,requires-body=true"
)


def _normalize(line: str) -> str:
    return re.sub(r"\\\\+", "", line).strip().lower()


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


def _narrow_allowed_splash_rewrite(line: str) -> str | None:
    value = _normalize(line)
    if "wmapi.meituan.com" in value:
        if "/api/v" not in value or not ("openscreen" in value or "startpicture" in value):
            return None
        narrowed = re.sub(r"loadInfo\\|", "", line, flags=re.IGNORECASE)
        if "loadinfo" in _normalize(narrowed):
            return None
        return narrowed
    if "peisongapi.meituan.com" in value and "/client/getinitiateimage" in value:
        return line
    if "mall.meituan.com" in value and "/api/c/homepage/splash" in value:
        return line
    return None


def _insert_splash_script(output: list[str]) -> None:
    mitm_start = None
    for index, raw in enumerate(output):
        stripped = raw.strip()
        if stripped == "[Script]":
            insert_at = index + 1
            while insert_at < len(output):
                candidate = output[insert_at].strip()
                if candidate.startswith("[") and candidate.endswith("]"):
                    break
                insert_at += 1
            output.insert(insert_at, MEITUAN_SPLASH_SCRIPT_TRIGGER)
            return
        if stripped == "[MITM]" and mitm_start is None:
            mitm_start = index

    if mitm_start is not None:
        output[mitm_start:mitm_start] = ["[Script]", MEITUAN_SPLASH_SCRIPT_TRIGGER]
    else:
        output.extend(["[Script]", MEITUAN_SPLASH_SCRIPT_TRIGGER])


def keep_only_meituan_splash_rules(plugin_text: str) -> str:
    """Remove Meituan app rules/scripts except splash blockers and one splash handler."""
    output: list[str] = []
    section = ""
    splash_script_kept = False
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
            if _is_meituan_runtime(raw) and not _is_dianping(raw):
                if _normalize(raw) == _normalize(MEITUAN_SPLASH_SCRIPT_TRIGGER) and not splash_script_kept:
                    output.append(MEITUAN_SPLASH_SCRIPT_TRIGGER)
                    splash_script_kept = True
                else:
                    removed["Script"] += 1
                continue

        if section == "MITM" and stripped.lower().startswith("hostname") and "=" in raw:
            key, value = raw.split("=", 1)
            hosts = [host.strip() for host in value.split(",") if host.strip()]
            # These hosts are required by the splash handler or separate Dianping handlers.
            keep_shared = {"img.meituan.net", "ddplus.meituan.net", "mop.meituan.com"}
            kept = []
            for host in hosts:
                lower = host.lower()
                if "meituan." in lower and lower not in keep_shared:
                    removed["MITM hosts"] += 1
                    continue
                kept.append(host)
            if "mop.meituan.com" not in {host.lower() for host in kept}:
                kept.append("mop.meituan.com")
            raw = key + "= " + ", ".join(kept)

        output.append(raw)

    if not splash_script_kept:
        _insert_splash_script(output)

    result = "\\n".join(output)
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
        elif section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            if normalized != _normalize(MEITUAN_SPLASH_SCRIPT_TRIGGER):
                residual.append(raw)
    if residual:
        raise ValueError("non-splash Meituan rule/script survived filtering: " + residual[0])
    return result + ("\\n" if plugin_text.endswith("\\n") and not result.endswith("\\n") else "")


def main() -> None:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Keep only approved Meituan splash rules and script in a built Loon plugin.")
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    original = path.read_text(encoding="utf-8-sig")
    filtered = keep_only_meituan_splash_rules(original)
    path.write_text(filtered, encoding="utf-8")
    print("Meituan splash-only filter applied: " + str(path))


if __name__ == "__main__":
    main()
