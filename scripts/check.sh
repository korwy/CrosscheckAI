#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
build_dir="$(mktemp -d)"
trap 'rm -rf "$build_dir"' EXIT

uv run --locked --all-groups pytest -q
uv run --locked --all-groups ruff check claimscope tests benchmarks scripts
uv run --locked --all-groups mypy --check-untyped-defs claimscope
uv build --wheel --out-dir "$build_dir"
