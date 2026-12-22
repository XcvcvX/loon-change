#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only deep audit for Loon Rewrite, MITM and Script risk candidates."""
import argparse
import fnmatch
import ipaddress
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from mitm_policy import mitm_skip_match


def parse_sections(text):
    sections, current = defaultdict(list), None
    for number, line in enumerate(text.splitlines(), 1):
        match = re.match(r'^\[([^\]]+)\]\s*$', line.strip())
        if match:
            current = match.group(1).strip()
        elif current is not None:
            sections[current].append((number, line))
    return sections


def rows(items):
    return [(n, line.strip()) for n, line in items
            if line.strip() and not line.lstrip().startswith('#')]


def is_hostname_wildcard(host):
    """Whether a Loon MITM hostname contains a supported * or ? wildcard."""
    return '*' in host or '?' in host


def parse_rewrite_details(line):
    """Parse a Rewrite while preserving regex flags as part of matcher semantics."""
    # Modern conditional Rewrite: the regex body may contain unescaped URL slashes.
    # Capture closing delimiter flags; dropping /i makes distinct matchers look identical.
    modern = re.match(
        r'^(request|response)\s+if\s+\$\{url\}\s*~=?\s*/',
        line, re.I
    )
    if modern:
        start = modern.end()
        closing = re.search(
            r'/([A-Za-z]*)\s+(?:(?:as\s+[A-Za-z_]\w*)\s+)?(?=(?:then\b|&&|\|\|))',
            line[start:], re.I
        )
        if closing:
            tail = line[start + closing.end():]
            action = re.search(r'\bthen\s+(.+)$', tail, re.I)
            if action:
                matcher = line[start:start + closing.start()]
                return modern.group(1).lower(), matcher, closing.group(1).lower(), action.group(1).strip()

    # Legacy form also accepts the standalone dash separator used by plugin sources.
    legacy = re.match(r'^(\S+)\s+(?:-\s+)?([A-Za-z0-9_-]+)(?:\s+(.*))?$', line)
    actions = {
        'reject','reject-200','reject-img','reject-dict','reject-array','reject-video',
        '302','307','header-add','header-del','header-replace','header-replace-regex',
        'request-body-replace-regex','request-body-json-add','request-body-json-replace',
        'request-body-json-del','request-body-json-jq','mock-request-body',
        'response-header-add','response-header-del','response-header-replace',
        'response-header-replace-regex','response-body-replace-regex',
        'response-body-json-add','response-body-json-replace','response-body-json-del',
        'response-body-json-jq','mock-response-body'
    }
    if legacy and legacy.group(2).lower() in actions:
        action = legacy.group(2).lower()
        if legacy.group(3):
            action += ' ' + legacy.group(3).strip()
        return 'legacy', legacy.group(1), '', action
    return None


def parse_rewrite(line):
    """Backward-compatible three-field view for audits that do not need regex flags."""
    parsed = parse_rewrite_details(line)
    if not parsed:
        return None
    phase, matcher, _flags, action = parsed
    return phase, matcher, action

def normalize_regex_literals(pattern):
    """Normalize escaped URL separators and literal port delimiters for scope inspection only."""
    return re.sub(r'\\+([./:])', r'\1', pattern)


def extract_url_authority(pattern):
    """Read URL authority without treating regex character-class slashes as path separators."""
    marker = pattern.find('://')
    remainder = pattern[marker + 3:] if marker >= 0 else pattern
    chars, in_class, escaped = [], False, False
    for char in remainder:
        if escaped:
            chars.append(char)
            escaped = False
            continue
        if char == '\\':
            chars.append(char)
            escaped = True
            continue
        if char == '[':
            in_class = True
        elif char == ']':
            in_class = False
        elif char == '/' and not in_class:
            break
        chars.append(char)
    return ''.join(chars)


def has_ipv4_regex_host(authority):
    """Recognize the conventional 0-255 IPv4 octet regex used in URL hosts."""
    normalized = normalize_regex_literals(authority)
    return bool(
        re.search(r'25\[0-5\]', normalized)
        and re.search(r'2\[0-4\]\\d', normalized)
        and re.search(r'1\\d\{2\}', normalized)
        and re.search(r'\[1-9\]\?\\d', normalized)
        and authority.count('.') >= 1
    )


def has_fixed_domain_suffix(pattern):
    """Recognize a fixed registrable suffix despite an optional IP prefix."""
    normalized = normalize_regex_literals(pattern)
    return bool(re.search(r'\\?\.qq\.com(?=$|/|[?#])', normalized, re.I))


def has_domain_constraint(pattern):
    """Recognize literal domains, constrained regex hostnames and explicit IP hosts."""
    normalized = normalize_regex_literals(pattern)
    authority = extract_url_authority(normalized)

    literal_domain = re.search(
        r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}', authority, re.I
    )
    known_tld = re.search(
        r'\.(?:com|cn|net|org|info|biz|tv|cc|io|app|me|co|xyz|top|site|online|mobi|name|pro|edu|gov|uk|jp|de|ru|ai|so|fun|club|live|store|tech|world|asia)(?=$|[:?#])',
        authority, re.I
    )
    tld_alternation = re.search(
        r'\.\((?:\?:)?(?:com|cn|net|org|info|biz|tv|cc|io|app|me|co|xyz|top|site|online|mobi|name|pro|edu|gov|uk|jp|de|ru|ai|so|fun|club|live|store|tech|world|asia)(?:\|(?:com|cn|net|org|info|biz|tv|cc|io|app|me|co|xyz|top|site|online|mobi|name|pro|edu|gov|uk|jp|de|ru|ai|so|fun|club|live|store|tech|world|asia))+\)',
        authority, re.I
    )
    ipv4_literal = re.search(
        r'(?<![A-Za-z0-9])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?=$|[:?#])',
        authority
    )
    return bool(literal_domain or known_tld or tld_alternation or ipv4_literal
                or has_ipv4_regex_host(authority) or has_fixed_domain_suffix(normalized))


def classify_rewrite_scope(pattern):
    """Classify matcher scope; this is a review hint, never a rule-validity verdict."""
    normalized = normalize_regex_literals(pattern)
    if normalized.strip() in {'.*', '.+', '^.*$', '^.+$'}:
        return 'global_like'
    authority = extract_url_authority(normalized)
    if has_fixed_domain_suffix(normalized):
        return 'domain_scoped_fixed_suffix'
    if has_ipv4_regex_host(authority):
        return 'domain_scoped_ipv4_pattern'
    if not has_domain_constraint(pattern):
        if normalized.startswith(('^https://', '^http://', '^https?://')):
            return 'url_without_domain'
        if '.*' in normalized or '.+' in normalized:
            return 'unscoped_wildcard'
        if len(normalized) <= 5:
            return 'short_unscoped'
        return 'unscoped_other'

    authority = extract_url_authority(normalized)
    # A quantified port expression (for example, :\\d+) is not a hostname
    # wildcard. Restrict host-wildcard classification to the fixed IPv4 host.
    host_authority = authority
    if re.match(r'^(?:\d{1,3}\.){3}\d{1,3}:', authority):
        host_authority = authority.split(':', 1)[0]
    scheme_marker = normalized.find('://')
    remainder = normalized[scheme_marker + 3:] if scheme_marker >= 0 else normalized
    if '*' in host_authority or '+' in host_authority or re.search(r'\\([^)]*\\)[*+]', host_authority):
        return 'domain_scoped_subdomain_wildcard'
    path_part = remainder[len(authority):] if scheme_marker >= 0 else remainder
    if '*' in path_part or '+' in path_part or re.search(r'\([^)]*\)[*+]', path_part):
        return 'domain_scoped_path_wildcard'
    return 'domain_scoped'


def broad_reasons(pattern):
    reasons = []
    normalized = normalize_regex_literals(pattern)
    domain = has_domain_constraint(pattern)
    if normalized.strip() in {'.*', '.+', '^.*$', '^.+$'}:
        reasons.append('近似全量匹配')
    if len(normalized) <= 5 and not domain:
        reasons.append('表达式很短且没有明显域名约束')
    if ('.*' in normalized or '.+' in normalized) and not domain:
        reasons.append('含未限定域名的贪婪通配')
    if normalized.startswith(('^https://', '^http://', '^https?://')) and not domain:
        reasons.append('协议级 URL 匹配未见明确域名')
    return reasons



ACTION_FAMILIES = {
    'block': {
        'reject', 'reject-200', 'reject-img', 'reject-dict', 'reject-array',
        'reject-video', 'reject_dict', 'reject_img', 'reject_video'
    },
    'redirect': {'302', '307', 'redirect'},
    'response_mock': {
        'response.body.mock', 'response.body.mock_file', 'mock-response-body'
    },
    'response_body_rewrite': {
        'response.body.replace', 'response-body-replace-regex'
    },
    'response_json_rewrite': {
        'response.json.delete', 'response.json.replace', 'response.json.jq',
        'response.json.jq_file', 'response-body-json-add',
        'response-body-json-replace', 'response-body-json-del',
        'response-body-json-delete', 'response-body-json-jq'
    },
    'request_body_rewrite': {'request-body-replace-regex'},
    'header_rewrite': {
        'request.header.add', 'request.header.set', 'request.header.del',
        'request.header.replace',
        'header-add', 'header-del', 'header-replace', 'header-replace-regex',
        'response.header.add', 'response.header.del', 'response.header.replace',
        'response-header-add', 'response-header-del', 'response-header-replace',
        'response-header-replace-regex'
    }
}

ACTION_REVIEW = {
    'response_mock': ('high_review', '自动诊断提示：该动作会替换或模拟整个响应，重点关注状态码、内容结构和目标 App 兼容性'),
    'response_body_rewrite': ('high_review', '自动诊断提示：该动作直接改写响应正文，存在影响正常内容的可能'),
    'request_body_rewrite': ('high_review', '自动诊断提示：该动作改写请求正文，可能改变请求参数或业务行为'),
    'response_json_rewrite': ('medium_review', '自动诊断提示：该动作修改响应 JSON 字段或结构，关注字段路径及空值/类型处理'),
    'header_rewrite': ('medium_review', '自动诊断提示：该动作修改请求或响应头，可能影响缓存、鉴权、内容协商或协议行为'),
    'redirect': ('medium_review', '自动诊断提示：该动作会重定向请求，关注目标地址、参数保留及跳转范围'),
    'unknown': ('automated_warning', '自动审计无法识别该 Rewrite 操作符；保留原规则，不自动改写或删除，也不要求用户人工处理')
}


