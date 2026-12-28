"""A small validator and a small rules engine, written from the text of SHACL to check the answers in our cases. Needs pyoxigraph.

It has only what the cases need, and it is slow. It is not a product.
"""
from __future__ import annotations

import itertools
import re
import struct
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pyoxigraph as ox

from graphs import NIL, RDF, RDFS, SH, Graph
from xpath_patterns import Pattern

XSD = 'http://www.w3.org/2001/XMLSchema#'
RANGES = {
    'integer': (None, None), 'nonPositiveInteger': (None, 0), 'negativeInteger': (None, -1), 'nonNegativeInteger': (0, None),
    'positiveInteger': (1, None),
    **{name: (-2 ** (bits - 1), 2 ** (bits - 1) - 1) for name, bits in (('long', 64), ('int', 32), ('short', 16), ('byte', 8))},
    **{name: (0, 2 ** bits - 1) for name, bits in (('unsignedLong', 64), ('unsignedInt', 32), ('unsignedShort', 16), ('unsignedByte', 8))},
}
MOMENT = re.compile(r'(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(\.\d+)?(Z|[+-]\d\d:\d\d)?')
Result = tuple  # the focus node, the value or None, the constraint component, and the severity


class IllTyped(ValueError):
    """The text of a literal is not one of its datatype."""


def single(text: str) -> float:
    return struct.unpack('f', struct.pack('f', float(text)))[0]


def moment(text: str) -> tuple[bool, datetime]:
    """If there is a time zone, and the moment."""
    found = MOMENT.fullmatch(text)
    if not found:
        raise IllTyped(text)
    year, month, day, hour, minute, second = map(int, found.groups()[:6])
    fraction, zone = found[7] or '.0', found[8]
    if hour > 24 or hour == 24 and (minute or second or float(fraction)):
        raise IllTyped(text)
    try:
        value = datetime(year, month, day, hour % 24, minute, second, round(float(fraction) * 1_000_000), timezone.utc)
    except ValueError as reason:
        raise IllTyped(text) from reason
    if zone and zone != 'Z':
        value -= (1 if zone[0] == '+' else -1) * timedelta(hours=int(zone[1:3]), minutes=int(zone[4:]))
    return bool(zone), value + timedelta(days=hour == 24)


def value_of(literal: ox.Literal) -> tuple[str, object]:
    """The kind of a literal, and its value. None for a datatype that SPARQL doesn't have."""
    text, iri = literal.value, literal.datatype.value
    name = iri.removeprefix(XSD) if iri.startswith(XSD) else None
    if name in RANGES:
        low, high = RANGES[name]
        if not re.fullmatch(r'[+-]?[0-9]+', text) or low is not None and int(text) < low or high is not None and int(text) > high:
            raise IllTyped(text)
        return 'integer', int(text)
    if name == 'decimal':
        if not re.fullmatch(r'[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)', text):
            raise IllTyped(text)
        return 'decimal', Decimal(text)
    if name in ('float', 'double'):
        if not re.fullmatch(r'[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?|-?INF|NaN', text):
            raise IllTyped(text)
        return name, single(text) if name == 'float' else float(text)
    if name == 'boolean':
        if text not in ('true', 'false', '0', '1'):
            raise IllTyped(text)
        return 'boolean', text in ('true', '1')
    if name == 'dateTime':
        return 'dateTime', moment(text)
    return ('string', text) if name == 'string' else ('other', None)


def order(one, other) -> int | None:
    """-1, 0 or 1, as the operators of SPARQL say. None if they give an error, or if nothing is true, as with NaN."""
    if not isinstance(one, ox.Literal) or not isinstance(other, ox.Literal):
        return None
    try:
        (kind, left), (other_kind, right) = value_of(one), value_of(other)
    except IllTyped:
        return None
    numbers = ('integer', 'decimal', 'float', 'double')
    if kind in numbers and other_kind in numbers:
        # Both get the type that comes later in the row.
        common = numbers[max(numbers.index(kind), numbers.index(other_kind))]
        if common in ('float', 'double'):
            left, right = (value if own in ('float', 'double') else (single if common == 'float' else float)(str(value))
                           for own, value in ((kind, left), (other_kind, right)))
    elif kind != other_kind or kind == 'other':
        return None
    if kind == 'dateTime':
        if left[0] != right[0]:
            raise ValueError('a comparison that depends on the time zone of the product')
        left, right = left[1], right[1]
    return -1 if left < right else 1 if left > right else 0 if left == right else None


def text_of(term) -> str | None:
    return None if isinstance(term, ox.BlankNode) else term.value


def members(graph: Graph, node) -> list | None:
    """The members of a SHACL list, or None if the node is none."""
    found, seen = [], set()
    while True:
        if isinstance(node, ox.Literal) or node in seen:
            return None
        seen.add(node)
        first, rest = graph.all(node, RDF + 'first'), graph.all(node, RDF + 'rest')
        if node == NIL:
            return None if first or rest else found
        if len(first) != 1 or len(rest) != 1:
            return None
        found += first
        node = rest[0]


