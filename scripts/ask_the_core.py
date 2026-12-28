# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Do the judge of conformance-core and our own comparison say the same about every report, right or wrong?

    uv run scripts/ask_the_core.py <the command conformance>

A worker gives the reports of break_reports.py as its answers. So the real runner judges them, with everything between a product
and the judge. Each difference is a mistake in one of the two.
"""
from __future__ import annotations

import collections
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pyoxigraph as ox

import reports
from break_reports import MISTAKES, Facts, is_report, own_words
from suite_files import SUITES

RDF_VALUE = ox.NamedNode('http://www.w3.org/1999/02/22-rdf-syntax-ns#value')
HELLO = {'protocol': 1, 'product': 'replay', 'version': '1', 'tasks': ['validation'], 'semantics': [],
         'media_types': ['text/turtle', 'application/n-quads']}


@dataclass(frozen=True)
class Asked:
    check: str
    change: str
    expected: bytes
    given: bytes

    def verdict(self) -> str:
        """Our own, in the words that we compare."""
        try:
            outcome = reports.compare(self.expected, self.given)
        except reports.BadReport:
            return 'wrong'
        if outcome.is_right:
            is_unchecked = outcome.is_same_place is None and reports.Report(self.expected).input
            return 'right, blank nodes not checked' if is_unchecked else 'right'
        return 'only sh:conforms is right' if outcome.is_same_answer else 'wrong'


def without_its_input(facts: Facts) -> Facts | None:
    left = [fact for fact in facts if is_report(fact)]
    return left if len(left) < len(facts) else None


def with_another_input(facts: Facts) -> Facts | None:
    """One fact too many about each blank node of the input."""
    given = {(fact.subject, fact.graph_name) for fact in facts if not is_report(fact) and isinstance(fact.subject, ox.BlankNode)}
    return [*facts, *(ox.Quad(node, RDF_VALUE, ox.Literal('more'), graph) for node, graph in given)] if given else None


def verdict_of(reply: dict) -> str:
    """That of the core, in the same words."""
    if reply['result'] == 'passed':
        return 'right, blank nodes not checked' if 'identity of the blank nodes not checked' in reply['message'] else 'right'
    words = {'failed: conformance-only': 'only sh:conforms is right', 'failed: wrong-answer': 'wrong'}
    return words.get(reply['reason'], f"{reply['result']}, {reply['reason']}")


def questions(folder: Path, index: dict) -> Iterator[tuple[str, Asked]]:
    """The profile to ask for, and the report to give."""
    for case in index['cases']:
        paths = {document['name']: document['path'] for document in case['documents']}
        for check in case['checks']:
            if 'report' not in check:
                continue
            expected = (folder / paths[check['report']]).read_bytes()
            facts = list(ox.parse(expected, format=ox.RdfFormat.N_QUADS))
            changes = {'nothing changed': lambda facts: facts, 'more than is asked': own_words, 'without its input': without_its_input,
                       'with another input': with_another_input} | MISTAKES
            for name, change in changes.items():
                if (changed := change(facts)) is not None:
                    yield check['profiles'][0], Asked(check['id'], name, expected, ox.serialize(changed, format=ox.RdfFormat.N_QUADS))


def without_errata(folder: Path, copy: Path) -> dict:
    """A check with an erratum gets no verdict, so ask about a copy of the suite that has none."""
    shutil.copytree(folder, copy)
    index = json.loads((folder / 'index.json').read_text(encoding='utf-8'))
    for case in index['cases']:
        for check in case['checks']:
            check['errata'], check['corrected'] = [], None
    index['errata'] = []
    (copy / 'index.json').write_text(json.dumps(index), encoding='utf-8')
    return index


def ask(command: str, suite: Path, profile: str, asked: list[Asked], place: Path) -> list[dict]:
    place.mkdir()
    for number, one in enumerate(asked):
        (place / f'{number}.nq').write_bytes(one.given)
    done = subprocess.run(
        [command, 'ask', '--suite', suite, '--profile', profile, '--', sys.executable, '-B', __file__, '--worker', place],
        input=''.join(one.check + '\n' for one in asked), capture_output=True, encoding='utf-8')
    if done.returncode:
        raise SystemExit(done.stderr)
    replies = [json.loads(line) for line in done.stdout.splitlines()]
    if [reply['check'] for reply in replies] != [one.check for one in asked]:
        raise SystemExit('the command answered other questions than we asked')
    return replies


def work(place: Path) -> None:
    """The worker. It gives the next report, whatever the question is. The count is in a file, in case the runner starts it again."""
    print(json.dumps(HELLO), flush=True)
    count = place / 'count'
    for line in sys.stdin:
        question = json.loads(line)
        number = int(count.read_text()) if count.exists() else 0
        count.write_text(str(number + 1))
        shutil.copyfile(place / f'{number}.nq', question['facts'])
        print(json.dumps({'id': question['id'], 'answer': 'report'}), flush=True)


def main() -> int:
    if sys.argv[1:2] == ['--worker']:
        work(Path(sys.argv[2]))
        return 0
    verdicts, differences = collections.Counter(), []
    with tempfile.TemporaryDirectory() as temporary:
        for folder in sorted(path.parent for path in SUITES.glob('*/index.json')):
            copy = Path(temporary) / folder.name
            groups = collections.defaultdict(list)
            for profile, asked in questions(folder, without_errata(folder, copy)):
                groups[profile].append(asked)
            for profile, asked in groups.items():
                replies = ask(sys.argv[1], copy, profile, asked, Path(temporary) / f'{folder.name}-{profile}')
                for one, reply in zip(asked, replies, strict=True):
                    ours, core = one.verdict(), verdict_of(reply)
                    verdicts[ours, core] += 1
                    if ours != core:
                        differences.append(f'{folder.name} {one.check}, {one.change}: we say {ours}; the core says {core}')
    for (ours, core), count in sorted(verdicts.items()):
        print(f'{count:>5}  we: {ours}; the core: {core}')
    print('\n'.join(differences) or 'no difference')
    return 1 if differences or not verdicts else 0


if __name__ == '__main__':
    sys.exit(main())
