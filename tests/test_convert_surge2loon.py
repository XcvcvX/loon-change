#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import convert_surge2loon as cv

class SurgeToLoonTests(unittest.TestCase):
    def test_body_script_maps_to_response_v2_and_keeps_body_flag(self):
        src = "[Script]\nclean = http-response, ^https://api\\.example\\.com/v1, script-path=https://example.com/a.js, timeout=8, requires-body=true\n[MITM]\nhostname = api.example.com\n"
        out, report = cv.convert(src)
        self.assertIn("response if " + "$" + "{url}", out)
        self.assertIn("requires_body=true", out)
        self.assertIn('tag="clean"', out)
        self.assertEqual(report["warning_count"], 0)
    def test_request_script_does_not_wait_for_body(self):
        out, report = cv.convert("[Script]\nh = http-request, ^https://api.example.com/, script-path=https://example.com/h.js\n")
        self.assertIn("request if " + "$" + "{url}", out)
        self.assertNotIn("requires_body=true", out)
        self.assertFalse(report["warnings"])
    def test_unsupported_parameters_are_reported(self):
        _, report = cv.convert("[Script]\nx = http-response, ^https://x/, script-path=https://x/a.js, max-size=1024\n")
        self.assertIn("max-size", report["warnings"][0]["message"])
    def test_cron_script_is_not_silently_dropped(self):
        out, report = cv.convert("[Script]\nx = cron, * * * * *, script-path=https://x/a.js\n")
        self.assertIn("UNCONVERTED Surge Script line", out)
        self.assertEqual(report["warnings"][0]["kind"], "unsupported_script")
    def test_tinygif_and_duplicate_mitm(self):
        out, report = cv.convert("[URL Rewrite]\n^https://img.example.com/a reject-tinygif\n[MITM]\nhostname = img.example.com, api.example.com\nhostname = api.example.com\n")
        self.assertIn("reject-img", out)
        self.assertIn("hostname = img.example.com, api.example.com", out)
        self.assertEqual(report["counts"]["mitm_duplicates_removed"], 1)
    def test_unknown_sections_are_reported(self):
        _, report = cv.convert("[General]\nbypass-system = true\n")
        self.assertFalse(report["safe_to_import"])
        self.assertEqual(report["warning_count"], 1)
    def test_csv_parser_keeps_quoted_commas(self):
        self.assertEqual(cv.split_fields('http-response, ^https://x/, script-path=https://x/a.js, argument="a,b"')[-1], 'argument="a,b"')
    def test_strict_cli_fails_when_unmapped(self):
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d)/"in.sgmodule", Path(d)/"out.plugin"
            src.write_text("[Script]\nx = cron, * * * * *, script-path=https://x/a.js\n", encoding="utf-8")
            self.assertEqual(cv.main(["-i", str(src), "-o", str(dst), "--strict"]), 1)
            self.assertTrue(dst.exists())


    def test_unverified_rule_and_rewrite_passthrough_never_claim_safe(self):
        source = "[Rule]\nDOMAIN-SUFFIX,example.com,DIRECT\n[URL Rewrite]\n^https://example.com/ad reject\n"
        out, report = cv.convert(source)
        self.assertIn("DOMAIN-SUFFIX,example.com,DIRECT", out)
        self.assertEqual(report["warning_count"], 2)
        self.assertEqual({w["kind"] for w in report["warnings"]}, {"unverified_passthrough"})
        self.assertFalse(report["safe_to_import"])

    def test_mitm_comments_are_preserved_without_false_warnings(self):
        out, report = cv.convert("[MITM]\n# keep this note\nhostname = api.example.com\n")
        self.assertIn("# keep this note", out)
        self.assertEqual(report["warning_count"], 0)
        self.assertTrue(report["safe_to_import"])

    def test_invalid_script_options_are_reported_not_emitted(self):
        out, report = cv.convert("[Script]\nx = http-response, ^https://x/, script-path=https://x/a.js, timeout=8 then reject, enable=maybe, requires-body=yes\n")
        self.assertNotIn("timeout=8 then reject", out)
        self.assertNotIn("enable=maybe", out)
        messages = " ".join(w["message"] for w in report["warnings"])
        self.assertIn("timeout", messages)
        self.assertIn("enable", messages)
        self.assertIn("requires-body", messages)

    def test_unclosed_quote_fails_closed(self):
        out, report = cv.convert('[Script]\\nx = http-response, ^https://x/, script-path="https://x/a.js\\n')
        self.assertIn("UNCONVERTED Surge Script line", out)
        self.assertFalse(report["safe_to_import"])
        self.assertTrue(any("引号未闭合" in w["message"] for w in report["warnings"]))

    def test_unrecognized_preamble_is_reported(self):
        out, report = cv.convert("not-a-metadata-directive\\n[MITM]\\nhostname = api.example.com\\n")
        self.assertFalse(report["safe_to_import"])
        self.assertTrue(any(w["kind"] == "unparsed_preamble" for w in report["warnings"]))
    def test_duplicate_script_path_fails_closed(self):
        source = "[Script]\nx = http-response, ^https://x/, script-path=https://one.example/a.js, script-path-url=https://two.example/b.js\n"
        out, report = cv.convert(source)
        self.assertIn("UNCONVERTED Surge Script line", out)
        self.assertFalse(report["safe_to_import"])
        self.assertTrue(any(w["kind"] == "unsupported_script" and "重复 Script 参数" in w["message"] for w in report["warnings"]))

    def test_duplicate_boolean_alias_fails_closed(self):
        line = "x = http-response, ^https://x/, script-path=https://x/a.js, requires-body=1, requires_body=0"
        out, warning = cv.convert_script(line)
        self.assertIsNone(out)
        self.assertIn("重复 Script 参数", warning)

    def test_surge_numeric_boolean_script_options(self):
        line = "core = http-response, ^https://api.example.com/, script-path=https://example.com/core.js, requires-body=1, binary-body-mode=0, timeout=8"
        out, warning = cv.convert_script(line)
        self.assertIn("requires_body=true", out)
        self.assertNotIn("binary_body_mode", out)
        self.assertIsNone(warning)

    def test_mitm_append_directive_is_not_emitted_as_hostname(self):
        out, report = cv.convert("[MITM]\nhostname = %APPEND% api.example.com, img.example.com\n")
        self.assertIn("hostname = api.example.com, img.example.com", out)
        self.assertNotIn("%APPEND%", out)
        self.assertTrue(report["safe_to_import"])

    def test_taobao_flash_v20_source_patterns_fail_closed(self):
        source = """[Rule]
AND,((DOMAIN-SUFFIX,ele.me,extended-matching),(PROTOCOL,QUIC)),REJECT-NO-DROP
[Header Rewrite]
^https://api.example.com/ header-del if-none-match
[URL Rewrite]
^https://img.example.com/ad - reject
[Map Local]
^https://api.example.com/config data-type=text data="{}" status-code=200
[Script]
core = http-response, ^https://api.example.com/, requires-body=1, max-size=2097152, timeout=8, engine=jsc, script-path=https://example.com/core.js, script-update-interval=86400
[MITM]
hostname = %APPEND% api.example.com
"""
        out, report = cv.convert(source)
        self.assertIn("response if " + "${url}", out)
        self.assertIn("requires_body=true", out)
        self.assertNotIn("UNCONVERTED Surge Script line", out)
        self.assertTrue(any(w["kind"] == "script_option" and "max-size" in w["message"] for w in report["warnings"]))
        self.assertIn("hostname = api.example.com", out)
        self.assertNotIn("%APPEND%", out)
        self.assertFalse(report["safe_to_import"])
        self.assertTrue(any(w["kind"] == "unverified_passthrough" for w in report["warnings"]))
        self.assertTrue(any(w["kind"] == "unsupported_section" and w["section"] == "map local" for w in report["warnings"]))
        self.assertTrue(any(w["kind"] == "script_option" and "max-size" in w["message"] for w in report["warnings"]))

if __name__ == "__main__": unittest.main()
