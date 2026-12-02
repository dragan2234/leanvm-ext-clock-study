#!/usr/bin/env bash
set -euo pipefail
study="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$study"
mkdir -p binaries
root_target="${PROFILE_TARGET_ROOT:-$study/profile-target}"
for side in ${PROFILE_ARMS:-baseline optimized-run}; do
  export CARGO_TARGET_DIR="$root_target/$side"
  cargo "$@" test --manifest-path "$study/profile-$side/Cargo.toml" --release -p leanda-host --test issue414_bench --no-run --message-format=json > "profile-$side-build.jsonl"
  python3 - "$side" <<'PY'
import json, shutil, sys
from pathlib import Path
side = sys.argv[1]
for line in Path(f"profile-{side}-build.jsonl").read_text().splitlines():
    r = json.loads(line)
    if r.get("executable") and r["target"]["name"] == "issue414_bench":
        shutil.copy2(r["executable"], Path("binaries")/side)
        break
else:
    raise SystemExit("missing profiling executable")
PY
done
