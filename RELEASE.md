# PyZest releases

The PyPI distribution lives in `launcher/`. The root package versions belong to
Rustest. Leave them unchanged for launcher releases. Publishing to crates.io
is deferred.

1. Bump the stable X.Y.Z version in the launcher pyproject.toml, Cargo.toml,
   the root Cargo.lock and Python package. Update both READMEs.
2. Run `bash ci/lint.sh` and `bash ci/check.sh` from the root with Python 3.12+, uv and Soldr.
   Open a PR and check **CI OK**.
3. Merge to main. Auto-release compares the launcher version with the previous
   main revision and calls CI on the exact merge commit. Only an increase
   publishes. Check the PyPI files and GitHub release checksums.

The PyPI trusted publisher is GitHub owner `forge-ci`, repository `pyzest`,
workflow `auto-release.yml`, environment `pypi`. Restrict the GitHub environment
to main. Only the PyPI job receives OIDC permission. It downloads the verified
artifact by ID and checks its hashes. The GitHub release job tags that same
commit after publication and attaches the same distributions and SHA256SUMS.
No registry secrets are needed.

For a rehearsal, dispatch Auto-release on main with its full SHA and keep
dry run enabled. A live dispatch requires an untagged bump over the parent.
If a job fails, inspect PyPI and GitHub before retrying failed jobs. If only
the GitHub release failed, retry that job alone. Never replace a tag or
reuse a version for different bytes. For a partial upload, investigate the
published hashes and ship a fresh patch version if needed.
