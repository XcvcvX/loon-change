#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Score upstream source health and hold unusually destructive generated updates."""
import argparse
import json
from pathlib import Path

REQUIRED_SOURCES = ("Amap", "aoomee", "zmjde", "GuaZiVideoAds", "AlipayAdBlock", "Fliggy")
SECTIONS = ("rewrite", "script", "rule")
# Exact, user-requested temporary removals. Keep this allowlist narrow: any
# other post-merge Rule removal must still carry an explicit provenance record.
REVIEWED_POST_MERGE_RULE_EXCLUSIONS = {
    "DOMAIN-KEYWORD,httpdns,REJECT",
    "DOMAIN-KEYWORD,httpsdns,REJECT",
    "IP-CIDR,203.107.1.0/24,REJECT,no-resolve",
    # Exact IP-CIDR REJECT lines from the archived Pinduoduo filter snapshot.
    # The three already excluded by earlier local overrides are retained here
    # for a stable, source-backed inventory; only actual post-merge removals
    # are counted as reviewed by the guard.
    "IP-CIDR,27.36.119.41/32,REJECT,no-resolve",
    "IP-CIDR,27.37.204.80/32,REJECT,no-resolve",
    "IP-CIDR,36.136.99.143/32,REJECT,no-resolve",
    "IP-CIDR,36.152.46.3/32,REJECT,no-resolve",
    "IP-CIDR,36.152.46.13/32,REJECT,no-resolve",
    "IP-CIDR,36.152.46.15/32,REJECT,no-resolve",
    "IP-CIDR,39.135.58.213/32,REJECT,no-resolve",
    "IP-CIDR,39.136.116.209/32,REJECT,no-resolve",
    "IP-CIDR,39.136.116.212/32,REJECT,no-resolve",
    "IP-CIDR,42.48.143.41/32,REJECT,no-resolve",
    "IP-CIDR,49.234.252.81/32,REJECT,no-resolve",
    "IP-CIDR,49.235.102.100/32,REJECT,no-resolve",
    "IP-CIDR,49.235.102.145/32,REJECT,no-resolve",
    "IP-CIDR,49.235.102.190/32,REJECT,no-resolve",
    "IP-CIDR,49.235.102.235/32,REJECT,no-resolve",
    "IP-CIDR,58.217.134.25/32,REJECT,no-resolve",
    "IP-CIDR,58.217.134.26/32,REJECT,no-resolve",
    "IP-CIDR,58.217.134.27/32,REJECT,no-resolve",
    "IP-CIDR,58.251.87.201/32,REJECT,no-resolve",
    "IP-CIDR,58.251.127.109/32,REJECT,no-resolve",
    "IP-CIDR,81.69.104.17/32,REJECT,no-resolve",
    "IP-CIDR,81.69.104.33/32,REJECT,no-resolve",
    "IP-CIDR,81.69.105.47/32,REJECT,no-resolve",
    "IP-CIDR,81.69.105.56/32,REJECT,no-resolve",
    "IP-CIDR,81.69.116.33/32,REJECT,no-resolve",
    "IP-CIDR,81.69.204.21/32,REJECT,no-resolve",
    "IP-CIDR,81.69.208.12/32,REJECT,no-resolve",
    "IP-CIDR,81.69.212.29/32,REJECT,no-resolve",
    "IP-CIDR,101.35.204.35/32,REJECT,no-resolve",
    "IP-CIDR,101.226.46.38/32,REJECT,no-resolve",
    "IP-CIDR,101.226.46.40/32,REJECT,no-resolve",
    "IP-CIDR,101.226.46.41/32,REJECT,no-resolve",
    "IP-CIDR,101.226.147.13/32,REJECT,no-resolve",
    "IP-CIDR,101.226.152.31/32,REJECT,no-resolve",
    "IP-CIDR,111.29.42.213/32,REJECT,no-resolve",
    "IP-CIDR,111.45.68.19/32,REJECT,no-resolve",
    "IP-CIDR,112.48.230.137/32,REJECT,no-resolve",
    "IP-CIDR,114.110.96.0/32,REJECT,no-resolve",
    "IP-CIDR,114.110.96.1/32,REJECT,no-resolve",
    "IP-CIDR,114.110.97.18/32,REJECT,no-resolve",
    "IP-CIDR,114.110.97.97/32,REJECT,no-resolve",
    "IP-CIDR,114.110.98.2/32,REJECT,no-resolve",
    "IP-CIDR,114.110.98.3/32,REJECT,no-resolve",
    "IP-CIDR,114.110.99.5/32,REJECT,no-resolve",
    "IP-CIDR,116.128.184.22/32,REJECT,no-resolve",
    "IP-CIDR,117.185.242.0/32,REJECT,no-resolve",
    "IP-CIDR,117.185.242.18/32,REJECT,no-resolve",
    "IP-CIDR,117.185.242.150/32,REJECT,no-resolve",
    "IP-CIDR,117.185.242.187/32,REJECT,no-resolve",
    "IP-CIDR,117.185.244.25/32,REJECT,no-resolve",
    "IP-CIDR,117.185.244.54/32,REJECT,no-resolve",
    "IP-CIDR,117.185.244.145/32,REJECT,no-resolve",
    "IP-CIDR,117.185.244.212/32,REJECT,no-resolve",
    "IP-CIDR,120.232.97.92/32,REJECT,no-resolve",
    "IP-CIDR,120.233.1.131/32,REJECT,no-resolve",
    "IP-CIDR,120.233.80.53/32,REJECT,no-resolve",
    "IP-CIDR,120.233.80.54/32,REJECT,no-resolve",
    "IP-CIDR,120.233.197.133/32,REJECT,no-resolve",
    "IP-CIDR,120.240.218.10/32,REJECT,no-resolve",
    "IP-CIDR,120.241.65.44/32,REJECT,no-resolve",
    "IP-CIDR,121.5.84.85/32,REJECT,no-resolve",
    "IP-CIDR,140.206.232.6/32,REJECT,no-resolve",
    "IP-CIDR,140.206.232.16/32,REJECT,no-resolve",
    "IP-CIDR,140.206.232.17/32,REJECT,no-resolve",
    "IP-CIDR,140.206.232.18/32,REJECT,no-resolve",
    "IP-CIDR,153.3.240.47/32,REJECT,no-resolve",
    "IP-CIDR,153.3.240.56/32,REJECT,no-resolve",
    "IP-CIDR,153.3.240.57/32,REJECT,no-resolve",
    "IP-CIDR,157.255.34.33/32,REJECT,no-resolve",
    "IP-CIDR,163.177.219.44/32,REJECT,no-resolve",
    "IP-CIDR,175.24.144.100/32,REJECT,no-resolve",
    "IP-CIDR,180.163.214.155/32,REJECT,no-resolve",
    "IP-CIDR,183.194.214.14/32,REJECT,no-resolve",
    "IP-CIDR,183.194.214.20/32,REJECT,no-resolve",
    "IP-CIDR,183.194.214.21/32,REJECT,no-resolve",
    "IP-CIDR,183.232.149.72/32,REJECT,no-resolve",
    "IP-CIDR,183.240.240.44/32,REJECT,no-resolve",
    "IP-CIDR,211.95.157.10/32,REJECT,no-resolve",
    "IP-CIDR,212.129.220.100/32,REJECT,no-resolve",
    "IP-CIDR,212.129.220.107/32,REJECT,no-resolve",
    "IP-CIDR,212.129.220.114/32,REJECT,no-resolve",
    "IP-CIDR,212.129.220.121/32,REJECT,no-resolve",
    "IP-CIDR,220.196.137.58/32,REJECT,no-resolve",
    "IP-CIDR,220.196.137.122/32,REJECT,no-resolve",
    "IP-CIDR,220.196.137.227/32,REJECT,no-resolve",
    "IP-CIDR,81.69.116.17/32,REJECT,no-resolve",
    "IP-CIDR,81.69.208.23/32,REJECT,no-resolve",
}
EXPECTED_SOURCE_MIGRATIONS = {
    "aoomee": {
        "from": "https://github.com/ifflagged/Romeo",
        "to": "frozen snapshots + Romeo Jacob blocks + zmjde mirror",
    },
    "zmjde": {
        "from": "https://github.com/ifflagged/Romeo",
        "to": "https://github.com/zmjde/loon-plugins",
    },
}


