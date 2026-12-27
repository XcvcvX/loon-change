#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integrate the pinned xingjiu29 Taobao / 1688 / Cainiao plugins.

Local changes versus upstream: argument names are prefixed (``tb_`` for
Taobao, ``ali1688_`` for 1688; both declare ``tab_hide_jujia`` and share
the ``tab_hide_*``/``home_hide_*`` namespace with existing aggregate
arguments), runtime scripts are forked into this repository with the
same prefixes applied, and cross-plugin overlaps are deduplicated:

- Taobao's two Alibaba IP-CIDR QUIC/non-HTTPS rules are dropped in
  favour of 1688's superset (it adds 47.246.0.0/16).
- ``adashx.m.taobao.com`` / ``h-adashx.ut.taobao.com`` are dropped per
  the repository telemetry policy (NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES).
- DIRECT rules that conflict with an existing aggregate REJECT for the
  same host (atoken.m.taobao.com, hudong.alicdn.com) are dropped so the
  current blocking behaviour does not regress; the remaining DIRECT
  rules land at the end of [Rule], after every existing REJECT, so the
  wide cainiao.com/alicdn.com suffix DIRECTs cannot shadow them.
- Legacy zirawell Cainiao reject-dict rewrites superseded by the new
  mock-response-body rewrites, and the legacy Taobao splash scripts
  superseded by the new reject-dict + script coverage, are removed.
  Non-superseded legacy Cainiao entries stay.

