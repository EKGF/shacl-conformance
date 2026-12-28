"""Compares two validation reports by the rule of the W3C, and two steps that are stricter. Needs pyoxigraph.

`conformance-core` has the judge that counts. This is a second one, written apart, so that a mistake in one of them is seen.
docs/reports.md explains the rule.

A report is N-Quads: the report in the default graph and, if the product can, the input that it read in <urn:conformance:data> and
<urn:conformance:shapes>. A blank node has the same label in all of them.
"""
from __future__ import annotations

import collections
import hashlib
from dataclasses import dataclass

import pyoxigraph as ox

from graphs import NIL, RDF, SH, STEPS

COUNTED = ('focusNode', 'resultSeverity', 'sourceConstraint', 'sourceConstraintComponent', 'sourceShape', 'value')
ANY_BLANK = ox.NamedNode('urn:any-blank-node')


class BadReport(Exception):
    """The report breaks a rule that every report must follow."""


@dataclass(frozen=True)
class Outcome:
    # The reports are the same by the rule of the W3C.
    is_same: bool
    # Both say the same about conformance.
    is_same_answer: bool
    # The blank nodes are those of the input. None if one of the reports came without its input, or with another one: then nobody can say.
    is_same_place: bool | None

    @property
    def is_right(self) -> bool:
        return self.is_same and self.is_same_place is not False


class Report:
    def __init__(self, content: bytes) -> None:
        self.facts: dict = collections.defaultdict(list)
        self.input: set = set()
        for fact in ox.parse(content, format=ox.RdfFormat.N_QUADS):
            if isinstance(fact.graph_name, ox.DefaultGraph):
                self.facts[fact.subject].append((fact.predicate.value, fact.object))
            else:
                self.input.add((fact.subject, fact.predicate, fact.object))
        kind = (RDF + 'type', ox.NamedNode(SH + 'ValidationReport'))
        roots = [node for node, facts in self.facts.items() if kind in facts]
        if len(roots) != 1:
            raise BadReport(f'{len(roots)} nodes of the type sh:ValidationReport, not 1')
        self.root = roots[0]
        self.results = self.all(self.root, SH + 'result')

    def all(self, node, predicate: str) -> list:
        return [value for word, value in self.facts.get(node, []) if word == predicate]

    def answer(self) -> list:
        return self.all(self.root, SH + 'conforms')

    def path(self, node, inside: tuple = ()) -> str:
        """A path as text, by its structure. The labels of blank nodes don't count."""
        if isinstance(node, ox.NamedNode):
            return str(node)
        if node in inside:
            raise BadReport('a path that contains itself')
        inside = (*inside, node)
        if self.all(node, RDF + 'first'):
            return '(' + ' '.join(self.path(item, inside) for item in self.items(node)) + ')'
        for step in STEPS:
            for value in self.all(node, SH + step):
                return f'[{step} {self.path(value, inside)}]'
        raise BadReport('sh:resultPath has a node that is no path')

    def items(self, node) -> list:
        found, seen = [], set()
        while node != NIL:
            first, rest = self.all(node, RDF + 'first'), self.all(node, RDF + 'rest')
            if node in seen or len(first) != 1 or len(rest) != 1:
                raise BadReport('a broken list')
            seen.add(node)
            found.append(first[0])
            node = rest[0]
        return found

    def input_as_text(self) -> str:
        """The same text for the same input, whatever its labels are."""
        data = ox.Dataset(ox.Quad(*fact) for fact in self.input)
        data.canonicalize(ox.CanonicalizationAlgorithm.UNSTABLE)
        return '\n'.join(sorted(map(str, data)))

    def places(self) -> dict:
        """A name for each blank node of the input, made from what the input says about it."""
        blank = {term for subject, _, value in self.input for term in (subject, value) if isinstance(term, ox.BlankNode)}
        names, count = dict.fromkeys(blank, ''), 0
        while True:
            seen = collections.defaultdict(list)
            for subject, predicate, value in self.input:
                if subject in blank:
                    seen[subject].append(f'> {predicate} {names.get(value, value)}')
                if value in blank:
                    seen[value].append(f'< {predicate} {names.get(subject, subject)}')
            names = {node: hashlib.sha256(repr((sorted(seen[node]), names[node])).encode()).hexdigest() for node in blank}
            if len(set(names.values())) == count:
                return names
            count = len(set(names.values()))

    def view(self, messages: set, extra: set, places: dict | None) -> set[str]:
        """What counts, with canonical labels."""
        facts, root = [], ox.BlankNode()

        def add(node, word: str, value) -> None:
            facts.append(ox.Quad(node, ox.NamedNode(SH + word), value))

        def placed(term, word: str):
            if places is None or not isinstance(term, ox.BlankNode):
                return term
            return ANY_BLANK if word == 'sourceConstraint' else ox.NamedNode('urn:place:' + places.get(term, 'unknown'))
        for word in ('conforms', *extra):
            for value in self.all(self.root, SH + word):
                add(root, word, value)
        for result in self.results:
            node = ox.BlankNode()
            add(root, 'result', node)
            for word in COUNTED:
                for value in self.all(result, SH + word):
                    add(node, word, placed(value, word))
            for path in self.all(result, SH + 'resultPath'):
                add(node, 'resultPath', ox.Literal(self.path(path)))
            for message in self.all(result, SH + 'resultMessage'):
                if message in messages:
                    add(node, 'resultMessage', message)
        data = ox.Dataset(facts)
        data.canonicalize(ox.CanonicalizationAlgorithm.UNSTABLE)
        return {str(fact) for fact in data}


def compare(expected: bytes, actual: bytes) -> Outcome:
    wanted, given = Report(expected), Report(actual)
    messages = {message for result in wanted.results for message in wanted.all(result, SH + 'resultMessage')}
    # The rule of the W3C drops this from the report of the product only. Then no product could ever be right.
    extra = {'conformanceDisallows'} if wanted.all(wanted.root, SH + 'conformanceDisallows') else set()
    place = None
    if wanted.input and given.input and wanted.input_as_text() == given.input_as_text():
        place = wanted.view(messages, extra, wanted.places()) == given.view(messages, extra, given.places())
    return Outcome(is_same=wanted.view(messages, extra, None) == given.view(messages, extra, None),
                   is_same_answer=wanted.answer() == given.answer(), is_same_place=place)