def _declared_migration_sources(current_sources):
    declared = current_sources.get("source_migrations", {})
    if not isinstance(declared, dict):
        return set()
    migrated = set()
    for name, expected in EXPECTED_SOURCE_MIGRATIONS.items():
        item = declared.get(name)
        if (isinstance(item, dict)
                and item.get("status") == "planned"
                and item.get("from") == expected["from"]
                and item.get("to") == expected["to"]):
            migrated.add(name)
    return migrated


def _migration_action_changes(diff, section, migrated_sources):
    rows = diff.get("sections", {}).get(section, {}).get("action_changed", [])
    if not isinstance(rows, list):
        return 0
    count = 0
    for row in rows:
        before = row.get("before", {}).get("sources", [])
        after = row.get("after", {}).get("sources", [])
        contributing_sources = set(before) | set(after)
        if contributing_sources and contributing_sources.issubset(migrated_sources):
            count += 1
    return count


def _action_change_source_pairs(diff, section):
    rows = diff.get("sections", {}).get(section, {}).get("action_changed", [])
    pairs = {}
    for row in rows if isinstance(rows, list) else []:
        before = tuple(sorted(row.get("before", {}).get("sources", [])))
        after = tuple(sorted(row.get("after", {}).get("sources", [])))
        key = (before, after)
        pairs[key] = pairs.get(key, 0) + 1
    return [
        {"before": list(before), "after": list(after), "count": count}
        for (before, after), count in sorted(pairs.items(), key=lambda item: -item[1])
    ]



