#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only audit for exact IP-CIDR entries contributed by multiple sources.

This intentionally does not change production rules. It reads the merge
provenance JSON and reports exact network duplicates across source files.
"""
import argparse
import ipaddress
import json
from collections import defaultdict
from pathlib import Path


def _network_from_event(event):
    line = event.get("normalized_line") or event.get("output_line") or event.get("original_input_line") or ""
    fields = [part.strip() for part in line.split(",")]
    if len(fields) < 2 or fields[0].upper() not in {"IP-CIDR", "IP-CIDR6"}:
        return None
    try:
        network = ipaddress.ip_network(fields[1], strict=False)
    except ValueError:
        return None
    expected_version = 6 if fields[0].upper() == "IP-CIDR6" else 4
    return network if network.version == expected_version else None


def build_report(provenance):
    grouped = defaultdict(list)
    parsed_events = 0
    for event in provenance.get("rule_events", []):
        network = _network_from_event(event)
        if network is None:
            continue
        parsed_events += 1
        grouped[str(network)].append({
            "source": event.get("source") or "unknown",
            "source_file": event.get("source_file") or "",
            "source_line_number": event.get("source_line_number"),
            "status": event.get("status") or "unknown",
            "raw_line": event.get("source_raw_line") or event.get("original_input_line") or "",
        })

    collisions = []
    for network, entries in sorted(grouped.items()):
        identities = sorted({entry["source_file"] or entry["source"] for entry in entries})
        if len(identities) < 2:
            continue
        collisions.append({
            "network": network,
            "sources": identities,
            "included_sources": sorted({
                entry["source_file"] or entry["source"]
                for entry in entries if entry["status"] == "included"
            }),
            "events": entries,
        })

    status_counts = defaultdict(int)
    for entries in grouped.values():
        for entry in entries:
            status_counts[entry["status"]] += 1

    return {
        "schema_version": 1,
        "scope": "exact normalized IP-CIDR/IP-CIDR6 network equality across provenance source files",
        "parsed_events": parsed_events,
        "unique_networks": len(grouped),
        "status_counts": dict(sorted(status_counts.items())),
        "cross_source_exact_collisions": collisions,
        "cross_source_exact_collision_count": len(collisions),
        "limitations": [
            "This report detects exact network equality only; it does not calculate containment or partial overlap between different CIDR ranges.",
            "A source file name does not prove the destination is exclusive to the named App.",
            "Provenance and static overlap do not prove runtime traffic, current advertising purpose, or safety.",
            "No production IP-CIDR rule is added, removed, or modified by this tool.",
        ],
    }


def render_markdown(report):
    lines = [
        "# IP-CIDR 跨来源精确重叠审计",
        "",
        f"- 解析到的 IP 规则事件：**{report['parsed_events']}**",
        f"- 唯一规范化网段：**{report['unique_networks']}**",
        f"- 跨来源精确重叠：**{report['cross_source_exact_collision_count']}**",
        "",
        "## 跨来源重叠明细",
        "",
    ]
    collisions = report["cross_source_exact_collisions"]
    if not collisions:
        lines.append("未发现相同规范化网段由多个来源文件提供。")
    else:
        for item in collisions:
            lines.extend([
                f"### `{item['network']}`",
                "",
                f"- 来源：{', '.join(item['sources'])}",
                f"- 生效来源：{', '.join(item['included_sources']) or '无'}",
                "",
                "| 来源文件 | 行号 | 状态 | 原始规则 |",
                "|---|---:|---|---|",
            ])
            for event in item["events"]:
                file_name = event["source_file"] or event["source"]
                line_number = event["source_line_number"] or ""
                raw = event["raw_line"].replace("|", "\\|")
                lines.append(f"| `{file_name}` | {line_number} | {event['status']} | `{raw}` |")
            lines.append("")
    lines.extend([
        "## 状态统计",
        "",
        "| 状态 | 事件数 |",
        "|---|---:|",
    ])
    for status, count in report["status_counts"].items():
        lines.append(f"| `{status}` | {count} |")
    lines.extend(["", "## 解释与限制", ""])
    lines.extend(f"- {item}" for item in report["limitations"])
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="rule-provenance.json path")
    parser.add_argument("--json-out", help="optional JSON report path")
    parser.add_argument("--markdown-out", help="optional Markdown report path")
    args = parser.parse_args()

    provenance = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = build_report(provenance)
    markdown = render_markdown(report)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.markdown_out:
        Path(args.markdown_out).write_text(markdown, encoding="utf-8")
    if not args.json_out and not args.markdown_out:
        print(markdown)


if __name__ == "__main__":
    main()
