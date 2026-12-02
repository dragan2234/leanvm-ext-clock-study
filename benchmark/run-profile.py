#!/usr/bin/env python3
import argparse
from collections import defaultdict
import csv
import os
from pathlib import Path
import resource
import subprocess
import tempfile
import time

p = argparse.ArgumentParser()
p.add_argument("baseline", type=Path)
p.add_argument("optimized", type=Path)
p.add_argument("out", type=Path)
p.add_argument("--pairs", type=int, default=8)
a = p.parse_args()
a.out.mkdir(parents=True)
env = {**os.environ, "LEANVM_NUM_THREADS": "4"}
binaries = {"baseline": a.baseline.resolve(), "optimized": a.optimized.resolve()}

with tempfile.TemporaryDirectory(dir=a.out) as scratch, (a.out/"spans.csv").open("w", newline="") as f, (a.out/"resources.csv").open("w", newline="") as r:
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(["pair", "side", "span", "entries", "nanoseconds"])
    res = csv.writer(r, lineterminator="\n")
    res.writerow(["pair", "side", "first", "prove_seconds", "child_user_s", "child_system_s", "voluntary_context_switches", "involuntary_context_switches", "load_1m"])
    proof = Path(scratch)/"proof"
    for pair in range(a.pairs+1):
        order = list(binaries)
        if pair % 2 == 0:
            order.reverse()
        for side in order:
            time.sleep(1.5)
            load = os.getloadavg()[0]
            before = resource.getrusage(resource.RUSAGE_CHILDREN)
            result = subprocess.run([str(binaries[side]), str(proof)], env=env, check=True, capture_output=True, text=True, timeout=120)
            after = resource.getrusage(resource.RUSAGE_CHILDREN)
            (a.out/f"{pair}-{side}.spans.tsv").write_text(result.stderr)
            (a.out/f"{pair}-{side}.metrics.csv").write_text(result.stdout)
            [metrics] = csv.DictReader(result.stdout.splitlines())
            assert metrics["threads"] == "6"
            expected = {"baseline": ("2495", "64", "29058880"), "optimized": ("1952", "32", "28075840")}
            assert tuple(metrics[key] for key in ("clock_positions", "stride", "placed")) == expected[side]
            assert metrics["ext_rows"] == "32768" and metrics["cycles"] == "643615"
            res.writerow([pair, side, order[0], metrics["prove_seconds"], *[getattr(after, attr)-getattr(before, attr) for attr in ["ru_utime","ru_stime","ru_nvcsw","ru_nivcsw"]], load])
            spans = defaultdict(list)
            for line in result.stderr.splitlines():
                prefix, scope, ns = line.split("\t")
                assert prefix == "span"
                spans[scope].append(int(ns))
            assert len(spans["Prove"]) == 1
            for scope, times in spans.items():
                writer.writerow([pair, side, scope, len(times), sum(times)])
            f.flush()
            r.flush()
            print(pair, side, metrics["prove_seconds"], flush=True)
