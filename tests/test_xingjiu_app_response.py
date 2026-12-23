import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "scripts" / "xingjiu" / "app-response.js").read_text(encoding="utf-8")


class XingjiuAppResponseTests(unittest.TestCase):
    def test_dispatch_is_limited_to_known_app_hosts_and_paths(self):
        for marker in (
            "app\\.meruki\\.cn",
            "mtop\\.damai",
            "api-sams\\.walmartmobile\\.cn",
            "api-hyper\\.walmartmobile\\.cn",
            "huazhu\\.com",
            "kfc\\.com\\.cn",
            "maoyan\\.com",
            "acs-m\\.freshippo\\.com",
            "lkcoffee\\.com",
        ):
            self.assertIn(marker, SCRIPT)
        self.assertNotIn("xingjiu29/", SCRIPT)
        self.assertNotIn("eval(", SCRIPT)

    def test_local_transform_inventory_covers_each_new_app(self):
        expected = {
            "Meruki": ("GetHomeInfoV2", "GetHomeGoods", "GetOpenAd"),
            "Damai": ("aristotle", "pioneer_home_hotitem_v2", "preloadAdvList"),
            "Sam": ("batchGetDiscoverModuleData", "imageAdsModule", "searchTextConf"),
            "Walmart": ("new-member-goods", "shadedWords", "discoveryWordList"),
            "Huazhu": ("tabbarconfig_45", "dynamic_function_btn", "recommendedHotels"),
            "KFC": ("newFeeds", "searchMenuWords", "showMenuTips"),
            "Maoyan": ("hotTopicList", "recommendMovies", "searchResultVideo"),
            "Hema": ("querysinglepage", "querynoshopbanner", "mine_hide_member_card", "mine_hide_saving_card"),
            "Luckin": ("homePromoCards", "menuAdditional", "calendarList", "adposNew"),
        }
        for app, markers in expected.items():
            for marker in markers:
                with self.subTest(app=app, marker=marker):
                    self.assertIn(marker, SCRIPT)

    def test_json_response_is_only_serialized_when_changed(self):
        self.assertIn('$done(changed ? { body: JSON.stringify(root) } : {});', SCRIPT)
        self.assertRegex(SCRIPT, r"try\s*\{\s*root\s*=\s*JSON\.parse\(bodyText\)")
        self.assertIn("decodeLuckinEncryptedBody", SCRIPT)
        self.assertIn('mode: "ecb"', SCRIPT)
        self.assertNotRegex(SCRIPT, r"\$response\.body\s*=\s*")
