#!/usr/bin/env bash
# Build and run the same checks locally and in the release workflow.
set -euo pipefail
python3 ci/test_release.py
version=$(PYTHONPATH=ci python3 -c "from release import launcher_version; print(launcher_version())")
cd launcher
export CARGO_TARGET_DIR="$PWD/target"
soldr cargo build --release --locked -j 2
uv build --out-dir dist
python3 ../ci/check_dist.py dist
uvx --from twine twine check --strict dist/pyzest-"$version"*
uv venv --python 3.13 --clear target/check-env
export PATH="$PWD/target/check-env/bin:$PATH"
export PYZEST_BINARY="$PWD/target/release/pyzest"
uv pip install --python "$PWD/target/check-env/bin/python" "dist/pyzest-$version-py3-none-any.whl"
test "$(pyzest --version)" = "pyzest $version"
test "$("$PYZEST_BINARY" --version)" = "pyzest $version"
python check.py

# Exercise the embedded script without the installed wheel or project imports.
uv venv --python 3.13 --clear target/isolated
test "$(PYZEST_PYTHON="$PWD/target/isolated/bin/python" "$PYZEST_BINARY" --version)" = "pyzest $version"
