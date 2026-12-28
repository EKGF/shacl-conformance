//! The suites in the crate are whole, and each part has the right checks.

use {
    shacl_conformance::{
        Part,
        ShaclSuite,
        conformance_core::{
            Arguments,
            index::{Index, MediaType},
            judge::Answer,
            product::{FactSink, Product, ProductIdentity, Question, Reply},
            runner::{Runner, Selection},
        },
    },
    std::{
        collections::{BTreeMap, BTreeSet},
        path::Path,
    },
};

type Numbers = BTreeMap<String, usize>;

/// Can do nothing, so every check is only counted.
struct Nothing;

#[expect(clippy::unused_async_trait_impl, reason = "the trait asks for it")]
impl Product for Nothing {
    fn identity(&self) -> Option<ProductIdentity> { None }

    fn reads(&self, _: &MediaType) -> bool { true }

    async fn answer(&self, _: &Question, _: &mut FactSink) -> Reply {
        Answer::Unsupported("it can do nothing".into()).into()
    }
}

/// The number of checks of each kind.
async fn numbers(selection: Selection) -> Numbers {
    // The runner always says what it does; here nobody has to read it.
    let log = selection.to_string().replace("::", "-");
    let log = Path::new(env!("CARGO_TARGET_TMPDIR"))
        .join(log)
        .with_extension("log");
    let arguments = Arguments {
        quiet: true,
        logfile: Some(log.to_string_lossy().into_owned()),
        ..Arguments::default()
    };
    let outcome = Runner::new(Nothing)
        .select(selection)
        .run(&arguments)
        .await
        .unwrap();
    let [result] = outcome.results() else {
        panic!("one selection has one result");
    };
    let mut numbers = Numbers::new();
    for record in &result.records {
        *numbers.entry(record.kind.to_string()).or_default() += 1;
    }
    numbers
}

async fn has(suite: &ShaclSuite, part: Part, expected: &[(&str, usize)]) {
    let expected: Numbers = expected
        .iter()
        .map(|(kind, number)| ((*kind).to_owned(), *number))
        .collect();
    assert_eq!(
        numbers(suite.checks(part)).await,
        expected,
        "{part:?}"
    );
}

async fn is_whole(suite: &ShaclSuite, folder: &str, cases: usize) {
    let suite = suite.suite();
    suite.verify().await.unwrap();
    let index: &Index = suite.index();
    assert_eq!(index.cases.len(), cases);
    assert!(index.unlisted_profiles().is_empty());
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("suites")
        .join(folder);
    let text = std::fs::read_to_string(root.join("index.json")).unwrap();
    assert_eq!(index.to_json().unwrap(), text);
}

#[tokio::test(flavor = "multi_thread")]
async fn the_suite_for_the_compact_syntax_is_whole() {
    let suite = ShaclSuite::w3c_compact_syntax().unwrap();
    is_whole(&suite, "w3c-shacl-compact", 32).await;
    // The same questions for both versions, because their tests are the same.
    let all = [("read", 32), ("same", 32)];
    has(&suite, Part::CompactSyntax10, &all).await;
    has(&suite, Part::CompactSyntax12, &all).await;
}

#[tokio::test(flavor = "multi_thread")]
#[ignore = "conformance-core does not have the kinds for validation yet"]
async fn the_suite_for_shacl_10_is_whole() {
    let suite = ShaclSuite::w3c_shacl10().unwrap();
    is_whole(&suite, "w3c-shacl10", 121).await;
    has(&suite, Part::Core10, &[
        ("conforms", 4),
        ("violates", 94),
    ])
    .await;
    let sparql = [("validate-fails", 7), ("violates", 16)];
    has(&suite, Part::Sparql10, &sparql).await;
}

#[tokio::test(flavor = "multi_thread")]
#[ignore = "conformance-core does not have the kinds for validation yet"]
async fn the_suite_for_shacl_12_is_whole() {
    let suite = ShaclSuite::w3c_shacl12().unwrap();
    is_whole(&suite, "w3c-shacl12", 605).await;
    let expected: [(Part, &[(&str, usize)]); 7] = [
        (Part::Core12, &[
            ("conforms", 10),
            ("violates", 164),
        ]),
        (Part::Sparql12, &[
            ("conforms", 23),
            ("validate-fails", 13),
            ("violates", 63),
        ]),
        (Part::SparqlValidation12, &[
            ("conforms", 22),
            ("validate-fails", 13),
            ("violates", 54),
        ]),
        (Part::SparqlNodeExpr12, &[
            ("conforms", 1),
            ("violates", 4),
        ]),
        (Part::SparqlFunctions12, &[("violates", 5)]),
        (Part::NodeExpr12, &[
            ("conforms", 1),
            ("evaluate", 253),
            ("evaluate-fails", 23),
            ("violates", 7),
        ]),
        (Part::InferenceRules12, &[
            ("conforms", 5),
            ("derive", 36),
            ("derive-fails", 6),
            ("validate-fails", 1),
        ]),
    ];
    for (part, numbers) in expected {
        has(&suite, part, numbers).await;
    }
}

#[tokio::test(flavor = "multi_thread")]
#[ignore = "conformance-core does not have the kinds for validation yet"]
async fn the_suite_with_our_own_cases_is_whole() {
    let suite = ShaclSuite::shacl_cases().unwrap();
    is_whole(&suite, "shacl-cases", 99).await;
    let expected: [(Part, &[(&str, usize)]); 3] = [
        (Part::Core10, &[("conforms", 1), ("violates", 66)]),
        (Part::Core12, &[("conforms", 1), ("violates", 79)]),
        (Part::InferenceRules12, &[("derive", 19)]),
    ];
    for (part, numbers) in expected {
        has(&suite, part, numbers).await;
    }
}

#[tokio::test(flavor = "multi_thread")]
#[ignore = "conformance-core does not have the kinds for validation yet"]
async fn the_suite_for_the_advanced_features_is_whole() {
    let suite = ShaclSuite::dash_shacl().unwrap();
    is_whole(&suite, "dash-shacl", 13).await;
    let advanced = [("derive", 7), ("violates", 2)];
    has(&suite, Part::AdvancedFeatures10, &advanced).await;
    let core = [("conforms", 1), ("violates", 3)];
    has(&suite, Part::Core10, &core).await;
    has(&suite, Part::Core12, &core).await;
}

#[test]
fn every_part_has_its_own_profile() {
    let profiles: BTreeSet<_> = Part::ALL
        .iter()
        .map(|part| part.profile().to_string())
        .collect();
    assert_eq!(profiles.len(), Part::ALL.len());
}
