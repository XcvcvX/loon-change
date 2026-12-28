import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from integrate_hellobike import integrate, MANAGED_MARKER

URL = "https://raw.githubusercontent.com/XcvcvX/loon-change/main/scripts/hellobike/HelloBike.js"
COMMIT = "a3caac4523ef9afafb5c71205d79a23d73a75c4f"

PLUGIN = """#!name=test
#!sources=R-Store-base

[Rule]
DOMAIN,example.com,REJECT

[Rewrite]
^https?:\\/\\/api\\.hellobike\\.com\\/api\\?adx reject-dict

[Script]
http-response ^https?:\\/\\/example\\.com\\/ script-path=https://example.com/a.js,tag=A,requires-body=true

[MITM]
hostname = example.com
"""


class IntegrateHelloBikeTest(unittest.TestCase):
    def test_adds_api_only_single_direction_triggers(self):
        result = integrate(PLUGIN, URL, COMMIT)
        self.assertEqual(result.count(MANAGED_MARKER), 1)
        self.assertIn("哈啰净化-接口", result)
        self.assertIn("哈啰净化-密钥", result)
        self.assertIn("api.hellobike.com", result.split("[MITM]")[1])
        self.assertNotIn("taxiapi.hellobike.com", result)
        self.assertNotIn("marketingapi.hellobike.com", result)
        self.assertNotIn("entertainment.hellobike.com", result)
        self.assertNotIn("http-request", result)

    def test_idempotent(self):
        once = integrate(PLUGIN, URL, COMMIT)
        self.assertEqual(integrate(once, URL, COMMIT), once)

    def test_rejects_bad_url_and_commit(self):
        with self.assertRaises(ValueError):
            integrate(PLUGIN, "https://example.com/HelloBike.js", COMMIT)
        with self.assertRaises(ValueError):
            integrate(PLUGIN, URL, "abc")


if __name__ == "__main__":
    unittest.main()
