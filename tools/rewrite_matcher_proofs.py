"""Conservative finite-automaton proofs for Loon URL Rewrite matchers.

The proof universe is an RFC 3986 ASCII URI-character superset. Every
inclusion proof over this superset is sound for valid percent-encoded URLs.
Non-inclusion is accepted only with a valid HTTP(S) URI counterexample.
Unsupported syntax or state explosion returns unknown, never a guess.
"""
from collections import defaultdict, deque
from functools import lru_cache
from urllib.parse import urlsplit
import ipaddress
import re
from re import _constants as C
from re import _parser as P

PROOF_DOMAIN = "RFC3986_ASCII_URI_SUPERSET"
URI_CHARS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    "-._~:/?#[]@!$&'()*+,;=%"
)
ALPHABET = tuple(sorted({ord(c) for c in URI_CHARS}))
UNIVERSE = frozenset(ALPHABET)
STATE_LIMIT = 12000
REPEAT_LIMIT = 80


class UnsupportedRegex(ValueError):
    pass


class NFA:
    def __init__(self):
        self.count = 0
        self.epsilon = defaultdict(set)
        self.edges = defaultdict(list)
        self.accept = None

    def state(self):
        value = self.count
        self.count += 1
        return value

    def edge(self, start, chars, end):
        if chars:
            self.edges[start].append((frozenset(chars), end))

    def eps(self, start, end):
        self.epsilon[start].add(end)


def case_closure(chars):
    out = set(chars)
    for code in tuple(chars):
        char = chr(code)
        if char.isascii() and char.isalpha():
            out.update((ord(char.lower()), ord(char.upper())))
    return out


def category_chars(category):
    digits = set(range(48, 58))
    word = digits | set(range(65, 91)) | set(range(97, 123)) | {95}
    if category is C.CATEGORY_DIGIT:
        return digits
    if category is C.CATEGORY_NOT_DIGIT:
        return set(UNIVERSE) - digits
    if category is C.CATEGORY_WORD:
        return word
    if category is C.CATEGORY_NOT_WORD:
        return set(UNIVERSE) - word
    if category is C.CATEGORY_SPACE:
        return set()
    if category is C.CATEGORY_NOT_SPACE:
        return set(UNIVERSE)
    raise UnsupportedRegex("unsupported_category")


def class_chars(items, flags):
    negate, chars = False, set()
    for op, value in items:
        if op is C.NEGATE:
            negate = True
        elif op is C.LITERAL:
            if value not in UNIVERSE:
                raise UnsupportedRegex("non_uri_character_class")
            chars.add(value)
        elif op is C.RANGE:
            lo, hi = value
            if lo > hi or any(x not in UNIVERSE for x in (lo, hi)):
                raise UnsupportedRegex("non_uri_character_range")
            chars.update(x for x in ALPHABET if lo <= x <= hi)
        elif op is C.CATEGORY:
            chars.update(category_chars(value))
        else:
            raise UnsupportedRegex("unsupported_character_class_operator")
    if flags & re.IGNORECASE:
        chars = case_closure(chars)
    return frozenset(set(UNIVERSE) - chars if negate else chars)


def fragment(nfa, items, flags, depth=0):
    if depth > 80:
        raise UnsupportedRegex("regex_nesting_limit")
    start, end = nfa.state(), nfa.state()
    current = start
    for op, value in items:
        a, b = token(nfa, op, value, flags, depth + 1)
        nfa.eps(current, a)
        current = b
    nfa.eps(current, end)
    return start, end


