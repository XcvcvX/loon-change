#!/usr/bin/env python3
"""Conservative source-priority reconciliation for Loon Rewrite request blockers."""
import re


def _normalize_pattern(pattern):
    value = re.sub(r'\\+/', '/', pattern)
    # Some converted Loon feeds encode a literal dot as two backslashes plus
    # can contain more than two backslashes, not just the common doubled form.
    # Normalize any repeated backslash run before a literal dot; converted feeds
    return re.sub(r'\\{2,}\.', lambda _match: r'\.', value)


def _is_reject_action(action):
    return bool(re.match(r'^reject(?:[-_(]|$)', action.strip(), re.I))


def _parse_request_reject(line):
    value = line.strip()
    modern = re.match(r'^request\s+if\s+\$\{url\}\s*~=?\s*/', value, re.I)
    if modern:
        start, close, flags, action_match = modern.end(), None, '', None
        # Loon feeds may serialize path separators with doubled backslashes.
        # Do not mistake those internal slashes for the regex delimiter: the
        # closing delimiter is the slash whose remaining suffix is a valid
        # flags + "then reject..." clause.
        for index in range(start, len(value)):
            if value[index] != '/':
                continue
            flag_match = re.match(r'([A-Za-z]*)', value[index + 1:])
            candidate_flags = flag_match.group(1).lower() if flag_match else ''
            suffix = value[index + 1 + len(candidate_flags):]
            candidate_action = re.match(r'\s+then\s+(.+)        return {
            'pattern': value[start:close], 'flags': flags, 'modern': True,
            'action': action_match.group(1).strip(),
            'start': start, 'close': close,
        }

    parts = value.split(None, 1)
    if len(parts) != 2 or not _is_reject_action(parts[1]):
        return None
    matcher = parts[0]
    if not matcher.startswith('^'):
        return None
    return {'pattern': matcher, 'flags': '', 'modern': False,
            'action': parts[1].strip(), 'start': 0, 'close': len(matcher)}


def _is_owned_by_specialized_splash_optimizer(pattern):
    """Leave dedicated PDD/Qunar/QQ Music inventories to their canonicalizers."""
    value = _normalize_pattern(pattern).lower().replace(r"\.", ".")
    pdd_cappuccino = (
        "cappuccino/splash" in value
        and ("pinduoduo" in value or "yangkeduo" in value)
        and "api." in value
    )
    # The downstream cross-app trigger optimizer owns this exact three-row
    # mrk inventory; do not consume its inputs before canonical consolidation.
    pdd_mrk = (
        "pinduoduo.com" in value
        and (
            "/mrk_" in value
            or "/mrk/" in value
            or "/marketing_api/" in value
        )
    )
    qunar_splash = "homefront.qunar.com/front/splash/ad" in value
    qqmusic_splash = "music/common/upload/t_splash_info/" in value
    return pdd_cappuccino or pdd_mrk or qunar_splash or qqmusic_splash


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


def _first_alternation_group(pattern):
    stack = []
    escaped = False
    in_class = False
    for index, char in enumerate(pattern):
        if escaped:
            escaped = False
            continue
        if char == '\\':
            escaped = True
            continue
        if in_class:
            if char == ']':
                in_class = False
            continue
        if char == '[':
            in_class = True
            continue
        if char == '(':
            stack.append({'start': index, 'pipes': []})
            continue
        if char == '|':
            if stack:
                stack[-1]['pipes'].append(index)
            else:
                return 'unsupported'
            continue
        if char == ')' and stack:
            group = stack.pop()
            if not group['pipes']:
                continue
            start = group['start']
            close = index
            if pattern.startswith('(?:', start):
                body_start = start + 3
            elif pattern.startswith('(?', start):
                return 'unsupported'
            else:
                body_start = start + 1
            if close + 1 < len(pattern) and pattern[close + 1] in '?*+{':
                return 'unsupported'
            starts = [body_start] + [position + 1 for position in group['pipes']]
            ends = group['pipes'] + [close]
            branches = [
                pattern[starts[i]:ends[i]]
                for i in range(len(starts))
            ]
            return start, close, branches
    return None


