# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Make the suite dash-shacl from a clone of https://github.com/TopQuadrant/shacl.

    uv run scripts/update_dash.py <clone>           write the suite
    uv run scripts/update_dash.py <clone> --check   only compare, and fail if something differs

It takes the commit in sources/dash.toml, and only tests that the W3C doesn't have for SHACL 1.0: Advanced Features, and
four for Core.
Each file is copied byte for byte.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from collections import Counter
from pathlib import Path

import pyoxigraph as ox

import suite_files
from graphs import RDF, RDFS, SH, Graph, canonical
from w3c_tests import OWL, Clone

SOURCES = suite_files.ROOT / 'sources'
REPOSITORY = 'https://github.com/TopQuadrant/shacl'
TESTS, VOCABULARY = 'src/test/resources/sh/tests', 'src/main/resources/rdf/dash.ttl'
CORE = ['shacl10-core', 'shacl12-core']
# The folders and files of this suite, and the profiles of their tests.
FOLDERS = {
    'expression': ['shacl10-af'], 'function': ['shacl10-af'], 'rules': ['shacl10-af'], 'target': ['shacl10-af'],
    'shapedefs': CORE, 'core/property/closed-001.test.ttl': CORE, 'core/property/xone-001.test.ttl': CORE,
}
TITLE = 'Tests of TopQuadrant for SHACL Advanced Features'
DASH = 'http://datashapes.org/dash'
TOOL = {'tool': 'scripts/update_dash.py of shacl-conformance, with pyoxigraph', 'version': ox.__version__}
MISSING = {
    'http://datashapes.org/schema': 'It has the terms of schema.org. The test does not need it.',
    'http://topbraid.org/tosh': 'A vocabulary for the forms of TopBraid. The test does not need it.',
    SH: 'The vocabulary of SHACL. A product knows it already.',
}


