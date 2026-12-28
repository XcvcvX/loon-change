#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Integrate the pinned ZenmoFeiShi HelloBike cleanup, Loon single-host form.

The upstream Quantumult X script was integrated once before (PR #129) and
removed after a script storm: it triggered request+response scripts on
every /api call across api/marketingapi/entertainment/taxiapi, decrypting
each request body and writing per-request context to storage. This
integration is the narrowed form confirmed by capture on 2026-12-28
(api.hellobike.com/api bursts ~56 requests on cold start, silent in
background):

- only api.hellobike.com, single-direction http-response triggers
  (the /api handler plus the /secretkey key-capture handler);
- no taxiapi/marketingapi/entertainment triggers or MITM hosts, so
  ride-hailing ordering flows are untouched;
- the forked runtime script reads the action by decrypting
  $request.body in the response stage and caches the dynamic key in
  $persistentStore, with no per-request context storage writes.

The legacy removal logic in apply_local_overrides.py still strips the
old double-direction ScriptHub form; this tool only adds the narrowed
fork (scripts/hellobike/HelloBike.js).
"""
import argparse
import re
from pathlib import Path

MANAGED_MARKER = "# HelloBike integration managed by tools/integrate_hellobike.py"
SCRIPT_LINES = (
    r"http-response ^https?:\/\/api\.hellobike\.com(?::443)?\/api(?:\?|$)"
    r" script-path={url},tag=哈啰净化-接口,requires-body=true",
    r"http-response ^https?:\/\/api\.hellobike\.com(?::443)?\/secretkey(?:\?|$)"
    r" script-path={url},tag=哈啰净化-密钥,requires-body=true",
)
MITM_HOST = "api.hellobike.com"


def integrate(plugin_text, script_url, upstream_commit):
    if not re.match(
        r"^https://raw\.githubusercontent\.com/[^/]+/[^/]+/[^/]+/scripts/hellobike/HelloBike\.js$",
        script_url,
    ):
        raise ValueError("script URL must be the repository's local HelloBike.js asset")
    if not re.fullmatch(r"[0-9a-f]{40}", upstream_commit):
        raise ValueError("upstream_commit must be a 40-character Git SHA")

    marker = MANAGED_MARKER + " (ZenmoFeiShi/Qx@" + upstream_commit + ")"
    additions = [line.format(url=script_url) for line in SCRIPT_LINES]
    managed = {line.strip() for line in additions}

    lines = plugin_text.splitlines()
    output = []
    section = ""
    inserted = False
    for line in lines:
        header = re.match(r"^\[([^\]]+)\]\s*$", line.strip())
        if header:
            if section == "Script" and not inserted:
                output.append(marker)
                output.extend(additions)
                inserted = True
            section = header.group(1)
            output.append(line)
            continue
        if section == "Script" and (
            line.strip().startswith(MANAGED_MARKER) or line.strip() in managed
        ):
            continue
        if section.lower() == "mitm" and re.match(r"^\s*hostname\s*=", line, re.I):
            prefix, values = line.split("=", 1)
            hosts = [item.strip() for item in values.split(",") if item.strip()]
            if MITM_HOST not in hosts:
                hosts.append(MITM_HOST)
            line = prefix.rstrip() + " = " + ", ".join(hosts)
        output.append(line)
    if section == "Script" and not inserted:
        output.append(marker)
        output.extend(additions)
        inserted = True
    if not inserted:
        raise ValueError("target plugin missing [Script] section")

    result = "\n".join(output).rstrip() + "\n"
    if result.count(MANAGED_MARKER) != 1:
        raise ValueError("HelloBike managed block is incomplete")
    for line in additions:
        if result.count(line) != 1:
            raise ValueError("HelloBike script trigger missing or duplicated: " + line)
    if "taxiapi.hellobike.com" in result or "marketingapi.hellobike.com" in result:
        raise ValueError("HelloBike integration must stay api-host only")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin", required=True)
    parser.add_argument("--script-url", required=True)
    parser.add_argument("--upstream-commit", required=True)
    args = parser.parse_args()
    plugin = Path(args.plugin)
    output = integrate(
        plugin.read_text(encoding="utf-8-sig"),
        args.script_url,
        args.upstream_commit,
    )
    plugin.write_text(output, encoding="utf-8")
    print("[hellobike] integrated pinned source %s (api host only)"
          % args.upstream_commit)


if __name__ == "__main__":
    main()
