#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fail-closed checks for the generated Loon Script runtime contract."""
from __future__ import annotations
import argparse
import fnmatch
import json
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from mitm_policy import mitm_skip_host
from runtime_performance_audit import audit_plugin, javascript_brace_scope_at

SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")
SCRIPT_URL_RE = re.compile(
    r"""script-path\s*=\s*(?:"([^"]+)"|'([^']+)'|([^,\s]+))"""
    r"""|script\(\s*(["'])(https?://.*?)\4""", re.I
)
LEGACY_TRIGGER_RE = re.compile(r"^(http-request|http-response)\s+(\S+)", re.I)
INLINE_TRIGGER_RE = re.compile(r"^(request|response)\s+if\s+\$\{url\}\s*~=\s*/((?:\\.|[^/])*)/", re.I)
BODY_ACCESS_RE = re.compile(r"\$(?:response|request)\s*\.\s*body(?:Bytes)?\b")

# Exact local assets that are active Script owners in the aggregate plugin.
# Shared owners are deliberate: cntv.js handles iQIYI/MangoTV/Youku; the
# R-Store Xiaohongshu handler is the active owner for Xiaohongshu API routes.
REQUIRED_CROSS_APP_ASSETS = (
    "scripts/amap/amap.js", "scripts/baidumap/BaiduMap.js",
    "scripts/taobao/TaobaoXingjiu.js", "scripts/1688/1688.js",
    "scripts/cainiao/Cainiao.js", "scripts/hellobike/HelloBike.js",
    "scripts/meituan/MeituanWaimai.js",
    "scripts/bilibili/bilibili-json.js",
    "scripts/cntv/cntv.js", "scripts/didi/didi.js",
    "scripts/dushu365/dushu365.js", "scripts/fliggy/Fliggy.js",
    "scripts/jingdong/jd.js", "scripts/maidanba.js",
    "scripts/romeo_legacy/chelaile-flowpos.js", "scripts/romeo_legacy/qunar-clean.js",
    "scripts/rrtv/rrtv.js", "scripts/smzdm/smzdm.js", "scripts/soul/soul.js",
    "scripts/spotify/spot-NoHomeAd.js", "scripts/spotify/spot-NoScrollAd.js",
    "scripts/spotify/spot-NoSearchAd.js", "scripts/spotify/spot-gabo.js",
    "scripts/weibo/weibo-rstore.js",
    "scripts/xianyu/goofish.js", "scripts/xiaohongshu/xiaohongshu-rstore.js",
    "scripts/xingjiu/app-response.js", "scripts/xingjiu/dianping-response.js",
    "scripts/xingjiu/ten-app-response.js", "scripts/xingjiu/umetrip-response.js",
    "scripts/xmly/xmly.js", "scripts/zhihu/zhihu.js",
)

# Optimized upstream/source snapshots are test assets, not live Script owners.
CROSS_APP_SOURCE_ONLY_ASSETS = {
    "scripts/cnftp/cnftp.js": "tests.test_cnftp_performance",
    "scripts/xiaohongshu/xiaohongshu.js": "tests.test_xiaohongshu_performance",
    "scripts/xiaohongshu/xiaohongshu-v4.js": "tests.test_xiaohongshu_v4_performance",
}

REQUIRED_CROSS_APP_TEST_MODULES = (
    "tests.test_cnftp_performance",
    "tests.test_cntv_performance",
    "tests.test_xiaohongshu_performance",
    "tests.test_xiaohongshu_rstore_performance",
    "tests.test_xiaohongshu_v4_performance",
    "tests.test_xingjiu_app_response",
    "tests.test_xingjiu_remaining_apps",
    "tests.test_xingjiu_ten_app_gaps",
)


def audit_cross_app_test_contract(repo_root: str | Path) -> dict:
    """Ensure combined App handlers and source-only optimizer snapshots stay tested."""
    root = Path(repo_root)
    missing_source_assets = [path for path in CROSS_APP_SOURCE_ONLY_ASSETS if not (root / path).is_file()]
    manifest_path = root / "tests" / "ci_test_suites.json"
    missing_modules: list[dict] = []
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            missing_modules.append({"suite": "manifest", "module": str(exc)})
        else:
            suites = manifest.get("suites", {})
            for suite_name in ("pr-unit", "sync-unit"):
                actual = set(suites.get(suite_name, {}).get("modules", []))
                for module in REQUIRED_CROSS_APP_TEST_MODULES:
                    if module not in actual:
                        missing_modules.append({"suite": suite_name, "module": module})
    return {
        "missing_source_only_assets": missing_source_assets,
        "missing_regression_test_modules": missing_modules,
        "manifest_present": manifest_path.is_file(),
    }


