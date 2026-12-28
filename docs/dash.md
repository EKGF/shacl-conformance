---
title: The tests of DASH
nav_order: 4
permalink: /dash/
description: Where the tests for SHACL Advanced Features come from, and which of them are in the suite dash-shacl.
---

# The tests of DASH

[SHACL Advanced Features](https://www.w3.org/TR/2017/NOTE-shacl-af-20170608/) is a note of the W3C beside SHACL 1.0. It has targets in SPARQL,
functions, expressions and rules. The W3C has no tests for it. The [DASH](https://datashapes.org/) library has some, in
[TopQuadrant/shacl](https://github.com/TopQuadrant/shacl) under the Apache License 2.0. `sources/dash.toml` names the commit. Each file is an exact copy.

| Folder | Checks | Part |
| --- | --- | --- |
| `rules` | 7 `derive` | Advanced features |
| `expression`, `target` | 2 `violates` | Advanced features |
| `shapedefs` | 2 `violates` | Core of 1.0 and 1.2: a shape without a name |
| `core/property` | 1 `conforms`, 1 `violates` | Core of 1.0 and 1.2: `sh:closed` and `sh:xone` at a property shape |

## How the words match

| In the test | In the index |
| --- | --- |
| `dash:InferencingTestCase` | `derive`: the expected facts are all new facts, and nothing else |
| `dash:GraphValidationTestCase` | `conforms` or `violates` |

Each test imports the DASH vocabulary, and it is in the suite. `sparqlTarget-001` needs it: the prefix `owl` in its query is declared there.

## What is not in the suite

- `function/simpleSPARQLFunction` asks for the value of an expression in SPARQL. No kind of check fits.
- The other tests in `core` and `sparql`. The W3C has tests with the same names, and they are in `w3c-shacl10`.