def _expand_alternations(pattern, cap=64):
    pending = [pattern]
    expanded = []
    while pending:
        current = pending.pop()
        found = _first_alternation_group(current)
        if found == 'unsupported':
            return []
        if found is None:
            expanded.append(current)
            continue
        start, close, branches = found
        if len(pending) + len(expanded) + len(branches) > cap:
            return []
        for branch in branches:
            pending.append(current[:start] + branch + current[close + 1:])
    return expanded


def _sample_variants(pattern):
    variants = _expand_alternations(pattern)
    if not variants:
        return []
    samples = []
    for variant in variants:
        sample = _make_sample(variant)
        if not sample:
            continue
        samples.append(sample)
        normalized = _normalize_pattern(variant)
        if re.match(r'^\^?https\?://', normalized, re.I):
            samples.append(sample.replace('https://', 'http://', 1))
    return list(dict.fromkeys(samples))


def _is_fixed_matcher(pattern):
    """Full coverage may be asserted only for fixed literal URL scopes."""
    value = _normalize_pattern(pattern)
    value = re.sub(r'^\^', '', value)
    value = re.sub(r'^https\?://', '', value, flags=re.I)
    return not (
        re.search(r'\\[dDwWsS]', value)
        or re.search(r'(?<!\\)\[[^]]+\]', value)
        or re.search(r'(?<!\\)(?:\\\\)*\.', value)
        or re.search(r'(?<!\\)[*+{?]', value)
    )


def _matcher_record(source, priority, index, line, details):
    regex = _compile(details)
    samples = _sample_variants(details['pattern']) if regex else []
    if not regex or not samples:
        return None
    return {
        'source': source,
        'priority': priority,
        'index': index,
        'line': line,
        'details': details,
        'regex': regex,
        'samples': samples,
        'buckets': {_host_bucket(sample) for sample in samples},
    }


def _matchers_intersect(lower, higher):
    if not (lower['buckets'] & higher['buckets']):
        return False
    witnesses = list(dict.fromkeys(lower['samples'] + higher['samples']))
    for url in witnesses:
        try:
            if lower['regex'].search(url) and higher['regex'].search(url):
                return True
        except (re.error, RecursionError):
            continue
    return False


def _higher_sources_fully_cover(lower, higher_sources):
    if not _is_fixed_matcher(lower['details']['pattern']):
        return False
    for url in lower['samples']:
        if not any(candidate['regex'].search(url) for candidate in higher_sources):
            return False
    if 'i' in lower['details']['flags'] and not all(
            'i' in candidate['details']['flags']
            for candidate in higher_sources
            if any(candidate['regex'].search(url) for url in lower['samples'])):
        return False
    return True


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


def _literal_url_prefix(pattern):
    """Return a provable literal URL prefix; regex syntax ends the fixed prefix."""
    value = _normalize_pattern(pattern)
    if not value.startswith('^'):
        return None
    body = value[1:]
    scheme = None
    for candidate in ('https?://', 'https://', 'http://'):
        if body.lower().startswith(candidate):
            scheme = candidate
            body = body[len(candidate):]
            break
    if scheme is None:
        return None
    prefix, index = [], 0
    while index < len(body):
        char = body[index]
        if char == '\\':
            if index + 1 >= len(body):
                break
            escaped = body[index + 1]
            if escaped not in './-_:?&=%+#':
                break
            prefix.append(escaped)
            index += 2
        elif char.isalnum() or char in ':/?&=%_+-#':
            prefix.append(char)
            index += 1
        else:
            break
    return {
        'scheme': scheme, 'prefix': ''.join(prefix),
        'complete': index == len(body), 'normalized_pattern': value,
    }


def _literal_prefix_covers(cover, candidate):
    if not cover or not candidate or not cover['complete']:
        return False
    if cover['scheme'] != 'https?://' and cover['scheme'] != candidate['scheme']:
        return False
    return len(cover['prefix']) < len(candidate['prefix']) and candidate['prefix'].startswith(cover['prefix'])


