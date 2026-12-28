"""Writes the files of a suite, or compares them with what is there. Standard library only."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUITES = ROOT / 'suites'
TURTLE, COMPACT, NQUADS = 'text/turtle', 'text/shaclc', 'application/n-quads'
# conformance-core allows these characters in a path, and no more than 120 of them.
SAFE = re.compile(r'[A-Za-z0-9._/-]{1,120}')


class Files:
    """The files of one suite, and what the index says about them."""

    def __init__(self) -> None:
        self.contents: dict[str, bytes] = {}

    def document(self, name: str, path: str, media_type: str, base: str | None, content: bytes,
                 derived: dict | None = None) -> dict:
        if not SAFE.fullmatch(path):
            raise ValueError(f'the path {path} is not allowed')
        if self.contents.setdefault(path, content) != content:
            raise ValueError(f'two files want to be {path}')
        return {'name': name, 'path': path, 'media_type': media_type, 'base': base, 'declared_encoding': None,
                'sha256': hashlib.sha256(content).hexdigest(), 'derived_from': derived}


def check(case: str, kind: str, fields: dict, profiles: list[str], erratum: str | None = None) -> dict:
    """A check in the order of the format. SHACL fixes its datatypes itself, so none are named."""
    return {'id': f'{case}/{kind}', 'kind': kind, **fields, 'profiles': profiles, 'semantics': [],
            'recognized_datatypes': None, 'errata': [erratum] if erratum else [], 'corrected': None}


def write(suite: dict, cases: list[dict], errata: list[dict], files: dict[str, bytes], is_check: bool) -> int:
    """Write suites/<id>, or only say what differs."""
    folder = SUITES / suite['id']
    cases = sorted(cases, key=lambda case: case['id'].encode())
    if len({case['id'].lower() for case in cases}) != len(cases):
        raise ValueError('two cases have the same id')
    if len({path.lower() for path in files}) != len(files):
        raise ValueError('two paths differ only in capitals')
    index = {'format': 1, 'suite': suite, 'cases': cases, 'errata': errata}
    wanted = {folder / path: content for path, content in files.items()}
    wanted[folder / 'index.json'] = (json.dumps(index, ensure_ascii=False, indent=2) + '\n').encode()
    there = {path for path in folder.rglob('*') if path.is_file()}
    if is_check:
        wrong = sorted(path for path in wanted.keys() | there
                       if path not in there or path not in wanted or path.read_bytes() != wanted[path])
        print('\n'.join(f'differs: {path.relative_to(ROOT)}' for path in wrong)
              or f'{suite["id"]}: the same {len(wanted)} files')
        return 1 if wrong else 0
    shutil.rmtree(folder, ignore_errors=True)
    for path, content in wanted.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    print(f'wrote {suite["id"]}: {len(cases)} cases, {len(wanted)} files')
    return 0