class Maker:
    def __init__(self, clone: Clone) -> None:
        self.clone, self.files, self.cases = clone, suite_files.Files(), []
        self.sources = {path: content for folder in FOLDERS for path, content in clone.load(f'{TESTS}/{folder}').items()}
        self.vocabulary = clone.load(VOCABULARY)[VOCABULARY]
        self.graphs = {path: self.graph(content) for path, content in self.sources.items()}
        self.left_out: dict[str, str] = {}

    @staticmethod
    def graph(content: bytes) -> Graph:
        """A graph with the address that its first line names."""
        head = content.split(b'\n', 1)[0].decode()
        address = head.removeprefix('# baseURI: ').strip()
        if address == head:
            raise ValueError(f'no base: {head}')
        return Graph(content, address)

    def make(self) -> None:
        for path in sorted(self.sources):
            if path.endswith('.test.ttl'):
                self.add(path)

    def add(self, path: str) -> None:
        name = path.removeprefix(TESTS + '/').removesuffix('.test.ttl')
        graph = self.graphs[path]
        kinds = {fact.object.value.removeprefix(DASH + '#'): fact.subject for fact in graph.find(None, RDF + 'type')
                 if fact.object.value.startswith(DASH) and fact.object.value.endswith('TestCase')}
        if 'FunctionTestCase' in kinds:
            self.left_out[name] = 'it asks for the value of an expression in SPARQL, not for a report, facts or nodes'
            return
        (kind, test), = kinds.items()
        documents = [self.files.document('test', f'tests/{name}.test.ttl', suite_files.TURTLE, graph.address, graph.content)]
        imports = self.imports(graph, documents)
        if kind == 'InferencingTestCase':
            expected = [ox.Quad(*(graph.one(row, RDF + word) for word in ('subject', 'predicate', 'object')))
                        for row in graph.all(test, DASH + '#expectedResult')]
            question, fields = 'derive', {'data': 'test', 'rules': 'test', 'facts': 'facts'}
        elif kind == 'GraphValidationTestCase':
            expected = self.report(graph, graph.one(test, DASH + '#expectedResult'))
            question = 'conforms' if graph.one(expected[0].subject, SH + 'conforms').value == 'true' else 'violates'
            fields = {'data': 'test', 'shapes': 'test', 'disallowed_severities': None, 'report': 'report'}
        else:
            raise ValueError(f'{name}: unknown kind {kind}')
        answer = list(fields)[-1]
        documents.append(self.files.document(
            answer, f'derived/{name}.{answer}.nq', suite_files.NQUADS, None, canonical(expected),
            {'document': 'test', 'part': f'expected-{answer}', **TOOL}))
        case = 'dash-' + name.replace('/', '-')
        self.cases.append({
            'id': case, 'name': name, 'iri': test.value, 'title': graph.one(ox.NamedNode(graph.address), RDFS + 'label').value,
            'origin': 'product', 'documents': documents, 'imports': imports,
            'checks': [suite_files.check(case, question, fields, self.profiles(path))]})

    @staticmethod
    def profiles(path: str) -> list[str]:
        return next(profiles for folder, profiles in FOLDERS.items() if path.startswith(f'{TESTS}/{folder}'))

    @staticmethod
    def report(graph: Graph, node) -> list[ox.Quad]:
        """The facts of the report. A source shape without a name is `[]`: any blank node, and none in particular."""
        results = graph.all(node, SH + 'result')
        if graph.one(node, SH + 'conforms').value != ('false' if results else 'true'):
            raise ValueError(f'{graph.address}: sh:conforms does not fit the results')
        found = [fact for part in (node, *results) for fact in graph.find(part)]
        if any(isinstance(fact.object, ox.BlankNode) and any(graph.find(fact.object)) for fact in found if fact.subject != node):
            raise ValueError(f'{graph.address}: a blank node with a meaning')
        return found

    def imports(self, graph: Graph, documents: list[dict]) -> list[dict]:
        """All that the test imports, and what that imports. Adds the documents that we have."""
        here = {found.address: (path, found) for path, found in self.graphs.items()}
        here[DASH] = (VOCABULARY, Graph(self.vocabulary, DASH))
        found, todo = {}, [graph]
        while todo:
            source = todo.pop()
            for iri in sorted(fact.object.value for fact in source.find(None, OWL + 'imports')):
                if iri in found:
                    continue
                if iri not in here:
                    found[iri] = {'iri': iri, 'document': None, 'reason': MISSING[iri]}
                    continue
                path, other = here[iri]
                name = iri.rsplit('/', 1)[1]
                place = 'vocabulary/dash.ttl' if iri == DASH else f'tests/{path.removeprefix(TESTS + "/")}'
                documents.append(self.files.document(name, place, suite_files.TURTLE, iri, other.content))
                found[iri] = {'iri': iri, 'document': name, 'reason': None}
                todo.append(other)
        return [found[iri] for iri in sorted(found)]

    def write(self, source: dict, is_check: bool) -> int:
        page = f'{REPOSITORY}/tree/{self.clone.commit}/{TESTS}'
        original = self.clone.load('NOTICE')['NOTICE'].decode()
        notice = (SOURCES / 'dash-notice.txt').read_text(encoding='utf-8').format(
            title=TITLE, line='=' * len(TITLE), page=page, date=self.clone.date, original=original)
        extra = {'NOTICE.txt': notice.encode(), 'LICENSE.txt': self.clone.load('LICENSE')['LICENSE']}
        suite = {'id': 'dash-shacl', 'title': TITLE, 'source': page, 'retrieved': source['retrieved'],
                 'licence': 'https://spdx.org/licenses/Apache-2.0', 'archive': None}
        return suite_files.write(suite, self.cases, [], self.files.contents | extra, is_check)


def main() -> int:
    source = tomllib.loads((SOURCES / 'dash.toml').read_text(encoding='utf-8'))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('clone', type=Path)
    parser.add_argument('--check', action='store_true')
    options = parser.parse_args()
    clone = Clone(options.clone, source['commit'])
    if clone.date != source['date']:
        print(f'write this in sources/dash.toml first: date = "{clone.date}"', file=sys.stderr)
        return 1
    maker = Maker(clone)
    maker.make()
    status = maker.write(source, options.check)
    for (profile, kind), number in sorted(Counter(
            (check['profiles'][0], check['kind']) for case in maker.cases for check in case['checks']).items()):
        print(f'  {profile:<27}{kind:<16}{number:>4}')
    for name, reason in maker.left_out.items():
        print(f'  left out: {name}: {reason}')
    return status


if __name__ == '__main__':
    sys.exit(main())