def _deduplicate_same_source_prefix_rows(feeds):
    """Remove same-action literal-prefix subsets within one source feed only."""
    updated, exclusions, changed = [], [], 0
    for source, priority, rows in feeds:
        output, records = list(rows), []
        for index, line in enumerate(rows):
            if line is None:
                continue
            details = _parse_request_reject(line)
            if not details or _is_owned_by_specialized_splash_optimizer(details['pattern']):
                continue
            prefix = _literal_url_prefix(details['pattern'])
            if prefix:
                records.append({'index': index, 'line': line, 'details': details, 'prefix': prefix})
        for candidate in records:
            details, covers = candidate['details'], []
            for cover in records:
                if cover['index'] == candidate['index']:
                    continue
                if cover['details']['action'].strip().lower() != details['action'].strip().lower():
                    continue
                if 'i' not in cover['details']['flags'] and 'i' in details['flags']:
                    continue
                same_pattern = cover['prefix']['normalized_pattern'] == candidate['prefix']['normalized_pattern']
                if same_pattern:
                    if cover['index'] < candidate['index']:
                        covers.append(cover)
                elif _literal_prefix_covers(cover['prefix'], candidate['prefix']):
                    covers.append(cover)
            if not covers:
                continue
            cover = max(covers, key=lambda item: (len(item['prefix']['prefix']), -item['index']))
            output[candidate['index']] = None
            exclusions.append({
                'status': 'excluded_fully_covered_by_same_source_rule',
                'coverage_kind': 'same_source_literal_url_prefix_same_action',
                'source': source, 'priority': priority,
                'source_entry_index': candidate['index'],
                'source_raw_line': candidate['line'],
                'input_line': candidate['line'], 'residual_output_line': None,
                'covered_by': [cover['line']],
                'covered_by_sources': [{
                    'source': source, 'priority': priority,
                    'source_entry_index': cover['index'], 'input_line': cover['line'],
                }],
                'reason': 'A broader literal URL-prefix Rewrite in the same source has the identical request rejection action and fully covers this row.',
                'transform_stage': 'merge_same_source_rewrite_prefix_dedup',
            })
            changed += 1
        updated.append((source, priority, output))
    return updated, exclusions, changed