def token(nfa, op, value, flags, depth):
    if op in (C.LITERAL, C.NOT_LITERAL):
        if value not in UNIVERSE:
            raise UnsupportedRegex("non_uri_literal")
        chars = {value}
        if flags & re.IGNORECASE:
            chars = case_closure(chars)
        if op is C.NOT_LITERAL:
            chars = set(UNIVERSE) - chars
        a, b = nfa.state(), nfa.state()
        nfa.edge(a, chars, b)
        return a, b
    if op in (C.ANY, C.ANY_ALL):
        a, b = nfa.state(), nfa.state()
        nfa.edge(a, UNIVERSE, b)
        return a, b
    if op is C.IN:
        a, b = nfa.state(), nfa.state()
        nfa.edge(a, class_chars(value, flags), b)
        return a, b
    if op is C.CATEGORY:
        a, b = nfa.state(), nfa.state()
        nfa.edge(a, category_chars(value), b)
        return a, b
    if op is C.SUBPATTERN:
        _group, add_flags, del_flags, child = value
        return fragment(nfa, child, (flags | add_flags) & ~del_flags, depth + 1)
    if op is C.BRANCH:
        _unused, branches = value
        a, b = nfa.state(), nfa.state()
        for branch in branches:
            x, y = fragment(nfa, branch, flags, depth + 1)
            nfa.eps(a, x)
            nfa.eps(y, b)
        return a, b
    repeats = (C.MAX_REPEAT, C.MIN_REPEAT, getattr(C, "POSSESSIVE_REPEAT", object()))
    if op in repeats:
        minimum, maximum, child = value
        if minimum > REPEAT_LIMIT or (maximum != C.MAXREPEAT and maximum > REPEAT_LIMIT):
            raise UnsupportedRegex("repeat_bound_exceeded")
        a = nfa.state()
        current = a
        for _ in range(minimum):
            x, y = fragment(nfa, child, flags, depth + 1)
            nfa.eps(current, x)
            current = y
        if maximum == C.MAXREPEAT:
            b = nfa.state()
            nfa.eps(current, b)
            x, y = fragment(nfa, child, flags, depth + 1)
            nfa.eps(current, x)
            nfa.eps(y, current)
            return a, b
        for _ in range(maximum - minimum):
            nxt = nfa.state()
            x, y = fragment(nfa, child, flags, depth + 1)
            nfa.eps(current, nxt)
            nfa.eps(current, x)
            nfa.eps(y, nxt)
            current = nxt
        return a, current
    if op is C.AT:
        raise UnsupportedRegex("embedded_anchor")
    unsupported = (C.ASSERT, C.ASSERT_NOT, C.GROUPREF, C.GROUPREF_EXISTS,
                   getattr(C, "ATOMIC_GROUP", object()))
    if op in unsupported:
        raise UnsupportedRegex("unsupported_assertion_or_reference")
    raise UnsupportedRegex("unsupported_operator:" + str(op))


def parse_anchored(pattern, flags=0):
    normalized = re.sub(r"\\+/", "/", pattern)
    parsed = P.parse(normalized, flags | re.ASCII)
    items = list(parsed.data)
    if not items or items[0][0] is not C.AT or items[0][1] not in (C.AT_BEGINNING, C.AT_BEGINNING_STRING):
        raise UnsupportedRegex("not_start_anchored")
    items.pop(0)
    end = bool(items and items[-1][0] is C.AT and items[-1][1] in (C.AT_END, C.AT_END_STRING))
    if end:
        items.pop()
    if any(op is C.AT for op, _ in items):
        raise UnsupportedRegex("embedded_anchor")
    return items, parsed.state.flags, end, parsed


def compile_language(items, flags, end_anchored):
    nfa = NFA()
    start, end = fragment(nfa, items, flags)
    if not end_anchored:
        tail = nfa.state()
        nfa.eps(end, tail)
        nfa.edge(tail, UNIVERSE, tail)
        end = tail
    nfa.accept = end
    return nfa, start


