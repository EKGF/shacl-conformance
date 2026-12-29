"""Reads the tests of the W3C for SHACL, and makes a case of each."""
from __future__ import annotations

import collections
import io
import re
import subprocess
import tarfile
from collections.abc import Iterator
from pathlib import Path

import pyoxigraph as ox

import suite_files
from graphs import NIL, RDF, RDFS, SH, Graph, canonical, renamed, terms

PAGES = 'https://w3c.github.io/data-shapes/'
MF = 'http://www.w3.org/2001/sw/DataAccess/tests/test-manifest#'
SHT = 'http://www.w3.org/ns/shacl-test#'
OWL = 'http://www.w3.org/2002/07/owl#'
DATA, SHAPES = ox.NamedNode('urn:conformance:data'), ox.NamedNode('urn:conformance:shapes')
FAILURE = ox.NamedNode(SHT + 'Failure')
TOOL = {'tool': 'scripts/update_w3c.py of shacl-conformance, with pyoxigraph', 'version': ox.__version__}
# What a test for 1.2 requires, and the profiles.
REQUIRES = {
    'Core': ['shacl12-core'], 'NodeExpr': ['shacl12-node-expr'], 'InferenceRules': ['shacl12-inference-rules'],
    'SPARQLValidation': ['shacl12-sparql', 'shacl12-sparql-validation'],
    'SPARQLNodeExpr': ['shacl12-sparql', 'shacl12-sparql-node-expr'],
    'SPARQLCustomFunctions': ['shacl12-sparql', 'shacl12-sparql-functions'],
}
# Tests that don't say what they require, by their folder.
FOLDERS = {'core': 'Core', 'inference-rules': 'InferenceRules', 'node-expr': 'NodeExpr'}
# Imports that no file of the W3C's suite has.
MISSING = {'http://datashapes.org/dash': 'The DASH vocabulary is not a part of the tests of the W3C. This test does not need it.'}


class Clone:
    """The committed files of a clone."""

    def __init__(self, folder: Path, revision: str) -> None:
        self.folder = folder
        self.commit = self.git('rev-parse', f'{revision}^{{commit}}').decode().strip()
        self.date = self.git('show', '-s', '--format=%cs', self.commit).decode().strip()
        self.files: dict[str, bytes] = {}
        self.graphs: dict[str, Graph] = {}

    def git(self, *arguments: str) -> bytes:
        return subprocess.run(['git', '-C', self.folder, *arguments], check=True, stdout=subprocess.PIPE).stdout

    def load(self, folder: str) -> dict[str, bytes]:
        """The files of a folder. Their names start at the root of the repository."""
        with tarfile.open(fileobj=io.BytesIO(self.git('archive', self.commit, folder))) as archive:
            found = {member.name: archive.extractfile(member).read() for member in archive if member.isfile()}
        self.files |= found
        return found

    def graph(self, address: str) -> Graph:
        if address not in self.graphs:
            self.graphs[address] = Graph(self.files[address.removeprefix(PAGES)], address)
        return self.graphs[address]


class DoesNotFit(Exception):
    """A test that is no question for a product in this format."""


