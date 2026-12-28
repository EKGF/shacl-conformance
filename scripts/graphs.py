"""Graphs in memory, with an index. Needs pyoxigraph."""
from __future__ import annotations

import collections
from collections.abc import Iterator

import pyoxigraph as ox

RDF = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#'
RDFS = 'http://www.w3.org/2000/01/rdf-schema#'
SH = 'http://www.w3.org/ns/shacl#'
NIL = ox.NamedNode(RDF + 'nil')
STEPS = ('inversePath', 'alternativePath', 'zeroOrMorePath', 'oneOrMorePath', 'zeroOrOnePath')
PATHS = tuple(SH + step for step in STEPS)


def terms(term) -> Iterator:
    """A term, and the terms in it if it is a triple."""
    yield term
    if isinstance(term, ox.Triple):
        for part in (term.subject, term.predicate, term.object):
            yield from terms(part)


def renamed(term, names: dict[ox.BlankNode, ox.BlankNode]):
    """A term with other blank nodes."""
    if isinstance(term, ox.Triple):
        return ox.Triple(renamed(term.subject, names), term.predicate, renamed(term.object, names))
    return names.get(term, term)


class Graph:
    """The triples of one Turtle file.

    Not `pyoxigraph.Store`: that changes literals, for instance "300"^^xsd:byte into an xsd:integer.
    """

    def __init__(self, content: bytes, address: str) -> None:
        self.content, self.address = content, address
        parsed = ox.parse(content, format=ox.RdfFormat.TURTLE, base_iri=address)
        self.facts = list({(fact.subject, fact.predicate, fact.object): fact for fact in parsed}.values())
        self.about, self.having = collections.defaultdict(list), collections.defaultdict(list)
        for fact in self.facts:
            self.about[fact.subject].append(fact)
            self.having[fact.predicate.value].append(fact)

    def find(self, subject=None, predicate: str | None = None, value=None) -> Iterator[ox.Quad]:
        if subject is not None:
            facts = self.about.get(subject, [])
        elif predicate is not None:
            facts = self.having.get(predicate, [])
        else:
            facts = self.facts
        return (fact for fact in facts
                if predicate in (None, fact.predicate.value) and value in (None, fact.object))

    def all(self, subject, predicate: str) -> list:
        return [fact.object for fact in self.find(subject, predicate)]

    def one(self, subject, predicate: str):
        """The only value, or None if there is no value."""
        found = self.all(subject, predicate)
        if len(found) > 1:
            raise ValueError(f'{self.address}: {subject} has {len(found)} values of {predicate}')
        return found[0] if found else None

    def items(self, node) -> list:
        """The members of a list."""
        return [self.one(cell, RDF + 'first') for cell in self.cells(node)]

    def cells(self, node) -> list:
        """The nodes that make up a list."""
        seen = []
        while node != NIL:
            first, rest = self.all(node, RDF + 'first'), self.all(node, RDF + 'rest')
            if len(first) != 1 or len(rest) != 1 or node in seen:
                raise ValueError(f'{self.address}: a broken list')
            seen.append(node)
            node = rest[0]
        return seen

    def path_facts(self, start) -> list[ox.Quad]:
        """The facts that make up a path: lists, and the words for the other steps."""
        found, todo, seen = [], [start], set()
        while todo:
            node = todo.pop()
            if not isinstance(node, ox.BlankNode) or node in seen:
                continue
            seen.add(node)
            for predicate in (RDF + 'first', RDF + 'rest', *PATHS):
                for fact in self.find(node, predicate):
                    found.append(fact)
                    todo.append(fact.object)
        return found


def canonical(facts: list[ox.Quad]) -> bytes:
    """Facts as sorted N-Quads. The labels of the reader differ in each run; canonical labels don't."""
    data = ox.Dataset(facts)
    data.canonicalize(ox.CanonicalizationAlgorithm.UNSTABLE)
    return ''.join(sorted(ox.serialize([fact], format=ox.RdfFormat.N_QUADS).decode() for fact in data)).encode()
