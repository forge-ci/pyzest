#!/usr/bin/env bash
# Validate installed artifacts outside the source import path.
set -euo pipefail
export SOLDR_CODEGEN_BACKEND=llvm
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-2}
export SOLDR_COMMAND_OUTPUT_TIMEOUT_SECS=300
python3 ci/test_release.py
version=$(PYTHONPATH=ci python3 -c "from release import launcher_version; print(launcher_version())")
soldr cargo build --release --locked -p pyzest -j 2
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/target}"
export PYZEST_BINARY="${CARGO_TARGET_DIR:-$PWD/target}/release/pyzest"
dist=$(mktemp -d)
uv run --no-project --python 3.12 python ci/wheel.py "$dist" --compatibility linux
python3 ci/check_dist.py "$dist"
uvx --from twine twine check --strict "$dist"/*.whl
uv venv --python 3.13 "$dist/env"
export PATH="$dist/env/bin:$PATH"
uv pip install --python "$dist/env/bin/python" "$dist"/*.whl
test "$(pyzest --version)" = "pyzest $version"
test "$("$PYZEST_BINARY" --version)" = "pyzest $version"
python launcher/check.py
uv venv --python 3.13 "$dist/isolated"
test "$(PYZEST_PYTHON="$dist/isolated/bin/python" "$PYZEST_BINARY" --version)" = "pyzest $version"
