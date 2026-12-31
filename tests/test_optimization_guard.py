#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest
from pathlib import Path

from optimization_guard import validate
from optimize_cross_app_triggers import consolidate_amap_youtube_ownership


class OptimizationGuardTests(unittest.TestCase):
    def test_accepts_all_declared_invariants(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "runtime.js").write_text("// marker\\nfunction compactInPlace() {}\\n", encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema_version": 1,
                "artifacts": [{
                    "path": "runtime.js",
                    "required": ["// marker", "function compactInPlace("],
                    "forbidden": ["Array.filter("],
                }],
            }), encoding="utf-8")
            self.assertEqual(validate(root, manifest), ["runtime.js"])

    def test_test_manifest_alias_remains_a_relative_symlink_to_root_manifest(self):
        alias = Path(__file__).with_name("optimization_invariants.json")
        root_manifest = alias.parent.parent / "optimization_invariants.json"
        self.assertTrue(alias.is_symlink(), "tests/optimization_invariants.json must remain a symlink")
        self.assertEqual(os.readlink(alias), "../optimization_invariants.json")
        self.assertEqual(alias.resolve(), root_manifest.resolve())
        self.assertEqual(json.loads(alias.read_text(encoding="utf-8")),
                         json.loads(root_manifest.read_text(encoding="utf-8")))

    def test_manifest_covers_recent_high_cost_response_hot_paths(self):
        manifest_path = Path(__file__).with_name("optimization_invariants.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        artifacts = {item["path"]: item for item in manifest["artifacts"]}
        expected = {
            "scripts/jingdong/jd.js": [
                "function compactJdInPlace(items, mode, welcomeExtraEnabled)",
                "function compactJdServiceList(items)",
                "// loon-change: Jingdong array helper owns length checks v1",
                "const length = floors.length;",
                "if (length === 0) return floors;",
                'compactJdInPlace(obj.floorList, "welcome", welcomeExtraEnabled);',
                'compactJdInPlace(obj.floors, "order");',
                "$done(modified ? { body: JSON.stringify(obj) } : {});",
            ],
            "scripts/taobao/taobao.js": [
                "function clearArray(target, key)",
                "const poplayerEnabled = obj?.enable;",
                "if (poplayerEnabled) {",
                "obj.enable = false;",
                "// loon-change: Taobao splash array length single-read cache v1",
                "const sectionCount = Array.isArray(sections) ? sections.length : 0;",
                "const itemCount = Array.isArray(splashItems) ? splashItems.length : 0;",
                "if (itemCount === 0) continue;",
                "$done(modified ? {body: JSON.stringify(obj)} : {});",
            ],
            "scripts/xianyu/goofish.js": [
                "// loon-change: Goofish per-response allocation hot-path optimization v1",
                "// loon-change: Goofish cached route dispatch v1",
                "const route =",
                "let hasKeys = false",
                "for (const key in node)",
            ],
            "scripts/smzdm/smzdm.js": [
                "// loon-change: SMZDM single-pass cached route dispatch v1",
                "const isHomepageApi = url.includes(\"/home\") && url.includes(\"homepage-api\");",
                "const route =",
                "if (route === \"\" && !isHomepageApi)",
                "if (route === \"vip\")",
                "} else if (route === \"utilUpdate\") {",
                "} else if (route === \"homepageApi\") {",
            ],
        }
        for path, tokens in expected.items():
            self.assertIn(path, artifacts)
            for token in tokens:
                self.assertIn(token, artifacts[path]["required"])
        self.assertEqual(validate(Path(__file__).resolve().parent, manifest_path),
                         list(artifacts))

    def test_fails_closed_when_upstream_overwrites_optimization(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "runtime.js").write_text("function upstreamOnly() {}\\n", encoding="utf-8")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema_version": 1,
                "artifacts": [{
                    "path": "runtime.js",
                    "required": ["// local optimization marker"],
                    "forbidden": [],
                }],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "required optimization invariant missing"):
                validate(root, manifest)

    def test_fails_closed_when_artifact_is_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "schema_version": 1,
                "artifacts": [{"path": "missing.js", "required": ["marker"]}],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "generated artifact is missing"):
                validate(root, manifest)

    def test_rejects_duplicate_manifest_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "runtime.js").write_text("marker", encoding="utf-8")
            manifest = root / "manifest.json"
            row = {"path": "runtime.js", "required": ["marker"]}
            manifest.write_text(json.dumps({
                "schema_version": 1, "artifacts": [row, row],
            }), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate artifact path"):
                validate(root, manifest)


    def test_final_plugin_manifest_protects_native_pdd_jq_migration(self):
        manifest_path = Path(__file__).with_name("optimization_output_invariants.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        artifacts = {item["path"]: item for item in manifest["artifacts"]}
        self.assertIn("allAdRewrite.plugin", artifacts)
        required = artifacts["allAdRewrite.plugin"]["required"]
        forbidden = artifacts["allAdRewrite.plugin"]["forbidden"]
        for token in (
            "api.pinduoduo.com",
            "response.json.jq(",
            "result.dy_module.irregular_banner_dy",
            "result.bottom_tabs?",
            "result.buffer_bottom_tabs?",
            "result.all_top_opts?",
            r"bizad_brandCpt_\d+\.jpg",
            "img.meituan.net",
            "wmapi.meituan.com",
            "openscreen|startpicture|loadInfo",
            "reject_dict(200)",
            "DOMAIN,impdsp.meituan.com,REJECT",
        ):
            self.assertIn(token, required)
        for removed_meituan_marker in (
            "linglong",
            "blk_conf_73",
            "waimai-alita",
            "s3plus.meituan.net",
            "flowplus.meituan.net",
            "adunion|display|midas",
            "ocean-blk-index",
            "brandcpt-vedio",
        ):
            self.assertNotIn(removed_meituan_marker, required)
            self.assertIn(removed_meituan_marker, forbidden)
        self.assertIn("pdd-homepage.js", forbidden)
        self.assertIn("ishowshu_pdd.js", forbidden)
        # The checked-in fixture is the unoptimized three-source input. Apply the
        # same deterministic transform as the production build before checking
        # final-output invariants.
        fixture = Path(__file__).with_name("allAdRewrite.plugin").read_text(encoding="utf-8")
        fixture = consolidate_amap_youtube_ownership(fixture)
        from apply_local_overrides import (
            narrow_meituan_mitm_hosts, remove_meituan_legacy_httpdns_ip_rules,
        )
        from meituan_splash_filter import keep_only_meituan_splash_rules
        fixture = keep_only_meituan_splash_rules(fixture)
        fixture_lines = fixture.splitlines()
        fixture_lines, _ = remove_meituan_legacy_httpdns_ip_rules(fixture_lines)
        fixture_lines, _ = narrow_meituan_mitm_hosts(fixture_lines)
        fixture = "\n".join(fixture_lines)
        # Production apply_local_overrides runs the Meituan integration last,
        # replacing the legacy wmapi reject_dict rewrite with the script
        # trigger the invariants now require; mirror that step here.
        from integrate_meituan import integrate as integrate_meituan
        repo_root = Path(__file__).parent.parent
        mt_meta = json.loads(
            (repo_root / "sources" / "meituan-waimai" / "upstream.json")
            .read_text(encoding="utf-8"))
        fixture = integrate_meituan(
            fixture,
            (repo_root / "sources" / "meituan-waimai" / "MeituanWaimai.plugin")
            .read_text(encoding="utf-8"),
            "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/meituan/MeituanWaimai.js",
            mt_meta["upstream_commit"],
        )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "allAdRewrite.plugin").write_text(fixture, encoding="utf-8")
            self.assertEqual(validate(root, manifest_path), ["allAdRewrite.plugin"])

if __name__ == "__main__":
    unittest.main()