def apply_independent_rewrite_priority(feeds):
    """Apply full source-tier priority and action-aware same-source prefix dedup."""
    app_sources = {'amap', 'zmjapp', 'qxapp', 'aoomee', 'thelong'}
    targets_set = app_sources | {'base', 'block', 'zmjgen', 'myblockads', 'alipayadblock'}
    working, exclusions, changed = _deduplicate_same_source_prefix_rows([
        (source, priority, list(rows)) for source, priority, rows in feeds
    ])
    targets = sorted(
        [i for i, feed in enumerate(working) if feed[0] in targets_set],
        key=lambda i: working[i][1],
    )
    for target_index in targets:
        lower_source, lower_priority, lower_rows = working[target_index]
        higher_rows = []
        for source, priority, rows in working:
            if source not in targets_set or priority >= lower_priority:
                continue
            for index, line in enumerate(rows):
                if line is None:
                    continue
                details = _parse_request_reject(line)
                if not details or _is_owned_by_specialized_splash_optimizer(details['pattern']):
                    continue
                record = _matcher_record(source, priority, index, line, details)
                if record:
                    higher_rows.append(record)

        output = list(lower_rows)
        for index, line in enumerate(lower_rows):
            if line is None:
                continue
            details = _parse_request_reject(line)
            if not details or _is_owned_by_specialized_splash_optimizer(details['pattern']):
                continue
            lower = _matcher_record(lower_source, lower_priority, index, line, details)
            if not lower:
                continue
            exact_covers = [
                item for item in higher_rows
                if _normalize_pattern(item['details']['pattern'])
                == _normalize_pattern(details['pattern'])
                and item['details']['flags'] == details['flags']
                and item['details']['action'].strip().lower()
                == details['action'].strip().lower()
            ]
            # An exact same-action higher-priority duplicate is retained in the
            # feed for provenance merging; it must suppress other intersecting
            # matchers from creating an unnecessary negative-lookahead residual.
            overlaps = [] if exact_covers else [
                item for item in higher_rows
                if _matchers_intersect(lower, item)
                and (
                    item['source'] in app_sources
                    or item['details']['action'].strip().lower()
                    == details['action'].strip().lower()
                )
            ]
            if not overlaps:
                continue
            if _higher_sources_fully_cover(lower, overlaps):
                residual = None
                output[index] = None
                if lower_source == 'base':
                    status = 'excluded_fully_covered_by_independent_source'
                elif all(item['source'] in app_sources for item in overlaps):
                    status = 'excluded_fully_covered_by_higher_priority_app_source'
                else:
                    status = 'excluded_fully_covered_by_higher_priority_source'
                coverage_kind = 'higher_priority_source_covers_all_fixed_url_branches'
            else:
                guards = []
                for item in overlaps:
                    body = _normalize_pattern(item['details']['pattern']).removeprefix('^')
                    if 'i' in item['details']['flags']:
                        body = '(?i:' + body + ')'
                    guard = '(?!' + body + ')'
                    if guard not in guards:
                        guards.append(guard)
                base_body = _normalize_pattern(details['pattern']).removeprefix('^')
                if len(guards) > 8:
                    continue
                narrowed = '^' + ''.join(guards) + '(?:' + base_body + ')'
                if len(narrowed) > 512:
                    continue
                residual = _format_line(line, details, narrowed)
                if residual == line:
                    continue
                output[index] = residual
                if lower_source == 'base':
                    status = 'excluded_overlapping_scope_by_independent_source'
                elif all(item['source'] in app_sources for item in overlaps):
                    status = 'excluded_overlapping_scope_by_higher_priority_app_source'
                else:
                    status = 'excluded_overlapping_scope_by_higher_priority_source'
                coverage_kind = 'lower_priority_matcher_narrowed_around_higher_priority_urls'
            exclusions.append({
                'status': status, 'coverage_kind': coverage_kind,
                'source': lower_source, 'priority': lower_priority,
                'source_entry_index': index, 'source_raw_line': line,
                'input_line': line, 'residual_output_line': residual,
                'covered_by': [item['line'] for item in overlaps],
                'covered_by_sources': [{
                    'source': item['source'], 'priority': item['priority'],
                    'source_entry_index': item['index'], 'input_line': item['line'],
                } for item in overlaps],
                'reason': 'A higher-priority source owns the overlapping request-REJECT URL scope. Fully covered fixed scopes are removed; partial overlaps are narrowed so non-overlapping URL/protocol coverage remains.',
                'transform_stage': 'merge_source_priority',
            })
            changed += 1
        working[target_index] = (lower_source, lower_priority, output)
    return working, exclusions, changed



, suffix, re.I)
            if candidate_action and _is_reject_action(candidate_action.group(1)):
                close, flags, action_match = index, candidate_flags, candidate_action
                break
        if close is None:
            return None
        return {
            'pattern': value[start:close], 'flags': flags, 'modern': True,
            'action': action_match.group(1).strip(),
            'start': start, 'close': close,
        }

    parts = value.split(None, 1)
    if len(parts) != 2 or not _is_reject_action(parts[1]):
        return None
    matcher = parts[0]
    if not matcher.startswith('^'):
        return None
    return {'pattern': matcher, 'flags': '', 'modern': False,
            'action': parts[1].strip(), 'start': 0, 'close': len(matcher)}


def _is_owned_by_specialized_splash_optimizer(pattern):
    """Leave dedicated PDD/Qunar/QQ Music inventories to their canonicalizers."""
    value = _normalize_pattern(pattern).lower().replace(r"\.", ".")
    pdd_cappuccino = (
        "cappuccino/splash" in value
        and ("pinduoduo" in value or "yangkeduo" in value)
        and "api." in value
    )
    # The downstream cross-app trigger optimizer owns this exact three-row
    # mrk inventory; do not consume its inputs before canonical consolidation.
    pdd_mrk = (
        "pinduoduo.com" in value
        and (
            "/mrk_" in value
            or "/mrk/" in value
            or "/marketing_api/" in value
        )
    )
    qunar_splash = "homefront.qunar.com/front/splash/ad" in value
    qqmusic_splash = "music/common/upload/t_splash_info/" in value
    return pdd_cappuccino or pdd_mrk or qunar_splash or qqmusic_splash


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


