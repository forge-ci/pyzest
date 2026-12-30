#!/usr/bin/env bash
set -euo pipefail
# Resolve every Rust operation through the same dated nightly.
unset RUSTUP_TOOLCHAIN
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-2}
export SOLDR_CODEGEN_BACKEND=llvm
export SOLDR_COMMAND_OUTPUT_TIMEOUT_SECS=300
bash ci/python-lint.sh
export PYO3_CROSS_PYTHON_VERSION=3.12
export PYO3_PYTHON="$PWD/.venv/bin/python"
export SOLDR_DYLINT_TOOLCHAIN=nightly-2026-11-13
(cd dylints/platform_boundary && soldr cargo test --locked --lib)
soldr lint rust --workspace --locked --check --cross-dylint "$@"
