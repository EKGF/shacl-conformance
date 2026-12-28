# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Do the labels of the blank nodes in the expected files tell the truth?

    uv run scripts/check_labels.py

An expected file can have the input too, as named graphs. A blank node of the result then has the label of a node of the input only
if it is that node. The tests of the W3C are often one document with the input and the expected result. A node that is only there to
write down the result is not a node of the input: a product makes a new one.
"""
from __future__ import annotations

import collections
import json
import sys
from collections.abc import Iterator
from pathlib import Path

import pyoxigraph as ox

from graphs import PATHS, RDF, SH, Graph, canonical, terms
from suite_files import SUITES

RESULT = 'http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#result'
GRAPHS = {'data': 'urn:conformance:data', 'shapes': 'urn:conformance:shapes', 'rules': 'urn:conformance:shapes'}
ANSWERS = ('report', 'facts', 'nodes')
# The words that write down a result: lists, paths and reports.
WORDS = {RESULT, RDF + 'first', RDF + 'rest', *PATHS, *(SH + word for word in (
    'conforms', 'conformanceDisallows', 'result', 'focusNode', 'resultPath', 'resultSeverity', 'resultMessage', 'sourceShape',
    'sourceConstraint', 'sourceConstraintComponent', 'value', 'detail'))}
REPORT_TYPES = {ox.NamedNode(SH + 'ValidationReport'), ox.NamedNode(SH + 'ValidationResult')}


def blank_nodes(facts: list[ox.Quad]) -> set[ox.BlankNode]:
    return {term for fact in facts for part in (fact.subject, fact.object) for term in terms(part) if isinstance(term, ox.BlankNode)}


def nodes_of_the_input(facts: list[ox.Quad]) -> set[ox.BlankNode]:
    """The blank nodes that a document mentions outside its expected result."""
    about = collections.defaultdict(list)
    for fact in facts:
        about[fact.subject].append(fact)
    below, todo = set(), [fact.object for fact in facts if fact.predicate.value == RESULT]
    while todo:
        node = todo.pop()
        if isinstance(node, ox.BlankNode) and node not in below:
            below.add(node)
            todo += [fact.object for fact in about[node]]

    def writes_a_result(fact: ox.Quad) -> bool:
        return fact.predicate.value == RESULT or fact.subject in below and (
            fact.predicate.value in WORDS or fact.object in REPORT_TYPES)
    return blank_nodes([fact for fact in facts if not writes_a_result(fact)])


def mistakes(folder: Path, case: dict, check: dict) -> Iterator[str]:
    documents = {document['name']: document for document in case['documents']}
    answer = next((check[word] for word in ANSWERS if word in check), None)
    if answer is None:
        return
    expected = list(ox.parse((folder / documents[answer]['path']).read_bytes(), format=ox.RdfFormat.N_QUADS))
    graphs = collections.defaultdict(list)
    for fact in expected:
        graphs['' if isinstance(fact.graph_name, ox.DefaultGraph) else fact.graph_name.value].append(fact)
    result, seen, wanted = graphs.pop('', []), set(), {}
    # If the data and the shapes are one document, it is there once, as the data.
    for word in ('rules', 'shapes', 'data'):
        if word in check:
            wanted = {graph: name for graph, name in wanted.items() if name != check[word]} | {GRAPHS[word]: check[word]}
    if graphs and graphs.keys() - wanted.keys():
        yield f'a graph that is no input: {graphs.keys() - wanted.keys()}'
        return
    for name, facts in graphs.items():
        document = documents[wanted[name]]
        source = Graph((folder / document['path']).read_bytes(), document['base'])
        if canonical([ox.Quad(*fact) for fact in map(tuple_of, facts)]) != canonical(source.facts):
            yield f'<{name}> is another graph than {document["path"]}'
        labels = blank_nodes(facts)
        if labels & seen:
            yield 'the data and the shapes share a blank node'
        seen |= labels
        if wrong := blank_nodes(result) & labels - nodes_of_the_input(facts):
            yield f'{len(wrong)} nodes of the result have a label of the input, but are not in the input'


def tuple_of(fact: ox.Quad) -> tuple:
    return fact.subject, fact.predicate, fact.object


def main() -> int:
    checked, found = 0, []
    for folder in sorted(path.parent for path in SUITES.glob('*/index.json')):
        for case in json.loads((folder / 'index.json').read_text(encoding='utf-8'))['cases']:
            for check in case['checks']:
                checked += any(word in check for word in ANSWERS)
                found += [f'{folder.name} {check["id"]}: {mistake}' for mistake in mistakes(folder, case, check)]
    print(checked, 'expected files')
    print('\n'.join(found) or 'all labels are right')
    return 1 if found or not checked else 0


if __name__ == '__main__':
    sys.exit(main())
