import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)]+)\)")
FENCED_CODE_RE = re.compile(r"^```.*?^```\s*$", re.MULTILINE | re.DOTALL)


def documentation_files():
    paths = [
        ROOT / "README.md",
        ROOT / "tools" / "README.md",
        ROOT / "tests" / "README.md",
        ROOT / "audits" / "README.md",
    ]
    paths.extend(sorted((ROOT / "docs").rglob("*.md")))
    return [path for path in paths if path.is_file()]


def local_markdown_targets(document):
    content = document.read_text(encoding="utf-8")
    content = FENCED_CODE_RE.sub("", content)
    for match in LINK_RE.finditer(content):
        destination = match.group(1).strip()
        if destination.startswith("<") and ">" in destination:
            destination = destination[1:destination.index(">")]
        else:
            destination = destination.split(maxsplit=1)[0]
        parsed = urlsplit(destination)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        yield unquote(parsed.path)


class DocumentationLinkTests(unittest.TestCase):
    def test_primary_documentation_indexes_have_no_broken_local_links(self):
        failures = []
        for document in documentation_files():
            for target in local_markdown_targets(document):
                resolved = (document.parent / target).resolve()
                if not resolved.exists():
                    failures.append(f"{document.relative_to(ROOT)} -> {target}")
        self.assertFalse(
            failures,
            "Broken relative documentation links:\n" + "\n".join(failures),
        )


if __name__ == "__main__":
    unittest.main()
