#!/usr/bin/env python3
"""Conservative source-priority reconciliation for Loon Rewrite request blockers."""
import re


def _normalize_pattern(pattern):
    return re.sub(r'\\+/', '/', pattern)


def _is_reject_action(action):
    return bool(re.match(r'^reject(?:[-_(]|$)', action.strip(), re.I))


def _parse_request_reject(line):
    value = line.strip()
    modern = re.match(r'^request\s+if\s+\$\{url\}\s*~=?\s*/', value, re.I)
    if modern:
        start, escaped, close = modern.end(), False, None
        for index in range(start, len(value)):
            char = value[index]
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '/':
                close = index
                break
        if close is None:
            return None
        flag_match = re.match(r'([A-Za-z]*)', value[close + 1:])
        flags = flag_match.group(1).lower() if flag_match else ''
        suffix = value[close + 1 + len(flags):]
        action_match = re.match(r'\s+then\s+(.+)$', suffix, re.I)
        if not action_match or not _is_reject_action(action_match.group(1)):
            return None
        return {
            'pattern': value[start:close], 'flags': flags, 'modern': True,
            'start': start, 'close': close,
        }

    parts = value.split(None, 1)
    if len(parts) != 2 or not _is_reject_action(parts[1]):
        return None
    matcher = parts[0]
    if not matcher.startswith('^'):
        return None
    return {'pattern': matcher, 'flags': '', 'modern': False,
            'start': 0, 'close': len(matcher)}


def _is_owned_by_specialized_splash_optimizer(pattern):
    """Leave PDD/Qunar splash inventories intact for their dedicated canonicalizer."""
    value = _normalize_pattern(pattern).lower().replace(r"\.", ".")
    return (
        "api.(pinduoduo|yangkeduo).com/api/cappuccino/splash" in value
        or "api.pinduoduo.com/api/cappuccino/splash" in value
        or "api.yangkeduo.com/api/cappuccino/splash" in value
        or "homefront.qunar.com/front/splash/ad" in value
    )

def _make_sample(pattern):
    value = _normalize_pattern(pattern).removeprefix('^').removesuffix('$')
    value = re.sub(r'https\??://', 'https://', value, flags=re.I)
    for _ in range(4):
        updated = re.sub(r'\((?:\?:)?([^()|]+)(?:\|[^()]*)+\)',
                         lambda match: match.group(1), value)
        if updated == value:
            break
        value = updated
    value = re.sub(r'\\[dD]', '1', value)
    value = re.sub(r'\\[wW]', 'a', value)
    value = re.sub(r'\\[sS]', '-', value)
    value = re.sub(r'\[[^]]+\][*+?]?', 'x', value)
    value = re.sub(r'\\([./?+*{}()|])', r'\1', value)
    value = re.sub(r'\.\*|\.\+', 'sample', value)
    value = re.sub(r'\{[0-9]+(?:,[0-9]*)?\}', '', value)
    value = re.sub(r'[*+?]', '', value)
    value = value.replace('(?:', '(').replace('(', '').replace(')', '').replace('|', '')
    if (not value.startswith(('http://', 'https://')) or len(value) > 320
            or any(char in value for char in '\r\n\t ')):
        return None
    return value


def _host_bucket(url):
    host = url.split('://', 1)[1].split('/', 1)[0].split(':', 1)[0].lower()
    labels = host.split('.')
    if (len(labels) >= 3 and labels[-1] in {'cn', 'uk', 'au', 'jp'}
            and labels[-2] in {'com', 'net', 'org', 'gov', 'edu', 'ac'}):
        return '.'.join(labels[-3:])
    return '.'.join(labels[-2:]) if len(labels) >= 2 else host


def _compile(details):
    pattern = details['pattern']
    if (not pattern.startswith('^') or len(pattern) > 240
            or set(details['flags']) - {'i'}
            or re.search(r'\\[1-9]|\\k<|\(\?[=!<]', pattern)
            or re.search(r'\([^)]*[+*][^)]*\)[+*{]', pattern)
            or re.search(r'\([^)]*\|[^)]*\)[+*{]', pattern)
            or len(re.findall(r'(?<!\\)[*+{]', pattern)) > 8
            or pattern.count('|') > 8):
        return None
    try:
        return re.compile(_normalize_pattern(pattern),
                          re.I if 'i' in details['flags'] else 0)
    except re.error:
        return None


