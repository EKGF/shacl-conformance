# /// script
# requires-python = ">=3.11"
# dependencies = ["pyoxigraph==0.5.14"]
# ///
"""Are the answers in the suite shacl-cases right? Find each one again with the small validator and rules engine in small_shacl.py.

    uv run scripts/check_cases.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pyoxigraph as ox

from graphs import SH, Graph
from reports import Report
from small_shacl import RulesEngine, Validator
from suite_files import SUITES

FOLDER = SUITES / 'shacl-cases'
COUNTS = {SH + word for word in ('Violation', 'Warning', 'Info')}


def terms(found) -> Counter:
    """Results as texts. All blank nodes are the same here; `reports.py` tells them apart."""
    return Counter(tuple('_:' if isinstance(term, ox.BlankNode) else str(term) for term in result) for result in found)


def expected_results(content: bytes) -> Counter:
    report, found = Report(content), []
    for result in report.results:
        (focus,), (component,) = report.all(result, SH + 'focusNode'), report.all(result, SH + 'sourceConstraintComponent')
        value, = report.all(result, SH + 'value') or [None]
        severity, = report.all(result, SH + 'resultSeverity')
        found.append((focus, value, component.value.removeprefix(SH).removesuffix('ConstraintComponent'), severity))
    return terms(found)


def conforms(results: list, profile: str) -> bool:
    """In SHACL 1.0 every result counts. Since 1.2 the severity decides."""
    return not any(profile == 'shacl10-core' or severity.value in COUNTS for *_, severity in results)


def is_right(check: dict, paths: dict[str, Path]) -> bool:
    def graph(name: str) -> Graph:
        return Graph(paths[check[name]].read_bytes(), 'urn:base')
    if check['kind'] == 'derive':
        expected = RulesEngine.triples(ox.parse(paths[check['facts']].read_bytes(), format=ox.RdfFormat.N_QUADS))
        return RulesEngine(graph('data'), graph('rules')).run() == expected
    expected = expected_results(paths[check['report']].read_bytes())
    results = list(Validator(graph('data'), graph('shapes')).results())
    answers = {'conforms' if conforms(results, profile) else 'violates' for profile in check['profiles']}
    return terms(results) == expected and answers == {check['kind']}


def main() -> int:
    cases = json.loads((FOLDER / 'index.json').read_text(encoding='utf-8'))['cases']
    wrong = [check['id'] for case in cases for check in case['checks']
             if not is_right(check, {document['name']: FOLDER / document['path'] for document in case['documents']})]
    print('\n'.join(f'another answer: {check}' for check in wrong) or f'{len(cases)} cases: the same answers')
    return 1 if wrong or not cases else 0


if __name__ == '__main__':
    sys.exit(main())
