"""Keep only explicitly approved Meituan splash-ad Rewrite blockers.

No Meituan response-body script is retained: the user reports that it never
executes in Loon. Dianping handlers are separate-app handlers and remain intact.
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


def keep_only_meituan_splash_rules(plugin_text: str) -> str:
    """Keep only splash Rewrite blockers; remove Meituan scripts and their MITM host."""
    output: list[str] = []
    section = ""
    removed = {"Rule": 0, "Rewrite": 0, "Script": 0, "MITM hosts": 0}
    required_splash_hosts: set[str] = set()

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
                value = _normalize(narrowed)
                if "wmapi.meituan.com" in value:
                    required_splash_hosts.add("wmapi.meituan.com")
                elif "peisongapi.meituan.com" in value:
                    required_splash_hosts.add("peisongapi.meituan.com")
                elif "mall.meituan.com" in value:
                    required_splash_hosts.add("mall.meituan.com")
            else:
                removed["Rewrite"] += 1
            continue

        if section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            removed["Script"] += 1
            continue

        if section == "MITM" and stripped.lower().startswith("hostname") and "=" in raw:
            key, value = raw.split("=", 1)
            hosts = [host.strip() for host in value.split(",") if host.strip()]
            keep_shared = {"img.meituan.net", "ddplus.meituan.net"} | required_splash_hosts
            kept = []
            for host in hosts:
                lower = host.lower()
                if lower == "mop.meituan.com":
                    removed["MITM hosts"] += 1
                    continue
                if "meituan." in lower and lower not in keep_shared:
                    removed["MITM hosts"] += 1
                    continue
                kept.append(host)
            for host in sorted(required_splash_hosts):
                if host not in {item.lower() for item in kept}:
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
        if section == "Rewrite" and "meituan." in normalized and _narrow_allowed_splash_rewrite(raw) != raw:
            residual.append(raw)
        elif section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            residual.append(raw)
        elif section == "MITM" and "mop.meituan.com" in normalized:
            residual.append(raw)
    if residual:
        raise ValueError("non-splash Meituan rule/script/host survived filtering: " + residual[0])
    return result + ("\n" if plugin_text.endswith("\n") and not result.endswith("\n") else "")


def main() -> None:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Keep Meituan splash Rewrite blockers without response scripts.")
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    original = path.read_text(encoding="utf-8-sig")
    filtered = keep_only_meituan_splash_rules(original)
    path.write_text(filtered, encoding="utf-8")
    print("Meituan splash Rewrite-only filter applied: " + str(path))


if __name__ == "__main__":
    main()
