#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Replace legacy Fliggy rules with the pinned xingjiu29/Fliggy Loon plugin."""
import argparse
import re
from pathlib import Path

SECTIONS = ("Rule", "Rewrite", "Script", "MITM")
MANAGED_MARKER = "# Fliggy integration managed by tools/integrate_fliggy.py"
# Shared Alibaba telemetry endpoints are not Fliggy-specific ad hosts.
# Blocking them globally can trigger retry storms and break embedded Alipay/Taopiaopiao flows.
SHARED_MMSTAT_HOSTS = {"wgo.mmstat.com", "log.mmstat.com", "s-gm.mmstat.com"}
OLD_MMSTAT_HOSTS = SHARED_MMSTAT_HOSTS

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

def source_sections(text):
    _, _, parsed = parse_sections(text)
    missing = [name for name in SECTIONS if name not in parsed]
    if missing:
        raise ValueError("Fliggy source missing sections: " + ", ".join(missing))
    result = {
        name: [line.strip() for line in parsed[name]
               if line.strip() and not line.lstrip().startswith("#")]
        for name in SECTIONS
    }
    if not result["Rule"] or not result["Rewrite"] or len(result["Script"]) != 1:
        raise ValueError("Fliggy source must contain Rule, Rewrite and exactly one Script")
    if not any("acs.m.taobao.com" in line for line in result["MITM"]):
        raise ValueError("Fliggy source must declare acs.m.taobao.com in MITM")
    return result

def strip_managed(lines):
    for index, line in enumerate(lines):
        if line.strip().startswith(MANAGED_MARKER):
            return lines[:index]
    return list(lines)

def is_legacy_fliggy(section, line):
    lower = line.lower()
    if section == "Rule":
        match = re.match(r"^\s*DOMAIN(?:-SUFFIX)?\s*,\s*([^,]+)", line, re.I)
        if match:
            host = match.group(1).strip().lower()
            if host == "h-adashx.ut.fliggy.com" or host in OLD_MMSTAT_HOSTS:
                return True
        return "fliggy.com" in lower
    if section == "Rewrite":
        return any(token in lower for token in (
            r"mtop\.fliggy\.",
            r"mtop\.trip\.guide\.guess\.what\.you\.like",
            r"mtop\.trip\.traffic\.ai\.chat\.init",
            r"outfliggys\.m\.taobao\.com",
        ))
    if section == "Script":
        return (r"mtop\.fliggy\." in lower
                or "antiad/fliggy.js" in lower
                or "tag=fliggy" in lower)
    return False


SHADOWED_TFSUG_HOME_TOPBANNER_RULE = (
    r"request if ${url} ~= /mtop\.trip\.tfsug\.home\.topbanner/ then reject_dict(200)"
)
TFSUG_HOME_CATCHALL_RULE = (
    r"request if ${url} ~= /mtop\.trip\.tfsug\.home/ then reject_dict(200)"
)


def remove_shadowed_fliggy_rewrite_rules(lines):
    """Remove one identical-action matcher fully subsumed by the TFSUG home matcher."""
    def normalized(value):
        return re.sub(r"\\+/", "/", value.strip())

    narrow = normalized(SHADOWED_TFSUG_HOME_TOPBANNER_RULE)
    broad = normalized(TFSUG_HOME_CATCHALL_RULE)
    narrow_count = sum(normalized(line) == narrow for line in lines)
    broad_count = sum(normalized(line) == broad for line in lines)
    if narrow_count > 1 or broad_count > 1:
        raise ValueError("duplicate Fliggy TFSUG home rewrite inventory")
    if narrow_count == 0 or broad_count == 0:
        return list(lines), 0
    return [line for line in lines if normalized(line) != narrow], 1


def integrate(plugin_text, source_text, script_url, upstream_commit):
    if not re.match(r"^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[^/]+/scripts/fliggy/Fliggy\.js$", script_url):
        raise ValueError("script URL must be the repository's local Fliggy.js asset")
    if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
        raise ValueError("upstream_commit must be a 40-character Git SHA")

    additions = source_sections(source_text)
    # Keep Fliggy's dedicated ad host, but never import shared MMStat telemetry
    # rejects into the global rule set.
    additions["Rule"] = [
        line for line in additions["Rule"]
        if not re.match(
            r"^\\s*DOMAIN(?:-SUFFIX)?\\s*,\\s*(?:wgo|log|s-gm)\\.mmstat\\.com\\s*,",
            line,
            re.I,
        )
    ]
    additions["Rewrite"], _ = remove_shadowed_fliggy_rewrite_rules(additions["Rewrite"])
    header, order, sections = parse_sections(plugin_text)
    for required in SECTIONS:
        if required not in sections:
            raise ValueError("target plugin missing section: " + required)

    marker = MANAGED_MARKER + " (xingjiu29/Fliggy@" + upstream_commit + ")"
    for name in SECTIONS:
        current = strip_managed(sections[name])
        if name != "MITM":
            current = [line for line in current if not is_legacy_fliggy(name, line)]
            current = [line for line in current if line.strip() not in additions[name]]
            current = [line for line in current if line.strip()]
            if current:
                current.append("")
            current.append(marker)
            for line in additions[name]:
                if name == "Script":
                    line, count = re.subn(
                        r"script-path=https://raw\.githubusercontent\.com/xingjiu29/Fliggy/(?:refs/heads/main|[0-9a-f]{40})/Fliggy\.js",
                        "script-path=" + script_url,
                        line,
                    )
                    if count != 1:
                        raise ValueError("expected exactly one upstream Fliggy.js script URL")
                current.append(line)
            sections[name] = current
            continue

        host_found = False
        host_lines = []
        for line in current:
            if re.match(r"^\s*hostname\s*=", line, re.I):
                prefix, values = line.split("=", 1)
                hosts = [item.strip() for item in values.split(",") if item.strip()
                         and item.strip().lower() != "outfliggys.m.taobao.com"]
                host_found = any(item.lower() == "acs.m.taobao.com" for item in hosts)
                if not host_found:
                    hosts.append("acs.m.taobao.com")
                line = prefix.rstrip() + " = " + ", ".join(hosts)
            host_lines.append(line)
        if not host_found and not any(re.match(r"^\s*hostname\s*=", line, re.I)
                                      for line in host_lines):
            host_lines.append("hostname = acs.m.taobao.com")
        sections[name] = host_lines

    for index, line in enumerate(header):
        if line.startswith("#!sources=") and "xingjiu29-Fliggy" not in line:
            header[index] = line.rstrip() + "+xingjiu29-Fliggy"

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

    lowered = result.lower()
    if r"mtop\.fliggy.crm.(?:popresource|screen)" in lowered:
        raise ValueError("legacy Fliggy request matcher remains")
    if "antiad/fliggy.js" in lowered or "tag=fliggy-2" in lowered:
        raise ValueError("legacy Fliggy response script remains")
    if script_url not in result:
        raise ValueError("local Fliggy.js response script was not inserted")
    if result.count(MANAGED_MARKER) != 3:
        raise ValueError("Fliggy managed blocks are incomplete")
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
    print("[fliggy] replaced legacy handlers and integrated pinned source %s" % args.upstream_commit)

if __name__ == "__main__":
    main()
