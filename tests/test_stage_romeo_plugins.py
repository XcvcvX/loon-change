import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stage_romeo_plugins import (
    EXPECTED_PLUGIN_FILES,
    LEGACY_SNAPSHOTS,
    MANIFEST,
    ROMEO_PLUGIN_MAP,
    RUNTIME_ASSETS,
    ZMJDE_APP_MAP,
    ZMJDE_GENERAL_MAP,
    ZMJDE_PLUGIN_MAP,
    HTTPDNS_XIMALAYA_SHADOW_RULE,
    stage,
    _remove_httpdns_ximalaya_shadow_rule,
)


ROOT = Path(__file__).resolve().parents[1]


class RomeoPluginMigrationTests(unittest.TestCase):
    def test_manifest_is_the_single_complete_mapping(self):
        # github.lpx slot removed (0 selected entries) after Romeo restructure.
        self.assertEqual(len(ROMEO_PLUGIN_MAP), 24)
        self.assertEqual(len(set(ROMEO_PLUGIN_MAP)), len(ROMEO_PLUGIN_MAP))
        self.assertEqual(len(set(ROMEO_PLUGIN_MAP.values())), len(ROMEO_PLUGIN_MAP))
        self.assertEqual(EXPECTED_PLUGIN_FILES, 31)
        self.assertEqual(len(ZMJDE_APP_MAP), 5)
        self.assertEqual(len(ZMJDE_GENERAL_MAP), 3)
        self.assertEqual(len(ZMJDE_PLUGIN_MAP), 8)
        for locator in list(ROMEO_PLUGIN_MAP.values()) + list(ZMJDE_PLUGIN_MAP.values()):
            kind = locator.partition(":")[0]
            self.assertIn(kind, ("zmjde", "jacob", "frozen"))

    def test_wechat_and_weidian_plugins_and_all_runtime_scripts_are_mapped(self):
        expected = {
            "Weixin_Official_Accounts_remove_ads.lpx":
                "zmjde:Plugin/Weixin_Official_Accounts_remove_ads.lpx",
            "WexinMiniPrograms_Remove_ads.lpx":
                "zmjde:Plugin/WexinMiniPrograms_Remove_ads.lpx",
            "Weidian_remove_ads.lpx":
                "frozen:sources/romeo_frozen/Weidian_remove_ads.lpx",
        }
        for filename, source_path in expected.items():
            self.assertEqual(ROMEO_PLUGIN_MAP[filename], source_path)
        assets = {(item["plugin"], item["source_path"]) for item in RUNTIME_ASSETS}
        self.assertEqual(sum(plugin == "WexinMiniPrograms_Remove_ads.lpx" for plugin, _ in assets), 12)
        # Weidian scripts have no live source; dropped, rewrites retained.
        self.assertEqual(sum(plugin == "Weidian_remove_ads.lpx" for plugin, _ in assets), 0)
        self.assertEqual(sum(plugin == "Weixin_Official_Accounts_remove_ads.lpx" for plugin, _ in assets), 0)

    def test_jinshi_data_ads_plugin_is_frozen_without_runtime_scripts(self):
        self.assertEqual(
            ROMEO_PLUGIN_MAP["JinShiDataAds.lpx"],
            "frozen:sources/romeo_frozen/JinShiDataAds.lpx",
        )
        self.assertFalse(any(item["plugin"] == "JinShiDataAds.lpx" for item in RUNTIME_ASSETS))

    def test_frozen_snapshots_exist_with_metadata(self):
        for mapping in (ROMEO_PLUGIN_MAP, ZMJDE_PLUGIN_MAP):
            for filename, locator in mapping.items():
                kind, _, rest = locator.partition(":")
                if kind != "frozen":
                    continue
                with self.subTest(filename=filename):
                    path = ROOT / rest
                    self.assertTrue(path.is_file(), str(path))
                    self.assertTrue(path.read_text(encoding="utf-8-sig").lstrip().startswith("#!"))

    def test_legacy_snapshots_are_present(self):
        self.assertEqual(len(LEGACY_SNAPSHOTS), 7)
        for name in LEGACY_SNAPSHOTS:
            with self.subTest(name=name):
                path = ROOT / "sources" / "romeo_legacy" / name
                self.assertTrue(path.is_file(), str(path))
                self.assertTrue(path.read_text(encoding="utf-8-sig").lstrip().startswith("#!"))

    def test_legacy_script_urls_no_longer_depend_on_aoomee_raw(self):
        for name in ("chelaile2.plugin", "qunar-legacy.plugin"):
            with self.subTest(name=name):
                content = (ROOT / "sources" / "romeo_legacy" / name).read_text(encoding="utf-8-sig")
                self.assertNotIn("raw.githubusercontent.com/aoomee/", content)
                self.assertIn("raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/romeo_legacy/", content)

    def test_pdd_uses_split_frozen_sources(self):
        self.assertEqual(
            ROMEO_PLUGIN_MAP["pdd-filter.lpx"],
            "frozen:sources/archived_upstream/aoomee/pdd-filter.lpx",
        )
        self.assertEqual(
            ROMEO_PLUGIN_MAP["pdd-rewrite.lpx"],
            "frozen:sources/romeo_frozen/pdd-rewrite.lpx",
        )

    def test_runtime_assets_point_at_live_repos(self):
        self.assertEqual(len(RUNTIME_ASSETS), 19)
        by_plugin = {}
        for item in RUNTIME_ASSETS:
            by_plugin.setdefault(item["plugin"], []).append(item)
        self.assertEqual(by_plugin["PinDuoDuo_remove_ads.lpx"][0]["source_path"],
                         "JS/PinDuoDuo/PinDuoDuo_remove_ads.js")
        self.assertEqual(by_plugin["PinDuoDuo_remove_ads.lpx"][0]["repo"], "zmjde")
        self.assertEqual(by_plugin["Taobao_remove_ads.lpx"][0]["source_path"],
                         "JS/Taobao/Taobao_remove_ads.js")
        self.assertEqual(by_plugin["smzdm_remove_ads.lpx"][0]["source_path"],
                         "JQ/smzdm/home_smzdm_remove_ads.jq")
        self.assertEqual(by_plugin["12306.lpx"][0]["source_path"],
                         "Modules/JavaScript/sooyaaabo/Railway12306/kokoryh_12306.js")
        self.assertEqual(by_plugin["12306.lpx"][0]["repo"], "romeo")
        self.assertTrue(MANIFEST["external_runtime_dependencies"])

    def test_httpdns_ximalaya_shadow_rule_is_removed_exactly_once(self):
        source = (
            "#!name=HTTPDNS\n[Rule]\nDOMAIN-KEYWORD, httpdns, REJECT\n"
            "[Rewrite]\n"
            + HTTPDNS_XIMALAYA_SHADOW_RULE
            + "\n[MitM]\nhostname=example.com\n"
        )
        result = _remove_httpdns_ximalaya_shadow_rule(source)
        self.assertNotIn("gslbali", result)
        self.assertIn("DOMAIN-KEYWORD, httpdns, REJECT", result)

    def test_httpdns_ximalaya_shadow_cleanup_fails_closed_on_source_drift(self):
        cases = (
            "#!name=HTTPDNS\n[Rewrite]\n",
            "#!name=HTTPDNS\n[Rewrite]\n" + HTTPDNS_XIMALAYA_SHADOW_RULE + "\n" + HTTPDNS_XIMALAYA_SHADOW_RULE + "\n",
        )
        for source in cases:
            with self.subTest(source=source), self.assertRaisesRegex(RuntimeError, "Expected exactly one"):
                _remove_httpdns_ximalaya_shadow_rule(source)

    def test_pins_romeo_urls_without_consuming_rule_delimiters(self):
        from stage_romeo_plugins import _pin_romeo_references
        commit = "c" * 40
        source = (
            'response if ${url} ~= /example/ then script("'
            'https://github.com/ifflagged/Romeo/raw/main/Modules/JavaScript/sooyaaabo/Railway12306/kokoryh_12306.js",'
            ' tag="12306")'
        )
        with patch("stage_romeo_plugins._read_git_file", return_value=b"// asset"):
            result = _pin_romeo_references(source, Path("."), commit)
        expected = (
            "https://raw.githubusercontent.com/ifflagged/Romeo/" + commit
            + "/Modules/JavaScript/sooyaaabo/Railway12306/kokoryh_12306.js"
        )
        self.assertIn(expected + '",', result)
        self.assertNotIn("Romeo/raw/main", result)

    def test_romeo_reference_pinning_fails_closed_when_asset_is_missing(self):
        from stage_romeo_plugins import _pin_romeo_references
        source = 'script("https://github.com/ifflagged/Romeo/raw/main/Modules/JavaScript/missing.js")'
        with patch("stage_romeo_plugins._read_git_file", side_effect=RuntimeError("missing asset")):
            with self.assertRaisesRegex(RuntimeError, "missing asset"):
                _pin_romeo_references(source, Path("."), "e" * 40)

    def test_jacob_block_extraction(self):
        from stage_romeo_plugins import _extract_jacob_block
        jacob = (
            "[Rule]\n# boc\nDOMAIN,example.com,REJECT\n# other\nDOMAIN,other.com,REJECT\n"
            "[Rewrite]\n# boc\n"
            r"request if ${url} ~= /^https:\/\/api\.example\.com\//i then reject(404)" + "\n"
        )
        result = _extract_jacob_block(jacob, "boc", "boc.plugin")
        self.assertIn("DOMAIN,example.com,REJECT", result)
        self.assertNotIn("other.com", result)
        self.assertIn("api.example.com", result)

    def test_stage_builds_both_compatibility_slots(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            romeo = root / "romeo"; (romeo / ".git").mkdir(parents=True)
            zmjde = root / "zmjde"; (zmjde / ".git").mkdir(parents=True)
            primary = root / "plugins"
            former_zmjde = root / "zmjde-out" / "Plugin"
            commit = "a" * 40
            zmjde_commit = "b" * 40

            def fake_read(_repo, _commit, source_path):
                if source_path == "Modules/Loon/Jacob.lpx":
                    blocks = []
                    for block in ("boc", "cmbchina", "Meituan", "qunar_ad", "umetrip-hide"):
                        blocks.append(f"# {block}\nDOMAIN,{block}.example.com,REJECT")
                    return ("[Rule]\n" + "\n".join(blocks) + "\n").encode()
                if source_path.endswith((".lpx", ".plugin")):
                    extra = HTTPDNS_XIMALAYA_SHADOW_RULE + "\n" if source_path.endswith("Block_HTTPDNS.lpx") else ""
                    return ("#!name=fixture\n[Rewrite]\n" + extra).encode()
                for dependency in MANIFEST["external_runtime_dependencies"]:
                    if source_path == dependency["referenced_by"]:
                        return ("// asset\n" + dependency["url"] + "\n").encode()
                return b"// asset\n"

            with patch("stage_romeo_plugins._read_git_file", side_effect=fake_read):
                result = stage(romeo, commit, primary, ROOT, former_zmjde,
                               zmjde_repo=zmjde, zmjde_commit=zmjde_commit)

            self.assertEqual(result["romeo_plugin_files"], 24)
            self.assertEqual(result["former_zmjde_plugin_files"], 8)
            self.assertEqual(len(result["staged_plugin_files"]), EXPECTED_PLUGIN_FILES)
            self.assertEqual(len(list(former_zmjde.glob("*.lpx"))), 8)
            meta = json.loads((former_zmjde / ".romeo-source.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["upstream_commit"], zmjde_commit)
            self.assertEqual(meta["romeo_commit"], commit)
            # No dead Romeo pins survive staging.
            for path in list(primary.glob("*")) + list(former_zmjde.glob("*.lpx")):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("6c4fa14df0e7d981a9aa7eedcb8ac5ae406e598e", text)
                self.assertNotIn("{romeo_commit}", text)
                self.assertNotIn("{zmjde_commit}", text)


if __name__ == "__main__":
    unittest.main()
