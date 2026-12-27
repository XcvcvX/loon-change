#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Replace legacy zirawell BaiduMap entries with the pinned xingjiu29/BaiduMap plugin.

Local changes versus upstream: argument names are prefixed with ``bdmap_``
(the upstream ``home_hide_feed`` collides with an existing Dianping argument
in the aggregate), and a ``bdmap_tab_hide_surrounding`` switch (default on)
is added so the forked runtime script also hides the bottom "周边" tab.
"""
import argparse
import re
from pathlib import Path

SECTIONS = ("Argument", "Rule", "Rewrite", "Script")
MANAGED_MARKER = "# BaiduMap integration managed by tools/integrate_baidumap.py"
ARG_PREFIX = "bdmap_"
SURROUNDING_ARGUMENT = (
    "bdmap_tab_hide_surrounding = switch, true, tag = 百度地图-底栏-隐藏周边, "
    "desc = 隐藏底栏「周边」标签，配合隐藏出行问想想与打车可精简为 首页/我的 两栏"
)
# Legacy zirawell-BaiduMap entries superseded by the xingjiu29 plugin.
# DOMAIN,afd.baidu.com,REJECT and the HTTPDNS IP-CIDR are kept: valid
# ad/HTTPDNS blocks the new plugin does not carry, and provenance coverage
# and source-health verification rely on them.
LEGACY_RULES = {
    "DOMAIN,lc.map.baidu.com,REJECT",
}
LEGACY_REWRITES = {
    r"^https?:\/\/dss0\.bdstatic\.com\/-0U0bnSm1A5BphGlnYG\/ reject-200",
    r"request if ${url} ~= /^https?:\/\/dss0\.bdstatic\.com\/.+\/tam-ogel\/.+\.(?:jpg|mp4)/ then reject(404)",
    r"request if ${url} ~= /^https?:\/\/tb1\.bdstatic\.com\/tb\/cms\/ngmis\/adsense\/*.jpg/ then reject(404)",
    r"^https?:\/\/tb2\.bdstatic\.com\/tb\/mobile\/spb\/widget\/jump reject-img",
    r"^https?:\/\/ss0\.bdstatic\.com/.+?_\d{3}_\d{4}\.jpg reject-200",
    r"^https?:\/\/gss0\.bdstatic\.com\/.+?\/static\/wiseindex\/img\/bd_red_packet\.png reject-img",
    r"^https?:\/\/newclient\.map\.baidu\.com\/feed\/govui\/rich_content reject-dict",
    r"^https?:\/\/api\.map\.baidu\.com\/\?qt=verify reject-dict",
}
LEGACY_MITM_HOSTS = {
    "dss0.bdstatic.com", "tb1.bdstatic.com", "tb2.bdstatic.com",
    "ss0.bdstatic.com", "gss0.bdstatic.com",
}


def parse_sections(text):
    header, order, sections, current = [], [], {}, None
    for line in text.splitlines():
        match = re.match(r"^\[([^\]]+)\]\s*$", line.strip())
        if match:
            current = match.group(1)
            if current.lower() == "mitm":
                current = "MITM"
            if current in sections:
                raise ValueError("duplicate section: " + current)
            order.append(current)
            sections[current] = []
        elif current is None:
            header.append(line)
        else:
            sections[current].append(line)
    return header, order, sections


def _argument_names(lines):
    names = []
    for line in lines:
        match = re.match(r"^([A-Za-z0-9_]+)\s*=", line.strip())
        if not match:
            raise ValueError("unparseable BaiduMap argument line: " + line)
        names.append(match.group(1))
    return names


def source_sections(text, script_url):
    _, _, parsed = parse_sections(text)
    missing = [name for name in SECTIONS + ("MITM",) if name not in parsed]
    if missing:
        raise ValueError("BaiduMap source missing sections: " + ", ".join(missing))
    result = {
        name: [line.strip() for line in parsed[name]
               if line.strip() and not line.lstrip().startswith("#")]
        for name in SECTIONS
    }
    if not result["Rule"] or not result["Rewrite"] or len(result["Script"]) != 6:
        raise ValueError("BaiduMap source must contain Rule, Rewrite and exactly six Scripts")
    names = _argument_names(result["Argument"])
    if "tab_hide_ai" not in names or "tab_hide_taxi" not in names:
        raise ValueError("BaiduMap source must declare tab_hide_ai/tab_hide_taxi arguments")

    # Prefix argument names and insert the surrounding-tab switch after taxi.
    arguments = []
    for line, name in zip(result["Argument"], names):
        arguments.append(ARG_PREFIX + line)
        if name == "tab_hide_taxi":
            arguments.append(SURROUNDING_ARGUMENT)
    result["Argument"] = arguments

    # Normalize rule spacing to the aggregate convention (no spaces);
    # provenance coverage checks compare exact lines.
    result["Rule"] = [re.sub(r"\s+", "", line) for line in result["Rule"]]
    # Repository policy: host-wide telemetry/log blocks are not ad delivery
    # (see NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES in apply_local_overrides.py).
    result["Rule"] = [line for line in result["Rule"]
                      if line != "DOMAIN,mobads-logs.baidu.com,REJECT"]

    prefixed = [ARG_PREFIX + name for name in names]
    prefixed.insert(prefixed.index(ARG_PREFIX + "tab_hide_taxi") + 1,
                    ARG_PREFIX + "tab_hide_surrounding")
    scripts = []
    for line in result["Script"]:
        line, count = re.subn(
            r"script-path=https://raw\.githubusercontent\.com/xingjiu29/BaiduMap/(?:main|[0-9a-f]{40})/BaiduMap\.js",
            "script-path=" + script_url,
            line,
        )
        if count != 1:
            raise ValueError("expected exactly one upstream BaiduMap.js script URL")
        if "argument={" in line:
            line, count = re.subn(
                r"argument=\{[^}]*\}",
                "argument={" + ",".join(prefixed) + "}",
                line,
            )
            if count != 1:
                raise ValueError("expected exactly one BaiduMap argument list")
        scripts.append(line)
    result["Script"] = scripts

    hosts = []
    for line in parsed["MITM"]:
        if re.match(r"^\s*hostname\s*=", line, re.I):
            hosts = [item.strip() for item in line.split("=", 1)[1].split(",")
                     if item.strip()]
    if "newclient.map.baidu.com" not in hosts:
        raise ValueError("BaiduMap source must declare newclient.map.baidu.com in MITM")
    result["MITM"] = hosts
    return result


def strip_managed(lines, managed_lines):
    """Remove the marker and our own previously integrated lines only.

    Other pipeline optimizers may append entries after the managed block
    between apply_local_overrides runs; truncating at the marker would
    delete those, so removal is by exact line identity.
    """
    managed = {line.strip() for line in managed_lines}
    return [line for line in lines
            if not line.strip().startswith(MANAGED_MARKER)
            and line.strip() not in managed
            and _normalize_rule(line) not in {_normalize_rule(item) for item in managed_lines}]


def _normalize_rule(line):
    return re.sub(r"\s+", "", line.strip())


def is_legacy(section, line):
    stripped = line.strip()
    if section == "Rule":
        return _normalize_rule(stripped) in LEGACY_RULES
    if section == "Rewrite":
        return stripped in LEGACY_REWRITES
    if section == "Script":
        lower = stripped.lower()
        # Drop the ineffective legacy qt=ads handler; keep our forked script.
        return ("newclient" in lower and "qt=ads" in lower
                and "scripts/baidumap/baidumap.js" not in lower)
    if section == "Argument":
        return stripped.startswith(ARG_PREFIX)
    return False


def integrate(plugin_text, source_text, script_url, upstream_commit):
    if not re.match(r"^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[^/]+/scripts/baidumap/BaiduMap\.js$", script_url):
        raise ValueError("script URL must be the repository's local BaiduMap.js asset")
    if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
        raise ValueError("upstream_commit must be a 40-character Git SHA")

    additions = source_sections(source_text, script_url)
    header, order, sections = parse_sections(plugin_text)
    for required in SECTIONS + ("MITM",):
        if required not in sections:
            raise ValueError("target plugin missing section: " + required)

    marker = MANAGED_MARKER + " (xingjiu29/BaiduMap@" + upstream_commit + ")"
    for name in SECTIONS:
        current = strip_managed(sections[name], additions[name])
        current = [line for line in current if not is_legacy(name, line)]
        if name == "Rule":
            existing = {_normalize_rule(line) for line in current}
            suffix_covered = set()
            for line in current:
                match = re.match(r"DOMAIN-SUFFIX,([^,]+),REJECT$", _normalize_rule(line))
                if match:
                    suffix_covered.add(match.group(1).lower())
            kept = []
            for line in additions[name]:
                if _normalize_rule(line) in existing:
                    continue
                match = re.match(r"DOMAIN,([^,]+),REJECT$", _normalize_rule(line))
                if match and match.group(1).lower() in suffix_covered:
                    continue
                kept.append(line)
            additions[name] = kept
        else:
            existing = {line.strip() for line in current}
            additions[name] = [line for line in additions[name]
                               if line.strip() not in existing]
        current = [line for line in current if line.strip()]
        if current:
            current.append("")
        current.append(marker)
        current.extend(additions[name])
        sections[name] = current

    # MITM: add the new hosts, drop legacy bdstatic hosts orphaned above.
    host_lines = []
    for line in sections["MITM"]:
        if re.match(r"^\s*hostname\s*=", line, re.I):
            prefix, values = line.split("=", 1)
            hosts = [item.strip() for item in values.split(",")
                     if item.strip() and item.strip().lower() not in LEGACY_MITM_HOSTS]
            for host in additions["MITM"]:
                if host not in hosts:
                    hosts.append(host)
            line = prefix.rstrip() + " = " + ", ".join(hosts)
        host_lines.append(line)
    if not any(re.match(r"^\s*hostname\s*=", line, re.I) for line in host_lines):
        host_lines.append("hostname = " + ", ".join(additions["MITM"]))
    sections["MITM"] = host_lines

    for index, line in enumerate(header):
        if line.startswith("#!sources="):
            sources = [item for item in line[len("#!sources="):].split("+")
                       if item and item != "zirawell-BaiduMap"]
            if "xingjiu29-BaiduMap" not in sources:
                sources.append("xingjiu29-BaiduMap")
            header[index] = "#!sources=" + "+".join(sources)

    output = list(header)
    while output and not output[-1].strip():
        output.pop()
    for name in order:
        rows = sections[name]
        while rows and not rows[-1].strip():
            rows.pop()
        output.extend(["", "[" + name + "]"])
        output.extend(rows)
    result = "\n".join(output).rstrip() + "\n"

    if script_url not in result:
        raise ValueError("local BaiduMap.js script was not inserted")
    if result.count(MANAGED_MARKER) != len(SECTIONS):
        raise ValueError("BaiduMap managed blocks are incomplete")
    if "bdmap_tab_hide_surrounding" not in result:
        raise ValueError("surrounding-tab switch was not inserted")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--source-plugin", required=True)
    parser.add_argument("--script-url", required=True)
    parser.add_argument("--upstream-commit", required=True)
    args = parser.parse_args()
    plugin = Path(args.plugin)
    source = Path(args.source_plugin)
    output = integrate(
        plugin.read_text(encoding="utf-8-sig"),
        source.read_text(encoding="utf-8-sig"),
        args.script_url,
        args.upstream_commit,
    )
    plugin.write_text(output, encoding="utf-8")
    print("[baidumap] replaced legacy handlers and integrated pinned source %s"
          % args.upstream_commit)


if __name__ == "__main__":
    main()
