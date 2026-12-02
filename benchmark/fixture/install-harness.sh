#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$1"
mkdir -p programs/leanda/host/tests
cp "$here/benchmark.rs" programs/leanda/host/tests/issue414_bench.rs
cat >> programs/leanda/host/Cargo.toml <<'TOML'
bench.workspace = true
parallel.workspace = true

[[test]]
name = "issue414_bench"
harness = false
TOML