class Test:
    """One entry of a manifest."""

    def __init__(self, tests: Tests, manifest: Graph, iri: ox.NamedNode, is_listed: bool) -> None:
        self.tests, self.manifest, self.iri, self.is_listed = tests, manifest, iri, is_listed
        self.name = iri.value.removeprefix(tests.base)
        self.part = self.name.split('/')[0]
        self.id = re.sub(r'[^A-Za-z0-9._]+', '-', self.name)
        self.type = manifest.one(iri, RDF + 'type').value.removeprefix(SHT)
        self.action, self.result = manifest.one(iri, MF + 'action'), manifest.one(iri, MF + 'result')
        self.is_failure = self.result == FAILURE
        self.documents: list[dict] = []
        self.names: dict[str, str] = {}
        # The addresses of the graphs, and the expected facts or nodes.
        self.data = self.shapes = manifest.address
        self.expected: list = []

    def use(self, address: str, name: str) -> str:
        """The name of an original file in this case."""
        if address not in self.names:
            self.names[address] = name
            source = address.removeprefix(PAGES)
            path = source.removeprefix(self.tests.folder + '/')
            self.documents.append(self.tests.files.document(
                name, path, suite_files.TURTLE, address, self.tests.clone.files[source]))
        return self.names[address]

    def derive(self, name: str, source: str, facts: list[ox.Quad], own: set) -> str:
        """Write an expected result. `own` are the blank nodes that only write it down, such as those of a report or a list."""
        folders = self.name.split('/')
        if len(folders) > 1 and folders[-2] == folders[-1]:
            folders.pop()
        path = f'derived/{"/".join(folders)}.{name}.nq'
        derived = {'document': source, 'part': f'expected-{name}', **TOOL}
        self.documents.append(self.tests.files.document(
            name, path, suite_files.NQUADS, None, self.with_input(facts, own), derived))
        return name

    def with_input(self, facts: list[ox.Quad], own: set) -> bytes:
        """The result, with the input as named graphs if a blank node of the result can be one of the input.

        The input is often the document with the result. A node that is only there to write down the result is a new node, so it gets
        another label than in the input.
        """
        graphs = {graph: list(self.tests.clone.graph(address).find())
                  for address, graph in {self.shapes: SHAPES, self.data: DATA}.items()}
        given = {term for found in graphs.values() for fact in found
                 if fact.subject not in own and fact.predicate.value != MF + 'result'
                 for part in (fact.subject, fact.object) for term in terms(part)}
        blank = {term for fact in facts for part in (fact.subject, fact.object) for term in terms(part) if isinstance(term, ox.BlankNode)}
        names = {node: ox.BlankNode() for node in blank - given}
        result = [ox.Quad(renamed(fact.subject, names), fact.predicate, renamed(fact.object, names)) for fact in facts]
        if blank - own:
            result += [ox.Quad(fact.subject, fact.predicate, fact.object, graph) for graph, found in graphs.items() for fact in found]
        return canonical(result)

    def read_input(self) -> tuple[str, str]:
        """The names of the data graph and the shapes graph."""
        self.data = self.manifest.one(self.action, SHT + 'dataGraph').value
        self.shapes = self.manifest.one(self.action, SHT + 'shapesGraph').value

        def name(address: str, role: str) -> str:
            return 'manifest' if address == self.manifest.address else 'input' if self.data == self.shapes else role
        return self.use(self.data, name(self.data, 'data')), self.use(self.shapes, name(self.shapes, 'shapes'))

    def validation(self) -> tuple[str, dict]:
        data, shapes = self.read_input()
        fields = {'data': data, 'shapes': shapes, 'disallowed_severities': None}
        if self.is_failure:
            return 'validate-fails', fields
        source = self.use(self.manifest.address, 'manifest')
        graph, own = self.manifest, {self.result}
        facts = list(graph.find(self.result))
        for result in graph.all(self.result, SH + 'result'):
            own.add(result)
            facts += graph.find(result)
            for path in graph.all(result, SH + 'resultPath'):
                steps = graph.path_facts(path)
                own |= {path} | {step.subject for step in steps}
                facts += steps
            # A report can write the list of a constraint again.
            own |= {step.subject for found in graph.all(result, SH + 'sourceConstraint') for step in graph.path_facts(found)}
        severities = sorted(severity.value for severity in graph.all(self.result, SH + 'conformanceDisallows'))
        fields['disallowed_severities'] = severities or None
        fields['report'] = self.derive('report', source, facts, own)
        conforms = graph.one(self.result, SH + 'conforms').value
        return {'true': 'conforms', 'false': 'violates'}[conforms], fields

    def derivation(self) -> tuple[str, dict]:
        data, rules = self.read_input()
        fields, own = {'data': data, 'rules': rules}, set()
        if self.is_failure:
            return 'derive-fails', fields
        if isinstance(self.result, ox.NamedNode) and self.result != NIL:
            source = self.use(self.result.value, 'facts-source')
            self.expected = list(self.tests.clone.graph(self.result.value).find())
        else:
            source = self.use(self.manifest.address, 'manifest')
            rows = self.manifest.items(self.result)
            self.expected = [ox.Quad(*self.manifest.items(row)) for row in rows]
            own = {cell for found in (self.result, *rows) for cell in self.manifest.cells(found)}
        return 'derive', {**fields, 'facts': self.derive('facts', source, self.expected, own)}

    def pointer(self, predicate: str) -> dict:
        """Expressions and nodes are often blank. So the way to them is their name."""
        if len(self.manifest.all(self.action, predicate)) != 1:
            raise DoesNotFit(f'{predicate} does not have exactly one value')
        return {'start': self.iri.value, 'path': [MF + 'action', predicate]}

    def evaluation(self) -> tuple[str, dict]:
        source = self.use(self.manifest.address, 'manifest')
        used = sorted(fact.predicate.value for fact in self.manifest.find(self.action))
        scope = [{'name': word.removeprefix(SHT + 'scope-'), 'value': self.pointer(word)}
                 for word in used if word.startswith(SHT + 'scope-')]
        focus = self.pointer(SHT + 'focusNode') if SHT + 'focusNode' in used else None
        fields = {'data': source, 'expression': self.pointer(SHT + 'nodeExpr'), 'focus': focus, 'scope': scope}
        if self.is_failure:
            return 'evaluate-fails', fields
        any_order = self.manifest.one(self.action, SHT + 'ignoreOrder')
        fields['ordered'] = any_order is None or any_order.value != 'true'
        self.expected, row = self.manifest.items(self.result), ox.BlankNode()
        facts = [ox.Quad(row, ox.NamedNode(f'{RDF}_{place}'), node) for place, node in enumerate(self.expected, 1)]
        return 'evaluate', {**fields, 'nodes': self.derive('nodes', source, facts, {row, *self.manifest.cells(self.result)})}

    def imports(self) -> list[dict]:
        """What the shapes graph imports. SHACL does not follow the imports of the data graph."""
        if self.type == 'EvalNodeExpr':
            return []
        graph, found = self.tests.clone.graph(self.shapes), []
        for iri in sorted({fact.object.value for fact in graph.find(None, OWL + 'imports')}):
            node = ox.NamedNode(iri)
            is_inside = any(graph.find(node)) or any(graph.find(None, OWL + 'versionIRI', node))
            found.append({'iri': iri, 'document': self.names[self.shapes] if is_inside else None,
                          'reason': None if is_inside else MISSING[iri]})
        return found

    def profiles(self) -> list[str]:
        if self.tests.is_first_version:
            return ['shacl10-core' if self.part == 'core' else 'shacl10-sparql']
        required = self.manifest.one(self.iri, MF + 'requires')
        return REQUIRES[required.value.removeprefix(SHT) if required else FOLDERS[self.part]]

    def case(self, errata: dict[str, str], by_value: dict[str, str]) -> dict:
        questions = {'Validate': self.validation, 'Infer': self.derivation, 'EvalNodeExpr': self.evaluation}
        if self.type not in questions:
            raise DoesNotFit(f'sht:{self.type} asks for no report, no facts and no nodes')
        kind, fields = questions[self.type]()
        if reason := by_value.get(self.id):
            if kind != 'evaluate':
                raise ValueError(f'{self.id} is compared by value, but has no nodes')
            # The format has this field just before the nodes.
            nodes = fields.pop('nodes')
            fields |= {'by_value': reason, 'nodes': nodes}
        check = suite_files.check(self.id, kind, fields, self.profiles(), errata.get(self.id))
        status = self.manifest.one(self.iri, MF + 'status').value.removeprefix(SHT)
        label = self.manifest.one(self.iri, RDFS + 'label')
        return {'id': self.id, 'name': self.name, 'iri': self.iri.value, 'title': label.value if label else self.name,
                'origin': 'w3c-approved' if status == 'approved' else 'w3c-draft', 'documents': self.documents,
                'imports': self.imports(), 'checks': [check]}


