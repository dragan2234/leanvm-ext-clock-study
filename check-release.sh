#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"
pin=06e5c9cd6981103786f9d0a17324241b559a50d3
source="${LEANVM_BASELINE_SOURCE:-https://github.com/leanEthereum/leanVM.git}"
toolchain="${LEANVM_RUST_TOOLCHAIN:-1.98.1}"

if ! rustup run "$toolchain" rustc --version >/dev/null 2>&1; then
    rustup toolchain install "$toolchain" --profile minimal --component rustfmt --component clippy
fi
test "$(rustup run "$toolchain" rustc --version)" = "rustc 1.98.1 (48a229cea 2026-09-01)"
git init -q "$work"
git -C "$work" fetch --depth 1 "$source" "$pin"
git -C "$work" checkout --detach FETCH_HEAD
cd "$work"
test "$(git rev-parse HEAD)" = "$pin"
git apply --check "$root/patches/review.patch"
git apply "$root/patches/review.patch"
git diff --check

cargo "+$toolchain" fmt --all -- --check
cargo "+$toolchain" clippy --locked --release --workspace --all-targets -- -D warnings
LEANVM_NUM_THREADS=4 cargo "+$toolchain" test --locked --release --workspace
cp "$root/fixtures/proof-versions.rs" crates/leanvm_core/tests/issue414_review_proof_versions.rs
cargo "+$toolchain" test --locked --release -p leanvm --test issue414_review_proof_versions
printf 'Checked release patch in %s\n' "$work"
