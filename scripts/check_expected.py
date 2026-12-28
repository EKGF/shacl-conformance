# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Do the expected results of the W3C hold together? Do they name nodes, shapes and constraints that exist?

    uv run scripts/check_expected.py <clone of https://github.com/w3c/data-shapes>

Some results look odd and are right. EXPLAINED has the number of each, so a new one is seen. docs/w3c.md says why they are right.
"""
from __future__ import annotations

import sys
import tomllib
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pyoxigraph as ox

from graphs import PATHS, RDF, SH, Graph
from suite_files import ROOT
from w3c_tests import FAILURE, MF, PAGES, Clone, Test, Tests

BOOLEAN = 'http://www.w3.org/2001/XMLSchema#boolean'
WORDS = {RDF + 'type', *(SH + word for word in (
    'focusNode', 'resultPath', 'resultSeverity', 'sourceConstraint', 'sourceConstraintComponent', 'sourceShape', 'value', 'resultMessage'))}
LEVELS = {SH + level for level in ('Info', 'Warning', 'Violation')}
# How many tests have each oddity.
EXPLAINED = {
    'a path, but the source shape has none': 16,
    'another severity than that of the source shape': 6,
    'a focus node that is only in the shapes graph': 1,
    'a value that is not in the data': 5,
    'the same result more than once': 11,
    'another path than that of the source shape': 1,
    'no facts are expected': 2,
    'no nodes are expected': 28,
    'the same node more than once': 7,
}


def terms(term) -> Iterator:
    yield term
    if isinstance(term, ox.Triple):
        for part in (term.subject, term.predicate, term.object):
            yield from terms(part)


class Vocabulary:
    """The constraint components of SHACL, with the parameters that each needs."""

    def __init__(self, graph: Graph) -> None:
        self.graph = graph
        kind = ox.NamedNode(SH + 'ConstraintComponent')
        self.components = {fact.subject for fact in graph.find(None, RDF + 'type', kind)}

    @staticmethod
    def needs(graph: Graph, component) -> set[str]:
        found = set()
        for parameter in graph.all(component, SH + 'parameter'):
            if not any(value.value == 'true' for value in graph.all(parameter, SH + 'optional')):
                found |= {path.value for path in graph.all(parameter, SH + 'path')}
        return found


class Input:
    """A graph without what only writes down the test: the action and the expected result."""

    def __init__(self, graph: Graph) -> None:
        self.graph, own = graph, set()
        for fact in graph.find(None, MF + 'result'):
            own |= {fact.subject, fact.object, *graph.all(fact.subject, MF + 'action')}
            own |= {step.subject for step in graph.path_facts(fact.object)}
            for result in graph.all(fact.object, SH + 'result'):
                own.add(result)
                for path in graph.all(result, SH + 'resultPath'):
                    own |= {path, *(step.subject for step in graph.path_facts(path))}
        own -= {FAILURE, ox.NamedNode(RDF + 'nil')}
        self.facts = [fact for fact in graph.find() if fact.subject not in own and not fact.predicate.value.startswith(MF)]
        self.nodes = {term for fact in self.facts for part in (fact.subject, fact.predicate, fact.object) for term in terms(part)}
        self.subjects = {fact.subject for fact in self.facts}


class ReportCheck:
    """Finds what is odd about one expected report."""

    def __init__(self, test: Test, vocabulary: Vocabulary) -> None:
        self.graph, self.report, self.vocabulary = test.manifest, test.result, vocabulary
        clone = test.tests.clone
        self.data, self.shapes = Input(clone.graph(test.data)), Input(clone.graph(test.shapes))
        self.is_first_version = test.tests.is_first_version

    def odd(self) -> Iterator[str]:
        if self.graph.all(self.report, RDF + 'type') != [ox.NamedNode(SH + 'ValidationReport')]:
            yield 'the report has no type'
        results = self.graph.all(self.report, SH + 'result')
        if not self.answer_fits(results):
            yield 'sh:conforms does not fit the results'
        seen = Counter()
        for result in results:
            yield from self.odd_result(result)
            facts = [(fact.predicate.value, fact.object) for fact in self.graph.find(result)]
            key = frozenset((word, self.path(self.graph, value) if word == SH + 'resultPath' else value) for word, value in facts)
            seen[key] += 1
        if any(number > 1 for number in seen.values()):
            yield 'the same result more than once'

    def answer_fits(self, results: list) -> bool:
        answers = self.graph.all(self.report, SH + 'conforms')
        if len(answers) != 1 or answers[0].datatype.value != BOOLEAN or answers[0].value not in ('true', 'false'):
            return False
        severities = {severity.value for result in results for severity in self.graph.all(result, SH + 'resultSeverity')}
        chosen = {severity.value for severity in self.graph.all(self.report, SH + 'conformanceDisallows')}
        if self.is_first_version:
            is_wrong = bool(results)
        elif chosen:
            is_wrong = bool(severities & chosen)
        else:
            # Since 1.2, sh:Debug and sh:Trace don't stop conformance.
            is_wrong = any(severity in LEVELS or not severity.startswith(SH) for severity in severities)
        return (answers[0].value == 'false') == is_wrong

    def odd_result(self, result) -> Iterator[str]:
        def values(word: str) -> list:
            return self.graph.all(result, SH + word)
        if self.graph.all(result, RDF + 'type') != [ox.NamedNode(SH + 'ValidationResult')]:
            yield 'a result has no type'
        if extra := {fact.predicate.value for fact in self.graph.find(result)} - WORDS:
            yield f'a result has {extra}'
        for word in ('focusNode', 'resultSeverity', 'sourceConstraintComponent', 'sourceShape'):
            if len(values(word)) != 1:
                yield f'a result has {len(values(word))} values of sh:{word}'
                return
        for word in ('value', 'resultPath', 'sourceConstraint'):
            if len(values(word)) > 1:
                yield f'a result has more than one sh:{word}'
        (focus,), (shape,), (component,) = values('focusNode'), values('sourceShape'), values('sourceConstraintComponent')
        if focus not in self.data.nodes:
            yield 'a focus node that is only in the shapes graph' if focus in self.shapes.nodes else 'an unknown focus node'
        if any(value not in self.data.nodes | {focus} for value in values('value')):
            yield 'a value that is not in the data'
        if any(not isinstance(node, ox.BlankNode) and node not in self.shapes.nodes for node in values('sourceConstraint')):
            yield 'an unknown source constraint'
        if shape not in self.shapes.subjects:
            yield 'an unknown source shape'
            return
        yield from self.odd_for_shape(shape, component, values)

    def odd_for_shape(self, shape, component, values) -> Iterator[str]:
        graph = self.shapes.graph
        # One test gives its component a subclass of sh:ConstraintComponent that is not in the suite. Every component has parameters.
        own = {fact.subject for fact in graph.find(None, SH + 'parameter')}
        if component not in self.vocabulary.components | own:
            yield f'an unknown component {component}'
        # A constraint can also be a triple that a reifier speaks about.
        has = {fact.predicate.value for fact in graph.find(shape)} | {
            fact.object.predicate.value for fact in graph.find()
            if isinstance(fact.object, ox.Triple) and fact.object.subject == shape}
        needs = self.vocabulary.needs(self.vocabulary.graph, component) | self.vocabulary.needs(graph, component)
        if component.value != SH + 'SPARQLConstraintComponent' and not needs <= has:
            yield f'the source shape has no {needs - has}'
        paths, steps = graph.all(shape, SH + 'path'), values('resultPath')
        if steps and not paths:
            yield 'a path, but the source shape has none'
        elif paths and not steps:
            yield 'no path, but the source shape has one'
        elif paths and self.path(graph, paths[0]) != self.path(self.graph, steps[0]):
            yield 'another path than that of the source shape'
        if values('resultSeverity') != (graph.all(shape, SH + 'severity') or [ox.NamedNode(SH + 'Violation')]):
            yield 'another severity than that of the source shape'

    def path(self, graph: Graph, node):
        """A path by its structure."""
        if isinstance(node, ox.NamedNode):
            return node.value
        if graph.all(node, RDF + 'first'):
            return tuple(self.path(graph, item) for item in graph.items(node))
        (step, value), = ((step, value) for step in PATHS for value in graph.all(node, step))
        return step, self.path(graph, value)


def odd(test: Test, vocabulary: Vocabulary) -> Iterator[str]:
    if test.is_failure:
        return
    if test.type == 'Validate':
        yield from ReportCheck(test, vocabulary).odd()
        return
    word = 'facts' if test.type == 'Infer' else 'nodes'
    if not test.expected:
        yield f'no {word} are expected'
    if len(set(test.expected)) != len(test.expected):
        yield 'the same fact more than once' if word == 'facts' else 'the same node more than once'
    if word == 'facts':
        there = {(fact.subject, fact.predicate, fact.object) for fact in test.tests.clone.graph(test.data).find()}
        if any((fact.subject, fact.predicate, fact.object) in there for fact in test.expected):
            yield 'an expected fact is in the data already'


def main() -> int:
    source = tomllib.loads((ROOT / 'sources/w3c.toml').read_text(encoding='utf-8'))
    clone = Clone(Path(sys.argv[1]), source['commit'])
    clone.load('shacl12-vocabularies')
    vocabulary = Vocabulary(clone.graph(PAGES + 'shacl12-vocabularies/shacl.ttl'))
    found, number = Counter(), 0
    for folder, is_first_version in (('data-shapes-test-suite', True), ('shacl12-test-suite', False)):
        tests = Tests(clone, folder, is_first_version)
        tests.cases({})
        for test in tests.tests:
            number += 1
            for oddity in set(odd(test, vocabulary)):
                found[oddity] += 1
                if oddity not in EXPLAINED:
                    print(f'{folder}: {test.name}: {oddity}')
    for oddity in sorted(found.keys() | EXPLAINED):
        print(f'{found[oddity]:>4}  {oddity}')
    is_right = found == EXPLAINED
    print(f'{number} tests: ' + ('nothing that is not explained' if is_right else 'these are not the explained numbers'))
    return 0 if is_right else 1


if __name__ == '__main__':
    sys.exit(main())
