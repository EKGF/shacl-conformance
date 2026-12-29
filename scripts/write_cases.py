# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Write the suite shacl-cases from the files in sources/shacl-cases.

    uv run scripts/write_cases.py           write suites/shacl-cases
    uv run scripts/write_cases.py --check   only compare, and fail if something differs

The sources say which values are right, and which sections say so. `scripts/check_cases.py` finds the answers again in another way.
"""
from __future__ import annotations

import re
import sys
import tomllib

import pyoxigraph as ox

import suite_files
from graphs import RDF, SH, canonical

SOURCE = suite_files.ROOT / 'sources/shacl-cases'
PREFIXES = {'ex': 'http://example.org/', 'rdf': RDF, 'rdfs': 'http://www.w3.org/2000/01/rdf-schema#', 'sh': SH,
            'xsd': 'http://www.w3.org/2001/XMLSchema#'}
HEAD = ''.join(f'@prefix {prefix}: <{address}> .\n' for prefix, address in PREFIXES.items())
VERSIONS = ('1.0', '1.2')
# The short names in `follows`, with the page for each version of SHACL.
PAGES = {
    'shacl': ('https://www.w3.org/TR/2017/REC-shacl-20170720/', 'https://www.w3.org/TR/shacl12-core/'),
    # The queries in constraints. For 1.0 they are in the same document.
    'queries': ('https://www.w3.org/TR/2017/REC-shacl-20170720/', 'https://www.w3.org/TR/shacl12-sparql/'),
    'rules': (None, 'https://www.w3.org/TR/shacl12-inference-rules/'),
    'sparql': ('https://www.w3.org/TR/2013/REC-sparql11-query-20130321/', 'https://www.w3.org/TR/sparql12-query/'),
    'xpath': ('https://www.w3.org/TR/2010/REC-xpath-functions-20101214/', 'https://www.w3.org/TR/2017/REC-xpath-functions-31-20170321/'),
    'types': ('https://www.w3.org/TR/2010/REC-xpath20-20101214/', 'https://www.w3.org/TR/2017/REC-xpath-31-20170321/'),
    'xsd': ('https://www.w3.org/TR/2004/REC-xmlschema-2-20041028/',) * 2,
}
SUITE = {
    'id': 'shacl-cases', 'title': 'Small cases for SHACL: patterns, comparison of values, lists, severity, queries and rules',
    'source': 'https://www.w3.org/TR/2017/REC-shacl-20170720/', 'retrieved': None,
    'licence': 'https://spdx.org/licenses/MIT', 'archive': None,
}
MARK = """ex:{name} a sh:SPARQLRule ;{schedule} sh:construct \"\"\"
CONSTRUCT {{ ?log <http://example.org/mark> <http://example.org/{name}> }}
WHERE {{ ?log a <http://example.org/Log> . FILTER NOT EXISTS {{ ?log <http://example.org/mark> ?mark }} }}
\"\"\" .
"""


COMPONENT = """ex:LimitComponent a sh:ConstraintComponent ;
    sh:parameter [ sh:path ex:limit ] ;
    sh:{property} ex:Query .

ex:Query a sh:SPARQL{kind}Validator ;
    sh:{word} {text} .
"""


def read(name: str) -> dict:
    return tomllib.loads((SOURCE / name).read_text(encoding='utf-8'))


def cells(head: str, number: int) -> str:
    """A list of the texts "0", "1" and so on. Its cells have IRIs, so a report can name them."""
    nodes = [head, *(f'{head}-{place}' for place in range(1, number)), 'rdf:nil']
    return ''.join(f'{node} rdf:first "{place}" ; rdf:rest {rest} .\n'
                   for place, (node, rest) in enumerate(zip(nodes, nodes[1:])))


def facts_of(turtle: bytes, graph=ox.DefaultGraph()) -> list[ox.Quad]:
    return [ox.Quad(fact.subject, fact.predicate, fact.object, graph) for fact in ox.parse(turtle, format=ox.RdfFormat.TURTLE)]


class Case:
    """What all cases have: an id, a title, versions, and the sections that give the answer."""

    def __init__(self, entry: dict) -> None:
        self.id, self.title = entry.pop('id'), entry.pop('title')
        self.versions = entry.pop('versions', list(VERSIONS))
        self.follows = entry.pop('follows')
        self.entry = entry
        self.contents: dict[str, bytes] = {}

    def sections(self) -> list[str]:
        """The sections with their full address, for each version once."""
        found = []
        for version in self.versions:
            for name in self.follows:
                page, section = name.split(':')
                address = PAGES[page][VERSIONS.index(version)]
                if address is None:
                    raise ValueError(f'{self.id}: SHACL {version} has no {page}')
                found.append(f'{address}#{section}')
        return list(dict.fromkeys(found))

    def with_head(self, turtle: str) -> bytes:
        about = ''.join(f'# {address}\n' for address in self.sections())
        return f'# {self.title}.\n{about}{HEAD}\n{turtle}'.encode()

    def report(self, results: list[str], conforms: bool) -> bytes:
        """The report, and the input too if the report has a blank node of it. A result is its properties in Turtle."""
        facts = facts_of((f'{HEAD}_:report a sh:ValidationReport ; sh:conforms {str(conforms).lower()} .\n' + ''.join(
            f'_:report sh:result [ a sh:ValidationResult ; {result} ] .\n' for result in results)).encode())
        if any('_:' in result for result in results):
            for name in ('data', 'shapes'):
                facts += facts_of(self.contents[name], ox.NamedNode(f'urn:conformance:{name}'))
        return canonical(facts)

    def validated(self, files: suite_files.Files, results: list[str], conforms: bool, profiles: dict[str, list[str]]) -> dict:
        self.contents['report'] = self.report(results, conforms)
        fields = {'data': 'data', 'shapes': 'shapes', 'disallowed_severities': None, 'report': 'report'}
        return self.record(files, 'conforms' if conforms else 'violates', fields,
                           [profile for version in self.versions for profile in profiles[version]])

    def record(self, files: suite_files.Files, kind: str, fields: dict, profiles: list[str]) -> dict:
        if self.entry:
            raise ValueError(f'{self.id}: unknown fields: {", ".join(self.entry)}')
        documents = []
        for name, content in self.contents.items():
            is_answer = name in ('report', 'facts')
            ending, media_type = ('nq', suite_files.NQUADS) if is_answer else ('ttl', suite_files.TURTLE)
            documents.append(files.document(name, f'cases/{self.id}/{name}.{ending}', media_type, None, content))
        return {'id': self.id, 'name': self.id, 'iri': None, 'title': self.title, 'origin': 'own', 'documents': documents,
                'imports': [], 'checks': [suite_files.check(self.id, kind, fields, profiles)]}


class Values(Case):
    """A constraint on ex:value, with a node for each right and each wrong value."""

    def __init__(self, entry: dict, broken: dict | None = None) -> None:
        super().__init__(entry)
        if 'pattern' in entry:
            self.read_pattern()
        self.component, self.shape = entry.pop('component'), entry.pop('shape')
        self.path, self.has_value = entry.pop('path', 'ex:value'), entry.pop('with_value', True)
        self.right, self.wrong = entry.pop('right', []), entry.pop('wrong', [])
        self.severity = entry.pop('severity', 'sh:Violation')
        if self.severity != 'sh:Violation':
            self.shape += f' ;\n    sh:severity {self.severity}'
        more = ''.join(cells(*found) for found in entry.pop('lists', {}).items()) + entry.pop('turtle', '')
        if entry.pop('broken', False):
            more += broken['turtle']
            self.wrong = [*self.wrong, *broken['values']]
        self.conforms = entry.pop('conforms', not self.wrong)
        self.focus = {f'ex:{word}-{place}': value for word, values in (('right', self.right), ('wrong', self.wrong))
                      for place, value in enumerate(values, 1)}
        self.data = ''.join(f'{node} ex:value {value} .\n' for node, value in self.focus.items()) + more
        target = entry.pop('target', 'sh:targetSubjectsOf ex:value')
        self.shapes = (f'ex:Shape a sh:NodeShape ;\n    {target} ;\n    sh:property ex:ValueShape .\n\n'
                       f'ex:ValueShape a sh:PropertyShape ;\n    sh:path {self.path} ;\n    {self.shape} .\n'
                       + ''.join(cells(*found) for found in entry.pop('shape_lists', {}).items())
                       + ''.join(f'\n{more}\n' for more in entry.pop('shapes', '').splitlines()))

    def read_pattern(self) -> None:
        def text(value: str) -> str:
            return str(ox.Literal(value))
        flags = self.entry.pop('flags', None)
        self.entry |= {'component': 'Pattern', 'right': [text(value) for value in self.entry.pop('matches', [])],
                       'wrong': [text(value) for value in self.entry.pop('others', [])],
                       'shape': f'sh:pattern {text(self.entry.pop("pattern"))}' + (f' ; sh:flags {text(flags)}' if flags else '')}

    def written(self, files: suite_files.Files) -> dict:
        self.contents = {'data': self.with_head(self.data), 'shapes': self.with_head(self.shapes)}
        results = [f'sh:focusNode {node} ; sh:resultPath {self.path} ; ' + (f'sh:value {value} ; ' if self.has_value else '')
                   + f'sh:resultSeverity {self.severity} ; sh:sourceShape ex:ValueShape ; '
                     f'sh:sourceConstraintComponent sh:{self.component}ConstraintComponent'
                   for node, value in self.focus.items() if node.startswith('ex:wrong-')]
        return self.validated(files, results, self.conforms, {'1.0': ['shacl10-core'], '1.2': ['shacl12-core']})


class Queries(Case):
    """A query of sh:sparql, or of a constraint component with the parameter ex:limit."""

    def __init__(self, entry: dict) -> None:
        super().__init__(entry)
        self.data, focus = entry.pop('data').strip() + '\n', entry.pop('focus')
        self.wrong, limit = entry.pop('wrong') * entry.pop('times', 1), entry.pop('limit', None)
        word = 'ask' if 'ask' in entry else 'select'
        text = str(ox.Literal(re.sub(r'\bex:([\w-]+)', r'<http://example.org/\1>', entry.pop(word))))
        uses = 'sh:sparql ex:Query' if limit is None else f'ex:limit {limit}'
        self.shapes = f'ex:Shape a sh:NodeShape ;\n    sh:targetNode {" , ".join(focus)} ;\n    {uses} .\n\n' + (
            f'ex:Query a sh:SPARQLConstraint ;\n    sh:select {text} .\n' if limit is None else COMPONENT.format(
                property='validator' if word == 'ask' else 'nodeValidator', kind=word.capitalize(), word=word, text=text))
        self.source = ('sh:sourceConstraint ex:Query ; sh:sourceConstraintComponent sh:SPARQLConstraintComponent' if limit is None
                       else 'sh:sourceConstraintComponent ex:LimitComponent')

    def written(self, files: suite_files.Files) -> dict:
        self.contents = {'data': self.with_head(self.data), 'shapes': self.with_head(self.shapes)}
        results = [f'sh:focusNode {node} ; sh:value {node} ; sh:resultSeverity sh:Violation ; sh:sourceShape ex:Shape ; {self.source}'
                   for node in self.wrong]
        return self.validated(files, results, not results, {
            '1.0': ['shacl10-sparql'], '1.2': ['shacl12-sparql', 'shacl12-sparql-validation']})


class Rules(Case):
    """Rules with the facts that they add."""

    def __init__(self, entry: dict) -> None:
        super().__init__(entry | {'versions': ['1.2']})
        marks, first = self.entry.pop('marks', {}), self.entry.pop('first', [])
        if not set(first) <= marks.keys():
            raise ValueError(f'{self.id}: `first` has a rule that is not in `marks`')
        self.data = self.entry.pop('data', 'ex:log a ex:Log .').strip() + '\n'
        self.rules = self.entry.pop('turtle', '') + ''.join(
            MARK.format(name=name, schedule=f' {schedule} ;' if schedule else '') for name, schedule in marks.items())
        self.facts = self.entry.pop('facts', '') + ''.join(f'ex:log ex:mark ex:{name} .\n' for name in first)

    def written(self, files: suite_files.Files) -> dict:
        self.contents = {'data': self.with_head(self.data), 'rules': self.with_head(self.rules),
                         'facts': canonical(facts_of((HEAD + self.facts).encode()))}
        return self.record(files, 'derive', {'data': 'data', 'rules': 'rules', 'facts': 'facts'}, ['shacl12-inference-rules'])


def cases() -> list[Case]:
    lists = read('lists.toml')
    return [*(Values(entry) for name in ('patterns.toml', 'values.toml', 'severity.toml', 'shapes.toml') for entry in read(name)['case']),
            *(Values(entry, lists['broken']) for entry in lists['case']),
            *(Queries(entry) for entry in read('queries.toml')['case']),
            *(Rules(entry) for entry in read('rules.toml')['case'])]


def main() -> int:
    files = suite_files.Files()
    records = [case.written(files) for case in cases()]
    return suite_files.write(SUITE, records, [], files.contents, '--check' in sys.argv[1:])


if __name__ == '__main__':
    sys.exit(main())
