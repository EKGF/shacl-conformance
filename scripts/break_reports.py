# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Does the comparison see every mistake? Make each mistake in each expected report, one at a time.

    uv run scripts/break_reports.py             compare all of them here
    uv run scripts/break_reports.py --count     only count them

Changes that don't count, such as a message of the product's own, must be accepted.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path

import pyoxigraph as ox

import reports
from graphs import RDF, SH
from suite_files import SUITES

Facts = list[ox.Quad]
WORDS = ('focusNode', 'resultPath', 'resultSeverity', 'sourceConstraint', 'sourceConstraintComponent', 'sourceShape', 'value',
         'resultMessage', 'conformanceDisallows')
OTHER = ox.NamedNode('urn:other')


def is_report(fact: ox.Quad) -> bool:
    return isinstance(fact.graph_name, ox.DefaultGraph)


def first(facts: Facts, word: str) -> int | None:
    return next((at for at, fact in enumerate(facts) if is_report(fact) and fact.predicate.value == SH + word), None)


def without(word: str) -> Callable[[Facts], Facts | None]:
    def change(facts: Facts) -> Facts | None:
        at = first(facts, word)
        return None if at is None else facts[:at] + facts[at + 1:]
    return change


def with_other(word: str) -> Callable[[Facts], Facts | None]:
    def change(facts: Facts) -> Facts | None:
        at = first(facts, word)
        return None if at is None else [*facts[:at], ox.Quad(facts[at].subject, facts[at].predicate, OTHER), *facts[at + 1:]]
    return change


def other_answer(facts: Facts) -> Facts:
    at = first(facts, 'conforms')
    fact = facts[at]
    return [*facts[:at], ox.Quad(fact.subject, fact.predicate, ox.Literal(fact.object.value != 'true')), *facts[at + 1:]]


def result_twice(facts: Facts) -> Facts | None:
    at = first(facts, 'result')
    if at is None:
        return None
    copy = ox.BlankNode()
    return [*facts, ox.Quad(facts[at].subject, facts[at].predicate, copy),
            *(ox.Quad(copy, fact.predicate, fact.object) for fact in facts if is_report(fact) and fact.subject == facts[at].object)]


def other_node_of_the_input(word: str) -> Callable[[Facts], Facts | None]:
    """Another blank node, that the input does not describe in the same way."""
    def change(facts: Facts) -> Facts | None:
        at = first(facts, word)
        if at is None or not isinstance(facts[at].object, ox.BlankNode) or all(map(is_report, facts)):
            return None
        return [*facts[:at], ox.Quad(facts[at].subject, facts[at].predicate, ox.BlankNode()), *facts[at + 1:]]
    return change


def own_words(facts: Facts) -> Facts | None:
    """What a product may add: its own message, sh:detail, and facts that are not of the report."""
    at = first(facts, 'result')
    if at is None:
        return None
    result, detail = facts[at].object, ox.BlankNode()
    return [*facts, ox.Quad(result, ox.NamedNode(SH + 'resultMessage'), ox.Literal('a message of its own')),
            ox.Quad(result, ox.NamedNode(SH + 'detail'), detail),
            ox.Quad(detail, ox.NamedNode(RDF + 'type'), ox.NamedNode(SH + 'ValidationResult')),
            ox.Quad(OTHER, OTHER, OTHER)]


MISTAKES: dict[str, Callable[[Facts], Facts | None]] = (
    {f'no sh:{word}': without(word) for word in ('result', *WORDS)}
    | {f'another sh:{word}': with_other(word) for word in WORDS}
    | {f'another blank node in sh:{word}': other_node_of_the_input(word) for word in ('focusNode', 'value', 'sourceShape')}
    | {'the other answer in sh:conforms': other_answer, 'a result twice': result_twice})


def expected_reports() -> Iterator[Path]:
    for folder in sorted(SUITES.iterdir()):
        index = json.loads((folder / 'index.json').read_text(encoding='utf-8'))
        for case in index['cases']:
            paths = {document['name']: document['path'] for document in case['documents']}
            yield from (folder / paths[check['report']] for check in case['checks'] if 'report' in check)


def is_right(expected: bytes, facts: Facts) -> bool:
    try:
        return reports.compare(expected, ox.serialize(facts, format=ox.RdfFormat.N_QUADS)).is_right
    except reports.BadReport:
        return False


def main() -> int:
    is_count = sys.argv[1:] == ['--count']
    made, wrong, number = Counter(), [], 0
    for path in expected_reports():
        number += 1
        expected = path.read_bytes()
        facts = list(ox.parse(expected, format=ox.RdfFormat.N_QUADS))
        name = path.relative_to(SUITES)
        if not is_count and not is_right(expected, facts):
            wrong.append(f'{name}: refused as it is')
        if not is_count and (more := own_words(facts)) and not is_right(expected, more):
            wrong.append(f'{name}: refused with more than is asked')
        for mistake, change in MISTAKES.items():
            if (changed := change(facts)) is not None:
                made[mistake] += 1
                if not is_count and is_right(expected, changed):
                    wrong.append(f'{name}: accepted with {mistake}')
    for mistake, count in made.items():
        print(f'{count:>5}  {mistake}')
    print(f'{made.total():>5}  mistakes in {number} reports')
    print('\n'.join(wrong) or 'only counted' if is_count or wrong else 'all of them are seen')
    return 1 if wrong or not number else 0


if __name__ == '__main__':
    sys.exit(main())
