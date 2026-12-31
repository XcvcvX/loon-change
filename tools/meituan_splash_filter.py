"""Keep device-verified, narrowly scoped Meituan Waimai splash filters.


The brandCpt image matcher and wmapi v7 startup-material request matcher were
confirmed by the user on-device. The wmapi rule is retained as a request-stage
rewrite and its host is explicitly included in MITM. Other legacy image/CDN/
configuration rules remain excluded unless separately verified.

The exact Soul rule for impdsp.meituan.com is separately allowlisted: it is a
third-party ad server used by Soul, not a Meituan Waimai app endpoint.
"""
from __future__ import annotations

import re

MEITUAN_WAIMAI_REWRITE_RULES = (
    # Retain the device-verified Waimai splash image and startup-material request matchers.
    r'request if ${url} ~= /^https?:\/\/img\.meituan\.net\/bizad\/bizad_brandCpt_\d+\.jpg/i then reject(404)',
    # User repeatedly confirmed this request-stage endpoint blocks startup ad material.
    r'request if ${url} ~= /^https?:\/\/wmapi\.meituan\.com\/api\/v7\/(loadInfo|openscreen|startpicture)\?/i then reject_dict(200)',
)
# This independent Soul ad-server rule happens to use a Meituan-owned domain.
# It is not a Meituan/Waimai app rule and must survive the Waimai-only filter.
MEITUAN_CROSS_APP_AD_RULES = (
    "DOMAIN,impdsp.meituan.com,REJECT",
)

# Upstream currently reintroduces these legacy HTTPDNS blocks on every rebuild.
# Keep the diagnostic bypass durable in the production generation pipeline.
MEITUAN_HTTPDNS_BLOCK_RULES = (
    "IP-CIDR,103.37.155.60/32,REJECT,no-resolve",
    r'URL-REGEX, "^http:\/\/103\.37\.155\.60\/fetch", REJECT',
    r'request if ${url} ~= /^https?:\/\/103\.37\.155\.60\/fetch/ then reject(404)',
    r'request if ${url} ~= /^http:\/\/103\.37\.155\.60\/fetch/i then reject(200)',
)

MEITUAN_WAIMAI_MITM_HOSTS = (
    "img.meituan.net",
    "wmapi.meituan.com",
    # xingjiu29/Meituan-Waimai integration hosts (tools/integrate_meituan.py);
    # its rules/rewrites/scripts are re-added by the final
    # apply_local_overrides pass after this filter.
    "portal-portm.meituan.com",
    "h.meituan.com",
    "scapi.waimai.meituan.com",
    "hcapi.waimai.meituan.com",
    "i.waimai.meituan.com",
    "sqt.meituan.com",
    "mads.meituan.com",
    "httpdns.meituan.com",
    "httpdnsvip.meituan.com",
    "httpdnsmultiapi.meituan.com",
    "httpdnsmultiapivip.meituan.com",
)


def _normalize(line: str) -> str:
    # Exact rule identity must preserve regex escapes.
    return line.strip().lower()


def _contains_meituan(line: str) -> bool:
    # Host detection is separate: regex-escaped dots must still identify the domain.
    return "meituan." in line.lower().replace("\\", "")



def _is_legacy_httpdns_block(line: str) -> bool:
    """Match legacy HTTPDNS blocks despite equivalent regex escaping variants."""
    normalized = line.strip().lower()
    compact = normalized.replace("\\", "")
    if compact.startswith("ip-cidr,103.37.155.60/32,"):
        return True
    return (
        "103.37.155.60" in compact
        and "/fetch" in compact
        and (
            normalized.startswith("url-regex,")
            or normalized.startswith("request if ${url}")
        )
    )


def _allowed_rule(line: str) -> bool:
    normalized = _normalize(line)
    return normalized in {_normalize(rule) for rule in MEITUAN_CROSS_APP_AD_RULES}


def _allowed_rewrite(line: str) -> bool:
    normalized = _normalize(line)
    return normalized in {_normalize(rule) for rule in MEITUAN_WAIMAI_REWRITE_RULES}


def _is_dianping(line: str) -> bool:
    normalized = _normalize(line)
    return "tag=dianping" in normalized or "tag=dianping-2" in normalized


def _is_meituan_runtime(line: str) -> bool:
    normalized = _normalize(line)
    return (
        _contains_meituan(line)
        or "tag=mt" in normalized
        or "tag=meituan-" in normalized
        or "scripts/meituan/" in normalized
        or "zenmofeishi_mt.js" in normalized
    )