def _first_alternation_group(pattern):
    stack = []
    escaped = False
    in_class = False
    for index, char in enumerate(pattern):
        if escaped:
            escaped = False
            continue
        if char == '\\':
            escaped = True
            continue
        if in_class:
            if char == ']':
                in_class = False
            continue
        if char == '[':
            in_class = True
            continue
        if char == '(':
            stack.append({'start': index, 'pipes': []})
            continue
        if char == '|':
            if stack:
                stack[-1]['pipes'].append(index)
            else:
                return 'unsupported'
            continue
        if char == ')' and stack:
            group = stack.pop()
            if not group['pipes']:
                continue
            start = group['start']
            close = index
            if pattern.startswith('(?:', start):
                body_start = start + 3
            elif pattern.startswith('(?', start):
                return 'unsupported'
            else:
                body_start = start + 1
            if close + 1 < len(pattern) and pattern[close + 1] in '?*+{':
                return 'unsupported'
            starts = [body_start] + [position + 1 for position in group['pipes']]
            ends = group['pipes'] + [close]
            branches = [
                pattern[starts[i]:ends[i]]
                for i in range(len(starts))
            ]
            return start, close, branches
    return None


def _expand_alternations(pattern, cap=64):
    pending = [pattern]
    expanded = []
    while pending:
        current = pending.pop()
        found = _first_alternation_group(current)
        if found == 'unsupported':
            return []
        if found is None:
            expanded.append(current)
            continue
        start, close, branches = found
        if len(pending) + len(expanded) + len(branches) > cap:
            return []
        for branch in branches:
            pending.append(current[:start] + branch + current[close + 1:])
    return expanded


def _sample_variants(pattern):
    variants = _expand_alternations(pattern)
    if not variants:
        return []
    samples = []
    for variant in variants:
        sample = _make_sample(variant)
        if not sample:
            continue
        samples.append(sample)
        normalized = _normalize_pattern(variant)
        if re.match(r'^\^?https\?://', normalized, re.I):
            samples.append(sample.replace('https://', 'http://', 1))
    return list(dict.fromkeys(samples))


def _is_fixed_matcher(pattern):
    """Full coverage may be asserted only for fixed literal URL scopes."""
    value = _normalize_pattern(pattern)
    value = re.sub(r'^\^', '', value)
    value = re.sub(r'^https\?://', '', value, flags=re.I)
    return not (
        re.search(r'\\[dDwWsS]', value)
        or re.search(r'(?<!\\)\[[^]]+\]', value)
        or re.search(r'(?<!\\)(?:\\\\)*\.', value)
        or re.search(r'(?<!\\)[*+{?]', value)
    )


def _matcher_record(source, priority, index, line, details):
    regex = _compile(details)
    samples = _sample_variants(details['pattern']) if regex else []
    if not regex or not samples:
        return None
    return {
        'source': source,
        'priority': priority,
        'index': index,
        'line': line,
        'details': details,
        'regex': regex,
        'samples': samples,
        'buckets': {_host_bucket(sample) for sample in samples},
    }


def _matchers_intersect(lower, higher):
    if not (lower['buckets'] & higher['buckets']):
        return False
    witnesses = list(dict.fromkeys(lower['samples'] + higher['samples']))
    for url in witnesses:
        try:
            if lower['regex'].search(url) and higher['regex'].search(url):
                return True
        except (re.error, RecursionError):
            continue
    return False


def _higher_sources_fully_cover(lower, higher_sources):
    if not _is_fixed_matcher(lower['details']['pattern']):
        return False
    for url in lower['samples']:
        if not any(candidate['regex'].search(url) for candidate in higher_sources):
            return False
    if 'i' in lower['details']['flags'] and not all(
            'i' in candidate['details']['flags']
            for candidate in higher_sources
            if any(candidate['regex'].search(url) for url in lower['samples'])):
        return False
    return True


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


