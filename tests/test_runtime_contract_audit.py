import json
import tempfile
import unittest
from pathlib import Path

from runtime_contract_audit import (
    REQUIRED_CROSS_APP_ASSETS,
    CROSS_APP_SOURCE_ONLY_ASSETS,
    REQUIRED_CROSS_APP_TEST_MODULES,
    audit_cross_app_test_contract,
    audit_runtime_contract,
    _argument_references,
    _body_read_repeats,
    _broad_script_matcher_candidates,
    _script_url,
    _url_hosts,
)


class RuntimeContractAuditTests(unittest.TestCase):
    def _fixture(self, root: Path) -> Path:
        (root / "scripts").mkdir()
        (root / "scripts" / "sample.js").write_text(
            "const text = $response.body;\n"
            "const again = $response.body;\n"
            "const obj = JSON.parse(text);\n"
            "const obj2 = JSON.parse(text);\n",
            encoding="utf-8",
        )
        plugin = root / "sample.plugin"
        plugin.write_text(
            "[Argument]\n"
            "enabled = switch,true,false\n"
            "region = input,CN\n"
            "[Rule]\n"
            "[Rewrite]\n"
            r"^https:\/\/api\.example\.com\/v1 - reject-img" + "\n"
            "[Script]\n"
            "http-response ^https:\\/\\/api\\.example\\.com\\/v1 script-path=https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/sample.js,requires-body=true,argument={enabled,region}\n"
            "[MITM]\n"
            "hostname = api.example.com\n",
            encoding="utf-8",
        )
        return plugin

    def test_body_read_candidates_are_scoped_to_the_same_file_and_js_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            (scripts / "a.js").write_text(
                "const a = $response.body;\\n",
                encoding="utf-8",
            )
            (scripts / "b.js").write_text(
                "const b = $response.body;\\n",
                encoding="utf-8",
            )
            source_files, candidates = _body_read_repeats(root)
            self.assertEqual(source_files, 2)
            self.assertEqual(candidates, [])

            (scripts / "a.js").write_text(
                "const a = $response.body;\\n"
                "const b = $response.body;\\n",
                encoding="utf-8",
            )
            source_files, candidates = _body_read_repeats(root)
            self.assertEqual(source_files, 2)
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0]["path"], "scripts/a.js")
            self.assertEqual(candidates[0]["count"], 2)

    def test_active_cross_app_inventory_uses_combined_runtime_owners(self):
        self.assertEqual(len(REQUIRED_CROSS_APP_ASSETS), 32)
        self.assertIn("scripts/cntv/cntv.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/xiaohongshu/xiaohongshu-rstore.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/fliggy/Fliggy.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/baidumap/BaiduMap.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/meituan/MeituanWaimai.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/taobao/TaobaoXingjiu.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/1688/1688.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/cainiao/Cainiao.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertIn("scripts/hellobike/HelloBike.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertNotIn("scripts/cnftp/cnftp.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertNotIn("scripts/xiaohongshu/xiaohongshu.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertNotIn("scripts/xiaohongshu/xiaohongshu-v4.js", REQUIRED_CROSS_APP_ASSETS)
        self.assertEqual(len(CROSS_APP_SOURCE_ONLY_ASSETS), 3)
        self.assertEqual(len(REQUIRED_CROSS_APP_TEST_MODULES), 8)

    def test_source_only_assets_and_cross_app_tests_stay_in_both_ci_suites(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for relative in CROSS_APP_SOURCE_ONLY_ASSETS:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("// retained optimizer source\\n", encoding="utf-8")
            tests_dir = root / "tests"
            tests_dir.mkdir(exist_ok=True)
            manifest = {
                "suites": {
                    "pr-unit": {"modules": list(REQUIRED_CROSS_APP_TEST_MODULES)},
                    "sync-unit": {"modules": list(REQUIRED_CROSS_APP_TEST_MODULES)},
                }
            }
            manifest_path = tests_dir / "ci_test_suites.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            result = audit_cross_app_test_contract(root)
            self.assertEqual(result["missing_source_only_assets"], [])
            self.assertEqual(result["missing_regression_test_modules"], [])
            manifest["suites"]["sync-unit"]["modules"].remove(
                "tests.test_xiaohongshu_v4_performance"
            )
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            result = audit_cross_app_test_contract(root)
            self.assertIn(
                {"suite": "sync-unit", "module": "tests.test_xiaohongshu_v4_performance"},
                result["missing_regression_test_modules"],
            )

    def test_host_only_and_root_wide_script_matchers_are_candidates(self):
        candidates = _broad_script_matcher_candidates([
            (1, "http-response ^https://api.example.com script-path=x.js"),
            (2, "http-response ^https://api.example.com/.* script-path=x.js"),
            (3, "http-response ^https://api.example.com/v1/feed/.* script-path=x.js"),
        ])
        self.assertEqual([item["line"] for item in candidates], [1, 2])

    def test_valid_script_path_argument_and_mitm_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = self._fixture(root)
            report = audit_runtime_contract(plugin, root, required_cross_app_assets=())
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["summary"]["unique_local_script_assets"], 1)
            self.assertEqual(report["summary"]["undefined_argument_references"], 0)
            self.assertEqual(report["summary"]["script_https_hosts_without_mitm"], 0)
            self.assertEqual(report["summary"]["rewrite_https_hosts_without_mitm"], 0)
            self.assertEqual(report["summary"]["repeated_body_read_candidates"], 1)
            self.assertGreaterEqual(report["summary"]["repeated_json_parse_candidates"], 1)

    def test_missing_local_script_asset_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = self._fixture(root)
            content = plugin.read_text(encoding="utf-8")
            plugin.write_text(content.replace("scripts/sample.js", "scripts/missing.js"), encoding="utf-8")
            report = audit_runtime_contract(plugin, root)
            self.assertTrue(any("本地脚本不存在" in error for error in report["errors"]))

    def test_argument_object_and_legacy_placeholders_are_both_extracted(self):
        value = "script-path=x.js,argument={first,second},enable=" + "$" + "{third}"
        self.assertEqual(_argument_references(value), {"first", "second", "third"})
        self.assertEqual(
            _argument_references("script-path=x.js,argument=[{first},{second}]"),
            {"first", "second"},
        )

    def test_undefined_argument_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = self._fixture(root)
            content = plugin.read_text(encoding="utf-8")
            plugin.write_text(content.replace("argument={enabled,region}", "argument={missing}"), encoding="utf-8")
            report = audit_runtime_contract(plugin, root)
            self.assertTrue(any("未定义的 Argument：missing" in error for error in report["errors"]))

    def test_exact_duplicate_script_trigger_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = self._fixture(root)
            content = plugin.read_text(encoding="utf-8")
            original = next(line for line in content.splitlines() if line.startswith("http-response"))
            plugin.write_text(content.replace(original, original + "\n" + original), encoding="utf-8")
            report = audit_runtime_contract(plugin, root)
            self.assertEqual(report["summary"]["duplicate_script_trigger_groups"], 1)
            self.assertTrue(any("重复 Script 触发器" in error for error in report["errors"]))

    def test_host_expansion_handles_optional_and_alternative_domains(self):
        hosts, _ = _url_hosts(r"^https:\/\/(?:api|mapi)\.(?:example|sample)\.com\/v1")
        self.assertEqual(
            hosts,
            ["api.example.com", "api.sample.com", "mapi.example.com", "mapi.sample.com"],
        )

    def test_intentional_mitm_skip_is_not_reported_as_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = self._fixture(root)
            content = plugin.read_text(encoding="utf-8")
            content = content.replace(r"api\.example\.com", r"m\.ctrip\.com").replace("api.example.com", "m.ctrip.com")
            plugin.write_text(content, encoding="utf-8")
            report = audit_runtime_contract(plugin, root)
            self.assertEqual(report["summary"]["script_https_hosts_without_mitm"], 0)
            self.assertEqual(report["summary"]["rewrite_https_hosts_without_mitm"], 0)

    def test_script_call_extracts_the_url_not_the_quote_character(self):
        line = "response if " + "$" + "{url} ~= /^https:\\/\\/ads.example/ then script(\"https://cdn.example/a.js\")"
        self.assertEqual(_script_url(line), "https://cdn.example/a.js")

    def test_audit_does_not_modify_plugin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = self._fixture(root)
            before = plugin.read_bytes()
            audit_runtime_contract(plugin, root)
            self.assertEqual(plugin.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