def _split_action_pipeline(value):
    """Split action chains on unquoted pipes, preserving pipes inside JQ/string arguments."""
    segments, current = [], []
    quote, escaped = None, False
    for char in value:
        if escaped:
            current.append(char)
            escaped = False
            continue
        if char == '\\':
            current.append(char)
            escaped = True
            continue
        if quote:
            current.append(char)
            if char == quote:
                quote = None
            continue
        if char in ("'", '"', '`'):
            quote = char
            current.append(char)
        elif char == '|':
            segments.append(''.join(current).strip())
            current = []
        else:
            current.append(char)
    segments.append(''.join(current).strip())
    return [segment for segment in segments if segment]


def classify_rewrite_action(action):
    """Classify action operators only; never infer actions from their arguments."""
    known = {
        name.lower()
        for names in ACTION_FAMILIES.values()
        for name in names
    }
    found, unknown = [], []
    for segment in _split_action_pipeline(action.strip()):
        # Loon action names are the leading operator token of each pipeline
        # segment. Searching the whole segment would mistake JQ predicates,
        # string literals, header values, or URLs for executable actions.
        token = re.match(r'^([A-Za-z0-9_.-]+)', segment)
        if not token:
            continue
        name = token.group(1).lower()
        if name in known:
            found.append(name)
        else:
            # Do not hide an unrecognized pipeline stage merely because another
            # stage is known. Mixed known/unknown chains need manual review.
            unknown.append(name)
    families = sorted({
        family for family, names in ACTION_FAMILIES.items()
        if any(name.lower() in found for name in names)
    })
    if unknown:
        families.append('unknown')
    if not families:
        return {'families': ['unknown'], 'operations': unknown or ['<unrecognized>']}
    return {'families': families, 'operations': sorted(set(found + unknown))}


def action_review_priority(families):
    priorities = [ACTION_REVIEW[x][0] for x in families if x in ACTION_REVIEW]
    if 'high_review' in priorities:
        return 'high_review'
    if 'medium_review' in priorities:
        return 'medium_review'
    if 'automated_warning' in priorities:
        return 'automated_warning'
    return 'no_special_review'


def action_review_reasons(families):
    return [ACTION_REVIEW[x][1] for x in families if x in ACTION_REVIEW]


def overlap_pattern_is_safe(pattern):
    """Conservative guard: only run Python regexes with bounded, simple structure."""
    if len(pattern) > 240:
        return False, 'pattern_too_long'
    if re.search(r'\\[1-9]|\\k<|\(\?[=!<]', pattern):
        return False, 'backreference_or_lookaround'
    if re.search(r'\([^)]*[+*][^)]*\)[+*{]', pattern):
        return False, 'nested_quantifier'
    if re.search(r'\([^)]*\|[^)]*\)[+*{]', pattern):
        return False, 'quantified_alternation'
    if len(re.findall(r'(?<!\\)[*+{]', pattern)) > 8:
        return False, 'too_many_quantifiers'
    if pattern.count('|') > 8:
        return False, 'too_many_alternatives'
    return True, 'safe_subset'


def build_overlap_sample(pattern):
    """Build one bounded representative URL from a deliberately small regex subset."""
    value = re.sub(r'\\+/', '/', pattern)
    value = value.removeprefix('^').removesuffix('$')
    value = re.sub(r'https\??://', 'https://', value, flags=re.I)
    for _ in range(4):
        updated = re.sub(r'\((?:\?:)?([^()|]+)(?:\|[^()]*)+\)',
                         lambda m: m.group(1), value)
        if updated == value:
            break
        value = updated
    value = re.sub(r'\\[dD]', '1', value)
    value = re.sub(r'\\[wW]', 'a', value)
    value = re.sub(r'\\[sS]', '-', value)
    value = re.sub(r'\[\^?[^]]+\][*+?]?', 'x', value)
    value = re.sub(r'\\[.^$*+?{}[\]|()]', lambda m: m.group(0)[1:], value)
    value = re.sub(r'\.\*|\.\+', 'sample', value)
    value = re.sub(r'\{[0-9]+(?:,[0-9]*)?\}', '', value)
    value = re.sub(r'[*+?]+', '', value)
    value = value.replace('(?:', '(').replace('(?i:', '(')
    value = value.replace('(', '').replace(')', '').replace('|', '')
    value = value.strip()
    if not value.startswith(('http://', 'https://')):
        return None
    if len(value) > 320 or any(ch in value for ch in '\r\n\t '):
        return None
    return value


def infer_rewrite_phase(phase, action):
    """Infer legacy request/response phase only when the action semantics are explicit."""
    if phase in {'request', 'response'}:
        return phase
    info = classify_rewrite_action(action)
    families = set(info['families'])
    if families & {'response_mock', 'response_body_rewrite', 'response_json_rewrite'}:
        return 'response'
    if families & {'block', 'redirect', 'request_body_rewrite'}:
        return 'request'
    token = action.strip().lower()
    if token.startswith(('response-header-', 'response.header.')):
        return 'response'
    # Generic header edits and unknown legacy actions do not identify a phase safely.
    return 'legacy'


def audit_rewrite_overlaps(rewrite_rows, sample_cap=None, candidate_cap=None):
    """Sample every safely parsed Rewrite matcher by default.

    The generated URLs are concrete intersection witnesses, not a proof that two
    arbitrary regular-expression languages are equivalent or disjoint. A caller
    may still pass sample_cap explicitly for a bounded diagnostic run.
    """

    rules, skipped = [], []
    for line_no, line in rewrite_rows:
        parsed = parse_rewrite_details(line)
        if not parsed:
            skipped.append({'line': line_no, 'reason': 'unparsed_rule'})
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        unsupported_flags = set(flags) - {'i'}
        if unsupported_flags:
            skipped.append({'line': line_no, 'phase': phase, 'pattern': matcher,
                            'flags': flags, 'reason': 'unsupported_regex_flags'})
            continue
        safe, reason = overlap_pattern_is_safe(matcher)
        if not safe:
            skipped.append({'line': line_no, 'phase': phase, 'pattern': matcher,
                            'flags': flags, 'reason': reason})
            continue
        try:
            python_flags = re.I if 'i' in flags else 0
            compiled = re.compile(re.sub(r'\\+/', '/', matcher), python_flags)
        except re.error:
            skipped.append({'line': line_no, 'phase': phase, 'pattern': matcher,
                            'flags': flags, 'reason': 'python_regex_compile_error'})
            continue
        sample = build_overlap_sample(matcher)
        if not sample:
            skipped.append({'line': line_no, 'phase': phase, 'pattern': matcher,
                            'flags': flags, 'reason': 'no_safe_url_sample'})
            continue
        host = sample.split('://', 1)[1].split('/', 1)[0].split(':', 1)[0].lower()
        info = classify_rewrite_action(action)
        rules.append({'line': line_no, 'phase': phase, 'pattern': matcher, 'flags': flags,
                      'action': action, 'families': info['families'],
                      'compiled': compiled, 'sample': sample, 'host': host})

    host_index = defaultdict(list)
    for index, rule in enumerate(rules):
        labels = rule['host'].split('.')
        for offset in range(len(labels)):
            host_index['.'.join(labels[offset:])].append(index)

    samples = list(dict.fromkeys(rule['sample'] for rule in rules))
    if sample_cap is not None:
        samples = samples[:max(0, sample_cap)]
    groups, seen = [], set()
    for url in samples:
        host = url.split('://', 1)[1].split('/', 1)[0].split(':', 1)[0].lower()
        indices = set()
        labels = host.split('.')
        for offset in range(len(labels)):
            indices.update(host_index.get('.'.join(labels[offset:]), []))
        matched = []
        for index in sorted(indices):
            rule = rules[index]
            try:
                if rule['compiled'].search(url):
                    matched.append(rule)
            except (re.error, RecursionError):
                continue
        if len(matched) < 2:
            continue
        signature = tuple(sorted((x['line'], x['phase'], x['pattern'], x['flags']) for x in matched))
        if signature in seen:
            continue
        seen.add(signature)
        same_phase_pairs = []
        for i, left in enumerate(matched):
            for right in matched[i + 1:]:
                if left['phase'] == right['phase']:
                    same_phase_pairs.append((left, right))
        same_phase_families = {
            family for left, right in same_phase_pairs
            for family in left['families'] + right['families']
        }
        if len({x['pattern'] for x in matched}) == 1 and len({x['flags'] for x in matched}) > 1:
            kind = 'case_sensitivity_scope_overlap'
        elif not same_phase_pairs and 'legacy' in {x['phase'] for x in matched}:
            kind = 'phase_ambiguous_overlap'
        elif not same_phase_pairs:
            kind = 'cross_phase_only'
        elif len(same_phase_families) > 1:
            kind = 'cross_action_overlap'
        else:
            kind = 'likely_duplicate_overlap'
        groups.append({
            'sample_url': url, 'overlap_type': kind,
            'phases': sorted({x['phase'] for x in matched}),
            'lines': [x['line'] for x in matched],
            'rules': [{'line': x['line'], 'phase': x['phase'],
                       'pattern': x['pattern'], 'flags': x['flags'], 'action': x['action'],
                       'action_families': x['families']} for x in matched]
        })
        if candidate_cap is not None and len(groups) >= candidate_cap:
            break

    return {
        'rewrite_overlap_sampled_rules': len(rules),
        'rewrite_overlap_sampled_urls': len(samples),
        'rewrite_overlap_candidate_groups': groups,
        'rewrite_overlap_manual_review_candidates': skipped[:candidate_cap],
        'rewrite_overlap_sample_cap': sample_cap,
        'rewrite_overlap_candidate_cap': candidate_cap,
        'rewrite_overlap_sampling_mode': 'all_unique_safe_samples' if sample_cap is None else 'bounded_sample_cap',
        'rewrite_overlap_skipped_rules': len(skipped),
    }