def _literal_url_prefix(pattern):
    """Return a provable literal URL prefix; regex syntax ends the fixed prefix."""
    value = _normalize_pattern(pattern)
    if not value.startswith('^'):
        return None
    body = value[1:]
    scheme = None
    for candidate in ('https?://', 'https://', 'http://'):
        if body.lower().startswith(candidate):
            scheme = candidate
            body = body[len(candidate):]
            break
    if scheme is None:
        return None
    prefix, index = [], 0
    while index < len(body):
        char = body[index]
        if char == '\\':
            if index + 1 >= len(body):
                break
            escaped = body[index + 1]
            if escaped not in './-_:?&=%+#':
                break
            prefix.append(escaped)
            index += 2
        elif char.isalnum() or char in ':/?&=%_+-#':
            prefix.append(char)
            index += 1
        else:
            break
    return {
        'scheme': scheme, 'prefix': ''.join(prefix),
        'complete': index == len(body), 'normalized_pattern': value,
    }


def _literal_prefix_covers(cover, candidate):
    if not cover or not candidate or not cover['complete']:
        return False
    if cover['scheme'] != 'https?://' and cover['scheme'] != candidate['scheme']:
        return False
    return len(cover['prefix']) < len(candidate['prefix']) and candidate['prefix'].startswith(cover['prefix'])


def _deduplicate_same_source_prefix_rows(feeds):
    """Remove same-action literal-prefix subsets within one source feed only."""
    updated, exclusions, changed = [], [], 0
    for source, priority, rows in feeds:
        output, records = list(rows), []
        for index, line in enumerate(rows):
            if line is None:
                continue
            details = _parse_request_reject(line)
            if not details or _is_owned_by_specialized_splash_optimizer(details['pattern']):
                continue
            prefix = _literal_url_prefix(details['pattern'])
            if prefix:
                records.append({'index': index, 'line': line, 'details': details, 'prefix': prefix})
        for candidate in records:
            details, covers = candidate['details'], []
            for cover in records:
                if cover['index'] == candidate['index']:
                    continue
                if cover['details']['action'].strip().lower() != details['action'].strip().lower():
                    continue
                if 'i' not in cover['details']['flags'] and 'i' in details['flags']:
                    continue
                same_pattern = cover['prefix']['normalized_pattern'] == candidate['prefix']['normalized_pattern']
                if same_pattern:
                    if cover['index'] < candidate['index']:
                        covers.append(cover)
                elif _literal_prefix_covers(cover['prefix'], candidate['prefix']):
                    covers.append(cover)
            if not covers:
                continue
            cover = max(covers, key=lambda item: (len(item['prefix']['prefix']), -item['index']))
            output[candidate['index']] = None
            exclusions.append({
                'status': 'excluded_fully_covered_by_same_source_rule',
                'coverage_kind': 'same_source_literal_url_prefix_same_action',
                'source': source, 'priority': priority,
                'source_entry_index': candidate['index'],
                'source_raw_line': candidate['line'],
                'input_line': candidate['line'], 'residual_output_line': None,
                'covered_by': [cover['line']],
                'covered_by_sources': [{
                    'source': source, 'priority': priority,
                    'source_entry_index': cover['index'], 'input_line': cover['line'],
                }],
                'reason': 'A broader literal URL-prefix Rewrite in the same source has the identical request rejection action and fully covers this row.',
                'transform_stage': 'merge_same_source_rewrite_prefix_dedup',
            })
            changed += 1
        updated.append((source, priority, output))
    return updated, exclusions, changed


