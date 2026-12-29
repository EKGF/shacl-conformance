# How to change this crate

You need Rust, Python 3.11 or later and [uv](https://docs.astral.sh/uv/). The toolchain is in `rust-toolchain.toml`.

## Until `conformance-core` and `conformance-profiles` are on crates.io

`Cargo.toml` asks crates.io for `conformance-core`, which needs `conformance-profiles`. Until they are published there, Cargo needs local
copies. Clone [both](https://github.com/EKGF) next to this folder, and write `.cargo/config.toml` here:

```toml
[patch.crates-io]
conformance-core.path = "../conformance-core"
conformance-profiles.path = "../conformance-profiles"
```

Git ignores the file, so it never gets into a commit or a package. Remove it after both releases.

## Test

```sh
cargo fmt --all --check
cargo clippy --lib --tests -- -D warnings
cargo test
python3 -B -m unittest discover -s scripts/tests
uv run scripts/break_reports.py
grapharch build --offline --strict . --output output/grapharch
```

`cog install-hook commit-msg` makes Git check the message, the format and Clippy at every commit.

## The suites

Do not edit the files in `suites/`. Programs write them:

| Command | What it does |
| --- | --- |
| `uv run scripts/update_w3c.py <clone of w3c/data-shapes>` | Writes the three suites, from the commit in `sources/w3c.toml`. With `--check` it changes nothing, and fails if something differs |
| `uv run scripts/check_expected.py <clone of w3c/data-shapes>` | Do the expected results hold together? |
| `uv run scripts/check_labels.py` | Does a blank node of an expected result have a label of the input only if it is that node? For all suites |
| `uv run scripts/update_dash.py <clone of TopQuadrant/shacl>` | Writes `dash-shacl`, from the commit in `sources/dash.toml`. It has `--check` too |
| `uv run scripts/write_cases.py` | Writes `shacl-cases` from the files in `sources/shacl-cases`. It has `--check` too |
| `uv run scripts/check_cases.py` | Finds the answers of `shacl-cases` again, with a small validator and rules engine written apart |
| `uv run scripts/break_reports.py` | Does the comparison of reports see every mistake? |
| `uv run scripts/ask_the_core.py <the command conformance>` | Does the judge of `conformance-core` say the same about each of these reports? Build the command there with `cargo build --release --features command` |

`scripts/reports.py` compares reports too, apart from `conformance-core`. A mistake in one of them then shows as a difference.

## Rules

- A case says what is right by the specification, and never what a product does. Name the sections in `follows`. If the text leaves a choice,
  don't make a case of it. If it doesn't, never leave out a case because a product fails it, also if that product is ours.
- Never change a file of the W3C or of DASH. If a test is wrong, add an erratum with evidence to `sources/errata.toml`.
- If a test expects one spelling of a value and no text names it, add it to `sources/by-value.toml` with the texts. Then every product is compared by value and
  datatype there. Never do this for a test about the spelling itself, and never because of what a product gives.
- Results of other products don't belong here.
- Suites keep a checksum of each document. So Git never changes line ends here; see `.gitattributes`.

## Release

Nothing can be released while `Cargo.toml` has `publish = false`. That is the gate. With an open gate every push to `main` that passes CI becomes the next patch release.
An owner opens it once, in this order:

1. Release `conformance-core`. Wait until crates.io has it.
2. Here, on `main` and before the first push: remove `.cargo/config.toml`, and run `cargo update --workspace`. `Cargo.lock` now has the source and
   the checksum of both crates. Commit it. Then run `python3 scripts/test_package.py`, which refuses changes that aren't committed.
3. Make the repository `EKGF/shacl-conformance`, push `main`, and set Pages to "GitHub Actions". Make the environments `github-pages` and
   `crates-io`, both only for `main`. Wait until CI passes.
4. On a branch: set `version = "0.0.1"` and `publish = ["crates-io"]`, run `cargo update --workspace`, and commit. Then run `cargo publish` with
   your own key, and push the tag `v0.0.1`.
5. On crates.io, add a trusted publisher: owner `EKGF`, repository `shacl-conformance`, workflow `release.yml`, environment `crates-io`. Remove your key.
6. Merge the branch.
