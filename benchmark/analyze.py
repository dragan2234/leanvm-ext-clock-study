#!/usr/bin/env python3
import argparse
import csv
import json
from pathlib import Path
import random
import statistics

p = argparse.ArgumentParser()
p.add_argument("original", type=Path)
p.add_argument("rerun", type=Path)
p.add_argument("out", type=Path)
a = p.parse_args()

def load(file):
    pairs = {}
    for row in csv.DictReader(file.read_text().splitlines()):
        case = int(row["pair"])
        if case > 0:
            pairs.setdefault(case, {})[row["side"]] = float(row["prove_seconds"])
    return [(i, next(iter(pair)), pair["baseline"], pair["optimized"])
            for i, pair in sorted(pairs.items())]

def percentile(sorted_values, p):
    at = p * (len(sorted_values) - 1)
    left = int(at)
    ratio = at - left
    return sorted_values[left] * (1 - ratio) + sorted_values[min(left + 1, len(sorted_values) - 1)] * ratio

def bootstrap(values, size, seed):
    rng = random.Random(seed)
    non_overlapping = [values[i:i+size] for i in range(0, len(values), size)]
    samples = [[], []]
    assert len(values) % size == 0
    for _ in range(20000):
        x = [v for _ in non_overlapping for v in rng.choice(non_overlapping)]
        samples[0].append(statistics.median(x))
        samples[1].append(statistics.mean(x))
    return {
        key: [percentile(sorted(items), q) for q in (.025, .975)]
        for key, items in zip(("median", "mean"), samples)
    }

def describe(rows):
    rates = [100 * (opt / base - 1) for _, _, base, opt in rows]
    baselines = [base for _, _, base, _ in rows]
    optimized = [opt for _, _, _, opt in rows]
    return {
        "n": len(rows),
        "original_metric_separate_median_ratio_pct": 100 * (statistics.median(optimized) / statistics.median(baselines) - 1),
        "baseline_median_s": statistics.median(baselines),
        "optimized_median_s": statistics.median(optimized),
        "mean_pct": statistics.mean(rates), "median_pct": statistics.median(rates),
        "variance_pp2": statistics.variance(rates), "sd_pp": statistics.stdev(rates),
        "min_pct": min(rates), "max_pct": max(rates),
        "slower_pairs": sum(x > 0 for x in rates),
        "pair_bootstrap_95": bootstrap(rates, 1, 414),
        "two_pair_block_bootstrap_95": bootstrap(rates, 2, 415),
        "median_per_order_pct": {
            order: statistics.median(v for row, v in zip(rows, rates) if row[1] == order)
            for order in ("baseline", "optimized")
        },
        "block_medians_pct": [statistics.median(rates[i:i + 6]) for i in range(0, len(rates), 6)],
    }

a.out.mkdir(parents=True, exist_ok=True)
data = {"original": load(a.original), "rerun": load(a.rerun)}
assert len(data["original"]) == 6 and len(data["rerun"]) == 30
for rows in data.values():
    assert sum(row[1] == "baseline" for row in rows) == len(rows) // 2
with (a.out/"paired.csv").open("w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["series", "pair", "first", "baseline_seconds", "optimized_seconds", "relative_pct"])
    for name, rows in data.items():
        for i, first, base, opt in rows:
            w.writerow([name, i, first, f"{base:.6f}", f"{opt:.6f}", f"{100*(opt/base-1):.6f}"])
summary = {name: describe(rows) for name, rows in data.items()}
(a.out/"statistics.json").write_text(json.dumps(summary, indent=2) + "\n")
