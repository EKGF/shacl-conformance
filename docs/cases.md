---
title: Our own cases
nav_order: 3
permalink: /cases/
description: What the suite shacl-cases asks, where its answers come from, and how they are checked.
---

# Our own cases

The suite `shacl-cases` has 147 small cases. Each asks about one sentence of a standard that the tests of the W3C leave out or only touch.
Products get these wrong easily, because the language or library that they are written in does something else.

| Name starts with | Cases | What it asks |
| --- | --- | --- |
| `pattern-` | 45 | Which texts match? SHACL uses the patterns of XPath, and not those of a programming language |
| `value-` | 30 | Which value is less than another, which literal has a datatype, and how long is a text? |
| `list-` | 10 | Lists of 2,500 members, and twelve values that are no list |
| `severity-` | 9 | Does the data conform, and does a value conform to a nested shape, if the only result has the severity `sh:Info` or one of its own, such as `ex:Note`? |
| `shape-` | 6 | What does a shape ask about which nothing is said, such as `ex:Nobody` in `sh:node ex:Nobody`? |
| `query-` | 17 | Where in a query do `$this`, `$value` and parameters have their values? |
| `rule-` | 30 | In which order do rules run, and what do their queries see? |

The cases for `sh:minListLength` and the other constraints on lists, and those for rules, are only for SHACL 1.2. Four cases for patterns are
too, because the standards changed. Three pairs of cases for severity have the same data and shapes, one for each version: 1.0 counts every
result, and 1.2 only `sh:Violation`, `sh:Warning` and `sh:Info`. Cases with `sh:condition` or `sh:targetWhere` are only for 1.2. So is the
query with a `SELECT` inside, because 1.0 asks that such a `SELECT` returns `$this`. The others are for 1.0 and 1.2.

## Some examples

- `$` is the end of the text. In many languages it also matches before a last line end, so `^a$` would accept `"a\n"`.
- `[a-z-[aeiou]]` is a letter without the vowels.
- `\w` includes `+` and `€`, and does not include `_`.
- `1`, `01` and `1.0` are three values for `sh:maxCount`, because it counts terms. For `sh:minInclusive` they are equal.
- `sh:minLength 0` refuses a blank node.
- With the flag `m`, `a\n^` does not match `"a\n"`: no line starts after a line end that is the last character.
- With the flag `i`, `[A-Z]` also matches `ı`, `ſ` and the Kelvin sign.
- `{ ?a ex:value ?number . FILTER (?a = $this) }` finds something, although the pattern does not name `$this`.
- Each node conforms to `ex:Nobody` if nothing is said about it, so `sh:not ex:Nobody` refuses every value.
- The rule with `sh:order 9007199254740992` runs before the one with `9007199254740993`. If a product reads both as doubles, they are the same.

## Where the answers come from

The answer never comes from a product. Nor does the choice of the cases: **the text decides whether there is a case, never what a product can
do.** If the text settles an answer, a case belongs here, also if no product that we know passes it. A product that fails it can say so in its
list of known failures, with the reason. If the text leaves the answer open, there is no case, also if all products agree.

Each file starts with the title of the case and the sections that give the answer:

```turtle
# With x, spaces in the pattern don't count.
# https://www.w3.org/TR/2010/REC-xpath-functions-20101214/#flags
# https://www.w3.org/TR/2017/REC-xpath-functions-31-20170321/#flags
```

The first is for SHACL 1.0 and the second for 1.2. If a standard leaves a choice, there is no case:

- Is a carriage return a character that the dot matches? XPath 2.0 and XML Schema say different things, so only 1.2 is asked.
- What must a product do with a pattern that is no pattern, such as `sh:pattern "("`? Such a shape is
  [ill-formed](https://www.w3.org/TR/2017/REC-shacl-20170720/#PatternConstraintComponent). Then the result of the validation
  [is undefined](https://www.w3.org/TR/2017/REC-shacl-20170720/#ill-formed-shape-graphs), and a processor *should* report a failure: it is not a must.
  [SHACL 1.2](https://www.w3.org/TR/shacl12-core/#ill-formed-shape-graphs) says the same. So report a failure, but no case asks for it.
- Does a rule of the note [SHACL Advanced Features](https://www.w3.org/TR/shacl-af/#condition) run if nothing is said about its condition? SHACL 1.2 says that a
  value of `sh:condition` [is a shape](https://www.w3.org/TR/shacl12-core/#shapes). SHACL 1.0 and the note don't, so only 1.2 is asked.
- Is a moment without a time zone before one that has it? That depends on the time zone of the product.

- Does `$this` have a value in a group without a pattern, such as `{ VALUES ?x { 1 } FILTER (BOUND($this)) }`? The standard joins the
  value to each [pattern](https://www.w3.org/TR/shacl12-sparql/#pre-binding), and here is none.

One case needs a remark. XPath describes `^` and `$` with the flag `m` twice. The introduction says that a line starts behind every line end. The
[definition of the flag](https://www.w3.org/TR/2017/REC-xpath-functions-31-20170321/#flags) adds "other than a newline that appears as the last character in the
string". The cases follow the definition: SHACL refers to `REGEX` of SPARQL, that to `fn:matches`, and that to this section for its flags.

SPARQL lets a product compare more than its own table of operators does. The cases assume that table, without additions.

## Are they right?

`scripts/check_cases.py` finds each answer a second time, with a small validator, a reader of patterns and a rules engine that are written from the
standards. They know nothing of the answers in the suite. Both agree on all 147 cases. If one says the opposite about one value, they don't: that was tried
for each value.
