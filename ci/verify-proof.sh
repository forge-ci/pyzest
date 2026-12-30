#!/usr/bin/env bash
# Executed from the base revision. A miss always falls through to lint.
set -euo pipefail
if [[ -z ${BASE:-} || -z ${HEAD_SHA:-} ]]; then exit 0; fi
if [[ $(git rev-parse "$HEAD_SHA^{tree}") != "$(git rev-parse 'HEAD^{tree}')" ]]; then
    echo 'Merged tree differs from the linted tree'
    exit 0
fi
if ! git diff --quiet "$BASE" "$HEAD_SHA" -- .github ci-attestations.yml local-gate.toml ci.toml ci/lint.sh ci/python-lint.sh .basedpyright pyproject.toml ci/verify-proof.sh ci/platform* push Cargo.toml rust-toolchain.toml dylints; then
    echo 'Run lint after policy changes'
    exit 0
fi
if ! python3 -P -m ci_lint local-gate verify --repo . --trust --github-output \
    --base-sha "$BASE" --sha "$HEAD_SHA"; then
    echo "skip_lint=false" >> "$GITHUB_OUTPUT"
fi
