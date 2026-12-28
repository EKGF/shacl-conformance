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
DISALLOWED = {SH + word for word in ('Violation', 'Warning', 'Info')}
BASE = ox.NamedNode('urn:graph:base')
# What is not a constraint on each value.
OTHERS = ('path', 'flags', 'severity', 'condition', 'property', 'sparql', 'targetNode', 'targetWhere', 'targetSubjectsOf')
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


def regex(text, pattern, flags=None):
    try:
        found = Pattern(pattern.value, flags.value if flags else '').matches(text.value)
    except (ValueError, IndexError):
        return None
    return ox.Literal(found)


def replace(text, pattern, replacement):
    return ox.Literal(Pattern(pattern.value).replace(text.value, replacement.value))


def ask(store: ox.Store, query: str, values: dict[str, object]):
    """Evaluates a query with values from outside: each one is written into the text of the query.

    That is right if each group with such a variable has a pattern of its own, as in our cases. Then the value that SHACL joins to the
    pattern is there for the whole group. Patterns of texts are read here, as those of other languages differ from XPath. The name of a
    blank node gets a text of its own for each solution, as the library gives all solutions the same node.
    """
    for name, value in values.items():
        query = re.sub(rf'(SELECT(?: \$\w+)*) \${name}\b', lambda found: f'{found[1]} ({value} AS ?{name})', query)
        query = re.sub(rf'GROUP BY \${name}\b', lambda _: f'GROUP BY ({value})', query)
        query = re.sub(rf'\${name}\b', lambda _: str(value), query)
    for name in ('REGEX', 'REPLACE'):
        query = re.sub(rf'\b{name} ?\(', f'<urn:{name}>(', query)
    if 'BNODE("' in query:
        query = query.replace('BIND (BNODE("', 'BIND (STRUUID() AS ?solution) BIND (BNODE("', 1)
        query = re.sub(r'BNODE\(("\w+")\)', r'BNODE(CONCAT(\1, ?solution))', query)
    own = {ox.NamedNode('urn:REGEX'): regex, ox.NamedNode('urn:REPLACE'): replace}
    return store.query(query.replace('NOW()', '"2026-01-01T00:00:00Z"^^<http://www.w3.org/2001/XMLSchema#dateTime>'),
                       custom_functions=own)