class Tests:
    """One of the two test suites for SHACL."""

    def __init__(self, clone: Clone, folder: str, is_first_version: bool) -> None:
        self.clone, self.folder, self.is_first_version = clone, folder, is_first_version
        self.base = f'{PAGES}{folder}/tests/'
        self.files = suite_files.Files()
        self.sources = clone.load(f'{folder}/tests')
        self.tests: list[Test] = []
        # The tests that are not in the suite, with the reason.
        self.left_out: dict[str, str] = {}

    def entries(self) -> Iterator[Test]:
        """All tests that the first manifest reaches, and then those in files that it does not reach."""
        seen, todo = set(), collections.deque([self.base + 'manifest.ttl'])

        def of(address: str, is_listed: bool) -> Iterator[Test]:
            graph = self.clone.graph(address)
            for entries in list(graph.find(None, MF + 'entries')):
                for iri in graph.items(entries.object):
                    yield Test(self, graph, iri, is_listed)
        while todo:
            address = todo.popleft()
            if address not in seen:
                seen.add(address)
                todo += [fact.object.value for fact in self.clone.graph(address).find(None, MF + 'include')]
                yield from of(address, True)
        for source in sorted(self.sources):
            # The tests for SPARQL 1.2 RL are in the same folder, but that is another standard.
            if source.endswith('.ttl') and PAGES + source not in seen and '/sparql-rl/' not in source:
                yield from of(PAGES + source, False)

    def cases(self, errata: dict[str, str], by_value: dict[str, str]) -> list[dict]:
        found = []
        for test in self.entries():
            same = [other.name for other in self.tests if other.manifest.content == test.manifest.content]
            if not test.is_listed and same:
                self.left_out[test.name] = f'no manifest has it, and its file is an exact copy of {same[0]}'
                continue
            try:
                found.append(test.case(errata, by_value))
            except DoesNotFit as reason:
                self.left_out[test.name] = str(reason)
                continue
            self.tests.append(test)
        if unknown := errata.keys() - {test.id for test in self.tests}:
            raise ValueError(f'errata for unknown cases: {unknown}')
        if unknown := by_value.keys() - {test.id for test in self.tests}:
            raise ValueError(f'unknown cases that are compared by value: {unknown}')
        return found