def parse_sections(text: str) -> dict[str, list[tuple[int, str]]]:
    sections: dict[str, list[tuple[int, str]]] = defaultdict(list)
    current = ""
    for number, raw in enumerate(text.splitlines(), 1):
        match = SECTION_RE.match(raw.strip())
        if match:
            current = match.group(1).strip().lower()
        elif current:
            sections[current].append((number, raw.strip()))
    return sections


def _script_url(line: str) -> str | None:
    match = SCRIPT_URL_RE.search(line)
    if not match:
        return None
    # Group 4 is the quote delimiter in script("URL"); group 5 is the URL.
    return next((match.group(index) for index in (1, 2, 3, 5) if match.group(index) is not None), None)


def _argument_references(line: str) -> set[str]:
    """Read argument={a,b}, legacy {a}/{b} placeholders, and enable variables."""
    found: set[str] = set()
    assignment = re.compile(
        r"""\bargument\s*=\s*(\{[^}]*\}|\[[^\]]*\]|"(?:\\.|[^"])*"|'(?:\\.|[^'])*')""", re.I
    )
    for match in assignment.finditer(line):
        value = match.group(1)
        if value.startswith("{") and value.endswith("}"):
            for item in value[1:-1].split(","):
                name = item.strip()
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                    found.add(name)
        found.update(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", value))
    found.update(re.findall(r"\benable\s*=\s*\$\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}", line, re.I))
    return found


def _trigger(line: str) -> tuple[str, str | None]:
    legacy = LEGACY_TRIGGER_RE.match(line)
    if legacy:
        return legacy.group(1).lower(), legacy.group(2)
    inline = INLINE_TRIGGER_RE.match(line)
    if inline:
        return inline.group(1).lower(), inline.group(2).strip()
    if re.match(r"^generic\b", line, re.I):
        return "generic", None
    if re.match(r"^cron\b", line, re.I):
        return "cron", None
    return "unclassified", None


def _rewrite_matcher(line: str) -> str | None:
    inline = INLINE_TRIGGER_RE.match(line)
    return inline.group(2).strip() if inline else (line.split(None, 1)[0] if line and not line.startswith("#") else None)


def _local_repo_path(url: str) -> str | None:
    parsed = urlsplit(url)
    match = re.match(r"^/xcvcvx/loon-change/[^/]+/(.+)$", parsed.path, re.I) \
        if (parsed.hostname or "").lower() == "raw.githubusercontent.com" else None
    if not match:
        return None
    relative = match.group(1)
    if not relative or relative.startswith("/") or ".." in Path(relative).parts:
        return None
    return relative


def _expand_regex_fragment(source: str, limit: int = 96) -> list[str]:
    """Expand simple authority regex alternatives; dynamic segments become '*'.

    Only the URL authority is interpreted. Unsupported expressions are omitted
    from the coverage assertion rather than guessed.
    """
    def parse(index: int) -> tuple[list[str], int]:
        alternatives: list[str] = []
        current = [""]
        while index < len(source):
            char = source[index]
            if char == ")":
                return alternatives + current, index + 1
            if char == "|":
                alternatives.extend(current)
                current = [""]
                index += 1
                continue
            if char == "(":
                if source.startswith("?:", index + 1):
                    nested, end = parse(index + 3)
                elif source.startswith("?i:", index + 1) or source.startswith("?s:", index + 1):
                    nested, end = parse(index + 4)
                else:
                    nested, end = parse(index + 1)
                if end <= index:
                    return [], len(source)
                quantifier = source[end] if end < len(source) else ""
                if quantifier == "?":
                    nested = nested + [""]
                    end += 1
                elif quantifier in ("*", "+"):
                    nested, end = ["*"], end + 1
                current = [prefix + item for prefix in current for item in nested]
                index = end
            elif char == "[":
                close = source.find("]", index + 1)
                if close < 0:
                    return [], len(source)
                index = close + 1
                if index < len(source) and source[index] in "?*+":
                    index += 1
                current = [prefix + "*" for prefix in current]
            elif char == "\\":
                if index + 1 >= len(source):
                    return [], len(source)
                escaped = source[index + 1]
                replacement = "." if escaped == "." else "*" if escaped in "dDwWsS" else escaped
                current = [prefix + replacement for prefix in current]
                index += 2
            elif char == "." and index + 1 < len(source) and source[index + 1] in "*+":
                current = [prefix + "*" for prefix in current]
                index += 2
            elif char in "*+":
                current = [(prefix[:-1] + "*" if prefix else "*") for prefix in current]
                index += 1
            elif char == "?":
                current = current + [prefix[:-1] if prefix else "" for prefix in current]
                index += 1
            else:
                current = [prefix + char for prefix in current]
                index += 1
            if len(alternatives) + len(current) > limit:
                return [], len(source)
        return alternatives + current, index

    expanded, end = parse(0)
    if end != len(source):
        return []
    result = []
    for candidate in expanded:
        candidate = re.sub(r":\d+$", "", candidate).strip(".").lower()
        if (
            "." in candidate
            and re.fullmatch(r"[a-z0-9*?.-]+", candidate)
            and not candidate.startswith(".")
            and not candidate.endswith(".")
        ):
            result.append(candidate)
    return sorted(set(result))

def _url_hosts(pattern: str) -> tuple[list[str], int]:
    normalized = pattern.replace(r"\/", "/")
    hosts: set[str] = set()
    found_urls = 0
    for match in re.finditer(r"https\?:/{2}|https:/{2}", normalized, re.I):
        found_urls += 1
        authority = normalized[match.end():].split("/", 1)[0]
        hosts.update(_expand_regex_fragment(authority))
    return sorted(hosts), 0 if hosts else found_urls


def _glob_matches(rule: str, candidate: str) -> bool:
    return fnmatch.fnmatchcase(candidate.lower(), rule.lower())


def _mitm_covers(candidate: str, hostnames: list[str]) -> bool:
    positive = [host for host in hostnames if not host.startswith("-")]
    negative = [host[1:] for host in hostnames if host.startswith("-")]
    return not any(_glob_matches(rule, candidate) for rule in negative) and any(
        _glob_matches(rule, candidate) for rule in positive
    )


def _broad_script_matcher_candidates(script_rows: list[tuple[int, str]]) -> list[dict]:
    """Flag only provable host-only/root-wide HTTP Script patterns."""
    candidates = []
    for line_no, line in script_rows:
        kind, matcher = _trigger(line)
        if kind not in ("http-request", "http-response", "request", "response") or not matcher:
            continue
        normalized = matcher.replace(r"\/", "/")
        scheme = re.search(r"https?://", normalized, re.I)
        if not scheme:
            continue
        tail = normalized[scheme.end():]
        slash = tail.find("/")
        if slash < 0:
            candidates.append({"line": line_no, "matcher": matcher[:240], "reason": "host-only matcher"})
            continue
        path = tail[slash:].split("?", 1)[0].rstrip("$")
        if path in ("/", "/.*", "/.*?", "/.+", "/*"):
            candidates.append({"line": line_no, "matcher": matcher[:240], "reason": "root-wide path matcher"})
    return candidates

def _body_read_repeats(root: Path) -> tuple[int, list[dict]]:
    # Path is part of the grouping key: identical line numbers / brace depths
    # in two separate scripts are not repeated reads in one runtime execution.
    groups: dict[tuple[str, str, tuple[int, ...]], list[int]] = defaultdict(list)
    source_files = 0
    for path in sorted(root.rglob("*.js")):
        if ".git" in path.parts:
            continue
        try:
            source = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        matches = list(BODY_ACCESS_RE.finditer(source))
        if not matches:
            continue
        source_files += 1
        relative_path = str(path.relative_to(root))
        for match in matches:
            expression = re.sub(r"\s+", "", match.group(0))
            scope = javascript_brace_scope_at(source, match.start())
            groups[(relative_path, expression, scope)].append(
                source.count("\n", 0, match.start()) + 1
            )
    repeats = [
        {
            "path": relative_path,
            "expression": expression,
            "lines": lines,
            "count": len(lines),
            "scope_depth": len(scope),
        }
        for (relative_path, expression, scope), lines in groups.items()
        if len(lines) > 1
    ]
    repeats.sort(key=lambda item: (item["path"], item["expression"], item["lines"]))
    return source_files, repeats


def audit_runtime_contract(
    plugin_path: str | Path,
    repo_root: str | Path = ".",
    required_cross_app_assets: tuple[str, ...] = REQUIRED_CROSS_APP_ASSETS,
) -> dict:
    plugin_path, root = Path(plugin_path), Path(repo_root)
    sections = parse_sections(plugin_path.read_text(encoding="utf-8-sig"))
    errors: list[str] = []
    argument_definitions: dict[str, list[int]] = defaultdict(list)
    for line_no, line in sections.get("argument", []):
        if line and not line.startswith("#"):
            match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=", line)
            if match:
                argument_definitions[match.group(1)].append(line_no)

    script_rows = [(n, line) for n, line in sections.get("script", []) if line and not line.startswith("#")]
    script_urls: dict[str, list[int]] = defaultdict(list)
    local_paths: dict[str, list[int]] = defaultdict(list)
    pattern_groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    exact_groups: dict[tuple[str, str, str], list[int]] = defaultdict(list)
    undefined_args: list[dict] = []

    for line_no, line in script_rows:
        kind, matcher = _trigger(line)
        url = _script_url(line)
        if url:
            script_urls[url].append(line_no)
            relative = _local_repo_path(url)
            if relative:
                local_paths[relative].append(line_no)
                target = (root / relative).resolve()
                try:
                    target.relative_to(root.resolve())
                except ValueError:
                    errors.append(f"Script 第 {line_no} 行本地脚本路径越界：{relative}")
                else:
                    if not target.is_file():
                        errors.append(f"Script 第 {line_no} 行引用的本地脚本不存在：{relative}")
            elif not re.match(r"^https?://", url, re.I):
                relative = url.split("?", 1)[0].lstrip("./")
                if relative.endswith(".js"):
                    local_paths[relative].append(line_no)
                    if not (root / relative).is_file():
                        errors.append(f"Script 第 {line_no} 行引用的相对脚本不存在：{relative}")
        if matcher and url:
            normalized = re.sub(r"\s+", " ", matcher.strip())
            pattern_groups[(kind, normalized)].append({"line": line_no, "script_url": url})
            exact_groups[(kind, normalized, url)].append(line_no)
        for name in sorted(_argument_references(line)):
            if name not in argument_definitions:
                undefined_args.append({"line": line_no, "argument": name})
                errors.append(f"Script 第 {line_no} 行引用了未定义的 Argument：{name}")

    duplicates = [
        {"trigger": kind, "matcher": matcher, "script_url": url, "lines": lines}
        for (kind, matcher, url), lines in sorted(exact_groups.items()) if len(lines) > 1
    ]
    for item in duplicates:
        errors.append(
            "重复 Script 触发器：%s %s -> %s（行 %s）" %
            (item["trigger"], item["matcher"], item["script_url"], ",".join(map(str, item["lines"])))
        )
    multiple_scripts = [
        {"trigger": kind, "matcher": matcher,
         "script_urls": sorted({item["script_url"] for item in items}),
         "lines": [item["line"] for item in items]}
        for (kind, matcher), items in sorted(pattern_groups.items())
        if len({item["script_url"] for item in items}) > 1
    ]

    mitm_hosts = []
    for _, line in sections.get("mitm", []):
        if re.match(r"^hostname\s*=", line, re.I):
            mitm_hosts.extend(x.strip() for x in line.split("=", 1)[1].split(",") if x.strip())

    uncovered_script, uncovered_rewrite = [], []
    referenced_hosts: set[str] = set()
    unparsed = []
    for section, destination in (("script", uncovered_script), ("rewrite", uncovered_rewrite)):
        for line_no, line in sections.get(section, []):
            if not line or line.startswith("#"):
                continue
            matcher = _trigger(line)[1] if section == "script" else _rewrite_matcher(line)
            if not matcher:
                continue
            hosts, unknown = _url_hosts(matcher)
            if unknown:
                unparsed.append({"section": section, "line": line_no, "matcher": matcher[:240]})
            for host in hosts:
                referenced_hosts.add(host)
                if not mitm_skip_host(host) and not _mitm_covers(host, mitm_hosts):
                    destination.append({"line": line_no, "host_pattern": host, "matcher": matcher[:240]})

    generic = [{"line": n, "trigger": line[:240]} for n, line in script_rows if re.match(r"^generic\b", line, re.I)]
    broad_script_matchers = _broad_script_matcher_candidates(script_rows)
    positive_mitm = [host for host in mitm_hosts if not host.startswith("-")]
    unused_mitm = [host for host in positive_mitm if not any(_glob_matches(host, candidate) for candidate in referenced_hosts)]
    wildcard_mitm = [host for host in positive_mitm if "*" in host or "?" in host]

    performance = audit_plugin(plugin_path, root)
    body_files, body_repeats = _body_read_repeats(root)
    missing_owners = [path for path in required_cross_app_assets if path not in local_paths]
    unexpected_owners = (
        sorted(set(local_paths) - set(required_cross_app_assets))
        if required_cross_app_assets else []
    )
    errors.extend(f"跨 App 功能脚本未接入 [Script]：{path}" for path in missing_owners)
    errors.extend(f"[Script] 出现未登记的本地运行时脚本所有者：{path}" for path in unexpected_owners)

    cross_app_tests = (
        audit_cross_app_test_contract(root)
        if required_cross_app_assets else {
            "missing_source_only_assets": [],
            "missing_regression_test_modules": [],
            "manifest_present": False,
        }
    )
    for path in cross_app_tests["missing_source_only_assets"]:
        errors.append(f"跨 App 优化源码快照缺失：{path}")
    for item in cross_app_tests["missing_regression_test_modules"]:
        errors.append("跨 App 回归测试未纳入 %s：%s" % (item["suite"], item["module"]))

    runtime_summary = performance["summary"]

    summary = {
        "script_entries": len(script_rows),
        "unique_script_urls": len(script_urls),
        "local_script_asset_references": sum(len(v) for v in local_paths.values()),
        "unique_local_script_assets": len(local_paths),
        "missing_local_script_assets": sum("本地脚本" in e or "相对脚本" in e for e in errors),
        "argument_definitions": len(argument_definitions),
        "undefined_argument_references": len(undefined_args),
        "duplicate_script_trigger_groups": len(duplicates),
        "same_matcher_multiple_script_groups": len(multiple_scripts),
        "duplicate_response_url_patterns_across_scripts": runtime_summary["duplicate_response_patterns_across_scripts"],
        "high_fanout_script_urls_ge_5_triggers": runtime_summary["high_fanout_script_urls_ge_5_triggers"],
        "request_script_requires_body_true": runtime_summary["request_script_requires_body_true"],
        "response_script_requires_body_true": runtime_summary["response_script_requires_body_true"],
        "script_https_hosts_without_mitm": len(uncovered_script),
        "rewrite_https_hosts_without_mitm": len(uncovered_rewrite),
        "unparsed_https_host_patterns": len(unparsed),
        "generic_script_triggers": len(generic),
        "broad_script_matcher_candidates": len(broad_script_matchers),
        "wildcard_mitm_hostnames": len(wildcard_mitm),
        "unreferenced_mitm_hostname_candidates": len(unused_mitm),
        "js_files_with_response_or_request_body_access": body_files,
        "repeated_body_read_candidates": len(body_repeats),
        "json_parse_calls": runtime_summary["local_js_json_parse_calls"],
        "repeated_json_parse_candidates": runtime_summary["repeated_json_parse_expressions"],
        "cross_app_required_assets_missing": len(missing_owners),
        "unexpected_local_runtime_assets": len(unexpected_owners),
        "source_only_cross_app_assets": len(CROSS_APP_SOURCE_ONLY_ASSETS),
        "missing_source_only_assets": len(cross_app_tests["missing_source_only_assets"]),
        "missing_cross_app_test_modules": len(cross_app_tests["missing_regression_test_modules"]),
    }
    return {
        "plugin": str(plugin_path), "summary": summary, "errors": errors,
        "duplicate_script_triggers": duplicates, "same_matcher_multiple_scripts": multiple_scripts,
        "undefined_argument_references": undefined_args, "missing_required_cross_app_assets": missing_owners,
        "unexpected_local_runtime_assets": unexpected_owners,
        "cross_app_source_only_assets": [{"path": path, "regression_module": module} for path, module in CROSS_APP_SOURCE_ONLY_ASSETS.items()],
        "cross_app_test_contract": cross_app_tests,
        "duplicate_response_url_patterns_across_scripts": performance["duplicate_response_patterns_across_scripts"],
        "broad_script_matcher_candidates": broad_script_matchers,
        "uncovered_script_https_hosts": uncovered_script, "uncovered_rewrite_https_hosts": uncovered_rewrite,
        "unparsed_https_host_patterns": unparsed, "generic_script_triggers": generic,
        "wildcard_mitm_hostnames": wildcard_mitm, "unreferenced_mitm_hostname_candidates": unused_mitm,
        "repeated_body_read_candidates": body_repeats, "runtime_performance_summary": performance["summary"],
        "notes": [
            "只读静态审计；不自动删除 Rule、Rewrite、Script、Argument 或 MITM hostname。",
            "本地脚本路径缺失、Argument 未定义、完全相同的 Script 触发器重复、活动运行时脚本清单不一致、跨 App 优化源码快照缺失或 PR/sync 回归模块缺失会阻断 CI。",
            "跨 App 运行时清单只登记当前聚合插件实际引用的 27 个本地处理器；CNFTP 与 Xiaohongshu 的三个优化源码快照保留在仓库并由独立测试守护，不额外作为运行时 Script 触发器。",
            "重复 URL 命中包含跨脚本响应 URL 重叠与高复用脚本 URL 计数；同一个响应在 Loon 规则中只会选择一个 Response Script，配置条数不等同实际执行次数。",
            "同一 matcher 调用不同脚本、未覆盖 MITM 主机、宽泛通配 hostname、未引用 hostname 和 generic 触发器均为审计候选，不直接删改。",
            "复杂 URL 正则无法保守展开时列为 unparsed；显式 MITM_SKIP_REASONS 中的主机按有意跳过处理。",
            "重复 JSON.parse 与响应体直接读取按同一 JavaScript 花括号作用域计数，只用于定位热点，不等同于实际每次请求执行次数。",
            "HTTP Script 的 host-only/root-wide matcher 单独作为无关请求触发风险候选；generic 是独立任务/手动动作，不等同于匹配任意网络请求。",
            "静态结果不代表设备上的 CPU、内存、电量、温度或网络延迟测量。",
        ],
    }


def render_markdown(report: dict) -> str:
    lines = ["# Runtime Script / MITM contract audit", "", "## Summary", "", "| Metric | Count |", "|---|---:|"]
    lines.extend(f"| {key} | {value} |" for key, value in report["summary"].items())
    sections = (
        ("Exact duplicate Script triggers (CI failures)", "duplicate_script_triggers"),
        ("Same matcher routed to multiple scripts (review candidates)", "same_matcher_multiple_scripts"),
        ("Undefined Argument references (CI failures)", "undefined_argument_references"),
        ("Missing cross-app active handler assets (CI failures)", "missing_required_cross_app_assets"),
        ("Unexpected local runtime owners (CI failures)", "unexpected_local_runtime_assets"),
        ("Source-only cross-app assets and their test owners", "cross_app_source_only_assets"),
        ("Missing cross-app source files / regression tests (CI failures)", "cross_app_test_contract"),
        ("Duplicate response URL patterns across script handlers", "duplicate_response_url_patterns_across_scripts"),
        ("Host-only or root-wide HTTP Script matcher candidates", "broad_script_matcher_candidates"),
        ("Script HTTPS hosts without MITM coverage", "uncovered_script_https_hosts"),
        ("Rewrite HTTPS hosts without MITM coverage", "uncovered_rewrite_https_hosts"),
        ("Unparsed HTTPS host patterns", "unparsed_https_host_patterns"),
        ("Generic Script triggers (non-HTTP jobs / manual actions)", "generic_script_triggers"),
        ("Wildcard MITM hostname scope", "wildcard_mitm_hostnames"),
        ("Unreferenced MITM hostname candidates", "unreferenced_mitm_hostname_candidates"),
        ("Repeated body-read candidates", "repeated_body_read_candidates"),
    )
    for heading, key in sections:
        lines.extend(["", f"## {heading}", ""])
        values = report[key]
        if not values:
            lines.append("None.")
        elif isinstance(values, dict):
            if any(values.values()):
                lines.append(f"- {json.dumps(values, ensure_ascii=False, sort_keys=True)}")
            else:
                lines.append("None.")
        elif isinstance(values, (str, int, float, bool)):
            lines.append(f"- {values}")
        elif values and isinstance(values[0], str):
            lines.extend(f"- {value}" for value in values)
        else:
            lines.extend(f"- {json.dumps(value, ensure_ascii=False, sort_keys=True)}" for value in values)
    lines.extend(["", "## Interpretation", ""])
    lines.extend(f"- {note}" for note in report["notes"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", help="Generated Loon plugin to audit")
    parser.add_argument("--repo-root", default=".", help="Repository root for local script assets")
    parser.add_argument("--json", dest="json_path")
    parser.add_argument("--markdown", dest="markdown_path")
    args = parser.parse_args()
    report = audit_runtime_contract(args.plugin, args.repo_root)
    if args.json_path:
        Path(args.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.markdown_path:
        Path(args.markdown_path).write_text(render_markdown(report), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    for error in report["errors"]:
        print("[错误] " + error)
    print("Runtime contract audit: %s (%d errors)" % ("PASS" if not report["errors"] else "FAIL", len(report["errors"])))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
