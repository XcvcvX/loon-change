#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integrate the pinned xingjiu29/Meituan-Waimai plugin into the aggregate.

The upstream plugin blocks QUIC/HTTPDNS so wmapi traffic falls back to
decryptable HTTPS, then purifies the main API responses (openscreen,
startpicture, loadInfo, home feeds, mine page, ...) with one forked
runtime script. Device-verified by the user on 2026-12-31: installing it
removed the splash ad immediately, without clearing the app cache.

Local changes versus upstream: argument names are prefixed with ``mt_``;
the forked script no longer deletes home-feed modules for a non-empty
``ad_attr`` or platinum templates (2026-12-31 device: normal shop cards
carry both, feed truncated to 3-4 cards) -- explicit ad module_ids and
ad_type/ad_mark markers are still removed, splash purification unchanged.

Legacy entries superseded by this integration:
- The wmapi ``loadInfo|openscreen|startpicture`` reject_dict rewrite is
  removed: it would answer before the script and break loadInfo handling.
  (meituan_splash_filter.py re-adds it mid-pipeline; this integration runs
  in the final apply_local_overrides pass and strips it again.)
- ``DOMAIN,shark-wm.sankuai.com,REJECT`` already exists in the aggregate;
  the upstream copy is deduped, keeping one.

HTTPDNS handling (revised 2027-01-02, user-approved): the six httpdns
domain REJECTs are kept (httpdns/httpdnsvip/httpdnsmultiapi/
httpdnsmultiapivip.meituan.com plus the two dnspod qcloud endpoints;
alternate HTTPDNS endpoints, only a handful of rejects per cold
start), but the 31 HTTPDNS server IP-CIDR/IP-CIDR6 REJECTs are
dropped. Device records showed the two busiest server IPs alone
taking ~86 REJECTs/min and REJECTs reaching 47% of all connections
in a ~30h session: IP-form blocking makes the app retry the same
servers continuously, while domain-form blocking settles after a
few tries. History: the whole group was briefly dropped 2026-12-31
after order submission failed with the plugin on, then restored the
same day because without any HTTPDNS block the app recovered
HTTPDNS+QUIC and bypassed the script (splash returned). Keeping the
domain REJECTs is the middle ground; splash/order/home retest over
consecutive cold starts decides, rollback is restoring the IP group
here. The two httpdns rewrites shadowed by the domain REJECTs (the
meituan httpdns rewrite and the 103.37.155.60/fetch IP rewrite) and
the four httpdns MITM hosts are dropped with them; the baidubce /
aliyuncs HTTPDNS provider rewrites and the mads rewrite stay.

