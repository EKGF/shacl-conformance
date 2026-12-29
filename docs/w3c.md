---
title: The tests of the W3C
nav_order: 2
permalink: /w3c/
description: How the W3C's tests for SHACL became suites, and what we found when we checked them.
---

# The tests of the W3C

The suites come from [w3c/data-shapes](https://github.com/w3c/data-shapes), from one commit. `sources/w3c.toml` names it. Each file is an
exact copy. We added an index, and a file for each expected result.

## How the words match

| In the manifest | In the index |
| --- | --- |
| `sht:Validate` with a report that conforms | `conforms` |
| `sht:Validate` with a report that doesn't | `violates` |
| `sht:Validate` with `sht:Failure` | `validate-fails`: the product must say that it can't answer |
| `sht:Infer` with facts, or with `sht:Failure` | `derive`, `derive-fails` |
| `sht:EvalNodeExpr` with nodes, or with `sht:Failure` | `evaluate`, `evaluate-fails` |
| A text in the compact syntax beside a file in Turtle | `read`, `same` |
| `mf:requires` | The profile. Without it, the folder decides |

The three parts of SPARQL in 1.2 have a profile each, and all of them have `shacl12-sparql` too.

| Part | Checks |
| --- | --- |
| 1.0 Core | 4 `conforms`, 94 `violates` |
| 1.0 SPARQL | 16 `violates`, 7 `validate-fails` |
| 1.2 Core | 10 `conforms`, 164 `violates` |
| 1.2 SPARQL, validation | 22 `conforms`, 54 `violates`, 13 `validate-fails` |
| 1.2 SPARQL, node expressions | 1 `conforms`, 4 `violates` |
| 1.2 SPARQL, functions | 5 `violates` |
| 1.2 Node expressions | 253 `evaluate`, 23 `evaluate-fails`, 1 `conforms`, 7 `violates` |
| 1.2 Inference rules | 36 `derive`, 6 `derive-fails`, 5 `conforms`, 1 `validate-fails` |
| Compact syntax | 32 `read`, 32 `same`, for both versions |

In 28 `evaluate` and 2 `derive` checks nothing is expected. A product that does nothing gives the right answer there.

### One suite for the compact syntax

The W3C has a folder of tests for the compact syntax of 1.0 and one for 1.2. Both have the same 32 pairs. Only the line ends differ: in the
folder for 1.0, sixteen files have those of Windows. We took that one, because it asks more, and its checks count for both versions.
`scripts/update_w3c.py` fails if the two folders differ in anything else.

### What is not in the suites

- Four tests in `ui/ordering`. They ask for the order of the fields in a form, not for a report, facts or nodes.
- `inference-rules/rdfs/rdfs1.ttl`. It is an exact copy of `rectangle-condition.ttl`.

`sparql/component/nodeValidator-001` of 1.0 is in no manifest, but it is a normal test. It is in the suite as a draft.

## Do the expected results hold together?

Yes. `scripts/check_expected.py` tests for each report that `sh:conforms` fits the results, and that the nodes, shapes, constraints and
components exist. Some look odd and are right:

| Tests | What is odd | Why it is right |
| --- | --- | --- |
| 16 | A path, but the source shape has none | `sh:closed`, and queries that return `?path` |
| 6 | Another severity than that of the shape | The constraint has its own |
| 5 | A value that isn't in the data | A query calculated it |
| 11 | The same result more than once | Several constraints find the same problem, and each gives a result |
| 1 | A focus node that is only in the shapes graph | `sh:targetNode` may name any node |
| 1 | Another path than that of the shape | The query returns its own `?path` |

## Mistakes that change an answer

The index has these as errata. Such a check is neither passed nor failed. Nothing was reported to the W3C.

**`path-strange-001` and `path-strange-002` of 1.0** have a path that is a list and an inverse path at once. SHACL 1.0 allows two readings:

- A path must follow [exactly one of the rules](https://www.w3.org/TR/2017/REC-shacl-20170720/#syntax-rule-path-metarule). This node has the marks of two. So the shapes are ill-formed, and any result
  is allowed.
- The rule for a sequence asks only for a list with at least two members, and this is one. The rule for an inverse path asks for a node that is the subject of exactly one
  triple, and this isn't one. So it follows exactly one rule, and the expected result is right.

The Working Group later removed both tests
[as based on malformed shapes graphs](https://github.com/w3c/data-shapes/commit/7b519cb68584536eee552249720b913f8c9ea332). So nobody can say what is right.

**`shapesGraph-001` of 1.0** needs the variable `$shapesGraph`. The specification says that
[not all processors need to support it](https://www.w3.org/TR/2017/REC-shacl-20170720/#sparql-constraints-prebound), and that those that don't must report a failure. So a failure is
right too.

## Results that are compared by value

Five tests of node expressions expect one spelling of a decimal, and no text asks for it. There a result is right if it has the expected value and the
expected datatype. `4` and `4.0` as `xsd:decimal` are both right, but `4` as `xsd:integer` is not. This is so for every product, and the reports say it. The reasons are
in the index. All other tests of nodes ask for the same term.

| Test | It expects | The other spelling |
| --- | --- | --- |
| `ceil-example` | `4.0` | `4` |
| `floor-example` | `3.0` | `3` |
| `round-example` | `4.0` | `4` |
| `divide-example` | `42.0` | `42` |
| `seconds-example` | `00` | `0` |

- SPARQL 1.2 says about functions, in [17.1](https://www.w3.org/TR/sparql12-query/#operandDataTypes): "The returned typed values are mapped back to RDF literals the same way." So a result has
  a value and a datatype. No spelling is named.
- Where other texts name a spelling, it is another one. [XPath and XQuery Functions 3.1](https://www.w3.org/TR/xpath-functions-31/#casting-to-string), about a decimal as a string: "if there are no significant digits after
  the decimal point, then the value is converted from an xs:decimal to an xs:integer". The canonical form of
  [XML Schema 1.1](https://www.w3.org/TR/xmlschema11-2/#f-decimalCanmap) has no point then either. That gives `4`, `3`, `42` and `0`.
- The examples of SPARQL do write `CEIL(10.5)` as `11.0`. Examples are not normative.
- The format of the suite has a rule for comparing reports, and none for the results of `sht:EvalNodeExpr`.

`seconds-example` can be read the other way too. SECONDS "Returns the seconds part of the lexical form of arg", and in `13:20:00` that part is `00`. The same section
says that it corresponds to `fn:seconds-from-dateTime`, and that gives a number.

Tests about the spelling itself, such as those of `str` and `concat`, are not compared this way.

`sources/w3c-drafts/spelling-of-decimals.md` is a report for the W3C. Nobody has sent it.

## Mistakes that change no answer

- **The rule for comparing reports**, and `conformance-disallows-001`: the rule removes `sh:conformanceDisallows` from the report of the
  product, but the expected report has it. By the letter, no product can pass. [We compare it](reports.md) if it is expected.
- The same rule speaks of triples with `sh:resultMessage` "as subject". It means the predicate.
- `rdfs1.ttl` has the status "approved", but no manifest leads to it.