def keep_only_meituan_splash_rules(plugin_text: str) -> str:
    """Remove unrelated Meituan entries; retain only path-scoped Waimai filters."""
    output: list[str] = []
    section = ""
    seen_rewrites: set[str] = set()
    removed = {"Rule": 0, "Rewrite": 0, "Script": 0, "MITM hosts": 0}

    for raw in plugin_text.splitlines():
        stripped = raw.strip()
        if _is_legacy_httpdns_block(stripped):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            output.append(raw)
            continue

        if section == "Rule" and _contains_meituan(stripped):
            if _allowed_rule(stripped):
                output.append(raw)
            else:
                removed["Rule"] += 1
            continue

        if section == "Rewrite" and _contains_meituan(raw):
            if _allowed_rewrite(raw):
                normalized = _normalize(raw)
                if normalized not in seen_rewrites:
                    output.append(raw)
                    seen_rewrites.add(normalized)
            else:
                removed["Rewrite"] += 1
            continue

        if section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            removed["Script"] += 1
            continue

        if section == "MITM" and stripped.lower().startswith("hostname") and "=" in raw:
            key, value = raw.split("=", 1)
            hosts = [host.strip() for host in value.split(",") if host.strip()]
            kept = []
            for host in hosts:
                lower = host.lower()
                if "meituan." in lower and lower not in MEITUAN_WAIMAI_MITM_HOSTS:
                    removed["MITM hosts"] += 1
                    continue
                if host not in kept:
                    kept.append(host)
            raw = key + "= " + ", ".join(kept)

        output.append(raw)

    # Ensure both device-verified Waimai matchers are present exactly once.
    # Never widen these path matchers into host-wide image or API rejects.
    rewrite_indexes = [i for i, line in enumerate(output) if line.strip() == "[Rewrite]"]
    if len(rewrite_indexes) != 1:
        raise ValueError("expected exactly one [Rewrite] section")
    rewrite_index = rewrite_indexes[0]
    existing = set()
    in_rewrite = False
    for line in output:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_rewrite = stripped == "[Rewrite]"
            continue
        if in_rewrite and _allowed_rewrite(line):
            existing.add(_normalize(line))
    missing = [rule for rule in MEITUAN_WAIMAI_REWRITE_RULES if _normalize(rule) not in existing]
    if missing:
        output[rewrite_index + 1:rewrite_index + 1] = [
            "# Meituan Waimai: path-scoped splash filters; source fmz200/wool_scripts @ "
            + "0cf9c3c5167584d3a4103acc715d7d17963e7abb",
            "# Deliberately omit goodsawardpic to avoid overlapping Dianping's image response handler.",
            *missing,
        ]

    # Keep only the narrowly scoped hosts required by the retained Waimai matchers.
    mitm_indexes = [i for i, line in enumerate(output) if line.strip() == "[MITM]"]
    if len(mitm_indexes) != 1:
        raise ValueError("expected exactly one [MITM] section")
    mitm_index = mitm_indexes[0]
    hostname_indexes = []
    in_mitm = False
    for i, line in enumerate(output):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_mitm = stripped == "[MITM]"
            continue
        if in_mitm and stripped.lower().startswith("hostname") and "=" in line:
            hostname_indexes.append(i)
    if len(hostname_indexes) != 1:
        raise ValueError("expected exactly one MITM hostname declaration")
    host_index = hostname_indexes[0]
    prefix, raw_hosts = output[host_index].split("=", 1)
    hosts = [host.strip() for host in raw_hosts.split(",") if host.strip()]
    for host in MEITUAN_WAIMAI_MITM_HOSTS:
        if host not in hosts:
            hosts.append(host)
    output[host_index] = prefix.rstrip() + " = " + ", ".join(hosts)

    result = "\n".join(output)
    residual = []
    section = ""
    mitm_hosts = []
    for raw in result.splitlines():
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1]
            continue
        normalized = _normalize(raw)
        if section == "Rule" and _contains_meituan(raw) and not _allowed_rule(raw):
            residual.append(raw)
        elif section == "Rewrite" and _contains_meituan(raw) and not _allowed_rewrite(raw):
            residual.append(raw)
        elif section == "Script" and _is_meituan_runtime(raw) and not _is_dianping(raw):
            residual.append(raw)
        elif section == "MITM" and stripped.lower().startswith("hostname") and "=" in raw:
            _, value = raw.split("=", 1)
            mitm_hosts = [host.strip().lower() for host in value.split(",") if host.strip()]
            if any("meituan." in host and host not in MEITUAN_WAIMAI_MITM_HOSTS for host in mitm_hosts):
                residual.append(raw)
    if residual:
        raise ValueError("unapproved Meituan rule/script/host survived filtering: " + residual[0])
    if any(_is_legacy_httpdns_block(line) for line in result.splitlines()):
        raise ValueError("legacy Meituan HTTPDNS block survived filtering")
    if not set(MEITUAN_WAIMAI_MITM_HOSTS).issubset(set(mitm_hosts)):
        raise ValueError("required Waimai image MITM hosts are missing")
    if sum(1 for line in result.splitlines() if _allowed_rewrite(line)) != len(MEITUAN_WAIMAI_REWRITE_RULES):
        raise ValueError("Waimai path filters are missing or duplicated")
    return result + ("\n" if plugin_text.endswith("\n") and not result.endswith("\n") else "")


def main() -> None:
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Keep reviewed path-scoped Meituan Waimai splash filters.")
    parser.add_argument("--plugin", required=True)
    args = parser.parse_args()
    path = Path(args.plugin)
    original = path.read_text(encoding="utf-8-sig")
    filtered = keep_only_meituan_splash_rules(original)
    path.write_text(filtered, encoding="utf-8")
    print("Meituan Waimai path-scoped splash filters applied: " + str(path))


if __name__ == "__main__":
    main()
