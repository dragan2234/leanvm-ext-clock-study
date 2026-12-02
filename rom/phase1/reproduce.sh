#!/usr/bin/env bash
set -euo pipefail
study_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
scratch="$(mktemp -d)"
pin=06e5c9cd6981103786f9d0a17324241b559a50d3
git init "$scratch/leanvm"
git -C "$scratch/leanvm" fetch --depth 1 "${LEANVM_BASELINE_SOURCE:-https://github.com/leanEthereum/leanVM.git}" "$pin"
git -C "$scratch/leanvm" checkout --detach FETCH_HEAD
cd "$scratch/leanvm"
test "$(git rev-parse HEAD)" = "$pin"
mkdir -p programs/leanda/host/tests
cp "$study_dir/measure.rs" programs/leanda/host/tests/issue414.rs
cat >> crates/leanvm_core/src/lib.rs <<'RUST'

#[doc(hidden)]
pub use rv::{Ext, Limb, machine::MemoryAccess};
RUST
cat >> programs/leanda/host/Cargo.toml <<'TOML'
leanxmss-host.workspace = true
leansphincs-host.workspace = true

[[test]]
name = "issue414"
harness = false
TOML
# The extra dev-dependencies add one edge list to the scratch workspace lockfile.
toolchain="${LEANVM_RUST_TOOLCHAIN:-1.98.1}"
if ! rustup run "$toolchain" rustc --version >/dev/null 2>&1; then
    rustup toolchain install "$toolchain" --profile minimal
fi
test "$(rustup run "$toolchain" rustc --version)" = "rustc 1.98.1 (48a229cea 2026-09-01)"
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-6}"
for workload in xmss400 sphincs104 da1 hash50000; do
    cargo "+$toolchain" test --release -p leanda-host --test issue414 -- "$workload" | tee "$scratch/$workload.csv"
done
printf 'Results in %s\n' "$scratch"