def extract_literal_matcher_host(matcher):
    """Return a literal hostname or a conservative stable suffix from a URL matcher."""
    # Normalize escaped scheme/path slashes, but preserve escaped dots so a regex
    # wildcard dot can never be mistaken for a literal hostname label separator.
    scheme_normalized = re.sub(r'\\+/', '/', matcher)
    if '://' not in scheme_normalized:
        return None, 'no_explicit_scheme'

    authority = extract_url_authority(scheme_normalized).lstrip('^')
    authority = authority.split('@')[-1].lower().rstrip('.')

    # Literal numeric ports and regex-based optional/variable ports do not
    # make the hostname itself dynamic.
    literal_port = re.search(r':\d{1,5}$', authority)
    if literal_port:
        authority = authority[:literal_port.start()]
    else:
        port_suffixes = sorted((
            r'(?::\d+)?', r'(:\d+)?', r'(?::443)?', r'(:443)?',
            r'(?::\d{2,5})?', r'(:\d{2,5})?',
            r'\:\w+', r':\w+', r'\:\d+', r':\d+'
        ), key=len, reverse=True)
        for suffix in port_suffixes:
            if authority.endswith(suffix):
                authority = authority[:-len(suffix)]
                break
    authority = authority.rstrip('.')
    if not authority:
        return None, 'empty_authority'

    normalized_authority = normalize_regex_literals(authority)
    has_regex_meta = bool(re.search(r'[\[\]()*+?{}|\\]', normalized_authority))
    if not has_regex_meta:
        if re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+', normalized_authority):
            return normalized_authority, 'literal_host'
        return None, 'non_literal_or_invalid_host'

    # Use a sentinel for escaped dots. Only these are safe label boundaries;
    # unescaped regex dots remain wildcards and cannot establish MITM coverage.
    separator = '\x01'
    safe_authority = re.sub(r'\\+([.])', separator, authority)

    # Remove only leading regex groups that explicitly contribute a complete
    # optional/repeated subdomain label, e.g. (?:www\.)? or (?:label\.)*.
    while True:
        prefix = re.match(
            r'^\((?:\?:)?[^()]*' + re.escape(separator) + r'\)[*+?]?',
            safe_authority
        )
        if not prefix:
            break
        safe_authority = safe_authority[prefix.end():]

    suffix_pattern = (
        r'(?:^|' + re.escape(separator) + r')'
        r'((?:[a-z0-9-]+' + re.escape(separator) + r')+[a-z]{2,})$'
    )
    candidates = list(re.finditer(suffix_pattern, safe_authority, re.I))
    if candidates:
        suffix = candidates[-1].group(1).replace(separator, '.').lower().rstrip('.')
        public_suffixes = {
            'com.cn', 'net.cn', 'org.cn', 'gov.cn', 'edu.cn', 'ac.cn', 'mil.cn',
            'com.hk', 'com.tw', 'com.au', 'com.sg', 'com.my', 'com.vn', 'com.ph',
            'com.br', 'com.mx', 'com.tr', 'co.jp', 'or.jp', 'ne.jp', 'ac.jp',
            'co.uk', 'org.uk', 'ac.uk', 'co.kr', 'or.kr', 'co.in', 'co.nz',
            'co.th', 'co.id'
        }
        if len(suffix.split('.')) >= 2 and suffix not in public_suffixes:
            return suffix, 'regex_host_suffix'

    return None, 'regex_host_authority'

def host_matches_mitm(host, positive_hosts, negative_hosts, dynamic_suffix=False):
    """Match exact and wildcard MITM hostnames using Loon's * and ? syntax."""
    host = host.lower().rstrip('.')

    def matches(entry):
        entry = entry.lower().rstrip('.')
        if is_hostname_wildcard(entry):
            if fnmatch.fnmatchcase(host, entry):
                return True
            return dynamic_suffix and entry.startswith('*.') and host == entry[2:]
        return False if dynamic_suffix else host == entry
    excluded = sorted(x for x in negative_hosts if matches(x))
    covered_by = sorted(x for x in positive_hosts if matches(x))
    if excluded:
        return 'negative_excluded', covered_by, excluded
    if covered_by:
        return ('covered_by_parent_wildcard' if dynamic_suffix else 'covered'), covered_by, []
    return 'not_listed', [], []


def matcher_scheme_kind(matcher):
    normalized = normalize_regex_literals(matcher).lower()
    prefix = normalized.split('://', 1)[0]
    if 'https?' in prefix:
        return 'http_or_https'
    if 'https' in prefix:
        return 'https_only'
    if 'http' in prefix:
        return 'http_only'
    return 'unknown'


def is_ipv4_literal(host):
    return bool(re.fullmatch(r'(?:[0-9]{1,3}\.){3}[0-9]{1,3}', host))


