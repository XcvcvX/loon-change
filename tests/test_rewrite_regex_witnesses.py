import re
import unittest

from deep_audit import audit_rewrite_overlaps, build_overlap_samples

URL_TOKEN = chr(36) + "{url}"


class RegexWitnessTests(unittest.TestCase):
    def _request_rule(self, pattern, flags=""):
        return "request if " + URL_TOKEN + " ~= /" + pattern + "/" + flags + " then reject(404)"

    def test_negative_lookahead_candidates_are_checked_against_the_complete_regex(self):
        pattern = r"^(?!https?:\/\/blocked\.example\.com\/ads\/)(?:https?:\/\/api\.example\.com\/(?:ads|promo)\/v\d+\/banner)$"
        samples = build_overlap_samples(pattern, "i")
        compiled = re.compile(re.sub(r"\\+/", "/", pattern), re.I)
        self.assertGreaterEqual(len(samples), 2)
        self.assertTrue(all(compiled.search(url) for url in samples))
        self.assertTrue(all("blocked.example.com" not in url for url in samples))
        report = audit_rewrite_overlaps([(10, self._request_rule(pattern, "i"))])
        self.assertEqual(report["rewrite_overlap_skipped_rules"], 0)
        self.assertEqual(report["rewrite_overlap_sampled_rules"], 1)
        self.assertGreaterEqual(report["rewrite_overlap_multi_witness_rules"], 1)

    def test_scoped_case_group_is_supported_but_positive_lookahead_is_not(self):
        scoped = r"^(?!https?:\/\/api\.example\.com\/blocked)(?i:https:\/\/api\.example\.com\/Ads\/banner)$"
        samples = build_overlap_samples(scoped)
        self.assertEqual(len(samples), 1)
        self.assertTrue(re.search(scoped, samples[0]))
        positive = r"^https:\/\/(?=api\.example\.com)api\.example\.com\/ads"
        report = audit_rewrite_overlaps([(11, self._request_rule(positive))])
        self.assertEqual(report["rewrite_overlap_skipped_rules"], 1)
        self.assertEqual(report["rewrite_overlap_manual_review_candidates"][0]["reason"], "unsupported_positive_lookaround")

    def test_ten_way_alternation_and_digit_variants_generate_multiple_witnesses(self):
        pattern = r"^https?:\/\/(?:api|cdn|img|static|m|gw|heic|web|img2|v2)\.example\.com\/(?:v1|v2)\/\d+\/ads$"
        samples = build_overlap_samples(pattern)
        compiled = re.compile(re.sub(r"\\+/", "/", pattern))
        self.assertGreaterEqual(len(samples), 4)
        self.assertTrue(all(compiled.search(url) for url in samples))
        self.assertGreaterEqual(len({url.split("://", 1)[1].split("/", 1)[0] for url in samples}), 2)

    def test_fixed_width_identifier_quantifiers_up_to_64_are_sampled(self):
        pattern = r"^https?:\\/\\/id\\.example\\.com\\/\\w{32}\\/\\d{25}\\.jpg$"
        samples = build_overlap_samples(pattern)
        self.assertGreaterEqual(len(samples), 1)
        self.assertLessEqual(len(samples), 12)
        compiled = re.compile(re.sub(r"\\\\+/", "/", pattern))
        self.assertTrue(all(compiled.search(sample) for sample in samples))
        self.assertLessEqual(len(samples[0]), 320)
    def test_long_literal_pattern_is_sampled_instead_of_skipped(self):
        path = "a" * 280
        pattern = r"^https?:\/\/long\.example\.com\/" + path + r"\/banner"
        self.assertGreater(len(pattern), 240)
        self.assertLess(len(pattern), 512)
        self.assertEqual(len(build_overlap_samples(pattern)), 1)
        report = audit_rewrite_overlaps([(12, self._request_rule(pattern))])
        self.assertEqual(report["rewrite_overlap_sampled_rules"], 1)
        self.assertEqual(report["rewrite_overlap_skipped_rules"], 0)

    def test_unanchored_fliggy_endpoint_is_checked_against_other_rule_witnesses(self):
        generic = r"mtop\.fliggy\.crm\.pageresources"
        anchored = r"^https?:\/\/api\.example\.com\/mtop\.fliggy\.crm\.pageresources"
        rows = [(10, self._request_rule(generic)), (20, self._request_rule(anchored))]
        report = audit_rewrite_overlaps(rows)
        self.assertEqual(report["rewrite_overlap_global_substring_rules"], 1)
        self.assertEqual(report["rewrite_overlap_sampled_rules"], 2)
        self.assertTrue(any(item["lines"] == [10, 20] for item in report["rewrite_overlap_candidate_groups"]))

    def test_unsupported_lookaround_is_not_misreported_as_proven_empty(self):
        pattern = (
            r"^(?!https?:\\/\\/api\\.example\\.com\\/blocked)"
            r"(?=https?:\\/\\/api\\.example\\.com\\/ads)"
            r"(?:https?:\\/\\/api\\.example\\.com\\/ads)"
        )
        self.assertEqual(build_overlap_samples(pattern), [])
        report = audit_rewrite_overlaps([(30, self._request_rule(pattern))])
        self.assertEqual(report['rewrite_overlap_skipped_rules'], 1)
        self.assertEqual(
            report['rewrite_overlap_manual_review_candidates'][0]['reason'],
            'unsupported_positive_lookaround',
        )
        self.assertEqual(report['rewrite_overlap_proven_empty_rules'], [])
    def test_backreference_is_rejected_cleanly(self):
        pattern = r"^https?:\\/\\/api\\.example\\.com\\/(ad)\\1$"
        report = audit_rewrite_overlaps([(39, self._request_rule(pattern))])
        self.assertEqual(report["rewrite_overlap_skipped_rules"], 1)
        self.assertEqual(report["rewrite_overlap_manual_review_candidates"][0]["reason"], "backreference")
    def test_nested_quantifier_remains_excluded(self):
        nested = r"^https?:\/\/api\.example\.com\/(a+)+$"
        report = audit_rewrite_overlaps([(40, self._request_rule(nested))])
        self.assertEqual(report["rewrite_overlap_skipped_rules"], 1)
        self.assertEqual(report["rewrite_overlap_manual_review_candidates"][0]["reason"], "nested_quantifier")


if __name__ == "__main__":
    unittest.main()
