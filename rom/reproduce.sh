#!/usr/bin/env bash
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
tmp="$(mktemp -d)"
commit=06e5c9cd6981103786f9d0a17324241b559a50d3
git init "$tmp/source"
git -C "$tmp/source" fetch --depth 1 "${LEANVM_BASELINE_SOURCE:-https://github.com/leanEthereum/leanVM.git}" "$commit"
git -C "$tmp/source" checkout --detach FETCH_HEAD
cd "$tmp/source"
test "$(git rev-parse HEAD)" = "$commit"
python3 "$here/check-elf.py" programs/leanda/leanda.elf
cat "$here/check-ext.rs" >> crates/leanvm_core/src/rv/semantics/ext.rs
cat "$here/check-ld.rs" >> crates/leanvm_core/src/rv/semantics/memory.rs
toolchain="${LEANVM_RUST_TOOLCHAIN:-1.98.1}"
if ! rustup run "$toolchain" rustc --version >/dev/null 2>&1; then
    rustup toolchain install "$toolchain" --profile minimal
fi
test "$(rustup run "$toolchain" rustc --version)" = "rustc 1.98.1 (48a229cea 2026-09-01)"
cargo "+$toolchain" test --locked --release -p leanvm --lib issue414_phase3 -- --nocapture |
  awk '/^shape,/ { print }' | LC_ALL=C sort > "$tmp/shapes.txt"
cmp "$here/shapes.txt" "$tmp/shapes.txt"
python3 "$here/phase2/cost.py" --csv "$tmp/phase2-costs.csv"
cmp "$here/phase2/costs.csv" "$tmp/phase2-costs.csv"
python3 "$here/cost-phase3.py" --shapes "$tmp/shapes.txt" > "$tmp/costs.csv"
cmp "$here/costs.csv" "$tmp/costs.csv"
printf 'Verified artifacts in %s\n' "$tmp"