def audit_mitm_script_coverage(rewrite_rows, script_rows, mitm_rows):
    """Correlate literal Rewrite/Script trigger hosts with MITM entries; read-only."""
    positive, negative = set(), set()
    for number, line in mitm_rows:
        match = re.match(r'^hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if not host:
                continue
            if host.startswith('-'):
                negative.add(host[1:])
            else:
                positive.add(host)

    references, ambiguous = [], []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    ambiguous.append({'source': source, 'line': number,
                                      'reason': 'unparsed_rewrite_matcher'})
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    ambiguous.append({'source': source, 'line': number,
                                      'reason': 'generic_or_unrecognized_script_trigger'})
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
            host, reason = extract_literal_matcher_host(matcher)
            if not host:
                ambiguous.append({'source': source, 'line': number,
                                  'matcher': matcher[:200], 'reason': reason})
                continue
            dynamic_suffix = reason == 'regex_host_suffix'
            scheme = matcher_scheme_kind(matcher)
            if scheme == 'http_only':
                state, covered_by, excluded_by = 'http_only_no_mitm_required', [], []
            elif is_ipv4_literal(host):
                state, covered_by, excluded_by = 'ip_literal_not_for_mitm', [], []
            else:
                state, covered_by, excluded_by = host_matches_mitm(host, positive, negative, dynamic_suffix)
                if dynamic_suffix and state == 'not_listed':
                    state = 'dynamic_unresolved'
            skip_policy = mitm_skip_match(host) if state == 'not_listed' else None
            if skip_policy:
                state = 'intentionally_skipped_pinning'
            reference = {
                'source': source, 'line': number, 'phase': phase,
                'matcher': matcher[:240], 'host': host, 'scheme': scheme,
                'host_kind': 'regex_suffix_candidate' if dynamic_suffix else ('ipv4_literal' if is_ipv4_literal(host) else 'literal'),
                'action': action if source == 'rewrite' else None, 'coverage': state,
                'mitm_entries': covered_by, 'negative_exclusions': excluded_by,
                'mitm_skip_domain': skip_policy[0] if skip_policy else None,
                'mitm_skip_reason': skip_policy[1] if skip_policy else None,
            }
            references.append(reference)
            if state == 'dynamic_unresolved':
                ambiguous.append({**reference, 'reason': 'regex_host_suffix_without_matching_wildcard'})

    missing = [x for x in references if x['coverage'] == 'not_listed']
    intentionally_skipped = [x for x in references if x['coverage'] == 'intentionally_skipped_pinning']
    excluded = [x for x in references if x['coverage'] == 'negative_excluded']
    covered = [x for x in references if x['coverage'] in {'covered', 'covered_by_parent_wildcard'}]
    http_only = [x for x in references if x['coverage'] == 'http_only_no_mitm_required']
    ip_literals = [x for x in references if x['coverage'] == 'ip_literal_not_for_mitm']
    referenced_hosts = {x['host'] for x in references}
    unreferenced = []
    for entry in sorted(positive):
        if is_hostname_wildcard(entry):
            referenced = any(fnmatch.fnmatchcase(host, entry) for host in referenced_hosts)
        else:
            referenced = any(
                host == entry or host.endswith('.' + entry) or entry.endswith('.' + host)
                for host in referenced_hosts
            )
        if not referenced:
            unreferenced.append(entry)

    return {
        'mitm_script_coverage_summary': {
            'positive_entries': len(positive),
            'negative_entries': len(negative),
            'literal_references': len(references),
            'covered_references': len(covered),
            'http_only_references': len(http_only),
            'ip_literal_references': len(ip_literals),
            'dynamic_suffix_references': sum(x['host_kind'] == 'regex_suffix_candidate' for x in references),
            'missing_rewrite_references': sum(x['source'] == 'rewrite' for x in missing),
            'missing_script_trigger_references': sum(x['source'] == 'script_trigger' for x in missing),
            'missing_mitm_references': len(missing),
            'intentionally_skipped_references': len(intentionally_skipped),
            'negative_excluded_references': len(excluded),
            'ambiguous_references': len(ambiguous),
            'ambiguous_rewrite_references': sum(x['source'] == 'rewrite' for x in ambiguous),
            'ambiguous_script_trigger_references': sum(x['source'] == 'script_trigger' for x in ambiguous),
            'unreferenced_positive_entries': len(unreferenced)
        },
        'mitm_missing_rewrite_script_coverage': missing,
        'mitm_intentionally_skipped_references': intentionally_skipped,
        'mitm_negative_excluded_rewrite_script_coverage': excluded,
        'mitm_http_only_no_mitm_references': http_only,
        'mitm_ip_literal_not_for_mitm_references': ip_literals,
        'mitm_ambiguous_rewrite_script_references': ambiguous,
        'mitm_unreferenced_positive_candidates': unreferenced,
        'mitm_literal_rewrite_script_host_references': references
    }





def audit_mitm_necessity(mitm_rows, coverage_report, rewrite_rows, script_rows):
    """Classify MITM entries by evidence strength; never infer deletion safety."""
    entries = {}
    for number, line in mitm_rows:
        match = re.match(r'^hostname\s*=\s*(.*)', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if not host:
                continue
            negative = host.startswith('-')
            key = host[1:] if negative else host
            item = entries.setdefault((negative, key), {'host': key, 'negative': negative,
                                                         'lines': [], 'references': []})
            item['lines'].append(number)

    references = coverage_report['mitm_literal_rewrite_script_host_references']
    ambiguous = coverage_report['mitm_ambiguous_rewrite_script_references']
    source_rows = rewrite_rows + script_rows
    source_text = re.sub(r'\\+([.])', r'\1', chr(10).join(line for _, line in source_rows))
    generic_script = [
        {'line': number, 'entry': line[:200]}
        for number, line in script_rows
        if re.match(r'^(?:generic|cron)\b', line, re.I)
    ]

    classified = []
    for (negative, host), item in sorted(entries.items()):
        if negative:
            item['classification'] = 'negative_exclusion'
            item['evidence'] = '显式负向 hostname；需结合业务意图核对'
            classified.append(item)
            continue

        matched = [ref for ref in references if host in ref.get('mitm_entries', [])]
        item['references'] = [
            {'source': ref['source'], 'line': ref['line'], 'host': ref['host'],
             'coverage': ref['coverage']} for ref in matched
        ]
        if matched:
            item['classification'] = 'referenced_by_literal_trigger'
            item['evidence'] = '至少一个 Rewrite/Script 业务触发器明确由该 MITM 项覆盖'
        else:
            token = re.compile(r'(?<![A-Za-z0-9_-])' + re.escape(host) +
                               r'(?![A-Za-z0-9_-])', re.I)
            mentioned = bool(token.search(source_text))
            related_ambiguous = []
            for ref in ambiguous:
                context = re.sub(r'\\+([.])', r'\1',
                                 (ref.get('matcher', '') + ' ' + ref.get('entry', '')).lower())
                wildcard_anchor = re.split(r'[*?]+', host)[-1] if is_hostname_wildcard(host) else ''
                if host in context or (wildcard_anchor and wildcard_anchor in context):
                    related_ambiguous.append(ref)
            if mentioned:
                item['classification'] = 'possible_indirect_or_embedded_reference'
                item['evidence'] = '在规则文本中出现，但未能证明是业务触发器主机（可能是脚本/CDN/响应地址）'
            elif related_ambiguous or (is_hostname_wildcard(host) and generic_script):
                item['classification'] = 'insufficient_dynamic_or_generic_evidence'
                item['evidence'] = '通配域或相关动态/通用触发器可能存在静态分析无法解析的引用'
            else:
                item['classification'] = 'no_literal_reference_candidate'
                item['evidence'] = '当前可识别的 Rewrite/Script 文本中未发现字面触发器引用；不构成可删除结论'
        classified.append(item)

    missing_classified = []
    for ref in coverage_report['mitm_missing_rewrite_script_coverage']:
        row = dict(ref)
        if ref['scheme'] == 'https_only':
            row['classification'] = 'https_literal_missing'
            row['evidence'] = 'HTTPS 字面触发器未被正向 MITM 覆盖；仍需确认 Loon 语法、证书与实际请求'
        else:
            row['classification'] = 'scheme_or_matcher_ambiguous_missing'
            row['evidence'] = '协议或 matcher 范围不够明确，不能直接判定必须补入 MITM'
        missing_classified.append(row)

    intentionally_skipped_classified = []
    for ref in coverage_report['mitm_intentionally_skipped_references']:
        row = dict(ref)
        row['classification'] = 'intentionally_skipped_pinning'
        row['evidence'] = '共享 MITM 跳过策略明确排除此域：' + str(ref.get('mitm_skip_reason') or '')
        intentionally_skipped_classified.append(row)

    counts = Counter(x['classification'] for x in classified)
    return {
        'mitm_necessity_summary': {
            'positive_entries': sum(not x['negative'] for x in classified),
            'negative_entries': sum(x['negative'] for x in classified),
            'referenced_by_literal_trigger': counts['referenced_by_literal_trigger'],
            'possible_indirect_or_embedded_reference': counts['possible_indirect_or_embedded_reference'],
            'insufficient_dynamic_or_generic_evidence': counts['insufficient_dynamic_or_generic_evidence'],
            'no_literal_reference_candidates': counts['no_literal_reference_candidate'],
            'https_literal_missing': sum(x['classification'] == 'https_literal_missing' for x in missing_classified),
            'scheme_or_matcher_ambiguous_missing': sum(x['classification'] == 'scheme_or_matcher_ambiguous_missing' for x in missing_classified),
            'intentionally_skipped_pinning_references': len(intentionally_skipped_classified),
            'generic_script_triggers': len(generic_script)
        },
        'mitm_necessity_classifications': classified,
        'mitm_missing_necessity_classifications': missing_classified,
        'mitm_intentionally_skipped_classifications': intentionally_skipped_classified,
        'mitm_generic_script_trigger_context': generic_script,
        'mitm_necessity_safety_note': '未发现字面引用不等于 MITM 冗余；本分类不建议自动删除、添加或调整任何 hostname。'
    }




def audit_duplicate_json_delete_paths(rewrite_rows):
    """Find repeated literal paths inside modern response.json.delete([...]) arrays."""
    findings = []
    for line_no, line in rewrite_rows:
        parsed = parse_rewrite(line)
        if not parsed:
            continue
        phase, matcher, action = parsed
        if phase != 'response':
            continue
        match = re.search(r'response\.json\.delete\s*\(\s*\[(.*?)\]\s*\)', action)
        if not match:
            continue
        try:
            paths = [json.loads(token) for token in re.findall(r'"(?:\\.|[^"\\])*"', match.group(1))]
        except (ValueError, TypeError):
            continue
        counts = Counter(paths)
        duplicates = [{'path': path, 'count': count}
                      for path, count in counts.items() if count > 1]
        if duplicates:
            findings.append({
                'line': line_no, 'phase': phase, 'pattern': matcher,
                'duplicate_paths': duplicates, 'paths': paths,
                'classification': 'exact_duplicate_delete_path_diagnostic'
            })
    return findings




def _url_regex_literal_prefix(pattern):
    """Return a conservative literal prefix and remaining regex expression."""
    value = re.sub(r'\\+/', '/', pattern)
    if value.startswith('^'):
        value = value[1:]
    prefix, index = [], 0
    metacharacters = set('.^$*+?[](){}|')
    literal_escapes = set(r'.\/?+-*[](){}|^$!:_=')
    while index < len(value):
        char = value[index]
        if char == '\\' and index + 1 < len(value):
            escaped = value[index + 1]
            if escaped in literal_escapes:
                prefix.append(escaped)
                index += 2
                continue
            break
        if char in metacharacters:
            break
        prefix.append(char)
        index += 1
    return ''.join(prefix), value[index:]


def _url_regex_http_variants(pattern):
    """Expand only the literal optional-s HTTP scheme used by common Loon matchers."""
    value = re.sub(r'\\+/', '/', pattern)
    if value.startswith('^https?://'):
        suffix = value[len('^https?://'):]
        return ['^http://' + suffix, '^https://' + suffix]
    return [value]



def _literal_url_prefix_with_scheme(matcher):
    """Return literal URL prefix plus supported scheme set for anchored matchers.

    Only literal http/https schemes and literal hosts are accepted. Regex syntax
    in the host is rejected so wildcard host expressions cannot prove coverage.
    """
    value = re.sub(r'\\+/', '/', matcher)
    if not value.startswith('^'):
        return None
    value = value[1:]

    if re.match(r'^https\?://', value, re.I):
        schemes = frozenset({'http', 'https'})
        value = value[len('https?://'):]
    else:
        scheme = re.match(r'^(https?)://', value, re.I)
        if not scheme:
            return None
        schemes = frozenset({scheme.group(1).lower()})
        value = value[scheme.end():]

    prefix, remainder = _url_regex_literal_prefix(value)
    authority = prefix.split('/', 1)[0]
    if (not authority or '.' not in authority
            or not re.fullmatch(r'[A-Za-z0-9._~-]+(?::[0-9]{1,5})?', authority)):
        return None
    return {
        'schemes': schemes,
        'prefix': prefix,
        'remainder': remainder,
    }



def audit_rewrite_normalized_matcher_duplicates(rewrite_rows):
    """Find exact matcher duplicates after normalizing URL slash escaping only.

    This intentionally does not unescape dots, groups, quantifiers, or any other
    regex syntax. It is a narrow equivalence check, not general regex equivalence.
    """
    groups = defaultdict(list)
    for line_no, line in rewrite_rows:
        parsed = parse_rewrite_details(line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        # Infer legacy phase only when action semantics are explicit.
        phase = infer_rewrite_phase(phase, action)
        canonical = re.sub(r'\\+/', '/', matcher)
        # Regex flags are a set, not an ordered string: /im and /mi are equivalent.
        canonical_flags = ''.join(sorted(set(flags)))
        groups[(phase, canonical, canonical_flags)].append({
            'line': line_no,
            'original_pattern': matcher,
            'original_flags': flags,
            'action': action,
        })

    findings = []
    for (phase, canonical, flags), entries in sorted(groups.items()):
        if len(entries) < 2:
            continue
        action_counts = Counter(x['action'] for x in entries)
        action_conflict = len(action_counts) > 1
        findings.append({
            'phase': phase,
            'normalized_pattern': canonical,
            'flags': flags,
            'lines': [entry['line'] for entry in entries],
            'entries': entries,
            'exact_duplicate_actions': sorted(
                action for action, count in action_counts.items() if count > 1
            ),
            'action_variants': sorted(action_counts),
            'classification': (
                'same_matcher_with_action_variants'
                if action_conflict
                else 'same_matcher_after_url_slash_and_flag_normalization'
            ),
            'deletion_candidate': False,
            'note': (
                '匹配器等价但动作不同；属于潜在动作冲突，不可按重复规则直接删除。'
                if action_conflict else
                '仅规范化 URL 斜杠转义层数和无序正则标志；不改写其他正则语法。'
            ),
        })
    return findings


def audit_rewrite_literal_prefix_coverage(rewrite_rows):
    """Find conservative same-phase Rewrite prefix coverage without deleting rules.

    A covering matcher may be a literal URL prefix or that prefix followed by
    a single unbounded wildcard tail. The narrower matcher must use a subset
    of the covering rule's HTTP/HTTPS schemes. Phase, flags, and the complete
    action expression must be identical. This is a proof only for this
    deliberately narrow matcher subset.
    """
    parsed_rules = []
    for line_no, line in rewrite_rows:
        parsed = parse_rewrite_details(line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        if set(flags) - {'i'}:
            continue

        literal = _literal_url_prefix_with_scheme(matcher)
        if not literal:
            continue
        # The narrow matcher may have any regex suffix: its fixed literal
        # prefix is enough to prove it starts inside a covering prefix.
        tail = literal['remainder']

        parsed_rules.append({
            'line': line_no,
            'phase': phase,
            'matcher': matcher,
            'flags': flags,
            'action': action,
            'schemes': literal['schemes'],
            'prefix': literal['prefix'],
            'tail': tail,
        })

    grouped_rules = defaultdict(list)
    for rule in parsed_rules:
        # Flags are directional: an /i broad matcher can cover a case-sensitive
        # narrow matcher, but the reverse is not true.
        grouped_rules[(rule['phase'], rule['action'])].append(rule)

    findings = []
    for group in grouped_rules.values():
        # Optional-slash suffixes are also prefix-covering: the matcher is
        # start-anchored and has no end anchor, so every URL beginning with
        # the same fixed prefix still matches (the slash may be consumed or omitted).
        covering_rules = [rule for rule in group if rule['tail'] in {
            '', '.*', '.*
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空、可选斜杠或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空、可选斜杠 (?:/)? 或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
, '(?:.*)', '(?:.*)
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
, '.+', '.+
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
, '(?:.+)', '(?:.+)
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
,
            '/?', '(?:/)?'
        }]
        for broad in covering_rules:
            broad_any_suffix = broad['tail'] in {
                '', '.*', '.*
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
, '(?:.*)', '(?:.*)
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
, '/?', '(?:/)?'
            }
            for narrow in group:
                if broad['line'] == narrow['line'] or broad['matcher'] == narrow['matcher']:
                    continue
                if not narrow['schemes'].issubset(broad['schemes']):
                    continue
                if 'i' in narrow['flags'] and 'i' not in broad['flags']:
                    continue

                broad_prefix = broad['prefix'].casefold() if 'i' in broad['flags'] else broad['prefix']
                narrow_prefix = narrow['prefix'].casefold() if 'i' in broad['flags'] else narrow['prefix']
                if not narrow_prefix.startswith(broad_prefix):
                    continue
                # A .+ tail requires at least one literal character beyond the
                # broad prefix; equal prefixes alone do not prove non-emptiness.
                if not broad_any_suffix and len(narrow_prefix) <= len(broad_prefix):
                    continue

                findings.append({
                    'broad_line': broad['line'],
                    'narrow_line': narrow['line'],
                    'phase': broad['phase'],
                    'flags': broad['flags'],
                    'narrow_flags': narrow['flags'],
                    'action': broad['action'],
                    'broad_pattern': broad['matcher'],
                    'narrow_pattern': narrow['matcher'],
                    'broad_literal_prefix': broad['prefix'],
                    'narrow_literal_prefix': narrow['prefix'],
                    'broad_schemes': sorted(broad['schemes']),
                    'narrow_schemes': sorted(narrow['schemes']),
                    'classification': 'same_phase_same_action_literal_prefix_coverage',
                    'deletion_candidate': False,
                    'note': '保守子集证明：宽规则为起始锚定的固定 URL 字面前缀，后缀仅为空或单一通配尾部；窄规则的协议集合和字面前缀均被覆盖。仅作覆盖诊断，不自动删除。'
                })

    return {
        'summary': {'rewrite_literal_prefix_coverage_candidates': len(findings)},
        'candidates': findings,
        'scope_note': '仅覆盖起始锚定、固定主机和路径字面前缀，宽规则后缀为空或单一 .* / .+ 通配；协议集合、阶段和完整动作必须相容。/i 仅按方向性超集处理：不区分大小写的宽规则可覆盖区分大小写的窄规则，反向不成立。其他情况均跳过，不代表不存在覆盖。'
    }

def audit_url_regex_rule_rewrite_interactions(rule_rows, rewrite_rows):
    """Compare simple URL-REGEX REJECT Rules with Rewrite URL matchers conservatively.

    Only fixed literal host/path prefixes are compared. Generic scheme prefixes,
    dynamic host expressions, and non-literal IP/hostname patterns are skipped.
    A full-shadow finding requires the Rule to cover every scheme branch and to
    have no trailing regex condition after its literal prefix. HTTP-only matches
    against an https? Rewrite are reported as partial only for the same host/path.
    """
    def url_branches(pattern):
        value = re.sub(r'\\+/', '/', pattern)
        if value.startswith('^https?://'):
            suffix = value[len('^https?://'):]
            return [('http', '^http://' + suffix), ('https', '^https://' + suffix)]
        if value.startswith('^http://'):
            return [('http', value)]
        if value.startswith('^https://'):
            return [('https', value)]
        return []

    def fixed_url_prefix(pattern):
        prefix, remainder = _url_regex_literal_prefix(pattern)
        normalized = re.sub(r'\\+/', '/', prefix)
        normalized = normalized.removeprefix('^')
        if not normalized.lower().startswith(('http://', 'https://')):
            return '', remainder
        rest = re.sub(r'^https?://', '', normalized, flags=re.I)
        authority = rest.split('/', 1)[0]
        # A usable overlap requires a literal host anchor. This excludes
        # prefixes such as ^http://, ^http://(IPv4-regex...), and ^https://m\\d.
        if not authority or '.' not in authority:
            return '', remainder
        return normalized, remainder

    rule_matchers = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*URL-REGEX\s*,\s*("(?:\\.|[^"])*"|[^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        action = match.group(2).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue
        raw = match.group(1).strip()
        pattern = raw[1:-1] if raw.startswith('"') and raw.endswith('"') else raw
        branches = []
        for scheme, variant in url_branches(pattern):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if branches:
            rule_matchers.append({
                'line': number, 'rule': line, 'pattern': pattern,
                'action': action, 'branches': branches
            })

    findings = []
    for rewrite_number, rewrite_line in rewrite_rows:
        parsed = parse_rewrite_details(rewrite_line)
        if not parsed:
            continue
        phase, matcher, flags, action = parsed
        phase = infer_rewrite_phase(phase, action)
        rewrite_branches = []
        for scheme, variant in url_branches(matcher):
            prefix, remainder = fixed_url_prefix(variant)
            if prefix:
                rewrite_branches.append({
                    'scheme': scheme, 'prefix': prefix,
                    'remainder': remainder, 'pattern': variant
                })
        if not rewrite_branches:
            continue

        for rule in rule_matchers:
            matched_branches = []
            fully_covers = True
            same_host_path_overlap = False
            for rewrite_branch in rewrite_branches:
                covered = False
                for rule_branch in rule['branches']:
                    # A Rule can cover a protocol branch only when schemes
                    # agree, its literal prefix contains the Rewrite prefix,
                    # and no regex condition remains after that prefix.
                    if (
                        rule_branch['scheme'] == rewrite_branch['scheme']
                        and rewrite_branch['prefix'].startswith(rule_branch['prefix'])
                        and not rule_branch['remainder']
                    ):
                        covered = True
                        break
                matched_branches.append(covered)
                if not covered:
                    fully_covers = False

            # Partial overlap is reported only with a concrete URL witness
            # that matches both complete regular expressions. Host-only and
            # common-scheme prefixes are insufficient (e.g. two different
            # api.weibo.cn paths must not be reported as intersecting).
            def has_overlap_witness(rule_branch, rewrite_branch):
                try:
                    rule_regex = re.compile(
                        re.sub(r'\\+/', '/', rule_branch['pattern'])
                    )
                    rewrite_regex = re.compile(
                        re.sub(r'\\+/', '/', rewrite_branch['pattern']),
                        re.I if 'i' in flags else 0
                    )
                except re.error:
                    return False
                samples = {
                    build_overlap_sample(rule_branch['pattern']),
                    build_overlap_sample(rewrite_branch['pattern']),
                }
                for sample in samples:
                    if sample and rule_regex.search(sample) and rewrite_regex.search(sample):
                        return True
                return False

            for rewrite_branch in rewrite_branches:
                for rule_branch in rule['branches']:
                    if has_overlap_witness(rule_branch, rewrite_branch):
                        same_host_path_overlap = True
                        break
                if same_host_path_overlap:
                    break

            if fully_covers or (same_host_path_overlap and not all(matched_branches)):
                findings.append({
                    'rule_line': rule['line'],
                    'rewrite_line': rewrite_number,
                    'rule': rule['rule'],
                    'rewrite': rewrite_line,
                    'rule_pattern': rule['pattern'],
                    'rewrite_pattern': matcher,
                    'rewrite_phase': phase,
                    'rewrite_flags': flags,
                    'rule_action': rule['action'],
                    'overlap_type': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    # Keep the established key for existing report consumers.
                    'overlap_kind': (
                        'fully_covered_by_rule_url_regex'
                        if fully_covers else 'partial_protocol_or_prefix_overlap'
                    ),
                    'covered_protocol_branches': matched_branches,
                    'note': (
                        '完整覆盖：固定主机/路径前缀 Rule 覆盖 Rewrite 的所有协议分支。'
                        if fully_covers else
                        '部分交集：相同主机/路径前缀仅在部分协议分支重叠，不代表 Rewrite 全部失效。'
                    )
                })

    return {
        'summary': {
            'rule_url_regex_rewrite_overlaps': len(findings),
            'rule_url_regex_rewrite_full_covers': sum(
                item['overlap_type'] == 'fully_covered_by_rule_url_regex' for item in findings
            ),
            'rule_url_regex_rewrite_partial_overlaps': sum(
                item['overlap_type'] == 'partial_protocol_or_prefix_overlap' for item in findings
            ),
        },
        'candidates': findings,
        'scope_note': (
            '只审计独立 URL-REGEX REJECT/DROP Rule。AND 复合规则、动态主机与无法提取固定主机/路径前缀的复杂表达式不在此项自动证明范围内；'
            '只有固定主机/路径前缀覆盖 Rewrite 全部协议分支时才标为 fully covered。'
        )
    }

def audit_rule_mitm_interactions(rule_rows, mitm_rows, rewrite_rows=(), script_rows=()):
    """Correlate domain REJECT rules, MITM hosts, and Rewrite/Script triggers."""
    positive, negative = set(), set()
    for _number, line in mitm_rows:
        match = re.match(r'^\s*hostname\s*=\s*(.*)$', line, re.I)
        if not match:
            continue
        for raw in match.group(1).split(','):
            host = raw.strip().lower().rstrip('.')
            if host:
                if host.startswith('-'):
                    negative.add(host[1:])
                else:
                    positive.add(host)

    triggers = []
    for source, entries in (('rewrite', rewrite_rows), ('script_trigger', script_rows)):
        for number, line in entries:
            if source == 'rewrite':
                parsed = parse_rewrite(line)
                if not parsed:
                    continue
                phase, matcher, action = parsed
            else:
                parts = line.split(None, 1)
                if len(parts) < 2 or parts[0].lower() not in {
                    'http-request', 'http-response', 'request', 'response'
                }:
                    continue
                phase = parts[0].lower()
                matcher = parts[1].split('script-path=', 1)[0].strip()
                matcher = re.sub(r'\s+(?:tag|requires-body|timeout|argument)\s*=.*$', '', matcher, flags=re.I)
                action = None
            host, reason = extract_literal_matcher_host(matcher)
            if not host or matcher_scheme_kind(matcher) == 'http_only':
                continue
            triggers.append({
                'source': source, 'line': number, 'phase': phase,
                'host': host, 'matcher': matcher[:220], 'action': action
            })

    def rule_matches_host(kind, pattern, host):
        if kind == 'DOMAIN':
            return host == pattern
        if kind == 'DOMAIN-SUFFIX':
            return host == pattern or host.endswith('.' + pattern)
        if kind == 'DOMAIN-WILDCARD':
            return fnmatch.fnmatchcase(host, pattern)
        if kind in {'IP-CIDR', 'IP-CIDR6'}:
            try:
                return ipaddress.ip_address(host) in ipaddress.ip_network(pattern, strict=False)
            except ValueError:
                return False
        return pattern in host

    findings = []
    for number, line in rule_rows:
        match = re.match(
            r'^\s*(DOMAIN|DOMAIN-SUFFIX|DOMAIN-KEYWORD|DOMAIN-WILDCARD|IP-CIDR6?)\s*,\s*([^,]+)\s*,\s*([A-Za-z0-9_-]+)',
            line, re.I
        )
        if not match:
            continue
        kind = match.group(1).upper()
        value = match.group(2).strip().lower().strip('"\'')
        action = match.group(3).upper()
        if not (action.startswith('REJECT') or action == 'DROP'):
            continue

        overlapping = []
        confidence = 'explicit'
        for entry in sorted(positive):
            if kind in {'IP-CIDR', 'IP-CIDR6'}:
                try:
                    hit = ipaddress.ip_address(entry) in ipaddress.ip_network(value, strict=False)
                except ValueError:
                    hit = False
            elif kind == 'DOMAIN':
                hit = entry == value or (entry.startswith('*.') and fnmatch.fnmatchcase(value, entry))
            elif kind == 'DOMAIN-SUFFIX':
                suffix = entry[2:] if entry.startswith('*.') else entry
                hit = suffix == value or suffix.endswith('.' + value) or value.endswith('.' + suffix)
            elif kind == 'DOMAIN-WILDCARD':
                hit = fnmatch.fnmatchcase(entry, value) or fnmatch.fnmatchcase(value, entry)
            else:
                hit = value in entry
                confidence = 'keyword_candidate'
            if hit:
                overlapping.append(entry)

        if overlapping:
            excluded = sorted(
                item for item in negative
                if any(
                    host == item or host.endswith('.' + item) or fnmatch.fnmatchcase(host, item)
                    for host in overlapping
                )
            )
            trigger_intersections = [
                trigger for trigger in triggers
                if rule_matches_host(kind, value, trigger['host'])
                and any(
                    fnmatch.fnmatchcase(trigger['host'], entry)
                    if is_hostname_wildcard(entry) else trigger['host'] == entry
                    for entry in overlapping
                )
            ]
            findings.append({
                'line': number,
                'rule': line,
                'rule_type': kind,
                'pattern': value,
                'action': action,
                'overlapping_mitm_hosts': overlapping,
                'negative_exclusions_also_present': excluded,
                'rewrite_script_trigger_intersections': trigger_intersections,
                'cross_layer_conflict_candidate': bool(trigger_intersections),
                'confidence': confidence,
                'classification': 'reject_rule_overlaps_mitm_host_and_trigger' if trigger_intersections else 'reject_rule_overlaps_mitm_host',
                'reason': '同一域名可能同时被流量 REJECT 规则拦截、MITM hostname 覆盖，并由 Rewrite/Script 触发器处理；若三层依赖同一请求，REJECT 可能使 MITM/响应处理无法到达。' if trigger_intersections else '同一域名同时出现在流量 REJECT 规则与 MITM hostname 中；需要确认是否为有意的广告端点屏蔽或历史冗余。'
            })

    return {
        'rule_mitm_interaction_summary': {
            'domain_reject_rules_overlapping_mitm': sum(x['rule_type'] not in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'ip_cidr_reject_rules_overlapping_mitm': sum(x['rule_type'] in {'IP-CIDR', 'IP-CIDR6'} for x in findings),
            'keyword_based_candidates': sum(x['confidence'] == 'keyword_candidate' for x in findings),
            'cross_layer_rewrite_script_conflicts': sum(x['cross_layer_conflict_candidate'] for x in findings)
        },
        'rule_mitm_interaction_candidates': findings,
        'rule_mitm_interaction_scope_note': '覆盖可静态识别的简单 DOMAIN/DOMAIN-SUFFIX/DOMAIN-KEYWORD/DOMAIN-WILDCARD/IP-CIDR/IP-CIDR6 REJECT 规则；复合 AND、URL-REGEX 与动态规则不据此判定。IP-CIDR 仅在 MITM hostname 和 Rewrite/Script 触发器均含可解析字面 IP 时判断。Rewrite/Script 仅采用可解析的字面 HTTPS/HTTP 主机。'
    }


def audit_deep(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    sec = parse_sections(text)
    rule = rows(sec.get('Rule', []))
    rewrite = rows(sec.get('Rewrite', []))
    script = rows(sec.get('Script', []))
    mitm = rows(sec.get('MITM', []))

    groups, broad, unknown = defaultdict(list), [], []
    scope_counts, scope_candidates = Counter(), []
    action_family_counts, action_review_candidates, unknown_action_candidates = Counter(), [], []
    for n, line in rewrite:
        parsed = parse_rewrite_details(line)
        if not parsed:
            unknown.append({'line': n, 'entry': line[:220]})
            continue
        phase, matcher, flags, action = parsed
        groups[(phase, matcher, flags)].append({'line': n, 'action': action})
        action_info = classify_rewrite_action(action)
        families = action_info['families']
        for family in families:
            action_family_counts[family] += 1
        priority = action_review_priority(families)
        if priority != 'no_special_review':
            action_review_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action,
                'action_families': families, 'operations': action_info['operations'],
                'review_priority': priority,
                'reasons': action_review_reasons(families)
            })
        if 'unknown' in families:
            unknown_action_candidates.append({
                'line': n, 'phase': phase, 'pattern': matcher, 'flags': flags, 'action': action
            })
        scope = classify_rewrite_scope(matcher)
        scope_counts[scope] += 1
        if scope != 'domain_scoped':
            scope_candidates.append({'line': n, 'phase': phase, 'pattern': matcher,
                                     'flags': flags, 'action': action, 'scope': scope})
        reasons = broad_reasons(matcher)
        if reasons:
            broad.append({'line': n, 'phase': phase, 'pattern': matcher,
                          'flags': flags, 'action': action, 'reasons': reasons, 'scope': scope})
    overlap_report = audit_rewrite_overlaps(rewrite)
    prefix_coverage_report = audit_rewrite_literal_prefix_coverage(rewrite)
    normalized_matcher_duplicates = audit_rewrite_normalized_matcher_duplicates(rewrite)
    overlap_skip_reasons = dict(sorted(Counter(
        item['reason'] for item in overlap_report['rewrite_overlap_manual_review_candidates']
    ).items()))
    duplicate_json_delete_paths = audit_duplicate_json_delete_paths(rewrite)

    duplicates, conflicts, exact_action_duplicates = [], [], []
    block_action_variant_groups, same_family_multi_operation_groups = [], []
    cross_layer_composable_groups, cross_family_conflicts, unclassified_multi_action_groups = [], [], []
    for (phase, matcher, flags), entries in sorted(groups.items()):
        action_counts = Counter(x['action'] for x in entries)
        actions = sorted(action_counts)
        families = sorted({
            family
            for entry in entries
            for family in classify_rewrite_action(entry['action'])['families']
        })
        detail = [
            {
                'line': entry['line'],
                'flags': flags,
                'action': entry['action'],
                'action_families': classify_rewrite_action(entry['action'])['families'],
                'operations': classify_rewrite_action(entry['action'])['operations']
            }
            for entry in entries
        ]
        if len(entries) > 1:
            duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'exact_duplicate_actions': sorted(
                    action for action, count in action_counts.items() if count > 1
                ),
                'action_families': families
            })
        if any(count > 1 for count in action_counts.values()):
            exact_action_duplicates.append({
                'phase': phase, 'pattern': matcher, 'flags': flags,
                'actions': sorted(action for action, count in action_counts.items() if count > 1),
                'lines': [x['line'] for x in entries]
            })
        if len(actions) > 1:
            group = {
                'phase': phase, 'pattern': matcher, 'flags': flags, 'actions': actions,
                'lines': [x['line'] for x in entries], 'entries': detail,
                'action_families': families
            }
            conflicts.append(group)
            operations = {operation for entry in detail for operation in entry['operations']}
            if families == ['block']:
                block_action_variant_groups.append({
                    **group, 'classification': 'blocking_action_variant_review'
                })
            elif families == ['response_json_rewrite']:
                same_family_multi_operation_groups.append({
                    **group, 'classification': 'same_layer_order_sensitive_review'
                })
            elif (
                families == ['header_rewrite', 'response_json_rewrite']
                and operations == {'response-body-json-jq', 'response-header-del'}
            ):
                cross_layer_composable_groups.append({
                    **group,
                    'classification': 'complementary_response_body_and_header',
                    'reason': '同一响应匹配器分别修改 JSON 正文与响应头，属于不同响应层操作；审计不将其判定为互斥冲突。'
                })
            elif len(families) > 1:
                cross_family_conflicts.append({
                    **group, 'classification': 'cross_family_conflict_review'
                })
            else:
                unclassified_multi_action_groups.append({
                    **group, 'classification': 'unclassified_multi_action_review'
                })

    positive, negative = set(), []
    for n, line in mitm:
        if re.match(r'^hostname\s*=', line, re.I):
            for value in line.split('=', 1)[1].split(','):
                host = value.strip().lower().rstrip('.')
                if host.startswith('-'):
                    negative.append({'host': host[1:], 'line': n})
                elif host:
                    positive.add(host)
    wild = sorted(x for x in positive if is_hostname_wildcard(x))
    exact = sorted(x for x in positive if not is_hostname_wildcard(x))
    overlaps = sorted(h for h in exact if any(fnmatch.fnmatchcase(h, w) for w in wild))
    apex_missing = sorted(w[2:] for w in wild
                          if w.startswith('*.') and w[2:] not in exact)

    guard_text = '\n'.join(x for _, x in rewrite + script).replace(r'\.', '.')
    literal_hosts = set(re.findall(
        r'(?<![A-Za-z0-9_-])(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?![A-Za-z0-9_-])',
        guard_text, re.I
    ))
    unreferenced = sorted(h for h in positive if not (
        any(fnmatch.fnmatchcase(ref.lower(), h) for ref in literal_hosts)
        if is_hostname_wildcard(h) else
        any(ref == h or ref.endswith('.' + h) or h.endswith('.' + ref)
            for ref in literal_hosts)
    ))

    url_counts, trigger_types = Counter(), Counter()
    no_url, generic, conditional = [], [], []
    manual_generic, scheduled = [], []
    for n, line in script:
        m = re.search(r'script-path\s*=\s*(https?://[^,\s]+)', line, re.I)
        if not m:
            m = re.search(r'''script\(\s*(["'])(https?://.*?)\1''', line, re.I)
        if m:
            url = m.group(1) if m.lastindex == 1 else m.group(2)
            url_counts[url.rstrip(',')] += 1
        else:
            no_url.append({'line': n, 'entry': line[:200]})
        t = re.match(r'^(http-request|http-response|cron|generic|request\s+if|response\s+if)\b', line, re.I)
        kind = re.sub(r'\s+', ' ', t.group(1).lower()) if t else 'unclassified'
        trigger_types[kind] += 1
        candidate = {'line': n, 'type': kind, 'entry': line[:200]}
        if kind in {'generic', 'cron'}:
            generic.append(candidate)
            if kind == 'generic':
                manual_generic.append(candidate)
            else:
                scheduled.append(candidate)
        elif kind in {'request if', 'response if'}:
            conditional.append(candidate)
    repeated = [{'url': u, 'count': c} for u, c in sorted(url_counts.items()) if c > 1]
    coverage_report = audit_mitm_script_coverage(rewrite, script, mitm)
    necessity_report = audit_mitm_necessity(mitm, coverage_report, rewrite, script)
    rule_mitm_report = audit_rule_mitm_interactions(rule, mitm, rewrite, script)
    url_regex_rule_report = audit_url_regex_rule_rewrite_interactions(rule, rewrite)

    report = {
        'plugin': str(path),
        'summary': {
            'rewrite_entries': len(rewrite),
            'rewrite_lines_scanned': len(rewrite),
            'rewrite_parsed_rules': len(rewrite) - len(unknown),
            'rewrite_unparsed': len(unknown),
            'rewrite_overlap_skip_reasons': overlap_skip_reasons,
            'rewrite_normalized_matcher_duplicate_groups': len(normalized_matcher_duplicates),
            'rewrite_broad_candidates': len(broad),
            'rewrite_scope_counts': dict(sorted(scope_counts.items())),
            'rewrite_scope_review_candidates': len(scope_candidates),
            'rewrite_duplicate_matcher_groups': len(duplicates),
            'rewrite_json_delete_duplicate_paths': len(duplicate_json_delete_paths),
            'rewrite_action_conflict_groups': len(conflicts),
            'rewrite_exact_duplicate_action_groups': len(exact_action_duplicates),
            'rewrite_block_action_variant_groups': len(block_action_variant_groups),
            'rewrite_same_family_multi_operation_groups': len(same_family_multi_operation_groups),
            'rewrite_cross_layer_composable_groups': len(cross_layer_composable_groups),
            'rewrite_cross_family_conflict_groups': len(cross_family_conflicts),
            'rewrite_unclassified_multi_action_groups': len(unclassified_multi_action_groups),
            'rewrite_action_family_counts': dict(sorted(action_family_counts.items())),
            'rewrite_action_semantic_review_candidates': len(action_review_candidates),
            'rewrite_unknown_action_candidates': len(unknown_action_candidates),
            'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'rewrite_overlap_candidate_groups': len(overlap_report['rewrite_overlap_candidate_groups']),
            'rewrite_case_sensitivity_overlap_groups': sum(
                x['overlap_type'] == 'case_sensitivity_scope_overlap'
                for x in overlap_report['rewrite_overlap_candidate_groups']
            ),
            'rewrite_overlap_manual_review_candidates': len(overlap_report['rewrite_overlap_manual_review_candidates']),
            'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['summary']['rewrite_literal_prefix_coverage_candidates'],
            'mitm_positive_unique_hosts': len(positive),
            'mitm_wildcards': len(wild),
            'mitm_exact_hosts_covered_by_wildcards': len(overlaps),
            'mitm_wildcard_apex_not_explicit': len(apex_missing),
            'mitm_without_obvious_literal_guard': len(unreferenced),
            'rule_entries': len(rule),
            **rule_mitm_report['rule_mitm_interaction_summary'],
            **url_regex_rule_report['summary'],
            'script_entries': len(script),
            'script_unique_remote_urls': len(url_counts),
            'script_urls_reused': len(repeated),
            'script_entries_without_detected_url': len(no_url),
            'script_generic_trigger_candidates': len(generic),
            'script_manual_generic_triggers': len(manual_generic),
            'script_scheduled_triggers': len(scheduled),
            'script_conditional_trigger_candidates': len(conditional),
            **coverage_report['mitm_script_coverage_summary'],
            **necessity_report['mitm_necessity_summary']
        },
        'rewrite_scan_completeness': {
            'all_rewrite_entries_enumerated': True,
            'total_entries': len(rewrite),
            'parser_success': len(rewrite) - len(unknown),
            'parser_unparsed': len(unknown),
            'overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
            'overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
            'overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
            'overlap_skip_reasons': overlap_skip_reasons,
            'sample_cap': overlap_report['rewrite_overlap_sample_cap'],
            'sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
            'note': '所有 Rewrite 条目均被枚举并执行解析/重复匹配器扫描；交叉命中采用每条安全可解析规则生成的代表性 URL 样本，不等同对任意正则交集的数学证明。'
        },
        'rewrite_normalized_matcher_duplicate_groups': normalized_matcher_duplicates,
        'rewrite_broad_candidates': broad,
        'rewrite_scope_review_candidates': scope_candidates,
        'rewrite_duplicate_matcher_groups': duplicates,
        'rewrite_json_delete_duplicate_paths': duplicate_json_delete_paths,
        'rewrite_action_conflict_groups': conflicts,
        'rewrite_exact_duplicate_action_groups': exact_action_duplicates,
        'rewrite_block_action_variant_groups': block_action_variant_groups,
        'rewrite_same_family_multi_operation_groups': same_family_multi_operation_groups,
        'rewrite_cross_layer_composable_groups': cross_layer_composable_groups,
        'rewrite_cross_family_conflict_groups': cross_family_conflicts,
        'rewrite_unclassified_multi_action_groups': unclassified_multi_action_groups,
        'rewrite_action_semantic_review_candidates': action_review_candidates,
        'rewrite_unknown_action_candidates': unknown_action_candidates,
        'rewrite_overlap_candidate_groups': overlap_report['rewrite_overlap_candidate_groups'],
        'rewrite_overlap_manual_review_candidates': overlap_report['rewrite_overlap_manual_review_candidates'],
        'rewrite_overlap_sample_cap': overlap_report['rewrite_overlap_sample_cap'],
        'rewrite_overlap_candidate_cap': overlap_report['rewrite_overlap_candidate_cap'],
        'rewrite_overlap_sampling_mode': overlap_report['rewrite_overlap_sampling_mode'],
        'rewrite_overlap_sampled_rules': overlap_report['rewrite_overlap_sampled_rules'],
        'rewrite_overlap_sampled_urls': overlap_report['rewrite_overlap_sampled_urls'],
        'rewrite_overlap_skipped_rules': overlap_report['rewrite_overlap_skipped_rules'],
        'rewrite_literal_prefix_coverage_candidates': prefix_coverage_report['candidates'],
        'rewrite_literal_prefix_coverage_scope_note': prefix_coverage_report['scope_note'],
        'rewrite_unparsed_entries': unknown,
        'rule_mitm_interaction_candidates': rule_mitm_report['rule_mitm_interaction_candidates'],
        'rule_url_regex_rewrite_candidates': url_regex_rule_report['candidates'],
        'rule_url_regex_rewrite_scope_note': url_regex_rule_report['scope_note'],
        'rule_mitm_interaction_scope_note': rule_mitm_report['rule_mitm_interaction_scope_note'],
        'mitm_wildcard_overlap_candidates': overlaps,
        'mitm_wildcard_apex_not_explicit': apex_missing,
        'mitm_without_obvious_literal_guard': unreferenced,
        'mitm_negative_exclusions': negative,
        'script_trigger_types': dict(sorted(trigger_types.items())),
        'script_repeated_remote_urls': repeated,
        'script_entries_without_detected_url': no_url,
        'script_generic_trigger_candidates': generic,
        'script_manual_generic_triggers': manual_generic,
        'script_scheduled_triggers': scheduled,
        'script_conditional_trigger_candidates': conditional,
        'mitm_missing_rewrite_script_coverage': coverage_report['mitm_missing_rewrite_script_coverage'],
        'mitm_intentionally_skipped_references': coverage_report['mitm_intentionally_skipped_references'],
        'mitm_negative_excluded_rewrite_script_coverage': coverage_report['mitm_negative_excluded_rewrite_script_coverage'],
        'mitm_http_only_no_mitm_references': coverage_report['mitm_http_only_no_mitm_references'],
        'mitm_ip_literal_not_for_mitm_references': coverage_report['mitm_ip_literal_not_for_mitm_references'],
        'mitm_ambiguous_rewrite_script_references': coverage_report['mitm_ambiguous_rewrite_script_references'],
        'mitm_unreferenced_positive_candidates': coverage_report['mitm_unreferenced_positive_candidates'],
        'mitm_literal_rewrite_script_host_references': coverage_report['mitm_literal_rewrite_script_host_references'],
        'mitm_necessity_classifications': necessity_report['mitm_necessity_classifications'],
        'mitm_missing_necessity_classifications': necessity_report['mitm_missing_necessity_classifications'],
        'mitm_intentionally_skipped_classifications': necessity_report['mitm_intentionally_skipped_classifications'],
        'mitm_generic_script_trigger_context': necessity_report['mitm_generic_script_trigger_context'],
        'mitm_necessity_safety_note': necessity_report['mitm_necessity_safety_note'],
        'safety_notes': [
            '本报告只读，不会删除、改写或禁用任何规则。',
            '宽泛正则、同匹配器多动作和未发现字面守卫均为自动诊断候选，不等于错误。',
            '同匹配器多动作可能是互斥动作、同层顺序处理或正文/响应头互补操作；分类仅用于自动化风险分层，不推断 Loon 执行顺序，也不自动删除规则。',
            'MITM 可能由复杂正则、变量或间接脚本引用；未发现字面域名不代表无用。',
            'MITM 必要性分级只区分证据强弱；未发现字面引用不等于冗余，绝不自动删除或补入 hostname。',
            '证书绑定/已知不兼容域由共享 MITM 跳过策略标记为 intentional skip，不应作为漏配直接补入。',
            '重复脚本 URL 不等于重复执行有害；需结合触发频率和 Loon 日志。',
            '静态审计无法测量真实耗电、温度或延迟，也不能替代 iPhone 真机回归。',
            '远程脚本 HEAD 失败可能是 CDN 不支持或限流，不应据此直接删除脚本。'
        ]
    }
    report['automated_diagnostics'] = build_automated_diagnostics(report)
    return report


def automated_diagnostics_handling():
    """Single source of truth for the no-user-action, fail-safe diagnostic contract."""
    return {
        'mode': 'informational_only',
        'user_action_required': False,
        'automatic_rule_changes': False,
        'uncertain_rules': 'preserve_original'
    }


def render_automated_diagnostics_handling():
    """Render the same machine-readable handling contract in the Markdown report."""
    handling = automated_diagnostics_handling()
    return [
        '',
        '## 自动诊断处理契约',
        '',
        '- 处理模式：`%s`' % handling['mode'],
        '- 是否要求用户操作：%s' % ('是' if handling['user_action_required'] else '否'),
        '- 是否允许自动修改规则：%s' % ('是' if handling['automatic_rule_changes'] else '否'),
        '- 不确定规则的处理：`%s`' % handling['uncertain_rules'],
        '- 处理原则：仅提供诊断信息；不生成用户待办、不自动修改规则；无法可靠判断时保留原规则。',
    ]


def build_automated_diagnostics(report):
    """Expose stable, user-facing diagnostic names without breaking legacy JSON consumers."""
    summary = report['summary']
    candidate_sources = {
        'rewrite_scope': 'rewrite_scope_review_candidates',
        'rewrite_action_semantics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous': 'rewrite_overlap_manual_review_candidates',
        'rewrite_literal_prefix_coverage': 'rewrite_literal_prefix_coverage_candidates',
        'rewrite_block_action_variants': 'rewrite_block_action_variant_groups',
        'rewrite_same_family_multi_operation': 'rewrite_same_family_multi_operation_groups',
        'rewrite_unclassified_multi_action': 'rewrite_unclassified_multi_action_groups'
    }
    summary_sources = {
        'rewrite_scope_diagnostics': 'rewrite_scope_review_candidates',
        'rewrite_action_semantic_diagnostics': 'rewrite_action_semantic_review_candidates',
        'rewrite_overlap_skipped_or_ambiguous_diagnostics': 'rewrite_overlap_manual_review_candidates'
    }
    return {
        'schema_version': 1,
        'summary': {
            display_key: summary.get(source_key, 0)
            for display_key, source_key in summary_sources.items()
        },
        'candidates': {
            display_key: markdown_diagnostic_item(report.get(source_key, []))
            for display_key, source_key in candidate_sources.items()
        },
        'handling': automated_diagnostics_handling(),
        'compatibility': (
            'Additive automated-diagnostics view. Legacy top-level fields and values '
            'remain unchanged for existing consumers.'
        )
    }


def markdown_diagnostic_item(value):
    """Render legacy-compatible audit data with user-facing automated-diagnostic labels."""
    if isinstance(value, list):
        return [markdown_diagnostic_item(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            display_key = 'diagnostic_priority' if key == 'review_priority' else key
            if key == 'review_priority':
                item = {
                    'high_review': 'high',
                    'medium_review': 'medium',
                    'automated_warning': 'warning',
                    'no_special_review': 'none'
                }.get(item, item)
            if key == 'classification' and isinstance(item, str):
                item = item.replace('_review', '_diagnostic')
            result[display_key] = markdown_diagnostic_item(item)
        return result
    return value


def render_markdown(report):
    labels = {
        'rewrite_entries':'Rewrite 条目','rewrite_unparsed':'未解析 Rewrite',
        'rewrite_broad_candidates':'宽泛匹配候选',
        'rewrite_duplicate_matcher_groups':'重复匹配器组',
        'rewrite_json_delete_duplicate_paths':'JSON 删除数组重复字段路径',
        'rewrite_action_conflict_groups':'同匹配器多操作组',
        'rewrite_exact_duplicate_action_groups':'同匹配器完全重复动作组',
        'rewrite_block_action_variant_groups':'同匹配器拦截动作变体组',
        'rewrite_same_family_multi_operation_groups':'同动作类别多操作自动诊断组',
        'rewrite_cross_layer_composable_groups':'响应正文与响应头互补操作组',
        'rewrite_cross_family_conflict_groups':'同匹配器跨动作类别潜在冲突组',
        'rewrite_unclassified_multi_action_groups':'未分类多动作自动诊断组',
        'rewrite_action_semantic_review_candidates':'动作语义自动诊断候选',
        'rewrite_unknown_action_candidates':'未分类动作候选',
        'rewrite_overlap_candidate_groups':'交叉命中候选组',
        'rewrite_case_sensitivity_overlap_groups':'大小写匹配范围不同的交叉命中组',
        'rewrite_overlap_manual_review_candidates':'跳过/自动诊断警告候选',
        'rewrite_literal_prefix_coverage_candidates':'同阶段同动作字面前缀覆盖候选',
        'rule_entries':'Rule 条目',
        'domain_reject_rules_overlapping_mitm':'Rule REJECT 与 MITM 主机重叠候选',
        'rule_url_regex_rewrite_overlaps':'URL-REGEX Rule 与 Rewrite 交叉命中',
        'rule_url_regex_rewrite_full_covers':'被 URL-REGEX Rule 完全覆盖的 Rewrite',
        'rule_url_regex_rewrite_partial_overlaps':'URL-REGEX Rule 与 Rewrite 部分协议/前缀交集',
        'keyword_based_candidates':'关键词型重叠候选',
        'cross_layer_rewrite_script_conflicts':'Rule + MITM + Rewrite/Script 三层交叉候选',
        'mitm_positive_unique_hosts':'MITM 正向唯一主机',
        'mitm_wildcards':'MITM 通配主机',
        'mitm_exact_hosts_covered_by_wildcards':'被通配覆盖的精确主机候选',
        'mitm_wildcard_apex_not_explicit':'未显式包含 apex 的通配域',
        'mitm_without_obvious_literal_guard':'未发现明显字面守卫的 MITM 候选',
        'script_entries':'Script 条目','script_unique_remote_urls':'唯一远程脚本 URL',
        'script_urls_reused':'被多个触发器复用的脚本 URL',
        'script_entries_without_detected_url':'未识别远程 URL 的 Script 条目',
        'script_generic_trigger_candidates':'通用/定时触发器候选（兼容汇总）',
        'script_manual_generic_triggers':'手动 Generic 触发器',
        'script_scheduled_triggers':'Cron 定时触发器',
        'literal_references':'MITM 关联字面主机引用',
        'covered_references':'MITM 已覆盖引用',
        'http_only_references':'纯 HTTP 无需 MITM 的引用',
        'ip_literal_references':'裸 IPv4 不建议加入 MITM 的引用',
        'dynamic_suffix_references':'动态主机后缀候选',
        'missing_rewrite_references':'Rewrite 未覆盖引用',
        'missing_script_trigger_references':'Script 触发器未覆盖引用',
        'missing_mitm_references':'未解释的 MITM 未覆盖引用',
        'intentionally_skipped_references':'按证书绑定策略主动跳过的引用',
        'negative_excluded_references':'被负向 MITM 排除的引用',
        'ambiguous_references':'无法静态识别的主机引用',
        'ambiguous_rewrite_references':'无法识别主机的 Rewrite',
        'ambiguous_script_trigger_references':'无法识别主机的 Script 触发器',
        'unreferenced_positive_entries':'未关联到字面触发器的 MITM 正向项候选'
    }
    lines = ['# Loon 插件深度只读审计报告', '',
             '本报告提供自动诊断线索与兼容性警告；不会要求用户人工处理，也不会自动修改任何规则。']
    lines += render_automated_diagnostics_handling()
    lines += ['', '| 检查项 | 数量 |', '|---|---:|']
    for key, label in labels.items():
        lines.append('| %s | %s |' % (label, report['summary'].get(key, 0)))
    for key, title in [
        ('rewrite_json_delete_duplicate_paths','JSON 删除数组重复字段路径诊断'),
        ('rewrite_broad_candidates','宽泛 Rewrite 候选'),
        ('rewrite_action_conflict_groups','同匹配器多操作诊断（包含互补操作，不等同真实冲突）'),
        ('rewrite_block_action_variant_groups','同匹配器拦截动作变体诊断'),
        ('rewrite_same_family_multi_operation_groups','同动作类别多操作诊断'),
        ('rewrite_cross_layer_composable_groups','响应正文与响应头互补操作'),
        ('rewrite_cross_family_conflict_groups','跨动作类别潜在冲突'),
        ('rewrite_unclassified_multi_action_groups','未分类多动作自动诊断'),
        ('rewrite_action_semantic_review_candidates','Rewrite 动作语义自动诊断候选'),
        ('rewrite_unknown_action_candidates','未分类 Rewrite 动作候选'),
        ('rewrite_overlap_candidate_groups','Rewrite 样本交叉命中候选'),
        ('rewrite_overlap_manual_review_candidates','Rewrite 交叉审计跳过/自动诊断警告候选'),
        ('rewrite_literal_prefix_coverage_candidates','Rewrite 同阶段同动作字面前缀覆盖候选'),
        ('rule_mitm_interaction_candidates','Rule REJECT / MITM / Rewrite-Script 跨层交叉候选'),
        ('rule_url_regex_rewrite_candidates','URL-REGEX Rule 与 Rewrite 逐条交叉核对'),
        ('mitm_without_obvious_literal_guard','未发现明显字面守卫的 MITM 候选'),
        ('script_repeated_remote_urls','重复使用的远程脚本 URL'),
        ('script_generic_trigger_candidates','通用/条件触发器候选'),
        ('mitm_missing_rewrite_script_coverage','未解释的 MITM 未覆盖 Rewrite/Script 触发器'),
        ('mitm_intentionally_skipped_references','按证书绑定策略主动跳过的 Rewrite/Script 触发器'),
        ('mitm_negative_excluded_rewrite_script_coverage','被负向 MITM 排除的 Rewrite/Script 触发器'),
        ('mitm_http_only_no_mitm_references','纯 HTTP 引用（无需 MITM）'),
        ('mitm_ip_literal_not_for_mitm_references','裸 IPv4 引用（不建议加入 MITM）'),
        ('mitm_ambiguous_rewrite_script_references','无法静态识别主机的 Rewrite/Script 引用'),
        ('mitm_unreferenced_positive_candidates','未关联到字面触发器的 MITM 正向项候选')
    ]:
        lines += ['', '## ' + title, '']
        values = report.get(key, [])
        lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in values[:100]] if values else ['未发现。']
        if len(values) > 100:
            lines.append('其余 %d 项见 JSON 报告。' % (len(values) - 100))
    lines += ['', '## Rewrite 交叉命中审计说明', '',
              '本节基于有限代表性 URL 样本；不是正则交集的数学证明。仅对受限安全子集执行匹配，复杂表达式跳过并记录为自动诊断警告，不要求用户人工处理。请求与响应阶段分开标记；同 URL 命中不代表 Loon 执行顺序或真实冲突。', '',
              '| 指标 | 数量 |', '|---|---:|',
              '| 可采样规则 | %s |' % report['rewrite_overlap_sampled_rules'],
              '| 唯一样本 URL | %s |' % report['rewrite_overlap_sampled_urls'],
              '| 命中候选组 | %s |' % report['summary']['rewrite_overlap_candidate_groups'],
              '| 跳过/自动诊断警告规则 | %s |' % report['rewrite_overlap_skipped_rules']]
    lines += ['', '## Rewrite 动作语义分类', '',
              '| 动作类别 | 条目数 |', '|---|---:|']
    for family, count in report['summary']['rewrite_action_family_counts'].items():
        lines.append('| %s | %s |' % (family, count))
    lines += ['', '## Rewrite 匹配范围分类', '',
              '| 分类 | 数量 |', '|---|---:|']
    for scope, count in report['summary']['rewrite_scope_counts'].items():
        lines.append('| %s | %s |' % (scope, count))
    lines += ['', '## Rewrite 匹配范围自动诊断候选（前 100 项）', '']
    candidates = report['rewrite_scope_review_candidates']
    lines += ['- ' + json.dumps(markdown_diagnostic_item(x), ensure_ascii=False) for x in candidates[:100]] if candidates else ['未发现匹配范围自动诊断候选。']
    if len(candidates) > 100:
        lines.append('其余 %d 项见 JSON 报告。' % (len(candidates) - 100))
    lines += ['', '## 安全边界', ''] + ['- ' + x for x in report['safety_notes']]
    return '\n'.join(lines) + '\n'


def main():
    p = argparse.ArgumentParser(description='Read-only deep Loon plugin audit')
    p.add_argument('plugin')
    p.add_argument('--json', dest='json_path')
    p.add_argument('--markdown')
    p.add_argument('--summary-only', action='store_true')
    a = p.parse_args()
    report = audit_deep(a.plugin)
    if a.json_path:
        Path(a.json_path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if a.markdown:
        Path(a.markdown).write_text(render_markdown(report), encoding='utf-8')
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2) if a.summary_only
          else render_markdown(report))


if __name__ == '__main__':
    main()
