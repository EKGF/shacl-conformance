# Draft, not sent: five tests of node expressions expect one spelling of a decimal

For <https://github.com/w3c/data-shapes>.

These tests in `shacl12-test-suite/tests/node-expr` expect one spelling of an `xsd:decimal`:

| Test | It expects | The same value |
| --- | --- | --- |
| `shnex-sparql/ceil-example` | `4.0` | `4` |
| `shnex-sparql/floor-example` | `3.0` | `3` |
| `shnex-sparql/round-example` | `4.0` | `4` |
| `shnex-sparql/divide-example` | `42.0` | `42` |
| `shnex-sparql/seconds-example` | `00` | `0` |

We found no text that asks for these spellings.

- SPARQL 1.2, section 17.1, says about the results of functions: "The returned typed values are mapped back to RDF literals the same way." It names no spelling.
- Where other texts name one, it is another one. XPath and XQuery Functions and Operators 3.1, section 19.1.1, about a decimal as a string: "if there are no
  significant digits after the decimal point, then the value is converted from an xs:decimal to an xs:integer and the resulting xs:integer is converted to an
  xs:string". XML Schema 1.1, `decimalCanonicalMap`: "If d is an integer, then return noDecimalPtCanonicalMap(d)."
- The examples of SPARQL do write `CEIL(10.5)` as `11.0`, but they are not normative.
- The manifest format says how reports are compared. It says nothing about the results of `sht:EvalNodeExpr`.

`seconds-example` can also be read the other way. SPARQL says that SECONDS "Returns the seconds part of the lexical form of arg", and in `13:20:00` that part is `00`. It also
says that the function corresponds to `fn:seconds-from-dateTime`, which gives a number.

Proposal: say in the description of `sht:EvalNodeExpr` that a literal in the result is right if it has the expected datatype and the expected value. Or change the
tests, so that no result has more than one spelling.

This is not about tests whose subject is the spelling, such as those of `str`, or `concat` of numbers.