def _format_line(line, details, pattern):
    pattern = pattern.replace('/', r'\/')
    value = line.strip()
    if details['modern']:
        return value[:details['start']] + pattern + value[details['close']:]
    return pattern + value[details['close']:]


def apply_independent_rewrite_priority(feeds):
    """Subtract higher-priority independent request REJECT scopes from the base feed.

    Fully identical matchers are removed from base. Partial overlaps are narrowed
    with negative lookaheads, preserving all other base URL/protocol coverage.
    Response edits, conditional requests, and unsupported regex shapes are untouched.
    """
    base = next((feed for feed in feeds if feed[0] == 'base'), None)
    if base is None:
        return feeds, [], 0

    higher = []
    for source, priority, rows in feeds:
        if source == 'base' or priority >= base[1]:
            continue
        for index, line in enumerate(rows):
            details = _parse_request_reject(line)
            if (not details
                    or _is_owned_by_specialized_splash_optimizer(details['pattern'])):
                continue
            regex = _compile(details)
            sample = _make_sample(details['pattern']) if regex else None
            if regex and sample:
                higher.append({
                    'source': source, 'priority': priority, 'index': index,
                    'line': line, 'details': details, 'regex': regex,
                    'sample': sample, 'bucket': _host_bucket(sample),
                })

    output, exclusions, changed = [], [], 0
    for index, line in enumerate(base[2]):
        details = _parse_request_reject(line)
        if (not details
                or _is_owned_by_specialized_splash_optimizer(details['pattern'])):
            output.append(line)
            continue
        regex = _compile(details)
        sample = _make_sample(details['pattern']) if regex else None
        if not regex or not sample:
            output.append(line)
            continue

        bucket = _host_bucket(sample)
        overlaps = []
        for candidate in higher:
            if candidate['bucket'] != bucket:
                continue
            if any(regex.search(url) and candidate['regex'].search(url)
                   for url in (sample, candidate['sample'])):
                overlaps.append(candidate)
        if not overlaps:
            output.append(line)
            continue

        same = [
            candidate for candidate in overlaps
            if _normalize_pattern(candidate['details']['pattern']).removeprefix('^')
               == _normalize_pattern(details['pattern']).removeprefix('^')
            and not ('i' in details['flags'] and 'i' not in candidate['details']['flags'])
        ]
        if same:
            residual = None
            status = 'excluded_fully_covered_by_independent_source'
            coverage_kind = 'same_matcher_higher_priority_source'
        else:
            guards = []
            for candidate in overlaps:
                body = _normalize_pattern(candidate['details']['pattern']).removeprefix('^')
                if 'i' in candidate['details']['flags']:
                    body = '(?i:' + body + ')'
                guards.append('(?!' + body + ')')
            base_body = _normalize_pattern(details['pattern']).removeprefix('^')
            if len(guards) > 8:
                output.append(line)
                continue
            narrowed = '^' + ''.join(guards) + '(?:' + base_body + ')'
            if len(narrowed) > 512:
                output.append(line)
                continue
            residual = _format_line(line, details, narrowed)
            if residual == line:
                output.append(line)
                continue
            output.append(residual)
            status = 'excluded_overlapping_scope_by_independent_source'
            coverage_kind = 'base_matcher_narrowed_around_independent_paths'

        exclusions.append({
            'status': status, 'coverage_kind': coverage_kind,
            'source': 'base', 'priority': base[1],
            'source_entry_index': index, 'source_raw_line': line,
            'input_line': line, 'residual_output_line': residual,
            'covered_by': [candidate['line'] for candidate in overlaps],
            'covered_by_sources': [
                {'source': candidate['source'], 'priority': candidate['priority'],
                 'source_entry_index': candidate['index'], 'input_line': candidate['line']}
                for candidate in overlaps
            ],
            'reason': (
                'Independent App source has higher priority than R-Store base; '
                'remove only the overlapping base URL scope and retain the independent source.'
            ),
            'transform_stage': 'merge_independent_source_priority',
        })
        changed += 1

    base[2][:] = output
    return feeds, exclusions, changed