def difference_language(left, right, limit=STATE_LIMIT):
    """Build a DFA-backed NFA for L(left) minus L(right)."""
    lnfa, lstart = left
    rnfa, rstart = right
    initial = (closure(lnfa, {lstart}), closure(rnfa, {rstart}))
    result = NFA()
    state_ids = {initial: result.state()}
    queue = deque([initial])
    accepting = []
    while queue:
        pair = queue.popleft()
        ls, rs = pair
        current = state_ids[pair]
        if lnfa.accept in ls and rnfa.accept not in rs:
            accepting.append(current)
        by_dest = defaultdict(set)
        for char in ALPHABET:
            nxt_l = move(lnfa, ls, char)
            if not nxt_l:
                continue
            nxt_r = move(rnfa, rs, char)
            dest = (nxt_l, nxt_r)
            if dest not in state_ids:
                if len(state_ids) >= limit:
                    raise UnsupportedRegex("lookahead_product_state_limit")
                state_ids[dest] = result.state()
                queue.append(dest)
            by_dest[state_ids[dest]].add(char)
        for dest, chars in by_dest.items():
            result.edge(current, chars, dest)
    final = result.state()
    for state in accepting:
        result.eps(state, final)
    result.accept = final
    return result, state_ids[initial]


def concat_language(left, right):
    """Concatenate two NFA languages without changing either matcher."""
    lnfa, lstart = left
    rnfa, rstart = right
    result = NFA()
    loffset = 0
    roffset = lnfa.count
    for _ in range(lnfa.count + rnfa.count):
        result.state()
    for state, destinations in lnfa.epsilon.items():
        for dest in destinations:
            result.eps(state + loffset, dest + loffset)
    for state, edges in lnfa.edges.items():
        for chars, dest in edges:
            result.edge(state + loffset, chars, dest + loffset)
    for state, destinations in rnfa.epsilon.items():
        for dest in destinations:
            result.eps(state + roffset, dest + roffset)
    for state, edges in rnfa.edges.items():
        for chars, dest in edges:
            result.edge(state + roffset, chars, dest + roffset)
    result.eps(lnfa.accept + loffset, rstart + roffset)
    result.accept = rnfa.accept + roffset
    return result, lstart + loffset


def strip_terminal_end_anchor(items):
    """Strip a terminal end anchor, including one nested in a scoped flag group."""
    items = list(items)
    if items and items[-1][0] is C.AT and items[-1][1] in (C.AT_END, C.AT_END_STRING):
        items.pop()
        return items, True
    if items and items[-1][0] is C.SUBPATTERN:
        group_id, add_flags, del_flags, child = items[-1][1]
        stripped, found = strip_terminal_end_anchor(child)
        if found:
            items[-1] = (C.SUBPATTERN, (group_id, add_flags, del_flags, stripped))
            return items, True
    return items, False


def compile_excluded_lookahead(group, flags):
    excluded, end_anchored = strip_terminal_end_anchor(group)
    if any(op is C.AT for op, _ in excluded):
        raise UnsupportedRegex("embedded_anchor_in_lookahead")
    return compile_language(excluded, flags, end_anchored)


def compile_sequence(items, flags, end_anchored):
    assertion_index = next(
        (index for index, (op, _value) in enumerate(items) if op is C.ASSERT_NOT),
        None,
    )
    if assertion_index is None:
        if any(op is C.AT for op, _ in items):
            raise UnsupportedRegex("embedded_anchor")
        return compile_language(items, flags, end_anchored)

    direction, excluded_group = items[assertion_index][1]
    if direction != 1:
        raise UnsupportedRegex("negative_lookbehind")
    prefix = items[:assertion_index]
    suffix = items[assertion_index + 1:]
    suffix_language = compile_sequence(suffix, flags, end_anchored)
    excluded_language = compile_excluded_lookahead(excluded_group, flags)
    remaining = difference_language(suffix_language, excluded_language)
    if not prefix:
        return remaining
    prefix_language = compile_language(prefix, flags, True)
    return concat_language(prefix_language, remaining)


def compile_matcher(pattern, flags=""):
    parsed_flags = re.IGNORECASE if "i" in flags else 0
    items, pflags, end, _ = parse_anchored(pattern, parsed_flags)
    return compile_sequence(items, pflags, end)


def closure(nfa, states):
    result, todo = set(states), list(states)
    while todo:
        state = todo.pop()
        for dest in nfa.epsilon.get(state, ()):
            if dest not in result:
                result.add(dest)
                todo.append(dest)
    return frozenset(result)