def apply_independent_rewrite_priority(feeds):
    """Apply full source-tier priority and action-aware same-source prefix dedup."""
    app_sources = {'amap', 'zmjapp', 'qxapp', 'aoomee', 'thelong'}
    targets_set = app_sources | {'base', 'block', 'zmjgen', 'myblockads', 'alipayadblock'}
    working, exclusions, changed = _deduplicate_same_source_prefix_rows([
        (source, priority, list(rows)) for source, priority, rows in feeds
    ])
    targets = sorted(
        [i for i, feed in enumerate(working) if feed[0] in targets_set],
        key=lambda i: working[i][1],
    )
    for target_index in targets:
        lower_source, lower_priority, lower_rows = working[target_index]
        higher_rows = []
        for source, priority, rows in working:
            if source not in targets_set or priority >= lower_priority:
                continue
            for index, line in enumerate(rows):
                if line is None:
                    continue
                details = _parse_request_reject(line)
                if not details or _is_owned_by_specialized_splash_optimizer(details['pattern']):
                    continue
                record = _matcher_record(source, priority, index, line, details)
                if record:
                    higher_rows.append(record)

        output = list(lower_rows)
        for index, line in enumerate(lower_rows):
            if line is None:
                continue
            details = _parse_request_reject(line)
            if not details or _is_owned_by_specialized_splash_optimizer(details['pattern']):
                continue
            lower = _matcher_record(lower_source, lower_priority, index, line, details)
            if not lower:
                continue
            exact_covers = [
                item for item in higher_rows
                if _normalize_pattern(item['details']['pattern'])
                == _normalize_pattern(details['pattern'])
                and item['details']['flags'] == details['flags']
                and item['details']['action'].strip().lower()
                == details['action'].strip().lower()
            ]
            # An exact same-action higher-priority duplicate is retained in the
            # feed for provenance merging; it must suppress other intersecting
            # matchers from creating an unnecessary negative-lookahead residual.
            overlaps = [] if exact_covers else [
                item for item in higher_rows
                if _matchers_intersect(lower, item)
                and (
                    item['source'] in app_sources
                    or item['details']['action'].strip().lower()
                    == details['action'].strip().lower()
                )
            ]
            if not overlaps:
                continue
            if _higher_sources_fully_cover(lower, overlaps):
                residual = None
                output[index] = None
                if lower_source == 'base':
                    status = 'excluded_fully_covered_by_independent_source'
                elif all(item['source'] in app_sources for item in overlaps):
                    status = 'excluded_fully_covered_by_higher_priority_app_source'
                else:
                    status = 'excluded_fully_covered_by_higher_priority_source'
                coverage_kind = 'higher_priority_source_covers_all_fixed_url_branches'
            else:
                guards = []
                for item in overlaps:
                    body = _normalize_pattern(item['details']['pattern']).removeprefix('^')
                    if 'i' in item['details']['flags']:
                        body = '(?i:' + body + ')'
                    guard = '(?!' + body + ')'
                    if guard not in guards:
                        guards.append(guard)
                base_body = _normalize_pattern(details['pattern']).removeprefix('^')
                if len(guards) > 8:
                    continue
                narrowed = '^' + ''.join(guards) + '(?:' + base_body + ')'
                if len(narrowed) > 512:
                    continue
                residual = _format_line(line, details, narrowed)
                if residual == line:
                    continue
                output[index] = residual
                if lower_source == 'base':
                    status = 'excluded_overlapping_scope_by_independent_source'
                elif all(item['source'] in app_sources for item in overlaps):
                    status = 'excluded_overlapping_scope_by_higher_priority_app_source'
                else:
                    status = 'excluded_overlapping_scope_by_higher_priority_source'
                coverage_kind = 'lower_priority_matcher_narrowed_around_higher_priority_urls'
            exclusions.append({
                'status': status, 'coverage_kind': coverage_kind,
                'source': lower_source, 'priority': lower_priority,
                'source_entry_index': index, 'source_raw_line': line,
                'input_line': line, 'residual_output_line': residual,
                'covered_by': [item['line'] for item in overlaps],
                'covered_by_sources': [{
                    'source': item['source'], 'priority': item['priority'],
                    'source_entry_index': item['index'], 'input_line': item['line'],
                } for item in overlaps],
                'reason': 'A higher-priority source owns the overlapping request-REJECT URL scope. Fully covered fixed scopes are removed; partial overlaps are narrowed so non-overlapping URL/protocol coverage remains.',
                'transform_stage': 'merge_source_priority',
            })
            changed += 1
        working[target_index] = (lower_source, lower_priority, output)
    return working, exclusions, changed



