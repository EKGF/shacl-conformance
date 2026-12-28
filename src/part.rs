//! The parts of SHACL that a product can have one by one.

use conformance_core::profile::Profile;

/// A part of SHACL, in one version.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
#[non_exhaustive]
pub enum Part {
    /// SHACL 1.0 Core: shapes, the usual constraints and the report.
    Core10,
    /// SHACL 1.0: constraints written in SPARQL.
    Sparql10,
    /// SHACL Advanced Features, a note beside 1.0: targets in SPARQL,
    /// functions, expressions and rules.
    AdvancedFeatures10,
    /// The compact syntax for SHACL 1.0.
    CompactSyntax10,
    /// SHACL 1.2 Core, a draft.
    Core12,
    /// All of [`Self::SparqlValidation12`], [`Self::SparqlNodeExpr12`] and
    /// [`Self::SparqlFunctions12`].
    Sparql12,
    /// SHACL 1.2: constraints written in SPARQL.
    SparqlValidation12,
    /// SHACL 1.2: node expressions written in SPARQL.
    SparqlNodeExpr12,
    /// SHACL 1.2: functions of your own, written in SPARQL.
    SparqlFunctions12,
    /// SHACL 1.2 Node Expressions: calculations inside a shape.
    NodeExpr12,
    /// SHACL 1.2 Inference Rules: rules that add facts.
    InferenceRules12,
    /// The compact syntax for SHACL 1.2, an abandoned draft.
    CompactSyntax12,
}

impl Part {
    /// All of them.
    pub const ALL: [Self; 12] = [
        Self::Core10,
        Self::Sparql10,
        Self::AdvancedFeatures10,
        Self::CompactSyntax10,
        Self::Core12,
        Self::Sparql12,
        Self::SparqlValidation12,
        Self::SparqlNodeExpr12,
        Self::SparqlFunctions12,
        Self::NodeExpr12,
        Self::InferenceRules12,
        Self::CompactSyntax12,
    ];

    /// The profile in the list of profiles.
    #[must_use]
    pub const fn profile(self) -> Profile {
        match self {
            Self::Core10 => Profile::SHACL10_CORE,
            Self::Sparql10 => Profile::SHACL10_SPARQL,
            Self::AdvancedFeatures10 => Profile::SHACL10_AF,
            Self::CompactSyntax10 => Profile::SHACL10_COMPACT_SYNTAX,
            Self::Core12 => Profile::SHACL12_CORE,
            Self::Sparql12 => Profile::SHACL12_SPARQL,
            Self::SparqlValidation12 => Profile::SHACL12_SPARQL_VALIDATION,
            Self::SparqlNodeExpr12 => Profile::SHACL12_SPARQL_NODE_EXPR,
            Self::SparqlFunctions12 => Profile::SHACL12_SPARQL_FUNCTIONS,
            Self::NodeExpr12 => Profile::SHACL12_NODE_EXPR,
            Self::InferenceRules12 => Profile::SHACL12_INFERENCE_RULES,
            Self::CompactSyntax12 => Profile::SHACL12_COMPACT_SYNTAX,
        }
    }
}