def move(nfa, states, symbol):
    dests = set()
    for state in states:
        for chars, dest in nfa.edges.get(state, ()):
            if symbol in chars:
                dests.add(dest)
    return closure(nfa, dests) if dests else frozenset()


def included(left, right, limit=STATE_LIMIT):
    lnfa, lstart = left
    rnfa, rstart = right
    initial = (closure(lnfa, {lstart}), closure(rnfa, {rstart}))
    queue, seen = deque([(initial, "")]), {initial}
    while queue:
        (ls, rs), witness = queue.popleft()
        if lnfa.accept in ls and rnfa.accept not in rs:
            return {"status": "not_included", "counterexample": witness[:160]}
        for char in ALPHABET:
            nxt_l = move(lnfa, ls, char)
            if not nxt_l:
                continue
            nxt_r = move(rnfa, rs, char)
            state = (nxt_l, nxt_r)
            if state in seen:
                continue
            seen.add(state)
            if len(seen) > limit:
                return {"status": "unknown", "reason": "product_state_limit"}
            queue.append((state, witness + chr(char)))
    return {"status": "included", "counterexample": None}


@lru_cache(maxsize=4096)
def cached_matcher(pattern, flags):
    return compile_matcher(pattern, flags)


def valid_uri_counterexample(value):
    if (not value
            or any(char not in URI_CHARS for char in value)
            or any(char.isspace() or ord(char) < 0x20 for char in value)
            or re.search(r'%(?![0-9A-Fa-f]{2})', value)):
        return False
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or not parsed.hostname:
            return False
        # Accessing .port performs numeric/range validation in urllib.
        _port = parsed.port
        authority = parsed.netloc
        if authority.count('@') > 1:
            return False
        if '@' in authority:
            userinfo, authority = authority.rsplit('@', 1)
            if not re.fullmatch(r"(?:[A-Za-z0-9._~!$&'()*+,;=:-]|%[0-9A-Fa-f]{2})*", userinfo):
                return False
        if authority.startswith('[') or '[' in authority or ']' in authority:
            match = re.fullmatch(r'\[([^\]]+)\](?::[0-9]*)?', authority)
            if not match:
                return False
            host = match.group(1)
            # RFC 3986 permits both IPv6 literals and IPvFuture in brackets.
            if not re.fullmatch(r'v[0-9A-Fa-f]+[.]([A-Za-z0-9._~!$&()*+,;=:-])+', host):
                ipaddress.IPv6Address(host)
        else:
            match = re.fullmatch(
                r"((?:[A-Za-z0-9._~!$&'()*+,;=-]|%[0-9A-Fa-f]{2})+)(?::[0-9]*)?",
                authority,
            )
            if not match:
                return False
        pchar = r"(?:[A-Za-z0-9._~!$&'()*+,;=:@-]|%[0-9A-Fa-f]{2})"
        if not re.fullmatch(r'(?:' + pchar + r'|/)*', parsed.path):
            return False
        if not re.fullmatch(r'(?:' + pchar + r'|/|\?)*', parsed.query):
            return False
        if not re.fullmatch(r'(?:' + pchar + r'|/|\?)*', parsed.fragment):
            return False
        return True
    except ValueError:
        return False

def inclusion_state(result):
    if result["status"] == "included":
        return True
    if result["status"] != "not_included":
        return None
    return False if valid_uri_counterexample(result.get("counterexample", "")) else None