Kept as defence in depth: the bizad splash-image rewrite and its
img.meituan.net MITM host (upstream does not cover the material image),
the impdsp.meituan.com REJECT, and the personal-variant telemetry REJECTs.
"""
import argparse
import re
from pathlib import Path

SECTIONS = ("Argument", "Rule", "Rewrite", "Script")
MANAGED_MARKER = "# MeituanWaimai integration managed by tools/integrate_meituan.py"
ARG_PREFIX = "mt_"
EXPECTED_COUNTS = {"Argument": 7, "Rule": 50, "Rewrite": 5, "Script": 6}
LEGACY_REWRITES = {
    r"request if ${url} ~= /^https?:\/\/wmapi\.meituan\.com\/api\/v7\/(loadInfo|openscreen|startpicture)\?/i then reject_dict(200)",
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
            raise ValueError("unparseable MeituanWaimai argument line: " + line)
        names.append(match.group(1))
    return names


HTTPDNS_RULE_RE = re.compile(
    r"^DOMAIN,(?:httpdns\w*\.meituan\.com|dnspod\.meituan\.httpdns\.[\w.]+),REJECT$")
HTTPDNS_REWRITE_MARKERS = ("httpdns", "103\\.37\\.155\\.60")


def _is_httpdns_rule(line):
    normalized = re.sub(r"\s+", "", line.strip())
    return bool(HTTPDNS_RULE_RE.match(normalized)) or normalized.startswith(
        ("IP-CIDR,", "IP-CIDR6,"))


def _is_httpdns_rewrite(line):
    return any(marker in line for marker in HTTPDNS_REWRITE_MARKERS)


def source_sections(text, script_url):
    _, _, parsed = parse_sections(text)
    missing = [name for name in SECTIONS + ("MITM",) if name not in parsed]
    if missing:
        raise ValueError("MeituanWaimai source missing sections: " + ", ".join(missing))
    result = {
        name: [line.strip() for line in parsed[name]
               if line.strip() and not line.lstrip().startswith("#")]
        for name in SECTIONS
    }
    for name, expected in EXPECTED_COUNTS.items():
        if len(result[name]) != expected:
            raise ValueError(
                "MeituanWaimai source %s count %d != pinned %d; review upstream change"
                % (name, len(result[name]), expected))
    names = _argument_names(result["Argument"])
    if "hide_tab_shenquan" not in names:
        raise ValueError("MeituanWaimai source must declare hide_tab_shenquan")

    result["Argument"] = [ARG_PREFIX + line for line in result["Argument"]]
    # Normalize rule spacing to the aggregate convention (no spaces);
    # provenance coverage checks compare exact lines.
    result["Rule"] = [re.sub(r"\s+", "", line) for line in result["Rule"]]
    # Drop the HTTPDNS server IP group and the rewrites shadowed by
    # the kept domain REJECTs (see module docstring). Dropped lines
    # are recorded so strip_managed also removes previously
    # integrated copies from the target plugin.
    dropped_rules = [line for line in result["Rule"]
                     if line.startswith(("IP-CIDR,", "IP-CIDR6,"))]
    if len(dropped_rules) != 31:
        raise ValueError(
            "expected 31 HTTPDNS IP rules to drop, got %d; review upstream"
            % len(dropped_rules))
    result["Rule"] = [line for line in result["Rule"]
                      if line not in dropped_rules]
    dropped_rewrites = [line for line in result["Rewrite"]
                        if "httpdns" in line and "meituan" in line
                        or "103\\.37\\.155\\.60" in line]
    if len(dropped_rewrites) != 2:
        raise ValueError(
            "expected 2 shadowed httpdns rewrites to drop, got %d"
            % len(dropped_rewrites))
    result["Rewrite"] = [line for line in result["Rewrite"]
                         if line not in dropped_rewrites]
    result["_dropped"] = {"Rule": dropped_rules, "Rewrite": dropped_rewrites}

    scripts = []
    for line in result["Script"]:
        line, count = re.subn(
            r"script-path=https://raw\.githubusercontent\.com/xingjiu29/Meituan-Waimai/(?:refs/heads/main|main|[0-9a-f]{40})/Meituan%20Waimai\.js",
            "script-path=" + script_url,
            line,
        )
        if count != 1:
            raise ValueError("expected exactly one upstream Meituan Waimai.js script URL")
        for name in names:
            line = line.replace("{" + name + "}", "{" + ARG_PREFIX + name + "}")
        # Normalize upstream argument=[{...}] to the aggregate argument={...}
        # form so orphan/dangling parameter scans recognize the references.
        line = re.sub(r"argument=\[\{(.*)\}\]",
                      lambda m: "argument={" + m.group(1).replace("},{", ",") + "}",
                      line)
        scripts.append(line)
    result["Script"] = scripts

    hosts = []
    for line in parsed["MITM"]:
        if re.match(r"^\s*hostname\s*=", line, re.I):
            hosts = [item.strip() for item in line.split("=", 1)[1].split(",")
                     if item.strip()]
    if "wmapi.meituan.com" not in hosts or len(hosts) != 12:
        raise ValueError("MeituanWaimai source must declare 12 MITM hosts incl. wmapi")
    # httpdns hosts need no MITM once their rewrites are dropped;
    # the domain REJECTs fire before any decryption.
    result["MITM"] = [host for host in hosts
                      if not host.startswith("httpdns")]
    return result


def _normalize_rule(line):
    return re.sub(r"\s+", "", line.strip())


def strip_managed(lines, managed_lines):
    """Remove the marker and our own previously integrated lines only."""
    managed = {line.strip() for line in managed_lines}
    managed_rules = {_normalize_rule(item) for item in managed_lines}
    return [line for line in lines
            if not line.strip().startswith(MANAGED_MARKER)
            and line.strip() not in managed
            and _normalize_rule(line) not in managed_rules]


def is_legacy(section, line):
    stripped = line.strip()
    if section == "Rewrite":
        return stripped in LEGACY_REWRITES
    if section == "Argument":
        return stripped.startswith(ARG_PREFIX)
    return False


def integrate(plugin_text, source_text, script_url, upstream_commit):
    if not re.match(r"^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[^/]+/scripts/meituan/MeituanWaimai\.js$", script_url):
        raise ValueError("script URL must be the repository's local MeituanWaimai.js asset")
    if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
        raise ValueError("upstream_commit must be a 40-character Git SHA")

    additions = source_sections(source_text, script_url)
    dropped = additions.pop("_dropped")
    header, order, sections = parse_sections(plugin_text)
    for required in SECTIONS + ("MITM",):
        if required not in sections:
            raise ValueError("target plugin missing section: " + required)

    marker = MANAGED_MARKER + " (xingjiu29/Meituan-Waimai@" + upstream_commit + ")"
    for name in SECTIONS:
        current = strip_managed(
            sections[name], additions[name] + dropped.get(name, []))
        current = [line for line in current if not is_legacy(name, line)]
        if name == "Rule":
            # Romeo's Jacob Meituan block (renamed from MT 2026-12-30)
            # carries the same shark/httpdns/IP matches as this
            # integration but as REJECT-NO-DROP, earlier in the rule
            # list; drop those shadowed copies so the device-verified
            # REJECT form is the one that fires. Jacob-only matches
            # (shark-dp/ps, mquic keyword, extra IPs) stay.
            addition_keys = {
                re.sub(r",REJECT(,no-resolve)?$", r"\1", _normalize_rule(line))
                for line in additions[name] + dropped.get(name, [])
            }
            current = [
                line for line in current
                if not (
                    _normalize_rule(line).endswith(
                        (",REJECT-NO-DROP", ",REJECT-NO-DROP,no-resolve"))
                    and re.sub(r",REJECT-NO-DROP(,no-resolve)?$", r"\1",
                               _normalize_rule(line)) in addition_keys
                )
                # Jacob also carries the 103.37.155.60 HTTPDNS server
                # as an IP-form URL-REGEX REJECT-NO-DROP (added
                # upstream 2027-01-02); same IP-form retry driver as
                # the dropped IP-CIDR group, strip it too.
                and not re.match(
                    r"URL-REGEX,\^http:\[/\]\[/\]103\.37\.155\.60"
                    r"(?:\(\?:.*)?,REJECT-NO-DROP$",
                    _normalize_rule(line))
            ]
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
    if not any(re.match(r"^\s*hostname\s*=", line, re.I) for line in host_lines):
        host_lines.append("hostname = " + ", ".join(additions["MITM"]))
    sections["MITM"] = host_lines

    for index, line in enumerate(header):
        if line.startswith("#!sources="):
            sources = [item for item in line[len("#!sources="):].split("+") if item]
            if "xingjiu29-MeituanWaimai" not in sources:
                sources.append("xingjiu29-MeituanWaimai")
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

    if result.count(script_url) != EXPECTED_COUNTS["Script"]:
        raise ValueError("local MeituanWaimai.js script was not fully inserted")
    if result.count(MANAGED_MARKER) != len(SECTIONS):
        raise ValueError("MeituanWaimai managed blocks are incomplete")
    if "mt_hide_tab_shenquan" not in result:
        raise ValueError("prefixed arguments were not inserted")
    for legacy in LEGACY_REWRITES:
        if legacy in result:
            raise ValueError("legacy wmapi reject_dict rewrite survived integration")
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
    print("[meituan] integrated pinned xingjiu29/Meituan-Waimai %s"
          % args.upstream_commit)


if __name__ == "__main__":
    main()
