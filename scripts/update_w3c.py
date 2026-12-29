# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Make the three suites of the W3C from a clone of https://github.com/w3c/data-shapes.

    uv run scripts/update_w3c.py <clone> [<revision>]           write the suites
    uv run scripts/update_w3c.py <clone> [<revision>] --check   only compare, and fail if something differs

It reads committed files only. Without a revision it takes the one in sources/w3c.toml. Each file of the W3C is copied byte for byte.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from collections import Counter
from pathlib import Path

import suite_files
import w3c_tests

SOURCES = suite_files.ROOT / 'sources'
REPOSITORY = 'https://github.com/w3c/data-shapes'
LICENCE = 'https://www.w3.org/copyright/software-license-2023/'
OLD_COMPACT, NEW_COMPACT = 'shacl-compact-syntax', 'shacl12-cs'


class Maker:
    def __init__(self, clone: w3c_tests.Clone, retrieved: str, is_check: bool) -> None:
        self.clone, self.retrieved, self.is_check = clone, retrieved, is_check
        self.errata = tomllib.loads((SOURCES / 'errata.toml').read_text(encoding='utf-8'))['erratum']
        self.by_value = tomllib.loads((SOURCES / 'by-value.toml').read_text(encoding='utf-8'))['by_value']

    def write(self, name: str, title: str, folder: str, cases: list[dict], files: suite_files.Files) -> int:
        page = f'{REPOSITORY}/tree/{self.clone.commit}/{folder}'
        notice = (SOURCES / 'w3c-notice.txt').read_text(encoding='utf-8').format(
            title=title, line='=' * len(title), page=page, date=self.clone.date, year=self.clone.date[:4])
        extra = {'NOTICE.txt': notice.encode(), 'LICENSE.txt': (SOURCES / 'w3c-licence.txt').read_bytes()}
        suite = {'id': name, 'title': title, 'source': page, 'retrieved': self.retrieved, 'licence': LICENCE, 'archive': None}
        errata = [{'id': erratum['id'], 'class': erratum['class'], 'reason': erratum['reason'].strip(),
                   'reference': erratum['reference']} for erratum in self.errata if erratum['suite'] == name]
        return suite_files.write(suite, cases, errata, files.contents | extra, self.is_check)

    def shacl(self, name: str, title: str, folder: str) -> int:
        tests = w3c_tests.Tests(self.clone, folder, is_first_version=name == 'w3c-shacl10')
        cases = tests.cases({case: erratum['id'] for erratum in self.errata if erratum['suite'] == name
                             for case in erratum['cases']},
                            {case: entry['reason'].strip() for entry in self.by_value if entry['suite'] == name
                             for case in entry['cases']})
        status = self.write(name, title, folder, cases, tests.files)
        numbers = Counter((check['profiles'][-1], check['kind']) for case in cases for check in case['checks'])
        for (profile, kind), number in sorted(numbers.items()):
            print(f'  {profile:<27}{kind:<16}{number:>4}')
        for test in tests.tests:
            if not test.is_listed:
                print(f'  in no manifest: {test.name}')
        for test, reason in tests.left_out.items():
            print(f'  left out: {test}: {reason}')
        return status

    def compact(self, name: str, title: str) -> int:
        """Pairs of a compact text and the same shapes in Turtle. There is no manifest.

        The folders for 1.0 and 1.2 have the same pairs. In that for 1.0 some files have the line ends of Windows, so it asks more.
        """
        pairs = {source.removeprefix(OLD_COMPACT): content
                 for source, content in self.clone.load(f'{OLD_COMPACT}/tests/valid').items()}
        others = {source.removeprefix(NEW_COMPACT): content
                  for source, content in self.clone.load(f'{NEW_COMPACT}/tests/valid').items()}
        if any(pairs.get(path, b'').replace(b'\r\n', b'\n') != content for path, content in others.items()) \
                or pairs.keys() != others.keys():
            raise ValueError('the tests of the compact syntax for 1.0 and 1.2 are not the same any more')
        files, cases = suite_files.Files(), []
        profiles = ['shacl10-compact-syntax', 'shacl12-compact-syntax']
        for path in sorted(pairs):
            if not path.endswith('.shaclc'):
                continue
            stem = path.removesuffix('.shaclc')
            word, address = stem.rsplit('/', 1)[1], f'{w3c_tests.PAGES}{OLD_COMPACT}{stem}'
            documents = [files.document(document, stem.removeprefix('/') + ending, media_type, address + ending, pairs[stem + ending])
                         for document, ending, media_type in (('compact', '.shaclc', suite_files.COMPACT),
                                                              ('turtle', '.ttl', suite_files.TURTLE))]
            cases.append({
                'id': f'valid-{word}', 'name': f'valid/{word}', 'iri': None, 'title': f'Compact syntax: {word}', 'origin': 'w3c-draft',
                'documents': documents, 'imports': [],
                'checks': [suite_files.check(f'valid-{word}', 'read', {'document': 'compact'}, profiles),
                           suite_files.check(f'valid-{word}', 'same', {'documents': ['compact', 'turtle']}, profiles)]})
        return self.write(name, title, OLD_COMPACT, cases, files)


def main() -> int:
    source = tomllib.loads((SOURCES / 'w3c.toml').read_text(encoding='utf-8'))
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('clone', type=Path)
    parser.add_argument('revision', nargs='?', default=source['commit'])
    parser.add_argument('--check', action='store_true')
    options = parser.parse_args()
    clone = w3c_tests.Clone(options.clone, options.revision)
    if (clone.commit, clone.date) != (source['commit'], source['date']):
        print(f'write this in sources/w3c.toml first:\ncommit = "{clone.commit}"\ndate = "{clone.date}"', file=sys.stderr)
        return 1
    maker = Maker(clone, source['retrieved'], options.check)
    return (maker.shacl('w3c-shacl10', 'Tests of the W3C for SHACL 1.0', 'data-shapes-test-suite')
            | maker.shacl('w3c-shacl12', 'Tests of the W3C for the drafts of SHACL 1.2', 'shacl12-test-suite')
            | maker.compact('w3c-shacl-compact', 'Tests of the W3C for the SHACL Compact Syntax'))


if __name__ == '__main__':
    sys.exit(main())
