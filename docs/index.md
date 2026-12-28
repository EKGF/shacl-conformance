---
title: SHACL conformance
nav_order: 1
permalink: /
description: Conformance suites for SHACL, with the tests of the W3C for SHACL 1.0, the drafts of 1.2 and the compact syntax.
---

# Does your product check data the way SHACL says?

"Every person has exactly one date of birth." **SHACL** is the W3C's standard for rules of that sort. A *shape* has the rule, and a
product checks data against it and writes a *report*. This repository has shapes and data with the right reports, so that you can test
a product.

| Suite | What it has |
| --- | --- |
| `w3c-shacl10` | 121 tests for SHACL 1.0 of 2017: Core, and constraints in SPARQL |
| `w3c-shacl12` | 605 tests for the drafts of SHACL 1.2: Core, SPARQL, node expressions and inference rules |
| `w3c-shacl-compact` | 32 texts in the compact syntax, each with the same shapes in Turtle |

All of them come from [the W3C](w3c.md). The drafts of 1.2 still change, and their tests with them.

A product in Rust uses the crate `shacl-conformance`; [its documentation](https://docs.rs/shacl-conformance) has an example. For
products in other languages, [`conformance-core`](https://ekgf.org/conformance-core/) has a protocol. It reads the same folders.

## The parts of SHACL

Few products do everything, so each check names its part. You test the parts that you have.

| Part | What it adds |
| --- | --- |
| Core | Shapes, the usual constraints and the report |
| SPARQL | Constraints that you write as a query. In 1.2 also node expressions and functions in SPARQL |
| Node expressions, 1.2 | Calculations inside a shape |
| Inference rules, 1.2 | Rules that add facts to the data |
| Compact syntax | A short way to write shapes |

[How reports are compared](reports.md) says when two reports count as the same.
