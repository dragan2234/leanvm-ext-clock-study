#!/usr/bin/env python3
import argparse
from collections import defaultdict
import csv
import json
from pathlib import Path
import statistics as st

p = argparse.ArgumentParser()
p.add_argument("profile", type=Path)
p.add_argument("out", type=Path)
a = p.parse_args()
samples = defaultdict(dict)
for row in csv.DictReader((a.profile/"spans.csv").read_text().splitlines()):
    if int(row["pair"]) > 0:
        key = (int(row["pair"]), row["side"])
        samples[key][row["span"]] = int(row["nanoseconds"]) / 1e6

def collapse(d):
    result = {k: v for k,v in d.items() if k.count("/") == 1 or k == "Prove"}
    witnesses = "Prove/Build witness/Build flock witnesses"
    leaf = "Prove/Prove bus/Bus leaves"
    selected = [
        "Prove/Build witness/Fill columns", witnesses, witnesses + "/Build EXT clock",
        leaf, "Prove/Prove bus/Bus GKR", "Prove/Prove bus/Bus decompose",
        "Prove/Commit/NTT", "Prove/Commit/Merkle",
        "Prove/Flock reductions/Zerocheck", "Prove/Flock reductions/Lincheck",
        "Prove/Flock reductions/Lincheck/Sumcheck",
    ]
    for name in selected:
        result[name] = d[name]
    for name in ("EXT ordinary offsets", "EXT conditional b offsets", "EXT base pointers", "EXT other tuples"):
        result[leaf + "/" + name] = d[leaf + "/" + name]
    result[leaf + "/EXT all"] = sum(v for k,v in result.items() if k.startswith(leaf+"/EXT "))
    result[leaf + "/EXT address offsets"] = result[leaf+"/EXT ordinary offsets"]+result[leaf+"/EXT conditional b offsets"]
    result["Prove/PCS open/Sumcheck"] = sum(v for k,v in d.items()
                                            if k.startswith("Prove/PCS open/") and k.endswith("/Sumcheck"))
    return result

collapsed = {key: collapse(values) for key, values in samples.items()}
n = len(collapsed) // 2
assert set(collapsed) == {(i,s) for i in range(1,n+1) for s in ("baseline","optimized")}
a.out.mkdir(parents=True, exist_ok=True)
with (a.out/"stage-medians.csv").open("w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["stage", "baseline_median_ms", "optimized_median_ms", "paired_median_difference_ms", "pairs_increase", "n"])
    for stage in sorted(collapsed[1,"baseline"]):
        b = [collapsed[i,"baseline"][stage] for i in range(1,n+1)]
        o = [collapsed[i,"optimized"][stage] for i in range(1,n+1)]
        shifts = [y-x for x,y in zip(b,o)]
        w.writerow([stage, f"{st.median(b):.6f}", f"{st.median(o):.6f}", f"{st.median(shifts):.6f}", sum(v>0 for v in shifts),n])

resources = defaultdict(list)
for row in csv.DictReader((a.profile/"resources.csv").read_text().splitlines()):
    if int(row["pair"]) > 0:
        resources[row["side"]].append(row)
with (a.out/"profile-resources.json").open("w") as f:
    json.dump({side: {key: st.median(float(r[key]) for r in rows) for key in
              ("prove_seconds", "child_user_s", "child_system_s", "voluntary_context_switches", "involuntary_context_switches")}
              for side, rows in resources.items()}, f,indent=2)
    f.write("\n")
