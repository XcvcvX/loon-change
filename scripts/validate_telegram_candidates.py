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

# This research PR must not be silently folded into the production aggregate.
aggregate = (ROOT / "allAdRewrite.plugin").read_text(encoding="utf-8")
if "TelegramFusion" in aggregate or "NeteaseMusic.plugin" in aggregate:
    raise SystemExit("research candidates leaked into allAdRewrite.plugin")
if "not automatically" not in readme.lower() and "不属于" not in readme:
    raise SystemExit("README must document research-only isolation")

print(
    "PASS: candidate files present; JS syntax is checked by Node; "
    f"{len(patterns)} Netease regexes compile; sample endpoints match; "
    "no remote Netease script; production aggregate remains untouched."
)