class Validator:
    def __init__(self, data: Graph, shapes: Graph) -> None:
        self.data, self.shapes = data, shapes

    def results(self) -> Iterator[Result]:
        for fact in self.shapes.find(None, SH + 'targetSubjectsOf'):
            focus_nodes = {found.subject for found in self.data.find(None, fact.object.value)}
            for focus, shape in itertools.product(focus_nodes, self.shapes.all(fact.subject, SH + 'property')):
                values = self.values(focus, self.shapes.one(shape, SH + 'path'))
                severity = self.shapes.one(shape, SH + 'severity') or ox.NamedNode(SH + 'Violation')
                yield from ((focus, value, component, severity) for value, component in self.broken(shape, values))

    def values(self, focus, path) -> set:
        choice = self.shapes.one(path, SH + 'alternativePath')
        steps = self.shapes.items(choice) if choice else [path]
        return {value for step in steps for value in self.data.all(focus, step.value)}

    def broken(self, shape, values: set) -> Iterator[tuple]:
        for fact in self.shapes.find(shape):
            name, parameter = fact.predicate.value.removeprefix(SH), fact.object
            component = f'{name[:1].upper()}{name[1:]}'
            if name in ('path', 'flags', 'severity') or fact.predicate.value == RDF + 'type':
                continue
            if name in ('minCount', 'maxCount', 'hasValue'):
                if not {'minCount': lambda: len(values) >= int(parameter.value), 'maxCount': lambda: len(values) <= int(parameter.value),
                        'hasValue': lambda: parameter in values}[name]():
                    yield None, component
                continue
            yield from ((value, component) for value in values if not self.is_right(name, parameter, value, shape))

    def is_right(self, name: str, parameter, value, shape) -> bool:
        if name in ('minExclusive', 'minInclusive', 'maxExclusive', 'maxInclusive'):
            allowed = {(1 if name.startswith('min') else -1)} | ({0} if name.endswith('Inclusive') else set())
            return order(value, parameter) in allowed
        if name in ('minListLength', 'maxListLength', 'uniqueMembers', 'memberShape'):
            return self.is_right_list(name, parameter, members(self.data, value))
        if name == 'datatype':
            try:
                return isinstance(value, ox.Literal) and value.datatype == parameter and bool(value_of(value))
            except IllTyped:
                return False
        if name == 'in':
            return value in self.shapes.items(parameter)
        if name == 'nodeKind':
            return parameter.value == SH + 'Literal' and isinstance(value, ox.Literal)
        text = text_of(value)
        if text is None:
            return False
        if name == 'pattern':
            flags = self.shapes.one(shape, SH + 'flags')
            return Pattern(parameter.value, flags.value if flags else '').matches(text)
        return {'minLength': len(text) >= int(parameter.value), 'maxLength': len(text) <= int(parameter.value)}[name] \
            if name.endswith('Length') else self.unknown(name)

    def is_right_list(self, name: str, parameter, found: list | None) -> bool:
        if found is None:
            return False
        if name == 'memberShape':
            return all(not any(self.broken(parameter, {member})) for member in set(found))
        if name == 'uniqueMembers':
            return parameter.value != 'true' or len(set(found)) == len(found)
        return len(found) >= int(parameter.value) if name == 'minListLength' else len(found) <= int(parameter.value)

    @staticmethod
    def unknown(name: str) -> bool:
        raise ValueError(f'sh:{name} is not in the small validator')


class RulesEngine:
    """The algorithm in https://www.w3.org/TR/shacl12-inference-rules/#rules-execution, for SPARQL rules."""

    def __init__(self, data: Graph, rules: Graph) -> None:
        self.data, self.rules = data, rules
        self.base = self.triples(data.find())
        self.inferred: set[ox.Triple] = set()

    @staticmethod
    def triples(facts) -> set[ox.Triple]:
        return {ox.Triple(fact.subject, fact.predicate, fact.object) for fact in facts}

    def number(self, rule, word: str) -> Decimal:
        found = self.rules.one(rule, SH + word)
        return Decimal(found.value) if found else Decimal(0)

    def is_true(self, rule, word: str) -> bool:
        found = self.rules.one(rule, SH + word)
        return found is not None and found.value == 'true'

    def run(self) -> set[ox.Triple]:
        active = [fact.subject for fact in self.rules.find(None, RDF + 'type', ox.NamedNode(SH + 'SPARQLRule'))
                  if not self.is_true(fact.subject, 'deactivated')]
        for layer in sorted({self.number(rule, 'layer') for rule in active}):
            rules = [rule for rule in active if self.number(rule, 'layer') == layer]
            self.iterate([rule for rule in rules if self.is_true(rule, 'runOnce')])
            while self.iterate([rule for rule in rules if not self.is_true(rule, 'runOnce')]):
                pass
        return self.inferred

    def iterate(self, rules: list) -> bool:
        """One round. True if it added something."""
        before = len(self.inferred)
        for place in sorted({self.number(rule, 'order') for rule in rules}):
            store = ox.Store()
            store.extend(ox.Quad(fact.subject, fact.predicate, fact.object) for fact in self.base | self.inferred)
            new = {triple for rule in rules if self.number(rule, 'order') == place for triple in self.execute(rule, store)}
            self.inferred |= new - self.base
        return len(self.inferred) > before

    def execute(self, rule, store: ox.Store) -> Iterator[ox.Triple]:
        query = self.rules.one(rule, SH + 'construct').value
        shapes = [fact.subject for fact in self.rules.find(None, SH + 'rule', rule)]
        if not shapes:
            yield from store.query(query)
        for focus in {focus for shape in shapes for focus in self.targets(shape, store)}:
            yield from store.query(query.replace('$this', str(focus)))

    def targets(self, shape, store: ox.Store) -> set:
        found = set(self.rules.all(shape, SH + 'targetNode'))
        for target in self.rules.all(shape, SH + 'targetClass'):
            found |= {row['node'] for row in store.query(
                f'SELECT ?node WHERE {{ ?node <{RDF}type>/<{RDFS}subClassOf>* {target} }}')}
        return found
