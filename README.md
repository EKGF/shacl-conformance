# shacl-conformance

**Test whether your product checks data the way SHACL says: with the tests of the W3C, those of the DASH library, and small cases of our
own.**

"Every person has exactly one date of birth." SHACL is the W3C's standard for rules of that sort. This crate has shapes and data with the
right reports. You connect your product through one trait of [`conformance-core`](https://github.com/EKGF/conformance-core). It asks the
questions, judges the answers and shows the results.

Your product depends on this crate, as a development dependency. This crate depends on no validator.

## The suites

| Suite | What it has |
| --- | --- |
| `ShaclSuite::w3c_shacl10()` | 121 tests for SHACL 1.0 |
| `ShaclSuite::w3c_shacl12()` | 605 tests for the drafts of SHACL 1.2 |
| `ShaclSuite::w3c_compact_syntax()` | 32 texts in the compact syntax, each with the same shapes in Turtle |
| `ShaclSuite::shacl_cases()` | 147 small cases of our own: patterns, comparison of values, lists, severity, queries, and rules |
| `ShaclSuite::dash_shacl()` | 13 tests of the DASH library: nine for SHACL Advanced Features, and four for Core |

`checks(part)` selects the checks for one part of SHACL, such as `Part::Core10` or `Part::InferenceRules12`. So a product that has only
SHACL Core is not asked about SPARQL.

## Connect your product

Put this in `tests/shacl.rs`, and `harness = false` for that test in `Cargo.toml`:

```rust,no_run
use shacl_conformance::conformance_core::{
    index::MediaType,
    judge::Answer,
    product::{FactSink, Product, ProductIdentity, Question, Reply},
    runner::Runner,
};
use shacl_conformance::{Part, ShaclSuite};
use std::process::ExitCode;

struct MyShapes;

impl Product for MyShapes {
    fn identity(&self) -> Option<ProductIdentity> {
        Some(ProductIdentity { name: "my-shapes".into(), version: "1.0.0".into(), iri: None })
    }

    fn reads(&self, media_type: &MediaType) -> bool {
        ["text/turtle", "text/shaclc"].contains(&media_type.as_str())
    }

    async fn answer(&self, question: &Question, facts: &mut FactSink) -> Reply {
        // Look at `question.asked`, read the documents, and answer. What your product can't do is "unsupported".
        let _ = (question, facts);
        Answer::Unsupported("not yet".into()).into()
    }
}

#[tokio::main]
async fn main() -> ExitCode {
    let compact = ShaclSuite::w3c_compact_syntax().expect("the suite is in the crate");
    Runner::new(MyShapes).select(compact.checks(Part::CompactSyntax10)).main().await
}
```

`cargo test --test shacl` then has a test for each check.

## What the results say

The table has a row for each kind of check, and never one total. Three tests of SHACL 1.0 have an erratum: they are neither passed nor
failed. [The tests of the W3C](https://ekgf.org/shacl-conformance/w3c/) says why, and
[How reports are compared](https://ekgf.org/shacl-conformance/reports/) says what counts in a report.

## Licence

- **The code and our own cases:** [MIT](https://github.com/EKGF/shacl-conformance/blob/main/LICENSE).
- **The texts: this page, `CONTRIBUTING.md` and the pages in `docs/`:** [CC BY-SA 4.0](https://github.com/EKGF/shacl-conformance/blob/main/LICENSE-CC-BY-SA-4.0.txt). The examples of code in them are MIT too, so
  you can copy them into your product.
- **The tests of the DASH library:** Apache License 2.0.
- **The tests of the W3C and the files made from them:** the W3C Software and Document License of 2023.

See `NOTICE.txt` and `LICENSE.txt` in the folders of these tests in `suites/`.
