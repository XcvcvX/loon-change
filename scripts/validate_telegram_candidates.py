#!/usr/bin/env python3
"""Static safety/consistency checks for research-only Telegram Loon candidates."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
FUSION = ROOT / "research" / "telegram-fusion"
EXPECTED = [
    FUSION / "TelegramFusion.plugin",
    FUSION / "Meruki.js",
    FUSION / "3HK.js",
    FUSION / "NeteaseMusic.plugin",
    FUSION / "Damai.plugin",
    FUSION / "Damai.js",
    FUSION / "SamsClub.plugin",
    FUSION / "SamsClub.js",
    FUSION / "README.md",
]
for path in EXPECTED:
    if not path.is_file():
        raise SystemExit(f"missing candidate file: {path.relative_to(ROOT)}")

meruki = (FUSION / "Meruki.js").read_text(encoding="utf-8")
my3 = (FUSION / "3HK.js").read_text(encoding="utf-8")
fusion = (FUSION / "TelegramFusion.plugin").read_text(encoding="utf-8")
netease = (FUSION / "NeteaseMusic.plugin").read_text(encoding="utf-8")
readme = (FUSION / "README.md").read_text(encoding="utf-8")
damai = (FUSION / "Damai.plugin").read_text(encoding="utf-8")
damai_js = (FUSION / "Damai.js").read_text(encoding="utf-8")
sams = (FUSION / "SamsClub.plugin").read_text(encoding="utf-8")
sams_js = (FUSION / "SamsClub.js").read_text(encoding="utf-8")

# Candidate JS must remain local, syntax-checkable, and changed-only serialized.
for name, source in (("Meruki.js", meruki), ("3HK.js", my3)):
    if "$done(" not in source:
        raise SystemExit(f"{name}: missing Loon completion")
    if "JSON.stringify(" not in source or "changed ?" not in source:
        raise SystemExit(f"{name}: expected changed-only serialization fast path")

# Plugin script URLs must resolve to files committed beside the plugin.
for relative in ("Meruki.js", "3HK.js"):
    if relative not in fusion:
        raise SystemExit(f"TelegramFusion.plugin does not reference {relative}")
if "[Script]" not in fusion or "[MitM]" not in fusion:
    raise SystemExit("TelegramFusion.plugin missing required sections")
if "3.5.3(1014)" not in fusion:
    raise SystemExit("TelegramFusion.plugin lost upstream minimum Loon version")

# Netease remains a native, no-script candidate with a deliberately narrow MITM set.
for section in ("[Rule]", "[Rewrite]", "[MitM]"):
    if section not in netease:
        raise SystemExit(f"NeteaseMusic.plugin missing {section}")
if re.search(r"(?i)script-path|script-content|jq-path", netease):
    raise SystemExit("NeteaseMusic.plugin unexpectedly gained a script dependency")
if "data-type=text data=\"\"" not in netease:
    raise SystemExit("Netease mock-response rules must declare explicit empty bodies")
if "reject-dict" not in netease:
    raise SystemExit("Netease promotion response rules missing")
if "DOMAIN-SUFFIX,music.163.com),(PROTOCOL,QUIC)" in netease:
    raise SystemExit("Netease QUIC rule is too broad; restrict it to MITM API hosts")

# Compile every Loon Rewrite regex and test representative endpoint coverage.
patterns = []
for line in netease.splitlines():
    if line.startswith("^https"):
        pattern = line.split(" ", 1)[0]
        try:
            patterns.append(re.compile(pattern))
        except re.error as exc:
            raise SystemExit(f"invalid Netease Rewrite regex {pattern!r}: {exc}")
if len(patterns) != 12:
    raise SystemExit(f"expected 12 Netease Rewrite regexes, found {len(patterns)}")

samples = {
    "https://interface.music.163.com/eapi/ad/",
    "https://interface3.music.163.com/eapi/delivery/deliver",
    "https://interface9.music.163.com/weapi/search/default",
    "https://interface10.music.163.com/eapi/my/podcast/tab/recommend",
    "https://interface.music.163.com/eapi/comment/feed/inserted",
}
unmatched = sorted(url for url in samples if not any(pattern.search(url) for pattern in patterns))
if unmatched:
    raise SystemExit("representative Netease endpoints not covered: " + ", ".join(unmatched))


# Damai is narrowed to the endpoints its script actually handles.
if "[Script]" not in damai or "[Mitm]" not in damai:
    raise SystemExit("Damai.plugin missing Script or Mitm section")
if "3.5.3(1014)" not in damai:
    raise SystemExit("Damai.plugin lost upstream minimum Loon version")
if "*.gds.alibabadns.com" in damai:
    raise SystemExit("Damai MITM contains an unused wildcard host")
script_lines = [line for line in damai.splitlines() if line.startswith("http-response ")]
if len(script_lines) != 1:
    raise SystemExit(f"Damai should have one consolidated response script trigger, found {len(script_lines)}")
if "requires-body=true" not in script_lines[0] or "Damai.js" not in script_lines[0]:
    raise SystemExit("Damai response trigger lost its local script dependency")
if "Stable in-place compaction" not in damai_js or "list[write++]" not in damai_js:
    raise SystemExit("Damai node pruning is missing the in-place compaction optimization")
if "const CFG = url.indexOf(" not in damai_js:
    raise SystemExit("Damai argument parsing is no longer endpoint-lazy")
route_patterns = []
for line in damai.splitlines():
    if line.startswith("^https"):
        pattern = line.split(" ", 1)[0]
    elif line.startswith("http-response "):
        pattern = line.split(" ", 2)[1]
    else:
        continue
    try:
        route_patterns.append(re.compile(pattern))
    except re.error as exc:
        raise SystemExit(f"invalid Damai route regex {pattern!r}: {exc}")
if len(route_patterns) != 3:
    raise SystemExit(f"expected 3 scoped Damai header/script regexes, found {len(route_patterns)}")
damai_samples = {
    "https://acs.m.taobao.com/gw/mtop.damai.wireless.home.welcome/1.0/",
    "https://guide-acs.m.taobao.com/gw/mtop.damai.mec.aristotle.get/1.0/",
    "https://acs.m.taobao.com/gw/mtop.alibaba.emas.publish.update.get/1.0/",
    "https://acs.m.taobao.com/gw/mtop.film.detail.get/1.0/",
}
for url in damai_samples:
    if not any(pattern.search(url) for pattern in route_patterns):
        raise SystemExit("Damai route regex missed representative endpoint: " + url)
if any(pattern.search("https://acs.m.taobao.com/gw/mtop.damai.wireless.home.feed/1.0/") for pattern in route_patterns):
    raise SystemExit("Damai route regex is too broad and matches an unrelated API")


# Sams Club response-body execution is narrowed to the script's actual endpoint allowlist.
if "[Script]" not in sams or "[Mitm]" not in sams:
    raise SystemExit("SamsClub.plugin missing Script or Mitm section")
if "3.5.4(1028)" not in sams:
    raise SystemExit("SamsClub.plugin lost upstream minimum Loon version")
sams_script_lines = [line for line in sams.splitlines() if line.startswith("http-response ")]
if len(sams_script_lines) != 1:
    raise SystemExit(f"SamsClub should have one narrow script trigger, found {len(sams_script_lines)}")
if "requires-body=true" not in sams_script_lines[0] or "SamsClub.js" not in sams_script_lines[0]:
    raise SystemExit("SamsClub response trigger lost its local script dependency")
if re.search(r"/api/v\\d+/sams/ script-path", sams):
    raise SystemExit("SamsClub response script trigger is still broad")
if "function compactModules" not in sams_js or "if (!hasRemoval) return false;" not in sams_js or "list.length = write;" not in sams_js:
    raise SystemExit("SamsClub module arrays are missing semantics-preserving in-place compaction")
sams_patterns = []
for line in sams.splitlines():
    if line.startswith("^https"):
        pattern = line.split(" ", 1)[0]
    elif line.startswith("http-response "):
        pattern = line.split(" ", 2)[1]
    else:
        continue
    try:
        sams_patterns.append(re.compile(pattern))
    except re.error as exc:
        raise SystemExit(f"invalid SamsClub route regex {pattern!r}: {exc}")
if len(sams_patterns) != 4:
    raise SystemExit(f"expected 4 SamsClub rewrite/script regexes, found {len(sams_patterns)}")
sams_samples = {
    "https://api-sams.walmartmobile.cn/api/v1/sams/searchTextConf/queryList",
    "https://api-sams.walmartmobile.cn/api/v1/sams/batchGetDiscoverModuleData",
    "https://api-sams.walmartmobile.cn/api/v1/sams/getPageModuleData",
    "https://api-sams.walmartmobile.cn/api/v1/sams/sams-user/membership/one_card_popup",
    "https://api-sams.walmartmobile.cn/api/v1/sams/goods-sr-portal/cartRecommend",
}
for url in sams_samples:
    if not any(pattern.search(url) for pattern in sams_patterns):
        raise SystemExit("SamsClub route regex missed representative endpoint: " + url)
if any(pattern.search("https://api-sams.walmartmobile.cn/api/v1/sams/homeFeed/get") for pattern in sams_patterns):
    raise SystemExit("SamsClub route regex is too broad and matches unrelated endpoint")

# This research PR must not be silently folded into the production aggregate.
aggregate = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
if "TelegramFusion" in aggregate or "NeteaseMusic.plugin" in aggregate or "Damai.plugin" in aggregate or "SamsClub.plugin" in aggregate:
    raise SystemExit("research candidates leaked into allAdRewrite.plugin")
if "not automatically" not in readme.lower() and "不属于" not in readme:
    raise SystemExit("README must document research-only isolation")

print(
    "PASS: candidate files present; JS syntax is checked by Node; "
    f"{len(patterns)} Netease regexes compile; sample endpoints match; "
    "no remote Netease script; Damai route narrowed; production aggregate remains untouched."
)
