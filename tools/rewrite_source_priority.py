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
    """Leave dedicated PDD/Qunar/QQ Music inventories to their canonicalizers."""
    value = _normalize_pattern(pattern).lower().replace(r"\.", ".")
    pdd_cappuccino = (
        "cappuccino/splash" in value
        and ("pinduoduo" in value or "yangkeduo" in value)
        and "api." in value
    )
    qunar_splash = "homefront.qunar.com/front/splash/ad" in value
    qqmusic_splash = "music/common/upload/t_splash_info/" in value
    return pdd_cappuccino or qunar_splash or qqmusic_splash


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


def apply_independent_rewrite_priority(feeds):
    """Apply README App-source precedence before handing the residual to base.

    Every request-stage URL-only REJECT feed follows its numeric source priority:
    independent App feeds first, then R-Store base, BlockAds, Romeo general,
    MyBlockAds and AlipayAdBlock. A lower-priority matcher already covered by
    any higher-priority feed is removed; a partial overlap is narrowed so its
    remaining URL/protocol scope still works. Response edits, conditioned
    requests and unsupported regex shapes are left untouched. PDD/Qunar/QQ Music
    splash inventories stay with their dedicated optimizers.
    """
    base = next((feed for feed in feeds if feed[0] == 'base'), None)
    if base is None:
        return feeds, [], 0

    app_sources = {'amap', 'zmjapp', 'qxapp', 'aoomee', 'thelong'}
    lower_priority_targets = app_sources | {
        'base', 'block', 'zmjgen', 'myblockads', 'alipayadblock',
    }
    targets = sorted(
        [feed for feed in feeds if feed[0] in lower_priority_targets],
        key=lambda feed: feed[1],
    )

    exclusions = []
    changed = 0
    for lower_feed in targets:
        lower_source, lower_priority, lower_rows = lower_feed
        higher_rows = []
        for source, priority, rows in feeds:
            # The base feed is itself higher priority than BlockAds/Romeo-general
            # and supplement feeds. Restricting this to standalone App sources
            # left the base-vs-zmjgen duplicates in the final generated plugin.
            if source not in lower_priority_targets or priority >= lower_priority:
                continue
            for index, line in enumerate(rows):
                if line is None:
                    continue
                details = _parse_request_reject(line)
                if (not details
                        or _is_owned_by_specialized_splash_optimizer(details['pattern'])):
                    continue
                candidate = _matcher_record(source, priority, index, line, details)
                if candidate:
                    higher_rows.append(candidate)

        # Keep source feed positions stable for provenance: a fully removed
        # row becomes a None tombstone rather than shifting every later index.
        output = list(lower_rows)
        for index, line in enumerate(lower_rows):
            if line is None:
                continue
            details = _parse_request_reject(line)
            if (not details
                    or _is_owned_by_specialized_splash_optimizer(details['pattern'])):
                continue
            lower = _matcher_record(
                lower_source, lower_priority, index, line, details
            )
            if not lower:
                continue

            overlaps = [
                candidate for candidate in higher_rows
                if _matchers_intersect(lower, candidate)
            ]
            if not overlaps:
                continue

            if _higher_sources_fully_cover(lower, overlaps):
                residual = None
                output[index] = None
                status = (
                    'excluded_fully_covered_by_independent_source'
                    if lower_source == 'base'
                    else 'excluded_fully_covered_by_higher_priority_source'
                )
                coverage_kind = 'higher_priority_source_covers_all_fixed_url_branches'
            else:
                guards = []
                for candidate in overlaps:
                    body = _normalize_pattern(
                        candidate['details']['pattern']
                    ).removeprefix('^')
                    if 'i' in candidate['details']['flags']:
                        body = '(?i:' + body + ')'
                    guard = '(?!' + body + ')'
                    if guard not in guards:
                        guards.append(guard)
                base_body = _normalize_pattern(
                    details['pattern']
                ).removeprefix('^')
                if len(guards) > 8:
                    continue
                narrowed = '^' + ''.join(guards) + '(?:' + base_body + ')'
                if len(narrowed) > 512:
                    continue
                residual = _format_line(line, details, narrowed)
                if residual == line:
                    continue
                output[index] = residual
                status = (
                    'excluded_overlapping_scope_by_independent_source'
                    if lower_source == 'base'
                    else 'excluded_overlapping_scope_by_higher_priority_source'
                )
                coverage_kind = 'lower_priority_matcher_narrowed_around_higher_priority_urls'

            exclusions.append({
                'status': status,
                'coverage_kind': coverage_kind,
                'source': lower_source,
                'priority': lower_priority,
                'source_entry_index': index,
                'source_raw_line': line,
                'input_line': line,
                'residual_output_line': residual,
                'covered_by': [candidate['line'] for candidate in overlaps],
                'covered_by_sources': [
                    {
                        'source': candidate['source'],
                        'priority': candidate['priority'],
                        'source_entry_index': candidate['index'],
                        'input_line': candidate['line'],
                    }
                    for candidate in overlaps
                ],
                'reason': (
                    'A higher-priority standalone App source owns the overlapping '
                    'request-REJECT URL scope. The lower-priority source is removed '
                    'for fully covered fixed scopes or narrowed so its non-overlapping '
                    'URL and protocol coverage remains.'
                ),
                'transform_stage': 'merge_independent_source_priority',
            })
            changed += 1

        lower_rows[:] = output

    return feeds, exclusions, changed

