//! The suites in this crate.

use {
    crate::{Part, embedded},
    conformance_core::{
        runner::Selection,
        suite::{Suite, SuiteError},
    },
};

/// A suite with questions about shapes, rules and node expressions.
#[derive(Debug, Clone)]
pub struct ShaclSuite(Suite);

impl ShaclSuite {
    /// The tests of the W3C for SHACL 1.0: Core and SPARQL.
    ///
    /// # Errors
    /// When its index is wrong, which the tests of this crate exclude.
    pub fn w3c_shacl10() -> Result<Self, SuiteError> {
        Suite::open_embedded(embedded::w3c_shacl10).map(Self)
    }

    /// The tests of the W3C for the drafts of SHACL 1.2: Core, SPARQL, node
    /// expressions and inference rules.
    ///
    /// # Errors
    /// When its index is wrong, which the tests of this crate exclude.
    pub fn w3c_shacl12() -> Result<Self, SuiteError> {
        Suite::open_embedded(embedded::w3c_shacl12).map(Self)
    }

    /// The tests of the W3C for the compact syntax. They are the same for 1.0
    /// and 1.2.
    ///
    /// # Errors
    /// When its index is wrong, which the tests of this crate exclude.
    pub fn w3c_compact_syntax() -> Result<Self, SuiteError> {
        Suite::open_embedded(embedded::w3c_compact_syntax).map(Self)
    }

    /// The suite, for a selection of your own.
    #[must_use]
    pub const fn suite(&self) -> &Suite { &self.0 }

    /// The checks for a part of SHACL. Each selection gets its own table and
    /// report.
    #[must_use]
    pub fn checks(&self, part: Part) -> Selection {
        Selection::new(&self.0, part.profile().into())
    }
}
