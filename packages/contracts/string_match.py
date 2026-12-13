"""Bounded leftmost matching of ordered alternatives and repeated groups."""
import re

from .scalar_functions import MAX_STRING, ScalarError

MAX_PATTERN = 256
META = frozenset(r'\.^$[](){}*+?|-')

class PatternError(ScalarError):
    code = 'REGEX_PATTERN'


def character(pattern, index):
    char = pattern[index]
    if char != '\\':
        return re.escape(char), index + 1
    if index + 1 == len(pattern):
        raise PatternError('Trailing escape in regex.')
    char = pattern[index + 1]
    if char in 'dDsSwWnrt':
        return chr(92) + char, index + 2
    if char not in META:
        raise PatternError('Unsupported regex escape.')
    return re.escape(char), index + 2


def character_class(pattern, index):
    start = index
    index += 1
    negate = pattern.startswith('^', index)
    index += int(negate)
    items = []
    while index < len(pattern) and pattern[index] != ']':
        if pattern[index] == '[':
            raise PatternError('Nested regex character classes are unsupported.')
        atom, index = character(pattern, index)
        if pattern.startswith('-', index) and index + 1 < len(pattern) and pattern[index + 1] != ']':
            end, index = character(pattern, index + 1)
            atom += '-' + end
        items.append(atom)
    if not items or index == len(pattern):
        raise PatternError('Empty or unclosed regex character class.')
    try:
        matcher = re.compile('[' + ('^' if negate else '') + ''.join(items) + ']', re.ASCII)
    except re.error as error:
        raise PatternError('Invalid regex character range.') from error
    return matcher.fullmatch, index + 1, index - start


class Pattern:
    """Parse an ordered regular language. Python re only matches single characters."""

    def __init__(self, text):
        self.text = text
        self.index = 0

    def accept(self, token):
        if not self.text.startswith(token, self.index):
            return False
        self.index += len(token)
        return True

    def parse(self, depth=0):
        if depth > 64:
            raise ScalarError('Regex exceeds group nesting budget.')
        alternatives = []
        while True:
            sequence = []
            while self.index < len(self.text) and self.text[self.index] not in ')|':
                atom = self.atom(depth)
                sequence.append(self.quantified(atom))
            alternatives.append(('sequence', sequence))
            if not self.accept('|'):
                break
        if not depth and self.index != len(self.text):
            raise PatternError('Unmatched closing parenthesis.')
        return ('alternatives', alternatives)

    def atom(self, depth):
        char = self.text[self.index]
        if self.accept('('):
            if not self.accept('?:') and self.text.startswith('?', self.index):
                raise PatternError('Unsupported group modifier.')
            node = self.parse(depth + 1)
            if not self.accept(')'):
                raise PatternError('Unclosed group.')
            return node
        if char in '^$':
            self.index += 1
            return ('anchor', char)
        if self.accept(r'\b'):
            return ('anchor', 'boundary')
        if self.accept(r'\B'):
            return ('anchor', 'interior')
        if char == '[':
            test, self.index, cost = character_class(self.text, self.index)
            return ('consume', test, cost)
        if self.accept('.'):
            return ('consume', lambda c: c != '\n', 1)
        if char in ']*+?{}':
            raise PatternError('Unexpected metacharacter or repeated quantifier.')
        literal, self.index = character(self.text, self.index)
        return ('consume', re.compile(literal, re.ASCII).fullmatch, 1)

    def quantified(self, atom):
        if self.accept('?'):
            lower, upper = 0, 1
        elif self.accept('+'):
            lower, upper = 1, None
        elif self.accept('*'):
            lower, upper = 0, None
        elif self.accept('{'):
            count = re.match(r'([0-9]{1,3})(?:,([0-9]{0,3}))?\}', self.text[self.index:])
            if not count:
                raise PatternError('Malformed repetition count.')
            lower = int(count[1])
            upper = lower if count[2] is None else int(count[2]) if count[2] else None
            if upper is not None and upper < lower:
                raise PatternError('Reversed repetition interval.')
            self.index += len(count[0])
        else:
            return atom
        if atom[0] == 'anchor':
            raise PatternError('Cannot repeat a zero-width assertion.')
        return ('repeat', atom, lower, upper, self.accept('?'))


def compile_states(root):
    # Compile backwards. State 0 accepts; a split prefers its first target.
    # Bound visits independently of emitted states, including repeated ().
    states = [('end',)]
    visits = 0
    cost = 1

    def emit(state):
        nonlocal cost
        cost += state[3] if state[0] == 'consume' else 1
        if cost > MAX_PATTERN * 2 + 1:
            raise ScalarError('Expanded regex exceeds the atom budget.')
        states.append(state)
        return len(states) - 1

    def build(node, tail):
        nonlocal visits
        visits += 1
        if visits > 4 * MAX_PATTERN:
            raise ScalarError('Expanded regex exceeds the node budget.')
        kind = node[0]
        if kind == 'sequence':
            for child in reversed(node[1]):
                tail = build(child, tail)
            return tail
        if kind == 'alternatives':
            result = build(node[1][-1], tail)
            for child in reversed(node[1][:-1]):
                result = emit(('split', build(child, tail), result))
            return result
        if kind == 'repeat':
            _, child, lower, upper, lazy = node
            if (upper if upper is not None else lower + 1) > MAX_PATTERN:
                raise ScalarError('Expanded regex exceeds the atom budget.')
            if upper is None:
                loop = emit(('split',))
                body = build(child, loop)
                states[loop] = ('split', tail, body) if lazy else ('split', body, tail)
                if lower:
                    lower -= 1
                    tail = body
                else:
                    tail = loop
            else:
                for _ in range(upper - lower):
                    body = build(child, tail)
                    tail = emit(('split', tail, body) if lazy else ('split', body, tail))
            for _ in range(lower):
                tail = build(child, tail)
            return tail
        return emit((kind, node[1], tail, *node[2:]))

    start = build(root, 0)
    return states, start, cost


def assertion(token, source, pos):
    if token == '^':
        return pos == 0
    if token == '$':
        return pos == len(source)

    def word(char):
        return char.isascii() and (char.isalnum() or char == '_')

    left = pos > 0 and word(source[pos - 1])
    right = pos < len(source) and word(source[pos])
    return (left != right) == (token == 'boundary')


def search(source, pattern, budget, *, limit=MAX_STRING):
    if len(pattern) > MAX_PATTERN:
        raise ScalarError('Regex exceeds 256 code points.')
    states, first, cost = compile_states(Pattern(pattern).parse())
    budget.charge((len(source) + 1) * cost)
    # Ordered Thompson simulation. Each state runs at most once per source
    # position, even for nested, nullable, overlapping alternatives.
    current, best = [], None
    for pos in range(len(source) + 1):
        if best is None:
            current.append((first, pos))
        current.reverse()
        seen, following = set(), []
        while current:
            pc, start = current.pop()
            if pc in seen:
                continue
            seen.add(pc)
            state = states[pc]
            if pc == 0:
                # Earlier paths which consumed this character still outrank
                # this candidate. All lower-priority paths can be discarded.
                best = start, pos
                break
            if state[0] == 'split':
                current.append((state[2], start))
                current.append((state[1], start))
            elif state[0] == 'anchor':
                if assertion(state[1], source, pos):
                    current.append((state[2], start))
            elif pos < len(source) and state[1](source[pos]):
                following.append((state[2], start))
        if best is not None and not following:
            break
        current = following
    if best is None:
        return ''
    start, end = best
    budget.output(end - start, limit=limit)
    return source[start:end]
