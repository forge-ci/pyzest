#!/usr/bin/env bash
set -euo pipefail
uv sync --inexact --frozen --python 3.12 --all-extras --no-install-project
paths=(python launcher/src ci launcher/check.py conformance/harness conformance/tests)
uv run --no-sync ruff check --extend-select I "${paths[@]}"
uv run --no-sync ruff format --check "${paths[@]}"
uvx --from basedpyright==1.40.0 basedpyright --level error
