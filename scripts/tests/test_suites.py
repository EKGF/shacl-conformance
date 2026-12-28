"""The suites of the W3C are whole. `cargo test` checks the format itself, with conformance-core."""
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
        cls.source = tomllib.loads((ROOT / 'sources/w3c.toml').read_text(encoding='utf-8'))
        cls.errata = tomllib.loads((ROOT / 'sources/errata.toml').read_text(encoding='utf-8'))['erratum']
        cls.indexes = {folder: json.loads((folder / 'index.json').read_text(encoding='utf-8'))
                       for folder in sorted(SUITES.glob('w3c-*'))}

    def test_the_numbers(self):
        numbers = {folder.name: (len(index['cases']), sum(len(case['checks']) for case in index['cases']))
                   for folder, index in self.indexes.items()}
        self.assertEqual(numbers, {'w3c-shacl10': (121, 121), 'w3c-shacl12': (605, 605), 'w3c-shacl-compact': (32, 64)})

    def test_every_file_is_named_and_has_its_checksum(self):
        for folder, index in self.indexes.items():
            named = {}
            for document in (document for case in index['cases'] for document in case['documents']):
                self.assertEqual(named.setdefault(document['path'], document['sha256']), document['sha256'])
            there = {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in folder.rglob('*') if path.is_file()}
            for extra in ('index.json', 'NOTICE.txt', 'LICENSE.txt'):
                there.pop(extra)
            self.assertEqual(there, named)

    def test_the_checks_have_their_fields(self):
        for index in self.indexes.values():
            for case in index['cases']:
                parts = {document['name']: (document['derived_from'] or {}).get('part') for document in case['documents']}
                for check in case['checks']:
                    own = FIELDS[check['kind']]
                    self.assertEqual(list(check), ['id', 'kind', *own, *ENDS])
                    self.assertEqual(check['id'], f'{case["id"]}/{check["kind"]}')
                    self.assertTrue(check['profiles'])
                    for word in {'data', 'shapes', 'rules', 'document', *ANSWERS} & set(own):
                        self.assertEqual(parts[check[word]], ANSWERS.get(word), check['id'])

    def test_shacl_needs_no_list_of_datatypes(self):
        checks = [check for index in self.indexes.values() for case in index['cases'] for check in case['checks']]
        self.assertTrue(all(check['recognized_datatypes'] is None for check in checks))

    def test_imports_have_a_document_or_a_reason(self):
        imports = [(case['id'], found) for index in self.indexes.values() for case in index['cases'] for found in case['imports']]
        self.assertEqual(len(imports), 5)
        for case, found in imports:
            self.assertNotEqual(found['document'] is None, found['reason'] is None, case)

    def test_errata_are_in_the_index(self):
        for folder, index in self.indexes.items():
            wanted = {case: erratum['id'] for erratum in self.errata if erratum['suite'] == folder.name for case in erratum['cases']}
            found = {case['id']: check['errata'][0] for case in index['cases'] for check in case['checks'] if check['errata']}
            self.assertEqual(found, wanted)
            self.assertEqual({erratum['id'] for erratum in index['errata']}, set(wanted.values()))

    def test_the_licence_and_the_source_are_there(self):
        for folder, index in self.indexes.items():
            self.assertIn(self.source['commit'], index['suite']['source'])
            notice = (folder / 'NOTICE.txt').read_text(encoding='utf-8')
            self.assertIn(index['suite']['source'], notice)
            self.assertIn(f'Copyright © {self.source["date"][:4]} World Wide Web Consortium', notice)
            self.assertIn('By obtaining and/or copying this work', (folder / 'LICENSE.txt').read_text(encoding='utf-8'))

    def test_the_scripts_name_no_place_on_a_computer(self):
        for path in (ROOT / 'scripts').rglob('*.py'):
            self.assertIsNone(re.search(r'/(?:Users|home)/\w', path.read_text(encoding='utf-8')), path)


if __name__ == '__main__':
    unittest.main()
