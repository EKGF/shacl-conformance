"""Does a pattern match a text, as XPath and XPath's base, XML Schema, say? Standard library only.

Written from the grammar in the standards, to check the answers in our cases. It is slow, and has only what those cases need.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterator

Characters = Callable[[str], bool]
# A state is the place in the text and what each group matched.
State = tuple[int, dict[int, str]]
# The first and the last character, from the list of Unicode.
BLOCKS = {'BasicLatin': (0, 0x7F), 'Latin-1Supplement': (0x80, 0xFF), 'Hebrew': (0x590, 0x5FF), 'Arrows': (0x2190, 0x21FF)}
Node = Callable[[str, State], Iterator[State]]
ESCAPED = {'n': '\n', 'r': '\r', 't': '\t'} | {sign: sign for sign in '\\|.?*+(){}-[]^$'}
SPACE = ' \t\n\r'


def is_letter_of_names(character: str) -> bool:
    return character in '_:' or unicodedata.category(character)[0] == 'L'


def is_character_of_names(character: str) -> bool:
    return is_letter_of_names(character) or character in '.-·' or unicodedata.category(character) in ('Nd', 'Mc', 'Me', 'Mn', 'Lm')


SETS: dict[str, Characters] = {
    's': lambda character: character in SPACE,
    'd': lambda character: unicodedata.category(character) == 'Nd',
    'w': lambda character: unicodedata.category(character)[0] not in 'PZC',
    'i': is_letter_of_names,
    'c': is_character_of_names,
}


def variants(character: str) -> set[str]:
    """The characters that are the same with the flag i. Only for the letters of our cases: Latin, with three odd ones."""
    small, capital = character.lower(), character.upper()
    near = {character, small, capital, capital.lower(), small.upper(), '\u212A', '\u0131', '\u017F'}
    return {other for other in near if len(other) == 1
            and (other.lower() == character.lower() or other.upper() == character.upper())}


class Pattern:
    def __init__(self, pattern: str, flags: str = '') -> None:
        self.flags = set(flags)
        if not self.flags <= set('smixq'):
            raise ValueError(f'unknown flags: {flags}')
        self.pattern, self.at, self.groups, self.closed = pattern, 0, 0, set()
        self.node = self.plain() if 'q' in self.flags else self.branches()
        if self.at != len(self.pattern):
            raise ValueError(f'not a pattern from place {self.at}')

    def matches(self, text: str) -> bool:
        return any(True for start in range(len(text) + 1) for _ in self.node(text, (start, {})))

    def replace(self, text: str, replacement: str) -> str:
        """What fn:replace gives. The replacement has no backslash."""
        found, start = '', 0
        while start < len(text):
            at, groups = next(self.node(text, (start, {})), (start, None))
            if groups is None:
                found, start = found + text[start], start + 1
                continue
            if at == start:
                raise ValueError('the pattern matches nothing at all')
            whole = text[start:at]
            found += re.sub(r'\$([0-9]+)', lambda sign: self.captured(sign[1], groups | {0: whole}), replacement)
            start = at
        return found

    def captured(self, digits: str, groups: dict[int, str]) -> str:
        """The value of $N. A last digit that makes the number too large stands for itself."""
        if int(digits) > max(self.groups, 9):
            return self.captured(digits[:-1], groups) + digits[-1]
        return groups.get(int(digits), '')

    def plain(self) -> Node:
        self.at = len(self.pattern)
        return self.sequence([self.one(self.same(character)) for character in self.pattern])

    # Reading

    def next(self) -> str:
        """The next character, without the spaces that the flag x removes. Empty at the end."""
        while 'x' in self.flags and self.pattern[self.at:self.at + 1] in tuple(SPACE):
            self.at += 1
        return self.pattern[self.at:self.at + 1]

    def take(self, sign: str) -> bool:
        if self.next() != sign:
            return False
        self.at += 1
        return True

    def need(self, sign: str) -> None:
        if not self.take(sign):
            raise ValueError(f'{sign} is missing at place {self.at}')

    def branches(self) -> Node:
        found = [self.branch()]
        while self.take('|'):
            found.append(self.branch())
        return lambda text, state: (end for branch in found for end in branch(text, state))

    def branch(self) -> Node:
        found = []
        while self.next() not in ('', '|', ')'):
            found.append(self.quantity(self.atom()))
        return self.sequence(found)

    def quantity(self, node: Node) -> Node:
        low, high = 1, 1
        if self.take('?'):
            low = 0
        elif self.take('*'):
            low, high = 0, None
        elif self.take('+'):
            high = None
        elif self.take('{'):
            end = self.pattern.index('}', self.at)
            first, comma, last = self.pattern[self.at:end].partition(',')
            low = int(first)
            high = int(last) if last else None if comma else low
            self.at = end + 1
        else:
            return node
        self.take('?')
        return self.repeated(node, low, high)

    def atom(self) -> Node:
        sign = self.next()
        self.at += 1
        if sign == '(':
            return self.group()
        if sign == '[':
            return self.one(self.brackets())
        if sign == '.':
            return self.one(lambda character: 's' in self.flags or character not in '\n\r')
        if sign in '^$':
            return self.start if sign == '^' else self.end
        if sign == '\\':
            if self.pattern[self.at] in '123456789':
                return self.back_reference()
            return self.one(self.escape())
        if sign in '?*+{}])':
            raise ValueError(f'{sign} at place {self.at - 1}')
        return self.one(self.same(sign))

    def group(self) -> Node:
        if self.pattern.startswith('?:', self.at):
            self.at += 2
            node = self.branches()
            self.need(')')
            return node
        self.groups += 1
        number, node = self.groups, self.branches()
        self.need(')')
        self.closed.add(number)

        def match(text: str, state: State) -> Iterator[State]:
            for at, groups in node(text, state):
                yield at, groups | {number: text[state[0]:at]}
        return match

    def back_reference(self) -> Node:
        number = int(self.pattern[self.at])
        self.at += 1
        while self.pattern[self.at:self.at + 1].isdigit() and number * 10 + int(self.pattern[self.at]) <= self.groups:
            number = number * 10 + int(self.pattern[self.at])
            self.at += 1
        if number not in self.closed:
            raise ValueError(f'there is no group {number}')

        def match(text: str, state: State) -> Iterator[State]:
            wanted = state[1].get(number, '')
            found = text[state[0]:state[0] + len(wanted)]
            if len(found) == len(wanted) and all(self.same(one)(other) for one, other in zip(wanted, found)):
                yield state[0] + len(wanted), state[1]
        return match

    def escape(self) -> Characters:
        """The set after a backslash."""
        sign = self.pattern[self.at]
        self.at += 1
        if sign in ESCAPED:
            return self.same(ESCAPED[sign])
        if sign in 'pP':
            end = self.pattern.index('}', self.at)
            name = self.pattern[self.at + 1:end]
            self.at = end + 1

            def has(character: str) -> bool:
                if name.startswith('Is'):
                    first, last = BLOCKS[name[2:]]
                    return first <= ord(character) <= last
                return unicodedata.category(character).startswith(name)
            return has if sign == 'p' else lambda character: not has(character)
        if sign.lower() not in SETS:
            raise ValueError(f'unknown escape {sign}')
        found = SETS[sign.lower()]
        return found if sign.islower() else lambda character: not found(character)

    def brackets(self) -> Characters:
        """What stands after a `[`, up to its `]`. The flag x changes nothing here."""
        is_negative = self.pattern[self.at] == '^'
        self.at += is_negative
        parts: list[Characters] = []
        less: Characters = lambda _: False
        while self.pattern[self.at] != ']':
            if self.pattern.startswith('-[', self.at):
                self.at += 2
                less = self.brackets()
                if self.pattern[self.at] != ']':
                    raise ValueError('something follows the subtraction')
                break
            parts.append(self.part())
        if not parts:
            raise ValueError('empty brackets')
        self.at += 1
        return lambda character: (any(part(character) for part in parts) != is_negative) and not less(character)

    def part(self) -> Characters:
        def one() -> str | Characters:
            sign = self.pattern[self.at]
            self.at += 1
            if sign != '\\':
                return sign
            if self.pattern[self.at] in ESCAPED:
                self.at += 1
                return ESCAPED[self.pattern[self.at - 1]]
            return self.escape()
        first = one()
        if not isinstance(first, str):
            return first
        if self.pattern[self.at] != '-' or self.pattern[self.at + 1] in ('[', ']'):
            return self.same(first)
        self.at += 1
        last = one()
        if not isinstance(last, str) or last < first:
            raise ValueError('a range in the wrong order')
        return lambda character: any(first <= other <= last for other in self.family(character))

    # Matching

    def family(self, character: str) -> set[str]:
        return variants(character) if 'i' in self.flags else {character}

    def same(self, wanted: str) -> Characters:
        return lambda character: wanted in self.family(character)

    @staticmethod
    def one(characters: Characters) -> Node:
        def match(text: str, state: State) -> Iterator[State]:
            if state[0] < len(text) and characters(text[state[0]]):
                yield state[0] + 1, state[1]
        return match

    @staticmethod
    def sequence(nodes: list[Node]) -> Node:
        def match(text: str, state: State, at: int = 0) -> Iterator[State]:
            if at == len(nodes):
                yield state
                return
            for middle in nodes[at](text, state):
                yield from match(text, middle, at + 1)
        return match

    @staticmethod
    def repeated(node: Node, low: int, high: int | None) -> Node:
        def match(text: str, state: State, count: int = 0) -> Iterator[State]:
            if high is None or count < high:
                for middle in node(text, state):
                    # A round that takes no text would go on forever.
                    if middle[0] > state[0] or count < low:
                        yield from match(text, middle, count + 1)
            if count >= low:
                yield state
        return match

    def start(self, text: str, state: State) -> Iterator[State]:
        at = state[0]
        if at == 0 or 'm' in self.flags and at < len(text) and text[at - 1] == '\n':
            yield state

    def end(self, text: str, state: State) -> Iterator[State]:
        at = state[0]
        if at < len(text):
            is_end = 'm' in self.flags and text[at] == '\n'
        else:
            is_end = not ('m' in self.flags and text.endswith('\n'))
        if is_end:
            yield state