class Validator:
    def __init__(self, data: Graph, shapes: Graph, every: bool = False) -> None:
        """`every` is SHACL 1.0: every result counts. Since 1.2 the severity decides."""
        self.data, self.shapes, self.every = data, shapes, every
        self.store = ox.Store()
        self.store.extend(ox.Quad(fact.subject, fact.predicate, fact.object) for fact in data.facts)

    def results(self) -> Iterator[Result]:
        for shape, focus in {(shape, focus) for shape, nodes in self.targets() for focus in nodes}:
            yield from self.checked(shape, focus)

    def targets(self) -> Iterator[tuple]:
        for fact in self.shapes.find():
            word = fact.predicate.value.removeprefix(SH)
            if word == 'targetSubjectsOf':
                yield fact.subject, {found.subject for found in self.data.find(None, fact.object.value)}
            elif word == 'targetNode':
                yield fact.subject, {fact.object}
            elif word == 'targetWhere':
                nodes = {node for found in self.data.facts for node in (found.subject, found.object)}
                yield fact.subject, {node for node in nodes if self.conforms(fact.object, node)}

    def counts(self, results) -> bool:
        return any(self.every or severity.value in DISALLOWED for *_, severity in results)

    def conforms(self, shape, node) -> bool:
        """A shape about which nothing is said has no constraints, so each node conforms."""
        return not self.counts(self.checked(shape, node))

    def checked(self, shape, focus) -> Iterator[Result]:
        """The results of one node against one shape."""
        if not all(self.conforms(condition, focus) for condition in self.shapes.all(shape, SH + 'condition')):
            return
        path = self.shapes.one(shape, SH + 'path')
        severity = self.shapes.one(shape, SH + 'severity') or ox.NamedNode(SH + 'Violation')
        for value, component in self.broken(shape, self.values(focus, path) if path else {focus}):
            yield focus, value, component, severity
        for inner in self.shapes.all(shape, SH + 'property'):
            yield from self.checked(inner, focus)
        for query in self.shapes.all(shape, SH + 'sparql'):
            for _ in ask(self.store, self.shapes.one(query, SH + 'select').value, {'this': focus}):
                yield focus, focus, 'SPARQL', severity
        for component, values in self.components(shape):
            if self.shapes.one(component, SH + 'nodeValidator'):
                query = self.shapes.one(self.shapes.one(component, SH + 'nodeValidator'), SH + 'select').value
                found = len(list(ask(self.store, query, values | {'this': focus})))
            else:
                query = self.shapes.one(self.shapes.one(component, SH + 'validator'), SH + 'ask').value
                found = not bool(ask(self.store, query, values | {'this': focus, 'value': focus}))
            yield from ((focus, focus, component.value, severity) for _ in range(found))

    def components(self, shape) -> Iterator[tuple]:
        """The constraint components that the shape uses, with the values of their parameters."""
        for fact in self.shapes.find(None, RDF + 'type', ox.NamedNode(SH + 'ConstraintComponent')):
            paths = [self.shapes.one(one, SH + 'path').value for one in self.shapes.all(fact.subject, SH + 'parameter')]
            values = {re.split('[/#]', path)[-1]: self.shapes.one(shape, path) for path in paths}
            if all(values.values()):
                yield fact.subject, values

    def values(self, focus, path) -> set:
        choice = self.shapes.one(path, SH + 'alternativePath')
        steps = self.shapes.items(choice) if choice else [path]
        return {value for step in steps for value in self.data.all(focus, step.value)}

    def broken(self, shape, values: set) -> Iterator[tuple]:
        for fact in self.shapes.find(shape):
            name, parameter = fact.predicate.value.removeprefix(SH), fact.object
            if not fact.predicate.value.startswith(SH) or name in OTHERS:
                continue
            component = f'{name[:1].upper()}{name[1:]}'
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
        if name in ('node', 'not'):
            return self.conforms(parameter, value) == (name == 'node')
        if name in ('or', 'xone'):
            found = sum(self.conforms(one, value) for one in self.shapes.items(parameter))
            return found == 1 if name == 'xone' else found > 0
        if name == 'datatype':
            try:
                return isinstance(value, ox.Literal) and value.datatype == parameter and bool(value_of(value))
            except IllTyped:
                return False
        if name == 'in':
            return value in self.shapes.items(parameter)
        if name == 'nodeKind':
            return (parameter.value == SH + 'Literal') == isinstance(value, ox.Literal)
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
    """The algorithm in https://www.w3.org/TR/shacl12-inference-rules/#rules-execution, for SPARQL rules and their templates."""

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
        kinds = [ox.NamedNode(SH + 'SPARQLRule'),
                 *(fact.subject for fact in self.rules.find(None, RDF + 'type', ox.NamedNode(SH + 'SPARQLRuleTemplate')))]
        active = [fact.subject for kind in kinds for fact in self.rules.find(None, RDF + 'type', kind)
                  if not self.is_true(fact.subject, 'deactivated')]
        for layer in sorted({self.number(rule, 'layer') for rule in active}):
            rules = [rule for rule in active if self.number(rule, 'layer') == layer]
            self.iterate([rule for rule in rules if self.is_true(rule, 'runOnce')])
            while self.iterate([rule for rule in rules if not self.is_true(rule, 'runOnce')]):
                pass
        return self.inferred - self.temporary()

    def temporary(self) -> set[ox.Triple]:
        """The temporary facts, with all that is said about them."""
        marks = {fact.subject for fact in self.inferred if fact.predicate.value == SH + 'tempTriple' and fact.object.value == 'true'}
        about = {fact for fact in self.inferred if fact.subject in marks}
        return about | {fact.object for fact in about if fact.predicate.value == RDF + 'reifies'}

    def iterate(self, rules: list) -> bool:
        """One round. True if it added something."""
        before = len(self.inferred)
        for place in sorted({self.number(rule, 'order') for rule in rules}):
            store = ox.Store()
            store.extend(ox.Quad(fact.subject, fact.predicate, fact.object) for fact in self.base | self.inferred)
            store.extend(ox.Quad(fact.subject, fact.predicate, fact.object, BASE) for fact in self.base)
            new = {triple for rule in rules if self.number(rule, 'order') == place for triple in self.execute(rule, store)}
            self.inferred |= new - self.base
        return len(self.inferred) > before

    def execute(self, rule, store: ox.Store) -> Iterator[ox.Triple]:
        query, values = self.rules.one(rule, SH + 'construct'), {}
        if query is None:
            template = self.rules.one(rule, RDF + 'type')
            query = self.rules.one(template, SH + 'construct')
            paths = [self.rules.one(one, SH + 'path').value for one in self.rules.all(template, SH + 'parameter')]
            values = {re.split('[/#]', path)[-1]: self.rules.one(rule, path) for path in paths}
        shapes = [fact.subject for fact in self.rules.find(None, SH + 'rule', rule)]
        if not shapes:
            yield from ask(store, query.value, values)
        for focus in {focus for shape in shapes for focus in self.targets(shape, store) if self.meets(rule, focus, store)}:
            yield from ask(store, query.value, values | {'this': focus})

    def meets(self, rule, focus, store: ox.Store) -> bool:
        """If the node conforms to the conditions of the rule, by the facts that are there now."""
        now = Graph(ox.serialize(store.quads_for_pattern(None, None, None, ox.DefaultGraph()), format=ox.RdfFormat.TURTLE), 'urn:base')
        validator = Validator(now, self.rules)
        return all(validator.conforms(condition, focus) for condition in self.rules.all(rule, SH + 'condition'))

    def targets(self, shape, store: ox.Store) -> set:
        found = set(self.rules.all(shape, SH + 'targetNode'))
        for target in self.rules.all(shape, SH + 'targetSubjectsOf'):
            found |= {fact.subject for fact in store.quads_for_pattern(None, target, None, ox.DefaultGraph())}
        for target in self.rules.all(shape, SH + 'targetClass'):
            found |= {row['node'] for row in store.query(
                f'SELECT ?node WHERE {{ ?node <{RDF}type>/<{RDFS}subClassOf>* {target} }}')}
        return found
