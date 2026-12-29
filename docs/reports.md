---
title: How reports are compared
nav_order: 5
permalink: /reports/
description: Which parts of a validation report count, by the rule of the W3C, and what counts besides.
---

# How reports are compared

Two products can write the same report in different ways: other names for blank nodes, another order, other messages. So the W3C has
[a rule for its tests](https://w3c.github.io/data-shapes/data-shapes-test-suite/#Validate) that says what counts.

| Part of the report | Does it count? |
| --- | --- |
| `sh:conforms` | Yes |
| The number of results | Yes. The same result twice is not the same as once |
| `sh:focusNode`, `sh:value`, `sh:resultPath`, `sh:resultSeverity` | Yes |
| `sh:sourceShape`, `sh:sourceConstraint`, `sh:sourceConstraintComponent` | Yes |
| `sh:resultMessage` | Only if the expected report has that message. Your own messages are welcome |
| `sh:detail`, and everything that is not of the report | No |
| Paths | By their structure, not by the names of their blank nodes |

`sh:conformanceDisallows` counts if the expected report has it. By the letter of the W3C's rule it doesn't, and then no product could pass
`conformance-disallows-001`. See [the mistakes](w3c.md#mistakes-that-change-no-answer).

## Which blank node?

By the W3C's rule, a blank node in one report equals any blank node in the other. So a product that reports the wrong one can pass. We ask
for more where a product can give it: it sends the data and shapes that it read together with the report, with the same labels. Then the
blank nodes are compared by what the input says about them. If the input is missing, or is another one than that of the suite, any blank node
will do, and the result says that nobody checked it.

If only the right blank node or only `sh:conforms` is right, the result says so. It does not count as passed.

## Is the comparison itself right?

`scripts/break_reports.py` takes each of the 510 expected reports and makes one mistake at a time in it: a result too many, another
path, another severity and so on. That gives 6,737 wrong reports, and the comparison refuses all of them. It accepts the reports as they
are, and with messages, details and facts that don't count.

`scripts/ask_the_core.py` gives the same reports to the runner of `conformance-core`, as the answers of a product. The judge there was written
apart from the comparison here, and both say the same about each report.
