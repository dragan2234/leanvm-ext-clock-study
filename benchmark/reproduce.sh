#!/usr/bin/env bash
set -euo pipefail
kit="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d "${TMPDIR:-/tmp}/leanvm-phase4-reproduction.XXXXXX")"
pin=06e5c9cd6981103786f9d0a17324241b559a50d3
printf 'Work directory: %s\n' "$work"
cd "$work"
git init -q baseline
git -C baseline fetch --depth 1 "${LEANVM_BASELINE_SOURCE:-https://github.com/leanEthereum/leanVM.git}" "$pin"
git -C baseline checkout --detach FETCH_HEAD
test "$(git -C baseline rev-parse HEAD)" = "$pin"
git clone --no-local baseline optimized-run
git -C optimized-run apply --check "$kit/../patches/measured.patch"
git -C optimized-run apply "$kit/../patches/measured.patch"

toolchain="${LEANVM_RUST_TOOLCHAIN:-1.98.1}"
if ! rustup run "$toolchain" rustc --version >/dev/null 2>&1; then
    rustup toolchain install "$toolchain" --profile minimal
fi
test "$(rustup run "$toolchain" rustc --version)" = "rustc 1.98.1 (48a229cea 2026-09-01)"
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS
for side in baseline optimized-run; do
    checkout="$work/$side"
    bash "$kit/fixture/install-harness.sh" "$checkout"
    cat "$kit/fixture/lane-metric.rs" >> "$checkout/crates/leanvm_core/src/cpu/program.rs"
    CARGO_TARGET_DIR="$work/ab-target/$side" cargo "+$toolchain" test \
        --manifest-path "$checkout/Cargo.toml" --release -p leanda-host \
        --test issue414_bench --no-run --message-format=json > "$work/$side.jsonl"
    python3 - "$side" <<'PY'
import json
from pathlib import Path
import shutil
import sys
side = sys.argv[1]
for line in Path(f"{side}.jsonl").read_text().splitlines():
    event = json.loads(line)
    if event.get("executable") and event["target"]["name"] == "issue414_bench":
        shutil.copy2(event["executable"], f"{side}-bench")
        break
else:
    raise SystemExit(f"missing executable: {side}")
PY
done
python3 "$kit/run-ab.py" baseline-bench optimized-run-bench ab
python3 "$kit/analyze.py" "$kit/original-six.csv" ab/runs.csv analysis
for side in baseline optimized-run; do
    mkdir "profile-$side"
    tar -C "$side" --exclude .git -cf - . | tar -C "profile-$side" -xf -
    python3 "$kit/instrument.py" "$work/profile-$side"
done
cp "$kit/build-profile.sh" "$work/"
bash "$work/build-profile.sh" "+$toolchain"
shasum -a 256 binaries/baseline binaries/optimized-run > profile-binary-sha256.txt
python3 "$kit/run-profile.py" binaries/baseline binaries/optimized-run profile
python3 "$kit/summarize-profile.py" profile analysis
printf 'Reproduced results: %s\n' "$work"
