import tempfile
import unittest
from pathlib import Path

from runtime_contract_audit import audit_runtime_contract, _argument_references, _script_url, _url_hosts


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
