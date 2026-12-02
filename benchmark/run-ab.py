#!/usr/bin/env python3
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

p = argparse.ArgumentParser()
p.add_argument("baseline", type=Path)
p.add_argument("optimized", type=Path)
p.add_argument("output", type=Path)
p.add_argument("--pairs", type=int, default=30)
p.add_argument("--cooldown", type=float, default=1.5)
p.add_argument("--threads", type=int, default=4)
a = p.parse_args()
assert a.pairs > 0 and a.pairs % 2 == 0
a.output.mkdir(parents=True, exist_ok=True)
binaries = {"baseline": a.baseline.resolve(), "optimized": a.optimized.resolve()}
env = {**os.environ, "LEANVM_NUM_THREADS": str(a.threads)}

def timestamp():
    return datetime.now(timezone.utc).isoformat()

def status():
    result = {}
    for name, cmd in {
        "power": ["pmset", "-g", "batt"],
        "thermal": ["pmset", "-g", "therm"],
        "low_power": ["pmset", "-g", "custom"],
    }.items():
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        lines = (r.stdout + r.stderr).splitlines()
        if name == "power":
            lines = lines[:1]
        if name == "low_power":
            lines = [line for line in lines if line.strip().startswith(("lowpowermode", "AC Power", "Battery Power"))]
        result[name] = lines
    return result

(a.output / "metadata.json").write_text(json.dumps({
    "started": timestamp(), "pairs": a.pairs, "cooldown_sec": a.cooldown, "requested_workers": a.threads,
    "sha256": {name: hashlib.sha256(path.read_bytes()).hexdigest() for name, path in binaries.items()},
    "start_conditions": status(),
}, indent=2) + "\n")

with tempfile.TemporaryDirectory(dir=a.output) as tmp, (a.output/"runs.csv").open("w", newline="") as out:
    writer = None
    proof = Path(tmp) / "proof"
    for pair in range(-1, a.pairs + 1):
        order = list(binaries)
        if pair % 2 == 0:
            order.reverse()
        for position, side in enumerate(order, 1):
            time.sleep(a.cooldown)
            started = timestamp()
            load = os.getloadavg()[0]
            proc = subprocess.run([str(binaries[side]), str(proof)], check=True, capture_output=True, text=True, env=env, timeout=120)
            if proc.stderr:
                raise RuntimeError(proc.stderr)
            [metrics] = csv.DictReader(proc.stdout.splitlines())
            row = {"pair": pair, "position": position, "side": side, "started_utc": started, "load_1m": load, **metrics}
            if writer is None:
                writer = csv.DictWriter(out, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            out.flush()
            if pair > 0:
                print(pair, side, metrics["prove_seconds"], flush=True)
        if pair > 0 and pair % 6 == 0:
            with (a.output/"environment.jsonl").open("a") as f:
                f.write(json.dumps({"after_pair": pair, "utc": timestamp(), **status()}) + "\n")
