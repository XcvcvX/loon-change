import json
import tempfile
import unittest
from pathlib import Path

from finalize_provenance import reconcile


class FinalizeProvenanceTests(unittest.TestCase):

    def test_records_device_verified_pdd_request_storm_rule_exclusions(self):
        from finalize_provenance import VERIFIED_LOCAL_RULE_EXCLUSIONS
        ipv4_httpdns = r'URL-REGEX, "^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)(?:\/v?[0-9]+)?\/(?:sign_)?(?:(?:d|ss)[46]?|resolve)\?", REJECT'
        rules = {
            "DOMAIN,meta.pinduoduo.com,REJECT",
            "IP-CIDR,101.35.204.35/32,REJECT,no-resolve",
            "IP-CIDR,114.110.97.97/32,REJECT,no-resolve",
            ipv4_httpdns,
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + "\n".join(sorted(rules)) + "\n[Rewrite]\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n[Rewrite]\n", encoding="utf-8")
            events = [
                {
                    "status": "included",
                    "output_line": rule,
                    "source": "device-tested-source",
                    "source_file": "pdd-filter.lpx",
                    "source_raw_line": rule,
                    "original_input_line": rule,
                    "normalized_line": rule,
                }
                for rule in rules
            ]
            provenance.write_text(json.dumps({
                "rewrite": [], "script": [], "rule_events": events
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            excluded = [
                event for event in report["rule_events"]
                if event.get("status") == "excluded_local_override"
            ]
            self.assertEqual(
                {event["excluded_after_merge_line"] for event in excluded}, rules
            )
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)
            self.assertTrue(rules.issubset(VERIFIED_LOCAL_RULE_EXCLUSIONS))

    def test_records_pdd_hotquery_protocol_narrowing_explicitly(self):
        from finalize_provenance import VERIFIED_LOCAL_REWRITE_COVERAGE
        from optimize_pinduoduo import QUERY_ENDPOINT_RULE
        standalone = r"^https?:\/\/api\.pinduoduo\.com\/search_hotquery reject-dict"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rewrite]\n" + standalone + "\n" + QUERY_ENDPOINT_RULE + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rewrite]\n" + QUERY_ENDPOINT_RULE + "\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [
                    {"output_line": line, "sources": [{"source": "pdd-source"}]}
                    for line in (standalone, QUERY_ENDPOINT_RULE)
                ],
                "script": [], "rule_events": [],
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            exclusions = {
                item["source_raw_line"]: item for item in report["rewrite_exclusions"]
            }
            self.assertEqual(exclusions[standalone]["status"], "excluded_scope_narrowing")
            self.assertEqual(exclusions[standalone]["covered_by"], QUERY_ENDPOINT_RULE)
            self.assertEqual(
                VERIFIED_LOCAL_REWRITE_COVERAGE[standalone]["coverage_kind"],
                "https_only_retained",
            )

    def test_records_all_reviewed_non_ad_telemetry_removals_instead_of_unclassified_drops(self):
        from apply_local_overrides import NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES
        from finalize_provenance import VERIFIED_LOCAL_RULE_EXCLUSIONS
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + "\n".join(sorted(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES)) + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n", encoding="utf-8")
            events = [
                {
                    "status": "included",
                    "output_line": rule,
                    "source": "test-source",
                    "source_file": "test.plugin",
                    "source_raw_line": rule,
                    "original_input_line": rule,
                    "normalized_line": rule,
                }
                for rule in NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES
            ]
            provenance.write_text(json.dumps({
                "rewrite": [], "script": [], "rule_events": events
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            excluded = [
                event for event in report["rule_events"]
                if event.get("status") == "excluded_local_override"
            ]
            self.assertEqual(len(excluded), len(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES))
            self.assertEqual(
                {event["excluded_after_merge_line"] for event in excluded},
                set(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES),
            )
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)
            self.assertTrue(
                set(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES).issubset(VERIFIED_LOCAL_RULE_EXCLUSIONS)
            )





    def test_records_only_exact_verified_kugou_and_jin10_coverage(self):
        kugou_old = "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/ad\\/ reject-dict"
        kugou_new = kugou_old.replace("^https:", "^https?:")
        jin_old = "^https:\\/\\/jad-api\\.jin10\\.com\\/ad reject-dict"
        jin_request = "request if ${url} ~= /^https?:\\/\\/jad-api\\.jin10\\.com\\/ad/ then reject(404)"
        broad_list_v = "^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfanxing-home\\/cdn\\/room\\/index\\/list_v reject-dict"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            after_text = "[Rewrite]\n" + "\n".join([kugou_old, jin_old, broad_list_v]) + "\n"
            after.write_text(after_text, encoding="utf-8")
            before.write_text(after_text, encoding="utf-8")
            final.write_text(
                "[Rewrite]\n" + "\n".join([kugou_new, jin_request, broad_list_v]) + "\n",
                encoding="utf-8",
            )
            provenance.write_text(json.dumps({"rewrite": [], "script": [], "rule_events": []}),
                                  encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            exclusions = {x["source_raw_line"]: x for x in report["rewrite_exclusions"]}
            self.assertEqual(exclusions[kugou_old]["status"], "excluded_semantic_duplicate")
            self.assertEqual(exclusions[kugou_old]["covered_by"], kugou_new)
            self.assertEqual(exclusions[jin_old]["status"], "excluded_unreachable_response")
            self.assertEqual(exclusions[jin_old]["covered_by"], jin_request)
            self.assertNotIn(broad_list_v, exclusions)

    def test_requires_independent_amap_wide_matcher_and_disjoint_base_residual(self):
        from apply_local_overrides import (
            AMAP_MAIN_PAGE_BASE_COVER,
            AMAP_MAIN_PAGE_BASE_RESIDUAL,
            AMAP_MAIN_PAGE_WIDE_MATCHER,
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rewrite]\n" + AMAP_MAIN_PAGE_BASE_COVER + "\n" + AMAP_MAIN_PAGE_WIDE_MATCHER + "\n"
            final_text = "[Rewrite]\n" + AMAP_MAIN_PAGE_WIDE_MATCHER + "\n" + AMAP_MAIN_PAGE_BASE_RESIDUAL + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text(final_text, encoding="utf-8")
            provenance.write_text(json.dumps({"rewrite": [], "script": [], "rule_events": []}), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            self.assertTrue(report["summary"]["amap_independent_priority_validated"])

    def test_finalizer_rejects_legacy_amap_narrow_base_pair(self):
        from apply_local_overrides import (
            AMAP_MAIN_PAGE_BASE_COVER,
            AMAP_MAIN_PAGE_NARROW_MATCHER,
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            legacy = "[Rewrite]\n" + AMAP_MAIN_PAGE_BASE_COVER + "\n" + AMAP_MAIN_PAGE_NARROW_MATCHER + "\n"
            before.write_text(legacy, encoding="utf-8")
            after.write_text(legacy, encoding="utf-8")
            final.write_text(legacy, encoding="utf-8")
            provenance.write_text(json.dumps({"rewrite": [], "script": [], "rule_events": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Amap independent-source priority invariant failed"):
                reconcile(before, after, final, provenance)

    def test_records_pangolin_shadowed_rewrite_and_script_exclusions(self):
        from apply_local_overrides import (
            PANGOLIN_BROAD_AD_REQUEST,
            PANGOLIN_DUPLICATE_UNION_REQUEST,
            PANGOLIN_UNREACHABLE_RESPONSE,
        )
        from finalize_provenance import (
            VERIFIED_LOCAL_REWRITE_COVERAGE,
            VERIFIED_LOCAL_SCRIPT_EXCLUSIONS,
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = (
                "[Rule]\nDOMAIN-KEYWORD,pangolin,REJECT\n"
                + "[Rewrite]\n" + PANGOLIN_BROAD_AD_REQUEST + "\n"
                + PANGOLIN_DUPLICATE_UNION_REQUEST + "\n"
                + "[Script]\n" + PANGOLIN_UNREACHABLE_RESPONSE + "\n"
            )
            final_text = "[Rule]\nDOMAIN-KEYWORD,pangolin,REJECT\n[Rewrite]\n[Script]\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text(final_text, encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [
                    {"output_line": line, "sources": [{"source": "base"}]}
                    for line in [PANGOLIN_BROAD_AD_REQUEST, PANGOLIN_DUPLICATE_UNION_REQUEST]
                ],
                "script": [
                    {"output_line": PANGOLIN_UNREACHABLE_RESPONSE,
                     "sources": [{"source": "base"}]},
                ],
                "rule_events": [],
            }), encoding="utf-8")

            report = reconcile(before, after, final, provenance)
            rewrite_exclusions = {
                item["source_raw_line"]: item for item in report["rewrite_exclusions"]
            }
            script_exclusions = {
                item["source_raw_line"]: item for item in report["script_exclusions"]
            }
            self.assertEqual(
                rewrite_exclusions[PANGOLIN_BROAD_AD_REQUEST]["covered_by"],
                "DOMAIN-KEYWORD,pangolin,REJECT",
            )
            self.assertEqual(
                rewrite_exclusions[PANGOLIN_DUPLICATE_UNION_REQUEST]["covered_by"],
                "DOMAIN-KEYWORD,pangolin,REJECT",
            )
            self.assertEqual(
                script_exclusions[PANGOLIN_UNREACHABLE_RESPONSE]["covered_by"],
                "DOMAIN-KEYWORD,pangolin,REJECT",
            )
            self.assertIn(PANGOLIN_BROAD_AD_REQUEST, VERIFIED_LOCAL_REWRITE_COVERAGE)
            self.assertIn(PANGOLIN_DUPLICATE_UNION_REQUEST, VERIFIED_LOCAL_REWRITE_COVERAGE)
            self.assertIn(PANGOLIN_UNREACHABLE_RESPONSE, VERIFIED_LOCAL_SCRIPT_EXCLUSIONS)
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

    def test_records_amap_duplicate_rewrite_removed_after_final_source_merge(self):
        from apply_local_overrides import AMAP_DUPLICATE_REQUEST_REWRITES
        from finalize_provenance import VERIFIED_LOCAL_REWRITE_COVERAGE
        duplicate, covering = next(iter(AMAP_DUPLICATE_REQUEST_REWRITES.items()))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after_spotify, after_fliggy, final, provenance = [
                root / name for name in (
                    "before.plugin", "after_spotify.plugin", "after_fliggy.plugin",
                    "final.plugin", "provenance.json"
                )
            ]
            before.write_text("[Rewrite]\n", encoding="utf-8")
            after_spotify.write_text("[Rewrite]\n", encoding="utf-8")
            after_fliggy.write_text(
                "[Rewrite]\n" + covering + "\n" + duplicate + "\n",
                encoding="utf-8",
            )
            final.write_text("[Rewrite]\n" + covering + "\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [
                    {"output_line": line, "sources": [{"source": "Amap"}]}
                    for line in [covering, duplicate]
                ],
                "script": [],
                "rule_events": [],
            }), encoding="utf-8")

            report = reconcile(
                before, after_spotify, final, provenance, after_fliggy=after_fliggy
            )
            exclusions = {
                item["source_raw_line"]: item
                for item in report["rewrite_exclusions"]
            }
            self.assertEqual(exclusions[duplicate]["covered_by"], covering)
            self.assertEqual(
                exclusions[duplicate]["coverage_kind"],
                VERIFIED_LOCAL_REWRITE_COVERAGE[duplicate]["coverage_kind"],
            )
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

    def test_fails_when_verified_covering_matcher_is_missing(self):
        removed = "^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/ad\\/ reject-dict"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rewrite]\n" + removed + "\n"
            after.write_text(source, encoding="utf-8")
            before.write_text(source, encoding="utf-8")
            final.write_text("[Rewrite]\n", encoding="utf-8")
            provenance.write_text(json.dumps({"rewrite": [], "script": [], "rule_events": []}),
                                  encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "verified Rewrite coverage missing"):
                reconcile(before, after, final, provenance)

    def test_reconciles_spotify_and_local_overrides_and_drops_stale_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before = root / "before.plugin"
            after = root / "spotify.plugin"
            final = root / "final.plugin"
            provenance = root / "provenance.json"
            before.write_text(
                "[Rewrite]\nbase-rule reject\nstale-rule reject\n"
                "[Script]\nbase-script script-path=https://cdn.test/base.js\n"
                "[Rule]\nDOMAIN,base.test,REJECT\n",
                encoding="utf-8",
            )
            after.write_text(
                "[Rewrite]\nbase-rule reject\nspotify-rule reject\n"
                "[Script]\nbase-script script-path=https://cdn.test/base.js\n"
                "spotify-script script-path=https://cdn.test/spotify.js\n"
                "[Rule]\nDOMAIN,base.test,REJECT\nDOMAIN,spotify.test,REJECT\n",
                encoding="utf-8",
            )
            final.write_text(
                "[Rewrite]\nbase-rule reject\nspotify-rule reject\nlocal-rule reject\n"
                "[Script]\nbase-script script-path=https://cdn.test/base.js\n"
                "spotify-script script-path=https://cdn.test/spotify.js\n"
                "[Rule]\nDOMAIN,base.test,REJECT\nDOMAIN,spotify.test,REJECT\nDOMAIN,local.test,REJECT\n",
                encoding="utf-8",
            )
            provenance.write_text(json.dumps({
                "schema_version": 1,
                "summary": {},
                "rewrite": [
                    {"output_line": "base-rule reject", "sources": [{"source": "base"}]},
                    {"output_line": "stale-rule reject", "sources": [{"source": "base"}]},
                ],
                "script": [
                    {"output_line": "base-script script-path=https://cdn.test/base.js",
                     "sources": [{"source": "base"}]},
                ],
                "rule_events": [
                    {"status": "included", "output_line": "DOMAIN,base.test,REJECT", "source": "filter"},
                    {"status": "duplicate", "output_line": "DOMAIN,dup.test,REJECT", "source": "filter"},
                ],
            }), encoding="utf-8")

            report = reconcile(before, after, final, provenance)
            self.assertEqual([x["output_line"] for x in report["rewrite"]],
                             ["base-rule reject", "spotify-rule reject", "local-rule reject"])
            self.assertEqual(report["rewrite"][1]["sources"][0]["source"], "Spotify")
            self.assertEqual(report["rewrite"][2]["sources"][0]["source"], "local_overrides")
            self.assertEqual(report["script"][1]["sources"][0]["source"], "Spotify")
            included = [x for x in report["rule_events"] if x.get("status") == "included"]
            self.assertEqual({x["output_line"] for x in included}, {
                "DOMAIN,base.test,REJECT", "DOMAIN,spotify.test,REJECT", "DOMAIN,local.test,REJECT"
            })
            self.assertTrue(report["post_transform_reconciliation"]["removed_stale_entries"])
            self.assertEqual(report["summary"]["rewrite_output_entries"], 3)


    def test_retains_verified_meituan_ip_exclusions_instead_of_dropping_them(self):
        meituan_108 = "IP-CIDR,202.90.108.13/32,REJECT,no-resolve"
        meituan_110 = "IP-CIDR,202.90.110.46/32,REJECT,no-resolve"
        aoomee_69 = "IP-CIDR,202.90.108.69/32,REJECT-NO-DROP,no-resolve"
        retained = "IP-CIDR,203.0.113.1/32,REJECT,no-resolve"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + "\n".join([meituan_108, meituan_110, aoomee_69, retained]) + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n" + retained + "\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [],
                "script": [],
                "rule_events": [
                    {
                        "status": "included",
                        "source": "aoomee",
                        "source_file": "plugins/meituan.lpx",
                        "source_line_number": 22,
                        "source_raw_line": meituan_108,
                        "original_input_line": meituan_108,
                        "normalized_line": meituan_108,
                        "output_line": meituan_108,
                    },
                    {
                        "status": "included",
                        "source": "aoomee",
                        "source_file": "plugins/meituan.lpx",
                        "source_line_number": 23,
                        "source_raw_line": meituan_110,
                        "original_input_line": meituan_110,
                        "normalized_line": meituan_110,
                        "output_line": meituan_110,
                    },
                    {
                        "status": "included",
                        "source": "aoomee",
                        "source_file": "plugins/meituan.lpx",
                        "source_line_number": 24,
                        "source_raw_line": aoomee_69,
                        "original_input_line": aoomee_69,
                        "normalized_line": aoomee_69,
                        "output_line": aoomee_69,
                    },
                    {
                        "status": "included",
                        "source": "aoomee",
                        "source_file": "plugins/meituan.lpx",
                        "source_line_number": 25,
                        "source_raw_line": retained,
                        "original_input_line": retained,
                        "normalized_line": retained,
                        "output_line": retained,
                    },
                ],
            }), encoding="utf-8")

            report = reconcile(before, after, final, provenance)
            events = {
                event.get("excluded_after_merge_line"): event
                for event in report["rule_events"]
                if event.get("status") == "excluded_local_override"
            }
            self.assertEqual(set(events), {meituan_108, meituan_110, "IP-CIDR,202.90.108.69/32,REJECT-NO-DROP,no-resolve"})
            for line in events:
                self.assertEqual(events[line]["source_file"], "plugins/meituan.lpx")
                self.assertEqual(events[line]["source_raw_line"], line)
                self.assertIn("HTTPDNS", events[line]["reason"])
            self.assertEqual(report["summary"]["excluded_local_override_rule_entries"], 3)
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

    def test_records_httpdns_180_ip_reject_removal_as_a_reviewed_local_exclusion(self):
        removed = "IP-CIDR,180.76.76.200/32,REJECT,no-resolve"
        retained = "IP-CIDR,186.76.76.200/32,REJECT,no-resolve"
        direct = "IP-CIDR,180.76.76.200/32,DIRECT,no-resolve"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + "\n".join([removed, retained]) + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n" + retained + "\n" + direct + "\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [],
                "script": [],
                "rule_events": [
                    {
                        "status": "included",
                        "output_line": line,
                        "source": "zmjgen",
                        "source_file": "Plugin/Block_HTTPDNS.lpx",
                        "source_raw_line": line,
                        "original_input_line": line,
                        "normalized_line": line,
                    }
                    for line in [removed, retained]
                ],
            }), encoding="utf-8")

            report = reconcile(before, after, final, provenance)
            excluded = [
                event for event in report["rule_events"]
                if event.get("status") == "excluded_local_override"
            ]
            self.assertEqual(len(excluded), 1)
            self.assertEqual(excluded[0]["excluded_after_merge_line"], removed)
            self.assertIn("routing 180.76.76.200 directly", excluded[0]["reason"])
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)
            self.assertIn(retained, [event.get("output_line") for event in report["rule_events"]])
            self.assertTrue(any(event.get("output_line") == direct for event in report["rule_events"]))


    def test_restores_soul_impdsp_rule_after_meituan_filter_exception(self):
        restored = "DOMAIN,impdsp.meituan.com,REJECT"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + restored + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text(source, encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [],
                "script": [],
                "rule_events": [{
                    "status": "excluded_post_merge_unclassified",
                    "excluded_after_merge_line": restored,
                    "original_input_line": restored,
                    "normalized_line": restored,
                    "source": "aoomee",
                    "source_file": "plugins/soul-new.lpx",
                    "source_line_number": 18,
                    "source_raw_line": restored,
                }],
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            included = [x for x in report["rule_events"] if x.get("status") == "included"]
            self.assertEqual(len(included), 1)
            self.assertEqual(included[0]["output_line"], restored)
            self.assertEqual(included[0]["source_file"], "plugins/soul-new.lpx")
            self.assertEqual(included[0]["restored_by"], "tools/meituan_splash_filter.py")
            self.assertEqual(report["summary"]["restored_local_rule_entries"], 1)
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

    def test_records_pinduoduo_ipv4_httpdns_rule_as_reviewed_user_exclusion(self):
        original = r'AND, ((URL-REGEX, "^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\/d(\d)?"), (USER-AGENT, "*com.xunmeng.pinduoduo*")), REJECT'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + original + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [],
                "script": [],
                "rule_events": [{
                    "status": "included",
                    "output_line": original,
                    "source": "zmjapp",
                    "source_file": "Plugin/PinDuoDuo_remove_ads.lpx",
                    "source_line_number": 14,
                    "source_raw_line": original,
                    "original_input_line": original,
                    "normalized_line": original,
                }],
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            included = [x for x in report["rule_events"] if x.get("status") == "included"]
            excluded = [x for x in report["rule_events"] if x.get("status") == "excluded_local_override"]
            self.assertEqual(len(included), 0)
            self.assertEqual(len(excluded), 1)
            self.assertEqual(excluded[0]["excluded_after_merge_line"], original)
            self.assertIn("user's request", excluded[0]["reason"])
            self.assertEqual(report["summary"]["transformed_local_override_rule_entries"], 0)
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

    def test_records_reviewed_local_rule_exclusion_instead_of_unclassified_drop(self):
        removed = "DOMAIN,janapi.jd.com,REJECT"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + removed + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [],
                "script": [],
                "rule_events": [{
                    "status": "included",
                    "output_line": removed,
                    "source": "zmjgen",
                    "source_file": "Plugin/BlockAdvertisers.lpx",
                    "source_line_number": 270,
                    "source_raw_line": removed,
                    "original_input_line": removed,
                    "normalized_line": removed,
                }],
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            excluded = [x for x in report["rule_events"] if x.get("status") == "excluded_local_override"]
            self.assertEqual(len(excluded), 1)
            self.assertEqual(excluded[0]["excluded_after_merge_line"], removed)
            self.assertIn("shared JD API service host", excluded[0]["reason"])
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

    def test_unreviewed_removed_rule_is_visible_as_unclassified(self):
        removed = "DOMAIN,old.example,REJECT"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + removed + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [], "script": [],
                "rule_events": [{
                    "status": "included", "source": "fixture",
                    "normalized_line": removed, "output_line": removed,
                }],
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            excluded = [event for event in report["rule_events"]
                        if event.get("status") == "excluded_post_merge_unclassified"]
            self.assertEqual(len(excluded), 1)
            self.assertEqual(excluded[0]["excluded_after_merge_line"], removed)
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 1)

    def test_reject_no_drop_shadow_dedupe_is_reviewed_when_reject_retained(self):
        shadow = "DOMAIN,shark-wm.sankuai.com,REJECT-NO-DROP"
        shadow_ip = "IP-CIDR,202.90.108.60/32,REJECT-NO-DROP,no-resolve"
        orphan = "DOMAIN,orphan.example,REJECT-NO-DROP"
        # NO-DROP variants of exact reviewed splash-scope exclusions
        # (Jacob Meituan block, 2026-12-30) classify via the REJECT form.
        variants = [
            "DOMAIN,shark-dp.meituan.com,REJECT-NO-DROP",
            "DOMAIN,shark-ps.meituan.com,REJECT-NO-DROP",
            "AND,((DOMAIN,w-quic.meituan.net),(PROTOCOL,QUIC)),REJECT-NO-DROP",
            "AND,((DOMAIN,s3plus-quic.meituan.net),(PROTOCOL,QUIC)),REJECT-NO-DROP",
        ]
        retained = [
            "DOMAIN,shark-wm.sankuai.com,REJECT",
            "IP-CIDR,202.90.108.60/32,REJECT,no-resolve",
        ]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = "[Rule]\n" + "\n".join(
                [shadow, shadow_ip, orphan] + variants + retained) + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text("[Rule]\n" + "\n".join(retained) + "\n", encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [], "script": [],
                "rule_events": [
                    {
                        "status": "included", "source": "aoomee",
                        "source_file": "plugins/meituan.lpx",
                        "normalized_line": line, "output_line": line,
                    }
                    for line in [shadow, shadow_ip, orphan] + variants + retained
                ],
            }), encoding="utf-8")
            report = reconcile(before, after, final, provenance)
            reviewed = [event for event in report["rule_events"]
                        if event.get("status") == "excluded_local_override"]
            unclassified = [event for event in report["rule_events"]
                            if event.get("status") == "excluded_post_merge_unclassified"]
            self.assertEqual(
                {event["excluded_after_merge_line"] for event in reviewed},
                {shadow, shadow_ip} | set(variants),
            )
            for event in reviewed:
                if event["excluded_after_merge_line"] in variants:
                    self.assertEqual(event["exclusion_source_file"],
                                     "tools/meituan_splash_filter.py")
                elif event["excluded_after_merge_line"] == shadow_ip:
                    # 202.90.108.60 is in the dropped HTTPDNS IP group;
                    # its NO-DROP copy classifies via the reviewed
                    # IP-group exclusion, not shadow dedupe.
                    self.assertIn("HTTPDNS server IP block removed",
                                  event["reason"])
                else:
                    self.assertIn("Shadow REJECT-NO-DROP", event["reason"])
                    self.assertEqual(event["exclusion_source_file"],
                                     "tools/integrate_meituan.py")
            self.assertEqual([event["excluded_after_merge_line"]
                              for event in unclassified], [orphan])
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 1)


    def test_records_unreachable_domain_reject_rewrite_and_script_exclusions(self):
        from finalize_provenance import (
            VERIFIED_LOCAL_RULE_EXCLUSIONS,
            VERIFIED_LOCAL_REWRITE_COVERAGE,
            VERIFIED_LOCAL_SCRIPT_EXCLUSIONS,
        )
        gdt_rule = "DOMAIN-SUFFIX,gdt.qq.com,REJECT"
        rtb_rule = "DOMAIN-SUFFIX,1rtb.net,REJECT"
        maoyan_rule = "DOMAIN,ad.maoyan.com,REJECT"
        removed_rules = [
            "DOMAIN,mi.gdt.qq.com,REJECT",
            "DOMAIN,v2mi.gdt.qq.com,REJECT",
            "DOMAIN,sdk.1rtb.net,REJECT",
        ]
        maoyan_rewrite = r"^https?:\/\/ad\.maoyan\.com\/api\/position\/detail reject_dict(200)"
        zlsdk_rewrite = r"^https?:\/\/zlsdk\.1rtb\.net\/sdk\/req_ad\?sdk_version=\d+\.\d+\.\d+\.\d+&device_os=iOS&accept_ad_type=\d+&app_id=\d+&pid=\d+&sdk_version_code=\d+ reject-dict"
        gdt_script = r"http-response ^https?:\/\/mi\.gdt\.qq\.com\/gdt_mview script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/adsense.js,tag=TENCENT,requires-body=true"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            before, after, final, provenance = [root / name for name in (
                "before.plugin", "after.plugin", "final.plugin", "provenance.json"
            )]
            source = (
                "[Rewrite]\n" + maoyan_rewrite + "\n" + zlsdk_rewrite + "\n"
                "[Script]\n" + gdt_script + "\n"
                "[Rule]\n" + "\n".join([gdt_rule, rtb_rule, maoyan_rule] + removed_rules) + "\n"
            )
            final_text = "[Rewrite]\n[Script]\n[Rule]\n" + "\n".join(
                [gdt_rule, rtb_rule, maoyan_rule]
            ) + "\n"
            before.write_text(source, encoding="utf-8")
            after.write_text(source, encoding="utf-8")
            final.write_text(final_text, encoding="utf-8")
            provenance.write_text(json.dumps({
                "rewrite": [
                    {"output_line": maoyan_rewrite, "sources": [{"source": "base"}]},
                    {"output_line": zlsdk_rewrite, "sources": [{"source": "base"}]},
                ],
                "script": [
                    {"output_line": gdt_script, "sources": [{"source": "base"}]},
                ],
                "rule_events": [
                    {"status": "included", "output_line": line, "source": "base",
                     "source_raw_line": line, "source_file": "base.plugin"}
                    for line in [gdt_rule, rtb_rule, maoyan_rule] + removed_rules
                ],
            }), encoding="utf-8")

            report = reconcile(before, after, final, provenance)
            rule_exclusions = [
                item for item in report["rule_events"]
                if item.get("status") == "excluded_local_override"
            ]
            self.assertEqual(
                {item["excluded_after_merge_line"] for item in rule_exclusions},
                set(removed_rules),
            )
            rewrite_exclusions = {item["source_raw_line"]: item for item in report["rewrite_exclusions"]}
            self.assertEqual(rewrite_exclusions[maoyan_rewrite]["covered_by"], maoyan_rule)
            self.assertEqual(rewrite_exclusions[zlsdk_rewrite]["covered_by"], rtb_rule)
            script_exclusions = {item["source_raw_line"]: item for item in report["script_exclusions"]}
            self.assertEqual(script_exclusions[gdt_script]["covered_by"], gdt_rule)
            self.assertTrue(set(removed_rules).issubset(VERIFIED_LOCAL_RULE_EXCLUSIONS))
            self.assertIn(maoyan_rewrite, VERIFIED_LOCAL_REWRITE_COVERAGE)
            self.assertIn(zlsdk_rewrite, VERIFIED_LOCAL_REWRITE_COVERAGE)
            self.assertIn(gdt_script, VERIFIED_LOCAL_SCRIPT_EXCLUSIONS)
            self.assertEqual(report["summary"]["unclassified_removed_rule_entries"], 0)

if __name__ == "__main__":
    unittest.main()
