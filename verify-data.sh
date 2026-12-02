#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="$(mktemp -d)"
trap 'rm -r "$out"' EXIT

cd "$root/benchmark"
python3 verify-recordings.py
python3 analyze.py original-six.csv ab/runs.csv "$out/benchmark"
python3 summarize-profile.py profile "$out/benchmark"
diff -ru analysis "$out/benchmark"

cd "$root/rom"
python3 phase2/cost.py --csv "$out/phase2.csv" --baseline-csv "$out/baseline-breakdown.csv"
cmp phase2/costs.csv "$out/phase2.csv"
cmp phase2/baseline-breakdown.csv "$out/baseline-breakdown.csv"
python3 cost-phase3.py > "$out/phase3.csv"
cmp costs.csv "$out/phase3.csv"

printf 'Benchmark statistics and both ROM cost models match the bundled outputs.\n'
