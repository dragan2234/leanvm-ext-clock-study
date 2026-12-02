#!/usr/bin/env python3
"""Verify the archived run and profile records before analyzing them."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
SIDES = ("baseline", "optimized")
SHAPES = {
    "baseline": (2495, 64, 29058880, 29360128, 348242),
    "optimized": (1952, 32, 28075840, 28311552, 344282),
}


def read_csv(path):
    with (ROOT / path).open(newline="") as source:
        return list(csv.DictReader(source))


def check_run(row, side):
    assert tuple(map(int, (row[k] for k in ("threads", "ext_rows", "cycles")))) == (6, 32768, 643615)
    keys = ("clock_positions", "stride", "placed", "lane_words", "proof_bytes")
    assert tuple(map(int, (row[k] for k in keys))) == SHAPES[side]
    assert float(row["prove_seconds"]) > 0 and int(row["peak_rss_bytes"]) > 0


def check_pairs(path, pair_numbers):
    rows = read_csv(path)
    assert len(rows) == 2 * len(pair_numbers)
    results = []
    for pair, offset in zip(pair_numbers, range(0, len(rows), 2)):
        order = SIDES if pair % 2 else SIDES[::-1]
        timed = {}
        for position, (row, side) in enumerate(zip(rows[offset:offset + 2], order), 1):
            assert (int(row["pair"]), row["side"]) == (pair, side)
            if "position" in row:
                assert int(row["position"]) == position
            check_run(row, side)
            timed[side] = float(row["prove_seconds"])
        if pair > 0:
            results.append(100 * (timed["optimized"] / timed["baseline"] - 1))
    return results


def ratio_of_medians(path, column):
    values = defaultdict(list)
    for row in read_csv(path):
        if int(row["pair"]) > 0:
            values[row["side"]].append(float(row[column]))
    return 100 * (median(values["optimized"]) / median(values["baseline"]) - 1)


def check_profiles():
    spans = defaultdict(list)
    resources = read_csv("profile/resources.csv")
    assert len(resources) == 18
    for pair, offset in enumerate(range(0, len(resources), 2)):
        order = SIDES if pair % 2 else SIDES[::-1]
        for row, side in zip(resources[offset:offset + 2], order):
            assert (int(row["pair"]), row["side"], row["first"]) == (pair, side, order[0])
            [metrics] = read_csv(f"profile/{pair}-{side}.metrics.csv")
            check_run(metrics, side)
            assert float(metrics["prove_seconds"]) == float(row["prove_seconds"])
            trace = ROOT / f"profile/{pair}-{side}.spans.tsv"
            for line in trace.read_text().splitlines():
                prefix, scope, duration = line.split("\t")
                assert prefix == "span" and int(duration) >= 0
                spans[pair, side, scope].append(int(duration))
            assert len(spans[pair, side, "Prove"]) == 1

    observed = Counter(
        (int(r["pair"]), r["side"], r["span"], int(r["entries"]), int(r["nanoseconds"]))
        for r in read_csv("profile/spans.csv")
    )
    reconstructed = Counter((*key, len(values), sum(values)) for key, values in spans.items())
    assert observed == reconstructed


def main():
    metadata = json.loads((ROOT / "ab/metadata.json").read_text())
    original_hashes = json.loads((ROOT / "fixture/phase3-binary-sha256.json").read_text())
    assert metadata["sha256"] == original_hashes and len(set(original_hashes.values())) == 2
    assert metadata["pairs"] == 30 and metadata["requested_workers"] == 4
    original = check_pairs("original-six.csv", range(1, 7))
    rerun = check_pairs("ab/runs.csv", range(-1, 31))
    assert round(median(original), 2) == 8.26
    assert round(median(rerun), 2) == -4.64 and sum(x < 0 for x in rerun) == 25
    assert round(ratio_of_medians("original-six.csv", "prove_seconds"), 2) == 10.42
    assert round(ratio_of_medians("ab/runs.csv", "peak_rss_bytes"), 2) == -3.84
    for index, claimed in ((2, -3.38), (3, -3.57)):
        difference = 100 * (SHAPES["optimized"][index] / SHAPES["baseline"][index] - 1)
        assert round(difference, 2) == claimed
    check_profiles()
    print("Verified six original pairs, 30 rerun pairs, and 18 profiling traces.")


if __name__ == "__main__":
    main()
