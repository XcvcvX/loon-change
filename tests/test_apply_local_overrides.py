import re
import unittest
from apply_local_overrides import (apply, RULE, HELLOBIKE_ADDED_MITM_HOSTS,
                                   REQUIRED_MANHUAREN_SPLASH_MITM_HOSTS,
                                   MCD_SPLASH_RULE, REQUIRED_MCD_SPLASH_MITM_HOSTS)

BASE = """#!name=test
#!sources=existing+ZenmoFeiShi-Qx-HelloBike(ScriptHub-Loon)
[Rewrite]
^https?:\\/\\/example\\.com reject
^https?:\\/\\/api-htp\\.beizi\\.biz\\/mb\\/sdk0\\/json(?:\\?|$) reject-200
^https?:\\/\\/adservice\\.sigmob\\.cn\\/ad\\/v4 reject-200
[Script]
response if ${url} ~= /^https?:\\/\\/example/ then reject
http-response ^https?:\\/\\/api\\.hellobike\\.com(?::443)?\\/secretkey script-path=http://script.hub/convert/_start_/upstream.js, tag=easybike-ad
http-response ^https?:\\/\\/taxiapi\\.hellobike\\.com\\/api script-path=http://script.hub/convert/_start_/upstream.js, tag=easybike-ad
response if ${url} ~= /^https?:\\/\\/api\\.hellobike\\.com/ then script("https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/hellobike-clean.js") with tag="哈啰净化-接口", requires_body=true
[MITM]
hostname = creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com, api.hellobike.com, taxiapi.hellobike.com, marketingapi.hellobike.com, entertainment.hellobike.com, resource.51downapp.cn, api-htp.beizi.biz, adservice.sigmob.cn, tm.sigmob.cn, mi.gdt.qq.com, v2mi.gdt.qq.com
"""

class LocalOverrideTests(unittest.TestCase):

    def test_reviewed_rewrite_overlap_cleanup_normalizes_escape_depth(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules
        broad = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/202\\d{1}\\/\\d{2}\\/.*.jpg reject-200"
        april_to_september = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/2022\\/0[4-9]{1}\\/.*\\.jpg reject-200"
        october_to_december = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/2022\\/1[0-2]{1}\\/.*\\.jpg reject-200"
        # The production feed can contain the same regex with one additional
        # escaping layer. The broad 202x/month matcher covers both 2022 subsets.
        fixture = ["[Rewrite]", broad.replace(r"\\", r"\\\\"), april_to_september,
                   october_to_december]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(fixture)
        self.assertEqual(removed, 2)
        self.assertIn(fixture[1], cleaned)
        self.assertNotIn(april_to_september, cleaned)
        self.assertNotIn(october_to_december, cleaned)
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))


    def test_last_two_containment_and_action_equivalent_pairs_are_cleaned_idempotently(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules

        dangling_narrow = r"request if ${url} ~= /^https?:\/\/e\.dangdang\.com\/media\/api.+\?action=getDeviceStartPage/ then reject(404)"
        dangling_cover = r"request if ${url} ~= /^https?:\/\/e\.dangdang\.com\/.+?getDeviceStartPage/ then reject(404)"
        didi_narrow = r"request if ${url} ~= /^https:\/\/daijia\.kuaidadi\.com\/gateway\?api=prado\.cms\.delivery\.batch&apiVe/i then reject_dict(200)"
        didi_cover = r"request if ${url} ~= /^https:\/\/daijia\.kuaidadi\.com(:443)?\/gateway\?api=prado\.cms\.delivery\.batch/i then reject_dict(200)"
        fixture = ["[Rewrite]", dangling_narrow, dangling_cover, didi_narrow, didi_cover]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(fixture)
        self.assertEqual(removed, 2)
        self.assertNotIn(dangling_narrow, cleaned)
        self.assertNotIn(didi_narrow, cleaned)
        self.assertIn(dangling_cover, cleaned)
        self.assertIn(didi_cover, cleaned)
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))

    def test_proven_empty_negative_lookaheads_are_removed_exactly_and_fail_closed(self):
        from apply_local_overrides import (
            PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES,
            remove_proven_empty_negative_lookahead_rules,
        )
        self.assertEqual(len(PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES), 11)
        near_miss = PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES[1].replace("reject(404)", "reject(200)")
        pdd_ip = "IP-CIDR,203.0.113.10/32,REJECT,no-resolve"
        fixture = ["[Rewrite]", *PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES, near_miss, pdd_ip]
        cleaned, removed = remove_proven_empty_negative_lookahead_rules(fixture)
        self.assertEqual(removed, 11)
        self.assertTrue(all(rule not in cleaned for rule in PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES))
        self.assertIn(near_miss, cleaned)
        self.assertIn(pdd_ip, cleaned)
        self.assertEqual(remove_proven_empty_negative_lookahead_rules(cleaned), (cleaned, 0))
        with self.assertRaisesRegex(ValueError, "duplicate proven-empty"):
            remove_proven_empty_negative_lookahead_rules([
                PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES[0],
                PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES[0],
            ])

    def test_pdd_request_storm_rules_removed_and_hotquery_overlap_removed(self):
        from apply_local_overrides import (
            PDD_SEARCH_HOTQUERY_STANDALONE_RULE, PDD_FILTER_IP_REJECT_RULES,
            PDD_REQUEST_STORM_IP_RULES,
            cleanup_pdd_request_storm_rules,
        )
        from optimize_pinduoduo import QUERY_ENDPOINT_RULE
        fixture = [
            "[Rule]",
            "DOMAIN,meta.pinduoduo.com,REJECT",
            *sorted(PDD_REQUEST_STORM_IP_RULES),
            r'URL-REGEX, "^http:\\/\\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)(?:\\/v?[0-9]+)?\\/(?:sign_)?(?:(?:d|ss)[46]?|resolve)\\?", REJECT',
            r'URL-REGEX, "^http:\\/\\/\\[[0-9a-fA-F:]+\\](?:\\/v?[0-9]+)?\\/(?:sign_)?(?:(?:d|ss)[46]?|resolve)\\?", REJECT',
            "[Rewrite]",
            PDD_SEARCH_HOTQUERY_STANDALONE_RULE,
            QUERY_ENDPOINT_RULE,
        ]
        cleaned, removed = cleanup_pdd_request_storm_rules(fixture)
        self.assertEqual(len(PDD_FILTER_IP_REJECT_RULES), 87)
        self.assertEqual(removed, 91)
        self.assertNotIn("DOMAIN,meta.pinduoduo.com,REJECT", cleaned)
        self.assertNotIn("IP-CIDR,101.35.204.35/32,REJECT,no-resolve", cleaned)
        self.assertNotIn("IP-CIDR,114.110.97.97/32,REJECT,no-resolve", cleaned)
        self.assertFalse(any(line.startswith("IP-CIDR") for line in cleaned))
        self.assertFalse(any("25[0-5]" in line and "URL-REGEX" in line for line in cleaned))
        self.assertTrue(any("URL-REGEX" in line and "[0-9a-fA-F:]" in line for line in cleaned))
        self.assertNotIn(PDD_SEARCH_HOTQUERY_STANDALONE_RULE, cleaned)
        self.assertIn(QUERY_ENDPOINT_RULE, cleaned)
        self.assertEqual(cleanup_pdd_request_storm_rules(cleaned), (cleaned, 0))

    def test_pdd_duplicate_handlers_are_removed_but_response_cleaner_and_combined_zaire_matcher_remain(self):
        from apply_local_overrides import (
            PDD_GATHER_REQUEST_BLOCK_RULE, PDD_ZAIRE_LEGACY_REWRITE_RULE,
            cleanup_pdd_request_storm_rules,
        )
        gather_response = r'response if ${url} ~= /^https:\/\/api\.pinduoduo\.com\/api\/growth\/nagato\/app\/index\/gather/i then response.json.jq("del(.newer_index_banner.data)")'
        combined_zaire = r'request if ${url} ~= /^https:\/\/api\.pinduoduo\.com(?:\/search_hotquery|\/api\/(?:zaire_biz\/chat\/resource\/get_list_data|alexa\/goods\/back_up|caterham\/v3\/query\/(?:new_chat_group|personal|my_order_group|likes)))/i then reject_dict(200)'
        ipv4_httpdns = r'AND, ((URL-REGEX, "^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\/d(\d)?(?:\?|$)"), (USER-AGENT, "*com.xunmeng.pinduoduo*")), REJECT'
        ipv6_httpdns = r'AND, ((URL-REGEX, "^http:\/\/\[[0-9a-fA-F:]+\]\/d(\d)?\?"), (USER-AGENT, "*com.xunmeng.pinduoduo*")), REJECT'
        fixture = [
            "[Rule]", ipv4_httpdns, ipv6_httpdns,
            "[Rewrite]", PDD_GATHER_REQUEST_BLOCK_RULE, gather_response,
            PDD_ZAIRE_LEGACY_REWRITE_RULE, combined_zaire,
        ]
        cleaned, removed = cleanup_pdd_request_storm_rules(fixture)
        self.assertEqual(removed, 3)
        self.assertNotIn(PDD_GATHER_REQUEST_BLOCK_RULE, cleaned)
        self.assertNotIn(PDD_ZAIRE_LEGACY_REWRITE_RULE, cleaned)
        self.assertNotIn(ipv4_httpdns, cleaned)
        self.assertIn(gather_response, cleaned)
        self.assertIn(combined_zaire, cleaned)
        self.assertIn(ipv6_httpdns, cleaned)
        self.assertEqual(cleanup_pdd_request_storm_rules(cleaned), (cleaned, 0))

    def test_pdd_back_up_and_new_chat_group_shadow_rules_are_removed(self):
        from apply_local_overrides import (
            PDD_BACK_UP_SHADOW_RULE, PDD_NEW_CHAT_GROUP_SHADOW_RULE,
            cleanup_pdd_request_storm_rules,
        )
        from optimize_pinduoduo import QUERY_ENDPOINT_RULE
        actual_back_up = r"request if ${url} ~= /^https?:\/\/api\.pinduoduo\.com\/api\/alexa\/goods\/back_up/ then reject(404)"
        actual_new_chat = r"^https?:\/\/api\.pinduoduo\.com\/api\/caterham\/v\d\/query\/new_chat_group reject-dict"
        self.assertEqual(PDD_BACK_UP_SHADOW_RULE, actual_back_up)
        self.assertEqual(PDD_NEW_CHAT_GROUP_SHADOW_RULE, actual_new_chat)
        fixture = ["[Rewrite]", actual_back_up, actual_new_chat, QUERY_ENDPOINT_RULE]
        cleaned, removed = cleanup_pdd_request_storm_rules(fixture)
        self.assertEqual(removed, 2)
        self.assertNotIn(actual_back_up, cleaned)
        self.assertNotIn(actual_new_chat, cleaned)
        self.assertIn(QUERY_ENDPOINT_RULE, cleaned)
        self.assertEqual(cleanup_pdd_request_storm_rules(cleaned), (cleaned, 0))
    def test_pdd_shadow_rules_are_preserved_until_combined_cover_is_available(self):
        from apply_local_overrides import (
            PDD_BACK_UP_SHADOW_RULE, PDD_NEW_CHAT_GROUP_SHADOW_RULE,
            cleanup_pdd_request_storm_rules,
        )
        from optimize_pinduoduo import QUERY_ENDPOINT_RULE
        fixture = ["[Rewrite]", PDD_BACK_UP_SHADOW_RULE, PDD_NEW_CHAT_GROUP_SHADOW_RULE]
        preserved, removed = cleanup_pdd_request_storm_rules(fixture)
        self.assertEqual(preserved, fixture)
        self.assertEqual(removed, 0)
        covered = preserved + [QUERY_ENDPOINT_RULE]
        cleaned, removed = cleanup_pdd_request_storm_rules(covered)
        self.assertEqual(removed, 2)
        self.assertNotIn(PDD_BACK_UP_SHADOW_RULE, cleaned)
        self.assertNotIn(PDD_NEW_CHAT_GROUP_SHADOW_RULE, cleaned)
        self.assertIn(QUERY_ENDPOINT_RULE, cleaned)
        self.assertEqual(cleanup_pdd_request_storm_rules(cleaned), (cleaned, 0))
    def test_pdd_zaire_legacy_rule_is_preserved_without_combined_cover(self):
        from apply_local_overrides import (
            PDD_ZAIRE_LEGACY_REWRITE_RULE, cleanup_pdd_request_storm_rules,
        )
        fixture = ["[Rewrite]", PDD_ZAIRE_LEGACY_REWRITE_RULE]
        self.assertEqual(cleanup_pdd_request_storm_rules(fixture), (fixture, 0))

    def test_pdd_hotquery_standalone_rule_fails_closed_without_combined_matcher(self):
        from apply_local_overrides import (
            PDD_SEARCH_HOTQUERY_STANDALONE_RULE, cleanup_pdd_request_storm_rules,
        )
        with self.assertRaisesRegex(ValueError, "no combined covering matcher"):
            cleanup_pdd_request_storm_rules(["[Rewrite]", PDD_SEARCH_HOTQUERY_STANDALONE_RULE])

    def test_soul_ip_rewrite_and_mitm_are_removed_when_exact_ip_is_rejected(self):
        from apply_local_overrides import remove_soul_ip_redundant_handlers
        fixture = [
            "[Rule]", "IP-CIDR,47.110.187.87/32,REJECT,no-resolve",
            "[Rewrite]",
            r"request if ${url} ~= /^https:\/\/47\.110\.187\.87\/winterfell\/(?:v2\/)?getIpByDomain/i then reject_dict(200)",
            "[MITM]", "hostname = api.soulapp.cn, 47.110.187.87, other.example.com",
        ]
        cleaned, removed = remove_soul_ip_redundant_handlers(fixture)
        self.assertEqual(removed, 2)
        self.assertIn("IP-CIDR,47.110.187.87/32,REJECT,no-resolve", cleaned)
        self.assertFalse(any("getIpByDomain" in line for line in cleaned))
        self.assertEqual(cleaned[-1], "hostname = api.soulapp.cn, other.example.com")
        self.assertEqual(remove_soul_ip_redundant_handlers(cleaned), (cleaned, 0))

    def test_soul_ip_handlers_are_preserved_without_exact_ip_reject(self):
        from apply_local_overrides import remove_soul_ip_redundant_handlers
        fixture = [
            "[Rule]", "IP-CIDR,47.110.187.0/24,REJECT,no-resolve",
            "[Rewrite]",
            r"request if ${url} ~= /^https:\/\/47\.110\.187\.87\/winterfell\/(?:v2\/)?getIpByDomain/i then reject_dict(200)",
            "[MITM]", "hostname = 47.110.187.87",
        ]
        self.assertEqual(remove_soul_ip_redundant_handlers(fixture), (fixture, 0))


    def test_non_ad_toblog_telemetry_rule_and_orphan_mitm_hosts_are_removed(self):
        from apply_local_overrides import (
            remove_non_ad_telemetry_domain_blocks,
            remove_non_ad_telemetry_rewrite_rules,
            remove_orphaned_retired_mitm_hosts,
        )
        fixture = [
            "[Rule]",
            "DOMAIN-SUFFIX,ctobsnssdk.com,REJECT",
            "[Rewrite]",
            r"request if ${url} ~= /^https?:\\/\\/toblog\\.ctobsnssdk\\.com/i then reject(200)",
            "[Script]",
            "[MITM]",
            "hostname = gurd.snssdk.com, tnc3-alisc1.zijieapi.com, toblog.ctobsnssdk.com, active.example.com",
        ]
        cleaned, removed_rules = remove_non_ad_telemetry_domain_blocks(fixture)
        cleaned, removed_rewrites = remove_non_ad_telemetry_rewrite_rules(cleaned)
        cleaned, removed_hosts = remove_orphaned_retired_mitm_hosts(cleaned)
        self.assertEqual((removed_rules, removed_rewrites, removed_hosts), (1, 1, 3))
        self.assertNotIn("DOMAIN-SUFFIX,ctobsnssdk.com,REJECT", cleaned)
        self.assertFalse(any("toblog.ctobsnssdk.com" in line for line in cleaned))
        self.assertFalse(any("gurd.snssdk.com" in line or "tnc3-alisc1.zijieapi.com" in line for line in cleaned))
        self.assertIn("hostname = active.example.com", cleaned)

    def test_retired_mitm_host_is_preserved_when_a_live_handler_references_it(self):
        from apply_local_overrides import remove_orphaned_retired_mitm_hosts
        fixture = [
            "[Rewrite]",
            r"request if ${url} ~= /^https?:\\/\\/gurd\\.snssdk\\.com\\/src\\/server\\/v/ then reject(404)",
            "[MITM]",
            "hostname = gurd.snssdk.com, tnc3-alisc1.zijieapi.com",
        ]
        cleaned, removed = remove_orphaned_retired_mitm_hosts(fixture)
        self.assertEqual(removed, 1)
        self.assertTrue(any("gurd.snssdk.com" in line for line in cleaned))
        self.assertFalse(any("tnc3-alisc1.zijieapi.com" in line for line in cleaned))

    def test_non_ad_toblog_rewrite_cleanup_fails_closed_on_changed_matcher(self):
        from apply_local_overrides import remove_non_ad_telemetry_rewrite_rules
        fixture = [
            "[Rewrite]",
            r"request if ${url} ~= /^https?:\\/\\/toblog\\.ctobsnssdk\\.com\\/v2/i then reject(200)",
        ]
        with self.assertRaisesRegex(ValueError, "unreviewed ctobsnssdk Rewrite variant"):
            remove_non_ad_telemetry_rewrite_rules(fixture)

    def test_shared_host_rejects_are_narrowed_only_with_ad_path_and_mitm_coverage(self):
        from apply_local_overrides import remove_shared_host_domain_rejects
        fixture = [
            "[Rule]",
            "DOMAIN,amap-aos-info-nogw.amap.com,REJECT",
            "DOMAIN-SUFFIX,v.smtcdns.com,REJECT",
            "DOMAIN,e.jparking.cn,REJECT",
            "DOMAIN,lf-cdn-tos.bytescm.com,REJECT",
            "DOMAIN,business.msstatic.com,REJECT",
            "DOMAIN,mercury-gateway.ixiaochuan.cn,REJECT",
            "DOMAIN-SUFFIX,shunchangzhixing.com,REJECT",
            "DOMAIN-SUFFIX,sogaha.cn,REJECT",
            "[Rewrite]",
            r"request if ${url} ~= /^https?:\\/\\/amap-aos-info-nogw\\.amap\\.com\\/ws\\/aos\\/alimama\\/splash_screen_rt/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/apd-\\w+\\.v\\.smtcdns\\.com\\/(defaultts|omts|vmind\\.qqvideo)\\.tc\\.qq\\.com\\// then reject(404)",
            r"^https?:\\/\\/e\\.jparking\\.cn\\/ad-api reject-dict",
            r"request if ${url} ~= /^https?:\\/\\/e\\.jparking\\.cn\\/abTest-gateway\\/abTest-api/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/lf-cdn-tos\\.bytescm\\.com\\/obj\\/static\\/ad/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/lf-cdn-tos\\.bytescm\\.com\\/obj\\/static\\/ad\\// then reject(404)",
            r"^https?:\\/\\/business\\.msstatic\\.com\\/advertiser reject-200",
            r"request if ${url} ~= /^https?:\\/\\/mercury-gateway\\.ixiaochuan\\.cn\\/mercury\\/v\\d\\/ad\\// then reject(404)",
            r"^https?:\\/\\/ad\\.shunchangzhixing\\.com\\/getAd reject-dict",
            r"^https?:\\/\\/api\\.sogaha\\.cn\\/ssp\\/ad\\/get\\?ip reject-dict",
            r"request if ${url} ~= /^http:\\/\\/mercury-gateway\\.ixiaochuan\\.cn\\/mercury\\/v1\\/ad\\//i then reject(404)",
            "[MITM]",
            "hostname = amap-aos-info-nogw.amap.com, *.v.smtcdns.com, e.jparking.cn, lf-cdn-tos.bytescm.com, business.msstatic.com, mercury-gateway.ixiaochuan.cn, ad.shunchangzhixing.com, api.sogaha.cn",
        ]
        cleaned, removed = remove_shared_host_domain_rejects(fixture)
        self.assertEqual(removed, 8)
        for broad in (
            "DOMAIN,amap-aos-info-nogw.amap.com,REJECT",
            "DOMAIN-SUFFIX,v.smtcdns.com,REJECT",
            "DOMAIN,e.jparking.cn,REJECT",
            "DOMAIN,lf-cdn-tos.bytescm.com,REJECT",
            "DOMAIN,business.msstatic.com,REJECT",
            "DOMAIN,mercury-gateway.ixiaochuan.cn,REJECT",
            "DOMAIN-SUFFIX,shunchangzhixing.com,REJECT",
            "DOMAIN-SUFFIX,sogaha.cn,REJECT",
        ):
            self.assertNotIn(broad, cleaned)
        self.assertFalse(any("abTest-gateway/abTest-api" in line for line in cleaned))
        self.assertFalse(any("lf-cdn-tos.bytescm.com" in line and "/obj/static/ad//" in line.replace("\\", "") for line in cleaned))
        self.assertFalse(any("http://mercury-gateway.ixiaochuan.cn" in line for line in cleaned))
        for marker in ("alimama", "defaultts|omts|vmind", "e.jparking.cn/ad-api",
                       "lf-cdn-tos.bytescm.com/obj/static/ad", "business.msstatic.com/advertiser",
                       "mercury-gateway.ixiaochuan.cn/mercury", "ad.shunchangzhixing.com/getAd",
                       "api.sogaha.cn/ssp/ad/get?ip"):
            self.assertTrue(any(marker in line.replace("\\", "") for line in cleaned), marker)
        self.assertEqual(remove_shared_host_domain_rejects(cleaned), (cleaned, 0))

    def test_shared_host_domain_reject_is_preserved_without_path_guard_or_mitm(self):
        from apply_local_overrides import remove_shared_host_domain_rejects
        broad = "DOMAIN,amap-aos-info-nogw.amap.com,REJECT"
        no_guard = ["[Rule]", broad, "[Rewrite]", "[MITM]", "hostname = amap-aos-info-nogw.amap.com"]
        no_mitm = ["[Rule]", broad, "[Rewrite]",
            r"request if ${url} ~= /^https?:\\/\\/amap-aos-info-nogw\\.amap\\.com\\/ws\\/aos\\/alimama\\/splash_screen_rt/ then reject(404)",
            "[MITM]", "hostname = other.example.com"]
        self.assertEqual(remove_shared_host_domain_rejects(no_guard), (no_guard, 0))
        self.assertEqual(remove_shared_host_domain_rejects(no_mitm), (no_mitm, 0))

    def test_shared_host_domain_reject_duplicate_fails_closed(self):
        from apply_local_overrides import remove_shared_host_domain_rejects
        fixture = ["[Rule]", "DOMAIN,amap-aos-info-nogw.amap.com,REJECT",
                   "DOMAIN,amap-aos-info-nogw.amap.com,REJECT"]
        with self.assertRaisesRegex(ValueError, "duplicate shared-host domain REJECT"):
            remove_shared_host_domain_rejects(fixture)

    def test_removes_only_reviewed_non_ad_telemetry_domain_blocks(self):
        from apply_local_overrides import (
            NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES,
            remove_non_ad_telemetry_domain_blocks,
        )
        retained_ad_rules = [
            "DOMAIN-SUFFIX,pglstatp-toutiao.com,REJECT",
            "DOMAIN-SUFFIX,pangle.io,REJECT",
            "DOMAIN,dsp.ads.umeng.com,REJECT",
            "DOMAIN,df.tanx.com,REJECT",
            "DOMAIN,adsmind.gdtimg.com,REJECT",
            "DOMAIN-SUFFIX,h-adashx.ut.fliggy.com,REJECT",
            "DOMAIN,impdsp.meituan.com,REJECT",
        ]
        fixture = ["[Rule]", *sorted(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES), *retained_ad_rules,
                   "[Rewrite]", "sample splash rewrite"]
        cleaned, removed = remove_non_ad_telemetry_domain_blocks(fixture)
        self.assertEqual(removed, len(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES))
        for rule in NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES:
            self.assertNotIn(rule, cleaned)
        for rule in retained_ad_rules:
            self.assertIn(rule, cleaned)
        self.assertEqual(remove_non_ad_telemetry_domain_blocks(cleaned), (cleaned, 0))

    def test_telemetry_cleanup_only_operates_in_rule_section(self):
        from apply_local_overrides import NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES, remove_non_ad_telemetry_domain_blocks
        rule = sorted(NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES)[0]
        fixture = ["[Rewrite]", rule, "[Rule]", rule, "[MITM]", "hostname = telemetry.example.com"]
        cleaned, removed = remove_non_ad_telemetry_domain_blocks(fixture)
        self.assertEqual(removed, 1)
        self.assertIn(rule, cleaned)
        self.assertEqual(cleaned.count(rule), 1)

    def test_checked_in_plugin_has_no_reviewed_non_ad_telemetry_blocks(self):
        from pathlib import Path
        from apply_local_overrides import NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES
        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        text = plugin.read_text(encoding="utf-8")
        rule_section = text.split("[Rule]", 1)[1].split("[Rewrite]", 1)[0]
        normalized = {re.sub(r"\s+", "", line.strip()) for line in rule_section.splitlines()}
        normalized_rules = {re.sub(r"\s+", "", rule) for rule in NON_AD_TELEMETRY_DOMAIN_BLOCK_RULES}
        self.assertTrue(normalized_rules.isdisjoint(normalized))




    def test_orphan_didi_mitm_host_is_removed_but_retained_when_handler_exists(self):
        from apply_local_overrides import remove_orphan_didi_mitm_host
        no_handler = [
            "[Rewrite]", "request if ${url} ~= /^https:\/\/other\.example\/ad/ then reject(404)",
            "[Script]", "[MITM]", "hostname = as.xiaojukeji.com, api.example.com"
        ]
        result, removed = remove_orphan_didi_mitm_host(no_handler)
        self.assertEqual(removed, 1)
        self.assertNotIn("as.xiaojukeji.com", result[-1])
        self.assertIn("api.example.com", result[-1])

        with_handler = [
            "[Rewrite]", r'response if ${url} ~= /^https:\/\/as\.xiaojukeji\.com\/ep\/as\/toggles/ then response.json.jq(".data")',
            "[MITM]", "hostname = as.xiaojukeji.com, api.example.com"
        ]
        kept, removed = remove_orphan_didi_mitm_host(with_handler)
        self.assertEqual(removed, 0)
        self.assertIn("as.xiaojukeji.com", kept[-1])

    def test_didi_toggles_request_reject_is_removed_only_when_response_mitm_rewrite_exists(self):
        from apply_local_overrides import (
            DIDI_TOGGLES_REQUEST_REJECT,
            remove_didi_toggles_request_rejects,
        )
        response = r'response if ${url} ~= /^https:\/\/as\.xiaojukeji\.com\/ep\/as\/toggles\?/i then response.json.jq(".data")'
        fixture = ["[Rewrite]", DIDI_TOGGLES_REQUEST_REJECT, response, "[MITM]",
                   "hostname = as.xiaojukeji.com"]
        result, removed = remove_didi_toggles_request_rejects(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(DIDI_TOGGLES_REQUEST_REJECT, result)
        self.assertIn(response, result)
        self.assertEqual(remove_didi_toggles_request_rejects(result), (result, 0))

    def test_didi_toggles_request_reject_is_preserved_without_response_rewrite(self):
        from apply_local_overrides import (
            DIDI_TOGGLES_REQUEST_REJECT,
            remove_didi_toggles_request_rejects,
        )
        fixture = ["[Rewrite]", DIDI_TOGGLES_REQUEST_REJECT, "[MITM]",
                   "hostname = as.xiaojukeji.com"]
        self.assertEqual(remove_didi_toggles_request_rejects(fixture), (fixture, 0))

    def test_didi_toggles_reject_scope_drift_fails_closed(self):
        from apply_local_overrides import remove_didi_toggles_request_rejects
        fixture = [
            "[Rewrite]",
            r'^https?:\/\/as\.xiaojukeji\.com\/ep\/as\/toggles\/.* reject-dict',
            r'response if ${url} ~= /^https:\/\/as\.xiaojukeji\.com\/ep\/as\/toggles\?/i then response.json.jq(".data")',
            "[MITM]", "hostname = as.xiaojukeji.com"
        ]
        with self.assertRaisesRegex(ValueError, "Didi toggles request reject changed"):
            remove_didi_toggles_request_rejects(fixture)

    def test_meituan_cell_cdn_broad_reject_is_removed_without_touching_narrow_filters(self):
        from apply_local_overrides import (
            MEITUAN_CELL_BROAD_REJECT_RULE,
            remove_meituan_cell_broad_reject_rule,
        )

        narrow_image = r'^https?:\\/\\/p\\d\\.meituan\\.net\\/(display|mmc)\\/ reject-img'
        fixture = ["[Rewrite]", narrow_image, MEITUAN_CELL_BROAD_REJECT_RULE, "[Script]"]
        result, removed = remove_meituan_cell_broad_reject_rule(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(MEITUAN_CELL_BROAD_REJECT_RULE, result)
        self.assertIn(narrow_image, result)
        self.assertEqual(remove_meituan_cell_broad_reject_rule(result), (result, 0))
        with self.assertRaisesRegex(ValueError, "duplicate broad Meituan cell CDN reject"):
            remove_meituan_cell_broad_reject_rule(
                ["[Rewrite]", MEITUAN_CELL_BROAD_REJECT_RULE, MEITUAN_CELL_BROAD_REJECT_RULE]
            )

    def test_checked_in_plugin_does_not_block_all_meituan_cell_resources(self):
        from pathlib import Path
        from apply_local_overrides import MEITUAN_CELL_BROAD_REJECT_RULE
        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        self.assertNotIn(MEITUAN_CELL_BROAD_REJECT_RULE, plugin.read_text(encoding="utf-8"))

    def test_jd_product_detail_recommendation_api_is_not_rejected(self):
        from apply_local_overrides import (
            JD_UNSAFE_UNIFORM_RECOMMEND_RULE,
            JD_SAFE_UNIFORM_RECOMMEND_RULE,
            allow_jd_product_detail_recommendation_api,
        )

        fixture = ["[Rewrite]", JD_UNSAFE_UNIFORM_RECOMMEND_RULE, "[Script]"]
        result, changed = allow_jd_product_detail_recommendation_api(fixture)
        self.assertEqual(changed, 1)
        self.assertIn(JD_SAFE_UNIFORM_RECOMMEND_RULE, result)
        self.assertNotIn(JD_UNSAFE_UNIFORM_RECOMMEND_RULE, result)
        self.assertEqual(allow_jd_product_detail_recommendation_api(result), (result, 0))

    def test_jd_product_detail_recommendation_override_fails_closed_on_drift(self):
        from apply_local_overrides import (
            JD_UNSAFE_UNIFORM_RECOMMEND_RULE,
            allow_jd_product_detail_recommendation_api,
        )

        with self.assertRaisesRegex(ValueError, "uniformRecommend7 block changed"):
            allow_jd_product_detail_recommendation_api([
                "[Rewrite]", JD_UNSAFE_UNIFORM_RECOMMEND_RULE.replace("reject-200", "reject")
            ])
        with self.assertRaisesRegex(ValueError, "duplicated or mixed"):
            allow_jd_product_detail_recommendation_api([
                "[Rewrite]", JD_UNSAFE_UNIFORM_RECOMMEND_RULE,
                JD_UNSAFE_UNIFORM_RECOMMEND_RULE,
            ])

    def test_pupu_cleanup_removes_only_confirmed_duplicate_handlers_in_fixture(self):
        from apply_local_overrides import remove_redundant_pupu_response_scripts

        wool_ad = r'response if ${url} ~= /^https:\\/\\/j1\\.pupuapi\\.com\\/client\\/marketing\\/advertisement\\/v1/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/PupuSplashAds.js")'
        romeo_ad = r'response if ${url} ~= /^https:\\/\\/j1\\.pupuapi\\.com\\/client\\/marketing\\/advertisement\\/v1/i then script("https://raw.githubusercontent.com/ifflagged/Romeo/main/Modules/JavaScript/ishowshu/pupu/ishowshu_pp.js")'
        wool_orders = r'response if ${url} ~= /^https:\\/\\/j1\\.pupuapi\\.com\\/client\\/order\\/orders\\/list\\/v4/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/PupuSplashAds.js")'
        romeo_orders = r'response if ${url} ~= /^https:\\/\\/j1\\.pupuapi\\.com\\/client\\/order\\/orders\\/list\\/v4/i then script("https://raw.githubusercontent.com/ifflagged/Romeo/main/Modules/JavaScript/ishowshu/pupu/ishowshu_pp.js")'
        fixture = ["[Script]", wool_ad, romeo_ad, wool_orders, romeo_orders, "[MITM]"]
        result, removed = remove_redundant_pupu_response_scripts(fixture)
        self.assertEqual(removed, 2)
        self.assertIn(wool_ad, result)
        self.assertIn(wool_orders, result)
        self.assertNotIn(romeo_ad, result)
        self.assertNotIn(romeo_orders, result)
        self.assertEqual(remove_redundant_pupu_response_scripts(result), (result, 0))

    def test_pupu_cleanup_fails_closed_when_canonical_is_missing_or_duplicate(self):
        from apply_local_overrides import remove_redundant_pupu_response_scripts

        wool_ad = r'response if ${url} ~= /^https:\\/\\/j1\\.pupuapi\\.com\\/client\\/marketing\\/advertisement\\/v1/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/PupuSplashAds.js")'
        romeo_ad = r'response if ${url} ~= /^https:\\/\\/j1\\.pupuapi\\.com\\/client\\/marketing\\/advertisement\\/v1/i then script("https://raw.githubusercontent.com/ifflagged/Romeo/main/Modules/JavaScript/ishowshu/pupu/ishowshu_pp.js")'
        preserved, removed = remove_redundant_pupu_response_scripts(["[Script]", romeo_ad, "[MITM]"])
        self.assertEqual(removed, 0)
        self.assertIn(romeo_ad, preserved)

        duplicate = ["[Script]", wool_ad, romeo_ad, wool_ad, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate Pupu response handler"):
            remove_redundant_pupu_response_scripts(duplicate)

    def test_checked_in_plugin_uses_local_pupu_handlers_and_has_no_romeo_duplicate(self):
        from pathlib import Path
        from apply_local_overrides import apply, PUPU_LOCAL_SCRIPT_URL

        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        normalized = result.replace(chr(92), "")
        self.assertNotIn("ishowshu_pp.js", normalized)
        self.assertNotIn("PupuSplashAds.js", result)
        self.assertEqual(result.count(PUPU_LOCAL_SCRIPT_URL), 6)
        self.assertIn("/search/hot_keywords/v3/", normalized)
        self.assertIn("/order_settlement/detail/", normalized)

    def test_consolidates_starplucker_config_into_one_jq_parse(self):
        from apply_local_overrides import (
            STARPLUCKER_DOUBLE_JQ_RULE, STARPLUCKER_SINGLE_JQ_RULE,
            consolidate_starplucker_config_jq,
        )
        result, changed = consolidate_starplucker_config_jq([STARPLUCKER_DOUBLE_JQ_RULE])
        self.assertEqual(changed, 1)
        self.assertEqual(result, [STARPLUCKER_SINGLE_JQ_RULE])
        self.assertEqual(result[0].count("response.json.jq("), 1)
        self.assertIn("del(.search_suggestions)? |", result[0])

    def test_consolidates_upstream_split_starplucker_jq_rules_after_adjacent_merge(self):
        from apply_local_overrides import (
            STARPLUCKER_DOUBLE_JQ_RULE, STARPLUCKER_SINGLE_JQ_RULE,
            consolidate_starplucker_config_jq, merge_adjacent_response_json_rewrites,
        )
        prefix, pipeline = STARPLUCKER_DOUBLE_JQ_RULE.split(" then ", 1)
        first_action, second_action = pipeline.split(" | ", 1)
        first, second = prefix + " then " + first_action, prefix + " then " + second_action
        # The upstream converter emits the two actions as separate same-URL rules.
        merged, merge_count = merge_adjacent_response_json_rewrites([first, second])
        self.assertEqual(merge_count, 1)
        self.assertEqual(merged, [STARPLUCKER_DOUBLE_JQ_RULE])
        result, changed = consolidate_starplucker_config_jq(merged)
        self.assertEqual(changed, 1)
        self.assertEqual(result, [STARPLUCKER_SINGLE_JQ_RULE])
        self.assertEqual(result[0].count("response.json.jq("), 1)

    def test_starplucker_consolidation_fails_closed_on_rule_drift_or_duplicates(self):
        from apply_local_overrides import STARPLUCKER_DOUBLE_JQ_RULE, consolidate_starplucker_config_jq
        with self.assertRaisesRegex(ValueError, "StarPlucker config jq rule changed"):
            consolidate_starplucker_config_jq([STARPLUCKER_DOUBLE_JQ_RULE, STARPLUCKER_DOUBLE_JQ_RULE])
        changed = STARPLUCKER_DOUBLE_JQ_RULE.replace("search_suggestions", "search_suggestion")
        with self.assertRaisesRegex(ValueError, "StarPlucker config jq rule changed"):
            consolidate_starplucker_config_jq([changed])



    def test_removes_leisu_shared_meituan_cdn_host_wide_reject_only(self):
        from pathlib import Path
        from apply_local_overrides import (
            LEISU_SHARED_MEITUAN_CDN_HOST_RULE,
            remove_leisu_shared_meituan_cdn_host_rule,
            apply,
        )
        broad = LEISU_SHARED_MEITUAN_CDN_HOST_RULE
        retained_rules = [
            r'^https?:\\/\\/(s3plus|flowplus)\\.meituan\\.net\\/v\\d\\/\\w+\\/linglong\\/.+\\.(?:gif|jpg|mp4) reject-img',
            r'request if ${url} ~= /^https?:\\/\\/s3plus\\.meituan\\.net\\/v\\d\\/mss_\\w+\\/waimai-alita\\/\\w+\\.zip$/ then reject(404)',
            r'request if ${url} ~= /^https?:\\/\\/s3plus\\.meituan\\.net\\/v\\d\\/mss_\\w+\\/brandcpt/ then reject(404)',
            r'^https?:\\/\\/s3plus\\.meituan\\.net\\/v\\d\\/mss_\\w+\\/goku\\/(?:lottie|lucency) reject-img',
            r'request if ${url} ~= /^https?:\\/\\/s3plus\\.meituan\\.net\\/ocean-blk-index\\/index\\/blk_conf/ then reject(404)',
            r'request if ${url} ~= /^https?:\\/\\/img1\\.360buyimg\\.com\\/pop\\/jfs\\/t1/i then reject_dict(200)',
            r'request if ${url} ~= /^https?:\\/\\/app-gateway\\.leisuapi\\.com\\/v1\\/app\\/mobile\\/ads/i then reject_dict(200)',
        ]
        fixture = ['[Rewrite]', broad, *retained_rules, '[Script]', '[MITM]']
        cleaned, removed = remove_leisu_shared_meituan_cdn_host_rule(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(broad, cleaned)
        for rule in retained_rules:
            self.assertIn(rule, cleaned)
        self.assertEqual(remove_leisu_shared_meituan_cdn_host_rule(cleaned), (cleaned, 0))
        with self.assertRaisesRegex(ValueError, 'duplicate Leisu shared Meituan CDN rule'):
            remove_leisu_shared_meituan_cdn_host_rule(['[Rewrite]', broad, broad])

        # The production transformation must apply the same cleanup to the aggregated snapshot.
        plugin = Path(__file__).with_name('allAdRewrite.plugin').read_text(encoding='utf-8')
        result = apply(plugin)
        self.assertNotIn(broad, result)
        normalized = result.replace(chr(92), '')
        self.assertIn('img1.360buyimg.com', normalized)
        self.assertIn('app-gateway.leisuapi.com', normalized)

    def test_scopes_taobao_ossgw_block_to_ad_creatives_only(self):
        from apply_local_overrides import (
            TAOBAO_OSS_BROAD_DOMAIN_RULE,
            TAOBAO_OSS_LEGACY_CREATIVE_RULE,
            TAOBAO_OSS_SCOPED_CREATIVE_RULE,
        )
        base = """#!name=test
[Rule]
DOMAIN,ossgw.alicdn.com,REJECT
DOMAIN,ut.taobao.com,REJECT
[Rewrite]
^https?:\\/\\/ossgw.alicdn.com\\/creatives-assets\\/image\\/ reject-200
^https?:\\/\\/acs\\.m\\.taobao\\.com\\/gw\\/mtop\\.film\\.mtopadvertiseapi\\.queryadvertise reject-dict
[Script]
[MITM]
hostname = ossgw.alicdn.com, acs.m.taobao.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""
        result = apply(base)
        rule_section = result.split("[Rule]", 1)[1].split("[Rewrite]", 1)[0]
        rewrite_section = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertNotIn(TAOBAO_OSS_BROAD_DOMAIN_RULE, rule_section)
        self.assertNotIn(TAOBAO_OSS_LEGACY_CREATIVE_RULE, rewrite_section)
        self.assertEqual(rewrite_section.count(TAOBAO_OSS_SCOPED_CREATIVE_RULE), 1)
        self.assertNotIn("DOMAIN,ut.taobao.com,REJECT", rule_section)
        self.assertIn("acs\\.m\\.taobao", rewrite_section)
        self.assertIn("ossgw.alicdn.com", result.split("[MITM]", 1)[1])
        self.assertEqual(apply(result), result)

    def test_taobao_oss_scope_rejects_broad_rule_without_path_replacement(self):
        base = """#!name=test
[Rule]
DOMAIN,ossgw.alicdn.com,REJECT
[Rewrite]
^https?:\\/\\/other\\.example reject
[Script]
[MITM]
hostname = ossgw.alicdn.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""
        with self.assertRaises(ValueError):
            apply(base)

    def test_taobao_oss_scope_rejects_unreviewed_domain_rule_variant(self):
        base = """#!name=test
[Rule]
DOMAIN-SUFFIX,ossgw.alicdn.com,REJECT
[Rewrite]
^https?:\\/\\/ossgw.alicdn.com\\/creatives-assets\\/image\\/ reject-200
[Script]
[MITM]
hostname = ossgw.alicdn.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""
        with self.assertRaises(ValueError):
            apply(base)

    def test_taobao_oss_scope_requires_existing_mitm_hostname(self):
        base = """#!name=test
[Rule]
DOMAIN,ossgw.alicdn.com,REJECT
[Rewrite]
^https?:\\/\\/ossgw.alicdn.com\\/creatives-assets\\/image\\/ reject-200
[Script]
[MITM]
hostname = acs.m.taobao.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""
        with self.assertRaises(ValueError):
            apply(base)

    def test_removes_only_exact_handlers_already_covered_by_domain_reject(self):
        from apply_local_overrides import remove_redundant_domain_reject_layers

        maoyan = r"request if ${url} ~= /^https:\/\/ad\.maoyan\.com\/api\/position\/detail/i then reject_dict(200)"
        zlsdk = r"^https?:\/\/zlsdk\.1rtb\.net\/sdk\/req_ad\?sdk_version=\d+\.\d+\.\d+\.\d+&device_os=iOS&accept_ad_type=\d+&app_id=\d+&pid=\d+&sdk_version_code=\d+ reject-dict"
        gdt_script = r"http-response ^https?:\/\/mi\.gdt\.qq\.com\/gdt_mview script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/adsense.js,tag=TENCENT,requires-body=true"
        fixture = [
            "[Rule]",
            "DOMAIN-SUFFIX,gdt.qq.com,REJECT",
            "DOMAIN,mi.gdt.qq.com,REJECT",
            "DOMAIN,v2mi.gdt.qq.com,REJECT",
            "DOMAIN-SUFFIX,1rtb.net,REJECT",
            "DOMAIN,sdk.1rtb.net,REJECT",
            "DOMAIN,ad.maoyan.com,REJECT",
            "DOMAIN,ad.chelaile.net.cn,REJECT",
            "[Rewrite]",
            maoyan,
            zlsdk,
            "[Script]",
            gdt_script,
            "[MITM]",
            "hostname = ad.maoyan.com, ad.chelaile.net.cn, mi.gdt.qq.com, zlsdk.1rtb.net, keep.example.com",
        ]

        cleaned, removed = remove_redundant_domain_reject_layers(fixture)
        self.assertEqual(removed, 10, repr(cleaned))
        self.assertNotIn("DOMAIN,mi.gdt.qq.com,REJECT", cleaned)
        self.assertNotIn("DOMAIN,v2mi.gdt.qq.com,REJECT", cleaned)
        self.assertNotIn("DOMAIN,sdk.1rtb.net,REJECT", cleaned)
        self.assertNotIn(maoyan, cleaned)
        self.assertNotIn(zlsdk, cleaned)
        self.assertNotIn(gdt_script, cleaned)
        mitm = next(line for line in cleaned if line.startswith("hostname ="))
        self.assertEqual(mitm, "hostname = keep.example.com")
        again, second_removed = remove_redundant_domain_reject_layers(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)

    def test_keeps_mitm_when_the_covering_domain_reject_is_missing(self):
        from apply_local_overrides import remove_redundant_domain_reject_layers

        fixture = [
            "[Rewrite]",
            "[Script]",
            "[MITM]",
            "hostname = ad.maoyan.com, keep.example.com",
        ]
        cleaned, removed = remove_redundant_domain_reject_layers(fixture)
        self.assertEqual(removed, 0)
        self.assertIn("hostname = ad.maoyan.com, keep.example.com", cleaned)

    def test_removes_pr129_hellobike_integration_and_preserves_existing_hosts(self):
        result = apply(BASE)
        self.assertIn(RULE, result)
        self.assertNotIn("ZenmoFeiShi-Qx-HelloBike(ScriptHub-Loon)", result)
        self.assertNotIn("script.hub/convert", result)
        self.assertNotIn("easybike-ad", result)
        self.assertNotIn("hellobike-clean.js", result)
        self.assertNotIn("api-htp.beizi.biz", result)
        self.assertNotIn("adservice.sigmob.cn", result)
        self.assertIn("api.hellobike.com", result)  # existed before PR #129
        for host in HELLOBIKE_ADDED_MITM_HOSTS:
            self.assertNotIn(host, result)
        self.assertIn("creditcardapp.bankcomm.cn", result)
        self.assertEqual(apply(result), result)

    def test_preserves_mitm_for_non_hellobike_script_reference(self):
        trigger = r"http-response ^https?:\\/\\/mi\\.gdt\\.qq\\.com\\/gdt_mview script-path=https://example.invalid/ad.js, tag=base-ad"
        base = BASE.replace("[Script]", "[Script]\n" + trigger)
        result = apply(base)
        mitm = result.split("[MITM]", 1)[1]
        self.assertIn("mi.gdt.qq.com", mitm)
        self.assertIn(trigger, result)
        self.assertNotIn("adservice.sigmob.cn", mitm)

    def test_scopes_yyting_request_rule_to_known_hosts(self):
        # Exercise the exact single-backslash URL escaping found in allAdRewrite.plugin.
        broad = r"request if ${url} ~= /^https?:\/\/.*\/yyting\/advertclient\/ClientAdvertList.action/ then reject(404)"
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + broad)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertNotIn(broad, rewrite)
        self.assertIn(r"^https?:\/\/118\.178\.214\.118\/yyting\/advertclient\/ClientAdvertList\.action", rewrite)
        self.assertIn(r"^https?:\/\/dapis\.mting\.info\/yyting\/advertclient\/ClientAdvertList\.action", rewrite)
        self.assertEqual(apply(result), result)

    def test_scopes_yyting_when_upstream_uses_repeated_slash_escapes(self):
        broad = r"request if ${url} ~= /^https?:\\\\/\\\\/.*\\\\/yyting\\\\/advertclient\\\\/ClientAdvertList.action/ then reject(404)"
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + broad)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertNotIn(broad, rewrite)
        self.assertIn(r"^https?:\/\/118\.178\.214\.118\/yyting\/advertclient\/ClientAdvertList\.action", rewrite)
        self.assertIn(r"^https?:\/\/dapis\.mting\.info\/yyting\/advertclient\/ClientAdvertList\.action", rewrite)
        self.assertEqual(apply(result), result)

    def test_maidanba_rule_has_valid_single_escaped_url_pattern(self):
        expected = r"^https?:\/\/creditcard\.bankcomm\.(?:cn|com)\/tofimg\/bucket-pj-btss-tfcn-dmz\/OSS-F\/.+/i"
        self.assertIn(expected, RULE)
        self.assertNotIn(r"^https?:\\/\\/", RULE)
        result = apply(BASE)
        script_section = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertIn(RULE, script_section)
        self.assertIn("binary_body_mode=true", RULE)


    def test_pdd_httpdns_ipv4_rule_requires_path_boundary(self):
        base = r"""#!name=test
[Rule]
AND, ((URL-REGEX, "^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\/d(\d)?"), (USER-AGENT, "*com.xunmeng.pinduoduo*")), REJECT
AND,((URL-REGEX,"^http:\/\/((25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\/d(\d)?"),(USER-AGENT,"*com.xunmeng.pinduoduo*")),REJECT
[Rewrite]
^https?:\/\/example\.com reject
[Script]
[MITM]
hostname = creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""
        result = apply(base)
        self.assertEqual(result.count(r"\/d(\d)?(?:\?|$)"), 0)
        self.assertNotIn("com.xunmeng.pinduoduo", result)
        self.assertEqual(apply(result), result)

    def test_pdd_httpdns_ipv6_query_boundary_is_preserved_and_repaired(self):
        original = r"""#!name=test
[Rule]
AND, ((URL-REGEX, "^http:\/\/\[[0-9a-fA-F:]+\]\/d(\d)?\?"), (USER-AGENT, "*com.xunmeng.pinduoduo*")), REJECT
[Rewrite]
^https?:\/\/example\.com reject
[Script]
[MITM]
hostname = creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""
        result = apply(original)
        self.assertIn(r"\/d(\d)?\?", result)
        self.assertNotIn(r"\/d(\d)?(?:\?|$)\?", result)
        self.assertEqual(apply(result), result)

        # Repair the exact malformed IPv6 form emitted by the previous override.
        previous_bad = original.replace(r"\/d(\d)?\?", r"\/d(\d)?(?:\?|$)\?")
        repaired = apply(previous_bad)
        self.assertIn(r"\/d(\d)?\?", repaired)
        self.assertNotIn(r"\/d(\d)?(?:\?|$)\?", repaired)

    def test_pdd_httpdns_rule_drift_fails_closed(self):
        marker_line = 'AND, ((URL-REGEX, "changed"), (USER-AGENT, "*com.xunmeng.pinduoduo*")), REJECT'
        base = BASE.replace("[Rewrite]", "[Rule]\n" + marker_line + "\n[Rewrite]")
        with self.assertRaises(ValueError):
            apply(base)


    def test_merges_adjacent_same_condition_response_json_actions_in_order(self):
        first = 'response if ${url} ~= /^https:\\/\\/api\\.example\\.com/ then response.json.delete("data.a")'
        second = 'response if ${url} ~= /^https:\\/\\/api\\.example\\.com/ then response.json.jq(".data.b = []")'
        from apply_local_overrides import merge_adjacent_response_json_rewrites
        result, count = merge_adjacent_response_json_rewrites([first, "", second])
        self.assertEqual(count, 1)
        self.assertEqual(len(result), 1)
        self.assertIn(" | ", result[0])
        self.assertLess(result[0].index("data.a"), result[0].index("data.b"))

    def test_merges_jq_actions_without_splitting_internal_pipe_operators(self):
        from apply_local_overrides import merge_adjacent_response_json_rewrites
        prefix = "response if ${url} ~= /api/ then "
        first = prefix + 'response.json.delete("data.header")'
        jq = prefix + "response.json.jq('.data.rows |= map(select(.type == \"card\")) | .data.banner')"
        third = prefix + 'response.json.delete("data.footer")'
        result, count = merge_adjacent_response_json_rewrites([first, jq, third])
        self.assertEqual(count, 1)
        self.assertEqual(len(result), 1)
        self.assertIn("response.json.delete", result[0])
        self.assertIn(".data.rows |= map(select(.type == \"card\")) | .data.banner", result[0])
        self.assertEqual(merge_adjacent_response_json_rewrites(result)[1], 0)

    def test_does_not_merge_different_conditions_or_request_actions(self):
        from apply_local_overrides import merge_adjacent_response_json_rewrites
        a = 'response if ${url} ~= /api/ then response.json.delete("data.a")'
        b = 'response if ${url} ~= /other/ then response.json.delete("data.b")'
        result, count = merge_adjacent_response_json_rewrites([a, b])
        self.assertEqual(count, 0)
        self.assertEqual(result, [a, b])

    def test_removes_soul_https_rule_only_after_covering_http_rule(self):
        from apply_local_overrides import SOUL_TEENAGER_CONFIG_BROAD_RULE, SOUL_TEENAGER_CONFIG_HTTPS_RULE
        broad = SOUL_TEENAGER_CONFIG_BROAD_RULE
        narrow = SOUL_TEENAGER_CONFIG_HTTPS_RULE
        similar = narrow.replace("reject-dict", "reject")
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + broad + "\n" + narrow + "\n" + similar)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertEqual(sum(item.strip() == broad for item in rewrite.splitlines()), 1)
        self.assertEqual(sum(item.strip() == narrow for item in rewrite.splitlines()), 0)
        self.assertEqual(sum(item.strip() == similar for item in rewrite.splitlines()), 1)
        self.assertEqual(apply(result), result)

    def test_preserves_soul_https_rule_if_broader_rule_comes_later(self):
        from apply_local_overrides import SOUL_TEENAGER_CONFIG_BROAD_RULE, SOUL_TEENAGER_CONFIG_HTTPS_RULE
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + SOUL_TEENAGER_CONFIG_HTTPS_RULE + "\n" + SOUL_TEENAGER_CONFIG_BROAD_RULE)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertEqual(sum(item.strip() == SOUL_TEENAGER_CONFIG_HTTPS_RULE for item in rewrite.splitlines()), 1)


    def test_removes_peopleapp_rules_shadowed_by_earlier_legacy_rejects(self):
        from apply_local_overrides import (
            PEOPLEAPP_HOME_AD_BROAD_RULE, PEOPLEAPP_HOME_AD_SHADOW_RULE,
            PEOPLEAPP_IMAGE_AD_BROAD_RULE, PEOPLEAPP_IMAGE_AD_SHADOW_RULE,
        )
        expected_home_shadow = r"request if ${url} ~= /^https?:\/\/app\.peopleapp\.com\/Api\/\d+\/HomeApi\/(adv|getAdvertImage)/ then reject(404)"
        expected_image_shadow = r"request if ${url} ~= /^https?:\/\/adstatic\.peopleapp\.com\/upload\/AppLoad\/.*\.(jpg|png)/ then reject(200)"
        self.assertEqual(PEOPLEAPP_HOME_AD_SHADOW_RULE, expected_home_shadow)
        self.assertEqual(PEOPLEAPP_IMAGE_AD_SHADOW_RULE, expected_image_shadow)
        base = BASE.replace(
            "[Rewrite]",
            "[Rewrite]\n" + PEOPLEAPP_HOME_AD_BROAD_RULE + "\n" + expected_home_shadow
            + "\n" + PEOPLEAPP_IMAGE_AD_BROAD_RULE + "\n" + expected_image_shadow
        )
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertEqual(sum(x.strip() == PEOPLEAPP_HOME_AD_BROAD_RULE for x in rewrite.splitlines()), 1)
        self.assertEqual(sum(x.strip() == PEOPLEAPP_HOME_AD_SHADOW_RULE for x in rewrite.splitlines()), 0)
        self.assertEqual(sum(x.strip() == PEOPLEAPP_IMAGE_AD_BROAD_RULE for x in rewrite.splitlines()), 1)
        self.assertEqual(sum(x.strip() == PEOPLEAPP_IMAGE_AD_SHADOW_RULE for x in rewrite.splitlines()), 0)
        self.assertEqual(apply(result), result)

    def test_preserves_peopleapp_shadow_rules_when_legacy_guard_is_missing_or_later(self):
        from apply_local_overrides import PEOPLEAPP_HOME_AD_BROAD_RULE, PEOPLEAPP_HOME_AD_SHADOW_RULE
        without_broad = BASE.replace("[Rewrite]", "[Rewrite]\n" + PEOPLEAPP_HOME_AD_SHADOW_RULE)
        result = apply(without_broad)
        self.assertIn(PEOPLEAPP_HOME_AD_SHADOW_RULE, result)
        reversed_order = BASE.replace("[Rewrite]", "[Rewrite]\n" + PEOPLEAPP_HOME_AD_SHADOW_RULE + "\n" + PEOPLEAPP_HOME_AD_BROAD_RULE)
        result = apply(reversed_order)
        self.assertIn(PEOPLEAPP_HOME_AD_SHADOW_RULE, result)


    def test_removes_only_later_terminal_block_action_variants(self):
        from apply_local_overrides import SHADOWED_TERMINAL_BLOCK_RULE_PAIRS
        expected = (
            (r"^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.taobao\.idlecommerce\.splash\.ads reject-dict", r"^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.taobao\.idlecommerce\.splash\.ads reject-200"),
            (r"^https:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.taobao\.wireless\.home\.splash\.awesome\.get reject-dict", r"^https:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.taobao\.wireless\.home\.splash\.awesome\.get reject-200"),
            (r"^https?:\/\/(bdsp-x|dsp-x)\.jd\.com\/adx\/ reject-200", r"^https?:\/\/(bdsp-x|dsp-x)\.jd\.com\/adx\/ reject"),
            (r"^https?:\/\/axxd\.xmseeyouyima\.com\/.*getad\? reject", r"^https?:\/\/axxd\.xmseeyouyima\.com\/.*getad\? reject-dict"),
            (r"^https?:\/\/axxd\.xmseeyouyima\.com\/ad reject", r"^https?:\/\/axxd\.xmseeyouyima\.com\/ad reject-dict"),
            (r"^https?:\/\/c\.m\.163\.com\/nc\/gl\/ reject", r"^https?:\/\/c\.m\.163\.com\/nc\/gl\/ reject-200"),
            (r"^https?:\/\/cdn1\.mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\/ reject-200", r"^https?:\/\/cdn1\.mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\/ reject-dict"),
            (r"^https?:\/\/mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\/ reject-200", r"^https?:\/\/mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\/ reject-dict"),
            (r"^https?:\/\/support\.you\.163\.com\/xhr\/boot\/getBootMedia reject", r"^https?:\/\/support\.you\.163\.com\/xhr\/boot\/getBootMedia reject-200"),
            (r"request if ${url} ~= /^https?:\/\/support\.you\.163\.com\/xhr\/boot\/getBootMedia/ then reject(404)", r"^https?:\/\/support\.you\.163\.com\/xhr\/boot\/getBootMedia reject-200"),
            (r"^https?:\/\/us\.l\.qq\.com\/exapp reject-200", r"^https?:\/\/us\.l\.qq\.com\/exapp reject"),
            (r"^https?:\/\/x\.seeyouyima\.com\/adx\/staticstics\? reject", r"^https?:\/\/x\.seeyouyima\.com\/adx\/staticstics\? reject-200"),
            (r"request if ${url} ~= /^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.taobao\.idle\.home\.welcome/i then reject_dict(200)", r"request if ${url} ~= /^https:\/\/acs\.m\.taobao\.com\/gw\/mtop\.taobao\.idle\.home\.welcome/i then reject(404)"),
            (r"request if ${url} ~= /^https?:\/\/adx-cn\.anythinktech\.com\/bid/ then reject_dict(200)", r"request if ${url} ~= /^https?:\/\/adx-cn\.anythinktech\.com\/bid/ then reject(200)"),
            (r"request if ${url} ~= /^https?:\/\/mime\.baidu\.com\/v5\/start_screen_ads\/list/ then reject(404)", r"request if ${url} ~= /^https?:\/\/mime\.baidu\.com\/v5\/start_screen_ads\/list/ then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/182\\.92\\.244\\.70\\/d\\/json/ then reject(404)", "request if ${url} ~= /^https?:\\/\\/182\\.92\\.244\\.70\\/d\\/json/ then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/acs\\.m\\.taobao\\.com\\/gw\\/mtop\\.etao\\.noah\\.query\\/.+tao_splash/ then reject(404)", "request if ${url} ~= /^https?:\\/\\/acs\\.m\\.taobao\\.com\\/gw\\/mtop\\.etao\\.noah\\.query\\/.+tao_splash/ then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/acs\\.m\\.taobao\\.com\\/gw\\/mtop\\.alimama\\.etao\\.config\\.query\\/.+?etao_advertise/ then reject(404)", "request if ${url} ~= /^https?:\\/\\/acs\\.m\\.taobao\\.com\\/gw\\/mtop\\.alimama\\.etao\\.config\\.query\\/.+?etao_advertise/ then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/api\\.douban\\.com\\/v\\d\\/app_ads\\// then reject(404)", "request if ${url} ~= /^https?:\\/\\/api\\.douban\\.com\\/v\\d\\/app_ads\\// then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/go\\.babytree\\.com\\/go_tool\\/api\\/feeding_record\\/get_home_banner_info/ then reject(404)", "request if ${url} ~= /^https?:\\/\\/go\\.babytree\\.com\\/go_tool\\/api\\/feeding_record\\/get_home_banner_info/ then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/p\\.kuaidi100\\.com\\/advertisement\\// then reject(404)", "request if ${url} ~= /^https?:\\/\\/p\\.kuaidi100\\.com\\/advertisement\\// then reject_dict(200)"),
    ("request if ${url} ~= /^https?:\\/\\/api\\.jr\\.mi\\.com\\/jr\\/api\\/playScreen/ then reject(404)", "request if ${url} ~= /^https?:\\/\\/api\\.jr\\.mi\\.com\\/jr\\/api\\/playScreen/ then reject(200)"),
        )
        self.assertEqual(SHADOWED_TERMINAL_BLOCK_RULE_PAIRS, expected)
        fixture_rules = "\n".join(line for pair in expected for line in pair)
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + fixture_rules)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        for guard, shadow in expected:
            self.assertIn(guard, rewrite)
            self.assertNotIn(shadow, {item.strip() for item in rewrite.splitlines()})
        self.assertEqual(apply(result), result)


    def test_removes_51fanli_month_rules_covered_by_year_month_wildcard(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules
        broad = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/202\\d{1}\\/\\d{2}\\/.*.jpg reject-200"
        april_to_september = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/2022\\/0[4-9]{1}\\/.*\\.jpg reject-200"
        october_to_december = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/2022\\/1[0-2]{1}\\/.*\\.jpg reject-200"
        fixture = [broad, april_to_september, october_to_december]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(fixture)
        self.assertEqual(removed, 2)
        self.assertEqual(cleaned, [broad])
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))

    def test_preserves_51fanli_month_rules_without_broad_cover(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules
        narrow = r"^https?:\\/\\/l[0-9]{1}\\.51fanli\\.net\\/app\\/images\\/splash\\/2022\\/0[4-9]{1}\\/.*\\.jpg reject-200"
        self.assertEqual(remove_reviewed_rewrite_overlap_rules([narrow]), ([narrow], 0))

    def test_boc_v2_mock_supersedes_legacy_reject200_duplicates(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules
        legacy = [
            r"^https?:\/\/mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\/ reject-200",
            r"^https?:\/\/mbs\.boc\.cn\/ubas-mgateway-static\/images\/advertType\/.+.jpg reject-200",
            r"^https?:\/\/cdn1\.mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\/ reject-200",
            r"^https?:\/\/cdn1\.mbs\.boc\.cn\/ubas-mgateway-static\/images\/advertType\/\.+\.jpg reject-200",
        ]
        v2 = [
            r'response if ${url} ~= /^https?:\/\/mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\//i then response.body.mock("text", "", 200)',
            r'response if ${url} ~= /^https?:\/\/mbs\.boc\.cn\/ubas-mgateway-static\/images\/advertType\/.+.jpg/i then response.body.mock("text", "", 200)',
            r'response if ${url} ~= /^https?:\/\/cdn1\.mbs\.boc\.cn\/ubas-mgateway-static\/images\/theme\//i then response.body.mock("text", "", 200)',
            r'response if ${url} ~= /^https?:\/\/cdn1\.mbs\.boc\.cn\/ubas-mgateway-static\/images\/advertType\/\.+\.jpg/i then response.body.mock("text", "", 200)',
        ]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(legacy + v2)
        self.assertEqual(removed, 4)
        self.assertEqual(cleaned, v2)
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))
        # Without the v2 rows the legacy rows are preserved.
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(legacy), (legacy, 0))

    def test_removes_legacy_image_only_rules_covered_by_request_reject(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules
        rules = [
            r"^https?:\/\/118\.178\.214\.118\/yyting\/advertclient\/ClientAdvertList\.action reject-img",
            r"request if ${url} ~= /^https?:\/\/118\.178\.214\.118\/yyting\/advertclient\/ClientAdvertList\.action/ then reject(404)",
            r"^https?:\/\/dapis\.mting\.info\/yyting\/advertclient\/ClientAdvertList\.action reject-img",
            r"request if ${url} ~= /^https?:\/\/dapis\.mting\.info\/yyting\/advertclient\/ClientAdvertList\.action/ then reject(404)",
        ]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(rules)
        self.assertEqual(removed, 2)
        self.assertEqual(cleaned, [rules[1], rules[3]])
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))

    def test_preserves_legacy_image_only_rule_without_request_guard(self):
        from apply_local_overrides import remove_reviewed_rewrite_overlap_rules
        rule = r"^https?:\/\/118\.178\.214\.118\/yyting\/advertclient\/ClientAdvertList\.action reject-img"
        self.assertEqual(remove_reviewed_rewrite_overlap_rules([rule]), ([rule], 0))

    def test_preserves_163_case_insensitive_variant_because_it_expands_match_scope(self):
        broad = r"request if ${url} ~= /^https?:\\/\\/appconf\\.mail\\.163\\.com\\/mailmaster\\/api\\/http\\/urlConfig\\.do$/ then reject(404)"
        case_insensitive = r"request if ${url} ~= /^https?:\\/\\/appconf\\.mail\\.163\\.com\\/mailmaster\\/api\\/http\\/urlConfig\\.do$/i then reject_dict(200)"
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + broad + "\n" + case_insensitive)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertIn(broad, rewrite)
        self.assertIn(case_insensitive, rewrite)

    def test_modern_request_guard_removes_legacy_terminal_shadow(self):
        from apply_local_overrides import remove_shadowed_terminal_block_rules
        guard = r"request if ${url} ~= /^https?:\/\/support\.you\.163\.com\/xhr\/boot\/getBootMedia/ then reject(404)"
        shadow = r"^https?:\/\/support\.you\.163\.com\/xhr\/boot\/getBootMedia reject-200"
        cleaned, removed = remove_shadowed_terminal_block_rules([guard, shadow])
        self.assertEqual((cleaned, removed), ([guard], 1))
        self.assertEqual(remove_shadowed_terminal_block_rules(cleaned), (cleaned, 0))

    def test_preserves_terminal_variant_if_it_precedes_its_guard(self):
        from apply_local_overrides import SHADOWED_TERMINAL_BLOCK_RULE_PAIRS
        guard, shadow = SHADOWED_TERMINAL_BLOCK_RULE_PAIRS[0]
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + shadow + "\n" + guard)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertIn(guard, rewrite)
        self.assertIn(shadow, rewrite)


    def test_removes_only_the_duplicate_path_in_exact_pdd_homepage_delete_rule(self):
        from apply_local_overrides import (
            PDD_HOMEPAGE_DELETE_DUPLICATE_RULE, PDD_HOMEPAGE_DELETE_DEDUPED_RULE,
            remove_duplicate_pdd_homepage_delete_path,
        )
        result, removed = remove_duplicate_pdd_homepage_delete_path([PDD_HOMEPAGE_DELETE_DUPLICATE_RULE])
        self.assertEqual(removed, 1)
        self.assertEqual(result, [PDD_HOMEPAGE_DELETE_DEDUPED_RULE])
        self.assertEqual(result[0].count("result.dy_module.irregular_banner_dy"), 1)
        self.assertIn("result.icon_set", result[0])
        self.assertIn("result.search_bar_hot_query", result[0])
        self.assertEqual(remove_duplicate_pdd_homepage_delete_path(result)[1], 0)

    def test_preserves_pdd_homepage_rule_when_exact_source_text_changes(self):
        from apply_local_overrides import (
            PDD_HOMEPAGE_DELETE_DUPLICATE_RULE, remove_duplicate_pdd_homepage_delete_path,
        )
        for fixture in (
            [PDD_HOMEPAGE_DELETE_DUPLICATE_RULE.replace("result.icon_set", "result.icon_set_v2")],
            [PDD_HOMEPAGE_DELETE_DUPLICATE_RULE, PDD_HOMEPAGE_DELETE_DUPLICATE_RULE],
        ):
            result, removed = remove_duplicate_pdd_homepage_delete_path(fixture)
            self.assertEqual(removed, 0)
            self.assertEqual(result, list(fixture))

    def test_removes_dache_core_icon_from_later_filter_only_after_explicit_delete(self):
        from apply_local_overrides import (
            DACHE_CORE_ICON_DELETE_GUARD, DACHE_CORE_ICON_FILTER_RULE,
            remove_redundant_dache_core_icon_filter,
        )
        expected_guard = r'response if ${url} ~= /^https:\/\/api\.udache\.com\/gulfstream\/porsche\/v\d\/dache_homepage_layout\?/i then response.json.delete("data.instances.dache_main_core_icon")'
        expected_filter = r'response if ${url} ~= /^https:\/\/api\.udache\.com\/gulfstream\/porsche\/v\d\/dache_homepage_layout\?/i then response.json.jq(".data |= (.instances |= (to_entries | map(select(.key | test(\"feed_back_|dache_main_member|order_container_|dache_main_core_icon|dache_main_card_\"))) | from_entries))")'
        self.assertEqual(DACHE_CORE_ICON_DELETE_GUARD, expected_guard)
        self.assertEqual(DACHE_CORE_ICON_FILTER_RULE, expected_filter)
        result, removed = remove_redundant_dache_core_icon_filter([expected_guard, expected_filter])
        self.assertEqual(removed, 1)
        self.assertIn("order_container_|dache_main_card_", result[1])
        self.assertNotIn("dache_main_core_icon", result[1])
        self.assertEqual(remove_redundant_dache_core_icon_filter(result)[1], 0)

    def test_preserves_dache_filter_when_delete_guard_is_missing_or_later(self):
        from apply_local_overrides import DACHE_CORE_ICON_DELETE_GUARD, DACHE_CORE_ICON_FILTER_RULE, remove_redundant_dache_core_icon_filter
        for fixture in ([DACHE_CORE_ICON_FILTER_RULE], [DACHE_CORE_ICON_FILTER_RULE, DACHE_CORE_ICON_DELETE_GUARD]):
            result, removed = remove_redundant_dache_core_icon_filter(fixture)
            self.assertEqual(removed, 0)
            self.assertEqual(result, list(fixture))

    def test_merges_didi_fast_homepage_json_deletes_without_losing_paths(self):
        from apply_local_overrides import (
            DIDI_FAST_HOME_DELETE_FIRST, DIDI_FAST_HOME_DELETE_SECOND,
            merge_didi_fast_homepage_json_deletes,
        )
        result, count = merge_didi_fast_homepage_json_deletes([
            DIDI_FAST_HOME_DELETE_FIRST,
            'response if ${url} ~= /^https:\\/\\/other\\.example\\/x/i then response.json.delete("data.other")',
            DIDI_FAST_HOME_DELETE_SECOND,
        ])
        self.assertEqual(count, 1)
        self.assertEqual(len(result), 2)
        self.assertIn("data.disorder_cards.communicate_card", result[0])
        self.assertIn("data.disorder_cards.guess_card", result[0])
        self.assertIn("data.disorder_cards.scene_list_card", result[0])
        self.assertEqual(merge_didi_fast_homepage_json_deletes(result)[1], 0)

    def test_preserves_didi_rules_when_order_or_same_matcher_intervening_rule_changes(self):
        from apply_local_overrides import (
            DIDI_FAST_HOME_DELETE_FIRST, DIDI_FAST_HOME_DELETE_SECOND,
            DIDI_FAST_HOME_MATCHER_PREFIX, merge_didi_fast_homepage_json_deletes,
        )
        reversed_rules = [DIDI_FAST_HOME_DELETE_SECOND, DIDI_FAST_HOME_DELETE_FIRST]
        self.assertEqual(merge_didi_fast_homepage_json_deletes(reversed_rules), (reversed_rules, 0))
        intervening = [DIDI_FAST_HOME_DELETE_FIRST, DIDI_FAST_HOME_MATCHER_PREFIX + 'response.json.delete("data.extra")', DIDI_FAST_HOME_DELETE_SECOND]
        self.assertEqual(merge_didi_fast_homepage_json_deletes(intervening), (intervening, 0))
        missing_guard = [DIDI_FAST_HOME_DELETE_SECOND]
        self.assertEqual(merge_didi_fast_homepage_json_deletes(missing_guard), (missing_guard, 0))

    def test_removes_only_lkcoffee_member_exchange_forced_success_rewrites(self):
        legacy = r'^https?:\\/\\/m\\.lkcoffee\\.com\\/ecapi\\/resource\\/m\\/member\\/exchange\\/page response-body-replace-regex \\{.+\\} {"status":"SUCCESS"}'
        modern = r'response if ${url} ~= /^https?:\\/\\/m\\.lkcoffee\\.com\\/ecapi\\/resource\\/m\\/member\\/exchange\\/page/ then response.body.replace(/\\{.+\\}/, \'{"status":"SUCCESS"}\')'
        keep = r'^https?:\\/\\/capi\\.lkcoffee\\.com\\/resource\\/m\\/sys\\/app\\/adposNew reject-dict'
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + legacy + "\n" + modern + "\n" + keep)
        result = apply(base)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertNotIn(legacy, rewrite)
        self.assertNotIn(modern, rewrite)
        self.assertIn(keep, rewrite)
        self.assertEqual(apply(result), result)

    def test_fails_closed_when_lkcoffee_member_exchange_rule_changes(self):
        changed = r'response if ${url} ~= /^https?:\\/\\/m\\.lkcoffee\\.com\\/ecapi\\/resource\\/m\\/member\\/exchange\\/page/ then response.body.replace(/message/, "hidden")'
        base = BASE.replace("[Rewrite]", "[Rewrite]\n" + changed)
        with self.assertRaisesRegex(ValueError, "member-exchange response rule changed"):
            apply(base)

    def test_converts_only_guiderank_special_sale_random_body_to_json_delete(self):
        target = r'^https?:\\/\\/zone\\.guiderank-app\\.com\\/guiderank-web\\/app\\/common\\/getInitData response-body-replace-regex SpecialSalePageMidTabConfig random_body'
        keep = r'^https?:\\/\\/zone\\.guiderank-app\\.com\\/guiderank-web\\/app\\/specialSale\\/pageRecommendedItems reject-dict'
        result = apply(BASE.replace("[Rewrite]", "[Rewrite]\n" + target + "\n" + keep))
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        expected = target.replace("response-body-replace-regex SpecialSalePageMidTabConfig random_body", "response-body-json-del data.SpecialSalePageMidTabConfig")
        self.assertIn(expected, rewrite)
        self.assertIn(keep, rewrite)
        self.assertNotIn("random_body", rewrite)
        self.assertEqual(apply(result), result)

    def test_fails_closed_when_guiderank_special_sale_rule_changes(self):
        changed = r'^https?:\\/\\/zone\\.guiderank-app\\.com\\/guiderank-web\\/app\\/common\\/getInitData response-body-replace-regex data random_body'
        with self.assertRaisesRegex(ValueError, "Guiderank SpecialSalePageMidTabConfig rule changed"):
            apply(BASE.replace("[Rewrite]", "[Rewrite]\n" + changed))

    def test_converts_duoduo_grocery_newdetails_suspension_to_native_json_delete(self):
        from apply_local_overrides import (
            DDQX_NEWDETAILS_NATIVE_RULE, replace_ddqx_newdetails_body_rewrites,
        )
        legacy = r'^https?:\/\/maicai\.api\.ddxq\.mobi\/homeApi\/newDetails response-body-replace-regex suspension random_body'
        modern = r'response if ${url} ~= /^https?:\/\/maicai\.api\.ddxq\.mobi\/homeApi\/newDetails/ then response.body.replace(/suspension/, "fmz200")'
        keep = r'^https?:\/\/maicai\.api\.ddxq\.mobi\/homeApi\/getHomeAdPop reject-dict'
        result, converted = replace_ddqx_newdetails_body_rewrites(["[Rewrite]", legacy, modern, keep])
        self.assertEqual(converted, 2)
        self.assertNotIn(legacy, result)
        self.assertNotIn(modern, result)
        self.assertIn(DDQX_NEWDETAILS_NATIVE_RULE, result)
        self.assertIn(keep, result)

    def test_preserves_unknown_duoduo_grocery_newdetails_rule_without_partial_conversion(self):
        from apply_local_overrides import (
            DDQX_NEWDETAILS_MATCHER, DDQX_NEWDETAILS_LEGACY_ACTION,
            DDQX_NEWDETAILS_MODERN_ACTION, DDQX_NEWDETAILS_NATIVE_RULE,
        )
        legacy = DDQX_NEWDETAILS_MATCHER + " " + DDQX_NEWDETAILS_LEGACY_ACTION
        modern = DDQX_NEWDETAILS_MATCHER + " " + DDQX_NEWDETAILS_MODERN_ACTION
        changed = r'response if ${url} ~= /^https?:\/\/maicai\.api\.ddxq\.mobi\/homeApi\/newDetails/ then response.body.replace(/data/, "hidden")'
        fixture = BASE.replace("[Rewrite]", "[Rewrite]\n" + legacy + "\n" + modern + "\n" + changed)
        result = apply(fixture)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertIn(changed, rewrite)
        self.assertIn(legacy, rewrite)
        self.assertIn(modern, rewrite)
        self.assertNotIn(DDQX_NEWDETAILS_NATIVE_RULE, rewrite)

    def test_replaces_guiderank_homepage_script_with_native_batch_json_delete(self):
        from apply_local_overrides import GUIDERANK_HOMEPAGE_SCRIPT_TRIGGER, GUIDERANK_HOMEPAGE_NATIVE_RULE
        fixture = BASE.replace("[Script]", "[Script]\n" + GUIDERANK_HOMEPAGE_SCRIPT_TRIGGER)
        result = apply(fixture)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertIn(GUIDERANK_HOMEPAGE_NATIVE_RULE, rewrite)
        self.assertNotIn("guiderank.js", script)
        self.assertNotIn("getHomePageV", script)
        for path in ("data.countdownBanner", "data.newEvaluations", "data.freeToPayBannerPhotoUrl", "data.groupBuyingList", "data.multiCountdownBanner", "data.banners", "data.multiPlatformBanner", "data.specialSaleBannerPhotoUrl", "data.guide90Evaluation", "data.insurancePromotions"):
            self.assertIn(path, GUIDERANK_HOMEPAGE_NATIVE_RULE)
        self.assertEqual(apply(result), result)

    def test_fails_closed_when_guiderank_homepage_script_trigger_changes(self):
        from apply_local_overrides import GUIDERANK_HOMEPAGE_SCRIPT_TRIGGER
        changed = GUIDERANK_HOMEPAGE_SCRIPT_TRIGGER.replace("requires-body=true", "requires-body=false")
        fixture = BASE.replace("[Script]", "[Script]\n" + changed)
        with self.assertRaisesRegex(ValueError, "Guiderank homepage script trigger changed"):
            apply(fixture)

    def test_preserves_other_guiderank_script_triggers(self):
        from apply_local_overrides import GUIDERANK_HOMEPAGE_SCRIPT_TRIGGER
        other = r"http-response ^https?:\/\/zone\.guiderank-app\.com\/guiderank-web\/app\/home\/other script-path=https://example.invalid/other.js,tag=OTHER,requires-body=true"
        fixture = BASE.replace("[Script]", "[Script]\n" + GUIDERANK_HOMEPAGE_SCRIPT_TRIGGER + "\n" + other)
        result = apply(fixture)
        self.assertIn(other, result)
        self.assertNotIn("guiderank.js", result)

    def test_restores_bankcomm_mitm_hosts_without_relying_on_retired_feed(self):
        result = apply(BASE.replace("creditcard.bankcomm.com, ", ""))
        mitm = result.split("[MITM]", 1)[1]
        for host in ("creditcard.bankcomm.cn", "creditcard.bankcomm.com",
                     "creditcardapp.bankcomm.cn", "creditcardapp.bankcomm.com"):
            self.assertIn(host, mitm)

    def test_restores_exact_manhuaren_splash_mitm_hosts_without_wildcard(self):
        result = apply(BASE)
        mitm = result.split("[MITM]", 1)[1]
        for host in REQUIRED_MANHUAREN_SPLASH_MITM_HOSTS:
            self.assertIn(host, mitm)
        self.assertNotIn("*mangaapi.manhuaren.*", mitm)
        self.assertEqual(apply(result), result)

    def test_checked_in_plugin_keeps_manhuaren_splash_rule_and_mitm_coverage(self):
        from pathlib import Path
        plugin = (Path(__file__).resolve().parents[1] / "allAdRewrite.plugin").read_text(encoding="utf-8")
        rewrite = plugin.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        mitm = plugin.split("[MITM]", 1)[1]
        self.assertIn("mangaapi", rewrite)
        for host in REQUIRED_MANHUAREN_SPLASH_MITM_HOSTS:
            self.assertIn(host, mitm)


    def test_replaces_gaoding_resource_scripts_with_exact_native_json_deletes(self):
        from apply_local_overrides import (
            GAODING_TEMPLATE_SCRIPT_TRIGGER, GAODING_MINE_SCRIPT_TRIGGER,
            GAODING_NATIVE_RULES,
        )
        unrelated = r"http-response ^https?:\\/\\/www\\.gaoding\\.com\\/api\\/v1\\/account script-path=https://example.invalid/account.js,tag=ACCOUNT"
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + GAODING_TEMPLATE_SCRIPT_TRIGGER + "\n"
            + GAODING_MINE_SCRIPT_TRIGGER + "\n" + unrelated,
        )
        result = apply(fixture)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        for rule in GAODING_NATIVE_RULES:
            self.assertIn(rule, rewrite)
        self.assertNotIn("gaoding.js", script)
        self.assertIn(unrelated, script)
        self.assertIn("pits[0].delivery_materials", GAODING_NATIVE_RULES[0])
        self.assertIn("pits[2].delivery_materials", GAODING_NATIVE_RULES[1])
        self.assertEqual(apply(result), result)

    def test_fails_closed_when_gaoding_resource_script_trigger_changes(self):
        from apply_local_overrides import GAODING_TEMPLATE_SCRIPT_TRIGGER
        changed = GAODING_TEMPLATE_SCRIPT_TRIGGER.replace("requires-body=true", "requires-body=false")
        fixture = BASE.replace("[Script]", "[Script]\n" + changed)
        with self.assertRaisesRegex(ValueError, "Gaoding resource script trigger changed"):
            apply(fixture)

    def test_fails_closed_on_duplicate_gaoding_resource_script_trigger(self):
        from apply_local_overrides import GAODING_TEMPLATE_SCRIPT_TRIGGER
        fixture = BASE.replace("[Script]", "[Script]\n" + GAODING_TEMPLATE_SCRIPT_TRIGGER
                               + "\n" + GAODING_TEMPLATE_SCRIPT_TRIGGER)
        with self.assertRaisesRegex(ValueError, "duplicate Gaoding resource script triggers"):
            apply(fixture)


    def test_consolidates_pdd_homepage_scripts_and_preserves_unrelated_scripts(self):
        from apply_local_overrides import (
            PDD_RSTORE_HOMEPAGE_TRIGGER, PDD_LOCAL_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_TRIGGER, PDD_HOMEPAGE_NATIVE_JQ_RULE,
        )
        unrelated = 'response if ${url} ~= /api.example.com/ then script("https://example.invalid/keep.js")'
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + PDD_RSTORE_HOMEPAGE_TRIGGER + "\n"
            + PDD_ISHOWSHU_HOMEPAGE_TRIGGER + "\n" + unrelated,
        )
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertNotIn(PDD_LOCAL_HOMEPAGE_TRIGGER, script)
        self.assertNotIn(PDD_RSTORE_HOMEPAGE_TRIGGER, script)
        self.assertNotIn(PDD_ISHOWSHU_HOMEPAGE_TRIGGER, script)
        self.assertIn(unrelated, script)
        self.assertIn(PDD_HOMEPAGE_NATIVE_JQ_RULE, rewrite)
        self.assertEqual(apply(result), result)

    def test_consolidates_current_romeo_ishowshu_response_script_trigger(self):
        from apply_local_overrides import (
            PDD_RSTORE_HOMEPAGE_TRIGGER, PDD_LOCAL_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_TRIGGER, consolidate_pdd_homepage_script,
        )
        fixture = [
            "[Script]", PDD_RSTORE_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_TRIGGER, "[MITM]",
        ]
        result, removed = consolidate_pdd_homepage_script(fixture)
        self.assertEqual(removed, 2)
        self.assertEqual(result.count(PDD_LOCAL_HOMEPAGE_TRIGGER), 1)
        self.assertNotIn(PDD_ISHOWSHU_HOMEPAGE_TRIGGER, result)

    def test_consolidates_commit_pinned_romeo_ishowshu_pdd_trigger(self):
        from apply_local_overrides import (
            PDD_RSTORE_HOMEPAGE_TRIGGER, PDD_LOCAL_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_TRIGGER, consolidate_pdd_homepage_script,
        )
        pinned = PDD_ISHOWSHU_HOMEPAGE_TRIGGER.replace(
            "https://github.com/ifflagged/Romeo/raw/main/",
            "https://raw.githubusercontent.com/ifflagged/Romeo/" + "d" * 40 + "/",
        )
        fixture = ["[Script]", PDD_RSTORE_HOMEPAGE_TRIGGER, pinned, "[MITM]"]
        result, removed = consolidate_pdd_homepage_script(fixture)
        self.assertEqual(removed, 2)
        self.assertEqual(result.count(PDD_LOCAL_HOMEPAGE_TRIGGER), 1)
        self.assertNotIn(pinned, result)
        self.assertEqual(consolidate_pdd_homepage_script(result)[1], 0)

    def test_accepts_exact_legacy_ishowshu_pdd_trigger(self):
        from apply_local_overrides import (
            PDD_RSTORE_HOMEPAGE_TRIGGER, PDD_LOCAL_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_LEGACY_TRIGGER, consolidate_pdd_homepage_script,
        )
        fixture = [
            "[Script]", PDD_RSTORE_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_LEGACY_TRIGGER, "[MITM]",
        ]
        result, removed = consolidate_pdd_homepage_script(fixture)
        self.assertEqual(removed, 2)
        self.assertEqual(result.count(PDD_LOCAL_HOMEPAGE_TRIGGER), 1)

    def test_native_pdd_homepage_response_rewrite_is_not_a_script_trigger(self):
        from apply_local_overrides import consolidate_pdd_homepage_script
        native = 'response if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com\\/api\\/alexa\\/homepage\\?/i then response.json.delete("result.icon_set")'
        fixture = ["[Script]", native, "[MITM]"]
        result, removed = consolidate_pdd_homepage_script(fixture)
        self.assertEqual(removed, 0)
        self.assertEqual(result, fixture)

    def test_normalizes_repository_relative_pdd_script_path(self):
        from apply_local_overrides import (
            PDD_LOCAL_HOMEPAGE_RELATIVE_TRIGGER, PDD_LOCAL_HOMEPAGE_TRIGGER,
            consolidate_pdd_homepage_script,
        )
        fixture = ["[Script]", PDD_LOCAL_HOMEPAGE_RELATIVE_TRIGGER, "[MITM]"]
        result, removed = consolidate_pdd_homepage_script(fixture)
        self.assertEqual(removed, 0)
        self.assertEqual(result, ["[Script]", PDD_LOCAL_HOMEPAGE_TRIGGER, "[MITM]"])

    def test_pdd_homepage_consolidation_fails_closed_on_trigger_drift(self):
        from apply_local_overrides import PDD_ISHOWSHU_HOMEPAGE_TRIGGER
        changed = PDD_ISHOWSHU_HOMEPAGE_TRIGGER.replace("requires_body=true", "requires_body=false")
        fixture = BASE.replace("[Script]", "[Script]\n" + changed)
        with self.assertRaisesRegex(ValueError, "Pinduoduo homepage script trigger changed"):
            apply(fixture)

    def test_pdd_homepage_consolidation_requires_canonical_trigger(self):
        from apply_local_overrides import PDD_ISHOWSHU_HOMEPAGE_TRIGGER
        fixture = BASE.replace("[Script]", "[Script]\n" + PDD_ISHOWSHU_HOMEPAGE_TRIGGER)
        with self.assertRaisesRegex(ValueError, "Pinduoduo canonical homepage script inventory changed"):
            apply(fixture)

    def test_pdd_homepage_consolidation_rejects_duplicate_triggers(self):
        from apply_local_overrides import PDD_RSTORE_HOMEPAGE_TRIGGER, PDD_ISHOWSHU_HOMEPAGE_TRIGGER
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + PDD_RSTORE_HOMEPAGE_TRIGGER + "\n"
            + PDD_RSTORE_HOMEPAGE_TRIGGER + "\n" + PDD_ISHOWSHU_HOMEPAGE_TRIGGER,
        )
        with self.assertRaisesRegex(ValueError, "duplicate Pinduoduo homepage script trigger"):
            apply(fixture)

    def test_consolidates_only_duplicate_pdd_splash_404_and_preserves_distinct_actions(self):
        from apply_local_overrides import (
            PDD_SPLASH_OLD_CANONICAL_RULE, PDD_SPLASH_CANONICAL_RULE,
            PDD_SPLASH_DUPLICATE_404_RULE, PDD_SPLASH_DISTINCT_ACTION_RULES,
            consolidate_pdd_splash_rules,
        )
        unrelated = "request if ${url} ~= /^https?:\\/\\/api\\.pinduoduo\\.com\\/api\\/other/ then reject(404)"
        fixture = [
            PDD_SPLASH_OLD_CANONICAL_RULE, PDD_SPLASH_DUPLICATE_404_RULE,
            *PDD_SPLASH_DISTINCT_ACTION_RULES, unrelated,
        ]
        result, removed = consolidate_pdd_splash_rules(fixture)
        self.assertEqual(removed, 1)
        self.assertEqual(result.count(PDD_SPLASH_CANONICAL_RULE), 1)
        for action_rule in PDD_SPLASH_DISTINCT_ACTION_RULES:
            self.assertIn(action_rule, result)
        self.assertIn(unrelated, result)
        self.assertEqual(consolidate_pdd_splash_rules(result)[1], 0)

    def test_pdd_splash_consolidation_preserves_unknown_or_incomplete_inventory(self):
        from apply_local_overrides import (
            PDD_SPLASH_OLD_CANONICAL_RULE, PDD_SPLASH_DUPLICATE_404_RULE,
            PDD_SPLASH_DISTINCT_ACTION_RULES, consolidate_pdd_splash_rules,
        )
        baseline = [PDD_SPLASH_OLD_CANONICAL_RULE, *PDD_SPLASH_DISTINCT_ACTION_RULES]
        unknown = [*baseline, "request /cappuccino/splash-new reject"]
        preserved, changed = consolidate_pdd_splash_rules(unknown)
        self.assertEqual(changed, 0)
        self.assertEqual(preserved, unknown)
        incomplete = [PDD_SPLASH_OLD_CANONICAL_RULE]
        preserved, changed = consolidate_pdd_splash_rules(incomplete)
        self.assertEqual(changed, 0)
        self.assertEqual(preserved, incomplete)
        with self.assertRaisesRegex(ValueError, "duplicate known matchers"):
            consolidate_pdd_splash_rules([*baseline, PDD_SPLASH_OLD_CANONICAL_RULE])
        with self.assertRaisesRegex(ValueError, "duplicate known matchers"):
            consolidate_pdd_splash_rules([*baseline, PDD_SPLASH_DUPLICATE_404_RULE, PDD_SPLASH_DUPLICATE_404_RULE])

    def test_removes_only_pdd_feed_asset_rules_shadowed_by_same_action(self):
        from apply_local_overrides import (
            PDD_FEED_ASSET_CANONICAL_RULES, PDD_FEED_ASSET_REDUNDANT_RULES,
            remove_redundant_pdd_feed_asset_rules,
        )
        unrelated = "request if ${url} ~= /^https?:\/\/images\.pinduoduo\.com\/product/ then reject(404)"
        fixture = [*PDD_FEED_ASSET_CANONICAL_RULES, *PDD_FEED_ASSET_REDUNDANT_RULES, unrelated]
        result, removed = remove_redundant_pdd_feed_asset_rules(fixture)
        self.assertEqual(removed, 4)
        for rule in PDD_FEED_ASSET_CANONICAL_RULES:
            self.assertIn(rule, result)
        self.assertIn(unrelated, result)
        self.assertEqual(remove_redundant_pdd_feed_asset_rules(result)[1], 0)

    def test_pdd_feed_cleanup_requires_covering_rules_and_rejects_duplicate_rows(self):
        from apply_local_overrides import (
            PDD_FEED_ASSET_REDUNDANT_RULES, remove_redundant_pdd_feed_asset_rules,
        )
        with self.assertRaisesRegex(ValueError, "covering rule missing"):
            remove_redundant_pdd_feed_asset_rules([PDD_FEED_ASSET_REDUNDANT_RULES[0]])
        with self.assertRaisesRegex(ValueError, "duplicate Pinduoduo feed asset rule"):
            remove_redundant_pdd_feed_asset_rules([PDD_FEED_ASSET_REDUNDANT_RULES[0]] * 2)

    def test_removes_pdd_oak_script_only_when_native_cleaner_exists(self):
        from apply_local_overrides import (
            PDD_OAK_REDUNDANT_SCRIPT_TRIGGER, PDD_OAK_NATIVE_RESPONSE_RULE,
            remove_redundant_pdd_oak_script_trigger,
        )
        fixture = ["[Rewrite]", PDD_OAK_NATIVE_RESPONSE_RULE, "[Script]",
                   PDD_OAK_REDUNDANT_SCRIPT_TRIGGER, "[MITM]"]
        result, removed = remove_redundant_pdd_oak_script_trigger(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(PDD_OAK_REDUNDANT_SCRIPT_TRIGGER, result)
        self.assertIn(PDD_OAK_NATIVE_RESPONSE_RULE, result)
        self.assertEqual(remove_redundant_pdd_oak_script_trigger(result)[1], 0)

    def test_pdd_oak_script_is_preserved_if_native_cleaner_is_missing(self):
        from apply_local_overrides import (
            PDD_OAK_REDUNDANT_SCRIPT_TRIGGER, remove_redundant_pdd_oak_script_trigger,
        )
        with self.assertRaisesRegex(ValueError, "native response cleaner missing"):
            remove_redundant_pdd_oak_script_trigger(["[Script]", PDD_OAK_REDUNDANT_SCRIPT_TRIGGER])

    def test_removes_only_taobao_homepage_feed_rules_covered_by_same_action(self):
        from apply_local_overrides import (
            TAOBAO_FLIGGY_HTTP_COVER, TAOBAO_FLIGGY_HTTPS_COVER,
            TAOBAO_FLIGGY_HTTPS_REDUNDANT, TAOBAO_CAINIAO_FLYAD_COVER,
            TAOBAO_CAINIAO_FLYAD_REDUNDANT, TAOBAO_HOME_HTTP_COVER,
            TAOBAO_HOME_HTTPS_COVER, TAOBAO_HOME_HTTPS_SUBSET,
            TAOBAO_HOME_SPLASH_SUBSET, remove_redundant_taobao_rewrite_rules,
        )
        unrelated = r"^https?:\/\/guide-acs\.m\.taobao\.com\/gw\/mtop\.taobao\.wireless\.home\.config reject-dict"
        fixture = [
            "[Rewrite]", TAOBAO_FLIGGY_HTTP_COVER, TAOBAO_FLIGGY_HTTPS_COVER,
            TAOBAO_FLIGGY_HTTPS_REDUNDANT, TAOBAO_CAINIAO_FLYAD_COVER,
            TAOBAO_CAINIAO_FLYAD_REDUNDANT, TAOBAO_HOME_HTTP_COVER,
            TAOBAO_HOME_HTTPS_COVER, TAOBAO_HOME_HTTPS_SUBSET,
            TAOBAO_HOME_SPLASH_SUBSET, unrelated, "[Script]",
        ]
        result, removed = remove_redundant_taobao_rewrite_rules(fixture)
        self.assertEqual(removed, 4)
        for rule in (TAOBAO_FLIGGY_HTTP_COVER, TAOBAO_FLIGGY_HTTPS_COVER,
                     TAOBAO_CAINIAO_FLYAD_COVER, TAOBAO_HOME_HTTP_COVER,
                     TAOBAO_HOME_HTTPS_COVER, unrelated):
            self.assertIn(rule, result)
        for rule in (TAOBAO_FLIGGY_HTTPS_REDUNDANT, TAOBAO_CAINIAO_FLYAD_REDUNDANT,
                     TAOBAO_HOME_HTTPS_SUBSET, TAOBAO_HOME_SPLASH_SUBSET):
            self.assertNotIn(rule, result)
        self.assertEqual(remove_redundant_taobao_rewrite_rules(result)[1], 0)

    def test_taobao_rewrite_cleanup_fails_closed_on_drift_or_missing_cover(self):
        from apply_local_overrides import (
            TAOBAO_FLIGGY_HTTPS_REDUNDANT, TAOBAO_CAINIAO_FLYAD_REDUNDANT,
            TAOBAO_HOME_HTTPS_SUBSET, remove_redundant_taobao_rewrite_rules,
        )
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_redundant_taobao_rewrite_rules([
                "[Rewrite]", TAOBAO_FLIGGY_HTTPS_REDUNDANT.replace("predict", "predict_v2")
            ])
        with self.assertRaisesRegex(ValueError, "covering rewrite missing"):
            remove_redundant_taobao_rewrite_rules(["[Rewrite]", TAOBAO_CAINIAO_FLYAD_REDUNDANT])
        with self.assertRaisesRegex(ValueError, "covering rewrite missing"):
            remove_redundant_taobao_rewrite_rules(["[Rewrite]", TAOBAO_HOME_HTTPS_SUBSET])

    def test_taobao_rewrite_cleanup_rejects_duplicate_known_rules(self):
        from apply_local_overrides import (
            TAOBAO_FLIGGY_HTTP_COVER, TAOBAO_FLIGGY_HTTPS_COVER,
            TAOBAO_FLIGGY_HTTPS_REDUNDANT, remove_redundant_taobao_rewrite_rules,
        )
        with self.assertRaisesRegex(ValueError, "duplicate Taobao homepage/feed rewrite"):
            remove_redundant_taobao_rewrite_rules([
                "[Rewrite]", TAOBAO_FLIGGY_HTTP_COVER, TAOBAO_FLIGGY_HTTPS_COVER,
                TAOBAO_FLIGGY_HTTPS_REDUNDANT, TAOBAO_FLIGGY_HTTPS_REDUNDANT,
            ])


    def test_optimizes_goofish_home_sections_with_one_filter_pass(self):
        from apply_local_overrides import (
            GOOFISH_HOME_SECTIONS_OLD_RULE,
            GOOFISH_HOME_SECTIONS_NATIVE_RULE,
            optimize_goofish_home_sections_filter,
        )
        fixture = ["[Rewrite]", GOOFISH_HOME_SECTIONS_OLD_RULE, "[Script]"]
        result, changed = optimize_goofish_home_sections_filter(fixture)
        self.assertEqual(changed, 1)
        rule = result[1]
        self.assertEqual(rule.count(".data.sections |= map(select("), 1)
        self.assertIn("homeMultiBanner", rule)
        self.assertIn("mamaAD", rule)
        self.assertIn("idlefish_home_new_commodity_card", rule)
        self.assertIn("fish_home_tags_item_card", rule)
        self.assertEqual(optimize_goofish_home_sections_filter(result)[1], 0)
        self.assertIn(GOOFISH_HOME_SECTIONS_NATIVE_RULE, result)

    def test_goofish_home_sections_override_fails_closed_on_drift_or_duplicates(self):
        from apply_local_overrides import (
            GOOFISH_HOME_SECTIONS_OLD_RULE,
            optimize_goofish_home_sections_filter,
        )
        changed = GOOFISH_HOME_SECTIONS_OLD_RULE.replace("mamaAD", "unreviewed")
        with self.assertRaisesRegex(ValueError, "rule changed"):
            optimize_goofish_home_sections_filter(["[Rewrite]", changed])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            optimize_goofish_home_sections_filter(["[Rewrite]", GOOFISH_HOME_SECTIONS_OLD_RULE, GOOFISH_HOME_SECTIONS_OLD_RULE])

    def test_consolidates_goofish_scripts_to_one_local_trigger_per_endpoint(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS, GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
            consolidate_goofish_script_triggers,
        )
        unrelated = 'response if ${url} ~= /example.com/ then script("https://example.invalid/keep.js")'
        fixture = ["[Script]", *GOOFISH_REDUNDANT_SCRIPT_TRIGGERS, unrelated, "[MITM]"]
        result, removed = consolidate_goofish_script_triggers(fixture)
        self.assertEqual(removed, len(GOOFISH_REDUNDANT_SCRIPT_TRIGGERS))
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        for trigger in GOOFISH_CANONICAL_SCRIPT_TRIGGERS:
            self.assertEqual(script.count(trigger), 1)
        for trigger in GOOFISH_REDUNDANT_SCRIPT_TRIGGERS:
            self.assertNotIn(trigger, script)
        self.assertIn(unrelated, script)
        self.assertEqual(consolidate_goofish_script_triggers(result)[1], 0)

    def test_rebuilds_full_goofish_inventory_when_only_new_splash_trigger_is_preinserted(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS, GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
            consolidate_goofish_script_triggers,
        )
        fixture = [
            "[Script]",
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS[-1],
            *GOOFISH_REDUNDANT_SCRIPT_TRIGGERS[:6],
            "[MITM]",
        ]
        result, removed = consolidate_goofish_script_triggers(fixture)
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        self.assertEqual(list(script), list(GOOFISH_CANONICAL_SCRIPT_TRIGGERS))
        self.assertEqual(removed, 6)
        self.assertEqual(consolidate_goofish_script_triggers(result)[1], 0)

    def test_consolidates_mixed_goofish_canonical_and_current_upstream_subset(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS, GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
            consolidate_goofish_script_triggers,
        )
        upstream_subset = GOOFISH_REDUNDANT_SCRIPT_TRIGGERS[:10]
        fixture = ["[Script]", *GOOFISH_CANONICAL_SCRIPT_TRIGGERS,
                   *upstream_subset, "[MITM]"]
        result, removed = consolidate_goofish_script_triggers(fixture)
        self.assertEqual(removed, len(upstream_subset))
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        for trigger in GOOFISH_CANONICAL_SCRIPT_TRIGGERS:
            self.assertEqual(script.count(trigger), 1)
        for trigger in upstream_subset:
            self.assertNotIn(trigger, script)
        self.assertEqual(consolidate_goofish_script_triggers(result)[1], 0)

    def test_rebuilds_goofish_canonical_set_from_known_partial_upstream_inventory(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS, GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
            consolidate_goofish_script_triggers,
        )
        upstream_subset = GOOFISH_REDUNDANT_SCRIPT_TRIGGERS[:10]
        result, removed = consolidate_goofish_script_triggers(
            ["[Script]", *upstream_subset, "[MITM]"]
        )
        self.assertEqual(removed, len(upstream_subset))
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        self.assertEqual(list(script), list(GOOFISH_CANONICAL_SCRIPT_TRIGGERS))

    def test_removes_current_romeo_hosted_goofish_duplicate_trigger(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS,
            GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
            consolidate_goofish_script_triggers,
        )
        romeo_trigger = next(
            item for item in GOOFISH_REDUNDANT_SCRIPT_TRIGGERS
            if "ifflagged/Romeo/raw/main/Modules/JavaScript/ishowshu/goofish/" in item
        )
        fixture = ["[Script]", *GOOFISH_CANONICAL_SCRIPT_TRIGGERS, romeo_trigger, "[MITM]"]
        result, removed = consolidate_goofish_script_triggers(fixture)
        self.assertEqual(removed, 1)
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        self.assertEqual(list(script), list(GOOFISH_CANONICAL_SCRIPT_TRIGGERS))
        self.assertEqual(consolidate_goofish_script_triggers(result)[1], 0)

    def test_removes_commit_pinned_romeo_goofish_script_duplicate(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS,
            GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
            consolidate_goofish_script_triggers,
        )
        source = next(
            item for item in GOOFISH_REDUNDANT_SCRIPT_TRIGGERS
            if "ifflagged/Romeo/raw/main/Modules/JavaScript/ishowshu/goofish/" in item
        )
        pinned = source.replace(
            "https://github.com/ifflagged/Romeo/raw/main/",
            "https://raw.githubusercontent.com/ifflagged/Romeo/" + "b" * 40 + "/",
        )
        fixture = ["[Script]", *GOOFISH_CANONICAL_SCRIPT_TRIGGERS, pinned, "[MITM]"]
        result, removed = consolidate_goofish_script_triggers(fixture)
        self.assertEqual(removed, 1)
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        self.assertEqual(list(script), list(GOOFISH_CANONICAL_SCRIPT_TRIGGERS))
        self.assertEqual(consolidate_goofish_script_triggers(result)[1], 0)

    def test_normalizes_repository_relative_goofish_script_paths(self):
        from apply_local_overrides import (
            GOOFISH_CANONICAL_SCRIPT_TRIGGERS, consolidate_goofish_script_triggers,
        )
        relative = [
            trigger.replace(
                "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/xianyu/goofish.js",
                "scripts/xianyu/goofish.js",
            )
            for trigger in GOOFISH_CANONICAL_SCRIPT_TRIGGERS
        ]
        fixture = ["[Script]", *relative, "[MITM]"]
        result, removed = consolidate_goofish_script_triggers(fixture)
        self.assertEqual(removed, 0)
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        for trigger in GOOFISH_CANONICAL_SCRIPT_TRIGGERS:
            self.assertIn(trigger, script)
        self.assertFalse(any("script-path=scripts/xianyu/goofish.js" in line for line in script))

    def test_goofish_script_consolidation_fails_closed_on_drift_missing_or_duplicate_triggers(self):
        from apply_local_overrides import (
            GOOFISH_REDUNDANT_SCRIPT_TRIGGERS, consolidate_goofish_script_triggers,
        )
        changed = GOOFISH_REDUNDANT_SCRIPT_TRIGGERS[0].replace("requires-body=true", "requires-body=false")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            consolidate_goofish_script_triggers(["[Script]", *GOOFISH_REDUNDANT_SCRIPT_TRIGGERS[1:], changed])
        from apply_local_overrides import GOOFISH_CANONICAL_SCRIPT_TRIGGERS
        with self.assertRaisesRegex(ValueError, "canonical trigger inventory incomplete"):
            consolidate_goofish_script_triggers(["[Script]", *GOOFISH_CANONICAL_SCRIPT_TRIGGERS[1:]])
        with self.assertRaisesRegex(ValueError, "duplicate redundant Goofish"):
            consolidate_goofish_script_triggers(["[Script]", *GOOFISH_REDUNDANT_SCRIPT_TRIGGERS,
                                                 GOOFISH_REDUNDANT_SCRIPT_TRIGGERS[0]])

    def test_removes_only_xianyu_legacy_json_and_strict_subset_rules(self):
        from apply_local_overrides import (
            XIAN_YU_REWRITE_PAIRS, XIAN_YU_REQUEST_SUBSET_PAIRS,
            remove_redundant_xianyu_rewrite_rules,
        )
        unrelated = r"^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idle\.trade\.order\.render\/ response-body-json-jq 'del(.data.unrelated)'"
        fixture = ["[Rewrite]"]
        for redundant, canonical in (*XIAN_YU_REWRITE_PAIRS, *XIAN_YU_REQUEST_SUBSET_PAIRS):
            fixture.extend([redundant, canonical])
        fixture.extend([unrelated, "[Script]"])
        result, removed = remove_redundant_xianyu_rewrite_rules(fixture)
        self.assertEqual(removed, len(XIAN_YU_REWRITE_PAIRS) + len(XIAN_YU_REQUEST_SUBSET_PAIRS))
        for redundant, canonical in (*XIAN_YU_REWRITE_PAIRS, *XIAN_YU_REQUEST_SUBSET_PAIRS):
            self.assertIn(canonical, result)
            self.assertNotIn(redundant, result)
        self.assertIn(unrelated, result)
        self.assertEqual(remove_redundant_xianyu_rewrite_rules(result)[1], 0)

    def test_xianyu_rewrite_cleanup_fails_closed_on_drift_missing_cover_or_duplicate(self):
        from apply_local_overrides import (
            XIAN_YU_REWRITE_PAIRS, XIAN_YU_REQUEST_SUBSET_PAIRS,
            remove_redundant_xianyu_rewrite_rules,
        )
        redundant, canonical = XIAN_YU_REWRITE_PAIRS[0]
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_redundant_xianyu_rewrite_rules(["[Rewrite]", redundant.replace("del(.data)", "del(.data.foo)")])
        with self.assertRaisesRegex(ValueError, "covering rewrite missing"):
            remove_redundant_xianyu_rewrite_rules(["[Rewrite]", redundant])
        redundant, canonical = XIAN_YU_REQUEST_SUBSET_PAIRS[0]
        with self.assertRaisesRegex(ValueError, "covering rewrite missing"):
            remove_redundant_xianyu_rewrite_rules(["[Rewrite]", redundant])
        with self.assertRaisesRegex(ValueError, "duplicate Xianyu rewrite"):
            remove_redundant_xianyu_rewrite_rules(["[Rewrite]", redundant, redundant, canonical])

    def test_removes_duplicate_taobao_splash_scripts_and_keeps_canonical_rstore_triggers(self):
        from apply_local_overrides import (
            TAOBAO_CANONICAL_SCRIPT_TRIGGERS, TAOBAO_REDUNDANT_SCRIPT_TRIGGERS,
        )
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + "\n".join(TAOBAO_CANONICAL_SCRIPT_TRIGGERS)
            + "\n" + "\n".join(TAOBAO_REDUNDANT_SCRIPT_TRIGGERS)
            + '\nresponse if ${url} ~= /api.example.com/ then script("https://example.invalid/keep.js")',
        )
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        from apply_local_overrides import TAOBAO_LOCAL_SCRIPT_URL
        local_triggers = tuple(
            trigger.replace(
                "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/taobao.js",
                TAOBAO_LOCAL_SCRIPT_URL,
            )
            for trigger in TAOBAO_CANONICAL_SCRIPT_TRIGGERS
        )
        for trigger in local_triggers:
            self.assertEqual(script.count(trigger), 1)
        for trigger in TAOBAO_CANONICAL_SCRIPT_TRIGGERS:
            self.assertNotIn(trigger, script)
        for trigger in TAOBAO_REDUNDANT_SCRIPT_TRIGGERS:
            self.assertNotIn(trigger, script)
        self.assertIn("https://example.invalid/keep.js", script)
        self.assertEqual(apply(result), result)

    def test_removes_romeo_pinned_kelee_taobao_script_as_reviewed_duplicate(self):
        from apply_local_overrides import TAOBAO_CANONICAL_SCRIPT_TRIGGERS, TAOBAO_REDUNDANT_SCRIPT_TRIGGERS
        commit = "a" * 40
        romeo_url = (
            "https://raw.githubusercontent.com/ifflagged/Romeo/" + commit
            + "/Modules/JavaScript/Kelee/Taobao_remove_ads/kelee.one_Taobao_remove_ads.js"
        )
        romeo_triggers = [
            trigger.replace(
                "https://raw.githubusercontent.com/zmjde/loon-plugins/main/JS/Taobao/Taobao_remove_ads.js",
                romeo_url,
            )
            for trigger in TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[4:6]
        ]
        other_redundant = (
            list(TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[:4])
            + list(TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[6:])
        )
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + "\n".join(TAOBAO_CANONICAL_SCRIPT_TRIGGERS)
            + "\n" + "\n".join(other_redundant + romeo_triggers),
        )
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        from apply_local_overrides import TAOBAO_LOCAL_SCRIPT_URL
        local_triggers = tuple(
            trigger.replace(
                "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/taobao.js",
                TAOBAO_LOCAL_SCRIPT_URL,
            )
            for trigger in TAOBAO_CANONICAL_SCRIPT_TRIGGERS
        )
        for trigger in local_triggers:
            self.assertEqual(script.count(trigger), 1)
        for trigger in TAOBAO_CANONICAL_SCRIPT_TRIGGERS:
            self.assertNotIn(trigger, script)
        for trigger in romeo_triggers:
            self.assertNotIn(trigger, script)
        self.assertEqual(apply(result), result)

    def test_fails_closed_on_unrecognized_romeo_taobao_asset_path(self):
        from apply_local_overrides import TAOBAO_REDUNDANT_SCRIPT_TRIGGERS
        changed = TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[4].replace(
            "https://raw.githubusercontent.com/zmjde/loon-plugins/main/JS/Taobao/Taobao_remove_ads.js",
            "https://raw.githubusercontent.com/ifflagged/Romeo/not-a-commit/Modules/JavaScript/Kelee/Taobao_remove_ads/kelee.one_Taobao_remove_ads.js",
        )
        fixture = BASE.replace("[Script]", "[Script]\n" + changed)
        with self.assertRaisesRegex(ValueError, "Taobao splash script trigger changed"):
            apply(fixture)

    def test_fails_closed_when_a_taobao_duplicate_trigger_drifts(self):
        from apply_local_overrides import TAOBAO_REDUNDANT_SCRIPT_TRIGGERS
        changed = TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[0].replace("requires_body=true", "requires_body=false")
        fixture = BASE.replace("[Script]", "[Script]\n" + changed)
        with self.assertRaisesRegex(ValueError, "Taobao splash script trigger changed"):
            apply(fixture)

    def test_preserves_incomplete_taobao_trigger_inventory_after_source_retirement(self):
        from apply_local_overrides import (TAOBAO_CANONICAL_SCRIPT_TRIGGERS,
                                           TAOBAO_REDUNDANT_SCRIPT_TRIGGERS,
                                           remove_redundant_taobao_scripts)
        fixture = BASE.replace("[Script]", "[Script]\n" + "\n".join(TAOBAO_CANONICAL_SCRIPT_TRIGGERS) + "\n" + TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[0])
        self.assertEqual(remove_redundant_taobao_scripts(fixture.splitlines()), (fixture.splitlines(), 0))

    def test_fails_closed_on_duplicate_taobao_script_trigger(self):
        from apply_local_overrides import TAOBAO_REDUNDANT_SCRIPT_TRIGGERS
        duplicate = TAOBAO_REDUNDANT_SCRIPT_TRIGGERS[0]
        fixture = BASE.replace("[Script]", "[Script]\n" + duplicate + "\n" + duplicate)
        with self.assertRaisesRegex(ValueError, "duplicate redundant Taobao script trigger"):
            apply(fixture)



    def test_removes_only_duplicate_didi_usercenter_fmz_script(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_CANONICAL_TRIGGER, DIDI_USERCENTER_REDUNDANT_TRIGGER,
        )
        unrelated = 'response if ${url} ~= /common.diditaxi.com.cn/common/v5/ then script("https://example.invalid/miniapp.js")'
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + DIDI_USERCENTER_CANONICAL_TRIGGER
            + "\n" + DIDI_USERCENTER_REDUNDANT_TRIGGER
            + "\n" + unrelated,
        )
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertEqual(script.count(DIDI_USERCENTER_CANONICAL_TRIGGER), 1)
        self.assertNotIn(DIDI_USERCENTER_REDUNDANT_TRIGGER, script)
        self.assertIn(unrelated, script)
        self.assertEqual(apply(result), result)

    def test_removes_fmz_duplicate_when_local_didi_runtime_is_canonical(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_CANONICAL_TRIGGER_LOCAL,
            DIDI_USERCENTER_REDUNDANT_TRIGGER,
        )
        fixture = BASE.replace(
            "[Script]",
            "[Script]" + chr(10) + DIDI_USERCENTER_CANONICAL_TRIGGER_LOCAL
            + chr(10) + DIDI_USERCENTER_REDUNDANT_TRIGGER,
        )
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertEqual(script.count(DIDI_USERCENTER_CANONICAL_TRIGGER_LOCAL), 1)
        self.assertNotIn(DIDI_USERCENTER_REDUNDANT_TRIGGER, script)
        self.assertEqual(apply(result), result)

    def test_removes_current_didi_usercenter_fmz_script_switch_template(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_CANONICAL_TRIGGER,
            DIDI_USERCENTER_REDUNDANT_TRIGGER_CURRENT,
        )
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + DIDI_USERCENTER_CANONICAL_TRIGGER
            + "\n" + DIDI_USERCENTER_REDUNDANT_TRIGGER_CURRENT,
        )
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertEqual(script.count(DIDI_USERCENTER_CANONICAL_TRIGGER), 1)
        self.assertNotIn(DIDI_USERCENTER_REDUNDANT_TRIGGER_CURRENT, script)
        self.assertEqual(apply(result), result)

    def test_fails_closed_when_didi_usercenter_trigger_drifts(self):
        from apply_local_overrides import DIDI_USERCENTER_REDUNDANT_TRIGGER
        changed = DIDI_USERCENTER_REDUNDANT_TRIGGER.replace("requires_body=true", "requires_body=false")
        fixture = BASE.replace("[Script]", "[Script]\n" + changed)
        with self.assertRaisesRegex(ValueError, "Didi user-center script trigger changed"):
            apply(fixture)

    def test_fails_closed_when_didi_usercenter_canonical_trigger_is_missing(self):
        from apply_local_overrides import DIDI_USERCENTER_REDUNDANT_TRIGGER
        fixture = BASE.replace("[Script]", "[Script]\n" + DIDI_USERCENTER_REDUNDANT_TRIGGER)
        with self.assertRaisesRegex(ValueError, "Didi user-center canonical trigger inventory changed"):
            apply(fixture)

    def test_fails_closed_on_duplicate_didi_usercenter_fmz_trigger(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_CANONICAL_TRIGGER, DIDI_USERCENTER_REDUNDANT_TRIGGER,
        )
        fixture = BASE.replace(
            "[Script]",
            "[Script]\n" + DIDI_USERCENTER_CANONICAL_TRIGGER
            + "\n" + DIDI_USERCENTER_REDUNDANT_TRIGGER
            + "\n" + DIDI_USERCENTER_REDUNDANT_TRIGGER,
        )
        with self.assertRaisesRegex(ValueError, "duplicate Didi user-center FMZ trigger"):
            apply(fixture)



    def test_taobao_deduplication_accepts_single_backslash_generated_plugin_escapes(self):
        from apply_local_overrides import (
            TAOBAO_CANONICAL_SCRIPT_TRIGGERS, TAOBAO_REDUNDANT_SCRIPT_TRIGGERS,
        )
        single_escape = lambda trigger: trigger.replace("\\\\\\", "\\")
        triggers = tuple(single_escape(item) for item in (
            *TAOBAO_CANONICAL_SCRIPT_TRIGGERS, *TAOBAO_REDUNDANT_SCRIPT_TRIGGERS,
        ))
        fixture = BASE.replace("[Script]", "[Script]\n" + "\n".join(triggers))
        result = apply(fixture)
        script = result.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        from apply_local_overrides import TAOBAO_LOCAL_SCRIPT_URL
        remote_url = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/taobao.js"
        for trigger in triggers[:len(TAOBAO_CANONICAL_SCRIPT_TRIGGERS)]:
            self.assertIn(trigger.replace(remote_url, TAOBAO_LOCAL_SCRIPT_URL), script)
            self.assertNotIn(trigger, script)
        for trigger in triggers[len(TAOBAO_CANONICAL_SCRIPT_TRIGGERS):]:
            self.assertNotIn(trigger, script)
        self.assertEqual(apply(result), result)





    def test_removes_legacy_amap_scripts_only_when_modern_handlers_exist(self):
        from apply_local_overrides import remove_redundant_amap_legacy_scripts
        legacy = "http-response ^https://m5.amap.com/ws/aos/perception/publicTravel/beforeNavi? script-path=https://github.com/ishowshu/qx/raw/main/script/amap.js"
        canonical = 'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/aos\\/perception\\/publicTravel\\/beforeNavi\\?/i then script("https://example.invalid/rucu6_amap.js")'
        unrelated = "http-response ^https://example.invalid/ad script-path=https://example.invalid/ad.js"
        result, removed = remove_redundant_amap_legacy_scripts(
            ["[Script]", legacy, "[Rewrite]", canonical, "[Script]", unrelated],
            expected_count=1,
        )
        self.assertEqual(removed, 1)
        self.assertNotIn(legacy, result)
        self.assertIn(canonical, result)
        self.assertIn(unrelated, result)

    def test_fails_closed_on_duplicate_amap_legacy_script(self):
        from apply_local_overrides import remove_redundant_amap_legacy_scripts
        legacy = "http-response ^https://m5.amap.com/ws/aos/perception/publicTravel/beforeNavi? script-path=https://github.com/ishowshu/qx/raw/main/script/amap.js"
        with self.assertRaisesRegex(ValueError, "duplicate Amap legacy response script trigger"):
            remove_redundant_amap_legacy_scripts(["[Script]", legacy, legacy])

    def test_fails_closed_on_unknown_amap_legacy_script_endpoint(self):
        from apply_local_overrides import remove_redundant_amap_legacy_scripts
        unknown = "http-response ^https://m5.amap.com/ws/unknown/ad script-path=https://example.invalid/amap.js"
        with self.assertRaisesRegex(ValueError, "unknown Amap legacy response script endpoint"):
            remove_redundant_amap_legacy_scripts(["[Script]", unknown], expected_count=1)

    def test_preserves_amap_legacy_script_when_native_handler_is_missing(self):
        from apply_local_overrides import remove_redundant_amap_legacy_scripts
        legacy = "http-response ^https://m5.amap.com/ws/aos/perception/publicTravel/beforeNavi? script-path=https://example.invalid/amap.js"
        result, removed = remove_redundant_amap_legacy_scripts(["[Script]", legacy], expected_count=1)
        self.assertEqual(removed, 0)
        self.assertIn(legacy, result)


    def test_preserves_amap_legacy_script_when_native_handler_is_ambiguous(self):
        from apply_local_overrides import remove_redundant_amap_legacy_scripts
        legacy = "http-response ^https://m5.amap.com/ws/aos/perception/publicTravel/beforeNavi? script-path=https://example.invalid/amap.js"
        canonical = 'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/aos\\/perception\\/publicTravel\\/beforeNavi\\?/i then script("https://example.invalid/rucu6_amap.js")'
        result, removed = remove_redundant_amap_legacy_scripts(
            ["[Script]", legacy, canonical, canonical], expected_count=1
        )
        self.assertEqual(removed, 0)
        self.assertIn(legacy, result)

    def test_generated_plugin_has_no_legacy_amap_scripts_and_keeps_native_handlers(self):
        from pathlib import Path
        from apply_local_overrides import remove_redundant_amap_legacy_scripts
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        original = plugin.read_text(encoding="utf-8")
        result, removed = remove_redundant_amap_legacy_scripts(original.splitlines(), expected_count=0)
        self.assertEqual(removed, 0)
        self.assertNotIn("Res/Scripts/AntiAd/amap.js", result)
        self.assertNotIn("ishowshu/qx/raw/refs/heads/main/script/amap.js", result)
        self.assertIn("sources/amap/rucu6_amap.js", "\n".join(result))
        self.assertIn("marketingOperationStructured", "\n".join(result))

    def test_baidumap_legacy_qt_ads_script_is_removed_but_fork_is_kept(self):
        from apply_local_overrides import apply_baidumap_native_integration
        obsolete = 'response if ${url} ~= /^https?:\\/\\/newclient\\.map\\.baidu\\.com\\/client\\/phpui2\\/\\?qt=ads/i then script("https://example.invalid/baidu.js") with tag="baidumap", requires_body=true'
        fork = 'http-response ^https?:\\/\\/newclient\\.map\\.baidu\\.com\\/client\\/phpui2\\/\\?.*qt=(?:ads|hw|s)(?:&|$) script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/baidumap/BaiduMap.js, tag=百度地图-搜索与详情二进制净化'
        fixture = ["[Script]", obsolete, fork, 'response https://example.invalid/other.js']
        result, changed = apply_baidumap_native_integration(fixture)
        self.assertEqual(changed, 1)
        joined = "\n".join(result)
        self.assertNotIn("example.invalid/baidu.js", joined)
        self.assertIn("scripts/baidumap/BaiduMap.js", joined)
        again, second_changed = apply_baidumap_native_integration(result)
        self.assertEqual((again, second_changed), (result, 0))

    def test_removes_unconditional_dianping_triggers_when_gated_equivalents_exist(self):
        from apply_local_overrides import DIANPING_LEGACY_SCRIPT_RULES, remove_redundant_dianping_scripts
        legacy1, gated1, _ = DIANPING_LEGACY_SCRIPT_RULES[0]
        legacy2, gated2, _ = DIANPING_LEGACY_SCRIPT_RULES[1]
        unrelated = "http-response https://example.invalid/ script-path=other.js"
        result, removed = remove_redundant_dianping_scripts([legacy1, legacy2, gated1, gated2, unrelated])
        self.assertEqual(removed, 2)
        self.assertNotIn(legacy1, result)
        self.assertNotIn(legacy2, result)
        self.assertIn(gated1, result)
        self.assertIn(gated2, result)
        self.assertIn(unrelated, result)
        self.assertEqual(remove_redundant_dianping_scripts(result)[1], 0)

    def test_preserves_dianping_legacy_trigger_when_gated_twin_is_absent(self):
        from apply_local_overrides import DIANPING_LEGACY_SCRIPT_RULES, remove_redundant_dianping_scripts
        legacy, _, _ = DIANPING_LEGACY_SCRIPT_RULES[0]
        result, removed = remove_redundant_dianping_scripts([legacy])
        self.assertEqual(removed, 0)
        self.assertEqual(result, [legacy])

    def test_fails_closed_on_duplicate_dianping_triggers(self):
        from apply_local_overrides import DIANPING_LEGACY_SCRIPT_RULES, remove_redundant_dianping_scripts
        legacy, gated, _ = DIANPING_LEGACY_SCRIPT_RULES[0]
        with self.assertRaisesRegex(ValueError, "duplicate legacy"):
            remove_redundant_dianping_scripts([legacy, legacy, gated])
        with self.assertRaisesRegex(ValueError, "duplicate gated"):
            remove_redundant_dianping_scripts([legacy, gated, gated])

    def test_generated_plugin_uses_only_switch_gated_dianping_triggers(self):
        from pathlib import Path
        from apply_local_overrides import DIANPING_LEGACY_SCRIPT_RULES
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        result = apply(plugin.read_text(encoding="utf-8"))
        for legacy, gated, _ in DIANPING_LEGACY_SCRIPT_RULES:
            self.assertNotIn(legacy, result)
            self.assertIn(gated, result)


    def test_removes_didi_v5_layout_cleaner_when_vd_cover_exists(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE,
            DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX,
            remove_shadowed_didi_usercenter_layout_native_rule,
        )
        covering = DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX + '"newer allow-list action")'
        fixture = ["[Rewrite]", DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE, covering]
        cleaned, removed = remove_shadowed_didi_usercenter_layout_native_rule(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE, cleaned)
        self.assertIn(covering, cleaned)
        self.assertEqual(remove_shadowed_didi_usercenter_layout_native_rule(cleaned), (cleaned, 0))

    def test_preserves_didi_v5_layout_cleaner_without_vd_cover(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE,
            remove_shadowed_didi_usercenter_layout_native_rule,
        )
        fixture = ["[Rewrite]", DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE]
        self.assertEqual(remove_shadowed_didi_usercenter_layout_native_rule(fixture), (fixture, 0))

    def test_fails_closed_when_didi_v5_layout_cleaner_drifts(self):
        from apply_local_overrides import (
            DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE,
            remove_shadowed_didi_usercenter_layout_native_rule,
        )
        drifted = DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE.replace("del(", "changed(")
        with self.assertRaisesRegex(ValueError, "Didi v5 usercenter layout native rule drifted"):
            remove_shadowed_didi_usercenter_layout_native_rule(["[Rewrite]", drifted])

    def test_removes_cmbchina_https_only_rewrite_covered_by_http_https_rule(self):
        from apply_local_overrides import (
            CMB_CHINA_GRAPHIC_BROAD_RULE, CMB_CHINA_GRAPHIC_HTTPS_RULE,
            remove_reviewed_rewrite_overlap_rules,
        )
        fixture = ["[Rewrite]", CMB_CHINA_GRAPHIC_HTTPS_RULE, CMB_CHINA_GRAPHIC_BROAD_RULE]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(CMB_CHINA_GRAPHIC_HTTPS_RULE, cleaned)
        self.assertIn(CMB_CHINA_GRAPHIC_BROAD_RULE, cleaned)
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))

    def test_preserves_cmbchina_https_only_rule_without_broad_cover(self):
        from apply_local_overrides import CMB_CHINA_GRAPHIC_HTTPS_RULE, remove_reviewed_rewrite_overlap_rules
        fixture = ["[Rewrite]", CMB_CHINA_GRAPHIC_HTTPS_RULE]
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(fixture), (fixture, 0))

    def test_consolidates_didi_core_and_usercenter_rules_and_removes_noop_scripts(self):
        from apply_local_overrides import (
            DIDI_CORE_LEGACY_SCRIPT, DIDI_USERCENTER_LEGACY_SCRIPT,
            DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT,
            DIDI_CORE_LEGACY_JSON_RULE, DIDI_CORE_NATIVE_RULE_CURRENT, DIDI_CORE_NATIVE_RULE,
            DIDI_USERCENTER_LAYOUT_LEGACY_JSON_RULE, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX,
            DIDIADS_COMMON_V5_SCRIPT, DIDIADS_NOOP_SCRIPT_RULES,
            apply_didi_script_and_homepage_cleanup,
        )
        fixture = [
            "[Argument]", "[Rule]", "[Rewrite]",
            DIDI_CORE_LEGACY_JSON_RULE, DIDI_CORE_NATIVE_RULE_CURRENT,
            DIDI_USERCENTER_LAYOUT_LEGACY_JSON_RULE, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX + "[]",
            "[Script]", DIDI_CORE_LEGACY_SCRIPT, DIDI_USERCENTER_LEGACY_SCRIPT,
            *DIDIADS_NOOP_SCRIPT_RULES, DIDIADS_COMMON_V5_SCRIPT,
            DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT, "[MITM]",
        ]
        result, removed = apply_didi_script_and_homepage_cleanup(fixture)
        self.assertEqual(removed, len(DIDIADS_NOOP_SCRIPT_RULES))
        self.assertIn(DIDI_CORE_NATIVE_RULE, result)
        self.assertNotIn(DIDI_CORE_NATIVE_RULE_CURRENT, result)
        self.assertNotIn(DIDI_CORE_LEGACY_JSON_RULE, result)
        self.assertNotIn(DIDI_USERCENTER_LAYOUT_LEGACY_JSON_RULE, result)
        self.assertNotIn(DIDI_CORE_LEGACY_SCRIPT, result)
        self.assertNotIn(DIDI_USERCENTER_LEGACY_SCRIPT, result)
        self.assertIn(DIDIADS_COMMON_V5_SCRIPT, result)
        self.assertIn(DIDI_OTA_KEEP_SCRIPT, result)
        self.assertIn(DIDI_PRESALE_KEEP_SCRIPT, result)
        for legacy in DIDIADS_NOOP_SCRIPT_RULES:
            self.assertNotIn(legacy, result)
        second, second_removed = apply_didi_script_and_homepage_cleanup(result)
        self.assertEqual(second, result)
        self.assertEqual(second_removed, 0)

    def test_accepts_interpolated_didiads_switches(self):
        from apply_local_overrides import (
            DIDI_CORE_NATIVE_RULE, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX,
            DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT,
            DIDIADS_COMMON_V5_SCRIPT, DIDIADS_NOOP_SCRIPT_RULES,
            apply_didi_script_and_homepage_cleanup,
        )
        noops = [
            rule.replace("enable=didiiuxk_enable", "enable=${didiiuxk_enable}")
            for rule in DIDIADS_NOOP_SCRIPT_RULES
        ]
        common = DIDIADS_COMMON_V5_SCRIPT.replace(
            "enable=didiiuxk_enable", "enable=${didiiuxk_enable}"
        )
        fixture = [
            "[Argument]", "[Rule]", "[Rewrite]", DIDI_CORE_NATIVE_RULE,
            DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX + "[]", "[Script]",
            *noops, common, DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT, "[MITM]",
        ]
        result, removed = apply_didi_script_and_homepage_cleanup(fixture)
        self.assertEqual(removed, len(DIDIADS_NOOP_SCRIPT_RULES))
        self.assertIn(common, result)
        for rule in noops:
            self.assertNotIn(rule, result)

    def test_fails_closed_when_didiads_noop_trigger_drifts(self):
        from apply_local_overrides import (
            DIDIADS_NOOP_SCRIPT_RULES, DIDIADS_COMMON_V5_SCRIPT,
            DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT,
            apply_didi_script_and_homepage_cleanup,
        )
        from apply_local_overrides import DIDI_CORE_NATIVE_RULE_CURRENT, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX
        fixture = [
            "[Argument]", "[Rule]", "[Rewrite]",
            DIDI_CORE_NATIVE_RULE_CURRENT, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX + "[]",
            "[Script]", DIDIADS_NOOP_SCRIPT_RULES[0].replace('tag="滴滴出行"', 'tag="changed"'),
            DIDIADS_COMMON_V5_SCRIPT, DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT, "[MITM]",
        ]
        with self.assertRaisesRegex(ValueError, "no-op script trigger drifted"):
            apply_didi_script_and_homepage_cleanup(fixture)

    def test_preserves_didi_rules_when_retired_common_v5_trigger_is_absent(self):
        from apply_local_overrides import (
            DIDI_CORE_NATIVE_RULE, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX,
            DIDIADS_NOOP_SCRIPT_RULES, DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT,
            apply_didi_script_and_homepage_cleanup,
        )
        fixture = [
            "[Argument]", "[Rule]", "[Rewrite]", DIDI_CORE_NATIVE_RULE,
            DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX + "[]", "[Script]",
            *DIDIADS_NOOP_SCRIPT_RULES, DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT, "[MITM]",
        ]
        self.assertEqual(apply_didi_script_and_homepage_cleanup(fixture), (fixture, 0))

    def test_fails_closed_when_didi_core_or_usercenter_native_rule_is_missing(self):
        from apply_local_overrides import (
            DIDI_CORE_LEGACY_SCRIPT, DIDI_USERCENTER_LEGACY_SCRIPT,
            DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT,
            DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX, DIDIADS_COMMON_V5_SCRIPT,
            apply_didi_script_and_homepage_cleanup,
        )
        fixture = [
            "[Argument]", "[Rule]", "[Rewrite]", DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX + "[]",
            "[Script]", DIDI_CORE_LEGACY_SCRIPT, DIDI_USERCENTER_LEGACY_SCRIPT,
            DIDIADS_COMMON_V5_SCRIPT, DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT, "[MITM]",
        ]
        with self.assertRaisesRegex(ValueError, "core homepage native rule inventory changed"):
            apply_didi_script_and_homepage_cleanup(fixture)

    def test_generated_plugin_keeps_only_live_didi_scripts_and_native_homepage_cleaners(self):
        from pathlib import Path
        from apply_local_overrides import (
            DIDI_CORE_LEGACY_SCRIPT, DIDI_USERCENTER_LEGACY_SCRIPT,
            DIDI_OTA_KEEP_SCRIPT, DIDI_PRESALE_KEEP_SCRIPT,
            DIDI_CORE_LEGACY_JSON_RULE, DIDI_CORE_NATIVE_RULE,
            DIDI_USERCENTER_LAYOUT_LEGACY_JSON_RULE,
            DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE, DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX,
            DIDIADS_COMMON_V5_SCRIPT, DIDIADS_NOOP_SCRIPT_RULES,
            DIDI_HOME_FAST_LEGACY_REJECT, apply,
        )
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        result = apply(plugin.read_text(encoding="utf-8"))
        self.assertNotIn(DIDI_CORE_LEGACY_SCRIPT, result)
        self.assertNotIn(DIDI_USERCENTER_LEGACY_SCRIPT, result)
        self.assertNotIn(DIDI_CORE_LEGACY_JSON_RULE, result)
        self.assertNotIn(DIDI_USERCENTER_LAYOUT_LEGACY_JSON_RULE, result)
        self.assertNotIn(DIDI_USERCENTER_LAYOUT_V5_NATIVE_LEGACY_RULE, result)
        self.assertTrue(any(line.startswith(DIDI_USERCENTER_LAYOUT_NATIVE_PREFIX) for line in result.splitlines()))
        self.assertNotIn(DIDI_HOME_FAST_LEGACY_REJECT, result)
        self.assertIn(DIDI_CORE_NATIVE_RULE, result)
        self.assertIn(DIDIADS_COMMON_V5_SCRIPT, result)
        self.assertIn(DIDI_OTA_KEEP_SCRIPT, result)
        self.assertIn(DIDI_PRESALE_KEEP_SCRIPT, result)
        for legacy in DIDIADS_NOOP_SCRIPT_RULES:
            self.assertNotIn(legacy, result)

    def test_removes_didi_core_homepage_reject_when_field_cleaner_exists(self):
        from apply_local_overrides import (
            DIDI_HOME_CORE_LEGACY_REJECT, DIDI_HOME_CORE_RESPONSE_PREFIX,
            remove_didi_homepage_rejects_shadowing_field_cleaners,
        )
        response = DIDI_HOME_CORE_RESPONSE_PREFIX + '".data.order_cards.nav_list_card.data |= map(select(.nav_id == "bike"))")'
        unrelated = r"^https:\\/\\/conf\\.diditaxi\\.com\\.cn\\/dynamic\\/conf reject-dict"
        result, removed = remove_didi_homepage_rejects_shadowing_field_cleaners(
            [DIDI_HOME_CORE_LEGACY_REJECT, unrelated, response]
        )
        self.assertEqual(removed, 1)
        self.assertNotIn(DIDI_HOME_CORE_LEGACY_REJECT, result)
        self.assertIn(unrelated, result)
        self.assertIn(response, result)
        self.assertEqual(remove_didi_homepage_rejects_shadowing_field_cleaners(result)[1], 0)

    def test_fails_closed_when_didi_core_homepage_cleaner_is_missing(self):
        from apply_local_overrides import (
            DIDI_HOME_CORE_LEGACY_REJECT,
            remove_didi_homepage_rejects_shadowing_field_cleaners,
        )
        with self.assertRaisesRegex(ValueError, "core field-level response cleaner"):
            remove_didi_homepage_rejects_shadowing_field_cleaners([DIDI_HOME_CORE_LEGACY_REJECT])

    def test_generated_plugin_preserves_didi_core_field_cleaner_without_whole_endpoint_reject(self):
        from pathlib import Path
        from apply_local_overrides import DIDI_HOME_CORE_LEGACY_REJECT, DIDI_HOME_CORE_RESPONSE_PREFIX
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        result = apply(plugin.read_text(encoding="utf-8"))
        self.assertNotIn(DIDI_HOME_CORE_LEGACY_REJECT, result)
        self.assertIn(DIDI_HOME_CORE_RESPONSE_PREFIX, result)

    def test_removes_didi_whole_homepage_rejects_when_field_cleaners_exist(self):
        from apply_local_overrides import (
            DIDI_HOME_SLOW_LEGACY_REJECT, DIDI_HOME_FAST_LEGACY_REJECT,
            DIDI_HOME_SLOW_RESPONSE_PREFIX, DIDI_HOME_FAST_RESPONSE_PREFIX,
            remove_didi_homepage_rejects_shadowing_field_cleaners,
        )
        slow_response = DIDI_HOME_SLOW_RESPONSE_PREFIX + '["data.order_cards.new_loss_banner_card"])'
        fast_response = DIDI_HOME_FAST_RESPONSE_PREFIX + '["data.order_cards"])'
        unrelated = r"^https:\/\/conf\.diditaxi\.com\.cn\/dynamic\/conf reject-dict"
        fixture = [
            DIDI_HOME_SLOW_LEGACY_REJECT, DIDI_HOME_FAST_LEGACY_REJECT,
            unrelated, slow_response, fast_response,
        ]
        result, removed = remove_didi_homepage_rejects_shadowing_field_cleaners(fixture)
        self.assertEqual(removed, 2)
        self.assertNotIn(DIDI_HOME_SLOW_LEGACY_REJECT, result)
        self.assertNotIn(DIDI_HOME_FAST_LEGACY_REJECT, result)
        self.assertIn(unrelated, result)
        self.assertIn(slow_response, result)
        self.assertIn(fast_response, result)
        self.assertEqual(remove_didi_homepage_rejects_shadowing_field_cleaners(result)[1], 0)

    def test_preserves_didi_homepage_reject_if_field_cleaner_is_missing(self):
        from apply_local_overrides import (
            DIDI_HOME_FAST_LEGACY_REJECT,
            remove_didi_homepage_rejects_shadowing_field_cleaners,
        )
        with self.assertRaisesRegex(ValueError, "field-level response cleaner inventory changed"):
            remove_didi_homepage_rejects_shadowing_field_cleaners([DIDI_HOME_FAST_LEGACY_REJECT])

    def test_fails_closed_when_didi_homepage_legacy_reject_drifts(self):
        from apply_local_overrides import (
            DIDI_HOME_SLOW_RESPONSE_PREFIX,
            remove_didi_homepage_rejects_shadowing_field_cleaners,
        )
        drifted = r"^https?:\/\/conf\.diditaxi\.com\.cn\/homepage\/v\d\/other\/slow reject"
        response = DIDI_HOME_SLOW_RESPONSE_PREFIX + '["data.banner"])'
        with self.assertRaisesRegex(ValueError, "legacy reject changed"):
            remove_didi_homepage_rejects_shadowing_field_cleaners([drifted, response])

    def test_fails_closed_on_duplicate_didi_homepage_legacy_reject(self):
        from apply_local_overrides import (
            DIDI_HOME_FAST_LEGACY_REJECT, DIDI_HOME_FAST_RESPONSE_PREFIX,
            remove_didi_homepage_rejects_shadowing_field_cleaners,
        )
        response = DIDI_HOME_FAST_RESPONSE_PREFIX + '["data.banner"])'
        with self.assertRaisesRegex(ValueError, "duplicate Didi homepage fast"):
            remove_didi_homepage_rejects_shadowing_field_cleaners(
                [DIDI_HOME_FAST_LEGACY_REJECT, DIDI_HOME_FAST_LEGACY_REJECT, response]
            )

    def test_generated_plugin_does_not_reject_didi_homepage_before_field_cleaning(self):
        from pathlib import Path
        from apply_local_overrides import (
            DIDI_HOME_SLOW_LEGACY_REJECT, DIDI_HOME_FAST_LEGACY_REJECT,
            DIDI_HOME_SLOW_RESPONSE_PREFIX, DIDI_HOME_FAST_RESPONSE_PREFIX,
        )
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        original = plugin.read_text(encoding="utf-8")
        result = apply(original)
        self.assertNotIn(DIDI_HOME_SLOW_LEGACY_REJECT, result)
        self.assertNotIn(DIDI_HOME_FAST_LEGACY_REJECT, result)
        self.assertIn(DIDI_HOME_SLOW_RESPONSE_PREFIX, result)
        self.assertIn(DIDI_HOME_FAST_RESPONSE_PREFIX, result)
        self.assertIn(r"^https:\/\/ct\.xiaojukeji\.com\/agent\/v3\/feeds reject-dict", result)



class JingdongRuleScopeTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import JD_KEYWORD_SCOPE_RULES, JD_SUFFIX_SCOPE_RULES
        self.keyword_rules = list(JD_KEYWORD_SCOPE_RULES.values())
        self.suffix_rules = list(JD_SUFFIX_SCOPE_RULES.values())
        self.base = """#!name=test
[Rule]
%s
%s
DOMAIN-KEYWORD,unrelated.example,REJECT
[Rewrite]
^https?:\\/\\/example\\.com reject
[Script]
[MITM]
hostname = creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
""" % ("\n".join(self.keyword_rules), "\n".join(self.suffix_rules))

    def test_removes_only_jd_keyword_shadows_and_preserves_suffix_coverage(self):
        result = apply(self.base)
        rule_section = result.split("[Rule]", 1)[1].split("[Rewrite]", 1)[0]
        for rule in self.keyword_rules:
            self.assertNotIn(rule, rule_section)
        for rule in self.suffix_rules:
            self.assertEqual(rule_section.count(rule), 1)
        self.assertIn("DOMAIN-KEYWORD,unrelated.example,REJECT", rule_section)
        self.assertEqual(apply(result), result)

    def test_rejects_partial_jd_keyword_inventory(self):
        partial = self.base.replace(self.keyword_rules[0] + "\n", "")
        with self.assertRaisesRegex(ValueError, "inventory is partial"):
            apply(partial)

    def test_rejects_missing_exact_suffix_cover(self):
        missing = self.base.replace(self.suffix_rules[0] + "\n", "")
        with self.assertRaisesRegex(ValueError, "DOMAIN-SUFFIX covers"):
            apply(missing)

    def test_rejects_changed_action_and_duplicate_keyword_rules(self):
        changed = self.base.replace(self.keyword_rules[0], self.keyword_rules[0].replace(",REJECT", ",DIRECT"))
        with self.assertRaisesRegex(ValueError, "rule changed"):
            apply(changed)
        duplicate = self.base.replace(self.keyword_rules[0] + "\n", self.keyword_rules[0] + "\n" + self.keyword_rules[0] + "\n")
        with self.assertRaisesRegex(ValueError, "duplicate Jingdong"):
            apply(duplicate)


class JingdongScriptConsolidationTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            JD_RSTORE_LEGACY_TRIGGER, JD_FMZ_LEGACY_TRIGGER,
        )
        self.rstore = JD_RSTORE_LEGACY_TRIGGER
        self.fmz = JD_FMZ_LEGACY_TRIGGER
        self.base = """#!name=jd-test
[Argument]
fixture_switch = switch,true,false,tag=fixture
[Rewrite]
^https?:\\/\\/example\\.com reject
[Script]
""" + self.rstore + "\n" + self.fmz + """
[MITM]
hostname = creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""

    def test_consolidates_jd_work_and_routes_overlaps_to_jdpure(self):
        from apply_local_overrides import JDPURE_CORE_TRIGGER, JD_READ_CUSTOM_TRIGGER
        result = apply(self.base)
        self.assertNotIn(self.rstore, result)
        self.assertNotIn(self.fmz, result)
        self.assertIn(JDPURE_CORE_TRIGGER, result)
        self.assertIn(JD_READ_CUSTOM_TRIGGER, result)
        self.assertNotIn("JD-CONSOLIDATED-WELCOME", result)
        self.assertIn("scripts/jingdong/jd.js", result)
        self.assertNotIn("jd-welcome.js", result)
        self.assertIn("JDPure 京东响应清理", result)
        self.assertEqual(apply(result), result)

    def test_accepts_current_jingdong_switch_interpolation_and_integrates_jdpure(self):
        from apply_local_overrides import (
            JDPURE_CORE_TRIGGER, JD_READ_CUSTOM_TRIGGER,
            JD_FMZ_LEGACY_TRIGGER_CURRENT,
        )
        fixture = self.base.replace(self.fmz, JD_FMZ_LEGACY_TRIGGER_CURRENT)
        result = apply(fixture)
        self.assertNotIn(JD_FMZ_LEGACY_TRIGGER_CURRENT, result)
        self.assertIn(JDPURE_CORE_TRIGGER, result)
        self.assertIn(JD_READ_CUSTOM_TRIGGER, result)
        self.assertEqual(apply(result), result)

    def test_preserves_partial_retired_inventory_but_fails_on_trigger_drift(self):
        from apply_local_overrides import consolidate_jingdong_scripts
        drifted = self.base.replace('tag="京东"', 'tag="京东-DRIFT"')
        with self.assertRaisesRegex(ValueError, "Jingdong legacy trigger changed"):
            consolidate_jingdong_scripts(drifted.splitlines())
        missing = self.base.replace(self.fmz + "\n", "")
        self.assertEqual(consolidate_jingdong_scripts(missing.splitlines()), (missing.splitlines(), 0))

    def test_fails_closed_on_duplicate_or_mixed_jd_triggers(self):
        duplicate = self.base.replace(self.fmz, self.fmz + "\n" + self.fmz)
        with self.assertRaisesRegex(ValueError, "Jingdong legacy trigger inventory duplicated"):
            apply(duplicate)
        from apply_local_overrides import JD_CANONICAL_TRIGGER
        mixed = self.base.replace(self.fmz, self.fmz + "\n" + JD_CANONICAL_TRIGGER)
        with self.assertRaisesRegex(ValueError, "Jingdong script trigger inventory is mixed"):
            apply(mixed)

    def test_accepts_already_local_combined_jd_trigger_and_integrates_it(self):
        from apply_local_overrides import (
            JD_LOCAL_COMBINED_TRIGGER, JDPURE_CORE_TRIGGER,
            JDPURE_HEADER_REWRITE, JD_READ_CUSTOM_TRIGGER,
            JDPURE_ARGUMENTS, JDPURE_MITM_HOSTS, consolidate_jingdong_scripts,
        )
        fixture = "[Argument]\nfixture_switch = switch,true,false,tag=fixture\n[Rewrite]\n[Script]\n" + JD_LOCAL_COMBINED_TRIGGER + "\n[MITM]\nhostname = api.m.jd.com\n"
        lines = fixture.splitlines()
        self.assertEqual(consolidate_jingdong_scripts(lines), (lines, 0))
        result = apply(fixture)
        self.assertNotIn(JD_LOCAL_COMBINED_TRIGGER, result)
        self.assertIn(JDPURE_CORE_TRIGGER, result)
        self.assertIn(JD_READ_CUSTOM_TRIGGER, result)
        self.assertIn(JDPURE_HEADER_REWRITE, result)
        for argument in JDPURE_ARGUMENTS:
            self.assertIn(argument, result)
        for host in JDPURE_MITM_HOSTS:
            self.assertIn(host, result)
        self.assertEqual(apply(result), result)

    def test_local_jd_scripts_preserve_endpoint_coverage_and_safe_parse(self):
        from pathlib import Path
        scripts_root = Path(__file__).parent / "scripts/jingdong"
        fixtures_root = Path(__file__).parent / "fixtures/legacy"
        base_script = (scripts_root / "jd.js").read_text(encoding="utf-8")
        welcome_script = (fixtures_root / "jd-welcome.js").read_text(encoding="utf-8")
        for marker in (
            "functionId=start", "functionId=welcomeHome",
            "functionId=readCustomSurfaceList", "functionId=deliverLayer",
            "functionId=orderTrackBusiness", "functionId=getTabHomeInfo",
            "functionId=myOrderInfo", "functionId=personinfoBusiness",
            "function compactJdInPlace(items, mode, welcomeExtraEnabled)",
            "function compactJdServiceList(items)", "function processFloors(floors)",
            'compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
            'compactJdInPlace(darkNavigation, "custom");',
            'compactJdInPlace(obj.floors, "delivery");',
            'compactJdInPlace(obj.floors, "order");',
            "welcomeExtraEnabled", "$argument", "jkds_enable", "JSON.parse(body)",
            "let modified = false;", "$done(modified ? { body: JSON.stringify(obj) } : {})",
        ):
            self.assertIn(marker, base_script)
        self.assertIn("catch (_)", base_script)
        from apply_local_overrides import JD_CANONICAL_TRIGGER, JD_OPTIONAL_WELCOME_TRIGGER
        self.assertNotIn("welcomeHome", JD_CANONICAL_TRIGGER)
        self.assertIn("functionId=welcomeHome", JD_OPTIONAL_WELCOME_TRIGGER)
        self.assertIn("{${jkds_enable}}", JD_OPTIONAL_WELCOME_TRIGGER)
        self.assertIn("scripts/jingdong/jd.js", JD_OPTIONAL_WELCOME_TRIGGER)
        self.assertNotIn("jd-welcome.js", JD_OPTIONAL_WELCOME_TRIGGER)
        for marker in (
            "bottomXview", "float", "photoCeiling", "ruleFloat",
            "searchIcon", "topRotate", "tabBarAtmosphere",
        ):
            self.assertIn(marker, welcome_script)
        self.assertIn("catch (_)", welcome_script)
        for script in (base_script, welcome_script):
            self.assertNotIn("fetch(", script)
            self.assertNotIn("XMLHttpRequest", script)





class ZhihuResponseScriptConsolidationTests(unittest.TestCase):
    def test_consolidates_12_exact_triggers_to_five_tag_preserving_matchers(self):
        from apply_local_overrides import ZHIHU_RESPONSE_CANONICAL_TRIGGERS, ZHIHU_RESPONSE_LEGACY_TRIGGERS, consolidate_zhihu_response_scripts
        fixture = [
            "[Script]", *sorted(ZHIHU_RESPONSE_LEGACY_TRIGGERS),
            r"""http-response ^https:\/\/api\.example\.com script-path=https://example.invalid/keep.js""",
            "[MITM]", "hostname = api.zhihu.com",
        ]
        result, removed = consolidate_zhihu_response_scripts(fixture)
        self.assertEqual(removed, 7)
        self.assertEqual(sum(line in ZHIHU_RESPONSE_CANONICAL_TRIGGERS for line in result), 5)
        self.assertTrue(any("example.invalid/keep.js" in line for line in result))
        self.assertFalse(any("Scripts/zhihu/zhihu.js" in line and line not in ZHIHU_RESPONSE_CANONICAL_TRIGGERS for line in result))
        again, second_removed = consolidate_zhihu_response_scripts(result)
        self.assertEqual(second_removed, 0)
        self.assertEqual(again, result)

    def test_canonical_zhihu_matchers_cover_all_original_endpoints(self):
        import re
        from apply_local_overrides import ZHIHU_RESPONSE_CANONICAL_TRIGGERS
        urls = [
            "https://api.zhihu.com/answers/v2/123",
            "https://page-info.zhihu.com/articles/v2/456",
            "https://api.zhihu.com/commercial_api/app_float_layer",
            "https://api.zhihu.com/feed/render/tab/config?x=1",
            "https://api.zhihu.com/moments_v3",
            "https://api.zhihu.com/topstory/hot-lists/total",
            "https://api.zhihu.com/topstory/recommend",
            "https://api.zhihu.com/v2/topstory/hot-lists/everyone-seeing?x=1",
            "https://api.zhihu.com/root/tab",
            "https://api.zhihu.com/bazaar/vip_tab/header?x=1",
            "https://api.zhihu.com/next-bff",
            "https://api.zhihu.com/questions/123/answers",
            "https://www.zhihu.com/api/v4/articles/123/recommendations?",
            "https://appcloud2.zhihu.com/v3/config",
            "https://m-cloud.zhihu.com/api/cloud/config/all?x=1",
        ]
        patterns = []
        for trigger in ZHIHU_RESPONSE_CANONICAL_TRIGGERS:
            raw = trigger.split(" ~= ", 1)[1].split(" then script(", 1)[0]
            end = raw.rfind("/")
            patterns.append(re.compile(raw[1:end], re.I if raw[end + 1:] == "i" else 0))
        self.assertTrue(all(any(pattern.search(url) for pattern in patterns) for url in urls))

    def test_preserves_partial_zhihu_inventory_and_rejects_duplicates_or_drift(self):
        from apply_local_overrides import ZHIHU_RESPONSE_LEGACY_TRIGGERS, consolidate_zhihu_response_scripts
        base = sorted(ZHIHU_RESPONSE_LEGACY_TRIGGERS)
        partial = ["[Script]", *base[:-1]]
        result, removed = consolidate_zhihu_response_scripts(partial)
        self.assertEqual(removed, 0)
        self.assertEqual(result, partial)
        with self.assertRaisesRegex(ValueError, "duplicate triggers"):
            consolidate_zhihu_response_scripts(["[Script]", *base, base[0]])
        drifted = ["[Script]", *base[:-1], base[-1].replace("requires_body=true", "requires_body=false")]
        with self.assertRaisesRegex(ValueError, "unknown trigger"):
            consolidate_zhihu_response_scripts(drifted)

    def test_consolidates_zhihu_inventory_with_interpolated_switches(self):
        from apply_local_overrides import (
            ZHIHU_RESPONSE_LEGACY_TRIGGERS,
            ZHIHU_RESPONSE_CANONICAL_TRIGGERS,
            consolidate_zhihu_response_scripts,
        )
        fixture = ["[Script]"] + [
            trigger.replace("enable=vihu_enable", "enable=${vihu_enable}")
            for trigger in ZHIHU_RESPONSE_LEGACY_TRIGGERS
        ] + ["[MITM]"]
        result, removed = consolidate_zhihu_response_scripts(fixture)
        self.assertEqual(removed, len(ZHIHU_RESPONSE_LEGACY_TRIGGERS) - len(ZHIHU_RESPONSE_CANONICAL_TRIGGERS))
        script = result[result.index("[Script]") + 1:result.index("[MITM]")]
        self.assertEqual(len(script), len(ZHIHU_RESPONSE_CANONICAL_TRIGGERS))
        self.assertTrue(all("enable=$" + "{" in line for line in script))
        self.assertEqual(consolidate_zhihu_response_scripts(result)[1], 0)

class SoulScriptConsolidationTests(unittest.TestCase):
    def test_consolidates_all_exact_soul_triggers_into_two_case_safe_matchers(self):
        from apply_local_overrides import SOUL_CANONICAL_TRIGGERS, SOUL_LEGACY_TRIGGERS, consolidate_soul_scripts
        fixture = [
            "[Script]", *sorted(SOUL_LEGACY_TRIGGERS),
            r"""http-response ^https:\/\/api\.example\.com script-path=https://example.invalid/keep.js""",
            "[MITM]", "hostname = api-pay.soulapp.cn",
        ]
        result, removed = consolidate_soul_scripts(fixture)
        self.assertEqual(removed, 14)
        self.assertEqual(sum(line in SOUL_CANONICAL_TRIGGERS for line in result), 2)
        self.assertTrue(any("example.invalid/keep.js" in line for line in result))
        self.assertFalse(any("Scripts/soul/soul_ads.js" in line and line not in SOUL_CANONICAL_TRIGGERS for line in result))
        again, second_removed = consolidate_soul_scripts(result)
        self.assertEqual(second_removed, 0)
        self.assertEqual(again, result)

    def test_accepts_interpolated_switch_and_preserves_it_in_canonical_triggers(self):
        from apply_local_overrides import (
            SOUL_CANONICAL_TRIGGERS, SOUL_LEGACY_TRIGGERS, consolidate_soul_scripts,
        )
        fixture = [
            "[Script]",
            *[item.replace("enable=soul_enable", "enable=${soul_enable}")
              for item in SOUL_LEGACY_TRIGGERS],
            "[MITM]",
        ]
        result, removed = consolidate_soul_scripts(fixture)
        self.assertEqual(removed, len(SOUL_LEGACY_TRIGGERS))
        for trigger in SOUL_CANONICAL_TRIGGERS:
            self.assertIn(trigger.replace("enable=soul_enable", "enable=${soul_enable}"), result)
        self.assertEqual(consolidate_soul_scripts(result), (result, 0))

    def test_preserves_partial_or_drifted_soul_inventory_and_rejects_duplicates(self):
        from apply_local_overrides import SOUL_LEGACY_TRIGGERS, consolidate_soul_scripts
        base = sorted(SOUL_LEGACY_TRIGGERS)
        missing = ["[Script]", *base[:-1]]
        self.assertEqual(consolidate_soul_scripts(missing), (missing, 0))
        duplicate = ["[Script]", *base, base[0]]
        with self.assertRaisesRegex(ValueError, "Soul script trigger inventory duplicated"):
            consolidate_soul_scripts(duplicate)
        drifted = ["[Script]", *base[:-1], base[-1].replace("timeout=60", "timeout=30")]
        self.assertEqual(consolidate_soul_scripts(drifted), (drifted, 0))

    def test_preserves_absent_or_already_consolidated_soul_inventory(self):
        from apply_local_overrides import SOUL_CANONICAL_TRIGGERS, consolidate_soul_scripts
        self.assertEqual(consolidate_soul_scripts(["[Script]", "http-response ^https:\/\/example.com script-path=https://other.invalid/a.js"]), (["[Script]", "http-response ^https:\/\/example.com script-path=https://other.invalid/a.js"], 0))
        canonical = ["[Script]", *SOUL_CANONICAL_TRIGGERS]
        self.assertEqual(consolidate_soul_scripts(canonical), (canonical, 0))


class DouyinTncDirectSafetyTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import DOUYIN_TNC_REJECT_RULES, DOUYIN_TNC_DIRECT_RULE
        self.rejects = list(DOUYIN_TNC_REJECT_RULES)
        self.direct = DOUYIN_TNC_DIRECT_RULE
        self.base = ["[Rule]", *self.rejects, "DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT",
                     self.direct, "[Rewrite]", "^https://example.com/ad reject", "[MITM]"]

    def test_removes_only_conflicting_tnc_rejects_and_keeps_direct_guard(self):
        from apply_local_overrides import remove_douyin_tnc_conflicting_rejects
        result, removed = remove_douyin_tnc_conflicting_rejects(self.base)
        self.assertEqual(removed, 4)
        for rule in self.rejects:
            self.assertNotIn(rule, result)
        self.assertEqual(result.count(self.direct), 1)
        self.assertIn("DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT", result)
        self.assertEqual(remove_douyin_tnc_conflicting_rejects(result), (result, 0))

    def test_accepts_partial_retired_source_inventory_but_rejects_duplicate_or_unknown_tnc_rules(self):
        from apply_local_overrides import remove_douyin_tnc_conflicting_rejects
        partial = [line for line in self.base if line != self.rejects[0]]
        result, removed = remove_douyin_tnc_conflicting_rejects(partial)
        self.assertEqual(removed, 3)
        self.assertEqual(result.count(self.direct), 1)
        rewrite_index = self.base.index("[Rewrite]")
        duplicate = self.base[:rewrite_index] + [self.rejects[0]] + self.base[rewrite_index:]
        with self.assertRaisesRegex(ValueError, "duplicate Douyin TNC"):
            remove_douyin_tnc_conflicting_rejects(duplicate)
        unknown = self.base[:rewrite_index] + ["DOMAIN,tnc3-bjlgy.snssdk.com,REJECT"] + self.base[rewrite_index:]
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_douyin_tnc_conflicting_rejects(unknown)

    def test_requires_the_existing_tnc_direct_guard(self):
        from apply_local_overrides import remove_douyin_tnc_conflicting_rejects
        missing = [line for line in self.base if line != self.direct]
        with self.assertRaisesRegex(ValueError, "missing DIRECT guard"):
            remove_douyin_tnc_conflicting_rejects(missing)

    def test_checked_in_plugin_has_no_tnc_reject_before_direct_guard(self):
        from pathlib import Path
        from apply_local_overrides import DOUYIN_TNC_REJECT_RULES, DOUYIN_TNC_DIRECT_RULE
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for rule in DOUYIN_TNC_REJECT_RULES:
            self.assertNotIn(rule, plugin)
        self.assertEqual(plugin.count(DOUYIN_TNC_DIRECT_RULE), 1)

class DouyinContentCdnScopeTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import DOUYIN_CONTENT_CDN_OVERBLOCKS, DOUYIN_CDN_REQUIRED_AD_PATH_MARKERS
        self.overblocks = list(DOUYIN_CONTENT_CDN_OVERBLOCKS)
        self.markers = list(DOUYIN_CDN_REQUIRED_AD_PATH_MARKERS)
        self.base = ["[Rule]", self.overblocks[0][1], self.overblocks[1][1],
                     "DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT", "[Rewrite]",
                     *[rule for section, rule in self.overblocks if section == "Rewrite"],
                     r"request if ${url} ~= /^https?:\\/\\/.+\\.(pglstatp-toutiao|pstatp)\\.com\\/(obj|img)\\/(ad-app-package|ad)\\/.+/i then reject(404)",
                     "request if ${url} ~= /^https?:\\/\\/.+\\.pstatp\\.com\\/obj\\/ad-pattern\\/renderer/ then reject(404)",
                     "request if ${url} ~= /^https?:\\/\\/.+\\.snssdk\\.com\\/api\\/ad\\/.+/ then reject(404)",
                     "request if ${url} ~= /^https?:\\/\\/.+\\.pstatp\\.com\\/obj\\/mosaic-legacy\\/.+\\?from\\=ad/ then reject(404)",
                     "request if ${url} ~= /^https?:\\/\\/.*\\.(pglstatp-toutiao|pstatp)\\.com\\/obj\\/ad-pattern\\/renderer/ then reject(404)",
                     "[Script]", "[MITM]"]

    def test_removes_only_content_cdn_overblocks_and_keeps_ad_path_rules(self):
        from apply_local_overrides import remove_douyin_content_cdn_overblocks
        result, removed = remove_douyin_content_cdn_overblocks(self.base)
        self.assertEqual(removed, len(self.overblocks))
        for _, rule in self.overblocks:
            self.assertNotIn(rule, result)
        for marker in self.markers:
            self.assertTrue(any(marker in line.replace(chr(92), "") for line in result))
        self.assertIn("DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT", result)
        self.assertEqual(remove_douyin_content_cdn_overblocks(result), (result, 0))

    def test_handles_partial_inventory_but_fails_duplicate_or_unknown_origin_rules(self):
        from apply_local_overrides import remove_douyin_content_cdn_overblocks
        partial = [line for line in self.base if line != self.overblocks[0][1]]
        partial_result, partial_removed = remove_douyin_content_cdn_overblocks(partial)
        self.assertEqual(partial_removed, len(self.overblocks) - 1)
        self.assertNotIn(self.overblocks[1][1], partial_result)

        duplicate = self.base[:self.base.index("[Rewrite]")] + [self.overblocks[0][1]] + self.base[self.base.index("[Rewrite]"): ]
        with self.assertRaisesRegex(ValueError, "duplicate Douyin content CDN"):
            remove_douyin_content_cdn_overblocks(duplicate)

        unknown_rule = self.overblocks[2][1].replace(r"p\d", "p9")
        unknown = [unknown_rule if line == self.overblocks[2][1] else line for line in self.base]
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_douyin_content_cdn_overblocks(unknown)

    def test_preserves_original_overblocks_when_retired_source_removed_required_path_guards(self):
        from apply_local_overrides import remove_douyin_content_cdn_overblocks
        fixture = [line for line in self.base if not any(marker in line.replace(chr(92), "") for marker in self.markers)]
        result, removed = remove_douyin_content_cdn_overblocks(fixture)
        self.assertEqual(removed, 0)
        self.assertEqual(result, fixture)

    def test_current_fmz_source_inventory_is_supported(self):
        from apply_local_overrides import DOUYIN_CONTENT_CDN_OVERBLOCKS, remove_douyin_content_cdn_overblocks
        current_rules = [
            DOUYIN_CONTENT_CDN_OVERBLOCKS[0][1],
            DOUYIN_CONTENT_CDN_OVERBLOCKS[1][1],
            DOUYIN_CONTENT_CDN_OVERBLOCKS[2][1],
            DOUYIN_CONTENT_CDN_OVERBLOCKS[3][1],
        ]
        fixture = ["[Rule]", *current_rules[:2], "[Rewrite]", *current_rules[2:],
                   *[line for line in self.base if line.startswith("request if") and "origin" not in line],
                   "[Script]", "[MITM]"]
        result, removed = remove_douyin_content_cdn_overblocks(fixture)
        self.assertEqual(removed, 4)
        for rule in current_rules:
            self.assertNotIn(rule, result)

    def test_removes_double_escaped_equivalent_origin_overblocks(self):
        from apply_local_overrides import remove_douyin_content_cdn_overblocks
        doubled = [
            r"request if ${url} ~= /^https?:\\/\\/p(b)?\\d\\.pstatp\\.com\\/origin/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/p\\d\\.pstatp\\.com\\/origin/i then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/pb\\d\\.pstatp\\.com\\/origin/i then reject(404)",
        ]
        fixture = ["[Rule]", self.overblocks[0][1], self.overblocks[1][1],
                   "[Rewrite]", *doubled,
                   *[line for line in self.base if line.startswith("request if") and "origin" not in line],
                   "[Script]", "[MITM]"]
        result, removed = remove_douyin_content_cdn_overblocks(fixture)
        self.assertEqual(removed, 5)
        for rule in doubled:
            self.assertNotIn(rule, result)
        for marker in self.markers:
            self.assertTrue(any(marker in line.replace(chr(92), "") for line in result))

    def test_removes_exact_unescaped_pstatp_hostname_overblock_variants(self):
        from apply_local_overrides import remove_douyin_content_cdn_overblocks
        unescaped_dot = [
            r"request if ${url} ~= /^https?:\/\/p(b)?\d\.pstatp\.com\/origin/ then reject(404)",
            r"request if ${url} ~= /^https?:\/\/p\d\.pstatp\.com\/origin/i then reject(404)",
            r"request if ${url} ~= /^https?:\/\/pb\d\.pstatp\.com\/origin/i then reject(404)",
        ]
        unescaped_dot = [rule.replace(r"pstatp\.com", "pstatp.com") for rule in unescaped_dot]
        fixture = ["[Rule]", self.overblocks[0][1], self.overblocks[1][1],
                   "[Rewrite]", *unescaped_dot,
                   *[line for line in self.base if line.startswith("request if") and "origin" not in line],
                   "[Script]", "[MITM]"]
        result, removed = remove_douyin_content_cdn_overblocks(fixture)
        self.assertEqual(removed, 5)
        for rule in unescaped_dot:
            self.assertNotIn(rule, result)
        for marker in self.markers:
            self.assertTrue(any(marker in line.replace(chr(92), "") for line in result))

    def test_checked_in_plugin_snapshot_keeps_ad_paths_without_content_cdn_overblocks(self):
        from pathlib import Path
        from apply_local_overrides import DOUYIN_CONTENT_CDN_OVERBLOCKS, DOUYIN_CDN_REQUIRED_AD_PATH_MARKERS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for _, rule in DOUYIN_CONTENT_CDN_OVERBLOCKS:
            self.assertNotIn(rule, plugin)
        normalized = plugin.replace(chr(92), "")
        for marker in DOUYIN_CDN_REQUIRED_AD_PATH_MARKERS:
            self.assertIn(marker, normalized)

class DouyinNonAdServiceHostSafetyTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import DOUYIN_NON_AD_SERVICE_HOST_BLOCKS, DOUYIN_AD_HOST_GUARD
        self.targets = list(DOUYIN_NON_AD_SERVICE_HOST_BLOCKS)
        self.ad_guard = DOUYIN_AD_HOST_GUARD
        self.base = ["[Rule]", *self.targets, self.ad_guard, "DOMAIN,unrelated.example,REJECT",
                     "[Rewrite]", "^https://example.com/ad reject", "[MITM]"]

    def test_removes_only_non_ad_service_host_blocks_and_keeps_pangle_ad_guard(self):
        from apply_local_overrides import remove_douyin_non_ad_service_host_blocks
        result, removed = remove_douyin_non_ad_service_host_blocks(self.base)
        self.assertEqual(removed, 4)
        for rule in self.targets:
            self.assertNotIn(rule, result)
        self.assertEqual(result.count(self.ad_guard), 1)
        self.assertIn("DOMAIN,unrelated.example,REJECT", result)
        self.assertEqual(remove_douyin_non_ad_service_host_blocks(result), (result, 0))

    def test_fails_closed_on_partial_duplicate_or_changed_service_host_rules(self):
        from apply_local_overrides import remove_douyin_non_ad_service_host_blocks
        partial = [line for line in self.base if line != self.targets[0]]
        with self.assertRaisesRegex(ValueError, "inventory is partial"):
            remove_douyin_non_ad_service_host_blocks(partial)
        duplicate = self.base[:self.base.index(self.ad_guard)] + [self.targets[0]] + self.base[self.base.index(self.ad_guard):]
        with self.assertRaisesRegex(ValueError, "duplicate Douyin non-ad service"):
            remove_douyin_non_ad_service_host_blocks(duplicate)
        changed = [line.replace(",REJECT", ",DIRECT") if line == self.targets[0] else line for line in self.base]
        with self.assertRaisesRegex(ValueError, "rule changed"):
            remove_douyin_non_ad_service_host_blocks(changed)

    def test_checked_in_plugin_snapshot_allows_service_hosts_and_keeps_ad_guard(self):
        from pathlib import Path
        from apply_local_overrides import DOUYIN_NON_AD_SERVICE_HOST_BLOCKS, DOUYIN_AD_HOST_GUARD
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for rule in DOUYIN_NON_AD_SERVICE_HOST_BLOCKS:
            self.assertNotIn(rule, plugin)
        self.assertEqual(plugin.count(DOUYIN_AD_HOST_GUARD), 1)

class BilibiliCoreServiceScopeTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import BILIBILI_CORE_SERVICE_OVERBLOCKS, BILIBILI_AD_HOST_GUARDS
        self.targets = list(BILIBILI_CORE_SERVICE_OVERBLOCKS)
        self.ad_guards = list(BILIBILI_AD_HOST_GUARDS)
        self.base = ["[Rule]", *[rule for section, rule in self.targets if section == "Rule"],
                     *self.ad_guards, "DOMAIN,unrelated.example,REJECT", "[Rewrite]",
                     *[rule for section, rule in self.targets if section == "Rewrite"],
                     "response if ${url} ~= /^https?:\\/\\/app\\.bilibili\\.com\\/x\\/v2\\/splash\\/show/ then response.json.jq(\".\")",
                     "response if ${url} ~= /^https?:\\/\\/app\\.bilibili\\.com\\/x\\/v2\\/feed\\/index/ then response.json.jq(\".\")",
                     "^https?:\\/\\/api\\.bilibili\\.com\\/pgc\\/activity\\/deliver reject-dict",
                     "[Script]", "[MITM]"]

    def test_removes_only_core_service_overblocks_and_keeps_bili_ad_paths(self):
        from apply_local_overrides import remove_bilibili_core_service_overblocks
        result, removed = remove_bilibili_core_service_overblocks(self.base)
        self.assertEqual(removed, 7)
        for _, rule in self.targets:
            self.assertNotIn(rule, result)
        for guard in self.ad_guards:
            self.assertEqual(result.count(guard), 1)
        self.assertIn("DOMAIN,unrelated.example,REJECT", result)
        self.assertEqual(remove_bilibili_core_service_overblocks(result), (result, 0))

    def test_preserves_partial_inventory_but_fails_on_duplicate_or_changed_core_service_rows(self):
        from apply_local_overrides import remove_bilibili_core_service_overblocks
        partial = [line for line in self.base if line != self.targets[0][1]]
        self.assertEqual(remove_bilibili_core_service_overblocks(partial), (partial, 0))
        rule_index = self.base.index(self.ad_guards[0])
        duplicate = self.base[:rule_index] + [self.targets[0][1]] + self.base[rule_index:]
        with self.assertRaisesRegex(ValueError, "duplicate Bilibili core-service"):
            remove_bilibili_core_service_overblocks(duplicate)
        changed = [line.replace(",REJECT", ",DIRECT") if line == self.targets[0][1] else line for line in self.base]
        with self.assertRaisesRegex(ValueError, "API host rule changed"):
            remove_bilibili_core_service_overblocks(changed)

    def test_checked_in_plugin_snapshot_allows_core_services_and_keeps_ad_rules(self):
        from pathlib import Path
        from apply_local_overrides import BILIBILI_CORE_SERVICE_OVERBLOCKS, BILIBILI_AD_HOST_GUARDS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for _, rule in BILIBILI_CORE_SERVICE_OVERBLOCKS:
            self.assertNotIn(rule, plugin)
        for guard in BILIBILI_AD_HOST_GUARDS:
            self.assertEqual(plugin.count(guard), 1)

class BilibiliNonAdFeatureScopeTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import BILIBILI_NON_AD_FEATURE_RULES, BILIBILI_NON_AD_FEATURE_REPLACEMENTS, BILIBILI_AD_PATH_MARKERS
        self.remove_rules = list(BILIBILI_NON_AD_FEATURE_RULES)
        self.replacements = list(BILIBILI_NON_AD_FEATURE_REPLACEMENTS)
        self.markers = list(BILIBILI_AD_PATH_MARKERS)
        self.base = ["[Rule]", "DOMAIN-SUFFIX,ad.bilibili.com,REJECT", "DOMAIN-SUFFIX,adcommon.bilibili.com,REJECT",
                     "[Rewrite]", *self.remove_rules, *[old for old, _ in self.replacements],
                     "response if ${url} ~= /^https?:\\/\\/app\\.bilibili\\.com\\/x\\/v2\\/splash\\/show/ then response.json.jq(\".\")",
                     "response if ${url} ~= /^https?:\\/\\/app\\.bilibili\\.com\\/x\\/v2\\/feed\\/index/ then response.json.jq(\".\")",
                     "^https?:\\/\\/api\\.bilibili\\.com\\/pgc\\/activity\\/deliver reject-dict",
                     "[Script]", "[MITM]"]

    def test_removes_non_ad_mutations_and_keeps_ad_filtering(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        result, changed = normalize_bilibili_non_ad_feature_overrides(self.base)
        self.assertEqual(changed, len(self.remove_rules) + len(self.replacements))
        for rule in self.remove_rules:
            self.assertNotIn(rule, result)
        for _, new in self.replacements:
            self.assertEqual(result.count(new), 1)
        normalized = "\n".join(line.replace(chr(92), "") for line in result)
        for marker in self.markers:
            self.assertIn(marker, normalized)
        self.assertEqual(normalize_bilibili_non_ad_feature_overrides(result), (result, 0))

    def test_allows_upstream_pruned_known_non_ad_rows_but_fails_closed_on_duplicates_or_drift(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        partial = [line for line in self.base if line != self.remove_rules[0]]
        result, changed_count = normalize_bilibili_non_ad_feature_overrides(partial)
        self.assertEqual(changed_count, len(self.remove_rules) - 1 + len(self.replacements))
        self.assertNotIn(self.remove_rules[0], result)
        self.assertEqual(normalize_bilibili_non_ad_feature_overrides(result), (result, 0))
        duplicate = self.base[:self.base.index("[Script]")] + [self.remove_rules[0]] + self.base[self.base.index("[Script]"): ]
        with self.assertRaisesRegex(ValueError, "duplicate Bilibili non-ad feature"):
            normalize_bilibili_non_ad_feature_overrides(duplicate)
        changed = [line.replace("9005270400000", "9000000000000") if "due_date" in line else line for line in self.base]
        with self.assertRaisesRegex(ValueError, "rule changed"):
            normalize_bilibili_non_ad_feature_overrides(changed)

    def test_preserves_original_rules_when_retired_source_removes_ad_path_coverage(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        fixture = [line for line in self.base if not any(marker in line.replace(chr(92), "") for marker in self.markers)]
        result, changed = normalize_bilibili_non_ad_feature_overrides(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_removes_combined_teen_mode_mock_and_grpc_status_override(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        combined = r'response if ${url} == "https://grpc.biliapi.net/bilibili.app.interface.v1.Teenagers/ModeStatus" then response.body.mock("text", "AAAAABMKEQgCEgl0ZWVuYWdlcnMgAioA", 200, true) | response.header.set("grpc-status", "0")'
        self.assertIn(combined, self.remove_rules)
        result, _ = normalize_bilibili_non_ad_feature_overrides(self.base)
        self.assertNotIn(combined, result)
        self.assertIn("/x/v2/feed/index", "\n".join(result).replace(chr(92), ""))

    def test_removes_combined_search_default_words_mock_and_grpc_status_override(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        combined = r'response if ${url} == "https://grpc.biliapi.net/bilibili.app.interface.v1.Search/DefaultWords" then response.body.mock("text", "AAAAACEaHeaQnOe0ouinhumikeOAgeeVquWJp+aIlnVw5Li7KAE=", 200, true) | response.header.set("grpc-status", "0")'
        self.assertIn(combined, self.remove_rules)
        result, _ = normalize_bilibili_non_ad_feature_overrides(self.base)
        self.assertNotIn(combined, result)
        self.assertIn("/x/v2/feed/index", "\n".join(result).replace(chr(92), ""))

    def test_removes_native_tracker_configuration_override(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        tracker_rule = r'response if ${url} ~= /^https:\/\/api\.live\.bilibili\.com\/xlive\/open-interface\/v2\/tracker\/conf\?/ then response.json.jq(`.data.domains = ["wss://tracker.chat.bilibili.com"]`)'
        self.assertIn(tracker_rule, self.remove_rules)
        result, _ = normalize_bilibili_non_ad_feature_overrides(self.base)
        self.assertNotIn(tracker_rule, result)
        self.assertIn("/x/v2/feed/index", "\n".join(result).replace(chr(92), ""))

    def test_removes_native_pd_proxy_tracker_stun_override(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        tracker_rule = r'response if ${url} ~= /^https:\/\/api\.bilibili\.com\/x\/pd-proxy\/tracker\?/ then response.json.jq(`.data[][]? = "stun.chat.bilibili.com:3478"`)'
        self.assertIn(tracker_rule, self.remove_rules)
        result, _ = normalize_bilibili_non_ad_feature_overrides(self.base)
        self.assertNotIn(tracker_rule, result)
        self.assertIn("/x/v2/feed/index", "\n".join(result).replace(chr(92), ""))

    def test_allows_upstream_pruning_of_the_playback_replacement_pair(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        old, new = self.replacements[0]
        fixture = [line for line in self.base if line != old and line != new]
        result, changed = normalize_bilibili_non_ad_feature_overrides(fixture)
        self.assertEqual(changed, len(self.remove_rules) + len(self.replacements) - 1)
        self.assertNotIn(old, result)
        self.assertNotIn(new, result)
        self.assertIn("/x/v2/feed/index", "\n".join(result).replace(chr(92), ""))

    def test_narrows_playback_mock_without_the_non_ad_playpause_endpoint(self):
        from apply_local_overrides import normalize_bilibili_non_ad_feature_overrides
        result, changed = normalize_bilibili_non_ad_feature_overrides(self.base)
        self.assertEqual(changed, len(self.remove_rules) + len(self.replacements))
        for old, new in self.replacements:
            self.assertIn(old, self.base)
            self.assertNotIn(old, result)
            self.assertEqual(result.count(new), 1)

    def test_checked_in_plugin_has_no_vip_paywall_or_teen_mode_bypass(self):
        from pathlib import Path
        from apply_local_overrides import BILIBILI_NON_AD_FEATURE_RULES, BILIBILI_NON_AD_FEATURE_REPLACEMENTS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for rule in BILIBILI_NON_AD_FEATURE_RULES:
            self.assertNotIn(rule, plugin)
        for old, new in BILIBILI_NON_AD_FEATURE_REPLACEMENTS:
            self.assertNotIn(old, plugin)
            self.assertLessEqual(plugin.count(new), 1)
        self.assertNotIn("due_date: 9005270400000", plugin)
        self.assertNotIn("del(.data.payment)", plugin)
        self.assertNotIn("Teenagers\\/ModeStatus", plugin)
        self.assertIn("/x/v2/feed/index", plugin.replace(chr(92), ""))

class DouyinHongguoBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.base = r"""#!name=Douyin-Hongguo-test
[Rule]
DOMAIN,webcast-open.douyin.com,REJECT
DOMAIN-KEYWORD,minigame,REJECT
DOMAIN-SUFFIX,dig.bdurl.net,REJECT
DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT
DOMAIN-SUFFIX,pglstatp-toutiao.com,REJECT
DOMAIN-KEYWORD,ads0-normal-,REJECT
DOMAIN-KEYWORD,ads5-normal-,REJECT
[Rewrite]
^https?:\/\/webcast-open\.douyin\.com\/webcast\/openapi\/feed\/ reject-dict
request if ${url} ~= /^https:\/\/webcast-open\.douyin\.com\/webcast\/openapi\/feed\/\?/ then reject_dict(200)
response if ${url} ~= /^https?:\/\/webcast-open\.douyin\.com\/webcast\/openapi\/feed\//i then response.body.mock("json", "{}", 200)
response if ${url} ~= /^https:\/\/beta-luna\.douyin\.com\/luna\/card\?/ then response.json.replace("card_items[0].is_show", false)
[Script]
[MITM]
hostname = webcast-open.douyin.com, beta-luna.douyin.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com
"""

    def test_removes_only_httpdns_minigame_and_live_feed_blocks(self):
        result = apply(self.base)
        for removed in (
            "DOMAIN,webcast-open.douyin.com,REJECT",
            "DOMAIN-KEYWORD,minigame,REJECT",
            "DOMAIN-SUFFIX,dig.bdurl.net,REJECT",
            "webcast-open.douyin.com",
            "webcast/openapi/feed",
        ):
            self.assertNotIn(removed, result)
        for retained in (
            "DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT",
            "DOMAIN-SUFFIX,pglstatp-toutiao.com,REJECT",
            "DOMAIN-KEYWORD,ads0-normal-,REJECT",
            "DOMAIN-KEYWORD,ads5-normal-,REJECT",
            "beta-luna.douyin.com",
            "creditcard.bankcomm.cn",
            "response.json.replace",
        ):
            self.assertIn(retained, result)
        self.assertEqual(apply(result), result)

    def test_allows_upstream_pruning_and_removes_duplicate_known_unsafe_rules(self):
        missing = self.base.replace("DOMAIN-KEYWORD,minigame,REJECT\n", "")
        missing_result = apply(missing)
        self.assertNotIn("DOMAIN-KEYWORD,minigame,REJECT", missing_result)
        self.assertNotIn("webcast-open.douyin.com", missing_result)

        alias = self.base.replace("DOMAIN-SUFFIX,dig.bdurl.net,REJECT", "DOMAIN,dig.bdurl.net,REJECT")
        alias_result = apply(alias)
        self.assertNotIn("DOMAIN,dig.bdurl.net,REJECT", alias_result)

        duplicate = self.base.replace(
            "DOMAIN-SUFFIX,dig.bdurl.net,REJECT",
            "DOMAIN-SUFFIX,dig.bdurl.net,REJECT\nDOMAIN-SUFFIX,dig.bdurl.net,REJECT",
        )
        duplicate_result = apply(duplicate)
        self.assertNotIn("DOMAIN-SUFFIX,dig.bdurl.net,REJECT", duplicate_result)
        self.assertNotIn("webcast-open.douyin.com", duplicate_result)

    def test_fails_closed_on_drifted_unsafe_rule_inventory(self):
        drifted = self.base.replace(
            "DOMAIN-KEYWORD,minigame,REJECT",
            "DOMAIN-KEYWORD,minigame,REJECT(404)",
        )
        with self.assertRaisesRegex(ValueError, "Douyin/Hongguo safety inventory changed"):
            apply(drifted)

    def test_optional_romeo_live_feed_response_mock_is_removed_but_not_required(self):
        optional = r'response if ${url} ~= /^https?:\/\/webcast-open\.douyin\.com\/webcast\/openapi\/feed\//i then response.body.mock("json", "{}", 200)'
        result = apply(self.base)
        self.assertNotIn(optional, result)
        without_optional = self.base.replace(optional + "\n", "")
        self.assertEqual(apply(without_optional), result)
        duplicated = self.base.replace(optional, optional + "\n" + optional)
        duplicate_result = apply(duplicated)
        self.assertNotIn(optional, duplicate_result)

    def test_fails_closed_on_unknown_live_feed_rule_but_allows_missing_host(self):
        unknown = self.base.replace(
            "DOMAIN,webcast-open.douyin.com,REJECT",
            "DOMAIN,webcast-open.douyin.com,REJECT\nDOMAIN-SUFFIX,webcast-open.douyin.com,REJECT",
        )
        with self.assertRaisesRegex(ValueError, "Douyin/Hongguo safety inventory changed"):
            apply(unknown)
        missing_host = self.base.replace("webcast-open.douyin.com, ", "")
        missing_result = apply(missing_host)
        self.assertNotIn("webcast-open.douyin.com", missing_result)







class KugouJin10RewriteDedupTests(unittest.TestCase):
    def setUp(self):
        self.rules = ["^https?:\\/\\/fx\\.service\\.kugou\\.com\\/mfx-kugoulive\\/ad\\/ reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/ad\\/ reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/ads\\.gateway\\/ reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/v\\d\\/feeds\\/follow_feed_fallback reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/mstc\\/musicsymbol\\/v\\d\\/system\\/profile reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/searchnofocus\\/v\\d\\/search_no_focus_word reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/bubble\\/v\\d\\/song_play reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/singerdiscuss\\/v\\d\\/entrance\\/comment reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/r\\/v\\d\\/general\\/putin\\/midad reject-dict","^https?:\\/\\/gateway(retry)?\\.kugou\\.com\\/ocean\\/v\\d\\/sound\\/banner reject-dict","^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfx-rt-show\\/cdn\\/mo\\/show\\/headline reject-dict","^https?:\\/\\/m1fxgroup\\.kugou\\.com\\/fxsing\\/yqc\\/alongInfo\\/getUserAlongInfo reject-dict","^https?:\\/\\/hwstore\\.kugou\\.com\\/v\\d\\/get_store_data reject-dict","^https?:\\/\\/ep\\.kugou\\.com\\/v\\d\\/album_shop\\/get_entrance_info reject-dict","^https:\\/\\/fx\\.service\\.kugou\\.com\\/mfx-kugoulive\\/ad\\/ reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/ad\\/ reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/ads\\.gateway\\/ reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/v\\d\\/feeds\\/follow_feed_fallback reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/mstc\\/musicsymbol\\/v\\d\\/system\\/profile reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/searchnofocus\\/v\\d\\/search_no_focus_word reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/adp\\/bubble\\/v\\d\\/song_play reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/singerdiscuss\\/v\\d\\/entrance\\/comment reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/r\\/v\\d\\/general\\/putin\\/midad reject-dict","^https:\\/\\/gateway(retry)?\\.kugou\\.com\\/ocean\\/v\\d\\/sound\\/banner reject-dict","^https:\\/\\/gzacshow\\.kugou\\.com\\/mfx-rt-show\\/cdn\\/mo\\/show\\/headline reject-dict","^https:\\/\\/m1fxgroup\\.kugou\\.com\\/fxsing\\/yqc\\/alongInfo\\/getUserAlongInfo reject-dict","^https:\\/\\/hwstore\\.kugou\\.com\\/v\\d\\/get_store_data reject-dict","^https:\\/\\/ep\\.kugou\\.com\\/v\\d\\/album_shop\\/get_entrance_info reject-dict","^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfanxing-home\\/cdn\\/room\\/index\\/list_v reject-dict","^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfanxing-home\\/cdn\\/room\\/index\\/list_v2 reject-dict","^https:\\/\\/jad-api\\.jin10\\.com\\/ad reject-dict","request if ${url} ~= /^https?:\\/\\/jad-api\\.jin10\\.com\\/ad/ then reject(404)","^https:\\/\\/common-open-api\\.jin10\\.com\\/configuration\\/getById\\?id=1493$ reject-dict","^https:\\/\\/search-open-api\\.jin10\\.com\\/search\\/getHotWords$ reject-dict"]
        self.base = ("#!name=Kugou-Jin10-test\n[Rule]\n[Rewrite]\n" +
                     "\n".join(self.rules) +
                     "\n[Script]\n[MITM]\nhostname = gateway.kugou.com, "
                     "gzacshow.kugou.com, jad-api.jin10.com, common-open-api.jin10.com, "
                     "search-open-api.jin10.com, creditcard.bankcomm.cn, "
                     "creditcard.bankcomm.com, creditcardapp.bankcomm.cn, "
                     "creditcardapp.bankcomm.com\n")

    def test_removes_only_redundant_https_subsets_and_unreachable_jin10_response(self):
        result = apply(self.base)
        for rule in self.rules[:14]:
            self.assertIn(rule, result)  # broad HTTP+HTTPS matcher remains
        for rule in self.rules[14:28]:
            self.assertNotIn(rule, result)  # HTTPS-only subset removed
        self.assertNotIn("^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfanxing-home\\/cdn\\/room\\/index\\/list_v reject-dict", result)
        self.assertIn("^https?:\\/\\/gzacshow\\.kugou\\.com\\/mfanxing-home\\/cdn\\/room\\/index\\/list_v2 reject-dict", result)
        self.assertNotIn("^https:\\/\\/jad-api\\.jin10\\.com\\/ad reject-dict", result)
        self.assertIn("request if ${url} ~= /^https?:\\/\\/jad-api\\.jin10\\.com\\/ad/ then reject(404)", result)
        for rule in ["^https:\\/\\/common-open-api\\.jin10\\.com\\/configuration\\/getById\\?id=1493$ reject-dict","^https:\\/\\/search-open-api\\.jin10\\.com\\/search\\/getHotWords$ reject-dict"]:
            self.assertIn(rule, result)
        self.assertEqual(apply(result), result)

    def test_preserves_partial_inventory_and_fails_closed_on_drift(self):
        from apply_local_overrides import remove_kugou_jin10_redundant_rewrites
        missing = self.base.replace(self.rules[14] + "\n", "", 1)
        self.assertEqual(remove_kugou_jin10_redundant_rewrites(missing.splitlines()), (missing.splitlines(), 0))
        drifted = self.base.replace(self.rules[14], self.rules[14].replace("reject-dict", "reject-200"), 1)
        with self.assertRaisesRegex(ValueError, "Kugou/Jin10 rewrite inventory changed"):
            remove_kugou_jin10_redundant_rewrites(drifted.splitlines())



class PeopleAppHomepageAdDedupTests(unittest.TestCase):
    def test_removes_only_the_exact_duplicate_and_is_idempotent(self):
        from apply_local_overrides import PEOPLEAPP_HOME_AD_DUPLICATE_RULES, remove_duplicate_peopleapp_home_ad_rules
        first, duplicate = PEOPLEAPP_HOME_AD_DUPLICATE_RULES
        unrelated = r"request if ${url} ~= /^https?:\\/\\/stat\\.peopleapp\\.com\\// then reject(404)"
        result, removed = remove_duplicate_peopleapp_home_ad_rules([first, duplicate, unrelated])
        self.assertEqual(removed, 1)
        self.assertEqual(result, [first, unrelated])
        result2, removed2 = remove_duplicate_peopleapp_home_ad_rules(result)
        self.assertEqual(removed2, 0)
        self.assertEqual(result2, result)

    def test_preserves_lone_or_unknown_rules_and_fails_closed_on_duplicate(self):
        from apply_local_overrides import PEOPLEAPP_HOME_AD_DUPLICATE_RULES, remove_duplicate_peopleapp_home_ad_rules
        first, duplicate = PEOPLEAPP_HOME_AD_DUPLICATE_RULES
        self.assertEqual(remove_duplicate_peopleapp_home_ad_rules([first]), ([first], 0))
        self.assertEqual(remove_duplicate_peopleapp_home_ad_rules([duplicate]), ([duplicate], 0))
        with self.assertRaisesRegex(ValueError, "duplicate PeopleApp"):
            remove_duplicate_peopleapp_home_ad_rules([first, first, duplicate])
        drifted = duplicate.replace("reject(404)", "reject_dict(200)")
        self.assertEqual(remove_duplicate_peopleapp_home_ad_rules([first, drifted]), ([first, drifted], 0))
        unknown = r"request if ${url} ~= /^https?:\\/\\/app\\.peopleapp\\.com\\/Api\\/\\d+\\/HomeApi\\/(adv|getAdvertImage)/ then reject(403)"
        self.assertEqual(remove_duplicate_peopleapp_home_ad_rules([first, unknown]), ([first, unknown], 0))
        result, removed = remove_duplicate_peopleapp_home_ad_rules([first, duplicate, unknown])
        self.assertEqual(removed, 1)
        self.assertEqual(result, [first, unknown])



class ZhihuRequestShadowRuleCleanupTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import ZHIHU_REQUEST_SHADOW_PAIRS
        self.pairs = ZHIHU_REQUEST_SHADOW_PAIRS
        self.base = (
            "#!name=Zhihu-request-test\n[Rule]\n[Rewrite]\n"
            + "\n".join(item for pair in self.pairs for item in pair[:2])
            + "\n^https?:\\/\\/api\\.zhihu\\.com\\/ad reject-dict\n"
            + "[Script]\n[MITM]\nhostname = api.zhihu.com, zhuanlan.zhihu.com, "
            "zhstatic.zhihu.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )

    def test_removes_only_same_action_https_subsets_and_is_idempotent(self):
        result = apply(self.base)
        for redundant, canonical, _marker in self.pairs:
            self.assertNotIn(redundant, result)
            self.assertEqual(result.count(canonical), 1)
        self.assertIn("ad reject-dict", result)
        self.assertEqual(apply(result), result)

    def test_preserves_missing_cover_and_unknown_but_rejects_duplicates(self):
        from apply_local_overrides import remove_redundant_zhihu_request_rules
        redundant, canonical, _marker = self.pairs[0]
        preserved, removed = remove_redundant_zhihu_request_rules([redundant])
        self.assertEqual(removed, 0)
        self.assertEqual(preserved, [redundant])

        with self.assertRaisesRegex(ValueError, "duplicate Zhihu request blocker"):
            remove_redundant_zhihu_request_rules([redundant, redundant])

        drifted_line = redundant.replace("reject(404)", "reject_dict(200)")
        preserved, _ = remove_redundant_zhihu_request_rules([drifted_line])
        self.assertEqual(preserved, [drifted_line])

        unknown_line = redundant.replace("reject(404)", "reject(403)")
        preserved, removed = remove_redundant_zhihu_request_rules([redundant, canonical, unknown_line])
        self.assertEqual(removed, 1)
        self.assertIn(canonical, preserved)
        self.assertIn(unknown_line, preserved)


class ZhihuMultiActionRewriteConsolidationTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            ZHIHU_ANSWER_DELETE_REWRITE,
            ZHIHU_ANSWER_CARD_REWRITE,
            ZHIHU_ANSWER_COMBINED_REWRITE,
            ZHIHU_TOPSTORY_COMPONENTS_REWRITE,
            ZHIHU_TOPSTORY_RING_REWRITE,
            ZHIHU_TOPSTORY_COMBINED_REWRITE,
        )
        self.original = (
            ZHIHU_ANSWER_DELETE_REWRITE,
            ZHIHU_ANSWER_CARD_REWRITE,
            ZHIHU_TOPSTORY_COMPONENTS_REWRITE,
            ZHIHU_TOPSTORY_RING_REWRITE,
        )
        self.combined = (
            ZHIHU_ANSWER_COMBINED_REWRITE,
            ZHIHU_TOPSTORY_COMBINED_REWRITE,
        )
        self.base = (
            "#!name=Zhihu-test\n[Rule]\n[Rewrite]\n"
            "^https:\\/\\/api\\.zhihu\\.com\\/commercial_api\\/ reject-dict\n"
            + "\n".join(self.original)
            + "\n[Script]\n[MITM]\nhostname = api.zhihu.com, page-info.zhihu.com, "
            "creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )

    def test_coalesces_exact_zhihu_operations_without_changing_matchers_or_other_rules(self):
        result = apply(self.base)
        for rule in self.original:
            self.assertNotIn(rule, result)
        for rule in self.combined:
            self.assertEqual(result.count(rule), 1)
            self.assertIn(rule, result)
        self.assertIn("commercial_api", result)
        self.assertEqual(apply(result), result)

    def test_fails_closed_on_missing_drifted_duplicate_or_unknown_same_matcher_rule(self):
        missing = self.base.replace(self.original[0] + "\n", "", 1)
        with self.assertRaisesRegex(ValueError, "Zhihu multi-action rewrite inventory changed"):
            apply(missing)

        drifted = self.base.replace(self.original[1], self.original[1].replace('!= "card"', '!= "ad"'), 1)
        with self.assertRaisesRegex(ValueError, "Zhihu multi-action rewrite inventory changed"):
            apply(drifted)

        duplicate = self.base.replace(self.original[0], self.original[0] + "\n" + self.original[0], 1)
        with self.assertRaisesRegex(ValueError, "Zhihu multi-action rewrite inventory changed"):
            apply(duplicate)

        unknown = self.base.replace(
            self.original[0],
            self.original[0] + "\n" +
            r"^https:\/\/(api|page-info)(?:\.zhihu)?\.com\/answers\/v\d\/\d+(?:\?.*)?$ response-body-json-jq '.new_field |= empty'",
            1,
        )
        with self.assertRaisesRegex(ValueError, "Zhihu same-matcher response rewrite changed"):
            apply(unknown)






class RRTVNativeAdRewriteTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            RRTV_SOURCE_TRIGGERS,
            RRTV_NON_AD_SOURCE_TRIGGERS,
            RRTV_HOME_AD_SOURCE_TRIGGER,
            RRTV_GETALL_AD_SOURCE_TRIGGER,
            RRTV_HOME_NATIVE_REWRITE,
            RRTV_GETALL_NATIVE_REWRITE,
        )
        self.source = RRTV_SOURCE_TRIGGERS
        self.non_ad = RRTV_NON_AD_SOURCE_TRIGGERS
        self.ad_source = (RRTV_HOME_AD_SOURCE_TRIGGER, RRTV_GETALL_AD_SOURCE_TRIGGER)
        self.native = (RRTV_HOME_NATIVE_REWRITE, RRTV_GETALL_NATIVE_REWRITE)
        self.base = (
            "#!name=rrtv-native-test\n[Argument]\nrfrfuipk_enable = switch,true,false,tag=RRTV\n"
            "[Rewrite]\n^https:\\/\\/unrelated\\.example\\/keep reject\n"
            "[Script]\n" + "\n".join(self.source) +
            "\nresponse if ${url} ~= /^https:\\/\\/example\\.com\\/keep/ then script(\"keep.js\")\n"
            "[MITM]\nhostname = api.rr.tv, example.com, creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )

    def test_replaces_only_two_ad_triggers_with_native_rewrites(self):
        result = apply(self.base)
        for source in self.source:
            self.assertNotIn(source, result)
        for rule in self.native:
            self.assertEqual(result.count(rule), 1)
            self.assertIn("${rfrfuipk_enable} == true", rule)
            self.assertIn("response.json.jq", rule)
            self.assertIn("try", rule)
            self.assertIn("catch $original", rule)
        for source in self.non_ad:
            self.assertNotIn(source, result)
        self.assertIn("rfrfuipk_enable = switch,true,false,tag=RRTV", result)
        self.assertIn('script("keep.js")', result)
        self.assertIn("^https:\\/\\/unrelated\\.example\\/keep reject", result)
        self.assertEqual(apply(result), result)

    def test_current_blockads_plugin_source_variants_are_replaced(self):
        from apply_local_overrides import RRTV_BLOCKADS_SOURCE_TRIGGERS
        current_base = (
            "#!name=rrtv-current-blockads-test\n[Argument]\nrfrfuipk_enable = switch,true,false,tag=RRTV\n"
            "[Rewrite]\n[Script]\n" + "\n".join(RRTV_BLOCKADS_SOURCE_TRIGGERS) +
            "\n[MITM]\nhostname = api.rr.tv, creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )
        result = apply(current_base)
        self.assertNotIn("rrtv_json.js", result)
        for rule in self.native:
            self.assertEqual(result.count(rule), 1)
        self.assertEqual(apply(result), result)

    def test_raw_upstream_source_variants_are_also_replaced(self):
        from apply_local_overrides import RRTV_RAW_SOURCE_TRIGGERS
        raw_base = (
            "#!name=rrtv-raw-native-test\n[Argument]\nrfrfuipk_enable = switch,true,false,tag=RRTV\n"
            "[Rewrite]\n[Script]\n" + "\n".join(RRTV_RAW_SOURCE_TRIGGERS) +
            "\n[MITM]\nhostname = api.rr.tv, creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )
        result = apply(raw_base)
        self.assertNotIn("rrtv_json.js", result)
        for rule in self.native:
            self.assertEqual(result.count(rule), 1)
        self.assertEqual(apply(result), result)

    def test_allows_independently_missing_source_triggers(self):
        partial = self.base.replace(self.non_ad[0] + "\n", "", 1)
        result = apply(partial)
        self.assertEqual(result.count(self.native[0]), 1)
        self.assertEqual(result.count(self.native[1]), 1)
        self.assertEqual(apply(result), result)

        no_home = self.base.replace(self.ad_source[0] + "\n", "", 1)
        no_home_result = apply(no_home)
        self.assertEqual(no_home_result.count(self.native[0]), 0)
        self.assertEqual(no_home_result.count(self.native[1]), 1)

    def test_fails_closed_on_duplicates_mixed_state_and_unknown_matchers(self):
        duplicate = self.base.replace(self.source[0], self.source[0] + "\n" + self.source[0], 1)
        with self.assertRaisesRegex(ValueError, "duplicate RRTV response script trigger"):
            apply(duplicate)

        mixed = self.base.replace("[Script]", self.native[0] + "\n[Script]", 1)
        with self.assertRaisesRegex(ValueError, "mixed RRTV script/native rule state"):
            apply(mixed)

        unknown_script = self.base.replace(
            self.source[0],
            self.source[0] + "\n" +
            r"""response if ${url} ~= /^https:\/\/api\.rr\.tv\/unknown/i then script("rrtv_json.js") with enable=rfrfuipk_enable, requires_body=true""",
            1,
        )
        with self.assertRaisesRegex(ValueError, "unknown RRTV script matcher"):
            apply(unknown_script)

        unknown_rewrite = self.base.replace(
            "[Script]",
            r"""response if ${url} ~= /^https:\/\/api\.rr\.tv\/ad\/getAll/i then response.json.delete("data.unreviewed")""" + "\n[Script]",
            1,
        )
        with self.assertRaisesRegex(ValueError, "unknown RRTV native JSON action"):
            apply(unknown_rewrite)

    def test_checked_in_plugin_snapshot_applies_to_native_ad_only_rules(self):
        from pathlib import Path
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        self.assertNotIn("rrtv_json.js", result)
        for rule in self.native:
            self.assertEqual(result.count(rule), 1)


class ResponseJsonDeleteBatchTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            KUAISHOU_STARTUP_SPLIT_DELETE_REWRITE,
            KUAISHOU_STARTUP_BATCHED_DELETE_REWRITE,
            XIMALAYA_FOOTBALL_SPLIT_DELETE_REWRITE,
            XIMALAYA_FOOTBALL_BATCHED_DELETE_REWRITE,
            XIMALAYA_PLAYPAGE_SPLIT_DELETE_REWRITE,
            XIMALAYA_PLAYPAGE_BATCHED_DELETE_REWRITE,
        )
        self.original = (
            KUAISHOU_STARTUP_SPLIT_DELETE_REWRITE,
            XIMALAYA_FOOTBALL_SPLIT_DELETE_REWRITE,
            XIMALAYA_PLAYPAGE_SPLIT_DELETE_REWRITE,
        )
        self.batched = (
            KUAISHOU_STARTUP_BATCHED_DELETE_REWRITE,
            XIMALAYA_FOOTBALL_BATCHED_DELETE_REWRITE,
            XIMALAYA_PLAYPAGE_BATCHED_DELETE_REWRITE,
        )
        self.base = (
            "#!name=response-delete-batch-test\n[Rule]\n[Rewrite]\n"
            + "\n".join(self.original)
            + "\n^https:\\/\\/unrelated\\.example\\/keep reject\n"
            + "[Script]\n[MITM]\nhostname = apissl.gifshow.com, mobile.ximalaya.com, "
            "mobwsa.ximalaya.com, unrelated.example, creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )

    def test_batches_only_the_exact_delete_operations_and_is_idempotent(self):
        result = apply(self.base)
        for rule in self.original:
            self.assertNotIn(rule, result)
        for rule in self.batched:
            self.assertEqual(result.count(rule), 1)
        self.assertIn("^https:\\/\\/unrelated\\.example\\/keep reject", result)
        self.assertEqual(apply(result), result)

    def test_allows_partial_upstream_output_but_rejects_duplicate_batched_output(self):
        result = apply(self.base)
        duplicate = result.replace(self.batched[0], self.batched[0] + "\n" + self.batched[0], 1)
        with self.assertRaisesRegex(ValueError, "Response JSON delete batch inventory changed"):
            apply(duplicate)

        partial = result.replace(self.batched[1] + "\n", "", 1)
        partial_result = apply(partial)
        self.assertEqual(partial_result.count(self.batched[0]), 1)
        self.assertEqual(partial_result.count(self.batched[1]), 0)
        self.assertEqual(partial_result.count(self.batched[2]), 1)
        self.assertEqual(apply(partial_result), partial_result)

    def test_allows_missing_source_group_but_fails_closed_on_duplicate_or_drift(self):
        missing = self.base.replace(self.original[0] + "\n", "", 1)
        missing_result = apply(missing)
        self.assertEqual(missing_result.count(self.batched[0]), 0)
        self.assertEqual(missing_result.count(self.batched[1]), 1)
        self.assertEqual(missing_result.count(self.batched[2]), 1)

        duplicate = self.base.replace(self.original[1], self.original[1] + "\n" + self.original[1], 1)
        with self.assertRaisesRegex(ValueError, "Response JSON delete batch inventory changed"):
            apply(duplicate)

        drifted_rule = self.original[2].replace("defaultResource", "default_resource")
        drifted = self.base.replace(self.original[2], drifted_rule, 1)
        drifted_result = apply(drifted)
        self.assertIn(drifted_rule, drifted_result)
        self.assertNotIn(self.batched[2], drifted_result)
        self.assertEqual(drifted_result.count(self.batched[0]), 1)
        self.assertEqual(drifted_result.count(self.batched[1]), 1)

    def test_fails_closed_on_unknown_same_matcher_response_action(self):
        unknown = self.base.replace(
            self.original[0],
            self.original[0] + "\n" +
            r"""response if ${url} ~= /^https:\/\/(apissl|az2-api(-js|-idc)?)\.(gifshow|ksapisrv)\.com\/rest\/system\/startup\?/ then response.json.delete("newAdField")""",
            1,
        )
        with self.assertRaisesRegex(ValueError, "Same-matcher response JSON delete changed"):
            apply(unknown)


class XimalayaHomepageJsonConsolidationTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            XIMALAYA_HOME_DELETE_REWRITE,
            XIMALAYA_HOME_ENTRANCE_REWRITE,
            XIMALAYA_HOME_COMBINED_REWRITE,
        )
        self.original = (XIMALAYA_HOME_DELETE_REWRITE, XIMALAYA_HOME_ENTRANCE_REWRITE)
        self.combined = XIMALAYA_HOME_COMBINED_REWRITE
        self.base = (
            "#!name=Ximalaya-test\n[Rule]\n[Rewrite]\n"
            + "\n".join(self.original)
            + "\n[Script]\n[MITM]\nhostname = mobile.ximalaya.com, "
            "mobilehera.ximalaya.com, mobwsa.ximalaya.com, "
            "creditcard.bankcomm.cn, creditcard.bankcomm.com, "
            "creditcardapp.bankcomm.cn, creditcardapp.bankcomm.com\n"
        )

    def test_combines_exact_homepage_transforms_and_preserves_other_sections(self):
        result = apply(self.base)
        for rule in self.original:
            self.assertNotIn(rule, result)
        self.assertEqual(result.count(self.combined), 1)
        self.assertIn(self.combined, result)
        self.assertIn("[Rule]", result)
        self.assertIn("[Script]", result)
        self.assertIn("creditcard.bankcomm.cn", result)
        self.assertEqual(apply(result), result)

    def test_fails_closed_on_missing_duplicate_drift_or_unknown_homepage_action(self):
        missing = self.base.replace(self.original[0] + "\n", "", 1)
        with self.assertRaisesRegex(ValueError, "Ximalaya homepage rewrite inventory changed"):
            apply(missing)

        drifted = self.base.replace(self.original[1], self.original[1].replace("全部服务", "VIP"), 1)
        with self.assertRaisesRegex(ValueError, "Ximalaya homepage rewrite inventory changed"):
            apply(drifted)

        duplicate = self.base.replace(self.original[0], self.original[0] + "\n" + self.original[0], 1)
        with self.assertRaisesRegex(ValueError, "Ximalaya homepage rewrite inventory changed"):
            apply(duplicate)

        unknown = self.base.replace(
            self.original[0],
            self.original[0] + "\n" +
            r"""response if ${url} ~= /^https:\/\/(mobile|mobilehera|mobwsa)\.ximalaya\.com\/mobile-user\/v\d\/homePage\// then response.json.jq(\`.newField = null\`)""",
            1,
        )
        with self.assertRaisesRegex(ValueError, "Ximalaya homepage response rewrite changed"):
            apply(unknown)






class WeChatUnblockScriptConsolidationTests(unittest.TestCase):
    def test_removes_only_exact_zpiglet_duplicate_and_preserves_rucu6_variant(self):
        from apply_local_overrides import (
            WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
            WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER,
            WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER,
            consolidate_wechat_unblock_url_scripts,
        )
        unrelated = 'response if ${url} ~= /^https:\\/\\/example\\.com/ then script("https://example.invalid/keep.js")'
        fixture = ["[Script]", WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER,
                   WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER, WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER,
                   unrelated, "[MITM]"]
        result, removed = consolidate_wechat_unblock_url_scripts(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER, result)
        self.assertEqual(result.count(WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER), 1)
        self.assertEqual(result.count(WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER), 1)
        self.assertIn(unrelated, result)
        result2, removed2 = consolidate_wechat_unblock_url_scripts(result)
        self.assertEqual((result2, removed2), (result, 0))

    def test_removes_exact_duplicate_with_loon_variable_interpolation(self):
        from apply_local_overrides import (
            WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
            WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER,
            WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER,
            consolidate_wechat_unblock_url_scripts,
        )
        interpolated = WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER.replace(
            "enable=lmjpxmvi_enable", "enable=${lmjpxmvi_enable}"
        )
        fixture = ["[Script]", WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
                   interpolated, WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER]
        result, removed = consolidate_wechat_unblock_url_scripts(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(interpolated, result)
        self.assertIn(WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER, result)
        self.assertIn(WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER, result)

    def test_preserves_already_consolidated_or_absent_inventory(self):
        from apply_local_overrides import (
            WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
            WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER,
            consolidate_wechat_unblock_url_scripts,
        )
        clean = ["[Script]", WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
                 WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER]
        self.assertEqual(consolidate_wechat_unblock_url_scripts(clean), (clean, 0))
        absent = ["[Script]", "[MITM]"]
        self.assertEqual(consolidate_wechat_unblock_url_scripts(absent), (absent, 0))

    def test_fails_closed_on_duplicates_missing_or_drifted_triggers(self):
        from apply_local_overrides import (
            WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
            WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER,
            WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER,
            consolidate_wechat_unblock_url_scripts,
        )
        with self.assertRaisesRegex(ValueError, "duplicate WeChat"):
            consolidate_wechat_unblock_url_scripts(
                ["[Script]", WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
                 WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER]
            )
        with self.assertRaisesRegex(ValueError, "inventory incomplete"):
            consolidate_wechat_unblock_url_scripts(
                ["[Script]", WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
                 WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER]
            )
        drifted = WECHAT_UNBLOCK_URL_REDUNDANT_TRIGGER.replace("requires_body=true", "requires_body=false")
        with self.assertRaisesRegex(ValueError, "trigger changed"):
            consolidate_wechat_unblock_url_scripts(
                ["[Script]", WECHAT_UNBLOCK_URL_CANONICAL_TRIGGER,
                 WECHAT_UNBLOCK_URL_DISTINCT_TRIGGER, drifted]
            )



class JingdongCoreServiceDomainScopeTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import JD_CORE_SERVICE_BLOCKS
        self.targets = list(JD_CORE_SERVICE_BLOCKS.values())
        self.base = ["[Rule]", *self.targets, "DOMAIN,unrelated.example,REJECT",
                     "[Rewrite]", "^https://example.com/ad reject", "[MITM]"]

    def test_removes_only_three_known_core_service_host_blocks_and_is_idempotent(self):
        from apply_local_overrides import remove_jd_core_service_domain_blocks
        result, removed = remove_jd_core_service_domain_blocks(self.base)
        self.assertEqual(removed, 3)
        for rule in self.targets:
            self.assertNotIn(rule, result)
        self.assertIn("DOMAIN,unrelated.example,REJECT", result)
        self.assertIn("^https://example.com/ad reject", result)
        self.assertEqual(remove_jd_core_service_domain_blocks(result), (result, 0))

    def test_accepts_partial_retired_source_inventory_but_rejects_duplicate_or_changed_rows(self):
        from apply_local_overrides import remove_jd_core_service_domain_blocks
        partial, removed = remove_jd_core_service_domain_blocks(["[Rule]", *self.targets[:-1]])
        self.assertEqual(removed, 2)
        self.assertEqual(partial, ["[Rule]"])
        duplicate = ["[Rule]", *self.targets, self.targets[0]]
        with self.assertRaisesRegex(ValueError, "duplicate JD core service"):
            remove_jd_core_service_domain_blocks(duplicate)
        drifted = [line.replace(",REJECT", ",DIRECT") if line == self.targets[0] else line for line in self.base]
        with self.assertRaisesRegex(ValueError, "rule changed"):
            remove_jd_core_service_domain_blocks(drifted)

    def test_preserves_distinct_jd_domain_keyword_rule_while_removing_exact_host_overblocks(self):
        from apply_local_overrides import remove_jd_core_service_domain_blocks
        keyword_rule = "DOMAIN-KEYWORD,mapi.m.jd.com,REJECT"
        result, removed = remove_jd_core_service_domain_blocks(
            ["[Rule]", *self.targets, keyword_rule, "DOMAIN,unrelated.example,REJECT"]
        )
        self.assertEqual(removed, 3)
        self.assertIn(keyword_rule, result)
        self.assertIn("DOMAIN,unrelated.example,REJECT", result)
        self.assertEqual(remove_jd_core_service_domain_blocks(result), (result, 0))

    def test_checked_in_plugin_snapshot_does_not_block_core_jd_hosts(self):
        from pathlib import Path
        from apply_local_overrides import JD_CORE_SERVICE_BLOCKS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for rule in JD_CORE_SERVICE_BLOCKS.values():
            self.assertNotIn(rule, plugin)

class PinduoduoImageCdnScopeTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import PDD_IMAGE_CDN_BROAD_BLOCK, PDD_IMAGE_CDN_AD_PATH_RULES
        self.broad = PDD_IMAGE_CDN_BROAD_BLOCK
        self.paths = list(PDD_IMAGE_CDN_AD_PATH_RULES)
        self.base = [
            "[Rule]", self.broad, "DOMAIN,unrelated.example,REJECT",
            "[Rewrite]", *self.paths, "[Script]",
            "[MITM]", "hostname = images.pinduoduo.com, api.pinduoduo.com",
        ]

    def test_checked_in_plugin_snapshot_keeps_product_image_cdn_and_only_ad_path_blocks(self):
        from pathlib import Path
        from apply_local_overrides import (
            PDD_IMAGE_CDN_HOST, PDD_IMAGE_CDN_BROAD_BLOCK, PDD_IMAGE_CDN_AD_PATH_RULES,
            PDD_IMAGE_CDN_LEGACY_AD_PATH_RULES,
        )
        from optimize_cross_app_triggers import PDD_RULE
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        self.assertNotIn(PDD_IMAGE_CDN_BROAD_BLOCK, plugin)
        self.assertNotIn("DOMAIN-SUFFIX," + PDD_IMAGE_CDN_HOST + ",REJECT", plugin)
        self.assertNotIn("DOMAIN-KEYWORD," + PDD_IMAGE_CDN_HOST + ",REJECT", plugin)
        path_counts = [plugin.count(rule) for rule in PDD_IMAGE_CDN_AD_PATH_RULES]
        legacy_combined_count = plugin.count(PDD_IMAGE_CDN_LEGACY_AD_PATH_RULES[0])
        legacy_broad_count = plugin.count(PDD_IMAGE_CDN_LEGACY_AD_PATH_RULES[1])
        self.assertEqual(path_counts, [0, 0])
        self.assertEqual(legacy_combined_count, 0)
        self.assertEqual(plugin.count(PDD_RULE), 1)
        self.assertEqual(legacy_broad_count, 0)
        mitm = plugin.split("[MITM]", 1)[1]
        self.assertIn(PDD_IMAGE_CDN_HOST, mitm)

    def test_mitm_only_image_cdn_host_without_broad_rule_is_a_noop(self):
        from apply_local_overrides import scope_pdd_image_cdn_ad_rules
        fixture = ["[Rewrite]", "[MITM]", "hostname = images.pinduoduo.com"]
        result, removed = scope_pdd_image_cdn_ad_rules(fixture)
        self.assertEqual((result, removed), (fixture, 0))

    def test_partial_ad_path_inventory_without_broad_reject_is_a_noop(self):
        from apply_local_overrides import PDD_IMAGE_CDN_AD_PATH_RULES, scope_pdd_image_cdn_ad_rules
        fixture = ["[Rewrite]", PDD_IMAGE_CDN_AD_PATH_RULES[0], "[MITM]", "hostname = images.pinduoduo.com"]
        result, removed = scope_pdd_image_cdn_ad_rules(fixture)
        self.assertEqual((result, removed), (fixture, 0))

    def test_removes_only_broad_image_cdn_block_and_keeps_ad_paths_and_mitm(self):
        from apply_local_overrides import scope_pdd_image_cdn_ad_rules
        result, removed = scope_pdd_image_cdn_ad_rules(self.base)
        self.assertEqual(removed, 1)
        rule_section = result[result.index("[Rule]") + 1:result.index("[Rewrite]")]
        self.assertNotIn(self.broad, rule_section)
        self.assertIn("DOMAIN,unrelated.example,REJECT", rule_section)
        for rule in self.paths:
            self.assertEqual(result.count(rule), 1)
        self.assertIn("images.pinduoduo.com", result[result.index("[MITM]") + 1])
        result2, removed2 = scope_pdd_image_cdn_ad_rules(result)
        self.assertEqual((result2, removed2), (result, 0))

    def test_missing_scoped_rule_is_restored_from_reviewed_upstream_pair(self):
        from apply_local_overrides import scope_pdd_image_cdn_ad_rules
        missing_path = [line for line in self.base if line != self.paths[0]]
        result, removed = scope_pdd_image_cdn_ad_rules(missing_path)
        self.assertEqual(removed, 1)
        for rule in self.paths:
            self.assertIn(rule, result)
        self.assertNotIn(self.broad, result)

    def test_requires_existing_mitm_before_removing_broad_block(self):
        from apply_local_overrides import scope_pdd_image_cdn_ad_rules
        missing_mitm = [line.replace("images.pinduoduo.com, ", "") for line in self.base]
        with self.assertRaisesRegex(ValueError, "requires its existing MITM"):
            scope_pdd_image_cdn_ad_rules(missing_mitm)

    def test_rejects_unknown_pdd_image_rewrite_when_broad_block_exists(self):
        from apply_local_overrides import scope_pdd_image_cdn_ad_rules
        unknown = r"request if ${url} ~= /^https?:\/\/images\.pinduoduo\.com\/unknown-ad\// then reject(200)"
        fixture = ["[Rule]", self.broad, "[Rewrite]", *self.paths, unknown,
                   "[MITM]", "hostname = images.pinduoduo.com"]
        with self.assertRaisesRegex(ValueError, "ad-path Rewrite inventory changed"):
            scope_pdd_image_cdn_ad_rules(fixture)

    def test_rejects_duplicate_or_changed_host_wide_domain_rules(self):
        from apply_local_overrides import scope_pdd_image_cdn_ad_rules
        duplicate = ["[Rule]", self.broad, self.broad, "[Rewrite]", *self.paths,
                    "[MITM]", "hostname = images.pinduoduo.com"]
        with self.assertRaisesRegex(ValueError, "duplicate PDD images CDN broad"):
            scope_pdd_image_cdn_ad_rules(duplicate)
        variant = [line.replace(self.broad, "DOMAIN-SUFFIX,images.pinduoduo.com,REJECT") for line in self.base]
        with self.assertRaisesRegex(ValueError, "domain rule changed"):
            scope_pdd_image_cdn_ad_rules(variant)

class PinduoduoOrderEndpointSafetyTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import PDD_ORDER_ENDPOINT_BLOCKS_TO_PRESERVE
        self.targets = PDD_ORDER_ENDPOINT_BLOCKS_TO_PRESERVE
        self.recommendation = (
            r"^https?:\\/\\/api\\.pinduoduo\\.com\\/api\\/caterham\\/v3\\/query\\/my_order_group reject-dict"
        )
        self.shipping_cleanup = (
            r"response if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com\\/order\\//i "
            r"then response.json.delete([\"marketing_banner_vo\", \"shipping.banner_above_recommend\"])"
        )
        self.order_growth_cleanup = (
            r"response if ${url} ~= /^https:\\/\\/api\\.pinduoduo\\.com\\/api\\/aristotle\\/order_list_v4\\?/i "
            r"then response.json.jq(\".orders |= map(.order_buttons |= map(del(.order_growth_tip)))\")"
        )

    def test_removes_known_order_request_variants_and_preserves_ad_field_cleanup(self):
        from apply_local_overrides import remove_pdd_order_endpoint_blocks
        fixture = ["[Rewrite]", *self.targets, self.recommendation,
                   self.shipping_cleanup, self.order_growth_cleanup, "[Script]"]
        result, removed = remove_pdd_order_endpoint_blocks(fixture)
        self.assertEqual(removed, len(self.targets))
        for item in self.targets:
            self.assertNotIn(item, result)
        self.assertIn(self.recommendation, result)
        self.assertIn(self.shipping_cleanup, result)
        self.assertIn(self.order_growth_cleanup, result)
        result2, removed2 = remove_pdd_order_endpoint_blocks(result)
        self.assertEqual((result2, removed2), (result, 0))

    def test_allows_upstream_pruning_and_duplicate_known_order_rules_but_rejects_drift(self):
        from apply_local_overrides import remove_pdd_order_endpoint_blocks
        missing = ["[Rewrite]", *self.targets[:-1]]
        result, removed = remove_pdd_order_endpoint_blocks(missing)
        self.assertEqual(removed, len(self.targets) - 1)
        self.assertEqual(result, ["[Rewrite]"])

        duplicate = ["[Rewrite]", *self.targets, self.targets[0]]
        result, removed = remove_pdd_order_endpoint_blocks(duplicate)
        self.assertEqual(removed, len(self.targets) + 1)
        self.assertEqual(result, ["[Rewrite]"])

        drifted = self.targets[0].replace("reject_dict(200)", "reject(404)")
        with self.assertRaisesRegex(ValueError, "rule changed"):
            remove_pdd_order_endpoint_blocks(["[Rewrite]", *self.targets[1:], drifted])


class TuhuDuplicateResponseScriptTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            TUHU_SCRIPT_CANONICAL_TRIGGERS, TUHU_SCRIPT_LEGACY_TRIGGERS,
        )
        self.canonical = TUHU_SCRIPT_CANONICAL_TRIGGERS
        self.legacy = TUHU_SCRIPT_LEGACY_TRIGGERS
        self.unrelated = r'response if ${url} ~= /^https?:\\/\\/example\\.com\\/api/ then script("https://example.invalid/keep.js")'
        self.fixture = [
            "[Script]", *self.legacy, *self.canonical, self.unrelated,
            "[Rewrite]", "^https?:\\\\/\\\\/gateway\\\\.tuhu\\\\.cn\\\\/unrelated reject(404)",
            "[MITM]", "hostname = gateway.tuhu.cn, unrelated.example",
        ]

    def test_removes_three_duplicate_legacy_triggers_and_keeps_case_insensitive_canonical(self):
        from apply_local_overrides import remove_duplicate_tuhu_scripts
        result, removed = remove_duplicate_tuhu_scripts(self.fixture)
        self.assertEqual(removed, 3)
        for item in self.legacy:
            self.assertNotIn(item, result)
        for item in self.canonical:
            self.assertEqual(result.count(item), 1)
        self.assertIn(self.unrelated, result)
        self.assertIn("^https?:\\\\/\\\\/gateway\\\\.tuhu\\\\.cn\\\\/unrelated reject(404)", result)
        self.assertEqual(remove_duplicate_tuhu_scripts(result), (result, 0))

    def test_preserves_already_consolidated_inventory(self):
        from apply_local_overrides import remove_duplicate_tuhu_scripts
        clean = ["[Script]", *self.canonical, "[MITM]"]
        self.assertEqual(remove_duplicate_tuhu_scripts(clean), (clean, 0))

    def test_preserves_partial_inventory_but_fails_on_duplicate_or_unknown_variant(self):
        from apply_local_overrides import remove_duplicate_tuhu_scripts
        missing = [line for line in self.fixture if line != self.canonical[1]]
        self.assertEqual(remove_duplicate_tuhu_scripts(missing), (missing, 0))

        duplicate = ["[Script]", *self.canonical, self.canonical[0]]
        with self.assertRaisesRegex(ValueError, "duplicate canonical Tuhu"):
            remove_duplicate_tuhu_scripts(duplicate)

        drifted = self.canonical[0].replace("getCmsModuleList", "changedEndpoint")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_duplicate_tuhu_scripts(["[Script]", *self.canonical[1:], drifted])

    def test_checked_in_plugin_snapshot_has_only_the_three_canonical_triggers(self):
        from pathlib import Path
        from apply_local_overrides import TUHU_SCRIPT_CANONICAL_TRIGGERS, TUHU_SCRIPT_LEGACY_TRIGGERS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for item in TUHU_SCRIPT_LEGACY_TRIGGERS:
            self.assertNotIn(item, plugin)
        for item in TUHU_SCRIPT_CANONICAL_TRIGGERS:
            self.assertEqual(plugin.count(item), 1)


class CnftpDuplicateScriptTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            CNFTP_DUPLICATE_KEEP_SOURCE_TRIGGERS,
            CNFTP_DUPLICATE_KEEP_TRIGGERS,
            CNFTP_DUPLICATE_REMOVE_TRIGGERS,
        )
        self.keep_source = CNFTP_DUPLICATE_KEEP_SOURCE_TRIGGERS
        self.keep = CNFTP_DUPLICATE_KEEP_TRIGGERS
        self.remove = CNFTP_DUPLICATE_REMOVE_TRIGGERS
        self.unrelated = 'response if ${url} ~= /^https?:\\/\\/example\\.com\\/api/ then script("https://example.invalid/keep.js")'
        self.fixture = [
            "[Script]", *self.remove, *self.keep_source, self.unrelated,
            "[Rewrite]", "^https?:\\\\/\\\\/api.iqiyi.com\\\\/unrelated reject(404)",
            "[MITM]", "hostname = cards.iqiyi.com, me.bz.mgtv.com, acs.youku.com",
        ]

    def test_local_optimized_script_url_matches_upstream_inventory(self):
        from apply_local_overrides import normalize_cnftp_trigger_line
        upstream = self.keep[4]
        local = upstream.replace(
            "https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/cnftp.js",
            "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/cnftp/cnftp.js",
        )
        self.assertEqual(normalize_cnftp_trigger_line(local), normalize_cnftp_trigger_line(upstream))

    def test_removes_26_duplicates_and_keeps_26_single_processing_handlers(self):
        from apply_local_overrides import remove_duplicate_cnftp_scripts
        result, removed = remove_duplicate_cnftp_scripts(self.fixture)
        self.assertEqual(removed, 26)
        for item in self.remove:
            self.assertNotIn(item, result)
        for item in self.keep_source:
            if item not in self.keep:
                self.assertNotIn(item, result)
        for item in self.keep:
            self.assertEqual(result.count(item), 1)
        self.assertIn(self.unrelated, result)
        self.assertIn("^https?:\\\\/\\\\/api.iqiyi.com\\\\/unrelated reject(404)", result)
        self.assertEqual(remove_duplicate_cnftp_scripts(result), (result, 0))

    def test_preserves_already_consolidated_inventory(self):
        from apply_local_overrides import remove_duplicate_cnftp_scripts
        clean = ["[Script]", *self.keep, "[MITM]"]
        self.assertEqual(remove_duplicate_cnftp_scripts(clean), (clean, 0))

    def test_preserves_final_inventory_with_combined_iqiyi_home_matcher(self):
        from apply_local_overrides import (
            CNFTP_IQIYI_HOME_COMBINED_TRIGGER,
            CNFTP_NON_AD_REMOVE_TRIGGERS,
            remove_duplicate_cnftp_scripts,
        )
        retained = [item for item in self.keep[4:] if item not in CNFTP_NON_AD_REMOVE_TRIGGERS]
        clean = ["[Script]", CNFTP_IQIYI_HOME_COMBINED_TRIGGER, *retained, "[MITM]"]
        self.assertEqual(remove_duplicate_cnftp_scripts(clean), (clean, 0))

    def test_preserves_partial_retired_inventory_but_fails_on_duplicate_or_unknown_variant(self):
        from apply_local_overrides import remove_duplicate_cnftp_scripts
        missing = [line for line in self.fixture if line != self.remove[0]]
        self.assertEqual(remove_duplicate_cnftp_scripts(missing), (missing, 0))

        duplicate = ["[Script]", *self.remove, *self.keep_source, self.keep_source[0]]
        with self.assertRaisesRegex(ValueError, "duplicate retained video source"):
            remove_duplicate_cnftp_scripts(duplicate)

        unknown = self.keep_source[0].replace("cnftp.js", "cnftp-next.js")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_duplicate_cnftp_scripts(["[Script]", *self.remove, *self.keep_source[1:], unknown])


    def test_consolidates_four_same_action_iqiyi_home_matchers_without_scope_expansion(self):
        import re
        from apply_local_overrides import (
            CNFTP_IQIYI_HOME_COMBINED_TRIGGER,
            CNFTP_IQIYI_HOME_SOURCE_TRIGGERS,
            consolidate_cnftp_iqiyi_home_triggers,
        )
        fixture = ["[Script]", *self.keep, self.unrelated, "[MITM]"]
        result, removed = consolidate_cnftp_iqiyi_home_triggers(fixture)
        self.assertEqual(removed, 3)
        self.assertEqual(result.count(CNFTP_IQIYI_HOME_COMBINED_TRIGGER), 1)
        for source in CNFTP_IQIYI_HOME_SOURCE_TRIGGERS:
            self.assertNotIn(source, result)
        self.assertIn(self.unrelated, result)
        pattern = CNFTP_IQIYI_HOME_COMBINED_TRIGGER.split("~= /", 1)[1].split("/i then", 1)[0]
        positives = [
            "https://1.2.3.4/3f1/cards.iqiyi.com/views_home/3.0/qy_home?x=1",
            "https://1.2.3.4/3f1/cards.iqiyi.com/waterfall/3.0/feed?x=1",
            "https://access.if.iqiyi.com/3f1/cards.iqiyi.com/views_category/3.0/category_home?x=1",
            "https://access.if.iqiyi.com/3f1/cards.iqiyi.com/views_home/3.0/qy_home?x=1",
            "https://cards.iqiyi.com/views_category/3.0/category_home?x=1",
            "https://cards.iqiyi.com/views_category/3.0/categorylib_content?x=1",
            "https://cards.iqiyi.com/views_category/3.0/film_hybrid?x=1",
            "https://cards.iqiyi.com/views_home/3.0/qy_home?x=1",
            "https://cards.iqiyi.com/waterfall/3.0/feed?x=1",
        ]
        negatives = [
            "https://cards.iqiyi.com/views_category/3.0/unknown?x=1",
            "https://evilcards.iqiyi.com/views_home/3.0/qy_home?x=1",
            "https://cards.iqiyi.com/views_plt/3.0/player_tabs_v2?x=1",
        ]
        for url in positives:
            self.assertIsNotNone(re.search(pattern, url, re.I), url)
        for url in negatives:
            self.assertIsNone(re.search(pattern, url, re.I), url)
        again, second_removed = consolidate_cnftp_iqiyi_home_triggers(result)
        self.assertEqual(second_removed, 0)
        self.assertEqual(again, result)

    def test_fails_closed_on_missing_duplicate_or_drifted_iqiyi_home_matcher(self):
        from apply_local_overrides import consolidate_cnftp_iqiyi_home_triggers
        fixture = ["[Script]", *self.keep, "[MITM]"]
        missing = [line for line in fixture if line != self.keep[0]]
        with self.assertRaisesRegex(ValueError, "inventory incomplete"):
            consolidate_cnftp_iqiyi_home_triggers(missing)
        duplicate = ["[Script]", *self.keep, self.keep[0], "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate iQIYI"):
            consolidate_cnftp_iqiyi_home_triggers(duplicate)
        unknown = self.keep[0].replace("qy_home", "qy_home_v2")
        with self.assertRaisesRegex(ValueError, "inventory incomplete"):
            consolidate_cnftp_iqiyi_home_triggers(["[Script]", *self.keep[1:], unknown, "[MITM]"])

    def test_checked_in_plugin_snapshot_has_only_the_selected_handlers(self):
        from pathlib import Path
        from apply_local_overrides import (
            CNFTP_DUPLICATE_KEEP_TRIGGERS,
            CNFTP_DUPLICATE_REMOVE_TRIGGERS,
            CNFTP_IQIYI_HOME_COMBINED_TRIGGER,
            CNFTP_NON_AD_REMOVE_TRIGGERS,
        )
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for item in CNFTP_DUPLICATE_REMOVE_TRIGGERS:
            self.assertNotIn(item, plugin)
        self.assertEqual(plugin.count(CNFTP_IQIYI_HOME_COMBINED_TRIGGER), 1)
        for item in CNFTP_DUPLICATE_KEEP_TRIGGERS[4:]:
            if item in CNFTP_NON_AD_REMOVE_TRIGGERS:
                self.assertNotIn(item, plugin)
            else:
                self.assertEqual(plugin.count(item), 1)



class CnftpNonAdTriggerPruningTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import CNFTP_NON_AD_REMOVE_TRIGGERS, CNFTP_DUPLICATE_KEEP_TRIGGERS
        self.targets = CNFTP_NON_AD_REMOVE_TRIGGERS
        self.ad_keep = CNFTP_DUPLICATE_KEEP_TRIGGERS[4]
        self.base = [
            "[Script]", *self.targets, self.ad_keep,
            "[MITM]", "hostname = iface2.iqiyi.com, search.video.iqiyi.com, acs.youku.com",
        ]

    def test_removes_six_non_ad_triggers_and_preserves_ad_trigger(self):
        from apply_local_overrides import remove_cnftp_non_ad_triggers
        result, removed = remove_cnftp_non_ad_triggers(self.base)
        self.assertEqual(removed, 6)
        for item in self.targets:
            self.assertNotIn(item, result)
        self.assertIn(self.ad_keep, result)
        self.assertEqual(remove_cnftp_non_ad_triggers(result), (result, 0))

    def test_allows_independently_missing_upstream_triggers(self):
        from apply_local_overrides import remove_cnftp_non_ad_triggers
        partial = [line for line in self.base if line != self.targets[0]]
        result, removed = remove_cnftp_non_ad_triggers(partial)
        self.assertEqual(removed, 5)
        self.assertNotIn(self.targets[1], result)
        self.assertIn(self.ad_keep, result)

    def test_fails_closed_on_duplicate_or_unknown_same_matcher(self):
        from apply_local_overrides import remove_cnftp_non_ad_triggers
        duplicate = ["[Script]", *self.targets, self.targets[0], "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate CNFTP non-ad trigger"):
            remove_cnftp_non_ad_triggers(duplicate)

        unknown = self.base.copy()
        index = unknown.index(self.targets[0])
        unknown.insert(index + 1, self.targets[0].replace("getMyMenus", "getMyMenusV2"))
        with self.assertRaisesRegex(ValueError, "matcher changed"):
            remove_cnftp_non_ad_triggers(unknown)

    def test_current_blockads_source_variants_are_supported(self):
        from apply_local_overrides import (
            CNFTP_BLOCKADS_SOURCE_TRIGGERS,
            CNFTP_NON_AD_REMOVE_TRIGGERS,
            CNFTP_IQIYI_HOME_COMBINED_TRIGGER,
            normalize_cnftp_trigger_line,
            apply,
        )
        current_base = (
            "#!name=current-blockads-cnftp-test\n[Argument]\naiqiyi_enable = switch,true,false,tag=IQIYI\n"
            "youku_enable = switch,true,false,tag=YOUKU\n[Rewrite]\n[Script]\n" +
            "\n".join(CNFTP_BLOCKADS_SOURCE_TRIGGERS) +
            "\n[MITM]\nhostname = iface2.iqiyi.com, search.video.iqiyi.com, acs.youku.com, "
            "creditcard.bankcomm.cn, creditcard.bankcomm.com, creditcardapp.bankcomm.cn, "
            "creditcardapp.bankcomm.com\n"
        )
        result = apply(current_base)
        normalized_result = {normalize_cnftp_trigger_line(line) for line in result.splitlines()}
        for item in CNFTP_NON_AD_REMOVE_TRIGGERS:
            self.assertNotIn(normalize_cnftp_trigger_line(item), normalized_result)
        self.assertIn(CNFTP_IQIYI_HOME_COMBINED_TRIGGER, result)
        self.assertEqual(apply(result), result)

    def test_checked_in_plugin_applies_non_ad_pruning_without_losing_ad_handlers(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        for item in self.targets:
            self.assertNotIn(item, result)
        self.assertIn(self.ad_keep, result)


class Dushu365NonAdTriggerPruningTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            DUSHU365_NON_AD_REMOVE_TRIGGERS,
            DUSHU365_AD_AND_UNCERTAIN_KEEP_TRIGGERS,
        )
        self.remove = DUSHU365_NON_AD_REMOVE_TRIGGERS
        self.keep = DUSHU365_AD_AND_UNCERTAIN_KEEP_TRIGGERS
        self.fixture = ["[Script]", *self.remove, *self.keep, "[MITM]", "hostname = g.dushu365.com"]

    def test_removes_four_layout_only_triggers_and_preserves_ad_and_uncertain_entries(self):
        from apply_local_overrides import remove_dushu365_non_ad_triggers
        result, removed = remove_dushu365_non_ad_triggers(self.fixture)
        self.assertEqual(removed, 4)
        for item in self.remove:
            self.assertNotIn(item, result)
        for item in self.keep:
            self.assertEqual(result.count(item), 1)
        self.assertEqual(remove_dushu365_non_ad_triggers(result), (result, 0))

    def test_allows_independently_removed_upstream_entries(self):
        from apply_local_overrides import remove_dushu365_non_ad_triggers
        partial = [line for line in self.fixture if line != self.remove[0] and line != self.keep[0]]
        result, removed = remove_dushu365_non_ad_triggers(partial)
        self.assertEqual(removed, 3)
        self.assertNotIn(self.remove[0], result)
        self.assertNotIn(self.keep[0], result)
        for item in self.keep[1:]:
            self.assertIn(item, result)

    def test_fails_closed_on_duplicates_unknown_same_script_or_section_drift(self):
        from apply_local_overrides import remove_dushu365_non_ad_triggers
        duplicate = ["[Script]", *self.remove, *self.keep, self.remove[0], "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate Dushu365"):
            remove_dushu365_non_ad_triggers(duplicate)

        unknown = self.fixture.copy()
        index = unknown.index(self.keep[0])
        unknown.insert(index + 1, self.keep[0].replace("DUSHU365-2", "DUSHU365-2-UNKNOWN"))
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_dushu365_non_ad_triggers(unknown)

        moved = ["[Rewrite]", self.remove[0], "[Script]", *self.keep, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "outside Script"):
            remove_dushu365_non_ad_triggers(moved)

    def test_checked_in_plugin_keeps_only_the_five_reviewed_entries(self):
        from pathlib import Path
        from apply_local_overrides import (
            DUSHU365_NON_AD_REMOVE_TRIGGERS,
            DUSHU365_AD_AND_UNCERTAIN_KEEP_TRIGGERS,
            apply,
        )
        from optimize_dushu365 import LOCAL, REMOTE
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        for item in DUSHU365_NON_AD_REMOVE_TRIGGERS:
            self.assertNotIn(item, result)
        for item in DUSHU365_AD_AND_UNCERTAIN_KEEP_TRIGGERS:
            expected = item.replace(REMOTE, LOCAL)
            self.assertEqual(result.count(expected), 1)



class UnneededUsmileResponseBodyReadTests(unittest.TestCase):
    def test_removes_body_read_from_legacy_and_v2_usmile_handlers_only(self):
        from apply_local_overrides import remove_unneeded_usmile_response_body_read
        legacy = r"http-response ^https?:\\/\\/www\\.myusmile\\.online\\/user\\/plaqueTopic\\/selectByType script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/usmile.js,tag=USMILE,requires-body=true"
        v2 = r'response if ${url} ~= /^https?:\\/\\/www\\.myusmile\\.online\\/user\\/plaqueTopic\\/selectByType/i then script("https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/usmile.js") with tag="笑容加-我的页面推广", timeout=60, requires_body=true'
        unrelated = r"http-response ^https?:\\/\\/www\\.myusmile\\.online\\/user\\/other script-path=https://example.com/other.js,requires-body=true"
        request = r"http-request ^https?:\\/\\/www\\.myusmile\\.online\\/user\\/plaqueTopic\\/selectByType script-path=https://example.com/request.js,requires-body=true"
        result, changed = remove_unneeded_usmile_response_body_read(
            ["[Script]", legacy, v2, unrelated, request, "[MITM]"]
        )
        self.assertEqual(changed, 2)
        self.assertNotIn("requires-body=true", result[1])
        self.assertNotIn("requires_body=true", result[2])
        self.assertIn("requires-body=true", result[3])
        self.assertIn("requires-body=true", result[4])

    def test_is_idempotent_and_fails_closed_on_duplicate_handlers(self):
        from apply_local_overrides import remove_unneeded_usmile_response_body_read
        clean = r'response if ${url} ~= /^https?:\\/\\/www\\.myusmile\\.online\\/user\\/plaqueTopic\\/selectByType/i then script("https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/usmile.js") with tag="USMILE"'
        result, changed = remove_unneeded_usmile_response_body_read(["[Script]", clean, "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertEqual(result, ["[Script]", clean, "[MITM]"])
        self.assertEqual(remove_unneeded_usmile_response_body_read(result), (result, 0))
        duplicate = ["[Script]", clean, clean, clean, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate Usmile response handlers"):
            remove_unneeded_usmile_response_body_read(duplicate)

    def test_checked_in_plugin_applies_usmile_body_read_cleanup(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        matches = [
            line for line in result.splitlines()
            if "usmile.js" in line and ("http-response " in line or "response if " in line)
        ]
        self.assertEqual(len(matches), 2)
        self.assertTrue(all("requires-body=true" not in line.lower() and "requires_body=true" not in line.lower() for line in matches))



class MaaseaYoutubeShadowedTriggerTests(unittest.TestCase):
    def test_narrows_response_fallback_and_removes_shadowed_log_event_request(self):
        from apply_local_overrides import (
            optimize_maasea_youtube_shadowed_triggers,
            MAASEA_YOUTUBE_RESPONSE_BROAD_ENDPOINTS,
            MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS,
        )
        dev_request = r"http-request ^https:\/\/youtubei\.googleapis\.com\/youtubei\/v1\/log_event(?:\?[^#]*)?$ script-path=https://raw.githubusercontent.com/devchristian1337/loon-plugins/refs/heads/main/Scripts/YouTube/request.min.js,requires-body=true"
        maasea_request = r"http-request ^https:\/\/youtubei\.googleapis\.com\/youtubei\/v1\/log_event script-path=https://raw.githubusercontent.com/ifflagged/Romeo/abc/Modules/JavaScript/Maasea/YouTube.Enhance/Maasea_youtube.request.js,requires-body=true"
        broad_response = r"http-response ^https:\/\/youtubei\.googleapis\.com\/(youtubei\/v1\/(browse|next|player|search|reel\/reel_watch_sequence|guide|account\/get_setting|get_watch|log_event|config))(\?(.*))?$ script-path=https://raw.githubusercontent.com/ifflagged/Romeo/abc/Modules/JavaScript/Maasea/YouTube.Enhance/Maasea_youtube.response.js,requires-body=true"
        legacy_response = r"response if ${url} ~= /youtubei\/v1\/(browse|next|player)/ then script('https://raw.githubusercontent.com/Maasea/sgmodule/master/Script/Youtube/youtube.response.js')"
        lines = ["[Script]", dev_request, maasea_request, broad_response, legacy_response, "[MITM]"]
        result, changed = optimize_maasea_youtube_shadowed_triggers(lines)
        self.assertEqual(changed, 2)
        self.assertNotIn(maasea_request, result)
        narrowed = next(line for line in result if "Maasea_youtube.response.js" in line)
        self.assertIn(MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS, narrowed)
        self.assertNotIn(MAASEA_YOUTUBE_RESPONSE_BROAD_ENDPOINTS, narrowed)
        self.assertIn(legacy_response, result)
        again, changed_again = optimize_maasea_youtube_shadowed_triggers(result)
        self.assertEqual(changed_again, 0)
        self.assertEqual(again, result)

    def test_preserves_maasea_request_if_no_earlier_handler_exists(self):
        from apply_local_overrides import optimize_maasea_youtube_shadowed_triggers
        maasea_request = r"http-request ^https:\/\/youtubei\.googleapis\.com\/youtubei\/v1\/log_event script-path=https://raw.githubusercontent.com/ifflagged/Romeo/abc/Modules/JavaScript/Maasea/YouTube.Enhance/Maasea_youtube.request.js,requires-body=true"
        result, changed = optimize_maasea_youtube_shadowed_triggers(["[Script]", maasea_request, "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertIn(maasea_request, result)

    def test_fails_closed_on_duplicate_maasea_response_triggers(self):
        from apply_local_overrides import optimize_maasea_youtube_shadowed_triggers
        response = r"http-response ^https:\/\/youtubei\.googleapis\.com\/(youtubei\/v1\/(guide|account\/get_setting)) script-path=https://raw.githubusercontent.com/ifflagged/Romeo/abc/Modules/JavaScript/Maasea/YouTube.Enhance/Maasea_youtube.response.js"
        with self.assertRaisesRegex(ValueError, "duplicate Maasea YouTube response triggers"):
            optimize_maasea_youtube_shadowed_triggers(["[Script]", response, response, "[MITM]"])

    def test_checked_in_plugin_has_only_unshadowed_maasea_youtube_triggers(self):
        from pathlib import Path
        from apply_local_overrides import apply, MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        lines = [line for line in result.splitlines() if "Maasea_youtube." in line]
        request_lines = [line for line in lines if "Maasea_youtube.request.js" in line and "log_event" in line]
        response_lines = [line for line in lines if "Maasea_youtube.response.js" in line]
        self.assertEqual(request_lines, [])
        self.assertEqual(len(response_lines), 1)
        self.assertIn(MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS, response_lines[0])




class RStoreYoutubeShadowedTriggerTests(unittest.TestCase):
    def fixtures(self):
        from apply_local_overrides import (
            RSTORE_YOUTUBE_RESPONSE_BROAD_ENDPOINTS,
            MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS,
        )
        broad = (
            "http-response ^https://youtubei.googleapis.com/"
            + RSTORE_YOUTUBE_RESPONSE_BROAD_ENDPOINTS
            + " script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/youtube.js"
        )
        maasea = (
            "http-response ^https://youtubei.googleapis.com/"
            + MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS
            + " script-path=https://raw.githubusercontent.com/ifflagged/Romeo/abc/Modules/JavaScript/Maasea/YouTube.Enhance/Maasea_youtube.response.js"
        )
        return broad, maasea

    def test_narrows_rstore_when_maasea_owns_guide_and_settings(self):
        from apply_local_overrides import (
            optimize_rstore_youtube_shadowed_triggers,
            RSTORE_YOUTUBE_RESPONSE_BROAD_ENDPOINTS,
            RSTORE_YOUTUBE_RESPONSE_NARROW_ENDPOINTS,
        )
        broad, maasea = self.fixtures()
        result, changed = optimize_rstore_youtube_shadowed_triggers(["[Script]", broad, maasea, "[MITM]"])
        self.assertEqual(changed, 1)
        narrowed = next(line for line in result if "Res/Scripts/AntiAd/youtube.js" in line)
        self.assertIn(RSTORE_YOUTUBE_RESPONSE_NARROW_ENDPOINTS, narrowed)
        self.assertNotIn(RSTORE_YOUTUBE_RESPONSE_BROAD_ENDPOINTS, narrowed)
        self.assertIn(maasea, result)
        again, changed_again = optimize_rstore_youtube_shadowed_triggers(result)
        self.assertEqual(changed_again, 0)
        self.assertEqual(again, result)

    def test_preserves_rstore_guide_coverage_without_maasea_fallback(self):
        from apply_local_overrides import optimize_rstore_youtube_shadowed_triggers, RSTORE_YOUTUBE_RESPONSE_BROAD_ENDPOINTS
        broad, _ = self.fixtures()
        result, changed = optimize_rstore_youtube_shadowed_triggers(["[Script]", broad, "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertIn(broad, result)
        self.assertIn(RSTORE_YOUTUBE_RESPONSE_BROAD_ENDPOINTS, result[1])

    def test_fails_closed_on_duplicate_rstore_response_handlers(self):
        from apply_local_overrides import optimize_rstore_youtube_shadowed_triggers
        broad, maasea = self.fixtures()
        with self.assertRaisesRegex(ValueError, "duplicate R-Store YouTube"):
            optimize_rstore_youtube_shadowed_triggers(["[Script]", broad, broad, maasea, "[MITM]"])

    def test_checked_in_plugin_does_not_overlap_guide_or_settings(self):
        from pathlib import Path
        from apply_local_overrides import (
            apply,
            RSTORE_YOUTUBE_RESPONSE_NARROW_ENDPOINTS,
            MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS,
        )
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        rstore = [line for line in result.splitlines() if "Res/Scripts/AntiAd/youtube.js" in line]
        maasea = [line for line in result.splitlines() if "Maasea_youtube.response.js" in line]
        self.assertEqual(len(rstore), 1)
        self.assertEqual(len(maasea), 1)
        self.assertIn(RSTORE_YOUTUBE_RESPONSE_NARROW_ENDPOINTS, rstore[0])
        self.assertIn(MAASEA_YOUTUBE_RESPONSE_NARROW_ENDPOINTS, maasea[0])


class HeaderOnlyResponseBodyReadTests(unittest.TestCase):
    def test_removes_only_verified_header_only_response_body_reads(self):
        from apply_local_overrides import remove_unneeded_header_only_response_body_reads
        spdb = r"http-response ^https?:\\/\\/image\\.spdbccc\\.com\\.cn\\/group\\d\\/.*\\.JPG$ script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/spdbccc.js,tag=SPDBCCC,requires-body=true"
        sdb = r"http-response ^https?:\\/\\/cdn\\.sdb\\.com\\.cn\\/bron-coms\\/bron-coms\\/material-image script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/sdb.js,tag=SDB,requires-body=true"
        umetrip = r'response if ${url} ~= /^https?:\\/\\/(114\\.115\\.217\\.129)|(home\\.umetrip\\.com)\\/gateway\\/api\\/umetrip\\/native$/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/umetrip/umetrip_ads.js") with enable=\${hlzh_enable}, tag="航旅纵横", timeout=60, requires_body=true'
        unrelated = r"http-response ^https?:\\/\\/example.com\\/image script-path=https://example.com/image.js,requires-body=true"
        result, changed = remove_unneeded_header_only_response_body_reads(
            ["[Script]", spdb, sdb, umetrip, unrelated, "[MITM]"]
        )
        self.assertEqual(changed, 3)
        self.assertTrue(all("requires-body=true" not in line.lower() and "requires_body=true" not in line.lower() for line in result[1:4]))
        self.assertIn("requires-body=true", result[4])

    def test_header_only_cleanup_is_idempotent_and_fails_closed_on_duplicates(self):
        from apply_local_overrides import remove_unneeded_header_only_response_body_reads
        clean = r"http-response ^https?:\\/\\/cdn\\.sdb\\.com\\.cn\\/bron-coms\\/bron-coms\\/material-image script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/sdb.js,tag=SDB"
        result, changed = remove_unneeded_header_only_response_body_reads(["[Script]", clean, "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertEqual(result, ["[Script]", clean, "[MITM]"])
        duplicate = ["[Script]", clean, clean, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate header-only response handler"):
            remove_unneeded_header_only_response_body_reads(duplicate)

    def test_checked_in_plugin_applies_all_header_only_body_read_cleanups(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        markers = ("usmile.js", "spdbccc.js", "sdb.js", "umetrip_ads.js")
        matches = [line for line in result.splitlines() if any(marker in line for marker in markers) and ("http-response " in line or "response if " in line)]
        self.assertEqual(len(matches), 5)
        self.assertTrue(all("requires-body=true" not in line.lower() and "requires_body=true" not in line.lower() for line in matches))


class UnneededMgwEcnyResponseBodyReadTests(unittest.TestCase):
    def test_removes_only_ecny_mgw_requires_body(self):
        from apply_local_overrides import remove_unneeded_mgw_ecny_response_body_read
        ecny = r"http-response ^https?:\\/\\/mgs\\.wallet\\.pbcdci\\.cn(:\\d+)?\\/mgw\\.htm$ script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/mgw.js,tag=ECNY,requires-body=true"
        other_host = r"http-response ^https?:\\/\\/mgs1\\.bosc\\.cn(:\\d+)?\\/mgw script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/mgw.js,tag=BOSCLIFE"
        request = r"http-request ^https?:\\/\\/m2\\.cmbwinglungbank\\.com(:\\d+)?\\/mgw script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/mgw.js,tag=CMBWL"
        result, changed = remove_unneeded_mgw_ecny_response_body_read(["[Script]", ecny, other_host, request, "[MITM]"])
        self.assertEqual(changed, 1)
        self.assertNotIn("requires-body=true", result[1])
        self.assertIn("tag=ECNY", result[1])
        self.assertIn(other_host, result)
        self.assertIn(request, result)

    def test_is_idempotent_and_preserves_missing_or_already_clean_trigger(self):
        from apply_local_overrides import remove_unneeded_mgw_ecny_response_body_read
        clean = r"http-response ^https?:\\/\\/mgs\\.wallet\\.pbcdci\\.cn(:\\d+)?\\/mgw\\.htm$ script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/mgw.js,tag=ECNY"
        result, changed = remove_unneeded_mgw_ecny_response_body_read(["[Script]", clean, "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertEqual(result, ["[Script]", clean, "[MITM]"])
        self.assertEqual(remove_unneeded_mgw_ecny_response_body_read(result), (result, 0))
        missing, changed = remove_unneeded_mgw_ecny_response_body_read(["[Script]", "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertEqual(missing, ["[Script]", "[MITM]"])

    def test_fails_closed_on_ambiguous_duplicate_trigger(self):
        from apply_local_overrides import remove_unneeded_mgw_ecny_response_body_read
        trigger = r"http-response ^https?:\\/\\/mgs\\.wallet\\.pbcdci\\.cn(:\\d+)?\\/mgw\\.htm$ script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/mgw.js,tag=ECNY,requires-body=true"
        with self.assertRaisesRegex(ValueError, "duplicate MGW ECNY response handler"):
            remove_unneeded_mgw_ecny_response_body_read(["[Script]", trigger, trigger, "[MITM]"])

    def test_checked_in_plugin_keeps_ecny_trigger_without_body_wait(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        matches = [line for line in result.splitlines() if "mgs.wallet.pbcdci.cn" in line.replace(chr(92), "") and "mgw.js" in line]
        self.assertEqual(len(matches), 1)
        self.assertIn("tag=ECNY", matches[0])
        self.assertNotIn("requires-body=true", matches[0])


class SharedRequiresBodyOptionCleanupTests(unittest.TestCase):
    def test_removes_hyphen_and_underscore_options(self):
        from apply_local_overrides import _remove_requires_body_option
        for option in ("requires-body=true", "requires_body=true"):
            with self.subTest(option=option):
                cleaned, changed = _remove_requires_body_option(
                    "script.js,tag=TEST," + option,
                    "duplicate requires-body option; refusing ambiguous cleanup",
                )
                self.assertEqual(cleaned, "script.js,tag=TEST")
                self.assertTrue(changed)

    def test_rejects_duplicate_options(self):
        from apply_local_overrides import _remove_requires_body_option
        with self.assertRaisesRegex(ValueError, "ambiguous cleanup"):
            _remove_requires_body_option(
                "script.js,requires-body=true,requires_body=true",
                "duplicate requires-body option; refusing ambiguous cleanup",
            )

    def test_custom_mgw_pattern_preserves_underscore_variant(self):
        from apply_local_overrides import _remove_requires_body_option
        cleaned, changed = _remove_requires_body_option(
            "script.js,requires_body=true",
            "duplicate MGW ECNY requires-body option; refusing ambiguous cleanup",
            option_pattern=r",\s*requires-body\s*=\s*true(?=\s*(?:,|$))",
        )
        self.assertEqual(cleaned, "script.js,requires_body=true")
        self.assertFalse(changed)


class AlipanOnboardResponseDedupTests(unittest.TestCase):
    def setUp(self):
        # Use self-contained fixtures: these unit tests must not depend on the
        # generated allAdRewrite.plugin snapshot or upstream source inventory.
        self.wool = (
            r'response if ${url} ~= /^https?:\\/\\/member\\.alipan\\.com\\/v1\\/users\\/onboard_list/'
            r' then script-path=https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/adrive/adrive.js'
        )
        self.romeo = (
            r'response if ${url} ~= /^https?:\\/\\/member\\.alipan\\.com\\/v1\\/users\\/onboard_list/'
            r' then script-path=https://raw.githubusercontent.com/ifflagged/Romeo/main/rucu6_adrive.js'
        )
        self.romeo_unique = (
            r'response if ${url} ~= /^https?:\\/\\/api\\.alipan\\.com\\/v1\\/other/'
            r' then script-path=https://raw.githubusercontent.com/ifflagged/Romeo/main/rucu6_adrive.js'
        )

    def test_removes_only_the_duplicate_romeo_onboard_handler(self):
        from apply_local_overrides import remove_redundant_alipan_onboard_response_script
        fixture = ["[Script]", self.romeo, self.wool, self.romeo_unique, "[MITM]"]
        result, removed = remove_redundant_alipan_onboard_response_script(fixture)
        self.assertEqual(removed, 1)
        self.assertNotIn(self.romeo, result)
        self.assertIn(self.wool, result)
        self.assertIn(self.romeo_unique, result)
        self.assertEqual(remove_redundant_alipan_onboard_response_script(result), (result, 0))

    def test_preserves_romeo_handler_when_wool_canonical_is_missing(self):
        from apply_local_overrides import remove_redundant_alipan_onboard_response_script
        fixture = ["[Script]", self.romeo, self.romeo_unique, "[MITM]"]
        result, removed = remove_redundant_alipan_onboard_response_script(fixture)
        self.assertEqual(removed, 0)
        self.assertIn(self.romeo, result)
        self.assertIn(self.romeo_unique, result)

    def test_fails_closed_on_duplicate_known_handlers_and_ignores_other_sections(self):
        from apply_local_overrides import remove_redundant_alipan_onboard_response_script
        duplicate = ["[Script]", self.romeo, self.romeo, self.wool, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate Aliyun Drive onboard-list"):
            remove_redundant_alipan_onboard_response_script(duplicate)

        moved = ["[Rewrite]", self.romeo, self.wool, "[MITM]"]
        result, removed = remove_redundant_alipan_onboard_response_script(moved)
        self.assertEqual(removed, 0)
        self.assertEqual(result, moved)

    def test_checked_in_plugin_apply_keeps_single_onboard_handler(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        self.assertEqual(result.count(self.wool), 1)
        if self.has_romeo_snapshot:
            self.assertNotIn(self.romeo, result)
            self.assertIn(self.romeo_unique, result)
        else:
            self.assertFalse(any(
                "member.alipan.com" in line.replace(chr(92), "").lower()
                and "/v1/users/onboard_list" in line.replace(chr(92), "")
                and "rucu6_adrive.js" in line
                for line in result.splitlines()
            ))


class SameSourceResponseScriptDedupTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            SAME_SOURCE_DUPLICATE_KEEP_TRIGGERS, SAME_SOURCE_DUPLICATE_REMOVE_TRIGGERS,
        )
        self.keep = SAME_SOURCE_DUPLICATE_KEEP_TRIGGERS
        self.remove = SAME_SOURCE_DUPLICATE_REMOVE_TRIGGERS
        self.unrelated = 'response if ${url} ~= /^https?:\\/\\/example\\.com\\/api/ then script("https://example.invalid/keep.js")'
        self.fixture = [
            "[Script]", *self.remove, *self.keep, self.unrelated,
            "[Rewrite]", "^https?:\\\\/\\\\/creditcardapp.bankcomm.com\\\\/unrelated reject(404)",
            "[MITM]", "hostname = g.alicdn.com, creditcardapp.bankcomm.com, maicai.api.ddxq.mobi",
        ]

    def test_removes_12_same_script_duplicates_and_keeps_canonical_entries(self):
        from apply_local_overrides import remove_same_source_duplicate_response_scripts
        result, removed = remove_same_source_duplicate_response_scripts(self.fixture)
        self.assertEqual(removed, 12)
        for item in self.remove:
            self.assertNotIn(item, result)
        for item in self.keep:
            self.assertEqual(result.count(item), 1)
        self.assertIn(self.unrelated, result)
        self.assertIn("^https?:\\\\/\\\\/creditcardapp.bankcomm.com\\\\/unrelated reject(404)", result)
        self.assertEqual(remove_same_source_duplicate_response_scripts(result), (result, 0))

    def test_accepts_interpolated_switch_variant_without_changing_the_rule(self):
        from apply_local_overrides import remove_same_source_duplicate_response_scripts
        source = next(item for item in self.keep if "bilimanhua_enable" in item)
        current = source.replace("enable=bilimanhua_enable", "enable=${bilimanhua_enable}")
        fixture = ["[Script]", *self.remove, *[
            current if item == source else item for item in self.keep
        ], "[MITM]"]
        result, removed = remove_same_source_duplicate_response_scripts(fixture)
        self.assertEqual(removed, len(self.remove))
        self.assertIn(current, result)
        self.assertNotIn(source, result)
        self.assertEqual(remove_same_source_duplicate_response_scripts(result), (result, 0))

    def test_preserves_already_consolidated_inventory(self):
        from apply_local_overrides import remove_same_source_duplicate_response_scripts
        clean = ["[Script]", *self.keep, "[MITM]"]
        self.assertEqual(remove_same_source_duplicate_response_scripts(clean), (clean, 0))

    def test_preserves_partial_retired_inventory_but_fails_on_duplicate_or_unknown_variant(self):
        from apply_local_overrides import remove_same_source_duplicate_response_scripts
        missing = [line for line in self.fixture if line != self.remove[0]]
        self.assertEqual(remove_same_source_duplicate_response_scripts(missing), (missing, 0))

        duplicate = ["[Script]", *self.remove, *self.keep, self.keep[0]]
        with self.assertRaisesRegex(ValueError, "duplicate same-source retained"):
            remove_same_source_duplicate_response_scripts(duplicate)

        unknown = next(item for item in self.keep if "o2o-ad" in item).replace("o2o-ad", "o2o-ad-v2")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_same_source_duplicate_response_scripts(["[Script]", *self.remove, *self.keep[1:], unknown])

    def test_checked_in_plugin_snapshot_has_only_the_canonical_entries(self):
        from pathlib import Path
        from apply_local_overrides import SAME_SOURCE_DUPLICATE_KEEP_TRIGGERS, SAME_SOURCE_DUPLICATE_REMOVE_TRIGGERS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for item in SAME_SOURCE_DUPLICATE_REMOVE_TRIGGERS:
            self.assertNotIn(item, plugin)
        for item in SAME_SOURCE_DUPLICATE_KEEP_TRIGGERS:
            self.assertEqual(plugin.count(item), 1)


class IdenticalScriptResponseDedupTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            IDENTICAL_SCRIPT_KEEP_SOURCE_TRIGGERS,
            IDENTICAL_SCRIPT_KEEP_TRIGGERS,
            IDENTICAL_SCRIPT_REMOVE_TRIGGERS,
            IDENTICAL_SCRIPT_TRANSFORMS,
        )
        self.keep_source = IDENTICAL_SCRIPT_KEEP_SOURCE_TRIGGERS
        self.keep = IDENTICAL_SCRIPT_KEEP_TRIGGERS
        self.remove = IDENTICAL_SCRIPT_REMOVE_TRIGGERS
        self.transforms = IDENTICAL_SCRIPT_TRANSFORMS
        self.unrelated = 'response if ${url} ~= /^https?:\\/\\/example\\.com\\/api/ then script("https://example.invalid/keep.js")'
        self.fixture = [
            "[Script]", *self.remove, *self.keep_source, self.unrelated,
            "[Rewrite]", "^https?:\\\\/\\\\/api.rr.tv\\\\/unrelated reject(404)",
            "[MITM]", "hostname = api.rr.tv, api-a.soulapp.cn, gql.reddit.com",
        ]

    def test_removes_17_duplicates_and_keeps_24_single_handlers(self):
        from apply_local_overrides import remove_identical_script_response_duplicates
        result, removed = remove_identical_script_response_duplicates(self.fixture)
        self.assertEqual(removed, 17)
        for item in self.remove:
            self.assertNotIn(item, result)
        for item in self.keep_source:
            expected = self.transforms.get(item, item)
            self.assertEqual(result.count(expected), 1)
        self.assertIn(self.unrelated, result)
        self.assertIn("^https?:\\\\/\\\\/api.rr.tv\\\\/unrelated reject(404)", result)
        self.assertEqual(remove_identical_script_response_duplicates(result), (result, 0))

    def test_accepts_interpolated_switch_and_preserves_it_in_canonical_output(self):
        from apply_local_overrides import remove_identical_script_response_duplicates
        source = next(item for item in self.keep_source if "rfrfuipk_enable" in item)
        current = source.replace("enable=rfrfuipk_enable", "enable=${rfrfuipk_enable}")
        fixture = [
            "[Script]", *self.remove,
            *[current if item == source else item for item in self.keep_source],
            "[MITM]",
        ]
        result, removed = remove_identical_script_response_duplicates(fixture)
        self.assertEqual(removed, len(self.remove))
        expected = self.transforms.get(source, source).replace(
            "enable=rfrfuipk_enable", "enable=${rfrfuipk_enable}"
        )
        self.assertIn(expected, result)
        self.assertEqual(remove_identical_script_response_duplicates(result), (result, 0))

    def test_preserves_already_consolidated_inventory(self):
        from apply_local_overrides import remove_identical_script_response_duplicates
        clean = ["[Script]", *self.keep, "[MITM]"]
        self.assertEqual(remove_identical_script_response_duplicates(clean), (clean, 0))

    def test_fails_closed_on_missing_duplicate_or_unknown_variant(self):
        from apply_local_overrides import remove_identical_script_response_duplicates
        missing = [line for line in self.fixture if line != self.remove[0]]
        self.assertEqual(remove_identical_script_response_duplicates(missing), (missing, 0))

        duplicate = ["[Script]", *self.remove, *self.keep_source, self.keep_source[0]]
        with self.assertRaisesRegex(ValueError, "duplicate retained identical-script"):
            remove_identical_script_response_duplicates(duplicate)

        unknown = self.keep_source[0].replace("rrtv_json.js", "rrtv-next.js")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_identical_script_response_duplicates(["[Script]", *self.remove, *self.keep_source[1:], unknown])

    def test_preserves_native_rrtv_ad_rewrites_with_remaining_soul_reddit_handlers(self):
        from apply_local_overrides import (
            RRTV_NATIVE_REWRITES,
            IDENTICAL_SCRIPT_CURRENT_CANONICAL_TRIGGERS,
            remove_identical_script_response_duplicates,
        )
        clean = [
            "[Rewrite]", *RRTV_NATIVE_REWRITES,
            "[Script]", *IDENTICAL_SCRIPT_CURRENT_CANONICAL_TRIGGERS[9:],
            "[MITM]",
        ]
        self.assertEqual(remove_identical_script_response_duplicates(clean), (clean, 0))

    def test_checked_in_plugin_snapshot_has_only_the_canonical_handlers(self):
        from pathlib import Path
        from apply_local_overrides import (
            IDENTICAL_SCRIPT_CURRENT_CANONICAL_TRIGGERS,
            IDENTICAL_SCRIPT_REMOVE_TRIGGERS,
            RRTV_NATIVE_REWRITES,
        )
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for item in IDENTICAL_SCRIPT_REMOVE_TRIGGERS:
            self.assertNotIn(item, plugin)
        for item in IDENTICAL_SCRIPT_CURRENT_CANONICAL_TRIGGERS[9:]:
            self.assertEqual(plugin.count(item), 1)
        for item in RRTV_NATIVE_REWRITES:
            self.assertEqual(plugin.count(item), 1)


class MoreResponseScriptDedupTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            MORE_RESPONSE_KEEP_SOURCE_TRIGGERS, MORE_RESPONSE_KEEP_TRIGGERS,
            MORE_RESPONSE_REMOVE_TRIGGERS, MORE_RESPONSE_TRANSFORMS,
        )
        self.keep_source = MORE_RESPONSE_KEEP_SOURCE_TRIGGERS
        self.keep = MORE_RESPONSE_KEEP_TRIGGERS
        self.remove = MORE_RESPONSE_REMOVE_TRIGGERS
        self.transforms = MORE_RESPONSE_TRANSFORMS
        self.unrelated = 'response if ${url} ~= /^https?:\\/\\/example\\.com\\/api/ then script("https://example.invalid/keep.js")'
        self.fixture = [
            "[Script]", *self.remove, *self.keep_source, self.unrelated,
            "[Rewrite]", "^https?:\\\\/\\\\/api.rr.tv\\\\/unrelated reject(404)",
            "[MITM]", "hostname = kuwo.cn, napi.ithome.com, cn-acs.m.cainiao.com",
        ]

    def test_removes_11_duplicates_and_keeps_13_single_handlers(self):
        from apply_local_overrides import remove_more_duplicate_response_scripts
        result, removed = remove_more_duplicate_response_scripts(self.fixture)
        self.assertEqual(removed, 11)
        for item in self.remove:
            self.assertNotIn(item, result)
        for item in self.keep_source:
            expected = self.transforms.get(item, item)
            self.assertEqual(result.count(expected), 1)
        self.assertIn(self.unrelated, result)
        self.assertEqual(remove_more_duplicate_response_scripts(result), (result, 0))

    def test_accepts_interpolated_switch_and_preserves_it_in_response_output(self):
        from apply_local_overrides import remove_more_duplicate_response_scripts
        source = next(item for item in self.keep_source if "kuwoybyt_enable" in item)
        current = source.replace("enable=kuwoybyt_enable", "enable=${kuwoybyt_enable}")
        fixture = [
            "[Script]", *self.remove,
            *[current if item == source else item for item in self.keep_source],
            "[MITM]",
        ]
        result, removed = remove_more_duplicate_response_scripts(fixture)
        self.assertEqual(removed, len(self.remove))
        expected = self.transforms.get(source, source).replace(
            "enable=kuwoybyt_enable", "enable=${kuwoybyt_enable}"
        )
        self.assertIn(expected, result)
        self.assertEqual(remove_more_duplicate_response_scripts(result), (result, 0))

    def test_removes_duplicate_with_interpolated_switch(self):
        from apply_local_overrides import remove_more_duplicate_response_scripts
        source = next(item for item in self.remove if "quda_enable" in item)
        current = source.replace("enable=quda_enable", "enable=${quda_enable}")
        fixture = [
            "[Script]",
            *[current if item == source else item for item in self.remove],
            *self.keep_source,
            "[MITM]",
        ]
        result, removed = remove_more_duplicate_response_scripts(fixture)
        self.assertEqual(removed, len(self.remove))
        self.assertNotIn(current, result)
        self.assertEqual(remove_more_duplicate_response_scripts(result), (result, 0))

    def test_preserves_already_consolidated_inventory(self):
        from apply_local_overrides import remove_more_duplicate_response_scripts
        clean = ["[Script]", *self.keep, "[MITM]"]
        self.assertEqual(remove_more_duplicate_response_scripts(clean), (clean, 0))

    def test_fails_closed_on_missing_duplicate_or_unknown_variant(self):
        from apply_local_overrides import remove_more_duplicate_response_scripts
        missing = [line for line in self.fixture if line != self.remove[0]]
        self.assertEqual(remove_more_duplicate_response_scripts(missing), (missing, 0))

        duplicate = ["[Script]", *self.remove, *self.keep_source, self.keep_source[0]]
        with self.assertRaisesRegex(ValueError, "duplicate retained response source"):
            remove_more_duplicate_response_scripts(duplicate)

        unknown = self.keep_source[0].replace("kuwo.js", "kuwo-next.js")
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_more_duplicate_response_scripts(["[Script]", *self.remove, *self.keep_source[1:], unknown])

    def test_checked_in_plugin_snapshot_has_only_the_canonical_handlers(self):
        from pathlib import Path
        from apply_local_overrides import MORE_RESPONSE_KEEP_TRIGGERS, MORE_RESPONSE_REMOVE_TRIGGERS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        for item in MORE_RESPONSE_REMOVE_TRIGGERS:
            self.assertNotIn(item, plugin)
        for item in MORE_RESPONSE_KEEP_TRIGGERS:
            self.assertEqual(plugin.count(item), 1)



    def test_xiaohongshu_native_ad_rewrites_replace_duplicate_body_scripts(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES, XHS_HOMEFEED_NATIVE_OLD_RULE, XHS_V4_VIDEO_AD_ONLY_RULE, optimize_xiaohongshu_response_cost
        fixture = [
            "[Argument]", "xhs_enable = switch,true,false,tag=小红书-脚本开关",
            "[Rewrite]",
            r"""^https?:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            r"""request if ${url} ~= /^https?:\/\/ci\.(xiaohongshu|rnote)\.com\/system_config\/watermark/ then reject_img(200)""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v1\/note\/imagefeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v2\/note\/feed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v3\/note\/videofeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v4\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v5\/note\/comment\/list response-body-json-jq 'comment_type media_source_type'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d+\/system_service\/config response-body-json-jq 'del(.data.splash)'""",
            "[Script]", *sorted(XHS_SCRIPT_TRIGGER_LINES),
            r"""http-response ^https:\/\/api\.example\.com script-path=https://example.invalid/keep.js""",
            "[MITM]", "hostname = edith.xiaohongshu.com",
        ]
        result, removed = optimize_xiaohongshu_response_cost(fixture)
        self.assertEqual(removed, 23)
        self.assertFalse(any("xiaohongshu" in line.lower() and ("script-path=" in line or 'script("' in line) for line in result))
        self.assertNotIn("disable_watermark", "\n".join(result))
        self.assertNotIn("video_download", "\n".join(result))
        self.assertNotIn("comment_type", "\n".join(result))
        self.assertIn(XHS_V4_VIDEO_AD_ONLY_RULE, result)
        self.assertIn('has("ad")', XHS_V4_VIDEO_AD_ONLY_RULE)
        self.assertFalse(any("videofeed" in line and "v3" in line for line in result))
        self.assertTrue(any("system_service" in line for line in result))
        self.assertTrue(any("example.invalid/keep.js" in line for line in result))
        again, second_removed = optimize_xiaohongshu_response_cost(result)
        self.assertEqual(second_removed, 0)
        self.assertEqual(again, result)


    def test_xiaohongshu_cleanup_accepts_one_reviewed_upstream_pruned_watermark_rule(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES, XHS_V4_VIDEO_AD_ONLY_RULE, optimize_xiaohongshu_response_cost
        fixture = [
            "[Argument]", "xhs_enable = switch,true,false,tag=小红书-脚本开关",
            "[Rewrite]",
            r"""^https?:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            r"""request if ${url} ~= /^https?:\/\/ci\.(xiaohongshu|rnote)\.com\/system_config\/watermark/ then reject_img(200)""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v1\/note\/imagefeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v2\/note\/feed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v3\/note\/videofeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v4\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v5\/note\/comment\/list response-body-json-jq 'comment_type media_source_type'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d+\/system_service\/config response-body-json-jq 'del(.data.splash)'""",
            "[Script]", *sorted(XHS_SCRIPT_TRIGGER_LINES),
            r"""http-response ^https:\/\/api\.example\.com script-path=https://example.invalid/keep.js""",
            "[MITM]", "hostname = edith.xiaohongshu.com",
        ]
        result, removed = optimize_xiaohongshu_response_cost(fixture)
        self.assertEqual(removed, 23)
        self.assertIn(XHS_V4_VIDEO_AD_ONLY_RULE, result)
        self.assertTrue(any("example.invalid/keep.js" in line for line in result))
        self.assertFalse(any("xiaohongshu" in line.lower() and ("script-path=" in line or 'script("' in line) for line in result))
        self.assertFalse(any("/system_config/watermark" in line for line in result))
        again, second_removed = optimize_xiaohongshu_response_cost(result)
        self.assertEqual(second_removed, 0)
        self.assertEqual(again, result)

    def test_xiaohongshu_cleanup_fails_closed_on_unknown_watermark_rule_variant(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES, optimize_xiaohongshu_response_cost
        fixture = [
            "[Argument]", "xhs_enable = switch,true,false,tag=小红书-脚本开关",
            "[Rewrite]",
            r"""^https?:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            r"""request if ${url} ~= /^https?:\/\/ci\.(xiaohongshu|rnote)\.com\/system_config\/watermark/ then reject_img(200)""",
            r"""^https?:\/\/ci\.xiaohongshu\.com\/system_config\/watermark-extra reject-img""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v1\/note\/imagefeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v2\/note\/feed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v3\/note\/videofeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v4\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v5\/note\/comment\/list response-body-json-jq 'comment_type media_source_type'""",
            "[Script]", *sorted(XHS_SCRIPT_TRIGGER_LINES),
            "[MITM]", "hostname = edith.xiaohongshu.com",
        ]
        result, removed = optimize_xiaohongshu_response_cost(fixture)
        self.assertEqual(removed, 0)
        self.assertEqual(result, fixture)

    def test_xiaohongshu_cleanup_fails_closed_on_trigger_drift(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES, optimize_xiaohongshu_response_cost
        triggers = list(sorted(XHS_SCRIPT_TRIGGER_LINES))
        triggers[0] = triggers[0].replace("requires-body=true", "requires-body=false")
        fixture = [
            "[Argument]", "xhs_enable = switch,true,false,tag=小红书-脚本开关",
            "[Rewrite]",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v1\/note\/imagefeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v2\/note\/feed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v3\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v4\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v5\/note\/comment\/list response-body-json-jq 'comment_type media_source_type'""",
            r"""^https:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            r"""^https:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            "[Script]", *triggers, "[MITM]", "hostname = edith.xiaohongshu.com",
        ]
        result, removed = optimize_xiaohongshu_response_cost(fixture)
        self.assertEqual(removed, 0)
        self.assertEqual(result, fixture)

    def test_xiaohongshu_cleanup_requires_both_native_video_ad_filters(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES, optimize_xiaohongshu_response_cost
        fixture = [
            "[Argument]", "xhs_enable = switch,true,false,tag=小红书-脚本开关",
            "[Rewrite]",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v1\/note\/imagefeed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v2\/note\/feed response-body-json-jq 'disable_watermark video_download'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v3\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v5\/note\/videofeed response-body-json-jq 'disable_watermark video_download model_type has("ad")'""",
            r"""^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v5\/note\/comment\/list response-body-json-jq 'comment_type media_source_type'""",
            r"""^https:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            r"""^https:\/\/ci\.xiaohongshu\.com\/system_config\/watermark reject-img""",
            "[Script]", *sorted(XHS_SCRIPT_TRIGGER_LINES), "[MITM]", "hostname = edith.xiaohongshu.com",
        ]
        result, removed = optimize_xiaohongshu_response_cost(fixture)
        self.assertEqual(removed, 0)
        self.assertEqual(result, fixture)




class WeiboNonAdResponseTriggerTests(unittest.TestCase):
    def test_checked_in_snapshot_matches_optimized_weibo_trigger_inventory(self):
        from pathlib import Path
        from apply_local_overrides import WEIBO_OPTIMIZED_SCRIPT_TRIGGER_LINES, WEIBO_PUSH_ACTIVE_TRIGGER
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        section = ""
        weibo = []
        for line in plugin.splitlines():
            value = line.strip()
            if value.startswith("[") and value.endswith("]"):
                section = value[1:-1]
            elif section == "Script" and "weibo.js" in value.lower():
                weibo.append(value)
        self.assertEqual(len(weibo), 15)
        self.assertEqual(set(weibo), WEIBO_OPTIMIZED_SCRIPT_TRIGGER_LINES)
        self.assertIn(WEIBO_PUSH_ACTIVE_TRIGGER, weibo)


    def _fixture(self):
        from apply_local_overrides import WEIBO_SCRIPT_TRIGGER_LINES
        return [
            "[Script]",
            *sorted(WEIBO_SCRIPT_TRIGGER_LINES),
            r"""http-response ^https:\/\/api\.example\.com\/keep script-path=https://example.invalid/keep.js""",
            "[Rewrite]",
            r"""^https:\/\/api\.example\.com\/ad response-body-json-jq '.data=[]'""",
        ]

    def test_removes_only_non_ad_weibo_triggers_and_narrows_mixed_home_matcher(self):
        from apply_local_overrides import (
            WEIBO_NON_AD_TRIGGER_LINES, WEIBO_PUSH_ACTIVE_TRIGGER,
            remove_weibo_non_ad_response_triggers,
        )
        fixture = self._fixture()
        result, changed = remove_weibo_non_ad_response_triggers(fixture)
        self.assertEqual(changed, 5)
        weibo = [
            line.strip() for line in result
            if "weibo.js" in line.lower()
        ]
        self.assertEqual(len(weibo), 15)
        self.assertIn(WEIBO_PUSH_ACTIVE_TRIGGER, weibo)
        self.assertFalse(any(line in WEIBO_NON_AD_TRIGGER_LINES for line in weibo))
        self.assertTrue(any("example.invalid/keep.js" in line for line in result))
        self.assertIn(r"""^https:\/\/api\.example\.com\/ad response-body-json-jq '.data=[]'""", result)
        again, second_changed = remove_weibo_non_ad_response_triggers(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_fails_closed_on_weibo_trigger_drift_or_duplicate(self):
        from apply_local_overrides import remove_weibo_non_ad_response_triggers
        fixture = self._fixture()
        drifted = list(fixture)
        index = next(i for i, line in enumerate(drifted) if "friendships" in line)
        drifted[index] = drifted[index].replace("create|destroy", "create|remove")
        result, changed = remove_weibo_non_ad_response_triggers(drifted)
        self.assertEqual(changed, 0)
        self.assertEqual(result, drifted)

        duplicated = self._fixture()
        index = next(i for i, line in enumerate(duplicated) if "friendships" in line)
        rewrite_index = duplicated.index("[Rewrite]")
        duplicated.insert(rewrite_index, duplicated[index])
        result, changed = remove_weibo_non_ad_response_triggers(duplicated)
        self.assertEqual(changed, 0)
        self.assertEqual(result, duplicated)



class StarPluckerIdempotenceTests(unittest.TestCase):
    def test_already_consolidated_starplucker_rule_is_a_safe_noop(self):
        from apply_local_overrides import (
            STARPLUCKER_SINGLE_JQ_RULE, consolidate_starplucker_config_jq,
        )
        fixture = ["[Rewrite]", STARPLUCKER_SINGLE_JQ_RULE, "[MITM]", "hostname = starplucker.cyapi.cn"]
        result, changed = consolidate_starplucker_config_jq(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)


class SmzdmHomepageScriptOptimizationTests(unittest.TestCase):
    def test_removes_only_duplicate_fmz_homepage_dispatch_when_rstore_handler_exists(self):
        from apply_local_overrides import (
            SMZDM_FMZ_HOME_TRIGGER, SMZDM_RSTORE_HOME_TRIGGER,
            remove_redundant_smzdm_homepage_script_trigger,
        )
        fixture = [
            "[Script]",
            SMZDM_RSTORE_HOME_TRIGGER,
            SMZDM_FMZ_HOME_TRIGGER,
            "response if ${url} ~= /^https?:\\/\\/homepage-api\\.smzdm\\.com\\/v3\\/home\\/other/i then script(\"https://example.invalid/other.js\") with requires_body=true",
            "[MITM]",
            "hostname = homepage-api.smzdm.com",
        ]
        result, changed = remove_redundant_smzdm_homepage_script_trigger(fixture)
        self.assertEqual(changed, 1)
        self.assertIn(SMZDM_RSTORE_HOME_TRIGGER, result)
        self.assertNotIn(SMZDM_FMZ_HOME_TRIGGER, result)
        self.assertTrue(any("other.js" in line for line in result))
        again, second_changed = remove_redundant_smzdm_homepage_script_trigger(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_removes_interpolated_fmz_homepage_dispatch_when_rstore_handler_exists(self):
        from apply_local_overrides import (
            SMZDM_FMZ_HOME_TRIGGER, SMZDM_RSTORE_HOME_TRIGGER,
            remove_redundant_smzdm_homepage_script_trigger,
        )
        fmz = SMZDM_FMZ_HOME_TRIGGER.replace("enable=smzdm_enable", "enable=${smzdm_enable}")
        fixture = ["[Script]", SMZDM_RSTORE_HOME_TRIGGER, fmz, "[MITM]"]
        result, changed = remove_redundant_smzdm_homepage_script_trigger(fixture)
        self.assertEqual(changed, 1)
        self.assertNotIn(fmz, result)
        self.assertIn(SMZDM_RSTORE_HOME_TRIGGER, result)

    def test_removes_interpolated_fmz_ad_triggers_when_rstore_covers_them(self):
        from apply_local_overrides import (
            SMZDM_FMZ_ADS_DUPLICATE_PAIRS,
            remove_redundant_smzdm_ads_script_triggers,
        )
        fixture = ["[Script]"]
        for _, rstore, fmz in SMZDM_FMZ_ADS_DUPLICATE_PAIRS:
            fixture.extend([rstore, fmz.replace("enable=smzdm_enable", "enable=${smzdm_enable}")])
        result, removed = remove_redundant_smzdm_ads_script_triggers(fixture)
        self.assertEqual(removed, len(SMZDM_FMZ_ADS_DUPLICATE_PAIRS))
        self.assertFalse(any("smzdm_ads.js" in line for line in result))

    def test_preserves_fmz_homepage_dispatch_without_rstore_cover(self):
        from apply_local_overrides import (
            SMZDM_FMZ_HOME_TRIGGER, remove_redundant_smzdm_homepage_script_trigger,
        )
        fixture = ["[Script]", SMZDM_FMZ_HOME_TRIGGER, "[MITM]", "hostname = homepage-api.smzdm.com"]
        result, changed = remove_redundant_smzdm_homepage_script_trigger(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_fails_closed_on_unreviewed_smzdm_homepage_trigger_variants(self):
        from apply_local_overrides import (
            SMZDM_FMZ_HOME_TRIGGER, SMZDM_RSTORE_HOME_TRIGGER,
            remove_redundant_smzdm_homepage_script_trigger,
        )
        drifted = [
            "[Script]", SMZDM_RSTORE_HOME_TRIGGER,
            SMZDM_FMZ_HOME_TRIGGER.replace("v3", "v4"),
            "[MITM]", "hostname = homepage-api.smzdm.com",
        ]
        with self.assertRaisesRegex(ValueError, "SMZDM homepage FMZ trigger inventory changed"):
            remove_redundant_smzdm_homepage_script_trigger(drifted)

        duplicated = [
            "[Script]", SMZDM_RSTORE_HOME_TRIGGER,
            SMZDM_FMZ_HOME_TRIGGER, SMZDM_FMZ_HOME_TRIGGER,
            "[MITM]", "hostname = homepage-api.smzdm.com",
        ]
        with self.assertRaisesRegex(ValueError, "SMZDM homepage FMZ trigger inventory changed"):
            remove_redundant_smzdm_homepage_script_trigger(duplicated)


class SmzdmCoveredAdScriptOptimizationTests(unittest.TestCase):
    def test_removes_three_fmz_ad_triggers_covered_by_rstore(self):
        from apply_local_overrides import (
            SMZDM_FMZ_ADS_DUPLICATE_PAIRS,
            remove_redundant_smzdm_ads_script_triggers,
        )
        fixture = ["[Script]"]
        for _, rstore, fmz in SMZDM_FMZ_ADS_DUPLICATE_PAIRS:
            fixture.extend([rstore, fmz])
        # The list_v10 FMZ trigger is intentionally retained: its R-Store matcher
        # is not proven to cover this exact version/query shape.
        list_v10 = (
            r'response if ${url} ~= /^https?:\/\/s-api\.smzdm\.com\/sou\/list_v10\?/i '
            r'then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/smzdm/smzdm_ads.js") '
            r'with enable=smzdm_enable, tag="什么值得买去广告", timeout=60, requires_body=true'
        )
        fixture.append(list_v10)
        fixture.extend(["[MITM]", "hostname = haojia.m.smzdm.com, haojia-api.smzdm.com, s-api.smzdm.com"])
        result, changed = remove_redundant_smzdm_ads_script_triggers(fixture)
        self.assertEqual(changed, 3)
        for _, rstore, fmz in SMZDM_FMZ_ADS_DUPLICATE_PAIRS:
            self.assertIn(rstore, result)
            self.assertNotIn(fmz, result)
        self.assertIn(list_v10, result)
        again, second_changed = remove_redundant_smzdm_ads_script_triggers(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_preserves_fmz_ad_trigger_when_rstore_cover_is_missing(self):
        from apply_local_overrides import (
            SMZDM_FMZ_ADS_DUPLICATE_PAIRS, remove_redundant_smzdm_ads_script_triggers,
        )
        _, _, fmz = SMZDM_FMZ_ADS_DUPLICATE_PAIRS[0]
        fixture = ["[Script]", fmz, "[MITM]", "hostname = haojia.m.smzdm.com"]
        result, changed = remove_redundant_smzdm_ads_script_triggers(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_fails_closed_on_unreviewed_fmz_ad_trigger_variant(self):
        from apply_local_overrides import (
            SMZDM_FMZ_ADS_DUPLICATE_PAIRS, remove_redundant_smzdm_ads_script_triggers,
        )
        _, rstore, fmz = SMZDM_FMZ_ADS_DUPLICATE_PAIRS[0]
        drifted = ["[Script]", rstore, fmz.replace("timeout=60", "timeout=30"), "[MITM]"]
        with self.assertRaisesRegex(ValueError, "SMZDM FMZ ad trigger inventory changed"):
            remove_redundant_smzdm_ads_script_triggers(drifted)


class WechatAppletNativeMigrationTests(unittest.TestCase):
    def test_migrates_only_five_simple_applet_handlers_to_native_rules(self):
        from apply_local_overrides import (
            WECHAT_APPLET_NATIVE_MIGRATIONS, migrate_wechat_applet_simple_endpoints,
        )
        fixture = ["[Rewrite]", "response if keep.example then response.json.delete('keep')", "[Script]"]
        for _, _, trigger, _ in WECHAT_APPLET_NATIVE_MIGRATIONS:
            fixture.append(trigger)
        fixture.extend([
            r"http-response ^https?:\/\/miniapp\.sexytea2013\.com\/cms\/slot\/queryByCodes\?codes=INDEX_TOP_BANNER script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/wechatApplet.js,tag=SEXYTEA,requires-body=true",
            "[MITM]",
            "hostname = wechat-api-dj.mstand.cn, coco-com.e.verystar.net, htwkop.xiaojukeji.com, minifm.maxxipoint.com, mapi.xiaotucc.com, miniapp.sexytea2013.com",
        ])
        result, changed = migrate_wechat_applet_simple_endpoints(fixture)
        self.assertEqual(changed, 5)
        for _, _, trigger, replacement in WECHAT_APPLET_NATIVE_MIGRATIONS:
            self.assertNotIn(trigger, result)
            replacements = replacement if isinstance(replacement, tuple) else (replacement,)
            for rule in replacements:
                self.assertIn(rule, result)
        self.assertTrue(any("keep.example" in line for line in result))
        self.assertTrue(any("SEXYTEA" in line for line in result))
        self.assertEqual(sum(1 for line in result if line.startswith("response if") and "mapi" in line), 2)
        again, second_changed = migrate_wechat_applet_simple_endpoints(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_noops_when_no_known_applet_script_trigger_exists(self):
        from apply_local_overrides import migrate_wechat_applet_simple_endpoints
        fixture = ["[Rewrite]", "[Script]", "http-response ^https?:\\/\\/unknown.example/ script-path=https://example.invalid/a.js", "[MITM]"]
        result, changed = migrate_wechat_applet_simple_endpoints(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_fails_closed_on_unknown_applet_trigger_variant(self):
        from apply_local_overrides import (
            WECHAT_APPLET_NATIVE_MIGRATIONS, migrate_wechat_applet_simple_endpoints,
        )
        trigger = WECHAT_APPLET_NATIVE_MIGRATIONS[0][2]
        drifted = trigger.replace("tag=MSTAND", "tag=MSTAND2")
        fixture = ["[Rewrite]", "[Script]", drifted, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "WeChat applet trigger inventory changed"):
            migrate_wechat_applet_simple_endpoints(fixture)


class WeiboNativeMigrationTests(unittest.TestCase):
    def test_migrates_five_simple_weibo_branches_and_preserves_complex_triggers(self):
        from apply_local_overrides import WEIBO_NATIVE_MIGRATIONS, migrate_weibo_simple_endpoints
        fixture = ["[Rewrite]", "[Script]"]
        for _, _, trigger, _ in WEIBO_NATIVE_MIGRATIONS:
            fixture.append(trigger)
        complex_trigger = (
            r"http-response ^https?:\/\/api\.weibo\.cn\/2\/comments\/build_comments\? "
            r"script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/weibo.js,tag=WEIBO-4,requires-body=true"
        )
        fixture.extend([complex_trigger, "[MITM]", "hostname = api.weibo.cn, bootpreload.uve.weibo.com, wbapp.uve.weibo.com, new.vip.weibo.cn"])
        result, changed = migrate_weibo_simple_endpoints(fixture)
        self.assertEqual(changed, 5)
        for _, _, trigger, replacement in WEIBO_NATIVE_MIGRATIONS:
            self.assertNotIn(trigger, result)
            self.assertIn(replacement, result)
        self.assertIn(complex_trigger, result)
        self.assertEqual(sum(1 for line in result if line.startswith("response if") and "weibo" in line), 5)
        again, second_changed = migrate_weibo_simple_endpoints(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_noops_when_no_known_weibo_script_trigger_exists(self):
        from apply_local_overrides import migrate_weibo_simple_endpoints
        fixture = ["[Rewrite]", "[Script]", "http-response ^https?:\\/\\/unknown.example/ script-path=https://example.invalid/weibo.js", "[MITM]"]
        result, changed = migrate_weibo_simple_endpoints(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_fails_closed_on_unreviewed_weibo_trigger_variant(self):
        from apply_local_overrides import WEIBO_NATIVE_MIGRATIONS, migrate_weibo_simple_endpoints
        trigger = WEIBO_NATIVE_MIGRATIONS[0][2]
        drifted = trigger.replace("tag=WEIBO-13", "tag=WEIBO-13-NEW")
        fixture = ["[Rewrite]", "[Script]", drifted, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "Weibo trigger inventory changed"):
            migrate_weibo_simple_endpoints(fixture)


class BilibiliProtobufDuplicateTriggerTests(unittest.TestCase):
    def _fmz_trigger(self):
        return (
            r'response if ' + r'$' + r'{url} ~= /^https?:\/\/(?:grpc\.biliapi\.net|app\.bilibili\.com)\/bilibili\.(?:app\.(?:dynamic\.v2\.Dynamic\/DynAll|view(unite)?\.v1\.View\/View)|community\.service\.dm\.v1\.DM\/DmView|polymer\.app\.search\.v1\.Search\/SearchAll|main\.community\.reply\.v1\.Reply\/MainList)$/i '
            r'then script("https://raw.githubusercontent.com/kokoryh/Sparkle/refs/heads/master/dist/bilibili.protobuf.response.js") with tag="bilibili.protobuf", requires_body=true'
        )

    def test_narrows_four_duplicate_binary_triggers_and_keeps_mainlist(self):
        from apply_local_overrides import (
            BILIBILI_PROTOBUF_DUPLICATE_PAIRS, BILIBILI_PROTOBUF_NON_DUPLICATE_TRIGGER,
            narrow_duplicate_bilibili_protobuf_triggers,
        )
        mainlist = BILIBILI_PROTOBUF_NON_DUPLICATE_TRIGGER
        fixture = ["[Rewrite]", "[Script]", self._fmz_trigger()]
        fixture.extend(original for _, original, _ in BILIBILI_PROTOBUF_DUPLICATE_PAIRS)
        fixture.extend([mainlist, "[MITM]", "hostname = grpc.biliapi.net, app.bilibili.com"])
        result, changed = narrow_duplicate_bilibili_protobuf_triggers(fixture)
        # Four R-Store matchers are narrowed, plus one exact Sparkle MainList branch.
        self.assertEqual(changed, 5)
        for _, original, narrowed in BILIBILI_PROTOBUF_DUPLICATE_PAIRS:
            self.assertNotIn(original, result)
            self.assertIn(narrowed, result)
        self.assertIn(mainlist, result)
        sparkle_lines = [line for line in result if "bilibili.protobuf.response.js" in line]
        self.assertEqual(len(sparkle_lines), 1)
        normalized_sparkle = sparkle_lines[0].replace("\\", "")
        self.assertNotIn("main.community.reply.v1.Reply", normalized_sparkle)
        for marker in ("dynamic.v2.Dynamic", "view(unite)?", "community.service.dm", "polymer.app.search"):
            self.assertIn(marker, normalized_sparkle)

        import re
        mainlist_pattern = re.compile(mainlist.split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNotNone(mainlist_pattern.search("https://grpc.biliapi.net/bilibili.main.community.reply.v1.Reply/MainList"))
        self.assertIsNotNone(mainlist_pattern.search("https://app.bilibili.com/bilibili.main.community.reply.v9.Reply/MainList"))
        expected_boundaries = {
            "DynAll": ("/bilibili.app.dynamic.v1.Dynamic/DynAll", "/bilibili.app.dynamic.v2.Dynamic/DynAll", "/bilibili.app.dynamic.v9.Dynamic/DynAll"),
            "viewunite": ("/bilibili.app.view.v1.View/View", "/bilibili.app.viewunite.v2.View/View", "/bilibili.app.viewunite.v9.View/View"),
            "DmView": ("/bilibili.community.service.dm.v1.DM/DmView", "/bilibili.community.service.dm.v2.DM/DmView", "/bilibili.community.service.dm.v9.DM/DmView"),
            "SearchAll": ("/bilibili.polymer.app.search.v1.Search/SearchAll", "/bilibili.polymer.app.search.v2.Search/SearchAll", "/bilibili.polymer.app.search.v9.Search/SearchAll"),
        }
        for marker, _, narrowed in BILIBILI_PROTOBUF_DUPLICATE_PAIRS:
            pattern = re.compile(narrowed.split(" script-path=")[0].removeprefix("http-response "))
            v1, v2, v9 = expected_boundaries[marker]
            self.assertEqual(bool(pattern.search("https://app.bilibili.com" + v1)), marker == "DynAll")
            self.assertEqual(bool(pattern.search("https://app.bilibili.com" + v2)), marker != "DynAll")
            self.assertTrue(pattern.search("https://grpc.biliapi.net" + v9))
        again, second_changed = narrow_duplicate_bilibili_protobuf_triggers(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_restores_mainlist_after_previous_over_narrowing(self):
        from apply_local_overrides import (
            BILIBILI_PROTOBUF_MAINLIST_PREVIOUS_NARROWED_TRIGGER,
            BILIBILI_PROTOBUF_NON_DUPLICATE_TRIGGER,
            narrow_duplicate_bilibili_protobuf_triggers,
        )
        fixture = ["[Script]", BILIBILI_PROTOBUF_MAINLIST_PREVIOUS_NARROWED_TRIGGER, "[MITM]"]
        result, changed = narrow_duplicate_bilibili_protobuf_triggers(fixture)
        self.assertEqual(changed, 1)
        self.assertIn(BILIBILI_PROTOBUF_NON_DUPLICATE_TRIGGER, result)
        self.assertNotIn(BILIBILI_PROTOBUF_MAINLIST_PREVIOUS_NARROWED_TRIGGER, result)
        again, second_changed = narrow_duplicate_bilibili_protobuf_triggers(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_preserves_broad_rstore_triggers_when_sparkle_cover_is_absent(self):
        from apply_local_overrides import (
            BILIBILI_PROTOBUF_DUPLICATE_PAIRS, BILIBILI_PROTOBUF_NON_DUPLICATE_TRIGGER,
            narrow_duplicate_bilibili_protobuf_triggers,
        )
        fixture = ["[Script]"] + [original for _, original, _ in BILIBILI_PROTOBUF_DUPLICATE_PAIRS] + [BILIBILI_PROTOBUF_NON_DUPLICATE_TRIGGER, "[MITM]"]
        result, changed = narrow_duplicate_bilibili_protobuf_triggers(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_keeps_sparkle_mainlist_branch_without_rstore_cover(self):
        from apply_local_overrides import narrow_duplicate_bilibili_protobuf_triggers
        sparkle = self._fmz_trigger()
        result, changed = narrow_duplicate_bilibili_protobuf_triggers(["[Script]", sparkle, "[MITM]"])
        self.assertEqual(changed, 0)
        self.assertEqual(result, ["[Script]", sparkle, "[MITM]"])

    def test_fails_closed_on_unreviewed_protobuf_trigger_or_sparkle_coverage(self):
        from apply_local_overrides import BILIBILI_PROTOBUF_DUPLICATE_PAIRS, narrow_duplicate_bilibili_protobuf_triggers
        fmz_trigger = self._fmz_trigger()
        original = BILIBILI_PROTOBUF_DUPLICATE_PAIRS[0][1]
        drifted = original.replace("tag=BAICIZHAN", "tag=BAICIZHAN-CHANGED")
        with self.assertRaisesRegex(ValueError, "R-Store protobuf trigger variant changed"):
            narrow_duplicate_bilibili_protobuf_triggers(["[Script]", fmz_trigger, drifted, "[MITM]"])
        bad_fmz = fmz_trigger.replace(r"dynamic\.v2", r"dynamic\.v3")
        with self.assertRaisesRegex(ValueError, "Sparkle protobuf endpoint coverage changed"):
            narrow_duplicate_bilibili_protobuf_triggers(["[Script]", bad_fmz, original, "[MITM]"])


class XimalayaResponseTriggerScopeTests(unittest.TestCase):
    def _fixture(self):
        from apply_local_overrides import XIMALAYA_SCRIPT_TRIGGER_OLD_HOST_PREFIX
        script_url = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/xmly.js"
        specs = (
            ("tag=XMLY,", r"discovery-category\/customCategories"),
            ("tag=XMLY-2,", r"focus-mobile\/focusPic"),
            ("tag=XMLY-3,", r"discovery-feed\/v\d\/mix"),
            ("tag=XMLY-4,", r"discovery-category\/v\d/category"),
            ("tag=XMLY-5,", r"mobile-user\/v\d\/homePage"),
        )
        return ["[Script]"] + [
            "http-response " + XIMALAYA_SCRIPT_TRIGGER_OLD_HOST_PREFIX + path
            + " script-path=" + script_url + "," + tag + "requires-body=true"
            for tag, path in specs
        ] + ["[MITM]"]

    def test_narrows_only_five_known_ximalaya_response_handlers(self):
        import re
        from apply_local_overrides import (
            XIMALAYA_SCRIPT_TRIGGER_NEW_HOST_PREFIX,
            narrow_ximalaya_script_triggers,
        )
        fixture = self._fixture()
        result, changed = narrow_ximalaya_script_triggers(fixture)
        self.assertEqual(changed, 5)
        new_lines = [line for line in result if "AntiAd/xmly.js" in line]
        self.assertEqual(len(new_lines), 5)
        for line in new_lines:
            self.assertIn(XIMALAYA_SCRIPT_TRIGGER_NEW_HOST_PREFIX, line)
            self.assertIn("requires-body=true", line)
        pattern = re.compile(new_lines[0].split(" script-path=")[0].removeprefix("http-response "))
        self.assertTrue(pattern.search("https://m.ximalaya.com/discovery-category/customCategories"))
        self.assertTrue(pattern.search("https://adse.wsa.ximalaya.com/discovery-category/customCategories"))
        self.assertFalse(pattern.search("https://m.xima-example.com/discovery-category/customCategories"))
        self.assertFalse(pattern.search("https://m.ximalaya.com.example.net/discovery-category/customCategories"))
        again, second_changed = narrow_ximalaya_script_triggers(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_fails_closed_on_missing_or_drifted_ximalaya_script_inventory(self):
        from apply_local_overrides import narrow_ximalaya_script_triggers
        fixture = self._fixture()
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            narrow_ximalaya_script_triggers(fixture[:-2] + ["[MITM]"])
        drifted = list(fixture)
        drifted[1] = drifted[1].replace("customCategories", "changedEndpoint")
        with self.assertRaisesRegex(ValueError, "path changed"):
            narrow_ximalaya_script_triggers(drifted)


class XiaohongshuNativeDuplicateTriggerTests(unittest.TestCase):
    def _fixture(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES, XHS_HOMEFEED_NATIVE_OLD_RULE
        rstore_tags = {"XIAOHONGSHU", "XIAOHONGSHU-2", "XIAOHONGSHU-3", "XIAOHONGSHU-4", "XIAOHONGSHU-5", "XIAOHONGSHU-6", "XIAOHONGSHU-8"}
        scripts = [
            line for line in XHS_SCRIPT_TRIGGER_LINES
            if any(("tag=" + tag + ",") in line for tag in rstore_tags)
            or ('tag="小红书搜索页"' in line and any(marker in line.replace(chr(92), "") for marker in (
                "/search/(banner|hot)_list", "/search/(hint|trending)", "/search/notes"
            )))
        ]
        rewrites = [
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d\/note\/widgets response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d\/search\/banner_list$ response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d\/search\/hot_list$ response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d\/search\/hint response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d\/search\/trending\? response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/(?:edith|so)\.xiaohongshu\.com\/api\/sns\/v\d+\/search\/notes\? response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d\/system_service\/config\? response-body-json-jq '. as $o | try . catch $o'",
            r"^https:\/\/(?:edith|rec)\.xiaohongshu\.com\/api\/sns\/v\d+\/followfeed\? response-body-json-jq '. as $o | try (if (.data|type)==\"object\" then (if ((.data.items|type)==\"array\") then .data.items|=map(select(if type==\"object\" then (.recommend_reason!=\"recommend_user\") else false end)) else . end) else . end) catch $o'",
            r"^https:\/\/(?:edith|rec)\.xiaohongshu\.com\/api\/sns\/v2\/user\/followings\/followfeed response-body-json-jq '. as $o | try (if (.data|type)==\"object\" then (if ((.data.items|type)==\"array\") then .data.items|=map(select(if type==\"object\" then (.recommend_reason==\"friend_post\") else false end)) else . end) else . end) catch $o'",
            XHS_HOMEFEED_NATIVE_OLD_RULE,
        ]
        scripts = [line.replace("enable=xhs_enable", "enable=${xhs_enable}") for line in scripts]
        return ["[Rewrite]", *rewrites, "[Script]", *sorted(scripts), "[MITM]"]

    def test_removes_only_native_covered_rstore_search_and_widget_scripts(self):
        from apply_local_overrides import narrow_xiaohongshu_native_response_duplicates
        fixture = self._fixture()
        result, changed = narrow_xiaohongshu_native_response_duplicates(fixture)
        self.assertEqual(changed, 11)
        removed_tags = ("XIAOHONGSHU", "XIAOHONGSHU-3", "XIAOHONGSHU-4", "XIAOHONGSHU-5", "XIAOHONGSHU-6")
        self.assertFalse(any(any(("tag=" + tag + ",") in line for tag in removed_tags) for line in result))
        from apply_local_overrides import XHS_NARROWED_TRIGGER_LINES
        for narrowed in XHS_NARROWED_TRIGGER_LINES.values():
            self.assertIn(narrowed, result)
        import re
        user_follow = re.compile(XHS_NARROWED_TRIGGER_LINES["XIAOHONGSHU-2"].split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNotNone(user_follow.search("https://edith.xiaohongshu.com/api/sns/v1/user/followings/followfeed"))
        self.assertIsNone(user_follow.search("https://edith.xiaohongshu.com/api/sns/v2/user/followings/followfeed"))
        self.assertIsNotNone(user_follow.search("https://edith.xiaohongshu.com/api/sns/v3/user/followings/followfeed"))
        self.assertIsNotNone(user_follow.search("https://edith.xiaohongshu.com/api/sns/v10/user/followings/followfeed"))
        mixed_feed = re.compile(XHS_NARROWED_TRIGGER_LINES["XIAOHONGSHU-8"].split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNone(mixed_feed.search("https://edith.xiaohongshu.com/api/sns/v2/homefeed?"))
        self.assertIsNone(mixed_feed.search("https://rec.xiaohongshu.com/api/sns/v2/homefeed?"))
        self.assertIsNotNone(mixed_feed.search("https://www.xiaohongshu.com/api/sns/v2/homefeed?"))
        self.assertIsNotNone(mixed_feed.search("https://www.xiaohongshu.com/api/sns/v2/followfeed?"))
        self.assertIsNone(mixed_feed.search("https://edith.xiaohongshu.com/api/sns/v2/followfeed?"))
        self.assertIsNone(mixed_feed.search("https://rec.xiaohongshu.com/api/sns/v2/followfeed?"))
        from apply_local_overrides import XHS_HOMEFEED_NATIVE_RULE, XHS_HOMEFEED_NATIVE_OLD_RULE
        self.assertIn(XHS_HOMEFEED_NATIVE_RULE, result)
        self.assertFalse(any(line == XHS_HOMEFEED_NATIVE_OLD_RULE for line in result))
        from apply_local_overrides import XHS_HOMEFEED_NATIVE_RULE
        self.assertIn(XHS_HOMEFEED_NATIVE_RULE, result)
        self.assertFalse(any(line == XHS_HOMEFEED_NATIVE_OLD_RULE for line in result))
        fmz = [line for line in result if 'tag="小红书搜索页"' in line]
        self.assertEqual(len(fmz), 3)
        self.assertTrue(all(r"\.rnote\.com" in line for line in fmz))
        self.assertFalse(any(r"(xiaohongshu|rnote)" in line for line in fmz))
        again, second_changed = narrow_xiaohongshu_native_response_duplicates(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_preserves_scripts_when_native_search_coverage_is_missing(self):
        from apply_local_overrides import narrow_xiaohongshu_native_response_duplicates
        fixture = self._fixture()
        fixture = [line for line in fixture if "/search/hot_list" not in line.replace(chr(92), "") or "response-body-json-jq" not in line]
        self.assertEqual(narrow_xiaohongshu_native_response_duplicates(fixture), (fixture, 0))

    def test_fails_closed_on_changed_fmz_host_matcher(self):
        from apply_local_overrides import narrow_xiaohongshu_native_response_duplicates
        fixture = self._fixture()
        for i, line in enumerate(fixture):
            if 'tag="小红书搜索页"' in line and "/search/notes" in line.replace(chr(92), ""):
                fixture[i] = line.replace(r"(so|edith)\.(xiaohongshu|rnote)\.com", r"edith\.(xiaohongshu|rnote)\.com")
                break
        with self.assertRaisesRegex(ValueError, "FMZ search trigger inventory changed"):
            narrow_xiaohongshu_native_response_duplicates(fixture)


class XiaohongshuV3VideoNativeDedupTests(unittest.TestCase):
    def _fixture(self):
        from apply_local_overrides import XHS_SCRIPT_TRIGGER_LINES
        rstore = next(line for line in XHS_SCRIPT_TRIGGER_LINES if "tag=XIAOHONGSHU-7," in line)
        fmz = next(
            line for line in XHS_SCRIPT_TRIGGER_LINES
            if line.startswith("response if")
            and 'tag="小红书图片视频水印"' in line
            and "v2/note/feed" in line.replace(chr(92), "")
            and "v3/note/videofeed" in line.replace(chr(92), "")
        )
        native = (
            r"^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v3\/note\/videofeed "
            r"response-body-json-jq 'function_switch .disable_save=false .disable_watermark=true "
            r".disable_weibo_cover=true video_download'"
        )
        return ["[Rewrite]", native, "[Script]", rstore, fmz, "[MITM]"]

    def test_narrows_only_native_covered_v3_video_scripts(self):
        from apply_local_overrides import (
            XHS_V3_VIDEO_RSTORE_NARROWED_TRIGGER,
            XHS_V3_VIDEO_FMZ_NARROWED_TRIGGER,
            narrow_xiaohongshu_v3_video_native_duplicates,
        )
        import re
        fixture = self._fixture()
        result, changed = narrow_xiaohongshu_v3_video_native_duplicates(fixture)
        self.assertEqual(changed, 2)
        self.assertIn(XHS_V3_VIDEO_RSTORE_NARROWED_TRIGGER, result)
        self.assertIn(XHS_V3_VIDEO_FMZ_NARROWED_TRIGGER, result)
        rstore = re.compile(XHS_V3_VIDEO_RSTORE_NARROWED_TRIGGER.split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v3/note/videofeed"))
        self.assertIsNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v4/note/videofeed"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v1/note/videofeed"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v2/note/videofeed"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v5/note/videofeed"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v10/note/videofeed"))
        self.assertIsNone(rstore.search("https://www.xiaohongshu.com/api/sns/v1/note/imagefeed"))
        self.assertIsNone(rstore.search("https://rec.xiaohongshu.com/api/sns/v2/note/feed"))
        self.assertIsNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v10/note/video/save"))
        self.assertIsNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v2/note/live_photo/save"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v3/note/feed"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v11/note/video/save"))
        self.assertIsNotNone(rstore.search("https://edith.xiaohongshu.com/api/sns/v1/note/video/save"))
        fmz = re.compile(r"^https?://(?:(?:edith|rec|www)\.(?:xiaohongshu|rnote)\.com/api/sns/v2/note/feed\?|(?:edith|rec|www)\.rnote\.com/api/sns/v3/note/videofeed\?)")
        self.assertIsNotNone(fmz.search("https://edith.xiaohongshu.com/api/sns/v2/note/feed?"))
        self.assertIsNotNone(fmz.search("https://edith.rnote.com/api/sns/v2/note/feed?"))
        self.assertIsNotNone(fmz.search("https://rec.rnote.com/api/sns/v3/note/videofeed?"))
        self.assertIsNone(fmz.search("https://rec.xiaohongshu.com/api/sns/v3/note/videofeed?"))
        again, second_changed = narrow_xiaohongshu_v3_video_native_duplicates(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_preserves_scripts_without_native_v3_video_coverage(self):
        from apply_local_overrides import narrow_xiaohongshu_v3_video_native_duplicates
        fixture = self._fixture()
        fixture = [line for line in fixture if "v3/note/videofeed" not in line.replace(chr(92), "")]
        self.assertEqual(narrow_xiaohongshu_v3_video_native_duplicates(fixture), (fixture, 0))

    def test_fails_closed_when_native_v3_video_loses_a_required_operation(self):
        from apply_local_overrides import narrow_xiaohongshu_v3_video_native_duplicates
        fixture = self._fixture()
        fixture[1] = fixture[1].replace("function_switch", "other_switch")
        with self.assertRaisesRegex(ValueError, "no longer covers script behavior"):
            narrow_xiaohongshu_v3_video_native_duplicates(fixture)



class XiaohongshuV4AndCommentMigrationTests(unittest.TestCase):
    def _fixture(self):
        from apply_local_overrides import (
            XHS_FMZ_COMMENT_LIST_TRIGGER, XHS_FMZ_COMMENT_DOWNLOAD_TRIGGER,
            XHS_FMZ_V4_TRIGGER, XHS_RSTORE_COMMENT_DOWNLOAD_TRIGGER,
            XHS_RSTORE_COMMENT_TRIGGER, XHS_V3_VIDEO_RSTORE_NARROWED_TRIGGER,
        )
        v4_native = (
            r"^https:\/\/(?:edith|rec|www)\.xiaohongshu\.com\/api\/sns\/v4\/note\/videofeed "
            r"response-body-json-jq 'function_switch disable_save disable_watermark video_download has(\"ad\")'"
        )
        comment_native = (
            r"^https:\/\/edith\.xiaohongshu\.com\/api\/sns\/v\d+\/note\/comment\/list "
            r"response-body-json-jq 'comment_type media_source_type'"
        )
        return [
            "[Rewrite]", v4_native, comment_native,
            "[Script]", XHS_V3_VIDEO_RSTORE_NARROWED_TRIGGER,
            XHS_RSTORE_COMMENT_TRIGGER, XHS_FMZ_V4_TRIGGER,
            XHS_FMZ_COMMENT_LIST_TRIGGER, XHS_FMZ_COMMENT_DOWNLOAD_TRIGGER,
            XHS_RSTORE_COMMENT_DOWNLOAD_TRIGGER,
            "[MITM]",
        ]

    def test_migrates_v4_filter_into_cached_script_and_removes_duplicate_comment_jq(self):
        from apply_local_overrides import (
            XHS_FMZ_V4_LOCAL_TRIGGER, XHS_FMZ_COMMENT_LOCAL_TRIGGER,
            XHS_FMZ_COMMENT_DOWNLOAD_LOCAL_TRIGGER,
            XHS_RSTORE_COMMENT_DOWNLOAD_TRIGGER, XHS_FMZ_COMMENT_LIST_TRIGGER,
            XHS_RSTORE_COMMENT_TRIGGER_NARROWED,
            migrate_xiaohongshu_v4_and_comment_processing,
        )
        import re
        fixture = self._fixture()
        result, changed = migrate_xiaohongshu_v4_and_comment_processing(fixture)
        self.assertEqual(changed, 7)
        self.assertIn(XHS_FMZ_V4_LOCAL_TRIGGER, result)
        self.assertIn(XHS_FMZ_COMMENT_LOCAL_TRIGGER, result)
        self.assertIn(XHS_FMZ_COMMENT_DOWNLOAD_LOCAL_TRIGGER, result)
        self.assertNotIn(XHS_RSTORE_COMMENT_DOWNLOAD_TRIGGER, result)
        self.assertIn(XHS_RSTORE_COMMENT_TRIGGER_NARROWED, result)
        self.assertFalse(any("v4/note/videofeed" in line.replace(chr(92), "") and "response-body-json-jq" in line for line in result))
        self.assertFalse(any("/note/comment/list" in line.replace(chr(92), "") and "response-body-json-jq" in line for line in result))
        self.assertFalse(any("tag=XIAOHONGSHU-11," in line for line in result))
        self.assertTrue(any("v1/interaction/comment/video/download" in line.replace(chr(92), "") and "xiaohongshu-v4.js" in line for line in result))

        comment = re.compile(XHS_RSTORE_COMMENT_TRIGGER_NARROWED.split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNotNone(comment.search("https://edith.xiaohongshu.com/api/sns/v3/note/comment/list?"))
        self.assertIsNone(comment.search("https://edith.xiaohongshu.com/api/sns/v3/note/comment/sub_comments?"))
        self.assertIsNone(comment.search("https://edith.xiaohongshu.com/api/sns/v5/note/comment/list?"))
        self.assertIsNotNone(comment.search("https://edith.xiaohongshu.com/api/sns/v5/note/comment/sub_comments?"))
        self.assertIsNotNone(comment.search("https://edith.xiaohongshu.com/api/sns/v10/note/comment/list?"))

        again, second_changed = migrate_xiaohongshu_v4_and_comment_processing(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_fails_closed_on_v4_native_behavior_or_comment_version_drift(self):
        from apply_local_overrides import migrate_xiaohongshu_v4_and_comment_processing
        fixture = self._fixture()
        drifted = [line.replace("function_switch", "unknown_switch") if "v4/note/videofeed" in line.replace(chr(92), "") else line for line in fixture]
        with self.assertRaisesRegex(ValueError, "v4 native behavior changed"):
            migrate_xiaohongshu_v4_and_comment_processing(drifted)

        no_fmz_comment = [line for line in fixture if "v5/note/comment/list" not in line.replace(chr(92), "")]
        self.assertEqual(
            migrate_xiaohongshu_v4_and_comment_processing(no_fmz_comment),
            (no_fmz_comment, 0),
        )

    def test_local_v4_script_contains_the_merged_ad_filter_and_keeps_cache_paths(self):
        from pathlib import Path
        script = (Path(__file__).parent / "scripts" / "xiaohongshu" / "xiaohongshu-v4.js").read_text(encoding="utf-8")
        self.assertIn('item.model_type === "note"', script)
        self.assertIn('Object.prototype.hasOwnProperty.call(item, "ad")', script)
        self.assertIn('$.setdata(JSON.stringify(videoData), "redBookVideoFeed")', script)
        self.assertIn('items.length = write', script)
        self.assertIn('if (Array.isArray(obj.data))', script)
        self.assertIn('/v10/note/video/save', script)
        self.assertIn('/api/sns/v5/note/comment/list?', script)
        self.assertIn('/api/sns/v3/note/comment/sub_comments?', script)
        self.assertIn('/api/sns/v1/interaction/comment/video/download?', script)
        self.assertIn('fmz200.xiaohongshu.comments.videos.rsp', script)




    def test_prunes_only_mitm_entries_covered_by_existing_wildcards(self):
        from apply_local_overrides import remove_mitm_hosts_covered_by_wildcards
        hosts = [
            "*.bankcomm.com", "creditcard.bankcomm.com", "download1.bankcomm.com",
            "*.dianping.com", "m.dianping.com", "*.shuqireader.com",
            "message.shuqireader.com", "*.example.com", "example.com",
            "-blocked.example.com",
        ]
        kept, removed = remove_mitm_hosts_covered_by_wildcards(hosts)
        self.assertEqual(removed, 4)
        self.assertNotIn("creditcard.bankcomm.com", kept)
        self.assertNotIn("download1.bankcomm.com", kept)
        self.assertNotIn("m.dianping.com", kept)
        self.assertNotIn("message.shuqireader.com", kept)
        self.assertIn("example.com", kept)  # wildcard does not cover apex
        self.assertIn("-blocked.example.com", kept)

    def test_bankcomm_exact_mitm_hosts_are_fallbacks_only_when_wildcards_are_absent(self):
        from apply_local_overrides import REQUIRED_BANKCOMM_MITM_HOSTS, apply

        covered = apply(
            "[Rewrite]\n[Script]\n[MITM]\nhostname = *.bankcomm.cn, *.bankcomm.com\n"
        )
        covered_mitm = covered.split("[MITM]", 1)[1]
        self.assertIn("*.bankcomm.cn", covered_mitm)
        self.assertIn("*.bankcomm.com", covered_mitm)
        for host in REQUIRED_BANKCOMM_MITM_HOSTS:
            self.assertNotIn(host, covered_mitm)
        self.assertEqual(apply(covered), covered)

        uncovered = apply(
            "[Rewrite]\n[Script]\n[MITM]\nhostname = keep.example.com\n"
        )
        uncovered_mitm = uncovered.split("[MITM]", 1)[1]
        for host in REQUIRED_BANKCOMM_MITM_HOSTS:
            self.assertIn(host, uncovered_mitm)

    def test_removes_only_reviewed_rewrite_overlaps_and_is_idempotent(self):
        from apply_local_overrides import (
            REVIEWED_REWRITE_OVERLAP_PAIRS,
            remove_reviewed_rewrite_overlap_rules,
        )
        fixture = ["[Rewrite]"]
        for keep, remove in REVIEWED_REWRITE_OVERLAP_PAIRS:
            for canonical in keep:
                if canonical not in fixture:
                    fixture.append(canonical)
            fixture.extend(remove)
        fixture.append("[Script]")
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(fixture)
        self.assertEqual(removed, sum(len(shadows) for _, shadows in REVIEWED_REWRITE_OVERLAP_PAIRS))
        for keep, _ in REVIEWED_REWRITE_OVERLAP_PAIRS:
            for canonical in keep:
                self.assertIn(canonical, cleaned)
        for _, shadows in REVIEWED_REWRITE_OVERLAP_PAIRS:
            for shadow in shadows:
                self.assertNotIn(shadow, cleaned)
        self.assertEqual(remove_reviewed_rewrite_overlap_rules(cleaned), (cleaned, 0))



    def test_pdd_case_insensitive_specific_rules_remain_after_legacy_combined_matcher(self):
        from pathlib import Path
        from apply_local_overrides import PDD_IMAGE_CDN_AD_PATH_RULES, PDD_IMAGE_CDN_LEGACY_AD_PATH_RULES
        from optimize_cross_app_triggers import PDD_RULE
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        rewrite = plugin.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        legacy = PDD_IMAGE_CDN_LEGACY_AD_PATH_RULES[0]
        self.assertNotIn(legacy, rewrite)
        self.assertIn(PDD_RULE, rewrite)
        if PDD_RULE in rewrite:
            # The consolidated matcher replaces the two image-host-specific rules
            # while preserving their case-insensitive /mrk/ and /marketing_api/ scope.
            self.assertIn("images", PDD_RULE)
            self.assertIn("(?:mrk|marketing_api)", PDD_RULE)
            self.assertIn("/i then reject(404)", PDD_RULE)
        else:
            for rule in PDD_IMAGE_CDN_AD_PATH_RULES:
                self.assertIn(rule, rewrite)
                self.assertLess(rewrite.index(legacy), rewrite.index(rule))

    def test_preserves_earlier_specific_status_exceptions_before_broader_fallbacks(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        pic_specific = "^https?:\\/\\/pic\\.k\\.sohu\\.com\\/img8\\/wb\\/tj\\/ reject-200"
        pic_broad = "request if ${url} ~= /^https?:\\/\\/pic\\.k\\.sohu\\.com\\/img\\d\\/wb\\/tj\\// then reject(404)"
        issue_specific = "^https?:\\/\\/issuecdn\\.baidupcs\\.com\\/issue\\/netdisk\\/guanggao\\/ reject-200"
        issue_broad = "request if ${url} ~= /^https?:\\/\\/issuecdn\\.baidupcs\\.com\\/issue\\/netdisk\\/guanggao/ then reject(404)"
        elong_specific = "^https?:\\/\\/mobile-api2011\\.elong\\.com\\/adgateway\\/newad\\/list reject-dict"
        elong_broad = "^(?!(?i:https?:\\/\\/mobile-api2011\\.elong\\.com\\/adgateway\\/newad\\/list))(?:https?:\\/\\/mobile-api2011\\.elong\\.com\\/ad(?:v|gateway)) reject-200"
        self.assertIn(pic_specific, rewrite)
        self.assertIn(issue_specific, rewrite)
        self.assertIn(elong_specific, rewrite)
        self.assertLess(rewrite.index(pic_specific), rewrite.index(pic_broad))
        self.assertLess(rewrite.index(issue_specific), rewrite.index(issue_broad))
        self.assertLess(rewrite.index(elong_specific), rewrite.index(elong_broad))

    def test_rewrite_overlap_cleanup_fails_closed_without_canonical_cover(self):
        from apply_local_overrides import (
            REVIEWED_REWRITE_OVERLAP_PAIRS,
            remove_reviewed_rewrite_overlap_rules,
        )
        keep, remove = REVIEWED_REWRITE_OVERLAP_PAIRS[0]
        cleaned, removed = remove_reviewed_rewrite_overlap_rules(["[Rewrite]", *remove, "[Script]"])
        self.assertEqual(removed, 0)
        self.assertEqual(cleaned, ["[Rewrite]", *remove, "[Script]"])




class RewriteOverlapCleanupTests(unittest.TestCase):
    def test_pdd_query_matcher_survives_the_second_local_override_pass(self):
        from pathlib import Path
        from apply_local_overrides import apply
        from optimize_pinduoduo import QUERY_ENDPOINT_MARKER, QUERY_ENDPOINT_RULE, optimize_plugin

        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        first_pass = apply(plugin)
        optimized = optimize_plugin(first_pass)
        final = apply(optimized)

        self.assertIn(QUERY_ENDPOINT_MARKER, final)
        self.assertIn(QUERY_ENDPOINT_RULE, final)
        self.assertEqual(apply(final), final)

    def test_removes_wechat_endpoint_duplicates_only_when_broad_rule_survives(self):
        from apply_local_overrides import (
            WECHAT_RELATEDSEARCH_BROAD_RULE,
            WECHAT_RELATEDSEARCH_NARROW_RULE,
            WECHAT_MP_ENDPOINT_NARROW_RULE,
            remove_redundant_wechat_relatedsearch_rule,
        )
        fixture = ["[Rewrite]", WECHAT_RELATEDSEARCH_BROAD_RULE,
                   WECHAT_RELATEDSEARCH_NARROW_RULE,
                   WECHAT_MP_ENDPOINT_NARROW_RULE, "[Script]"]
        result, removed = remove_redundant_wechat_relatedsearch_rule(fixture)
        self.assertEqual(removed, 2)
        self.assertIn(WECHAT_RELATEDSEARCH_BROAD_RULE, result)
        self.assertNotIn(WECHAT_RELATEDSEARCH_NARROW_RULE, result)
        self.assertNotIn(WECHAT_MP_ENDPOINT_NARROW_RULE, result)
        self.assertEqual(remove_redundant_wechat_relatedsearch_rule(result), (result, 0))
        with self.assertRaisesRegex(ValueError, "broad matcher missing"):
            remove_redundant_wechat_relatedsearch_rule(
                ["[Rewrite]", WECHAT_MP_ENDPOINT_NARROW_RULE, "[Script]"]
            )

    def test_checked_in_plugin_applies_rewrite_overlap_cleanup_idempotently(self):
        from pathlib import Path
        from apply_local_overrides import (
            WECHAT_RELATEDSEARCH_NARROW_RULE,
            WECHAT_RELATEDSEARCH_BROAD_RULE,
            WECHAT_MP_ENDPOINT_NARROW_RULE,
            apply,
        )
        from optimize_pinduoduo import QUERY_ENDPOINT_RULE
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        self.assertIn(QUERY_ENDPOINT_RULE, result)
        self.assertNotIn(WECHAT_RELATEDSEARCH_NARROW_RULE, result)
        self.assertNotIn(WECHAT_MP_ENDPOINT_NARROW_RULE, result)
        self.assertIn(WECHAT_RELATEDSEARCH_BROAD_RULE, result)
        self.assertEqual(apply(result), result)


class DouyinNonSplashRewriteCleanupTests(unittest.TestCase):
    def test_removes_only_reviewed_non_ad_routes_and_preserves_shared_ad_rules(self):
        from apply_local_overrides import remove_douyin_non_splash_rewrite_rules
        non_ad = [
            r"request if ${url} ~= /^https?:\\/\\/gurd\\.snssdk\\.com\\/src\\/server\\/v\\d\\/package/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/.+\\.byteimg\\.com\\/tos-cn-i-1yzifmftcy\\/(.+)-jpeg\\.jpeg/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/.+\\.pstatp\\.com\\/bytecom\\/resource\\/track_log\\/src\\/.+/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/.+\\.snssdk\\.com\\/video\\/play\\/1\\/toutiao\\/.+\\/mp4/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/tnc3-alisc1\\.zijieapi\\.com\\/get_domains/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/p(b)?\\d\\.pstatp\\.com\\/origin/ then reject(404)",
        ]
        shared_ads = [
            r"request if ${url} ~= /^https?:\\/\\/.+\\.snssdk\\.com\\/api\\/ad\\/.+/ then reject(404)",
            r"request if ${url} ~= /^https?:\\/\\/.+\\.byteimg\\.com\\/ad-app-package/ then reject(404)",
            "DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT",
        ]
        fixture = ["[Rewrite]", *non_ad, *shared_ads, "[Rule]", "DOMAIN-SUFFIX,pangolin-sdk-toutiao.com,REJECT", "[Script]"]
        result, removed = remove_douyin_non_splash_rewrite_rules(fixture)
        self.assertEqual(removed, len(non_ad))
        for rule in non_ad:
            self.assertNotIn(rule, result)
        for rule in shared_ads:
            self.assertIn(rule, result)
        self.assertEqual(remove_douyin_non_splash_rewrite_rules(result), (result, 0))

    def test_checked_in_plugin_has_no_douyin_non_ad_routes_and_keeps_shared_ads(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        normalized = result.replace(chr(92), "").lower()
        for marker in (
            "gurd.snssdk.com/src/server/v",
            "byteimg.com/tos-cn-i-1yzifmftcy/",
            "pstatp.com/bytecom/resource/track_log/src/",
            "snssdk.com/video/play/1/toutiao/",
            "tnc3-alisc1.zijieapi.com/get_domains",
            "pstatp.com/origin",
        ):
            self.assertNotIn(marker, normalized)
        self.assertIn("snssdk.com/api/ad/", normalized)
        self.assertIn("byteimg.com/ad-app-package", normalized)
        self.assertIn("pangolin-sdk-toutiao.com", normalized)
        self.assertIn("tag=bytedance", normalized)
        self.assertIn("tag=bytedance-2", normalized)
        self.assertEqual(apply(result), result)



class AmapDuplicateRequestRewriteTests(unittest.TestCase):
    def test_removes_only_later_duplicate_or_subset_amap_request_filters(self):
        from apply_local_overrides import (
            AMAP_DUPLICATE_REQUEST_REWRITES,
            remove_redundant_amap_request_rewrites,
        )
        covering = list(dict.fromkeys(AMAP_DUPLICATE_REQUEST_REWRITES.values()))
        duplicates = list(AMAP_DUPLICATE_REQUEST_REWRITES.keys())
        unrelated = r"request if ${url} ~= /^https?:\\/\\/m5\\.amap\\.com\\/ws\\/keep/ then reject_dict(200)"
        fixture = ["[Rewrite]", *covering, *duplicates, unrelated]
        cleaned, removed = remove_redundant_amap_request_rewrites(fixture)
        self.assertEqual(removed, len(duplicates))
        for line in covering:
            self.assertIn(line, cleaned)
        for line in duplicates:
            self.assertNotIn(line, cleaned)
        self.assertIn(unrelated, cleaned)
        again, second_removed = remove_redundant_amap_request_rewrites(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)

    def test_fails_closed_when_an_earlier_amap_covering_rule_is_missing(self):
        from apply_local_overrides import (
            AMAP_DUPLICATE_REQUEST_REWRITES,
            remove_redundant_amap_request_rewrites,
        )
        # Use a strict-subset pair: only capture/non-capture-equivalent pairs may survive alone.
        duplicate, covering = list(AMAP_DUPLICATE_REQUEST_REWRITES.items())[2]
        with self.assertRaisesRegex(ValueError, "covering request rewrite missing"):
            remove_redundant_amap_request_rewrites(["[Rewrite]", duplicate])

    def test_keeps_priority_narrowed_residual_for_strict_subset_amap_matcher(self):
        import re
        from apply_local_overrides import (
            AMAP_DUPLICATE_REQUEST_REWRITES,
            _amap_request_rewrite_parts,
            remove_redundant_amap_request_rewrites,
        )
        duplicate, covering = list(AMAP_DUPLICATE_REQUEST_REWRITES.items())[2]
        pattern, flags, action = _amap_request_rewrite_parts(covering)
        body = re.sub(r"\\+/", "/", pattern).removeprefix("^")
        residual_pattern = (
            r"^(?!https://m5\.amap\.com/other)(?:" + body + ")"
        ).replace("/", r"\/")
        residual = (
            "request if ${url} ~= /" + residual_pattern
            + "/" + flags + " then " + action
        )
        cleaned, removed = remove_redundant_amap_request_rewrites([
            "[Rewrite]", duplicate, residual,
        ])
        self.assertEqual(removed, 0)
        self.assertIn(duplicate, cleaned)
        self.assertIn(residual, cleaned)


    def test_checked_in_plugin_cleanup_preserves_effective_amap_coverage(self):
        from pathlib import Path
        from apply_local_overrides import (
            AMAP_DUPLICATE_REQUEST_REWRITES,
            _amap_priority_residual_exists,
            _amap_request_rewrite_signature,
            apply,
        )
        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        cleaned = apply(plugin.read_text(encoding="utf-8"))
        cleaned_lines = cleaned.splitlines()
        for duplicate, covering in AMAP_DUPLICATE_REQUEST_REWRITES.items():
            has_duplicate = duplicate in cleaned
            has_covering = covering in cleaned
            has_priority_residual = _amap_priority_residual_exists(cleaned_lines, covering)
            if has_duplicate:
                # Source-priority consolidation may remove the literal base rule.
                # In that case the equivalent higher-priority rule or residual must
                # preserve the matcher's coverage; never discard it merely to lower count.
                self.assertTrue(
                    _amap_request_rewrite_signature(duplicate)
                    == _amap_request_rewrite_signature(covering)
                    or has_priority_residual,
                    f"uncovered Amap duplicate retained: {duplicate}",
                )
            else:
                self.assertTrue(
                    has_covering or has_priority_residual,
                    f"Amap duplicate removed without retained coverage: {duplicate}",
                )


if __name__ == "__main__":
    unittest.main()


class PinduoduoOrderEndpointVariantTests(unittest.TestCase):
    def test_removes_exact_known_order_blocks_without_query_delimiter(self):
        from apply_local_overrides import remove_pdd_order_endpoint_blocks
        known = [
            r"request if ${url} ~= /^https:\/\/api\.pinduoduo\.com\/api\/aristotle\/unrated_order_for_unreceived_tab/i then reject_dict(200)",
            r"request if ${url} ~= /^https:\/\/api\.pinduoduo\.com\/api\/aristotle\/query_order_list_tabs_element/i then reject_dict(200)",
            r"request if ${url} ~= /^https:\/\/api\.pinduoduo\.com\/api\/caterham\/v3\/query\/order_express_group/i then reject_dict(200)",
        ]
        fixture = ["[Rewrite]", *known, "[Script]"]
        result, removed = remove_pdd_order_endpoint_blocks(fixture)
        self.assertEqual(removed, 3)
        self.assertEqual(result, ["[Rewrite]", "[Script]"])
        self.assertEqual(remove_pdd_order_endpoint_blocks(result)[1], 0)

    def test_unknown_pdd_order_endpoint_variant_still_fails_closed(self):
        from apply_local_overrides import remove_pdd_order_endpoint_blocks
        unknown = r"request if ${url} ~= /^https:\/\/api\.pinduoduo\.com\/api\/aristotle\/query_order_list_tabs_element_v2/i then reject_dict(200)"
        with self.assertRaisesRegex(ValueError, "refusing unreviewed removal"):
            remove_pdd_order_endpoint_blocks(["[Rewrite]", unknown])



def _build_amap_unoptimized_fixture():
    from pathlib import Path
    from apply_amap_local_overrides import NATIVE_RESPONSE_SCRIPT_RULES
    plugin = Path(__file__).parent / "allAdRewrite.plugin"
    lines = plugin.read_text(encoding="utf-8").splitlines()
    # Model the current build output after the native bus-plan rule gains hkfRecommendPlans coverage.
    native_bus_rule = next(
        native for marker, _old, native in NATIVE_RESPONSE_SCRIPT_RULES
        if marker == "bus/plan/integrate"
    )
    bus_rule_indexes = [
        i for i, line in enumerate(lines)
        if "/ws/bus/plan/integrate" in line.replace(chr(92), "").lower() and "response.json.jq(" in line
    ]
    if len(bus_rule_indexes) == 1:
        lines[bus_rule_indexes[0]] = native_bus_rule
    markers = (
        "/ws/aos/perception/publictravel/beforenavi",
        "/ws/bus/plan/integrate",
        "/ws/shield/search/nearbyrec_smart",
        "/ws/promotion-web/resource",
    )
    for index, line in enumerate(lines):
        normalized = line.replace(chr(92), "").lower()
        if "/res/scripts/antiad/amap.js" in normalized and any(m in normalized for m in markers):
            lines[index] = line.replace("m[0-46-9]", "m" + chr(92) + "d")
    romeo = "https://raw.githubusercontent.com/ifflagged/Romeo/f056c091074a4c29ad0289d7d31f39d47a4ea3d1/Modules/JavaScript/ishowshu/amap/ishowshu_amap.js"
    duplicates = [
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/aos\/perception\/publicTravel\/beforeNavi\?/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/shield\/search\/nearbyrec_smart\?/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
        r'response if ${url} ~= /^https:\/\/m5-zb\.amap\.com\/ws\/promotion-web\/resource(\/home)?\?/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/bus\/plan\/integrate\?/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/valueadded\/alimama\/splash_screen/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/perception\/drive\/(?:routeInfo|routePlan)/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
        r'response if ${url} ~= /^https:\/\/m5\.amap\.com\/ws\/faas\/amap-navigation\/(card-service-plan-home|main-page)/i then script("' + romeo + r'") with tag="amap", timeout=60, requires_body=true',
    ]
    mitm_index = next(i for i, line in enumerate(lines) if line.strip() == "[MITM]")
    lines[mitm_index:mitm_index] = duplicates
    return lines


class BilibiliJsonNativeCoverageTests(unittest.TestCase):
    def test_narrows_only_native_covered_triggers_and_expands_native_filters(self):
        from apply_local_overrides import (
            BILIBILI_JSON_TRIGGER_PAIRS, BILIBILI_NATIVE_PREREQUISITE_MARKERS,
            BILIBILI_NATIVE_RULE_REPLACEMENTS, optimize_bilibili_json_native_coverage,
        )
        fmz_live = (
            r'response if ${url} ~= /^https?:\/\/api\.live\.bilibili\.com\/xlive\/(app-interface\/v2\/index\/feed|app-room\/v1\/index\/getInfoBy(Room|User))\?/i '
            r'then script("https://raw.githubusercontent.com/kokoryh/Sparkle/refs/heads/master/dist/bilibili.json.js") with tag="bilibili.live", requires_body=true'
        )
        account_trigger, account_narrowed = next(
            (original, narrowed)
            for tag, original, narrowed in BILIBILI_JSON_TRIGGER_PAIRS
            if tag == "BAICIZHAN-12"
        )
        pgc_trigger = (
            r"http-response ^https:\/\/api\.bilibili\.com\/pgc\/page\/(?:bangumi|cinema\/tab\?) "
            r"script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/bilibiliJson.js,tag=BAICIZHAN-7,requires-body=true"
        )
        skin_trigger = (
            r"http-response ^https:\/\/app\.bilibili\.com\/x\/resource\/show\/skin\? "
            r"script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/bilibiliJson.js,tag=BAICIZHAN-13,requires-body=true"
        )
        sparkle_mine_rule = (
            r'response if ${url} ~= /^https:\\/\\/app\\.bilibili\\.com\\/x\\/v2\\/account\\/mine\\?/ '
            r'then response.json.jq_file("https://raw.githubusercontent.com/kokoryh/Sparkle/refs/heads/master/jq/bilibili.mine.jq")'
        )
        fixture = ["[Rewrite]"]
        fixture.extend(BILIBILI_NATIVE_PREREQUISITE_MARKERS)
        fixture.extend(original for original, _ in BILIBILI_NATIVE_RULE_REPLACEMENTS)
        fixture.append(sparkle_mine_rule)
        fixture.append("[Script]")
        fixture.append(fmz_live)
        fixture.extend(original for _, original, _ in BILIBILI_JSON_TRIGGER_PAIRS)
        fixture.extend([pgc_trigger, skin_trigger, "[MITM]", "hostname = api.live.bilibili.com, app.bilibili.com"])
        result, changed = optimize_bilibili_json_native_coverage(fixture)
        self.assertEqual(changed, 8)
        for _, original, narrowed in BILIBILI_JSON_TRIGGER_PAIRS:
            self.assertNotIn(original, result)
            self.assertIn(narrowed, result)
        for original, updated in BILIBILI_NATIVE_RULE_REPLACEMENTS:
            self.assertNotIn(original, result)
            self.assertIn(updated, result)
        self.assertNotIn(account_trigger, result)
        self.assertIn(account_narrowed, result)
        self.assertIn(sparkle_mine_rule, result)  # Sparkle handles v2 mine; R-Store remains for other versions and myinfo.
        import re
        account_pattern = re.compile(account_narrowed.split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNone(account_pattern.search("https://app.bilibili.com/x/v2/account/mine?"))
        self.assertIsNotNone(account_pattern.search("https://app.bilibili.com/x/v2/account/mine/ipad?"))
        for version in ("v1", "v3", "v9", "v10", "v27"):
            self.assertIsNotNone(account_pattern.search(f"https://app.bilibili.com/x/{version}/account/mine?"))
            self.assertIsNotNone(account_pattern.search(f"https://app.bilibili.com/x/{version}/account/mine/ipad?"))
        self.assertIsNotNone(account_pattern.search("https://app.bilibili.com/x/v2/account/myinfo?"))
        self.assertIsNotNone(account_pattern.search("https://app.bilibili.com/x/v9/account/myinfo?"))
        splash_matcher = next(line for line in result if "tag=BAICIZHAN-11" in line)
        import re
        splash_pattern = re.compile(splash_matcher.split(" script-path=")[0].removeprefix("http-response "))
        self.assertIsNotNone(splash_pattern.search("https://app.bilibili.com/x/v3/splash/show?"))
        self.assertIsNotNone(splash_pattern.search("https://app.bilibili.com/x/v2/splash/brand/list?"))
        self.assertIsNone(splash_pattern.search("https://app.bilibili.com/x/v2/splash/show?"))
        self.assertIsNone(splash_pattern.search("https://app.bilibili.com/x/v2/splash/list?"))
        again, second_changed = optimize_bilibili_json_native_coverage(result)
        self.assertEqual(second_changed, 0)
        self.assertEqual(again, result)

    def test_noops_when_no_rstore_bilibili_json_script_is_present(self):
        from apply_local_overrides import optimize_bilibili_json_native_coverage
        fixture = ["[Rewrite]", "response if unrelated then response.body.mock(404)", "[Script]", "[MITM]"]
        result, changed = optimize_bilibili_json_native_coverage(fixture)
        self.assertEqual(changed, 0)
        self.assertEqual(result, fixture)

    def test_preserves_rstore_json_triggers_when_retired_fmz_live_handler_is_absent(self):
        from apply_local_overrides import (
            BILIBILI_JSON_TRIGGER_PAIRS, BILIBILI_NATIVE_PREREQUISITE_MARKERS,
            BILIBILI_NATIVE_RULE_REPLACEMENTS, optimize_bilibili_json_native_coverage,
        )
        fixture = [
            "[Rewrite]", *BILIBILI_NATIVE_PREREQUISITE_MARKERS,
            *(old for old, _ in BILIBILI_NATIVE_RULE_REPLACEMENTS),
            "[Script]", *(original for _, original, _ in BILIBILI_JSON_TRIGGER_PAIRS),
            "[MITM]",
        ]
        self.assertEqual(optimize_bilibili_json_native_coverage(fixture), (fixture, 0))

    def test_fails_closed_when_native_or_sparkle_coverage_changes(self):
        from apply_local_overrides import (
            BILIBILI_JSON_TRIGGER_PAIRS, BILIBILI_NATIVE_PREREQUISITE_MARKERS,
            BILIBILI_NATIVE_RULE_REPLACEMENTS, optimize_bilibili_json_native_coverage,
        )
        fmz_live = (
            r'response if ${url} ~= /^https?:\/\/api\.live\.bilibili\.com\/xlive\/(app-interface\/v2\/index\/feed|app-room\/v1\/index\/getInfoBy(Room|User))\?/i '
            r'then script("https://raw.githubusercontent.com/kokoryh/Sparkle/refs/heads/master/dist/bilibili.json.js") with tag="bilibili.live", requires_body=true'
        )
        pgc_trigger = (
            r"http-response ^https:\/\/api\.bilibili\.com\/pgc\/page\/(?:bangumi|cinema\/tab\?) "
            r"script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/bilibiliJson.js,tag=BAICIZHAN-7,requires-body=true"
        )
        skin_trigger = (
            r"http-response ^https:\/\/app\.bilibili\.com\/x\/resource\/show\/skin\? "
            r"script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/bilibiliJson.js,tag=BAICIZHAN-13,requires-body=true"
        )
        fixture = ["[Rewrite]", *BILIBILI_NATIVE_PREREQUISITE_MARKERS,
                   *(old for old, _ in BILIBILI_NATIVE_RULE_REPLACEMENTS),
                   "[Script]", fmz_live,
                   *(old for _, old, _ in BILIBILI_JSON_TRIGGER_PAIRS),
                   pgc_trigger, skin_trigger, "[MITM]"]
        changed_trigger = BILIBILI_JSON_TRIGGER_PAIRS[0][1].replace("tag=BAICIZHAN-8", "tag=BAICIZHAN-8-NEW")
        drifted = [changed_trigger if line == BILIBILI_JSON_TRIGGER_PAIRS[0][1] else line for line in fixture]
        with self.assertRaisesRegex(ValueError, "trigger variant changed"):
            optimize_bilibili_json_native_coverage(drifted)

        bad_fmz = fmz_live.replace(r"app-room\/v1", r"app-room\/v3")
        bad_fmz_fixture = [bad_fmz if line == fmz_live else line for line in fixture]
        with self.assertRaisesRegex(ValueError, "live JSON native coverage changed"):
            optimize_bilibili_json_native_coverage(bad_fmz_fixture)

        missing_native = [line for line in fixture if line != BILIBILI_NATIVE_RULE_REPLACEMENTS[0][0]]
        with self.assertRaisesRegex(ValueError, "native response rule changed"):
            optimize_bilibili_json_native_coverage(missing_native)



    def test_amap_response_script_overlap_cleanup_preserves_coverage_and_reduces_body_scripts(self):
        from pathlib import Path
        from apply_local_overrides import (
            apply, AMAP_VERSIONED_RSTORE_SCRIPT_MARKERS,
            AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS,
            optimize_amap_response_script_overlaps,
        )
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        original = plugin.read_text(encoding="utf-8")
        fixture = _build_amap_unoptimized_fixture()
        result, removed = optimize_amap_response_script_overlaps(fixture)
        self.assertEqual(removed, 7)
        script = "\n".join(result).split("[Script]", 1)[1].split("[MITM]", 1)[0]
        for marker in AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS:
            self.assertFalse(any(
                marker in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
                for line in script.splitlines()
            ), marker)
        self.assertFalse(any(
            "/ws/bus/plan/integrate" in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
            for line in script.splitlines()
        ))
        # The consolidated Amap handler owns all four routes in one matcher.
        canonical_rows = [
            line for line in script.splitlines()
            if "AMAP-CONSOLIDATED" in line and "scripts/amap/amap.js" in line
        ]
        self.assertEqual(len(canonical_rows), 1)
        canonical = canonical_rows[0]
        for token in ("beforeNavi", "bus/plan/integrate", "nearbyrec_smart", "promotion-web/resource"):
            self.assertIn(token.lower(), canonical.replace(chr(92), "").lower())
        self.assertIn("m[0-46-9]", canonical)
        self.assertIn(r"m\d", canonical)
        self.assertIn("scripts/amap/amap.js", script)
        second, second_removed = optimize_amap_response_script_overlaps(result)
        self.assertEqual(second, result)
        self.assertEqual(second_removed, 0)
        generated = apply(original)
        self.assertEqual(generated, apply(generated))

    def test_amap_overlap_cleanup_preserves_original_when_canonical_cover_is_missing(self):
        from pathlib import Path
        from apply_local_overrides import (
            AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS,
            optimize_amap_response_script_overlaps,
        )
        plugin = Path(__file__).parent / "allAdRewrite.plugin"
        lines = _build_amap_unoptimized_fixture()
        before_marker = AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS[0]
        without_native = [
            line for line in lines
            if not (before_marker in line.replace(chr(92), "").lower() and "response.json.jq(" in line)
        ]
        preserved, _ = optimize_amap_response_script_overlaps(without_native)
        preserved_script = "\n".join(preserved).split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertTrue(any(
            before_marker in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
            for line in preserved_script.splitlines()
        ))
        nearby_marker = AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS[1]
        without_local = [
            line for line in lines if "AMAP-CONSOLIDATED" not in line
        ]
        preserved, _ = optimize_amap_response_script_overlaps(without_local)
        preserved_script = "\n".join(preserved).split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertTrue(any(
            nearby_marker in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
            for line in preserved_script.splitlines()
        ))
        route_marker = AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS[-1]
        without_route_local = [
            line for line in lines if "AMAP-CONSOLIDATED" not in line
        ]
        preserved, _ = optimize_amap_response_script_overlaps(without_route_local)
        preserved_script = "\n".join(preserved).split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertTrue(any(
            route_marker in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
            for line in preserved_script.splitlines()
        ))
        splash_marker = "/ws/valueadded/alimama/splash_screen"
        without_splash_local = [
            line for line in lines if "AMAP-CONSOLIDATED" not in line
        ]
        preserved, _ = optimize_amap_response_script_overlaps(without_splash_local)
        preserved_script = "\n".join(preserved).split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertTrue(any(
            splash_marker in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
            for line in preserved_script.splitlines()
        ))
        # Keep the script if the native jq rule no longer covers hkfRecommendPlans.
        without_hkf = [
            line.replace("hkfRecommendPlans", "unreviewedField")
            if "/ws/bus/plan/integrate" in line.replace(chr(92), "").lower() and "response.json.jq(" in line
            else line
            for line in lines
        ]
        preserved, _ = optimize_amap_response_script_overlaps(without_hkf)
        preserved_script = "\n".join(preserved).split("[Script]", 1)[1].split("[MITM]", 1)[0]
        self.assertTrue(any(
            "/ws/bus/plan/integrate" in line.replace(chr(92), "").lower() and "ishowshu_amap.js" in line.lower()
            for line in preserved_script.splitlines()
        ))

    def test_amap_overlap_cleanup_rejects_ambiguous_duplicate_canonical_handlers(self):
        from apply_local_overrides import (
            AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS,
            optimize_amap_response_script_overlaps,
        )
        marker = AMAP_ISHOWSHU_REDUNDANT_SCRIPT_MARKERS[1]
        canonical = (
            'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/shield\\/search\\/nearbyrec_smart\\?/i '
            'then script("https://raw.githubusercontent.com/XcvcvX/loon-change/main/sources/amap/rucu6_amap.js") '
            'with tag="local", requires_body=true'
        )
        fixture = [
            "[Rewrite]",
            "[Script]",
            canonical,
            canonical,
            "[MITM]",
        ]
        with self.assertRaisesRegex(ValueError, "duplicate canonical local Amap trigger"):
            optimize_amap_response_script_overlaps(fixture)


class PinduoduoHomepageNativeConsolidationTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        self.plugin = Path(__file__).parent / "allAdRewrite.plugin"
        self.lines = self.plugin.read_text(encoding="utf-8").splitlines()

    def test_replaces_split_native_and_script_homepage_processing_with_one_jq_pass(self):
        from apply_local_overrides import (
            PDD_HOMEPAGE_NATIVE_JQ_RULE,
            consolidate_pdd_homepage_native_response,
        )
        from apply_local_overrides import PDD_HOMEPAGE_NATIVE_JQ_RULE, PDD_LOCAL_HOMEPAGE_TRIGGER
        fixture = ["[Rewrite]", PDD_HOMEPAGE_NATIVE_JQ_RULE, "[Script]", PDD_LOCAL_HOMEPAGE_TRIGGER, "[MITM]"]
        result, removed = consolidate_pdd_homepage_native_response(fixture)
        self.assertEqual(removed, 1)
        self.assertIn(PDD_HOMEPAGE_NATIVE_JQ_RULE, result)
        self.assertFalse(any("scripts/pinduoduo/pdd-homepage.js" in line for line in result))
        self.assertEqual(consolidate_pdd_homepage_native_response(result), (result, 0))

    def test_pdd_native_jq_covers_all_homepage_cleanup_paths_without_js_asset(self):
        from pathlib import Path
        from apply_local_overrides import PDD_HOMEPAGE_NATIVE_JQ_RULE
        root = Path(__file__).parent
        self.assertFalse((root / "scripts/pinduoduo/pdd-homepage.js").exists())
        for marker in (
            "result.dy_module.irregular_banner_dy",
            "result.icon_set",
            "result.search_bar_hot_query",
            ".result.bottom_tabs",
            ".result.buffer_bottom_tabs",
            ".result.all_top_opts? |=",
            ".result.module_order",
            "irregular_banner",
            "recommend_fresh_info",
            "timeline",
        ):
            self.assertIn(marker, PDD_HOMEPAGE_NATIVE_JQ_RULE)
        self.assertEqual(PDD_HOMEPAGE_NATIVE_JQ_RULE.count("response.json.jq("), 1)
        self.assertNotIn("response.json.delete(", PDD_HOMEPAGE_NATIVE_JQ_RULE)


    def test_pdd_homepage_jq_filter_compiles_and_matches_expected_semantics(self):
        import json
        import shutil
        import subprocess
        from apply_local_overrides import PDD_HOMEPAGE_NATIVE_JQ_RULE
        if not shutil.which("jq"):
            self.skipTest("jq CLI is unavailable")
        expression = PDD_HOMEPAGE_NATIVE_JQ_RULE.split('response.json.jq("', 1)[1].rsplit('")', 1)[0]
        expression = expression.replace(chr(92) + '"', '"')
        sample = {
            "result": {
                "dy_module": {"irregular_banner_dy": {}, "keep": True},
                "icon_set": {},
                "search_bar_hot_query": [],
                "bottom_tabs": [
                    {"title": "首页", "link": "index.html"},
                    {"title": "多多视频", "link": "video.html"},
                    {"title": "聊天", "link": "chat_list.html"},
                    {"title": "个人中心", "link": "personal.html"},
                    {"title": "错误标题", "link": "chat_list.html"},
                ],
                "buffer_bottom_tabs": [
                    {"link": "personal.html"}, {"link": "video.html"}
                ],
                "all_top_opts": [{"image": "ad"}],
                "module_order": [
                    {"module_name": "ad_module"},
                    {"module_name": "goods"},
                    None,
                ],
            }
        }
        result = subprocess.run(
            ["jq", expression],
            input=json.dumps(sample, ensure_ascii=False),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        data = output["result"]
        self.assertNotIn("irregular_banner_dy", data["dy_module"])
        self.assertNotIn("icon_set", data)
        self.assertNotIn("search_bar_hot_query", data)
        self.assertEqual([x["title"] for x in data["bottom_tabs"]], ["首页", "聊天", "个人中心"])
        self.assertEqual(data["buffer_bottom_tabs"], [{"link": "personal.html"}])
        self.assertEqual(data["all_top_opts"], [])
        self.assertEqual(data["module_order"], [{"module_name": "goods"}])

    def test_pdd_homepage_native_rule_is_preserved_without_local_script_trigger(self):
        from apply_local_overrides import consolidate_pdd_homepage_native_response
        without_script = [
            line for line in self.lines
            if "scripts/pinduoduo/pdd-homepage.js" not in line
        ]
        result, removed = consolidate_pdd_homepage_native_response(without_script)
        self.assertEqual(removed, 0)
        self.assertEqual(result, without_script)

    def test_pdd_reviewed_upstream_jq_variant_is_replaced_by_complete_canonical_rule(self):
        from apply_local_overrides import (
            PDD_HOMEPAGE_LEGACY_NATIVE_RULE,
            PDD_HOMEPAGE_NATIVE_JQ_RULE,
            PDD_LOCAL_HOMEPAGE_TRIGGER,
            consolidate_pdd_homepage_native_response,
        )
        fixture = ["[Rewrite]", PDD_HOMEPAGE_LEGACY_NATIVE_RULE, "[Script]", PDD_LOCAL_HOMEPAGE_TRIGGER, "[MITM]"]
        result, removed = consolidate_pdd_homepage_native_response(fixture)
        self.assertEqual(removed, 1)
        self.assertIn(PDD_HOMEPAGE_NATIVE_JQ_RULE, result)
        self.assertNotIn(PDD_HOMEPAGE_LEGACY_NATIVE_RULE, result)
        self.assertFalse(any("pdd-homepage.js" in line for line in result))

    def test_pdd_legacy_script_is_migrated_to_native_jq_even_when_upstream_jq_is_missing(self):
        from apply_local_overrides import (
            PDD_LOCAL_HOMEPAGE_TRIGGER,
            PDD_HOMEPAGE_NATIVE_JQ_RULE,
            consolidate_pdd_homepage_native_response,
        )
        fixture = ["[Rewrite]", "[Script]", PDD_LOCAL_HOMEPAGE_TRIGGER, "[MITM]"]
        result, removed = consolidate_pdd_homepage_native_response(fixture)
        self.assertEqual(removed, 1)
        self.assertIn(PDD_HOMEPAGE_NATIVE_JQ_RULE, result)
        self.assertFalse(any("pdd-homepage.js" in line for line in result))
        self.assertEqual(sum("response.json.jq(" in line and "api.pinduoduo.com" in line.replace(chr(92), "") for line in result), 1)
        self.assertEqual(consolidate_pdd_homepage_native_response(result), (result, 0))

    def test_pdd_upstream_script_consolidation_always_emits_native_rule(self):
        from apply_local_overrides import (
            PDD_RSTORE_HOMEPAGE_TRIGGER,
            PDD_ISHOWSHU_HOMEPAGE_TRIGGER,
            PDD_HOMEPAGE_NATIVE_JQ_RULE,
            consolidate_pdd_homepage_script,
        )
        fixture = ["[Rewrite]", "[Script]", PDD_RSTORE_HOMEPAGE_TRIGGER, PDD_ISHOWSHU_HOMEPAGE_TRIGGER, "[MITM]"]
        result, removed = consolidate_pdd_homepage_script(fixture)
        self.assertEqual(removed, 2)
        from apply_local_overrides import consolidate_pdd_homepage_native_response
        result, native_removed = consolidate_pdd_homepage_native_response(result)
        self.assertEqual(native_removed, 1)
        self.assertIn(PDD_HOMEPAGE_NATIVE_JQ_RULE, result)
        self.assertFalse(any("pdd-homepage.js" in line or "ishowshu_pdd.js" in line for line in result))

    def test_pdd_homepage_native_rule_fails_closed_on_drift_or_duplicates(self):
        from apply_local_overrides import consolidate_pdd_homepage_native_response
        from apply_local_overrides import PDD_HOMEPAGE_NATIVE_JQ_RULE, PDD_LOCAL_HOMEPAGE_TRIGGER
        fixture = ["[Rewrite]", PDD_HOMEPAGE_NATIVE_JQ_RULE, "[Script]", PDD_LOCAL_HOMEPAGE_TRIGGER, "[MITM]"]
        changed = [
            line.replace("result.all_top_opts", "result.all_top_options")
            if "alexa" in line and "response.json.jq" in line else line
            for line in fixture
        ]
        with self.assertRaisesRegex(ValueError, "Pinduoduo homepage native rule changed"):
            consolidate_pdd_homepage_native_response(changed)
        duplicate = list(fixture)
        native = PDD_HOMEPAGE_NATIVE_JQ_RULE
        script_index = next(i for i, line in enumerate(duplicate) if line.strip() == "[Script]")
        duplicate.insert(script_index, native)
        deduplicated, removed = consolidate_pdd_homepage_native_response(duplicate)
        self.assertEqual(removed, 1)
        self.assertEqual(sum("response.json.jq(" in line for line in deduplicated), 1)
        self.assertFalse(any("pdd-homepage.js" in line for line in deduplicated))

        conflicting = list(duplicate)
        conflicting.insert(script_index, native.replace("all_top_opts", "all_top_options"))
        with self.assertRaisesRegex(ValueError, "native rule changed"):
            consolidate_pdd_homepage_native_response(conflicting)


class ShadowedAmdcResponseTriggerTests(unittest.TestCase):
    def setUp(self):
        self.rstore = r"http-response ^https?:\/\/amdc\.m\.taobao\.com\/amdc\/mobileDispatch$ script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/amdc.js,tag=ALIBABA"
        self.wool = r'response if ${url} ~= /^https?:\/\/amdc\.m\.taobao\.com\/amdc\/mobileDispatch$/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/header.js") with enable=\${cdnngogo_enable}, tag="菜鸟裹裹", timeout=60'
        self.unrelated = r'response if ${url} ~= /^https?:\/\/cn-acs\.m\.cainiao\.com\/gw\/mtop\.cainiao\.guoguo\.nbnetflow\.ads\.m?show\.cn/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/cainiao/cainiao.js") with enable=\${cdnngogo_enable}, requires_body=true'

    def test_removes_only_later_shadowed_wool_amdc_handler(self):
        from apply_local_overrides import remove_shadowed_amdc_response_trigger
        lines = ["[Script]", self.rstore, self.wool, self.unrelated, "[MITM]"]
        result, changed = remove_shadowed_amdc_response_trigger(lines)
        self.assertEqual(changed, 1)
        self.assertIn(self.rstore, result)
        self.assertNotIn(self.wool, result)
        self.assertIn(self.unrelated, result)
        self.assertEqual(result[1], self.rstore)

    def test_is_idempotent_and_preserves_wool_without_earlier_rstore_handler(self):
        from apply_local_overrides import remove_shadowed_amdc_response_trigger
        lines = ["[Script]", self.rstore, self.wool, "[MITM]"]
        result, changed = remove_shadowed_amdc_response_trigger(lines)
        self.assertEqual(changed, 1)
        again, changed_again = remove_shadowed_amdc_response_trigger(result)
        self.assertEqual((again, changed_again), (result, 0))
        only_wool, removed = remove_shadowed_amdc_response_trigger(["[Script]", self.wool, "[MITM]"])
        self.assertEqual((only_wool, removed), (["[Script]", self.wool, "[MITM]"], 0))

    def test_preserves_both_if_wool_is_first(self):
        from apply_local_overrides import remove_shadowed_amdc_response_trigger
        lines = ["[Script]", self.wool, self.rstore, "[MITM]"]
        result, changed = remove_shadowed_amdc_response_trigger(lines)
        self.assertEqual((result, changed), (lines, 0))

    def test_fails_closed_on_duplicates_or_matcher_drift(self):
        from apply_local_overrides import remove_shadowed_amdc_response_trigger
        duplicate = ["[Script]", self.rstore, self.wool, self.wool, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate AMDC"):
            remove_shadowed_amdc_response_trigger(duplicate)
        drift = self.wool.replace("mobileDispatch", "differentDispatch")
        with self.assertRaisesRegex(ValueError, "matcher changed"):
            remove_shadowed_amdc_response_trigger(["[Script]", self.rstore, drift, "[MITM]"])

    def test_checked_in_plugin_removes_only_shadowed_amdc_entry(self):
        from pathlib import Path
        from apply_local_overrides import apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        lines = [line for line in result.splitlines() if r"amdc\.m\.taobao\.com" in line.lower() and ("res/scripts/antiad/amdc.js" in line.lower() or "scripts/header.js" in line.lower())]
        self.assertEqual(len(lines), 1)
        self.assertIn("res/scripts/antiad/amdc.js", lines[0].lower())
        self.assertNotIn("scripts/header.js", lines[0].lower())
        self.assertIn("Scripts/cainiao/cainiao.js", result)


class CrossSyntaxShadowedResponseTriggerTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import SHADOWED_CROSS_SYNTAX_RESPONSE_PAIRS
        self.pairs = SHADOWED_CROSS_SYNTAX_RESPONSE_PAIRS
        self.lines = ["[Script]"]
        self.legacy = []
        self.v2 = []
        for name, legacy_script, v2_script, matcher, _ in self.pairs:
            legacy = "http-response " + matcher + " script-path=https://raw.githubusercontent.com/zirawell/R-Store/main/" + legacy_script + ",tag=RSTORE"
            v2 = 'response if ${url} ~= /' + matcher + '/i then script("https://raw.githubusercontent.com/fmz200/wool_scripts/main/' + v2_script + '") with tag="WOOL"'
            self.legacy.append(legacy)
            self.v2.append(v2)
            self.lines.extend([legacy, v2])
        self.lines.append("[MITM]")

    def test_removes_all_seven_later_cross_syntax_handlers_only(self):
        from apply_local_overrides import remove_shadowed_cross_syntax_response_triggers
        result, changed = remove_shadowed_cross_syntax_response_triggers(self.lines)
        self.assertEqual(changed, 7)
        for legacy, v2 in zip(self.legacy, self.v2):
            self.assertIn(legacy, result)
            self.assertNotIn(v2, result)
        self.assertEqual(sum("http-response " in line for line in result), 7)

    def test_is_idempotent(self):
        from apply_local_overrides import remove_shadowed_cross_syntax_response_triggers
        result, changed = remove_shadowed_cross_syntax_response_triggers(self.lines)
        again, changed_again = remove_shadowed_cross_syntax_response_triggers(result)
        self.assertEqual(changed, 7)
        self.assertEqual((again, changed_again), (result, 0))

    def test_preserves_later_handler_if_order_is_reversed(self):
        from apply_local_overrides import remove_shadowed_cross_syntax_response_triggers
        pair = self.pairs[0]
        _, legacy, v2, matcher, _ = pair
        legacy_line = self.legacy[0]
        v2_line = self.v2[0]
        lines = ["[Script]", v2_line, legacy_line, "[MITM]"]
        result, changed = remove_shadowed_cross_syntax_response_triggers(lines)
        self.assertEqual((result, changed), (lines, 0))

    def test_fails_closed_on_matcher_drift_or_duplicate_handlers(self):
        from apply_local_overrides import remove_shadowed_cross_syntax_response_triggers
        drift = list(self.lines)
        drift[2] = drift[2].replace(r"publish\/get_bubble", r"publish\/get_bubble2")
        with self.assertRaisesRegex(ValueError, "SMZDM article bubble response matcher changed"):
            remove_shadowed_cross_syntax_response_triggers(drift)
        duplicate = list(self.lines)
        duplicate.insert(4, duplicate[2])
        with self.assertRaisesRegex(ValueError, "duplicate SMZDM article bubble"):
            remove_shadowed_cross_syntax_response_triggers(duplicate)

    def test_checked_in_plugin_has_no_shadowed_cross_syntax_pairs(self):
        from pathlib import Path
        from apply_local_overrides import apply, SHADOWED_CROSS_SYNTAX_RESPONSE_PAIRS
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        for name, legacy_script, v2_script, _, search_markers in SHADOWED_CROSS_SYNTAX_RESPONSE_PAIRS:
            candidates = [
                line for line in result.splitlines()
                if all(marker.lower() in line.replace(chr(92), "").lower() for marker in search_markers)
            ]
            legacy_markers = (legacy_script.lower(),)
            if name in ("SMZDM article bubble", "SMZDM wallet home"):
                legacy_markers += ("scripts/smzdm/smzdm.js",)
            legacy = [
                line for line in candidates
                if any(marker in line.lower() for marker in legacy_markers)
                and line.lower().startswith("http-response ")
            ]
            v2 = [line for line in candidates if v2_script.lower() in line.lower() and line.lower().startswith("response if ")]
            self.assertEqual(len(legacy), 1)
            self.assertEqual(v2, [])


class PupuLocalResponseOptimizationTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import (
            PUPU_REMOTE_SCRIPT_URL,
            PUPU_LOCAL_SCRIPT_URL,
            PUPU_RESPONSE_MATCHERS_BEFORE,
            PUPU_RESPONSE_MATCHERS_AFTER,
        )
        from apply_local_overrides import _pupu_response_rule_lines
        self.old_rules = _pupu_response_rule_lines(PUPU_REMOTE_SCRIPT_URL, PUPU_RESPONSE_MATCHERS_BEFORE)
        self.new_rules = _pupu_response_rule_lines(PUPU_LOCAL_SCRIPT_URL, PUPU_RESPONSE_MATCHERS_AFTER)
        self.fixture = ["[Script]", *self.old_rules, "[MITM]"]

    def test_migrates_exactly_six_pupu_rules_and_preserves_body_processing(self):
        from apply_local_overrides import migrate_pupu_response_script_to_local
        result, changed = migrate_pupu_response_script_to_local(self.fixture)
        self.assertEqual(changed, 6)
        self.assertEqual(sum("scripts/pupu/pupu-splash.js" in line for line in result), 6)
        self.assertFalse(any("Scripts/PupuSplashAds.js" in line for line in result))
        self.assertTrue(all("requires_body=true" in line for line in result if "scripts/pupu/pupu-splash.js" in line))
        self.assertTrue(all(rule in result for rule in self.new_rules))
        self.assertIn("[MITM]", result)

    def test_is_idempotent(self):
        from apply_local_overrides import migrate_pupu_response_script_to_local
        migrated, changed = migrate_pupu_response_script_to_local(self.fixture)
        again, changed_again = migrate_pupu_response_script_to_local(migrated)
        self.assertEqual(changed, 6)
        self.assertEqual((again, changed_again), (migrated, 0))

    def test_fails_closed_on_missing_drifted_duplicate_or_mixed_inventory(self):
        from apply_local_overrides import migrate_pupu_response_script_to_local
        with self.assertRaisesRegex(ValueError, "inventory or matcher drift"):
            migrate_pupu_response_script_to_local(self.fixture[:-2] + ["[MITM]"])
        drifted = list(self.fixture)
        drifted[1] = drifted[1].replace("/v3/i", "/v4/i")
        with self.assertRaisesRegex(ValueError, "inventory or matcher drift"):
            migrate_pupu_response_script_to_local(drifted)
        duplicate = list(self.fixture)
        duplicate.insert(2, duplicate[1])
        with self.assertRaisesRegex(ValueError, "inventory or matcher drift"):
            migrate_pupu_response_script_to_local(duplicate)
        mixed = list(self.fixture)
        mixed[1] = self.new_rules[0]
        with self.assertRaisesRegex(ValueError, "inventory or matcher drift"):
            migrate_pupu_response_script_to_local(mixed)

    def test_checked_in_plugin_uses_only_local_exact_pupu_triggers(self):
        from pathlib import Path
        from apply_local_overrides import apply, PUPU_LOCAL_SCRIPT_URL, PUPU_RESPONSE_MATCHERS_AFTER
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        lines = result.splitlines()
        pupu_lines = [line for line in lines if PUPU_LOCAL_SCRIPT_URL in line]
        self.assertEqual(len(pupu_lines), 6)
        self.assertFalse(any("Scripts/PupuSplashAds.js" in line for line in lines))
        self.assertTrue(all("requires_body=true" in line for line in pupu_lines))
        self.assertTrue(all(matcher in line for matcher, line in zip(PUPU_RESPONSE_MATCHERS_AFTER, pupu_lines)))

    def test_local_handler_parses_and_serializes_response_once(self):
        from pathlib import Path
        source = Path(__file__).with_name("fixtures").joinpath("legacy", "pupu-splash.js").read_text(encoding="utf-8")
        self.assertEqual(source.count("JSON.parse("), 1)
        self.assertEqual(source.count("JSON.stringify(obj)"), 1)
        self.assertEqual(source.count("$done("), 2)
        self.assertEqual(source.count("else if (url.includes("), 5)
        self.assertIn("if (!body)", source)


class ShadowedIshowshuAmapResponseTriggerTests(unittest.TestCase):
    def setUp(self):
        from apply_local_overrides import SHADOWED_ISHOWSHU_AMAP_TRIGGERS
        self.pairs = SHADOWED_ISHOWSHU_AMAP_TRIGGERS
        self.ishowshu_url = "https://raw.githubusercontent.com/ifflagged/Romeo/024b8115bb263d17e52c14a9671fe5bd1c3a65ab/Modules/JavaScript/ishowshu/amap/ishowshu_amap.js"
        self.rucu6_url = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/sources/amap/rucu6_amap.js"
        self.old_rules = [
            'response if ${url} ~= ' + old_matcher + ' then script("' + self.ishowshu_url + '") with tag="amap", timeout=60, requires_body=true'
            for _, old_matcher, _, _ in self.pairs
        ]
        self.local_matchers = list(dict.fromkeys(pair[3] for pair in self.pairs))
        self.local_rules = [
            'response if ${url} ~= ' + matcher + ' then script("' + self.rucu6_url + '") with tag="[高德地图]", requires_body=true'
            for matcher in self.local_matchers
        ]
        self.unique_ishowshu_rules = [
            'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/shield\\/search_bff\\/hotword\\?/i then script("' + self.ishowshu_url + '") with tag="amap", timeout=60, requires_body=true',
            'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/shield\\/search\\/nearbyrec_smart\\?/i then script("' + self.ishowshu_url + '") with tag="amap", timeout=60, requires_body=true',
            'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/shield\\/search_poi\\/homepage/i then script("' + self.ishowshu_url + '") with tag="amap", timeout=60, requires_body=true',
            'response if ${url} ~= /^https:\\/\\/m5\\.amap\\.com\\/ws\\/shield\\/dsp\\/profile\\/index\\/nodefaasv3\\?/i then script("' + self.ishowshu_url + '") with tag="amap", timeout=60, requires_body=true',
            'response if ${url} ~= /^https:\\/\\/m5-zb\\.amap\\.com\\/ws\\/sharedtrip\\/taxi\\/order_detail_car_tips\\?/i then script("' + self.ishowshu_url + '") with tag="amap", timeout=60, requires_body=true',
        ]
        self.fixture = ["[Script]", *self.old_rules, *self.unique_ishowshu_rules, *self.local_rules, "[MITM]"]

    def test_removes_only_six_shadowed_ishowshu_entries(self):
        from apply_local_overrides import remove_shadowed_ishowshu_amap_response_triggers
        result, changed = remove_shadowed_ishowshu_amap_response_triggers(self.fixture)
        self.assertEqual(changed, 6)
        for old in self.old_rules:
            self.assertNotIn(old, result)
        for local in self.local_rules:
            self.assertIn(local, result)
        for unique in self.unique_ishowshu_rules:
            self.assertIn(unique, result)
        self.assertIn("[MITM]", result)

    def test_is_idempotent(self):
        from apply_local_overrides import remove_shadowed_ishowshu_amap_response_triggers
        migrated, changed = remove_shadowed_ishowshu_amap_response_triggers(self.fixture)
        again, changed_again = remove_shadowed_ishowshu_amap_response_triggers(migrated)
        self.assertEqual(changed, 6)
        self.assertEqual((again, changed_again), (migrated, 0))

    def test_fails_closed_on_matcher_drift_duplicate_or_missing_local_coverage(self):
        from apply_local_overrides import remove_shadowed_ishowshu_amap_response_triggers
        drifted = list(self.fixture)
        drifted[3] = drifted[3].replace(r"search\/sp", r"search\/special")
        with self.assertRaisesRegex(ValueError, "iShowShu Amap matcher changed"):
            remove_shadowed_ishowshu_amap_response_triggers(drifted)

        duplicate = list(self.fixture)
        duplicate.insert(2, duplicate[1])
        deduplicated, duplicate_removed = remove_shadowed_ishowshu_amap_response_triggers(duplicate)
        self.assertEqual(duplicate_removed, 7)
        self.assertNotIn(duplicate[1], deduplicated)

        missing_local = [line for line in self.fixture if line != self.local_rules[0]]
        with self.assertRaisesRegex(ValueError, "local RuCu6 Amap coverage missing or duplicated"):
            remove_shadowed_ishowshu_amap_response_triggers(missing_local)

    def test_checked_in_plugin_keeps_only_local_handlers_for_the_shadowed_paths(self):
        from pathlib import Path
        from apply_local_overrides import (
            apply,
            ISHOWSHU_AMAP_SCRIPT_MARKER,
            RUCU6_AMAP_SCRIPT_MARKER,
            SHADOWED_ISHOWSHU_AMAP_TRIGGERS,
        )
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        response_lines = [
            line for line in result.splitlines()
            if line.lower().startswith(("response if ", "http-response "))
        ]
        # The three Amap sources are now owned by one canonical local handler;
        # the legacy per-source triggers must not reappear in the checked-in build.
        canonical = [
            line for line in response_lines
            if "AMAP-CONSOLIDATED" in line and "scripts/amap/amap.js" in line
        ]
        self.assertEqual(len(canonical), 1)
        self.assertFalse(any(
            "ishowshu_amap.js" in line.lower() or "rucu6_amap.js" in line.lower()
            for line in response_lines
        ))
        self.assertFalse(any(
            ISHOWSHU_AMAP_SCRIPT_MARKER in line or RUCU6_AMAP_SCRIPT_MARKER in line
            for line in response_lines
        ))
        amap_source = Path(__file__).with_name("sources").joinpath("amap", "rucu6_amap.js").read_text(encoding="utf-8")
        for marker in ("contentPoster", "CouponPush", "activityRecommendation", "tips_operation_location"):
            self.assertIn(marker, amap_source)




class QunarSerializationCostTests(unittest.TestCase):
    def test_qunar_empty_container_replacements_avoid_serializing_old_subtrees(self):
        from pathlib import Path
        source = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js").read_text(encoding="utf-8")
        self.assertIn("function sameTarget(current, target)", source)
        self.assertIn("Array.isArray(current) && current.length === 0", source)
        self.assertIn("obj(current) && Object.keys(current).length === 0", source)
        self.assertIn("sameTarget(o[k], value)", source)
        helper = source.split("function sameTarget(current, target)", 1)[1].split("function set(o, k, value, label)", 1)[0]
        self.assertNotIn("JSON.stringify", helper)
        self.assertIn("return current === target", helper)


    def test_qunar_already_clean_payload_avoids_all_stringification(self):
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the Qunar runtime integration test")
        source_path = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js")
        harness = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let parseCalls = 0, stringifyCalls = 0, doneResult;
const trackedJSON = {
  parse(...args) { parseCalls++; return JSON.parse(...args); },
  stringify(...args) { stringifyCalls++; return JSON.stringify(...args); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://lang.qunar.com/api/common/feed/open/postList", method: "GET", headers: {} },
  $response: { status: 200, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data: { list: [], fastFilterNameList: [], isLastOne: true } }) },
  $done(value) { doneResult = value; },
  console: { log() {} }
};
vm.runInNewContext(source, context);
if (parseCalls !== 1 || stringifyCalls !== 0) throw new Error("already-clean response unexpectedly serialized: " + parseCalls + "/" + stringifyCalls);
if (!doneResult || Object.keys(doneResult).length !== 0) throw new Error("already-clean response should pass through unchanged");
'''
        subprocess.run([node, "-e", harness, str(source_path)], check=True, capture_output=True, text=True)


class QunarRuntimeHotPathTests(unittest.TestCase):
    def test_response_cleanup_skips_per_response_persistent_stats_by_default(self):
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the Qunar runtime integration test")
        source_path = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js")
        source = source_path.read_text(encoding="utf-8")
        harness = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let reads = 0, writes = 0, doneResult;
const context = {
  $request: { url: "https://lang.qunar.com/api/common/feed/open/postList", method: "GET", headers: {} },
  $response: { status: 200, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data: { list: [{ id: 1 }], fastFilterNameList: [{ id: 2 }] } }) },
  $persistentStore: { read() { reads++; return "{}"; }, write() { writes++; return true; } },
  $done(value) { doneResult = value; },
  console: { log() {} }
};
vm.runInNewContext(source, context);
if (reads !== 0 || writes !== 0) throw new Error("hot-path persistent stats I/O occurred: " + reads + "/" + writes);
if (!doneResult || typeof doneResult.body !== "string") throw new Error("Qunar response cleanup did not return a body");
const parsed = JSON.parse(doneResult.body);
if (parsed.data.list.length !== 0 || parsed.data.fastFilterNameList.length !== 0 || parsed.data.isLastOne !== true) {
  throw new Error("Qunar ad cleanup behavior changed: " + doneResult.body);
}
'''
        subprocess.run([node, "-e", harness, str(source_path)], check=True, capture_output=True, text=True)

    def test_manual_status_report_also_skips_storage_when_stats_are_disabled(self):
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the Qunar runtime integration test")
        source_path = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js")
        harness = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let reads = 0, writes = 0, doneResult;
const context = {
  $persistentStore: { read() { reads++; return "{}"; }, write() { writes++; return true; } },
  $notification: { post() {} },
  $done(value) { doneResult = value; },
  console: { log() {} }
};
vm.runInNewContext(source, context);
if (reads !== 0 || writes !== 0) throw new Error("manual report performed storage I/O: " + reads + "/" + writes);
if (!doneResult || Object.keys(doneResult).length !== 0) throw new Error("manual report changed the generic result");
'''
        subprocess.run([node, "-e", harness, str(source_path)], check=True, capture_output=True, text=True)


class QunarUnrelatedResponseFastPathTests(unittest.TestCase):
    def test_unknown_service_without_fallback_markers_skips_response_json_parse(self):
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the Qunar runtime integration test")
        source_path = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js")
        harness = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let parseCalls = 0, stringifyCalls = 0, reads = 0, writes = 0, doneResult;
const trackedJSON = {
  parse(...args) { parseCalls++; return JSON.parse(...args); },
  stringify(...args) { stringifyCalls++; return JSON.stringify(...args); }
};
const context = {
  JSON: trackedJSON,
  $request: { url: "https://client.qunar.com/api/v1/unrelated", method: "GET", headers: {} },
  $response: { status: 200, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data: { items: [{ id: 1 }, { id: 2 }] } }) },
  $persistentStore: { read() { reads++; return "{}"; }, write() { writes++; return true; } },
  $done(value) { doneResult = value; },
  console: { log() {} }
};
vm.runInNewContext(source, context);
if (parseCalls !== 0 || stringifyCalls !== 0) throw new Error("unrelated response used JSON parse/stringify: " + parseCalls + "/" + stringifyCalls);
if (reads !== 0 || writes !== 0) throw new Error("unrelated response touched persistent storage: " + reads + "/" + writes);
if (!doneResult || Object.keys(doneResult).length !== 0) throw new Error("unrelated Qunar response was modified");
'''
        subprocess.run([node, "-e", harness, str(source_path)], check=True, capture_output=True, text=True)

    def test_unknown_service_still_cleans_adspot_fallback_signature(self):
        import shutil
        import subprocess
        from pathlib import Path

        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is required for the Qunar runtime integration test")
        source_path = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js")
        harness = r'''
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync(process.argv[1], "utf8");
let doneResult;
const context = {
  $request: { url: "https://client.qunar.com/api/v1/unrelated", method: "GET", headers: {} },
  $response: { status: 200, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ data: { adspotidIOS: "ios-ad", AdrAdsPotId: "legacy-ad", adBanner: [{ adUrl320: "https://img.example/ad.jpg", locIndex: 1, locName: "hotel" }] } }) },
  $persistentStore: { read() { throw new Error("unexpected persistent read"); }, write() { throw new Error("unexpected persistent write"); } },
  $done(value) { doneResult = value; },
  console: { log() {} }
};
vm.runInNewContext(source, context);
if (!doneResult || typeof doneResult.body !== "string") throw new Error("fallback signature was not processed");
const parsed = JSON.parse(doneResult.body);
if (parsed.data.adspotidIOS !== "" || parsed.data.AdrAdsPotId !== "" || parsed.data.adBanner[0].adUrl320 !== "") throw new Error("known fallback ad fields were not cleaned");
'''
        subprocess.run([node, "-e", harness, str(source_path)], check=True, capture_output=True, text=True)

    def test_qwh_ad_tree_walk_is_guarded_by_exact_serialized_key(self):
        from pathlib import Path
        source = Path(__file__).with_name("scripts").joinpath("romeo_legacy", "qunar-clean.js").read_text(encoding="utf-8")
        self.assertIn("if (responseBody.indexOf(", source)
        self.assertIn("adUrl320", source)
        self.assertIn("typeof ad.adUrl320 === 'string' && own(ad, 'locIndex') && own(ad, 'locName')", source)


class BilibiliLocalJsonScriptMigrationTests(unittest.TestCase):
    def test_migrates_exact_seven_rstore_json_triggers_to_local_script(self):
        from apply_local_overrides import (
            BILIBILI_LOCAL_JSON_SCRIPT_URL,
            BILIBILI_LOCAL_JSON_TAGS,
            BILIBILI_RSTORE_JSON_SCRIPT_URL,
            migrate_bilibili_json_script_to_local,
        )

        fixture = ["[Script]"] + [
            f"http-response ^https?://example.test/{tag} script-path={BILIBILI_RSTORE_JSON_SCRIPT_URL},tag={tag},requires-body=true"
            for tag in BILIBILI_LOCAL_JSON_TAGS
        ] + ["http-response ^https?://example.test/unrelated script-path=https://example.test/other.js,tag=OTHER,requires-body=true", "[MITM]"]
        result, changed = migrate_bilibili_json_script_to_local(fixture)
        self.assertEqual(changed, 7)
        self.assertEqual(sum(BILIBILI_LOCAL_JSON_SCRIPT_URL in line for line in result), 7)
        self.assertFalse(any(BILIBILI_RSTORE_JSON_SCRIPT_URL in line for line in result))
        self.assertIn(fixture[-2], result)
        again, second_changed = migrate_bilibili_json_script_to_local(result)
        self.assertEqual(again, result)
        self.assertEqual(second_changed, 0)

    def test_fails_closed_on_missing_duplicate_or_changed_bilibili_json_trigger(self):
        from apply_local_overrides import (
            BILIBILI_LOCAL_JSON_TAGS,
            BILIBILI_RSTORE_JSON_SCRIPT_URL,
            migrate_bilibili_json_script_to_local,
        )

        fixture = ["[Script]"] + [
            f"http-response ^https?://example.test/{tag} script-path={BILIBILI_RSTORE_JSON_SCRIPT_URL},tag={tag},requires-body=true"
            for tag in BILIBILI_LOCAL_JSON_TAGS
        ] + ["[MITM]"]
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            migrate_bilibili_json_script_to_local(fixture[:-2] + fixture[-1:])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            migrate_bilibili_json_script_to_local(fixture[:-1] + [fixture[1], fixture[-1]])
        changed = fixture.copy()
        changed[1] = changed[1].replace("requires-body=true", "requires-body=false")
        with self.assertRaisesRegex(ValueError, "mode changed"):
            migrate_bilibili_json_script_to_local(changed)


class DidiLocalJsonScriptMigrationTests(unittest.TestCase):
    def test_migrates_common_v5_handler_to_local_and_is_idempotent(self):
        from apply_local_overrides import (
            DIDIADS_COMMON_V5_SCRIPT,
            DIDIADS_LOCAL_COMMON_V5_SCRIPT,
            migrate_didiads_common_v5_to_local,
        )

        fixture = ["[Script]", DIDIADS_COMMON_V5_SCRIPT, "[MITM]"]
        result, changed = migrate_didiads_common_v5_to_local(fixture)
        self.assertEqual(changed, 1)
        self.assertIn(DIDIADS_LOCAL_COMMON_V5_SCRIPT, result)
        self.assertNotIn(DIDIADS_COMMON_V5_SCRIPT, result)
        again, second_changed = migrate_didiads_common_v5_to_local(result)
        self.assertEqual(again, result)
        self.assertEqual(second_changed, 0)

    def test_noops_without_didiads_and_fails_closed_on_drift_or_duplicates(self):
        from apply_local_overrides import (
            DIDIADS_COMMON_V5_SCRIPT,
            migrate_didiads_common_v5_to_local,
        )

        unrelated = ["[Script]", "not a Didi trigger", "[MITM]"]
        result, changed = migrate_didiads_common_v5_to_local(unrelated)
        self.assertEqual(result, unrelated)
        self.assertEqual(changed, 0)

        drifted = DIDIADS_COMMON_V5_SCRIPT.replace("timeout=60", "timeout=61")
        with self.assertRaisesRegex(ValueError, "trigger changed"):
            migrate_didiads_common_v5_to_local(["[Script]", drifted, "[MITM]"])
        with self.assertRaisesRegex(ValueError, "duplicated"):
            migrate_didiads_common_v5_to_local(["[Script]", DIDIADS_COMMON_V5_SCRIPT, DIDIADS_COMMON_V5_SCRIPT, "[MITM]"])


class BaiduMapNativePluginIntegrationTests(unittest.TestCase):
    def test_generated_plugin_integrates_xingjiu_baidumap_with_surrounding_switch(self):
        from pathlib import Path

        plugin = Path(__file__).with_name("allAdRewrite.plugin")
        result = apply(plugin.read_text(encoding="utf-8"))
        self.assertIn("xingjiu29-BaiduMap", result)
        self.assertNotIn("zirawell-BaiduMap", result)
        self.assertIn("bdmap_tab_hide_surrounding", result)
        self.assertEqual(result.count("scripts/baidumap/BaiduMap.js"), 6)
        self.assertNotIn("zirawell_baiduMap.js", result)
        self.assertNotIn("baidu-map-protobuf.js", result)

    def test_deleted_local_baidumap_script_is_not_required_by_build(self):
        from pathlib import Path
        script = Path(__file__).parent.parent / "scripts/baidumap/zirawell_baiduMap.js"
        self.assertFalse(script.exists())


    def test_generated_plugin_removes_noisy_180_httpdns_reject_and_keeps_other_baidu_rules(self):
        from pathlib import Path
        from apply_local_overrides import BAIDU_HTTPDNS_180_IP_REJECT_RULE

        plugin = Path(__file__).with_name("allAdRewrite.plugin")
        result = apply(plugin.read_text(encoding="utf-8"))
        self.assertNotIn(BAIDU_HTTPDNS_180_IP_REJECT_RULE, result)
        self.assertIn("IP-CIDR,186.76.76.200/32,REJECT,no-resolve", result)
        self.assertIn("DOMAIN,afd.baidu.com,REJECT", result)
        self.assertIn("DOMAIN,afdconf.baidu.com,REJECT", result)
        self.assertIn("DOMAIN,lc.map.baidu.com,REJECT", result)


class TaobaoLocalScriptMigrationTests(unittest.TestCase):
    def test_migrates_two_canonical_triggers_and_remains_idempotent(self):
        from apply_local_overrides import (
            TAOBAO_CANONICAL_SCRIPT_TRIGGERS,
            TAOBAO_LOCAL_SCRIPT_URL,
            migrate_taobao_script_to_local,
            remove_redundant_taobao_scripts,
        )

        fixture = ["[Script]", *TAOBAO_CANONICAL_SCRIPT_TRIGGERS, "[MITM]"]
        deduped, removed = remove_redundant_taobao_scripts(fixture)
        self.assertEqual(removed, 0)
        result, changed = migrate_taobao_script_to_local(deduped)
        self.assertEqual(changed, 2)
        self.assertEqual(sum(TAOBAO_LOCAL_SCRIPT_URL in line for line in result), 2)
        again_base, _ = remove_redundant_taobao_scripts(result)
        again, second_changed = migrate_taobao_script_to_local(again_base)
        self.assertEqual(again, result)
        self.assertEqual(second_changed, 0)

    def test_fails_closed_on_partial_or_duplicate_taobao_script_inventory(self):
        from apply_local_overrides import TAOBAO_CANONICAL_SCRIPT_TRIGGERS, migrate_taobao_script_to_local

        fixture = ["[Script]", *TAOBAO_CANONICAL_SCRIPT_TRIGGERS, "[MITM]"]
        with self.assertRaisesRegex(ValueError, "partial local migration"):
            migrate_taobao_script_to_local(fixture[:-2] + fixture[-1:])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            migrate_taobao_script_to_local(fixture[:-1] + [fixture[1], fixture[-1]])


class PinduoduoPersonalHubMatcherNarrowingTests(unittest.TestCase):
    def test_personal_hub_response_rules_are_mutually_exclusive(self):
        import re
        from apply_local_overrides import (
            PDD_PHILO_HUB_NO_QUERY_RULE,
            PDD_PHILO_HUB_QUERY_RULE,
            PDD_PHILO_HUB_RESPONSE_RULES,
            narrow_pdd_philo_hub_response_rules,
        )

        fixture = ["[Rewrite]", *PDD_PHILO_HUB_RESPONSE_RULES, "[MITM]"]
        result, changed = narrow_pdd_philo_hub_response_rules(fixture)
        self.assertEqual(changed, 2)
        self.assertIn(PDD_PHILO_HUB_NO_QUERY_RULE, result)
        self.assertIn(PDD_PHILO_HUB_QUERY_RULE, result)

        rules = (PDD_PHILO_HUB_NO_QUERY_RULE, PDD_PHILO_HUB_QUERY_RULE)
        patterns = [
            re.compile(rule.split("~= ", 1)[1].split(" then", 1)[0][1:-2], re.IGNORECASE)
            for rule in rules
        ]
        urls = (
            "https://api.pinduoduo.com/api/philo/personal/hub",
            "https://api.pinduoduo.com/api/philo/personal/hub/",
            "https://api.pinduoduo.com/api/philo/personal/hub?foo=1",
            "https://api.pinduoduo.com/api/philo/personal/hub/?foo=1",
        )
        for url in urls:
            self.assertEqual(sum(bool(pattern.search(url)) for pattern in patterns), 1, url)

        again, second_changed = narrow_pdd_philo_hub_response_rules(result)
        self.assertEqual(again, result)
        self.assertEqual(second_changed, 0)

    def test_fails_closed_when_only_one_personal_hub_rule_is_present(self):
        from apply_local_overrides import PDD_PHILO_HUB_RESPONSE_RULES, narrow_pdd_philo_hub_response_rules

        with self.assertRaisesRegex(ValueError, "inventory changed"):
            narrow_pdd_philo_hub_response_rules(["[Rewrite]", PDD_PHILO_HUB_RESPONSE_RULES[0], "[MITM]"])


class XiaohongshuLocalMirrorCompatibilityTests(unittest.TestCase):
    def test_checked_in_local_rstore_triggers_survive_native_narrowing(self):
        from pathlib import Path
        from apply_local_overrides import (
            XHS_NARROWED_TRIGGER_LINES,
            apply,
        )
        local_url = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/xiaohongshu/xiaohongshu-rstore.js"
        remote_url = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/xiaohongshu.js"
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        required_tags = set(XHS_NARROWED_TRIGGER_LINES) | {"XIAOHONGSHU-7", "XIAOHONGSHU-9", "XIAOHONGSHU-10"}
        script_section = False
        script_lines = []
        for line in result.splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                script_section = stripped[1:-1] == "Script"
                continue
            if script_section:
                script_lines.append(line)
        for tag in required_tags:
            matches = [line for line in script_lines if "tag=" + tag + "," in line]
            self.assertEqual(len(matches), 1, tag)
            self.assertIn(local_url, matches[0], tag)
            self.assertNotIn(remote_url, matches[0], tag)
        self.assertFalse(any("tag=XIAOHONGSHU-11," in line for line in script_lines))
        self.assertEqual(apply(result), result)


class WeiboLocalMirrorCompatibilityTests(unittest.TestCase):
    def test_checked_in_local_rstore_triggers_survive_override_pass(self):
        from pathlib import Path
        from apply_local_overrides import apply

        local_url = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/weibo/weibo-rstore.js"
        remote_url = "https://raw.githubusercontent.com/zirawell/R-Store/main/Res/Scripts/AntiAd/weibo.js"
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        section = ""
        weibo_lines = []
        for line in result.splitlines():
            stripped = line.strip()
            if stripped.startswith("[") and stripped.endswith("]"):
                section = stripped[1:-1]
            elif section == "Script" and ("weibo.js" in stripped.lower() or "weibo-rstore.js" in stripped.lower()):
                weibo_lines.append(stripped)
        self.assertEqual(len(weibo_lines), 10)
        self.assertTrue(all(local_url in line for line in weibo_lines))
        self.assertFalse(any(remote_url in line for line in weibo_lines))
        self.assertEqual(apply(result), result)


class GitHubWebsiteCompatibilityOverrideTests(unittest.TestCase):
    def test_removes_github_website_header_rewrites_and_mitm_but_keeps_api_and_raw_hosts(self):
        from apply_local_overrides import remove_github_website_compatibility_overrides

        plugin = [
            "[Rewrite]",
            r"^https?:\/\/(raw|gist)\.githubusercontent\.com\/ header-replace-regex Accept-Language ^.*$ en-us",
            r"^https?:\/\/github\.com\/ header-replace-regex Accept-Language ^.*$ en-us",
            r"^https?:\/\/example\.com\/ header-replace-regex Accept-Language ^.*$ en-us",
            "[Script]",
            r'request if ${url} ~= /^https:\/\/github\.com\//i then script("https://raw.githubusercontent.com/example/replace-header.js") with tag="replaceHeader"',
            r'request if ${url} ~= /^https:\/\/example\.com\//i then script("https://example.com/replace-header.js") with tag="replaceHeader"',
            "[MITM]",
            "hostname = github.com, api.github.com, raw.githubusercontent.com, gist.githubusercontent.com, example.com",
        ]

        result, removed = remove_github_website_compatibility_overrides(plugin)
        joined = "\n".join(result)
        self.assertEqual(removed, 4)
        self.assertEqual(joined.split("[Script]")[0].count("header-replace-regex Accept-Language"), 1)
        self.assertNotIn("github.com\\//i", joined)
        self.assertIn("example.com", joined)
        self.assertIn("api.github.com", joined)
        self.assertIn("raw.githubusercontent.com", joined)
        self.assertIn("gist.githubusercontent.com", joined)
        self.assertNotIn("hostname = github.com,", joined)

        again, second_removed = remove_github_website_compatibility_overrides(result)
        self.assertEqual(again, result)
        self.assertEqual(second_removed, 0)

    def test_apply_removes_upstream_github_website_mutations(self):
        from apply_local_overrides import apply

        plugin = """#!name=test
[Rule]
DOMAIN,keep.example.com,REJECT
[Rewrite]
^https?:\\\\/\\\\/github\\\\.com\\\\/ header-replace-regex Accept-Language ^.*$ en-us
^https?:\\\\/\\\\/keep.example.com\\\\/ reject
[Script]
[MITM]
hostname = github.com, api.github.com, keep.example.com
"""
        result = apply(plugin)
        self.assertNotIn("header-replace-regex Accept-Language", result)
        mitm = result.split("[MITM]", 1)[1]
        hosts = [host.strip() for host in mitm.split("=", 1)[1].split(",")]
        self.assertNotIn("github.com", hosts)
        self.assertIn("api.github.com", hosts)
        self.assertIn("keep.example.com", mitm)
        self.assertEqual(apply(result), result)


class PeiyinxiuNoopResponseTriggerTests(unittest.TestCase):
    def _fixture(self):
        from apply_local_overrides import PEIYINXIU_SCRIPT_URL, PEIYINXIU_TRIGGER_PATHS
        return ["[Script]"] + [
            "http-response ^https?:\\\\/\\\\/iosapi\\\\.peiyinxiu\\\\.com" +
            path.replace("/", r"\\/") +
            " script-path=" + PEIYINXIU_SCRIPT_URL +
            ",tag=" + tag + ",requires-body=true"
            for tag, path in PEIYINXIU_TRIGGER_PATHS.items()
        ] + ["[MITM]"]

    def test_prunes_only_pangolin_handlers_shadowed_by_broad_request_reject(self):
        from apply_local_overrides import (
            PANGOLIN_BROAD_AD_REQUEST,
            PANGOLIN_DUPLICATE_UNION_REQUEST,
            PANGOLIN_UNREACHABLE_RESPONSE,
            remove_pangolin_shadowed_ad_handlers,
        )
        optional_version = r"request if ${url} ~= /^https?:\/\/api-access\.pangolin-sdk-toutiao(?:1)?\.com\/api\/ad\/union\/sdk\/.*/i then reject(404)"
        other_script = r"http-response ^https?:\/\/is\.snssdk\.com\/api\/ad\/union\/sdk script-path=https://example.com/ads.js"
        fixture = [
            "[Rewrite]",
            PANGOLIN_BROAD_AD_REQUEST,
            PANGOLIN_DUPLICATE_UNION_REQUEST,
            optional_version,
            "[Script]",
            PANGOLIN_UNREACHABLE_RESPONSE,
            other_script,
        ]
        cleaned, removed = remove_pangolin_shadowed_ad_handlers(fixture)
        self.assertEqual(removed, 2)
        self.assertIn(PANGOLIN_BROAD_AD_REQUEST, cleaned)
        self.assertNotIn(PANGOLIN_DUPLICATE_UNION_REQUEST, cleaned)
        self.assertIn(optional_version, cleaned)
        self.assertNotIn(PANGOLIN_UNREACHABLE_RESPONSE, cleaned)
        self.assertIn(other_script, cleaned)
        again, second_removed = remove_pangolin_shadowed_ad_handlers(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)

    def test_pangolin_cleanup_fails_closed_without_covering_request_reject(self):
        from apply_local_overrides import (
            PANGOLIN_DUPLICATE_UNION_REQUEST,
            remove_pangolin_shadowed_ad_handlers,
        )
        with self.assertRaisesRegex(ValueError, "covering request reject missing"):
            remove_pangolin_shadowed_ad_handlers([
                "[Rewrite]",
                PANGOLIN_DUPLICATE_UNION_REQUEST,
            ])

    def test_removes_only_four_response_hooks_that_never_change_the_body(self):
        from apply_local_overrides import (
            PEIYINXIU_SCRIPT_URL, remove_noop_peiyinxiu_response_triggers,
        )
        fixture = self._fixture()
        result, removed = remove_noop_peiyinxiu_response_triggers(fixture)
        self.assertEqual(removed, 4)
        remaining = [line for line in result if PEIYINXIU_SCRIPT_URL in line]
        self.assertEqual(len(remaining), 1)
        self.assertIn("/Api/Film/GetConfigValue", remaining[0].replace("\\\\", "").replace("\\", ""))
        self.assertIn("tag=PEIYINXIU,", remaining[0])
        self.assertFalse(any("tag=PEIYINXIU-" in line for line in result))
        again, second_removed = remove_noop_peiyinxiu_response_triggers(result)
        self.assertEqual(again, result)
        self.assertEqual(second_removed, 0)

    def test_fails_closed_on_partial_duplicate_or_changed_inventory(self):
        from apply_local_overrides import (
            remove_noop_peiyinxiu_response_triggers,
        )
        fixture = self._fixture()
        with self.assertRaisesRegex(ValueError, "inventory changed"):
            remove_noop_peiyinxiu_response_triggers(fixture[:4] + fixture[-1:])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            remove_noop_peiyinxiu_response_triggers(fixture[:-1] + [fixture[1], fixture[-1]])
        changed = fixture.copy()
        changed[2] = changed[2].replace("LiveList", "OtherList")
        with self.assertRaisesRegex(ValueError, "trigger changed"):
            remove_noop_peiyinxiu_response_triggers(changed)

    def test_apply_removes_noop_hooks_from_production_snapshot(self):
        from pathlib import Path
        from apply_local_overrides import PEIYINXIU_SCRIPT_URL, apply
        plugin = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        result = apply(plugin)
        lines = [line for line in result.splitlines() if PEIYINXIU_SCRIPT_URL in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("/Api/Film/GetConfigValue", lines[0].replace("\\\\", "").replace("\\", ""))
        self.assertEqual(apply(result), result)



class HypnotistWSRegexRepairTests(unittest.TestCase):
    def test_repairs_only_the_literalized_getadresult_pattern_and_is_idempotent(self):
        from apply_local_overrides import (
            HYP_NOTISTWS_BAD_RESULT_PATTERN,
            HYP_NOTISTWS_GOOD_RESULT_PATTERN,
            fix_hypnotistws_ad_result_regex,
        )

        broken = r'response if ${url} ~= /^https?:\/\/cmds\.omesoft\.com\/HypnotistWS\.asmx/i then response.body.replace(/<GetADResult>\.\*\?<\/GetADResult>/, "stub")'
        fixed, count = fix_hypnotistws_ad_result_regex(["[Rewrite]", broken, "[Script]"])
        expected = broken.replace(HYP_NOTISTWS_BAD_RESULT_PATTERN, HYP_NOTISTWS_GOOD_RESULT_PATTERN)
        self.assertEqual(count, 1)
        self.assertEqual(fixed[1], expected)
        self.assertIn(r"/<GetADResult>[\s\S]*?<\/GetADResult>/", fixed[1])
        again, second_count = fix_hypnotistws_ad_result_regex(fixed)
        self.assertEqual(again, fixed)
        self.assertEqual(second_count, 0)

        import re
        matcher = re.compile(r"<GetADResult>[\s\S]*?</GetADResult>")
        xml = "<GetADResult>first line\nsecond line</GetADResult>"
        self.assertEqual(matcher.sub("<GetADResult>empty</GetADResult>", xml), "<GetADResult>empty</GetADResult>")


class MeituanLegacyHttpdnsIPRuleTests(unittest.TestCase):
    def test_removes_aoomee_meituan_httpdns_ip_group_both_reject_forms(self):
        from apply_local_overrides import remove_meituan_legacy_httpdns_ip_rules

        fixture = [
            "[Rule]",
            "IP-CIDR,202.90.108.13/32,REJECT,no-resolve",
            "IP-CIDR,202.90.110.46/32,REJECT,no-resolve",
            "IP-CIDR,202.90.108.69/32,REJECT-NO-DROP,no-resolve",
            "IP-CIDR6,2405:1480:1000:4::15/128,REJECT-NO-DROP,no-resolve",
            "IP-CIDR,202.90.108.60/32,REJECT,no-resolve",
            "DOMAIN,httpdns.meituan.com,REJECT",
            "IP-CIDR,203.0.113.1/32,REJECT,no-resolve",
            "[Rewrite]",
            "request if ${url} ~= /^https?:\\/\\/keep.example/ then reject(404)",
        ]
        result, removed = remove_meituan_legacy_httpdns_ip_rules(fixture)
        self.assertEqual(removed, 4)
        self.assertNotIn("IP-CIDR,202.90.108.13/32,REJECT,no-resolve", result)
        self.assertNotIn("IP-CIDR,202.90.110.46/32,REJECT,no-resolve", result)
        self.assertNotIn("202.90.108.69", "\n".join(result))
        self.assertNotIn("2405:1480:1000:4::15", "\n".join(result))
        # Xingjiu-group IP is integrate_meituan's scope; domain REJECT stays.
        self.assertIn("IP-CIDR,202.90.108.60/32,REJECT,no-resolve", result)
        self.assertIn("DOMAIN,httpdns.meituan.com,REJECT", result)
        self.assertIn("IP-CIDR,203.0.113.1/32,REJECT,no-resolve", result)
        again, second_removed = remove_meituan_legacy_httpdns_ip_rules(result)
        self.assertEqual(again, result)
        self.assertEqual(second_removed, 0)


class GlobalHttpdnsKeywordRejectCleanupTests(unittest.TestCase):
    def test_removes_only_the_two_global_keyword_rejects_from_rule_section(self):
        from apply_local_overrides import (
            GLOBAL_HTTPDNS_KEYWORD_REJECT_RULES,
            remove_global_httpdns_keyword_reject_rules,
        )

        fixture = [
            "[Rule]",
            "DOMAIN-KEYWORD,httpdns,REJECT",
            "DOMAIN-KEYWORD,httpsdns,REJECT",
            "DOMAIN,httpdns.baidubce.com,REJECT",
            "DOMAIN-KEYWORD,other,REJECT",
            "[Rewrite]",
            "DOMAIN-KEYWORD,httpdns,REJECT",
        ]
        result, removed = remove_global_httpdns_keyword_reject_rules(fixture)
        self.assertEqual(removed, 2)
        rules = result[:result.index("[Rewrite]")]
        self.assertNotIn("DOMAIN-KEYWORD,httpdns,REJECT", rules)
        self.assertNotIn("DOMAIN-KEYWORD,httpsdns,REJECT", rules)
        self.assertIn("DOMAIN,httpdns.baidubce.com,REJECT", rules)
        self.assertIn("DOMAIN-KEYWORD,other,REJECT", rules)
        self.assertIn("DOMAIN-KEYWORD,httpdns,REJECT", result[result.index("[Rewrite]"):])

        again, second_removed = remove_global_httpdns_keyword_reject_rules(result)
        self.assertEqual(again, result)
        self.assertEqual(second_removed, 0)

    def test_rejects_duplicate_global_keyword_entries(self):
        from apply_local_overrides import remove_global_httpdns_keyword_reject_rules

        with self.assertRaisesRegex(ValueError, "duplicate global HTTPDNS"):
            remove_global_httpdns_keyword_reject_rules([
                "[Rule]",
                "DOMAIN-KEYWORD,httpdns,REJECT",
                "DOMAIN-KEYWORD,httpdns,REJECT",
            ])


class BaiduHttpdns180IPRejectCleanupTests(unittest.TestCase):
    def test_removes_only_the_180_76_76_200_reject_and_preserves_other_rules(self):
        from apply_local_overrides import remove_baidu_httpdns_180_ip_reject

        target = "IP-CIDR,180.76.76.200/32,REJECT,no-resolve"
        spaced_target = "IP-CIDR, 180.76.76.200/32, REJECT, no-resolve"
        direct = "IP-CIDR,180.76.76.200/32,DIRECT,no-resolve"
        other_httpdns_ip = "IP-CIDR,186.76.76.200/32,REJECT,no-resolve"
        fixture = [
            "[Rule]",
            target,
            spaced_target,
            direct,
            other_httpdns_ip,
            "[Rewrite]",
            target,
        ]

        result, removed = remove_baidu_httpdns_180_ip_reject(fixture)
        self.assertEqual(removed, 2)
        rule_start = result.index("[Rule]") + 1
        rewrite_start = result.index("[Rewrite]")
        rules = result[rule_start:rewrite_start]
        rewrites = result[rewrite_start + 1:]
        self.assertNotIn(target, rules)
        self.assertNotIn(spaced_target, rules)
        self.assertIn(direct, rules)
        self.assertIn(other_httpdns_ip, rules)
        self.assertIn(target, rewrites)

        again, second_removed = remove_baidu_httpdns_180_ip_reject(result)
        self.assertEqual(again, result)
        self.assertEqual(second_removed, 0)


class MeituanMitmNarrowingTests(unittest.TestCase):
    def test_keeps_only_path_scoped_waimai_image_hosts_and_narrows_dianping_wildcard(self):
        from apply_local_overrides import narrow_meituan_mitm_hosts, MEITUAN_WAIMAI_MITM_HOSTS

        fixture = [
            "[Rewrite]",
            "request if ${url} ~= /^https?:\\\\/\\\\/wmapi\\\\.meituan\\\\.com\\\\// then reject(404)",
            "request if ${url} ~= /^https?:\\\\/\\\\/mapi\\\\.dianping\\\\.com\\\\// then reject(404)",
            "[MITM]",
            "hostname = mop.meituan.com, wmapi.meituan.com, peisongapi.meituan.com, mall.meituan.com, img.meituan.net, ddplus.meituan.net, s3plus.meituan.net, flowplus.meituan.net, *.dianping.com, api.example.com",
        ]
        result, changed = narrow_meituan_mitm_hosts(fixture)
        joined = "\n".join(result)
        self.assertEqual(changed, 7)
        for host in ("mop.meituan.com", "peisongapi.meituan.com", "mall.meituan.com", "ddplus.meituan.net", "s3plus.meituan.net", "flowplus.meituan.net", "*.dianping.com"):
            self.assertNotIn(host, joined)
        self.assertIn("wmapi.meituan.com", joined)
        for host in MEITUAN_WAIMAI_MITM_HOSTS:
            self.assertIn(host, joined)
        for host in ("catdot.dianping.com", "mapi.dianping.com", "catfront.dianping.com", "m.dianping.com"):
            self.assertIn(host, joined)
        self.assertIn("api.example.com", joined)
        again, second_changed = narrow_meituan_mitm_hosts(result)
        self.assertEqual(again, result)
        self.assertEqual(second_changed, 0)

    def test_generated_plugin_keeps_verified_waimai_rewrites_and_allowlisted_hosts(self):
        from pathlib import Path
        from apply_local_overrides import apply, MEITUAN_WAIMAI_MITM_HOSTS
        from meituan_splash_filter import keep_only_meituan_splash_rules, MEITUAN_WAIMAI_REWRITE_RULES

        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        original = plugin.read_text(encoding="utf-8")
        result = keep_only_meituan_splash_rules(apply(original))
        mitm = next(line for line in result.split("[MITM]", 1)[1].splitlines() if line.strip().lower().startswith("hostname =")).lower()
        rule_section = result.split("[Rule]", 1)[1].split("[Rewrite]", 1)[0]
        self.assertEqual(rule_section.count("DOMAIN,impdsp.meituan.com,REJECT"), 1)
        rewrite = result.split("[Rewrite]", 1)[1].split("[Script]", 1)[0]
        self.assertEqual(
            {host for host in mitm.replace("hostname =", "").split(", ") if "meituan." in host},
            set(MEITUAN_WAIMAI_MITM_HOSTS),
        )
        for rule in MEITUAN_WAIMAI_REWRITE_RULES:
            self.assertIn(rule, rewrite)
        rewrite_rules_only = "\n".join(line for line in rewrite.splitlines() if not line.strip().startswith("#"))
        self.assertNotIn("goodsawardpic", rewrite_rules_only.lower())
        self.assertNotIn("REJECT-IMG-NO-DROP", result)
        self.assertNotIn("IP-CIDR,202.90.108.13/32,REJECT,no-resolve", result)
        self.assertNotIn("IP-CIDR,202.90.110.46/32,REJECT,no-resolve", result)

    def test_noops_without_meituan_or_dianping_hosts(self):
        from apply_local_overrides import narrow_meituan_mitm_hosts

        fixture = ["[MITM]", "hostname = api.example.com"]
        result, changed = narrow_meituan_mitm_hosts(fixture)
        self.assertEqual(result, fixture)
        self.assertEqual(changed, 0)

    def test_fails_closed_on_duplicate_meituan_app_host_or_dianping_wildcard(self):
        from apply_local_overrides import narrow_meituan_mitm_hosts

        duplicate_app = ["[MITM]", "hostname = wmapi.meituan.com, wmapi.meituan.com"]
        with self.assertRaisesRegex(ValueError, "duplicate Meituan MITM host"):
            narrow_meituan_mitm_hosts(duplicate_app)
        duplicate_wildcard = ["[MITM]", "hostname = *.dianping.com, *.dianping.com"]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            narrow_meituan_mitm_hosts(duplicate_wildcard)


class JDPureAllAdIntegrationTests(unittest.TestCase):
    def test_integrated_jdpure_contract_is_complete_and_narrow(self):
        from apply_local_overrides import (
            JDPURE_CORE_TRIGGER, JDPURE_H5_TRIGGER, JDPURE_SETTINGS_TRIGGER,
            JDPURE_SETTINGS_HEADER_TRIGGER, JD_READ_CUSTOM_TRIGGER,
            JDPURE_HEADER_REWRITE, JDPURE_ARGUMENTS,
            JDPURE_MITM_HOSTS, integrate_jdpure_jingdong,
            JD_LOCAL_COMBINED_TRIGGER,
        )
        fixture = (
            "[Argument]\nfixture_switch = switch,true,false,tag=fixture\n"
            "[Rewrite]\n"
            "[Script]\n" + JD_LOCAL_COMBINED_TRIGGER + "\n"
            "[MITM]\nhostname = api.m.jd.com\n"
        )
        result, changed = integrate_jdpure_jingdong(fixture.splitlines())
        text = "\n".join(result)
        self.assertEqual(changed, 1)
        for trigger in (JDPURE_CORE_TRIGGER, JDPURE_H5_TRIGGER, JDPURE_SETTINGS_TRIGGER, JDPURE_SETTINGS_HEADER_TRIGGER, JD_READ_CUSTOM_TRIGGER):
            self.assertEqual(text.count(trigger), 1)
        self.assertIn(JDPURE_HEADER_REWRITE, text)
        for argument in JDPURE_ARGUMENTS:
            self.assertIn(argument, text)
        for host in JDPURE_MITM_HOSTS:
            self.assertIn(host, text)
        self.assertIn("uniformRecommend(?:6|7)?", JDPURE_CORE_TRIGGER)
        self.assertNotIn("uniformRecommend9", JDPURE_CORE_TRIGGER)
        self.assertNotIn("uniformRecommend93", JDPURE_CORE_TRIGGER)
        # Only POST /save reads the Request Body. The broad page handler follows it
        # and remains header-stage for settings, reset, and other local-page routes.
        self.assertIn(r"\/jdpure\/save", JDPURE_SETTINGS_TRIGGER)
        self.assertIn('${request.method} == "POST"', JDPURE_SETTINGS_TRIGGER)
        self.assertIn("requires_body=true", JDPURE_SETTINGS_TRIGGER)
        self.assertIn(r"https?:\/\/", JDPURE_SETTINGS_TRIGGER)
        self.assertIn(r"\/jdpure\/save", JDPURE_SETTINGS_TRIGGER)
        self.assertNotIn("requires_body", JDPURE_SETTINGS_HEADER_TRIGGER)
        self.assertIn(r"\/jdpure\//", JDPURE_SETTINGS_HEADER_TRIGGER)
        self.assertLess(text.index(JDPURE_SETTINGS_TRIGGER), text.index(JDPURE_SETTINGS_HEADER_TRIGGER))

    def test_migrates_legacy_broad_body_trigger_to_ordered_header_and_body_routes(self):
        import apply_local_overrides as overrides

        legacy_settings = (
            r'request if ${url} ~= /^https?:\/\/pro\.m\.jd\.com\/jdpure\//i then script("'
            + overrides.JDPURE_UPSTREAM_SCRIPT
            + r'", ' + overrides.JDPURE_ARGUMENT_OBJECT
            + r') with requires_body=true, timeout=10, tag="JDPure 京东本地设置页"'
        )
        fixture = (
            "[Argument]\n" + "\n".join(overrides.JDPURE_ARGUMENTS) + "\n"
            "[Rewrite]\n" + overrides.JDPURE_HEADER_REWRITE + "\n"
            "[Script]\n" + "\n".join([
                overrides.JDPURE_CORE_TRIGGER,
                overrides.JDPURE_H5_TRIGGER,
                legacy_settings,
                overrides.JD_READ_CUSTOM_TRIGGER,
            ]) + "\n"
            "[MITM]\nhostname = api.m.jd.com, beta-api.m.jd.com, api-ai.jd.com, color.jddj.com, pro.m.jd.com, h5static.m.jd.com\n"
        )
        result, changed = overrides.integrate_jdpure_jingdong(fixture.splitlines())
        rendered = "\n".join(result)
        self.assertEqual(changed, 1)
        self.assertEqual(rendered.count(overrides.JDPURE_SETTINGS_TRIGGER), 1)
        self.assertEqual(rendered.count(overrides.JDPURE_SETTINGS_HEADER_TRIGGER), 1)
        self.assertLess(rendered.index(overrides.JDPURE_SETTINGS_TRIGGER),
                        rendered.index(overrides.JDPURE_SETTINGS_HEADER_TRIGGER))
        second, changed_again = overrides.integrate_jdpure_jingdong(result)
        self.assertEqual(second, result)
        self.assertEqual(changed_again, 0)

    def test_integrated_jdpure_inventory_fails_closed_if_partially_removed(self):
        from apply_local_overrides import (
            JDPURE_H5_TRIGGER, JD_LOCAL_COMBINED_TRIGGER,
            integrate_jdpure_jingdong,
        )
        import apply_local_overrides as overrides
        fixture = (
            "[Argument]\n"
            "jd_top_keep_tejia = select,1,0,type=number,tag=京东首页顶栏保留特价\n"
            "jd_top_keep_new = select,0,1,type=number,tag=京东首页顶栏保留新品\n"
            "jd_keep_wallet = select,0,1,type=number,tag=京东我的页保留钱包\n"
            "[Rewrite]\n"
            + overrides.JDPURE_HEADER_REWRITE + "\n"
            "[Script]\n"
            + "\n".join([
                overrides.JDPURE_CORE_TRIGGER,
                overrides.JDPURE_SETTINGS_TRIGGER,
                overrides.JD_READ_CUSTOM_TRIGGER,
            ]) + "\n"
            "[MITM]\nhostname = api.m.jd.com, beta-api.m.jd.com, api-ai.jd.com, color.jddj.com, pro.m.jd.com, h5static.m.jd.com\n"
        )
        with self.assertRaisesRegex(ValueError, "partial or duplicated"):
            integrate_jdpure_jingdong(fixture.splitlines())


    def test_removes_only_rrtv_triggers_without_matching_local_routes_and_narrows_watch_v4(self):
        from pathlib import Path
        from apply_local_overrides import (
            RRTV_SCRIPT_URL, RRTV_EXPECTED_TAG_PATHS, RRTV_NOOP_TAGS,
            RRTV_WATCH_SUPPORTED_PATH, RRTV_WATCH_BROAD_PATH,
            remove_noop_rrtv_response_triggers,
        )
        plugin = (Path(__file__).resolve().parents[1] / "allAdRewrite.plugin").read_text(encoding="utf-8")
        lines = plugin.splitlines()
        current = [line for line in lines if "rrtv.js" in line and "tag=RRTV" in line]
        self.assertEqual(len(current), 6)
        # Reconstruct the exact pre-cleanup inventory to exercise the transformation.
        fixture = list(lines)
        script_index = fixture.index("[Script]") + 1
        fixture[script_index:script_index] = [
            r"http-response ^https?:\\/\\/api\\.rr\\.tv\\/drama\\/app\\/get_combined_drama_detail script-path=" + RRTV_SCRIPT_URL + ",tag=RRTV-6,requires-body=true",
            r"http-response ^https?:\\/\\/api\\.rr\\.tv\\/user\\/privilege\\/list script-path=" + RRTV_SCRIPT_URL + ",tag=RRTV-8,requires-body=true",
            r"http-response ^https?:\\/\\/api\\.rr\\.tv\\/user\\/profile script-path=" + RRTV_SCRIPT_URL + ",tag=RRTV-9,requires-body=true",
        ]
        fixture = [
            line.replace(RRTV_WATCH_SUPPORTED_PATH, RRTV_WATCH_BROAD_PATH)
            if "tag=RRTV-7" in line else line
            for line in fixture
        ]
        result, changed = remove_noop_rrtv_response_triggers(fixture)
        self.assertEqual(changed, 4)
        output = "\\n".join(result)
        for tag in RRTV_NOOP_TAGS:
            self.assertNotIn("tag=" + tag, output)
        self.assertIn("tag=RRTV-7", output)
        self.assertIn("watch\\/v4", output)
        self.assertNotIn("watch\\/v\\d", output)
        self.assertEqual(remove_noop_rrtv_response_triggers(result), (result, 0))

    def test_rrtv_trigger_cleanup_fails_closed_on_partial_or_duplicate_inventory(self):
        from pathlib import Path
        from apply_local_overrides import remove_noop_rrtv_response_triggers
        plugin = (Path(__file__).resolve().parents[1] / "allAdRewrite.plugin").read_text(encoding="utf-8")
        lines = plugin.splitlines()
        current = [line for line in lines if "rrtv.js" in line and "tag=RRTV" in line]
        with self.assertRaisesRegex(ValueError, "trigger inventory changed"):
            remove_noop_rrtv_response_triggers(["[Script]", current[0], "[MITM]"])
        fixture = ["[Script]", current[0], current[0], *current[1:], "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate RRTV response trigger"):
            remove_noop_rrtv_response_triggers(fixture)



    def test_removes_reviewed_domain_reject_shadowed_handlers_and_only_orphan_mitm_hosts(self):
        from apply_local_overrides import (
            REDUNDANT_DOMAIN_REJECT_REWRITES,
            REDUNDANT_DOMAIN_REJECT_SCRIPTS,
            REDUNDANT_DOMAIN_REJECT_MITM_HOSTS,
            remove_pangolin_shadowed_ad_handlers,
            remove_redundant_domain_reject_layers,
        )

        def as_tuple(value):
            return (value,) if isinstance(value, str) else tuple(value)

        rules = set()
        rewrite_markers = []
        script_markers = []
        for covering, markers in REDUNDANT_DOMAIN_REJECT_REWRITES.values():
            rules.update(as_tuple(covering))
            rewrite_markers.extend(as_tuple(markers))
        for covering, markers in REDUNDANT_DOMAIN_REJECT_SCRIPTS.values():
            rules.update(as_tuple(covering))
            script_markers.extend(as_tuple(markers))
        for covering in REDUNDANT_DOMAIN_REJECT_MITM_HOSTS.values():
            rules.update(as_tuple(covering))

        fixture = [
            "[Rule]", *sorted(rules),
            "[Rewrite]", *rewrite_markers,
            "[Script]", *script_markers,
            "[MITM]",
            "hostname = " + ", ".join([
                *REDUNDANT_DOMAIN_REJECT_MITM_HOSTS.keys(),
                "*.iqiyi.com", "*.weibo.cn", "keep.example.com",
            ]),
        ]
        fixture, _ = remove_pangolin_shadowed_ad_handlers(fixture)
        cleaned, removed = remove_redundant_domain_reject_layers(fixture)

        for rule in rules:
            self.assertIn(rule, cleaned)
        for handler in rewrite_markers + script_markers:
            self.assertNotIn(handler, cleaned)
        mitm = next(line for line in cleaned if line.startswith("hostname ="))
        for host in REDUNDANT_DOMAIN_REJECT_MITM_HOSTS:
            self.assertNotIn(host, mitm)
        self.assertIn("*.iqiyi.com", mitm)
        self.assertIn("*.weibo.cn", mitm)
        self.assertIn("keep.example.com", mitm)
        self.assertEqual(
            removed,
            len(rewrite_markers) + len(script_markers) + len(REDUNDANT_DOMAIN_REJECT_MITM_HOSTS),
        )
        again, second_removed = remove_redundant_domain_reject_layers(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)

    def test_domain_reject_shadow_cleanup_requires_all_covering_rules_for_multi_domain_matcher(self):
        from apply_local_overrides import (
            REDUNDANT_DOMAIN_REJECT_REWRITES,
            remove_redundant_domain_reject_layers,
        )
        covering, markers = REDUNDANT_DOMAIN_REJECT_REWRITES["api-access.pangolin-sdk-toutiao.com"]
        self.assertIsInstance(covering, tuple)
        fixture = [
            "[Rule]", covering[0],
            "[Rewrite]", *markers,
            "[Script]", "[MITM]",
            "hostname = api-access.pangolin-sdk-toutiao.com",
        ]
        cleaned, removed = remove_redundant_domain_reject_layers(fixture)
        self.assertEqual(removed, 0)
        self.assertIn(markers[0], cleaned)
        self.assertIn(markers[1], cleaned)
        self.assertIn("api-access.pangolin-sdk-toutiao.com", cleaned[-1])


    def test_sync_workflow_runs_final_cross_layer_cleanup_after_all_app_optimizers(self):
        from pathlib import Path
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "sync.yml").read_text(encoding="utf-8")
        final_optimizer = workflow.index("python3 tools/optimize_splash_rules.py --plugin /tmp/loon-build/allAdRewrite.plugin")
        final_cleanup = workflow.index(
            "python3 tools/apply_local_overrides.py --plugin /tmp/loon-build/allAdRewrite.plugin",
            final_optimizer,
        )
        next_stage = workflow.index("# Pin remaining Romeo raw URLs", final_cleanup)
        self.assertLess(final_optimizer, final_cleanup)
        self.assertLess(final_cleanup, next_stage)


    def test_removes_final_optimizer_emitted_legacy_domain_reject_matchers(self):
        from apply_local_overrides import remove_redundant_domain_reject_layers

        adx = r"request if ${url} ~= /^https?:\\/\\/adx\\.yg84\\.com\\/sdk\\/ad\\/.*/i then reject(404)"
        mobads = r"request if ${url} ~= /^https?:\\/\\/mobads\\.baidu\\.com\\/.*/i then reject(404)"
        soul = r"^https?:\\/\\/ssp\\.soulapp\\.cn\\/api\\/q reject-dict"
        qq = r"^https?:\\/\\/us\\.l\\.qq\\.com\\/exapp reject-200"
        fixture = [
            "[Rule]",
            "DOMAIN-SUFFIX,yg84.com,REJECT",
            "DOMAIN-SUFFIX,mobads.baidu.com,REJECT",
            "DOMAIN,ssp.soulapp.cn,REJECT",
            "DOMAIN-SUFFIX,l.qq.com,REJECT",
            "[Rewrite]", adx, mobads, soul, qq,
            "[Script]",
            "[MITM]",
            "hostname = adx.yg84.com, mobads.baidu.com, ssp.soulapp.cn, us.l.qq.com, keep.example.com",
        ]
        cleaned, removed = remove_redundant_domain_reject_layers(fixture)
        for handler in (adx, mobads, soul, qq):
            self.assertNotIn(handler, cleaned)
        self.assertEqual(
            next(line for line in cleaned if line.startswith("hostname =")),
            "hostname = keep.example.com",
        )
        self.assertEqual(removed, 8)


    def test_removes_all_three_didi_activity_mget_request_duplicates_only_with_native_rewrite(self):
        from apply_local_overrides import (
            DIDI_ACTIVITY_MGET_REWRITE,
            DIDI_ACTIVITY_MGET_REQUEST_RULES,
            remove_didi_activity_mget_request_duplicates,
        )
        fixture = [
            "[Rewrite]", DIDI_ACTIVITY_MGET_REWRITE,
            *DIDI_ACTIVITY_MGET_REQUEST_RULES,
            "request if ${url} ~= /^https:\\/\\/res\\.xiaojukeji\\.com\\/resapi\\/activity\\/getInsActivityV2/i then reject_dict(200)",
            "[MITM]", "hostname = res.xiaojukeji.com, keep.example.com",
        ]
        cleaned, removed = remove_didi_activity_mget_request_duplicates(fixture)
        self.assertEqual(removed, 3)
        self.assertIn(DIDI_ACTIVITY_MGET_REWRITE, cleaned)
        self.assertIn("request if ${url} ~= /^https:\\/\\/res\\.xiaojukeji\\.com\\/resapi\\/activity\\/getInsActivityV2/i then reject_dict(200)", cleaned)
        self.assertEqual(remove_didi_activity_mget_request_duplicates(cleaned), (cleaned, 0))

    def test_didi_activity_script_duplicates_are_preserved_without_native_rewrite(self):
        from apply_local_overrides import (
            DIDI_ACTIVITY_MGET_REQUEST_RULES,
            remove_didi_activity_mget_request_duplicates,
        )
        fixture = ["[Rewrite]", *DIDI_ACTIVITY_MGET_REQUEST_RULES, "[Script]", "[MITM]"]
        self.assertEqual(remove_didi_activity_mget_request_duplicates(fixture), (fixture, 0))

    def test_didi_activity_cleanup_fails_closed_on_duplicate_inventory(self):
        from apply_local_overrides import (
            DIDI_ACTIVITY_MGET_REWRITE,
            DIDI_ACTIVITY_MGET_REQUEST_RULES,
            remove_didi_activity_mget_request_duplicates,
        )
        fixture = ["[Rewrite]", DIDI_ACTIVITY_MGET_REWRITE, DIDI_ACTIVITY_MGET_REWRITE,
                   *DIDI_ACTIVITY_MGET_REQUEST_RULES, "[Script]", "[MITM]"]
        with self.assertRaisesRegex(ValueError, "duplicate Didi activity mget inventory"):
            remove_didi_activity_mget_request_duplicates(fixture)


    def test_didi_activity_cleanup_matches_real_generated_plugin_escaping(self):
        from pathlib import Path
        from apply_local_overrides import (
            DIDI_ACTIVITY_MGET_GUARDED_REWRITE,
            DIDI_ACTIVITY_MGET_REQUEST_RULES,
            remove_didi_activity_mget_request_duplicates,
        )

        # The current anti-lookahead matcher covers /mget? but deliberately
        # excludes the bare /mget endpoint, whose explicit request row must remain.
        guarded_fixture = [
            "[Rewrite]",
            DIDI_ACTIVITY_MGET_GUARDED_REWRITE,
            DIDI_ACTIVITY_MGET_REQUEST_RULES[1],
            DIDI_ACTIVITY_MGET_REQUEST_RULES[2],
            "[Script]",
        ]
        guarded_cleaned, guarded_removed = remove_didi_activity_mget_request_duplicates(guarded_fixture)
        self.assertEqual(guarded_removed, 1)
        self.assertNotIn(DIDI_ACTIVITY_MGET_REQUEST_RULES[1], guarded_cleaned)
        self.assertIn(DIDI_ACTIVITY_MGET_REQUEST_RULES[2], guarded_cleaned)
        self.assertEqual(remove_didi_activity_mget_request_duplicates(guarded_cleaned), (guarded_cleaned, 0))

        plugin_path = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        lines = plugin_path.read_text(encoding="utf-8").splitlines()
        cleaned, removed = remove_didi_activity_mget_request_duplicates(lines)
        self.assertLessEqual(removed, 1)
        self.assertIn("getInsActivityV2", "\\n".join(cleaned))
        self.assertFalse(any(
            "xiaojukeji" in line
            and "resapi" in line
            and "activity" in line
            and r"mget\?" in line
            for line in cleaned
        ))
        self.assertEqual(remove_didi_activity_mget_request_duplicates(cleaned), (cleaned, 0))


class PinduoduoHttpdnsSubnetRequestStormTests(unittest.TestCase):
    def test_removes_only_the_known_overbroad_httpdns_subnet_reject(self):
        from apply_local_overrides import cleanup_pdd_request_storm_rules

        target = "IP-CIDR,203.107.1.0/24,REJECT,no-resolve"
        fixture = [
            "[Rule]",
            target,
            "IP-CIDR,203.107.2.0/24,REJECT,no-resolve",
            "IP-CIDR,203.107.1.10/32,DIRECT,no-resolve",
            "[Rewrite]",
            target,
        ]
        result, removed = cleanup_pdd_request_storm_rules(fixture)
        self.assertEqual(removed, 1)
        rules = result[:result.index("[Rewrite]")]
        self.assertNotIn(target, rules)
        self.assertIn("IP-CIDR,203.107.2.0/24,REJECT,no-resolve", rules)
        self.assertIn("IP-CIDR,203.107.1.10/32,DIRECT,no-resolve", rules)
        self.assertIn(target, result[result.index("[Rewrite]"):])
        again, second_removed = cleanup_pdd_request_storm_rules(result)
        self.assertEqual(again, result)
        self.assertEqual(second_removed, 0)

    def test_generated_plugin_does_not_restore_httpdns_subnet_reject(self):
        from pathlib import Path
        from apply_local_overrides import apply

        plugin = Path(__file__).with_name("allAdRewrite.plugin")
        result = apply(plugin.read_text(encoding="utf-8"))
        self.assertNotIn("IP-CIDR,203.107.1.0/24,REJECT,no-resolve", result)

    def test_removes_request_shadowed_and_reviewed_duplicate_rewrite_rules(self):
        from apply_local_overrides import (
            DEAD_RESPONSE_REWRITE_PAIRS, JIN10_BASE_REQUEST,
            JIN10_LOWER_PRIORITY_DUPLICATE, MAIL163_BASE_REQUEST,
            MAIL163_CANONICAL_REQUEST, remove_dead_or_duplicate_rewrite_rules,
        )
        fixture = ["[Rewrite]"]
        for request, response in DEAD_RESPONSE_REWRITE_PAIRS:
            fixture.extend((request, response))
        fixture.extend((JIN10_BASE_REQUEST, JIN10_LOWER_PRIORITY_DUPLICATE,
                        MAIL163_BASE_REQUEST, MAIL163_CANONICAL_REQUEST, "[Script]"))
        cleaned, removed = remove_dead_or_duplicate_rewrite_rules(fixture)
        self.assertEqual(removed, len(DEAD_RESPONSE_REWRITE_PAIRS))
        for _, response in DEAD_RESPONSE_REWRITE_PAIRS:
            self.assertNotIn(response, cleaned)
        self.assertIn(JIN10_BASE_REQUEST, cleaned)
        self.assertIn(JIN10_LOWER_PRIORITY_DUPLICATE, cleaned)
        self.assertIn(MAIL163_BASE_REQUEST, cleaned)
        self.assertIn(MAIL163_CANONICAL_REQUEST, cleaned)
        again, second_removed = remove_dead_or_duplicate_rewrite_rules(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)

    def test_keeps_response_rule_when_request_reject_cover_is_missing(self):
        from apply_local_overrides import DEAD_RESPONSE_REWRITE_PAIRS, remove_dead_or_duplicate_rewrite_rules
        _, response = DEAD_RESPONSE_REWRITE_PAIRS[0]
        cleaned, removed = remove_dead_or_duplicate_rewrite_rules(["[Rewrite]", response])
        self.assertEqual(removed, 0)
        self.assertIn(response, cleaned)


    def test_removes_legacy_amap_request_rules_covered_by_consolidated_rules(self):
        from apply_local_overrides import AMAP_DUPLICATE_REQUEST_REWRITES, remove_redundant_amap_request_rewrites
        fixture = ["[Rewrite]", *AMAP_DUPLICATE_REQUEST_REWRITES.keys(), *dict.fromkeys(AMAP_DUPLICATE_REQUEST_REWRITES.values())]
        cleaned, removed = remove_redundant_amap_request_rewrites(fixture)
        self.assertEqual(removed, len(AMAP_DUPLICATE_REQUEST_REWRITES))
        for duplicate in AMAP_DUPLICATE_REQUEST_REWRITES:
            self.assertNotIn(duplicate, cleaned)
        for covering in AMAP_DUPLICATE_REQUEST_REWRITES.values():
            self.assertIn(covering, cleaned)
        again, second_removed = remove_redundant_amap_request_rewrites(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)


    def test_keeps_higher_priority_amap_matcher_when_base_cover_was_pruned(self):
        from apply_local_overrides import (
            AMAP_DUPLICATE_REQUEST_REWRITES,
            remove_redundant_amap_request_rewrites,
        )
        duplicate = next(iter(AMAP_DUPLICATE_REQUEST_REWRITES))
        # Source-priority reconciliation can already remove the lower-priority
        # equivalent base row. The surviving independent-App matcher must remain.
        cleaned, removed = remove_redundant_amap_request_rewrites(["[Rewrite]", duplicate])
        self.assertEqual(cleaned, ["[Rewrite]", duplicate])
        self.assertEqual(removed, 0)


    def test_removes_additional_goofish_rules_covered_by_broader_matchers(self):
        from apply_local_overrides import COVERED_REWRITE_PAIRS, remove_dead_or_duplicate_rewrite_rules
        fixture = ["[Rewrite]", *dict.fromkeys(
            item for pair in COVERED_REWRITE_PAIRS for item in pair
        )]
        cleaned, removed = remove_dead_or_duplicate_rewrite_rules(fixture)
        self.assertEqual(removed, len(COVERED_REWRITE_PAIRS))
        for covering, covered in COVERED_REWRITE_PAIRS:
            self.assertIn(covering, cleaned)
            self.assertNotIn(covered, cleaned)
        again, second_removed = remove_dead_or_duplicate_rewrite_rules(cleaned)
        self.assertEqual(again, cleaned)
        self.assertEqual(second_removed, 0)


    def test_normalizes_generated_double_escaped_regex_literals(self):
        from apply_local_overrides import (
            DEAD_RESPONSE_REWRITE_PAIRS, COVERED_REWRITE_PAIRS,
            JIN10_BASE_REQUEST, JIN10_LOWER_PRIORITY_DUPLICATE,
            MAIL163_BASE_REQUEST, MAIL163_CANONICAL_REQUEST,
            remove_dead_or_duplicate_rewrite_rules,
        )
        generated_rules = [
            item.replace("\\", "\\\\")
            for pair in (*DEAD_RESPONSE_REWRITE_PAIRS, *COVERED_REWRITE_PAIRS)
            for item in pair
        ]
        generated_rules.extend(item.replace("\\", "\\\\") for item in (
            JIN10_BASE_REQUEST, JIN10_LOWER_PRIORITY_DUPLICATE,
            MAIL163_BASE_REQUEST, MAIL163_CANONICAL_REQUEST))
        fixture = ["[Rewrite]", *dict.fromkeys(generated_rules)]
        cleaned, removed = remove_dead_or_duplicate_rewrite_rules(fixture)
        self.assertEqual(removed, len(DEAD_RESPONSE_REWRITE_PAIRS) + len(COVERED_REWRITE_PAIRS))
        expected_kept = {
            item.replace("\\", "\\\\")
            for pair in (*DEAD_RESPONSE_REWRITE_PAIRS, *COVERED_REWRITE_PAIRS)
            for item in (pair[0],)
        }
        expected_kept.update((
            JIN10_BASE_REQUEST.replace("\\", "\\\\"),
            JIN10_LOWER_PRIORITY_DUPLICATE.replace("\\", "\\\\"),
            MAIL163_BASE_REQUEST.replace("\\", "\\\\"),
            MAIL163_CANONICAL_REQUEST.replace("\\", "\\\\"),
        ))
        self.assertEqual(set(cleaned[1:]), expected_kept)

    def test_checked_in_plugin_removes_amap_response_rule_shadowed_by_request_reject(self):
        from pathlib import Path
        from apply_local_overrides import DEAD_RESPONSE_REWRITE_PAIRS, apply
        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        cleaned = apply(plugin.read_text(encoding="utf-8"))
        amap_request, amap_response = DEAD_RESPONSE_REWRITE_PAIRS[0]
        self.assertIn(amap_request, cleaned)
        self.assertNotIn(amap_response, cleaned)

    def test_fails_closed_on_duplicate_reviewed_rewrite_inventory(self):
        from apply_local_overrides import JIN10_BASE_REQUEST, remove_dead_or_duplicate_rewrite_rules
        with self.assertRaisesRegex(ValueError, "duplicate reviewed Rewrite overlap inventory"):
            remove_dead_or_duplicate_rewrite_rules(["[Rewrite]", JIN10_BASE_REQUEST, JIN10_BASE_REQUEST])


class CrossLayerRuleCleanupTests(unittest.TestCase):
    def test_removes_rule_covered_http_rewrite_and_narrow_rule_duplicate(self):
        from apply_local_overrides import (
            AMDC_HTTP_RULE_COVER,
            HUYA_HTTPDNS_RULE_BROAD,
            HUYA_HTTPDNS_RULE_NARROW,
            REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS,
            remove_reviewed_cross_layer_overlaps,
        )
        shadow = next(
            line for line in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS
            if "mobileDispatch" in line
        )
        fixture = [
            "[Rule]", AMDC_HTTP_RULE_COVER,
            HUYA_HTTPDNS_RULE_BROAD, HUYA_HTTPDNS_RULE_NARROW,
            "[Rewrite]", shadow,
            "[MITM]", "hostname = amdc.m.taobao.com",
        ]
        cleaned, removed = remove_reviewed_cross_layer_overlaps(fixture)
        self.assertEqual(removed, 2)
        self.assertNotIn(shadow, cleaned)
        self.assertNotIn(HUYA_HTTPDNS_RULE_NARROW, cleaned)
        self.assertIn(AMDC_HTTP_RULE_COVER, cleaned)
        self.assertIn(HUYA_HTTPDNS_RULE_BROAD, cleaned)

    def test_removes_goofish_legacy_rules_only_with_newer_covering_matchers(self):
        from apply_local_overrides import (
            REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS,
            remove_reviewed_cross_layer_overlaps,
        )
        legacy = [line for line in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS
                  if "goofish.com" in line]
        covers = [coverage for line, (coverage, _reason)
                  in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS.items()
                  if "goofish.com" in line]
        fixture = ["[Rewrite]", *legacy, *covers, "[Script]", "[MITM]"]
        cleaned, removed = remove_reviewed_cross_layer_overlaps(fixture)
        self.assertEqual(removed, len(legacy))
        for line in legacy:
            self.assertNotIn(line, cleaned)
        for line in covers:
            self.assertIn(line, cleaned)

    def test_preserves_independent_amap_matcher_and_removes_only_cross_layer_shadows(self):
        from apply_local_overrides import (
            AMAP_MAIN_PAGE_BASE_COVER,
            AMAP_MAIN_PAGE_BASE_RESIDUAL,
            AMAP_MAIN_PAGE_NARROW_MATCHER,
            AMAP_MAIN_PAGE_WIDE_MATCHER,
            REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS,
            remove_reviewed_cross_layer_overlaps,
        )
        amap_shadows = [line for line in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS
                        if "m5.amap.com" in line or "m5-zb.amap.com" in line]
        covers = [coverage for line, (coverage, _reason)
                  in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS.items()
                  if ("m5.amap.com" in line or "m5-zb.amap.com" in line)
                  and coverage != AMAP_MAIN_PAGE_BASE_COVER]
        fixture = [
            "[Rewrite]", AMAP_MAIN_PAGE_BASE_COVER, AMAP_MAIN_PAGE_WIDE_MATCHER,
            *amap_shadows, *dict.fromkeys(covers), "[MITM]", "hostname = *.amap.com",
        ]
        cleaned, removed = remove_reviewed_cross_layer_overlaps(fixture)
        self.assertEqual(removed, len(amap_shadows))
        self.assertIn(AMAP_MAIN_PAGE_WIDE_MATCHER, cleaned)
        self.assertNotIn(AMAP_MAIN_PAGE_NARROW_MATCHER, cleaned)
        self.assertIn(AMAP_MAIN_PAGE_BASE_RESIDUAL, cleaned)
        self.assertNotIn(AMAP_MAIN_PAGE_BASE_COVER, cleaned)
        residual_pattern = AMAP_MAIN_PAGE_BASE_RESIDUAL.split(None, 1)[0].replace(r"\/", "/")
        wide_pattern = AMAP_MAIN_PAGE_WIDE_MATCHER.split("~= /", 1)[1].rsplit("/i then", 1)[0].replace(r"\/", "/")
        residual_regex = re.compile(residual_pattern)
        wide_regex = re.compile(wide_pattern, re.I)
        amap_base_path = "/ws/faas/amap-navigation/main-page-assets"
        self.assertFalse(residual_regex.search("https://m5.amap.com" + amap_base_path))
        self.assertTrue(wide_regex.search("https://m5.amap.com" + amap_base_path))
        self.assertTrue(residual_regex.search("https://m1.amap.com" + amap_base_path))
        self.assertTrue(residual_regex.search("http://m5.amap.com" + amap_base_path))
        for line in amap_shadows:
            self.assertNotIn(line, cleaned)
        for line in covers:
            self.assertIn(line, cleaned)

    def test_reviewed_generated_rewrite_cleanup_narrows_real_overlaps(self):
        from apply_local_overrides import apply_reviewed_generated_rewrite_cleanup
        mobile_wide = r"^https?:\/\/mobile-api2011\.elong\.com\/ad(?:v|gateway) reject-200"
        mobile_specific = r"^https?:\/\/mobile-api2011\.elong\.com\/adgateway\/newad\/list reject-dict"
        mcd_wide = r"^https?:\/\/api\.mcd\.cn\/bff\/portal\/(home\/splash|richpop) reject-200"
        mcd_specific = r"^https?:\/\/api\.mcd\.cn\/bff\/portal\/richpop reject-dict"
        beingfine_wide = r"^https?:\/\/(img|hwimg)\.beingfine\.cn\/(?:float_button|card) reject-dict"
        beingfine_duplicate = r"^https?:\/\/hwimg\.beingfine\.cn\/(?:card|Channel) reject-dict"
        hupu_request = r"request if ${url} ~= /^https?:\/\/goblin\.hupu\.com\/.+\/interfaceAd\// then reject(404)"
        hupu_response = (
            r'response if ${url} ~= /^https:\/\/goblin\.hupu\.com\/\d\/\d\.\d\.\d+\/interfaceAd\/getOther/i '
            r'then response.json.jq(".ad_code = -41 | .ads = [] | if has(\"interval\") then .interval = 0 else . end")'
        )
        fixture = ["[Rewrite]", mobile_wide, mobile_specific, mcd_wide, mcd_specific,
                   beingfine_wide, beingfine_duplicate, hupu_request, hupu_response,
                   "[Script]", "[MITM]"]
        cleaned, counts = apply_reviewed_generated_rewrite_cleanup(fixture)
        self.assertEqual(counts, {"removed": 0, "narrowed": 4})
        self.assertNotIn(mobile_wide, cleaned)
        self.assertIn(mobile_specific, cleaned)
        self.assertIn(mcd_specific, cleaned)
        self.assertNotIn(mcd_wide, cleaned)
        self.assertIn(beingfine_wide, cleaned)
        self.assertNotIn(beingfine_duplicate, cleaned)
        self.assertIn(hupu_response, cleaned)
        self.assertNotIn(hupu_request, cleaned)
        again, second_counts = apply_reviewed_generated_rewrite_cleanup(cleaned)
        self.assertEqual(second_counts, {"removed": 0, "narrowed": 0})
        self.assertEqual(again, cleaned)

    def test_goofish_selective_response_cleaner_is_not_shadowed_by_request_rejects(self):
        from apply_local_overrides import apply_reviewed_generated_rewrite_cleanup
        response = (
            r'response if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.item\.search\.activate\//i '
            r'then response.json.jq(".data.cardList |= map(if has(\"cardData\") and (.cardData | has(\"hotwords\")) then .cardData |= del(.hotwords) else . end)")'
        )
        broad = r"request if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.item\.search\.activate/i then reject_dict(200)"
        versioned = r"request if ${url} ~= /^https:\/\/acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.item\.search\.activate\/2\.0/i then reject_dict(200)"
        legacy = r"^https?:\/\/(g-)?acs\.m\.goofish\.com\/gw\/mtop\.taobao\.idlemtopsearch\.item\.search\.activate\/ reject-dict"
        fixture = ["[Rewrite]", broad, versioned, legacy, response, "[Script]", "[MITM]"]
        cleaned, counts = apply_reviewed_generated_rewrite_cleanup(fixture)
        self.assertEqual(counts, {"removed": 1, "narrowed": 2})
        self.assertIn(response, cleaned)
        self.assertNotIn(versioned, cleaned)
        self.assertNotIn(broad, cleaned)
        self.assertNotIn(legacy, cleaned)
        self.assertTrue(any("(?!" in line and "acs" in line for line in cleaned))
        again, second_counts = apply_reviewed_generated_rewrite_cleanup(cleaned)
        self.assertEqual(second_counts, {"removed": 0, "narrowed": 0})
        self.assertEqual(again, cleaned)

    def test_cross_layer_cleanup_is_idempotent(self):
        from apply_local_overrides import (
            AMDC_HTTP_RULE_COVER,
            AMAP_MAIN_PAGE_BASE_COVER,
            AMAP_MAIN_PAGE_BASE_RESIDUAL,
            AMAP_MAIN_PAGE_WIDE_MATCHER,
            HUYA_HTTPDNS_RULE_BROAD,
            HUYA_HTTPDNS_RULE_NARROW,
            REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS,
            remove_reviewed_cross_layer_overlaps,
        )
        shadows = list(REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS)
        rule_covers = [AMDC_HTTP_RULE_COVER, HUYA_HTTPDNS_RULE_BROAD, HUYA_HTTPDNS_RULE_NARROW]
        rewrite_covers = [
            cover for cover, _reason in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS.values()
            if not cover.startswith("URL-REGEX,") and cover != AMAP_MAIN_PAGE_BASE_COVER
        ]
        fixture = [
            "[Rule]", *rule_covers,
            "[Rewrite]", AMAP_MAIN_PAGE_BASE_COVER, AMAP_MAIN_PAGE_WIDE_MATCHER,
            *shadows, *dict.fromkeys(rewrite_covers),
            "[MITM]", "hostname = *.amap.com",
        ]
        cleaned, _ = remove_reviewed_cross_layer_overlaps(fixture)
        self.assertIn(AMAP_MAIN_PAGE_WIDE_MATCHER, cleaned)
        self.assertIn(AMAP_MAIN_PAGE_BASE_RESIDUAL, cleaned)
        again, removed = remove_reviewed_cross_layer_overlaps(cleaned)
        self.assertEqual(removed, 0)
        self.assertEqual(again, cleaned)

    def test_cross_layer_cleanup_fails_closed_without_covering_matcher(self):
        from apply_local_overrides import (
            HUYA_HTTPDNS_RULE_NARROW,
            REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS,
            remove_reviewed_cross_layer_overlaps,
        )
        shadow = next(line for line in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS
                      if "mobileDispatch" in line)
        with self.assertRaisesRegex(ValueError, "coverage missing or ambiguous"):
            remove_reviewed_cross_layer_overlaps(["[Rewrite]", shadow, "[Rule]"])
        with self.assertRaisesRegex(ValueError, "Huya HTTPDNS Rule overlap inventory changed"):
            remove_reviewed_cross_layer_overlaps(["[Rule]", HUYA_HTTPDNS_RULE_NARROW])

    def test_generated_plugin_contains_no_confirmed_cross_layer_shadows(self):
        from pathlib import Path
        from apply_local_overrides import (
            AMAP_MAIN_PAGE_BASE_RESIDUAL,
            AMAP_MAIN_PAGE_NARROW_MATCHER,
            AMAP_MAIN_PAGE_WIDE_MATCHER,
            REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS,
            apply,
        )
        plugin = Path(__file__).resolve().parents[1] / "allAdRewrite.plugin"
        cleaned = apply(plugin.read_text(encoding="utf-8"))
        for line in REVIEWED_CROSS_LAYER_REWRITE_EXCLUSIONS:
            self.assertNotIn(line, cleaned)
        self.assertIn(AMAP_MAIN_PAGE_WIDE_MATCHER, cleaned)
        self.assertNotIn(AMAP_MAIN_PAGE_NARROW_MATCHER, cleaned)
        self.assertIn(AMAP_MAIN_PAGE_BASE_RESIDUAL, cleaned)
        self.assertEqual(apply(cleaned), cleaned)

    def test_mcdonalds_splash_override_is_durable_and_idempotent(self):
        result = apply(BASE)
        self.assertEqual(result.count(MCD_SPLASH_RULE), 1)
        self.assertLess(result.index(MCD_SPLASH_RULE), result.index("[Script]"))
        self.assertIn("api.mcd.cn", REQUIRED_MCD_SPLASH_MITM_HOSTS)
        mitm = result.split("[MITM]", 1)[1]
        self.assertIn("api.mcd.cn", mitm)
        self.assertEqual(apply(result), result)


class XingjiuLocalResponseIntegrationTests(unittest.TestCase):
    def test_local_response_handlers_arguments_scripts_and_mitm_are_durable(self):
        from apply_local_overrides import (
            XINGJIU_LOCAL_ARGUMENTS,
            XINGJIU_LOCAL_SCRIPT_TRIGGERS,
            REQUIRED_XINGJIU_LOCAL_MITM_HOSTS,
        )
        from apply_local_overrides import ensure_section_entries
        result = apply(BASE)
        fixture = ensure_section_entries("[Argument]\n" + result, "Argument", XINGJIU_LOCAL_ARGUMENTS)
        fixture = ensure_section_entries(fixture, "Script", XINGJIU_LOCAL_SCRIPT_TRIGGERS)
        argument_section = fixture.split("[Argument]", 1)[1].split("[Rewrite]", 1)[0]
        script_section = fixture.split("[Script]", 1)[1].split("[MITM]", 1)[0]
        mitm_section = fixture.split("[MITM]", 1)[1]
        for entry in XINGJIU_LOCAL_ARGUMENTS:
            self.assertEqual(argument_section.count(entry), 1)
        for trigger in XINGJIU_LOCAL_SCRIPT_TRIGGERS:
            self.assertEqual(script_section.count(trigger), 1)
            if "umetrip-response.js" in trigger:
                self.assertIn("scripts/xingjiu/umetrip-response.js", trigger)
                self.assertIn("binary-body-mode=true", trigger)
            elif "dianping-response.js" in trigger:
                self.assertIn("scripts/xingjiu/dianping-response.js", trigger)
                self.assertIn("binary-body-mode=true", trigger)
            else:
                self.assertIn("scripts/xingjiu/app-response.js", trigger)
            self.assertNotIn("xingjiu29/", trigger)
        for host in REQUIRED_XINGJIU_LOCAL_MITM_HOSTS:
            self.assertIn(host, mitm_section)
        self.assertEqual(ensure_section_entries(fixture, "Argument", XINGJIU_LOCAL_ARGUMENTS), fixture)
        self.assertEqual(ensure_section_entries(fixture, "Script", XINGJIU_LOCAL_SCRIPT_TRIGGERS), fixture)
        self.assertEqual(apply(result), result)

    def test_xingjiu_local_script_triggers_are_path_scoped(self):
        from apply_local_overrides import XINGJIU_LOCAL_SCRIPT_TRIGGERS
        joined = "\n".join(XINGJIU_LOCAL_SCRIPT_TRIGGERS)
        self.assertIn(r"app\.meruki\.cn", joined)
        self.assertIn(r"mtop\.damai\.", joined)
        self.assertIn(r"api-sams\.walmartmobile\.cn", joined)
        self.assertIn(r"api-hyper\.walmartmobile\.cn", joined)
        self.assertIn(r"res\.kfc\.com\.cn", joined)
        self.assertIn(r"huazhu\.com", joined)
        self.assertIn(r"api\.maoyan\.com", joined)
        self.assertNotIn("dynamicad.kfc.com.cn", joined)
        self.assertNotIn("walmartmobile.cn/", joined.replace("api-sams.walmartmobile.cn/", "").replace("api-hyper.walmartmobile.cn/", ""))
