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
        line = event.get("normalized_line") or event.get("output_line") or event.get("original_input_line") or ""
        fields = [part.strip() for part in line.split(",")]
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
            "action": fields[2].upper() if len(fields) >= 3 else "UNKNOWN",
        })

    collisions = []
    for network, entries in sorted(grouped.items()):
        identities = sorted({entry["source_file"] or entry["source"] for entry in entries})
        if len(identities) < 2:
            continue
        collisions.append({
            "network": network,
            "sources": identities,
            "actions": sorted({entry["action"] for entry in entries}),
            "action_conflict": len({entry["action"] for entry in entries}) > 1,
            "included_sources": sorted({
                entry["source_file"] or entry["source"]
                for entry in entries if entry["status"] == "included"
            }),
            "events": entries,
        })

    # Compare distinct networks for containment or partial overlap. Exact
    # equality remains in the legacy collision report above.
    parsed_networks = {}
    for event in provenance.get("rule_events", []):
        network = _network_from_event(event)
        if network is not None:
            parsed_networks[str(network)] = network
    range_overlaps = []
    network_items = sorted(parsed_networks.items())
    for index, (left_text, left_network) in enumerate(network_items):
        left_entries = grouped[left_text]
        left_sources = {entry["source_file"] or entry["source"] for entry in left_entries}
        for right_text, right_network in network_items[index + 1:]:
            if left_network.version != right_network.version or not left_network.overlaps(right_network):
                continue
            right_entries = grouped[right_text]
            right_sources = {entry["source_file"] or entry["source"] for entry in right_entries}
            cross_source_pairs = [
                (left, right)
                for left in left_entries
                for right in right_entries
                if (left["source_file"] or left["source"]) != (right["source_file"] or right["source"])
            ]
            if not cross_source_pairs:
                continue
            if left_network.supernet_of(right_network):
                relation = "contains"
            elif right_network.supernet_of(left_network):
                relation = "contained_by"
            else:
                relation = "partial_overlap"
            action_conflict = any(a["action"] != b["action"] for a, b in cross_source_pairs)
            range_overlaps.append({
                "network_a": left_text,
                "network_b": right_text,
                "relationship": relation,
                "sources_a": sorted(left_sources),
                "sources_b": sorted(right_sources),
                "action_conflict": action_conflict,
                "cross_source_action_pairs": sorted({
                    (a["action"], b["action"]) for a, b in cross_source_pairs
                }),
            })

    status_counts = defaultdict(int)
    for entries in grouped.values():
        for entry in entries:
            status_counts[entry["status"]] += 1

    return {
        "schema_version": 1,
        "scope": "exact normalized IP-CIDR/IP-CIDR6 equality plus cross-source containment/overlap and third-field action comparison",
        "parsed_events": parsed_events,
        "unique_networks": len(grouped),
        "status_counts": dict(sorted(status_counts.items())),
        "cross_source_exact_collisions": collisions,
        "cross_source_exact_collision_count": len(collisions),
        "cross_source_exact_action_conflict_count": sum(item["action_conflict"] for item in collisions),
        "cross_source_range_overlaps": range_overlaps,
        "cross_source_range_overlap_count": len(range_overlaps),
        "cross_source_range_action_conflict_count": sum(item["action_conflict"] for item in range_overlaps),
        "limitations": [
            "Containment and partial overlap are static address-range relationships, not proof that the same App request or connection will match both rules.",
            "Action conflict means source entries use different third-field actions; Loon rule order and matching semantics still determine runtime behavior.",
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
        f"- 跨来源包含/部分重叠：**{report['cross_source_range_overlap_count']}**",
        f"- 跨来源动作冲突（精确网段）：**{report['cross_source_exact_action_conflict_count']}**",
        f"- 跨来源动作冲突（不同网段）：**{report['cross_source_range_action_conflict_count']}**",
        "",
        "## 跨来源精确重叠明细",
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
                f"- 动作：{', '.join(item['actions'])}",
                f"- 动作冲突：{'是' if item['action_conflict'] else '否'}",
                "",
                "| 来源文件 | 行号 | 状态 | 动作 | 原始规则 |",
                "|---|---:|---|---|---|",
            ])
            for event in item["events"]:
                file_name = event["source_file"] or event["source"]
                line_number = event["source_line_number"] or ""
                raw = event["raw_line"].replace("|", "\\|")
                lines.append(f"| `{file_name}` | {line_number} | {event['status']} | {event['action']} | `{raw}` |")
            lines.append("")
    lines.extend(["", "## 跨来源 CIDR 包含与部分重叠", ""])
    if not report["cross_source_range_overlaps"]:
        lines.append("未发现不同网段之间的跨来源地址范围重叠。")
    else:
        lines.extend([
            "| 网段 A | 网段 B | 关系 | 来源 A | 来源 B | 动作冲突 |",
            "|---|---|---|---|---|---|",
        ])
        for item in report["cross_source_range_overlaps"]:
            lines.append(
                f"| `{item['network_a']}` | `{item['network_b']}` | {item['relationship']} "
                f"| `{', '.join(item['sources_a'])}` | `{', '.join(item['sources_b'])}` "
                f"| {'是' if item['action_conflict'] else '否'} |"
            )
    lines.extend([
        "",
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
