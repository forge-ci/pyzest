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
attest all targets. Lint covers both Rust packages, shell scripts, the two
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
Missing proof, policy changes and main pushes run lint. Product tests
always run. To test locally, set PYTHONPATH to the absolute path of the
ci.toml-pinned ci.yml checkout and run `python3 ci/test_proof.py` with
prooft 0.3.2 installed.
