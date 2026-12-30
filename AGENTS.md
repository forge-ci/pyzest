# PyZest

Read [the defaults policy](DEFAULTS.md) before changing execution, packaging,
configuration or inherited Rustest defaults. Apply it to both launchers.
Ship proven safe optimizations enabled by default. Keep exceptions explicit.
Include stock invocation and override checks with behavior changes.

Use Soldr for all Rust commands. The published launchers live in `launcher/`.
The root engine and upstream documentation describe Rustest. When they
differ, the PyZest defaults policy governs fork decisions.

## Lint and test

Run `bash ci/lint.sh` from the root for the same lint plan as CI. It syncs
the frozen Python tools without building the engine. Soldr reads the lint
steps and six supported target triples from the workspace Cargo.toml.
Keep these in sync with ci.toml. A host-only run is diagnostic. It cannot
attest all targets. Lint covers all Rust packages, shell scripts, the two
Python packages, launcher checks and CI helpers. The inherited conformance
corpus contains intentionally unusual test sources and has its own gate.

Use `bash ci/check.sh` separately to test both installed launcher paths.
The Cargo workspace shares one root lockfile. The launcher build uses
launcher/target to isolate its output. The root extension keeps its PyO3
extension-module default. Use `soldr cargo test -p rustest-core --no-default-features`
when linking the Rust engine tests against Python.

## Optional lint proof

On a clean feature branch, run `./push` to lint, stamp the commit with prooft
and push the branch. Plain pushes also work. The verifier reads the base
policy and only accepts matching input trees on eligible events. Commit
trailers are contributor assertions, not signatures. Restrict reuse to
trusted contributors and allow the verifier to sample fresh audits.
Missing proof, policy changes and main pushes run lint. PR checks verify attestations. Linux launcher tests run on the merge queue.
A trust miss, policy change or audit runs the full lint lane there. To test locally, set PYTHONPATH to the absolute path of the
ci.toml-pinned ci.yml checkout and run `python3 ci/test_proof.py` with
prooft 0.3.2 installed.

## Platform checks

`crates/private/pyzest-platform/src/lib.rs` owns the single host selector.
Use the public facade from the launcher and engine. The native code lives
in platform_unix.rs and platform_win.rs. Python adapters live in the
platforms packages under launcher/src/pyzest, python/rustest, python/tests
and conformance/harness. Keep the lightweight launcher adapter embeddable.

Run `python3 ci/platform_boundary.py` for a fast Python scan. For the Rust
fixtures run `(cd dylints/platform_boundary && soldr cargo test --locked --lib)`.
Full lint includes both Clippy and Dylint on every declared target. Check
for all seven valid gates with `prooft verify` before merging an attested PR.
For a local native smoke test, run `bash ci/lint.sh` then
`uv run --no-sync python ci/native.py`. The latter builds an editable engine
in the project environment and exercises an isolated launcher installation.

If Dylint cannot find rustc_driver, verify the pinned nightly matches the
setup action and clear RUSTUP_TOOLCHAIN before the lint command. For full
LTO extension builds use SOLDR_CODEGEN_BACKEND=llvm pending Forge #1844.

The py-static lane proves Ruff (including import ordering), formatting and
Basedpyright. Keep the existing strict ty checks. The Basedpyright baseline
records inherited diagnostics for this migration. Fix new findings and shrink
the baseline as code is corrected. Do not refresh it on normal builds.