Taobao and 1688 script triggers overlap on relationrecommend /
upp.service.gateway exactly as upstream ships them (and as both
standalone plugins already ran side by side); each script dispatches
internally by API, so the triggers are kept verbatim.
"""
import argparse
import re
from pathlib import Path

SECTIONS = ("Argument", "Rule", "Rewrite", "Script")

APPS = {
    "taobao": {
        "repo": "xingjiu29/Taobao",
        "source_name": "xingjiu29-Taobao",
        "prefix": "tb_",
        "script_file": "Taobao.js",
        "script_count": 5,
        "marker": "# Taobao integration managed by tools/integrate_ali_trio.py",
    },
    "1688": {
        "repo": "xingjiu29/1688",
        "source_name": "xingjiu29-1688",
        "prefix": "ali1688_",
        "script_file": "1688.js",
        "script_count": 1,
        "marker": "# 1688 integration managed by tools/integrate_ali_trio.py",
    },
    "cainiao": {
        "repo": "xingjiu29/Cainiao",
        "source_name": "xingjiu29-Cainiao",
        "prefix": "",
        "script_file": "Cainiao.js",
        "script_count": 5,
        "marker": "# Cainiao integration managed by tools/integrate_ali_trio.py",
    },
}

# Repository telemetry policy (see apply_local_overrides.py).
TELEMETRY_RULES = {
    "DOMAIN,adashx.m.taobao.com,REJECT",
    "DOMAIN,h-adashx.ut.taobao.com,REJECT",
    # Forbidden by optimization_output_invariants.json (repo policy
    # removed this ByteDance config host from the aggregate).
    "DOMAIN,tnc3-alisc1.zijieapi.com,REJECT-NO-DROP",
    # Repo already scopes ossgw ad creatives by path rewrite
    # (scope_taobao_ossgw_ad_assets fail-closes on other ossgw rules);
    # the upstream host-wide DIRECT is unnecessary under GEOIP-CN DIRECT.
    "DOMAIN,ossgw.alicdn.com,DIRECT",
}
# Taobao IP-CIDR pair superseded by the 1688 superset.
SUPERSEDED_RULES = {
    "AND,((PROTOCOL,QUIC),(OR,((IP-CIDR,59.82.0.0/16,no-resolve),"
    "(IP-CIDR,203.119.0.0/16,no-resolve),(IP-CIDR,106.11.0.0/16,no-resolve),"
    "(IP-CIDR,140.205.0.0/16,no-resolve)))),REJECT",
    "AND,((DEST-PORT,443),(PROTOCOL,TCP),(NOT,((PROTOCOL,HTTPS))),"
    "(OR,((IP-CIDR,59.82.0.0/16,no-resolve),(IP-CIDR,203.119.0.0/16,no-resolve),"
    "(IP-CIDR,106.11.0.0/16,no-resolve),(IP-CIDR,140.205.0.0/16,no-resolve)))),REJECT",
}
# Legacy zirawell Cainiao reject-dict rewrites now covered more
# specifically by Cainiao mock-response-body rewrites.
LEGACY_REWRITES = {
    r"^https?:\/\/cn-acs\.m\.cainiao\.com\/gw\/mtop\.cainiao\.adkeyword\.get reject-dict",
    r"^https?:\/\/cn-acs\.m\.cainiao\.com\/gw\/mtop\.cainiao\.guoguo\.nbnetflow\.ads reject-dict",
    r"^https?:\/\/cn-acs\.m\.cainiao\.com\/gw\/mtop\.com\.cainiao\.longquan\.place\.getpageresourcecontent reject-dict",
    r"^https?:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.cainiao\.adx\.flyad\.getad reject-dict",
    r"^https?:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.cainiao\.guoguo\.nbnetflow\.ads reject-dict",
    r"^https?:\/\/netflow-mtop\.cainiao\.com\/gw\/mtop\.cainiao\.guoguo\.nbnetflow\.ads reject-dict",
    r"^https?:\/\/cn-acs\.m\.cainiao\.com\/h5\/mtop\.cainiao\.guoguo\.tdwxgateway\.ads reject-dict",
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


def _normalize_rule(line):
    return re.sub(r"\s+", "", line.strip())


def source_sections(app, text, script_url):
    cfg = APPS[app]
    _, _, parsed = parse_sections(text)
    required = [name for name in ("Rule", "Rewrite", "Script", "MITM")
                if name not in parsed]
    if cfg["prefix"] and "Argument" not in parsed:
        required.append("Argument")
    if required:
        raise ValueError("%s source missing sections: %s"
                         % (app, ", ".join(required)))
    result = {
        name: [line.strip() for line in parsed.get(name, [])
               if line.strip() and not line.lstrip().startswith("#")]
        for name in SECTIONS
    }
    if (not result["Rule"] or not result["Rewrite"]
            or len(result["Script"]) != cfg["script_count"]):
        raise ValueError("%s source must contain Rule, Rewrite and exactly "
                         "%d Scripts" % (app, cfg["script_count"]))

    names = []
    for line in result["Argument"]:
        match = re.match(r"^([A-Za-z0-9_]+)\s*=", line)
        if not match:
            raise ValueError("unparseable %s argument line: %s" % (app, line))
        names.append(match.group(1))
    if cfg["prefix"]:
        result["Argument"] = [cfg["prefix"] + line
                              for line in result["Argument"]]

    result["Rule"] = [line for line in
                      (_normalize_rule(item) for item in result["Rule"])
                      if line not in TELEMETRY_RULES
                      and line not in SUPERSEDED_RULES]

    prefixed = [cfg["prefix"] + name for name in names]
    scripts = []
    for line in result["Script"]:
        line, count = re.subn(
            r"script-path=https://raw\.githubusercontent\.com/"
            + re.escape(cfg["repo"])
            + r"/(?:refs/heads/main|main|[0-9a-f]{40})/"
            + re.escape(cfg["script_file"]),
            "script-path=" + script_url,
            line,
        )
        if count != 1:
            raise ValueError("expected exactly one upstream %s script URL"
                             % cfg["script_file"])
        if "argument={" in line:
            line, count = re.subn(
                r"argument=\{[^}]*\}",
                "argument={" + ",".join(prefixed) + "}",
                line,
            )
            if count != 1:
                raise ValueError("expected exactly one %s argument list" % app)
        scripts.append(line)
    result["Script"] = scripts

    hosts = []
    for line in parsed["MITM"]:
        if re.match(r"^\s*hostname\s*=", line, re.I):
            hosts = [item.strip() for item in line.split("=", 1)[1].split(",")
                     if item.strip()]
    if not hosts:
        raise ValueError("%s source must declare MITM hosts" % app)
    result["MITM"] = hosts
    return result


def _is_legacy(app, section, line):
    stripped = line.strip()
    if section == "Rewrite":
        return stripped in LEGACY_REWRITES
    if section == "Script":
        # Legacy Taobao splash handlers superseded by the xingjiu plugin;
        # keep the forked runtime scripts and zirawell Cainiao scripts.
        if "scripts/taobao/TaobaoXingjiu.js" in stripped:
            return False
        return ("tag=TAOBAO" in stripped
                or "Taobao_remove_ads.js" in stripped)
    if section == "Argument" and APPS[app]["prefix"]:
        return stripped.startswith(APPS[app]["prefix"])
    return False


def _dedupe_rules(current, additions):
    existing = {_normalize_rule(line) for line in current}
    suffix_reject = set()
    domain_policy = {}
    for line in current:
        normalized = _normalize_rule(line)
        match = re.match(r"DOMAIN-SUFFIX,([^,]+),(REJECT(?:-NO-DROP)?)$",
                         normalized)
        if match:
            suffix_reject.add(match.group(1).lower())
        match = re.match(r"DOMAIN,([^,]+),([A-Z-]+)$", normalized)
        if match:
            domain_policy.setdefault(match.group(1).lower(), set()).add(
                match.group(2))
    kept = []
    for line in additions:
        normalized = _normalize_rule(line)
        if normalized in existing:
            continue
        match = re.match(r"DOMAIN,([^,]+),([A-Z-]+)$", normalized)
        if match:
            host, policy = match.group(1).lower(), match.group(2)
            policies = domain_policy.get(host, set())
            # Same host already rejected (either flavour): skip.
            if policy.startswith("REJECT") and any(
                    item.startswith("REJECT") for item in policies):
                continue
            # DIRECT conflicting with an existing REJECT: keep blocking.
            if policy == "DIRECT" and any(
                    item.startswith("REJECT") for item in policies):
                continue
            if policy.startswith("REJECT") and any(
                    host == suffix or host.endswith("." + suffix)
                    for suffix in suffix_reject):
                continue
        kept.append(line)
        existing.add(normalized)
    return kept


def integrate_app(plugin_text, app, source_text, script_url, upstream_commit):
    cfg = APPS[app]
    if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
        raise ValueError("upstream_commit must be a 40-character Git SHA")
    additions = source_sections(app, source_text, script_url)
    header, order, sections = parse_sections(plugin_text)
    for required in SECTIONS + ("MITM",):
        if required not in sections:
            raise ValueError("target plugin missing section: " + required)

    marker = cfg["marker"] + " (%s@%s)" % (cfg["repo"], upstream_commit)
    for name in SECTIONS:
        managed = {line.strip() for line in additions[name]}
        current = [line for line in sections[name]
                   if not line.strip().startswith(cfg["marker"])
                   and line.strip() not in managed
                   and _normalize_rule(line) not in
                   {_normalize_rule(item) for item in additions[name]}]
        current = [line for line in current
                   if not _is_legacy(app, name, line)]
        if name == "Rule":
            additions[name] = _dedupe_rules(current, additions[name])
        else:
            existing = {line.strip() for line in current}
            additions[name] = [line for line in additions[name]
                               if line.strip() not in existing]
        current = [line for line in current if line.strip()]
        if additions[name]:
            if current:
                current.append("")
            current.append(marker)
            current.extend(additions[name])
        sections[name] = current

    host_lines = []
    for line in sections["MITM"]:
        if re.match(r"^\s*hostname\s*=", line, re.I):
            prefix, values = line.split("=", 1)
            hosts = [item.strip() for item in values.split(",")
                     if item.strip()]
            for host in additions["MITM"]:
                if host not in hosts:
                    hosts.append(host)
            line = prefix.rstrip() + " = " + ", ".join(hosts)
        host_lines.append(line)
    if not any(re.match(r"^\s*hostname\s*=", line, re.I)
               for line in host_lines):
        host_lines.append("hostname = " + ", ".join(additions["MITM"]))
    sections["MITM"] = host_lines

    for index, line in enumerate(header):
        if line.startswith("#!sources="):
            sources = [item for item in line[len("#!sources="):].split("+")
                       if item]
            if cfg["source_name"] not in sources:
                sources.append(cfg["source_name"])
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
        raise ValueError("local %s script was not inserted" % app)
    return result


def integrate(plugin_text, sources):
    """sources: {app: (source_text, script_url, upstream_commit)}"""
    result = plugin_text
    for app in ("taobao", "1688", "cainiao"):
        source_text, script_url, commit = sources[app]
        result = integrate_app(result, app, source_text, script_url, commit)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = parser.parse_args()
    import json
    root = Path(args.root)
    layout = {
        "taobao": ("sources/taobao/Taobao.plugin",
                   "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/taobao/TaobaoXingjiu.js",
                   "sources/taobao/upstream.json"),
        "1688": ("sources/1688/1688.plugin",
                 "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/1688/1688.js",
                 "sources/1688/upstream.json"),
        "cainiao": ("sources/cainiao/Cainiao.plugin",
                    "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/cainiao/Cainiao.js",
                    "sources/cainiao/upstream.json"),
    }
    sources = {}
    for app, (plugin_path, script_url, meta_path) in layout.items():
        meta = json.loads((root / meta_path).read_text(encoding="utf-8"))
        sources[app] = ((root / plugin_path).read_text(encoding="utf-8"),
                        script_url, meta["upstream_commit"])
    plugin = Path(args.plugin)
    plugin.write_text(
        integrate(plugin.read_text(encoding="utf-8-sig"), sources),
        encoding="utf-8")
    print("[ali-trio] integrated pinned Taobao/1688/Cainiao sources")


if __name__ == "__main__":
    main()