def prove_matcher_relation(left_pattern, left_flags, right_pattern, right_flags, overlap_witness=None):
    """Prove both inclusion directions; call an overlap only with a verified URL witness."""
    try:
        left = cached_matcher(left_pattern, left_flags)
        right = cached_matcher(right_pattern, right_flags)
        forward, reverse = included(left, right), included(right, left)
    except (re.error, UnsupportedRegex, RecursionError) as error:
        return {"relation": "unknown", "left_subset_right": None,
                "right_subset_left": None, "proof_domain": PROOF_DOMAIN,
                "reason": str(error) or error.__class__.__name__}
    lsr, rsl = inclusion_state(forward), inclusion_state(reverse)
    if lsr is None or rsl is None:
        relation = "unknown"
    elif lsr and rsl:
        relation = "equivalent"
    elif lsr:
        relation = "left_subset_right"
    elif rsl:
        relation = "right_subset_left"
    else:
        relation = "neither_subset"
        if overlap_witness and valid_uri_counterexample(overlap_witness):
            left_re = re.compile(left_pattern, re.IGNORECASE if "i" in left_flags else 0)
            right_re = re.compile(right_pattern, re.IGNORECASE if "i" in right_flags else 0)
            if left_re.search(overlap_witness) and right_re.search(overlap_witness):
                relation = "overlap_without_containment"
    return {
        "relation": relation,
        "left_subset_right": lsr,
        "right_subset_left": rsl,
        "proof_domain": PROOF_DOMAIN,
        "overlap_witness": overlap_witness if relation == "overlap_without_containment" else None,
        "left_not_subset_counterexample": forward.get("counterexample") if lsr is False else None,
        "right_not_subset_counterexample": reverse.get("counterexample") if rsl is False else None,
        "reason": None if relation not in {"unknown", "neither_subset"} else (
            forward.get("reason") or reverse.get("reason") or
            ("no_verified_overlap_witness" if relation == "neither_subset" else "non_uri_counterexample")
        ),
    }

def prove_negative_lookahead_empty(pattern, flags=""):
    """Prove ^(?!excluded)positive impossible when positive is included in excluded."""
    outer_flags = re.IGNORECASE if "i" in flags else 0
    try:
        _all_tokens, _flags, _end, parsed = parse_anchored(pattern, outer_flags)
        items = list(parsed.data)
        items.pop(0)
        if not items or items[0][0] is not C.ASSERT_NOT:
            return {"status": "unknown", "reason": "no_leading_negative_lookahead",
                    "proof_domain": PROOF_DOMAIN}
        direction, excluded_group = items.pop(0)[1]
        if direction != 1 or not items:
            return {"status": "unknown", "reason": "unsupported_lookaround_direction",
                    "proof_domain": PROOF_DOMAIN}
        positive_end = bool(items and items[-1][0] is C.AT and items[-1][1] in (C.AT_END, C.AT_END_STRING))
        if positive_end:
            items.pop()
        if any(op in (C.ASSERT, C.ASSERT_NOT, C.AT) for op, _ in items):
            raise UnsupportedRegex("additional_assertion_in_positive")
        excluded = list(excluded_group.data)
        excluded_end = bool(excluded and excluded[-1][0] is C.AT and excluded[-1][1] in (C.AT_END, C.AT_END_STRING))
        if excluded_end:
            excluded.pop()
        if any(op in (C.ASSERT, C.ASSERT_NOT, C.AT) for op, _ in excluded):
            raise UnsupportedRegex("additional_assertion_in_exclusion")
        pos = compile_language(items, parsed.state.flags, positive_end)
        exc = compile_language(excluded, parsed.state.flags, excluded_end)
        result = included(pos, exc)
        if result["status"] == "included":
            return {"status": "proven_empty",
                    "proof": "positive_language_subset_of_negative_lookahead",
                    "proof_domain": PROOF_DOMAIN}
        if result["status"] == "not_included":
            return {"status": "not_proven_empty",
                    "proof": "positive_language_not_subset",
                    "proof_domain": PROOF_DOMAIN,
                    "counterexample": result.get("counterexample")}
        return {"status": "unknown", "reason": result.get("reason"),
                "proof_domain": PROOF_DOMAIN}
    except (re.error, UnsupportedRegex, RecursionError) as error:
        return {"status": "unknown", "reason": str(error) or error.__class__.__name__,
                "proof_domain": PROOF_DOMAIN}