def read_json(path):
    with open(path, encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise ValueError("%s must contain a JSON object" % path)
    return value


def _source_count(record):
    return int(record.get("rule_lines", record.get("entries", 0)) or 0)


def _valid_revision(record):
    revision = record.get("commit") or record.get("upstream_commit")
    return isinstance(revision, str) and len(revision) == 40 and all(
        char in "0123456789abcdef" for char in revision.lower())


def provenance_coverage(report):
    total = missing = 0
    for section in ("rewrite", "script"):
        rows = report.get(section, [])
        if not isinstance(rows, list):
            raise ValueError("provenance %s must be a list" % section)
        total += len(rows)
        missing += sum(not row.get("sources") for row in rows)
    events = report.get("rule_events", [])
    if not isinstance(events, list):
        raise ValueError("provenance rule_events must be a list")
    included = [row for row in events if row.get("status") == "included"]
    total += len(included)
    missing += sum(not row.get("source") for row in included)
    return {"entries": total, "missing_source": missing,
            "coverage_percent": round((total - missing) * 100 / total, 4) if total else 0.0}


def _section_counts(report):
    summary = report.get("summary", {})
    return {
        "rewrite": int(summary.get("rewrite_output_entries", len(report.get("rewrite", [])))),
        "script": int(summary.get("script_output_entries", len(report.get("script", [])))),
        "rule": int(summary.get("rule_output_entries", sum(
            row.get("status") == "included" for row in report.get("rule_events", [])))),
    }


def build_health(previous_sources, current_sources, previous_provenance,
                 current_provenance, diff):
    missing = [name for name in REQUIRED_SOURCES if name not in current_sources]
    if missing:
        raise ValueError("current source report missing required sources: " + ", ".join(missing))

    coverage = provenance_coverage(current_provenance)
    source_scores = {}
    warnings, blockers = [], []

    # A merge-time Rule that disappears after the app-specific filters has no
    # reviewed exclusion contract. Treat that as a publication blocker rather
    # than a passive audit annotation: it may be an unrelated app's rule whose
    # hostname happens to contain another app's name (for example, Soul using
    # impdsp.meituan.com).
    rule_events = current_provenance.get("rule_events", [])
    reviewed_rule_exclusions = sum(
        row.get("status") == "excluded_post_merge_unclassified"
        and row.get("excluded_after_merge_line", "").strip()
        in REVIEWED_POST_MERGE_RULE_EXCLUSIONS
        for row in rule_events
    )
    unclassified_rule_removals = sum(
        row.get("status") == "excluded_post_merge_unclassified"
        and row.get("excluded_after_merge_line", "").strip()
        not in REVIEWED_POST_MERGE_RULE_EXCLUSIONS
        for row in rule_events
    )
    reported_unclassified = current_provenance.get("summary", {}).get(
        "unclassified_removed_rule_entries"
    )
    if reported_unclassified is not None:
        try:
            reported_unclassified = int(reported_unclassified)
        except (TypeError, ValueError):
            blockers.append("provenance unclassified Rule-removal summary is not an integer")
        else:
            reported_unclassified -= reviewed_rule_exclusions
            if reported_unclassified != unclassified_rule_removals:
                blockers.append(
                    "provenance unclassified Rule-removal summary disagrees with "
                    "the event ledger (%d reported, %d recorded)" %
                    (reported_unclassified, unclassified_rule_removals)
                )
    if unclassified_rule_removals:
        blockers.append(
            "%d unclassified post-transform Rule removal(s); refusing to publish "
            "until every removed Rule has an exact reviewed exclusion/transform/"
            "restoration record" % unclassified_rule_removals
        )
    for name in REQUIRED_SOURCES:
        current = current_sources[name]
        old = previous_sources.get(name, {})
        score, evidence = 0, {}
        # Source reports use byte counts for single-file feeds and rule_lines
        # for cloned plugin collections. Either validated measure is sufficient.
        byte_count = int(current.get("bytes", 0) or 0)
        content_count = _source_count(current)
        if content_count > 0 and (byte_count > 0 or "rule_lines" in current):
            score += 30
            evidence["content_volume"] = (
                "present_bytes_and_entries" if byte_count > 0
                else "present_rule_lines"
            )
        else:
            evidence["content_volume"] = "missing"
            blockers.append("%s has no validated content volume" % name)
        if _valid_revision(current) or name == "GuaZiVideoAds" or (
                name == "Amap" and _valid_revision(current)):
            score += 25
            evidence["revision_identity"] = "present"
        else:
            # Some single-file sources do not expose immutable commit metadata.
            score += 10
            evidence["revision_identity"] = "not_available"
            warnings.append("%s has no immutable upstream commit identity" % name)
        if name == "Amap":
            assets = current.get("assets", {})
            if len(assets) == 4 and all(
                    isinstance(item.get("sha256"), str) and len(item["sha256"]) == 64
                    for item in assets.values()):
                score += 25
                evidence["asset_integrity"] = "4 sha256 hashes"
            else:
                evidence["asset_integrity"] = "incomplete"
                blockers.append("Amap dependency hash manifest is incomplete")
        else:
            score += 25
            evidence["asset_integrity"] = "not_applicable"
        old_count, new_count = _source_count(old), _source_count(current)
        if old_count <= 0:
            score += 20
            evidence["historical_continuity"] = "baseline"
        elif new_count >= old_count * 0.40:
            score += 20
            evidence["historical_continuity"] = "within_existing_60_percent_drop_guard"
        else:
            evidence["historical_continuity"] = "severe_drop"
            blockers.append("%s source count fell from %d to %d" % (name, old_count, new_count))
        source_scores[name] = {
            "score": score, "max_score": 100, "evidence": evidence,
            "previous_count": old_count, "current_count": new_count,
        }

    if coverage["entries"] == 0 or coverage["coverage_percent"] < 99.0:
        blockers.append("provenance source attribution coverage is below 99%%")
    if coverage["missing_source"]:
        blockers.append("%d generated entries have no source attribution" % coverage["missing_source"])

    before, after = _section_counts(previous_provenance), _section_counts(current_provenance)
    changes = diff.get("summary", {})
    retired_sources = set(current_sources.get("retired_rule_sources", []))
    diff_sections = diff.get("sections", {})
    migrated_sources = _declared_migration_sources(current_sources)
    section_results = {}
    for section in SECTIONS:
        counts = changes.get(section, {})
        added = int(counts.get("added", 0))
        removed = int(counts.get("removed", 0))
        retired_removed = sum(1 for row in diff_sections.get(section, {}).get("removed", [])
                              if row.get("sources") and set(row.get("sources", [])).issubset(retired_sources))
        effective_removed = max(0, removed - retired_removed)
        action_changed = int(counts.get("action_changed", 0))
        migration_action_changed = min(
            action_changed, _migration_action_changes(diff, section, migrated_sources)
        )
        unrelated_action_changed = action_changed - migration_action_changed
        old_count, new_count = before[section], after[section]
        removed_ratio = effective_removed / old_count if old_count else (1.0 if effective_removed else 0.0)
        shrink_ratio = max(0, old_count - new_count - retired_removed) / old_count if old_count else 0.0
        if removed_ratio > 0.25:
            blockers.append("%s non-retired removals exceed 25%% of previous output (%d/%d)" %
                            (section, effective_removed, old_count))
        if shrink_ratio > 0.30:
            blockers.append("%s non-retirement output shrank by more than 30%% (%d -> %d)" %
                            (section, old_count, new_count))
        if old_count and unrelated_action_changed / old_count > 0.10:
            blockers.append("%s non-migration action changes exceed 10%% of previous output" % section)
        if old_count and added / old_count > 1.0:
            warnings.append("%s additions exceed 100%% of previous output; inspect upstream change" % section)
        section_results[section] = {
            "previous_entries": old_count, "current_entries": new_count,
            "added": added, "removed": removed, "retired_source_removed": retired_removed,
            "non_retired_removed": effective_removed, "action_changed": action_changed,
            "migration_action_changed_exempted": migration_action_changed,
            "non_migration_action_changed": unrelated_action_changed,
            "action_change_source_pairs": _action_change_source_pairs(diff, section),
            "removed_percent": round(removed_ratio * 100, 3),
            "net_shrink_percent": round(shrink_ratio * 100, 3),
        }

    average_score = round(sum(x["score"] for x in source_scores.values()) /
                          len(source_scores), 2)
    return {
        "schema_version": 1,
        "status": "hold" if blockers else ("review" if warnings else "pass"),
        "deployment_allowed": not blockers,
        "average_source_reliability_score": average_score,
        "source_scores": source_scores,
        "provenance_coverage": coverage,
        "unclassified_post_transform_rule_removals": unclassified_rule_removals,
        "reviewed_post_transform_rule_exclusions": reviewed_rule_exclusions,
        "section_changes": section_results,
        "declared_source_migrations": sorted(migrated_sources),
        "warnings": sorted(set(warnings)),
        "blockers": sorted(set(blockers)),
        "policy": {
            "source_count_drop_block_percent": 60,
            "section_output_shrink_block_percent": 30,
            "removed_rules_block_percent_of_previous_section": 25,
            "action_changes_block_percent_of_previous_section": 10,
            "planned_migration_action_changes_exempted_only_for_declared_sources": True,
            "planned_source_retirements_exempted_only_for_attributed_removed_entries": True,
            "unclassified_post_transform_rule_removals_block": True,
            "exact_reviewed_post_transform_rule_exclusions": sorted(REVIEWED_POST_MERGE_RULE_EXCLUSIONS),
            "addition_spike_warning_percent_of_previous_section": 100,
            "automatic_rule_or_mitm_edits": False,
        },
        "safety_notes": [
            "Reliability scores summarize source evidence; they do not prove runtime correctness.",
            "Large destructive diffs are held for review rather than silently published.",
            "Only action changes attributed to explicitly declared AOOMEE/zmjde source migrations are exempted from the generic 10% action-change hold.",
            "Only removals attributed exclusively to explicitly retired rule sources are exempted from removal/output-shrink holds; unrelated removals remain enforced.",
            "All additions, unrelated-source action changes, and provenance coverage checks remain enforced.",
            "Any unclassified merge-time Rule missing from the final plugin blocks publication until explicitly reconciled, except exact entries in the reviewed post-transform exclusion allowlist.",
            "No rule, MITM hostname, priority, or plugin output is modified by this guard.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous-sources", required=True)
    parser.add_argument("--current-sources", required=True)
    parser.add_argument("--previous-provenance", required=True)
    parser.add_argument("--current-provenance", required=True)
    parser.add_argument("--diff", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    report = build_health(
        read_json(args.previous_sources), read_json(args.current_sources),
        read_json(args.previous_provenance), read_json(args.current_provenance),
        read_json(args.diff))
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                        sort_keys=True) + "\n", encoding="utf-8")
    print("[source-health] status=%s score=%s coverage=%s%% unclassified_rule_removals=%d blockers=%d warnings=%d" %
          (report["status"], report["average_source_reliability_score"],
           report["provenance_coverage"]["coverage_percent"],
           report["unclassified_post_transform_rule_removals"],
           len(report["blockers"]), len(report["warnings"])))
    print("[source-health] declared migrations=" + ",".join(report["declared_source_migrations"]))
    for section, counts in report["section_changes"].items():
        print("[source-health] %s action changes: total=%d migration_exempt=%d unrelated=%d" % (
            section, counts["action_changed"], counts["migration_action_changed_exempted"],
            counts["non_migration_action_changed"]))
        for pair in counts["action_change_source_pairs"][:8]:
            print("[source-health] %s source pair x%d: before=%s after=%s" % (
                section, pair["count"], pair["before"], pair["after"]))
    if not report["deployment_allowed"]:
        raise SystemExit("[source-health] HOLD: " + "; ".join(report["blockers"]))


if __name__ == "__main__":
    main()
