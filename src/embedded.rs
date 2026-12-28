//! The files of the suites. `build.rs` makes the tables.

use std::borrow::Cow;

include!(concat!(env!("OUT_DIR"), "/suites.rs"));

pub(crate) fn w3c_shacl10(path: &str) -> Option<Cow<'static, [u8]>> {
    find(&W3C_SHACL10, path)
}

pub(crate) fn w3c_shacl12(path: &str) -> Option<Cow<'static, [u8]>> {
    find(&W3C_SHACL12, path)
}

pub(crate) fn w3c_compact_syntax(path: &str) -> Option<Cow<'static, [u8]>> {
    find(&W3C_COMPACT_SYNTAX, path)
}

pub(crate) fn shacl_cases(path: &str) -> Option<Cow<'static, [u8]>> {
    find(&SHACL_CASES, path)
}

pub(crate) fn dash_shacl(path: &str) -> Option<Cow<'static, [u8]>> {
    find(&DASH_SHACL, path)
}

fn find(
    files: &[(&str, &'static [u8])],
    path: &str,
) -> Option<Cow<'static, [u8]>> {
    let at = files.binary_search_by_key(&path, |(name, _)| name).ok()?;
    Some(Cow::Borrowed(files[at].1))
}
