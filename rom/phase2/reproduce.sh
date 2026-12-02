#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
scratch="$(mktemp -d)"
pin=06e5c9cd6981103786f9d0a17324241b559a50d3
git init "$scratch/leanvm"
git -C "$scratch/leanvm" fetch --depth 1 "${LEANVM_BASELINE_SOURCE:-https://github.com/leanEthereum/leanVM.git}" "$pin"
git -C "$scratch/leanvm" checkout --detach FETCH_HEAD
cd "$scratch/leanvm"
test "$(git rev-parse HEAD)" = "$pin"
printf '\n' >> crates/leanvm_core/src/cpu/layout.rs
cat "$here/dump-layout.rs" >> crates/leanvm_core/src/cpu/layout.rs
toolchain="${LEANVM_RUST_TOOLCHAIN:-1.98.1}"
if ! rustup run "$toolchain" rustc --version >/dev/null 2>&1; then
    rustup toolchain install "$toolchain" --profile minimal
fi
test "$(rustup run "$toolchain" rustc --version)" = "rustc 1.98.1 (48a229cea 2026-09-01)"
cargo "+$toolchain" test --locked --release -p leanvm --lib issue414_cost_metadata -- --nocapture |
  awk '/^(meta|table|program|short_clock|adapter),/' > "$scratch/layout.txt"
diff -u "$here/layout.txt" "$scratch/layout.txt"
python3 "$here/cost.py" --layout "$scratch/layout.txt" --csv "$scratch/costs.csv" --baseline-csv "$scratch/baseline-breakdown.csv"
cmp "$here/costs.csv" "$scratch/costs.csv"
cmp "$here/baseline-breakdown.csv" "$scratch/baseline-breakdown.csv"
printf 'Verified outputs in %s\n' "$scratch"
