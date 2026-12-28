---
title: Our own cases
nav_order: 3
permalink: /cases/
description: What the suite shacl-cases asks, where its answers come from, and how they are checked.
---

# Our own cases

The suite `shacl-cases` has 99 small cases. Each asks about one sentence of a standard that the tests of the W3C leave out or only touch.
Products get these wrong easily, because the language or library that they are written in does something else.

| Name starts with | Cases | What it asks |
| --- | --- | --- |
| `pattern-` | 40 | Which texts match? SHACL uses the patterns of XPath, and not those of a programming language |
| `value-` | 30 | Which value is less than another, which literal has a datatype, and how long is a text? |
| `list-` | 10 | Lists of 2,500 members, and twelve values that are no list |
| `rule-` | 19 | In which order do rules run? |

The cases for `sh:minListLength` and the other constraints on lists, and those for rules, are only for SHACL 1.2. Four cases for patterns are
too, because the standards changed. One case has a long list in `sh:in`, for both versions. The others are for 1.0 and 1.2.

## Some examples

- `$` is the end of the text. In many languages it also matches before a last line end, so `^a$` would accept `"a\n"`.
- `[a-z-[aeiou]]` is a letter without the vowels.
- `\w` includes `+` and `€`, and does not include `_`.
- `1`, `01` and `1.0` are three values for `sh:maxCount`, because it counts terms. For `sh:minInclusive` they are equal.
- `sh:minLength 0` refuses a blank node.
- The rule with `sh:order 9007199254740992` runs before the one with `9007199254740993`. If a product reads both as doubles, they are the same.

## Where the answers come from

The answer never comes from a product. Each file starts with the title of the case and the sections that give the answer:

```turtle
# With x, spaces in the pattern don't count.
# https://www.w3.org/TR/2010/REC-xpath-functions-20101214/#flags
# https://www.w3.org/TR/2017/REC-xpath-functions-31-20170321/#flags
```

The first is for SHACL 1.0 and the second for 1.2. If a standard leaves a choice, there is no case:

- Is a carriage return a character that the dot matches? XPath 2.0 and XML Schema say different things, so only 1.2 is asked.
- What must a product do with shapes that are ill-formed, such as `sh:pattern "("`? SHACL says that it *should* report a failure, not that it must.
- Is a moment without a time zone before one that has it? That depends on the time zone of the product.

SPARQL lets a product compare more than its own table of operators does. The cases assume that table, without additions.

## Are they right?

`scripts/check_cases.py` finds each answer a second time, with a small validator, a reader of patterns and a rules engine that are written from the
standards. They know nothing of the answers in the suite. Both agree on all 99 cases. If one says the opposite about one value, they don't: that was tried
for each value.
