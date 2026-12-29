"""The suites are whole. `cargo test` checks the format itself, with conformance-core."""
import hashlib
import json
import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

from suite_files import SUITES

ENDS = ['profiles', 'semantics', 'recognized_datatypes', 'errata', 'corrected']
INPUT = ['data', 'shapes', 'disallowed_severities']
FIELDS = {
    'conforms': [*INPUT, 'report'], 'violates': [*INPUT, 'report'], 'validate-fails': INPUT,
    'derive': ['data', 'rules', 'facts'], 'derive-fails': ['data', 'rules'],
    'evaluate': ['data', 'expression', 'focus', 'scope', 'ordered', 'nodes'],
    'evaluate-fails': ['data', 'expression', 'focus', 'scope'],
    'read': ['document'], 'same': ['documents'],
}
ANSWERS = {'report': 'expected-report', 'facts': 'expected-facts', 'nodes': 'expected-nodes'}


class Suites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {start: tomllib.loads((ROOT / f'sources/{start}.toml').read_text(encoding='utf-8')) for start in ('w3c', 'dash')}
        cls.errata = tomllib.loads((ROOT / 'sources/errata.toml').read_text(encoding='utf-8'))['erratum']
        cls.by_value = tomllib.loads((ROOT / 'sources/by-value.toml').read_text(encoding='utf-8'))['by_value']
        cls.indexes = {folder: json.loads((folder / 'index.json').read_text(encoding='utf-8'))
                       for folder in sorted(SUITES.iterdir())}

    def test_the_numbers(self):
        numbers = {folder.name: (len(index['cases']), sum(len(case['checks']) for case in index['cases']))
                   for folder, index in self.indexes.items()}
        self.assertEqual(numbers, {'w3c-shacl10': (121, 121), 'w3c-shacl12': (605, 605), 'w3c-shacl-compact': (32, 64),
                                   'shacl-cases': (147, 147), 'dash-shacl': (13, 13)})

    def test_every_file_is_named_and_has_its_checksum(self):
        for folder, index in self.indexes.items():
            named = {}
            for document in (document for case in index['cases'] for document in case['documents']):
                self.assertEqual(named.setdefault(document['path'], document['sha256']), document['sha256'])
            there = {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in folder.rglob('*') if path.is_file()}
            for extra in ('index.json',) if folder.name == 'shacl-cases' else ('index.json', 'NOTICE.txt', 'LICENSE.txt'):
                there.pop(extra)
            self.assertEqual(there, named)

    def test_the_checks_have_their_fields(self):
        for folder, index in self.indexes.items():
            # In our own cases, the answer is a file of its own and not a part of another one.
            answers = dict.fromkeys(ANSWERS) if folder.name == 'shacl-cases' else ANSWERS
            for case in index['cases']:
                parts = {document['name']: (document['derived_from'] or {}).get('part') for document in case['documents']}
                for check in case['checks']:
                    own = FIELDS[check['kind']]
                    if 'by_value' in check:
                        self.assertEqual(check['kind'], 'evaluate')
                        own = [*own[:-1], 'by_value', own[-1]]
                    self.assertEqual(list(check), ['id', 'kind', *own, *ENDS])
                    self.assertEqual(check['id'], f'{case["id"]}/{check["kind"]}')
                    self.assertTrue(check['profiles'])
                    for word in {'data', 'shapes', 'rules', 'document', *ANSWERS} & set(own):
                        self.assertEqual(parts[check[word]], answers.get(word), check['id'])

    def test_shacl_needs_no_list_of_datatypes(self):
        checks = [check for index in self.indexes.values() for case in index['cases'] for check in case['checks']]
        self.assertTrue(all(check['recognized_datatypes'] is None for check in checks))

    def test_imports_have_a_document_or_a_reason(self):
        imports = [(case['id'], found) for index in self.indexes.values() for case in index['cases'] for found in case['imports']]
        # Each test of DASH imports the vocabulary, which imports two more, and two tests import two more again.
        self.assertEqual(len(imports), 5 + 13 * 3 + 2 * 2)
        for case, found in imports:
            self.assertNotEqual(found['document'] is None, found['reason'] is None, case)

    def test_errata_are_in_the_index(self):
        for folder, index in self.indexes.items():
            wanted = {case: erratum['id'] for erratum in self.errata if erratum['suite'] == folder.name for case in erratum['cases']}
            found = {case['id']: check['errata'][0] for case in index['cases'] for check in case['checks'] if check['errata']}
            self.assertEqual(found, wanted)
            self.assertEqual({erratum['id'] for erratum in index['errata']}, set(wanted.values()))

    def test_only_these_tests_are_compared_by_value(self):
        for folder, index in self.indexes.items():
            wanted = {case: entry['reason'].strip() for entry in self.by_value if entry['suite'] == folder.name for case in entry['cases']}
            found = {case['id']: check['by_value'] for case in index['cases'] for check in case['checks'] if 'by_value' in check}
            self.assertEqual(found, wanted)
            if folder.name == 'w3c-shacl12':
                self.assertEqual({case.removeprefix('node-expr-shnex-sparql-') for case in wanted},
                                 {'ceil-example', 'divide-example', 'floor-example', 'round-example', 'seconds-example'})

    def test_the_licence_and_the_source_are_there(self):
        words = {'w3c': ('Copyright © {year} World Wide Web Consortium', 'By obtaining and/or copying this work'),
                 'dash': ('Copyright 2015-2017 TopQuadrant Inc.', 'Apache License')}
        for folder, index in self.indexes.items():
            start = folder.name.split('-')[0]
            if start not in self.sources:
                self.assertEqual(index['suite']['licence'], 'https://spdx.org/licenses/MIT')
                continue
            source, (copyright_line, licence) = self.sources[start], words[start]
            self.assertIn(source['commit'], index['suite']['source'])
            notice = (folder / 'NOTICE.txt').read_text(encoding='utf-8')
            self.assertIn(index['suite']['source'], notice)
            self.assertIn(copyright_line.format(year=source['date'][:4]), notice)
            self.assertIn(licence, (folder / 'LICENSE.txt').read_text(encoding='utf-8'))

    def test_our_own_cases_name_the_sections_that_give_the_answer(self):
        folder = SUITES / 'shacl-cases'
        for case in self.indexes[folder]['cases']:
            self.assertEqual(case['origin'], 'own')
            for document in case['documents']:
                if document['name'] in ('data', 'shapes', 'rules'):
                    title, section = (folder / document['path']).read_text(encoding='utf-8').splitlines()[:2]
                    self.assertEqual(title, f'# {case["title"]}.')
                    self.assertRegex(section, r'^# https://www\.w3\.org/TR/[\w./-]+#[\w.-]+$')

    def test_the_scripts_name_no_place_on_a_computer(self):
        for path in (ROOT / 'scripts').rglob('*.py'):
            self.assertIsNone(re.search(r'/(?:Users|home)/\w', path.read_text(encoding='utf-8')), path)


if __name__ == '__main__':
    unittest.main()
