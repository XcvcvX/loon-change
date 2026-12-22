import unittest

from apply_local_overrides import PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES
from deep_audit import audit_rewrite_overlaps, parse_rewrite_details
from rewrite_matcher_proofs import (
    PROOF_DOMAIN,
    prove_matcher_relation,
    prove_negative_lookahead_empty,
)


URL_TOKEN = "$" + "{url}"


class MatcherProofTests(unittest.TestCase):
    def test_all_eleven_negative_lookahead_matchers_are_proven_empty(self):
        self.assertEqual(len(PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES), 11)
        for line in PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES:
            parsed = parse_rewrite_details(line)
            self.assertIsNotNone(parsed, line)
            _phase, matcher, flags, _action = parsed
            proof = prove_negative_lookahead_empty(matcher, flags)
            self.assertEqual(proof["status"], "proven_empty", (line, proof))
            self.assertEqual(proof["proof_domain"], PROOF_DOMAIN)

    def test_dead_lookahead_rules_are_reported_separately_from_unknown_skips(self):
        dead = PROVEN_EMPTY_NEGATIVE_LOOKAHEAD_RULES[1]
        live = (
            "request if " + URL_TOKEN +
            r" ~= /^(?!https:\/\/blocked\.example\.com\/)(?:https:\/\/api\.example\.com\/ads)/i then reject(404)"
        )
        report = audit_rewrite_overlaps([(1, dead), (2, live)])
        self.assertEqual(len(report["rewrite_overlap_proven_empty_rules"]), 1)
        self.assertEqual(report["rewrite_overlap_proven_empty_rules"][0]["line"], 1)
        self.assertEqual(report["rewrite_overlap_skipped_rules"], 0)
        self.assertEqual(report["rewrite_overlap_sampled_rules"], 1)

    def test_complete_directional_containment_and_equivalence(self):
        narrow = r"^https:\/\/api\.example\.com\/ads\/banner"
        broad = r"^https:\/\/api\.example\.com\/ads\/"
        relation = prove_matcher_relation(narrow, "", broad, "")
        self.assertEqual(relation["relation"], "left_subset_right")
        self.assertIs(relation["left_subset_right"], True)
        self.assertIs(relation["right_subset_left"], False)
        self.assertEqual(relation["proof_domain"], PROOF_DOMAIN)

        equivalent = prove_matcher_relation(narrow, "", narrow, "")
        self.assertEqual(equivalent["relation"], "equivalent")
        self.assertTrue(equivalent["left_subset_right"])
        self.assertTrue(equivalent["right_subset_left"])

    def test_case_flags_are_part_of_the_full_matcher_language(self):
        insensitive = r"^https:\/\/api\.example\.com\/Ads"
        sensitive = r"^https:\/\/api\.example\.com\/ads"
        relation = prove_matcher_relation(insensitive, "i", sensitive, "")
        self.assertEqual(relation["relation"], "right_subset_left")
        self.assertTrue(relation["right_subset_left"])
        self.assertFalse(relation["left_subset_right"])

    def test_leading_negative_lookahead_is_modeled_as_language_difference(self):
        broad = r"^(?!https:\/\/api\.example\.com\/excluded)(?:https?:\/\/api\.example\.com\/.*)"
        narrow = r"^https:\/\/api\.example\.com\/ads\/"
        relation = prove_matcher_relation(narrow, "", broad, "")
        self.assertEqual(relation["relation"], "left_subset_right")
        self.assertTrue(relation["left_subset_right"])
        self.assertFalse(relation["right_subset_left"])

        excluded = prove_matcher_relation(
            r"^https:\/\/api\.example\.com\/excluded\/item", "", broad, ""
        )
        self.assertEqual(excluded["relation"], "neither_subset")
        self.assertFalse(excluded["left_subset_right"])
        self.assertFalse(excluded["right_subset_left"])

    def test_real_unknown_pairs_now_have_full_negative_lookahead_proofs(self):
        amap_narrow = r"^https?:\/\/m\d\.amap\.com\/ws\/shield\/search\/new_hotword\?"
        amap_broad = r"^(?!(?i:https:\/\/m5\.amap\.com\/ws\/(?:mapapi\/hint_text\/offline_data|message\/notice\/list|shield\/search\/new_hotword)))(?:https?:\/\/m\d\.amap\.com\/ws\/(mapapi\/hint_text\/offline_data|message\/notice\/list|shield\/search\/new_hotword))"
        amap = prove_matcher_relation(amap_narrow, "", amap_broad, "", overlap_witness="https://m0.amap.com/ws/shield/search/new_hotword?")
        self.assertEqual(amap["relation"], "overlap_without_containment", amap)

        taxi_broad = r"^(?!(?i:https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v1\/other\/fast))(?:https?:\/\/conf\.diditaxi\.com\.cn\/homepage\/v\d\/other\/fast)"
        taxi_narrow = r"^https:\/\/conf\.diditaxi\.com\.cn\/homepage\/v\d\/other\/fast\?"
        taxi = prove_matcher_relation(taxi_narrow, "i", taxi_broad, "", overlap_witness="https://conf.diditaxi.com.cn/homepage/v0/other/fast?")
        self.assertEqual(taxi["relation"], "overlap_without_containment", taxi)

    def test_mid_pattern_negative_lookahead_and_anchored_exclusion(self):
        mid = r"^https:\/\/api\.example\.com\/gateway(?!\?api=blocked\.center)"
        narrow = r"^https:\/\/api\.example\.com\/gateway\?api=allowed\.service"
        relation = prove_matcher_relation(narrow, "", mid, "")
        self.assertEqual(relation["relation"], "left_subset_right", relation)

        anchored = r"^(?!https:\/\/api\.example\.com\/exact\?x=1$)(?:https?:\/\/api\.example\.com\/.*)"
        exact = r"^https:\/\/api\.example\.com\/exact\?x=1$"
        excluded = prove_matcher_relation(exact, "", anchored, "")
        self.assertEqual(excluded["relation"], "neither_subset", excluded)

    def test_last_two_unknown_pairs_are_classified_with_complete_matchers(self):
        fcbox = r"^(?!(?i:https:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/api\/v2\/clientPage\/getHomeLiveInfo$))(?:https?:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/api\/v\d\/clientPage)"
        fcbox_narrow = r"^https:\/\/webchatapp\.fcbox\.com\/fcboxactivityweb\/api\/v2\/clientPage\/modulesAggregated\?"
        relation = prove_matcher_relation(fcbox_narrow, "i", fcbox, "", overlap_witness="https://webchatapp.fcbox.com/fcboxactivityweb/api/v2/clientPage/modulesAggregated?")
        self.assertEqual(relation["relation"], "overlap_without_containment", relation)

        freight = r"^https?:\/\/freight\.xiaojukeji\.com\/gateway(?!\?api=freight\.p\.personal\.center)"
        freight_narrow = r"^https:\/\/freight\.xiaojukeji\.com\/gateway\?api=freight\.d\.core\.multiDisplayV\d"
        relation = prove_matcher_relation(freight_narrow, "i", freight, "", overlap_witness="https://freight.xiaojukeji.com/gateway?api=freight.d.core.multiDisplayV0")
        self.assertEqual(relation["relation"], "overlap_without_containment", relation)

    def test_unsupported_lookaround_and_backreference_return_unknown(self):
        positive_lookahead = r"^https:\/\/(?=api\.example\.com)api\.example\.com\/ads"
        backreference = r"^https:\/\/api\.example\.com\/(ads)\/\1"
        self.assertEqual(
            prove_matcher_relation(positive_lookahead, "", positive_lookahead, "")["relation"],
            "unknown",
        )
        self.assertEqual(
            prove_matcher_relation(backreference, "", backreference, "")["relation"],
            "unknown",
        )

    def test_each_sample_group_gets_all_pairwise_decisions_and_only_exactly_safe_pair(self):
        rows = [
            (10, "request if " + URL_TOKEN + r" ~= /^https:\/\/api\.example\.com\/ads\/banner/ then reject(404)"),
            (20, "request if " + URL_TOKEN + r" ~= /^https:\/\/api\.example\.com\/ads\// then reject(404)"),
            (30, "request if " + URL_TOKEN + r" ~= /^https:\/\/api\.example\.com\/ads\/banner/ then reject(200)"),
        ]
        report = audit_rewrite_overlaps(rows)
        self.assertEqual(len(report["rewrite_overlap_candidate_groups"]), 1)
        self.assertEqual(len(report["rewrite_overlap_pair_analyses"]), 3)
        self.assertEqual(report["rewrite_overlap_pair_analysis_summary"]["pair_count"], 3)
        self.assertEqual(report["rewrite_overlap_pair_analysis_summary"]["safe_to_dedupe_pairs"], 1)
        safe = [item for item in report["rewrite_overlap_pair_analyses"] if item["safe_to_dedupe"]]
        self.assertEqual(len(safe), 1)
        self.assertEqual(safe[0]["removable_line"], 10)
        self.assertEqual(safe[0]["covering_line"], 20)

    def test_invalid_uri_strings_cannot_be_noncontainment_counterexamples(self):
        from rewrite_matcher_proofs import valid_uri_counterexample
        self.assertTrue(valid_uri_counterexample('https://api.example.com/path'))
        self.assertTrue(valid_uri_counterexample('https://[2001:db8::1]:443/path'))
        self.assertFalse(valid_uri_counterexample('https://'))
        self.assertFalse(valid_uri_counterexample('https://api.example.com:bogus/path'))
        self.assertFalse(valid_uri_counterexample('https://api.example.com:99999/path'))
        self.assertFalse(valid_uri_counterexample('https://api.example.com/%ZZ'))
        self.assertFalse(valid_uri_counterexample('https://api.example.com:99999/path'))
        self.assertFalse(valid_uri_counterexample('https://user@name@api.example.com/path'))
        self.assertFalse(valid_uri_counterexample('https://api.example.com/path[bad]'))
        self.assertTrue(valid_uri_counterexample('https://api.example.com/path?next=/banner?x=1#frag?'))
    def test_noncontainment_requires_a_verified_shared_url_witness(self):
        left = r"^https:\/\/api\.example\.com\/ads\/[ab]"
        right = r"^https:\/\/api\.example\.com\/ads\/[bc]"
        no_witness = prove_matcher_relation(left, "", right, "")
        self.assertEqual(no_witness["relation"], "neither_subset")

        relation = prove_matcher_relation(
            left, "", right, "", overlap_witness="https://api.example.com/ads/b"
        )
        self.assertEqual(relation["relation"], "overlap_without_containment")
        self.assertEqual(relation["overlap_witness"], "https://api.example.com/ads/b")
        self.assertTrue(relation["left_not_subset_counterexample"].startswith(("http://", "https://")))
        self.assertTrue(relation["right_not_subset_counterexample"].startswith(("http://", "https://")))

if __name__ == "__main__":
    unittest.main()
